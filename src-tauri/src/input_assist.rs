//! Cross-platform assisted page-turn recorder (only active between Slide #1 and Slide #2)
//! and native action replayer (Windows SendInput / macOS CoreGraphics).

use std::collections::VecDeque;
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Mutex,
};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TurnAction {
    KeyPress {
        code: u32,
        scan: u32,
        label: String,
    },
    MouseClick {
        x: i32,
        y: i32,
        right: bool,
    },
    MouseWheel {
        x: i32,
        y: i32,
        /// Negative = scroll down, Positive = scroll up (in notches)
        delta_notches: i32,
    },
    MouseDrag {
        x1: i32,
        y1: i32,
        x2: i32,
        y2: i32,
    },
}

impl TurnAction {
    pub fn display_label(&self) -> String {
        match self {
            TurnAction::KeyPress { label, .. } => format!("按键 [{label}]"),
            TurnAction::MouseClick { x, y, right } => {
                let btn = if *right { "鼠标右键" } else { "鼠标左键" };
                format!("{btn} ({x},{y})")
            }
            TurnAction::MouseWheel {
                x,
                y,
                delta_notches,
            } => {
                let dir = if *delta_notches < 0 { "滚轮向下" } else { "滚轮向上" };
                format!("{dir} ({x},{y})")
            }
            TurnAction::MouseDrag { x1, y1, x2, y2 } => {
                format!("鼠标滑动 ({x1},{y1})→({x2},{y2})")
            }
        }
    }
}

#[derive(Debug, Clone)]
pub struct StampedAction {
    pub action: TurnAction,
    pub at: Instant,
}

/// Shared state holding a tiny chronological ring buffer of recent qualifying actions
/// ONLY during the brief Slide #1 -> Slide #2 learning window. Never persisted to disk.
#[derive(Default)]
struct SharedRecorder {
    recent_actions: Mutex<VecDeque<StampedAction>>,
    /// Optional bounding box of our own minibar (x, y, w, h) in the same coordinate space
    /// as the hook so clicks on FolioSnap's own buttons are never learned as page-turn actions.
    ignore_rect: Option<(i32, i32, i32, i32)>,
}

impl SharedRecorder {
    fn is_ignored_point(&self, x: i32, y: i32) -> bool {
        if let Some((rx, ry, rw, rh)) = self.ignore_rect {
            x >= rx && x <= rx + rw && y >= ry && y <= ry + rh
        } else {
            false
        }
    }

    fn record(&self, action: TurnAction) {
        self.record_at(action, Instant::now());
    }

    fn record_at(&self, action: TurnAction, at: Instant) {
        let mut guard = self.recent_actions.lock().unwrap();
        if guard.len() >= 16 {
            guard.pop_front();
        }
        guard.push_back(StampedAction { action, at });
    }

    /// Walk recorded actions in REVERSE chronological order from `cutoff` (the moment Slide #2
    /// started changing) backwards up to `max_age` to find the single action that actually
    /// triggered the page turn — ignoring earlier window-focus clicks before a keyboard press.
    fn select_trigger_action(&self, cutoff: Instant, max_age: Duration) -> Option<TurnAction> {
        let guard = self.recent_actions.lock().unwrap();
        let mut fallback: Option<TurnAction> = None;

        for sa in guard.iter().rev() {
            // Skip any stray input that occurred *after* the visual change already started
            if sa.at > cutoff + Duration::from_millis(80) {
                continue;
            }
            let age = cutoff.saturating_duration_since(sa.at);
            if age > max_age {
                break;
            }
            // The very last action right before the slide change wins immediately!
            // If the user clicked PPT to focus and then pressed Down/Right/Space/Wheel,
            // reverse order hits the key/wheel press FIRST and ignores the earlier focus click.
            return Some(sa.action.clone());
        }

        // Fallback: if cutoff was slightly earlier than the event timestamp, pick the newest within max_age
        for sa in guard.iter().rev() {
            if sa.at.elapsed() <= max_age {
                fallback = Some(sa.action.clone());
                break;
            }
        }
        fallback
    }
}

pub struct TurnActionRecorder {
    shared: Arc<SharedRecorder>,
    stopped: Arc<AtomicBool>,
    #[cfg(target_os = "windows")]
    thread_id: Arc<std::sync::atomic::AtomicU32>,
    #[cfg(target_os = "macos")]
    run_loop: Arc<Mutex<usize>>,
    join_handle: Option<std::thread::JoinHandle<()>>,
}

impl TurnActionRecorder {
    pub fn start(ignore_rect: Option<(i32, i32, i32, i32)>) -> Self {
        let shared = Arc::new(SharedRecorder {
            recent_actions: Mutex::new(VecDeque::with_capacity(16)),
            ignore_rect,
        });
        let stopped = Arc::new(AtomicBool::new(false));

        #[cfg(target_os = "windows")]
        {
            let tid = Arc::new(std::sync::atomic::AtomicU32::new(0));
            let shared_c = shared.clone();
            let stopped_c = stopped.clone();
            let tid_c = tid.clone();
            let handle = std::thread::spawn(move || {
                win_impl::run_hook_loop(shared_c, stopped_c, tid_c);
            });
            return Self {
                shared,
                stopped,
                thread_id: tid,
                join_handle: Some(handle),
            };
        }

        #[cfg(target_os = "macos")]
        {
            let rl = Arc::new(Mutex::new(0usize));
            let shared_c = shared.clone();
            let stopped_c = stopped.clone();
            let rl_c = rl.clone();
            let handle = std::thread::spawn(move || {
                mac_impl::run_tap_loop(shared_c, stopped_c, rl_c);
            });
            return Self {
                shared,
                stopped,
                run_loop: rl,
                join_handle: Some(handle),
            };
        }

        #[cfg(not(any(target_os = "windows", target_os = "macos")))]
        {
            Self {
                shared,
                stopped,
                join_handle: None,
            }
        }
    }

    /// Reverse-chronologically pick the single action right before `cutoff` that triggered Slide #2.
    pub fn select_trigger_action(&self, cutoff: Instant, max_age: Duration) -> Option<TurnAction> {
        self.shared.select_trigger_action(cutoff, max_age)
    }

    /// Immediately tear down the global input hook so zero further key/mouse events are observed.
    pub fn stop(&mut self) {
        if self.stopped.swap(true, Ordering::SeqCst) {
            return;
        }
        #[cfg(target_os = "windows")]
        {
            let tid = self.thread_id.load(Ordering::SeqCst);
            if tid != 0 {
                win_impl::post_quit(tid);
            }
        }
        #[cfg(target_os = "macos")]
        {
            let rl = *self.run_loop.lock().unwrap();
            if rl != 0 {
                mac_impl::stop_run_loop(rl);
            }
        }
        if let Some(h) = self.join_handle.take() {
            let _ = h.join();
        }
        self.shared.recent_actions.lock().unwrap().clear();
    }
}

impl Drop for TurnActionRecorder {
    fn drop(&mut self) {
        self.stop();
    }
}

/// Replay a previously learned single page-turn action using native OS input APIs.
pub fn replay_turn_action(action: &TurnAction) {
    #[cfg(target_os = "windows")]
    win_impl::replay(action);

    #[cfg(target_os = "macos")]
    mac_impl::replay(action);

    #[cfg(not(any(target_os = "windows", target_os = "macos")))]
    let _ = action;
}

// ============================================================================
// Windows Native Implementation (SetWindowsHookExW + SendInput)
// ============================================================================
#[cfg(target_os = "windows")]
mod win_impl {
    use super::{SharedRecorder, TurnAction};
    use std::ffi::c_void;
    use std::sync::{
        atomic::{AtomicBool, AtomicU32, Ordering},
        Arc, Mutex, OnceLock,
    };
    use std::thread;
    use std::time::Duration;

    const WH_KEYBOARD_LL: i32 = 13;
    const WH_MOUSE_LL: i32 = 14;
    const WM_QUIT: u32 = 0x0012;
    const WM_KEYDOWN: usize = 0x0100;
    const WM_SYSKEYDOWN: usize = 0x0104;
    const WM_LBUTTONDOWN: usize = 0x0201;
    const WM_LBUTTONUP: usize = 0x0202;
    const WM_RBUTTONDOWN: usize = 0x0204;
    const WM_RBUTTONUP: usize = 0x0205;
    const WM_MOUSEWHEEL: usize = 0x020A;
    const LLMHF_INJECTED: u32 = 0x00000001;
    const LLKHF_INJECTED: u32 = 0x00000010;

    const INPUT_MOUSE: u32 = 0;
    const INPUT_KEYBOARD: u32 = 1;
    const KEYEVENTF_EXTENDEDKEY: u32 = 0x0001;
    const KEYEVENTF_KEYUP: u32 = 0x0002;
    const MOUSEEVENTF_LEFTDOWN: u32 = 0x0002;
    const MOUSEEVENTF_LEFTUP: u32 = 0x0004;
    const MOUSEEVENTF_RIGHTDOWN: u32 = 0x0008;
    const MOUSEEVENTF_RIGHTUP: u32 = 0x0010;
    const MOUSEEVENTF_WHEEL: u32 = 0x0800;

    #[repr(C)]
    struct Point {
        x: i32,
        y: i32,
    }

    #[repr(C)]
    struct Msg {
        hwnd: *mut c_void,
        message: u32,
        w_param: usize,
        l_param: isize,
        time: u32,
        pt: Point,
        l_private: u32,
    }

    #[repr(C)]
    struct KbdLlHookStruct {
        vk_code: u32,
        scan_code: u32,
        flags: u32,
        time: u32,
        dw_extra_info: usize,
    }

    #[repr(C)]
    struct MsLlHookStruct {
        pt: Point,
        mouse_data: u32,
        flags: u32,
        time: u32,
        dw_extra_info: usize,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct MouseInput {
        dx: i32,
        dy: i32,
        mouse_data: u32,
        dw_flags: u32,
        time: u32,
        dw_extra_info: usize,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct KeybdInput {
        w_vk: u16,
        w_scan: u16,
        dw_flags: u32,
        time: u32,
        dw_extra_info: usize,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    union InputUnion {
        mi: MouseInput,
        ki: KeybdInput,
        _pad: [u8; 32],
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Input {
        r#type: u32,
        u: InputUnion,
    }

    type HookProc = unsafe extern "system" fn(i32, usize, isize) -> isize;

    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentThreadId() -> u32;
    }

    #[link(name = "user32")]
    extern "system" {
        fn SetWindowsHookExW(
            id_hook: i32,
            lpfn: HookProc,
            hmod: *mut c_void,
            dw_thread_id: u32,
        ) -> *mut c_void;
        fn UnhookWindowsHookEx(hhk: *mut c_void) -> i32;
        fn CallNextHookEx(hhk: *mut c_void, n_code: i32, w_param: usize, l_param: isize) -> isize;
        fn GetMessageW(lp_msg: *mut Msg, hwnd: *mut c_void, min: u32, max: u32) -> i32;
        fn PostThreadMessageW(id_thread: u32, msg: u32, w_param: usize, l_param: isize) -> i32;
        fn SetCursorPos(x: i32, y: i32) -> i32;
        fn SendInput(c_inputs: u32, p_inputs: *const Input, cb_size: i32) -> u32;
    }

    struct HookCtx {
        shared: Option<Arc<SharedRecorder>>,
        left_down: Option<(i32, i32)>,
        right_down: Option<(i32, i32)>,
    }

    static HOOK_CTX: OnceLock<Mutex<HookCtx>> = OnceLock::new();

    fn ctx() -> &'static Mutex<HookCtx> {
        HOOK_CTX.get_or_init(|| {
            Mutex::new(HookCtx {
                shared: None,
                left_down: None,
                right_down: None,
            })
        })
    }

    fn is_ignored_vk(vk: u32) -> bool {
        matches!(
            vk,
            0x10 | 0x11 | 0x12 | 0xA0..=0xA5 | 0x5B | 0x5C | // Shift/Ctrl/Alt/Win
            0x1B | // Esc
            0x76 | 0x77 | 0x78 // F7, F8, F9 (FolioSnap control hotkeys)
        )
    }

    fn vk_label(vk: u32) -> String {
        match vk {
            0x20 => "Space".into(),
            0x0D => "Enter".into(),
            0x25 => "←".into(),
            0x26 => "↑".into(),
            0x27 => "→".into(),
            0x28 => "↓".into(),
            0x21 => "PageUp".into(),
            0x22 => "PageDown".into(),
            0x09 => "Tab".into(),
            0x08 => "Backspace".into(),
            0x30..=0x39 | 0x41..=0x5A => ((vk as u8) as char).to_string(),
            _ => format!("Key(0x{vk:02X})"),
        }
    }

    fn is_extended_vk(vk: u32) -> bool {
        matches!(vk, 0x21..=0x28 | 0x2D | 0x2E)
    }

    unsafe extern "system" fn kbd_proc(code: i32, w_param: usize, l_param: isize) -> isize {
        if code >= 0 && (w_param == WM_KEYDOWN || w_param == WM_SYSKEYDOWN) {
            let info = &*(l_param as *const KbdLlHookStruct);
            if (info.flags & LLKHF_INJECTED) == 0 && !is_ignored_vk(info.vk_code) {
                if let Ok(guard) = ctx().lock() {
                    if let Some(ref shared) = guard.shared {
                        shared.record(TurnAction::KeyPress {
                            code: info.vk_code,
                            scan: info.scan_code,
                            label: vk_label(info.vk_code),
                        });
                    }
                }
            }
        }
        CallNextHookEx(std::ptr::null_mut(), code, w_param, l_param)
    }

    unsafe extern "system" fn mouse_proc(code: i32, w_param: usize, l_param: isize) -> isize {
        if code >= 0 {
            let info = &*(l_param as *const MsLlHookStruct);
            if (info.flags & LLMHF_INJECTED) == 0 {
                let x = info.pt.x;
                let y = info.pt.y;
                if let Ok(mut guard) = ctx().lock() {
                    if let Some(shared) = guard.shared.clone() {
                        if !shared.is_ignored_point(x, y) {
                            match w_param {
                                WM_LBUTTONDOWN => {
                                    guard.left_down = Some((x, y));
                                }
                                WM_LBUTTONUP => {
                                    if let Some((x1, y1)) = guard.left_down.take() {
                                        let dist2 = (x - x1).pow(2) + (y - y1).pow(2);
                                        if dist2 >= 24 * 24 {
                                            shared.record(TurnAction::MouseDrag { x1, y1, x2: x, y2: y });
                                        } else {
                                            shared.record(TurnAction::MouseClick { x, y, right: false });
                                        }
                                    }
                                }
                                WM_RBUTTONDOWN => {
                                    guard.right_down = Some((x, y));
                                }
                                WM_RBUTTONUP => {
                                    if guard.right_down.take().is_some() {
                                        shared.record(TurnAction::MouseClick { x, y, right: true });
                                    }
                                }
                                WM_MOUSEWHEEL => {
                                    let raw_delta = ((info.mouse_data >> 16) as u16) as i16;
                                    let notches = (raw_delta as i32 / 120).clamp(-10, 10);
                                    let notches = if notches == 0 {
                                        if raw_delta < 0 { -1 } else { 1 }
                                    } else {
                                        notches
                                    };
                                    shared.record(TurnAction::MouseWheel {
                                        x,
                                        y,
                                        delta_notches: notches,
                                    });
                                }
                                _ => {}
                            }
                        }
                    }
                }
            }
        }
        CallNextHookEx(std::ptr::null_mut(), code, w_param, l_param)
    }

    pub fn run_hook_loop(
        shared: Arc<SharedRecorder>,
        stopped: Arc<AtomicBool>,
        tid_out: Arc<AtomicU32>,
    ) {
        unsafe {
            let tid = GetCurrentThreadId();
            tid_out.store(tid, Ordering::SeqCst);
            if stopped.load(Ordering::SeqCst) {
                return;
            }
            {
                let mut g = ctx().lock().unwrap();
                g.shared = Some(shared);
                g.left_down = None;
                g.right_down = None;
            }
            let kh = SetWindowsHookExW(WH_KEYBOARD_LL, kbd_proc, std::ptr::null_mut(), 0);
            let mh = SetWindowsHookExW(WH_MOUSE_LL, mouse_proc, std::ptr::null_mut(), 0);

            let mut msg = std::mem::zeroed::<Msg>();
            while !stopped.load(Ordering::SeqCst) {
                let ret = GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0);
                if ret <= 0 {
                    break;
                }
            }

            if !kh.is_null() {
                UnhookWindowsHookEx(kh);
            }
            if !mh.is_null() {
                UnhookWindowsHookEx(mh);
            }
            {
                let mut g = ctx().lock().unwrap();
                g.shared = None;
                g.left_down = None;
                g.right_down = None;
            }
        }
    }

    pub fn post_quit(tid: u32) {
        unsafe {
            let _ = PostThreadMessageW(tid, WM_QUIT, 0, 0);
        }
    }

    fn send_input(inp: Input) {
        unsafe {
            SendInput(1, &inp, std::mem::size_of::<Input>() as i32);
        }
    }

    pub fn replay(action: &TurnAction) {
        match *action {
            TurnAction::KeyPress { code, scan, .. } => {
                let ext = if is_extended_vk(code) { KEYEVENTF_EXTENDEDKEY } else { 0 };
                let down = Input {
                    r#type: INPUT_KEYBOARD,
                    u: InputUnion {
                        ki: KeybdInput {
                            w_vk: code as u16,
                            w_scan: scan as u16,
                            dw_flags: ext,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                };
                let up = Input {
                    r#type: INPUT_KEYBOARD,
                    u: InputUnion {
                        ki: KeybdInput {
                            w_vk: code as u16,
                            w_scan: scan as u16,
                            dw_flags: ext | KEYEVENTF_KEYUP,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                };
                send_input(down);
                thread::sleep(Duration::from_millis(28));
                send_input(up);
            }
            TurnAction::MouseClick { x, y, right } => {
                unsafe { SetCursorPos(x, y); }
                thread::sleep(Duration::from_millis(16));
                let (d_flag, u_flag) = if right {
                    (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)
                } else {
                    (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP)
                };
                send_input(Input {
                    r#type: INPUT_MOUSE,
                    u: InputUnion {
                        mi: MouseInput {
                            dx: 0,
                            dy: 0,
                            mouse_data: 0,
                            dw_flags: d_flag,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                });
                thread::sleep(Duration::from_millis(28));
                send_input(Input {
                    r#type: INPUT_MOUSE,
                    u: InputUnion {
                        mi: MouseInput {
                            dx: 0,
                            dy: 0,
                            mouse_data: 0,
                            dw_flags: u_flag,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                });
            }
            TurnAction::MouseWheel {
                x,
                y,
                delta_notches,
            } => {
                unsafe { SetCursorPos(x, y); }
                thread::sleep(Duration::from_millis(16));
                let delta = (delta_notches * 120) as i32 as u32;
                send_input(Input {
                    r#type: INPUT_MOUSE,
                    u: InputUnion {
                        mi: MouseInput {
                            dx: 0,
                            dy: 0,
                            mouse_data: delta,
                            dw_flags: MOUSEEVENTF_WHEEL,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                });
            }
            TurnAction::MouseDrag { x1, y1, x2, y2 } => {
                unsafe { SetCursorPos(x1, y1); }
                thread::sleep(Duration::from_millis(16));
                send_input(Input {
                    r#type: INPUT_MOUSE,
                    u: InputUnion {
                        mi: MouseInput {
                            dx: 0,
                            dy: 0,
                            mouse_data: 0,
                            dw_flags: MOUSEEVENTF_LEFTDOWN,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                });
                let steps = 10;
                for i in 1..=steps {
                    let nx = x1 + ((x2 - x1) * i) / steps;
                    let ny = y1 + ((y2 - y1) * i) / steps;
                    unsafe { SetCursorPos(nx, ny); }
                    thread::sleep(Duration::from_millis(16));
                }
                send_input(Input {
                    r#type: INPUT_MOUSE,
                    u: InputUnion {
                        mi: MouseInput {
                            dx: 0,
                            dy: 0,
                            mouse_data: 0,
                            dw_flags: MOUSEEVENTF_LEFTUP,
                            time: 0,
                            dw_extra_info: 0,
                        },
                    },
                });
            }
        }
    }
}

// ============================================================================
// macOS Native Implementation (CGEventTap + CGEventPost)
// ============================================================================
#[cfg(target_os = "macos")]
mod mac_impl {
    use super::{SharedRecorder, TurnAction};
    use std::ffi::c_void;
    use std::sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex,
    };
    use std::thread;
    use std::time::Duration;

    type CFMachPortRef = *mut c_void;
    type CFRunLoopSourceRef = *mut c_void;
    type CFRunLoopRef = *mut c_void;
    type CFStringRef = *const c_void;
    type CGEventRef = *mut c_void;
    type CGEventTapProxy = *mut c_void;

    const K_CG_SESSION_EVENT_TAP: u32 = 1;
    const K_CG_HEAD_INSERT_EVENT_TAP: u32 = 0;
    const K_CG_EVENT_TAP_OPTION_LISTEN_ONLY: u32 = 1;
    const K_CG_HID_EVENT_TAP: u32 = 0;

    const K_CG_EVENT_LEFT_MOUSE_DOWN: u32 = 1;
    const K_CG_EVENT_LEFT_MOUSE_UP: u32 = 2;
    const K_CG_EVENT_RIGHT_MOUSE_DOWN: u32 = 3;
    const K_CG_EVENT_RIGHT_MOUSE_UP: u32 = 4;
    const K_CG_EVENT_MOUSE_MOVED: u32 = 5;
    const K_CG_EVENT_LEFT_MOUSE_DRAGGED: u32 = 6;
    const K_CG_EVENT_KEY_DOWN: u32 = 10;
    const K_CG_EVENT_SCROLL_WHEEL: u32 = 22;

    const K_CG_MOUSE_BUTTON_LEFT: u32 = 0;
    const K_CG_MOUSE_BUTTON_RIGHT: u32 = 1;
    const K_CG_KEYBOARD_EVENT_KEYCODE: u32 = 9;
    const K_CG_SCROLL_WHEEL_EVENT_DELTA_AXIS1: u32 = 11;
    const K_CG_SCROLL_EVENT_UNIT_LINE: u32 = 1;

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct CGPoint {
        x: f64,
        y: f64,
    }

    type CGEventTapCallBack = unsafe extern "C" fn(
        CGEventTapProxy,
        u32,
        CGEventRef,
        *mut c_void,
    ) -> CGEventRef;

    #[link(name = "CoreFoundation", kind = "framework")]
    extern "C" {
        static kCFRunLoopCommonModes: CFStringRef;
        fn CFRunLoopGetCurrent() -> CFRunLoopRef;
        fn CFRunLoopAddSource(rl: CFRunLoopRef, source: CFRunLoopSourceRef, mode: CFStringRef);
        fn CFRunLoopRun();
        fn CFRunLoopStop(rl: CFRunLoopRef);
        fn CFMachPortCreateRunLoopSource(
            allocator: *const c_void,
            port: CFMachPortRef,
            order: isize,
        ) -> CFRunLoopSourceRef;
        fn CFRelease(cf: *const c_void);
    }

    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGEventTapCreate(
            tap: u32,
            place: u32,
            options: u32,
            events_of_interest: u64,
            callback: CGEventTapCallBack,
            user_info: *mut c_void,
        ) -> CFMachPortRef;
        fn CGEventTapEnable(tap: CFMachPortRef, enable: bool);
        fn CGEventGetLocation(event: CGEventRef) -> CGPoint;
        fn CGEventGetIntegerValueField(event: CGEventRef, field: u32) -> i64;
        fn CGEventCreateKeyboardEvent(
            source: *const c_void,
            virtual_key: u16,
            key_down: bool,
        ) -> CGEventRef;
        fn CGEventCreateMouseEvent(
            source: *const c_void,
            mouse_type: u32,
            mouse_cursor_position: CGPoint,
            mouse_button: u32,
        ) -> CGEventRef;
        fn CGEventCreateScrollWheelEvent(
            source: *const c_void,
            units: u32,
            wheel_count: u32,
            wheel1: i32,
        ) -> CGEventRef;
        fn CGEventPost(tap: u32, event: CGEventRef);
    }

    struct TapState {
        shared: Arc<SharedRecorder>,
        left_down: Mutex<Option<(i32, i32)>>,
        right_down: Mutex<Option<(i32, i32)>>,
    }

    fn is_ignored_mac_key(kc: u32) -> bool {
        // Esc (53), F7 (98), F8 (100), F9 (101)
        matches!(kc, 53 | 98 | 100 | 101)
    }

    fn mac_key_label(kc: u32) -> String {
        match kc {
            49 => "Space".into(),
            36 => "Return".into(),
            123 => "←".into(),
            124 => "→".into(),
            125 => "↓".into(),
            126 => "↑".into(),
            116 => "PageUp".into(),
            121 => "PageDown".into(),
            48 => "Tab".into(),
            _ => format!("Key({kc})"),
        }
    }

    unsafe extern "C" fn tap_callback(
        _proxy: CGEventTapProxy,
        ev_type: u32,
        event: CGEventRef,
        user_info: *mut c_void,
    ) -> CGEventRef {
        if !user_info.is_null() && !event.is_null() {
            let st = &*(user_info as *const TapState);
            match ev_type {
                K_CG_EVENT_KEY_DOWN => {
                    let kc = CGEventGetIntegerValueField(event, K_CG_KEYBOARD_EVENT_KEYCODE) as u32;
                    if !is_ignored_mac_key(kc) {
                        st.shared.record(TurnAction::KeyPress {
                            code: kc,
                            scan: 0,
                            label: mac_key_label(kc),
                        });
                    }
                }
                K_CG_EVENT_LEFT_MOUSE_DOWN => {
                    let pt = CGEventGetLocation(event);
                    let (x, y) = (pt.x.round() as i32, pt.y.round() as i32);
                    if !st.shared.is_ignored_point(x, y) {
                        *st.left_down.lock().unwrap() = Some((x, y));
                    }
                }
                K_CG_EVENT_LEFT_MOUSE_UP => {
                    let pt = CGEventGetLocation(event);
                    let (x, y) = (pt.x.round() as i32, pt.y.round() as i32);
                    if let Some((x1, y1)) = st.left_down.lock().unwrap().take() {
                        if !st.shared.is_ignored_point(x, y) {
                            let dist2 = (x - x1).pow(2) + (y - y1).pow(2);
                            if dist2 >= 24 * 24 {
                                st.shared.record(TurnAction::MouseDrag { x1, y1, x2: x, y2: y });
                            } else {
                                st.shared.record(TurnAction::MouseClick { x, y, right: false });
                            }
                        }
                    }
                }
                K_CG_EVENT_RIGHT_MOUSE_DOWN => {
                    let pt = CGEventGetLocation(event);
                    let (x, y) = (pt.x.round() as i32, pt.y.round() as i32);
                    if !st.shared.is_ignored_point(x, y) {
                        *st.right_down.lock().unwrap() = Some((x, y));
                    }
                }
                K_CG_EVENT_RIGHT_MOUSE_UP => {
                    let pt = CGEventGetLocation(event);
                    let (x, y) = (pt.x.round() as i32, pt.y.round() as i32);
                    if st.right_down.lock().unwrap().take().is_some()
                        && !st.shared.is_ignored_point(x, y)
                    {
                        st.shared.record(TurnAction::MouseClick { x, y, right: true });
                    }
                }
                K_CG_EVENT_SCROLL_WHEEL => {
                    let pt = CGEventGetLocation(event);
                    let (x, y) = (pt.x.round() as i32, pt.y.round() as i32);
                    if !st.shared.is_ignored_point(x, y) {
                        let d = CGEventGetIntegerValueField(event, K_CG_SCROLL_WHEEL_EVENT_DELTA_AXIS1) as i32;
                        if d != 0 {
                            st.shared.record(TurnAction::MouseWheel {
                                x,
                                y,
                                delta_notches: d.clamp(-10, 10),
                            });
                        }
                    }
                }
                _ => {}
            }
        }
        event
    }

    pub fn run_tap_loop(
        shared: Arc<SharedRecorder>,
        stopped: Arc<AtomicBool>,
        rl_out: Arc<Mutex<usize>>,
    ) {
        unsafe {
            if stopped.load(Ordering::SeqCst) {
                return;
            }
            let mask: u64 = (1u64 << K_CG_EVENT_KEY_DOWN)
                | (1u64 << K_CG_EVENT_LEFT_MOUSE_DOWN)
                | (1u64 << K_CG_EVENT_LEFT_MOUSE_UP)
                | (1u64 << K_CG_EVENT_RIGHT_MOUSE_DOWN)
                | (1u64 << K_CG_EVENT_RIGHT_MOUSE_UP)
                | (1u64 << K_CG_EVENT_SCROLL_WHEEL);

            let state = Box::new(TapState {
                shared,
                left_down: Mutex::new(None),
                right_down: Mutex::new(None),
            });
            let state_ptr = Box::into_raw(state);

            let tap = CGEventTapCreate(
                K_CG_SESSION_EVENT_TAP,
                K_CG_HEAD_INSERT_EVENT_TAP,
                K_CG_EVENT_TAP_OPTION_LISTEN_ONLY,
                mask,
                tap_callback,
                state_ptr as *mut c_void,
            );
            if tap.is_null() {
                drop(Box::from_raw(state_ptr));
                return;
            }
            let src = CFMachPortCreateRunLoopSource(std::ptr::null(), tap, 0);
            let rl = CFRunLoopGetCurrent();
            *rl_out.lock().unwrap() = rl as usize;

            if !stopped.load(Ordering::SeqCst) {
                CFRunLoopAddSource(rl, src, kCFRunLoopCommonModes);
                CGEventTapEnable(tap, true);
                CFRunLoopRun();
            }

            CGEventTapEnable(tap, false);
            *rl_out.lock().unwrap() = 0;
            CFRelease(src);
            CFRelease(tap);
            drop(Box::from_raw(state_ptr));
        }
    }

    pub fn stop_run_loop(rl: usize) {
        if rl != 0 {
            unsafe {
                CFRunLoopStop(rl as CFRunLoopRef);
            }
        }
    }

    pub fn replay(action: &TurnAction) {
        unsafe {
            match *action {
                TurnAction::KeyPress { code, .. } => {
                    let down = CGEventCreateKeyboardEvent(std::ptr::null(), code as u16, true);
                    if !down.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, down);
                        CFRelease(down);
                    }
                    thread::sleep(Duration::from_millis(28));
                    let up = CGEventCreateKeyboardEvent(std::ptr::null(), code as u16, false);
                    if !up.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, up);
                        CFRelease(up);
                    }
                }
                TurnAction::MouseClick { x, y, right } => {
                    let pt = CGPoint { x: x as f64, y: y as f64 };
                    let (d_type, u_type, btn) = if right {
                        (K_CG_EVENT_RIGHT_MOUSE_DOWN, K_CG_EVENT_RIGHT_MOUSE_UP, K_CG_MOUSE_BUTTON_RIGHT)
                    } else {
                        (K_CG_EVENT_LEFT_MOUSE_DOWN, K_CG_EVENT_LEFT_MOUSE_UP, K_CG_MOUSE_BUTTON_LEFT)
                    };
                    let mv = CGEventCreateMouseEvent(std::ptr::null(), K_CG_EVENT_MOUSE_MOVED, pt, K_CG_MOUSE_BUTTON_LEFT);
                    if !mv.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, mv);
                        CFRelease(mv);
                    }
                    thread::sleep(Duration::from_millis(16));
                    let down = CGEventCreateMouseEvent(std::ptr::null(), d_type, pt, btn);
                    if !down.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, down);
                        CFRelease(down);
                    }
                    thread::sleep(Duration::from_millis(28));
                    let up = CGEventCreateMouseEvent(std::ptr::null(), u_type, pt, btn);
                    if !up.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, up);
                        CFRelease(up);
                    }
                }
                TurnAction::MouseWheel { x, y, delta_notches } => {
                    let pt = CGPoint { x: x as f64, y: y as f64 };
                    let mv = CGEventCreateMouseEvent(std::ptr::null(), K_CG_EVENT_MOUSE_MOVED, pt, K_CG_MOUSE_BUTTON_LEFT);
                    if !mv.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, mv);
                        CFRelease(mv);
                    }
                    thread::sleep(Duration::from_millis(16));
                    let wheel = CGEventCreateScrollWheelEvent(
                        std::ptr::null(),
                        K_CG_SCROLL_EVENT_UNIT_LINE,
                        1,
                        delta_notches,
                    );
                    if !wheel.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, wheel);
                        CFRelease(wheel);
                    }
                }
                TurnAction::MouseDrag { x1, y1, x2, y2 } => {
                    let p1 = CGPoint { x: x1 as f64, y: y1 as f64 };
                    let down = CGEventCreateMouseEvent(
                        std::ptr::null(),
                        K_CG_EVENT_LEFT_MOUSE_DOWN,
                        p1,
                        K_CG_MOUSE_BUTTON_LEFT,
                    );
                    if !down.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, down);
                        CFRelease(down);
                    }
                    let steps = 10;
                    for i in 1..=steps {
                        let pt = CGPoint {
                            x: (x1 + ((x2 - x1) * i) / steps) as f64,
                            y: (y1 + ((y2 - y1) * i) / steps) as f64,
                        };
                        let drag = CGEventCreateMouseEvent(
                            std::ptr::null(),
                            K_CG_EVENT_LEFT_MOUSE_DRAGGED,
                            pt,
                            K_CG_MOUSE_BUTTON_LEFT,
                        );
                        if !drag.is_null() {
                            CGEventPost(K_CG_HID_EVENT_TAP, drag);
                            CFRelease(drag);
                        }
                        thread::sleep(Duration::from_millis(16));
                    }
                    let p2 = CGPoint { x: x2 as f64, y: y2 as f64 };
                    let up = CGEventCreateMouseEvent(
                        std::ptr::null(),
                        K_CG_EVENT_LEFT_MOUSE_UP,
                        p2,
                        K_CG_MOUSE_BUTTON_LEFT,
                    );
                    if !up.is_null() {
                        CGEventPost(K_CG_HID_EVENT_TAP, up);
                        CFRelease(up);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_turn_action_labels_and_reverse_order_selection() {
        let click_focus = TurnAction::MouseClick {
            x: 500,
            y: 400,
            right: false,
        };
        let key_down = TurnAction::KeyPress {
            code: 0x28,
            scan: 0,
            label: "↓".into(),
        };
        assert_eq!(key_down.display_label(), "按键 [↓]");

        let shared = SharedRecorder {
            recent_actions: Mutex::new(VecDeque::new()),
            ignore_rect: Some((100, 200, 640, 88)),
        };
        assert!(shared.is_ignored_point(150, 240));
        assert!(!shared.is_ignored_point(50, 240));

        // User clicks PPT window to focus, then presses Down Arrow to flip slide:
        // reverse-order lookup from cutoff must pick the Down Arrow, NOT the focus click!
        let t0 = Instant::now();
        shared.record_at(click_focus, t0);
        shared.record_at(key_down.clone(), t0 + Duration::from_millis(350));
        let cutoff = t0 + Duration::from_millis(420);
        assert_eq!(
            shared.select_trigger_action(cutoff, Duration::from_secs(3)),
            Some(key_down)
        );
    }
}
