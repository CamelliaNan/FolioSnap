import { invoke } from "@tauri-apps/api/core";
import type { CaptureRegion, MonitorSnapshot } from "../types";

interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

const MIN_SEL = 20;
const HANDLE_SIZE = 8;

function normalizeRect(x1: number, y1: number, x2: number, y2: number): Rect {
  return {
    x: Math.min(x1, x2),
    y: Math.min(y1, y2),
    w: Math.abs(x2 - x1),
    h: Math.abs(y2 - y1),
  };
}

export async function renderSelectorView(root: HTMLElement, monitorId: number): Promise<void> {
  const snap = await invoke<MonitorSnapshot | null>("get_monitor_snapshot", { monitorId });
  if (!snap) {
    await invoke("cancel_selection");
    return;
  }

  root.innerHTML = `
    <div class="selector-root" id="sel-root">
      <canvas class="selector-canvas" id="sel-canvas"></canvas>
      <div class="confirm-bar" id="confirm-bar">
        <span class="confirm-size" id="confirm-size">0 × 0 px</span>
        <button class="btn btn-green" id="btn-confirm">开始截取 (Enter)</button>
        <button class="btn" id="btn-reselect">重选</button>
        <button class="btn" id="btn-cancel">取消 (Esc)</button>
      </div>
    </div>
  `;

  const canvas = document.getElementById("sel-canvas") as HTMLCanvasElement;
  const ctx = canvas.getContext("2d")!;
  const confirmBar = document.getElementById("confirm-bar") as HTMLDivElement;
  const confirmSize = document.getElementById("confirm-size") as HTMLSpanElement;

  // Offscreen canvas holding exact 1:1 physical screenshot pixels for crisp magnifier sampling
  const bgImg = new Image();
  const srcCanvas = document.createElement("canvas");
  const srcCtx = srcCanvas.getContext("2d", { willReadFrequently: true })!;

  await new Promise<void>((resolve) => {
    bgImg.onload = () => {
      srcCanvas.width = snap.width;
      srcCanvas.height = snap.height;
      srcCtx.drawImage(bgImg, 0, 0, snap.width, snap.height);
      resolve();
    };
    bgImg.src = snap.dataUrl;
  });

  const dpr = Math.max(1, window.devicePixelRatio || 1);
  let logicalW = window.innerWidth;
  let logicalH = window.innerHeight;

  const resizeCanvas = () => {
    logicalW = window.innerWidth;
    logicalH = window.innerHeight;
    canvas.width = Math.round(logicalW * dpr);
    canvas.height = Math.round(logicalH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  resizeCanvas();
  window.addEventListener("resize", () => {
    resizeCanvas();
    positionToolbar();
    render();
  });

  let mode: "idle" | "drawing" | "confirming" | "moving" | "resizing" = "idle";
  let sel: Rect | null = null;
  let dragStart = { x: 0, y: 0 };
  let moveOffset = { x: 0, y: 0 };
  let activeHandle: string | null = null;
  let cursor = { x: logicalW / 2, y: logicalH / 2 };
  let cursorInside = false;
  let zoom = 5;

  const scaleX = () => snap.width / Math.max(1, logicalW);
  const scaleY = () => snap.height / Math.max(1, logicalH);

  const getHandles = (r: Rect): Record<string, Rect> => {
    const hs = HANDLE_SIZE;
    const h2 = hs / 2;
    const cx = r.x + r.w / 2;
    const cy = r.y + r.h / 2;
    return {
      tl: { x: r.x - h2, y: r.y - h2, w: hs, h: hs },
      tc: { x: cx - h2, y: r.y - h2, w: hs, h: hs },
      tr: { x: r.x + r.w - h2, y: r.y - h2, w: hs, h: hs },
      mr: { x: r.x + r.w - h2, y: cy - h2, w: hs, h: hs },
      br: { x: r.x + r.w - h2, y: r.y + r.h - h2, w: hs, h: hs },
      bc: { x: cx - h2, y: r.y + r.h - h2, w: hs, h: hs },
      bl: { x: r.x - h2, y: r.y + r.h - h2, w: hs, h: hs },
      ml: { x: r.x - h2, y: cy - h2, w: hs, h: hs },
    };
  };

  const hitHandle = (px: number, py: number): string | null => {
    if (!sel) return null;
    for (const [name, hr] of Object.entries(getHandles(sel))) {
      if (px >= hr.x - 4 && px <= hr.x + hr.w + 4 && py >= hr.y - 4 && py <= hr.y + hr.h + 4) {
        return name;
      }
    }
    return null;
  };

  const positionToolbar = () => {
    if (mode !== "confirming" || !sel) {
      confirmBar.style.display = "none";
      return;
    }
    const pw = Math.round(sel.w * scaleX());
    const ph = Math.round(sel.h * scaleY());
    confirmSize.textContent = `${pw} × ${ph} px`;
    confirmBar.style.display = "flex";

    const tbW = confirmBar.offsetWidth || 300;
    const tbH = confirmBar.offsetHeight || 38;
    const x = Math.max(10, Math.min(logicalW - tbW - 10, sel.x + sel.w - tbW));
    let y = sel.y + sel.h + 10;
    if (y + tbH > logicalH - 10) {
      y = sel.y - tbH - 10;
    }
    if (y < 10) y = sel.y + sel.h - tbH - 10;
    confirmBar.style.left = `${Math.round(x)}px`;
    confirmBar.style.top = `${Math.round(y)}px`;
  };

  const drawMagnifier = () => {
    const lens = 150;
    const infoH = 46;
    const totalW = lens;
    const totalH = lens + infoH;
    const off = 22;

    let mx = cursor.x + off;
    let my = cursor.y + off;
    if (mx + totalW > logicalW - 8) mx = cursor.x - off - totalW;
    if (my + totalH > logicalH - 8) my = cursor.y - off - totalH;
    mx = Math.max(8, Math.round(mx));
    my = Math.max(8, Math.round(my));

    // Layered shadow
    ctx.fillStyle = "rgba(28, 24, 20, 0.22)";
    ctx.fillRect(mx + 4, my + 6, totalW, totalH);

    const px = Math.max(0, Math.min(snap.width - 1, Math.round(cursor.x * scaleX())));
    const py = Math.max(0, Math.min(snap.height - 1, Math.round(cursor.y * scaleY())));
    let span = Math.max(11, Math.floor(lens / zoom));
    if (span % 2 === 0) span += 1;
    const half = Math.floor(span / 2);

    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.fillStyle = "#f6f4ef";
    ctx.fillRect(mx, my, lens, lens);
    ctx.drawImage(srcCanvas, px - half, py - half, span, span, mx, my, lens, lens);
    ctx.restore();

    // Crosshair
    const cx = mx + lens / 2;
    const cy = my + lens / 2;
    ctx.strokeStyle = "rgba(43, 91, 132, 0.85)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(mx, cy);
    ctx.lineTo(mx + lens, cy);
    ctx.moveTo(cx, my);
    ctx.lineTo(cx, my + lens);
    ctx.stroke();

    // Lens frame
    ctx.strokeStyle = "#ccc5b9";
    ctx.lineWidth = 2;
    ctx.strokeRect(mx, my, lens, lens);

    // Near-white paper info footer
    ctx.fillStyle = "rgba(253, 252, 250, 0.97)";
    ctx.fillRect(mx, my + lens, totalW, infoH);
    ctx.strokeStyle = "#ccc5b9";
    ctx.lineWidth = 1;
    ctx.strokeRect(mx, my + lens, totalW, infoH);

    const pixel = srcCtx.getImageData(px, py, 1, 1).data;
    const hex =
      "#" +
      [pixel[0], pixel[1], pixel[2]]
        .map((v) => v.toString(16).padStart(2, "0").toUpperCase())
        .join("");

    ctx.fillStyle = "#1e1d1b";
    ctx.font = "11px Consolas, monospace";
    const line1 = sel
      ? `(${snap.x + px},${snap.y + py}) ${Math.round(sel.w * scaleX())}×${Math.round(sel.h * scaleY())}`
      : `POS (${snap.x + px}, ${snap.y + py})`;
    ctx.fillText(line1, mx + 7, my + lens + 17);

    ctx.fillStyle = hex;
    ctx.fillRect(mx + 8, my + lens + 26, 12, 12);
    ctx.strokeStyle = "#e2dcd2";
    ctx.strokeRect(mx + 8, my + lens + 26, 12, 12);

    ctx.fillStyle = "#5e5a53";
    ctx.fillText(`${hex}  [${zoom}x]`, mx + 26, my + lens + 36);
  };

  const render = () => {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, logicalW, logicalH);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(srcCanvas, 0, 0, logicalW, logicalH);

    // Dim mask outside selection
    ctx.fillStyle = "rgba(0, 0, 0, 0.44)";
    ctx.beginPath();
    ctx.rect(0, 0, logicalW, logicalH);
    if (sel && sel.w > 0 && sel.h > 0) {
      ctx.rect(sel.x, sel.y, sel.w, sel.h);
    }
    ctx.fill("evenodd");

    // Top paper hint banner (y=58 safely clears macOS menu bar & MacBook camera notch)
    if (mode === "idle" && cursorInside) {
      const hint = "拖拽框选区域 · 方向键 1px 微调 · 滚轮调放大倍率 · Esc / 右键取消";
      ctx.font = "13px 'Microsoft YaHei UI', 'PingFang SC', sans-serif";
      const tw = ctx.measureText(hint).width + 36;
      const th = 34;
      const hx = Math.round((logicalW - tw) / 2);
      const hy = 58;
      ctx.fillStyle = "rgba(30, 26, 20, 0.2)";
      ctx.fillRect(hx + 3, hy + 5, tw, th);
      ctx.fillStyle = "rgba(253, 252, 250, 0.96)";
      ctx.fillRect(hx, hy, tw, th);
      ctx.strokeStyle = "#ccc5b9";
      ctx.strokeRect(hx, hy, tw, th);
      ctx.fillStyle = "#1e1d1b";
      ctx.fillText(hint, hx + 18, hy + 21);
    }

    // Selection border & 8 handles
    if (sel && sel.w > 0 && sel.h > 0) {
      ctx.strokeStyle = "#2b5b84";
      ctx.lineWidth = 2;
      ctx.strokeRect(sel.x, sel.y, sel.w, sel.h);

      if (mode === "confirming" || mode === "moving" || mode === "resizing") {
        for (const hr of Object.values(getHandles(sel))) {
          ctx.fillStyle = "#fdfcfa";
          ctx.fillRect(hr.x, hr.y, hr.w, hr.h);
          ctx.strokeStyle = "#2b5b84";
          ctx.lineWidth = 1;
          ctx.strokeRect(hr.x, hr.y, hr.w, hr.h);
        }
      }
    }

    if (cursorInside && (mode === "idle" || mode === "drawing" || mode === "resizing")) {
      drawMagnifier();
    }
  };

  const resetSel = () => {
    mode = "idle";
    sel = null;
    activeHandle = null;
    confirmBar.style.display = "none";
    render();
  };

  const confirmSel = async () => {
    if (!sel || sel.w < MIN_SEL || sel.h < MIN_SEL) return;
    const relX = Math.max(0, Math.round(sel.x * scaleX()));
    const relY = Math.max(0, Math.round(sel.y * scaleY()));
    const width = Math.max(1, Math.round(sel.w * scaleX()));
    const height = Math.max(1, Math.round(sel.h * scaleY()));
    const region: CaptureRegion = {
      monitorId: snap.monitorId,
      relX,
      relY,
      width,
      height,
      logicalX: snap.logicalX + sel.x,
      logicalY: snap.logicalY + sel.y,
      logicalW: sel.w,
      logicalH: sel.h,
      physCenterX: snap.x + relX + Math.round(width / 2),
      physCenterY: snap.y + relY + Math.round(height / 2),
    };
    await invoke("confirm_region", { region });
  };

  document.getElementById("btn-confirm")!.onclick = () => void confirmSel();
  document.getElementById("btn-reselect")!.onclick = resetSel;
  document.getElementById("btn-cancel")!.onclick = () => void invoke("cancel_selection");

  canvas.addEventListener("mouseenter", () => {
    cursorInside = true;
    render();
  });
  canvas.addEventListener("mouseleave", () => {
    cursorInside = false;
    render();
  });
  canvas.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    if (mode === "confirming") resetSel();
    else void invoke("cancel_selection");
  });

  canvas.addEventListener("mousedown", (e) => {
    if (e.button !== 0) return;
    const x = e.clientX;
    const y = e.clientY;
    cursor = { x, y };
    cursorInside = true;

    if (mode === "idle") {
      mode = "drawing";
      dragStart = { x, y };
      sel = { x, y, w: 0, h: 0 };
      confirmBar.style.display = "none";
    } else if (mode === "confirming" && sel) {
      const h = hitHandle(x, y);
      if (h) {
        mode = "resizing";
        activeHandle = h;
        confirmBar.style.display = "none";
      } else if (x >= sel.x && x <= sel.x + sel.w && y >= sel.y && y <= sel.y + sel.h) {
        mode = "moving";
        moveOffset = { x: x - sel.x, y: y - sel.y };
        confirmBar.style.display = "none";
      } else {
        mode = "drawing";
        dragStart = { x, y };
        sel = { x, y, w: 0, h: 0 };
        confirmBar.style.display = "none";
      }
    }
    render();
  });

  window.addEventListener("mousemove", (e) => {
    const x = Math.max(0, Math.min(logicalW - 1, e.clientX));
    const y = Math.max(0, Math.min(logicalH - 1, e.clientY));
    cursor = { x, y };
    cursorInside = true;

    if (mode === "drawing") {
      sel = normalizeRect(dragStart.x, dragStart.y, x, y);
    } else if (mode === "moving" && sel) {
      sel.x = Math.max(0, Math.min(logicalW - sel.w, x - moveOffset.x));
      sel.y = Math.max(0, Math.min(logicalH - sel.h, y - moveOffset.y));
    } else if (mode === "resizing" && sel && activeHandle) {
      let left = sel.x;
      let top = sel.y;
      let right = sel.x + sel.w;
      let bottom = sel.y + sel.h;
      if (activeHandle.includes("l")) left = Math.min(x, right - MIN_SEL);
      if (activeHandle.includes("r")) right = Math.max(x, left + MIN_SEL);
      if (activeHandle.includes("t")) top = Math.min(y, bottom - MIN_SEL);
      if (activeHandle.includes("b")) bottom = Math.max(y, top + MIN_SEL);
      sel = { x: left, y: top, w: right - left, h: bottom - top };
    }
    render();
  });

  window.addEventListener("mouseup", (e) => {
    if (e.button !== 0) return;
    if (mode === "drawing") {
      if (!sel || sel.w < MIN_SEL || sel.h < MIN_SEL) resetSel();
      else {
        mode = "confirming";
        positionToolbar();
      }
    } else if (mode === "moving" || mode === "resizing") {
      mode = "confirming";
      activeHandle = null;
      positionToolbar();
    }
    render();
  });

  window.addEventListener("wheel", (e) => {
    zoom = Math.max(2, Math.min(10, zoom + (e.deltaY < 0 ? 1 : -1)));
    render();
  });

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      void invoke("cancel_selection");
      return;
    }
    if (e.key === "Enter" && mode === "confirming") {
      void confirmSel();
      return;
    }
    if (mode === "confirming" && sel) {
      const dx = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
      const dy = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
      if (dx || dy) {
        if (e.shiftKey) {
          sel.w = Math.max(MIN_SEL, sel.w + dx);
          sel.h = Math.max(MIN_SEL, sel.h + dy);
        } else {
          sel.x = Math.max(0, Math.min(logicalW - sel.w, sel.x + dx));
          sel.y = Math.max(0, Math.min(logicalH - sel.h, sel.y + dy));
        }
        positionToolbar();
        render();
      }
    }
  });

  render();
}
