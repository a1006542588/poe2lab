//! PoE2 Lab Overlay v3 — Pure Rust Tauri v2 Core Runtime & IPC Command Surface.

pub mod config;
pub mod cookie_auth;
pub mod engines_bridge;
pub mod farm;
mod farm_ipc;
mod farm_quote;
pub mod game_detect;
pub mod hotkeys_overlay;
mod main_window;
pub mod market_client;
mod market_tools;
mod price_ai;

use config::{AppConfig, ConfigStore, APP_VERSION};
use cookie_auth::{AuthCloudService, AuthState, ManifestCheckResult};
use game_detect::{
    classify_poe2_dir_detail, detect_client_txt_paths, detect_poe2_installations, is_poe2_running,
    read_cn_client_version, ClientLogWatcher, GameInstallation, ProcessGuardStatus,
};
use hotkeys_overlay::HotkeyOverlayManager;
use market_client::{
    parse_item_clipboard, CustomPriceItemEntry, MarketService, MarketUpdatedPayload,
    ParsedClipboardItem, RealmCustomPrices,
};
use serde_json::{json, Value};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, State};

pub struct AppState {
    pub cfg: ConfigStore,
    pub auth: AuthCloudService,
    pub market: MarketService,
    pub log_watcher: ClientLogWatcher,
    farm: std::sync::Mutex<farm::Ledger>,
    pub hotkeys: HotkeyOverlayManager,
}

// ============================================================================
// Tauri IPC Commands — Config
// ============================================================================

#[tauri::command]
fn get_config(state: State<'_, AppState>) -> AppConfig {
    state.cfg.get()
}

#[tauri::command]
async fn update_config(
    app: AppHandle,
    state: State<'_, AppState>,
    patch: Value,
) -> Result<AppConfig, String> {
    let touches_hotkeys = ["realm", "hotkeys", "hotkeys_enabled", "hotkeys_game_only",
        "cn_system_hotkeys", "cn_copy_action"].iter().any(|k| patch.get(*k).is_some());
    let touches_ticker = patch.get("live_price_ticker").is_some();
    let touches_log = ["realm", "cn_league", "global_league", "client_txt_path",
        "client_txt_path_cn", "client_txt_path_global", "poe2_game_dir", "poe2_game_dir_global",
        "poe2_game_dir_cn"].iter().any(|key| patch.get(*key).is_some());
    let touches_realm_or_watchlist = patch.get("realm").is_some()
        || touches_ticker
        || patch.get("cn_league").is_some()
        || patch.get("global_league").is_some()
        || patch.get("live_price_watchlist").is_some()
        || patch.get("cn_de_rate").is_some()
        || patch.get("cn_mult").is_some()
        || patch.get("price_patch_options").is_some();

    let cfg = state.cfg.clone();
    let hotkeys = state.hotkeys.clone();
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || -> Result<AppConfig, String> {
        let saved = if touches_log {
            let st = app.state::<AppState>();
            let _guard = farm_ipc::lock(&st);
            // The store updates memory before flushing to disk. Rebind even on
            // a failed flush, so the old realm is never paired with new prices.
            let saved = cfg.update_patch(patch);
            st.log_watcher.set_path(farm_ipc::choose_log(&cfg.get()));
            saved
        } else {
            cfg.update_patch(patch)
        };
        if touches_hotkeys {
            let _ = hotkeys.reload_hotkeys();
        }
        let updated = saved?;
        if touches_ticker {
            let _ = hotkeys.sync_ticker_from_config(&app);
        }
        if touches_realm_or_watchlist {
            market.push_market_event(&app);
        } else if touches_log {
            farm_ipc::publish(&app);
        }
        let _ = app.emit("config-updated", &updated);
        Ok(updated)
    })
    .await
    .map_err(|e| format!("保存配置线程异常：{e}"))?
}

#[tauri::command]
fn get_app_info() -> Value {
    json!({
        "version": APP_VERSION,
        "runtime": "tauri-v2-rust",
        "tls": "rustls-webpki-roots",
        "config_path": config::get_config_path(),
    })
}

// ============================================================================
// Tauri IPC Commands — Game Detection & Client.txt Tailer
// ============================================================================

#[tauri::command]
async fn classify_game_dir(path: String) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || {
        let d = classify_poe2_dir_detail(&path);
        serde_json::to_value(&d).unwrap_or_else(|_| json!({ "path": path, "realm": "unknown" }))
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
async fn detect_game_installations(
    state: State<'_, AppState>,
) -> Result<Vec<GameInstallation>, String> {
    let c = state.cfg.get();
    let extras: Vec<String> = [c.poe2_game_dir, c.poe2_game_dir_global, c.poe2_game_dir_cn]
        .into_iter()
        .filter(|s| !s.trim().is_empty())
        .collect();
    tokio::task::spawn_blocking(move || detect_poe2_installations(&extras))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn detect_client_logs(
    state: State<'_, AppState>,
    prefer_realm: Option<String>,
) -> Result<Vec<String>, String> {
    let c = state.cfg.get();
    let extras: Vec<String> = [c.poe2_game_dir, c.poe2_game_dir_global, c.poe2_game_dir_cn]
        .into_iter()
        .filter(|s| !s.trim().is_empty())
        .collect();
    let pref = prefer_realm.unwrap_or(c.realm);
    tokio::task::spawn_blocking(move || detect_client_txt_paths(&extras, Some(&pref)))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn check_poe2_running(target_dir: Option<String>) -> Result<ProcessGuardStatus, String> {
    tokio::task::spawn_blocking(move || is_poe2_running(target_dir.as_deref()))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn read_cn_version(game_dir: String) -> Result<Option<String>, String> {
    tokio::task::spawn_blocking(move || read_cn_client_version(&game_dir))
        .await
        .map_err(|e| e.to_string())
}

// ============================================================================
// Tauri IPC Commands — Auth, Cloud Vault, Community Hub, Wishes, 1-Click POESESSID
// ============================================================================

#[tauri::command]
async fn auth_login(
    state: State<'_, AppState>,
    username: String,
    password: String,
) -> Result<Value, String> {
    state.auth.login(&username, &password).await
}

#[tauri::command]
async fn auth_refresh_me(state: State<'_, AppState>) -> Result<AuthState, String> {
    Ok(state.auth.refresh_me().await)
}

#[tauri::command]
fn auth_get_cached(state: State<'_, AppState>) -> AuthState {
    state.auth.get_cached_auth()
}

#[tauri::command]
async fn auth_logout(state: State<'_, AppState>) -> Result<Value, String> {
    Ok(state.auth.logout().await)
}

#[tauri::command]
async fn cloud_vault_pull(state: State<'_, AppState>) -> Result<Value, String> {
    state.auth.pull_cloud_vault().await
}

#[tauri::command]
async fn cloud_vault_push(
    state: State<'_, AppState>,
    extra: Option<Value>,
) -> Result<Value, String> {
    state.auth.push_cloud_vault(extra).await
}

#[tauri::command]
async fn community_list_shares(
    state: State<'_, AppState>,
    category: Option<String>,
    realm: Option<String>,
    sort: Option<String>,
    q: Option<String>,
    page: Option<u32>,
    limit: Option<u32>,
) -> Result<Value, String> {
    state
        .auth
        .community_list_shares(
            category.as_deref(),
            realm.as_deref(),
            sort.as_deref(),
            q.as_deref(),
            page,
            limit,
        )
        .await
}

#[tauri::command]
async fn community_get_share(
    state: State<'_, AppState>,
    share_code: String,
) -> Result<Value, String> {
    state.auth.community_get_share(&share_code).await
}

#[tauri::command]
async fn community_publish_share(
    state: State<'_, AppState>,
    payload: Value,
) -> Result<Value, String> {
    state.auth.community_publish_share(payload).await
}

#[tauri::command]
async fn community_share_action(
    state: State<'_, AppState>,
    share_code: String,
    action: String,
    body: Option<Value>,
) -> Result<Value, String> {
    state.auth.community_action(&share_code, &action, body).await
}

#[tauri::command]
async fn wishes_find_similar(
    state: State<'_, AppState>,
    q: String,
    category: Option<String>,
) -> Result<Value, String> {
    state.auth.wishes_find_similar(&q, category.as_deref()).await
}

#[tauri::command]
async fn wishes_submit(state: State<'_, AppState>, payload: Value) -> Result<Value, String> {
    state.auth.wishes_submit(payload).await
}

#[tauri::command]
async fn wishes_vote(state: State<'_, AppState>, wish_id: i64) -> Result<Value, String> {
    state.auth.wishes_vote(wish_id).await
}

#[tauri::command]
async fn notifications_list(
    state: State<'_, AppState>,
    only_unread: Option<bool>,
    limit: Option<u32>,
) -> Result<Value, String> {
    state
        .auth
        .notifications_list(only_unread.unwrap_or(false), limit.unwrap_or(15))
        .await
}

#[tauri::command]
async fn check_desktop_manifest(
    state: State<'_, AppState>,
    force: Option<bool>,
) -> Result<ManifestCheckResult, String> {
    Ok(state
        .auth
        .check_desktop_manifest(force.unwrap_or(true))
        .await)
}

#[tauri::command]
async fn download_and_install_update(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<Value, String> {
    let res = state.auth.download_and_install_update(&app).await?;
    // Gracefully release hotkey hook & exit shortly after launching the silent installer
    // so Inno Setup can seamlessly overwrite PoE2LabOverlay.exe and relaunch it.
    let app_exit = app.clone();
    let hk = state.hotkeys.clone();
    let lw = state.log_watcher.clone();
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_millis(450));
        hk.stop();
        lw.stop();
        app_exit.exit(0);
    });
    Ok(res)
}

#[tauri::command]
async fn open_poesessid_login_window(
    app: AppHandle,
    state: State<'_, AppState>,
    realm: String,
) -> Result<Value, String> {
    state.auth.open_poesessid_login_window(&app, &realm).await
}

#[tauri::command]
async fn cancel_poesessid_login(app: AppHandle, state: State<'_, AppState>) -> Result<bool, String> {
    Ok(state.auth.cancel_poesessid_login(&app))
}

#[tauri::command]
async fn verify_and_save_poesessid(
    state: State<'_, AppState>,
    realm: String,
    cookie_value: String,
) -> Result<Value, String> {
    let (valid, leagues, message) = state.auth.verify_poesessid(&realm, &cookie_value).await;
    if valid {
        state.cfg.set_poesessid(&realm, &cookie_value)?;
    }
    Ok(json!({
        "ok": valid,
        "realm": realm,
        "leagues_count": leagues,
        "masked": cookie_auth::mask_cookie(&cookie_value),
        "message": message
    }))
}

// ============================================================================
// Tauri IPC Commands — Hotkeys, 6 Native Overlays & Game Commands
// ============================================================================

#[tauri::command]
fn get_hotkey_stats(state: State<'_, AppState>) -> Value {
    state.hotkeys.get_hook_stats()
}

#[tauri::command]
fn set_hotkey_recording(window: tauri::WebviewWindow, state: State<'_, AppState>, recording: bool) {
    state.hotkeys.set_hotkey_recording(&window, recording);
}

#[tauri::command]
async fn reload_hotkeys(state: State<'_, AppState>) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.reload_hotkeys())
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn reanchor_hotkey_hook(state: State<'_, AppState>) -> Result<bool, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.reanchor_hook())
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn show_overlay_window(
    app: AppHandle,
    state: State<'_, AppState>,
    label: String,
    focus: Option<bool>,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    let f = focus.unwrap_or(false);
    tokio::task::spawn_blocking(move || hk.show_overlay(&app, &label, f))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn hide_overlay_window(
    app: AppHandle,
    state: State<'_, AppState>,
    label: String,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.hide_overlay(&app, &label))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn toggle_overlay_window(
    app: AppHandle,
    state: State<'_, AppState>,
    label: String,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.toggle_overlay(&app, &label))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn set_overlay_click_through(
    app: AppHandle,
    state: State<'_, AppState>,
    label: String,
    click_through: bool,
    opacity: Option<f64>,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.set_overlay_click_through(&app, &label, click_through, opacity))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn position_overlay_window(
    app: AppHandle,
    state: State<'_, AppState>,
    label: String,
    x: i32,
    y: i32,
    width: Option<i32>,
    height: Option<i32>,
    opacity: Option<f64>,
    click_through: Option<bool>,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || {
        hk.position_overlay(&app, &label, x, y, width, height, opacity, click_through)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
fn get_last_price_check(state: State<'_, AppState>) -> Option<hotkeys_overlay::PriceCheckRequestPayload> {
    state.hotkeys.get_last_price_check()
}

#[tauri::command]
async fn show_price_popup_near_cursor(
    app: AppHandle,
    state: State<'_, AppState>,
    cursor_x: Option<i32>,
    cursor_y: Option<i32>,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.show_price_popup_near_cursor(&app, cursor_x, cursor_y))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn reset_price_popup_size(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.reset_price_popup_size(&app))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn sync_ticker_overlay(app: AppHandle, state: State<'_, AppState>) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.sync_ticker_from_config(&app))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn send_game_command(state: State<'_, AppState>, command: String) -> Result<Value, String> {
    let hk = state.hotkeys.clone();
    tokio::task::spawn_blocking(move || hk.send_game_command(&command))
        .await
        .map_err(|e| e.to_string())?
}

// ============================================================================
// Tauri IPC Commands — Market, Custom CN Pricing, Item Parser & Trade2 Search
// ============================================================================

#[tauri::command]
async fn get_market_snapshot(
    state: State<'_, AppState>,
    realm: Option<String>,
) -> Result<MarketUpdatedPayload, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || market.build_effective_snapshot(realm.as_deref()))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn sync_market_now(
    app: AppHandle,
    state: State<'_, AppState>,
    manual: Option<bool>,
    realm: Option<String>,
) -> Result<Value, String> {
    state
        .market
        .sync_market_for(Some(&app), manual.unwrap_or(true), realm.as_deref())
        .await
}

#[tauri::command]
async fn get_tablet_prices(state: State<'_, AppState>) -> Result<Value, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || market.get_tablet_prices())
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn fill_missing_price(
    app: AppHandle,
    state: State<'_, AppState>,
    realm: String,
    key: String,
) -> Result<Value, String> {
    state.market.fill_missing_price(&app, &realm, &key).await
}

#[tauri::command]
async fn update_custom_price(
    app: AppHandle,
    state: State<'_, AppState>,
    realm: String,
    key: String,
    entry: Option<CustomPriceItemEntry>,
) -> Result<MarketUpdatedPayload, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || market.set_custom_item_price(&app, &realm, &key, entry))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn update_custom_prices_config(
    app: AppHandle,
    state: State<'_, AppState>,
    realm: String,
    config: RealmCustomPrices,
) -> Result<MarketUpdatedPayload, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || market.set_custom_prices_config(&app, &realm, config))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn parse_clipboard_item(
    state: State<'_, AppState>,
    raw_text: String,
) -> Result<ParsedClipboardItem, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || {
        let mut parsed = parse_item_clipboard(&raw_text);
        market.enrich_parsed_item(&mut parsed);
        parsed
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
async fn market_suggest_items(
    state: State<'_, AppState>,
    query: String,
    limit: Option<usize>,
    category_group: Option<String>,
) -> Result<Vec<Value>, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || {
        market.index().suggest_items(
            &query,
            limit.unwrap_or(18),
            category_group.as_deref().unwrap_or(""),
        )
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
async fn market_suggest_stats(
    state: State<'_, AppState>,
    query: String,
    limit: Option<usize>,
    stat_type: Option<String>,
) -> Result<Vec<Value>, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || {
        market.index().suggest_stats(
            &query,
            limit.unwrap_or(24),
            stat_type.as_deref().unwrap_or(""),
        )
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
async fn execute_market_search(
    state: State<'_, AppState>,
    params: Value,
) -> Result<Value, String> {
    state.market.execute_trade2_search(params).await
}

#[tauri::command]
async fn trade2_teleport_hideout(
    state: State<'_, AppState>,
    realm: String,
    travel_id: String,
    confirmed: bool,
) -> Result<Value, String> {
    state.market.teleport_to_hideout(&realm, &travel_id, confirmed).await
}

// ============================================================================
// Wave 2 Domain Engine Bridge (`engines_bridge.rs` -> `crates/poe2lab_engines`)
// ============================================================================

fn exit_desktop(app: &AppHandle) {
    let st = app.state::<AppState>();
    st.hotkeys.stop();
    st.log_watcher.stop();
    app.exit(0);
}

fn build_tray(app: &tauri::App) -> tauri::Result<()> {
    let show_i = MenuItem::with_id(app, "tray_show_main", "显示主控台", true, None::<&str>)?;
    let ticker_i = MenuItem::with_id(app, "tray_toggle_ticker", "常驻透明物价条", true, None::<&str>)?;
    let watch_i = MenuItem::with_id(app, "tray_toggle_watchlist", "多物品行情看板 (Alt+M)", true, None::<&str>)?;
    let market_i = MenuItem::with_id(app, "tray_toggle_market", "游戏内中文市集 (Alt+S)", true, None::<&str>)?;
    let hud_i = MenuItem::with_id(app, "tray_toggle_hud", "刷图效率 HUD (Alt+H)", true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quit_i = MenuItem::with_id(app, "tray_quit", "安全退出流放实验室", true, None::<&str>)?;

    let menu = Menu::with_items(
        app,
        &[&show_i, &ticker_i, &watch_i, &market_i, &hud_i, &sep, &quit_i],
    )?;

    let mut builder = TrayIconBuilder::with_id(main_window::TRAY_ID)
        .menu(&menu)
        .show_menu_on_left_click(false)
        .tooltip("PoE2 Lab · 流放实验室 3.2.9")
        .on_menu_event(|app, event| {
            let st = app.state::<AppState>();
            match event.id.as_ref() {
                "tray_show_main" => main_window::wake(app),
                "tray_toggle_ticker" => {
                    // Always spawn overlay creation/toggle off the main UI thread on Windows!
                    let app_bg = app.clone();
                    let cfg_bg = st.cfg.clone();
                    let hk_bg = st.hotkeys.clone();
                    tauri::async_runtime::spawn(async move {
                        let next = !cfg_bg.get().live_price_ticker.enabled;
                        let _ = cfg_bg.update_fn(|c| c.live_price_ticker.enabled = next);
                        let _ = hk_bg.sync_ticker_from_config(&app_bg);
                    });
                }
                "tray_toggle_watchlist" => {
                    let app_bg = app.clone();
                    let hk_bg = st.hotkeys.clone();
                    tauri::async_runtime::spawn(async move {
                        let _ = hk_bg.toggle_overlay(&app_bg, "watchlist_overlay");
                    });
                }
                "tray_toggle_market" => {
                    let app_bg = app.clone();
                    let hk_bg = st.hotkeys.clone();
                    tauri::async_runtime::spawn(async move {
                        let _ = hk_bg.toggle_overlay(&app_bg, "market_overlay");
                    });
                }
                "tray_toggle_hud" => {
                    let app_bg = app.clone();
                    let hk_bg = st.hotkeys.clone();
                    tauri::async_runtime::spawn(async move {
                        let _ = hk_bg.toggle_overlay(&app_bg, "hud_overlay");
                    });
                }
                "tray_quit" => exit_desktop(app),
                _ => {}
            }
        })
        .on_tray_icon_event(|tray, event| {
            if matches!(
                event,
                TrayIconEvent::Click {
                    button: MouseButton::Left,
                    button_state: MouseButtonState::Up,
                    ..
                } | TrayIconEvent::DoubleClick { button: MouseButton::Left, .. }
            ) {
                main_window::wake(tray.app_handle());
            }
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    let _tray = builder.build(app)?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    #[cfg(windows)]
    let wake_event = match main_window::relaunch::claim_or_wake() {
        Ok(None) => return,
        Ok(event) => event,
        Err(error) => {
            eprintln!("初始化重复启动唤回失败：{error}");
            None
        }
    };
    let cfg = ConfigStore::new_default();
    let auth = AuthCloudService::new(cfg.clone());
    let market = MarketService::new(cfg.clone());
    let log_watcher = ClientLogWatcher::new();
    let hotkeys = HotkeyOverlayManager::new(cfg.clone());

    let state = AppState {
        cfg,
        auth,
        market,
        log_watcher,
        farm: std::sync::Mutex::new(farm::Ledger::new(config::get_data_dir().join("farm_v1"))),
        hotkeys,
    };

    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_opener::init())
        .manage(state)
        .on_window_event(|window, event| {
            // The main X means exit. Hidden overlays otherwise keep the tray
            // alive after the only restorable main window has been destroyed.
            if window.label() == "main" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    exit_desktop(window.app_handle());
                }
            } else if window.label() == "price_popup" && window.is_visible().unwrap_or(false) {
                match event {
                    tauri::WindowEvent::Resized(size) => {
                        let st = window.app_handle().state::<AppState>();
                        st.hotkeys.record_price_popup_bounds(None, Some((size.width, size.height)));
                    }
                    tauri::WindowEvent::Moved(pos) => {
                        let st = window.app_handle().state::<AppState>();
                        st.hotkeys.record_price_popup_bounds(Some((pos.x, pos.y)), None);
                    }
                    _ => {}
                }
            }
        })
        .setup(move |app| {
            if let Err(error) = build_tray(app) {
                eprintln!("托盘初始化失败，收起主窗口时将保留任务栏入口：{error}");
            }
            let app_handle = app.handle().clone();
            #[cfg(windows)]
            if let Some(event) = wake_event {
                if let Err(error) = main_window::relaunch::listen(app_handle.clone(), event) {
                    eprintln!("启动主窗口唤回监听失败：{error}");
                }
            }
            let st = app.state::<AppState>();

            // 1) Start native zero-GIL hotkey engine + foreground ticker guard
            st.hotkeys.start(app_handle.clone());

            // 2) Start live market background refresh scheduler
            st.market.start_refresh_scheduler(app_handle.clone());

            // 3) Defer Client.txt discovery, ticker restore & heavy JSON cache pre-warming to a background
            //    boot thread so the Main UI Window renders in <200ms and every tab switch is 0ms instant!
            let app_boot = app_handle.clone();
            let cfg_boot = st.cfg.clone();
            let log_boot = st.log_watcher.clone();
            let hk_boot = st.hotkeys.clone();
            let mkt_boot = st.market.clone();
            std::thread::Builder::new()
                .name("poe2-deferred-boot".to_string())
                .spawn(move || {
                    let c = cfg_boot.get();
                    let initial_log = farm_ipc::choose_log(&c);
                    let app_log = app_boot.clone();
                    let app_trade = app_boot.clone();
                    log_boot.start_background(
                        initial_log,
                        move |_| farm_ipc::publish(&app_log),
                        move |whisper| {
                            let _ = app_trade.emit("trade-whisper", &whisper);
                        },
                    );

                    // Wait briefly for main window first paint, then restore ticker if enabled globally
                    std::thread::sleep(std::time::Duration::from_millis(350));
                    if c.live_price_ticker.enabled && !c.live_price_ticker.only_in_game {
                        let _ = hk_boot.sync_ticker_from_config(&app_boot);
                    }

                    // Background pre-warm large offline catalogs (affix 3.4MB, trade maps 5.5MB, fonts, filter catalog)
                    let _ = mkt_boot.index();
                    engines_bridge::warm_caches_background();
                })
                .ok();

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            // Config
            get_config,
            update_config,
            get_app_info,
            // Game detection & Client.txt
            classify_game_dir,
            detect_game_installations,
            detect_client_logs,
            check_poe2_running,
            read_cn_version,
            farm_ipc::get_log_snapshot,
            farm_ipc::set_client_txt_path,
            farm_ipc::farm_preview,
            farm_ipc::farm_commit,
            farm_ipc::farm_undo,
            farm_ipc::farm_set_price,
            // Auth, Cloud Vault, Community Hub, Wishes & 1-Click POESESSID
            auth_login,
            auth_refresh_me,
            auth_get_cached,
            auth_logout,
            cloud_vault_pull,
            cloud_vault_push,
            community_list_shares,
            community_get_share,
            community_publish_share,
            community_share_action,
            wishes_find_similar,
            wishes_submit,
            wishes_vote,
            notifications_list,
            check_desktop_manifest,
            download_and_install_update,
            open_poesessid_login_window,
            cancel_poesessid_login,
            verify_and_save_poesessid,
            // Hotkeys, 6 Overlays & Game Commands
            get_hotkey_stats,
            set_hotkey_recording,
            reload_hotkeys,
            reanchor_hotkey_hook,
            show_overlay_window,
            hide_overlay_window,
            toggle_overlay_window,
            set_overlay_click_through,
            position_overlay_window,
            get_last_price_check,
            show_price_popup_near_cursor,
            reset_price_popup_size,
            sync_ticker_overlay,
            send_game_command,
            // Market, 4-Layer CN Pricing, Clipboard Parser & Trade2 Search
            get_market_snapshot,
            sync_market_now,
            get_tablet_prices,
            fill_missing_price,
            update_custom_price,
            update_custom_prices_config,
            parse_clipboard_item,
            market_suggest_items,
            market_suggest_stats,
            price_ai::price_ai_preview,
            price_ai::price_ai_explain,
            execute_market_search,
            market_tools::match_market_text,
            market_tools::open_market_portal,
            trade2_teleport_hideout,
            // Group A: Loot Filter Studio & 5 Female Voice Packs (10 commands)
            engines_bridge::filter_get_metadata,
            engines_bridge::filter_get_studio_catalog,
            engines_bridge::filter_compile_preview,
            engines_bridge::filter_install_to_game,
            engines_bridge::filter_import_external,
            engines_bridge::filter_save_imported,
            engines_bridge::filter_lint_text,
            engines_bridge::filter_simulate_drop,
            engines_bridge::filter_audition_voice_cue,
            engines_bridge::filter_list_custom_sounds,
            engines_bridge::filter_import_custom_sound,
            engines_bridge::filter_delete_custom_sound,
            engines_bridge::filter_audition_custom_sound,
            engines_bridge::filter_detect_cn_env,
            engines_bridge::filter_migrate_wegame_trap,
            // Group B: Custom Font, INI Performance & PoE2 1.0 VFX (8 commands)
            engines_bridge::font_list_options,
            engines_bridge::font_inspect_file,
            engines_bridge::ini_get_status,
            engines_bridge::ini_apply_perf,
            engines_bridge::ini_restore_backup,
            engines_bridge::vfx_get_presets,
            engines_bridge::vfx_apply_patch,
            engines_bridge::vfx_restore_only,
            // Group C: Client Patch Workshop (8 commands)
            engines_bridge::patch_inspect_game,
            engines_bridge::local_import::patch_scan_local,
            engines_bridge::local_import::patch_apply_local,
            engines_bridge::patch_get_presets,
            engines_bridge::patch_apply_bundle,
            engines_bridge::patch_sync_prices_only,
            engines_bridge::patch_uninstall_slot,
            engines_bridge::patch_restore_game,
            engines_bridge::patch_reset_game_language,
            engines_bridge::patch_list_backups,
            engines_bridge::patch_delete_backup,
            // Group D: Expedition (炸坟) Optimal Detonation & 33-Rune Optimizer (4 commands)
            engines_bridge::expedition_get_catalogs,
            engines_bridge::expedition_local_models,
            engines_bridge::expedition_analyze_board,
            engines_bridge::expedition_optimize_runes,
            engines_bridge::expedition_scan_screen,
            // Group E: PoE2 1.0 Offline Affix Encyclopedia (Ctrl+K) (4 commands)
            engines_bridge::affix_get_metadata,
            engines_bridge::affix_query,
            engines_bridge::affix_export_market,
            engines_bridge::affix_export_color,
        ])
        .run(tauri::generate_context!())
        .expect("error while running PoE2 Lab Overlay v3");
}

/// Headless CI/release self-test verifying all bundled Pure-Rust resources, engines, and zero regressions.
pub fn run_self_test(out_path: Option<&str>) -> i32 {
    use poe2lab_engines::expedition_advisor::{
        analyze_expedition_board, optimize_expedition_runes, DetectedRemnantCard,
        ExpeditionBoardRequest, ExpeditionPriorityMode, RuneAdvisorRequest,
    };
    use poe2lab_engines::filter_engine::{
        compile_official_filter, lint_filter, FilterAppearanceConfig, FilterCatalog,
        FilterCompileRequest, FilterPresetId, FilterThemeId, MarketRates,
    };
    use poe2lab_engines::font_vfx_engine::{
        builtin_poe2_t2s_char_map, parse_font_info,
        remap_ttf_traditional_to_simplified, verify_sfnt_checksums,
    };

    let mut checks: Vec<Value> = Vec::new();
    let mut all_ok = true;

    let mut push_check = |name: &str, ok: bool, detail: String| {
        if !ok {
            all_ok = false;
        }
        checks.push(json!({ "name": name, "ok": ok, "detail": detail }));
    };

    let farm_check = farm::self_check();
    push_check("farm_log_and_ledger", farm_check.is_ok(), farm_check.unwrap_or_else(|e| e));

    // Check both presence and build identity, using the same resolver as installation.
    let writer = config::get_bundle_tool_exe();
    push_check(
        "paired_bundle_writer",
        writer.is_ok(),
        writer
            .map(|_| "Bundled writer matches desktop build".to_string())
            .unwrap_or_else(|e| e),
    );

    // Keep the packaged guard check offline and independent of installed games.
    {
        use poe2lab_engines::font_vfx_engine::{list_vfx_bd_presets, VfxSelection, VfxStagingConfig};
        let catalog = list_vfx_bd_presets();
        let mut cfg = VfxStagingConfig::default();
        let blank_blocked = VfxSelection::new(&cfg).is_err();
        cfg.env_config.disable_clouds = true;
        let weather_only = VfxSelection::new(&cfg).is_ok_and(|s| {
            s.allows("metadata/environmentsettings/sample.env")
                && !s.allows("metadata/effects/spells/lightning_spark/fx/glints.pet")
        });
        cfg.enabled_bd_presets = catalog.iter().map(|p| p.id.clone()).collect();
        let protected = VfxSelection::new(&cfg).is_ok_and(|s| {
            s.allows("metadata/effects/spells/lightning_spark/fx/glints.pet")
                && !s.allows("metadata/effects/spells/cold_comet/fx/cometimpact_aoe.pet")
                && !s.allows("metadata/effects/spells/monsters_effects/fx/glints.pet")
        });
        push_check(
            "vfx_catalog_and_guards",
            catalog.len() == 16 && blank_blocked && weather_only && protected,
            format!("groups={} blank_blocked={blank_blocked} weather_only={weather_only} protected={protected}", catalog.len()),
        );
    }

    // 1. Verify remaining bundled core files exist via find_resource_file
    let required_files = [
        "poe2lab_hotkey.dll",
        "filter_catalog.json",
        "poe2_affix_catalog.json",
        "trade2_items_map.json",
        "trade2_stats_map.json",
        "affinity_data.json",
        "poe2_t2s_glossary.json",
        "fonts/ChillRoundM.ttf",
        "voice_packs/voice_packs_manifest.json",
    ];
    let mut missing: Vec<&str> = Vec::new();
    for rf in required_files {
        if config::find_resource_file(rf).is_none() {
            missing.push(rf);
        }
    }
    push_check(
        "bundled_core_resources",
        missing.is_empty(),
        if missing.is_empty() {
            format!("All {} core resource files resolved", required_files.len())
        } else {
            format!("Missing: {:?}", missing)
        },
    );

    // 2. Verify all 5 female voice packs (560 MP3s)
    let mut mp3_count = 0usize;
    if let Some(vp_dir) = engines_bridge::find_resource_dir("voice_packs") {
        for pack in [
            "xinglan_sweet",
            "feiyue_mature",
            "shuangyu_anchor",
            "nuomi_cute",
            "beibei_dongbei",
        ] {
            let pdir = vp_dir.join(pack);
            if let Ok(rd) = std::fs::read_dir(&pdir) {
                for ent in rd.flatten() {
                    if ent.path().extension().and_then(|s| s.to_str()) == Some("mp3")
                        && ent.metadata().map(|m| m.len() > 1500).unwrap_or(false)
                    {
                        mp3_count += 1;
                    }
                }
            }
        }
    }
    push_check(
        "five_female_voice_packs",
        mp3_count >= 560,
        format!("Verified {mp3_count} valid mastered MP3 files across 5 packs"),
    );

    // 3. Compile & lint official 1.0 filter with loaded 70-class filter_catalog.json
    let cat = config::find_resource_file("filter_catalog.json")
        .and_then(|p| FilterCatalog::load_from_json_path(&p).ok())
        .unwrap_or_else(FilterCatalog::builtin);
    let mut appearance = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
    appearance.voice_pack_id = "xinglan_sweet".to_string();
    let req = FilterCompileRequest {
        preset: FilterPresetId::EndgameMf5e,
        appearance,
        rates: MarketRates {
            divine_to_exalted: 517.0,
            divine_to_chaos: 18.46,
            item_exalted_prices: std::collections::HashMap::new(),
        },
        custom_rules: Vec::new(),
    };
    let compiled = compile_official_filter(&req);
    let lint = lint_filter(&compiled.filter_text, &cat, None);
    push_check(
        "filter_compile_and_lint",
        lint.valid && lint.error_count == 0 && compiled.rule_count >= 20,
        format!(
            "rules={} errors={} warns={}",
            compiled.rule_count,
            lint.error_count,
            lint.warning_count
        ),
    );

    // 4. Exercise the actual staging guard separately from offline font inspection.
    push_check(
        "builtin_font_compatibility",
        engines_bridge::font_compatibility_check(),
        "Functional stage protects UISettings and font files, accepts CSD".into(),
    );
    if let Some(font_p) = config::find_resource_file("fonts/ChillRoundM.ttf") {
        match std::fs::read(&font_p) {
            Ok(bytes) => {
                let info = parse_font_info(&bytes);
                let info_ok = info.as_ref().is_ok_and(|i| i.cjk_glyph_count > 5000);
                let map = builtin_poe2_t2s_char_map();
                let remap_ok = remap_ttf_traditional_to_simplified(&bytes, &map)
                    .map(|(out, rep)| {
                        rep.remapped_count > 100 && verify_sfnt_checksums(&out).unwrap_or(false)
                    })
                    .unwrap_or(false);
                push_check(
                    "custom_font_and_dynamic_cmap",
                    info_ok && remap_ok,
                    format!("info_ok={info_ok} remap_ok={remap_ok}"),
                );
            }
            Err(e) => push_check("custom_font_and_dynamic_cmap", false, format!("read err: {e}")),
        }
    } else {
        push_check("custom_font_and_dynamic_cmap", false, "ChillRoundM.ttf missing".to_string());
    }

    // 5. Verify Expedition Advisor + 33-Rune Optimizer
    let board = analyze_expedition_board(&ExpeditionBoardRequest {
        remnants: vec![
            DetectedRemnantCard {
                id: "c1".to_string(),
                x: 100,
                y: 100,
                w: 200,
                h: 90,
                lines: vec!["Monsters are Immune to Lightning Damage".to_string()],
            },
            DetectedRemnantCard {
                id: "c2".to_string(),
                x: 340,
                y: 100,
                w: 200,
                h: 90,
                lines: vec![
                    "40% increased Quantity of Items Dropped by Excavated Chests".to_string(),
                    "Number of Runic Monsters is Doubled".to_string(),
                ],
            },
        ],
        bd_avoid_tags: vec!["lightning".to_string()],
        priority_mode: ExpeditionPriorityMode::MaxLoot,
    });
    let runes = optimize_expedition_runes(&RuneAdvisorRequest {
        runes: vec![
            "power".to_string(),
            "opulent".to_string(),
            "time".to_string(),
        ],
        logbook_dig_sites: Some(5),
        island_id: Some("ExpeditionLogBook_Heath".to_string()),
    });
    let aldur_ok = runes
        .aldur_saga_advice
        .as_ref()
        .map(|a| a.should_invest)
        .unwrap_or(false);
    let exp_ok = board.forbidden_card_ids.len() == 1
        && board.safe_detonation_order.first().map(|s| s.as_str()) == Some("c2")
        && aldur_ok;
    push_check(
        "expedition_and_33_rune_advisor",
        exp_ok,
        format!(
            "forbidden={} order={:?} aldur={}",
            board.forbidden_card_ids.len(),
            board.safe_detonation_order,
            aldur_ok
        ),
    );

    // The assistant's 33 definitions alone do not prove a patch can be drawn.
    let art = engines_bridge::rune_art_check();
    push_check(
        "sailing_rune_icons",
        art.is_ok(),
        art.map(|count| format!("{count} labels rendered, 132 remnant/tome pairs planned"))
            .unwrap_or_else(|err| err),
    );

    // 6. Verify 19,940-mod Affix Encyclopedia JSON loads cleanly
    let affix_meta = engines_bridge::affix_get_metadata_sync();
    let affix_total = affix_meta.get("total").and_then(|v| v.as_u64()).unwrap_or(0);
    push_check(
        "affix_encyclopedia_19940",
        affix_total >= 15000,
        format!("loaded total_mods={affix_total}"),
    );

    // Check the packaged renderer across BOTH Category and Tier dyeing modes.
    // v3.2.8+: ValueOnly / ColorAndTag preserve PoE2 native Fractured (破溃) gold text colors.
    {
        use poe2lab_engines::patch_engine::{
            get_patch_preset_config, patch_csd_content, GearColorScheme, PatchPresetBundle,
        };
        let input = concat!(
            "description\n 1 base_maximum_life\n 1\n # \"{0:+d} 生命上限\"\n",
            "description\n 1 local_accuracy_rating\n 1\n 1|346 \"{0:+d} [Accuracy|命中]值\"\n",
            "description\n 1 local_attribute_requirements_+%\n 1\n #|-1 \"[Attributes|属性]需求降低 {0}%\" negate 1\n",
            "description\n 1 chance_to_fire_1_additional_projectile_%_with_rollover_with_bow_attacks\n",
            " 1\n # \"弓类[Attack|攻击]有 {0:+d}% 的[Surpassing|溢出]几率发射一个额外[Projectile|投射物]\"\n"
        );
        // 1) Category mode: all 4 equipment stats colored by attribute family, zero whole-line wraps.
        let mut cat_cfg = get_patch_preset_config(PatchPresetBundle::CnZeroRenameV3).csd_config;
        cat_cfg.gear_color_scheme = GearColorScheme::Category;
        let (cat_out, cat_edits) = patch_csd_content("stat_descriptions.csd", input.as_bytes(), &cat_cfg);
        let cat_text = String::from_utf8_lossy(&cat_out);
        let (cat_again, cat_extra) = patch_csd_content("stat_descriptions.csd", &cat_out, &cat_cfg);
        let cat_values = cat_text.lines().filter(|s| s.contains("<rgb(") && s.contains("{{{0")).count();
        let cat_whole = cat_text.lines().filter(|s| s.contains("\"<rgb(") && s.contains("}}\"")).count();
        let cat_ok = cat_edits == 4
            && cat_values == 4
            && cat_whole == 0
            && cat_text.contains("}}} [Accuracy|命中]值\"")
            && cat_text.contains("\"[Attributes|属性]需求降低 <rgb(")
            && cat_text.contains("}}%\" negate 1")
            && !cat_text.contains('☠')
            && cat_again == cat_out
            && cat_extra == 0;

        // 2) Tier mode: T1-T3 life bands colored, low roll #|99 stays clean unwrapped, zero whole-line wraps.
        let mut tier_cfg = get_patch_preset_config(PatchPresetBundle::CnZeroRenameV3).csd_config;
        tier_cfg.gear_color_scheme = GearColorScheme::Tier;
        let (tier_out, tier_edits) = patch_csd_content("stat_descriptions.csd", input.as_bytes(), &tier_cfg);
        let tier_text = String::from_utf8_lossy(&tier_out);
        let (tier_again, tier_extra) = patch_csd_content("stat_descriptions.csd", &tier_out, &tier_cfg);
        let tier_whole = tier_text.lines().filter(|s| s.contains("\"<rgb(") && s.contains("}}\"")).count();
        let tier_ok = tier_edits == 3
            && tier_whole == 0
            && tier_text.contains("200|# \"<nemesismod>{{{0:+d}}} 生命上限\"")
            && tier_text.contains("#|99 \"{0:+d} 生命上限\"")
            && !tier_text.contains('☠')
            && tier_again == tier_out
            && tier_extra == 0;

        push_check(
            "gear_value_only_fractured_safe_and_reduced_requirements",
            cat_ok && tier_ok,
            format!("category={cat_values}/4(whole={cat_whole},rep={cat_extra}) tier_edits={tier_edits}(whole={tier_whole},rep={tier_extra})"),
        );
    }

    // Test the distribution's actual dictionaries, not only their presence.
    let bow = market_client::parse_item_clipboard(
        "Item Class: Bows\nRarity: Rare\nExample\nGemini Bow\n--------\n18% increased Attack Speed",
    );
    let gloves = market_client::parse_item_clipboard(
        "物品类别：手套\n稀有度：稀有\n测试\n亚麻裹手\n--------\n攻击速度提高 18%\nMonsters are Armoured",
    );
    let attack_speed = |item: &market_client::ParsedClipboardItem, expected: &str| {
        item.explicits.len() == 1 && item.explicits[0].stat_id.as_deref() == Some(expected)
    };
    push_check(
        "trade2_item_stat_scope",
        attack_speed(&bow, "explicit.stat_210067635") && attack_speed(&gloves, "explicit.stat_681332047"),
        format!("{} / {}: local vs global attack speed, no waystone modifiers",
            bow.trade2_category, gloves.trade2_category),
    );

    // 7. Verify native poe2lab_hotkey.dll exists & loads cleanly
    let hk_ok = config::find_resource_file("poe2lab_hotkey.dll")
        .map(|p| unsafe { libloading::Library::new(&p).is_ok() })
        .unwrap_or(false);
    push_check(
        "native_hotkey_dll_load",
        hk_ok,
        format!("loaded={hk_ok}"),
    );
    push_check(
        "hotkey_bindings",
        hotkeys_overlay::hotkey_self_check(),
        "10 actions, reserved keys and duplicate bindings checked; no input sent".to_string(),
    );

    // 8. CRITICAL: Verify Tauri v2 custom-protocol is active (frontend dist/ embedded, NEVER dev localhost:5173!)
    let custom_proto_ok = !cfg!(dev);
    push_check(
        "embedded_frontend_custom_protocol",
        custom_proto_ok,
        format!("cfg_dev={} embedded_dist={}", cfg!(dev), custom_proto_ok),
    );

    let report = json!({
        "ok": all_ok,
        "version": env!("CARGO_PKG_VERSION"),
        "runtime": "Pure Rust · Tauri v2",
        "checks": checks
    });
    let pretty = serde_json::to_string_pretty(&report).unwrap_or_default();
    if let Some(p) = out_path {
        let _ = std::fs::write(p, &pretty);
    } else {
        println!("{pretty}");
    }
    if all_ok { 0 } else { 1 }
}
