"""Windows-specific helpers: DPI awareness, click-through overlay, physical rects, hotkeys."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import sys
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QPoint, QRect
from PySide6.QtGui import QGuiApplication

# Win32 constants
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_A = 0x41

MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120


def init_dpi_awareness() -> None:
    """Enable Per-Monitor DPI Awareness v2 on Windows before QApplication is created."""
    if sys.platform != "win32":
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def set_window_click_through(hwnd: int, click_through: bool = True) -> None:
    """Toggle Win32 WS_EX_TRANSPARENT + WS_EX_LAYERED so mouse clicks pass through."""
    if sys.platform != "win32" or not hwnd:
        return
    user32 = ctypes.windll.user32
    ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if click_through:
        ex_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
    else:
        ex_style &= ~WS_EX_TRANSPARENT
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)


def get_window_physical_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """Return (left, top, width, height) in physical screen pixels for a Win32 HWND."""
    if sys.platform != "win32" or not hwnd:
        return None
    rect = wintypes.RECT()
    if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return (
            int(rect.left),
            int(rect.top),
            int(rect.right - rect.left),
            int(rect.bottom - rect.top),
        )
    return None


def get_virtual_desktop_logical_rect() -> QRect:
    """Return the bounding QRect covering all connected screens in Qt logical coordinates."""
    screens = QGuiApplication.screens()
    if not screens:
        return QRect(0, 0, 1920, 1080)
    union = QRect()
    for s in screens:
        union = union.united(s.geometry())
    return union


def logical_rect_to_physical(rect: QRect) -> tuple[int, int, int, int]:
    """Convert a Qt global logical QRect to physical pixels matching mss coordinates.

    Handles Windows per-monitor DPI scaling by mapping relative to the screen
    containing the rectangle's center.
    """
    center = rect.center()
    screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
    if screen is None:
        return (rect.x(), rect.y(), rect.width(), rect.height())

    dpr = screen.devicePixelRatio()
    s_geo = screen.geometry()

    # On Windows, Qt's screen.geometry().topLeft() is already in physical desktop origin
    # for Per-Monitor DPI aware apps, while offsets within the screen scale by dpr.
    # Let's compute physical origin cleanly via EnumDisplayMonitors if multi-monitor,
    # falling back to s_geo.x() + round((rect.x() - s_geo.x()) * dpr).
    phys_left = s_geo.x() + round((rect.x() - s_geo.x()) * dpr)
    phys_top = s_geo.y() + round((rect.y() - s_geo.y()) * dpr)
    phys_w = max(1, round(rect.width() * dpr))
    phys_h = max(1, round(rect.height() * dpr))
    return (phys_left, phys_top, phys_w, phys_h)


def play_capture_sound() -> None:
    """Play a very subtle, non-blocking beep on Windows when a slide is captured."""
    if sys.platform != "win32":
        return
    try:
        import winsound

        winsound.MessageBeep(winsound.MB_OK)
    except Exception:
        pass


def send_wheel_scroll_at(phys_x: int, phys_y: int, notches_down: int = 3) -> None:
    """Move cursor to physical (x, y) and send a downward mouse wheel event on Windows."""
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(phys_x), int(phys_y))
    delta = -int(notches_down) * WHEEL_DELTA
    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, ctypes.c_uint32(delta & 0xFFFFFFFF), 0)


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class GlobalHotkeyManager(QAbstractNativeEventFilter):
    """Registers Windows global hotkeys and dispatches callbacks inside Qt's event loop."""

    def __init__(self) -> None:
        super().__init__()
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._next_id = 100

    def register(self, modifiers: int, vk: int, callback: Callable[[], None]) -> int | None:
        if sys.platform != "win32":
            return None
        hotkey_id = self._next_id
        self._next_id += 1
        ok = ctypes.windll.user32.RegisterHotKey(None, hotkey_id, modifiers | MOD_NOREPEAT, vk)
        if ok:
            self._callbacks[hotkey_id] = callback
            return hotkey_id
        return None

    def unregister(self, hotkey_id: int | None) -> None:
        if sys.platform != "win32" or hotkey_id is None:
            return
        if hotkey_id in self._callbacks:
            ctypes.windll.user32.UnregisterHotKey(None, hotkey_id)
            del self._callbacks[hotkey_id]

    def unregister_all(self) -> None:
        for hid in list(self._callbacks.keys()):
            self.unregister(hid)

    def nativeEventFilter(self, eventType: QByteArray | bytes, message: int):  # noqa: N802
        if sys.platform != "win32":
            return False, 0
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                msg = _MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    hid = int(msg.wParam)
                    cb = self._callbacks.get(hid)
                    if cb is not None:
                        cb()
                        return True, 0
            except Exception:
                pass
        return False, 0
