//! Native Zero-GIL Hotkey Hook Bridge (`poe2lab_hotkey.dll` via `libloading`),
//! Tauri v2 Multi-Window Overlay Manager (6 overlays), Click-Through Win32 Styling,
//! Golden-Eye-Band Popup Positioning, and Compliant Single-Action Game Command Sender.

use crate::config::{find_resource_file, ConfigStore};
use crate::main_window;
use libloading::{Library, Symbol};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, RwLock};
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

// ============================================================================
// Exact C ABI matching `overlay_desktop/hotkey_hook_rs/src/lib.rs`
// ============================================================================

pub const MOD_ALT: u32 = 0x0001;
pub const MOD_CONTROL: u32 = 0x0002;
pub const MOD_SHIFT: u32 = 0x0004;
pub const MOD_WIN: u32 = 0x0008;

pub const CTX_NONE: u32 = 0x00;
pub const CTX_GAME: u32 = 0x01;
pub const CTX_FLOATING_TOOL: u32 = 0x02;
pub const CTX_OVERLAY_UI: u32 = 0x04;

pub const FLAG_ALLOW_EXTRA_ALT: u32 = 0x01;
pub const POE2LAB_EXTRA_INFO: usize = 0x504F4532; // "POE2"

pub const HK_PRICE_CHECK: u32 = 1001;
pub const HK_COMPARE_GEAR: u32 = 1002;
pub const HK_WATCHLIST_TOGGLE: u32 = 1003; // Alt+M -> watchlist_overlay (Mode A)
pub const HK_CAMPAIGN: u32 = 1004;
pub const HK_HIDEOUT: u32 = 1005;          // F5 -> /hideout
pub const HK_RELOAD_FILTER: u32 = 1006;    // F6 -> /reloaditemfilter
pub const HK_TOGGLE_SHOW: u32 = 1007;      // F9 -> toggle main window
pub const HK_SNIP_APPRAISE: u32 = 1008;    // Alt+X
pub const HK_GROUND_SCAN: u32 = 1009;      // Alt+G
pub const HK_STASH_SCAN: u32 = 1010;       // Alt+V
pub const HK_HUD_LOCK: u32 = 1011;         // Alt+L
pub const HK_BAG_OVERLAY: u32 = 1012;      // Alt+B
pub const HK_BAG_LIST_NEXT: u32 = 1013;    // F2
pub const HK_MARKET_SEARCH: u32 = 1014;    // Alt+S -> market_overlay
pub const HK_EXPEDITION_OVERLAY: u32 = 1015; // Alt+F -> expedition_overlay
pub const HK_MAP_HUD: u32 = 1016;          // Alt+H -> hud_overlay

#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct HotkeyEntryC {
    pub hk_id: u32,
    pub mods: u32,
    pub vk: u32,
    pub scope_mask: u32,
    pub flags: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Default, Debug)]
pub struct HotkeyEventC {
    pub hk_id: u32,
    pub vk: u32,
    pub mods: u32,
    pub ctx: u32,
    pub fg_hwnd: usize,
    pub ts_ms: u64,
}

#[repr(C)]
#[derive(Clone, Copy, Default, Debug, Serialize, Deserialize)]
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

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HotkeyTriggeredPayload {
    pub action: String,
    pub hk_id: u32,
    pub vk: u32,
    pub mods: u32,
    pub ctx: u32,
    pub fg_hwnd: usize,
    pub ts_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PriceCheckRequestPayload {
    pub raw_text: String,
    pub cursor_x: i32,
    pub cursor_y: i32,
    pub source: String,
}

/// All 6 native overlay window labels managed by `hotkeys_overlay.rs`.
pub const OVERLAY_LABELS: &[&str] = &[
    "price_popup",
    "market_overlay",
    "ticker_overlay",
    "watchlist_overlay",
    "hud_overlay",
    "expedition_overlay",
];

#[derive(Debug, Clone, Copy)]
pub struct OverlaySpec {
    pub label: &'static str,
    pub title: &'static str,
    pub width: f64,
    pub height: f64,
    pub transparent: bool,
    pub decorations: bool,
    pub resizable: bool,
    pub default_click_through: bool,
    pub default_opacity: f64,
    pub is_floating_tool: bool,
}

pub fn get_overlay_spec(label: &str) -> Option<OverlaySpec> {
    match label {
        "price_popup" => Some(OverlaySpec {
            label: "price_popup",
            title: "流放实验室 · 悬浮查价 (Ctrl+D)",
            width: 472.0,
            height: 740.0,
            transparent: false,
            decorations: false,
            resizable: true,
            default_click_through: false,
            default_opacity: 0.96,
            is_floating_tool: true,
        }),
        "market_overlay" => Some(OverlaySpec {
            label: "market_overlay",
            title: "PoE2 Lab · 游戏内中文市集 (Alt+S)",
            width: 1160.0,
            height: 760.0,
            transparent: false,
            decorations: false,
            resizable: true,
            default_click_through: false,
            default_opacity: 0.96,
            is_floating_tool: false,
        }),
        "ticker_overlay" => Some(OverlaySpec {
            label: "ticker_overlay",
            title: "PoE2 Lab · 常驻物价条",
            width: 680.0,
            height: 44.0,
            transparent: true,
            decorations: false,
            resizable: false,
            default_click_through: true,
            default_opacity: 0.86,
            is_floating_tool: true,
        }),
        "watchlist_overlay" => Some(OverlaySpec {
            label: "watchlist_overlay",
            title: "PoE2 Lab · 多物品实时行情看板 (Alt+M)",
            width: 780.0,
            height: 560.0,
            transparent: true,
            decorations: false,
            resizable: true,
            default_click_through: false,
            default_opacity: 0.94,
            is_floating_tool: false,
        }),
        "hud_overlay" => Some(OverlaySpec {
            label: "hud_overlay",
            title: "PoE2 Lab · 刷图收益与开荒 HUD",
            width: 560.0,
            height: 72.0,
            transparent: true,
            decorations: false,
            resizable: true,
            default_click_through: true,
            default_opacity: 0.84,
            is_floating_tool: true,
        }),
        "expedition_overlay" => Some(OverlaySpec {
            label: "expedition_overlay",
            title: "PoE2 Lab · 炸坟最优选择与符文标注 (Alt+F)",
            width: 620.0,
            height: 440.0,
            transparent: true,
            decorations: false,
            resizable: true,
            default_click_through: false,
            default_opacity: 0.90,
            is_floating_tool: true,
        }),
        _ => None,
    }
}

// ============================================================================
// Hotkey Combo Parsing
// ============================================================================

pub fn parse_hotkey_combo(combo: &str) -> Option<(u32, u32, String)> {
    let raw = combo.trim();
    if raw.is_empty()
        || matches!(
            raw.to_lowercase().as_str(),
            "none" | "off" | "disabled" | "禁用"
        )
    {
        return None;
    }
    let mut mods = 0u32;
    let mut norm_mods: Vec<&str> = Vec::new();
    let mut vk = 0u32;
    let mut key_label = String::new();

    for part in raw.split('+').map(str::trim).filter(|p| !p.is_empty()) {
        let up = part.to_uppercase();
        match up.as_str() {
            "CTRL" | "CONTROL" => {
                if (mods & MOD_CONTROL) == 0 {
                    mods |= MOD_CONTROL;
                    norm_mods.push("Ctrl");
                }
            }
            "ALT" | "MENU" => {
                if (mods & MOD_ALT) == 0 {
                    mods |= MOD_ALT;
                    norm_mods.push("Alt");
                }
            }
            "SHIFT" => {
                if (mods & MOD_SHIFT) == 0 {
                    mods |= MOD_SHIFT;
                    norm_mods.push("Shift");
                }
            }
            "WIN" | "META" | "SUPER" => {
                if (mods & MOD_WIN) == 0 {
                    mods |= MOD_WIN;
                    norm_mods.push("Win");
                }
            }
            other => {
                vk = key_name_to_vk(other)?;
                key_label = other.to_string();
            }
        }
    }
    if vk == 0 {
        return None;
    }
    let mut parts: Vec<String> = norm_mods.into_iter().map(String::from).collect();
    parts.push(key_label);
    Some((mods, vk, parts.join("+")))
}

fn key_name_to_vk(up: &str) -> Option<u32> {
    if up.len() == 1 {
        let b = up.as_bytes()[0];
        if b.is_ascii_uppercase() || b.is_ascii_digit() {
            return Some(b as u32);
        }
    }
    if let Some(rest) = up.strip_prefix('F') {
        if let Ok(n) = rest.parse::<u32>() {
            if (1..=12).contains(&n) {
                return Some(0x6F + n);
            }
        }
    }
    match up {
        "SPACE" => Some(0x20),
        "TAB" => Some(0x09),
        "ENTER" | "RETURN" => Some(0x0D),
        "ESC" | "ESCAPE" => Some(0x1B),
        "BACKSPACE" => Some(0x08),
        "`" | "~" => Some(0xC0),
        "-" => Some(0xBD),
        "=" => Some(0xBB),
        "[" => Some(0xDB),
        "]" => Some(0xDD),
        _ => None,
    }
}

fn hk_id_to_action(hk_id: u32) -> &'static str {
    match hk_id {
        HK_PRICE_CHECK => "price_check",
        HK_COMPARE_GEAR => "compare_gear",
        HK_WATCHLIST_TOGGLE => "watchlist_toggle",
        HK_CAMPAIGN => "campaign",
        HK_HIDEOUT => "hideout",
        HK_RELOAD_FILTER => "reload_filter",
        HK_TOGGLE_SHOW => "toggle_show",
        HK_SNIP_APPRAISE => "snip_appraise",
        HK_GROUND_SCAN => "ground_scan",
        HK_STASH_SCAN => "stash_scan",
        HK_HUD_LOCK => "hud_lock",
        HK_BAG_OVERLAY => "bag_overlay",
        HK_BAG_LIST_NEXT => "bag_list_next",
        HK_MARKET_SEARCH => "market_search",
        HK_EXPEDITION_OVERLAY => "expedition_overlay",
        HK_MAP_HUD => "map_hud",
        _ => "unknown",
    }
}

fn build_hotkey_entries(hotkeys: &HashMap<String, String>) -> Vec<HotkeyEntryC> {
    let defs: &[(u32, &str, &str, u32, u32)] = &[
        (HK_PRICE_CHECK, "price_check", "Ctrl+D", CTX_GAME | CTX_FLOATING_TOOL, FLAG_ALLOW_EXTRA_ALT),
        (HK_MARKET_SEARCH, "market_search", "Alt+S", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
        (HK_WATCHLIST_TOGGLE, "watchlist_toggle", "Alt+M", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
        (HK_EXPEDITION_OVERLAY, "expedition_overlay", "Alt+F", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
        (HK_GROUND_SCAN, "ground_scan", "Alt+G", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_SNIP_APPRAISE, "snip_appraise", "Alt+X", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_MAP_HUD, "map_hud", "Alt+H", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
        (HK_COMPARE_GEAR, "compare_gear", "Alt+E", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_CAMPAIGN, "campaign", "Alt+C", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_STASH_SCAN, "stash_scan", "Alt+V", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_HUD_LOCK, "hud_lock", "Alt+L", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
        (HK_BAG_OVERLAY, "bag_overlay", "Alt+B", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
        (HK_BAG_LIST_NEXT, "bag_list_next", "F2", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_HIDEOUT, "hideout", "F5", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_RELOAD_FILTER, "reload_filter", "F6", CTX_GAME | CTX_FLOATING_TOOL, 0),
        (HK_TOGGLE_SHOW, "toggle_show", "F9", CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, 0),
    ];

    let mut out = Vec::new();
    for &(hk_id, key, default_combo, scope, flags) in defs {
        let combo = hotkeys.get(key).map(String::as_str).unwrap_or(default_combo);
        if let Some((mods, vk, _)) = parse_hotkey_combo(combo) {
            out.push(HotkeyEntryC {
                hk_id,
                mods,
                vk,
                scope_mask: scope,
                flags,
            });
        }
    }
    out
}

// ============================================================================
// Pure Math: Golden-Eye-Band Popup Positioning (Never Clips Off Bottom!)
// ============================================================================

/// Computes smart `(x, y, clamped_w, clamped_h)` for `price_popup`:
/// - Horizontally placed adjacent to cursor (right if room, else left) so item tooltip isn't covered.
/// - Vertically anchored in the upper-middle golden eye band (<=18%–28% from top) and clamped to <=84%
///   of monitor work area height so the bottom price section NEVER clips off screen!
pub fn compute_golden_eye_band_pos(
    mx: i32,
    my: i32,
    req_w: i32,
    req_h: i32,
    work_left: i32,
    work_top: i32,
    work_right: i32,
    work_bottom: i32,
) -> (i32, i32, i32, i32) {
    let work_w = (work_right - work_left).max(640);
    let work_h = (work_bottom - work_top).max(480);
    let margin = 12;
    let top_pad = 16;
    let bottom_pad = ((work_h as f64) * 0.05).round() as i32;
    let bottom_pad = bottom_pad.max(28);

    let max_w = (((work_w as f64) * 0.48) as i32).min(work_w - 32).max(400);
    let max_h = (((work_h as f64) * 0.84) as i32).min(work_h - 44).max(420);
    let w = req_w.clamp(380, max_w);
    let h = req_h.clamp(380, max_h);

    let px = if mx + 24 + w <= work_right - margin {
        mx + 24
    } else if mx - 24 - w >= work_left + margin {
        mx - 24 - w
    } else {
        (work_right - w - margin).max(work_left + margin)
    };

    let comfort_offset = (((work_h - h) as f64 * 0.28) as i32)
        .min(((work_h as f64) * 0.18) as i32)
        .max(top_pad);
    let comfort_y = work_top + comfort_offset;
    let mut py = (my - 120).max(work_top + top_pad).min(comfort_y);
    let max_py = work_bottom - h - bottom_pad;
    if max_py < work_top + top_pad {
        py = work_top + top_pad;
    } else {
        py = py.clamp(work_top + top_pad, max_py);
    }

    (px, py, w, h)
}

// ============================================================================
// Win32 Helpers (Click-Through, Opacity, Foreground PoE2 Check, SendInput)
// ============================================================================

#[cfg(windows)]
pub mod win32 {
    use super::*;
    use windows::Win32::Foundation::{HWND, POINT};
    use windows::Win32::Graphics::Gdi::{
        GetMonitorInfoW, MonitorFromPoint, MONITORINFO, MONITOR_DEFAULTTONEAREST,
    };
    use windows::Win32::UI::Input::KeyboardAndMouse::{
        GetAsyncKeyState, MapVirtualKeyW, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD,
        KEYBDINPUT, KEYBD_EVENT_FLAGS, KEYEVENTF_KEYUP, MAPVK_VK_TO_VSC, VIRTUAL_KEY,
    };
    use windows::Win32::UI::WindowsAndMessaging::{
        GetAncestor, GetClassNameW, GetCursorPos, GetForegroundWindow, GetSystemMetrics,
        GetWindowLongPtrW, GetWindowTextW, SetLayeredWindowAttributes, SetWindowLongPtrW,
        SetWindowPos, GA_ROOT, GWL_EXSTYLE, HWND_TOPMOST, LWA_ALPHA, SM_CXSCREEN, SM_CYSCREEN,
        SWP_ASYNCWINDOWPOS, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE, SWP_SHOWWINDOW, WS_EX_LAYERED,
        WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TRANSPARENT,
    };

    pub fn window_hwnd_usize(win: &WebviewWindow) -> Option<usize> {
        win.hwnd().ok().map(|h| h.0 as usize)
    }

    pub fn get_cursor_pos() -> (i32, i32) {
        let mut pt = POINT::default();
        unsafe {
            if GetCursorPos(&mut pt).is_ok() {
                return (pt.x, pt.y);
            }
        }
        (400, 300)
    }

    pub fn get_monitor_work_area(x: i32, y: i32) -> (i32, i32, i32, i32) {
        unsafe {
            let hmon = MonitorFromPoint(POINT { x, y }, MONITOR_DEFAULTTONEAREST);
            if !hmon.is_invalid() {
                let mut mi = MONITORINFO {
                    cbSize: std::mem::size_of::<MONITORINFO>() as u32,
                    ..Default::default()
                };
                if GetMonitorInfoW(hmon, &mut mi).as_bool() {
                    let r = mi.rcWork;
                    return (r.left, r.top, r.right, r.bottom);
                }
            }
            let w = GetSystemMetrics(SM_CXSCREEN).max(1280);
            let h = GetSystemMetrics(SM_CYSCREEN).max(720);
            (0, 0, w, h)
        }
    }

    /// Apply Win32 click-through (`WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`)
    /// and optional hardware alpha opacity.
    pub fn apply_overlay_exstyle(
        hwnd_raw: usize,
        click_through: bool,
        opacity: Option<f64>,
        no_activate: bool,
    ) -> bool {
        if hwnd_raw == 0 {
            return false;
        }
        let hwnd = HWND(hwnd_raw as *mut _);
        unsafe {
            let ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32;
            let mut new_ex = ex | WS_EX_LAYERED.0 | WS_EX_TOOLWINDOW.0;
            if click_through {
                new_ex |= WS_EX_TRANSPARENT.0;
            } else {
                new_ex &= !WS_EX_TRANSPARENT.0;
            }
            if no_activate {
                new_ex |= WS_EX_NOACTIVATE.0;
            } else {
                new_ex &= !WS_EX_NOACTIVATE.0;
            }
            if new_ex != ex {
                SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new_ex as isize);
            }
            if let Some(op) = opacity {
                let alpha = (op.clamp(0.25, 1.0) * 255.0).round() as u8;
                let _ = SetLayeredWindowAttributes(hwnd, windows::Win32::Foundation::COLORREF(0), alpha, LWA_ALPHA);
            }
            true
        }
    }

    pub fn position_topmost(hwnd_raw: usize, x: i32, y: i32, w: Option<i32>, h: Option<i32>, activate: bool) {
        if hwnd_raw == 0 {
            return;
        }
        let hwnd = HWND(hwnd_raw as *mut _);
        // SWP_ASYNCWINDOWPOS prevents cross-thread Win32 SendMessage deadlocks if called off the UI thread.
        let mut flags = SWP_SHOWWINDOW | SWP_ASYNCWINDOWPOS;
        if !activate {
            flags |= SWP_NOACTIVATE;
        }
        let (uw, uh) = match (w, h) {
            (Some(ww), Some(hh)) => (ww.max(100), hh.max(36)),
            _ => {
                flags |= SWP_NOSIZE;
                (0, 0)
            }
        };
        unsafe {
            let _ = SetWindowPos(hwnd, Some(HWND_TOPMOST), x, y, uw, uh, flags);
        }
    }

    pub fn set_topmost_only(hwnd_raw: usize) {
        if hwnd_raw == 0 {
            return;
        }
        let hwnd = HWND(hwnd_raw as *mut _);
        unsafe {
            let _ = SetWindowPos(
                hwnd,
                Some(HWND_TOPMOST),
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_ASYNCWINDOWPOS,
            );
        }
    }

    /// Strict check: is PoE2 (`POEWindowClass`, not PoE1) currently the foreground window?
    pub fn is_poe2_foreground() -> bool {
        unsafe {
            let fg = GetForegroundWindow();
            if fg.0.is_null() {
                return false;
            }
            let anc = GetAncestor(fg, GA_ROOT);
            let root = if !anc.0.is_null() { anc } else { fg };
            let mut cls_buf = [0u16; 128];
            let cls_len = GetClassNameW(root, &mut cls_buf);
            if cls_len <= 0 {
                return false;
            }
            let cls = String::from_utf16_lossy(&cls_buf[..cls_len as usize]);
            if cls != "POEWindowClass" {
                return false;
            }
            let mut title_buf = [0u16; 256];
            let tlen = GetWindowTextW(root, &mut title_buf);
            let title_low = if tlen > 0 {
                String::from_utf16_lossy(&title_buf[..tlen as usize]).trim().to_lowercase()
            } else {
                String::new()
            };
            // Reject PoE1
            title_low != "path of exile" && title_low != "流放之路"
        }
    }

    pub fn get_foreground_hwnd_usize() -> usize {
        unsafe { GetForegroundWindow().0 as usize }
    }

    fn send_key(vk: u16, is_up: bool) {
        unsafe {
            let scan = (MapVirtualKeyW(vk as u32, MAPVK_VK_TO_VSC) & 0xFFFF) as u16;
            let flags = if is_up { KEYEVENTF_KEYUP } else { KEYBD_EVENT_FLAGS(0) };
            let inp = INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: VIRTUAL_KEY(vk),
                        wScan: scan,
                        dwFlags: flags,
                        time: 0,
                        dwExtraInfo: POE2LAB_EXTRA_INFO,
                    },
                },
            };
            let _ = SendInput(&[inp], std::mem::size_of::<INPUT>() as i32);
        }
    }

    fn is_vk_down(vk: i32) -> bool {
        unsafe { GetAsyncKeyState(vk) < 0 }
    }

    fn release_modifiers() {
        for vk in [0xA4u16, 0xA5, 0x12, 0xA0, 0xA1, 0x10, 0xA2, 0xA3, 0x11] {
            if is_vk_down(vk as i32) {
                send_key(vk, true);
            }
        }
        std::thread::sleep(Duration::from_millis(22));
    }

    fn tap_key(vk: u16) {
        send_key(vk, false);
        std::thread::sleep(Duration::from_millis(28));
        send_key(vk, true);
    }

    fn send_chord(mod_vk: u16, key_vk: u16) {
        send_key(mod_vk, false);
        std::thread::sleep(Duration::from_millis(24));
        send_key(key_vk, false);
        std::thread::sleep(Duration::from_millis(32));
        send_key(key_vk, true);
        std::thread::sleep(Duration::from_millis(20));
        send_key(mod_vk, true);
    }

    /// Compliant single-action chat command sender (strictly PoE2 foreground only!).
    pub fn send_poe2_chat_command(cmd: &str) -> Result<String, String> {
        let clean = cmd.replace(['\r', '\n'], " ").trim().to_string();
        if clean.is_empty() || clean.len() > 160 {
            return Err("指令为空或超出长度限制".to_string());
        }
        let low = clean.to_lowercase();
        let allowed_slash = [
            "/hideout",
            "/reloaditemfilter",
            "/remaining",
            "/deaths",
            "/passives",
            "/played",
            "/oos",
            "/clear",
            "/invite ",
            "/tradewith ",
            "/kick ",
        ];
        let is_safe_slash = allowed_slash.iter().any(|p| low == *p || low.starts_with(p));
        let is_safe_whisper = clean.starts_with('@') && clean.contains(' ');
        if !is_safe_slash && !is_safe_whisper {
            return Err(format!("指令 `{clean}` 不在安全白名单内"));
        }
        if !is_poe2_foreground() {
            return Err("当前前台并非《流放之路 2》游戏窗口，已安全跳过发送".to_string());
        }

        let mut clip = arboard::Clipboard::new().map_err(|e| format!("无法访问剪贴板：{e}"))?;
        let prev = clip.get_text().ok();
        clip.set_text(clean.clone()).map_err(|e| format!("写入剪贴板失败：{e}"))?;

        release_modifiers();
        tap_key(0x0D); // Enter
        std::thread::sleep(Duration::from_millis(65));
        send_chord(0xA2, 0x56); // LControl + V
        std::thread::sleep(Duration::from_millis(55));
        tap_key(0x0D); // Enter
        std::thread::sleep(Duration::from_millis(75));

        if let Some(old) = prev {
            let _ = clip.set_text(old);
        }
        Ok(format!("已向游戏发送官方指令：{clean}"))
    }

    /// Captures hovered PoE2 item text via hardware-scancode Ctrl+C (tagged with `POE2LAB_EXTRA_INFO`).
    pub fn capture_hovered_item() -> Option<String> {
        let mut clip = arboard::Clipboard::new().ok()?;
        let prev = clip.get_text().ok();
        let sentinel = "__POE2LAB_CAPTURE_SENTINEL__";
        let _ = clip.set_text(sentinel.to_string());

        // Release Shift if held; ensure Ctrl+C fires cleanly
        for vk in [0xA0u16, 0xA1, 0x10] {
            if is_vk_down(vk as i32) {
                send_key(vk, true);
            }
        }
        std::thread::sleep(Duration::from_millis(16));
        send_chord(0xA2, 0x43); // LControl + C

        for _ in 0..8 {
            std::thread::sleep(Duration::from_millis(32));
            if let Ok(cur) = clip.get_text() {
                if !cur.is_empty() && cur != sentinel {
                    return Some(cur);
                }
            }
        }

        // Second pass with all modifiers released
        release_modifiers();
        send_chord(0xA2, 0x43);
        for _ in 0..7 {
            std::thread::sleep(Duration::from_millis(32));
            if let Ok(cur) = clip.get_text() {
                if !cur.is_empty() && cur != sentinel {
                    return Some(cur);
                }
            }
        }

        // Restore previous clipboard if nothing hovered
        if let Some(old) = prev {
            if old != sentinel {
                let _ = clip.set_text(old);
            }
        }
        None
    }
}

#[cfg(not(windows))]
pub mod win32 {
    use super::*;
    pub fn window_hwnd_usize(_win: &WebviewWindow) -> Option<usize> { None }
    pub fn get_cursor_pos() -> (i32, i32) { (400, 300) }
    pub fn get_monitor_work_area(_x: i32, _y: i32) -> (i32, i32, i32, i32) { (0, 0, 1920, 1080) }
    pub fn apply_overlay_exstyle(_h: usize, _ct: bool, _op: Option<f64>, _na: bool) -> bool { false }
    pub fn position_topmost(_h: usize, _x: i32, _y: i32, _w: Option<i32>, _h2: Option<i32>, _a: bool) {}
    pub fn set_topmost_only(_h: usize) {}
    pub fn is_poe2_foreground() -> bool { false }
    pub fn get_foreground_hwnd_usize() -> usize { 0 }
    pub fn send_poe2_chat_command(_cmd: &str) -> Result<String, String> {
        Err("仅支持 Windows 平台".to_string())
    }
    pub fn capture_hovered_item() -> Option<String> { None }
}

// ============================================================================
// Dynamic DLL Handle (`poe2lab_hotkey.dll`)
// ============================================================================

struct NativeHookDll {
    _lib: Library,
    start: unsafe extern "C" fn() -> i32,
    stop: unsafe extern "C" fn() -> i32,
    set_enabled: unsafe extern "C" fn(i32),
    set_game_only: unsafe extern "C" fn(i32),
    set_hotkeys: unsafe extern "C" fn(*const HotkeyEntryC, u32) -> i32,
    set_own_windows: unsafe extern "C" fn(*const usize, u32, *const usize, u32),
    reanchor: unsafe extern "C" fn() -> i32,
    poll_event: unsafe extern "C" fn(*mut HotkeyEventC, u32) -> i32,
    get_stats: unsafe extern "C" fn(*mut HookStatsC),
}

// SAFETY: All function pointers inside `poe2lab_hotkey.dll` operate on thread-safe lock-free atomics
// and an internal mutex-guarded lifecycle.
unsafe impl Send for NativeHookDll {}
unsafe impl Sync for NativeHookDll {}

impl NativeHookDll {
    fn load() -> Result<(Self, String), String> {
        let dll_path = find_resource_file("poe2lab_hotkey.dll")
            .ok_or_else(|| "poe2lab_hotkey.dll not found in resources".to_string())?;
        let path_str = dll_path.to_string_lossy().to_string();
        unsafe {
            let lib = Library::new(&dll_path).map_err(|e| format!("load {path_str}: {e}"))?;
            let start: Symbol<unsafe extern "C" fn() -> i32> =
                lib.get(b"poe2hk_start\0").map_err(|e| e.to_string())?;
            let stop: Symbol<unsafe extern "C" fn() -> i32> =
                lib.get(b"poe2hk_stop\0").map_err(|e| e.to_string())?;
            let set_enabled: Symbol<unsafe extern "C" fn(i32)> =
                lib.get(b"poe2hk_set_enabled\0").map_err(|e| e.to_string())?;
            let set_game_only: Symbol<unsafe extern "C" fn(i32)> =
                lib.get(b"poe2hk_set_game_only\0").map_err(|e| e.to_string())?;
            let set_hotkeys: Symbol<unsafe extern "C" fn(*const HotkeyEntryC, u32) -> i32> =
                lib.get(b"poe2hk_set_hotkeys\0").map_err(|e| e.to_string())?;
            let set_own_windows: Symbol<unsafe extern "C" fn(*const usize, u32, *const usize, u32)> =
                lib.get(b"poe2hk_set_own_windows\0").map_err(|e| e.to_string())?;
            let reanchor: Symbol<unsafe extern "C" fn() -> i32> =
                lib.get(b"poe2hk_reanchor\0").map_err(|e| e.to_string())?;
            let poll_event: Symbol<unsafe extern "C" fn(*mut HotkeyEventC, u32) -> i32> =
                lib.get(b"poe2hk_poll_event\0").map_err(|e| e.to_string())?;
            let get_stats: Symbol<unsafe extern "C" fn(*mut HookStatsC)> =
                lib.get(b"poe2hk_get_stats\0").map_err(|e| e.to_string())?;

            let handle = Self {
                start: *start,
                stop: *stop,
                set_enabled: *set_enabled,
                set_game_only: *set_game_only,
                set_hotkeys: *set_hotkeys,
                set_own_windows: *set_own_windows,
                reanchor: *reanchor,
                poll_event: *poll_event,
                get_stats: *get_stats,
                _lib: lib,
            };
            Ok((handle, path_str))
        }
    }
}

// ============================================================================
// Hotkey & Multi-Window Overlay Manager
// ============================================================================

#[derive(Clone)]
pub struct HotkeyOverlayManager {
    cfg: ConfigStore,
    dll: Arc<RwLock<Option<Arc<NativeHookDll>>>>,
    dll_path: Arc<RwLock<String>>,
    running: Arc<AtomicBool>,
    click_through_state: Arc<Mutex<HashMap<String, bool>>>,
    last_price_check: Arc<Mutex<Option<PriceCheckRequestPayload>>>,
    /// Serializes overlay creation/positioning across Tokio commands & background guards
    /// so two threads can never race creating the same WebView2 overlay window.
    overlay_op_lock: Arc<Mutex<()>>,
    /// Cached list of own window HWNDs so `is_own_window_foreground` does ZERO main-thread IPC.
    own_hwnds: Arc<RwLock<Vec<usize>>>,
}

impl HotkeyOverlayManager {
    pub fn new(cfg: ConfigStore) -> Self {
        Self {
            cfg,
            dll: Arc::new(RwLock::new(None)),
            dll_path: Arc::new(RwLock::new(String::new())),
            running: Arc::new(AtomicBool::new(false)),
            click_through_state: Arc::new(Mutex::new(HashMap::new())),
            last_price_check: Arc::new(Mutex::new(None)),
            overlay_op_lock: Arc::new(Mutex::new(())),
            own_hwnds: Arc::new(RwLock::new(Vec::new())),
        }
    }

    fn apply_exstyle_async(
        app: &AppHandle,
        hwnd: usize,
        click_through: bool,
        opacity: Option<f64>,
        no_activate: bool,
    ) {
        if hwnd == 0 {
            return;
        }
        let _ = app.run_on_main_thread(move || {
            win32::apply_overlay_exstyle(hwnd, click_through, opacity, no_activate);
        });
    }

    pub fn get_last_price_check(&self) -> Option<PriceCheckRequestPayload> {
        self.last_price_check
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .clone()
    }

    /// Initialize `poe2lab_hotkey.dll`, sync bindings from `config.json`, start event dispatcher,
    /// and start the `ticker_overlay` only-in-game foreground watcher.
    pub fn start(&self, app: AppHandle) {
        if self.running.swap(true, Ordering::AcqRel) {
            return;
        }

        // Load native hook DLL
        if let Ok((native, path)) = NativeHookDll::load() {
            let arc_dll = Arc::new(native);
            *self.dll.write().unwrap_or_else(|e| e.into_inner()) = Some(arc_dll.clone());
            *self.dll_path.write().unwrap_or_else(|e| e.into_inner()) = path;

            let c = self.cfg.get();
            let entries = build_hotkey_entries(&c.hotkeys);
            unsafe {
                (arc_dll.set_enabled)(if c.hotkeys_enabled { 1 } else { 0 });
                (arc_dll.set_game_only)(if c.hotkeys_game_only { 1 } else { 0 });
                (arc_dll.set_hotkeys)(entries.as_ptr(), entries.len() as u32);
                (arc_dll.start)();
            }
            self.sync_own_windows(&app);

            // Spawn blocking event poller thread
            let mgr = self.clone();
            let app_poll = app.clone();
            let running = self.running.clone();
            std::thread::Builder::new()
                .name("poe2-hotkey-dispatcher".to_string())
                .spawn(move || {
                    let mut evt = HotkeyEventC::default();
                    while running.load(Ordering::Acquire) {
                        let rc = unsafe { (arc_dll.poll_event)(&mut evt, 250) };
                        if rc == 1 {
                            mgr.handle_hotkey_event(&app_poll, evt);
                        } else if rc < 0 {
                            std::thread::sleep(Duration::from_millis(200));
                        }
                    }
                })
                .ok();
        }
        // Always cache main/overlay HWNDs even if DLL wasn't present
        self.sync_own_windows(&app);

        // Start lightweight foreground monitor for `ticker_overlay` only-in-game visibility
        let mgr_fg = self.clone();
        let app_fg = app.clone();
        let running_fg = self.running.clone();
        std::thread::Builder::new()
            .name("poe2-ticker-fg-guard".to_string())
            .spawn(move || {
                let mut last_shown = false;
                while running_fg.load(Ordering::Acquire) {
                    std::thread::sleep(Duration::from_millis(400));
                    let ticker = mgr_fg.cfg.get().live_price_ticker;
                    if !ticker.enabled {
                        if last_shown {
                            let _ = mgr_fg.hide_overlay(&app_fg, "ticker_overlay");
                            last_shown = false;
                        }
                        continue;
                    }
                    let should_show = if ticker.only_in_game {
                        win32::is_poe2_foreground() || mgr_fg.is_own_window_foreground(&app_fg)
                    } else {
                        true
                    };
                    if should_show && !last_shown {
                        let _ = mgr_fg.sync_ticker_from_config(&app_fg);
                        last_shown = true;
                    } else if !should_show && last_shown {
                        let _ = mgr_fg.hide_overlay(&app_fg, "ticker_overlay");
                        last_shown = false;
                    }
                }
            })
            .ok();
    }

    pub fn stop(&self) {
        self.running.store(false, Ordering::Release);
        if let Some(dll) = self.dll.read().unwrap_or_else(|e| e.into_inner()).as_ref() {
            unsafe {
                (dll.stop)();
            }
        }
    }

    pub fn reload_hotkeys(&self) -> Value {
        let c = self.cfg.get();
        let entries = build_hotkey_entries(&c.hotkeys);
        if let Some(dll) = self.dll.read().unwrap_or_else(|e| e.into_inner()).as_ref() {
            let count = unsafe {
                (dll.set_enabled)(if c.hotkeys_enabled { 1 } else { 0 });
                (dll.set_game_only)(if c.hotkeys_game_only { 1 } else { 0 });
                (dll.set_hotkeys)(entries.as_ptr(), entries.len() as u32)
            };
            return json!({
                "ok": true,
                "native_dll": true,
                "registered_count": count,
                "enabled": c.hotkeys_enabled,
                "game_only": c.hotkeys_game_only
            });
        }
        json!({
            "ok": false,
            "native_dll": false,
            "error": "poe2lab_hotkey.dll 未加载"
        })
    }

    pub fn reanchor_hook(&self) -> bool {
        if let Some(dll) = self.dll.read().unwrap_or_else(|e| e.into_inner()).as_ref() {
            return unsafe { (dll.reanchor)() != 0 };
        }
        false
    }

    pub fn get_hook_stats(&self) -> Value {
        let mut stats = HookStatsC::default();
        let loaded = if let Some(dll) = self.dll.read().unwrap_or_else(|e| e.into_inner()).as_ref() {
            unsafe {
                (dll.get_stats)(&mut stats);
            }
            true
        } else {
            false
        };
        json!({
            "ok": true,
            "dll_loaded": loaded,
            "dll_path": self.dll_path.read().unwrap_or_else(|e| e.into_inner()).clone(),
            "stats": stats
        })
    }

    /// Registers all active Tauri window HWNDs with `poe2lab_hotkey.dll` so the LL hook distinguishes
    /// floating tool overlays (`CTX_FLOATING_TOOL`) from main/market UI windows (`CTX_OVERLAY_UI`).
    pub fn sync_own_windows(&self, app: &AppHandle) {
        let mut floating: Vec<usize> = Vec::new();
        let mut ui: Vec<usize> = Vec::new();
        let mut all_hwnds: Vec<usize> = Vec::new();

        if let Some(main_win) = app.get_webview_window("main") {
            if let Some(h) = win32::window_hwnd_usize(&main_win) {
                ui.push(h);
                all_hwnds.push(h);
            }
        }
        for &lbl in OVERLAY_LABELS {
            if let Some(win) = app.get_webview_window(lbl) {
                if let Some(h) = win32::window_hwnd_usize(&win) {
                    all_hwnds.push(h);
                    let is_float = get_overlay_spec(lbl).map(|s| s.is_floating_tool).unwrap_or(true);
                    if is_float {
                        floating.push(h);
                    } else {
                        ui.push(h);
                    }
                }
            }
        }
        *self.own_hwnds.write().unwrap_or_else(|e| e.into_inner()) = all_hwnds;

        if let Some(dll) = self.dll.read().unwrap_or_else(|e| e.into_inner()).clone() {
            unsafe {
                (dll.set_own_windows)(
                    floating.as_ptr(),
                    floating.len() as u32,
                    ui.as_ptr(),
                    ui.len() as u32,
                );
            }
        }
    }

    fn is_own_window_foreground(&self, _app: &AppHandle) -> bool {
        let fg = win32::get_foreground_hwnd_usize();
        if fg == 0 {
            return false;
        }
        self.own_hwnds
            .read()
            .unwrap_or_else(|e| e.into_inner())
            .contains(&fg)
    }

    fn handle_hotkey_event(&self, app: &AppHandle, evt: HotkeyEventC) {
        let action = hk_id_to_action(evt.hk_id).to_string();
        let _ = app.emit(
            "hotkey-triggered",
            HotkeyTriggeredPayload {
                action: action.clone(),
                hk_id: evt.hk_id,
                vk: evt.vk,
                mods: evt.mods,
                ctx: evt.ctx,
                fg_hwnd: evt.fg_hwnd,
                ts_ms: evt.ts_ms,
            },
        );

        match evt.hk_id {
            HK_HIDEOUT => {
                let _ = win32::send_poe2_chat_command("/hideout");
            }
            HK_RELOAD_FILTER => {
                let _ = win32::send_poe2_chat_command("/reloaditemfilter");
            }
            HK_TOGGLE_SHOW => {
                if let Err(error) = main_window::toggle(app) {
                    eprintln!("切换主窗口失败：{error}");
                }
            }
            HK_MARKET_SEARCH => {
                let _ = self.toggle_overlay(app, "market_overlay");
            }
            HK_WATCHLIST_TOGGLE => {
                let _ = self.toggle_overlay(app, "watchlist_overlay");
            }
            HK_MAP_HUD => {
                let _ = self.toggle_overlay(app, "hud_overlay");
            }
            HK_EXPEDITION_OVERLAY => {
                let _ = self.toggle_overlay(app, "expedition_overlay");
            }
            HK_HUD_LOCK => {
                let next_locked = !self.cfg.get().hud_locked;
                let _ = self.cfg.update_fn(|c| c.hud_locked = next_locked);
                let _ = self.set_overlay_click_through(app, "hud_overlay", next_locked, None);
                let _ = app.emit("hud-lock-changed", json!({ "locked": next_locked }));
            }
            HK_PRICE_CHECK => {
                let (cx, cy) = win32::get_cursor_pos();
                if let Some(raw_text) = win32::capture_hovered_item() {
                    let was_existing = app.get_webview_window("price_popup").is_some();
                    let payload = PriceCheckRequestPayload {
                        raw_text,
                        cursor_x: cx,
                        cursor_y: cy,
                        source: "hotkey_ctrl_d".to_string(),
                    };
                    *self
                        .last_price_check
                        .lock()
                        .unwrap_or_else(|e| e.into_inner()) = Some(payload.clone());
                    let _ = self.show_price_popup_near_cursor(app, Some(cx), Some(cy));
                    let _ = app.emit("price-check-request", &payload);
                    if !was_existing {
                        let app_retry = app.clone();
                        let payload_retry = payload;
                        std::thread::spawn(move || {
                            std::thread::sleep(Duration::from_millis(450));
                            let _ = app_retry.emit("price-check-request", &payload_retry);
                        });
                    }
                }
            }
            _ => {}
        }
    }

    // ------------------------------------------------------------------------
    // Multi-Window Overlay Lifecycle (6 Overlays)
    // ------------------------------------------------------------------------

    pub fn ensure_overlay_window(&self, app: &AppHandle, label: &str) -> Result<WebviewWindow, String> {
        let spec = get_overlay_spec(label)
            .ok_or_else(|| format!("Unknown overlay window label: {label}"))?;
        let _guard = self
            .overlay_op_lock
            .lock()
            .unwrap_or_else(|e| e.into_inner());
        if let Some(existing) = app.get_webview_window(label) {
            return Ok(existing);
        }
        let url = WebviewUrl::App(format!("index.html?window={label}").into());
        let win = WebviewWindowBuilder::new(app, label, url)
            .title(spec.title)
            .inner_size(spec.width, spec.height)
            .transparent(spec.transparent)
            .decorations(spec.decorations)
            .resizable(spec.resizable)
            .always_on_top(true)
            .skip_taskbar(true)
            .visible(false)
            .build()
            .map_err(|e| format!("create overlay `{label}` failed: {e}"))?;

        if let Some(hwnd) = win32::window_hwnd_usize(&win) {
            Self::apply_exstyle_async(
                app,
                hwnd,
                spec.default_click_through,
                Some(spec.default_opacity),
                spec.default_click_through,
            );
        }
        self.click_through_state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .insert(label.to_string(), spec.default_click_through);
        self.sync_own_windows(app);
        Ok(win)
    }

    pub fn show_overlay(&self, app: &AppHandle, label: &str, focus: bool) -> Result<Value, String> {
        if label == "main" {
            main_window::show(app, focus)?;
            return Ok(json!({ "ok": true, "label": label, "visible": true }));
        }
        let win = self.ensure_overlay_window(app, label)?;
        let _ = win.show();
        if let Some(hwnd) = win32::window_hwnd_usize(&win) {
            win32::set_topmost_only(hwnd);
        }
        if focus {
            let _ = win.set_focus();
        }
        self.sync_own_windows(app);
        Ok(json!({ "ok": true, "label": label, "visible": true }))
    }

    pub fn hide_overlay(&self, app: &AppHandle, label: &str) -> Result<Value, String> {
        if label == "main" {
            main_window::hide(app)?;
        } else if let Some(win) = app.get_webview_window(label) {
            let _ = win.hide();
        }
        Ok(json!({ "ok": true, "label": label, "visible": false }))
    }

    pub fn toggle_overlay(&self, app: &AppHandle, label: &str) -> Result<Value, String> {
        if label == "main" {
            let visible = main_window::toggle(app)?;
            return Ok(json!({ "ok": true, "label": label, "visible": visible }));
        }
        if let Some(win) = app.get_webview_window(label) {
            if win.is_visible().unwrap_or(false) {
                return self.hide_overlay(app, label);
            }
        }
        let spec = get_overlay_spec(label);
        let should_focus = spec.map(|s| !s.default_click_through).unwrap_or(true);
        self.show_overlay(app, label, should_focus)
    }

    pub fn set_overlay_click_through(
        &self,
        app: &AppHandle,
        label: &str,
        click_through: bool,
        opacity: Option<f64>,
    ) -> Result<Value, String> {
        let win = self.ensure_overlay_window(app, label)?;
        let _ = win.set_ignore_cursor_events(click_through);
        if let Some(hwnd) = win32::window_hwnd_usize(&win) {
            Self::apply_exstyle_async(app, hwnd, click_through, opacity, click_through);
        }
        self.click_through_state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .insert(label.to_string(), click_through);
        Ok(json!({
            "ok": true,
            "label": label,
            "click_through": click_through,
            "opacity": opacity
        }))
    }

    pub fn position_overlay(
        &self,
        app: &AppHandle,
        label: &str,
        x: i32,
        y: i32,
        width: Option<i32>,
        height: Option<i32>,
        opacity: Option<f64>,
        click_through: Option<bool>,
    ) -> Result<Value, String> {
        let win = self.ensure_overlay_window(app, label)?;
        if let Some(ct) = click_through {
            let _ = win.set_ignore_cursor_events(ct);
            self.click_through_state
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .insert(label.to_string(), ct);
        }
        if let Some(hwnd) = win32::window_hwnd_usize(&win) {
            let ct = click_through.unwrap_or_else(|| {
                *self
                    .click_through_state
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .get(label)
                    .unwrap_or(&false)
            });
            let _ = app.run_on_main_thread(move || {
                win32::apply_overlay_exstyle(hwnd, ct, opacity, ct);
                win32::position_topmost(hwnd, x, y, width, height, !ct);
            });
        }
        let _ = win.show();
        Ok(json!({ "ok": true, "label": label, "x": x, "y": y }))
    }

    /// Shows `price_popup` in the golden-eye-band near `(cursor_x, cursor_y)` so it never clips off bottom.
    pub fn show_price_popup_near_cursor(
        &self,
        app: &AppHandle,
        cursor_x: Option<i32>,
        cursor_y: Option<i32>,
    ) -> Result<Value, String> {
        let (mx, my) = match (cursor_x, cursor_y) {
            (Some(x), Some(y)) => (x, y),
            _ => win32::get_cursor_pos(),
        };
        let (wl, wt, wr, wb) = win32::get_monitor_work_area(mx, my);
        let (px, py, pw, ph) = compute_golden_eye_band_pos(mx, my, 520, 640, wl, wt, wr, wb);
        let opacity = self.cfg.get().popup_opacity;
        self.position_overlay(
            app,
            "price_popup",
            px,
            py,
            Some(pw),
            Some(ph),
            Some(opacity),
            Some(false),
        )?;
        Ok(json!({ "ok": true, "x": px, "y": py, "width": pw, "height": ph }))
    }

    /// Applies `config.live_price_ticker` settings (position, orientation, opacity, click-through) to `ticker_overlay`.
    pub fn sync_ticker_from_config(&self, app: &AppHandle) -> Result<Value, String> {
        let t = self.cfg.get().live_price_ticker;
        if !t.enabled {
            return self.hide_overlay(app, "ticker_overlay");
        }
        // Respect `only_in_game`: if neither PoE2 nor our own window is foreground, keep hidden
        // instead of creating/flashing a WebView2 overlay in the background.
        if t.only_in_game && !win32::is_poe2_foreground() && !self.is_own_window_foreground(app) {
            return self.hide_overlay(app, "ticker_overlay");
        }
        let (base_w, base_h) = if t.orientation == "vertical" {
            (220.0 * t.scale, (48.0 + t.pinned_items.len() as f64 * 34.0).clamp(120.0, 560.0) * t.scale)
        } else {
            ((120.0 + t.pinned_items.len() as f64 * 116.0).clamp(320.0, 1280.0) * t.scale, 44.0 * t.scale)
        };
        self.position_overlay(
            app,
            "ticker_overlay",
            t.x,
            t.y,
            Some(base_w.round() as i32),
            Some(base_h.round() as i32),
            Some(t.opacity),
            Some(t.click_through),
        )
    }

    pub fn send_game_command(&self, command: &str) -> Result<Value, String> {
        match win32::send_poe2_chat_command(command) {
            Ok(msg) => Ok(json!({ "ok": true, "message": msg })),
            Err(err) => Ok(json!({ "ok": false, "error": err })),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_standard_hotkey_combos() {
        assert_eq!(parse_hotkey_combo("Ctrl+D"), Some((MOD_CONTROL, 0x44, "Ctrl+D".to_string())));
        assert_eq!(parse_hotkey_combo("Alt+S"), Some((MOD_ALT, 0x53, "Alt+S".to_string())));
        assert_eq!(parse_hotkey_combo("Alt+M"), Some((MOD_ALT, 0x4D, "Alt+M".to_string())));
        assert_eq!(parse_hotkey_combo("Alt+F"), Some((MOD_ALT, 0x46, "Alt+F".to_string())));
        assert_eq!(parse_hotkey_combo("Alt+G"), Some((MOD_ALT, 0x47, "Alt+G".to_string())));
        assert_eq!(parse_hotkey_combo("Alt+X"), Some((MOD_ALT, 0x58, "Alt+X".to_string())));
        assert_eq!(parse_hotkey_combo("F5"), Some((0, 0x74, "F5".to_string())));
        assert_eq!(parse_hotkey_combo("F6"), Some((0, 0x75, "F6".to_string())));
        assert_eq!(parse_hotkey_combo("F9"), Some((0, 0x78, "F9".to_string())));
        assert_eq!(parse_hotkey_combo("off"), None);
    }

    #[test]
    fn golden_eye_band_never_clips_bottom_even_near_bottom_right_inventory() {
        // Cursor at bottom-right inventory corner on a 1920x1040 work area
        let (px, py, pw, ph) = compute_golden_eye_band_pos(1850, 990, 520, 680, 0, 0, 1920, 1040);
        // Must flip to left of cursor so it doesn't overflow right edge
        assert!(px + pw <= 1920 - 12);
        assert!(px < 1850);
        // Must stay in golden eye band and never clip bottom edge
        assert!(py >= 16);
        assert!(py + ph <= 1040 - 28);
        assert!(py <= 220);
    }

    #[test]
    fn all_six_overlay_specs_are_defined() {
        assert_eq!(OVERLAY_LABELS.len(), 6);
        for &lbl in OVERLAY_LABELS {
            assert!(get_overlay_spec(lbl).is_some(), "missing spec for {lbl}");
        }
    }
}
