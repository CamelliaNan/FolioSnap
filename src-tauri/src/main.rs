//! FolioSnap (素拓) v2.0.0 desktop entry point.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    foliosnap_lib::run()
}
