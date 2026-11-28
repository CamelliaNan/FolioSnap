import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { confirm, save } from "@tauri-apps/plugin-dialog";
import type { ReviewPayload } from "../types";

const ICON_BRAND = `<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><defs><filter id="fs-brand-shadow-rev" x="-25%" y="-25%" width="150%" height="165%"><feDropShadow dx="0" dy="1.4" stdDeviation="1.1" flood-color="#3F3A32" flood-opacity="0.22"/></filter></defs><rect x="2.5" y="4.5" width="19" height="15" rx="1.8" fill="#FFFFFF" stroke="#CFC9BD" stroke-width="1.1" filter="url(#fs-brand-shadow-rev)"/></svg>`;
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
  const deletedBatches: Array<Array<{ idx: number; path: string }>> = [];
  let selectedSet = new Set<number>(kept.length > 0 ? [0] : []);
  let activeIdx = 0;
  let anchorIdx = 0;
  let previewToken = 0;
  let gridRenderToken = 0;

  root.innerHTML = `
    <div class="window-frame">
      <div class="paper-shell">
        <div class="title-bar" data-tauri-drag-region>
          <div class="title-left" data-tauri-drag-region>
            <div class="brand-seal">${ICON_BRAND}</div>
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
            <button class="btn btn-red" id="btn-delete-session" title="彻底删除本次记录及本地图片和文件夹">删除本次记录</button>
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
  const btnDel = document.getElementById("btn-del") as HTMLButtonElement;
  const btnUndo = document.getElementById("btn-undo") as HTMLButtonElement;
  const cbRenum = document.getElementById("cb-renum") as HTMLInputElement;

  const thumbCache = new Map<string, string>();
  let itemNodes: HTMLDivElement[] = [];

  const totalDeletedCount = () => deletedBatches.reduce((acc, b) => acc + b.length, 0);

  const loadThumb = async (path: string, maxWidth: number): Promise<string> => {
    const key = `${path}:${maxWidth}`;
    if (thumbCache.has(key)) return thumbCache.get(key)!;
    const url = await invoke<string>("load_image_data_url", { path, maxWidth });
    thumbCache.set(key, url);
    return url;
  };

  const syncSelectionUI = () => {
    const selCount = selectedSet.size;
    summary.textContent = `共保留 ${kept.length} 张截图（已选 ${selCount} 张 · 待清理废片 ${totalDeletedCount()} 张）`;
    btnDel.disabled = selCount === 0;
    btnDel.textContent = selCount > 0 ? `删除选中废片 (${selCount})` : "删除选中废片 (Del)";
    btnUndo.disabled = deletedBatches.length === 0;

    for (let i = 0; i < itemNodes.length; i++) {
      const node = itemNodes[i];
      const isSel = selectedSet.has(i);
      node.classList.toggle("selected", isSel);
      node.classList.toggle("active-preview", i === activeIdx);
      const cb = node.querySelector(".slide-check") as HTMLInputElement | null;
      if (cb) cb.checked = isSel;
    }
  };

  const renderPreview = async () => {
    const myToken = ++previewToken;
    if (kept.length === 0) {
      preview.textContent = "当前没有保留的截图";
      return;
    }
    activeIdx = Math.max(0, Math.min(kept.length - 1, activeIdx));
    const targetPath = kept[activeIdx];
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

  const handleCardClick = (idx: number, e: MouseEvent) => {
    if (idx < 0 || idx >= kept.length) return;
    const isCtrl = e.ctrlKey || e.metaKey;
    if (e.shiftKey) {
      const start = Math.min(anchorIdx, idx);
      const end = Math.max(anchorIdx, idx);
      if (!isCtrl) selectedSet.clear();
      for (let k = start; k <= end; k++) selectedSet.add(k);
    } else if (isCtrl) {
      if (selectedSet.has(idx)) selectedSet.delete(idx);
      else selectedSet.add(idx);
      anchorIdx = idx;
    } else {
      selectedSet = new Set([idx]);
      anchorIdx = idx;
    }
    activeIdx = idx;
    syncSelectionUI();
    void renderPreview();
  };

  const handleCheckboxToggle = (idx: number, checked: boolean) => {
    if (checked) selectedSet.add(idx);
    else selectedSet.delete(idx);
    anchorIdx = idx;
    activeIdx = idx;
    syncSelectionUI();
    void renderPreview();
  };

  const selectSingle = (idx: number) => {
    if (kept.length === 0) return;
    const clamped = Math.max(0, Math.min(kept.length - 1, idx));
    selectedSet = new Set([clamped]);
    activeIdx = clamped;
    anchorIdx = clamped;
    syncSelectionUI();
    itemNodes[clamped]?.scrollIntoView({ block: "nearest" });
    void renderPreview();
  };

  const rebuildGrid = () => {
    const myGridToken = ++gridRenderToken;
    grid.innerHTML = "";
    itemNodes = [];

    for (let i = 0; i < kept.length; i++) {
      const p = kept[i];
      const name = p.split(/[\\/]/).pop() || p;
      const item = document.createElement("div");
      item.className = "slide-item";
      item.innerHTML = `<input type="checkbox" class="slide-check" title="勾选/取消勾选" /><img alt="${name}" /><span class="slide-caption">#${String(i + 1).padStart(3, "0")} ${name}</span>`;

      const cb = item.querySelector(".slide-check") as HTMLInputElement;
      cb.addEventListener("click", (ev) => {
        ev.stopPropagation();
        handleCheckboxToggle(i, cb.checked);
      });
      item.addEventListener("click", (ev) => handleCardClick(i, ev));
      grid.appendChild(item);
      itemNodes.push(item);
    }

    syncSelectionUI();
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

  const deleteSelected = () => {
    if (selectedSet.size === 0 || kept.length === 0) return;
    const sortedDesc = Array.from(selectedSet)
      .filter((i) => i >= 0 && i < kept.length)
      .sort((a, b) => b - a);
    if (sortedDesc.length === 0) return;

    const batch: Array<{ idx: number; path: string }> = [];
    for (const idx of sortedDesc) {
      const [removed] = kept.splice(idx, 1);
      batch.push({ idx, path: removed });
    }
    // Store ascending so undo re-inserts at exact original positions
    batch.reverse();
    deletedBatches.push(batch);

    const nextIdx = Math.min(sortedDesc[sortedDesc.length - 1], Math.max(0, kept.length - 1));
    selectedSet = kept.length > 0 ? new Set([nextIdx]) : new Set();
    activeIdx = nextIdx;
    anchorIdx = nextIdx;
    rebuildGrid();
  };

  btnDel.onclick = deleteSelected;
  btnUndo.onclick = () => {
    const batch = deletedBatches.pop();
    if (!batch || batch.length === 0) return;
    const restoredIndices: number[] = [];
    for (const entry of batch) {
      const pos = Math.min(entry.idx, kept.length);
      kept.splice(pos, 0, entry.path);
      restoredIndices.push(pos);
    }
    selectedSet = new Set(restoredIndices);
    activeIdx = restoredIndices[0] ?? 0;
    anchorIdx = activeIdx;
    rebuildGrid();
  };

  document.getElementById("btn-folder")!.onclick = () => void openLocalFolder(payload.sessionDir);

  document.getElementById("btn-delete-session")!.onclick = async () => {
    const ok = await confirm(
      `确定彻底删除本次截取的所有图片和本地文件夹吗？\n\n目录：${payload.sessionDir}\n\n此操作将同时删除历史记录与磁盘文件，且无法恢复！`,
      { title: "确认彻底删除本次截取", kind: "warning" },
    );
    if (!ok) return;
    try {
      await invoke("delete_session_and_files", { sessionDir: payload.sessionDir });
      await win.close();
    } catch (err) {
      alert(`删除失败：${String(err)}`);
    }
  };

  document.getElementById("btn-pdf")!.onclick = async () => {
    if (kept.length === 0) return;
    const baseName = payload.sessionDir.split(/[\\/]/).pop() || "slides";
    const out = await save({
      defaultPath: `${payload.sessionDir}/${baseName}.pdf`,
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
    const allDeleted = deletedBatches.flatMap((b) => b.map((d) => d.path));
    await invoke("finalize_slides", {
      sessionDir: payload.sessionDir,
      keptPaths: kept,
      deletedPaths: allDeleted,
      prefix: payload.prefix,
      renumber: cbRenum.checked,
    });
    await win.close();
  };

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.code === "KeyA") {
      e.preventDefault();
      selectedSet = new Set(kept.map((_, i) => i));
      syncSelectionUI();
    } else if (e.key === "Delete") {
      deleteSelected();
    } else if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      selectSingle(activeIdx + 1);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      selectSingle(activeIdx - 1);
    }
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
            <div class="brand-seal">${ICON_BRAND}</div>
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
            <button class="btn btn-red" id="btn-delete-session" title="彻底删除本次记录及本地长图和文件夹">删除本次记录</button>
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

  document.getElementById("btn-delete-session")!.onclick = async () => {
    const ok = await confirm(
      `确定彻底删除本次截取的所有图片和本地文件夹吗？\n\n目录：${payload.sessionDir}\n\n此操作将同时删除历史记录与磁盘文件，且无法恢复！`,
      { title: "确认彻底删除本次截取", kind: "warning" },
    );
    if (!ok) return;
    try {
      await invoke("delete_session_and_files", { sessionDir: payload.sessionDir });
      await win.close();
    } catch (err) {
      alert(`删除失败：${String(err)}`);
    }
  };
  document.getElementById("btn-confirm")!.onclick = () => void win.close();

  const ratioSelect = document.getElementById("pdf-ratio-select") as HTMLSelectElement;
  document.getElementById("btn-smart-pdf")!.onclick = async () => {
    const baseName = payload.sessionDir.split(/[\\/]/).pop() || "scroll_smart";
    const out = await save({
      defaultPath: `${payload.sessionDir}/${baseName}.pdf`,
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
