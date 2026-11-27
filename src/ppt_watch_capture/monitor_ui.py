"""Click-through monitoring border overlay and near-white paper floating control bar."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .theme import (
    ACCENT_GREEN,
    ACCENT_INK,
    ACCENT_INK_HOVER,
    ACCENT_RED,
    ACCENT_RED_HOVER,
    BORDER_HAIRLINE,
    BORDER_STRONG,
    INK_PRIMARY,
    INK_SECONDARY,
    PAPER_CARD,
    PAPER_SUBTLE,
    apply_card_shadow,
    paint_paper_background,
)
from .win_utils import set_window_click_through


BORDER_THICKNESS = 2
BORDER_OUTSET = 4  # Drawn outside the capture area so 0px of border enters screenshots


class MonitorBorderOverlay(QWidget):
    """Click-through frameless dashed rectangle surrounding the monitored region."""

    def __init__(self, logical_capture_rect: QRect) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        outer_rect = logical_capture_rect.adjusted(
            -BORDER_OUTSET, -BORDER_OUTSET, BORDER_OUTSET, BORDER_OUTSET
        )
        self.setGeometry(outer_rect)

        self._border_color = QColor(ACCENT_GREEN)
        self._flashing = False
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._end_flash)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        set_window_click_through(int(self.winId()), True)

    def set_status_color(self, color_hex: str) -> None:
        self._border_color = QColor(color_hex)
        if not self._flashing:
            self.update()

    def flash_capture(self) -> None:
        """Briefly flash bright ink-blue to give non-intrusive visual capture feedback."""
        self._flashing = True
        self.update()
        self._flash_timer.start(220)

    def _end_flash(self) -> None:
        self._flashing = False
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        color = QColor("#2B5B84") if self._flashing else self._border_color
        width = 3 if self._flashing else BORDER_THICKNESS
        style = Qt.PenStyle.SolidLine if self._flashing else Qt.PenStyle.DashLine

        pen = QPen(color, width, style)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        half = width // 2 + 1
        painter.drawRect(half, half, self.width() - 2 * half - 1, self.height() - 2 * half - 1)
        painter.end()


class _PaperBarSurface(QWidget):
    """Rectangular paper-textured container for the floating mini control bar."""

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        paint_paper_background(self, painter)
        painter.setPen(QPen(QColor(BORDER_STRONG), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)
        painter.end()


class MiniControlBar(QWidget):
    """Compact, draggable near-white paper floating bar with soft drop shadow."""

    pause_toggled = Signal(bool)
    manual_capture_clicked = Signal()
    finish_clicked = Signal()

    def __init__(self, anchor_rect: QRect, mode: str = "page") -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._mode = mode
        self._paused = False
        self._drag_pos: QPoint | None = None

        container = _PaperBarSurface(self)
        container.setObjectName("MiniBarContainer")
        apply_card_shadow(container, blur_radius=20.0, y_offset=5.0, alpha=48)
        container.setStyleSheet(
            f"""
            QLabel {{
                background: transparent;
                color: {INK_PRIMARY};
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
            }}
            QLabel#CountBadge {{
                background-color: {PAPER_CARD};
                border: 1px solid {BORDER_HAIRLINE};
                border-radius: 2px;
                padding: 2px 8px;
                font-size: 13px;
                font-weight: 700;
                color: {ACCENT_INK};
            }}
            QLabel#StatusText {{
                font-size: 12px;
                color: {INK_SECONDARY};
            }}
            QLabel#ThumbPreview {{
                background-color: {PAPER_CARD};
                border: 1px solid {BORDER_STRONG};
                border-radius: 2px;
                color: {INK_SECONDARY};
                font-size: 11px;
            }}
            QPushButton {{
                border-radius: 2px;
                padding: 6px 11px;
                font-size: 12px;
                font-weight: 600;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
            }}
            QPushButton#PauseBtn {{
                background-color: {PAPER_CARD};
                color: {INK_PRIMARY};
                border: 1px solid {BORDER_STRONG};
            }}
            QPushButton#PauseBtn:hover {{
                background-color: {PAPER_SUBTLE};
            }}
            QPushButton#SnapBtn {{
                background-color: {ACCENT_INK};
                color: {PAPER_CARD};
                border: 1px solid {ACCENT_INK};
            }}
            QPushButton#SnapBtn:hover {{
                background-color: {ACCENT_INK_HOVER};
            }}
            QPushButton#FinishBtn {{
                background-color: {ACCENT_RED};
                color: {PAPER_CARD};
                border: 1px solid {ACCENT_RED};
            }}
            QPushButton#FinishBtn:hover {{
                background-color: {ACCENT_RED_HOVER};
            }}
            """
        )

        # Leave breathing room around the card so the drop shadow renders cleanly
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 16)
        outer.addWidget(container)

        layout = QHBoxLayout(container)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(10)

        status_col = QVBoxLayout()
        status_col.setSpacing(3)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self._dot_label = QLabel("■")
        self._dot_label.setStyleSheet(f"color: {ACCENT_GREEN}; font-size: 11px;")
        top_row.addWidget(self._dot_label)

        self._count_label = QLabel("已截 0 张" if self._mode == "page" else "总高 0 px")
        self._count_label.setObjectName("CountBadge")
        top_row.addWidget(self._count_label)
        top_row.addStretch()
        status_col.addLayout(top_row)

        self._status_label = QLabel(
            "监控中，等待画面变化" if self._mode == "page" else "滚动拼接监控中..."
        )
        self._status_label.setObjectName("StatusText")
        self._status_label.setMinimumWidth(180)
        status_col.addWidget(self._status_label)
        layout.addLayout(status_col)

        self._thumb_label = QLabel("暂无")
        self._thumb_label.setObjectName("ThumbPreview")
        self._thumb_label.setFixedSize(72, 44)
        self._thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._thumb_label)

        self._pause_btn = QPushButton("暂停 (F8)")
        self._pause_btn.setObjectName("PauseBtn")
        self._pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pause_btn.clicked.connect(self.toggle_pause)
        layout.addWidget(self._pause_btn)

        self._snap_btn = QPushButton("补截 (F7)")
        self._snap_btn.setObjectName("SnapBtn")
        self._snap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._snap_btn.clicked.connect(self.manual_capture_clicked.emit)
        self._snap_btn.setVisible(self._mode == "page")
        layout.addWidget(self._snap_btn)

        self._finish_btn = QPushButton("完成截取 (F9)" if self._mode == "page" else "完成拼接 (F9)")
        self._finish_btn.setObjectName("FinishBtn")
        self._finish_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._finish_btn.clicked.connect(self.finish_clicked.emit)
        layout.addWidget(self._finish_btn)

        self.adjustSize()
        self._place_near_rect(anchor_rect)

    def _place_near_rect(self, rect: QRect) -> None:
        screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x = max(avail.left() + 8, min(avail.right() - self.width() - 8, rect.left() - 14))
        if rect.bottom() + 8 + self.height() <= avail.bottom():
            y = rect.bottom() + 8
        elif rect.top() - 8 - self.height() >= avail.top():
            y = rect.top() - 8 - self.height()
        else:
            y = avail.top() + 12
        self.move(x, y)

    def toggle_pause(self) -> None:
        self._paused = not self._paused
        self._pause_btn.setText("继续 (F8)" if self._paused else "暂停 (F8)")
        self.pause_toggled.emit(self._paused)

    def update_status(self, text: str, color_hex: str) -> None:
        self._status_label.setText(text)
        self._dot_label.setStyleSheet(f"color: {color_hex}; font-size: 11px;")

    def update_capture(self, count: int, thumb_qimg: QImage) -> None:
        self._count_label.setText(f"已截 {count} 张")
        pix = QPixmap.fromImage(thumb_qimg).scaled(
            self._thumb_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._thumb_label.setPixmap(pix)

    def update_scroll_progress(self, total_height: int, stitch_count: int, thumb_qimg: QImage) -> None:
        self._count_label.setText(f"{total_height} px · {stitch_count} 段")
        pix = QPixmap.fromImage(thumb_qimg).scaled(
            self._thumb_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._thumb_label.setPixmap(pix)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_pos = None
