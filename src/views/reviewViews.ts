import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { save } from "@tauri-apps/plugin-dialog";
import type { ReviewPayload } from "../types";

const ICON_MAXIMIZE = `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><rect x="3" y="3" width="10" height="10" rx="0.5"/></svg>`;
const ICON_CLOSE = `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><line x1="3.5" y1="3.5" x2="12.5" y2="12.5"/><line x1="12.5" y1="3.5" x2="3.5" y2="12.5"/></svg>`;

async function openLocalFolder(path: string): Promise<void> {
  try {
    await invoke("open_folder", { path });
  } catch (err) {
    alert(`打开文件夹失败：${String(err)}`);
  }
}

export async function renderReviewView(root: HTMLElement): Promise<void> {
  const payload = await invoke<ReviewPayload | null>("get_review_payload");
  if (!payload) return;

  let kept = [...payload.imagePaths];
  const deletedStack: Array<{ idx: number; path: string }> = [];
  let selectedIdx = 0;
  let previewToken = 0;
  let gridRenderToken = 0;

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
            <button class="win-btn" id="btn-max" title="最大化">${ICON_MAXIMIZE}</button>
            <button class="win-btn close" id="btn-close" title="关闭">${ICON_CLOSE}</button>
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
  let itemNodes: HTMLDivElement[] = [];

  const loadThumb = async (path: string, maxWidth: number): Promise<string> => {
    const key = `${path}:${maxWidth}`;
    if (thumbCache.has(key)) return thumbCache.get(key)!;
    const url = await invoke<string>("load_image_data_url", { path, maxWidth });
    thumbCache.set(key, url);
    return url;
  };

  const renderPreview = async () => {
    const myToken = ++previewToken;
    if (kept.length === 0) {
      preview.textContent = "当前没有保留的截图";
      return;
    }
    selectedIdx = Math.max(0, Math.min(kept.length - 1, selectedIdx));
    const targetPath = kept[selectedIdx];
    try {
      const url = await loadThumb(targetPath, 960);
      if (myToken !== previewToken) return;
      preview.innerHTML = `<img src="${url}" />`;
    } catch {
      if (myToken === previewToken) {
        preview.textContent = "预览加载失败";
      }
    }
  };

  const selectIndex = (idx: number) => {
    if (idx < 0 || idx >= kept.length) return;
    if (itemNodes[selectedIdx]) {
      itemNodes[selectedIdx].classList.remove("selected");
    }
    selectedIdx = idx;
    if (itemNodes[selectedIdx]) {
      itemNodes[selectedIdx].classList.add("selected");
    }
    void renderPreview();
  };

  const rebuildGrid = () => {
    const myGridToken = ++gridRenderToken;
    summary.textContent = `共保留 ${kept.length} 张截图（待清理废片 ${deletedStack.length} 张）`;
    btnUndo.disabled = deletedStack.length === 0;
    grid.innerHTML = "";
    itemNodes = [];

    for (let i = 0; i < kept.length; i++) {
      const p = kept[i];
      const name = p.split(/[\\/]/).pop() || p;
      const item = document.createElement("div");
      item.className = `slide-item${i === selectedIdx ? " selected" : ""}`;
      item.innerHTML = `<img alt="${name}" /><span class="slide-caption">#${String(i + 1).padStart(3, "0")} ${name}</span>`;
      item.addEventListener("click", () => selectIndex(i));
      grid.appendChild(item);
      itemNodes.push(item);
    }

    void renderPreview();

    // Load thumbnails cleanly in small batches to avoid saturating IPC
    void (async () => {
      const batchSize = 4;
      for (let start = 0; start < kept.length; start += batchSize) {
        if (myGridToken !== gridRenderToken) return;
        const slice = kept.slice(start, start + batchSize);
        await Promise.all(
          slice.map(async (p, offset) => {
            try {
              const u = await loadThumb(p, 260);
              if (myGridToken !== gridRenderToken) return;
              const img = itemNodes[start + offset]?.querySelector("img");
              if (img) img.src = u;
            } catch {
              // ignore individual thumb error
            }
          }),
        );
      }
    })();
  };

  const deleteCurrent = () => {
    if (kept.length === 0) return;
    const [removed] = kept.splice(selectedIdx, 1);
    deletedStack.push({ idx: selectedIdx, path: removed });
    selectedIdx = Math.min(selectedIdx, Math.max(0, kept.length - 1));
    rebuildGrid();
  };

  document.getElementById("btn-del")!.onclick = deleteCurrent;
  btnUndo.onclick = () => {
    const last = deletedStack.pop();
    if (!last) return;
    kept.splice(Math.min(last.idx, kept.length), 0, last.path);
    selectedIdx = Math.min(last.idx, kept.length - 1);
    rebuildGrid();
  };

  document.getElementById("btn-folder")!.onclick = () => void openLocalFolder(payload.sessionDir);

  document.getElementById("btn-pdf")!.onclick = async () => {
    if (kept.length === 0) return;
    const out = await save({
      defaultPath: `${payload.sessionDir}/slides.pdf`,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (!out) return;
    try {
      await invoke<number>("export_slides_pdf", { imagePaths: kept, outputPdf: out });
      alert(`已成功导出 ${kept.length} 页 PDF！`);
    } catch (err) {
      alert(`导出 PDF 失败：${String(err)}`);
    }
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
    else if (e.key === "ArrowRight" || e.key === "ArrowDown") selectIndex(selectedIdx + 1);
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") selectIndex(selectedIdx - 1);
  });

  rebuildGrid();
}

export async function renderScrollReviewView(root: HTMLElement): Promise<void> {
  const payload = await invoke<ReviewPayload | null>("get_review_payload");
  if (!payload || !payload.stitchedPath) return;

  const stitchedPath = payload.stitchedPath;
  const imgUrl = await invoke<string>("load_image_data_url", { path: stitchedPath, maxWidth: 1400 });
  const regionRatio = payload.regionAspectRatio > 0.05 ? payload.regionAspectRatio : 1.4142;
  const regionRatioLabel = `默认：按框选比例 (1:${regionRatio.toFixed(2)})`;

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
            <button class="win-btn" id="btn-max" title="最大化">${ICON_MAXIMIZE}</button>
            <button class="win-btn close" id="btn-close" title="关闭">${ICON_CLOSE}</button>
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
            <span style="font-size:12px;color:var(--ink-secondary);white-space:nowrap;">分页比例</span>
            <select id="pdf-ratio-select" style="max-width:235px;">
              <option value="${regionRatio.toFixed(4)}">${regionRatioLabel}</option>
              <option value="1.4142">A4 纵向（210×297 · 1:1.41）</option>
              <option value="0.7071">A4 横向（297×210 · 1.41:1）</option>
              <option value="1.2941">Letter 纵向（8.5×11" · 1:1.29）</option>
              <option value="1.4205">B5 纵向（176×250 · 1:1.42）</option>
              <option value="0.5625">16:9 宽屏课件（16:9）</option>
            </select>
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
  document.getElementById("btn-folder")!.onclick = () => void openLocalFolder(payload.sessionDir);
  document.getElementById("btn-confirm")!.onclick = () => void win.close();

  const ratioSelect = document.getElementById("pdf-ratio-select") as HTMLSelectElement;
  document.getElementById("btn-smart-pdf")!.onclick = async () => {
    const out = await save({
      defaultPath: `${payload.sessionDir}/scroll_smart.pdf`,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (!out) return;
    const selectedRatio = Number(ratioSelect.value) || regionRatio;
    try {
      const pages = await invoke<number>("export_stitched_smart_pdf", {
        stitchedPath,
        outputPdf: out,
        pageAspectRatio: selectedRatio,
      });
      alert(`已按统一尺寸沿空白行智能切分为 ${pages} 页 PDF！`);
    } catch (err) {
      alert(`导出 PDF 失败：${String(err)}`);
    }
  };
}
