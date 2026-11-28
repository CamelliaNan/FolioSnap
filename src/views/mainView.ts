import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { LogicalSize, getCurrentWindow } from "@tauri-apps/api/window";
import { confirm, open } from "@tauri-apps/plugin-dialog";
import type { CaptureConfig, HistoryBuckets, HistoryRecord, PermissionStatus } from "../types";

const ICON_BRAND = `<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><defs><filter id="fs-brand-shadow" x="-25%" y="-25%" width="150%" height="165%"><feDropShadow dx="0" dy="1.4" stdDeviation="1.1" flood-color="#3F3A32" flood-opacity="0.22"/></filter></defs><rect x="2.5" y="4.5" width="19" height="15" rx="1.8" fill="#FFFFFF" stroke="#CFC9BD" stroke-width="1.1" filter="url(#fs-brand-shadow)"/></svg>`;
const ICON_SETTINGS = `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="2.5"/><path d="M8 1.8v1.6M8 12.6v1.6M1.8 8h1.6M12.6 8h1.6M3.6 3.6l1.1 1.1M11.3 11.3l1.1 1.1M12.4 3.6l-1.1 1.1M4.7 11.3l-1.1 1.1"/></svg>`;
const ICON_MINIMIZE = `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><line x1="3" y1="8" x2="13" y2="8"/></svg>`;
const ICON_CLOSE = `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><line x1="3.5" y1="3.5" x2="12.5" y2="12.5"/><line x1="12.5" y1="3.5" x2="3.5" y2="12.5"/></svg>`;
const ICON_FOLDER = `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M1.8 4.2a1 1 0 0 1 1-1h3.4l1.3 1.5h5.7a1 1 0 0 1 1 1v6.1a1 1 0 0 1-1 1H2.8a1 1 0 0 1-1-1V4.2z"/></svg>`;

function formatKeyEventToShortcut(e: KeyboardEvent): string | null {
  const ignored = new Set(["Control", "Shift", "Alt", "Meta"]);
  if (ignored.has(e.key)) return null;

  const mods: string[] = [];
  if (e.ctrlKey) mods.push("Ctrl");
  if (e.altKey) mods.push("Alt");
  if (e.shiftKey) mods.push("Shift");
  if (e.metaKey) mods.push("Super");

  let keyPart = "";
  if (/^Key[A-Z]$/.test(e.code)) {
    keyPart = e.code.slice(3);
  } else if (/^Digit[0-9]$/.test(e.code)) {
    keyPart = e.code.slice(5);
  } else if (/^F([1-9]|1[0-2])$/.test(e.code)) {
    keyPart = e.code;
  } else {
    return null;
  }

  // Require at least one modifier unless it's a function key (F1-F12)
  if (mods.length === 0 && !keyPart.startsWith("F")) return null;
  return [...mods, keyPart].join("+");
}

export async function renderMainView(root: HTMLElement): Promise<void> {
  let cfg = await invoke<CaptureConfig>("get_default_config");

  root.innerHTML = `
    <div class="window-frame">
      <div class="paper-shell">
        <div class="title-bar" data-tauri-drag-region>
          <div class="title-left" data-tauri-drag-region>
            <div class="brand-seal">${ICON_BRAND}</div>
            <span class="win-title">素拓</span>
            <span class="win-subtitle">FolioSnap · 注视截取与长卷拼接</span>
          </div>
          <div class="win-controls">
            <button class="win-btn" id="btn-settings" title="设置">${ICON_SETTINGS}</button>
            <button class="win-btn" id="btn-min" title="最小化">${ICON_MINIMIZE}</button>
            <button class="win-btn close" id="btn-close" title="关闭">${ICON_CLOSE}</button>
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
              <span class="form-label">文档名称</span>
              <input type="text" id="input-doc-name" />
            </div>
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
              <label class="check-item"><input type="checkbox" id="cb-assist-turn" />开启辅助翻页（学习首次切页键鼠动作，自动续翻至尾页/重复）</label>
            </div>
            <div id="assist-turn-params" class="disabled-block" style="margin-top:6px;">
              <div class="form-row">
                <span class="form-label">辅助翻页间隔</span>
                <input type="number" id="input-assist-interval" min="350" max="10000" step="100" />
                <span class="unit-tag">ms</span>
                <span class="form-label" style="width:62px;">尾页判定</span>
                <input type="number" id="input-assist-retries" min="2" max="10" step="1" style="max-width:68px;" />
                <span class="unit-tag">次无变</span>
              </div>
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

          <div class="perm-banner" id="perm-banner">
            <span id="perm-banner-text">macOS 需要先授权「屏幕录制」权限才可框选截取</span>
            <div style="display:flex;gap:6px;flex-shrink:0;">
              <button class="btn btn-xs btn-ink" id="btn-open-perm-modal">前往授权</button>
              <button class="btn btn-xs" id="btn-recheck-perm">重新检测</button>
            </div>
          </div>

          <button class="btn-primary-cta" id="btn-start">框选监视区域</button>

          <div class="footer-row">
            <span id="hint-text">快捷键：F7 补截 · F8 暂停/继续 · F9 完成截取</span>
            <button class="btn" id="btn-history" style="display:none;padding:4px 10px;font-size:11.5px;">历史记录</button>
          </div>
        </div>

        <!-- Settings Modal -->
        <div class="modal-backdrop" id="modal-settings">
          <div class="modal-card">
            <div class="modal-head">
              <span class="modal-title">偏好设置与缓存管理</span>
              <button class="win-btn close" id="btn-close-settings" title="关闭">${ICON_CLOSE}</button>
            </div>
            <div class="modal-body">
              <div class="section-title" style="margin-bottom:4px;">全局框选快捷键（默认关闭，防冲突）</div>
              <label class="check-item">
                <input type="checkbox" id="cb-shortcut-en" />
                启用自定义全局快捷键触发「框选监视区域」
              </label>
              <div class="form-row" id="row-shortcut">
                <span class="form-label">快捷键组合</span>
                <input type="text" id="input-shortcut" class="shortcut-recorder" readonly title="点击后直接按下快捷键组合" />
                <button class="btn btn-ink" id="btn-save-shortcut">应用</button>
              </div>
              <div class="status-msg" id="shortcut-status"></div>

              <div class="section-title" style="margin-top:4px;margin-bottom:4px;">本地缓存管理</div>
              <div class="desc-note" style="margin:0;">
                主菜单自定义参数会自动保存在本地，下次启动沿用。清理操作仅清除记录与配置缓存，不会删除磁盘上的截图文件。
              </div>
              <div class="form-row" style="justify-content:flex-end;margin-top:4px;">
                <button class="btn" id="btn-reset-cache">重置参数缓存</button>
                <button class="btn btn-red" id="btn-clear-history">清空历史记录</button>
              </div>
            </div>
          </div>
        </div>

        <!-- History & Hidden Vault Modal -->
        <div class="modal-backdrop" id="modal-history">
          <div class="modal-card">
            <div class="modal-head">
              <span class="modal-title" id="history-modal-title">历史截取记录</span>
              <div style="display:flex;align-items:center;gap:6px;">
                <button class="btn btn-xs" id="btn-toggle-vault">隐藏库 (0)</button>
                <button class="win-btn close" id="btn-close-history" title="关闭">${ICON_CLOSE}</button>
              </div>
            </div>
            <div class="modal-body">
              <div class="history-list" id="history-list"></div>
              <div class="desc-note" id="history-modal-note" style="margin:0;">
                仅显示本地仍可访问的记录；「隐藏」仅移入隐藏库不删文件，「删除」会同时移除本地图片和文件夹。
              </div>
            </div>
          </div>
        </div>

        <!-- macOS Permission Pre-Flight Modal -->
        <div class="modal-backdrop" id="modal-perm">
          <div class="modal-card">
            <div class="modal-head">
              <span class="modal-title">macOS 截取权限前置校验</span>
              <button class="win-btn close" id="btn-close-perm" title="关闭">${ICON_CLOSE}</button>
            </div>
            <div class="modal-body">
              <div class="desc-note" style="margin:0;">
                在 macOS 上必须先获得「屏幕录制」授权才能开始框选截取（勾选后若系统提示重启应用，重新打开一次即可生效）。
              </div>
              <div class="perm-row">
                <div>
                  <div style="font-weight:700;font-size:12.5px;">屏幕录制（必需）</div>
                  <div style="font-size:11px;color:var(--ink-muted);">用于截取选区画面与实时放大镜</div>
                </div>
                <div style="display:flex;align-items:center;gap:8px;">
                  <span class="perm-badge missing" id="badge-screen">未授权</span>
                  <button class="btn btn-xs btn-ink" id="btn-grant-screen">前往授权</button>
                </div>
              </div>
              <div class="perm-row">
                <div>
                  <div style="font-weight:700;font-size:12.5px;">辅助功能（自动代滚 / 全局快捷键）</div>
                  <div style="font-size:11px;color:var(--ink-muted);">翻页与手动滚动可不开启，自动代滚需开启</div>
                </div>
                <div style="display:flex;align-items:center;gap:8px;">
                  <span class="perm-badge missing" id="badge-acc">未授权</span>
                  <button class="btn btn-xs" id="btn-grant-acc">打开设置</button>
                </div>
              </div>
              <div class="form-row" style="justify-content:flex-end;margin-top:4px;">
                <button class="btn btn-green" id="btn-perm-verify">我已授权，重新检测</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;

  const win = getCurrentWindow();
  const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

  const inputDocName = $<HTMLInputElement>("input-doc-name");
  const inputDir = $<HTMLInputElement>("input-dir");
  const selectFmt = $<HTMLSelectElement>("select-fmt");
  const inputPrefix = $<HTMLInputElement>("input-prefix");
  const inputStability = $<HTMLInputElement>("input-stability");
  const inputChange = $<HTMLInputElement>("input-change");
  const inputWhite = $<HTMLInputElement>("input-white");
  const cbFirst = $<HTMLInputElement>("cb-first");
  const cbDedup = $<HTMLInputElement>("cb-dedup");
  const cbAssistTurn = $<HTMLInputElement>("cb-assist-turn");
  const assistParams = $("assist-turn-params");
  const inputAssistInterval = $<HTMLInputElement>("input-assist-interval");
  const inputAssistRetries = $<HTMLInputElement>("input-assist-retries");
  const inputStep = $<HTMLInputElement>("input-step");
  const inputDelay = $<HTMLInputElement>("input-delay");
  const cbSticky = $<HTMLInputElement>("cb-sticky");

  const cbShortcutEn = $<HTMLInputElement>("cb-shortcut-en");
  const inputShortcut = $<HTMLInputElement>("input-shortcut");
  const rowShortcut = $("row-shortcut");
  const shortcutStatus = $("shortcut-status");

  let currentMode: "page" | "scroll" = cfg.captureMode;
  let currentSubmode: "manual" | "auto" = cfg.scrollSubmode;
  let saveTimer: number | null = null;

  const fitWindowHeight = async () => {
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
    const titleBar = document.querySelector(".title-bar") as HTMLElement | null;
    const bodyStack = document.querySelector(".body-stack") as HTMLElement | null;
    if (!titleBar || !bodyStack) return;
    const exactH = Math.ceil(titleBar.offsetHeight + bodyStack.scrollHeight + 32);
    await win.setSize(new LogicalSize(560, exactH));
  };

  const formatDefaultDocPlaceholder = (mode: "page" | "scroll") => {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}`;
    return `${mode === "scroll" ? "滚动" : "翻页"}_${stamp}`;
  };

  const applyModeUI = (mode: "page" | "scroll") => {
    currentMode = mode;
    inputDocName.placeholder = formatDefaultDocPlaceholder(mode);
    if (mode === "page") {
      $("mode-page").classList.add("active");
      $("mode-scroll").classList.remove("active");
      $("card-page-settings").style.display = "block";
      $("card-scroll-settings").style.display = "none";
      $("hint-text").textContent = "快捷键：F7 补截 · F8 暂停/继续 · F9 完成截取";
    } else {
      $("mode-scroll").classList.add("active");
      $("mode-page").classList.remove("active");
      $("card-page-settings").style.display = "none";
      $("card-scroll-settings").style.display = "block";
      $("hint-text").textContent = "快捷键：F8 暂停/继续滚动 · F9 完成拼接并复核";
    }
    void fitWindowHeight();
  };

  const applySubmodeUI = (sub: "manual" | "auto") => {
    currentSubmode = sub;
    if (sub === "manual") {
      $("sub-manual").classList.add("active");
      $("sub-auto").classList.remove("active");
      $("auto-params").classList.add("disabled-block");
      $("scroll-desc").textContent =
        "你正常向下滚动浏览，后台实时匹配位移并无缝拼接增量画面，滚太快会自动提醒回滚。";
    } else {
      $("sub-auto").classList.add("active");
      $("sub-manual").classList.remove("active");
      $("auto-params").classList.remove("disabled-block");
      $("scroll-desc").textContent =
        "框选确认后将自动向选区发送滚轮事件并逐段拼接，滚动到底部后自动停止。";
    }
    void fitWindowHeight();
  };

  const hydrateFromConfig = (c: CaptureConfig) => {
    cfg = c;
    inputDocName.value = c.sessionName || "";
    inputDir.value = c.outputDir;
    selectFmt.value = c.imageFormat;
    inputPrefix.value = c.filenamePrefix;
    inputStability.value = String(c.stabilityMs);
    inputChange.value = (c.changeRatioThreshold * 100).toFixed(1);
    inputWhite.value = (c.whiteRatioThreshold * 100).toFixed(1);
    cbFirst.checked = c.captureFirstFrame;
    cbDedup.checked = c.enableDedup;
    cbAssistTurn.checked = !!c.enableAssistTurn;
    inputAssistInterval.value = String(c.assistTurnIntervalMs || 1000);
    inputAssistRetries.value = String(c.assistTurnStopRetries || 3);
    assistParams.classList.toggle("disabled-block", !cbAssistTurn.checked);
    inputStep.value = String(c.scrollAutoStepNotches);
    inputDelay.value = String(c.scrollAutoDelayMs);
    cbSticky.checked = c.scrollAutoStickyDetect;
    cbShortcutEn.checked = c.selectShortcutEnabled;
    inputShortcut.value = c.selectShortcut || "Ctrl+Alt+A";
    rowShortcut.classList.toggle("disabled-block", !c.selectShortcutEnabled);
    applyModeUI(c.captureMode);
    applySubmodeUI(c.scrollSubmode);
  };

  const collectConfig = (): CaptureConfig => ({
    ...cfg,
    captureMode: currentMode,
    scrollSubmode: currentSubmode,
    outputDir: inputDir.value.trim() || cfg.outputDir,
    sessionName: inputDocName.value.trim(),
    imageFormat: selectFmt.value === "JPEG" ? "JPEG" : "PNG",
    filenamePrefix: inputPrefix.value.trim() || "slide_",
    stabilityMs: Math.max(0, Number(inputStability.value) || 220),
    changeRatioThreshold: Math.max(0.001, (Number(inputChange.value) || 0.4) / 100),
    whiteRatioThreshold: Math.min(0.999, Math.max(0.8, (Number(inputWhite.value) || 97.5) / 100)),
    captureFirstFrame: cbFirst.checked,
    enableDedup: cbDedup.checked,
    enableAssistTurn: cbAssistTurn.checked,
    assistTurnIntervalMs: Math.max(350, Number(inputAssistInterval.value) || 1000),
    assistTurnStopRetries: Math.max(2, Number(inputAssistRetries.value) || 3),
    scrollAutoStepNotches: Math.max(1, Number(inputStep.value) || 2),
    scrollAutoDelayMs: Math.max(150, Number(inputDelay.value) || 800),
    scrollAutoStickyDetect: cbSticky.checked,
  });

  const schedulePersistConfig = () => {
    if (saveTimer !== null) window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(() => {
      void invoke("save_user_config", { config: collectConfig() });
    }, 250);
  };

  // Auto-save whenever any form parameter changes
  for (const el of [
    inputDocName,
    inputDir,
    selectFmt,
    inputPrefix,
    inputStability,
    inputChange,
    inputWhite,
    cbFirst,
    cbDedup,
    cbAssistTurn,
    inputAssistInterval,
    inputAssistRetries,
    inputStep,
    inputDelay,
    cbSticky,
  ]) {
    el.addEventListener("change", schedulePersistConfig);
  }

  $("btn-min").onclick = () => void win.minimize();
  $("btn-close").onclick = () => void win.close();

  $("btn-browse").onclick = async () => {
    const selected = await open({ directory: true, defaultPath: inputDir.value });
    if (typeof selected === "string" && selected) {
      inputDir.value = selected;
      schedulePersistConfig();
    }
  };

  $("mode-page").onclick = () => {
    applyModeUI("page");
    syncPermUI(permState);
    schedulePersistConfig();
  };
  $("mode-scroll").onclick = () => {
    applyModeUI("scroll");
    syncPermUI(permState);
    schedulePersistConfig();
  };
  $("sub-manual").onclick = () => {
    applySubmodeUI("manual");
    syncPermUI(permState);
    schedulePersistConfig();
  };
  $("sub-auto").onclick = () => {
    applySubmodeUI("auto");
    syncPermUI(permState);
    schedulePersistConfig();
  };

  // --- macOS Pre-Flight Permission Gate ---
  const permBanner = $("perm-banner");
  const permBannerText = $("perm-banner-text");
  const modalPerm = $("modal-perm");
  const badgeScreen = $("badge-screen");
  const badgeAcc = $("badge-acc");
  let permState: PermissionStatus = { isMacos: false, screenRecording: true, accessibility: true };

  const needsAccessibilityPerm = () =>
    (currentMode === "scroll" && currentSubmode === "auto") ||
    (currentMode === "page" && cbAssistTurn.checked);

  const syncPermUI = (p: PermissionStatus) => {
    permState = p;
    const needScreen = p.isMacos && !p.screenRecording;
    const needAcc = p.isMacos && needsAccessibilityPerm() && !p.accessibility;
    permBanner.classList.toggle("show", needScreen || needAcc);
    if (needScreen) {
      permBannerText.textContent = "macOS 需要先授权「屏幕录制」权限才可框选截取";
    } else if (needAcc) {
      permBannerText.textContent =
        currentMode === "page"
          ? "辅助翻页需要先授权 macOS「辅助功能」权限才可学习与自动翻页"
          : "自动代滚需要先授权 macOS「辅助功能」权限才可开始";
    }
    badgeScreen.textContent = p.screenRecording ? "已授权" : "未授权";
    badgeScreen.className = `perm-badge ${p.screenRecording ? "ok" : "missing"}`;
    badgeAcc.textContent = p.accessibility ? "已授权" : "未授权";
    badgeAcc.className = `perm-badge ${p.accessibility ? "ok" : "missing"}`;
    void fitWindowHeight();
  };

  cbAssistTurn.addEventListener("change", () => {
    assistParams.classList.toggle("disabled-block", !cbAssistTurn.checked);
    syncPermUI(permState);
  });

  const refreshPermissions = async (): Promise<PermissionStatus> => {
    const p = await invoke<PermissionStatus>("check_macos_permissions");
    syncPermUI(p);
    return p;
  };

  $("btn-open-perm-modal").onclick = () => {
    void refreshPermissions();
    modalPerm.classList.add("open");
  };
  $("btn-recheck-perm").onclick = () => void refreshPermissions();
  $("btn-close-perm").onclick = () => modalPerm.classList.remove("open");
  $("btn-grant-screen").onclick = async () => {
    const p = await invoke<PermissionStatus>("request_screen_recording_permission");
    syncPermUI(p);
  };
  $("btn-grant-acc").onclick = () => void invoke("open_macos_accessibility_settings");
  $("btn-perm-verify").onclick = async () => {
    const p = await refreshPermissions();
    const needAcc = needsAccessibilityPerm();
    if (p.screenRecording && (!needAcc || p.accessibility)) {
      modalPerm.classList.remove("open");
    } else if (!p.screenRecording) {
      alert("尚未检测到「屏幕录制」授权。勾选后如果 macOS 提示“退出并重新打开”，请重启素拓一次即可生效。");
    } else {
      alert("尚未检测到「辅助功能」授权。请在系统设置 → 隐私与安全性 → 辅助功能中勾选 FolioSnap。");
    }
  };

  const triggerSelect = async () => {
    const p = await refreshPermissions();
    const needAcc = needsAccessibilityPerm();
    if (p.isMacos && (!p.screenRecording || (needAcc && !p.accessibility))) {
      modalPerm.classList.add("open");
      return;
    }
    try {
      await invoke("start_region_selection", { config: collectConfig() });
    } catch (err) {
      const msg = String(err);
      if (
        msg.includes("MACOS_SCREEN_PERMISSION_REQUIRED") ||
        msg.includes("MACOS_ACCESSIBILITY_PERMISSION_REQUIRED")
      ) {
        modalPerm.classList.add("open");
      } else {
        alert(`启动框选失败：${msg}`);
      }
    }
  };
  $("btn-start").onclick = triggerSelect;

  // --- Settings Modal ---
  const modalSettings = $("modal-settings");
  let isRecordingShortcut = false;

  const setShortcutFeedback = (msg: string, isErr = false) => {
    shortcutStatus.textContent = msg;
    shortcutStatus.classList.toggle("err", isErr);
  };

  $("btn-settings").onclick = () => {
    setShortcutFeedback("");
    modalSettings.classList.add("open");
  };
  $("btn-close-settings").onclick = () => {
    isRecordingShortcut = false;
    inputShortcut.classList.remove("recording");
    modalSettings.classList.remove("open");
  };

  cbShortcutEn.onchange = async () => {
    const enabled = cbShortcutEn.checked;
    rowShortcut.classList.toggle("disabled-block", !enabled);
    if (!enabled) {
      try {
        cfg = await invoke<CaptureConfig>("update_select_shortcut", {
          enabled: false,
          shortcut: inputShortcut.value,
        });
        setShortcutFeedback("已关闭全局框选快捷键");
      } catch (err) {
        setShortcutFeedback(String(err), true);
      }
    } else {
      setShortcutFeedback("请确认或录入快捷键后点击「应用」");
    }
  };

  inputShortcut.onclick = () => {
    isRecordingShortcut = true;
    inputShortcut.classList.add("recording");
    inputShortcut.value = "请按下组合键...";
    setShortcutFeedback("例如 Ctrl+Alt+S / Alt+Q / F6");
  };

  window.addEventListener("keydown", (e) => {
    if (!isRecordingShortcut) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") {
      isRecordingShortcut = false;
      inputShortcut.classList.remove("recording");
      inputShortcut.value = cfg.selectShortcut || "Ctrl+Alt+A";
      setShortcutFeedback("");
      return;
    }
    const combo = formatKeyEventToShortcut(e);
    if (combo) {
      inputShortcut.value = combo;
      isRecordingShortcut = false;
      inputShortcut.classList.remove("recording");
      setShortcutFeedback(`已录入 ${combo}，点击「应用」生效`);
    }
  });

  $("btn-save-shortcut").onclick = async () => {
    const sc = inputShortcut.value.trim();
    if (!sc || sc.includes("请按下")) {
      setShortcutFeedback("请先点击输入框录入有效快捷键", true);
      return;
    }
    try {
      cfg = await invoke<CaptureConfig>("update_select_shortcut", {
        enabled: cbShortcutEn.checked,
        shortcut: sc,
      });
      setShortcutFeedback(`已生效：全局按 ${sc} 即可框选监视区域`);
    } catch (err) {
      setShortcutFeedback(String(err), true);
    }
  };

  $("btn-reset-cache").onclick = async () => {
    const fresh = await invoke<CaptureConfig>("reset_config_cache");
    hydrateFromConfig(fresh);
    setShortcutFeedback("已重置所有参数为默认值");
  };

  $("btn-clear-history").onclick = async () => {
    await invoke("clear_history_records");
    await refreshHistoryButton();
    setShortcutFeedback("已清空历史记录列表（本地截图文件未受影响）");
  };

  // --- History & Hidden Vault Modal ---
  const modalHistory = $("modal-history");
  const historyListEl = $("history-list");
  const historyTitleEl = $("history-modal-title");
  const historyNoteEl = $("history-modal-note");
  const btnToggleVault = $("btn-toggle-vault") as HTMLButtonElement;
  const btnHistory = $("btn-history");
  let buckets: HistoryBuckets = { visible: [], hidden: [] };
  let viewingVault = false;

  const renderHistoryItems = (next: HistoryBuckets) => {
    buckets = next;
    const totalCount = buckets.visible.length + buckets.hidden.length;
    if (totalCount === 0) {
      btnHistory.style.display = "none";
      modalHistory.classList.remove("open");
      return;
    }

    btnHistory.style.display = "inline-block";
    btnHistory.textContent =
      buckets.visible.length > 0 ? `历史记录 (${buckets.visible.length})` : "历史记录";

    if (viewingVault) {
      historyTitleEl.textContent = `隐藏库（已隐藏 ${buckets.hidden.length} 条）`;
      btnToggleVault.textContent = `返回列表 (${buckets.visible.length})`;
      historyNoteEl.textContent =
        "隐藏库中的记录可随时恢复、编辑或改名；点击红色「删除」将同时删除本地照片与文件夹。";
    } else {
      historyTitleEl.textContent = "历史截取记录";
      btnToggleVault.textContent = `隐藏库 (${buckets.hidden.length})`;
      historyNoteEl.textContent =
        "仅显示本地仍可访问的记录；「隐藏」仅移入隐藏库不删文件，「删除」会同时移除本地图片和文件夹。";
    }

    const list: HistoryRecord[] = viewingVault ? buckets.hidden : buckets.visible;
    historyListEl.innerHTML = "";

    if (list.length === 0) {
      const empty = document.createElement("div");
      empty.className = "desc-note";
      empty.style.textAlign = "center";
      empty.style.padding = "20px 0";
      empty.textContent = viewingVault ? "隐藏库中暂无记录" : "暂无显示中的记录（可点击右上角查看隐藏库）";
      historyListEl.appendChild(empty);
      return;
    }

    for (const rec of list) {
      const row = document.createElement("div");
      row.className = "history-item";
      const unit = rec.isScroll ? `${rec.itemCount} 段长图` : `${rec.itemCount} 张截图`;
      const hideOrRestoreBtn = viewingVault
        ? `<button class="btn btn-xs btn-green act-toggle-hide">恢复</button>`
        : `<button class="btn btn-xs act-toggle-hide">隐藏</button>`;

      row.innerHTML = `
        <div class="history-main">
          <div class="history-top">
            <span class="mode-tag ${rec.isScroll ? "scroll" : ""}">${rec.isScroll ? "滚动" : "翻页"}</span>
            <span class="history-name"></span>
          </div>
          <div class="history-meta">${rec.createdAt} · ${unit}</div>
        </div>
        <div class="history-actions">
          <button class="btn btn-icon-xs act-folder" title="在资源管理器 / 访达中打开文件夹">${ICON_FOLDER}</button>
          <button class="btn btn-xs btn-ink act-open">编辑</button>
          <button class="btn btn-xs act-rename">改名</button>
          ${hideOrRestoreBtn}
          <button class="btn btn-xs btn-red act-delete">删除</button>
        </div>
      `;
      (row.querySelector(".history-name") as HTMLElement).textContent = rec.title;

      const openRec = async () => {
        try {
          modalHistory.classList.remove("open");
          await invoke("open_history_review", { id: rec.id });
        } catch (err) {
          alert(`无法打开记录：${String(err)}`);
          await refreshHistoryButton();
        }
      };

      (row.querySelector(".history-main") as HTMLElement).onclick = () => void openRec();
      (row.querySelector(".act-open") as HTMLButtonElement).onclick = () => void openRec();
      (row.querySelector(".act-folder") as HTMLButtonElement).onclick = async () => {
        try {
          await invoke("open_folder", { path: rec.sessionDir });
        } catch (err) {
          alert(`打开文件夹失败：${String(err)}`);
        }
      };
      (row.querySelector(".act-rename") as HTMLButtonElement).onclick = () => {
        const nameSpan = row.querySelector(".history-name") as HTMLElement;
        if (!nameSpan || row.querySelector(".inline-rename-input")) return;

        const input = document.createElement("input");
        input.type = "text";
        input.className = "inline-rename-input";
        input.value = rec.title;
        input.style.cssText =
          "flex:1;min-width:0;padding:2px 6px;font-size:12px;height:24px;";

        const mainArea = row.querySelector(".history-main") as HTMLElement;
        const origClick = mainArea.onclick;
        mainArea.onclick = null;
        nameSpan.replaceWith(input);
        input.focus();
        input.select();

        let done = false;
        const commit = async (saveChange: boolean) => {
          if (done) return;
          done = true;
          const nextTitle = input.value.trim();
          if (saveChange && nextTitle && nextTitle !== rec.title) {
            try {
              const updated = await invoke<HistoryBuckets>("rename_history_record", {
                id: rec.id,
                title: nextTitle,
              });
              renderHistoryItems(updated);
              return;
            } catch (err) {
              alert(`改名失败：${String(err)}`);
            }
          }
          input.replaceWith(nameSpan);
          mainArea.onclick = origClick;
        };

        input.addEventListener("keydown", (ev) => {
          ev.stopPropagation();
          if (ev.key === "Enter") {
            ev.preventDefault();
            void commit(true);
          } else if (ev.key === "Escape") {
            ev.preventDefault();
            void commit(false);
          }
        });
        input.addEventListener("blur", () => void commit(true));
      };
      (row.querySelector(".act-toggle-hide") as HTMLButtonElement).onclick = async () => {
        const updated = await invoke<HistoryBuckets>("set_history_hidden", {
          id: rec.id,
          hidden: !viewingVault,
        });
        renderHistoryItems(updated);
      };
      (row.querySelector(".act-delete") as HTMLButtonElement).onclick = async () => {
        const ok = await confirm(
          `确定彻底删除“${rec.title}”吗？\n\n此操作将同时删除该历史记录以及本地磁盘中的所有截图和文件夹，且无法恢复！`,
          { title: "确认彻底删除", kind: "warning" },
        );
        if (!ok) return;
        try {
          const updated = await invoke<HistoryBuckets>("delete_history_and_files", { id: rec.id });
          renderHistoryItems(updated);
        } catch (err) {
          alert(`删除失败：${String(err)}`);
        }
      };

      historyListEl.appendChild(row);
    }
  };

  const refreshHistoryButton = async () => {
    const next = await invoke<HistoryBuckets>("list_history_buckets");
    renderHistoryItems(next);
  };

  btnToggleVault.onclick = () => {
    viewingVault = !viewingVault;
    renderHistoryItems(buckets);
  };

  btnHistory.onclick = async () => {
    viewingVault = false;
    await refreshHistoryButton();
    if (buckets.visible.length + buckets.hidden.length > 0) {
      modalHistory.classList.add("open");
    }
  };
  $("btn-close-history").onclick = () => modalHistory.classList.remove("open");

  await listen("hotkey-select", () => void triggerSelect());
  await listen("session-finished", () => void refreshHistoryButton());
  await listen("history-updated", () => void refreshHistoryButton());

  hydrateFromConfig(cfg);
  await refreshPermissions();
  await refreshHistoryButton();
  await fitWindowHeight();
}
