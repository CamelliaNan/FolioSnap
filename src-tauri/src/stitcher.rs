//! Pure-Rust vertical scroll stitcher with sticky-bar exclusion and smart whitespace-seam PDF splitting.

use crate::config::CaptureConfig;
use crate::detector::{downsample_gray, is_white_or_blank};
use image::{imageops, RgbaImage};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StitchStatus {
    Initialized,
    Stitched,
    NoScroll,
    TooFast,
    WhiteScreen,
}

#[derive(Debug, Clone)]
pub struct StitchResult {
    pub status: StitchStatus,
    pub shift_px: u32,
    pub total_height: u32,
    pub stitch_count: u32,
    pub message: String,
}

fn to_gray_cropped(rgba: &RgbaImage, left_pad: u32, right_pad: u32) -> (Vec<f32>, usize, usize) {
    let (w, h) = rgba.dimensions();
    let (x0, x1) = if w > left_pad + right_pad + 32 {
        (left_pad, w - right_pad)
    } else {
        (0, w)
    };
    let cw = (x1 - x0) as usize;
    let ch = h as usize;
    let mut out = Vec::with_capacity(cw * ch);
    for y in 0..h {
        for x in x0..x1 {
            let p = rgba.get_pixel(x, y);
            let luma = 0.299 * (p[0] as f32) + 0.587 * (p[1] as f32) + 0.114 * (p[2] as f32);
            out.push(luma);
        }
    }
    (out, cw, ch)
}

fn detect_sticky_bars(prev: &[f32], curr: &[f32], w: usize, h: usize) -> (usize, usize) {
    let mut row_mad = vec![0.0f32; h];
    for y in 0..h {
        let off = y * w;
        let mut s = 0.0f32;
        for x in 0..w {
            s += (prev[off + x] - curr[off + x]).abs();
        }
        row_mad[y] = s / (w.max(1) as f32);
    }

    let mid_start = h / 4;
    let mid_end = (3 * h) / 4;
    let mid_mad: f32 =
        row_mad[mid_start..mid_end].iter().sum::<f32>() / ((mid_end - mid_start).max(1) as f32);
    if mid_mad < 2.5 {
        return (0, 0);
    }

    let max_top = h / 4;
    let mut sticky_top = 0usize;
    for y in 0..max_top {
        if row_mad[y] < 1.5 {
            sticky_top = y + 1;
        } else {
            break;
        }
    }

    let max_bottom = h / 5;
    let mut sticky_bottom = 0usize;
    for i in 0..max_bottom {
        if row_mad[h - 1 - i] < 1.5 {
            sticky_bottom = i + 1;
        } else {
            break;
        }
    }

    if sticky_top < 4 {
        sticky_top = 0;
    }
    if sticky_bottom < 4 {
        sticky_bottom = 0;
    }
    (sticky_top, sticky_bottom)
}

fn patch_std(buf: &[f32], w: usize, y0: usize, sh: usize) -> f32 {
    let n = (w * sh).max(1) as f32;
    let mut sum = 0.0f32;
    for y in y0..(y0 + sh) {
        let off = y * w;
        for x in 0..w {
            sum += buf[off + x];
        }
    }
    let mean = sum / n;
    let mut var = 0.0f32;
    for y in y0..(y0 + sh) {
        let off = y * w;
        for x in 0..w {
            let d = buf[off + x] - mean;
            var += d * d;
        }
    }
    (var / n).sqrt()
}

/// Compute mean absolute difference over the FULL overlapping region for a given downward shift `dy`.
/// Verifying across the entire overlap (not just a thin strip) eliminates false locks on
/// repetitive long tables with identical row borders and column grids.
fn full_overlap_mae(
    prev_body: &[f32],
    curr_body: &[f32],
    w: usize,
    h: usize,
    dy: usize,
    y_step: usize,
    x_step: usize,
) -> f64 {
    if dy >= h {
        return 1.0;
    }
    let overlap_h = h - dy;
    if overlap_h < 24 {
        return 1.0;
    }
    let mut sum = 0.0f64;
    let mut cnt = 0u64;
    let mut y = 0usize;
    while y < overlap_h {
        let p_off = (dy + y) * w;
        let c_off = y * w;
        let mut x = 0usize;
        while x < w {
            sum += (prev_body[p_off + x] - curr_body[c_off + x]).abs() as f64;
            cnt += 1;
            x += x_step;
        }
        y += y_step;
    }
    if cnt == 0 {
        return 1.0;
    }
    (sum / (cnt as f64)) / 255.0
}

pub fn find_vertical_shift(
    prev_body: &[f32],
    curr_body: &[f32],
    w: usize,
    h: usize,
    strip_height: usize,
) -> (usize, f64) {
    if h < 48 || w == 0 {
        return (0, 1.0);
    }
    // Use a tall anchor strip (~30% of viewport, up to 140px) to span multiple table rows
    let sh = strip_height.max(110).min((h / 3).max(24));
    let margin = (h / 24).min(8);

    let candidates_y = [
        h.saturating_sub(sh + margin),
        ((h as f32 * 0.62) as usize).saturating_sub(sh / 2),
        ((h as f32 * 0.42) as usize).saturating_sub(sh / 2),
    ];
    let mut orig_y = candidates_y[0].min(h - sh);
    for &cy in &candidates_y {
        let cy = cy.min(h - sh);
        if patch_std(prev_body, w, cy, sh) >= 4.0 {
            orig_y = cy;
            break;
        }
    }

    // 1. Coarse strip search (step 4px) collecting ALL candidate shifts
    let step = 4usize;
    let mut coarse: Vec<(usize, f32)> = Vec::with_capacity(orig_y / step + 2);
    let mut y = 0usize;
    while y <= orig_y {
        let mut sum = 0.0f32;
        let mut cnt = 0u32;
        let mut dy_i = 0usize;
        while dy_i < sh {
            let p_off = (orig_y + dy_i) * w;
            let c_off = (y + dy_i) * w;
            let mut x = 0usize;
            while x < w {
                sum += (prev_body[p_off + x] - curr_body[c_off + x]).abs();
                cnt += 1;
                x += 4;
            }
            dy_i += 2;
        }
        let err = sum / (cnt.max(1) as f32);
        let shift = orig_y - y;
        coarse.push((shift, err));
        y += step;
    }

    // Sort by strip error and pick up to 8 well-separated candidate shifts (including local minima)
    coarse.sort_by(|a, b| a.1.partial_cmp(&b.1).unwrap_or(std::cmp::Ordering::Equal));
    let mut top_shifts: Vec<usize> = Vec::with_capacity(8);
    for (shift, _) in coarse {
        if top_shifts.iter().all(|&s| s.abs_diff(shift) >= 12) {
            top_shifts.push(shift);
            if top_shifts.len() >= 8 {
                break;
            }
        }
    }
    if top_shifts.is_empty() {
        return (0, 1.0);
    }

    // 2. Verify each candidate shift over the ENTIRE overlapping region!
    // This completely prevents off-by-N-row errors on repetitive tables.
    let mut best_shift = top_shifts[0];
    let mut best_full_mae = f64::MAX;
    for &cand_shift in &top_shifts {
        let mae = full_overlap_mae(prev_body, curr_body, w, h, cand_shift, 4, 4);
        if mae < best_full_mae {
            best_full_mae = mae;
            best_shift = cand_shift;
        }
    }

    // 3. Fine 1px refinement around best_shift using dense full-overlap verification
    let max_shift = h.saturating_sub(24);
    let fine_start = best_shift.saturating_sub(step + 2);
    let fine_end = (best_shift + step + 2).min(max_shift);
    let mut refined_shift = best_shift;
    let mut refined_mae = f64::MAX;

    for s in fine_start..=fine_end {
        let mae = full_overlap_mae(prev_body, curr_body, w, h, s, 2, 2);
        if mae < refined_mae {
            refined_mae = mae;
            refined_shift = s;
        }
    }

    (refined_shift, refined_mae)
}

pub struct ScrollStitcher {
    config: CaptureConfig,
    chunks: Vec<RgbaImage>,
    last_gray: Option<(Vec<f32>, usize, usize)>,
    sticky_top: usize,
    sticky_bottom: usize,
    sticky_locked: bool,
    footer_cache: Option<RgbaImage>,
    stitch_count: u32,
    total_height: u32,
}

impl ScrollStitcher {
    pub fn new(config: CaptureConfig) -> Self {
        Self {
            config,
            chunks: Vec::new(),
            last_gray: None,
            sticky_top: 0,
            sticky_bottom: 0,
            sticky_locked: false,
            footer_cache: None,
            stitch_count: 0,
            total_height: 0,
        }
    }

    pub fn total_height(&self) -> u32 {
        let extra = self.footer_cache.as_ref().map(|f| f.height()).unwrap_or(0);
        self.total_height + extra
    }

    pub fn stitch_count(&self) -> u32 {
        self.stitch_count
    }

    pub fn process_frame(&mut self, rgba: &RgbaImage) -> StitchResult {
        let gray_small = downsample_gray(rgba, 256);
        let (is_blank, _, _) = is_white_or_blank(&gray_small, &self.config);
        if is_blank {
            return StitchResult {
                status: StitchStatus::WhiteScreen,
                shift_px: 0,
                total_height: self.total_height(),
                stitch_count: self.stitch_count,
                message: "白屏/加载中，已暂缓拼接".into(),
            };
        }

        let (curr_gray, cw, ch) = to_gray_cropped(rgba, 8, 24);
        let (w, h) = rgba.dimensions();

        if self.last_gray.is_none() {
            self.chunks.push(rgba.clone());
            self.last_gray = Some((curr_gray, cw, ch));
            self.total_height = h;
            self.stitch_count = 1;
            return StitchResult {
                status: StitchStatus::Initialized,
                shift_px: h,
                total_height: self.total_height(),
                stitch_count: self.stitch_count,
                message: "已捕获起始画面，请向下滚动".into(),
            };
        }

        let (prev_gray, pw, ph) = self.last_gray.as_ref().unwrap();
        if *pw != cw || *ph != ch {
            return StitchResult {
                status: StitchStatus::TooFast,
                shift_px: 0,
                total_height: self.total_height(),
                stitch_count: self.stitch_count,
                message: "选区尺寸发生变化".into(),
            };
        }

        // Quick stationary check
        let mut qsum = 0.0f32;
        let mut qcnt = 0u32;
        let mut idx = 0usize;
        while idx < curr_gray.len() {
            qsum += (curr_gray[idx] - prev_gray[idx]).abs();
            qcnt += 1;
            idx += 16;
        }
        if (qsum / (qcnt.max(1) as f32)) / 255.0 < 0.004 {
            return StitchResult {
                status: StitchStatus::NoScroll,
                shift_px: 0,
                total_height: self.total_height(),
                stitch_count: self.stitch_count,
                message: "等待向下滚动...".into(),
            };
        }

        if self.config.scroll_auto_sticky_detect && !self.sticky_locked {
            let (st, sb) = detect_sticky_bars(prev_gray, &curr_gray, cw, ch);
            self.sticky_top = st;
            self.sticky_bottom = sb;
            self.sticky_locked = true;
            if sb > 0 && !self.chunks.is_empty() {
                let first = &self.chunks[0];
                let keep_h = first.height().saturating_sub(sb as u32);
                let footer = imageops::crop_imm(first, 0, keep_h, w, sb as u32).to_image();
                let trimmed = imageops::crop_imm(first, 0, 0, w, keep_h).to_image();
                self.footer_cache = Some(footer);
                self.chunks[0] = trimmed;
                self.total_height = self.total_height.saturating_sub(sb as u32);
            }
        }

        let (y0, y1) = if ch > self.sticky_top + self.sticky_bottom + 40 {
            (self.sticky_top, ch - self.sticky_bottom)
        } else {
            (0, ch)
        };

        let body_h = y1 - y0;
        let prev_body = &prev_gray[y0 * cw..y1 * cw];
        let curr_body = &curr_gray[y0 * cw..y1 * cw];

        let (dy, norm_mae) = find_vertical_shift(
            prev_body,
            curr_body,
            cw,
            body_h,
            self.config.scroll_strip_height as usize,
        );

        if norm_mae > self.config.scroll_match_threshold {
            return StitchResult {
                status: StitchStatus::TooFast,
                shift_px: dy as u32,
                total_height: self.total_height(),
                stitch_count: self.stitch_count,
                message: "滚动过快或画面跳变，请微调回滚接上".into(),
            };
        }

        if (dy as u32) < self.config.scroll_min_shift_px {
            return StitchResult {
                status: StitchStatus::NoScroll,
                shift_px: dy as u32,
                total_height: self.total_height(),
                stitch_count: self.stitch_count,
                message: "等待向下滚动...".into(),
            };
        }

        let slice_y = (y1 - dy) as u32;
        let new_slice = imageops::crop_imm(rgba, 0, slice_y, w, dy as u32).to_image();
        self.total_height += dy as u32;
        self.stitch_count += 1;
        self.chunks.push(new_slice);
        self.last_gray = Some((curr_gray, cw, ch));

        if self.sticky_bottom > 0 {
            let sb = self.sticky_bottom as u32;
            self.footer_cache = Some(imageops::crop_imm(rgba, 0, h - sb, w, sb).to_image());
        }

        StitchResult {
            status: StitchStatus::Stitched,
            shift_px: dy as u32,
            total_height: self.total_height(),
            stitch_count: self.stitch_count,
            message: format!("已无缝拼接 +{} px", dy),
        }
    }

    pub fn build_stitched_image(&self) -> Option<RgbaImage> {
        if self.chunks.is_empty() {
            return None;
        }
        let w = self.chunks[0].width();
        let total_h = self.total_height();
        let mut out = RgbaImage::new(w, total_h);
        let mut y_off = 0u32;
        for chunk in &self.chunks {
            imageops::replace(&mut out, chunk, 0, y_off as i64);
            y_off += chunk.height();
        }
        if let Some(footer) = &self.footer_cache {
            imageops::replace(&mut out, footer, 0, y_off as i64);
        }
        Some(out)
    }
}

/// Estimate dominant background RGBA color from the bottom edge of a slice.
fn estimate_bg_rgba(slice: &RgbaImage) -> image::Rgba<u8> {
    let (w, h) = slice.dimensions();
    if w == 0 || h == 0 {
        return image::Rgba([255, 255, 255, 255]);
    }
    let y = h.saturating_sub(1);
    let mut rs = Vec::new();
    let mut gs = Vec::new();
    let mut bs = Vec::new();
    for x in (0..w).step_by(4) {
        let p = slice.get_pixel(x, y);
        rs.push(p[0]);
        gs.push(p[1]);
        bs.push(p[2]);
    }
    rs.sort_unstable();
    gs.sort_unstable();
    bs.sort_unstable();
    let mid = rs.len() / 2;
    image::Rgba([rs[mid], gs[mid], bs[mid], 255])
}

/// Pad a slice (height <= page_h) onto a uniform (w, page_h) page canvas using its background color.
fn pad_to_uniform_page(slice: &RgbaImage, page_h: u32) -> RgbaImage {
    let (w, sh) = slice.dimensions();
    if sh == page_h {
        return slice.clone();
    }
    let bg = estimate_bg_rgba(slice);
    let mut page = RgbaImage::from_pixel(w, page_h, bg);
    let copy_h = sh.min(page_h);
    let cropped = imageops::crop_imm(slice, 0, 0, w, copy_h).to_image();
    imageops::replace(&mut page, &cropped, 0, 0);
    page
}

/// Split a tall stitched image into uniform-sized pages (w x page_h) by cutting
/// along minimum-ink whitespace seams at or above each page boundary so text is never sliced.
pub fn smart_split_image(img: &RgbaImage, page_aspect_ratio: f64) -> Vec<RgbaImage> {
    let (w, h) = img.dimensions();
    let target_h = ((w as f64) * page_aspect_ratio).round().max(120.0) as u32;
    if h <= target_h {
        return vec![pad_to_uniform_page(img, target_h)];
    }

    let gray = image::DynamicImage::ImageRgba8(img.clone()).into_luma8();
    let mut pages = Vec::new();
    let mut y = 0u32;

    while y < h {
        let remaining = h - y;
        if remaining <= target_h {
            let slice = imageops::crop_imm(img, 0, y, w, remaining).to_image();
            pages.push(pad_to_uniform_page(&slice, target_h));
            break;
        }

        // Search strictly at or above y + target_h so every slice fits inside uniform page_h
        let max_cut = (y + target_h).min(h);
        let search_span = ((target_h as f64) * 0.22) as u32;
        let win_start = (y + (target_h / 2)).max(max_cut.saturating_sub(search_span));
        let win_end = max_cut;

        let cut_y = if win_end <= win_start {
            max_cut
        } else {
            let mut sample = Vec::new();
            for ry in (win_start..win_end).step_by(2) {
                for rx in (0..w).step_by(8) {
                    sample.push(gray.get_pixel(rx, ry)[0]);
                }
            }
            sample.sort_unstable();
            let bg_val = if sample.is_empty() {
                245.0f64
            } else {
                sample[(sample.len() * 85) / 100] as f64
            };

            let mut best_y = max_cut;
            let mut best_score = f64::MAX;
            for ry in win_start..=win_end.saturating_sub(1) {
                let mut sum = 0.0f64;
                let mut ink = 0.0f64;
                for rx in 0..w {
                    let v = gray.get_pixel(rx, ry)[0] as f64;
                    sum += v;
                    ink += (v - bg_val).abs();
                }
                let mean = sum / (w as f64);
                let mut var = 0.0f64;
                for rx in 0..w {
                    let d = (gray.get_pixel(rx, ry)[0] as f64) - mean;
                    var += d * d;
                }
                let std_dev = (var / (w as f64)).sqrt();
                let avg_ink = ink / (w as f64);
                // Slight preference for cutting closer to max_cut when multiple blank lines tie
                let dist_pen = ((max_cut - ry) as f64) / (target_h as f64);
                let score = std_dev + 0.5 * avg_ink + 1.5 * dist_pen;
                if score < best_score {
                    best_score = score;
                    best_y = ry;
                }
            }
            best_y.max(y + 1)
        };

        let slice = imageops::crop_imm(img, 0, y, w, cut_y - y).to_image();
        pages.push(pad_to_uniform_page(&slice, target_h));
        y = cut_y;
    }

    pages
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::Rgba;

    #[test]
    fn test_scroll_stitcher_sticky_and_smart_split() {
        let w = 360u32;
        let vh = 320u32;
        let st_h = 32u32;
        let sb_h = 24u32;
        let body_h = vh - st_h - sb_h;

        let mut doc = RgbaImage::from_pixel(w, 800, Rgba([246, 244, 239, 255]));
        for y in (16..760).step_by(36) {
            let x0 = ((y * 37) % 100) + 16;
            let c = Rgba([((y * 13) % 140 + 30) as u8, 60, 100, 255]);
            for dy in 0..18 {
                for x in x0..(x0 + 180).min(w - 30) {
                    doc.put_pixel(x, y + dy, c);
                }
            }
        }

        let header = RgbaImage::from_pixel(w, st_h, Rgba([36, 59, 85, 255]));
        let footer = RgbaImage::from_pixel(w, sb_h, Rgba([220, 215, 205, 255]));

        let view = |sy: u32| -> RgbaImage {
            let mut out = RgbaImage::new(w, vh);
            imageops::replace(&mut out, &header, 0, 0);
            let slice = imageops::crop_imm(&doc, 0, sy, w, body_h).to_image();
            imageops::replace(&mut out, &slice, 0, st_h as i64);
            imageops::replace(&mut out, &footer, 0, (st_h + body_h) as i64);
            out
        };

        let mut cfg = CaptureConfig::default();
        cfg.scroll_auto_sticky_detect = true;
        let mut stitcher = ScrollStitcher::new(cfg);

        assert_eq!(stitcher.process_frame(&view(0)).status, StitchStatus::Initialized);
        let r1 = stitcher.process_frame(&view(100));
        assert_eq!(r1.status, StitchStatus::Stitched);
        assert!((r1.shift_px as i32 - 100).abs() <= 2);

        let r2 = stitcher.process_frame(&view(220));
        assert_eq!(r2.status, StitchStatus::Stitched);
        assert!((r2.shift_px as i32 - 120).abs() <= 2);

        let full = stitcher.build_stitched_image().unwrap();
        let expected_h = st_h + body_h + 220 + sb_h;
        assert!((full.height() as i32 - expected_h as i32).abs() <= 4);

        let pages = smart_split_image(&full, 1.0);
        assert!(pages.len() >= 2);
        // Every page must have identical uniform dimensions (w x w)
        for p in &pages {
            assert_eq!(p.dimensions(), (w, w));
        }
    }

    #[test]
    fn test_repetitive_long_table_stitching_accuracy() {
        // Simulate a long table where every 38px row has identical grid lines & borders,
        // differing only in small unique cell marks per row.
        let w = 480u32;
        let row_h = 38u32;
        let num_rows = 30u32;
        let doc_h = row_h * num_rows;
        let vh = 380u32;

        let mut doc = RgbaImage::from_pixel(w, doc_h, Rgba([252, 251, 248, 255]));
        for r in 0..num_rows {
            let y0 = r * row_h;
            // Identical horizontal border + vertical column borders
            for x in 10..(w - 30) {
                doc.put_pixel(x, y0, Rgba([210, 204, 194, 255]));
            }
            for &cx in &[10u32, 90, 200, 320, w - 31] {
                for y in y0..(y0 + row_h) {
                    doc.put_pixel(cx, y, Rgba([210, 204, 194, 255]));
                }
            }
            // Unique compact cell glyph pattern per row (binary-like blocks)
            for bit in 0..6u32 {
                if ((r + 1) & (1 << bit)) != 0 {
                    let bx = 110 + bit * 28;
                    for dy in 12..24 {
                        for dx in 0..16 {
                            doc.put_pixel(bx + dx, y0 + dy, Rgba([30, 30, 28, 255]));
                        }
                    }
                }
            }
        }

        let cfg = CaptureConfig::default();
        let mut stitcher = ScrollStitcher::new(cfg);
        let shifts = [0u32, 114, 228, 342, 494];
        for (i, &sy) in shifts.iter().enumerate() {
            let view = imageops::crop_imm(&doc, 0, sy, w, vh).to_image();
            let res = stitcher.process_frame(&view);
            if i == 0 {
                assert_eq!(res.status, StitchStatus::Initialized);
            } else {
                assert_eq!(res.status, StitchStatus::Stitched);
                let expected_dy = sy - shifts[i - 1];
                assert!(
                    (res.shift_px as i32 - expected_dy as i32).abs() <= 1,
                    "row shift mismatch: got {}, expected {}",
                    res.shift_px,
                    expected_dy
                );
            }
        }
    }
}
