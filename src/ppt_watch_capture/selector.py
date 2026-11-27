"""Per-screen region selector overlays with real-time magnifier lens and 8-handle fine-tuning.

Uses one native overlay per physical monitor so mixed-DPI and multi-resolution
setups (e.g. 150% portrait laptop + 100% 2K external monitor) render at exact
1:1 scale with zero distortion and pixel-accurate capture coordinates.
"""

from __future__ import annotations

import mss
import numpy as np
from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QScreen,
    QWheelEvent,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .theme import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_GREEN_HOVER,
    ACCENT_RED,
    BORDER_HAIRLINE,
    BORDER_STRONG,
    INK_PRIMARY,
    INK_SECONDARY,
    PAPER_CARD,
    PAPER_SUBTLE,
    apply_card_shadow,
)


HANDLE_SIZE = 8
MIN_SELECTION_SIZE = 20


def _match_mss_monitor(screen: QScreen, monitors: list[dict]) -> dict:
    """Match a Qt QScreen to its corresponding physical monitor dict from mss.monitors[1:]."""
    geo = screen.geometry()
    dpr = screen.devicePixelRatio()
    expected_w = round(geo.width() * dpr)
    expected_h = round(geo.height() * dpr)

    # 1. Exact origin match (standard on Windows Per-Monitor DPI v2)
    for mon in monitors:
        if int(mon["left"]) == geo.x() and int(mon["top"]) == geo.y():
            return mon

    # 2. Fallback: closest match by origin + physical dimensions
    def _score(mon: dict) -> int:
        return (
            abs(int(mon["left"]) - geo.x())
            + abs(int(mon["top"]) - geo.y())
            + abs(int(mon["width"]) - expected_w)
            + abs(int(mon["height"]) - expected_h)
        )

    return min(monitors, key=_score)


class _ConfirmToolbar(QWidget):
    """Compact floating bar attached to the selection box during confirmation state."""

    start_clicked = Signal()
    reselect_clicked = Signal()
    cancel_clicked = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("ConfirmToolbar")
        apply_card_shadow(self, blur_radius=18.0, y_offset=4.0, alpha=55)
        self.setStyleSheet(
            f"""
            QWidget#ConfirmToolbar {{
                background-color: {PAPER_CARD};
                border: 1px solid {BORDER_STRONG};
                border-radius: 2px;
            }}
            QLabel {{
                color: {INK_PRIMARY};
                font-size: 12px;
                font-weight: 600;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                padding: 0 8px;
                background: transparent;
            }}
            QPushButton {{
                border-radius: 2px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
            }}
            QPushButton#StartBtn {{
                background-color: {ACCENT_GREEN};
                border: 1px solid {ACCENT_GREEN};
                color: {PAPER_CARD};
            }}
            QPushButton#StartBtn:hover {{
                background-color: {ACCENT_GREEN_HOVER};
            }}
            QPushButton#ReselectBtn {{
                background-color: {PAPER_SUBTLE};
                border: 1px solid {BORDER_STRONG};
                color: {INK_PRIMARY};
            }}
            QPushButton#ReselectBtn:hover {{
                background-color: #E7E2D8;
            }}
            QPushButton#CancelBtn {{
                background-color: transparent;
                border: 1px solid transparent;
                color: {INK_SECONDARY};
            }}
            QPushButton#CancelBtn:hover {{
                background-color: {ACCENT_RED};
                color: {PAPER_CARD};
            }}
            """
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)

        self.size_label = QLabel("0 × 0")
        layout.addWidget(self.size_label)

        self.start_btn = QPushButton("开始截取 (Enter)")
        self.start_btn.setObjectName("StartBtn")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.start_clicked.emit)
        layout.addWidget(self.start_btn)

        self.reselect_btn = QPushButton("重选")
        self.reselect_btn.setObjectName("ReselectBtn")
        self.reselect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reselect_btn.clicked.connect(self.reselect_clicked.emit)
        layout.addWidget(self.reselect_btn)

        self.cancel_btn = QPushButton("取消 (Esc)")
        self.cancel_btn.setObjectName("CancelBtn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_clicked.emit)
        layout.addWidget(self.cancel_btn)

        self.adjustSize()

    def update_size_text(self, phys_w: int, phys_h: int) -> None:
        self.size_label.setText(f"{phys_w} × {phys_h} px")
        self.adjustSize()


class SingleScreenSelectorOverlay(QWidget):
    """Fullscreen overlay bound to a single physical screen for 1:1 DPI-accurate selection."""

    region_confirmed = Signal(QRect, tuple)  # (global_logical_rect, (phys_l, phys_t, phys_w, phys_h))
    selection_started = Signal(object)       # emits self so sibling screens clear any selection
    cancelled = Signal()

    def __init__(self, screen: QScreen, monitor_dict: dict, bg_image: QImage) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._screen = screen
        self._phys_origin = (int(monitor_dict["left"]), int(monitor_dict["top"]))
        self._phys_size = (int(monitor_dict["width"]), int(monitor_dict["height"]))
        self._bg_image = bg_image
        self._bg_pixmap = QPixmap.fromImage(bg_image)

        geo = screen.geometry()
        self.setGeometry(geo)

        self._mode: str = "idle"  # "idle", "drawing", "confirming", "moving", "resizing"
        self._drag_origin = QPoint()
        self._selection = QRect()
        self._active_handle: str | None = None
        self._move_offset = QPoint()
        self._cursor_pos = self.mapFromGlobal(QCursor.pos())
        self._cursor_inside = geo.contains(QCursor.pos())
        self._zoom: int = 5

        self._toolbar = _ConfirmToolbar(self)
        self._toolbar.hide()
        self._toolbar.start_clicked.connect(self._confirm_and_emit)
        self._toolbar.reselect_clicked.connect(self.reset_selection)
        self._toolbar.cancel_clicked.connect(self.cancelled.emit)

        self.setCursor(Qt.CursorShape.CrossCursor)

    # ------------------------------------------------------------------
    # Coordinate mapping helpers (exact per-monitor scaling)
    # ------------------------------------------------------------------
    def _local_to_phys_point(self, pt: QPoint) -> tuple[int, int]:
        scale_x = self._phys_size[0] / max(1, self.width())
        scale_y = self._phys_size[1] / max(1, self.height())
        px = int(round(pt.x() * scale_x))
        py = int(round(pt.y() * scale_y))
        px = max(0, min(self._phys_size[0] - 1, px))
        py = max(0, min(self._phys_size[1] - 1, py))
        return px, py

    def _selection_to_physical_rect(self) -> tuple[int, int, int, int]:
        sel = self._selection.normalized()
        scale_x = self._phys_size[0] / max(1, self.width())
        scale_y = self._phys_size[1] / max(1, self.height())
        phys_l = self._phys_origin[0] + int(round(sel.left() * scale_x))
        phys_t = self._phys_origin[1] + int(round(sel.top() * scale_y))
        phys_w = max(1, int(round(sel.width() * scale_x)))
        phys_h = max(1, int(round(sel.height() * scale_y)))
        return (phys_l, phys_t, phys_w, phys_h)

    def _selection_to_global_logical_rect(self) -> QRect:
        sel = self._selection.normalized()
        return QRect(self.mapToGlobal(sel.topLeft()), sel.size())

    # ------------------------------------------------------------------
    # Handle geometry for 8-point resizing
    # ------------------------------------------------------------------
    def _handle_rects(self) -> dict[str, QRect]:
        r = self._selection.normalized()
        hs = HANDLE_SIZE
        half = hs // 2
        cx = r.center().x()
        cy = r.center().y()
        return {
            "tl": QRect(r.left() - half, r.top() - half, hs, hs),
            "tc": QRect(cx - half, r.top() - half, hs, hs),
            "tr": QRect(r.right() - half, r.top() - half, hs, hs),
            "mr": QRect(r.right() - half, cy - half, hs, hs),
            "br": QRect(r.right() - half, r.bottom() - half, hs, hs),
            "bc": QRect(cx - half, r.bottom() - half, hs, hs),
            "bl": QRect(r.left() - half, r.bottom() - half, hs, hs),
            "ml": QRect(r.left() - half, cy - half, hs, hs),
        }

    def _hit_test_handle(self, pos: QPoint) -> str | None:
        for name, rect in self._handle_rects().items():
            if rect.adjusted(-3, -3, 3, 3).contains(pos):
                return name
        return None

    @staticmethod
    def _cursor_for_handle(handle: str | None) -> Qt.CursorShape:
        mapping = {
            "tl": Qt.CursorShape.SizeFDiagCursor,
            "br": Qt.CursorShape.SizeFDiagCursor,
            "tr": Qt.CursorShape.SizeBDiagCursor,
            "bl": Qt.CursorShape.SizeBDiagCursor,
            "tc": Qt.CursorShape.SizeVerCursor,
            "bc": Qt.CursorShape.SizeVerCursor,
            "ml": Qt.CursorShape.SizeHorCursor,
            "mr": Qt.CursorShape.SizeHorCursor,
        }
        return mapping.get(handle or "", Qt.CursorShape.CrossCursor)

    def _position_toolbar(self) -> None:
        if self._mode != "confirming" or self._selection.isNull():
            self._toolbar.hide()
            return

        _, _, pw, ph = self._selection_to_physical_rect()
        self._toolbar.update_size_text(pw, ph)

        sel = self._selection.normalized()
        tb_w = self._toolbar.width()
        tb_h = self._toolbar.height()
        margin = 10

        x = sel.right() - tb_w + 1
        x = max(margin, min(self.width() - tb_w - margin, x))

        if sel.bottom() + margin + tb_h <= self.height() - margin:
            y = sel.bottom() + margin
        elif sel.top() - margin - tb_h >= margin:
            y = sel.top() - margin - tb_h
        else:
            y = max(margin, sel.bottom() - tb_h - margin)

        self._toolbar.move(x, y)
        self._toolbar.show()
        self._toolbar.raise_()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def reset_selection(self) -> None:
        self._mode = "idle"
        self._selection = QRect()
        self._active_handle = None
        self._toolbar.hide()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def _confirm_and_emit(self) -> None:
        sel = self._selection.normalized()
        if sel.width() < MIN_SELECTION_SIZE or sel.height() < MIN_SELECTION_SIZE:
            return
        logical_rect = self._selection_to_global_logical_rect()
        physical_rect = self._selection_to_physical_rect()
        self.region_confirmed.emit(logical_rect, physical_rect)

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def enterEvent(self, event) -> None:
        self._cursor_inside = True
        self.activateWindow()
        self.setFocus()
        self.update()

    def leaveEvent(self, event) -> None:
        self._cursor_inside = False
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        self._cursor_pos = pos
        self._cursor_inside = True

        if event.button() == Qt.MouseButton.RightButton:
            if self._mode == "confirming":
                self.reset_selection()
            else:
                self.cancelled.emit()
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self._mode == "idle":
            self.selection_started.emit(self)
            self._mode = "drawing"
            self._drag_origin = pos
            self._selection = QRect(pos, pos)
            self._toolbar.hide()
        elif self._mode == "confirming":
            handle = self._hit_test_handle(pos)
            if handle:
                self._mode = "resizing"
                self._active_handle = handle
                self._selection = self._selection.normalized()
                self._toolbar.hide()
            elif self._selection.normalized().contains(pos):
                self._mode = "moving"
                self._move_offset = pos - self._selection.normalized().topLeft()
                self._toolbar.hide()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            else:
                self.selection_started.emit(self)
                self._mode = "drawing"
                self._drag_origin = pos
                self._selection = QRect(pos, pos)
                self._toolbar.hide()

        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        self._cursor_pos = pos
        self._cursor_inside = True

        if self._mode == "drawing":
            clamped = QPoint(
                max(0, min(self.width() - 1, pos.x())),
                max(0, min(self.height() - 1, pos.y())),
            )
            self._selection = QRect(self._drag_origin, clamped).normalized()
        elif self._mode == "moving":
            r = self._selection.normalized()
            new_tl = pos - self._move_offset
            nx = max(0, min(self.width() - r.width(), new_tl.x()))
            ny = max(0, min(self.height() - r.height(), new_tl.y()))
            self._selection = QRect(nx, ny, r.width(), r.height())
        elif self._mode == "resizing" and self._active_handle:
            r = QRect(self._selection.normalized())
            h = self._active_handle
            px = max(0, min(self.width() - 1, pos.x()))
            py = max(0, min(self.height() - 1, pos.y()))
            if "l" in h:
                r.setLeft(min(px, r.right() - MIN_SELECTION_SIZE))
            if "r" in h:
                r.setRight(max(px, r.left() + MIN_SELECTION_SIZE))
            if "t" in h:
                r.setTop(min(py, r.bottom() - MIN_SELECTION_SIZE))
            if "b" in h:
                r.setBottom(max(py, r.top() + MIN_SELECTION_SIZE))
            self._selection = r.normalized()
        elif self._mode == "confirming":
            handle = self._hit_test_handle(pos)
            if handle:
                self.setCursor(self._cursor_for_handle(handle))
            elif self._selection.normalized().contains(pos):
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.setCursor(Qt.CursorShape.CrossCursor)

        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self._mode == "drawing":
            self._selection = self._selection.normalized()
            if (
                self._selection.width() < MIN_SELECTION_SIZE
                or self._selection.height() < MIN_SELECTION_SIZE
            ):
                self.reset_selection()
            else:
                self._mode = "confirming"
                self._position_toolbar()
        elif self._mode in ("moving", "resizing"):
            self._mode = "confirming"
            self._active_handle = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._position_toolbar()

        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self._zoom = min(10, self._zoom + 1)
        elif delta < 0:
            self._zoom = max(2, self._zoom - 1)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key.Key_Escape:
            self.cancelled.emit()
            return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._mode == "confirming":
            self._confirm_and_emit()
            return

        dx, dy = 0, 0
        if key == Qt.Key.Key_Left:
            dx = -1
        elif key == Qt.Key.Key_Right:
            dx = 1
        elif key == Qt.Key.Key_Up:
            dy = -1
        elif key == Qt.Key.Key_Down:
            dy = 1

        if dx != 0 or dy != 0:
            if self._mode == "confirming":
                r = self._selection.normalized()
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    r.setRight(max(r.left() + MIN_SELECTION_SIZE, r.right() + dx))
                    r.setBottom(max(r.top() + MIN_SELECTION_SIZE, r.bottom() + dy))
                else:
                    r.translate(dx, dy)
                r = r.intersected(self.rect())
                if r.width() >= MIN_SELECTION_SIZE and r.height() >= MIN_SELECTION_SIZE:
                    self._selection = r
                    self._position_toolbar()
                    self.update()
            else:
                cur = QCursor.pos()
                QCursor.setPos(cur.x() + dx, cur.y() + dy)

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        # 1. Exact 1:1 backdrop for THIS screen only
        painter.drawPixmap(self.rect(), self._bg_pixmap)

        # 2. Translucent dim mask outside selection
        sel = self._selection.normalized()
        mask_path = QPainterPath()
        mask_path.addRect(self.rect())
        if not sel.isNull() and sel.width() > 0 and sel.height() > 0:
            sel_path = QPainterPath()
            sel_path.addRect(sel)
            mask_path = mask_path.subtracted(sel_path)

        painter.fillPath(mask_path, QColor(0, 0, 0, 115))

        # 3. Top hint bar on the active screen when idle
        if self._mode == "idle" and self._cursor_inside:
            self._draw_top_hint(painter)

        # 4. Selection border and 8 resize handles (crisp blueprint rectangle)
        if not sel.isNull() and sel.width() > 0 and sel.height() > 0:
            painter.setPen(QPen(QColor(ACCENT_BLUE), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(sel)

            if self._mode in ("confirming", "moving", "resizing"):
                painter.setPen(QPen(QColor(ACCENT_BLUE), 1))
                painter.setBrush(QColor(PAPER_CARD))
                for hrect in self._handle_rects().values():
                    painter.drawRect(hrect)

        # 5. Real-time magnifier lens on the screen currently under cursor
        if self._cursor_inside and self._mode in ("idle", "drawing", "resizing"):
            self._draw_magnifier(painter, self._cursor_pos)

        painter.end()

    def _draw_top_hint(self, painter: QPainter) -> None:
        hint = "拖拽框选 PPT 播放区域  ·  方向键 1px 微调光标  ·  滚轮调放大倍率  ·  Esc / 右键取消"
        font = QFont("Microsoft YaHei UI", 10)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(hint) + 34
        th = fm.height() + 18
        x = (self.width() - tw) // 2
        y = 20

        # Soft rectangular shadow under paper hint bar
        painter.fillRect(x + 3, y + 5, tw, th, QColor(30, 26, 20, 42))
        painter.fillRect(x + 1, y + 2, tw, th, QColor(30, 26, 20, 28))

        painter.setPen(QPen(QColor(BORDER_STRONG), 1))
        painter.setBrush(QColor(253, 252, 250, 246))
        painter.drawRect(x, y, tw, th)
        painter.setPen(QColor(INK_PRIMARY))
        painter.drawText(QRect(x, y, tw, th), Qt.AlignmentFlag.AlignCenter, hint)

    def _draw_magnifier(self, painter: QPainter, cursor_pt: QPoint) -> None:
        lens_size = 150
        info_h = 48
        total_w = lens_size
        total_h = lens_size + info_h
        offset = 22

        mx = cursor_pt.x() + offset
        my = cursor_pt.y() + offset
        if mx + total_w > self.width() - 8:
            mx = cursor_pt.x() - offset - total_w
        if my + total_h > self.height() - 8:
            my = cursor_pt.y() - offset - total_h
        mx = max(8, mx)
        my = max(8, my)

        # Soft layered architectural shadow behind magnifier card
        painter.fillRect(mx + 4, my + 6, total_w, total_h, QColor(28, 24, 20, 46))
        painter.fillRect(mx + 2, my + 3, total_w, total_h, QColor(28, 24, 20, 30))

        px, py = self._local_to_phys_point(cursor_pt)
        src_span = max(11, lens_size // self._zoom)
        if src_span % 2 == 0:
            src_span += 1
        half_span = src_span // 2

        crop = QImage(src_span, src_span, QImage.Format.Format_RGB888)
        crop.fill(QColor(246, 244, 239))
        src_x = px - half_span
        src_y = py - half_span
        cp = QPainter(crop)
        cp.drawImage(
            max(0, -src_x),
            max(0, -src_y),
            self._bg_image,
            max(0, src_x),
            max(0, src_y),
            src_span,
            src_span,
        )
        cp.end()

        lens_rect = QRect(mx, my, lens_size, lens_size)
        painter.drawImage(lens_rect, crop)

        if self._zoom >= 6:
            step = lens_size / src_span
            painter.setPen(QPen(QColor(30, 29, 27, 28), 1))
            for i in range(1, src_span):
                gx = int(round(mx + i * step))
                gy = int(round(my + i * step))
                painter.drawLine(gx, my, gx, my + lens_size)
                painter.drawLine(mx, gy, mx + lens_size, gy)

        cx = mx + lens_size // 2
        cy = my + lens_size // 2
        painter.setPen(QPen(QColor(43, 91, 132, 220), 1))
        painter.drawLine(mx, cy, mx + lens_size, cy)
        painter.drawLine(cx, my, cx, my + lens_size)

        cell = max(3, int(round(lens_size / src_span)))
        painter.setPen(QPen(QColor(ACCENT_RED), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(cx - cell // 2, cy - cell // 2, cell, cell)

        # Crisp paper-card frame around lens
        painter.setPen(QPen(QColor(BORDER_STRONG), 2))
        painter.drawRect(lens_rect)

        # Near-white paper info footer underneath magnifier
        info_rect = QRect(mx, my + lens_size, total_w, info_h)
        painter.fillRect(info_rect, QColor(253, 252, 250, 248))
        painter.setPen(QPen(QColor(BORDER_STRONG), 1))
        painter.drawRect(info_rect)

        pixel_color = self._bg_image.pixelColor(px, py)
        hex_str = pixel_color.name().upper()

        font = QFont("Consolas", 8)
        painter.setFont(font)
        painter.setPen(QColor(INK_PRIMARY))

        abs_x = self._phys_origin[0] + px
        abs_y = self._phys_origin[1] + py
        if not self._selection.isNull() and self._selection.width() > 0:
            _, _, sw, sh = self._selection_to_physical_rect()
            line1 = f"({abs_x},{abs_y})  {sw}×{sh}"
        else:
            line1 = f"POS ({abs_x}, {abs_y})  {self._zoom}x"

        painter.drawText(
            QRect(mx + 7, my + lens_size + 5, total_w - 14, 18),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            line1,
        )

        swatch_rect = QRect(mx + 8, my + lens_size + 27, 12, 12)
        painter.fillRect(swatch_rect, pixel_color)
        painter.setPen(QPen(QColor(BORDER_HAIRLINE), 1))
        painter.drawRect(swatch_rect)

        painter.setPen(QColor(INK_SECONDARY))
        painter.drawText(
            QRect(mx + 25, my + lens_size + 24, total_w - 30, 18),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"{hex_str}  [{self._zoom}x]",
        )


class RegionSelectorOverlay(QObject):
    """Coordinates per-screen selector overlays across all connected monitors."""

    region_confirmed = Signal(QRect, tuple)
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._overlays: list[SingleScreenSelectorOverlay] = []
        self._closed = False

        screens = QGuiApplication.screens()
        with mss.MSS() as sct:
            physical_monitors = sct.monitors[1:]  # skip index 0 (virtual bounding box)
            for screen in screens:
                mon = _match_mss_monitor(screen, physical_monitors)
                raw = sct.grab(mon)
                rgb = np.ascontiguousarray(np.asarray(raw, dtype=np.uint8)[:, :, 2::-1])
                h, w, _ = rgb.shape
                qimg = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()

                ov = SingleScreenSelectorOverlay(screen, mon, qimg)
                ov.selection_started.connect(self._on_selection_started)
                ov.region_confirmed.connect(self._on_confirmed)
                ov.cancelled.connect(self._on_cancelled)
                self._overlays.append(ov)

    def show(self) -> None:
        cursor_pos = QCursor.pos()
        active_overlay: SingleScreenSelectorOverlay | None = None
        for ov in self._overlays:
            ov.show()
            if ov.geometry().contains(cursor_pos):
                active_overlay = ov
        if active_overlay is None and self._overlays:
            active_overlay = self._overlays[0]
        if active_overlay is not None:
            active_overlay.activateWindow()
            active_overlay.raise_()
            active_overlay.setFocus()

    def activateWindow(self) -> None:  # noqa: N802
        pass

    def raise_(self) -> None:
        pass

    def _close_all(self) -> None:
        if self._closed:
            return
        self._closed = True
        for ov in self._overlays:
            ov.hide()
            ov.close()
        self._overlays.clear()

    def _on_selection_started(self, active_ov: SingleScreenSelectorOverlay) -> None:
        for ov in self._overlays:
            if ov is not active_ov:
                ov.reset_selection()

    def _on_confirmed(self, logical_rect: QRect, physical_rect: tuple[int, int, int, int]) -> None:
        self._close_all()
        self.region_confirmed.emit(logical_rect, physical_rect)

    def _on_cancelled(self) -> None:
        self._close_all()
        self.cancelled.emit()
