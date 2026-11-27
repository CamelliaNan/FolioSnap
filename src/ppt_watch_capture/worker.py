"""Background screen-capture thread using mss + FrameMonitorStateMachine."""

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
from .detector import FrameMonitorStateMachine, MonitorState
from .win_utils import play_capture_sound


def _rgb_to_qimage(rgb_array: np.ndarray) -> QImage:
    """Convert contiguous HxWx3 RGB uint8 numpy array to a detached QImage."""
    h, w, ch = rgb_array.shape
    bytes_per_line = ch * w
    contiguous = np.ascontiguousarray(rgb_array)
    qimg = QImage(contiguous.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
    return qimg.copy()


class CaptureWorker(QThread):
    """Polls a fixed physical screen region and saves screenshots on valid slide changes."""

    captured = Signal(str, int, QImage)         # (filepath, total_count, thumbnail_qimage)
    status_changed = Signal(str, str)           # (status_text, color_hex)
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
        self._state_machine = FrameMonitorStateMachine(config)

        self._stop_event = threading.Event()
        self._paused = False
        self._manual_snap_requested = False
        self._lock = threading.Lock()
        self._count = 0
        self._saved_paths: list[Path] = []
        self._last_status_text = ""

    @property
    def saved_paths(self) -> list[Path]:
        with self._lock:
            return list(self._saved_paths)

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
        if paused:
            self._emit_status("已暂停监控", "#8A847A")
        else:
            self._emit_status("监控中，等待画面变化", "#2D6A4F")

    def request_manual_capture(self) -> None:
        with self._lock:
            self._manual_snap_requested = True

    def stop(self) -> None:
        self._stop_event.set()

    def _emit_status(self, text: str, color: str) -> None:
        if text != self._last_status_text:
            self._last_status_text = text
            self.status_changed.emit(text, color)

    def _save_rgb(self, rgb_array: np.ndarray) -> Path:
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._count += 1
        ext = "jpg" if self._config.image_format.upper() == "JPEG" else "png"
        filename = f"{self._config.filename_prefix}{self._count:03d}.{ext}"
        filepath = self._session_dir / filename

        img = Image.fromarray(rgb_array, mode="RGB")
        if ext == "jpg":
            img.save(filepath, format="JPEG", quality=self._config.jpeg_quality)
        else:
            img.save(filepath, format="PNG")

        with self._lock:
            self._saved_paths.append(filepath)

        if self._config.enable_sound:
            play_capture_sound()

        # Generate small thumbnail for the mini floating bar
        thumb_img = img.copy()
        thumb_img.thumbnail((160, 100), Image.Resampling.BILINEAR)
        thumb_qimg = _rgb_to_qimage(np.asarray(thumb_img, dtype=np.uint8))
        self.captured.emit(str(filepath), self._count, thumb_qimg)
        return filepath

    def run(self) -> None:
        monitor = {
            "left": self._left,
            "top": self._top,
            "width": max(1, self._width),
            "height": max(1, self._height),
        }
        interval_s = max(0.05, self._config.poll_interval_ms / 1000.0)
        self._emit_status("监控中，等待画面变化", "#2D6A4F")

        try:
            with mss.MSS() as sct:
                while not self._stop_event.is_set():
                    loop_start = time.monotonic()

                    with self._lock:
                        paused = self._paused
                        manual = self._manual_snap_requested
                        self._manual_snap_requested = False

                    if manual:
                        raw = sct.grab(monitor)
                        # mss returns BGRA; convert to RGB
                        rgb = np.asarray(raw, dtype=np.uint8)[:, :, 2::-1]
                        self._state_machine.register_manual_capture(rgb)
                        self._save_rgb(rgb)
                        self._emit_status("已手动补截一张", "#2B5B84")
                    elif not paused:
                        raw = sct.grab(monitor)
                        rgb = np.asarray(raw, dtype=np.uint8)[:, :, 2::-1]
                        decision = self._state_machine.process_frame(rgb, loop_start)

                        if decision.should_save:
                            self._save_rgb(rgb)
                            self._emit_status("监控中，等待画面变化", "#2D6A4F")
                        else:
                            if decision.state == MonitorState.WAITING_STABLE:
                                self._emit_status(decision.reason, "#B7791F")
                            elif decision.state == MonitorState.WHITE_SCREEN:
                                self._emit_status(decision.reason, "#8A847A")
                            elif decision.state == MonitorState.DUPLICATE:
                                self._emit_status(decision.reason, "#6B4E9B")
                            else:
                                self._emit_status(decision.reason, "#2D6A4F")

                    elapsed = time.monotonic() - loop_start
                    sleep_s = max(0.01, interval_s - elapsed)
                    self._stop_event.wait(sleep_s)
        except Exception as exc:
            self.error_occurred.emit(f"截屏监听线程异常：{exc}")
