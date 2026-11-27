"""Near-white paper texture, crisp architectural rectangle styling, and soft drop shadows."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

# ---------------------------------------------------------------------------
# Editorial Paper & Ink Palette
# ---------------------------------------------------------------------------
PAPER_BG = "#F6F4EF"          # Warm near-white cotton paper canvas
PAPER_CARD = "#FDFCFA"        # Elevated crisp paper card
PAPER_SUBTLE = "#F0EDE6"      # Soft recessed surface (inputs / badges)
BORDER_HAIRLINE = "#E2DCD2"   # Subtle architectural border
BORDER_STRONG = "#CCC5B9"     # Stronger input / hover border

INK_PRIMARY = "#1E1D1B"       # Deep charcoal ink
INK_SECONDARY = "#5E5A53"     # Warm stone gray
INK_MUTED = "#8A847A"         # Caption / shortcut hint

ACCENT_INK = "#243B55"        # Primary deep slate-indigo ink
ACCENT_INK_HOVER = "#1A2C42"
ACCENT_BLUE = "#2B5B84"       # Blueprint / selection blue
ACCENT_GREEN = "#2D6A4F"      # Confirm / monitoring active
ACCENT_GREEN_HOVER = "#23553F"
ACCENT_RED = "#B83B3B"        # Finish / delete vermilion seal
ACCENT_RED_HOVER = "#992D2D"
ACCENT_AMBER = "#B7791F"      # Waiting stability

_PAPER_TILE_CACHE: QPixmap | None = None


def get_paper_texture_pixmap() -> QPixmap:
    """Generate and cache a 256x256 seamless near-white uncoated paper texture tile."""
    global _PAPER_TILE_CACHE
    if _PAPER_TILE_CACHE is not None:
        return _PAPER_TILE_CACHE

    size = 256
    rng = np.random.default_rng(2026)

    # Base warm near-white paper RGB (#F6F4EF -> 246, 244, 239)
    base = np.zeros((size, size, 3), dtype=np.float32)
    base[:, :, 0] = 246.0
    base[:, :, 1] = 244.0
    base[:, :, 2] = 239.0

    # Fine cotton-paper grain
    grain = rng.normal(0.0, 2.2, size=(size, size, 1)).astype(np.float32)
    base += grain

    # Subtle laid-paper horizontal micro-fibers (very low contrast for tactile feel)
    y_idx = np.arange(size)[:, None]
    laid = np.where((y_idx % 4) == 0, -1.2, 0.3).astype(np.float32)[:, :, None]
    base += laid

    # Sparse organic fiber specks (tiny warm/cool flecks)
    flecks = rng.random((size, size))
    warm_mask = flecks > 0.992
    cool_mask = flecks < 0.006
    base[warm_mask] -= np.array([6.0, 8.0, 12.0], dtype=np.float32)
    base[cool_mask] += np.array([3.0, 3.0, 4.0], dtype=np.float32)

    arr = np.clip(base, 0, 255).astype(np.uint8)
    arr = np.ascontiguousarray(arr)
    qimg = QImage(arr.data, size, size, size * 3, QImage.Format.Format_RGB888).copy()
    _PAPER_TILE_CACHE = QPixmap.fromImage(qimg)
    return _PAPER_TILE_CACHE


def paint_paper_background(widget: QWidget, painter: QPainter) -> None:
    """Tile the near-white paper texture cleanly across a widget's rect."""
    tile = get_paper_texture_pixmap()
    painter.drawTiledPixmap(widget.rect(), tile)


def apply_card_shadow(
    widget: QWidget,
    blur_radius: float = 18.0,
    y_offset: float = 4.0,
    alpha: int = 28,
) -> QGraphicsDropShadowEffect:
    """Attach a soft, warm architectural drop shadow to a rectangular card widget."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur_radius)
    shadow.setOffset(0.0, y_offset)
    shadow.setColor(QColor(35, 30, 24, alpha))
    widget.setGraphicsEffect(shadow)
    return shadow


class PaperCard(QFrame):
    """Crisp rectangular near-white card with hairline border and soft drop shadow."""

    def __init__(
        self,
        parent: QWidget | None = None,
        blur_radius: float = 18.0,
        y_offset: float = 4.0,
        shadow_alpha: int = 26,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("PaperCard")
        apply_card_shadow(self, blur_radius=blur_radius, y_offset=y_offset, alpha=shadow_alpha)


class PaperWindowShell(QWidget):
    """Frameless outer paper surface with 1px architectural border and ambient drop shadow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PaperWindowShell")
        apply_card_shadow(self, blur_radius=24.0, y_offset=6.0, alpha=58)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        paint_paper_background(self, painter)
        painter.setPen(QPen(QColor(BORDER_STRONG), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)
        painter.end()


class PaperTitleBar(QWidget):
    """Custom paper-styled window title bar replacing the native Windows chrome."""

    def __init__(
        self,
        window: QWidget,
        title: str,
        subtitle: str = "",
        show_minimize: bool = True,
        show_maximize: bool = False,
    ) -> None:
        super().__init__(window)
        self._window = window
        self._show_maximize = show_maximize
        self._drag_offset: QPoint | None = None
        self.setFixedHeight(44)

        self.setStyleSheet(
            f"""
            QLabel#BrandSeal {{
                background-color: {ACCENT_RED};
                color: {PAPER_CARD};
                border-radius: 2px;
                font-size: 11px;
                font-weight: 700;
            }}
            QLabel#WinTitle {{
                color: {INK_PRIMARY};
                font-size: 13px;
                font-weight: 700;
                letter-spacing: 0.4px;
            }}
            QLabel#WinSubTitle {{
                color: {INK_MUTED};
                font-size: 11px;
                font-weight: 500;
            }}
            QPushButton#WinCtrlBtn {{
                background-color: transparent;
                color: {INK_SECONDARY};
                border: 1px solid transparent;
                border-radius: 2px;
                padding: 0px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#WinCtrlBtn:hover {{
                background-color: {PAPER_SUBTLE};
                border: 1px solid {BORDER_HAIRLINE};
                color: {INK_PRIMARY};
            }}
            QPushButton#WinCloseBtn {{
                background-color: transparent;
                color: {INK_SECONDARY};
                border: 1px solid transparent;
                border-radius: 2px;
                padding: 0px;
                font-size: 15px;
                font-weight: 600;
            }}
            QPushButton#WinCloseBtn:hover {{
                background-color: {ACCENT_RED};
                border: 1px solid {ACCENT_RED};
                color: {PAPER_CARD};
            }}
            """
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 10, 0)
        layout.setSpacing(8)

        seal = QLabel("素")
        seal.setObjectName("BrandSeal")
        seal.setFixedSize(20, 20)
        seal.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(seal)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("WinTitle")
        layout.addWidget(title_lbl)

        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setObjectName("WinSubTitle")
            layout.addWidget(sub_lbl)

        layout.addStretch()

        if show_minimize:
            min_btn = QPushButton("—")
            min_btn.setObjectName("WinCtrlBtn")
            min_btn.setFixedSize(32, 26)
            min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            min_btn.setToolTip("最小化")
            min_btn.clicked.connect(window.showMinimized)
            layout.addWidget(min_btn)

        if show_maximize:
            self._max_btn = QPushButton("□")
            self._max_btn.setObjectName("WinCtrlBtn")
            self._max_btn.setFixedSize(32, 26)
            self._max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._max_btn.setToolTip("最大化 / 还原")
            self._max_btn.clicked.connect(self._toggle_maximize)
            layout.addWidget(self._max_btn)

        close_btn = QPushButton("×")
        close_btn.setObjectName("WinCloseBtn")
        close_btn.setFixedSize(32, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setToolTip("关闭")
        close_btn.clicked.connect(window.close)
        layout.addWidget(close_btn)

    def _toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(QPen(QColor(BORDER_HAIRLINE), 1))
        painter.drawLine(1, self.height() - 1, self.width() - 2, self.height() - 1)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._window.isMaximized():
                return
            self._drag_offset = (
                event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._show_maximize and event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()


COMMON_PAPER_QSS = f"""
QWidget {{
    color: {INK_PRIMARY};
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}}
QFrame#PaperCard {{
    background-color: {PAPER_CARD};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 2px;
}}
QLabel {{
    background: transparent;
    color: {INK_PRIMARY};
}}
QLabel#SectionTitle {{
    font-size: 12px;
    font-weight: 700;
    color: {INK_SECONDARY};
    letter-spacing: 0.5px;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: #FFFFFF;
    border: 1px solid {BORDER_STRONG};
    border-radius: 2px;
    padding: 5px 8px;
    color: {INK_PRIMARY};
    selection-background-color: {ACCENT_BLUE};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {ACCENT_BLUE};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background-color: {PAPER_CARD};
    border: 1px solid {BORDER_STRONG};
    color: {INK_PRIMARY};
    selection-background-color: {PAPER_SUBTLE};
    selection-color: {INK_PRIMARY};
}}
QCheckBox {{
    background: transparent;
    color: {INK_PRIMARY};
    spacing: 7px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid {BORDER_STRONG};
    border-radius: 2px;
    background-color: #FFFFFF;
}}
QCheckBox::indicator:checked {{
    background-color: {ACCENT_INK};
    border-color: {ACCENT_INK};
}}
QPushButton {{
    background-color: {PAPER_SUBTLE};
    color: {INK_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 2px;
    padding: 7px 13px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: #E7E2D8;
    border-color: #B8B0A2;
}}
QPushButton:pressed {{
    background-color: #DDD7CB;
}}
QPushButton:disabled {{
    background-color: #F3F1EC;
    color: #B0AAA0;
    border-color: #E6E1D8;
}}
QPushButton#StartSelectBtn {{
    background-color: {ACCENT_INK};
    color: {PAPER_CARD};
    border: 1px solid {ACCENT_INK};
    border-radius: 2px;
    font-size: 14px;
    font-weight: 700;
    padding: 13px 16px;
    letter-spacing: 0.5px;
}}
QPushButton#StartSelectBtn:hover {{
    background-color: {ACCENT_INK_HOVER};
}}
QPushButton#PrimaryBtn {{
    background-color: {ACCENT_GREEN};
    color: {PAPER_CARD};
    border: 1px solid {ACCENT_GREEN};
}}
QPushButton#PrimaryBtn:hover {{
    background-color: {ACCENT_GREEN_HOVER};
}}
QPushButton#PdfBtn {{
    background-color: {ACCENT_INK};
    color: {PAPER_CARD};
    border: 1px solid {ACCENT_INK};
}}
QPushButton#PdfBtn:hover {{
    background-color: {ACCENT_INK_HOVER};
}}
QPushButton#DangerBtn {{
    background-color: {ACCENT_RED};
    color: {PAPER_CARD};
    border: 1px solid {ACCENT_RED};
}}
QPushButton#DangerBtn:hover {{
    background-color: {ACCENT_RED_HOVER};
}}
"""
