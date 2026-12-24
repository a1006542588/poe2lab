//! PoE2 Lab Server Auth, Cloud Vault Sync, Community Hub Proxy, Manifest Updater,
//! AND Native WebView2 1-Click Official Market Login -> Automatic `POESESSID` Extractor.
//!
//! Privacy guarantee:
//! - Local `POESESSID` cookies are stored STRICTLY locally in `%APPDATA%\PoE2LabOverlay\config.json`
//!   and NEVER uploaded to `poe2lab.cc` or any third-party server.
//! - Uses `reqwest` with `rustls-tls-webpki-roots` (100% immune to Windows expired root SSL certs).

use crate::config::{strip_sensitive_json, ConfigStore, APP_VERSION};
use reqwest::header::{HeaderMap, HeaderValue, ACCEPT, AUTHORIZATION, COOKIE, IF_NONE_MATCH, USER_AGENT};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, RwLock};
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent};
use url::Url;

pub const GLOBAL_LOGIN_URL: &str = "https://www.pathofexile.com/login?redir=%2Ftrade2";
pub const GLOBAL_TRADE_URL: &str = "https://www.pathofexile.com/trade2";
pub const CN_LOGIN_URL: &str = "https://poe.game.qq.com/trade2";
pub const CN_TRADE_URL: &str = "https://poe.game.qq.com/trade2";

static COOKIE_WIN_SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);

/// Build a pure-Rust TLS HTTP client (`rustls` + `webpki-roots`), immune to Windows root cert expiry.
pub fn build_rustls_client(timeout_secs: u64) -> reqwest::Client {
    reqwest::Client::builder()
        .timeout(Duration::from_secs(timeout_secs))
        .connect_timeout(Duration::from_secs(8))
        .user_agent(format!("PoE2LabOverlay/{APP_VERSION} (Windows NT 10.0; Win64; x64)"))
        .build()
        .unwrap_or_else(|_| reqwest::Client::new())
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct AuthState {
    pub authenticated: bool,
    pub logged_in: bool,
    pub checked: bool,
    pub user: Option<Value>,
    pub quota: Option<Value>,
    pub notifications: Value,
    pub bonus_text_quota: u32,
    pub bonus_vision_quota: u32,
    pub badges: Vec<Value>,
    pub equipped_badge: String,
    pub equipped_badge_label: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PoesessidCapturedEvent {
    pub realm: String,
    pub masked: String,
    pub valid: bool,
    pub leagues_count: usize,
    pub message: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ManifestCheckResult {
    pub ok: bool,
    pub not_modified: bool,
    pub current_version: String,
    pub latest_version: String,
    pub has_update: bool,
    pub manifest: Option<Value>,
    pub etag: Option<String>,
    pub error: Option<String>,
}

#[derive(Clone)]
pub struct AuthCloudService {
    http: reqwest::Client,
    cfg: ConfigStore,
    auth_state: Arc<RwLock<AuthState>>,
    manifest_etag: Arc<RwLock<Option<String>>>,
    last_manifest: Arc<RwLock<Option<Value>>>,
    cookie_login_cancel: Arc<RwLock<Option<Arc<AtomicBool>>>>,
    active_cookie_window_label: Arc<RwLock<Option<String>>>,
}

impl AuthCloudService {
    pub fn new(cfg: ConfigStore) -> Self {
        Self {
            http: build_rustls_client(18),
            cfg,
            auth_state: Arc::new(RwLock::new(AuthState {
                notifications: json!({ "unread_count": 0, "celebration": null }),
                ..Default::default()
            })),
            manifest_etag: Arc::new(RwLock::new(None)),
            last_manifest: Arc::new(RwLock::new(None)),
            cookie_login_cancel: Arc::new(RwLock::new(None)),
            active_cookie_window_label: Arc::new(RwLock::new(None)),
        }
    }

    pub fn http(&self) -> &reqwest::Client {
        &self.http
    }

    fn base_url(&self) -> String {
        self.cfg.get().server_url.trim_end_matches('/').to_string()
    }

    fn auth_token(&self) -> String {
        self.cfg.get().auth_token.trim().to_string()
    }

    async fn request_json(
        &self,
        method: reqwest::Method,
        path: &str,
        body: Option<Value>,
        token_override: Option<&str>,
        timeout_secs: u64,
    ) -> Result<(u16, Value), String> {
        let url = format!("{}{}", self.base_url(), path);
        let mut req = self
            .http
            .request(method, &url)
            .timeout(Duration::from_secs(timeout_secs))
            .header(ACCEPT, "application/json");

        let tok = token_override
            .map(|s| s.to_string())
            .unwrap_or_else(|| self.auth_token());
        if !tok.is_empty() {
            req = req.header(AUTHORIZATION, format!("Bearer {tok}"));
        }
        if let Some(b) = body {
            req = req.json(&b);
        }

        let resp = req
            .send()
            .await
            .map_err(|e| format!("网络连接失败：{e}"))?;
        let status = resp.status().as_u16();
        let text = resp.text().await.unwrap_or_default();
        let parsed = if text.trim().is_empty() {
            json!({})
        } else {
            serde_json::from_str::<Value>(&text).unwrap_or_else(|_| json!({ "raw": text }))
        };
        Ok((status, parsed))
    }

    pub fn get_cached_auth(&self) -> AuthState {
        self.auth_state.read().unwrap_or_else(|e| e.into_inner()).clone()
    }

    fn build_authed_state(user: Option<Value>, quota: Option<Value>, notifications: Option<Value>) -> AuthState {
        let authed = user.as_ref().map(|u| u.is_object()).unwrap_or(false);
        let bonus_text = user
            .as_ref()
            .and_then(|u| u.get("bonus_text_quota"))
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as u32;
        let bonus_vision = user
            .as_ref()
            .and_then(|u| u.get("bonus_vision_quota"))
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as u32;
        let badges = user
            .as_ref()
            .and_then(|u| u.get("badges"))
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default();
        let equipped_badge = user
            .as_ref()
            .and_then(|u| u.get("equipped_badge"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        let equipped_badge_label = user
            .as_ref()
            .and_then(|u| u.get("equipped_badge_label"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();

        AuthState {
            authenticated: authed,
            logged_in: authed,
            checked: true,
            user,
            quota,
            notifications: notifications.unwrap_or_else(|| json!({ "unread_count": 0, "celebration": null })),
            bonus_text_quota: bonus_text,
            bonus_vision_quota: bonus_vision,
            badges,
            equipped_badge,
            equipped_badge_label,
        }
    }

    // ------------------------------------------------------------------------
    // PoE2 Lab Account Auth (/api/auth/login, /api/auth/me, /api/auth/logout)
    // ------------------------------------------------------------------------

    pub async fn login(&self, username: &str, password: &str) -> Result<Value, String> {
        let ident = username.trim();
        if ident.is_empty() || password.is_empty() {
            return Ok(json!({ "ok": false, "error": "请输入流放实验室网页版用户名（或邮箱）与密码" }));
        }
        let (code, data) = self
            .request_json(
                reqwest::Method::POST,
                "/api/auth/login",
                Some(json!({ "username": ident, "password": password })),
                Some(""),
                14,
            )
            .await?;

        if code == 200 && data.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            if let Some(tok) = data.get("token").and_then(|v| v.as_str()) {
                let uname = data
                    .get("user")
                    .and_then(|u| u.get("username"))
                    .and_then(|v| v.as_str())
                    .unwrap_or(ident)
                    .to_string();
                let _ = self.cfg.update_fn(|c| {
                    c.auth_token = tok.trim().to_string();
                    c.auth_username = uname.clone();
                });
                let me = self.refresh_me().await;
                let st = if me.authenticated {
                    me
                } else {
                    let fallback = Self::build_authed_state(
                        data.get("user").cloned(),
                        data.get("quota").cloned(),
                        data.get("notifications").cloned(),
                    );
                    *self.auth_state.write().unwrap_or_else(|e| e.into_inner()) = fallback.clone();
                    fallback
                };
                return Ok(json!({
                    "ok": true,
                    "account": st,
                    "message": format!("欢迎回来，{uname}！")
                }));
            }
        }

        let err = data
            .get("detail")
            .or_else(|| data.get("error"))
            .and_then(|v| v.as_str())
            .unwrap_or("用户名或密码错误");
        Ok(json!({ "ok": false, "error": err }))
    }

    pub async fn refresh_me(&self) -> AuthState {
        let tok = self.auth_token();
        match self
            .request_json(reqwest::Method::GET, "/api/auth/me", None, Some(&tok), 12)
            .await
        {
            Ok((200, data)) => {
                let authed = data.get("authenticated").and_then(|v| v.as_bool()).unwrap_or(false);
                if !tok.is_empty() && !authed {
                    let _ = self.cfg.update_fn(|c| {
                        c.auth_token.clear();
                        c.auth_username.clear();
                    });
                } else if authed {
                    if let Some(uname) = data
                        .get("user")
                        .and_then(|u| u.get("username"))
                        .and_then(|v| v.as_str())
                    {
                        let _ = self.cfg.update_fn(|c| {
                            c.auth_username = uname.to_string();
                        });
                    }
                }
                let next = if authed {
                    Self::build_authed_state(
                        data.get("user").cloned(),
                        data.get("quota").cloned(),
                        data.get("notifications").cloned(),
                    )
                } else {
                    Self::build_authed_state(None, data.get("quota").cloned(), None)
                };
                *self.auth_state.write().unwrap_or_else(|e| e.into_inner()) = next.clone();
                next
            }
            _ => self.get_cached_auth(),
        }
    }

    pub async fn logout(&self) -> Value {
        let tok = self.auth_token();
        if !tok.is_empty() {
            let _ = self
                .request_json(reqwest::Method::POST, "/api/auth/logout", None, Some(&tok), 6)
                .await;
        }
        let _ = self.cfg.update_fn(|c| {
            c.auth_token.clear();
            c.auth_username.clear();
        });
        let empty = Self::build_authed_state(None, None, None);
        *self.auth_state.write().unwrap_or_else(|e| e.into_inner()) = empty.clone();
        json!({ "ok": true, "account": empty, "message": "已安全退出账号" })
    }

    // ------------------------------------------------------------------------
    // Cloud Vault Sync (GET/PUT /api/desktop/vault, fallback /api/desktop/cloud_vault)
    // ------------------------------------------------------------------------

    pub async fn pull_cloud_vault(&self) -> Result<Value, String> {
        if self.auth_token().is_empty() {
            return Ok(json!({
                "ok": false,
                "needs_login": true,
                "error": "免费登录流放实验室账号后即可一键跨设备同步云端资产与配置！"
            }));
        }
        let (mut code, mut data) = self
            .request_json(reqwest::Method::GET, "/api/desktop/vault", None, None, 15)
            .await?;
        if code == 404 {
            let fb = self
                .request_json(reqwest::Method::GET, "/api/desktop/cloud_vault", None, None, 15)
                .await?;
            code = fb.0;
            data = fb.1;
        }
        if code == 401 {
            return Ok(json!({ "ok": false, "needs_login": true, "error": "登录已过期，请重新登录。" }));
        }
        if code != 200 || !data.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("拉取云端数据失败");
            return Ok(json!({ "ok": false, "error": err }));
        }

        let vault = data.get("vault").cloned().unwrap_or_else(|| json!({}));
        let synced_at = chrono::Local::now().format("%m-%d %H:%M").to_string();

        // Merge safe fields into local config (NEVER touches local POESESSID!)
        let mut patch = serde_json::Map::new();
        patch.insert("cloud_last_sync".to_string(), json!(synced_at));
        if let Some(alerts) = vault.get("price_alerts").and_then(|v| v.as_array()) {
            if !alerts.is_empty() {
                patch.insert("price_alerts".to_string(), Value::Array(alerts.iter().take(15).cloned().collect()));
            }
        }
        if let Some(fp) = vault.get("filter_preset").filter(|v| v.is_object()) {
            patch.insert("cloud_filter_preset".to_string(), fp.clone());
        }
        if let Some(prefs) = vault.get("overlay_prefs").and_then(|v| v.as_object()) {
            for k in [
                "hud_opacity",
                "hud_layout",
                "hud_fields",
                "active_strategy_id",
                "price_patch_options",
                "live_price_ticker",
                "live_price_watchlist",
                "custom_font",
                "vfx_profile",
                "expedition_bd_avoid",
            ] {
                if let Some(val) = prefs.get(k) {
                    patch.insert(k.to_string(), strip_sensitive_json(val));
                }
            }
        }
        let _ = self.cfg.update_patch(Value::Object(patch));

        Ok(json!({
            "ok": true,
            "vault": vault,
            "synced_at": synced_at,
            "message": format!("云端漫游同步完成（{synced_at}）！")
        }))
    }

    pub async fn push_cloud_vault(&self, extra_sections: Option<Value>) -> Result<Value, String> {
        if self.auth_token().is_empty() {
            return Ok(json!({
                "ok": false,
                "needs_login": true,
                "error": "免费登录流放实验室账号后即可云端备份不丢档！"
            }));
        }
        let c = self.cfg.get();
        let mut payload = json!({
            "campaign": {
                "active": c.campaign_active_char,
                "chars": c.campaign_chars,
            },
            "price_alerts": c.price_alerts,
            "pob_profile": {
                "pob_code": c.pob_code.chars().take(16000).collect::<String>(),
                "pob_class": c.pob_class,
                "pob_skill": c.pob_skill,
                "pob_level": c.pob_level,
            },
            "overlay_prefs": {
                "hud_opacity": c.hud_opacity,
                "hud_layout": c.hud_layout,
                "hud_fields": c.hud_fields,
                "active_strategy_id": c.active_strategy_id,
                "price_patch_options": c.price_patch_options,
                "live_price_ticker": c.live_price_ticker,
                "live_price_watchlist": c.live_price_watchlist,
                "custom_font": c.custom_font,
                "vfx_profile": c.vfx_profile,
                "expedition_bd_avoid": c.expedition_bd_avoid,
            }
        });
        if let Some(Value::Object(extra_map)) = extra_sections {
            if let Value::Object(ref mut base_map) = payload {
                for (k, v) in extra_map {
                    base_map.insert(k, v);
                }
            }
        }
        // Strictly strip any sensitive credentials before upload!
        let sanitized = strip_sensitive_json(&payload);

        let (mut code, mut data) = self
            .request_json(reqwest::Method::PUT, "/api/desktop/vault", Some(sanitized.clone()), None, 15)
            .await?;
        if code == 404 || code == 405 {
            let fb = self
                .request_json(reqwest::Method::POST, "/api/desktop/cloud_vault", Some(sanitized), None, 15)
                .await?;
            code = fb.0;
            data = fb.1;
        }
        if code == 401 {
            return Ok(json!({ "ok": false, "needs_login": true, "error": "登录状态已失效，请重新登录。" }));
        }
        if code != 200 || !data.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("云端同步保存失败");
            return Ok(json!({ "ok": false, "error": err }));
        }
        let synced_at = chrono::Local::now().format("%m-%d %H:%M").to_string();
        let _ = self.cfg.update_fn(|cfg| cfg.cloud_last_sync = synced_at.clone());
        Ok(json!({
            "ok": true,
            "synced_at": synced_at,
            "message": format!("已安全备份配置至云端（{synced_at}）！")
        }))
    }

    // ------------------------------------------------------------------------
    // Community Hub Proxy (/api/community/shares)
    // ------------------------------------------------------------------------

    pub async fn community_list_shares(
        &self,
        category: Option<&str>,
        realm: Option<&str>,
        sort: Option<&str>,
        q: Option<&str>,
        page: Option<u32>,
        limit: Option<u32>,
    ) -> Result<Value, String> {
        let mut qs = Vec::new();
        if let Some(c) = category.filter(|s| !s.trim().is_empty()) {
            qs.push(format!("category={}", urlencoding::encode(c.trim())));
        }
        if let Some(r) = realm.filter(|s| !s.trim().is_empty()) {
            qs.push(format!("realm={}", urlencoding::encode(r.trim())));
        }
        if let Some(s) = sort.filter(|s| !s.trim().is_empty()) {
            qs.push(format!("sort={}", urlencoding::encode(s.trim())));
        }
        if let Some(query) = q.filter(|s| !s.trim().is_empty()) {
            qs.push(format!("q={}", urlencoding::encode(query.trim())));
        }
        if let Some(p) = page {
            qs.push(format!("page={}", p.max(1)));
        }
        if let Some(l) = limit {
            qs.push(format!("limit={}", l.clamp(1, 50)));
        }
        let path = if qs.is_empty() {
            "/api/community/shares".to_string()
        } else {
            format!("/api/community/shares?{}", qs.join("&"))
        };
        let (code, data) = self
            .request_json(reqwest::Method::GET, &path, None, None, 14)
            .await?;
        if code == 200 {
            Ok(data)
        } else {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("加载社区广场失败");
            Ok(json!({ "ok": false, "error": err, "items": [] }))
        }
    }

    pub async fn community_get_share(&self, share_code: &str) -> Result<Value, String> {
        let code_enc = urlencoding::encode(share_code.trim());
        let (code, data) = self
            .request_json(reqwest::Method::GET, &format!("/api/community/shares/{code_enc}"), None, None, 12)
            .await?;
        if code == 200 {
            Ok(data)
        } else {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("找不到该分享方案");
            Ok(json!({ "ok": false, "error": err }))
        }
    }

    pub async fn community_publish_share(&self, payload: Value) -> Result<Value, String> {
        if self.auth_token().is_empty() {
            return Ok(json!({ "ok": false, "needs_login": true, "error": "登录后即可发布方案到社区共建广场！" }));
        }
        let safe_body = strip_sensitive_json(&payload);
        let (code, data) = self
            .request_json(reqwest::Method::POST, "/api/community/shares", Some(safe_body), None, 18)
            .await?;
        if code == 200 || code == 201 {
            Ok(data)
        } else {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("发布社区分享失败");
            Ok(json!({ "ok": false, "needs_login": code == 401, "error": err }))
        }
    }

    pub async fn community_action(&self, share_code: &str, action: &str, body: Option<Value>) -> Result<Value, String> {
        let code_enc = urlencoding::encode(share_code.trim());
        let path = match action {
            "like" => format!("/api/community/shares/{code_enc}/like"),
            "import" => format!("/api/community/shares/{code_enc}/import"),
            "report" => format!("/api/community/shares/{code_enc}/report"),
            _ => return Err(format!("unknown community action: {action}")),
        };
        let (code, data) = self
            .request_json(reqwest::Method::POST, &path, Some(body.unwrap_or_else(|| json!({}))), None, 12)
            .await?;
        if code == 200 || code == 201 {
            Ok(data)
        } else {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("操作失败");
            Ok(json!({ "ok": false, "needs_login": code == 401, "error": err }))
        }
    }

    // ------------------------------------------------------------------------
    // Wishes & Notifications
    // ------------------------------------------------------------------------

    pub async fn wishes_find_similar(&self, q: &str, category: Option<&str>) -> Result<Value, String> {
        let q_trim = q.trim();
        if q_trim.chars().count() < 2 {
            return Ok(json!({ "ok": true, "items": [] }));
        }
        let mut qs = format!("q={}", urlencoding::encode(q_trim));
        if let Some(cat) = category.filter(|s| !s.trim().is_empty()) {
            qs.push_str(&format!("&category={}", urlencoding::encode(cat.trim())));
        }
        let (code, data) = self
            .request_json(reqwest::Method::GET, &format!("/api/wishes/similar?{qs}"), None, None, 10)
            .await?;
        if code == 200 {
            Ok(data)
        } else {
            Ok(json!({ "ok": false, "items": [], "error": "检索相似许愿失败" }))
        }
    }

    pub async fn wishes_submit(&self, mut payload: Value) -> Result<Value, String> {
        if self.auth_token().is_empty() {
            return Ok(json!({ "ok": false, "needs_login": true, "error": "登录后即可提交许愿并接收进度通知！" }));
        }
        if let Value::Object(ref mut m) = payload {
            m.entry("source_client").or_insert_with(|| json!("desktop"));
            m.entry("client_version").or_insert_with(|| json!(APP_VERSION));
        }
        let safe_body = strip_sensitive_json(&payload);
        let (code, data) = self
            .request_json(reqwest::Method::POST, "/api/wishes", Some(safe_body), None, 18)
            .await?;
        if code == 200 || code == 201 {
            Ok(data)
        } else {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("提交许愿失败");
            Ok(json!({ "ok": false, "needs_login": code == 401, "error": err }))
        }
    }

    pub async fn wishes_vote(&self, wish_id: i64) -> Result<Value, String> {
        if self.auth_token().is_empty() {
            return Ok(json!({ "ok": false, "needs_login": true, "error": "登录后即可为提案 +1 助力！" }));
        }
        let (code, data) = self
            .request_json(reqwest::Method::POST, &format!("/api/wishes/{wish_id}/vote"), Some(json!({})), None, 10)
            .await?;
        if code == 200 {
            Ok(data)
        } else {
            let err = data.get("detail").or_else(|| data.get("error")).and_then(|v| v.as_str()).unwrap_or("助力失败");
            Ok(json!({ "ok": false, "needs_login": code == 401, "error": err }))
        }
    }

    pub async fn notifications_list(&self, only_unread: bool, limit: u32) -> Result<Value, String> {
        if self.auth_token().is_empty() {
            return Ok(json!({ "ok": true, "unread_count": 0, "items": [] }));
        }
        let path = format!(
            "/api/notifications?only_unread={}&limit={}",
            if only_unread { "true" } else { "false" },
            limit.clamp(1, 50)
        );
        let (code, data) = self
            .request_json(reqwest::Method::GET, &path, None, None, 10)
            .await?;
        if code == 200 {
            Ok(data)
        } else {
            Ok(json!({ "ok": false, "unread_count": 0, "items": [] }))
        }
    }

    // ------------------------------------------------------------------------
    // Manifest Update Check (/api/workshop/desktop_manifest) + 1-Click Updater
    // ------------------------------------------------------------------------

    fn extract_latest_version(manifest: &Value) -> String {
        let core = manifest
            .get("core_version")
            .or_else(|| manifest.get("version"))
            .and_then(|v| v.as_str())
            .unwrap_or(APP_VERSION)
            .trim();
        let hotfix = manifest
            .get("hotfix_version")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim();
        if !hotfix.is_empty() && compare_semver(hotfix, core).is_gt() {
            hotfix.to_string()
        } else if !core.is_empty() {
            core.to_string()
        } else {
            APP_VERSION.to_string()
        }
    }

    pub async fn check_desktop_manifest(&self, force: bool) -> ManifestCheckResult {
        let base = self.base_url();
        let url = if force {
            let ts = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_millis())
                .unwrap_or(0);
            format!("{base}/api/workshop/desktop_manifest?_t={ts}")
        } else {
            format!("{base}/api/workshop/desktop_manifest")
        };

        let mut req = self
            .http
            .get(&url)
            .timeout(Duration::from_secs(12))
            .header(ACCEPT, "application/json")
            .header(reqwest::header::CACHE_CONTROL, "no-cache");

        // Only send If-None-Match on background (non-forced) checks AND only when we have a cached manifest!
        if !force {
            let has_cached = self
                .last_manifest
                .read()
                .unwrap_or_else(|e| e.into_inner())
                .is_some();
            if has_cached {
                if let Some(etag) = self
                    .manifest_etag
                    .read()
                    .unwrap_or_else(|e| e.into_inner())
                    .clone()
                {
                    if let Ok(hv) = HeaderValue::from_str(&etag) {
                        req = req.header(IF_NONE_MATCH, hv);
                    }
                }
            }
        }

        match req.send().await {
            Ok(resp) => {
                let status = resp.status().as_u16();
                let new_etag = resp
                    .headers()
                    .get("etag")
                    .and_then(|v| v.to_str().ok())
                    .map(|s| s.to_string());
                if status == 304 {
                    let cached_m = self
                        .last_manifest
                        .read()
                        .unwrap_or_else(|e| e.into_inner())
                        .clone();
                    let latest = cached_m
                        .as_ref()
                        .map(Self::extract_latest_version)
                        .unwrap_or_else(|| APP_VERSION.to_string());
                    let has_update = compare_semver(&latest, APP_VERSION).is_gt();
                    return ManifestCheckResult {
                        ok: true,
                        not_modified: true,
                        current_version: APP_VERSION.to_string(),
                        latest_version: latest,
                        has_update,
                        manifest: cached_m,
                        etag: self.manifest_etag.read().unwrap_or_else(|e| e.into_inner()).clone(),
                        error: None,
                    };
                }
                if let Some(ref et) = new_etag {
                    *self.manifest_etag.write().unwrap_or_else(|e| e.into_inner()) = Some(et.clone());
                }
                let txt = resp.text().await.unwrap_or_default();
                if status == 200 {
                    if let Ok(manifest) = serde_json::from_str::<Value>(&txt) {
                        let latest = Self::extract_latest_version(&manifest);
                        let has_update = compare_semver(&latest, APP_VERSION).is_gt();
                        *self.last_manifest.write().unwrap_or_else(|e| e.into_inner()) =
                            Some(manifest.clone());
                        return ManifestCheckResult {
                            ok: true,
                            not_modified: false,
                            current_version: APP_VERSION.to_string(),
                            latest_version: latest,
                            has_update,
                            manifest: Some(manifest),
                            etag: new_etag,
                            error: None,
                        };
                    }
                }
                ManifestCheckResult {
                    ok: false,
                    not_modified: false,
                    current_version: APP_VERSION.to_string(),
                    latest_version: APP_VERSION.to_string(),
                    has_update: false,
                    manifest: None,
                    etag: new_etag,
                    error: Some(format!("更新接口返回异常 HTTP {status}")),
                }
            }
            Err(e) => ManifestCheckResult {
                ok: false,
                not_modified: false,
                current_version: APP_VERSION.to_string(),
                latest_version: APP_VERSION.to_string(),
                has_update: false,
                manifest: None,
                etag: None,
                error: Some(format!("无法连接更新服务器：{e}")),
            },
        }
    }

    /// Downloads the latest official Inno Setup installer (`PoE2Lab_Overlay_Setup.exe`),
    /// verifies its SHA-256 against `desktop_manifest.json`, emits live `"update-progress"` events,
    /// and launches silent seamless upgrade (`/SILENT /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS`).
    pub async fn download_and_install_update(&self, app: &AppHandle) -> Result<Value, String> {
        use sha2::{Digest, Sha256};
        use std::io::Write;

        let emit_prog = |stage: &str, percent: u8, dl_mb: f64, tot_mb: f64, message: &str| {
            let _ = app.emit(
                "update-progress",
                json!({
                    "stage": stage,
                    "percent": percent,
                    "downloaded_mb": (dl_mb * 100.0).round() / 100.0,
                    "total_mb": (tot_mb * 100.0).round() / 100.0,
                    "message": message
                }),
            );
        };

        emit_prog("checking", 2, 0.0, 0.0, "正在获取最新版本信息...");
        let check = self.check_desktop_manifest(true).await;
        if !check.ok {
            return Err(check.error.unwrap_or_else(|| "无法连接更新服务器".to_string()));
        }
        if !check.has_update {
            return Err("当前没有可用的新版安装包".into());
        }
        let manifest = check
            .manifest
            .ok_or_else(|| "服务器未返回有效的更新清单".to_string())?;
        let target_ver = check.latest_version.clone();

        let rel_url = manifest
            .get("setup_url")
            .or_else(|| manifest.get("core_exe_url"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim();
        if rel_url.is_empty() {
            return Err("更新清单缺少安装包地址，请稍后重试。".into());
        }
        let mirror_base = manifest
            .get("mirror_base_url")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .trim_end_matches('/');
        let dl_url = if rel_url.starts_with("http://") || rel_url.starts_with("https://") {
            rel_url.to_string()
        } else if !mirror_base.is_empty() {
            format!("{mirror_base}{rel_url}")
        } else {
            format!("{}{rel_url}", self.base_url())
        };

        let expected_sha = manifest
            .get("setup_sha256")
            .or_else(|| manifest.get("core_exe_sha256"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase();
        let expected_size = manifest
            .get("setup_size_bytes")
            .or_else(|| manifest.get("core_exe_size_bytes"))
            .and_then(|v| v.as_u64())
            .unwrap_or(0);
        if expected_size == 0 || expected_sha.len() != 64 || !expected_sha.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err("更新清单缺少有效的文件大小或 SHA-256 校验值。".into());
        }
        if !dl_url.starts_with("https://") {
            return Err("自动更新需要 HTTPS 下载地址。".into());
        }

        emit_prog(
            "downloading",
            5,
            0.0,
            expected_size as f64 / (1024.0 * 1024.0),
            &format!("正在下载 v{target_ver} 官方升级安装包..."),
        );

        let dl_client = build_rustls_client(300);
        let mut resp = dl_client
            .get(&dl_url)
            .send()
            .await
            .map_err(|e| format!("下载安装包失败：{e}"))?;
        if !resp.status().is_success() {
            return Err(format!("下载安装包返回异常 HTTP {}", resp.status().as_u16()));
        }

        if resp.url().scheme() != "https" || resp.content_length().is_some_and(|n| n != expected_size) {
            return Err("安装包下载地址或文件长度与更新要求不符。".into());
        }
        let total_bytes = expected_size;
        let total_mb = total_bytes as f64 / (1024.0 * 1024.0);

        let safe_ver: String = target_ver
            .chars()
            .map(|c| if c.is_ascii_alphanumeric() || c == '.' { c } else { '_' })
            .collect();
        let dst_path = std::env::temp_dir().join(format!("PoE2Lab_Overlay_Setup_v{safe_ver}.exe"));
        let mut file = tempfile::NamedTempFile::new()
            .map_err(|e| format!("无法创建临时安装包文件：{e}"))?;
        let mut hasher = Sha256::new();
        let mut downloaded: u64 = 0;
        let mut last_emit = std::time::Instant::now();

        while let Some(chunk) = resp
            .chunk()
            .await
            .map_err(|e| format!("下载流中断：{e}"))?
        {
            if chunk.len() as u64 > expected_size - downloaded {
                return Err("下载内容超出更新清单声明的大小。".into());
            }
            file.write_all(&chunk)
                .map_err(|e| format!("写入安装包失败：{e}"))?;
            hasher.update(&chunk);
            downloaded += chunk.len() as u64;

            if last_emit.elapsed() >= Duration::from_millis(120) {
                let dl_mb = downloaded as f64 / (1024.0 * 1024.0);
                let pct = ((downloaded as f64 / total_bytes as f64) * 88.0)
                    .round()
                    .clamp(5.0, 93.0) as u8;
                emit_prog(
                    "downloading",
                    pct,
                    dl_mb,
                    total_mb,
                    &format!("正在下载 v{target_ver}：{dl_mb:.1} MB / {total_mb:.1} MB"),
                );
                last_emit = std::time::Instant::now();
            }
        }
        file.flush().map_err(|e| format!("刷新安装包磁盘缓存失败：{e}"))?;

        emit_prog(
            "verifying",
            95,
            downloaded as f64 / (1024.0 * 1024.0),
            total_mb,
            "正在校验 SHA-256 签名完整性...",
        );
        let actual_sha = format!("{:x}", hasher.finalize());
        if downloaded != expected_size || actual_sha != expected_sha {
            return Err("安装包大小或 SHA-256 校验失败，请重试或通过官网手动下载。".into());
        }

        file.persist(&dst_path)
            .map_err(|e| format!("准备安装包失败：{e}"))?;

        emit_prog(
            "launching",
            100,
            downloaded as f64 / (1024.0 * 1024.0),
            total_mb,
            &format!("v{target_ver} 校验通过，正在启动自动覆盖升级并重启..."),
        );

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const DETACHED_PROCESS: u32 = 0x0000_0008;
            std::process::Command::new(&dst_path)
                .args([
                    "/SILENT",
                    "/CLOSEAPPLICATIONS",
                    "/RESTARTAPPLICATIONS",
                    "/NORESTART",
                ])
                .creation_flags(DETACHED_PROCESS)
                .spawn()
                .map_err(|e| format!("启动升级安装包失败：{e}"))?;
        }

        Ok(json!({
            "ok": true,
            "version": target_ver,
            "installer_path": dst_path.to_string_lossy().into_owned(),
            "sha256": actual_sha,
            "message": format!("已启动 v{target_ver} 自动升级程序，完成后将自动重启流放实验室！")
        }))
    }

    // ------------------------------------------------------------------------
    // POESESSID Verification & Native WebView2 1-Click Auto-Extractor
    // ------------------------------------------------------------------------

    pub async fn verify_poesessid(&self, realm: &str, cookie_val: &str) -> (bool, usize, String) {
        let clean = cookie_val.trim();
        if clean.len() < 16 {
            return (false, 0, "POESESSID 格式过短，请完整登录".to_string());
        }
        let is_cn = realm.eq_ignore_ascii_case("cn");
        let verify_url = if is_cn {
            "https://poe.game.qq.com/my-account"
        } else {
            "https://www.pathofexile.com/my-account"
        };
        let mut headers = HeaderMap::new();
        headers.insert(ACCEPT, HeaderValue::from_static("text/html,application/json;q=0.9,*/*;q=0.8"));
        headers.insert(
            USER_AGENT,
            HeaderValue::from_static("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0"),
        );
        if let Ok(ck) = HeaderValue::from_str(&format!("POESESSID={clean}")) {
            headers.insert(COOKIE, ck);
        }

        // Disable auto-redirect so unauthenticated 302 -> /login is cleanly detected!
        let no_redir_client = reqwest::Client::builder()
            .redirect(reqwest::redirect::Policy::none())
            .timeout(Duration::from_secs(10))
            .connect_timeout(Duration::from_secs(8))
            .build()
            .unwrap_or_else(|_| self.http.clone());

        match no_redir_client.get(verify_url).headers(headers).send().await {
            Ok(resp) => {
                let status = resp.status().as_u16();
                if status == 200 {
                    return (true, 1, "官方账号登录态校验通过".to_string());
                }
                if status == 401 || (300..400).contains(&status) {
                    let loc = resp
                        .headers()
                        .get("location")
                        .and_then(|v| v.to_str().ok())
                        .unwrap_or("");
                    if !is_cn && (loc.contains("/account/view-profile") || loc.contains("/my-account")) {
                        return (true, 1, "官方账号登录态校验通过".to_string());
                    }
                    return (false, 0, format!("尚未登录或 Cookie 已过期 (HTTP {status})"));
                }
                if status == 403 && !is_cn {
                    // Cloudflare challenge on direct HTTP client — accept valid-length cookie from live WebView2
                    return (
                        true,
                        0,
                        "已本地保存（Cloudflare 防护跳过直验，将在查价时生效）".to_string(),
                    );
                }
                (false, 0, format!("Cookie 校验异常 (HTTP {status})"))
            }
            Err(e) => {
                if !is_cn {
                    (true, 0, format!("已本地保存（国际服直验跳过：{e}）"))
                } else {
                    (false, 0, format!("无法连接国服校验接口：{e}"))
                }
            }
        }
    }

    pub fn cancel_poesessid_login(&self, app: &AppHandle) -> bool {
        if let Some(flag) = self.cookie_login_cancel.write().unwrap_or_else(|e| e.into_inner()).take() {
            flag.store(true, Ordering::Release);
        }
        let prev_label = self
            .active_cookie_window_label
            .write()
            .unwrap_or_else(|e| e.into_inner())
            .take();
        if let Some(lbl) = prev_label {
            if let Some(win) = app.get_webview_window(&lbl) {
                let _ = win.close();
                return true;
            }
        }
        if let Some(win) = app.get_webview_window("cookie_login") {
            let _ = win.close();
            return true;
        }
        false
    }

    /// Opens a native WebView2 window pointed at the official Trade2 login portal
    /// (Global GGG/Steam or CN WeChat/QQ QR scan).
    /// MUST be called from an `async` Tauri command so Windows WebView2 COM creation never deadlocks!
    /// Polls `ICoreWebView2_2::CookieManager()::GetCookies` + checks real post-login navigation URL
    /// and `/my-account` auth status (avoiding premature capture of logged-out guest POESESSID cookies!).
    pub async fn open_poesessid_login_window(&self, app: &AppHandle, realm: &str) -> Result<Value, String> {
        let norm_realm = if realm.eq_ignore_ascii_case("cn") { "cn" } else { "global" }.to_string();
        let target_url = if norm_realm == "cn" { CN_LOGIN_URL } else { GLOBAL_LOGIN_URL };
        let cookie_root_url = if norm_realm == "cn" {
            "https://poe.game.qq.com/"
        } else {
            "https://www.pathofexile.com/"
        };
        let parsed_url = Url::parse(target_url).map_err(|e| format!("invalid trade url: {e}"))?;

        // Cancel any previous login session cleanly & use a fresh unique window label to prevent HWND race
        self.cancel_poesessid_login(app);
        let seq = COOKIE_WIN_SEQ.fetch_add(1, Ordering::Relaxed);
        let win_label = format!("cookie_login_{seq}");

        let cancel_flag = Arc::new(AtomicBool::new(false));
        *self.cookie_login_cancel.write().unwrap_or_else(|e| e.into_inner()) = Some(cancel_flag.clone());
        *self.active_cookie_window_label.write().unwrap_or_else(|e| e.into_inner()) = Some(win_label.clone());

        let title = if norm_realm == "cn" {
            "腾讯国服官方市集登录（支持微信/QQ扫码 · 登录后自动获取 POESESSID）"
        } else {
            "国际服官方市集登录（支持 Steam/GGG 登录 · 成功后自动提取 POESESSID 并关闭）"
        };

        let win = WebviewWindowBuilder::new(app, &win_label, WebviewUrl::External(parsed_url))
            .title(title)
            .inner_size(1080.0, 780.0)
            .center()
            .resizable(true)
            .focused(true)
            .build()
            .map_err(|e| format!("无法打开官方登录窗口：{e}"))?;

        // Track manual cancellation if user closes window before login completes
        let completed_flag = Arc::new(AtomicBool::new(false));
        {
            let c_cancel = cancel_flag.clone();
            let c_done = completed_flag.clone();
            let app_c = app.clone();
            let realm_c = norm_realm.clone();
            win.on_window_event(move |ev| {
                if matches!(ev, WindowEvent::Destroyed | WindowEvent::CloseRequested { .. }) {
                    c_cancel.store(true, Ordering::Release);
                    if !c_done.load(Ordering::Acquire) {
                        let _ = app_c.emit(
                            "poesessid-login-cancelled",
                            json!({ "realm": realm_c }),
                        );
                    }
                }
            });
        }

        // Record existing cookie so we distinguish a fresh login from a stale pre-existing cookie
        let prev_cookie = self.cfg.get_poesessid(&norm_realm);
        let svc = self.clone();
        let app_handle = app.clone();
        let poll_cookie_url = cookie_root_url.to_string();
        let poll_realm = norm_realm.clone();
        let poll_label = win_label.clone();

        tauri::async_runtime::spawn(async move {
            let mut ticks: u32 = 0;
            let mut saw_login_or_external_page = false;

            // Poll every 1.2s up to 10 minutes while window remains open
            while !cancel_flag.load(Ordering::Acquire) && ticks < 500 {
                tokio::time::sleep(Duration::from_millis(1200)).await;
                ticks += 1;
                if cancel_flag.load(Ordering::Acquire) {
                    break;
                }
                let Some(login_win) = app_handle.get_webview_window(&poll_label) else {
                    break;
                };

                // Inspect current navigated URL so we NEVER capture an unauthenticated guest cookie on /login!
                let cur_url_str = login_win.url().map(|u| u.to_string()).unwrap_or_default();
                let cur_low = cur_url_str.to_ascii_lowercase();
                if cur_low.is_empty() || cur_low == "about:blank" {
                    continue;
                }

                let is_on_login_or_oauth = cur_low.contains("/login")
                    || cur_low.contains("/oauth")
                    || cur_low.contains("steamcommunity.com")
                    || cur_low.contains("ptlogin2.qq.com")
                    || cur_low.contains("open.weixin.qq.com")
                    || cur_low.contains("challenges.cloudflare.com")
                    || cur_low.contains("graph.qq.com");
                if is_on_login_or_oauth {
                    saw_login_or_external_page = true;
                    continue;
                }

                let on_target_host = if poll_realm == "cn" {
                    cur_low.contains("poe.game.qq.com")
                } else {
                    cur_low.contains("pathofexile.com")
                };
                if !on_target_host {
                    continue;
                }

                let on_post_login_path = cur_low.contains("/trade2")
                    || cur_low.contains("/my-account")
                    || cur_low.contains("/account/");
                if !on_post_login_path {
                    continue;
                }

                if let Some(found) = extract_poesessid_from_webview(&login_win, &poll_cookie_url).await {
                    let trimmed = found.trim().to_string();
                    if trimmed.len() >= 16 {
                        // On CN: /my-account strictly returns 200 ONLY when truly logged in (401 on guest cookie!)
                        // On Global: verify /my-account OR confirm user returned from /login to /trade2 with fresh cookie
                        let (valid, leagues_count, msg) = svc.verify_poesessid(&poll_realm, &trimmed).await;
                        let is_fresh_global = poll_realm == "global"
                            && saw_login_or_external_page
                            && (trimmed != prev_cookie || ticks >= 2);
                        if valid && (poll_realm == "cn" || saw_login_or_external_page || trimmed != prev_cookie || ticks >= 3) {
                            let _ = svc.cfg.set_poesessid(&poll_realm, &trimmed);
                            completed_flag.store(true, Ordering::Release);
                            cancel_flag.store(true, Ordering::Release);

                            let masked = mask_cookie(&trimmed);
                            let _ = app_handle.emit(
                                "poesessid-captured",
                                PoesessidCapturedEvent {
                                    realm: poll_realm.clone(),
                                    masked,
                                    valid: true,
                                    leagues_count,
                                    message: format!("已自动提取并本地保存 POESESSID！{msg}"),
                                },
                            );
                            let _ = login_win.close();
                            break;
                        } else if is_fresh_global {
                            // Even if global verify hit network/VPN timeout, WebView2 completed /login -> /trade2
                            let _ = svc.cfg.set_poesessid(&poll_realm, &trimmed);
                            completed_flag.store(true, Ordering::Release);
                            cancel_flag.store(true, Ordering::Release);
                            let masked = mask_cookie(&trimmed);
                            let _ = app_handle.emit(
                                "poesessid-captured",
                                PoesessidCapturedEvent {
                                    realm: poll_realm.clone(),
                                    masked,
                                    valid: true,
                                    leagues_count: 0,
                                    message: "已完成官方登录并自动本地保存 POESESSID！".to_string(),
                                },
                            );
                            let _ = login_win.close();
                            break;
                        }
                    }
                }
            }
        });

        Ok(json!({
            "ok": true,
            "realm": norm_realm,
            "url": target_url,
            "window_label": win_label,
            "message": "已打开官方市集登录窗口，请完成登录后将自动提取 POESESSID。"
        }))
    }
}

/// Native Windows WebView2 `ICoreWebView2_2` -> `CookieManager()` -> `GetCookies(url)` extractor.
/// Reads `HttpOnly` `POESESSID` directly from Edge WebView2 COM interface without injecting JS!
#[cfg(windows)]
async fn extract_poesessid_from_webview(win: &tauri::WebviewWindow, url: &str) -> Option<String> {
    use tokio::sync::oneshot;
    use webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2_2;
    use webview2_com::GetCookiesCompletedHandler;
    use windows::Win32::System::Com::CoTaskMemFree;
    use windows_core::{Interface, HSTRING, PWSTR};

    let (tx, rx) = oneshot::channel::<Option<String>>();
    let url_h = HSTRING::from(url);

    let dispatch_res = win.with_webview(move |webview| {
        let tx = std::sync::Mutex::new(Some(tx));
        let send_once = move |val: Option<String>| {
            if let Ok(mut g) = tx.lock() {
                if let Some(sender) = g.take() {
                    let _ = sender.send(val);
                }
            }
        };

        let controller = webview.controller();
        let core = match unsafe { controller.CoreWebView2() } {
            Ok(c) => c,
            Err(_) => {
                send_once(None);
                return;
            }
        };
        let core2: ICoreWebView2_2 = match core.cast() {
            Ok(c2) => c2,
            Err(_) => {
                send_once(None);
                return;
            }
        };
        let cookie_mgr = match unsafe { core2.CookieManager() } {
            Ok(m) => m,
            Err(_) => {
                send_once(None);
                return;
            }
        };

        let send_cb = std::sync::Arc::new(send_once);
        let send_err = send_cb.clone();
        let handler = GetCookiesCompletedHandler::create(Box::new(move |hr, list| {
            let mut found: Option<String> = None;
            if hr.is_ok() {
                if let Some(cookie_list) = list {
                    let mut count: u32 = 0;
                    if unsafe { cookie_list.Count(&mut count) }.is_ok() {
                        for i in 0..count {
                            if let Ok(cookie) = unsafe { cookie_list.GetValueAtIndex(i) } {
                                let mut name_ptr = PWSTR::null();
                                if unsafe { cookie.Name(&mut name_ptr) }.is_ok() && !name_ptr.is_null() {
                                    let name = unsafe { name_ptr.to_string().unwrap_or_default() };
                                    unsafe { CoTaskMemFree(Some(name_ptr.0 as *const _)) };
                                    if name.eq_ignore_ascii_case("POESESSID") {
                                        let mut val_ptr = PWSTR::null();
                                        if unsafe { cookie.Value(&mut val_ptr) }.is_ok() && !val_ptr.is_null() {
                                            let val = unsafe { val_ptr.to_string().unwrap_or_default() };
                                            unsafe { CoTaskMemFree(Some(val_ptr.0 as *const _)) };
                                            if !val.trim().is_empty() {
                                                found = Some(val.trim().to_string());
                                                break;
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            send_cb(found);
            Ok(())
        }));

        if unsafe { cookie_mgr.GetCookies(&url_h, &handler) }.is_err() {
            send_err(None);
        }
    });

    if dispatch_res.is_err() {
        return None;
    }
    tokio::time::timeout(Duration::from_millis(900), rx)
        .await
        .ok()
        .and_then(|r| r.ok())
        .flatten()
}

#[cfg(not(windows))]
async fn extract_poesessid_from_webview(_win: &tauri::WebviewWindow, _url: &str) -> Option<String> {
    None
}

pub fn mask_cookie(raw: &str) -> String {
    let s = raw.trim();
    if s.len() <= 8 {
        return "*".repeat(s.len());
    }
    format!("{}****{}", &s[..4], &s[s.len() - 4..])
}

pub fn compare_semver(a: &str, b: &str) -> std::cmp::Ordering {
    let parse = |s: &str| -> [u32; 4] {
        let mut out = [0u32; 4];
        for (i, tok) in s.trim().trim_start_matches(['v', 'V']).split('.').take(4).enumerate() {
            let digits: String = tok.chars().filter(|c| c.is_ascii_digit()).collect();
            out[i] = digits.parse::<u32>().unwrap_or(0);
        }
        out
    };
    parse(a).cmp(&parse(b))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn semver_comparison_works() {
        assert!(compare_semver("3.0.1", "3.0.0").is_gt());
        assert!(compare_semver("v3.1.0", "3.0.9").is_gt());
        assert!(compare_semver("3.0.0", "3.0.0").is_eq());
        assert!(compare_semver("2.10.6", "3.0.0").is_lt());
    }

    #[test]
    fn mask_cookie_hides_middle() {
        assert_eq!(mask_cookie("abcd12345678wxyz"), "abcd****wxyz");
        assert_eq!(mask_cookie("short"), "*****");
    }
}
