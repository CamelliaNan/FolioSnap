//! Pure-Rust slide change detector: white-screen filter, stability debounce, and 16x16 dHash dedup.

use crate::config::CaptureConfig;
use image::{GrayImage, RgbaImage};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MonitorState {
    Idle,
    WaitingStable,
    WhiteScreen,
    Duplicate,
}

#[derive(Debug, Clone)]
pub struct CaptureDecision {
    pub should_save: bool,
    pub state: MonitorState,
    pub reason: &'static str,
    pub change_ratio: f64,
}

/// Fast zero-clone RGBA -> downsampled grayscale conversion using nearest-grid sampling.
/// Preserves crisp thin text strokes (unlike Triangle blur) and runs ~50x faster on Retina frames.
pub fn downsample_gray(rgba: &RgbaImage, target_w: u32) -> GrayImage {
    let (w, h) = rgba.dimensions();
    if w == 0 || h == 0 {
        return GrayImage::new(1, 1);
    }
    let out_w = w.min(target_w.max(1));
    let out_h = if w > out_w {
        ((h as f64) * (out_w as f64 / w as f64)).round().max(1.0) as u32
    } else {
        h
    };
    let raw = rgba.as_raw();
    let mut buf = Vec::with_capacity((out_w * out_h) as usize);
    for oy in 0..out_h {
        let sy = ((oy as u64) * (h as u64) / (out_h as u64)) as usize;
        let row_off = sy * (w as usize) * 4;
        for ox in 0..out_w {
            let sx = ((ox as u64) * (w as u64) / (out_w as u64)) as usize;
            let idx = row_off + sx * 4;
            let r = raw[idx] as u32;
            let g = raw[idx + 1] as u32;
            let b = raw[idx + 2] as u32;
            let luma = ((77 * r + 150 * g + 29 * b) >> 8) as u8;
            buf.push(luma);
        }
    }
    GrayImage::from_raw(out_w, out_h, buf).unwrap_or_else(|| GrayImage::new(1, 1))
}

pub fn is_white_or_blank(gray: &GrayImage, cfg: &CaptureConfig) -> (bool, f64, f64) {
    let raw = gray.as_raw();
    if raw.is_empty() {
        return (true, 1.0, 0.0);
    }
    let n = raw.len() as f64;
    let mut white_cnt = 0usize;
    let mut sum = 0.0f64;
    for &p in raw {
        if p >= cfg.white_pixel_threshold {
            white_cnt += 1;
        }
        sum += p as f64;
    }
    let mean = sum / n;
    let mut var_sum = 0.0f64;
    for &p in raw {
        let d = (p as f64) - mean;
        var_sum += d * d;
    }
    let std_dev = (var_sum / n).sqrt();
    let white_ratio = (white_cnt as f64) / n;
    let is_blank = white_ratio >= cfg.white_ratio_threshold || std_dev < cfg.min_std_dev;
    (is_blank, white_ratio, std_dev)
}

pub fn compute_change_ratio(a: &GrayImage, b: &GrayImage, pixel_diff: i16) -> f64 {
    if a.dimensions() != b.dimensions() {
        return 1.0;
    }
    let ra = a.as_raw();
    let rb = b.as_raw();
    if ra.is_empty() {
        return 0.0;
    }
    let changed = ra
        .iter()
        .zip(rb.iter())
        .filter(|(&pa, &pb)| (pa as i16 - pb as i16).abs() > pixel_diff)
        .count();
    (changed as f64) / (ra.len() as f64)
}

/// Fast 256-bit (16x16) difference hash using zero-clone cell box-averaging.
/// Preserves small text/shape differences accurately while running < 0.3ms on Retina frames.
pub fn compute_dhash(rgba: &RgbaImage) -> [u64; 4] {
    let (w, h) = rgba.dimensions();
    if w == 0 || h == 0 {
        return [0u64; 4];
    }
    let w_us = w as usize;
    let h_us = h as usize;
    let raw = rgba.as_raw();
    let step_x = (w_us / 340).max(1);
    let step_y = (h_us / 320).max(1);
    let mut small = [0u8; 17 * 16];

    for cy in 0..16usize {
        let y0 = (cy * h_us) / 16;
        let y1 = (((cy + 1) * h_us) / 16).max(y0 + 1).min(h_us);
        for cx in 0..17usize {
            let x0 = (cx * w_us) / 17;
            let x1 = (((cx + 1) * w_us) / 17).max(x0 + 1).min(w_us);
            let mut sum = 0u64;
            let mut cnt = 0u64;
            let mut y = y0;
            while y < y1 {
                let row_off = y * w_us * 4;
                let mut x = x0;
                while x < x1 {
                    let idx = row_off + x * 4;
                    let r = raw[idx] as u64;
                    let g = raw[idx + 1] as u64;
                    let b = raw[idx + 2] as u64;
                    sum += (77 * r + 150 * g + 29 * b) >> 8;
                    cnt += 1;
                    x += step_x;
                }
                y += step_y;
            }
            small[cy * 17 + cx] = if cnt > 0 { (sum / cnt) as u8 } else { 0 };
        }
    }

    let mut bits = [0u64; 4];
    let mut idx = 0usize;
    for y in 0..16usize {
        for x in 0..16usize {
            let left = small[y * 17 + x];
            let right = small[y * 17 + x + 1];
            if right > left {
                bits[idx / 64] |= 1u64 << (idx % 64);
            }
            idx += 1;
        }
    }
    bits
}

pub fn hamming_distance(a: &[u64; 4], b: &[u64; 4]) -> u32 {
    (a[0] ^ b[0]).count_ones()
        + (a[1] ^ b[1]).count_ones()
        + (a[2] ^ b[2]).count_ones()
        + (a[3] ^ b[3]).count_ones()
}

pub struct FrameMonitorStateMachine {
    config: CaptureConfig,
    last_saved_gray: Option<GrayImage>,
    saved_hashes: Vec<[u64; 4]>,
    candidate_gray: Option<GrayImage>,
    candidate_since_s: Option<f64>,
    change_started_s: Option<f64>,
    has_captured_any: bool,
}

impl FrameMonitorStateMachine {
    pub fn new(config: CaptureConfig) -> Self {
        Self {
            config,
            last_saved_gray: None,
            saved_hashes: Vec::new(),
            candidate_gray: None,
            candidate_since_s: None,
            change_started_s: None,
            has_captured_any: false,
        }
    }

    pub fn register_manual_capture(&mut self, rgba: &RgbaImage) {
        self.last_saved_gray = Some(downsample_gray(rgba, 320));
        self.saved_hashes.push(compute_dhash(rgba));
        self.candidate_gray = None;
        self.candidate_since_s = None;
        self.change_started_s = None;
        self.has_captured_any = true;
    }

    fn is_duplicate(&self, h: &[u64; 4]) -> bool {
        if !self.config.enable_dedup || self.saved_hashes.is_empty() {
            return false;
        }
        let thresh = self.config.dedup_hamming_threshold;
        self.saved_hashes
            .iter()
            .any(|prev| hamming_distance(h, prev) <= thresh)
    }

    pub fn process_frame(&mut self, rgba: &RgbaImage, timestamp_s: f64) -> CaptureDecision {
        let gray = downsample_gray(rgba, 320);
        let (is_blank, _, _) = is_white_or_blank(&gray, &self.config);

        if is_blank {
            self.candidate_gray = None;
            self.candidate_since_s = None;
            self.change_started_s = None;
            return CaptureDecision {
                should_save: false,
                state: MonitorState::WhiteScreen,
                reason: "白屏/空白画面已忽略",
                change_ratio: 0.0,
            };
        }

        if !self.has_captured_any {
            self.last_saved_gray = Some(gray);
            self.saved_hashes.push(compute_dhash(rgba));
            self.has_captured_any = true;
            if self.config.capture_first_frame {
                return CaptureDecision {
                    should_save: true,
                    state: MonitorState::Idle,
                    reason: "已截取首帧",
                    change_ratio: 1.0,
                };
            } else {
                return CaptureDecision {
                    should_save: false,
                    state: MonitorState::Idle,
                    reason: "已记录初始基准画面",
                    change_ratio: 0.0,
                };
            }
        }

        let last_gray = self.last_saved_gray.as_ref().unwrap();
        let pixel_diff = self.config.change_pixel_diff.min(12);
        let change_ratio = compute_change_ratio(&gray, last_gray, pixel_diff);

        if change_ratio < self.config.change_ratio_threshold {
            self.candidate_gray = None;
            self.candidate_since_s = None;
            self.change_started_s = None;
            return CaptureDecision {
                should_save: false,
                state: MonitorState::Idle,
                reason: "监控中，等待画面变化",
                change_ratio,
            };
        }

        let stability_s = (self.config.stability_ms as f64) / 1000.0;
        let max_wait_s = (stability_s * 2.0).max(0.55);
        let stable_thresh = self.config.stability_max_diff.max(0.008);

        if self.change_started_s.is_none() {
            self.change_started_s = Some(timestamp_s);
        }
        let total_wait_s = timestamp_s - self.change_started_s.unwrap_or(timestamp_s);

        match (&self.candidate_gray, self.candidate_since_s) {
            (None, _) | (_, None) => {
                self.candidate_gray = Some(gray.clone());
                self.candidate_since_s = Some(timestamp_s);
                if stability_s > 0.0 {
                    return CaptureDecision {
                        should_save: false,
                        state: MonitorState::WaitingStable,
                        reason: "检测到变化，等待画面稳定...",
                        change_ratio,
                    };
                }
            }
            (Some(cand), Some(_)) => {
                let step_diff = compute_change_ratio(&gray, cand, pixel_diff);
                if step_diff > stable_thresh && total_wait_s < max_wait_s {
                    self.candidate_gray = Some(gray.clone());
                    self.candidate_since_s = Some(timestamp_s);
                    return CaptureDecision {
                        should_save: false,
                        state: MonitorState::WaitingStable,
                        reason: "画面动画/加载中，继续等待稳定...",
                        change_ratio,
                    };
                }
            }
        }

        let elapsed = timestamp_s - self.candidate_since_s.unwrap_or(timestamp_s);
        if elapsed < stability_s && total_wait_s < max_wait_s {
            return CaptureDecision {
                should_save: false,
                state: MonitorState::WaitingStable,
                reason: "检测到变化，等待画面稳定...",
                change_ratio,
            };
        }

        let frame_hash = compute_dhash(rgba);
        if self.is_duplicate(&frame_hash) {
            self.last_saved_gray = Some(gray);
            self.candidate_gray = None;
            self.candidate_since_s = None;
            self.change_started_s = None;
            return CaptureDecision {
                should_save: false,
                state: MonitorState::Duplicate,
                reason: "检测到重复页面（已去重跳过）",
                change_ratio,
            };
        }

        self.last_saved_gray = Some(gray);
        self.saved_hashes.push(frame_hash);
        self.candidate_gray = None;
        self.candidate_since_s = None;
        self.change_started_s = None;
        CaptureDecision {
            should_save: true,
            state: MonitorState::Idle,
            reason: "画面变化已稳定，自动截取成功",
            change_ratio,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::Rgba;

    fn make_slide(seed: u32) -> RgbaImage {
        let mut img = RgbaImage::from_pixel(320, 180, Rgba([248, 246, 240, 255]));
        for y in 10..35 {
            for x in 20..300 {
                img.put_pixel(x, y, Rgba([36, 59, 85, 255]));
            }
        }
        for i in 0..5u32 {
            let x0 = ((seed * 53 + i * 47) % 180) + 20;
            let y0 = ((seed * 31 + i * 29) % 100) + 45;
            let c = Rgba([((seed * 40 + i * 30) % 180) as u8, 80, 120, 255]);
            for y in y0..(y0 + 24).min(175) {
                for x in x0..(x0 + 70).min(310) {
                    img.put_pixel(x, y, c);
                }
            }
        }
        img
    }

    #[test]
    fn test_white_filter_stability_and_dedup() {
        let mut cfg = CaptureConfig::default();
        cfg.stability_ms = 300;
        let mut sm = FrameMonitorStateMachine::new(cfg);

        let white = RgbaImage::from_pixel(320, 180, Rgba([255, 255, 255, 255]));
        let s1 = make_slide(1);
        let s2 = make_slide(2);

        let dw = sm.process_frame(&white, 0.0);
        assert!(!dw.should_save);
        assert_eq!(dw.state, MonitorState::WhiteScreen);

        let d0 = sm.process_frame(&s1, 0.1);
        assert!(d0.should_save);

        let d1 = sm.process_frame(&s2, 0.2);
        assert!(!d1.should_save);
        assert_eq!(d1.state, MonitorState::WaitingStable);

        let d2 = sm.process_frame(&s2, 0.55);
        assert!(d2.should_save);

        // Back-flip to s1 -> skipped as duplicate after stability window
        let _ = sm.process_frame(&s1, 0.7);
        let d3 = sm.process_frame(&s1, 1.05);
        assert!(!d3.should_save);
        assert_eq!(d3.state, MonitorState::Duplicate);
    }
}
