"""Main preparation window orchestrating page-flip (PPT) and scrolling (manual/auto) modes."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .config import CaptureConfig
from .monitor_ui import MiniControlBar, MonitorBorderOverlay
from .review_dialog import ReviewDialog
from .scroll_review_dialog import ScrollReviewDialog
from .scroll_worker import ScrollCaptureWorker
from .selector import RegionSelectorOverlay
from .theme import (
    ACCENT_INK,
    BORDER_HAIRLINE,
    BORDER_STRONG,
    COMMON_PAPER_QSS,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    PAPER_CARD,
    PAPER_SUBTLE,
    PaperCard,
    PaperTitleBar,
    PaperWindowShell,
    apply_card_shadow,
)
from .win_utils import (
    GlobalHotkeyManager,
    MOD_CONTROL,
    MOD_SHIFT,
    VK_A,
    VK_F7,
    VK_F8,
    VK_F9,
)
from .worker import CaptureWorker


_SEGMENT_BTN_QSS = f"""
QPushButton#SegmentBtn {{
    background-color: {PAPER_SUBTLE};
    color: {INK_SECONDARY};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 2px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#SegmentBtn:hover {{
    background-color: #EAE5DC;
    color: {INK_PRIMARY};
}}
QPushButton#SegmentBtn:checked {{
    background-color: {ACCENT_INK};
    color: {PAPER_CARD};
    border: 1px solid {ACCENT_INK};
}}
QPushButton#SubSegmentBtn {{
    background-color: #FFFFFF;
    color: {INK_SECONDARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 2px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#SubSegmentBtn:hover {{
    background-color: {PAPER_SUBTLE};
    color: {INK_PRIMARY};
}}
QPushButton#SubSegmentBtn:checked {{
    background-color: #2B5B84;
    color: {PAPER_CARD};
    border: 1px solid #2B5B84;
}}
"""


class MainWindow(QMainWindow):
    """Startup & preparation window controlling region selection, monitoring, and review."""

    def __init__(self, hotkey_manager: GlobalHotkeyManager) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("素拓 · FolioSnap")
        self.setFixedWidth(556)

        self._config = CaptureConfig()
        self._hotkeys = hotkey_manager
        self._selector: RegionSelectorOverlay | None = None
        self._border_overlay: MonitorBorderOverlay | None = None
        self._mini_bar: MiniControlBar | None = None
        self._page_worker: CaptureWorker | None = None
        self._scroll_worker: ScrollCaptureWorker | None = None
        self._current_session_dir: Path | None = None
        self._last_session_dir: Path | None = None

        self._hk_select: int | None = None
        self._hk_snap: int | None = None
        self._hk_pause: int | None = None
        self._hk_finish: int | None = None

        self._setup_ui()
        self._register_global_hotkeys()

    @staticmethod
    def _make_divider() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(f"background-color: {BORDER_HAIRLINE}; border: none; max-height: 1px;")
        return line

    @property
    def _is_monitoring(self) -> bool:
        return self._page_worker is not None or self._scroll_worker is not None

    def _setup_ui(self) -> None:
        self.setStyleSheet(COMMON_PAPER_QSS + _SEGMENT_BTN_QSS)

        # Transparent wrapper providing clean breathing room for the outer paper shadow
        outer_host = QWidget()
        outer_host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer_lay = QVBoxLayout(outer_host)
        outer_lay.setContentsMargins(16, 12, 16, 20)
        self.setCentralWidget(outer_host)

        shell = PaperWindowShell()
        outer_lay.addWidget(shell)

        shell_lay = QVBoxLayout(shell)
        shell_lay.setContentsMargins(0, 0, 0, 0)
        shell_lay.setSpacing(0)

        # Custom frameless paper title bar
        title_bar = PaperTitleBar(
            self,
            title="素拓",
            subtitle="FolioSnap · 注视截取与长卷拼接",
            show_minimize=True,
            show_maximize=False,
        )
        shell_lay.addWidget(title_bar)

        body = QWidget()
        shell_lay.addWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # Card 0: Top-level Mode Switcher (翻页 vs 滚动)
        mode_card = PaperCard(blur_radius=14.0, y_offset=3.0, shadow_alpha=24)
        mode_lay = QHBoxLayout(mode_card)
        mode_lay.setContentsMargins(8, 8, 8, 8)
        mode_lay.setSpacing(8)

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)

        self._page_mode_btn = QPushButton("翻页模式（PPT 课件）")
        self._page_mode_btn.setObjectName("SegmentBtn")
        self._page_mode_btn.setCheckable(True)
        self._page_mode_btn.setChecked(True)
        self._page_mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._scroll_mode_btn = QPushButton("滚动模式（长文档 / 网页）")
        self._scroll_mode_btn.setObjectName("SegmentBtn")
        self._scroll_mode_btn.setCheckable(True)
        self._scroll_mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._mode_group.addButton(self._page_mode_btn, 0)
        self._mode_group.addButton(self._scroll_mode_btn, 1)
        self._mode_group.idClicked.connect(self._on_mode_switched)

        mode_lay.addWidget(self._page_mode_btn, stretch=1)
        mode_lay.addWidget(self._scroll_mode_btn, stretch=1)
        root.addWidget(mode_card)

        # Card 1: Output folder & format
        save_card = PaperCard()
        save_layout = QVBoxLayout(save_card)
        save_layout.setContentsMargins(16, 13, 16, 13)
        save_layout.setSpacing(9)

        save_title = QLabel("保存设置")
        save_title.setObjectName("SectionTitle")
        save_layout.addWidget(save_title)
        save_layout.addWidget(self._make_divider())

        save_form = QFormLayout()
        save_form.setSpacing(8)
        save_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self._dir_edit = QLineEdit(str(self._config.output_dir))
        browse_btn = QPushButton("选择目录")
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(self._choose_output_dir)
        dir_row.addWidget(self._dir_edit, stretch=1)
        dir_row.addWidget(browse_btn)
        save_form.addRow("保存路径", dir_row)

        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(8)
        self._fmt_combo = QComboBox()
        self._fmt_combo.addItems(["PNG（无损推荐）", "JPEG（体积更小）"])
        self._prefix_edit = QLineEdit(self._config.filename_prefix)
        self._prefix_edit.setMaximumWidth(116)
        fmt_row.addWidget(self._fmt_combo, stretch=1)
        prefix_lbl = QLabel("前缀")
        prefix_lbl.setStyleSheet(f"color: {INK_SECONDARY};")
        fmt_row.addWidget(prefix_lbl)
        fmt_row.addWidget(self._prefix_edit)
        save_form.addRow("图片格式", fmt_row)

        save_layout.addLayout(save_form)
        root.addWidget(save_card)

        # Card 2: Stacked mode-specific settings (Page vs Scroll)
        self._settings_stack = QStackedWidget()
        self._settings_stack.addWidget(self._build_page_settings_card())
        self._settings_stack.addWidget(self._build_scroll_settings_card())
        root.addWidget(self._settings_stack)

        # Primary CTA button with architectural shadow
        self._select_btn = QPushButton("框选监控区域  (Ctrl+Shift+A)")
        self._select_btn.setObjectName("StartSelectBtn")
        self._select_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._select_btn.clicked.connect(self.start_region_selection)
        apply_card_shadow(self._select_btn, blur_radius=16.0, y_offset=4.0, alpha=42)
        root.addWidget(self._select_btn)

        # Footer shortcuts hint & last session button
        footer = QHBoxLayout()
        self._hint_label = QLabel("快捷键：F7 补截  ·  F8 暂停/继续  ·  F9 完成截取")
        self._hint_label.setStyleSheet(f"font-size: 11px; color: {INK_MUTED};")
        footer.addWidget(self._hint_label)
        footer.addStretch()

        self._open_last_btn = QPushButton("打开上次目录")
        self._open_last_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_last_btn.setVisible(False)
        self._open_last_btn.clicked.connect(self._open_last_session)
        footer.addWidget(self._open_last_btn)
        root.addLayout(footer)

    def _build_page_settings_card(self) -> QWidget:
        card = PaperCard()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(9)

        title = QLabel("PPT 翻页检测参数")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        layout.addWidget(self._make_divider())

        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._stability_spin = QSpinBox()
        self._stability_spin.setRange(0, 3000)
        self._stability_spin.setSingleStep(50)
        self._stability_spin.setSuffix(" ms")
        self._stability_spin.setValue(self._config.stability_ms)
        self._stability_spin.setToolTip("画面变化后等待稳定多久再截图，避免截到 PPT 翻页动画残影")
        form.addRow("稳定防抖等待", self._stability_spin)

        self._change_spin = QDoubleSpinBox()
        self._change_spin.setRange(0.1, 30.0)
        self._change_spin.setSingleStep(0.2)
        self._change_spin.setDecimals(1)
        self._change_spin.setSuffix(" %")
        self._change_spin.setValue(self._config.change_ratio_threshold * 100.0)
        self._change_spin.setToolTip("画面变化像素占比超过该值即触发判定（越小越灵敏）")
        form.addRow("变化灵敏度", self._change_spin)

        self._white_spin = QDoubleSpinBox()
        self._white_spin.setRange(80.0, 99.9)
        self._white_spin.setSingleStep(0.5)
        self._white_spin.setDecimals(1)
        self._white_spin.setSuffix(" %")
        self._white_spin.setValue(self._config.white_ratio_threshold * 100.0)
        self._white_spin.setToolTip("高亮度白色像素占比超过该值视为白屏，不触发截图")
        form.addRow("白屏过滤阈值", self._white_spin)

        layout.addLayout(form)

        cb_col = QVBoxLayout()
        cb_col.setSpacing(6)
        cb_col.setContentsMargins(2, 4, 2, 0)

        self._first_frame_cb = QCheckBox("开始监控时自动截取当前首帧")
        self._first_frame_cb.setChecked(self._config.capture_first_frame)
        cb_col.addWidget(self._first_frame_cb)

        self._dedup_cb = QCheckBox("开启回翻去重（跳过本次已截过的重复页）")
        self._dedup_cb.setChecked(self._config.enable_dedup)
        cb_col.addWidget(self._dedup_cb)

        self._sound_cb = QCheckBox("每次成功截取时播放轻提示音")
        self._sound_cb.setChecked(self._config.enable_sound)
        cb_col.addWidget(self._sound_cb)

        layout.addLayout(cb_col)
        return card

    def _build_scroll_settings_card(self) -> QWidget:
        card = PaperCard()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(9)

        title = QLabel("滚动拼接参数（支持手动与自动代滚）")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        layout.addWidget(self._make_divider())

        # Sub-mode selector categorized under Scroll: Manual vs Auto
        sub_row = QHBoxLayout()
        sub_row.setSpacing(8)
        self._scroll_sub_group = QButtonGroup(self)
        self._scroll_sub_group.setExclusive(True)

        self._scroll_manual_btn = QPushButton("手动边滚边拼")
        self._scroll_manual_btn.setObjectName("SubSegmentBtn")
        self._scroll_manual_btn.setCheckable(True)
        self._scroll_manual_btn.setChecked(True)
        self._scroll_manual_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._scroll_auto_btn = QPushButton("自动代滚拼接")
        self._scroll_auto_btn.setObjectName("SubSegmentBtn")
        self._scroll_auto_btn.setCheckable(True)
        self._scroll_auto_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._scroll_sub_group.addButton(self._scroll_manual_btn, 0)
        self._scroll_sub_group.addButton(self._scroll_auto_btn, 1)
        self._scroll_sub_group.idClicked.connect(self._on_scroll_submode_switched)

        sub_row.addWidget(self._scroll_manual_btn, stretch=1)
        sub_row.addWidget(self._scroll_auto_btn, stretch=1)
        layout.addLayout(sub_row)

        self._scroll_desc_label = QLabel(
            "你正常向下滚动浏览，后台实时匹配位移并无缝拼接增量画面，滚太快会自动提醒回滚。"
        )
        self._scroll_desc_label.setWordWrap(True)
        self._scroll_desc_label.setStyleSheet(f"font-size: 11px; color: {INK_SECONDARY};")
        layout.addWidget(self._scroll_desc_label)

        # Auto-scroll tuning form
        self._auto_params_widget = QWidget()
        auto_form = QFormLayout(self._auto_params_widget)
        auto_form.setContentsMargins(0, 2, 0, 2)
        auto_form.setSpacing(8)
        auto_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._auto_step_spin = QSpinBox()
        self._auto_step_spin.setRange(1, 12)
        self._auto_step_spin.setSuffix(" 格滚轮")
        self._auto_step_spin.setValue(self._config.scroll_auto_step_notches)
        self._auto_step_spin.setToolTip("自动代滚每次向下滚动的滚轮格数（建议 2~4 格保证重叠）")
        auto_form.addRow("单步滚动幅度", self._auto_step_spin)

        self._auto_delay_spin = QSpinBox()
        self._auto_delay_spin.setRange(150, 2000)
        self._auto_delay_spin.setSingleStep(50)
        self._auto_delay_spin.setSuffix(" ms")
        self._auto_delay_spin.setValue(self._config.scroll_auto_delay_ms)
        self._auto_delay_spin.setToolTip("每次滚动后等待页面平滑渲染与图片懒加载的时间")
        auto_form.addRow("每步等待时间", self._auto_delay_spin)

        self._auto_params_widget.setEnabled(False)
        layout.addWidget(self._auto_params_widget)

        cb_col = QVBoxLayout()
        cb_col.setSpacing(6)
        cb_col.setContentsMargins(2, 2, 2, 0)

        self._sticky_cb = QCheckBox("自动识别并排除悬浮顶栏 / 底栏（Sticky Bar）")
        self._sticky_cb.setChecked(self._config.scroll_auto_sticky_detect)
        cb_col.addWidget(self._sticky_cb)

        self._scroll_sound_cb = QCheckBox("每次成功拼接一段时播放轻提示音")
        self._scroll_sound_cb.setChecked(False)
        cb_col.addWidget(self._scroll_sound_cb)

        layout.addLayout(cb_col)
        return card

    def _on_mode_switched(self, mode_id: int) -> None:
        self._settings_stack.setCurrentIndex(mode_id)
        if mode_id == 0:
            self._hint_label.setText("快捷键：F7 补截  ·  F8 暂停/继续  ·  F9 完成截取")
        else:
            self._hint_label.setText("快捷键：F8 暂停/继续滚动  ·  F9 完成拼接并复核")

    def _on_scroll_submode_switched(self, sub_id: int) -> None:
        is_auto = sub_id == 1
        self._auto_params_widget.setEnabled(is_auto)
        if is_auto:
            self._scroll_desc_label.setText(
                "框选确认后将自动向选区发送滚轮事件并逐段拼接，滚动到底部后自动停止。"
            )
        else:
            self._scroll_desc_label.setText(
                "你正常向下滚动浏览，后台实时匹配位移并无缝拼接增量画面，滚太快会自动提醒回滚。"
            )

    def _register_global_hotkeys(self) -> None:
        self._hk_select = self._hotkeys.register(
            MOD_CONTROL | MOD_SHIFT, VK_A, self._on_hotkey_select
        )
        self._hk_snap = self._hotkeys.register(0, VK_F7, self._on_hotkey_manual_snap)
        self._hk_pause = self._hotkeys.register(0, VK_F8, self._on_hotkey_pause)
        self._hk_finish = self._hotkeys.register(0, VK_F9, self._on_hotkey_finish)

    def _on_hotkey_select(self) -> None:
        if not self._is_monitoring and self._selector is None:
            self.start_region_selection()

    def _on_hotkey_manual_snap(self) -> None:
        if self._page_worker is not None:
            self._page_worker.request_manual_capture()

    def _on_hotkey_pause(self) -> None:
        if self._mini_bar is not None:
            self._mini_bar.toggle_pause()

    def _on_hotkey_finish(self) -> None:
        if self._is_monitoring:
            self._finish_monitoring()

    def _choose_output_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "选择截图保存根目录", self._dir_edit.text())
        if chosen:
            self._dir_edit.setText(chosen)

    def _sync_config_from_ui(self) -> CaptureConfig:
        base_dir = Path(self._dir_edit.text().strip() or str(self._config.output_dir))
        fmt = "JPEG" if self._fmt_combo.currentIndex() == 1 else "PNG"
        prefix = self._prefix_edit.text().strip() or "slide_"
        capture_mode = "scroll" if self._scroll_mode_btn.isChecked() else "page"
        scroll_submode = "auto" if self._scroll_auto_btn.isChecked() else "manual"

        return CaptureConfig(
            capture_mode=capture_mode,
            scroll_submode=scroll_submode,
            output_dir=base_dir,
            image_format=fmt,
            filename_prefix=prefix,
            stability_ms=self._stability_spin.value(),
            change_ratio_threshold=self._change_spin.value() / 100.0,
            white_ratio_threshold=self._white_spin.value() / 100.0,
            capture_first_frame=self._first_frame_cb.isChecked(),
            enable_dedup=self._dedup_cb.isChecked(),
            enable_sound=(
                self._scroll_sound_cb.isChecked()
                if capture_mode == "scroll"
                else self._sound_cb.isChecked()
            ),
            scroll_auto_step_notches=self._auto_step_spin.value(),
            scroll_auto_delay_ms=self._auto_delay_spin.value(),
            scroll_auto_sticky_detect=self._sticky_cb.isChecked(),
        )

    # ------------------------------------------------------------------
    # Stage 2 & 3: Region Selection + Confirm
    # ------------------------------------------------------------------
    def start_region_selection(self) -> None:
        self._config = self._sync_config_from_ui()
        self.hide()
        QTimer.singleShot(180, self._open_selector_overlay)

    def _open_selector_overlay(self) -> None:
        self._selector = RegionSelectorOverlay()
        self._selector.region_confirmed.connect(self._on_region_confirmed)
        self._selector.cancelled.connect(self._on_selection_cancelled)
        self._selector.show()

    def _on_selection_cancelled(self) -> None:
        self._selector = None
        self.showNormal()
        self.activateWindow()

    # ------------------------------------------------------------------
    # Stage 4 & 5: Start Monitoring (Page or Scroll)
    # ------------------------------------------------------------------
    def _on_region_confirmed(
        self, logical_rect: QRect, physical_rect: tuple[int, int, int, int]
    ) -> None:
        self._selector = None
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        mode = self._config.capture_mode
        folder_prefix = "Scroll" if mode == "scroll" else "PPT"
        self._current_session_dir = self._config.output_dir / f"{folder_prefix}_{timestamp}"

        self._border_overlay = MonitorBorderOverlay(logical_rect)
        self._border_overlay.show()

        self._mini_bar = MiniControlBar(logical_rect, mode=mode)
        self._mini_bar.pause_toggled.connect(self._on_pause_toggled)
        self._mini_bar.manual_capture_clicked.connect(self._on_hotkey_manual_snap)
        self._mini_bar.finish_clicked.connect(self._finish_monitoring)
        self._mini_bar.show()

        if mode == "scroll":
            self._scroll_worker = ScrollCaptureWorker(
                physical_rect, self._current_session_dir, self._config
            )
            self._scroll_worker.stitched.connect(self._on_scroll_stitched)
            self._scroll_worker.status_changed.connect(self._on_status_changed)
            self._scroll_worker.auto_finished.connect(self._on_scroll_auto_finished)
            self._scroll_worker.error_occurred.connect(self._on_worker_error)
            self._scroll_worker.start()
        else:
            self._page_worker = CaptureWorker(
                physical_rect, self._current_session_dir, self._config
            )
            self._page_worker.captured.connect(self._on_slide_captured)
            self._page_worker.status_changed.connect(self._on_status_changed)
            self._page_worker.error_occurred.connect(self._on_worker_error)
            self._page_worker.start()

    def _on_pause_toggled(self, paused: bool) -> None:
        if self._page_worker is not None:
            self._page_worker.set_paused(paused)
        if self._scroll_worker is not None:
            self._scroll_worker.set_paused(paused)

    def _on_slide_captured(self, _path: str, count: int, thumb: QImage) -> None:
        if self._mini_bar is not None:
            self._mini_bar.update_capture(count, thumb)
        if self._border_overlay is not None:
            self._border_overlay.flash_capture()

    def _on_scroll_stitched(self, total_h: int, count: int, thumb: QImage) -> None:
        if self._mini_bar is not None:
            self._mini_bar.update_scroll_progress(total_h, count, thumb)
        if self._border_overlay is not None:
            self._border_overlay.flash_capture()

    def _on_scroll_auto_finished(self, _reason: str) -> None:
        # Auto-scroll reached bottom; finalize cleanly on UI thread
        QTimer.singleShot(150, self._finish_monitoring)

    def _on_status_changed(self, text: str, color_hex: str) -> None:
        if self._mini_bar is not None:
            self._mini_bar.update_status(text, color_hex)
        if self._border_overlay is not None:
            self._border_overlay.set_status_color(color_hex)

    def _on_worker_error(self, message: str) -> None:
        self._finish_monitoring()
        QMessageBox.critical(self, "监控异常", message)

    # ------------------------------------------------------------------
    # Stage 6 & 7: Finish Monitoring -> Review & Confirm
    # ------------------------------------------------------------------
    def _finish_monitoring(self) -> None:
        saved_paths: list[Path] = []
        stitched_path: Path | None = None
        stitch_count = 0
        was_scroll = self._scroll_worker is not None

        if self._page_worker is not None:
            self._page_worker.stop()
            self._page_worker.wait(3000)
            saved_paths = self._page_worker.saved_paths
            self._page_worker = None

        if self._scroll_worker is not None:
            self._scroll_worker.stop()
            self._scroll_worker.wait(5000)
            stitched_path = self._scroll_worker.output_path
            stitch_count = self._scroll_worker.stitch_count
            self._scroll_worker = None

        if self._border_overlay is not None:
            self._border_overlay.close()
            self._border_overlay = None

        if self._mini_bar is not None:
            self._mini_bar.close()
            self._mini_bar = None

        session_dir = self._current_session_dir
        self._current_session_dir = None

        self.showNormal()
        self.activateWindow()

        if was_scroll:
            if stitched_path is None or not stitched_path.exists() or session_dir is None:
                QMessageBox.information(self, "拼接结束", "本次滚动未捕获到有效画面。")
                return
            self._last_session_dir = session_dir
            self._open_last_btn.setVisible(True)
            dialog = ScrollReviewDialog(
                session_dir=session_dir,
                stitched_path=stitched_path,
                stitch_count=stitch_count,
                parent=self,
            )
            dialog.exec()
            return

        if not saved_paths or session_dir is None:
            QMessageBox.information(self, "截取结束", "本次监控未截取到任何图片。")
            return

        self._last_session_dir = session_dir
        self._open_last_btn.setVisible(True)

        dialog = ReviewDialog(
            session_dir=session_dir,
            image_paths=saved_paths,
            filename_prefix=self._config.filename_prefix,
            parent=self,
        )
        dialog.exec()

    def _open_last_session(self) -> None:
        if self._last_session_dir and self._last_session_dir.exists():
            os.startfile(str(self._last_session_dir))  # type: ignore[attr-defined]

    def closeEvent(self, event) -> None:
        if self._page_worker is not None:
            self._page_worker.stop()
            self._page_worker.wait(2000)
        if self._scroll_worker is not None:
            self._scroll_worker.stop()
            self._scroll_worker.wait(3000)
        if self._border_overlay is not None:
            self._border_overlay.close()
        if self._mini_bar is not None:
            self._mini_bar.close()
        self._hotkeys.unregister_all()
        super().closeEvent(event)
