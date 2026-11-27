"""Post-capture review dialog for stitched scrolling long images with smart PDF export."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)

from .stitcher import export_stitched_smart_pdf
from .theme import (
    COMMON_PAPER_QSS,
    INK_PRIMARY,
    INK_SECONDARY,
    PAPER_CARD,
    PAPER_SUBTLE,
    PaperCard,
    PaperTitleBar,
    PaperWindowShell,
)


class ScrollReviewDialog(QDialog):
    """Scrollable preview dialog for stitched long images with smart seam-finding PDF export."""

    def __init__(
        self,
        session_dir: Path,
        stitched_path: Path,
        stitch_count: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("素拓 · 滚动长图复核")
        self.resize(1020, 740)
        self._session_dir = session_dir
        self._stitched_path = stitched_path
        self._stitch_count = stitch_count
        self._full_pixmap = QPixmap(str(stitched_path))

        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet(
            COMMON_PAPER_QSS
            + f"""
            QScrollArea {{
                background-color: {PAPER_SUBTLE};
                border: none;
            }}
            QWidget#ScrollContent {{
                background-color: {PAPER_SUBTLE};
            }}
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 20)

        shell = PaperWindowShell()
        outer.addWidget(shell)

        shell_lay = QVBoxLayout(shell)
        shell_lay.setContentsMargins(0, 0, 0, 0)
        shell_lay.setSpacing(0)

        title_bar = PaperTitleBar(
            self,
            title="素拓",
            subtitle="FolioSnap · 滚动长图复核与智能分页",
            show_minimize=False,
            show_maximize=True,
        )
        shell_lay.addWidget(title_bar)

        body = QWidget()
        shell_lay.addWidget(body, stretch=1)
        root = QVBoxLayout(body)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # Header
        w = self._full_pixmap.width()
        h = self._full_pixmap.height()
        est_pages = max(1, round(h / max(1.0, w * 1.414)))

        header = QHBoxLayout()
        summary = QLabel(
            f"长图拼接完成：{w} × {h} px（共 {self._stitch_count} 段，约 {est_pages} 页 A4）"
        )
        summary.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {INK_PRIMARY};")
        header.addWidget(summary)
        header.addStretch()

        dir_lbl = QLabel(f"文件：{self._stitched_path.name}")
        dir_lbl.setStyleSheet(f"font-size: 12px; color: {INK_SECONDARY};")
        header.addWidget(dir_lbl)
        root.addLayout(header)

        # Elevated scrollable long-image preview card
        preview_card = PaperCard(blur_radius=18.0, y_offset=4.0, shadow_alpha=24)
        card_lay = QVBoxLayout(preview_card)
        card_lay.setContentsMargins(10, 10, 10, 10)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        content = QWidget()
        content.setObjectName("ScrollContent")
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(12, 12, 12, 12)
        content_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self._img_label = QLabel()
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setStyleSheet(f"background-color: {PAPER_CARD};")
        content_lay.addWidget(self._img_label)

        self._scroll_area.setWidget(content)
        card_lay.addWidget(self._scroll_area)
        root.addWidget(preview_card, stretch=1)

        # Bottom action card
        bottom_card = PaperCard(blur_radius=14.0, y_offset=3.0, shadow_alpha=22)
        bottom = QHBoxLayout(bottom_card)
        bottom.setContentsMargins(14, 10, 14, 10)
        bottom.setSpacing(10)

        tip = QLabel("已保存完整长图；「智能分页 PDF」会自动寻找空白行切分，避免截断文字")
        tip.setStyleSheet(f"font-size: 12px; color: {INK_SECONDARY};")
        bottom.addWidget(tip)
        bottom.addStretch()

        open_btn = QPushButton("打开文件夹")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(self._open_folder)
        bottom.addWidget(open_btn)

        pdf_btn = QPushButton("智能分页导出 PDF")
        pdf_btn.setObjectName("PdfBtn")
        pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pdf_btn.clicked.connect(self._export_smart_pdf)
        bottom.addWidget(pdf_btn)

        confirm_btn = QPushButton("确认完成")
        confirm_btn.setObjectName("PrimaryBtn")
        confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm_btn.clicked.connect(self.accept)
        bottom.addWidget(confirm_btn)

        bottom.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        root.addWidget(bottom_card)
        self._refresh_scaled_preview()

    def _refresh_scaled_preview(self) -> None:
        if self._full_pixmap.isNull():
            self._img_label.setText("无法加载拼接长图")
            return
        avail_w = max(320, self._scroll_area.viewport().width() - 40)
        if self._full_pixmap.width() > avail_w:
            scaled = self._full_pixmap.scaledToWidth(
                avail_w, Qt.TransformationMode.SmoothTransformation
            )
            self._img_label.setPixmap(scaled)
        else:
            self._img_label.setPixmap(self._full_pixmap)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_scaled_preview()

    def _export_smart_pdf(self) -> None:
        default_pdf = self._session_dir / f"{self._session_dir.name}_smart.pdf"
        out_path_str, _ = QFileDialog.getSaveFileName(
            self,
            "智能分页导出 PDF",
            str(default_pdf),
            "PDF 文件 (*.pdf)",
        )
        if not out_path_str:
            return
        try:
            page_count = export_stitched_smart_pdf(self._stitched_path, Path(out_path_str))
            QMessageBox.information(
                self,
                "导出成功",
                f"已自动按空白行智能切分为 {page_count} 页 PDF：\n{out_path_str}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", f"导出 PDF 时出错：\n{exc}")

    def _open_folder(self) -> None:
        if self._session_dir.exists():
            os.startfile(str(self._session_dir))  # type: ignore[attr-defined]
