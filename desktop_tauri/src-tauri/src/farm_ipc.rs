//! One serialization point for watcher rebinding, snapshots and ledger mutations.
use crate::{
    config::AppConfig,
    farm::{CommitRow, FarmPreview, Ledger},
    game_detect::{self, LogSnapshot},
    AppState,
};
use std::{path::Path, sync::MutexGuard};
use tauri::{AppHandle, Emitter, Manager};

pub(super) fn lock(st: &AppState) -> MutexGuard<'_, Ledger> {
    st.farm.lock().unwrap_or_else(|e| e.into_inner())
}

fn valid_log(path: &str, realm: &str, explicit: bool) -> bool {
    let p = Path::new(path);
    if !p.is_absolute()
        || !p.file_name().and_then(|v| v.to_str()).is_some_and(|name| {
            ["Client.txt", "Client_CN.txt", "KakaoClient.txt"]
                .iter()
                .any(|n| n.eq_ignore_ascii_case(name))
        })
        || game_detect::is_likely_poe1_path(path)
        || !p.is_file()
    {
        return false;
    }
    let kind = game_detect::classify_client_txt_realm(path);
    kind == realm || (explicit && kind == "unknown")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wrong_realm_legacy_log_is_never_used_when_switching_clients() {
        let temp = tempfile::tempdir().unwrap();
        let cn = temp.path().join("WeGame/PoE2");
        let global = temp.path().join("steamapps/common/Path of Exile 2");
        let make = |dir: &Path| {
            std::fs::create_dir_all(dir.join("logs")).unwrap();
            let log = dir.join("logs/Client.txt");
            std::fs::write(&log, b"").unwrap();
            log.to_string_lossy().to_string()
        };
        let cn_log = make(&cn);
        let global_log = make(&global);
        let mut cfg = AppConfig::default();
        cfg.poe2_game_dir_cn = cn.to_string_lossy().into();
        cfg.poe2_game_dir_global = global.to_string_lossy().into();
        cfg.client_txt_path = global_log.clone();
        cfg.client_txt_path_cn = global_log.clone();
        cfg.realm = "cn".into();
        assert_eq!(Path::new(&choose_log(&cfg)), Path::new(&cn_log));
        cfg.client_txt_path = cn_log.clone();
        cfg.client_txt_path_global = cn_log.clone();
        cfg.realm = "global".into();
        assert_eq!(Path::new(&choose_log(&cfg)), Path::new(&global_log));
        assert!(!valid_log(&cn_log, "global", true));
        assert!(!valid_log(&global_log, "cn", true));
        assert!(!valid_log(
            &make(&temp.path().join("Path of Exile")),
            "global",
            true
        ));
    }
}

pub(super) fn choose_log(c: &AppConfig) -> String {
    let (saved, game_dir, other) = if c.realm == "cn" {
        (
            &c.client_txt_path_cn,
            &c.poe2_game_dir_cn,
            &c.client_txt_path_global,
        )
    } else {
        (
            &c.client_txt_path_global,
            &c.poe2_game_dir_global,
            &c.client_txt_path_cn,
        )
    };
    if valid_log(saved, &c.realm, !saved.eq_ignore_ascii_case(other)) {
        return saved.clone();
    }
    for dir in [game_dir, &c.poe2_game_dir] {
        if dir.is_empty() {
            continue;
        }
        if let Some(path) = game_detect::find_client_txt_in_dir(Path::new(dir)) {
            let path = path.to_string_lossy();
            if valid_log(&path, &c.realm, false) {
                return path.into_owned();
            }
        }
    }
    if valid_log(&c.client_txt_path, &c.realm, false) {
        return c.client_txt_path.clone();
    }
    // The detector *sorts* by preference and includes the other realm too.
    game_detect::detect_client_txt_paths(&[], Some(&c.realm))
        .into_iter()
        .find(|p| valid_log(p, &c.realm, false))
        .unwrap_or_default()
}

fn current(st: &AppState, ledger: &mut Ledger, details: bool) -> LogSnapshot {
    let mut snap = st.log_watcher.get_snapshot();
    let c = st.cfg.get();
    snap.league = c.active_league(None);
    snap.realm = c.realm;
    let rates = st.market.farm_rate_snapshot(&snap.realm);
    if details {
        ledger.attach(&mut snap, &rates);
    } else {
        ledger.attach_summary(&mut snap, &rates);
    }
    snap
}

fn broadcast(app: &AppHandle, st: &AppState, ledger: &mut Ledger, details: bool) -> LogSnapshot {
    // Read the latest watcher state *after* taking the ledger lock. An earlier
    // callback may still be queued when the user rebinds Client.txt.
    let snapshot = current(st, ledger, details);
    // Both consumers subscribe through the global JS event API.
    let _ = app.emit("log-snapshot", &snapshot);
    snapshot
}

pub(crate) fn publish(app: &AppHandle) {
    if let Some(st) = app.try_state::<AppState>() {
        broadcast(app, &st, &mut lock(&st), false);
    }
}

async fn task<T: Send + 'static>(
    app: AppHandle,
    f: impl FnOnce(&AppHandle, &AppState, &mut Ledger) -> Result<T, String> + Send + 'static,
) -> Result<T, String> {
    tokio::task::spawn_blocking(move || {
        let st = app.state::<AppState>();
        let mut ledger = lock(&st);
        f(&app, &st, &mut ledger)
    })
    .await
    .map_err(|e| format!("刷图监控线程异常：{e}"))?
}

#[tauri::command]
pub async fn get_log_snapshot(app: AppHandle) -> Result<LogSnapshot, String> {
    task(app, |_, st, ledger| Ok(current(st, ledger, true))).await
}

#[tauri::command]
pub async fn set_client_txt_path(app: AppHandle, path: String) -> Result<LogSnapshot, String> {
    task(app, move |app, st, ledger| {
        let c = st.cfg.get();
        let path = path.trim().to_string();
        let other = if c.realm == "cn" { c.client_txt_path_global } else { c.client_txt_path_cn };
        if !valid_log(&path, &c.realm, !path.eq_ignore_ascii_case(&other)) {
            return Err("请选择当前区服的流放之路 2 客户端日志（Client.txt、Client_CN.txt 或 KakaoClient.txt）。".into());
        }
        let cfg = st.cfg.update_fn(|cfg| {
            if cfg.realm == "cn" { cfg.client_txt_path_cn = path.clone(); }
            else { cfg.client_txt_path_global = path.clone(); }
            cfg.client_txt_path = path.clone();
        })?;
        st.log_watcher.set_path(path);
        let _ = app.emit("config-updated", &cfg);
        Ok(broadcast(app, st, ledger, true))
    }).await
}

#[tauri::command]
pub async fn farm_preview(
    app: AppHandle,
    scope: String,
    run_id: String,
    text: String,
) -> Result<FarmPreview, String> {
    task(app, move |_, st, ledger| {
        let s = current(st, ledger, false);
        let market = st.market.build_effective_snapshot(Some(&s.realm));
        ledger.preview(&s, &scope, &run_id, &text, &market)
    })
    .await
}

#[tauri::command]
pub async fn farm_commit(
    app: AppHandle,
    scope: String,
    run_id: String,
    token: String,
    rows: Vec<CommitRow>,
    cost_ex: f64,
) -> Result<LogSnapshot, String> {
    task(app, move |app, st, ledger| {
        let s = current(st, ledger, false);
        ledger.commit(&s, &scope, &run_id, &token, rows, cost_ex)?;
        Ok(broadcast(app, st, ledger, true))
    })
    .await
}

#[tauri::command]
pub async fn farm_undo(app: AppHandle, scope: String, id: String) -> Result<LogSnapshot, String> {
    task(app, move |app, st, ledger| {
        let s = current(st, ledger, false);
        ledger.undo(&s, &scope, &id)?;
        Ok(broadcast(app, st, ledger, true))
    })
    .await
}

#[tauri::command]
pub async fn farm_set_price(
    app: AppHandle,
    scope: String,
    id: String,
    unit_ex: f64,
) -> Result<LogSnapshot, String> {
    task(app, move |app, st, ledger| {
        let s = current(st, ledger, false);
        ledger.set_price(&s, &scope, &id, unit_ex)?;
        Ok(broadcast(app, st, ledger, true))
    })
    .await
}
