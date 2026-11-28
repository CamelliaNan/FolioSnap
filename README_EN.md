# FolioSnap (素拓)

<p align="center">
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-2.0.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Tech-Rust%20%2B%20Tauri%20v2-2D6A4F?style=flat-square" alt="Tech">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

**FolioSnap (素拓)** is an ultra-lightweight cross-platform (Windows & macOS) desktop tool built with **Rust + Tauri v2** (~3.8 MB standalone on Windows) for **watch-based auto-capturing and vertical scroll stitching**.

Designed for **PPT lectures, online courseware, long web articles, and scrollable documents** — simply watch, flip, or scroll naturally while FolioSnap silently captures every clean, non-blank frame.

---

## Key Features

* **Pixel-Accurate Selection + Retina/HiDPI Magnifier**
  * Independent 1:1 native overlay per monitor with full Retina/HiDPI backing-store rendering across multi-monitor and mixed-DPI setups.
  * Works seamlessly across macOS Spaces (multiple desktops).
  * Live cursor-side magnifier (`2x–10x` wheel zoom, crosshair, coordinates, dimensions, HEX swatch) + 8-handle fine-tuning + `1px` arrow-key nudging.
* **Page Mode (PPT Slides & E-Books)**
  * Automatic white/blank screen filtering, animation stability debounce, and 16×16 perceptual dHash back-flip deduplication.
  * Click-through dashed outer border strictly outside the capture rectangle.
  * Review Gallery with per-card checkboxes, `Ctrl`/`Cmd+Click` multi-select, `Shift+Click` range select, `Ctrl`/`Cmd+A` select all, batch delete/undo, auto-renumbering, and one-click PDF export.
* **Scroll Mode (Manual Watch-to-Stitch & Auto-Scroll)**
  * Millisecond-level vertical overlap matching with amber "too fast" scroll-back alerts and automatic sticky header/footer exclusion.
  * Auto-scroll mode sends gentle downward wheel steps and stops automatically at the bottom.
  * **Uniform-Size Smart Paginated PDF**: cuts cleanly along whitespace seams (never slicing text) while keeping every PDF page strictly uniform in size — defaults to the selected region aspect ratio, with presets for A4 Portrait/Landscape, Letter, B5, and 16:9.
* **Preferences, Cache & History**
  * Built-in Settings modal: global selection hotkey is disabled by default to prevent conflicts and can be customized freely; includes cache reset & history management.
  * Customizable Document Name (defaults to `翻页/滚动_timestamp`), auto-persisted local parameters, and accessible History records that reopen directly into the Review/PDF editor without ever deleting local files when cleared.

---

## Download & Installation

Grab the latest build from [GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases):

### Windows (10 / 11 64-bit)
* Download `FolioSnap_2.0.0_x64-setup.exe` (installer) or standalone `foliosnap.exe` and double-click to run.
* *Note*: Since this indie open-source release is unsigned, Windows SmartScreen may show a warning on first launch — click **More info → Run anyway** once.

### macOS (Apple Silicon / macOS 12+)
1. Download `FolioSnap_2.0.0_aarch64.dmg` and drag **`FolioSnap.app`** into **Applications**.
2. Because this open-source app is ad-hoc signed rather than notarized with a paid Apple Developer account (\$99/yr), macOS Gatekeeper may say *"FolioSnap is damaged and can't be opened."* Run this single command in **Terminal** to remove the quarantine flag:
   ```bash
   xattr -cr /Applications/FolioSnap.app
   ```
3. On first capture or auto-scroll, grant **Screen Recording** and **Accessibility** permissions under **System Settings → Privacy & Security**.

---

## Build from Source

Requires Node.js `20+` and Rust `stable`:

```bash
npm install
npm run build
npm run tauri build
```

---

## License

Released under the [MIT License](./LICENSE) · Copyright (c) 2026 **Camellia Nan**
