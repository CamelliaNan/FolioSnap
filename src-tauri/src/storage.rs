//! Local JSON persistence for user parameter cache and accessible capture history.

use crate::config::CaptureConfig;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HistoryRecord {
    pub id: String,
    pub title: String,
    pub created_at: String,
    pub is_scroll: bool,
    pub session_dir: String,
    pub prefix: String,
    pub stitched_path: Option<String>,
    pub stitch_count: u32,
    pub region_aspect_ratio: f64,
    #[serde(default)]
    pub hidden: bool,
    /// Dynamically computed when listing history (number of existing slides or stitched segments)
    #[serde(default)]
    pub item_count: usize,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HistoryBuckets {
    pub visible: Vec<HistoryRecord>,
    pub hidden: Vec<HistoryRecord>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PersistedState {
    #[serde(default)]
    pub config: CaptureConfig,
    #[serde(default)]
    pub history: Vec<HistoryRecord>,
}

impl Default for PersistedState {
    fn default() -> Self {
        Self {
            config: CaptureConfig::default(),
            history: Vec::new(),
        }
    }
}

pub fn state_file_path() -> PathBuf {
    dirs::data_local_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("FolioSnap")
        .join("state.json")
}

pub fn load_state() -> PersistedState {
    let path = state_file_path();
    let Ok(text) = std::fs::read_to_string(&path) else {
        return PersistedState::default();
    };
    serde_json::from_str(&text).unwrap_or_default()
}

pub fn save_state(state: &PersistedState) -> Result<(), String> {
    let path = state_file_path();
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("创建缓存目录失败: {e}"))?;
    }
    let json = serde_json::to_string_pretty(state).map_err(|e| e.to_string())?;
    std::fs::write(&path, json).map_err(|e| format!("写入本地缓存失败: {e}"))
}

/// Scan a session directory for live PNG/JPG slide images sorted by filename.
pub fn scan_session_images(dir: &Path) -> Vec<String> {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return Vec::new();
    };
    let mut paths: Vec<PathBuf> = rd
        .filter_map(|e| e.ok().map(|x| x.path()))
        .filter(|p| {
            p.is_file()
                && p.extension()
                    .and_then(|s| s.to_str())
                    .map(|ext| matches!(ext.to_ascii_lowercase().as_str(), "png" | "jpg" | "jpeg"))
                    .unwrap_or(false)
        })
        .collect();
    paths.sort();
    paths
        .into_iter()
        .map(|p| p.to_string_lossy().to_string())
        .collect()
}

/// Filter history records to ONLY those whose local folder & image assets still exist.
pub fn filter_accessible_history(records: &[HistoryRecord]) -> Vec<HistoryRecord> {
    let mut valid = Vec::new();
    for rec in records {
        let dir = Path::new(&rec.session_dir);
        if !dir.exists() || !dir.is_dir() {
            continue;
        }
        if rec.is_scroll {
            let Some(stitched) = &rec.stitched_path else {
                continue;
            };
            if !Path::new(stitched).exists() {
                continue;
            }
            let mut copy = rec.clone();
            copy.item_count = rec.stitch_count as usize;
            valid.push(copy);
        } else {
            let imgs = scan_session_images(dir);
            if imgs.is_empty() {
                continue;
            }
            let mut copy = rec.clone();
            copy.item_count = imgs.len();
            valid.push(copy);
        }
    }
    valid
}

pub fn split_accessible_history(records: &[HistoryRecord]) -> HistoryBuckets {
    let valid = filter_accessible_history(records);
    let mut visible = Vec::new();
    let mut hidden = Vec::new();
    for rec in valid {
        if rec.hidden {
            hidden.push(rec);
        } else {
            visible.push(rec);
        }
    }
    HistoryBuckets { visible, hidden }
}
