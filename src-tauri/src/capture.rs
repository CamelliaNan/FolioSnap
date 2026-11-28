//! Cross-platform screen capture, monitor snapshots, and page/scroll background workers.

use crate::config::{CaptureConfig, CaptureRegion, ScrollSubmode};
use crate::detector::{FrameMonitorStateMachine, MonitorState};
#[cfg(target_os = "macos")]
use crate::macos_utils;
use crate::stitcher::{ScrollStitcher, StitchStatus};
use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
#[cfg(not(target_os = "macos"))]
use enigo::{Axis, Coordinate, Enigo, Mouse, Settings};
use image::{
    codecs::jpeg::JpegEncoder,
    codecs::png::{CompressionType, FilterType as PngFilterType, PngEncoder},
    imageops, ImageEncoder, RgbaImage,
};
use serde::Serialize;
use std::path::{Path, PathBuf};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Mutex,
};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter};
use xcap::Monitor;

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct MonitorSnapshot {
    pub monitor_id: u32,
    pub name: String,
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
    pub scale_factor: f32,
    /// Monitor bounds in Qt/Tauri logical points (handles macOS vs Windows coordinate conventions)
    pub logical_x: f64,
    pub logical_y: f64,
    pub logical_w: f64,
    pub logical_h: f64,
    pub data_url: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SlideCapturedEvent {
    pub path: String,
    pub count: usize,
    pub thumb_data_url: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ScrollStitchedEvent {
    pub total_height: u32,
    pub stitch_count: u32,
    pub thumb_data_url: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct MonitorStatusEvent {
    pub text: String,
    pub color: String,
}

pub fn encode_rgba_data_url(img: &RgbaImage, max_w: Option<u32>, jpeg_quality: Option<u8>) -> Result<String, String> {
    let resized = if let Some(mw) = max_w {
        if img.width() > mw {
            let mh = ((img.height() as f64) * (mw as f64 / img.width() as f64))
                .round()
                .max(1.0) as u32;
            imageops::resize(img, mw, mh, imageops::FilterType::Triangle)
        } else {
            img.clone()
        }
    } else {
        img.clone()
    };

    let mut buf = Vec::new();
    if let Some(q) = jpeg_quality {
        let rgb = image::DynamicImage::ImageRgba8(resized).to_rgb8();
        let mut enc = JpegEncoder::new_with_quality(&mut buf, q);
        enc.encode(
            rgb.as_raw(),
            rgb.width(),
            rgb.height(),
            image::ExtendedColorType::Rgb8,
        )
        .map_err(|e| e.to_string())?;
        Ok(format!("data:image/jpeg;base64,{}", BASE64.encode(&buf)))
    } else {
        let enc = PngEncoder::new(&mut buf);
        enc.write_image(
            resized.as_raw(),
            resized.width(),
            resized.height(),
            image::ExtendedColorType::Rgba8,
        )
        .map_err(|e| e.to_string())?;
        Ok(format!("data:image/png;base64,{}", BASE64.encode(&buf)))
    }
}

pub fn capture_all_monitor_snapshots() -> Result<Vec<MonitorSnapshot>, String> {
    let monitors = Monitor::all().map_err(|e| format!("获取显示器列表失败: {e}"))?;
    let mut snapshots = Vec::with_capacity(monitors.len());
    for mon in monitors {
        let img = mon.capture_image().map_err(|e| format!("截屏失败: {e}"))?;
        let data_url = encode_rgba_data_url(&img, None, Some(96))?;
        let x = mon.x().map_err(|e| e.to_string())?;
        let y = mon.y().map_err(|e| e.to_string())?;
        let scale = mon.scale_factor().unwrap_or(1.0).max(0.5);

        // On macOS, xcap mon.x()/y()/width()/height() are in logical points while capture_image() is Retina physical pixels.
        // On Windows, xcap mon.x()/y() and capture_image() are in physical pixels.
        #[cfg(target_os = "macos")]
        let (logical_x, logical_y, logical_w, logical_h) = (
            x as f64,
            y as f64,
            mon.width().map(|w| w as f64).unwrap_or((img.width() as f64) / (scale as f64)),
            mon.height().map(|h| h as f64).unwrap_or((img.height() as f64) / (scale as f64)),
        );
        #[cfg(not(target_os = "macos"))]
        let (logical_x, logical_y, logical_w, logical_h) = (
            (x as f64) / (scale as f64),
            (y as f64) / (scale as f64),
            (img.width() as f64) / (scale as f64),
            (img.height() as f64) / (scale as f64),
        );

        snapshots.push(MonitorSnapshot {
            monitor_id: mon.id().map_err(|e| e.to_string())?,
            name: mon.name().unwrap_or_else(|_| "Display".to_string()),
            x,
            y,
            width: img.width(),
            height: img.height(),
            scale_factor: scale,
            logical_x,
            logical_y,
            logical_w,
            logical_h,
            data_url,
        });
    }
    Ok(snapshots)
}

fn find_monitor(monitor_id: u32) -> Result<Monitor, String> {
    let monitors = Monitor::all().map_err(|e| e.to_string())?;
    monitors
        .into_iter()
        .find(|m| m.id().ok() == Some(monitor_id))
        .ok_or_else(|| "找不到目标显示器".to_string())
}

fn grab_region_with_cache(
    region: &CaptureRegion,
    cached: &mut Option<Monitor>,
) -> Result<RgbaImage, String> {
    if cached.is_none() {
        *cached = Some(find_monitor(region.monitor_id)?);
    }
    let full = match cached.as_ref().unwrap().capture_image() {
        Ok(img) => img,
        Err(_) => {
            *cached = Some(find_monitor(region.monitor_id)?);
            cached
                .as_ref()
                .unwrap()
                .capture_image()
                .map_err(|e| e.to_string())?
        }
    };
    let x = region.rel_x.min(full.width().saturating_sub(1));
    let y = region.rel_y.min(full.height().saturating_sub(1));
    let w = region.width.min(full.width().saturating_sub(x)).max(1);
    let h = region.height.min(full.height().saturating_sub(y)).max(1);
    Ok(imageops::crop_imm(&full, x, y, w, h).to_image())
}

fn grab_region_from_monitor(region: &CaptureRegion) -> Result<RgbaImage, String> {
    let mut cached = None;
    grab_region_with_cache(region, &mut cached)
}

fn save_rgba_image(img: &RgbaImage, path: &Path, format: &str, jpeg_quality: u8) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    if format.eq_ignore_ascii_case("JPEG") {
        let rgb = image::DynamicImage::ImageRgba8(img.clone()).to_rgb8();
        let mut file = std::fs::File::create(path).map_err(|e| e.to_string())?;
        let mut enc = JpegEncoder::new_with_quality(&mut file, jpeg_quality);
        enc.encode(
            rgb.as_raw(),
            rgb.width(),
            rgb.height(),
            image::ExtendedColorType::Rgb8,
        )
        .map_err(|e| e.to_string())?;
    } else {
        let mut file = std::fs::File::create(path).map_err(|e| e.to_string())?;
        let enc = PngEncoder::new_with_quality(&mut file, CompressionType::Fast, PngFilterType::NoFilter);
        enc.write_image(
            img.as_raw(),
            img.width(),
            img.height(),
            image::ExtendedColorType::Rgba8,
        )
        .map_err(|e| e.to_string())?;
    }
    Ok(())
}

pub struct ActiveSession {
    pub is_scroll: bool,
    pub session_dir: PathBuf,
    pub prefix: String,
    pub stop_flag: Arc<AtomicBool>,
    pub paused_flag: Arc<AtomicBool>,
    pub manual_snap_flag: Arc<AtomicBool>,
    pub saved_paths: Arc<Mutex<Vec<PathBuf>>>,
    pub stitched_path: Arc<Mutex<Option<PathBuf>>>,
    pub stitch_count: Arc<Mutex<u32>>,
    pub join_handle: Option<JoinHandle<()>>,
}

pub fn spawn_page_worker(
    app: AppHandle,
    region: CaptureRegion,
    session_dir: PathBuf,
    config: CaptureConfig,
) -> ActiveSession {
    let stop_flag = Arc::new(AtomicBool::new(false));
    let paused_flag = Arc::new(AtomicBool::new(false));
    let manual_snap_flag = Arc::new(AtomicBool::new(false));
    let saved_paths = Arc::new(Mutex::new(Vec::<PathBuf>::new()));

    let stop_c = stop_flag.clone();
    let paused_c = paused_flag.clone();
    let manual_c = manual_snap_flag.clone();
    let paths_c = saved_paths.clone();
    let dir_c = session_dir.clone();
    let prefix = config.filename_prefix.clone();

    let handle = thread::spawn(move || {
        let mut sm = FrameMonitorStateMachine::new(config.clone());
        let mut cached_mon: Option<Monitor> = None;
        let start_instant = Instant::now();
        let interval = Duration::from_millis(config.poll_interval_ms.min(80).max(40));
        let mut last_status = String::new();
        let mut emit_status = |text: &str, color: &str| {
            if last_status != text {
                last_status = text.to_string();
                let _ = app.emit(
                    "monitor-status",
                    MonitorStatusEvent {
                        text: text.to_string(),
                        color: color.to_string(),
                    },
                );
            }
        };

        emit_status("监控中，等待画面变化", "#2D6A4F");

        while !stop_c.load(Ordering::Relaxed) {
            let loop_t0 = Instant::now();
            let now_s = start_instant.elapsed().as_secs_f64();

            let do_manual = manual_c.swap(false, Ordering::Relaxed);
            let is_paused = paused_c.load(Ordering::Relaxed);

            if do_manual {
                if let Ok(rgba) = grab_region_with_cache(&region, &mut cached_mon) {
                    sm.register_manual_capture(&rgba);
                    let count = {
                        let mut guard = paths_c.lock().unwrap();
                        let idx = guard.len() + 1;
                        let ext = if config.image_format.eq_ignore_ascii_case("JPEG") {
                            "jpg"
                        } else {
                            "png"
                        };
                        let p = dir_c.join(format!("{}{:03}.{}", config.filename_prefix, idx, ext));
                        if save_rgba_image(&rgba, &p, &config.image_format, config.jpeg_quality).is_ok() {
                            guard.push(p.clone());
                            Some((p, guard.len()))
                        } else {
                            None
                        }
                    };
                    if let Some((p, cnt)) = count {
                        let thumb = encode_rgba_data_url(&rgba, Some(160), Some(80)).unwrap_or_default();
                        let _ = app.emit(
                            "slide-captured",
                            SlideCapturedEvent {
                                path: p.to_string_lossy().to_string(),
                                count: cnt,
                                thumb_data_url: thumb,
                            },
                        );
                        emit_status("已手动补截一张", "#2B5B84");
                    }
                }
            } else if !is_paused {
                if let Ok(rgba) = grab_region_with_cache(&region, &mut cached_mon) {
                    let dec = sm.process_frame(&rgba, now_s);
                    if dec.should_save {
                        let saved = {
                            let mut guard = paths_c.lock().unwrap();
                            let idx = guard.len() + 1;
                            let ext = if config.image_format.eq_ignore_ascii_case("JPEG") {
                                "jpg"
                            } else {
                                "png"
                            };
                            let p = dir_c.join(format!("{}{:03}.{}", config.filename_prefix, idx, ext));
                            if save_rgba_image(&rgba, &p, &config.image_format, config.jpeg_quality).is_ok() {
                                guard.push(p.clone());
                                Some((p, guard.len()))
                            } else {
                                None
                            }
                        };
                        if let Some((p, cnt)) = saved {
                            let thumb = encode_rgba_data_url(&rgba, Some(160), Some(80)).unwrap_or_default();
                            let _ = app.emit(
                                "slide-captured",
                                SlideCapturedEvent {
                                    path: p.to_string_lossy().to_string(),
                                    count: cnt,
                                    thumb_data_url: thumb,
                                },
                            );
                            emit_status("监控中，等待画面变化", "#2D6A4F");
                        }
                    } else {
                        let color = match dec.state {
                            MonitorState::WaitingStable => "#B7791F",
                            MonitorState::WhiteScreen => "#8A847A",
                            MonitorState::Duplicate => "#6B4E9B",
                            MonitorState::Idle => "#2D6A4F",
                        };
                        emit_status(dec.reason, color);
                    }
                }
            } else {
                emit_status("已暂停监控", "#8A847A");
            }

            let elapsed = loop_t0.elapsed();
            if elapsed < interval {
                thread::sleep(interval - elapsed);
            }
        }
    });

    ActiveSession {
        is_scroll: false,
        session_dir,
        prefix,
        stop_flag,
        paused_flag,
        manual_snap_flag,
        saved_paths,
        stitched_path: Arc::new(Mutex::new(None)),
        stitch_count: Arc::new(Mutex::new(0)),
        join_handle: Some(handle),
    }
}

pub fn spawn_scroll_worker(
    app: AppHandle,
    region: CaptureRegion,
    session_dir: PathBuf,
    config: CaptureConfig,
) -> ActiveSession {
    let stop_flag = Arc::new(AtomicBool::new(false));
    let paused_flag = Arc::new(AtomicBool::new(false));
    let manual_snap_flag = Arc::new(AtomicBool::new(false));
    let stitched_path = Arc::new(Mutex::new(None::<PathBuf>));
    let stitch_count = Arc::new(Mutex::new(0u32));

    let stop_c = stop_flag.clone();
    let paused_c = paused_flag.clone();
    let stitched_c = stitched_path.clone();
    let count_c = stitch_count.clone();
    let dir_c = session_dir.clone();
    let prefix = config.filename_prefix.clone();

    let handle = thread::spawn(move || {
        let mut stitcher = ScrollStitcher::new(config.clone());
        let is_auto = config.scroll_submode == ScrollSubmode::Auto;
        let mut last_status = String::new();
        let mut emit_status = |text: &str, color: &str| {
            if last_status != text {
                last_status = text.to_string();
                let _ = app.emit(
                    "monitor-status",
                    MonitorStatusEvent {
                        text: text.to_string(),
                        color: color.to_string(),
                    },
                );
            }
        };

        let sleep_interruptible = |ms: u64, stop: &AtomicBool| -> bool {
            let end = Instant::now() + Duration::from_millis(ms);
            while Instant::now() < end {
                if stop.load(Ordering::Relaxed) {
                    return true;
                }
                thread::sleep(Duration::from_millis(40));
            }
            stop.load(Ordering::Relaxed)
        };

        if !is_auto {
            let interval = Duration::from_millis(config.scroll_poll_interval_ms.max(50));
            emit_status("手动滚动监控中，请缓慢向下滚动", "#2D6A4F");
            while !stop_c.load(Ordering::Relaxed) {
                let t0 = Instant::now();
                if paused_c.load(Ordering::Relaxed) {
                    emit_status("已暂停滚动拼接", "#8A847A");
                } else if let Ok(rgba) = grab_region_from_monitor(&region) {
                    let res = stitcher.process_frame(&rgba);
                    *count_c.lock().unwrap() = res.stitch_count;
                    match res.status {
                        StitchStatus::Initialized | StitchStatus::Stitched => {
                            let thumb = encode_rgba_data_url(&rgba, Some(160), Some(80)).unwrap_or_default();
                            let _ = app.emit(
                                "scroll-stitched",
                                ScrollStitchedEvent {
                                    total_height: res.total_height,
                                    stitch_count: res.stitch_count,
                                    thumb_data_url: thumb,
                                },
                            );
                            emit_status(&res.message, "#2D6A4F");
                        }
                        StitchStatus::TooFast => emit_status(&res.message, "#B7791F"),
                        StitchStatus::WhiteScreen => emit_status(&res.message, "#8A847A"),
                        StitchStatus::NoScroll => emit_status("手动滚动监控中，等待继续下滚", "#2D6A4F"),
                    }
                }
                let elapsed = t0.elapsed();
                if elapsed < interval {
                    thread::sleep(interval - elapsed);
                }
            }
        } else {
            emit_status("自动代滚准备中...", "#2B5B84");
            if !sleep_interruptible(350, &stop_c) {
                // Capture first non-white frame
                while !stop_c.load(Ordering::Relaxed) {
                    if paused_c.load(Ordering::Relaxed) {
                        thread::sleep(Duration::from_millis(80));
                        continue;
                    }
                    if let Ok(rgba) = grab_region_from_monitor(&region) {
                        let res = stitcher.process_frame(&rgba);
                        if res.status == StitchStatus::Initialized {
                            *count_c.lock().unwrap() = res.stitch_count;
                            let thumb = encode_rgba_data_url(&rgba, Some(160), Some(80)).unwrap_or_default();
                            let _ = app.emit(
                                "scroll-stitched",
                                ScrollStitchedEvent {
                                    total_height: res.total_height,
                                    stitch_count: res.stitch_count,
                                    thumb_data_url: thumb,
                                },
                            );
                            break;
                        }
                    }
                    if sleep_interruptible(250, &stop_c) {
                        break;
                    }
                }

                #[cfg(not(target_os = "macos"))]
                let mut enigo_opt = Enigo::new(&Settings::default()).ok();
                let mut no_move = 0u32;
                let max_no_move = config.scroll_bottom_stop_retries.max(2);
                let delay_ms = config.scroll_auto_delay_ms.max(150);

                emit_status("自动代滚拼接中（F8 暂停 / F9 结束）", "#2D6A4F");

                while !stop_c.load(Ordering::Relaxed) {
                    if paused_c.load(Ordering::Relaxed) {
                        emit_status("已暂停自动代滚", "#8A847A");
                        thread::sleep(Duration::from_millis(100));
                        continue;
                    }

                    #[cfg(target_os = "macos")]
                    {
                        let mx = region.logical_x + region.logical_w / 2.0;
                        let my = region.logical_y + region.logical_h / 2.0;
                        macos_utils::scroll_down_at(mx, my, config.scroll_auto_step_notches);
                    }
                    #[cfg(not(target_os = "macos"))]
                    if let Some(enigo) = enigo_opt.as_mut() {
                        let _ = enigo.move_mouse(
                            region.phys_center_x,
                            region.phys_center_y,
                            Coordinate::Abs,
                        );
                        let _ = enigo.scroll(config.scroll_auto_step_notches, Axis::Vertical);
                    }

                    if sleep_interruptible(delay_ms, &stop_c) {
                        break;
                    }
                    if paused_c.load(Ordering::Relaxed) {
                        continue;
                    }

                    if let Ok(rgba) = grab_region_from_monitor(&region) {
                        let res = stitcher.process_frame(&rgba);
                        *count_c.lock().unwrap() = res.stitch_count;
                        match res.status {
                            StitchStatus::WhiteScreen => {
                                emit_status("检测到白屏/加载中，稍候重试...", "#8A847A");
                                let _ = sleep_interruptible(400, &stop_c);
                            }
                            StitchStatus::Stitched => {
                                no_move = 0;
                                let thumb = encode_rgba_data_url(&rgba, Some(160), Some(80)).unwrap_or_default();
                                let _ = app.emit(
                                    "scroll-stitched",
                                    ScrollStitchedEvent {
                                        total_height: res.total_height,
                                        stitch_count: res.stitch_count,
                                        thumb_data_url: thumb,
                                    },
                                );
                                emit_status(&format!("自动代滚拼接中（+{} px）", res.shift_px), "#2D6A4F");
                            }
                            StitchStatus::TooFast => {
                                no_move += 1;
                                emit_status("单步滚动过大，建议调小步长", "#B7791F");
                            }
                            _ => {
                                no_move += 1;
                                emit_status(
                                    &format!("画面未继续下移（{}/{}）...", no_move, max_no_move),
                                    "#B7791F",
                                );
                                if no_move >= max_no_move {
                                    emit_status("已到达页面底部，自动结束", "#2B5B84");
                                    let _ = app.emit("scroll-auto-finished", "bottom");
                                    break;
                                }
                            }
                        }
                    }
                }
            }
        }

        // Save final stitched image
        if let Some(full) = stitcher.build_stitched_image() {
            let ext = if config.image_format.eq_ignore_ascii_case("JPEG") {
                "jpg"
            } else {
                "png"
            };
            let out_p = dir_c.join(format!("scroll_stitched.{ext}"));
            if save_rgba_image(&full, &out_p, &config.image_format, config.jpeg_quality).is_ok() {
                *stitched_c.lock().unwrap() = Some(out_p);
            }
        }
    });

    ActiveSession {
        is_scroll: true,
        session_dir,
        prefix,
        stop_flag,
        paused_flag,
        manual_snap_flag,
        saved_paths: Arc::new(Mutex::new(Vec::new())),
        stitched_path,
        stitch_count,
        join_handle: Some(handle),
    }
}
