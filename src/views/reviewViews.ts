import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { save } from "@tauri-apps/plugin-dialog";
import { openPath } from "@tauri-apps/plugin-opener";
import type { ReviewPayload } from "../types";

export async function renderReviewView(root: HTMLElement): Promise<void> {
  const payload = await invoke<ReviewPayload | null>("get_review_payload");
  if (!payload) return;

  let kept = [...payload.imagePaths];
  const deletedStack: Array<{ idx: number; path: string }> = [];
  let selectedIdx = 0;

  root.innerHTML = `
    <div class="window-frame">
      <div class="paper-shell">
        <div class="title-bar" data-tauri-drag-region>
          <div class="title-left" data-tauri-drag-region>
            <div class="brand-seal">素</div>
            <span class="win-title">素拓</span>
            <span class="win-subtitle">FolioSnap · 截取结果复核与导出</span>
          </div>
          <div class="win-controls">
            <button class="win-btn" id="btn-max" title="最大化">□</button>
            <button class="win-btn close" id="btn-close" title="关闭">×</button>
          </div>
        </div>

        <div class="review-body">
          <div class="review-header">
            <span class="review-summary" id="rev-summary"></span>
            <span class="review-dir">目录：${payload.sessionDir}</span>
          </div>

          <div class="review-split">
            <div class="paper-card" style="padding:8px;overflow:hidden;">
              <div class="gallery-grid" id="gallery-grid"></div>
            </div>
            <div class="paper-card" style="padding:10px;overflow:hidden;">
              <div class="preview-pane" id="preview-pane">选择左侧缩略图查看大图</div>
            </div>
          </div>

          <div class="paper-card action-bar">
            <button class="btn btn-red" id="btn-del">删除选中废片 (Del)</button>
            <button class="btn" id="btn-undo">撤销删除</button>
            <label class="check-item"><input type="checkbox" id="cb-renum" checked />确认时自动连续编号</label>
            <div class="spacer"></div>
            <button class="btn" id="btn-folder">打开文件夹</button>
            <button class="btn btn-ink" id="btn-pdf">一键导出 PDF</button>
            <button class="btn btn-green" id="btn-confirm">确认完成</button>
          </div>
        </div>
      </div>
    </div>
  `;

  const win = getCurrentWindow();
  document.getElementById("btn-max")!.onclick = () => void win.toggleMaximize();
  document.getElementById("btn-close")!.onclick = () => void win.close();

  const grid = document.getElementById("gallery-grid") as HTMLDivElement;
  const preview = document.getElementById("preview-pane") as HTMLDivElement;
  const summary = document.getElementById("rev-summary") as HTMLSpanElement;
  const btnUndo = document.getElementById("btn-undo") as HTMLButtonElement;
  const cbRenum = document.getElementById("cb-renum") as HTMLInputElement;

  const thumbCache = new Map<string, string>();

  const loadThumb = async (path: string, maxWidth: number): Promise<string> => {
    const key = `${path}:${maxWidth}`;
    if (thumbCache.has(key)) return thumbCache.get(key)!;
    const url = await invoke<string>("load_image_data_url", { path, maxWidth });
    thumbCache.set(key, url);
    return url;
  };

  const renderPreview = async () => {
    if (kept.length === 0) {
      preview.textContent = "当前没有保留的截图";
      return;
    }
    selectedIdx = Math.max(0, Math.min(kept.length - 1, selectedIdx));
    const url = await loadThumb(kept[selectedIdx], 960);
    preview.innerHTML = `<img src="${url}" />`;
  };

  const renderGrid = async () => {
    summary.textContent = `共保留 ${kept.length} 张截图（待清理废片 ${deletedStack.length} 张）`;
    btnUndo.disabled = deletedStack.length === 0;
    grid.innerHTML = "";

    for (let i = 0; i < kept.length; i++) {
      const p = kept[i];
      const name = p.split(/[\\/]/).pop() || p;
      const item = document.createElement("div");
      item.className = `slide-item${i === selectedIdx ? " selected" : ""}`;
      item.innerHTML = `<img alt="${name}" /><span class="slide-caption">#${String(i + 1).padStart(3, "0")} ${name}</span>`;
      item.onclick = () => {
        selectedIdx = i;
        void renderGrid();
      };
      grid.appendChild(item);
      void loadThumb(p, 260).then((u) => {
        const img = item.querySelector("img");
        if (img) img.src = u;
      });
    }
    await renderPreview();
  };

  const deleteCurrent = () => {
    if (kept.length === 0) return;
    const [removed] = kept.splice(selectedIdx, 1);
    deletedStack.push({ idx: selectedIdx, path: removed });
    selectedIdx = Math.min(selectedIdx, Math.max(0, kept.length - 1));
    void renderGrid();
  };

  document.getElementById("btn-del")!.onclick = deleteCurrent;
  btnUndo.onclick = () => {
    const last = deletedStack.pop();
    if (!last) return;
    kept.splice(Math.min(last.idx, kept.length), 0, last.path);
    selectedIdx = Math.min(last.idx, kept.length - 1);
    void renderGrid();
  };

  document.getElementById("btn-folder")!.onclick = () => void openPath(payload.sessionDir);

  document.getElementById("btn-pdf")!.onclick = async () => {
    if (kept.length === 0) return;
    const out = await save({
      defaultPath: `${payload.sessionDir}/slides.pdf`,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (!out) return;
    await invoke<number>("export_slides_pdf", { imagePaths: kept, outputPdf: out });
    alert(`已成功导出 ${kept.length} 页 PDF！`);
  };

  document.getElementById("btn-confirm")!.onclick = async () => {
    await invoke("finalize_slides", {
      sessionDir: payload.sessionDir,
      keptPaths: kept,
      deletedPaths: deletedStack.map((d) => d.path),
      prefix: payload.prefix,
      renumber: cbRenum.checked,
    });
    await win.close();
  };

  window.addEventListener("keydown", (e) => {
    if (e.key === "Delete") deleteCurrent();
  });

  await renderGrid();
}

export async function renderScrollReviewView(root: HTMLElement): Promise<void> {
  const payload = await invoke<ReviewPayload | null>("get_review_payload");
  if (!payload || !payload.stitchedPath) return;

  const stitchedPath = payload.stitchedPath;
  const imgUrl = await invoke<string>("load_image_data_url", { path: stitchedPath, maxWidth: 1400 });

  root.innerHTML = `
    <div class="window-frame">
      <div class="paper-shell">
        <div class="title-bar" data-tauri-drag-region>
          <div class="title-left" data-tauri-drag-region>
            <div class="brand-seal">素</div>
            <span class="win-title">素拓</span>
            <span class="win-subtitle">FolioSnap · 滚动长图复核与智能分页</span>
          </div>
          <div class="win-controls">
            <button class="win-btn" id="btn-max" title="最大化">□</button>
            <button class="win-btn close" id="btn-close" title="关闭">×</button>
          </div>
        </div>

        <div class="review-body">
          <div class="review-header">
            <span class="review-summary">滚动长图拼接完成（共 ${payload.stitchCount} 段）</span>
            <span class="review-dir">目录：${payload.sessionDir}</span>
          </div>

          <div class="scroll-preview-pane">
            <img src="${imgUrl}" alt="stitched long image" />
          </div>

          <div class="paper-card action-bar">
            <span style="font-size:12px;color:var(--ink-secondary);">已保存完整长图；智能分页 PDF 会自动沿空白行切分，避免截断文字</span>
            <div class="spacer"></div>
            <button class="btn" id="btn-folder">打开文件夹</button>
            <button class="btn btn-ink" id="btn-smart-pdf">智能分页导出 PDF</button>
            <button class="btn btn-green" id="btn-confirm">确认完成</button>
          </div>
        </div>
      </div>
    </div>
  `;

  const win = getCurrentWindow();
  document.getElementById("btn-max")!.onclick = () => void win.toggleMaximize();
  document.getElementById("btn-close")!.onclick = () => void win.close();
  document.getElementById("btn-folder")!.onclick = () => void openPath(payload.sessionDir);
  document.getElementById("btn-confirm")!.onclick = () => void win.close();

  document.getElementById("btn-smart-pdf")!.onclick = async () => {
    const out = await save({
      defaultPath: `${payload.sessionDir}/scroll_smart.pdf`,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (!out) return;
    const pages = await invoke<number>("export_stitched_smart_pdf", {
      stitchedPath,
      outputPdf: out,
    });
    alert(`已自动按空白行智能切分为 ${pages} 页 PDF！`);
  };
}
