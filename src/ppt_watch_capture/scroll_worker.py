"""Background worker for manual watch-to-stitch and auto-scroll capture modes."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import mss
import numpy as np
from PIL import Image
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from .config import CaptureConfig
from .stitcher import ScrollStitcher, StitchStatus
from .win_utils import play_capture_sound, send_wheel_scroll_at


def _rgb_to_qimage(rgb_array: np.ndarray) -> QImage:
    h, w, ch = rgb_array.shape
    contiguous = np.ascontiguousarray(rgb_array)
    qimg = QImage(contiguous.data, w, h, ch * w, QImage.Format.Format_RGB888)
    return qimg.copy()


class ScrollCaptureWorker(QThread):
    """Polls a fixed region and stitches downward scrolling content (manual or auto)."""

    stitched = Signal(int, int, QImage)  # (total_height_px, stitch_count, bottom_preview_thumb)
    status_changed = Signal(str, str)    # (status_text, color_hex)
    auto_finished = Signal(str)          # emitted when auto-scroll reaches bottom
    error_occurred = Signal(str)

    def __init__(
        self,
        physical_rect: tuple[int, int, int, int],
        session_dir: Path,
        config: CaptureConfig,
    ) -> None:
        super().__init__()
        self._left, self._top, self._width, self._height = physical_rect
        self._session_dir = session_dir
        self._config = config
        self._stitcher = ScrollStitcher(config)

        self._stop_event = threading.Event()
        self._paused = False
        self._lock = threading.Lock()
        self._last_status_text = ""
        self._output_path: Path | None = None

    @property
    def output_path(self) -> Path | None:
        return self._output_path

    @property
    def total_height(self) -> int:
        return self._stitcher.total_height

    @property
    def stitch_count(self) -> int:
        return self._stitcher.stitch_count

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
        if paused:
            self._emit_status("已暂停滚动拼接", "#8A847A")
        else:
            mode_txt = (
                "自动代滚拼接中..."
                if self._config.scroll_submode == "auto"
                else "手动滚动监控中，请向下滚动"
            )
            self._emit_status(mode_txt, "#2D6A4F")

    def stop(self) -> None:
        self._stop_event.set()

    def _emit_status(self, text: str, color: str) -> None:
        if text != self._last_status_text:
            self._last_status_text = text
            self.status_changed.emit(text, color)

    def _make_thumb(self, rgb: np.ndarray) -> QImage:
        img = Image.fromarray(rgb, mode="RGB")
        img.thumbnail((160, 100), Image.Resampling.BILINEAR)
        return _rgb_to_qimage(np.asarray(img, dtype=np.uint8))

    def _interruptible_sleep(self, duration_s: float) -> bool:
        """Sleep up to duration_s, returning True early if stop was requested."""
        end = time.monotonic() + duration_s
        while time.monotonic() < end:
            if self._stop_event.is_set():
                return True
            self._stop_event.wait(min(0.05, max(0.005, end - time.monotonic())))
        return self._stop_event.is_set()

    def _save_final_image(self) -> None:
        img = self._stitcher.build_stitched_image()
        if img is None:
            return
        self._session_dir.mkdir(parents=True, exist_ok=True)
        ext = "jpg" if self._config.image_format.upper() == "JPEG" else "png"
        out_path = self._session_dir / f"scroll_stitched.{ext}"
        if ext == "jpg":
            img.save(out_path, format="JPEG", quality=self._config.jpeg_quality)
        else:
            img.save(out_path, format="PNG")
        self._output_path = out_path

    def run(self) -> None:
        monitor = {
            "left": self._left,
            "top": self._top,
            "width": max(1, self._width),
            "height": max(1, self._height),
        }
        is_auto = self._config.scroll_submode == "auto"

        try:
            with mss.MSS() as sct:
                if is_auto:
                    self._run_auto_mode(sct, monitor)
                else:
                    self._run_manual_mode(sct, monitor)
            self._save_final_image()
        except Exception as exc:
            self.error_occurred.emit(f"滚动拼接线程异常：{exc}")

    def _run_manual_mode(self, sct: mss.MSS, monitor: dict) -> None:
        interval_s = max(0.05, self._config.scroll_poll_interval_ms / 1000.0)
        self._emit_status("手动滚动监控中，请缓慢向下滚动", "#2D6A4F")

        while not self._stop_event.is_set():
            t0 = time.monotonic()
            with self._lock:
                paused = self._paused

            if not paused:
                raw = sct.grab(monitor)
                rgb = np.asarray(raw, dtype=np.uint8)[:, :, 2::-1]
                res = self._stitcher.process_frame(rgb)

                if res.status in (StitchStatus.INITIALIZED, StitchStatus.STITCHED):
                    if res.status == StitchStatus.STITCHED and self._config.enable_sound:
                        play_capture_sound()
                    self.stitched.emit(res.total_height, res.stitch_count, self._make_thumb(rgb))
                    self._emit_status(res.message, "#2D6A4F")
                elif res.status == StitchStatus.TOO_FAST:
                    self._emit_status(res.message, "#B7791F")
                elif res.status == StitchStatus.WHITE_SCREEN:
                    self._emit_status(res.message, "#8A847A")
                else:
                    self._emit_status("手动滚动监控中，等待继续下滚", "#2D6A4F")

            elapsed = time.monotonic() - t0
            self._stop_event.wait(max(0.01, interval_s - elapsed))

    def _run_auto_mode(self, sct: mss.MSS, monitor: dict) -> None:
        cx = self._left + self._width // 2
        cy = self._top + self._height // 2
        delay_s = max(0.15, self._config.scroll_auto_delay_ms / 1000.0)
        max_no_move = max(2, self._config.scroll_bottom_stop_retries)
        no_move_count = 0

        self._emit_status("自动代滚准备中...", "#2B5B84")
        # Short grace delay so user releases mouse/Enter cleanly
        if self._interruptible_sleep(0.35):
            return

        # Capture initial frame first
        while not self._stop_event.is_set():
            with self._lock:
                paused = self._paused
            if paused:
                self._stop_event.wait(0.1)
                continue
            raw = sct.grab(monitor)
            rgb = np.asarray(raw, dtype=np.uint8)[:, :, 2::-1]
            res = self._stitcher.process_frame(rgb)
            if res.status == StitchStatus.INITIALIZED:
                self.stitched.emit(res.total_height, res.stitch_count, self._make_thumb(rgb))
                break
            self._emit_status("等待非白屏起始画面...", "#8A847A")
            if self._interruptible_sleep(0.25):
                return

        self._emit_status("自动代滚拼接中（按 F8 暂停 / F9 结束）", "#2D6A4F")

        while not self._stop_event.is_set():
            with self._lock:
                paused = self._paused
            if paused:
                self._stop_event.wait(0.1)
                continue

            # Send wheel event down at region center
            send_wheel_scroll_at(cx, cy, self._config.scroll_auto_step_notches)
            if self._interruptible_sleep(delay_s):
                break

            with self._lock:
                if self._paused:
                    continue

            raw = sct.grab(monitor)
            rgb = np.asarray(raw, dtype=np.uint8)[:, :, 2::-1]
            res = self._stitcher.process_frame(rgb)

            if res.status == StitchStatus.WHITE_SCREEN:
                # Wait slightly longer for lazy-loaded content
                self._emit_status("检测到白屏/加载中，稍候重试...", "#8A847A")
                if self._interruptible_sleep(0.4):
                    break
                continue

            if res.status == StitchStatus.STITCHED:
                no_move_count = 0
                if self._config.enable_sound:
                    play_capture_sound()
                self.stitched.emit(res.total_height, res.stitch_count, self._make_thumb(rgb))
                self._emit_status(f"自动代滚拼接中（+{res.shift_px} px）", "#2D6A4F")
            elif res.status == StitchStatus.TOO_FAST:
                self._emit_status("单步滚动过大，建议调小步长", "#B7791F")
                no_move_count += 1
            else:
                no_move_count += 1
                self._emit_status(
                    f"画面未继续下移（{no_move_count}/{max_no_move}）...",
                    "#B7791F",
                )
                if no_move_count >= max_no_move:
                    self._emit_status("已到达页面底部，自动结束", "#2B5B84")
                    self.auto_finished.emit("已自动滚动至页面底部，完成拼接。")
                    break
