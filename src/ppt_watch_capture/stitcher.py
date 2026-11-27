"""Vertical scroll stitching engine with sticky-bar exclusion and smart PDF pagination."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np
from PIL import Image

from .config import CaptureConfig
from .detector import downsample_gray, is_white_or_blank


class StitchStatus(str, Enum):
    INITIALIZED = "initialized"
    STITCHED = "stitched"
    NO_SCROLL = "no_scroll"
    TOO_FAST = "too_fast"
    WHITE_SCREEN = "white_screen"


@dataclass
class StitchResult:
    status: StitchStatus
    shift_px: int = 0
    total_height: int = 0
    stitch_count: int = 0
    match_error: float = 0.0
    message: str = ""


def _to_gray_cropped(rgb: np.ndarray, left_pad: int = 8, right_pad: int = 24) -> np.ndarray:
    """Convert RGB to grayscale and trim scrollbar margin on the right."""
    h, w = rgb.shape[:2]
    x0 = left_pad if w > (left_pad + right_pad + 32) else 0
    x1 = (w - right_pad) if w > (left_pad + right_pad + 32) else w
    sub = rgb[:, x0:x1]
    # Fast luminance approximation
    return (
        0.299 * sub[:, :, 0].astype(np.float32)
        + 0.587 * sub[:, :, 1].astype(np.float32)
        + 0.114 * sub[:, :, 2].astype(np.float32)
    )


def _detect_sticky_bars(
    prev_gray: np.ndarray,
    curr_gray: np.ndarray,
    max_top_ratio: float = 0.25,
    max_bottom_ratio: float = 0.20,
) -> tuple[int, int]:
    """Detect stationary top/bottom sticky bars by comparing row-wise differences."""
    h = prev_gray.shape[0]
    row_mad = np.mean(np.abs(prev_gray - curr_gray), axis=1)

    # Only detect sticky bars if the middle body actually changed
    mid_mad = float(np.mean(row_mad[h // 4 : (3 * h) // 4]))
    if mid_mad < 2.5:
        return 0, 0

    max_top = int(h * max_top_ratio)
    sticky_top = 0
    for y in range(max_top):
        if row_mad[y] < 1.5:
            sticky_top = y + 1
        else:
            break

    max_bottom = int(h * max_bottom_ratio)
    sticky_bottom = 0
    for i in range(max_bottom):
        if row_mad[h - 1 - i] < 1.5:
            sticky_bottom = i + 1
        else:
            break

    # Ignore tiny 1-3px coincidental matches
    if sticky_top < 4:
        sticky_top = 0
    if sticky_bottom < 4:
        sticky_bottom = 0
    return sticky_top, sticky_bottom


def find_vertical_shift(
    prev_body: np.ndarray,
    curr_body: np.ndarray,
    strip_height: int = 72,
) -> tuple[int, float]:
    """Estimate downward vertical scroll shift (dy >= 0) between two grayscale bodies.

    Uses coarse-to-fine template matching on a horizontal strip near the bottom
    of prev_body (falling back to a higher strip if the bottom is featureless).

    Returns:
        (shift_px, normalized_mae_in_0_to_1)
    """
    h, w = prev_body.shape
    if curr_body.shape != (h, w) or h < 40:
        return 0, 1.0

    sh = min(strip_height, max(16, h // 4))
    margin = min(8, h // 20)

    # Pick a template strip with sufficient texture (prefer near bottom for max scroll range)
    candidate_ys = [
        h - sh - margin,
        int(h * 0.65) - sh // 2,
        int(h * 0.45) - sh // 2,
    ]
    orig_y = candidate_ys[0]
    template = prev_body[orig_y : orig_y + sh]
    for cy in candidate_ys:
        cy = max(0, min(h - sh, cy))
        cand = prev_body[cy : cy + sh]
        if float(np.std(cand)) >= 4.0:
            orig_y = cy
            template = cand
            break

    # Coarse search (4x horizontal subsampling, step=4 vertically)
    step = 4
    tpl_sub = template[::2, ::4]
    best_y = orig_y
    best_err = float("inf")

    for y in range(0, orig_y + 1, step):
        patch = curr_body[y : y + sh : 2, ::4]
        if patch.shape != tpl_sub.shape:
            continue
        err = float(np.mean(np.abs(patch - tpl_sub)))
        if err < best_err:
            best_err = err
            best_y = y

    # Fine 1px refinement around best_y
    fine_start = max(0, best_y - step - 2)
    fine_end = min(orig_y, best_y + step + 2)
    tpl_fine = template[:, ::2]
    best_fine_y = best_y
    best_fine_err = float("inf")

    for y in range(fine_start, fine_end + 1):
        patch = curr_body[y : y + sh, ::2]
        err = float(np.mean(np.abs(patch - tpl_fine)))
        if err < best_fine_err:
            best_fine_err = err
            best_fine_y = y

    dy = orig_y - best_fine_y
    norm_mae = best_fine_err / 255.0
    return dy, norm_mae


class ScrollStitcher:
    """Stateful vertical stitcher that appends only newly revealed pixels."""

    def __init__(self, config: CaptureConfig) -> None:
        self.config = config
        self._chunks: list[np.ndarray] = []
        self._last_frame: np.ndarray | None = None
        self._last_gray: np.ndarray | None = None
        self._sticky_top: int = 0
        self._sticky_bottom: int = 0
        self._sticky_locked: bool = False
        self._footer_cache: np.ndarray | None = None
        self._stitch_count: int = 0
        self._total_height: int = 0

    @property
    def total_height(self) -> int:
        extra = self._footer_cache.shape[0] if self._footer_cache is not None else 0
        return self._total_height + extra

    @property
    def stitch_count(self) -> int:
        return self._stitch_count

    def process_frame(self, rgb_array: np.ndarray) -> StitchResult:
        """Process a new RGB frame and stitch downward scroll increments."""
        gray_small = downsample_gray(rgb_array)
        is_blank, _, _ = is_white_or_blank(gray_small, self.config)
        if is_blank:
            return StitchResult(
                status=StitchStatus.WHITE_SCREEN,
                total_height=self.total_height,
                stitch_count=self._stitch_count,
                message="白屏/加载中，已暂缓拼接",
            )

        curr_gray = _to_gray_cropped(rgb_array)

        # First valid frame initializes the canvas
        if self._last_frame is None or self._last_gray is None:
            self._chunks.append(rgb_array.copy())
            self._last_frame = rgb_array.copy()
            self._last_gray = curr_gray
            self._total_height = rgb_array.shape[0]
            self._stitch_count = 1
            return StitchResult(
                status=StitchStatus.INITIALIZED,
                shift_px=rgb_array.shape[0],
                total_height=self.total_height,
                stitch_count=self._stitch_count,
                message="已捕获起始画面，请向下滚动",
            )

        h = rgb_array.shape[0]

        # Quick stationary check before full search
        quick_mad = float(np.mean(np.abs(curr_gray[::4, ::4] - self._last_gray[::4, ::4]))) / 255.0
        if quick_mad < 0.004:
            return StitchResult(
                status=StitchStatus.NO_SCROLL,
                total_height=self.total_height,
                stitch_count=self._stitch_count,
                message="等待向下滚动...",
            )

        # Auto-detect sticky header/footer on the first real scroll movement
        if self.config.scroll_auto_sticky_detect and not self._sticky_locked:
            st, sb = _detect_sticky_bars(self._last_gray, curr_gray)
            self._sticky_top = st
            self._sticky_bottom = sb
            self._sticky_locked = True
            if sb > 0 and self._chunks:
                # Trim sticky footer from initial chunk; re-attach once at finalize()
                self._footer_cache = self._chunks[0][h - sb :].copy()
                self._chunks[0] = self._chunks[0][: h - sb]
                self._total_height -= sb

        y0 = self._sticky_top
        y1 = h - self._sticky_bottom
        if y1 - y0 < 40:
            y0, y1 = 0, h

        prev_body = self._last_gray[y0:y1]
        curr_body = curr_gray[y0:y1]

        dy, norm_mae = find_vertical_shift(
            prev_body, curr_body, strip_height=self.config.scroll_strip_height
        )

        if norm_mae > self.config.scroll_match_threshold:
            return StitchResult(
                status=StitchStatus.TOO_FAST,
                shift_px=dy,
                total_height=self.total_height,
                stitch_count=self._stitch_count,
                match_error=norm_mae,
                message="滚动过快或画面跳变，请微调回滚接上",
            )

        if dy < self.config.scroll_min_shift_px:
            return StitchResult(
                status=StitchStatus.NO_SCROLL,
                shift_px=dy,
                total_height=self.total_height,
                stitch_count=self._stitch_count,
                match_error=norm_mae,
                message="等待向下滚动...",
            )

        # Append only the newly revealed bottom dy rows of the scrollable body
        new_slice = rgb_array[y1 - dy : y1].copy()
        self._chunks.append(new_slice)
        self._total_height += new_slice.shape[0]
        self._stitch_count += 1
        self._last_frame = rgb_array.copy()
        self._last_gray = curr_gray

        if self._sticky_bottom > 0:
            self._footer_cache = rgb_array[h - self._sticky_bottom :].copy()

        return StitchResult(
            status=StitchStatus.STITCHED,
            shift_px=dy,
            total_height=self.total_height,
            stitch_count=self._stitch_count,
            match_error=norm_mae,
            message=f"已无缝拼接 +{dy} px",
        )

    def build_stitched_image(self) -> Image.Image | None:
        """Assemble all stitched slices (+ final sticky footer if any) into one RGB Image."""
        if not self._chunks:
            return None
        parts = list(self._chunks)
        if self._footer_cache is not None:
            parts.append(self._footer_cache)
        full = np.vstack(parts)
        return Image.fromarray(full, mode="RGB")


def smart_split_image(
    img: Image.Image,
    page_aspect_ratio: float = 1.414,
    search_up_ratio: float = 0.18,
    search_down_ratio: float = 0.08,
) -> list[Image.Image]:
    """Split a tall stitched image into clean pages by cutting along whitespace seams.

    Avoids slicing lines of text or figures in half by scanning rows near each
    target page break and choosing the row with minimum variance / ink density.
    """
    w, h = img.size
    target_h = max(120, int(round(w * page_aspect_ratio)))
    if h <= int(target_h * 1.08):
        return [img.copy()]

    gray = np.asarray(img.convert("L"), dtype=np.float32)
    pages: list[Image.Image] = []
    y = 0

    while y < h:
        remaining = h - y
        if remaining <= int(target_h * 1.08):
            pages.append(img.crop((0, y, w, h)))
            break

        ideal = y + target_h
        win_start = max(y + int(target_h * 0.5), ideal - int(target_h * search_up_ratio))
        win_end = min(h - 40, ideal + int(target_h * search_down_ratio))

        if win_end <= win_start:
            cut_y = min(h, ideal)
        else:
            band = gray[win_start:win_end]
            # Background luminance estimate (robust for both light & dark themes)
            bg_val = float(np.percentile(band, 85))
            row_std = np.std(band, axis=1)
            row_ink = np.mean(np.abs(band - bg_val), axis=1)
            # Slight preference for staying closer to ideal height when multiple blank lines tie
            offsets = np.abs(np.arange(win_start, win_end) - ideal) / max(1.0, float(target_h))
            score = row_std + 0.5 * row_ink + 2.0 * offsets
            best_idx = int(np.argmin(score))
            cut_y = win_start + best_idx

        pages.append(img.crop((0, y, w, cut_y)))
        y = cut_y

    return pages


def export_stitched_smart_pdf(
    stitched_image_path: Path,
    output_pdf: Path,
    page_aspect_ratio: float = 1.414,
) -> int:
    """Split a stitched long image cleanly along whitespace seams and save as multi-page PDF.

    Returns the number of PDF pages written.
    """
    with Image.open(stitched_image_path) as im:
        rgb = im.convert("RGB")
        pages = smart_split_image(rgb, page_aspect_ratio=page_aspect_ratio)

    if not pages:
        raise ValueError("长图为空，无法导出 PDF")

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    first, rest = pages[0], pages[1:]
    first.save(
        output_pdf,
        format="PDF",
        resolution=150.0,
        save_all=True,
        append_images=rest,
    )
    return len(pages)
