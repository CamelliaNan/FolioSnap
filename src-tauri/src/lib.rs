pub mod capture;
pub mod config;
pub mod detector;
pub mod input_assist;
pub mod macos_utils;
pub mod pdf_export;
pub mod stitcher;
pub mod storage;

use crate::capture::{
    capture_all_monitor_snapshots, spawn_page_worker, spawn_scroll_worker, ActiveSession,
    MonitorLiveState, MonitorSnapshot,
};
use crate::config::{default_output_dir, CaptureConfig, CaptureMode, CaptureRegion, ScrollSubmode};
use crate::macos_utils::{
    check_permissions, configure_fullscreen_overlay, open_accessibility_settings,
    request_screen_recording, set_accessory_mode, PermissionStatus,
};
use crate::pdf_export::{write_images_to_pdf, write_rgba_pages_to_pdf};
use crate::stitcher::smart_split_image;
use crate::storage::{
    load_state, save_state, scan_session_images, split_accessible_history, HistoryBuckets,
    HistoryRecord, PersistedState,
};
use chrono::Local;
use serde::Serialize;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::str::FromStr;
use std::sync::{atomic::Ordering, Mutex};
#[cfg(not(target_os = "macos"))]
use tauri::{PhysicalPosition, PhysicalSize};
use tauri::{AppHandle, Emitter, Manager, State, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Shortcut, ShortcutState};

struct AppState {
    persisted: Mutex<PersistedState>,
    active_select_shortcut: Mutex<Option<Shortcut>>,
    snapshots: Mutex<HashMap<u32, MonitorSnapshot>>,
    active_session: Mutex<Option<ActiveSession>>,
    last_region_aspect: Mutex<f64>,
    last_review: Mutex<Option<ReviewPayload>>,
}

impl AppState {
    fn from_disk() -> Self {
        Self {
            persisted: Mutex::new(load_state()),
            active_select_shortcut: Mutex::new(None),
            snapshots: Mutex::new(HashMap::new()),
            active_session: Mutex::new(None),
            last_region_aspect: Mutex::new(1.4142),
            last_review: Mutex::new(None),
        }
    }
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ReviewPayload {
    pub is_scroll: bool,
    pub session_dir: String,
    pub prefix: String,
    pub image_paths: Vec<String>,
    pub stitched_path: Option<String>,
    pub stitch_count: u32,
    pub region_aspect_ratio: f64,
}

fn parse_shortcut_string(raw: &str) -> Result<Shortcut, String> {
    let normalized = raw.trim();
    if normalized.is_empty() {
        return Err("快捷键不能为空".into());
    }
    Shortcut::from_str(normalized)
        .map_err(|e| format!("无法识别快捷键 \"{normalized}\"：{e}"))
}

fn apply_select_shortcut_registration(
    app: &AppHandle,
    state: &AppState,
    enabled: bool,
    shortcut_str: &str,
) -> Result<(), String> {
    let gs = app.global_shortcut();
    let mut active_guard = state.active_select_shortcut.lock().unwrap();

    // Unregister previous custom select shortcut if any
    if let Some(prev) = active_guard.take() {
        let _ = gs.unregister(prev);
    }

    if !enabled {
        return Ok(());
    }

    let sc = parse_shortcut_string(shortcut_str)?;
    gs.register(sc).map_err(|_| {
        format!("快捷键 \"{shortcut_str}\" 已被其他程序占用，请换一个组合键")
    })?;
    *active_guard = Some(sc);
    Ok(())
}

#[tauri::command]
fn get_default_config(state: State<'_, AppState>) -> CaptureConfig {
    state.persisted.lock().unwrap().config.clone()
}

#[tauri::command]
fn save_user_config(state: State<'_, AppState>, config: CaptureConfig) -> Result<(), String> {
    let mut persisted = state.persisted.lock().unwrap();
    // Preserve shortcut fields managed exclusively by update_select_shortcut
    let enabled = persisted.config.select_shortcut_enabled;
    let sc = persisted.config.select_shortcut.clone();
    persisted.config = config;
    persisted.config.select_shortcut_enabled = enabled;
    persisted.config.select_shortcut = sc;
    save_state(&persisted)
}

#[tauri::command]
fn reset_config_cache(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<CaptureConfig, String> {
    let _ = apply_select_shortcut_registration(&app, &state, false, "");
    let mut persisted = state.persisted.lock().unwrap();
    persisted.config = CaptureConfig::default();
    save_state(&persisted)?;
    Ok(persisted.config.clone())
}

#[tauri::command]
fn update_select_shortcut(
    app: AppHandle,
    state: State<'_, AppState>,
    enabled: bool,
    shortcut: String,
) -> Result<CaptureConfig, String> {
    apply_select_shortcut_registration(&app, &state, enabled, &shortcut)?;
    let mut persisted = state.persisted.lock().unwrap();
    persisted.config.select_shortcut_enabled = enabled;
    if !shortcut.trim().is_empty() {
        persisted.config.select_shortcut = shortcut.trim().to_string();
    }
    save_state(&persisted)?;
    Ok(persisted.config.clone())
}

#[tauri::command]
fn list_history_buckets(state: State<'_, AppState>) -> HistoryBuckets {
    let persisted = state.persisted.lock().unwrap();
    split_accessible_history(&persisted.history)
}

#[tauri::command]
fn rename_history_record(
    state: State<'_, AppState>,
    id: String,
    title: String,
) -> Result<HistoryBuckets, String> {
    let clean = title.trim();
    if clean.is_empty() {
        return Err("记录名称不能为空".into());
    }
    let mut persisted = state.persisted.lock().unwrap();
    if let Some(rec) = persisted.history.iter_mut().find(|r| r.id == id) {
        rec.title = clean.to_string();
    }
    save_state(&persisted)?;
    Ok(split_accessible_history(&persisted.history))
}

#[tauri::command]
fn set_history_hidden(
    state: State<'_, AppState>,
    id: String,
    hidden: bool,
) -> Result<HistoryBuckets, String> {
    let mut persisted = state.persisted.lock().unwrap();
    if let Some(rec) = persisted.history.iter_mut().find(|r| r.id == id) {
        rec.hidden = hidden;
    }
    save_state(&persisted)?;
    Ok(split_accessible_history(&persisted.history))
}

#[tauri::command]
fn delete_history_and_files(
    state: State<'_, AppState>,
    id: String,
) -> Result<HistoryBuckets, String> {
    let mut persisted = state.persisted.lock().unwrap();
    let dir_to_delete = persisted
        .history
        .iter()
        .find(|r| r.id == id)
        .map(|r| r.session_dir.clone());
    persisted.history.retain(|r| r.id != id);
    save_state(&persisted)?;

    if let Some(dir_str) = dir_to_delete {
        let p = PathBuf::from(&dir_str);
        if p.exists() && p.is_dir() {
            std::fs::remove_dir_all(&p).map_err(|e| format!("删除本地文件夹失败: {e}"))?;
        }
    }
    Ok(split_accessible_history(&persisted.history))
}

#[tauri::command]
fn delete_session_and_files(
    app: AppHandle,
    state: State<'_, AppState>,
    session_dir: String,
) -> Result<(), String> {
    {
        let mut persisted = state.persisted.lock().unwrap();
        persisted.history.retain(|r| r.session_dir != session_dir);
        save_state(&persisted)?;
    }

    let p = PathBuf::from(&session_dir);
    if p.exists() && p.is_dir() {
        std::fs::remove_dir_all(&p).map_err(|e| format!("删除本地文件夹失败: {e}"))?;
    }

    if let Some(m) = app.get_webview_window("main") {
        let _ = m.emit("history-updated", ());
    }
    Ok(())
}

#[tauri::command]
fn clear_history_records(state: State<'_, AppState>) -> Result<(), String> {
    // Only clears the index list; never touches local screenshot files!
    let mut persisted = state.persisted.lock().unwrap();
    persisted.history.clear();
    save_state(&persisted)
}

fn spawn_review_window(app: &AppHandle, is_scroll: bool) -> Result<(), String> {
    let (label, url, w, h) = if is_scroll {
        ("scroll-review", "index.html?view=scroll-review", 1020.0, 740.0)
    } else {
        ("review", "index.html?view=review", 1100.0, 720.0)
    };
    if let Some(existing) = app.get_webview_window(label) {
        let _ = existing.close();
    }
    WebviewWindowBuilder::new(app, label, WebviewUrl::App(url.into()))
        .title("素拓 · 复核与导出")
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .inner_size(w, h)
        .center()
        .build()
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
async fn open_history_review(
    app: AppHandle,
    state: State<'_, AppState>,
    id: String,
) -> Result<(), String> {
    let rec = {
        let persisted = state.persisted.lock().unwrap();
        persisted
            .history
            .iter()
            .find(|r| r.id == id)
            .cloned()
            .ok_or_else(|| "未找到该历史记录".to_string())?
    };

    let dir = Path::new(&rec.session_dir);
    if !dir.exists() {
        return Err("该记录对应的本地文件夹已不存在".into());
    }

    let payload = if rec.is_scroll {
        let stitched = rec
            .stitched_path
            .clone()
            .ok_or_else(|| "长图路径缺失".to_string())?;
        if !Path::new(&stitched).exists() {
            return Err("该记录对应的本地长图文件已不存在".into());
        }
        ReviewPayload {
            is_scroll: true,
            session_dir: rec.session_dir,
            prefix: rec.prefix,
            image_paths: Vec::new(),
            stitched_path: Some(stitched),
            stitch_count: rec.stitch_count,
            region_aspect_ratio: rec.region_aspect_ratio,
        }
    } else {
        let imgs = scan_session_images(dir);
        if imgs.is_empty() {
            return Err("该目录中已没有可编辑的图片文件".into());
        }
        ReviewPayload {
            is_scroll: false,
            session_dir: rec.session_dir,
            prefix: rec.prefix,
            image_paths: imgs,
            stitched_path: None,
            stitch_count: 0,
            region_aspect_ratio: rec.region_aspect_ratio,
        }
    };

    let is_scroll = payload.is_scroll;
    *state.last_review.lock().unwrap() = Some(payload);
    spawn_review_window(&app, is_scroll)
}

#[tauri::command]
fn check_macos_permissions() -> PermissionStatus {
    check_permissions()
}

#[tauri::command]
fn request_screen_recording_permission() -> PermissionStatus {
    let _ = request_screen_recording();
    check_permissions()
}

#[tauri::command]
fn open_macos_accessibility_settings() {
    open_accessibility_settings();
}

#[tauri::command]
fn get_default_output_dir() -> String {
    default_output_dir().to_string_lossy().to_string()
}

#[tauri::command]
fn get_monitor_snapshot(state: State<'_, AppState>, monitor_id: u32) -> Option<MonitorSnapshot> {
    state.snapshots.lock().unwrap().get(&monitor_id).cloned()
}

#[tauri::command]
fn get_review_payload(state: State<'_, AppState>) -> Option<ReviewPayload> {
    state.last_review.lock().unwrap().clone()
}

#[tauri::command]
fn open_folder(path: String) -> Result<(), String> {
    let p = PathBuf::from(&path);
    if !p.exists() {
        return Err(format!("目录不存在: {path}"));
    }
    #[cfg(target_os = "windows")]
    {
        std::process::Command::new("explorer")
            .arg(&p)
            .spawn()
            .map_err(|e| format!("打开文件夹失败: {e}"))?;
    }
    #[cfg(target_os = "macos")]
    {
        std::process::Command::new("open")
            .arg(&p)
            .spawn()
            .map_err(|e| format!("打开文件夹失败: {e}"))?;
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        std::process::Command::new("xdg-open")
            .arg(&p)
            .spawn()
            .map_err(|e| format!("打开文件夹失败: {e}"))?;
    }
    Ok(())
}

#[tauri::command]
async fn load_image_data_url(path: String, max_width: Option<u32>) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let img = image::open(&path)
            .map_err(|e| format!("读取图片失败: {e}"))?
            .to_rgba8();
        capture::encode_rgba_data_url(&img, max_width, Some(85))
    })
    .await
    .map_err(|e| format!("解码任务中断: {e}"))?
}

#[tauri::command]
async fn start_region_selection(
    app: AppHandle,
    state: State<'_, AppState>,
    config: CaptureConfig,
) -> Result<(), String> {
    // Ignore duplicate selection triggers while actively monitoring or already selecting
    if state.active_session.lock().unwrap().is_some()
        || app.webview_windows().keys().any(|k| k.starts_with("selector-"))
    {
        return Ok(());
    }

    // Hard pre-flight check on macOS: require Screen Recording (and Accessibility for Auto-Scroll / Assisted Turn)
    let perms = check_permissions();
    if perms.is_macos {
        if !perms.screen_recording {
            return Err("MACOS_SCREEN_PERMISSION_REQUIRED".into());
        }
        let needs_accessibility = (config.capture_mode == CaptureMode::Scroll
            && config.scroll_submode == ScrollSubmode::Auto)
            || (config.capture_mode == CaptureMode::Page && config.enable_assist_turn);
        if needs_accessibility && !perms.accessibility {
            return Err("MACOS_ACCESSIBILITY_PERMISSION_REQUIRED".into());
        }
    }

    {
        let mut persisted = state.persisted.lock().unwrap();
        let enabled = persisted.config.select_shortcut_enabled;
        let sc = persisted.config.select_shortcut.clone();
        persisted.config = config;
        persisted.config.select_shortcut_enabled = enabled;
        persisted.config.select_shortcut = sc;
        let _ = save_state(&persisted);
    }

    if let Some(main_win) = app.get_webview_window("main") {
        let _ = main_win.hide();
    }
    set_accessory_mode(&app, true);
    std::thread::sleep(std::time::Duration::from_millis(160));

    let snaps = match capture_all_monitor_snapshots() {
        Ok(s) => s,
        Err(e) => {
            set_accessory_mode(&app, false);
            if let Some(main_win) = app.get_webview_window("main") {
                let _ = main_win.show();
                let _ = main_win.set_focus();
            }
            return Err(e);
        }
    };

    {
        let mut map = state.snapshots.lock().unwrap();
        map.clear();
        for s in &snaps {
            map.insert(s.monitor_id, s.clone());
        }
    }

    for snap in &snaps {
        let label = format!("selector-{}", snap.monitor_id);
        if let Some(existing) = app.get_webview_window(&label) {
            let _ = existing.close();
        }
        let url = format!("index.html?view=selector&id={}", snap.monitor_id);
        let win = WebviewWindowBuilder::new(&app, &label, WebviewUrl::App(url.into()))
            .title("FolioSnap Selector")
            .decorations(false)
            .always_on_top(true)
            .skip_taskbar(true)
            .resizable(false)
            .shadow(false)
            .inner_size(snap.logical_w, snap.logical_h)
            .position(snap.logical_x, snap.logical_y)
            .visible(false)
            .build()
            .map_err(|e| {
                set_accessory_mode(&app, false);
                if let Some(main_win) = app.get_webview_window("main") {
                    let _ = main_win.show();
                }
                e.to_string()
            })?;

        let _ = win.set_visible_on_all_workspaces(true);
        // Float above Full-Screen App Spaces & macOS menu bar (NSScreenSaverWindowLevel = 1000)
        configure_fullscreen_overlay(&win, 1000);
        #[cfg(not(target_os = "macos"))]
        {
            let _ = win.set_position(PhysicalPosition::new(snap.x, snap.y));
            let _ = win.set_size(PhysicalSize::new(snap.width, snap.height));
        }
        let _ = win.show();
        let _ = win.set_focus();
    }

    Ok(())
}

fn close_all_selectors(app: &AppHandle) {
    for (label, win) in app.webview_windows() {
        if label.starts_with("selector-") {
            // Immediately make invisible & click-through so underlying app receives scroll/click events right away
            let _ = win.set_ignore_cursor_events(true);
            let _ = win.hide();
            let win_c = win.clone();
            let _ = app.run_on_main_thread(move || {
                let _ = win_c.destroy();
            });
        }
    }
}

#[tauri::command]
fn cancel_selection(app: AppHandle) {
    close_all_selectors(&app);
    set_accessory_mode(&app, false);
    if let Some(main_win) = app.get_webview_window("main") {
        let _ = main_win.show();
        let _ = main_win.set_focus();
    }
}

fn sanitize_doc_name(raw: &str) -> String {
    raw.trim()
        .chars()
        .map(|c| match c {
            '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|' => '_',
            _ => c,
        })
        .collect::<String>()
        .trim_matches(|c| c == '.' || c == ' ')
        .to_string()
}

#[tauri::command]
async fn confirm_region(
    app: AppHandle,
    state: State<'_, AppState>,
    mut region: CaptureRegion,
) -> Result<(), String> {
    close_all_selectors(&app);
    // Wait briefly so the selector overlay is completely gone before auto-scroll/capture starts
    std::thread::sleep(std::time::Duration::from_millis(140));

    let cfg = state.persisted.lock().unwrap().config.clone();
    let ts = Local::now().format("%Y%m%d_%H%M%S").to_string();
    let mode_cn = match cfg.capture_mode {
        CaptureMode::Page => "翻页",
        CaptureMode::Scroll => "滚动",
    };
    let custom_name = sanitize_doc_name(&cfg.session_name);
    let base_name = if custom_name.is_empty() {
        format!("{mode_cn}_{ts}")
    } else {
        custom_name
    };
    let mut session_dir = PathBuf::from(&cfg.output_dir).join(&base_name);
    if session_dir.exists() {
        session_dir = PathBuf::from(&cfg.output_dir).join(format!("{base_name}_{ts}"));
    }

    // Place border & mini control bar with OS-exact coordinates:
    // - macOS: logical points (matches AppKit)
    // - Windows: physical pixels (100% accurate across mixed-DPI multi-monitor setups)
    let mon_snap_opt = state.snapshots.lock().unwrap().get(&region.monitor_id).cloned();
    if let Some(ref s) = mon_snap_opt {
        region.phys_x = s.x + (region.rel_x as i32);
        region.phys_y = s.y + (region.rel_y as i32);
    } else {
        region.phys_x = region.phys_center_x - (region.width as i32) / 2;
        region.phys_y = region.phys_center_y - (region.height as i32) / 2;
    }

    let pad = 4.0;
    let border_win = WebviewWindowBuilder::new(
        &app,
        "border",
        WebviewUrl::App("index.html?view=border".into()),
    )
    .title("FolioSnap Border")
    .decorations(false)
    .transparent(true)
    .always_on_top(true)
    .skip_taskbar(true)
    .resizable(false)
    .shadow(false)
    .inner_size(region.logical_w + pad * 2.0, region.logical_h + pad * 2.0)
    .position(region.logical_x - pad, region.logical_y - pad)
    .build()
    .map_err(|e| e.to_string())?;
    let _ = border_win.set_ignore_cursor_events(true);
    let _ = border_win.set_visible_on_all_workspaces(true);
    configure_fullscreen_overlay(&border_win, 101);

    #[cfg(not(target_os = "macos"))]
    if let Some(ref s) = mon_snap_opt {
        let pad_px = (4.0 * s.scale_factor).round() as i32;
        let bx = s.x + (region.rel_x as i32) - pad_px;
        let by = s.y + (region.rel_y as i32) - pad_px;
        let bw = region.width + (pad_px as u32) * 2;
        let bh = region.height + (pad_px as u32) * 2;
        let _ = border_win.set_position(PhysicalPosition::new(bx, by));
        let _ = border_win.set_size(PhysicalSize::new(bw, bh));
    }

    let mode_q = match cfg.capture_mode {
        CaptureMode::Page => "page",
        CaptureMode::Scroll => "scroll",
    };

    let (mon_x, mon_y, mon_w, mon_h) = if let Some(ref s) = mon_snap_opt {
        (s.logical_x, s.logical_y, s.logical_w, s.logical_h)
    } else {
        (0.0, 0.0, 1440.0, 900.0)
    };

    // Smart non-overlapping placement:
    // 1. Horizontal below/above selection if space permits (never overlapping selection)
    // 2. Vertical right/left of selection if top & bottom are tight
    // 3. Ultra-compact pill (dot + count + finish only, no thumbnail) if no free margin exists
    let h_w = if cfg.capture_mode == CaptureMode::Page { 640.0 } else { 540.0 };
    let h_h = 88.0;
    let v_w = 172.0;
    let v_h = if cfg.capture_mode == CaptureMode::Page { 296.0 } else { 252.0 };
    let mini_w = 216.0;
    let mini_h = 52.0;

    let margin = 12.0;
    let gap = 10.0;
    #[cfg(target_os = "macos")]
    let top_safe = 44.0;
    #[cfg(not(target_os = "macos"))]
    let top_safe = 12.0;

    let space_bottom = (mon_y + mon_h - margin) - (region.logical_y + region.logical_h + gap);
    let space_top = (region.logical_y - gap) - (mon_y + top_safe);
    let space_right = (mon_x + mon_w - margin) - (region.logical_x + region.logical_w + gap);
    let space_left = (region.logical_x - gap) - (mon_x + margin);

    let (layout_q, bar_w, bar_h, bar_x, bar_y) = if space_bottom >= h_h && mon_w >= h_w + margin * 2.0 {
        let bx = region
            .logical_x
            .max(mon_x + margin)
            .min((mon_x + mon_w - h_w - margin).max(mon_x + margin));
        ("h", h_w, h_h, bx, region.logical_y + region.logical_h + gap)
    } else if space_top >= h_h && mon_w >= h_w + margin * 2.0 {
        let bx = region
            .logical_x
            .max(mon_x + margin)
            .min((mon_x + mon_w - h_w - margin).max(mon_x + margin));
        ("h", h_w, h_h, bx, region.logical_y - gap - h_h)
    } else if space_right >= v_w && mon_h >= v_h + top_safe + margin {
        let by = region
            .logical_y
            .max(mon_y + top_safe)
            .min((mon_y + mon_h - v_h - margin).max(mon_y + top_safe));
        ("v", v_w, v_h, region.logical_x + region.logical_w + gap, by)
    } else if space_left >= v_w && mon_h >= v_h + top_safe + margin {
        let by = region
            .logical_y
            .max(mon_y + top_safe)
            .min((mon_y + mon_h - v_h - margin).max(mon_y + top_safe));
        ("v", v_w, v_h, region.logical_x - gap - v_w, by)
    } else {
        // No free space outside selection: shrink to ultra-compact pill in bottom-right corner
        let bx = (mon_x + mon_w - mini_w - 16.0).max(mon_x + margin);
        let by = (mon_y + mon_h - mini_h - 20.0).max(mon_y + top_safe);
        ("mini", mini_w, mini_h, bx, by)
    };

    let bar_url = format!("index.html?view=minibar&mode={mode_q}&layout={layout_q}");

    let minibar = WebviewWindowBuilder::new(&app, "minibar", WebviewUrl::App(bar_url.into()))
        .title("FolioSnap Monitor")
        .decorations(false)
        .transparent(true)
        .always_on_top(true)
        .skip_taskbar(true)
        .resizable(false)
        .shadow(false)
        .inner_size(bar_w, bar_h)
        .position(bar_x, bar_y)
        .build()
        .map_err(|e| e.to_string())?;
    let _ = minibar.set_visible_on_all_workspaces(true);
    configure_fullscreen_overlay(&minibar, 101);

    let mut minibar_ignore_rect: Option<(i32, i32, i32, i32)> = Some((
        bar_x.round() as i32,
        bar_y.round() as i32,
        bar_w.round() as i32,
        bar_h.round() as i32,
    ));

    #[cfg(not(target_os = "macos"))]
    if let Some(ref s) = mon_snap_opt {
        let sc = s.scale_factor as f64;
        let px = s.x + ((bar_x - s.logical_x) * sc).round() as i32;
        let py = s.y + ((bar_y - s.logical_y) * sc).round() as i32;
        let bar_pw = (bar_w * sc).round() as i32;
        let bar_ph = (bar_h * sc).round() as i32;
        let _ = minibar.set_position(PhysicalPosition::new(px, py));
        let _ = minibar.set_size(PhysicalSize::new(bar_pw as u32, bar_ph as u32));
        minibar_ignore_rect = Some((px, py, bar_pw, bar_ph));
    }

    let aspect = (region.height.max(1) as f64) / (region.width.max(1) as f64);
    *state.last_region_aspect.lock().unwrap() = aspect;

    let session = match cfg.capture_mode {
        CaptureMode::Page => {
            spawn_page_worker(app.clone(), region, session_dir, cfg, minibar_ignore_rect)
        }
        CaptureMode::Scroll => spawn_scroll_worker(app.clone(), region, session_dir, cfg),
    };
    *state.active_session.lock().unwrap() = Some(session);

    Ok(())
}

#[tauri::command]
fn get_monitor_live_state(state: State<'_, AppState>) -> Option<MonitorLiveState> {
    state
        .active_session
        .lock()
        .unwrap()
        .as_ref()
        .map(|sess| sess.live_state.lock().unwrap().clone())
}

#[tauri::command]
fn toggle_pause(state: State<'_, AppState>) -> bool {
    if let Some(sess) = state.active_session.lock().unwrap().as_ref() {
        let prev = sess.paused_flag.load(Ordering::Relaxed);
        let next = !prev;
        sess.paused_flag.store(next, Ordering::Relaxed);
        return next;
    }
    false
}

#[tauri::command]
fn request_manual_snap(state: State<'_, AppState>) {
    if let Some(sess) = state.active_session.lock().unwrap().as_ref() {
        sess.manual_snap_flag.store(true, Ordering::Relaxed);
    }
}

#[tauri::command]
async fn finish_monitoring(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<Option<ReviewPayload>, String> {
    // Signal worker to stop FIRST so it exits immediately while windows close
    let sess_opt = state.active_session.lock().unwrap().take();
    if let Some(ref sess) = sess_opt {
        sess.stop_flag.store(true, Ordering::Relaxed);
    }

    for label in ["border", "minibar"] {
        if let Some(win) = app.get_webview_window(label) {
            let _ = win.hide();
            let win_c = win.clone();
            let _ = app.run_on_main_thread(move || {
                let _ = win_c.destroy();
            });
        }
    }

    let Some(mut sess) = sess_opt else {
        if let Some(main_win) = app.get_webview_window("main") {
            let _ = main_win.show();
        }
        return Ok(None);
    };

    if let Some(handle) = sess.join_handle.take() {
        let _ = tauri::async_runtime::spawn_blocking(move || {
            let _ = handle.join();
        })
        .await;
    }

    let region_aspect = {
        let v = *state.last_region_aspect.lock().unwrap();
        if v > 0.05 { v } else { 1.4142 }
    };

    let payload = ReviewPayload {
        is_scroll: sess.is_scroll,
        session_dir: sess.session_dir.to_string_lossy().to_string(),
        prefix: sess.prefix,
        image_paths: sess
            .saved_paths
            .lock()
            .unwrap()
            .iter()
            .map(|p| p.to_string_lossy().to_string())
            .collect(),
        stitched_path: sess
            .stitched_path
            .lock()
            .unwrap()
            .as_ref()
            .map(|p| p.to_string_lossy().to_string()),
        stitch_count: *sess.stitch_count.lock().unwrap(),
        region_aspect_ratio: region_aspect,
    };

    let has_content = if payload.is_scroll {
        payload.stitched_path.is_some()
    } else {
        !payload.image_paths.is_empty()
    };

    if has_content {
        let now = Local::now();
        let folder_title = Path::new(&payload.session_dir)
            .file_name()
            .and_then(|s| s.to_str())
            .map(|s| s.to_string())
            .unwrap_or_else(|| {
                if payload.is_scroll {
                    format!("滚动_{}", now.format("%Y%m%d_%H%M%S"))
                } else {
                    format!("翻页_{}", now.format("%Y%m%d_%H%M%S"))
                }
            });
        let rec = HistoryRecord {
            id: now.format("%Y%m%d%H%M%S%3f").to_string(),
            title: folder_title,
            created_at: now.format("%Y-%m-%d %H:%M").to_string(),
            is_scroll: payload.is_scroll,
            session_dir: payload.session_dir.clone(),
            prefix: payload.prefix.clone(),
            stitched_path: payload.stitched_path.clone(),
            stitch_count: payload.stitch_count,
            region_aspect_ratio: payload.region_aspect_ratio,
            hidden: false,
            item_count: if payload.is_scroll {
                payload.stitch_count as usize
            } else {
                payload.image_paths.len()
            },
        };
        let mut persisted = state.persisted.lock().unwrap();
        persisted.history.insert(0, rec);
        let _ = save_state(&persisted);
    }

    *state.last_review.lock().unwrap() = Some(payload.clone());

    set_accessory_mode(&app, false);

    if let Some(main_win) = app.get_webview_window("main") {
        let _ = main_win.show();
        let _ = main_win.set_focus();
        let _ = main_win.emit("session-finished", payload.clone());
    }

    if has_content {
        let _ = spawn_review_window(&app, payload.is_scroll);
    }

    Ok(Some(payload))
}

#[tauri::command]
fn finalize_slides(
    app: AppHandle,
    session_dir: String,
    kept_paths: Vec<String>,
    deleted_paths: Vec<String>,
    prefix: String,
    renumber: bool,
) -> Result<Vec<String>, String> {
    for p in &deleted_paths {
        let _ = std::fs::remove_file(p);
    }
    let result = if !renumber || kept_paths.is_empty() {
        kept_paths
    } else {
        let dir = PathBuf::from(&session_dir);
        let mut temps = Vec::new();
        for (idx, src) in kept_paths.iter().enumerate() {
            let src_p = PathBuf::from(src);
            if !src_p.exists() {
                continue;
            }
            let ext = src_p
                .extension()
                .and_then(|s| s.to_str())
                .unwrap_or("png")
                .to_lowercase();
            let tmp = dir.join(format!(".__tmp_renum_{:04}.{}", idx + 1, ext));
            std::fs::rename(&src_p, &tmp).map_err(|e| e.to_string())?;
            temps.push((tmp, ext));
        }

        let mut finals = Vec::new();
        for (idx, (tmp, ext)) in temps.into_iter().enumerate() {
            let dst = dir.join(format!("{}{:03}.{}", prefix, idx + 1, ext));
            std::fs::rename(&tmp, &dst).map_err(|e| e.to_string())?;
            finals.push(dst.to_string_lossy().to_string());
        }
        finals
    };

    if let Some(m) = app.get_webview_window("main") {
        let _ = m.emit("history-updated", ());
    }
    Ok(result)
}

#[tauri::command]
fn export_slides_pdf(image_paths: Vec<String>, output_pdf: String) -> Result<usize, String> {
    let mut imgs = Vec::with_capacity(image_paths.len());
    for p in &image_paths {
        let im = image::open(p).map_err(|e| format!("读取 {p} 失败: {e}"))?;
        imgs.push(im);
    }
    let count = imgs.len();
    write_images_to_pdf(&imgs, &PathBuf::from(&output_pdf))?;
    Ok(count)
}

#[tauri::command]
fn export_stitched_smart_pdf(
    stitched_path: String,
    output_pdf: String,
    page_aspect_ratio: Option<f64>,
) -> Result<usize, String> {
    let rgba = image::open(&stitched_path)
        .map_err(|e| format!("读取长图失败: {e}"))?
        .to_rgba8();
    let ratio = page_aspect_ratio.unwrap_or(1.4142).clamp(0.25, 4.0);
    let pages = smart_split_image(&rgba, ratio);
    let count = pages.len();
    write_rgba_pages_to_pdf(&pages, &PathBuf::from(&output_pdf))?;
    Ok(count)
}

pub fn run() {
    tauri::Builder::default()
        .manage(AppState::from_disk())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    if event.state() != ShortcutState::Pressed {
                        return;
                    }
                    let state = app.state::<AppState>();
                    let is_custom_select = state
                        .active_select_shortcut
                        .lock()
                        .unwrap()
                        .map(|s| s == *shortcut)
                        .unwrap_or(false);

                    if is_custom_select {
                        // Do not allow re-triggering selection while monitoring or already selecting
                        let busy = state.active_session.lock().unwrap().is_some()
                            || app.webview_windows().keys().any(|k| k.starts_with("selector-"));
                        if !busy {
                            if let Some(m) = app.get_webview_window("main") {
                                let _ = m.emit("hotkey-select", ());
                            }
                        }
                    } else if shortcut.matches(tauri_plugin_global_shortcut::Modifiers::empty(), Code::F7) {
                        if let Some(sess) = state.active_session.lock().unwrap().as_ref() {
                            sess.manual_snap_flag.store(true, Ordering::Relaxed);
                        }
                    } else if shortcut.matches(tauri_plugin_global_shortcut::Modifiers::empty(), Code::F8) {
                        let _ = app.emit("hotkey-pause", ());
                    } else if shortcut.matches(tauri_plugin_global_shortcut::Modifiers::empty(), Code::F9) {
                        let _ = app.emit("hotkey-finish", ());
                    }
                })
                .build(),
        )
        .setup(|app| {
            let gs = app.global_shortcut();
            let _ = gs.register(Shortcut::new(None, Code::F7));
            let _ = gs.register(Shortcut::new(None, Code::F8));
            let _ = gs.register(Shortcut::new(None, Code::F9));

            // Only register custom select shortcut if user explicitly enabled it in Settings
            let state = app.state::<AppState>();
            let (enabled, sc_str) = {
                let p = state.persisted.lock().unwrap();
                (
                    p.config.select_shortcut_enabled,
                    p.config.select_shortcut.clone(),
                )
            };
            if enabled {
                let _ = apply_select_shortcut_registration(app.handle(), &state, true, &sc_str);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_default_config,
            save_user_config,
            reset_config_cache,
            update_select_shortcut,
            list_history_buckets,
            rename_history_record,
            set_history_hidden,
            delete_history_and_files,
            delete_session_and_files,
            clear_history_records,
            open_history_review,
            check_macos_permissions,
            request_screen_recording_permission,
            open_macos_accessibility_settings,
            get_default_output_dir,
            get_monitor_snapshot,
            get_review_payload,
            open_folder,
            load_image_data_url,
            start_region_selection,
            cancel_selection,
            confirm_region,
            get_monitor_live_state,
            toggle_pause,
            request_manual_snap,
            finish_monitoring,
            finalize_slides,
            export_slides_pdf,
            export_stitched_smart_pdf,
        ])
        .run(tauri::generate_context!())
        .expect("error while running FolioSnap");
}
