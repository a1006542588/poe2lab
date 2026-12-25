//! One owner for both input backends. Never run the low-level handler alongside
//! RegisterHotKey. Keep WebView creation, clipboard waits and IPC off the pump.
use super::*;
use crate::config::AppConfig;
use std::sync::atomic::{AtomicU32, AtomicU64, AtomicUsize};
use std::sync::mpsc::{sync_channel, SyncSender};
use std::thread::JoinHandle;
use std::time::Instant;

#[derive(Default)]
struct Status {
    running: bool,
    active: bool,
    registered: usize,
    last_game_count: Option<usize>,
    game_higher: Option<bool>,
    conflicts: Vec<String>,
    triggered: u64,
    last_error: String,
    last_action: String,
}

#[derive(Default)]
pub(super) struct State {
    status: Mutex<Status>,
    version: AtomicU64,
    pump: Mutex<Option<JoinHandle<()>>>,
    pub(super) last_auto: AtomicU32,
    pub(super) editor: AtomicUsize,
}

fn system_mode(c: &AppConfig) -> bool {
    c.realm == "cn" && c.cn_system_hotkeys && c.hotkeys_game_only
}

fn on_copy(c: &AppConfig) -> Option<u32> {
    if c.realm != "cn" || !c.hotkeys_enabled || !c.hotkeys_game_only {
        return None;
    }
    match c.cn_copy_action.as_str() {
        "price" => Some(HK_PRICE_CHECK),
        "farm" => Some(HK_STASH_SCAN),
        _ => None,
    }
}

fn game_action(id: u32) -> bool {
    matches!(
        id,
        HK_PRICE_CHECK | HK_STASH_SCAN | HK_HIDEOUT | HK_RELOAD_FILTER
    )
}

// The legacy DLL treats every window as a game in global mode. Only expose
// UI actions to that mode, switching back to its own scope checks BEFORE
// making game-only actions available. Never consume a shortcut being edited.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum DllScope {
    Scoped,
    GlobalUi,
    Editing,
}

impl DllScope {
    fn for_window(game_only: bool, ctx: u32, editing: bool) -> Self {
        if editing {
            Self::Editing
        } else if game_only || ctx == CTX_GAME {
            Self::Scoped
        } else {
            Self::GlobalUi
        }
    }

    fn bindings(self, entries: &[HotkeyEntryC]) -> Vec<HotkeyEntryC> {
        match self {
            Self::Editing => vec![],
            Self::Scoped => entries.to_vec(),
            Self::GlobalUi => entries
                .iter()
                .copied()
                .filter(|e| !game_action(e.hk_id))
                .collect(),
        }
    }
}

fn action_label(id: u32) -> &'static str {
    match id {
        HK_PRICE_CHECK => "悬停查价",
        HK_STASH_SCAN => "刷图记账",
        HK_HIDEOUT => "回藏身处",
        HK_RELOAD_FILTER => "重载过滤器",
        HK_TOGGLE_SHOW => "主控台",
        HK_MARKET_SEARCH => "中文市集",
        HK_WATCHLIST_TOGGLE => "物价看板",
        HK_MAP_HUD => "刷图浮层",
        HK_EXPEDITION_OVERLAY => "炸坟浮层",
        HK_HUD_LOCK => "浮层锁定",
        _ => "未知功能",
    }
}

impl State {
    fn status(&self) -> std::sync::MutexGuard<'_, Status> {
        self.status.lock().unwrap_or_else(|e| e.into_inner())
    }
    pub(super) fn reload(&self) {
        self.version.fetch_add(1, Ordering::AcqRel);
    }
    pub(super) fn stop(&self) {
        if let Some(thread) = self.pump.lock().unwrap_or_else(|e| e.into_inner()).take() {
            let _ = thread.join();
        }
    }
    pub(super) fn error(&self, message: &str) {
        self.status().last_error = message.into();
    }
    pub(super) fn report(&self, c: &AppConfig, mut value: Value) -> Value {
        let s = self.status();
        let system = system_mode(c);
        let ok = !c.hotkeys_enabled || (s.running && (system || value["stats"]["hook_alive"] == 1));
        value["ok"] = json!(ok);
        value["enabled"] = json!(c.hotkeys_enabled);
        value["system_mode"] = json!(system);
        value["system_running"] = json!(system && c.hotkeys_enabled && s.running);
        value["system_active"] = json!(system && s.active);
        value["system_registered"] = json!(s.registered);
        value["last_game_count"] = json!(s.last_game_count);
        value["game_higher"] = json!(s.game_higher);
        value["system_conflicts"] = json!(s.conflicts);
        value["system_triggered"] = json!(s.triggered);
        value["last_error"] = json!(s.last_error);
        value["last_action"] = json!(s.last_action);
        value
    }
}

struct Action {
    version: u64,
    event: HotkeyEventC,
    sequence: Option<u32>,
    created: Instant,
}

impl HotkeyOverlayManager {
    fn context(&self, hwnd: usize) -> u32 {
        if hwnd == 0 {
            return CTX_NONE;
        }
        if let Some(ctx) = self
            .own_hwnds
            .read()
            .unwrap_or_else(|e| e.into_inner())
            .get(&hwnd)
        {
            return *ctx;
        }
        if foreground::game_window() == Some(hwnd) {
            CTX_GAME
        } else {
            CTX_NONE
        }
    }

    pub(super) fn start_input(&self, app: AppHandle) {
        let (tx, rx) = sync_channel::<Action>(16);
        let dispatch = self.clone();
        let worker = std::thread::Builder::new()
            .name("poe2-hotkey-action".into())
            .spawn(move || {
                while let Ok(action) = rx.recv() {
                    if !dispatch.running.load(Ordering::Acquire) {
                        break;
                    }
                    if action.version != dispatch.route.version.load(Ordering::Acquire)
                        || action.created.elapsed() > Duration::from_secs(1)
                    {
                        continue;
                    }
                    let evt = action.event;
                    if evt.fg_hwnd == 0
                        || evt.fg_hwnd == dispatch.route.editor.load(Ordering::Acquire)
                        || evt.fg_hwnd != win32::get_foreground_hwnd_usize()
                    {
                        continue;
                    }
                    let cfg = dispatch.cfg.get();
                    if !cfg.hotkeys_enabled {
                        continue;
                    }
                    let ctx = dispatch.context(evt.fg_hwnd);
                    if (cfg.hotkeys_game_only && (ctx == CTX_NONE || ctx != evt.ctx))
                        || (game_action(evt.hk_id) && ctx != CTX_GAME)
                    {
                        continue;
                    }
                    #[cfg(windows)]
                    if let Some(sequence) = action.sequence {
                        if on_copy(&cfg) != Some(evt.hk_id) {
                            continue;
                        }
                        if let Some(item) =
                            item_copy::copied(evt.fg_hwnd, sequence, &dispatch.route.last_auto)
                        {
                            if dispatch.route.version.load(Ordering::Acquire) != action.version {
                                continue;
                            }
                            dispatch.route.status().last_action =
                                format!("游戏复制 · {}", action_label(evt.hk_id));
                            dispatch.show_capture(
                                &app,
                                evt.hk_id,
                                win32::get_cursor_pos(),
                                Ok(item),
                            );
                        }
                        continue;
                    }
                    {
                        let mut s = dispatch.route.status();
                        if system_mode(&cfg) {
                            s.triggered += 1;
                        }
                        s.last_action = action_label(evt.hk_id).into();
                        s.last_error.clear();
                    }
                    dispatch.handle_hotkey_event(&app, evt);
                }
            });
        if worker.is_err() {
            self.route.error("快捷键处理线程启动失败，请重启工具。");
            return;
        }
        let pump = self.clone();
        let handle = std::thread::Builder::new()
            .name("poe2-hotkey-owner".into())
            .spawn(move || pump.pump(tx));
        match handle {
            Ok(h) => *self.route.pump.lock().unwrap_or_else(|e| e.into_inner()) = Some(h),
            Err(_) => self.route.error("快捷键接收线程启动失败，请重启工具。"),
        }
    }

    fn pump(&self, tx: SyncSender<Action>) {
        let dll = self.dll.read().unwrap_or_else(|e| e.into_inner()).clone();
        let mut using_dll = false;
        let mut version = u64::MAX;
        let mut enabled = false;
        let mut system = false;
        let mut game_only = true;
        let mut dll_scope = None;
        let mut entries = Vec::new();
        let mut copy = None;
        #[cfg(windows)]
        let mut keys = system_keys::SystemKeys::new();
        #[cfg(windows)]
        let mut observer = item_copy::Observer::default();
        let mut last = (0, CTX_NONE);
        self.route.status().running = true;
        while self.running.load(Ordering::Acquire) {
            let revision = self.route.version.load(Ordering::Acquire);
            if version != revision {
                version = revision;
                let c = self.cfg.get();
                enabled = c.hotkeys_enabled;
                game_only = c.hotkeys_game_only;
                dll_scope = None;
                system = system_mode(&c);
                copy = on_copy(&c);
                entries = build_hotkey_entries(&c.hotkeys);
                if using_dll {
                    if let Some(dll) = &dll {
                        unsafe {
                            (dll.set_enabled)(0);
                            (dll.stop)();
                        }
                    }
                    using_dll = false;
                }
                #[cfg(windows)]
                {
                    keys.bind(&[], CTX_NONE, 0);
                    observer = item_copy::Observer::default();
                }
                last = (0, CTX_NONE);
                {
                    let mut s = self.route.status();
                    s.active = false;
                    s.registered = 0;
                    s.last_game_count = None;
                    s.game_higher = None;
                    s.conflicts.clear();
                    s.last_error.clear();
                    s.last_action.clear();
                }
                if enabled && !system {
                    if let Some(dll) = &dll {
                        let started = unsafe {
                            (dll.set_game_only)(1);
                            (dll.set_hotkeys)(std::ptr::null(), 0);
                            (dll.set_enabled)(1);
                            (dll.start)() != 0
                        };
                        using_dll = true;
                        if !started {
                            self.route.error("原生热键初始化失败，请重载热键。");
                        }
                    } else {
                        self.route.error("原生热键组件加载失败，请完整解压体验包。");
                    }
                }
            }
            let queue = |event, sequence| {
                if tx
                    .try_send(Action {
                        version,
                        event,
                        sequence,
                        created: Instant::now(),
                    })
                    .is_err()
                {
                    self.route.error("快捷键处理繁忙，请稍后重试。");
                }
            };
            if !enabled {
                std::thread::sleep(Duration::from_millis(60));
                continue;
            }
            let hwnd = win32::get_foreground_hwnd_usize();
            let editing = hwnd != 0 && hwnd == self.route.editor.load(Ordering::Acquire);
            let ctx = if editing || (!system && copy.is_none() && game_only) {
                CTX_NONE
            } else {
                self.context(hwnd)
            };
            #[cfg(windows)]
            if system || copy.is_some() {
                if system && last != (hwnd, ctx) {
                    let (count, conflicts) = keys.bind(&entries, ctx, hwnd);
                    let higher = if ctx == CTX_GAME {
                        foreground::higher_integrity(hwnd)
                    } else {
                        None
                    };
                    let mut s = self.route.status();
                    s.active = ctx == CTX_GAME;
                    s.registered = if s.active { count } else { 0 };
                    if s.active {
                        s.last_game_count = Some(count);
                        s.game_higher = higher;
                        s.conflicts = conflicts;
                    }
                    last = (hwnd, ctx);
                }
                if system {
                    while let Some(evt) = keys.poll() {
                        queue(evt, None);
                    }
                }
                if let Some(hk_id) = copy {
                    let game =
                        (ctx == CTX_GAME && foreground::cn_copy_window(hwnd)).then_some(hwnd);
                    if let Some(seq) =
                        observer.observe(game, game.map_or(0, |_| item_copy::sequence()))
                    {
                        queue(
                            HotkeyEventC {
                                hk_id,
                                ctx,
                                fg_hwnd: hwnd,
                                ..Default::default()
                            },
                            Some(seq),
                        );
                    }
                }
                if system {
                    keys.wait(if ctx == CTX_NONE { 45 } else { 16 });
                    continue;
                }
            }
            if let Some(dll) = dll.as_ref().filter(|_| using_dll) {
                let scope = DllScope::for_window(game_only, ctx, editing);
                if dll_scope != Some(scope) {
                    let visible = scope.bindings(&entries);
                    unsafe {
                        (dll.set_game_only)(1);
                        (dll.set_hotkeys)(visible.as_ptr(), visible.len() as u32);
                        if scope == DllScope::GlobalUi {
                            (dll.set_game_only)(0);
                        }
                    }
                    dll_scope = Some(scope);
                }
                let mut evt = HotkeyEventC::default();
                match unsafe { (dll.poll_event)(&mut evt, 25) } {
                    1 => queue(evt, None),
                    0 => (),
                    _ => std::thread::sleep(Duration::from_millis(80)),
                }
            } else {
                std::thread::sleep(Duration::from_millis(50));
            }
        }
        if let Some(dll) = dll.filter(|_| using_dll) {
            unsafe {
                (dll.stop)();
            }
        }
        self.route.status().running = false;
    }

    pub(super) fn show_capture(
        &self,
        app: &AppHandle,
        id: u32,
        (x, y): (i32, i32),
        result: Result<String, String>,
    ) {
        static REQUEST: AtomicU64 = AtomicU64::new(1);
        let was_existing = app.get_webview_window("price_popup").is_some();
        let (raw_text, error) = match result {
            Ok(text) => (text, None),
            Err(error) => (String::new(), Some(error)),
        };
        self.route.error(error.as_deref().unwrap_or(""));
        let payload = PriceCheckRequestPayload {
            request_id: REQUEST.fetch_add(1, Ordering::Relaxed),
            raw_text,
            error,
            cursor_x: x,
            cursor_y: y,
            source: if id == HK_STASH_SCAN {
                "farm_preview"
            } else {
                "hotkey_ctrl_d"
            }
            .into(),
        };
        *self
            .last_price_check
            .lock()
            .unwrap_or_else(|e| e.into_inner()) = Some(payload.clone());
        if self
            .show_price_popup_near_cursor(app, Some(x), Some(y))
            .is_err()
        {
            self.route.error("查价窗口打开失败，请重启工具。");
            return;
        }
        let _ = app.emit_to("price_popup", "price-check-request", &payload);
        if !was_existing {
            let app = app.clone();
            let last = self.last_price_check.clone();
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_millis(450));
                let current = last
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .as_ref()
                    .is_some_and(|p| p.request_id == payload.request_id);
                if current {
                    let _ = app.emit_to("price_popup", "price-check-request", &payload);
                }
            });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn global_mode_does_not_swallow_game_only_keys_in_other_apps() {
        let entries = build_hotkey_entries(&crate::config::default_hotkeys());
        for ctx in [CTX_NONE, CTX_FLOATING_TOOL, CTX_OVERLAY_UI] {
            let global = DllScope::for_window(false, ctx, false).bindings(&entries);
            assert_eq!(global.len(), 6);
            assert!(global.iter().all(|e| !game_action(e.hk_id)));
        }
        for game_only in [true, false] {
            assert!(DllScope::for_window(game_only, CTX_OVERLAY_UI, true)
                .bindings(&entries)
                .is_empty());
            assert_eq!(
                DllScope::for_window(game_only, CTX_GAME, false),
                DllScope::Scoped
            );
        }
    }
    #[test]
    fn only_scoped_cn_uses_system_registration_and_copy_is_opt_in() {
        let mut c = AppConfig::default();
        assert!(!system_mode(&c));
        c.realm = "cn".into();
        assert!(system_mode(&c));
        assert_eq!(on_copy(&c), None);
        c.cn_copy_action = "farm".into();
        assert_eq!(on_copy(&c), Some(HK_STASH_SCAN));
        c.cn_system_hotkeys = false;
        assert_eq!(on_copy(&c), Some(HK_STASH_SCAN));
        c.cn_copy_action = "price".into();
        assert_eq!(on_copy(&c), Some(HK_PRICE_CHECK));
        c.hotkeys_enabled = false;
        assert_eq!(on_copy(&c), None);
        c.hotkeys_enabled = true;
        c.cn_system_hotkeys = true;
        c.hotkeys_game_only = false;
        assert!(!system_mode(&c));
        assert_eq!(on_copy(&c), None);
        c.hotkeys_game_only = true;
        c.realm = "global".into();
        assert_eq!(on_copy(&c), None);
    }
}
