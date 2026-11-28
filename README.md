<p align="center">
  <img src="./src-tauri/icons/icon.png" width="88" height="88" alt="FolioSnap Logo" />
</p>

<h1 align="center">素拓 · FolioSnap</h1>

<p align="center">
  <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.1.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Tech-Rust%20%2B%20Tauri%20v2-2D6A4F?style=flat-square" alt="Tech">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

<p align="center">
  看网课、存 PPT 讲义、收长网页和长表格，别再一张张手动截图、拼图、转 PDF 了。<br/>
  <strong>素拓（FolioSnap）</strong> 用 <strong>Rust + Tauri v2</strong> 写就，体积极小（macOS 2.7 MB / Windows 安装版 1.7 MB），纯本地离线，静静守在屏幕一侧帮你把东西都收好。
</p>

---

## 长什么样？

<table>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/main-page-mode.png" alt="翻页模式主界面" width="100%" /><br/>
      <sub><b>翻页模式：看 PPT 课件，自动帮你截，还能学你翻页</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/main-scroll-mode.png" alt="滚动模式主界面" width="100%" /><br/>
      <sub><b>滚动模式：自己慢滚或者让它代滚，长表格也能对得齐</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/history-modal.png" alt="历史记录与隐藏库" width="100%" /><br/>
      <sub><b>历史记录 & 隐藏库：随时回来接着改、改名或一键清理</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/review-gallery.png" alt="复核编辑画廊" width="100%" /><br/>
      <sub><b>复核画廊：多选删废片、撤回、一键打包成高清 PDF</b></sub>
    </td>
  </tr>
</table>

---

## 它能帮你省掉哪些麻烦？

### 1. 翻页模式：看 PPT / 电子书，你只管看（甚至翻页也能交给它）
* **静默注视，毫秒级出图**：框好范围后，选区外侧只留一圈不挡鼠标的虚线框。你照常翻页，画面一稳它就悄悄截下来——白屏加载帧会跳过、翻页动画没播完不会瞎截、不小心往回翻了一页也能自动去重，不留一堆废片。
* **辅助自动翻页（v2.1 新增）**：懒得一直敲键盘？勾上「开启辅助翻页」就行。截完第 1 张后，你正常手动翻到第 2 页——不管是点一下 PPT 再按 `↓`/`→`/`Space`，还是点「下一页」按钮、滚滚轮、拖滑动，它都会在切页那一刻**倒序抓住真正触发翻页的那一下动作**，第 2 张一入库就立刻关掉输入监听，然后自己按节奏替你往后翻，直到撞到重复页或者尾页不动了自动停下来等你复核。
* **懂事的状态提示条（v2.1 新增）**：绝不挡住你要截的内容。选区上下有空位就横着放，上下紧就自动竖着贴在左右边；要是你直接全屏框选、四周一点缝都不剩，它会自动缩成一颗只剩「状态灯 + 张数 + 结束」的极简小胶囊躲在角落。

### 2. 滚动模式：长文章、长网页、密密麻麻的长表格一把收
* **手动慢滚 & 自动代滚随你挑**：想边看边收就选手动，滚太快了状态条会亮黄灯提醒你稍微回滚一下接上；想彻底解放双手就选自动代滚，滚到页面底部自动停。
* **专治长表格错位**：升级了全重叠区逐像素对齐算法，哪怕是行高、边框长得一模一样的财务报表或长数据表，也能稳稳接上不串行；网页顶部/底部的悬浮导航栏（Sticky Bar）也会自动帮你剥掉。
* **智能留白分页 PDF**：导出长图 PDF 时不会一刀把文字从中间腰斩，而是自动在页界附近找空白缝切开，同时保证每一页尺寸整整齐齐（默认跟框选比例一致，也能随时切 A4、Letter、B5、16:9）。

### 3. 框选顺手、多屏不糊、macOS 也能在全屏里直接用
* 每块屏幕独立原生 1:1 渲染，双屏不同缩放（比如一块 150% 竖屏 + 一块 100% 2K 横屏）或者 MacBook Retina 屏都不会糊、不会压扁。
* 光标旁边跟着一个实时放大镜（滚轮能调 `2x ~ 10x`，坐标、宽高、色值一目了然），框完还能拉 8 个边角控点或者用方向键 `1px` 慢慢挪。
* macOS 上直接在全屏浏览器、Keynote 或任意桌面空间里就能发起框选，提示条也专门避开了刘海。

### 4. 截完之后好整理：复核画廊 + 历史记录 & 隐藏库
* **删废片很快**：复核画廊每张图右上角都有勾选框，支持 `Ctrl/Cmd` 点选、`Shift` 区间连选、`Ctrl/Cmd+A` 全选、`Delete` 一把删，删错了随时撤销；确认时自动重排连续编号，点一下就能导成高清 PDF。
* **随手管理记录**：保存前可以直接填文档名（不填就按 `翻页/滚动_日期时间` 命名）；历史记录里可以直接行内改名、点文件夹图标直达本地目录、重新打开接着删片导出，不想看见但又不想删文件就扔进「隐藏库」，真不要了点红色「删除」连图带文件夹一起清理干净（会二次确认防手滑）。
* **不抢快捷键**：全局框选快捷键默认是关着的，免得跟微信/QQ/系统截屏打架，需要的话随时在右上角「设置」里打开、自己录一个顺手的组合键就行。

---

## 想先试试手感？仓库里直接备好了两个离线体验页

不用到处找网页测试，仓库 [`demo/`](./demo/) 里放了两份纯本地 HTML，双击用浏览器打开就能直接拿素拓试：

* **翻页体验页** 👉 [`demo/ppt-demo.html`](./demo/ppt-demo.html) — 模拟了一套带白屏过渡和动画的课件，按键盘左右键就能测试翻页防抖、去重和「辅助自动翻页」。
* **长图 & 长表格体验页** 👉 [`demo/scroll-demo.html`](./demo/scroll-demo.html) — 带固定顶栏、图文和多行重复长表格，正好拿来试手动/自动代滚、悬浮栏剥离和智能分页 PDF。

---

## 下载与安装

直接去 **[GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases)** 下 **v2.1.0** 就行：

### Windows（10 / 11 64 位）
* 喜欢安装的选 `FolioSnap_2.1.0_x64-setup.exe`（约 1.7 MB）；喜欢随手放桌面的直接下绿色单文件 `foliosnap.exe`（约 5.4 MB）。
* 个人开源小工具没买商业签名，第一次打开如果弹出 Windows SmartScreen 蓝框，点一下「**更多信息 → 仍要运行**」就好。

### macOS（Apple Silicon / macOS 12+）
1. 下载 `FolioSnap_2.1.0_aarch64.dmg`（约 2.7 MB），打开把 **`FolioSnap.app`** 拖到右边的 **`Applications`** 里。
2. 没买 \$99/年的 Apple 公证，首次打开如果提示 **“已损坏，无法打开”**，别慌，打开「终端」粘一行命令去掉隔离标记就能正常进：
   ```bash
   xattr -cr /Applications/FolioSnap.app
   ```
3. 第一次框选或用自动代滚/辅助翻页前，软件会提前提醒你去「**系统设置 → 隐私与安全性**」给 `FolioSnap` 勾上「**屏幕录制**」（截屏用）和「**辅助功能**」（自动代滚 / 辅助翻页用）。

---

## 常用快捷键

| 快捷键 | 什么时候用 | 干嘛的 |
| :--- | :--- | :--- |
| 自定义（设置里开启） | 全局 | 默认关闭防冲突，想用随时在设置里自己录 |
| `方向键` / `Shift + 方向键` | 框选微调时 | `1px` 细调选区位置 / 大小 |
| `鼠标滚轮` | 框选时 | 调节放大镜倍率（`2x ~ 10x`） |
| `Enter` / `Esc` | 框选时 | 确认开截 / 取消框选 |
| `F7` | 翻页监控中 | 手动立刻补截一张 |
| `F8` | 监控中 | 暂停 / 继续（含自动代滚、辅助翻页） |
| `F9` / `Esc` | 监控中 | 结束截取并弹出复核画廊 |
| `Ctrl/Cmd+A`、`Ctrl/Cmd+点选`、`Shift+连选`、`Del` | 复核画廊 | 全选 / 多选 / 区间选 / 批量删废片 |

---

## 自己编译

装好 Node.js `20+` 和 Rust `stable` 后：

```bash
npm install
npm run build
npm run tauri build
```

---

## 协议

基于 [MIT License](./LICENSE) 开源 · Copyright (c) 2026 **Camellia Nan**
