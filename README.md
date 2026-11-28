# 素拓 · FolioSnap

<p align="center">
  <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-2.0.0-243B55?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-2B5B84?style=flat-square" alt="Platform">
  <img src="https://img.shields.io/badge/Tech-Rust%20%2B%20Tauri%20v2-2D6A4F?style=flat-square" alt="Tech">
  <img src="https://img.shields.io/badge/License-MIT-B83B3B?style=flat-square" alt="License">
</p>

**素拓（FolioSnap）** 是一款基于 **Rust + Tauri v2** 构建的超轻量跨平台（Windows / macOS）**注视自动截图与滚动长图拼接工具**（Windows 单文件仅 **~3.8 MB**）。

专为 **PPT 课件存档、在线课程讲义、长网页与长文档收割** 打造——你只需专注阅读、翻页或浏览，素拓在屏幕一侧静静守望，待画面变化并稳定呈现为非白屏时自动留存。

---

## 核心特性

* **精准框选 + Retina/HiDPI 实时放大镜**
  * 每块显示器独立 1:1 原生遮罩，原生高分屏/Retina 清晰渲染，兼容双屏异构与混合缩放（如 150% + 100%）。
  * macOS 支持跨多桌面（Spaces）自由监视与切换。
  * 光标旁实时放大镜（滚轮调 `2x ~ 10x` 倍率、十字准星、坐标/尺寸/HEX 色值、靠边自动避让）+ 8 控点边角二次校准 + 方向键 `1px` 微调。
* **翻页模式（PPT 课件 / 电子书）**
  * 自动过滤白屏/纯色空白加载帧，内置稳定防抖跳过翻页动画残影，16×16 感知哈希自动去重。
  * 选区外侧鼠标穿透监控虚线框，绝不入画也不干扰原窗口翻页。
  * 复核画廊支持每图右上角勾选框、`Ctrl` 多选、`Shift` 区间选、`Ctrl+A` 全选、整批删除/撤销、自动连续编号与一键导出 PDF。
* **滚动模式（手动边滚边拼 / 自动代滚拼接）**
  * 毫秒级纵向位移匹配与增量无缝拼接，滚太快自动亮琥珀色提醒回滚。
  * 自动识别并剥离悬浮顶栏/底栏（Sticky Bar）；自动代滚支持触底自动停止。
  * **统一尺寸智能分页 PDF**：按空白行寻缝切分（不截断文字）并保持每页尺寸严格一致，默认按框选区域比例，可选 A4 纵/横向、Letter、B5、16:9 宽屏预设。
* **个性化设置与历史记录**
  * 标题栏内置「设置」入口：全局框选快捷键默认关闭防冲突，开启后支持自定义录制组合键；支持清理参数缓存与历史记录列表。
  * 支持自定义「文档名称」（默认 `翻页/滚动_日期时间`），所有参数自动本地持久化缓存。
  * 内置「历史记录」管理：仅显示本地仍可访问的有效记录，点击可重新打开编辑/删片/导出 PDF，移除或改名不影响磁盘截图原文件。

---

## 下载与安装

前往 [GitHub Releases](https://github.com/CamelliaNan/FolioSnap/releases) 下载对应系统的最新版本：

### Windows（10 / 11 64 位）
* 下载 `FolioSnap_2.0.0_x64-setup.exe`（安装包）或免安装单文件 `foliosnap.exe`，双击直接运行。
* *提示*：由于个人开源项目未购买商业代码签名证书，Windows 首次运行可能弹出 SmartScreen 蓝屏提示，点击「**更多信息 → 仍要运行**」放行一次即可。

### macOS（Apple Silicon / macOS 12+）
1. 下载 `FolioSnap_2.0.0_aarch64.dmg`，将 **`FolioSnap.app`** 拖入「**应用程序（Applications）**」文件夹。
2. 由于未经过付费 Apple Developer 账号（\$99/年）公证，首次打开若提示 **“已损坏，无法打开”**，请打开「**终端（Terminal）**」执行以下一行命令解除系统隔离标记即可：
   ```bash
   xattr -cr /Applications/FolioSnap.app
   ```
3. 首次使用框选和自动代滚时，按系统引导在「**系统设置 → 隐私与安全性**」中为 `FolioSnap` 勾选「**屏幕录制**」与「**辅助功能**」权限即可正常使用。

---

## 快捷键一览

| 快捷键 | 作用范围 | 说明 |
| :--- | :--- | :--- |
| 自定义（设置中开启） | 全局 | 默认关闭防冲突，可在标题栏「设置」中开启并自由录制 |
| `方向键` / `Shift + 方向键` | 框选确认阶段 | `1px` 像素级平移选区 / 微调宽高 |
| `鼠标滚轮` | 框选阶段 | 调节放大镜倍率（`2x ~ 10x`） |
| `Enter` / `Esc` | 框选阶段 | 确认开始截取 / 取消框选 |
| `F7` | 翻页监控中 | 手动立即补截一张 |
| `F8` | 监控中 | 暂停 / 继续监控（含自动代滚） |
| `F9` | 监控中 | 完成截取 / 拼接并进入复核编辑窗口 |
| `Ctrl+A` / `Ctrl+点击` / `Shift+点击` / `Del` | 复核画廊 | 全选 / 增删多选 / 区间批量选 / 删除选中废片 |

---

## 从源码构建

需要 Node.js `20+` 与 Rust `stable`：

```bash
npm install
npm run build
npm run tauri build
```

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源 · Copyright (c) 2026 **Camellia Nan**
