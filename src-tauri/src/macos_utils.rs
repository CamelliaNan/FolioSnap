//! macOS native helpers: Main-thread-safe Full-Screen Space overlays & pre-flight permission checks.

use serde::Serialize;
use tauri::{AppHandle, WebviewWindow};

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PermissionStatus {
    pub is_macos: bool,
    pub screen_recording: bool,
    pub accessibility: bool,
}

#[cfg(target_os = "macos")]
mod mac {
    use super::*;
    use std::ffi::{c_char, c_void};

    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGPreflightScreenCaptureAccess() -> bool;
        fn CGRequestScreenCaptureAccess() -> bool;
    }

    #[link(name = "ApplicationServices", kind = "framework")]
    extern "C" {
        fn AXIsProcessTrusted() -> bool;
    }

    #[link(name = "objc")]
    extern "C" {
        fn sel_registerName(name: *const c_char) -> *mut c_void;
        fn objc_msgSend();
    }

    /// Safely configure an NSWindow on the macOS Main Thread to float above BOTH
    /// regular Desktop Spaces and Full-Screen App Spaces without switching Spaces.
    pub fn configure_fullscreen_overlay(win: &WebviewWindow, window_level: isize) {
        let win_clone = win.clone();
        let _ = win.run_on_main_thread(move || {
            let Ok(raw_ptr) = win_clone.ns_window() else {
                return;
            };
            let ns_win = raw_ptr as *mut c_void;
            if ns_win.is_null() {
                return;
            }

            // NSWindowCollectionBehaviorCanJoinAllSpaces (1 << 0)
            // | NSWindowCollectionBehaviorFullScreenAuxiliary (1 << 8)
            const BEHAVIOR: usize = (1 << 0) | (1 << 8);

            unsafe {
                let sel_behavior = sel_registerName(c"setCollectionBehavior:".as_ptr());
                let send_usize: unsafe extern "C" fn(*mut c_void, *mut c_void, usize) =
                    std::mem::transmute(objc_msgSend as *const ());
                send_usize(ns_win, sel_behavior, BEHAVIOR);

                let sel_level = sel_registerName(c"setLevel:".as_ptr());
                let send_isize: unsafe extern "C" fn(*mut c_void, *mut c_void, isize) =
                    std::mem::transmute(objc_msgSend as *const ());
                send_isize(ns_win, sel_level, window_level);
            }
        });
    }

    /// Safely toggle macOS ActivationPolicy on the Main Thread (Accessory during
    /// overlay/monitoring so macOS never switches away from a full-screen Space).
    pub fn set_accessory_mode(app: &AppHandle, accessory: bool) {
        let app_clone = app.clone();
        let _ = app.run_on_main_thread(move || {
            let policy = if accessory {
                tauri::ActivationPolicy::Accessory
            } else {
                tauri::ActivationPolicy::Regular
            };
            let _ = app_clone.set_activation_policy(policy);
        });
    }

    pub fn check_permissions() -> PermissionStatus {
        let screen_recording = unsafe { CGPreflightScreenCaptureAccess() };
        let accessibility = unsafe { AXIsProcessTrusted() };
        PermissionStatus {
            is_macos: true,
            screen_recording,
            accessibility,
        }
    }

    pub fn request_screen_recording() -> bool {
        let granted = unsafe { CGRequestScreenCaptureAccess() };
        if !granted {
            let _ = std::process::Command::new("open")
                .arg("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
                .spawn();
        }
        granted
    }

    pub fn open_accessibility_settings() {
        let _ = std::process::Command::new("open")
            .arg("x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")
            .spawn();
    }
}

#[cfg(not(target_os = "macos"))]
mod mac {
    use super::*;

    pub fn configure_fullscreen_overlay(_win: &WebviewWindow, _window_level: isize) {}

    pub fn set_accessory_mode(_app: &AppHandle, _accessory: bool) {}

    pub fn check_permissions() -> PermissionStatus {
        PermissionStatus {
            is_macos: false,
            screen_recording: true,
            accessibility: true,
        }
    }

    pub fn request_screen_recording() -> bool {
        true
    }

    pub fn open_accessibility_settings() {}
}

pub use mac::{
    check_permissions, configure_fullscreen_overlay, open_accessibility_settings,
    request_screen_recording, set_accessory_mode,
};
