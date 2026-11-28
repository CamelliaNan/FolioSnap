<p align="center">
  <img src="./src-tauri/icons/icon.png" width="88" height="88" alt="FolioSnap Logo" />
</p>

<h1 align="center">FolioSnap (素拓)</h1>

<p align="center">
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.0.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Tech-Rust%20%2B%20Tauri%20v2-2D6A4F?style=flat-square" alt="Tech">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

<p align="center">
  An ultra-lightweight cross-platform desktop tool built with <strong>Rust + Tauri v2</strong> (<strong>2.3 MB</strong> on macOS / <strong>3.9 MB</strong> standalone on Windows) for <strong>watch-based PPT auto-capturing</strong> and <strong>seamless long-page &amp; long-table scroll stitching to PDF</strong> — 100% local and offline.
</p>

---

## Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/main-page-mode.png" alt="Page Mode Main UI" width="100%" /><br/>
      <sub><b>Main Window · Page Mode (PPT Auto-Capture)</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/main-scroll-mode.png" alt="Scroll Mode Main UI" width="100%" /><br/>
      <sub><b>Main Window · Scroll Mode (Manual &amp; Auto-Scroll)</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/history-modal.png" alt="History and Hidden Vault" width="100%" /><br/>
      <sub><b>History &amp; Hidden Vault (Inline Rename / Reveal Folder / Delete)</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/review-gallery.png" alt="Visual Review Gallery" width="100%" /><br/>
      <sub><b>Review Gallery (Multi-Select / Batch Delete / One-Click PDF)</b></sub>
    </td>
  </tr>
</table>

---

## Key Features

### 1. Pixel-Accurate Selection & Multi-Monitor HiDPI Support
* **Native 1:1 Per-Monitor Overlays**: Independent native overlay per display with full Retina/HiDPI backing-store rendering and mixed-DPI multi-monitor support (e.g., 150% portrait + 100% 2K landscape).
* **macOS Fullscreen & Spaces Ready**: Trigger selection and monitoring directly on top of fullscreen browsers, keynote decks, or any macOS Space without switching desktops; the top hint bar automatically clears the MacBook camera notch.
* **Precision Calibration**: Cursor-side live magnifier (`2x–10x` wheel zoom, crosshair, coordinates, dimensions, HEX swatch, auto edge-avoidance) + 8 resize handles + `1px` arrow-key nudging.

### 2. Page Mode (PPT Slides, Online Lectures & E-Books)
* **Silent Watch-to-Capture**: Draws a click-through dashed monitoring border strictly outside the capture rectangle so it never appears in screenshots or interferes with slide navigation.
* **Smart Frame State Machine**:
  * **White/Blank Screen Filter**: Skips blank loading transitions automatically.
  * **Stability Debounce**: Waits for slide animations to settle before saving.
  * **Back-Flip Deduplication**: 16×16 perceptual dHash detects previously captured slides and skips duplicates when you flip back.
* **Effortless Control**: Compact floating control bar with real-time count & status, plus `F7` manual snap, `F8` pause/resume, and `F9` / `Esc` to finish and open the Review Gallery.

### 3. Scroll Mode (Manual Watch-to-Stitch & Auto-Scroll)
* **Full-Overlap Precision Matching (Long-Table Optimized)**: Exhaustive `1px`-step coarse scan + dense full-overlap verification eliminates off-by-N-row misalignment even on repetitive **long tables, spreadsheets, financial statements, and code listings**.
* **Two Scroll Workflows**:
  * **Manual Watch-to-Stitch**: Scroll at your own pace while FolioSnap incrementally stitches frames in real time, flashing an amber warning if you scroll too fast.
  * **Auto-Scroll**: Sends smooth downward scroll events into the selected region and stops automatically upon reaching the bottom.
* **Automatic Sticky Bar Exclusion**: Detects and strips fixed headers and footers so they never repeat down the stitched image.
* **Uniform-Size Smart Paginated PDF**: Cuts cleanly along minimum-ink whitespace seams (never slicing lines of text) while keeping every PDF page strictly uniform in size — defaults to the selected region aspect ratio, with presets for A4 Portrait/Landscape, Letter, B5, and 16:9.

### 4. Visual Review Gallery & Pure-Rust PDF Export
* **Fast Batch Cleanup**: Per-thumbnail checkboxes with `Ctrl`/`Cmd+Click` multi-select, `Shift+Click` range select, `Ctrl`/`Cmd+A` select all, `Delete` batch removal, multi-step Undo, and automatic renumbering.
* **Zero-Dependency PDF Export**: Pure-Rust multi-page PDF export, one-click local folder reveal, and confirmed permanent deletion of the session and its local files.

### 5. Document Naming, History, Hidden Vault & Preferences
* **Custom Document Name**: Defaults to `翻页/滚动_timestamp` placeholder and accepts any custom session title.
* **History & Hidden Vault**: Reopen any local session to re-edit or re-export PDF, rename inline, reveal the folder in Explorer/Finder, move items to/from the **Hidden Vault** without touching local files, or permanently delete a record together with its local images and folder (with double confirmation).
* **Conflict-Free Settings**: Global selection shortcut is disabled by default to prevent conflicts and can be enabled & custom-recorded anytime; all preferences persist locally with one-click reset.

---

## Try It Right Away: Built-in Offline Demo Pages

The [`demo/`](./demo/) folder includes two self-contained, zero-dependency HTML demo pages — simply open them in any browser to test FolioSnap end-to-end:

| Demo Page | Path | Best For | Highlights |
| :--- | :--- | :--- | :--- |
| **PPT Slide Deck Demo** | [`demo/ppt-demo.html`](./demo/ppt-demo.html) | Page Mode | Simulated multi-slide deck with white loading transitions & animations to test blank filtering, stability debounce, and back-flip dedup |
| **Long Document & Table Demo** | [`demo/scroll-demo.html`](./demo/scroll-demo.html) | Scroll Mode | Features a sticky top navbar, rich sections, and a long repetitive table to test manual/auto-scroll stitching, sticky-bar removal, and smart PDF pagination |

---

## Download & Installation

Download **v2.0.0** from **[GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases)**:

### Windows (Windows 10 / 11 64-bit)
* **Installer**: `FolioSnap_2.0.0_x64-setup.exe` (~1.4 MB)
* **Portable Standalone**: `foliosnap.exe` (~3.9 MB) — double-click and run directly.
* *Note*: Because this indie open-source release is unsigned, Windows SmartScreen may prompt once on first launch — click **More info → Run anyway**.

### macOS (Apple Silicon / macOS 12+)
1. Download `FolioSnap_2.0.0_aarch64.dmg` (~2.3 MB) and drag **`FolioSnap.app`** into **`Applications`**.
2. Because this open-source release is not notarized with a paid Apple Developer account (\$99/yr), macOS Gatekeeper may say *"FolioSnap is damaged and can't be opened."* Run this single command in **Terminal** once:
   ```bash
   xattr -cr /Applications/FolioSnap.app
   ```
3. **Pre-Flight Permission Guide**: Before starting capture or auto-scroll, FolioSnap checks required permissions and guides you to enable **Screen Recording** (for capture) and **Accessibility** (for auto-scroll) under **System Settings → Privacy & Security**.

---

## Shortcuts

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| Custom (enable in Settings) | Global | Disabled by default to prevent conflicts; customize freely in Settings |
| `Arrow Keys` / `Shift + Arrow` | Region Selection | `1px` move / resize fine-tuning |
| `Mouse Wheel` | Region Selection | Adjust magnifier zoom (`2x–10x`) |
| `Enter` / `Esc` | Region Selection | Confirm selection / Cancel |
| `F7` | Page Monitoring | Manual instant snapshot |
| `F8` | Monitoring | Pause / Resume (including Auto-Scroll) |
| `F9` / `Esc` | Monitoring | Finish capture / stitching and open Review Gallery |
| `Ctrl/Cmd+A`, `Ctrl/Cmd+Click`, `Shift+Click`, `Delete` | Review Gallery | Select all / Multi-select / Range select / Batch delete |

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
