"""Core image analysis, white-screen filtering, stability debounce, and deduplication engine."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np
from PIL import Image

from .config import CaptureConfig


class MonitorState(str, Enum):
    IDLE = "idle"
    WAITING_STABLE = "waiting_stable"
    WHITE_SCREEN = "white_screen"
    DUPLICATE = "duplicate"


@dataclass
class CaptureDecision:
    """Result of evaluating a single captured RGB frame."""

    should_save: bool
    state: MonitorState
    reason: str
    change_ratio: float = 0.0
    white_ratio: float = 0.0
    std_dev: float = 0.0


def downsample_gray(rgb_array: np.ndarray, target_width: int = 256) -> np.ndarray:
    """Convert an RGB uint8 HxWx3 array to a downsampled grayscale uint8 array."""
    h, w = rgb_array.shape[:2]
    img = Image.fromarray(rgb_array, mode="RGB").convert("L")
    if w > target_width:
        target_height = max(1, round(h * (target_width / w)))
        img = img.resize((target_width, target_height), Image.Resampling.BILINEAR)
    return np.asarray(img, dtype=np.uint8)


def is_white_or_blank(gray_small: np.ndarray, config: CaptureConfig) -> tuple[bool, float, float]:
    """Check whether a grayscale frame is a white screen or nearly solid blank screen.

    Returns:
        (is_blank, white_ratio, std_dev)
    """
    white_ratio = float(np.mean(gray_small >= config.white_pixel_threshold))
    std_dev = float(np.std(gray_small))
    is_blank = (white_ratio >= config.white_ratio_threshold) or (std_dev < config.min_std_dev)
    return is_blank, white_ratio, std_dev


def compute_change_ratio(
    gray_a: np.ndarray,
    gray_b: np.ndarray,
    pixel_diff_threshold: int,
) -> float:
    """Compute fraction of pixels whose absolute grayscale difference exceeds threshold."""
    if gray_a.shape != gray_b.shape:
        return 1.0
    diff = np.abs(gray_a.astype(np.int16) - gray_b.astype(np.int16))
    return float(np.mean(diff > pixel_diff_threshold))


def compute_dhash(rgb_array: np.ndarray, hash_size: int = 16) -> np.ndarray:
    """Compute a 256-bit (16x16) difference hash for slide deduplication."""
    img = Image.fromarray(rgb_array, mode="RGB").convert("L")
    resized = img.resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.int16)
    return (arr[:, 1:] > arr[:, :-1]).flatten()


def hamming_distance(hash_a: np.ndarray, hash_b: np.ndarray) -> int:
    """Return Hamming distance between two boolean hash vectors."""
    return int(np.count_nonzero(hash_a != hash_b))


class FrameMonitorStateMachine:
    """Stateful slide change detector with white-screen filtering, stability wait, and dedup."""

    def __init__(self, config: CaptureConfig) -> None:
        self.config = config
        self._last_saved_gray: np.ndarray | None = None
        self._saved_hashes: list[np.ndarray] = []

        # Stability tracking
        self._candidate_gray: np.ndarray | None = None
        self._candidate_since: float | None = None
        self._has_captured_any: bool = False

    def reset(self) -> None:
        self._last_saved_gray = None
        self._saved_hashes.clear()
        self._candidate_gray = None
        self._candidate_since = None
        self._has_captured_any = False

    def register_manual_capture(self, rgb_array: np.ndarray) -> None:
        """Record a manually triggered capture so automatic detection won't duplicate it."""
        gray = downsample_gray(rgb_array)
        self._last_saved_gray = gray
        self._saved_hashes.append(compute_dhash(rgb_array))
        self._candidate_gray = None
        self._candidate_since = None
        self._has_captured_any = True

    def _is_duplicate(self, frame_hash: np.ndarray) -> bool:
        if not self.config.enable_dedup or not self._saved_hashes:
            return False
        thresh = self.config.dedup_hamming_threshold
        return any(hamming_distance(frame_hash, prev) <= thresh for prev in self._saved_hashes)

    def process_frame(self, rgb_array: np.ndarray, timestamp_s: float) -> CaptureDecision:
        """Evaluate the latest frame and decide whether to save a screenshot."""
        gray = downsample_gray(rgb_array)
        is_blank, white_ratio, std_dev = is_white_or_blank(gray, self.config)

        # 1. Filter white / blank screens immediately
        if is_blank:
            self._candidate_gray = None
            self._candidate_since = None
            return CaptureDecision(
                should_save=False,
                state=MonitorState.WHITE_SCREEN,
                reason="白屏/空白画面已忽略",
                white_ratio=white_ratio,
                std_dev=std_dev,
            )

        # 2. First frame handling
        if not self._has_captured_any:
            if self.config.capture_first_frame:
                self._last_saved_gray = gray
                self._saved_hashes.append(compute_dhash(rgb_array))
                self._has_captured_any = True
                return CaptureDecision(
                    should_save=True,
                    state=MonitorState.IDLE,
                    reason="已截取首帧",
                    change_ratio=1.0,
                    white_ratio=white_ratio,
                    std_dev=std_dev,
                )
            else:
                # Set baseline without saving
                self._last_saved_gray = gray
                self._saved_hashes.append(compute_dhash(rgb_array))
                self._has_captured_any = True
                return CaptureDecision(
                    should_save=False,
                    state=MonitorState.IDLE,
                    reason="已记录初始基准画面",
                    white_ratio=white_ratio,
                    std_dev=std_dev,
                )

        assert self._last_saved_gray is not None

        # 3. Compare current frame against the last saved slide
        change_ratio = compute_change_ratio(
            gray, self._last_saved_gray, self.config.change_pixel_diff
        )

        if change_ratio < self.config.change_ratio_threshold:
            # No meaningful change compared to last saved slide
            self._candidate_gray = None
            self._candidate_since = None
            return CaptureDecision(
                should_save=False,
                state=MonitorState.IDLE,
                reason="监控中，等待画面变化",
                change_ratio=change_ratio,
                white_ratio=white_ratio,
                std_dev=std_dev,
            )

        # 4. Change detected -> wait for frame to stabilize (skip PPT animations/transitions)
        stability_sec = max(0.0, self.config.stability_ms / 1000.0)

        if self._candidate_gray is None or self._candidate_since is None:
            self._candidate_gray = gray
            self._candidate_since = timestamp_s
            if stability_sec > 0:
                return CaptureDecision(
                    should_save=False,
                    state=MonitorState.WAITING_STABLE,
                    reason="检测到变化，等待画面稳定...",
                    change_ratio=change_ratio,
                    white_ratio=white_ratio,
                    std_dev=std_dev,
                )
        else:
            step_diff = compute_change_ratio(
                gray, self._candidate_gray, self.config.change_pixel_diff
            )
            if step_diff > self.config.stability_max_diff:
                # Still animating / loading -> restart stability timer with newest frame
                self._candidate_gray = gray
                self._candidate_since = timestamp_s
                return CaptureDecision(
                    should_save=False,
                    state=MonitorState.WAITING_STABLE,
                    reason="画面动画/加载中，继续等待稳定...",
                    change_ratio=change_ratio,
                    white_ratio=white_ratio,
                    std_dev=std_dev,
                )

        elapsed = timestamp_s - self._candidate_since
        if elapsed < stability_sec:
            return CaptureDecision(
                should_save=False,
                state=MonitorState.WAITING_STABLE,
                reason="检测到变化，等待画面稳定...",
                change_ratio=change_ratio,
                white_ratio=white_ratio,
                std_dev=std_dev,
            )

        # 5. Frame is stable and non-white -> check deduplication
        frame_hash = compute_dhash(rgb_array)
        if self._is_duplicate(frame_hash):
            # Update last_saved_gray so we don't keep re-triggering on this repeated slide
            self._last_saved_gray = gray
            self._candidate_gray = None
            self._candidate_since = None
            return CaptureDecision(
                should_save=False,
                state=MonitorState.DUPLICATE,
                reason="检测到重复页面（已去重跳过）",
                change_ratio=change_ratio,
                white_ratio=white_ratio,
                std_dev=std_dev,
            )

        # 6. Commit capture
        self._last_saved_gray = gray
        self._saved_hashes.append(frame_hash)
        self._candidate_gray = None
        self._candidate_since = None
        return CaptureDecision(
            should_save=True,
            state=MonitorState.IDLE,
            reason="画面变化已稳定，自动截取成功",
            change_ratio=change_ratio,
            white_ratio=white_ratio,
            std_dev=std_dev,
        )
