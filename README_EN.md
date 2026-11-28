<p align="center">
  <img src="./src-tauri/icons/icon.png" width="88" height="88" alt="FolioSnap Logo" />
</p>

<h1 align="center">FolioSnap (素拓)</h1>

<p align="center">
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.1.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Tech-Rust%20%2B%20Tauri%20v2-2D6A4F?style=flat-square" alt="Tech">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

<p align="center">
  Stop taking 80 screenshots by hand and stitching long pages yourself.<br/>
  <strong>FolioSnap</strong> is a tiny, 100% offline desktop tool built with <strong>Rust + Tauri v2</strong> (<strong>2.7 MB</strong> on macOS / <strong>1.7 MB</strong> installer on Windows) that quietly watches your slides or scrolls your long pages and hands you a clean PDF.
</p>

---

## A Quick Look

<table>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/main-page-mode.png" alt="Page Mode Main UI" width="100%" /><br/>
      <sub><b>Page Mode: auto-capture slides as you flip — or let it flip for you</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/main-scroll-mode.png" alt="Scroll Mode Main UI" width="100%" /><br/>
      <sub><b>Scroll Mode: manual watch-to-stitch or hands-free auto-scroll</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/history-modal.png" alt="History and Hidden Vault" width="100%" /><br/>
      <sub><b>History &amp; Hidden Vault: reopen, rename inline, or clean up anytime</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/review-gallery.png" alt="Visual Review Gallery" width="100%" /><br/>
      <sub><b>Review Gallery: multi-select cleanup, undo, and one-click PDF export</b></sub>
    </td>
  </tr>
</table>

---

## What It Actually Solves

### 1. Page Mode — Watch Your Slides, Not Your Screenshot Hotkey
* **Quiet & Fast**: Draws a click-through dashed frame strictly outside your capture area. Blank loading screens are ignored, slide transitions wait until settled, and flipping back a slide won't create duplicates. On Windows, native Win32 GDI capture + background PNG saving keeps everything snappy.
* **Assisted Auto-Page-Turn (New in v2.1)**: Tired of tapping the arrow key 100 times? Turn on *Assisted Page-Turn*. After Slide #1 is saved, just flip to Slide #2 once however you normally do (click window + press `↓`/`→`/`Space`, click a "Next" button, scroll wheel, or drag). FolioSnap looks backward from the exact moment the slide changed so it ignores your window-focus click, immediately stops listening once Slide #2 is saved, and repeats that single action until it hits a duplicate slide or the end of the deck.
* **Stay-Out-of-the-Way Control Bar (New in v2.1)**: Automatically places itself below/above your region (horizontal), beside it (vertical), or shrinks into a tiny **dot + count + Finish** capsule if you're capturing fullscreen — locked dimensions, zero jitter.

### 2. Scroll Mode — Long Articles & Endless Tables in One Clean PDF
* **Manual or Auto-Scroll**: Scroll at your own pace (it flashes amber if you go too fast) or let Auto-Scroll gently roll all the way to the bottom and stop automatically.
* **Built for Repetitive Long Tables**: Exhaustive `1px`-step full-overlap matching keeps financial statements, spreadsheets, and code pages aligned without row-skipping, while automatically stripping fixed top/bottom sticky bars.
* **Smart Whitespace-Seam PDF**: Splits long stitched images along blank lines so text is never cut in half, with uniform page dimensions (matches your selection ratio by default, or pick A4, Letter, B5, 16:9).

### 3. Crisp Multi-Monitor Selection & Easy Cleanup
* Independent 1:1 native overlays per monitor — crisp on Retina/HiDPI and mixed-DPI dual displays, and works right on top of macOS fullscreen windows & Spaces.
* Live cursor-side magnifier (`2x–10x` wheel zoom, crosshair, coordinates, HEX color) + 8 handles + `1px` arrow-key nudging.
* Review Gallery with checkboxes, `Ctrl`/`Cmd+Click`, `Shift+Click`, `Ctrl`/`Cmd+A`, Undo, and one-click PDF export; History + Hidden Vault with inline rename, Finder/Explorer reveal, and double-confirmed permanent delete. Global shortcut stays off by default so it never fights your other apps.

---

## Try It Right Now (Offline Demo Pages Included)

Want to test it without hunting for a deck or long webpage? Open either zero-dependency HTML page in [`demo/`](./demo/) in your browser:

* **Slide Deck Demo** 👉 [`demo/ppt-demo.html`](./demo/ppt-demo.html) — simulated lecture slides with white transitions & animations to test Page Mode, dedup, and Assisted Auto-Page-Turn.
* **Long Page & Table Demo** 👉 [`demo/scroll-demo.html`](./demo/scroll-demo.html) — sticky top bar + rich sections + repetitive long table to test Scroll Mode and smart PDF pagination.

---

## Download & Install

Grab **v2.1.0** from **[GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases)**:

### Windows (10 / 11 64-bit)
* Installer: `FolioSnap_2.1.0_x64-setup.exe` (~1.7 MB), or portable single-file `foliosnap.exe` (~5.4 MB).
* Unsigned indie build — if Windows SmartScreen pops up on first launch, click **More info → Run anyway**.

### macOS (Apple Silicon / macOS 12+)
1. Download `FolioSnap_2.1.0_aarch64.dmg` (~2.7 MB) and drag **`FolioSnap.app`** into **`Applications`**.
2. Not notarized with a \$99/yr Apple Developer account — if macOS says *"FolioSnap is damaged and can't be opened"*, run this once in **Terminal**:
   ```bash
   xattr -cr /Applications/FolioSnap.app
   ```
3. Before your first capture / auto-scroll / assisted turn, FolioSnap will guide you to grant **Screen Recording** and **Accessibility** under **System Settings → Privacy & Security**.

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

[MIT License](./LICENSE) · Copyright (c) 2026 **Camellia Nan**
