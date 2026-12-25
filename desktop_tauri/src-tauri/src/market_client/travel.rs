//! A user click addresses a short-lived local listing, never a token supplied
//! by the webview. Search/fetch may use a relay; travel never does.
use super::{trade_entries, trade_token, valid_trade_query_id, MarketService, APP_VERSION};
use crate::config::ConfigStore;
use reqwest::header::{HeaderValue, ACCEPT, COOKIE, ORIGIN, REFERER, RETRY_AFTER};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const STALE: &str = "挂单已失效或变更，请重新搜索。";
const LOGIN: &str = "请在主窗口切到对应区服，重新绑定凭证后搜索。";
const CONFIRM_EXPIRED: &str = "确认已失效，请重新点击传送。";
const UNVERIFIED: &str = "市集未确认传送，请检查游戏或打开官盘核对。";
const MAX_AGE: Duration = Duration::from_secs(600);
const FRESH: Duration = Duration::from_secs(45);
const CONFIRM_TTL: Duration = Duration::from_secs(20);
const MAX_ROWS: usize = 512;

pub(super) fn host(realm: &str) -> Result<&'static str, &'static str> {
    match realm {
        "global" => Ok("https://www.pathofexile.com"),
        "cn" => Ok("https://poe.game.qq.com"),
        _ => Err("市集区服无效，请重新选择。"),
    }
}

fn hideout_token(listing: &Value) -> Option<&str> {
    listing["hideout_token"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty() && s.len() <= 16384 && !s.chars().any(char::is_whitespace))
}

pub(super) fn listing_kind(listing: &Value) -> (bool, u64) {
    let fee = listing["fee"]
        .as_u64()
        .or_else(|| listing["fee"].as_str()?.parse().ok())
        .unwrap_or(0);
    let instant = listing["method"]
        .as_str()
        .is_some_and(|m| m.eq_ignore_ascii_case("instant"));
    (fee > 0 || instant || hideout_token(listing).is_some(), fee)
}

pub(super) fn price_amount(price: &Value) -> Option<f64> {
    price["amount"]
        .as_f64()
        .or_else(|| price["amount"].as_str()?.trim().parse().ok())
        .filter(|n| n.is_finite() && *n > 0.0)
}

pub(super) struct Page {
    realm: String,
    league: String,
    query: String,
    session: Option<[u8; 32]>,
    relay: bool,
    fetched: Instant,
}

impl Page {
    pub(super) fn new(realm: &str, league: &str, query: &str, cookie: &str, relay: bool) -> Arc<Self> {
        Arc::new(Self {
            realm: realm.into(),
            league: league.into(),
            query: query.into(),
            session: (!cookie.is_empty()).then(|| Sha256::digest(cookie).into()),
            relay,
            fetched: Instant::now(),
        })
    }

    fn same_league(&self, entry: &Value) -> bool {
        entry["item"]["league"]
            .as_str()
            .is_none_or(|l| l.eq_ignore_ascii_case(&self.league))
    }
}

#[derive(Clone, PartialEq)]
struct Offer {
    seller: String,
    amount: f64,
    currency: String,
    fee: u64,
}

impl Offer {
    fn from_listing(listing: &Value) -> Option<Self> {
        // Some merchant listings omit the seller name. The exact listing ID
        // is still mandatory; a change in seller visibility also requires a refresh.
        let seller = listing["account"]["name"].as_str().unwrap_or_default().trim();
        let amount = price_amount(&listing["price"])?;
        let currency = listing["price"]["currency"].as_str()?.trim();
        if currency.is_empty() {
            return None;
        }
        Some(Self {
            seller: seller.into(),
            amount,
            currency: currency.into(),
            fee: listing_kind(listing).1,
        })
    }
}

#[derive(Clone)]
struct Ticket {
    page: Arc<Page>,
    listing_id: String,
    offer: Offer,
    token: Option<String>,
}

impl Ticket {
    fn refreshed_token(&self, data: &Value) -> Result<String, &'static str> {
        let rows = trade_entries(data, std::slice::from_ref(&self.listing_id)).map_err(|_| STALE)?;
        let row = rows.first().ok_or(STALE)?;
        let listing = &row["listing"];
        if !self.page.same_league(row) || Offer::from_listing(listing).as_ref() != Some(&self.offer) {
            return Err(STALE);
        }
        hideout_token(listing)
            .map(str::to_owned)
            .ok_or("当前挂单缺少传送凭证，请重新绑定本服凭证或前往官盘。")
    }
}

struct Confirmation {
    session: [u8; 32],
    token: String,
    since: Instant,
}

#[derive(Default)]
struct Gate {
    next: Option<Instant>,
    pending: BTreeMap<u64, Confirmation>,
}

impl Gate {
    fn begin(&mut self, id: u64, session: [u8; 32], confirmed: bool) -> Result<Option<String>, &'static str> {
        if self.next.is_some_and(|next| next > Instant::now()) {
            return Err("操作过快，请稍后再试。");
        }
        self.pending.retain(|_, p| p.since.elapsed() < CONFIRM_TTL);
        let pending = self.pending.remove(&id);
        if !confirmed {
            return Ok(None);
        }
        let challenge = pending.filter(|p| p.session == session).ok_or(CONFIRM_EXPIRED)?;
        Ok(Some(challenge.token))
    }
}

#[derive(Default)]
struct Tickets {
    sequence: u64,
    rows: BTreeMap<u64, Ticket>,
}

#[derive(Default)]
pub(super) struct TravelDesk {
    tickets: Mutex<Tickets>,
    // Both overlay windows share this lock. A second click is rejected, not queued.
    gate: tokio::sync::Mutex<Gate>,
}

impl TravelDesk {
    pub(super) fn register(&self, page: &Arc<Page>, entry: &Value) -> (String, bool) {
        let listing = &entry["listing"];
        let listing_id = entry["id"].as_str().unwrap_or_default();
        let Some(offer) = Offer::from_listing(listing) else {
            return Default::default();
        };
        if !page.same_league(entry)
            || !valid_trade_query_id(&page.query)
            || !trade_token(listing_id, 8..=128)
            || !listing_kind(listing).0
        {
            return Default::default();
        }
        let token = if page.relay || page.session.is_none() {
            None
        } else {
            hideout_token(listing).map(str::to_owned)
        };
        let ready = token.is_some();
        let Ok(mut tickets) = self.tickets.lock() else {
            return Default::default();
        };
        while tickets.rows.len() >= MAX_ROWS
            || tickets
                .rows
                .first_key_value()
                .is_some_and(|(_, t)| t.page.fetched.elapsed() >= MAX_AGE)
        {
            tickets.rows.pop_first();
        }
        tickets.sequence += 1;
        let id = tickets.sequence;
        tickets.rows.insert(
            id,
            Ticket {
                page: page.clone(),
                listing_id: listing_id.into(),
                offer,
                token,
            },
        );
        (id.to_string(), ready)
    }

    fn take(&self, id: u64, realm: &str, session: [u8; 32]) -> Result<Ticket, &'static str> {
        let mut tickets = self.tickets.lock().map_err(|_| STALE)?;
        let ticket = tickets.rows.get_mut(&id).ok_or(STALE)?;
        if ticket.page.realm != realm || ticket.page.fetched.elapsed() >= MAX_AGE {
            return Err(STALE);
        }
        if ticket.page.session.is_some_and(|s| s != session) {
            return Err("市集绑定已更换，请重新搜索。");
        }
        // Never reuse an attempted token. A subsequent manual click rechecks the offer.
        let token = ticket
            .token
            .take()
            .filter(|_| ticket.page.fetched.elapsed() < FRESH);
        Ok(Ticket {
            token,
            ..ticket.clone()
        })
    }
}

fn failure(reason: &str) -> Value {
    json!({"ok":false, "need_cookie":reason == LOGIN, "error":reason})
}

fn check_response(status: u16, body: &Value) -> Result<(), &'static str> {
    match status {
        300..=399 | 401 => return Err(LOGIN),
        403 => return Err("市集拒绝访问，请在本服官盘确认登录状态。"),
        404 | 410 => return Err(STALE),
        429 => return Err("市集已限流，请稍后重试。"),
        500..=599 => return Err("市集暂时不可用，请稍后再试。"),
        _ => {}
    }
    if !(200..300).contains(&status) || !body["error"].is_null() || body["ok"] == false {
        // Match known reasons but never surface raw errors, cookies or URLs.
        let msg = body["error"]["message"]
            .as_str()
            .or_else(|| body["error"].as_str())
            .unwrap_or_default()
            .to_lowercase();
        let contains = |words: &[&str]| words.iter().any(|word| msg.contains(word));
        return Err(if contains(&["logged in", "login", "session", "登录", "登入"]) {
            LOGIN
        } else if contains(&["character", "in-game", "in game", "角色", "游戏内"]) {
            "请确认对应账号的角色已进入游戏，并回城镇或自己的藏身处。"
        } else if contains(&["token", "expired", "sold", "unavailable", "过期", "下架", "售出"]) {
            STALE
        } else {
            "市集拒绝传送，请检查角色状态并刷新挂单，或在官盘核对。"
        });
    }
    if !body.is_object() {
        return Err(UNVERIFIED);
    }
    Ok(())
}

fn outcome(data: &Value, confirmed: bool) -> Value {
    match data["success"].as_bool() {
        Some(true) => json!({"ok":true, "message":"市集已受理传送请求，请切回游戏确认。"}),
        Some(false) if !confirmed => json!({
            "ok":false, "confirm":true, "error":"市集尚未受理，仍要前往请在 20 秒内点「确认传送」。"
        }),
        _ => failure(UNVERIFIED),
    }
}

async fn read_response(response: reqwest::Response, gate: &mut Gate) -> Result<Value, &'static str> {
    let status = response.status().as_u16();
    if status == 429 {
        let seconds = response
            .headers()
            .get(RETRY_AFTER)
            .and_then(|h| h.to_str().ok()?.parse::<u32>().ok())
            .unwrap_or(10)
            .max(1);
        gate.next = Some(Instant::now() + Duration::from_secs(seconds.into()));
    }
    let data = response.json::<Value>().await.unwrap_or(Value::Null);
    check_response(status, &data)?;
    Ok(data)
}

fn client(cookie: &str) -> Result<reqwest::Client, &'static str> {
    if cookie.len() < 16 || cookie.contains(';') || !cookie.bytes().all(|b| b.is_ascii_graphic()) {
        return Err(LOGIN);
    }
    let mut auth = HeaderValue::from_str(&format!("POESESSID={cookie}")).map_err(|_| LOGIN)?;
    auth.set_sensitive(true);
    let mut headers = reqwest::header::HeaderMap::new();
    headers.insert(COOKIE, auth);
    headers.insert(ACCEPT, HeaderValue::from_static("application/json"));
    reqwest::Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .retry(reqwest::retry::never())
        .timeout(Duration::from_secs(10))
        .user_agent(format!("PoE2LabOverlay/{APP_VERSION}"))
        .default_headers(headers)
        .build()
        .map_err(|_| "市集连接初始化失败。")
}

fn payload(token: &str, confirmed: bool) -> Value {
    let mut data = json!({"token":token});
    if confirmed {
        data["continue"] = json!(true);
    }
    data
}

impl MarketService {
    pub async fn teleport_to_hideout(
        &self,
        realm: &str,
        travel_id: &str,
        confirmed: bool,
    ) -> Result<Value, String> {
        let reply = self
            .travel
            .once(&self.cfg, realm, travel_id, confirmed, |request| async {
                request
                    .send()
                    .await
                    .map_err(|_| "市集连接异常，请先检查游戏状态再重试。")
            })
            .await;
        Ok(reply.unwrap_or_else(failure))
    }
}

impl TravelDesk {
    async fn once<F>(
        &self,
        cfg: &ConfigStore,
        realm: &str,
        travel_id: &str,
        confirmed: bool,
        mut dispatch: impl FnMut(reqwest::RequestBuilder) -> F,
    ) -> Result<Value, &'static str>
    where
        F: std::future::Future<Output = Result<reqwest::Response, &'static str>>,
    {
        let base = host(realm)?;
        let id = travel_id.parse::<u64>().map_err(|_| STALE)?;
        let mut gate = self
            .gate
            .try_lock()
            .map_err(|_| "正在核验或传送，请勿重复点击。")?;
        let cookie = cfg.get_poesessid(realm);
        let http = client(&cookie)?;
        let session = Sha256::digest(&cookie).into();
        let continuation = gate.begin(id, session, confirmed)?;
        let mut ticket = self.take(id, realm, session)?;
        gate.next = Some(Instant::now() + Duration::from_millis(700));
        let page = &ticket.page;
        let token = if let Some(token) = continuation.or(ticket.token.take()) {
            token
        } else {
            // A missing/old/anonymous/relayed token requires a direct, authenticated
            // read of this exact listing. Never choose another result or a whisper.
            let url = format!(
                "{base}/api/trade2/fetch/{}?query={}&realm=poe2",
                ticket.listing_id, page.query
            );
            let fresh = read_response(dispatch(http.get(url)).await?, &mut gate).await?;
            ticket.refreshed_token(&fresh)?
        };
        if cfg.get_poesessid(realm) != cookie {
            return Err(LOGIN);
        }
        let referer = format!(
            "{base}/trade2/search/poe2/{}/{}",
            urlencoding::encode(&page.league),
            page.query
        );
        let post = http
            .post(format!("{base}/api/trade2/whisper"))
            .header(ORIGIN, base)
            .header(REFERER, referer)
            .header("X-Requested-With", "XMLHttpRequest")
            .json(&payload(&token, confirmed));
        let response = read_response(dispatch(post).await?, &mut gate).await?;
        let result = outcome(&response, confirmed);
        gate.next = Some(Instant::now() + Duration::from_millis(700));
        if result["confirm"] == true {
            gate.pending.insert(
                id,
                Confirmation {
                    session,
                    token,
                    since: Instant::now(),
                },
            );
        }
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::future::ready;

    const SESSION: &str = "test-session-local-only";

    fn entry() -> Value {
        json!({"id":"listing_123", "item":{"league":"Test League"}, "listing":{
            "account":{"name":"seller"}, "price":{"amount":5,"currency":"exalted"},
            "fee":100, "hideout_token":"initial", "whisper_token":"not-for-travel"
        }})
    }

    fn fixture(realm: &str, relay: bool) -> (tempfile::TempDir, ConfigStore, TravelDesk, String) {
        let dir = tempfile::tempdir().unwrap();
        let cfg = ConfigStore::from_path(dir.path().join("synthetic.json"));
        cfg.set_poesessid(realm, SESSION).unwrap();
        let desk = TravelDesk::default();
        let page = Page::new(realm, "Test League", "search_1", SESSION, relay);
        let (id, ready) = desk.register(&page, &entry());
        assert_eq!(ready, !relay);
        assert!(!id.is_empty());
        (dir, cfg, desk, id)
    }

    // Construct responses in memory. No network, game, real configuration or clipboard.
    fn response(status: u16, body: &str) -> reqwest::Response {
        tauri::http::Response::builder()
            .status(status)
            .header("Retry-After", "30")
            .body(body.to_owned())
            .unwrap()
            .into()
    }

    async fn stop(_: reqwest::RequestBuilder) -> Result<reqwest::Response, &'static str> {
        panic!("unexpected request")
    }

    fn post(request: reqwest::RequestBuilder, realm: &str) -> Value {
        let r = request.build().unwrap();
        let base = host(realm).unwrap();
        assert_eq!(r.method(), "POST");
        assert_eq!(r.url().as_str(), format!("{base}/api/trade2/whisper"));
        assert_eq!(r.headers()[ORIGIN], base);
        assert_eq!(
            r.headers()[REFERER],
            format!("{base}/trade2/search/poe2/Test%20League/search_1")
        );
        serde_json::from_slice(r.body().unwrap().as_bytes().unwrap()).unwrap()
    }

    #[test]
    fn instant_listing_is_not_a_whisper_or_a_capability() {
        for (listing, expected) in [
            (json!({"whisper_token":"x","hideout_token":"   "}), (false, 0)),
            (json!({"method":"INSTANT"}), (true, 0)),
            (json!({"fee":"123"}), (true, 123)),
            (json!({"hideout_token":"abc"}), (true, 0)),
        ] {
            assert_eq!(listing_kind(&listing), expected);
        }
        let desk = TravelDesk::default();
        let direct = Page::new("cn", "Test League", "search_1", SESSION, false);
        let anonymous = Page::new("cn", "Test League", "search_1", "", false);
        assert!(!desk.register(&anonymous, &entry()).1);
        let mut row = entry();
        row["listing"]["account"] = Value::Null;
        row["listing"]["price"]["amount"] = json!("5");
        assert!(desk.register(&direct, &row).1);
        row["listing"]["hideout_token"] = Value::Null;
        let (id, ready) = desk.register(&direct, &row);
        assert!(!id.is_empty() && !ready);
        row["listing"]["fee"] = json!(0);
        assert!(desk.register(&direct, &row).0.is_empty());
        let projection = super::super::TradeListingRow {
            travel_id: id,
            ..Default::default()
        };
        assert!(serde_json::to_value(projection)
            .unwrap()
            .get("hideout_token")
            .is_none());
    }

    #[tokio::test]
    async fn both_realms_one_post_per_click_and_only_explicit_confirmation_can_continue() {
        for realm in ["global", "cn"] {
            let (_dir, cfg, desk, id) = fixture(realm, false);
            assert!(desk.once(&cfg, realm, &id, true, stop).await.is_err());
            let result = desk
                .once(&cfg, realm, &id, false, |req| {
                    assert_eq!(post(req, realm), json!({"token":"initial"}));
                    ready(Ok(response(200, r#"{"success":false}"#)))
                })
                .await
                .unwrap();
            assert_eq!(result["ok"], false);
            assert_eq!(result["confirm"], true);
            assert!(desk.once(&cfg, realm, &id, true, stop).await.is_err());
            desk.gate.lock().await.next = None;
            let result = desk
                .once(&cfg, realm, &id, true, |req| {
                    assert_eq!(post(req, realm), json!({"token":"initial","continue":true}));
                    ready(Ok(response(200, r#"{"success":true}"#)))
                })
                .await
                .unwrap();
            assert_eq!(result["ok"], true);
            desk.gate.lock().await.next = None;
            assert!(desk.once(&cfg, realm, &id, true, stop).await.is_err());
        }
    }

    #[tokio::test]
    async fn relay_page_rechecks_only_the_selected_listing_and_never_posts_a_relay_token() {
        let (_dir, cfg, desk, id) = fixture("global", true);
        let mut n = 0;
        let result = desk
            .once(&cfg, "global", &id, false, |req| {
                n += 1;
                if n == 1 {
                    let get = req.build().unwrap();
                    assert_eq!(get.method(), "GET");
                    assert_eq!(
                        get.url().as_str(),
                        "https://www.pathofexile.com/api/trade2/fetch/listing_123?query=search_1&realm=poe2"
                    );
                    let mut fresh = entry();
                    fresh["listing"]["hideout_token"] = json!("fresh");
                    ready(Ok(response(200, &json!({"result":[fresh]}).to_string())))
                } else {
                    assert_eq!(post(req, "global"), json!({"token":"fresh"}));
                    ready(Ok(response(200, r#"{"success":true}"#)))
                }
            })
            .await
            .unwrap();
        assert_eq!(n, 2);
        assert_eq!(result["ok"], true);
    }

    #[test]
    fn changed_sold_unverifiable_and_cross_realm_offers_stop_before_travel() {
        let (_dir, _cfg, desk, id) = fixture("cn", true);
        let session = Sha256::digest(SESSION).into();
        let id = id.parse().unwrap();
        assert!(desk.take(id, "global", session).is_err());
        assert!(desk.take(id, "cn", [0; 32]).is_err());
        let ticket = desk.take(id, "cn", session).unwrap();
        assert!(ticket.token.is_none());
        assert!(ticket.refreshed_token(&json!({"result":[]})).is_err());
        for (key, value) in [
            ("/id", json!("another_listing")),
            ("/item/league", json!("wrong")),
            ("/listing/account/name", json!("different")),
            ("/listing/fee", json!(5000)),
            ("/listing/price/amount", json!(6)),
            ("/listing/price/currency", json!("divine")),
            ("/listing/hideout_token", Value::Null),
        ] {
            let mut row = entry();
            *row.pointer_mut(key).unwrap() = value;
            assert!(ticket.refreshed_token(&json!({"result":[row]})).is_err(), "{key}");
        }
    }

    #[tokio::test]
    async fn no_false_success_after_html_business_error_rate_limit_or_failed_confirmation() {
        for (status, data) in [
            (200, "<html>login</html>"),
            (200, "false"),
            (200, "{}"),
            (200, r#"{"error":{"message":"PRIVATE"},"success":true}"#),
            (200, r#"{"ok":false,"success":true}"#),
            (200, r#"{"success":false}"#),
            (204, ""),
            (302, ""),
            (401, ""),
            (403, ""),
            (404, ""),
            (410, ""),
            (429, ""),
            (503, ""),
        ] {
            let mut gate = Gate::default();
            let reply = read_response(response(status, data), &mut gate)
                .await
                .map(|value| outcome(&value, true))
                .unwrap_or_else(failure);
            assert_eq!(reply["ok"], false);
            assert_ne!(reply["confirm"], true);
            assert!(!reply.to_string().contains("PRIVATE"));
            if status == 429 {
                assert!(gate.next.unwrap() > Instant::now() + Duration::from_secs(25));
            }
        }
    }

    #[tokio::test]
    async fn no_dispatch_when_busy_unbound_expired_or_mismatched() {
        let (_dir, cfg, desk, id) = fixture("cn", false);
        let busy = desk.gate.lock().await;
        assert!(desk.once(&cfg, "cn", &id, false, stop).await.is_err());
        drop(busy);
        assert_eq!(desk.once(&cfg, "global", &id, false, stop).await, Err(LOGIN));
        assert!(desk.once(&cfg, "invalid", &id, false, stop).await.is_err());
        for (other, elapsed) in [(2, 0), (1, 21)] {
            desk.gate.lock().await.pending.insert(
                other,
                Confirmation {
                    session: Sha256::digest(SESSION).into(),
                    token: "x".into(),
                    since: Instant::now() - Duration::from_secs(elapsed),
                },
            );
            assert_eq!(desk.once(&cfg, "cn", &id, true, stop).await, Err(CONFIRM_EXPIRED));
        }
    }
}
