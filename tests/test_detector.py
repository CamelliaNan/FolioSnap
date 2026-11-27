"""Unit tests for the slide detection, white-screen filtering, stability debounce, dedup, and PDF export."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from ppt_watch_capture.config import CaptureConfig
from ppt_watch_capture.detector import FrameMonitorStateMachine, MonitorState
from ppt_watch_capture.review_dialog import export_images_to_pdf, renumber_and_cleanup
from ppt_watch_capture.stitcher import (
    ScrollStitcher,
    StitchStatus,
    export_stitched_smart_pdf,
    smart_split_image,
)


def _make_slide(seed: int, bg: int = 248) -> np.ndarray:
    """Create a synthetic PPT slide image with distinct geometric blocks."""
    rng = np.random.default_rng(seed)
    img = np.full((360, 640, 3), bg, dtype=np.uint8)
    # Title bar
    img[20:70, 40:600] = [30, 58, 138]
    # Unique content blocks per slide seed
    for _ in range(6):
        x0 = int(rng.integers(40, 460))
        y0 = int(rng.integers(90, 260))
        w = int(rng.integers(80, 160))
        h = int(rng.integers(30, 80))
        color = rng.integers(20, 180, size=3, dtype=np.uint8)
        img[y0 : y0 + h, x0 : x0 + w] = color
    return img


def test_white_and_blank_screens_are_filtered() -> None:
    cfg = CaptureConfig(stability_ms=300)
    sm = FrameMonitorStateMachine(cfg)

    white = np.full((360, 640, 3), 255, dtype=np.uint8)
    near_white = np.full((360, 640, 3), 250, dtype=np.uint8)
    solid_gray = np.full((360, 640, 3), 128, dtype=np.uint8)

    for frame in (white, near_white, solid_gray):
        dec = sm.process_frame(frame, 0.0)
        assert not dec.should_save
        assert dec.state == MonitorState.WHITE_SCREEN


def test_slide_change_stability_debounce_and_dedup() -> None:
    cfg = CaptureConfig(stability_ms=300, enable_dedup=True, capture_first_frame=True)
    sm = FrameMonitorStateMachine(cfg)

    slide1 = _make_slide(1)
    slide2 = _make_slide(2)
    white = np.full((360, 640, 3), 255, dtype=np.uint8)

    # First frame captured immediately
    d0 = sm.process_frame(slide1, 0.0)
    assert d0.should_save

    # Same slide stays idle
    d1 = sm.process_frame(slide1, 0.2)
    assert not d1.should_save
    assert d1.state == MonitorState.IDLE

    # White transition frame ignored
    d2 = sm.process_frame(white, 0.4)
    assert not d2.should_save
    assert d2.state == MonitorState.WHITE_SCREEN

    # New slide appears -> waits for stability (300ms)
    d3 = sm.process_frame(slide2, 0.5)
    assert not d3.should_save
    assert d3.state == MonitorState.WAITING_STABLE

    d4 = sm.process_frame(slide2, 0.7)
    assert not d4.should_save
    assert d4.state == MonitorState.WAITING_STABLE

    # After 300ms stable -> saves!
    d5 = sm.process_frame(slide2, 0.85)
    assert d5.should_save

    # Flipping back to slide1 -> waits for stability, then skipped as duplicate!
    d6 = sm.process_frame(slide1, 1.0)
    assert not d6.should_save
    assert d6.state == MonitorState.WAITING_STABLE

    d7 = sm.process_frame(slide1, 1.35)
    assert not d7.should_save
    assert d7.state == MonitorState.DUPLICATE


def test_renumber_and_pdf_export(tmp_path: Path) -> None:
    paths = []
    for i in range(1, 4):
        p = tmp_path / f"slide_{i:03d}.png"
        Image.fromarray(_make_slide(i)).save(p)
        paths.append(p)

    # Delete middle slide and renumber
    final_paths = renumber_and_cleanup(
        session_dir=tmp_path,
        kept_paths=[paths[0], paths[2]],
        deleted_paths=[paths[1]],
        prefix="slide_",
        renumber=True,
    )
    assert [p.name for p in final_paths] == ["slide_001.png", "slide_002.png"]
    assert not (tmp_path / "slide_003.png").exists()

    pdf_path = tmp_path / "slides.pdf"
    export_images_to_pdf(final_paths, pdf_path)
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 1000


def test_scroll_stitcher_with_sticky_bars_and_too_fast() -> None:
    """Verify vertical scroll stitching, sticky header/footer exclusion, and too-fast warning."""
    rng = np.random.default_rng(42)
    width = 480
    viewport_h = 400
    sticky_top_h = 40
    sticky_bot_h = 30
    body_h = viewport_h - sticky_top_h - sticky_bot_h  # 330px

    # Build a synthetic tall document (900px tall) with distinct horizontal bands & blocks
    doc_h = 900
    doc = np.full((doc_h, width, 3), 246, dtype=np.uint8)
    for y in range(20, doc_h - 40, 45):
        color = rng.integers(30, 150, size=3, dtype=np.uint8)
        x0 = int(rng.integers(20, 120))
        x1 = int(rng.integers(240, 420))
        doc[y : y + 22, x0:x1] = color

    # Fixed sticky header and footer
    header = np.full((sticky_top_h, width, 3), [36, 59, 85], dtype=np.uint8)
    footer = np.full((sticky_bot_h, width, 3), [220, 215, 205], dtype=np.uint8)

    def _view(scroll_y: int) -> np.ndarray:
        return np.vstack([header, doc[scroll_y : scroll_y + body_h], footer])

    cfg = CaptureConfig(capture_mode="scroll", scroll_auto_sticky_detect=True)
    stitcher = ScrollStitcher(cfg)

    r0 = stitcher.process_frame(_view(0))
    assert r0.status == StitchStatus.INITIALIZED
    assert r0.total_height == viewport_h

    # Scroll down by 120px
    r1 = stitcher.process_frame(_view(120))
    assert r1.status == StitchStatus.STITCHED
    assert abs(r1.shift_px - 120) <= 2

    # Scroll down by another 150px (total scroll 270px)
    r2 = stitcher.process_frame(_view(270))
    assert r2.status == StitchStatus.STITCHED
    assert abs(r2.shift_px - 150) <= 2

    # Jump too far (no overlap: +320px > body_h - strip) -> should detect TOO_FAST
    r_fast = stitcher.process_frame(_view(560))
    assert r_fast.status == StitchStatus.TOO_FAST

    # Final stitched image height should equal sticky_top + (330 + 120 + 150) + sticky_bot = 670px
    stitched = stitcher.build_stitched_image()
    assert stitched is not None
    expected_h = sticky_top_h + body_h + 120 + 150 + sticky_bot_h
    assert abs(stitched.height - expected_h) <= 4


def test_smart_split_cuts_on_blank_seam(tmp_path: Path) -> None:
    """Ensure smart_split_image avoids slicing through dark text bands."""
    w, h = 400, 1200
    arr = np.full((h, w, 3), 250, dtype=np.uint8)
    # Place dark text lines every 30px, leaving a wide blank gap at y=540..570
    for y in range(20, h - 20, 30):
        if 535 <= y <= 575:
            continue
        arr[y : y + 18, 30 : w - 30] = 30

    img = Image.fromarray(arr, mode="RGB")
    pages = smart_split_image(img, page_aspect_ratio=1.414)  # target_h ~= 566
    assert len(pages) >= 2
    first_cut = pages[0].height
    # Should land right inside the blank gap (535..575) rather than cutting a dark text band
    assert 535 <= first_cut <= 575

    stitched_file = tmp_path / "long.png"
    img.save(stitched_file)
    pdf_out = tmp_path / "smart.pdf"
    page_count = export_stitched_smart_pdf(stitched_file, pdf_out)
    assert page_count == len(pages)
    assert pdf_out.exists() and pdf_out.stat().st_size > 1000
