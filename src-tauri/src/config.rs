use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum CaptureMode {
    Page,
    Scroll,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ScrollSubmode {
    Manual,
    Auto,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CaptureConfig {
    pub capture_mode: CaptureMode,
    pub scroll_submode: ScrollSubmode,
    pub output_dir: String,
    #[serde(default)]
    pub session_name: String,
    pub image_format: String, // "PNG" or "JPEG"
    pub jpeg_quality: u8,
    pub filename_prefix: String,

    // Page mode (PPT courseware)
    pub poll_interval_ms: u64,
    pub white_pixel_threshold: u8,
    pub white_ratio_threshold: f64,
    pub min_std_dev: f64,
    pub change_pixel_diff: i16,
    pub change_ratio_threshold: f64,
    pub stability_ms: u64,
    pub stability_max_diff: f64,
    pub capture_first_frame: bool,
    pub enable_dedup: bool,
    pub dedup_hamming_threshold: u32,
    #[serde(default)]
    pub enable_assist_turn: bool,
    #[serde(default = "default_assist_turn_interval_ms")]
    pub assist_turn_interval_ms: u64,
    #[serde(default = "default_assist_turn_stop_retries")]
    pub assist_turn_stop_retries: u32,

    // Scroll mode (manual & auto)
    pub scroll_poll_interval_ms: u64,
    pub scroll_auto_step_notches: i32,
    pub scroll_auto_delay_ms: u64,
    pub scroll_bottom_stop_retries: u32,
    pub scroll_strip_height: u32,
    pub scroll_min_shift_px: u32,
    pub scroll_match_threshold: f64,
    pub scroll_auto_sticky_detect: bool,

    // Custom global shortcut for region selection (disabled by default to avoid conflicts)
    #[serde(default)]
    pub select_shortcut_enabled: bool,
    #[serde(default = "default_select_shortcut")]
    pub select_shortcut: String,
}

fn default_select_shortcut() -> String {
    "Ctrl+Alt+A".to_string()
}

fn default_assist_turn_interval_ms() -> u64 {
    1000
}

fn default_assist_turn_stop_retries() -> u32 {
    3
}

pub fn default_output_dir() -> PathBuf {
    dirs::picture_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("FolioSnap")
}

impl Default for CaptureConfig {
    fn default() -> Self {
        Self {
            capture_mode: CaptureMode::Page,
            scroll_submode: ScrollSubmode::Manual,
            output_dir: default_output_dir().to_string_lossy().to_string(),
            session_name: String::new(),
            image_format: "PNG".to_string(),
            jpeg_quality: 92,
            filename_prefix: "slide_".to_string(),

            poll_interval_ms: 80,
            white_pixel_threshold: 245,
            white_ratio_threshold: 0.975,
            min_std_dev: 5.0,
            change_pixel_diff: 10,
            change_ratio_threshold: 0.004,
            stability_ms: 220,
            stability_max_diff: 0.005,
            capture_first_frame: true,
            enable_dedup: true,
            dedup_hamming_threshold: 10,
            enable_assist_turn: false,
            assist_turn_interval_ms: default_assist_turn_interval_ms(),
            assist_turn_stop_retries: default_assist_turn_stop_retries(),

            scroll_poll_interval_ms: 100,
            scroll_auto_step_notches: 2,
            scroll_auto_delay_ms: 800,
            scroll_bottom_stop_retries: 3,
            scroll_strip_height: 72,
            scroll_min_shift_px: 12,
            scroll_match_threshold: 0.065,
            scroll_auto_sticky_detect: true,

            select_shortcut_enabled: false,
            select_shortcut: default_select_shortcut(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CaptureRegion {
    pub monitor_id: u32,
    /// Coordinates relative to the chosen monitor's physical top-left
    pub rel_x: u32,
    pub rel_y: u32,
    pub width: u32,
    pub height: u32,
    /// Global logical coordinates for placing border overlay & mini control bar
    pub logical_x: f64,
    pub logical_y: f64,
    pub logical_w: f64,
    pub logical_h: f64,
    /// Global physical top-left for direct OS region capture (Win32 GDI BitBlt)
    #[serde(default)]
    pub phys_x: i32,
    #[serde(default)]
    pub phys_y: i32,
    /// Global physical center for auto-scroll wheel events
    pub phys_center_x: i32,
    pub phys_center_y: i32,
}
