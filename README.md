<p align="center">
  <img src="./src-tauri/icons/icon.png" width="88" height="88" alt="FolioSnap Logo" />
</p>

<h1 align="center">素拓 · FolioSnap</h1>

<p align="center">
  <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.0.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Tech-Rust%20%2B%20Tauri%20v2-2D6A4F?style=flat-square" alt="Tech">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

<p align="center">
  一款基于 <strong>Rust + Tauri v2</strong> 打造的超轻量跨平台桌面工具（macOS 仅 <strong>2.3 MB</strong> / Windows 单文件仅 <strong>3.9 MB</strong>），<br/>
  专注 <strong>PPT 课件静默注视自动截取</strong> 与 <strong>长网页 / 长表格无缝滚动拼接导出 PDF</strong>，纯本地离线运行。
</p>

---

## 界面预览

<table>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/main-page-mode.png" alt="翻页模式主界面" width="100%" /><br/>
      <sub><b>主界面 · 翻页模式（PPT 课件自动捕捉）</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/main-scroll-mode.png" alt="滚动模式主界面" width="100%" /><br/>
      <sub><b>主界面 · 滚动模式（手动边滚边拼 / 自动代滚）</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/history-modal.png" alt="历史记录与隐藏库" width="100%" /><br/>
      <sub><b>历史记录与隐藏库（行内改名 / 打开目录 / 永久删除）</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/review-gallery.png" alt="复核编辑画廊" width="100%" /><br/>
      <sub><b>可视化复核画廊（多选批量删片 / 撤销 / 一键导出 PDF）</b></sub>
    </td>
  </tr>
</table>

---

## 核心功能详解

### 1. 精准框选与跨屏高分屏支持
* **独立原生多屏遮罩**：每块显示器独立创建 1:1 原生全屏选区层，完整支持 Retina / HiDPI 高分屏清晰渲染以及双屏异构混合缩放（如 150% 竖屏 + 100% 2K 横屏）。
* **macOS 全屏窗口 & 多桌面（Spaces）支持**：无需切回主桌面，直接在全屏浏览器、PPT 演示或任意桌面空间发起框选与监控，顶部提示栏自动避让 MacBook 刘海区域。
* **像素级校准工具**：光标旁实时跟随放大镜（滚轮自由缩放 `2x ~ 10x`，实时显示十字准星、坐标、选区宽高与 HEX 色值，靠边自动避让）+ 8 控点拖拽微调 + 方向键 `1px` 像素级平移与缩放。

### 2. 翻页模式（PPT 课件 / 在线课堂 / 电子书）
* **静默注视自动捕捉**：选区外侧仅绘制鼠标穿透虚线监控框，完全不入画、不抢焦点、不干扰翻页操作。
* **智能帧过滤状态机**：
  * **白屏过滤**：自动跳过空白加载页或纯色切换帧。
  * **稳定防抖**：等待画面彻底静止后再留存，杜绝翻页动画残影与半渲染画面。
  * **回翻去重**：基于 16×16 感知哈希（dHash）自动识别回看过的旧页并跳过，避免重复截图。
* **随时可控**：顶部/底部悬浮精简监控条实时展示当前张数与状态，支持 `F7` 手动补截、`F8` 暂停/继续、`F9` 或 `Esc` 随时完成截取并进入复核。

### 3. 滚动模式（手动边滚边拼 & 自动代滚拼接）
* **全重叠区高精度对齐（长表格优化）**：采用全重叠区域逐像素（`1px` 步长）粗扫描 + 高密度全重叠精校，即使面对行高和表框线高度重复的**长数据表格、财务报表与代码页**，也能精准对齐位移、不串行不错位。
* **双滚动工作流**：
  * **手动边滚边拼**：按自己的节奏正常向下浏览，后台实时增量拼接；滚太快时状态条亮琥珀色提醒微调回滚。
  * **自动代滚拼接**：自动向选区中心发送平滑滚轮事件并逐段拼接，触底连续无变化后自动停止。
* **自动剥离悬浮栏（Sticky Bar）**：自动检测并剔除网页顶部固定导航栏与底部悬浮栏，避免长图中出现重复导航条。
* **统一尺寸智能留白分页 PDF**：导出 PDF 时自动在页界上方寻找最小墨量空白行切分（绝不把文字从中间腰斩），并保持所有页面尺寸严格统一；默认按框选比例分页，同时内置 A4 纵/横向、Letter、B5、16:9 宽屏预设。

### 4. 可视化复核编辑与一键导出 PDF
* **高效批量删废片**：复核画廊为每张缩略图提供右上角独立勾选框，支持 `Ctrl` / `Cmd + 点击` 多选、`Shift + 点击` 区间连选、`Ctrl / Cmd + A` 全选、`Delete` 批量删除及多步撤销。
* **零依赖纯 Rust 高清 PDF 导出**：确认时自动连续重编号，支持一键导出高清多页 PDF、一键打开本地保存目录，或点击红色「**删除本次记录**」连同本地文件夹一并清理（需二次确认）。

### 5. 文档命名、历史记录、隐藏库与个性化设置
* **自定义文档名称**：主界面「保存设置」内置文档名称输入框，浅灰色默认按 `翻页/滚动_日期时间` 自动命名，也可手动输入自定义名称。
* **历史记录与隐藏库**：
  * 自动记录每次本地可访问的截取结果，支持**重新打开复核/导出 PDF**、**行内直接改名**、**一键打开系统资源管理器/访达定位文件夹**。
  * 支持将记录移入「**隐藏库**」（仅隐藏列表不删文件，随时可恢复、编辑或改名），或点击红色「**删除**」按钮连同本地截图和文件夹彻底移除（需二次确认）。
* **防冲突设置与本地缓存**：全局框选快捷键默认关闭以防与其他软件冲突，可在标题栏「设置」中随时开启并自定义录制组合键；所有常用参数自动本地持久化缓存，并支持一键重置。

---

## 快速体验：内置两个离线测试页

仓库 [`demo/`](./demo/) 目录附带了两份零依赖的独立 HTML 体验页，下载或克隆后**直接用浏览器双击打开**即可完整体验素拓的核心功能：

| 测试页面 | 文件路径 | 适用模式 | 体验亮点 |
| :--- | :--- | :--- | :--- |
| **PPT 课件翻页体验页** | [`demo/ppt-demo.html`](./demo/ppt-demo.html) | 翻页模式 | 内置多页仿真课件、白屏加载过渡帧与翻页动画，支持键盘左右键翻页，适合测试白屏过滤、稳定防抖与回翻去重 |
| **长文档 & 长表格滚动体验页** | [`demo/scroll-demo.html`](./demo/scroll-demo.html) | 滚动模式 | 包含顶部 Sticky 固定导航栏、图文段落与多行重复结构长表格，适合测试手动/自动代滚拼接、悬浮栏剥离与智能留白分页 |

---

## 下载与安装

前往 **[GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases)** 下载 **v2.0.0** 对应平台的安装包：

### Windows（Windows 10 / 11 64 位）
* **安装版**：下载 `FolioSnap_2.0.0_x64-setup.exe`（约 1.4 MB），双击按引导安装。
* **绿色单文件版**：下载 `foliosnap.exe`（约 3.9 MB），免安装直接双击运行。
* *提示*：个人开源项目未购买商业代码签名证书，首次运行若 Windows SmartScreen 弹出提示，点击「**更多信息 → 仍要运行**」放行一次即可。

### macOS（Apple Silicon / macOS 12+）
1. 下载 `FolioSnap_2.0.0_aarch64.dmg`（约 2.3 MB），打开镜像后将 **`FolioSnap.app`** 拖入右侧 **`Applications`** 快捷方式完成安装。
2. 首次打开若系统提示 **“已损坏，无法打开”**（因开源版未购买 \$99/年 Apple Developer 公证），打开「**终端（Terminal）**」执行以下一行命令解除隔离属性即可正常运行：
   ```bash
   xattr -cr /Applications/FolioSnap.app
   ```
3. **前置权限引导**：首次点击框选或启用自动代滚前，软件会自动检测并在主界面提示所需的系统权限；请按引导在「**系统设置 → 隐私与安全性**」中为 `FolioSnap` 开启「**屏幕录制**」（框选与截取必需）及「**辅助功能**」（自动代滚必需）。

---

## 快捷键一览

| 快捷键 | 作用范围 | 说明 |
| :--- | :--- | :--- |
| 自定义组合键（设置中开启） | 全局 | 默认关闭防冲突，可在标题栏「设置」中开启并自由录制 |
| `方向键` / `Shift + 方向键` | 框选微调阶段 | `1px` 像素级平移选区 / 调整宽高 |
| `鼠标滚轮` | 框选阶段 | 调节光标旁放大镜倍率（`2x ~ 10x`） |
| `Enter` / `Esc` | 框选阶段 | 确认开始截取 / 取消框选 |
| `F7` | 翻页监控中 | 手动立即补截当前画面 |
| `F8` | 监控中 | 暂停 / 继续监控（含自动代滚） |
| `F9` / `Esc` | 监控中 | 完成截取 / 拼接并进入复核编辑窗口 |
| `Ctrl/Cmd+A`、`Ctrl/Cmd+点击`、`Shift+点击`、`Delete` | 复核画廊 | 全选 / 增删多选 / 区间连选 / 批量删除选中废片 |

---

## 从源码构建

需要 Node.js `20+` 与 Rust `stable` 工具链：

```bash
npm install
npm run build
npm run tauri build
```

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源 · Copyright (c) 2026 **Camellia Nan**
