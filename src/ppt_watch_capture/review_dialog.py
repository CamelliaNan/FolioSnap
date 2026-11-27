"""Post-capture review gallery in near-white paper & architectural rectangle theme."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSizeGrip,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .theme import (
    ACCENT_BLUE,
    BORDER_HAIRLINE,
    COMMON_PAPER_QSS,
    INK_PRIMARY,
    INK_SECONDARY,
    PAPER_CARD,
    PAPER_SUBTLE,
    PaperCard,
    PaperTitleBar,
    PaperWindowShell,
)


def export_images_to_pdf(image_paths: list[Path], output_pdf: Path) -> None:
    """Merge a sequence of image files into a single multi-page PDF via Pillow."""
    if not image_paths:
        raise ValueError("没有可导出的图片")

    rgb_images: list[Image.Image] = []
    try:
        for p in image_paths:
            with Image.open(p) as im:
                rgb_images.append(im.convert("RGB"))
        first, rest = rgb_images[0], rgb_images[1:]
        output_pdf.parent.mkdir(parents=True, exist_ok=True)
        first.save(
            output_pdf,
            format="PDF",
            resolution=150.0,
            save_all=True,
            append_images=rest,
        )
    finally:
        for im in rgb_images:
            im.close()


def renumber_and_cleanup(
    session_dir: Path,
    kept_paths: list[Path],
    deleted_paths: list[Path],
    prefix: str,
    renumber: bool = True,
) -> list[Path]:
    """Delete removed slides and optionally renumber remaining files consecutively."""
    for p in deleted_paths:
        try:
            if p.exists():
                p.unlink()
        except OSError:
            pass

    if not renumber or not kept_paths:
        return kept_paths

    temp_pairs: list[tuple[Path, str]] = []
    for idx, src in enumerate(kept_paths, start=1):
        if not src.exists():
            continue
        ext = src.suffix.lower() or ".png"
        tmp = session_dir / f".__tmp_renumber_{idx:04d}{ext}"
        src.rename(tmp)
        temp_pairs.append((tmp, ext))

    final_paths: list[Path] = []
    for idx, (tmp, ext) in enumerate(temp_pairs, start=1):
        dst = session_dir / f"{prefix}{idx:03d}{ext}"
        tmp.rename(dst)
        final_paths.append(dst)

    return final_paths


class ReviewDialog(QDialog):
    """Gallery dialog shown after finishing capture for final review and confirmation."""

    def __init__(
        self,
        session_dir: Path,
        image_paths: list[Path],
        filename_prefix: str = "slide_",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("素拓 · 截取结果复核")
        self.resize(1100, 720)
        self._session_dir = session_dir
        self._prefix = filename_prefix
        self._kept_paths: list[Path] = [p for p in image_paths if p.exists()]
        self._deleted_stack: list[tuple[int, Path]] = []
        self._finalized = False

        self._setup_ui()
        self._populate_list()

    def _setup_ui(self) -> None:
        self.setStyleSheet(
            COMMON_PAPER_QSS
            + f"""
            QListWidget {{
                background-color: {PAPER_CARD};
                border: none;
                padding: 8px;
                color: {INK_PRIMARY};
                outline: none;
            }}
            QListWidget::item {{
                padding: 6px;
                border: 1px solid transparent;
                border-radius: 2px;
            }}
            QListWidget::item:hover {{
                background-color: {PAPER_SUBTLE};
                border: 1px solid {BORDER_HAIRLINE};
            }}
            QListWidget::item:selected {{
                background-color: #E5EDF5;
                border: 1px solid {ACCENT_BLUE};
                color: {INK_PRIMARY};
            }}
            QLabel#PreviewPane {{
                background-color: {PAPER_SUBTLE};
                border: 1px solid {BORDER_HAIRLINE};
                border-radius: 2px;
                color: {INK_SECONDARY};
            }}
            QSplitter::handle {{
                background: transparent;
                width: 12px;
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
            subtitle="FolioSnap · 截取结果复核与导出",
            show_minimize=False,
            show_maximize=True,
        )
        shell_lay.addWidget(title_bar)

        body = QWidget()
        shell_lay.addWidget(body, stretch=1)
        root = QVBoxLayout(body)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # Header bar
        header = QHBoxLayout()
        self._summary_label = QLabel()
        self._summary_label.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {INK_PRIMARY};"
        )
        header.addWidget(self._summary_label)
        header.addStretch()

        self._dir_label = QLabel(f"目录：{self._session_dir}")
        self._dir_label.setStyleSheet(f"color: {INK_SECONDARY}; font-size: 12px;")
        header.addWidget(self._dir_label)
        root.addLayout(header)

        # Main splitter with two elevated paper cards
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_card = PaperCard(blur_radius=18.0, y_offset=4.0, shadow_alpha=24)
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(6, 6, 6, 6)

        self._list_widget = QListWidget()
        self._list_widget.setViewMode(QListWidget.ViewMode.IconMode)
        self._list_widget.setIconSize(QSize(176, 110))
        self._list_widget.setGridSize(QSize(196, 145))
        self._list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list_widget.setMovement(QListWidget.Movement.Static)
        self._list_widget.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._list_widget.currentItemChanged.connect(self._on_selection_changed)
        left_lay.addWidget(self._list_widget)
        splitter.addWidget(left_card)

        right_card = PaperCard(blur_radius=18.0, y_offset=4.0, shadow_alpha=24)
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(12, 12, 12, 12)

        self._preview_label = QLabel("点击左侧缩略图查看大图预览")
        self._preview_label.setObjectName("PreviewPane")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setMinimumWidth(380)
        right_lay.addWidget(self._preview_label)
        splitter.addWidget(right_card)

        splitter.setSizes([540, 490])
        root.addWidget(splitter, stretch=1)

        # Elevated bottom action bar card
        bottom_card = PaperCard(blur_radius=14.0, y_offset=3.0, shadow_alpha=22)
        bottom = QHBoxLayout(bottom_card)
        bottom.setContentsMargins(14, 10, 14, 10)
        bottom.setSpacing(10)

        self._delete_btn = QPushButton("删除选中废片 (Del)")
        self._delete_btn.setObjectName("DangerBtn")
        self._delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._delete_btn.clicked.connect(self._delete_selected)
        bottom.addWidget(self._delete_btn)

        self._undo_btn = QPushButton("撤销删除")
        self._undo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._undo_btn.clicked.connect(self._undo_delete)
        bottom.addWidget(self._undo_btn)

        self._renumber_cb = QCheckBox("确认时自动连续编号 (001, 002...)")
        self._renumber_cb.setChecked(True)
        bottom.addWidget(self._renumber_cb)

        bottom.addStretch()

        self._open_dir_btn = QPushButton("打开文件夹")
        self._open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_dir_btn.clicked.connect(self._open_folder)
        bottom.addWidget(self._open_dir_btn)

        self._pdf_btn = QPushButton("一键导出 PDF")
        self._pdf_btn.setObjectName("PdfBtn")
        self._pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pdf_btn.clicked.connect(self._export_pdf)
        bottom.addWidget(self._pdf_btn)

        self._confirm_btn = QPushButton("确认完成")
        self._confirm_btn.setObjectName("PrimaryBtn")
        self._confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._confirm_btn.clicked.connect(self._confirm_finish)
        bottom.addWidget(self._confirm_btn)

        bottom.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        root.addWidget(bottom_card)

        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, activated=self._delete_selected)

    def _populate_list(self) -> None:
        self._list_widget.clear()
        for idx, path in enumerate(self._kept_paths, start=1):
            pix = QPixmap(str(path))
            icon = QIcon(
                pix.scaled(
                    176,
                    110,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            item = QListWidgetItem(icon, f"#{idx:03d}  {path.name}")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self._list_widget.addItem(item)

        self._update_summary()
        if self._list_widget.count() > 0:
            self._list_widget.setCurrentRow(0)
        else:
            self._preview_label.setPixmap(QPixmap())
            self._preview_label.setText("当前没有保留的截图")

    def _update_summary(self) -> None:
        kept = len(self._kept_paths)
        removed = len(self._deleted_stack)
        self._summary_label.setText(f"共保留 {kept} 张截图（待清理废片 {removed} 张）")
        self._undo_btn.setEnabled(removed > 0)
        self._pdf_btn.setEnabled(kept > 0)

    def _on_selection_changed(self, current: QListWidgetItem | None, _prev) -> None:
        if current is None:
            return
        path_str = current.data(Qt.ItemDataRole.UserRole)
        pix = QPixmap(path_str)
        if pix.isNull():
            self._preview_label.setText("无法加载预览图")
            return
        scaled = pix.scaled(
            self._preview_label.size() - QSize(20, 20),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._preview_label.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._on_selection_changed(self._list_widget.currentItem(), None)

    def _delete_selected(self) -> None:
        selected = self._list_widget.selectedItems()
        if not selected:
            return
        rows = sorted((self._list_widget.row(item) for item in selected), reverse=True)
        for row in rows:
            path = self._kept_paths.pop(row)
            self._deleted_stack.append((row, path))
        self._populate_list()

    def _undo_delete(self) -> None:
        if not self._deleted_stack:
            return
        row, path = self._deleted_stack.pop()
        insert_pos = max(0, min(len(self._kept_paths), row))
        self._kept_paths.insert(insert_pos, path)
        self._populate_list()

    def _apply_final_files(self) -> None:
        if self._finalized:
            return
        deleted_paths = [p for _, p in self._deleted_stack]
        self._kept_paths = renumber_and_cleanup(
            session_dir=self._session_dir,
            kept_paths=self._kept_paths,
            deleted_paths=deleted_paths,
            prefix=self._prefix,
            renumber=self._renumber_cb.isChecked(),
        )
        self._deleted_stack.clear()
        self._finalized = True

    def _export_pdf(self) -> None:
        if not self._kept_paths:
            return
        default_pdf = self._session_dir / f"{self._session_dir.name}.pdf"
        out_path_str, _ = QFileDialog.getSaveFileName(
            self,
            "导出 PPT 截图为 PDF",
            str(default_pdf),
            "PDF 文件 (*.pdf)",
        )
        if not out_path_str:
            return
        try:
            export_images_to_pdf(self._kept_paths, Path(out_path_str))
            QMessageBox.information(
                self,
                "导出成功",
                f"已成功将 {len(self._kept_paths)} 张截图合并导出至：\n{out_path_str}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", f"导出 PDF 时出错：\n{exc}")

    def _open_folder(self) -> None:
        if self._session_dir.exists():
            os.startfile(str(self._session_dir))  # type: ignore[attr-defined]

    def _confirm_finish(self) -> None:
        self._apply_final_files()
        self.accept()
