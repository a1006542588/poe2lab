//! PoE2 Lab Native Zero-GIL Win32 Low-Level Keyboard Hook Engine (poe2lab_hotkey.dll)
//!
//! 100% compliant (zero game-process injection, zero memory reading):
//! - Runs WH_KEYBOARD_LL strictly inside our own overlay process on a high-priority thread
//!   with zero Python GIL dependency (<3us execution -> immune to Windows LowLevelHooksTimeout).
//! - Highest priority in-game: WH_KEYBOARD_LL executes before RegisterHotKey and game input,
//!   and automatically re-anchors itself to the HEAD of Windows' LIFO hook chain whenever PoE2
//!   gains foreground (plus delayed post-entry & idle self-healing re-anchors to stay above
//!   WeGame / Tencent AI Assistant / other overlays).
//! - Strict game-only passthrough: when foreground is outside PoE2 & our overlay windows
//!   (Chrome, QQ, WeChat, Explorer, IDE, etc.), returns CallNextHookEx immediately so zero
//!   keys are ever hijacked outside the game.
//! - Immune to Tencent ACE ObRegisterCallbacks blocking OpenProcess: identifies PoE2 via
//!   kernel-readable GetClassNameW("POEWindowClass") + GetWindowTextW first.

#![allow(non_snake_case, non_camel_case_types, dead_code)]

use std::ffi::c_void;
use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, AtomicUsize, Ordering};
use std::sync::Mutex;
use std::thread::{self, JoinHandle};

type HWND = *mut c_void;
type HHOOK = *mut c_void;
type HINSTANCE = *mut c_void;
type HANDLE = *mut c_void;
type HWINEVENTHOOK = *mut c_void;
type BOOL = i32;
type UINT = u32;
type DWORD = u32;
type WPARAM = usize;
type LPARAM = isize;
type LRESULT = isize;

const WH_KEYBOARD_LL: i32 = 13;
const WM_KEYDOWN: UINT = 0x0100;
const WM_KEYUP: UINT = 0x0101;
const WM_SYSKEYDOWN: UINT = 0x0104;
const WM_SYSKEYUP: UINT = 0x0105;
const WM_QUIT: UINT = 0x0012;
const WM_TIMER: UINT = 0x0113;
const WM_APP: UINT = 0x8000;
const WM_APP_REANCHOR: UINT = WM_APP + 1;

const LLKHF_EXTENDED: DWORD = 0x01;
const LLKHF_LOWER_IL_INJECTED: DWORD = 0x02;
const LLKHF_INJECTED: DWORD = 0x10;
const LLKHF_ALTDOWN: DWORD = 0x20;
const LLKHF_UP: DWORD = 0x80;

const EVENT_SYSTEM_FOREGROUND: DWORD = 0x0003;
const WINEVENT_OUTOFCONTEXT: DWORD = 0x0000;
const GA_ROOT: UINT = 2;
const PROCESS_QUERY_LIMITED_INFORMATION: DWORD = 0x1000;
const THREAD_PRIORITY_HIGHEST: i32 = 2;
const WAIT_OBJECT_0: DWORD = 0;

const VK_SHIFT: i32 = 0x10;
const VK_CONTROL: i32 = 0x11;
const VK_MENU: i32 = 0x12;
const VK_LWIN: i32 = 0x5B;
const VK_RWIN: i32 = 0x5C;
const VK_LSHIFT: i32 = 0xA0;
const VK_RSHIFT: i32 = 0xA1;
const VK_LCONTROL: i32 = 0xA2;
const VK_RCONTROL: i32 = 0xA3;
const VK_LMENU: i32 = 0xA4;
const VK_RMENU: i32 = 0xA5;

const MOD_ALT: u32 = 0x0001;
const MOD_CONTROL: u32 = 0x0002;
const MOD_SHIFT: u32 = 0x0004;
const MOD_WIN: u32 = 0x0008;

const CTX_NONE: u32 = 0x00;
const CTX_GAME: u32 = 0x01;
const CTX_FLOATING_TOOL: u32 = 0x02;
const CTX_OVERLAY_UI: u32 = 0x04;

const FLAG_ALLOW_EXTRA_ALT: u32 = 0x01;
const POE2LAB_EXTRA_INFO: usize = 0x504F4532; // "POE2"

const MAX_HOTKEYS: usize = 32;
const MAX_FLOATING_HWNDS: usize = 16;
const MAX_UI_HWNDS: usize = 8;
const RING_CAP: usize = 64;
const RING_MASK: usize = RING_CAP - 1;

#[repr(C)]
struct KBDLLHOOKSTRUCT {
    vkCode: DWORD,
    scanCode: DWORD,
    flags: DWORD,
    time: DWORD,
    dwExtraInfo: usize,
}

#[repr(C)]
struct POINT {
    x: i32,
    y: i32,
}

#[repr(C)]
struct MSG {
    hwnd: HWND,
    message: UINT,
    wParam: WPARAM,
    lParam: LPARAM,
    time: DWORD,
    pt: POINT,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct HotkeyEntryC {
    pub hk_id: u32,
    pub mods: u32,
    pub vk: u32,
    pub scope_mask: u32,
    pub flags: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct HotkeyEventC {
    pub hk_id: u32,
    pub vk: u32,
    pub mods: u32,
    pub ctx: u32,
    pub fg_hwnd: usize,
    pub ts_ms: u64,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct HookStatsC {
    pub hook_alive: u32,
    pub enabled: u32,
    pub game_only: u32,
    pub current_ctx: u32,
    pub current_fg_hwnd: usize,
    pub last_game_hwnd: usize,
    pub reanchor_count: u32,
    pub last_error: u32,
    pub events_seen: u64,
    pub game_events_seen: u64,
    pub intercepted_count: u64,
}

type HOOKPROC = unsafe extern "system" fn(code: i32, wParam: WPARAM, lParam: LPARAM) -> LRESULT;
type WINEVENTPROC = unsafe extern "system" fn(
    hWinEventHook: HWINEVENTHOOK,
    event: DWORD,
    hwnd: HWND,
    idObject: i32,
    idChild: i32,
    idEventThread: DWORD,
    dwmsEventTime: DWORD,
);

#[link(name = "user32")]
extern "system" {
    fn SetWindowsHookExW(idHook: i32, lpfn: HOOKPROC, hmod: HINSTANCE, dwThreadId: DWORD) -> HHOOK;
    fn UnhookWindowsHookEx(hhk: HHOOK) -> BOOL;
    fn CallNextHookEx(hhk: HHOOK, nCode: i32, wParam: WPARAM, lParam: LPARAM) -> LRESULT;
    fn SetWinEventHook(
        eventMin: DWORD,
        eventMax: DWORD,
        hmodWinEventProc: HINSTANCE,
        pfnWinEventProc: WINEVENTPROC,
        idProcess: DWORD,
        idThread: DWORD,
        dwFlags: DWORD,
    ) -> HWINEVENTHOOK;
    fn UnhookWinEvent(hWinEventHook: HWINEVENTHOOK) -> BOOL;
    fn GetMessageW(lpMsg: *mut MSG, hWnd: HWND, wMsgFilterMin: UINT, wMsgFilterMax: UINT) -> BOOL;
    fn PeekMessageW(
        lpMsg: *mut MSG,
        hWnd: HWND,
        wMsgFilterMin: UINT,
        wMsgFilterMax: UINT,
        wRemoveMsg: UINT,
    ) -> BOOL;
    fn TranslateMessage(lpMsg: *const MSG) -> BOOL;
    fn DispatchMessageW(lpMsg: *const MSG) -> LRESULT;
    fn PostThreadMessageW(idThread: DWORD, Msg: UINT, wParam: WPARAM, lParam: LPARAM) -> BOOL;
    fn SetTimer(hWnd: HWND, nIDEvent: usize, uElapse: UINT, lpTimerFunc: *const c_void) -> usize;
    fn KillTimer(hWnd: HWND, uIDEvent: usize) -> BOOL;
    fn GetForegroundWindow() -> HWND;
    fn GetAncestor(hwnd: HWND, gaFlags: UINT) -> HWND;
    fn GetClassNameW(hWnd: HWND, lpClassName: *mut u16, nMaxCount: i32) -> i32;
    fn GetWindowTextW(hWnd: HWND, lpString: *mut u16, nMaxCount: i32) -> i32;
    fn GetWindowThreadProcessId(hWnd: HWND, lpdwProcessId: *mut DWORD) -> DWORD;
    fn GetAsyncKeyState(vKey: i32) -> i16;
}

#[link(name = "kernel32")]
extern "system" {
    fn GetCurrentThreadId() -> DWORD;
    fn GetCurrentThread() -> HANDLE;
    fn SetThreadPriority(hThread: HANDLE, nPriority: i32) -> BOOL;
    fn GetModuleHandleW(lpModuleName: *const u16) -> HINSTANCE;
    fn GetLastError() -> DWORD;
    fn GetTickCount64() -> u64;
    fn OpenProcess(dwDesiredAccess: DWORD, bInheritHandle: BOOL, dwProcessId: DWORD) -> HANDLE;
    fn CloseHandle(hObject: HANDLE) -> BOOL;
    fn QueryFullProcessImageNameW(
        hProcess: HANDLE,
        dwFlags: DWORD,
        lpExeName: *mut u16,
        lpdwSize: *mut DWORD,
    ) -> BOOL;
    fn CreateEventW(
        lpEventAttributes: *const c_void,
        bManualReset: BOOL,
        bInitialState: BOOL,
        lpName: *const u16,
    ) -> HANDLE;
    fn SetEvent(hEvent: HANDLE) -> BOOL;
    fn WaitForSingleObject(hHandle: HANDLE, dwMilliseconds: DWORD) -> DWORD;
}

// ============================================================================
// Global Lock-Free State (accessed by LowLevelKeyboardProc with ZERO mutexes!)
// ============================================================================

static DLL_HINSTANCE: AtomicUsize = AtomicUsize::new(0);
static RUNNING: AtomicBool = AtomicBool::new(false);
static ENABLED: AtomicBool = AtomicBool::new(true);
static GAME_ONLY: AtomicBool = AtomicBool::new(true);
static HOOK_ALIVE: AtomicBool = AtomicBool::new(false);

static HOOK_THREAD_ID: AtomicU32 = AtomicU32::new(0);
static LAST_ERROR: AtomicU32 = AtomicU32::new(0);
static REANCHOR_COUNT: AtomicU32 = AtomicU32::new(0);

static CURRENT_CTX: AtomicU32 = AtomicU32::new(CTX_NONE);
static CURRENT_FG_HWND: AtomicUsize = AtomicUsize::new(0);
static LAST_GAME_HWND: AtomicUsize = AtomicUsize::new(0);

static EVENTS_SEEN: AtomicU64 = AtomicU64::new(0);
static GAME_EVENTS_SEEN: AtomicU64 = AtomicU64::new(0);
static INTERCEPTED_COUNT: AtomicU64 = AtomicU64::new(0);
static LAST_KEY_ACTIVITY_MS: AtomicU64 = AtomicU64::new(0);

static HOTKEY_COUNT: AtomicUsize = AtomicUsize::new(0);
static HOTKEY_SLOTS: [AtomicU64; MAX_HOTKEYS] = [const { AtomicU64::new(0) }; MAX_HOTKEYS];

static OWN_FLOATING_COUNT: AtomicUsize = AtomicUsize::new(0);
static OWN_FLOATING_HWNDS: [AtomicUsize; MAX_FLOATING_HWNDS] =
    [const { AtomicUsize::new(0) }; MAX_FLOATING_HWNDS];

static OWN_UI_COUNT: AtomicUsize = AtomicUsize::new(0);
static OWN_UI_HWNDS: [AtomicUsize; MAX_UI_HWNDS] = [const { AtomicUsize::new(0) }; MAX_UI_HWNDS];

static SWALLOWED_VK: [AtomicBool; 256] = [const { AtomicBool::new(false) }; 256];

// Lock-free SPSC ring buffer (written only on hook thread, read only by poll_event consumer)
static RING_HEAD: AtomicUsize = AtomicUsize::new(0);
static RING_TAIL: AtomicUsize = AtomicUsize::new(0);
static mut RING_BUF: [HotkeyEventC; RING_CAP] = [HotkeyEventC {
    hk_id: 0,
    vk: 0,
    mods: 0,
    ctx: 0,
    fg_hwnd: 0,
    ts_ms: 0,
}; RING_CAP];
static EVENT_WAKE_HANDLE: AtomicUsize = AtomicUsize::new(0);

// Hook thread-only state (only touched by hook thread message loop / callbacks)
static CURRENT_HHOOK: AtomicUsize = AtomicUsize::new(0);
static LAST_TRACKED_CTX: AtomicU32 = AtomicU32::new(CTX_NONE);
static ENTER_GAME_MS: AtomicU64 = AtomicU64::new(0);
static ENTER_GAME_REANCHOR_STAGE: AtomicU32 = AtomicU32::new(0);
static LAST_REANCHOR_MS: AtomicU64 = AtomicU64::new(0);

static LIFECYCLE_LOCK: Mutex<Option<JoinHandle<()>>> = Mutex::new(None);

#[no_mangle]
pub unsafe extern "system" fn DllMain(
    hinst: HINSTANCE,
    reason: DWORD,
    _reserved: *mut c_void,
) -> BOOL {
    if reason == 1 {
        // DLL_PROCESS_ATTACH
        DLL_HINSTANCE.store(hinst as usize, Ordering::Release);
    }
    1
}

#[inline]
fn pack_slot(e: HotkeyEntryC) -> u64 {
    ((e.hk_id as u64) & 0xFFFF)
        | (((e.vk as u64) & 0xFF) << 16)
        | (((e.mods as u64) & 0xFF) << 24)
        | (((e.scope_mask as u64) & 0xFF) << 32)
        | (((e.flags as u64) & 0xFF) << 40)
}

#[inline]
fn unpack_slot(v: u64) -> (u32, u32, u32, u32, u32) {
    let hk_id = (v & 0xFFFF) as u32;
    let vk = ((v >> 16) & 0xFF) as u32;
    let mods = ((v >> 24) & 0xFF) as u32;
    let scope = ((v >> 32) & 0xFF) as u32;
    let flags = ((v >> 40) & 0xFF) as u32;
    (hk_id, vk, mods, scope, flags)
}

#[inline]
fn clear_all_swallowed() {
    for b in &SWALLOWED_VK {
        b.store(false, Ordering::Relaxed);
    }
}

#[inline]
fn any_swallowed() -> bool {
    for b in &SWALLOWED_VK {
        if b.load(Ordering::Relaxed) {
            return true;
        }
    }
    false
}

#[inline]
unsafe fn read_live_mods(ll_flags: DWORD) -> u32 {
    let mut m: u32 = 0;
    if GetAsyncKeyState(VK_LCONTROL) < 0 || GetAsyncKeyState(VK_RCONTROL) < 0 {
        m |= MOD_CONTROL;
    }
    if (ll_flags & LLKHF_ALTDOWN) != 0
        || GetAsyncKeyState(VK_LMENU) < 0
        || GetAsyncKeyState(VK_RMENU) < 0
    {
        m |= MOD_ALT;
    }
    if GetAsyncKeyState(VK_LSHIFT) < 0 || GetAsyncKeyState(VK_RSHIFT) < 0 {
        m |= MOD_SHIFT;
    }
    if GetAsyncKeyState(VK_LWIN) < 0 || GetAsyncKeyState(VK_RWIN) < 0 {
        m |= MOD_WIN;
    }
    m
}

#[inline]
fn is_modifier_vk(vk: u32) -> bool {
    matches!(
        vk as i32,
        VK_SHIFT
            | VK_CONTROL
            | VK_MENU
            | VK_LSHIFT
            | VK_RSHIFT
            | VK_LCONTROL
            | VK_RCONTROL
            | VK_LMENU
            | VK_RMENU
            | VK_LWIN
            | VK_RWIN
    )
}

#[inline]
fn utf16_to_string(buf: &[u16], len: i32) -> String {
    if len <= 0 {
        return String::new();
    }
    let n = (len as usize).min(buf.len());
    String::from_utf16_lossy(&buf[..n])
}

#[inline]
fn is_known_non_game_class(cls: &str) -> bool {
    matches!(
        cls,
        "CabinetWClass"
            | "ExploreWClass"
            | "Progman"
            | "WorkerW"
            | "Shell_TrayWnd"
            | "Shell_SecondaryTrayWnd"
            | "Chrome_WidgetWin_1"
            | "Chrome_WidgetWin_0"
            | "Chrome_WidgetWin_2"
            | "MozillaWindowClass"
            | "360se6_Frame"
            | "SeChrome_WidgetWin_1"
            | "QQBrowser_WidgetWin_1"
            | "SE_SogouExplorerFrame"
            | "IEFrame"
            | "OperaWindowClass"
            | "TXGuiFoundation"
            | "WeChatMainWndForPC"
            | "ChatWnd"
            | "Notepad"
            | "ApplicationFrameWindow"
            | "Windows.UI.Core.CoreWindow"
            | "TaskManagerWindow"
            | "ConsoleWindowClass"
            | "CASCADIA_HOSTING_WINDOW_CLASS"
    )
}

#[inline]
fn title_has_non_game_keyword(low: &str) -> bool {
    if low.is_empty() {
        return false;
    }
    low.contains("poe2 lab")
        || low.contains("poe2lab")
        || low.contains("流放实验室")
        || low.contains("市集")
        || low.contains("交易")
        || low.contains("trade")
        || low.contains("pathofexile.com")
        || low.contains("poe.game.qq.com")
        || low.contains("edge")
        || low.contains("chrome")
        || low.contains("firefox")
        || low.contains("浏览器")
        || low.contains("browser")
        || low.contains("brave")
        || low.contains("opera")
        || low.contains("vivaldi")
        || low.contains("quark")
        || low.contains("夸克")
        || low.contains("sogou")
        || low.contains("搜狗")
        || low.contains("waterfox")
        || low.contains("visual studio")
        || low.contains("bilibili")
}

#[inline]
fn is_excluded_non_game_exe(exe: &str) -> bool {
    exe.contains("poe2lab")
        || exe.contains("patcher")
        || exe.contains("launcher")
        || exe.contains("wegame")
        || exe.contains("browser")
        || exe.contains("cefclient")
        || exe.contains("webview")
        || matches!(
            exe,
            "explorer.exe"
                | "chrome.exe"
                | "msedge.exe"
                | "msedgewebview2.exe"
                | "firefox.exe"
                | "brave.exe"
                | "opera.exe"
                | "vivaldi.exe"
                | "qqbrowser.exe"
                | "360se.exe"
                | "360chrome.exe"
                | "360chromex.exe"
                | "quark.exe"
                | "sogouexplorer.exe"
                | "2345explorer.exe"
                | "ucbrowser.exe"
                | "liebao.exe"
                | "centbrowser.exe"
                | "arc.exe"
                | "waterfox.exe"
                | "qq.exe"
                | "wechat.exe"
                | "weixin.exe"
                | "code.exe"
                | "notepad.exe"
        )
}

#[inline]
fn title_has_poe2_hint(low: &str) -> bool {
    if low.is_empty() || title_has_non_game_keyword(low) {
        return false;
    }
    low.contains("path of exile 2")
        || low.contains("流放之路：降临")
        || low.contains("流放之路:降临")
        || low.contains("流放之路降临")
        || low.contains("流放之路2")
        || low.contains("流放之路 2")
        || low == "poe2"
}

#[inline]
fn is_explicit_poe1_title(low: &str) -> bool {
    low == "path of exile" || low == "流放之路"
}

unsafe fn query_process_image_lower(hwnd: HWND) -> String {
    let mut pid: DWORD = 0;
    GetWindowThreadProcessId(hwnd, &mut pid);
    if pid == 0 {
        return String::new();
    }
    let hproc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
    if hproc.is_null() {
        return String::new();
    }
    let mut buf = [0u16; 520];
    let mut sz: DWORD = buf.len() as DWORD;
    let ok = QueryFullProcessImageNameW(hproc, 0, buf.as_mut_ptr(), &mut sz);
    CloseHandle(hproc);
    if ok != 0 && sz > 0 {
        utf16_to_string(&buf, sz as i32).to_lowercase()
    } else {
        String::new()
    }
}

/// Classify a window HWND into CTX_GAME / CTX_FLOATING_TOOL / CTX_OVERLAY_UI / CTX_NONE.
/// When `allow_open_process` is false (hot path inside LL keyboard hook), strictly uses
/// zero-blocking kernel metadata (GetAncestor, GetClassNameW, GetWindowTextW).
unsafe fn classify_hwnd_internal(hwnd_raw: usize, allow_open_process: bool) -> u32 {
    if hwnd_raw == 0 {
        return CTX_NONE;
    }
    let hwnd = hwnd_raw as HWND;
    let anc = GetAncestor(hwnd, GA_ROOT);
    let root = if !anc.is_null() { anc } else { hwnd };
    let root_u = root as usize;

    let fl_cnt = OWN_FLOATING_COUNT.load(Ordering::Acquire).min(MAX_FLOATING_HWNDS);
    for i in 0..fl_cnt {
        let h = OWN_FLOATING_HWNDS[i].load(Ordering::Relaxed);
        if h != 0 && (h == hwnd_raw || h == root_u) {
            return CTX_FLOATING_TOOL;
        }
    }

    let ui_cnt = OWN_UI_COUNT.load(Ordering::Acquire).min(MAX_UI_HWNDS);
    for i in 0..ui_cnt {
        let h = OWN_UI_HWNDS[i].load(Ordering::Relaxed);
        if h != 0 && (h == hwnd_raw || h == root_u) {
            return CTX_OVERLAY_UI;
        }
    }

    let mut cls_buf = [0u16; 128];
    let cls_len = GetClassNameW(root, cls_buf.as_mut_ptr(), cls_buf.len() as i32);
    let cls = utf16_to_string(&cls_buf, cls_len);

    let mut title_buf = [0u16; 256];
    let title_len = GetWindowTextW(root, title_buf.as_mut_ptr(), title_buf.len() as i32);
    let title_low = utf16_to_string(&title_buf, title_len).trim().to_lowercase();

    // Primary path: Official PoE2 Win32 window class (both Global & Tencent CN WeGame).
    // 100% immune to Tencent ACE ObRegisterCallbacks blocking OpenProcess!
    if cls == "POEWindowClass" {
        if is_explicit_poe1_title(&title_low) {
            return CTX_NONE;
        }
        if allow_open_process {
            let proc_path = query_process_image_lower(root);
            if !proc_path.is_empty()
                && (proc_path.contains("(511)") || proc_path.contains("\\流放之路\\"))
            {
                return CTX_NONE;
            }
        }
        return CTX_GAME;
    }

    // Fast reject common shell / browser / chat classes and web-market / browser titles
    if is_known_non_game_class(&cls) || title_has_non_game_keyword(&title_low) {
        return CTX_NONE;
    }

    if allow_open_process {
        let proc_path = query_process_image_lower(root);
        if !proc_path.is_empty() {
            let exe = proc_path
                .rsplit(['\\', '/'])
                .next()
                .unwrap_or("")
                .to_string();
            if is_excluded_non_game_exe(&exe) {
                return CTX_NONE;
            }
            if exe.contains("pathofexile") || exe.starts_with("poe2") {
                if proc_path.contains("(511)") || proc_path.contains("\\流放之路\\") {
                    return CTX_NONE;
                }
                return CTX_GAME;
            }
            return CTX_NONE;
        }
    }

    // Fallback when OpenProcess was denied by kernel anti-cheat or skipped on hot path
    if title_has_poe2_hint(&title_low) {
        return CTX_GAME;
    }

    CTX_NONE
}

#[inline]
fn match_hotkey_slot(ctx: u32, mods: u32, vk: u32) -> u32 {
    if !ENABLED.load(Ordering::Relaxed) {
        return 0;
    }
    let game_only = GAME_ONLY.load(Ordering::Relaxed);
    if game_only && ctx == CTX_NONE {
        return 0;
    }
    // Never intercept Win+* system shortcuts
    if (mods & MOD_WIN) != 0 {
        return 0;
    }
    let eff_ctx = if game_only { ctx } else { CTX_GAME };
    let cnt = HOTKEY_COUNT.load(Ordering::Acquire).min(MAX_HOTKEYS);

    // Pass 1: exact modifier + VK match
    for i in 0..cnt {
        let (hk_id, svk, smods, scope, _flags) = unpack_slot(HOTKEY_SLOTS[i].load(Ordering::Relaxed));
        if hk_id != 0 && svk == vk && smods == mods && (scope & eff_ctx) != 0 {
            return hk_id;
        }
    }

    // Pass 2: allow holding Alt (inspecting item tiers in PoE2) while pressing Ctrl+D
    // Strictly require MOD_CONTROL on the target hotkey so Alt+<single key> (e.g. Alt+C) can NEVER match!
    if (mods & MOD_ALT) != 0 {
        let mods_no_alt = mods & !MOD_ALT;
        for i in 0..cnt {
            let (hk_id, svk, smods, scope, flags) =
                unpack_slot(HOTKEY_SLOTS[i].load(Ordering::Relaxed));
            if hk_id != 0
                && (flags & FLAG_ALLOW_EXTRA_ALT) != 0
                && (smods & MOD_CONTROL) != 0
                && svk == vk
                && smods == mods_no_alt
                && (scope & eff_ctx) != 0
            {
                return hk_id;
            }
        }
    }

    0
}

#[inline]
unsafe fn push_event_lockfree(evt: HotkeyEventC) {
    let head = RING_HEAD.load(Ordering::Relaxed);
    let tail = RING_TAIL.load(Ordering::Acquire);
    if head.wrapping_sub(tail) < RING_CAP {
        RING_BUF[head & RING_MASK] = evt;
        RING_HEAD.store(head.wrapping_add(1), Ordering::Release);
        let h = EVENT_WAKE_HANDLE.load(Ordering::Acquire) as HANDLE;
        if !h.is_null() {
            SetEvent(h);
        }
    }
}

unsafe extern "system" fn ll_kbd_proc(code: i32, wParam: WPARAM, lParam: LPARAM) -> LRESULT {
    if code >= 0 && lParam != 0 {
        let kbd = &*(lParam as *const KBDLLHOOKSTRUCT);

        // Immediately pass through our own SendInput or any injected synthetic keystrokes
        if (kbd.flags & (LLKHF_INJECTED | LLKHF_LOWER_IL_INJECTED)) != 0
            || kbd.dwExtraInfo == POE2LAB_EXTRA_INFO
        {
            return CallNextHookEx(null_mut(), code, wParam, lParam);
        }

        let vk = kbd.vkCode;
        if vk > 0 && vk < 256 {
            let msg = wParam as UINT;
            let is_down = msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN;
            let is_up = msg == WM_KEYUP || msg == WM_SYSKEYUP;

            EVENTS_SEEN.fetch_add(1, Ordering::Relaxed);
            let now_ms = GetTickCount64();
            LAST_KEY_ACTIVITY_MS.store(now_ms, Ordering::Relaxed);

            if is_up {
                // Never swallow KEYUP — clears repeat lock and guarantees zero stuck keys!
                SWALLOWED_VK[vk as usize].store(false, Ordering::Relaxed);
                return CallNextHookEx(null_mut(), code, wParam, lParam);
            }

            if is_down && !is_modifier_vk(vk) {
                // If this key was already swallowed on initial press, swallow auto-repeat silently
                if SWALLOWED_VK[vk as usize].load(Ordering::Relaxed) {
                    return 1;
                }

                // Zero-latency foreground check (<2us kernel read-only path if HWND changed)
                let fg = GetForegroundWindow() as usize;
                let cached_fg = CURRENT_FG_HWND.load(Ordering::Relaxed);
                let ctx = if fg != cached_fg {
                    let c = classify_hwnd_internal(fg, false);
                    CURRENT_FG_HWND.store(fg, Ordering::Relaxed);
                    CURRENT_CTX.store(c, Ordering::Relaxed);
                    if c == CTX_GAME {
                        LAST_GAME_HWND.store(fg, Ordering::Relaxed);
                    } else if c == CTX_NONE {
                        clear_all_swallowed();
                    }
                    c
                } else {
                    CURRENT_CTX.load(Ordering::Relaxed)
                };

                if ctx == CTX_GAME {
                    GAME_EVENTS_SEEN.fetch_add(1, Ordering::Relaxed);
                }

                let mods = read_live_mods(kbd.flags);
                let hk_id = match_hotkey_slot(ctx, mods, vk);
                if hk_id != 0 {
                    SWALLOWED_VK[vk as usize].store(true, Ordering::Relaxed);
                    INTERCEPTED_COUNT.fetch_add(1, Ordering::Relaxed);
                    push_event_lockfree(HotkeyEventC {
                        hk_id,
                        vk,
                        mods,
                        ctx,
                        fg_hwnd: fg,
                        ts_ms: now_ms,
                    });
                    // Swallow keystroke at HEAD of WH_KEYBOARD_LL chain:
                    // blocks WeGame / Tencent AI Assistant / RegisterHotKey / game conflict!
                    return 1;
                }
            }
        }
    }
    CallNextHookEx(null_mut(), code, wParam, lParam)
}

unsafe fn install_or_reanchor_hook(is_reanchor: bool) -> bool {
    let old = CURRENT_HHOOK.swap(0, Ordering::AcqRel) as HHOOK;
    if !old.is_null() {
        UnhookWindowsHookEx(old);
    }
    let mut hmod = DLL_HINSTANCE.load(Ordering::Acquire) as HINSTANCE;
    if hmod.is_null() {
        hmod = GetModuleHandleW(null());
    }
    let mut hhk = SetWindowsHookExW(WH_KEYBOARD_LL, ll_kbd_proc, hmod, 0);
    if hhk.is_null() && !hmod.is_null() {
        // Fallback with NULL hMod (valid for WH_KEYBOARD_LL on modern Windows)
        hhk = SetWindowsHookExW(WH_KEYBOARD_LL, ll_kbd_proc, null_mut(), 0);
    }
    if !hhk.is_null() {
        CURRENT_HHOOK.store(hhk as usize, Ordering::Release);
        HOOK_ALIVE.store(true, Ordering::Release);
        LAST_ERROR.store(0, Ordering::Release);
        LAST_REANCHOR_MS.store(GetTickCount64(), Ordering::Relaxed);
        if is_reanchor {
            REANCHOR_COUNT.fetch_add(1, Ordering::Relaxed);
        }
        true
    } else {
        let err = GetLastError();
        LAST_ERROR.store(err, Ordering::Release);
        HOOK_ALIVE.store(false, Ordering::Release);
        false
    }
}

#[inline]
unsafe fn is_safe_to_reanchor() -> bool {
    if any_swallowed() {
        return false;
    }
    if GetAsyncKeyState(VK_LCONTROL) < 0
        || GetAsyncKeyState(VK_RCONTROL) < 0
        || GetAsyncKeyState(VK_LMENU) < 0
        || GetAsyncKeyState(VK_RMENU) < 0
        || GetAsyncKeyState(VK_LSHIFT) < 0
        || GetAsyncKeyState(VK_RSHIFT) < 0
        || GetAsyncKeyState(VK_LWIN) < 0
        || GetAsyncKeyState(VK_RWIN) < 0
    {
        return false;
    }
    let now = GetTickCount64();
    let last_k = LAST_KEY_ACTIVITY_MS.load(Ordering::Relaxed);
    now.saturating_sub(last_k) >= 350
}

unsafe fn refresh_foreground_and_maybe_reanchor(fg_hint: usize) {
    let fg = if fg_hint != 0 {
        fg_hint
    } else {
        GetForegroundWindow() as usize
    };
    let prev_ctx = LAST_TRACKED_CTX.load(Ordering::Relaxed);
    let new_ctx = classify_hwnd_internal(fg, true);

    CURRENT_FG_HWND.store(fg, Ordering::Relaxed);
    CURRENT_CTX.store(new_ctx, Ordering::Relaxed);
    LAST_TRACKED_CTX.store(new_ctx, Ordering::Relaxed);

    if new_ctx == CTX_NONE && prev_ctx != CTX_NONE {
        clear_all_swallowed();
    }

    if new_ctx == CTX_GAME {
        LAST_GAME_HWND.store(fg, Ordering::Relaxed);
        let now = GetTickCount64();
        if prev_ctx != CTX_GAME {
            // Just switched into PoE2 -> immediately move our WH_KEYBOARD_LL hook to TOP of LIFO chain!
            ENTER_GAME_MS.store(now, Ordering::Relaxed);
            ENTER_GAME_REANCHOR_STAGE.store(0, Ordering::Relaxed);
            install_or_reanchor_hook(true);
        } else if !HOOK_ALIVE.load(Ordering::Relaxed) {
            install_or_reanchor_hook(true);
        } else {
            // Post-entry delayed re-anchors (+3s, +10s, +25s) beat lazy WeGame / Tencent AI Assistant hooks,
            // plus gentle 30s self-healing top-of-chain guard while idle.
            let enter_ms = ENTER_GAME_MS.load(Ordering::Relaxed);
            let elapsed_enter = now.saturating_sub(enter_ms);
            let stage = ENTER_GAME_REANCHOR_STAGE.load(Ordering::Relaxed);
            let mut want_reanchor = false;
            if stage == 0 && elapsed_enter >= 3_000 {
                ENTER_GAME_REANCHOR_STAGE.store(1, Ordering::Relaxed);
                want_reanchor = true;
            } else if stage == 1 && elapsed_enter >= 10_000 {
                ENTER_GAME_REANCHOR_STAGE.store(2, Ordering::Relaxed);
                want_reanchor = true;
            } else if stage == 2 && elapsed_enter >= 25_000 {
                ENTER_GAME_REANCHOR_STAGE.store(3, Ordering::Relaxed);
                want_reanchor = true;
            } else {
                let last_r = LAST_REANCHOR_MS.load(Ordering::Relaxed);
                if now.saturating_sub(last_r) >= 30_000 {
                    want_reanchor = true;
                }
            }
            if want_reanchor && is_safe_to_reanchor() {
                install_or_reanchor_hook(true);
            }
        }
    } else if !HOOK_ALIVE.load(Ordering::Relaxed) {
        install_or_reanchor_hook(false);
    }
}

unsafe extern "system" fn win_event_proc(
    _hWinEventHook: HWINEVENTHOOK,
    event: DWORD,
    hwnd: HWND,
    _idObject: i32,
    _idChild: i32,
    _idEventThread: DWORD,
    _dwmsEventTime: DWORD,
) {
    if event == EVENT_SYSTEM_FOREGROUND {
        refresh_foreground_and_maybe_reanchor(hwnd as usize);
    }
}

fn hook_thread_main(ready_evt: usize) {
    unsafe {
        // Elevate message pump thread priority so Windows never delays our LL hook callback
        SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);

        let tid = GetCurrentThreadId();
        HOOK_THREAD_ID.store(tid, Ordering::Release);

        // Force creation of thread message queue before signaling ready
        let mut msg: MSG = std::mem::zeroed();
        PeekMessageW(&mut msg, null_mut(), 0, 0, 0);

        refresh_foreground_and_maybe_reanchor(0);
        install_or_reanchor_hook(false);

        let winevt = SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            null_mut(),
            win_event_proc,
            0,
            0,
            WINEVENT_OUTOFCONTEXT,
        );
        let timer_id = SetTimer(null_mut(), 0, 350, null());

        if ready_evt != 0 {
            SetEvent(ready_evt as HANDLE);
        }

        while RUNNING.load(Ordering::Acquire) {
            let ret = GetMessageW(&mut msg, null_mut(), 0, 0);
            if ret <= 0 {
                break;
            }
            if msg.message == WM_TIMER {
                refresh_foreground_and_maybe_reanchor(0);
            } else if msg.message == WM_APP_REANCHOR {
                clear_all_swallowed();
                refresh_foreground_and_maybe_reanchor(0);
                install_or_reanchor_hook(true);
            }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }

        if timer_id != 0 {
            KillTimer(null_mut(), timer_id);
        }
        if !winevt.is_null() {
            UnhookWinEvent(winevt);
        }
        let hhk = CURRENT_HHOOK.swap(0, Ordering::AcqRel) as HHOOK;
        if !hhk.is_null() {
            UnhookWindowsHookEx(hhk);
        }
        HOOK_ALIVE.store(false, Ordering::Release);
        HOOK_THREAD_ID.store(0, Ordering::Release);
        LAST_TRACKED_CTX.store(CTX_NONE, Ordering::Release);
        CURRENT_CTX.store(CTX_NONE, Ordering::Release);
        CURRENT_FG_HWND.store(0, Ordering::Release);
        clear_all_swallowed();
    }
}

// ============================================================================
// Public C ABI Exports
// ============================================================================

#[no_mangle]
pub extern "C" fn poe2hk_start() -> i32 {
    let mut guard = match LIFECYCLE_LOCK.lock() {
        Ok(g) => g,
        Err(e) => e.into_inner(),
    };
    if RUNNING.load(Ordering::Acquire) && guard.is_some() {
        return if HOOK_ALIVE.load(Ordering::Acquire) { 1 } else { 0 };
    }

    unsafe {
        let old_wake = EVENT_WAKE_HANDLE.swap(0, Ordering::AcqRel) as HANDLE;
        if !old_wake.is_null() {
            CloseHandle(old_wake);
        }
        let wake = CreateEventW(null(), 0, 0, null());
        EVENT_WAKE_HANDLE.store(wake as usize, Ordering::Release);

        RING_HEAD.store(0, Ordering::Release);
        RING_TAIL.store(0, Ordering::Release);
        clear_all_swallowed();
        REANCHOR_COUNT.store(0, Ordering::Release);
        EVENTS_SEEN.store(0, Ordering::Release);
        GAME_EVENTS_SEEN.store(0, Ordering::Release);
        INTERCEPTED_COUNT.store(0, Ordering::Release);
        LAST_ERROR.store(0, Ordering::Release);
        RUNNING.store(true, Ordering::Release);

        let ready = CreateEventW(null(), 1, 0, null());
        let ready_u = ready as usize;
        let handle = thread::Builder::new()
            .name("poe2hk_ll".to_string())
            .spawn(move || hook_thread_main(ready_u))
            .ok();

        if let Some(jh) = handle {
            if !ready.is_null() {
                WaitForSingleObject(ready, 2500);
                CloseHandle(ready);
            }
            *guard = Some(jh);
            if HOOK_ALIVE.load(Ordering::Acquire) { 1 } else { 0 }
        } else {
            if !ready.is_null() {
                CloseHandle(ready);
            }
            RUNNING.store(false, Ordering::Release);
            0
        }
    }
}

#[no_mangle]
pub extern "C" fn poe2hk_stop() -> i32 {
    let mut guard = match LIFECYCLE_LOCK.lock() {
        Ok(g) => g,
        Err(e) => e.into_inner(),
    };
    RUNNING.store(false, Ordering::Release);
    let tid = HOOK_THREAD_ID.load(Ordering::Acquire);
    unsafe {
        if tid != 0 {
            PostThreadMessageW(tid, WM_QUIT, 0, 0);
        }
        let wake = EVENT_WAKE_HANDLE.load(Ordering::Acquire) as HANDLE;
        if !wake.is_null() {
            SetEvent(wake);
        }
    }
    if let Some(jh) = guard.take() {
        let _ = jh.join();
    }
    unsafe {
        let old_wake = EVENT_WAKE_HANDLE.swap(0, Ordering::AcqRel) as HANDLE;
        if !old_wake.is_null() {
            CloseHandle(old_wake);
        }
    }
    1
}

#[no_mangle]
pub extern "C" fn poe2hk_set_enabled(enabled: i32) {
    ENABLED.store(enabled != 0, Ordering::Release);
    if enabled == 0 {
        clear_all_swallowed();
    }
}

#[no_mangle]
pub extern "C" fn poe2hk_set_game_only(game_only: i32) {
    GAME_ONLY.store(game_only != 0, Ordering::Release);
}

#[no_mangle]
pub unsafe extern "C" fn poe2hk_set_hotkeys(entries: *const HotkeyEntryC, count: u32) -> i32 {
    clear_all_swallowed();
    if entries.is_null() || count == 0 {
        HOTKEY_COUNT.store(0, Ordering::Release);
        return 0;
    }
    let n = (count as usize).min(MAX_HOTKEYS);
    for i in 0..n {
        let e = *entries.add(i);
        HOTKEY_SLOTS[i].store(pack_slot(e), Ordering::Relaxed);
    }
    for i in n..MAX_HOTKEYS {
        HOTKEY_SLOTS[i].store(0, Ordering::Relaxed);
    }
    HOTKEY_COUNT.store(n, Ordering::Release);
    n as i32
}

#[no_mangle]
pub unsafe extern "C" fn poe2hk_set_own_windows(
    floating: *const usize,
    floating_count: u32,
    ui: *const usize,
    ui_count: u32,
) {
    let fn_cnt = if floating.is_null() {
        0
    } else {
        (floating_count as usize).min(MAX_FLOATING_HWNDS)
    };
    for i in 0..fn_cnt {
        OWN_FLOATING_HWNDS[i].store(*floating.add(i), Ordering::Relaxed);
    }
    for i in fn_cnt..MAX_FLOATING_HWNDS {
        OWN_FLOATING_HWNDS[i].store(0, Ordering::Relaxed);
    }
    OWN_FLOATING_COUNT.store(fn_cnt, Ordering::Release);

    let ui_cnt = if ui.is_null() {
        0
    } else {
        (ui_count as usize).min(MAX_UI_HWNDS)
    };
    for i in 0..ui_cnt {
        OWN_UI_HWNDS[i].store(*ui.add(i), Ordering::Relaxed);
    }
    for i in ui_cnt..MAX_UI_HWNDS {
        OWN_UI_HWNDS[i].store(0, Ordering::Relaxed);
    }
    OWN_UI_COUNT.store(ui_cnt, Ordering::Release);
}

#[no_mangle]
pub extern "C" fn poe2hk_reanchor() -> i32 {
    let tid = HOOK_THREAD_ID.load(Ordering::Acquire);
    if tid == 0 {
        return 0;
    }
    unsafe {
        if PostThreadMessageW(tid, WM_APP_REANCHOR, 0, 0) != 0 { 1 } else { 0 }
    }
}

#[no_mangle]
pub unsafe extern "C" fn poe2hk_poll_event(out_evt: *mut HotkeyEventC, timeout_ms: u32) -> i32 {
    if out_evt.is_null() {
        return -1;
    }
    loop {
        let tail = RING_TAIL.load(Ordering::Relaxed);
        let head = RING_HEAD.load(Ordering::Acquire);
        if tail != head {
            *out_evt = RING_BUF[tail & RING_MASK];
            RING_TAIL.store(tail.wrapping_add(1), Ordering::Release);
            return 1;
        }
        if !RUNNING.load(Ordering::Acquire) {
            return -1;
        }
        let wake = EVENT_WAKE_HANDLE.load(Ordering::Acquire) as HANDLE;
        if wake.is_null() {
            return -1;
        }
        let w = WaitForSingleObject(wake, timeout_ms);
        if w != WAIT_OBJECT_0 {
            return 0;
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn poe2hk_get_stats(out_stats: *mut HookStatsC) {
    if out_stats.is_null() {
        return;
    }
    *out_stats = HookStatsC {
        hook_alive: if HOOK_ALIVE.load(Ordering::Acquire) { 1 } else { 0 },
        enabled: if ENABLED.load(Ordering::Acquire) { 1 } else { 0 },
        game_only: if GAME_ONLY.load(Ordering::Acquire) { 1 } else { 0 },
        current_ctx: CURRENT_CTX.load(Ordering::Acquire),
        current_fg_hwnd: CURRENT_FG_HWND.load(Ordering::Acquire),
        last_game_hwnd: LAST_GAME_HWND.load(Ordering::Acquire),
        reanchor_count: REANCHOR_COUNT.load(Ordering::Acquire),
        last_error: LAST_ERROR.load(Ordering::Acquire),
        events_seen: EVENTS_SEEN.load(Ordering::Relaxed),
        game_events_seen: GAME_EVENTS_SEEN.load(Ordering::Relaxed),
        intercepted_count: INTERCEPTED_COUNT.load(Ordering::Relaxed),
    };
}

#[no_mangle]
pub unsafe extern "C" fn poe2hk_debug_classify_hwnd(hwnd: usize) -> u32 {
    classify_hwnd_internal(hwnd, true)
}

#[no_mangle]
pub extern "C" fn poe2hk_debug_simulate_match(ctx: u32, mods: u32, vk: u32) -> i32 {
    match_hotkey_slot(ctx, mods, vk) as i32
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_web_market_and_browser_titles() {
        assert!(!title_has_poe2_hint("trade - path of exile 2 - google chrome"));
        assert!(!title_has_poe2_hint("流放之路2 市集 - quark"));
        assert!(!title_has_poe2_hint("交易 - 流放之路：降临 - 360安全浏览器"));
        assert!(!title_has_poe2_hint("path of exile 2 - pathofexile.com/trade2"));
        assert!(!title_has_poe2_hint("流放之路2 - poe.game.qq.com"));
        assert!(title_has_poe2_hint("path of exile 2"));
        assert!(title_has_poe2_hint("流放之路：降临"));
    }

    #[test]
    fn excludes_all_browsers() {
        for exe in [
            "chrome.exe",
            "msedge.exe",
            "firefox.exe",
            "brave.exe",
            "opera.exe",
            "vivaldi.exe",
            "qqbrowser.exe",
            "360se.exe",
            "360chrome.exe",
            "360chromex.exe",
            "quark.exe",
            "sogouexplorer.exe",
            "2345explorer.exe",
            "ucbrowser.exe",
            "liebao.exe",
            "centbrowser.exe",
            "arc.exe",
            "waterfox.exe",
        ] {
            assert!(is_excluded_non_game_exe(exe), "expected excluded: {exe}");
        }
        assert!(!is_excluded_non_game_exe("pathofexile_x64.exe"));
        assert!(!is_excluded_non_game_exe("pathofexilesteam.exe"));
    }

    #[test]
    fn alt_c_never_triggers_price_check_or_overlay_campaign() {
        let entries = [
            HotkeyEntryC {
                hk_id: 1001,
                mods: MOD_CONTROL,
                vk: 0x44, // D
                scope_mask: CTX_GAME | CTX_FLOATING_TOOL,
                flags: FLAG_ALLOW_EXTRA_ALT,
            },
            HotkeyEntryC {
                hk_id: 1004,
                mods: MOD_ALT,
                vk: 0x43, // C
                scope_mask: CTX_GAME | CTX_FLOATING_TOOL,
                flags: 0,
            },
        ];
        unsafe {
            poe2hk_set_hotkeys(entries.as_ptr(), entries.len() as u32);
        }
        ENABLED.store(true, Ordering::Release);
        GAME_ONLY.store(true, Ordering::Release);
        // Alt+C inside game triggers campaign (1004), NEVER price check (1001)
        assert_eq!(match_hotkey_slot(CTX_GAME, MOD_ALT, 0x43), 1004);
        // Alt+C inside Alt+S market overlay / Main UI (CTX_OVERLAY_UI) passes through (0)
        assert_eq!(match_hotkey_slot(CTX_OVERLAY_UI, MOD_ALT, 0x43), 0);
        // Ctrl+D and Ctrl+Alt+D inside game trigger price check (1001)
        assert_eq!(match_hotkey_slot(CTX_GAME, MOD_CONTROL, 0x44), 1001);
        assert_eq!(match_hotkey_slot(CTX_GAME, MOD_CONTROL | MOD_ALT, 0x44), 1001);
        // Alt+D alone never triggers price check
        assert_eq!(match_hotkey_slot(CTX_GAME, MOD_ALT, 0x44), 0);
    }
}
