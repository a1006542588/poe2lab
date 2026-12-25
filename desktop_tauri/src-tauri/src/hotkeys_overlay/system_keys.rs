//! Thread-owned Windows shortcuts. The foreground HWND is a dispatch guard,
//! never the owner of another process's hotkeys.
use super::{
    parse_hotkey_combo, HotkeyEntryC, HotkeyEventC, CTX_FLOATING_TOOL, CTX_GAME, CTX_NONE,
    CTX_OVERLAY_UI, FLAG_ALLOW_EXTRA_ALT, HK_PRICE_CHECK, MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN,
};
use std::{marker::PhantomData, rc::Rc};
use windows::Win32::{
    Foundation::{
        ERROR_ACCESS_DENIED, ERROR_HOTKEY_ALREADY_REGISTERED, ERROR_HOTKEY_NOT_REGISTERED,
        WAIT_FAILED,
    },
    UI::{
        Input::KeyboardAndMouse::{
            RegisterHotKey, UnregisterHotKey, HOT_KEY_MODIFIERS, MOD_NOREPEAT,
        },
        WindowsAndMessaging::{
            GetForegroundWindow, MsgWaitForMultipleObjectsEx, PeekMessageW, MSG,
            MWMO_INPUTAVAILABLE, PM_NOREMOVE, PM_REMOVE, QS_HOTKEY, WM_HOTKEY,
        },
    },
};

#[link(name = "kernel32")]
extern "system" {
    fn GetTickCount64() -> u64;
}

fn combo(entry: HotkeyEntryC) -> String {
    let mut label = String::new();
    for (flag, name) in [
        (MOD_CONTROL, "Ctrl+"),
        (MOD_ALT, "Alt+"),
        (MOD_SHIFT, "Shift+"),
        (MOD_WIN, "Win+"),
    ] {
        if entry.mods & flag != 0 {
            label.push_str(name);
        }
    }
    match entry.vk {
        0x30..=0x39 | 0x41..=0x5a => label.push(entry.vk as u8 as char),
        0x70..=0x7b => label.push_str(&format!("F{}", entry.vk - 0x6f)),
        0x08 => label.push_str("Backspace"),
        0x09 => label.push_str("Tab"),
        0x0d => label.push_str("Enter"),
        0x1b => label.push_str("Esc"),
        0x20 => label.push_str("Space"),
        0xc0 => label.push('`'),
        0xbd => label.push('-'),
        0xbb => label.push('='),
        0xdb => label.push('['),
        0xdd => label.push(']'),
        other => label.push_str(&format!("VK_{other:02X}")),
    }
    label
}

fn register_for_scope(
    entries: &[HotkeyEntryC],
    ctx: u32,
    hwnd: usize,
    mut register: impl FnMut(HotkeyEntryC) -> Result<(), String>,
) -> (usize, Vec<String>) {
    if hwnd == 0 || !matches!(ctx, CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI) {
        return (0, vec![]);
    }
    let active: Vec<_> = entries
        .iter()
        .copied()
        .filter(|e| e.scope_mask & ctx != 0)
        .collect();
    let mut issues = vec![];
    let mut count = 0;
    let mut alias = None;
    for &entry in &active {
        let label = combo(entry);
        if parse_hotkey_combo(&label).map(|(m, k, _)| (m, k)) != Some((entry.mods, entry.vk)) {
            issues.push(format!("{label} 是无效或保留的快捷键，已跳过"));
            continue;
        }
        if active
            .iter()
            .filter(|e| (e.mods, e.vk) == (entry.mods, entry.vk))
            .count()
            > 1
        {
            let reason = format!("{label} 已分配给多个功能，已停用该组合");
            if !issues.contains(&reason) {
                issues.push(reason);
            }
            continue;
        }
        if let Err(why) = register(entry) {
            issues.push(format!("{label} 注册失败：{why}"));
            continue;
        }
        count += 1;
        if entry.hk_id == HK_PRICE_CHECK
            && entry.flags & FLAG_ALLOW_EXTRA_ALT != 0
            && entry.mods == MOD_CONTROL
            && entry.vk == b'D' as u32
        {
            alias = Some(HotkeyEntryC {
                mods: MOD_CONTROL | MOD_ALT,
                ..entry
            });
        }
    }
    // Explicit Ctrl+Alt+D always wins, even if its registration failed.
    if let Some(extra) = alias {
        if !active
            .iter()
            .any(|e| (e.mods, e.vk) == (extra.mods, extra.vk))
        {
            if let Err(why) = register(extra) {
                issues.push(format!("查价备用键 {} 注册失败：{why}", combo(extra)));
            }
        }
    }
    (count, issues)
}

struct Binding {
    id: i32,
    entry: HotkeyEntryC,
    last_tick: Option<u64>,
}

pub(super) struct SystemKeys {
    bindings: Vec<Binding>,
    next_id: i32,
    ctx: u32,
    hwnd: usize,
    since: u64,
    // RegisterHotKey(None, ...) and UnregisterHotKey(None, ...) must run
    // on the same thread, including when unwinding.
    _thread: PhantomData<Rc<()>>,
}

impl SystemKeys {
    pub(super) fn new() -> Self {
        // Ensure this worker has a message queue before registering anything.
        unsafe {
            let _ = PeekMessageW(&mut MSG::default(), None, WM_HOTKEY, WM_HOTKEY, PM_NOREMOVE);
        }
        Self {
            bindings: vec![],
            next_id: 1,
            ctx: CTX_NONE,
            hwnd: 0,
            since: 0,
            _thread: PhantomData,
        }
    }

    fn release(&mut self) -> Vec<String> {
        self.ctx = CTX_NONE;
        self.hwnd = 0;
        let mut issues = vec![];
        self.bindings.retain(|binding| {
            if let Err(error) = unsafe { UnregisterHotKey(None, binding.id) } {
                if error.code() != ERROR_HOTKEY_NOT_REGISTERED.to_hresult() {
                    issues.push(format!("{} 释放失败：{error}", combo(binding.entry)));
                    return true;
                }
            }
            false
        });
        // Discard old queued messages. Rotating IDs also protect against a
        // delayed message arriving just after the queue was drained.
        let _ = self.poll();
        issues
    }

    pub(super) fn bind(
        &mut self,
        entries: &[HotkeyEntryC],
        ctx: u32,
        hwnd: usize,
    ) -> (usize, Vec<String>) {
        let issues = self.release();
        if !issues.is_empty() {
            return (0, issues);
        }
        self.since = unsafe { GetTickCount64() };
        let result = register_for_scope(entries, ctx, hwnd, |entry| {
            let id = self.next_id;
            self.next_id = if id == 0xbfff { 1 } else { id + 1 };
            let modifiers = HOT_KEY_MODIFIERS(entry.mods | MOD_NOREPEAT.0);
            unsafe { RegisterHotKey(None, id, modifiers, entry.vk) }.map_err(|error| {
                if error.code() == ERROR_HOTKEY_ALREADY_REGISTERED.to_hresult() {
                    "组合键已被其他程序或系统占用，请更换按键".to_string()
                } else if error.code() == ERROR_ACCESS_DENIED.to_hresult() {
                    "系统拒绝注册，请更换按键".to_string()
                } else {
                    error.to_string()
                }
            })?;
            self.bindings.push(Binding {
                id,
                entry,
                last_tick: None,
            });
            Ok(())
        });
        if !self.bindings.is_empty() {
            self.ctx = ctx;
            self.hwnd = hwnd;
        }
        result
    }

    fn decode(&mut self, msg: &MSG, foreground: usize, now: u64) -> Option<HotkeyEventC> {
        if self.hwnd == 0
            || foreground != self.hwnd
            || msg.message != WM_HOTKEY
            || !msg.hwnd.0.is_null()
        {
            return None;
        }
        let binding = self
            .bindings
            .iter_mut()
            .find(|b| b.id as usize == msg.wParam.0)?;
        let entry = binding.entry;
        let packed = u32::try_from(msg.lParam.0).ok()?;
        let mods = (packed & 0xffff) & !MOD_NOREPEAT.0;
        if entry.mods != mods || entry.vk != packed >> 16 || self.ctx & entry.scope_mask == 0 {
            return None;
        }
        // MSG.time is the low 32 bits of the uptime clock and wraps every 49 days.
        let age = (now as u32).wrapping_sub(msg.time);
        let tick = now.checked_sub(u64::from(age))?;
        if age > 500 || tick < self.since || binding.last_tick.is_some_and(|prev| tick <= prev) {
            return None;
        }
        binding.last_tick = Some(tick);
        Some(HotkeyEventC {
            hk_id: entry.hk_id,
            vk: entry.vk,
            mods,
            ctx: self.ctx,
            fg_hwnd: self.hwnd,
            ts_ms: tick,
        })
    }

    pub(super) fn poll(&mut self) -> Option<HotkeyEventC> {
        let mut msg = MSG::default();
        for _ in 0..32 {
            if !unsafe { PeekMessageW(&mut msg, None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE) }.as_bool() {
                break;
            }
            let foreground = unsafe { GetForegroundWindow() }.0 as usize;
            if let Some(event) = self.decode(&msg, foreground, unsafe { GetTickCount64() }) {
                return Some(event);
            }
        }
        None
    }

    pub(super) fn wait(&self, ms: u32) {
        let ms = ms.min(30);
        if unsafe { MsgWaitForMultipleObjectsEx(None, ms, QS_HOTKEY, MWMO_INPUTAVAILABLE) }
            == WAIT_FAILED
        {
            std::thread::sleep(std::time::Duration::from_millis(u64::from(ms)));
        }
    }
}

impl Drop for SystemKeys {
    fn drop(&mut self) {
        let _ = self.release();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use windows::Win32::Foundation::{LPARAM, WPARAM};

    const PRICE: HotkeyEntryC = HotkeyEntryC {
        hk_id: HK_PRICE_CHECK,
        mods: MOD_CONTROL,
        vk: b'D' as u32,
        flags: FLAG_ALLOW_EXTRA_ALT,
        scope_mask: CTX_GAME | CTX_FLOATING_TOOL,
    };

    #[test]
    fn scope_and_alias_follow_successful_primary_only() {
        for (ctx, hwnd) in [(CTX_NONE, 7), (CTX_GAME, 0), (CTX_OVERLAY_UI, 7), (3, 7)] {
            assert_eq!(
                register_for_scope(&[PRICE], ctx, hwnd, |_| unreachable!()).0,
                0
            );
        }
        let mut calls = vec![];
        let (n, issues) = register_for_scope(&[PRICE], CTX_FLOATING_TOOL, 7, |e| {
            calls.push(combo(e));
            Ok(())
        });
        assert_eq!(calls, ["Ctrl+D", "Ctrl+Alt+D"]);
        assert_eq!(n, 1);
        assert!(issues.is_empty());
        let (n, issues) = register_for_scope(&[PRICE], CTX_GAME, 7, |e| {
            assert_eq!(e.mods, MOD_CONTROL);
            Err("占用".into())
        });
        assert_eq!(n, 0);
        assert!(issues[0].contains("Ctrl+D"));
    }

    #[test]
    fn explicit_binding_precedes_alias_and_duplicate_primaries_are_disabled() {
        let explicit = HotkeyEntryC {
            hk_id: 1003,
            mods: MOD_CONTROL | MOD_ALT,
            ..PRICE
        };
        let mut calls = vec![];
        let (n, _) = register_for_scope(&[PRICE, explicit], CTX_GAME, 7, |e| {
            calls.push(e.hk_id);
            Ok(())
        });
        assert_eq!((n, calls), (2, vec![HK_PRICE_CHECK, 1003]));
        let duplicate = HotkeyEntryC {
            hk_id: 1003,
            ..PRICE
        };
        let invalid = HotkeyEntryC { vk: 0x7b, ..PRICE };
        let (n, issues) = register_for_scope(
            &[PRICE, duplicate, invalid],
            CTX_GAME,
            7,
            |_| unreachable!(),
        );
        assert_eq!(n, 0);
        assert_eq!(issues.len(), 2);
        assert!(issues[0].contains("Ctrl+D"));
        assert!(issues[1].contains("F12"));
    }

    #[test]
    fn messages_require_current_id_chord_focus_and_fresh_timestamp() {
        let mut keys = SystemKeys::new();
        keys.ctx = CTX_GAME;
        keys.hwnd = 7;
        keys.since = u64::from(u32::MAX) - 1000;
        keys.bindings.push(Binding {
            id: 18,
            entry: PRICE,
            last_tick: None,
        });
        let now = u64::from(u32::MAX) + 4;
        let mut msg = MSG {
            message: WM_HOTKEY,
            wParam: WPARAM(17),
            lParam: LPARAM(((PRICE.vk << 16) | PRICE.mods) as isize),
            time: u32::MAX - 2,
            ..Default::default()
        };
        assert!(keys.decode(&msg, 7, now).is_none());
        msg.wParam = WPARAM(18);
        assert!(keys.decode(&msg, 8, now).is_none());
        assert!(keys.decode(&msg, 7, now + 500).is_none());
        msg.lParam.0 ^= MOD_SHIFT as isize;
        assert!(keys.decode(&msg, 7, now).is_none());
        msg.lParam.0 ^= MOD_SHIFT as isize;
        let event = keys.decode(&msg, 7, now).unwrap();
        assert_eq!(event.ts_ms, now - 6);
        assert_eq!(event.hk_id, PRICE.hk_id);
        assert!(keys.decode(&msg, 7, now).is_none());
        keys.bindings.clear(); // Synthetic ID was not registered with Windows.
    }

    #[test]
    #[ignore = "briefly registers Ctrl+Alt+Shift+F11 on a Windows desktop; no input sent"]
    fn native_registration_conflict_and_release() {
        let entry = HotkeyEntryC {
            mods: MOD_CONTROL | MOD_ALT | MOD_SHIFT,
            vk: 0x7a,
            flags: 0,
            ..PRICE
        };
        let mut owner = SystemKeys::new();
        assert_eq!(owner.bind(&[entry], CTX_GAME, 1), (1, vec![]));
        let attempt = move || SystemKeys::new().bind(&[entry], CTX_GAME, 1);
        let (n, issues) = std::thread::spawn(attempt).join().unwrap();
        assert_eq!(n, 0);
        assert!(issues[0].contains("Ctrl+Alt+Shift+F11"));
        drop(owner);
        assert_eq!(std::thread::spawn(attempt).join().unwrap(), (1, vec![]));
    }
}
