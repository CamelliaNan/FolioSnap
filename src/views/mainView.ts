import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { LogicalSize, getCurrentWindow } from "@tauri-apps/api/window";
import { open } from "@tauri-apps/plugin-dialog";
import type { CaptureConfig, ReviewPayload } from "../types";

export async function renderMainView(root: HTMLElement): Promise<void> {
  const cfg = await invoke<CaptureConfig>("get_default_config");
  let lastSessionDir: string | null = null;

  root.innerHTML = `
    <div class="window-frame">
      <div class="paper-shell">
        <div class="title-bar" data-tauri-drag-region>
          <div class="title-left" data-tauri-drag-region>
            <div class="brand-seal">素</div>
            <span class="win-title">素拓</span>
            <span class="win-subtitle">FolioSnap · 注视截取与长卷拼接</span>
          </div>
          <div class="win-controls">
            <button class="win-btn" id="btn-min" title="最小化">—</button>
            <button class="win-btn close" id="btn-close" title="关闭">×</button>
          </div>
        </div>

        <div class="body-stack">
          <div class="paper-card compact">
            <div class="seg-row">
              <button class="seg-btn active" id="mode-page">翻页模式（PPT 课件）</button>
              <button class="seg-btn" id="mode-scroll">滚动模式（长文档 / 网页）</button>
            </div>
          </div>

          <div class="paper-card">
            <div class="section-title">保存设置</div>
            <div class="form-row">
              <span class="form-label">保存路径</span>
              <input type="text" id="input-dir" />
              <button class="btn" id="btn-browse">选择目录</button>
            </div>
            <div class="form-row">
              <span class="form-label">图片格式</span>
              <select id="select-fmt">
                <option value="PNG">PNG（无损推荐）</option>
                <option value="JPEG">JPEG（体积更小）</option>
              </select>
              <span class="form-label" style="width:42px;">前缀</span>
              <input type="text" id="input-prefix" style="max-width:110px;" />
            </div>
          </div>

          <div class="paper-card" id="card-page-settings">
            <div class="section-title">PPT 翻页检测参数</div>
            <div class="form-row">
              <span class="form-label">稳定防抖等待</span>
              <input type="number" id="input-stability" min="0" max="3000" step="50" />
              <span class="unit-tag">ms</span>
            </div>
            <div class="form-row">
              <span class="form-label">变化灵敏度</span>
              <input type="number" id="input-change" min="0.1" max="30" step="0.2" />
              <span class="unit-tag">%</span>
            </div>
            <div class="form-row">
              <span class="form-label">白屏过滤阈值</span>
              <input type="number" id="input-white" min="80" max="99.9" step="0.5" />
              <span class="unit-tag">%</span>
            </div>
            <div class="check-list">
              <label class="check-item"><input type="checkbox" id="cb-first" />开始监控时自动截取当前首帧</label>
              <label class="check-item"><input type="checkbox" id="cb-dedup" />开启回翻去重（跳过本次已截过的重复页）</label>
            </div>
          </div>

          <div class="paper-card" id="card-scroll-settings" style="display:none;">
            <div class="section-title">滚动拼接参数（支持手动与自动代滚）</div>
            <div class="seg-row">
              <button class="subseg-btn active" id="sub-manual">手动边滚边拼</button>
              <button class="subseg-btn" id="sub-auto">自动代滚拼接</button>
            </div>
            <div class="desc-note" id="scroll-desc">
              你正常向下滚动浏览，后台实时匹配位移并无缝拼接增量画面，滚太快会自动提醒回滚。
            </div>
            <div id="auto-params" class="disabled-block">
              <div class="form-row">
                <span class="form-label">单步滚动幅度</span>
                <input type="number" id="input-step" min="1" max="12" step="1" />
                <span class="unit-tag">格</span>
              </div>
              <div class="form-row">
                <span class="form-label">每步等待时间</span>
                <input type="number" id="input-delay" min="150" max="2000" step="50" />
                <span class="unit-tag">ms</span>
              </div>
            </div>
            <div class="check-list">
              <label class="check-item"><input type="checkbox" id="cb-sticky" />自动识别并排除悬浮顶栏 / 底栏（Sticky Bar）</label>
            </div>
          </div>

          <button class="btn-primary-cta" id="btn-start">框选监控区域  (Ctrl+Shift+A)</button>

          <div class="footer-row">
            <span id="hint-text">快捷键：F7 补截 · F8 暂停/继续 · F9 完成截取</span>
            <button class="btn" id="btn-last-dir" style="display:none;padding:4px 9px;font-size:11px;">打开上次目录</button>
          </div>
        </div>
      </div>
    </div>
  `;

  const win = getCurrentWindow();
  const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

  const inputDir = $<HTMLInputElement>("input-dir");
  const selectFmt = $<HTMLSelectElement>("select-fmt");
  const inputPrefix = $<HTMLInputElement>("input-prefix");
  const inputStability = $<HTMLInputElement>("input-stability");
  const inputChange = $<HTMLInputElement>("input-change");
  const inputWhite = $<HTMLInputElement>("input-white");
  const cbFirst = $<HTMLInputElement>("cb-first");
  const cbDedup = $<HTMLInputElement>("cb-dedup");
  const inputStep = $<HTMLInputElement>("input-step");
  const inputDelay = $<HTMLInputElement>("input-delay");
  const cbSticky = $<HTMLInputElement>("cb-sticky");

  // Hydrate defaults
  inputDir.value = cfg.outputDir;
  selectFmt.value = cfg.imageFormat;
  inputPrefix.value = cfg.filenamePrefix;
  inputStability.value = String(cfg.stabilityMs);
  inputChange.value = (cfg.changeRatioThreshold * 100).toFixed(1);
  inputWhite.value = (cfg.whiteRatioThreshold * 100).toFixed(1);
  cbFirst.checked = cfg.captureFirstFrame;
  cbDedup.checked = cfg.enableDedup;
  inputStep.value = String(cfg.scrollAutoStepNotches);
  inputDelay.value = String(cfg.scrollAutoDelayMs);
  cbSticky.checked = cfg.scrollAutoStickyDetect;

  let currentMode: "page" | "scroll" = "page";
  let currentSubmode: "manual" | "auto" = "manual";

  $("btn-min").onclick = () => win.minimize();
  $("btn-close").onclick = () => win.close();

  $("btn-browse").onclick = async () => {
    const selected = await open({ directory: true, defaultPath: inputDir.value });
    if (typeof selected === "string" && selected) {
      inputDir.value = selected;
    }
  };

  const fitWindowHeight = async () => {
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
    const titleBar = document.querySelector(".title-bar") as HTMLElement | null;
    const bodyStack = document.querySelector(".body-stack") as HTMLElement | null;
    if (!titleBar || !bodyStack) return;
    // 32px accounts for .window-frame top/bottom shadow padding (12 + 18) + 2px border
    const exactH = Math.ceil(titleBar.offsetHeight + bodyStack.scrollHeight + 32);
    await win.setSize(new LogicalSize(560, exactH));
  };

  $("mode-page").onclick = () => {
    currentMode = "page";
    $("mode-page").classList.add("active");
    $("mode-scroll").classList.remove("active");
    $("card-page-settings").style.display = "block";
    $("card-scroll-settings").style.display = "none";
    $("hint-text").textContent = "快捷键：F7 补截 · F8 暂停/继续 · F9 完成截取";
    void fitWindowHeight();
  };

  $("mode-scroll").onclick = () => {
    currentMode = "scroll";
    $("mode-scroll").classList.add("active");
    $("mode-page").classList.remove("active");
    $("card-page-settings").style.display = "none";
    $("card-scroll-settings").style.display = "block";
    $("hint-text").textContent = "快捷键：F8 暂停/继续滚动 · F9 完成拼接并复核";
    void fitWindowHeight();
  };

  $("sub-manual").onclick = () => {
    currentSubmode = "manual";
    $("sub-manual").classList.add("active");
    $("sub-auto").classList.remove("active");
    $("auto-params").classList.add("disabled-block");
    $("scroll-desc").textContent =
      "你正常向下滚动浏览，后台实时匹配位移并无缝拼接增量画面，滚太快会自动提醒回滚。";
    void fitWindowHeight();
  };

  $("sub-auto").onclick = () => {
    currentSubmode = "auto";
    $("sub-auto").classList.add("active");
    $("sub-manual").classList.remove("active");
    $("auto-params").classList.remove("disabled-block");
    $("scroll-desc").textContent =
      "框选确认后将自动向选区发送滚轮事件并逐段拼接，滚动到底部后自动停止。";
    void fitWindowHeight();
  };

  const collectConfig = (): CaptureConfig => ({
    ...cfg,
    captureMode: currentMode,
    scrollSubmode: currentSubmode,
    outputDir: inputDir.value.trim() || cfg.outputDir,
    imageFormat: selectFmt.value === "JPEG" ? "JPEG" : "PNG",
    filenamePrefix: inputPrefix.value.trim() || "slide_",
    stabilityMs: Math.max(0, Number(inputStability.value) || 400),
    changeRatioThreshold: Math.max(0.001, (Number(inputChange.value) || 0.8) / 100),
    whiteRatioThreshold: Math.min(0.999, Math.max(0.8, (Number(inputWhite.value) || 97.5) / 100)),
    captureFirstFrame: cbFirst.checked,
    enableDedup: cbDedup.checked,
    scrollAutoStepNotches: Math.max(1, Number(inputStep.value) || 3),
    scrollAutoDelayMs: Math.max(150, Number(inputDelay.value) || 450),
    scrollAutoStickyDetect: cbSticky.checked,
  });

  const triggerSelect = async () => {
    try {
      await invoke("start_region_selection", { config: collectConfig() });
    } catch (err) {
      alert(`启动框选失败：${String(err)}`);
    }
  };

  $("btn-start").onclick = triggerSelect;
  $("btn-last-dir").onclick = async () => {
    if (!lastSessionDir) return;
    try {
      await invoke("open_folder", { path: lastSessionDir });
    } catch (err) {
      alert(`打开目录失败：${String(err)}`);
    }
  };

  // Local keyboard fallback when main window has focus (in case another app owns global Ctrl+Shift+A)
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey && e.shiftKey && e.code === "KeyA") || (e.ctrlKey && e.altKey && e.code === "KeyA")) {
      e.preventDefault();
      void triggerSelect();
    }
  });

  await listen("hotkey-select", () => void triggerSelect());
  await listen<ReviewPayload>("session-finished", (ev) => {
    lastSessionDir = ev.payload.sessionDir;
    $("btn-last-dir").style.display = "inline-block";
    void fitWindowHeight();
  });

  await fitWindowHeight();
}
