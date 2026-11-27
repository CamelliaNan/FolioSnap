"""Configuration models and defaults for page-flip (PPT) and scrolling capture modes."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def default_output_dir() -> Path:
    """Return default directory for saving captured sessions."""
    return Path.home() / "Pictures" / "FolioSnap"


@dataclass
class CaptureConfig:
    """Runtime parameters for screen monitoring, slide detection, and scroll stitching."""

    # Mode selection: "page" (PPT slides) or "scroll" (long scrolling content)
    capture_mode: str = "page"
    # Sub-mode under "scroll": "manual" (user scrolls) or "auto" (app sends wheel events)
    scroll_submode: str = "manual"

    output_dir: Path = field(default_factory=default_output_dir)
    image_format: str = "PNG"  # "PNG" or "JPEG"
    jpeg_quality: int = 92
    filename_prefix: str = "slide_"

    # --- Page mode (PPT courseware) ---
    poll_interval_ms: int = 150

    # White / blank screen filtering
    white_pixel_threshold: int = 245      # Grayscale >= 245 treated as bright white
    white_ratio_threshold: float = 0.975  # >= 97.5% bright pixels -> white screen
    min_std_dev: float = 5.0              # Grayscale std < 5.0 -> solid/blank screen

    # Content change detection (compared against last saved slide)
    change_pixel_diff: int = 18           # Per-pixel grayscale diff threshold
    change_ratio_threshold: float = 0.008  # >= 0.8% pixels changed -> content changed

    # Stability debounce (wait for PPT animations/transitions to settle)
    stability_ms: int = 400               # Consecutive stable time required before saving
    stability_max_diff: float = 0.003     # Max frame-to-frame diff ratio to be considered stable

    # Page capture behavior
    capture_first_frame: bool = True
    enable_dedup: bool = True             # Skip slides already captured in current session
    dedup_hamming_threshold: int = 10     # Out of 256 bits (16x16 dHash)
    enable_sound: bool = True             # Subtle beep on capture

    # --- Scroll mode (manual & auto stitching) ---
    scroll_poll_interval_ms: int = 100    # ~10 FPS for smooth manual tracking
    scroll_auto_step_notches: int = 3     # Wheel notches per auto-scroll step
    scroll_auto_delay_ms: int = 450       # Wait after each auto-scroll step
    scroll_bottom_stop_retries: int = 3   # Consecutive stationary steps before auto-stop
    scroll_strip_height: int = 72         # Template strip height for vertical overlap matching
    scroll_min_shift_px: int = 12         # Minimum downward pixels to stitch a new slice
    scroll_match_threshold: float = 0.065  # Max normalized MAE [0..1] for valid overlap
    scroll_auto_sticky_detect: bool = True  # Auto-exclude stationary sticky header/footer
