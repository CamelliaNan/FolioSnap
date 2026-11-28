import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import type {
  MonitorStatusEvent,
  ScrollStitchedEvent,
  SlideCapturedEvent,
} from "../types";

export async function renderBorderView(root: HTMLElement): Promise<void> {
  root.innerHTML = `<div class="monitor-border" id="border-box"></div>`;
  const box = document.getElementById("border-box") as HTMLDivElement;

  const flash = () => {
    box.classList.add("flash");
    setTimeout(() => box.classList.remove("flash"), 220);
  };

  await listen("slide-captured", flash);
  await listen("scroll-stitched", flash);
  await listen<MonitorStatusEvent>("monitor-status", (ev) => {
    box.style.borderColor = ev.payload.color;
  });
}

export async function renderMiniBarView(root: HTMLElement, mode: "page" | "scroll"): Promise<void> {
  const isPage = mode === "page";
  root.innerHTML = `
    <div class="minibar-wrap">
      <div class="minibar-card" data-tauri-drag-region>
        <div class="status-col" data-tauri-drag-region>
          <div class="status-top" data-tauri-drag-region>
            <div class="status-dot" id="dot"></div>
            <span class="count-badge" id="count-badge">${isPage ? "已截 0 张" : "总高 0 px"}</span>
          </div>
          <div class="status-text" id="status-text">${isPage ? "监控中，等待画面变化" : "滚动拼接监控中..."}</div>
        </div>
        <div class="thumb-box" id="thumb-box">暂无</div>
        <button class="btn" id="btn-pause">暂停 (F8)</button>
        ${isPage ? `<button class="btn btn-ink" id="btn-snap">补截 (F7)</button>` : ""}
        <button class="btn btn-red" id="btn-finish">${isPage ? "完成截取 (F9)" : "完成拼接 (F9)"}</button>
      </div>
    </div>
  `;

  const dot = document.getElementById("dot") as HTMLDivElement;
  const badge = document.getElementById("count-badge") as HTMLSpanElement;
  const statusText = document.getElementById("status-text") as HTMLDivElement;
  const thumbBox = document.getElementById("thumb-box") as HTMLDivElement;
  const btnPause = document.getElementById("btn-pause") as HTMLButtonElement;

  const togglePause = async () => {
    const paused = await invoke<boolean>("toggle_pause");
    btnPause.textContent = paused ? "继续 (F8)" : "暂停 (F8)";
  };

  btnPause.onclick = () => void togglePause();
  const btnSnap = document.getElementById("btn-snap");
  if (btnSnap) {
    btnSnap.onclick = () => void invoke("request_manual_snap");
  }
  document.getElementById("btn-finish")!.onclick = () => void invoke("finish_monitoring");

  await listen<MonitorStatusEvent>("monitor-status", (ev) => {
    statusText.textContent = ev.payload.text;
    dot.style.background = ev.payload.color;
  });

  await listen<SlideCapturedEvent>("slide-captured", (ev) => {
    badge.textContent = `已截 ${ev.payload.count} 张`;
    if (ev.payload.thumbDataUrl) {
      thumbBox.innerHTML = `<img src="${ev.payload.thumbDataUrl}" />`;
    }
  });

  await listen<ScrollStitchedEvent>("scroll-stitched", (ev) => {
    badge.textContent = `${ev.payload.totalHeight} px · ${ev.payload.stitchCount} 段`;
    if (ev.payload.thumbDataUrl) {
      thumbBox.innerHTML = `<img src="${ev.payload.thumbDataUrl}" />`;
    }
  });

  await listen("hotkey-pause", () => void togglePause());
  await listen("hotkey-finish", () => void invoke("finish_monitoring"));
  await listen("scroll-auto-finished", () => void invoke("finish_monitoring"));
  await listen("page-auto-finished", () => void invoke("finish_monitoring"));

  // Sync current state immediately (plus a quick 180ms follow-up) in case Frame 1 was captured during WebView mount
  const syncLiveState = async () => {
    try {
      const live = await invoke<{
        isScroll: boolean;
        count: number;
        totalHeight: number;
        stitchCount: number;
        statusText: string;
        statusColor: string;
        thumbDataUrl: string;
      } | null>("get_monitor_live_state");
      if (live) {
        statusText.textContent = live.statusText;
        dot.style.background = live.statusColor;
        if (live.isScroll) {
          if (live.stitchCount > 0) {
            badge.textContent = `${live.totalHeight} px · ${live.stitchCount} 段`;
          }
        } else if (live.count > 0) {
          badge.textContent = `已截 ${live.count} 张`;
        }
        if (live.thumbDataUrl) {
          thumbBox.innerHTML = `<img src="${live.thumbDataUrl}" />`;
        }
      }
    } catch {
      // Ignore if session already ended
    }
  };
  await syncLiveState();
  window.setTimeout(() => void syncLiveState(), 180);

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      void invoke("finish_monitoring");
    }
  });
}
