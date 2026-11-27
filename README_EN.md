# FolioSnap (素拓)

<p align="center">
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-1.0.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Python-3.11%2B-2D6A4F?style=flat-square" alt="Python">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

**FolioSnap (素拓)** is a local Windows desktop tool for **watch-based auto-capturing and vertical scroll stitching**.  
Built for **PPT lectures, online courseware, long web articles, and scrollable documents** — simply watch, flip, or scroll as usual while FolioSnap silently monitors your selected region and captures every clean, non-blank frame automatically.

Crafted with a **near-white cotton paper texture, crisp architectural cards, soft drop shadows, and a custom frameless paper window chrome**.

---

## Preview

<table>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/main-page-mode.png" alt="Page Mode Main Window" width="100%" /><br/>
      <sub><b>Page Mode (PPT Slides Auto-Watch)</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/main-scroll-mode.png" alt="Scroll Mode Main Window" width="100%" /><br/>
      <sub><b>Scroll Mode (Manual Watch-to-Stitch & Auto-Scroll)</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="./docs/images/mini-bar.png" alt="Floating Mini Control Bar" width="70%" /><br/>
      <sub><b>Draggable Mini Control Bar (Live Status, Counter, Latest Thumbnail)</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="./docs/images/review-gallery.png" alt="Post-Capture Review Gallery" width="90%" /><br/>
      <sub><b>Review Gallery (Inspect, Delete Bad Frames, Auto-Renumber, One-Click PDF Export)</b></sub>
    </td>
  </tr>
</table>

---

## Key Features

* **Pixel-Accurate Selection + Real-Time Magnifier**
  * Independent 1:1 native overlay per monitor — works seamlessly on **2K/4K displays, multi-monitor setups, and mixed DPI scaling** (e.g. 150% + 100%).
  * Live cursor-side magnifier lens (`2x–10x` zoom via mouse wheel, pixel grid, center crosshair, coordinates, dimensions, HEX color readout, smart edge avoidance).
  * Post-drag **8-handle corner fine-tuning** (with live magnifier), drag-to-move, and `1px` arrow-key nudging.
* **Page Mode (PPT Courseware & Slides)**
  * **White / Blank Screen Filtering**: Combines bright-pixel ratio and grayscale standard deviation to skip white flashes and solid loading screens.
  * **Stability Debounce**: Waits until slide transitions and progressive animations settle before saving.
  * **Back-Flip Deduplication**: 16×16 perceptual dHash skips slides already captured in the current session.
  * **Click-Through Outer Border**: Dashed monitor indicator sits strictly outside the capture rectangle — never appears in screenshots and never blocks clicks.
* **Scroll Mode (Long Documents & Web Pages)**
  * **Manual Watch-to-Stitch**: Scroll naturally at your own pace; coarse-to-fine vertical overlap matching appends only newly revealed pixels and alerts you in amber if you scroll too fast.
  * **Auto-Scroll Stitching**: Sends controllable downward mouse-wheel steps to the selected area, waits for lazy-loaded content to settle, stitches continuously, and stops automatically at the bottom.
  * **Automatic Sticky Header/Footer Exclusion**: Detects stationary bars on first scroll so repeated headers/footers do not pollute the stitched image.
  * **Smart Seam-Finding PDF Export**: Scans for the cleanest whitespace rows near each A4 page break so lines of text and diagrams are never sliced in half.
* **100% Local & Offline**
  * Everything runs locally on your PC with zero cloud uploads. Review captures, remove unwanted frames, auto-renumber (`001, 002...`), and export clean multi-page PDFs.

---

## Getting Started

### Option 1: Download Standalone Executable (Recommended)

Download **`FolioSnap.exe`** from [GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases) and double-click to run on Windows 10/11 — no Python installation required.

### Option 2: Run from Source

Requires Python `3.11+` and [`uv`](https://docs.astral.sh/uv/):

```powershell
git clone https://github.com/CamelliaNan/FolioSnap.git
cd FolioSnap
uv sync
uv run python run.py
```

### Build Standalone `.exe`

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

The standalone executable will be generated at `dist\FolioSnap.exe`.

---

## How to Use

### 1. Page Mode (PPT Slides, Lecture Videos, Image Galleries)

1. Select **Page Mode (翻页模式)**, choose your output folder (defaults to `Pictures/FolioSnap`) and format (`PNG` lossless recommended).
2. Click **Select Region** or press `Ctrl + Shift + A`, then drag across the slide area.
   * Scroll mouse wheel to adjust magnifier zoom (`2x–10x`); use arrow keys for `1px` nudging.
3. Fine-tune edges with the 8 handles if needed, then click **Start** or press `Enter`.
4. Flip through your slides normally. Each stable, non-white change is captured automatically.
   * Press `F7` for a manual snap, `F8` to pause/resume.
5. Press `F9` or click **Finish** to open the Review Gallery — delete any unwanted frames, export directly to PDF, or click **Confirm** to clean up and renumber sequentially.

### 2. Scroll Mode (Long Web Pages, Docs, Continuous PDFs)

1. Switch to **Scroll Mode (滚动模式)** and pick either:
   * **Manual Watch-to-Stitch (手动边滚边拼)**: Scroll downward at a steady pace; if you scroll past the overlap window, the mini bar flashes amber prompting a slight scroll-back.
   * **Auto-Scroll Stitching (自动代滚拼接)**: Release the mouse after confirming the region; FolioSnap scrolls automatically and stops when it reaches the bottom (`F8` to pause, `F9` to stop early).
2. In the Long-Image Review dialog, inspect the stitched result and click **Smart Paginated PDF (智能分页导出 PDF)** to split along blank lines cleanly.

---

## Keyboard Shortcuts

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| `Ctrl + Shift + A` | Global | Start fullscreen region selection |
| `Arrow Keys` | Selection | Nudge cursor or selection box by `1px` |
| `Shift + Arrows` | Confirming Box | Resize selection width/height by `1px` |
| `Mouse Wheel` | Selection | Adjust magnifier zoom (`2x–10x`) |
| `Enter` / `Esc` | Selection | Confirm & start / Cancel |
| `F7` | Page Monitoring | Manual snapshot |
| `F8` | Monitoring | Pause / Resume monitoring (or auto-scroll) |
| `F9` | Monitoring | Finish capture & open review dialog |
| `Delete` | Review Gallery | Delete selected frames |

---

## Tuning Tips

* **Stability Wait** (`400 ms` default): Increase to `600–800 ms` for slow PPT animations; decrease to `200 ms` for instant static page flips.
* **Change Sensitivity** (`0.8 %` default): Lower to `0.3–0.5 %` to catch single-line bullet reveals; raise to `1.5–3.0 %` if a video seek bar causes false triggers.
* **White Screen Threshold** (`97.5 %` default): Raise to `99.0 %` if minimalist white slides with very few words are being skipped.
* **Auto-Scroll Step & Delay** (`3 notches` / `450 ms` default): Increase delay to `700–1000 ms` for pages with heavy lazy-loaded images.

---

## License

Released under the [MIT License](./LICENSE).
