//! Local, explicit loot confirmations. Client.txt supplies runs, never inventory.
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct FarmEntry {
    pub id: String,
    pub run_id: String,
    pub kind: String,
    pub at: f64,
    #[serde(flatten)]
    pub quote: crate::farm_quote::Quote,
}

#[derive(Default, Clone, Debug, Serialize, Deserialize)]
pub struct FarmSummary {
    pub scope: String,
    pub revision: u64,
    pub entries_omitted: bool,
    pub entries: Vec<FarmEntry>,
    pub income_ex: f64,
    pub cost_ex: f64,
    pub net_ex: f64,
    pub d2e: Option<f64>,
    pub ex_per_hour: Option<f64>,
    pub net_div: Option<f64>,
    pub div_per_hour: Option<f64>,
    pub unpriced: usize,
    pub priced: usize,
    pub elapsed_sec: u64,
    pub updated_at: String,
    pub source: String,
    pub warning: String,
}

use crate::farm_quote::{identify, valid_rate, Quote};
use crate::game_detect::LogSnapshot;
use crate::market_client::MarketUpdatedPayload;
use sha2::{Digest, Sha256};
use std::{
    collections::{HashSet, VecDeque},
    fs,
    io::Write,
    path::PathBuf,
    time::{Duration, Instant},
};

const PREVIEW_TTL: Duration = Duration::from_secs(300);
const MAX_ENTRIES: usize = 5000;
const MAX_PRICE: f64 = 1_000_000_000.0;
const READ_FAILURE: &str = "本轮本地账本损坏或读取失败，已保留原文件并暂停记账。";
const WRITE_FAILURE: &str = "本地账本保存失败，请检查磁盘空间与权限，未提交修改。";

#[derive(Clone, Debug, Serialize)]
pub struct FarmPreview {
    pub token: String,
    pub quotes: Vec<Quote>,
    pub updated_at: String,
    pub source: String,
}

#[derive(Debug, Deserialize, Clone)]
pub struct CommitRow {
    pub index: usize,
    pub quantity: u32,
    pub unit_ex: Option<f64>,
}

#[derive(Serialize, Deserialize, Default)]
struct Book {
    scope: String,
    entries: Vec<FarmEntry>,
}

struct Pending {
    created: Instant,
    run: String,
    preview: FarmPreview,
}

// One per desktop instance. Access (including log rebinding) is serialized by AppState.
pub(crate) struct Ledger {
    dir: PathBuf,
    book: Book,
    read_failed: bool,
    pending: VecDeque<Pending>,
    serial: u64,
    revision: u64,
}

fn session_key(s: &LogSnapshot) -> String {
    if s.path.is_empty()
        || s.session_id.is_empty()
        || s.league.is_empty()
        || !matches!(s.realm.as_str(), "cn" | "global")
    {
        return String::new();
    }
    let mut hash = Sha256::new();
    let path = s.path.replace('/', "\\").to_lowercase();
    for field in [&s.realm, &s.league, &path, &s.session_id] {
        hash.update((field.len() as u64).to_le_bytes());
        hash.update(field.as_bytes());
    }
    format!("{:x}", hash.finalize())
}

fn valid_price(price: f64) -> bool {
    (0.0..=MAX_PRICE).contains(&price)
}

fn usable(book: &Book, scope: &str) -> bool {
    let mut ids = HashSet::new();
    book.scope == scope
        && book.entries.len() <= MAX_ENTRIES
        && book.entries.iter().all(|e| {
            !e.id.is_empty()
                && ids.insert(&e.id)
                && !e.run_id.is_empty()
                && e.at.is_finite()
                && e.at > 0.0
                && !e.quote.name.trim().is_empty()
                && (1..=1_000_000).contains(&e.quote.quantity)
                && e.quote.unit_ex.is_none_or(valid_price)
                && (e.kind == "loot"
                    || (e.kind == "cost"
                        && e.quote.quantity == 1
                        && e.quote.unit_ex.is_some_and(|v| v > 0.0)))
        })
}

impl Ledger {
    pub(crate) fn new(dir: PathBuf) -> Self {
        Self {
            dir,
            book: Book::default(),
            read_failed: false,
            pending: VecDeque::new(),
            serial: 0,
            revision: 0,
        }
    }

    fn path(&self) -> PathBuf {
        self.dir.join(format!("{}.json", self.book.scope))
    }

    fn activate(&mut self, scope: String) {
        if self.book.scope == scope {
            return;
        }
        self.pending.clear();
        self.revision += 1;
        self.book = Book {
            scope,
            entries: vec![],
        };
        self.read_failed = false;
        if self.book.scope.is_empty() {
            return;
        }
        let path = self.path();
        let file = match fs::File::open(path) {
            Ok(file) => file,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return,
            Err(_) => {
                self.read_failed = true;
                return;
            }
        };
        let loaded = file
            .metadata()
            .ok()
            .filter(|m| m.len() <= 16 * 1024 * 1024)
            .and_then(|_| serde_json::from_reader::<_, Book>(std::io::BufReader::new(file)).ok())
            .filter(|b| usable(b, &self.book.scope));
        if let Some(book) = loaded {
            self.book = book;
        } else {
            self.read_failed = true;
        }
    }

    fn save(&mut self, entries: Vec<FarmEntry>) -> Result<(), String> {
        let book = Book {
            scope: self.book.scope.clone(),
            entries,
        };
        if !usable(&book, &book.scope) {
            return Err("记账数据超出限制，请核对数量和单价。".into());
        }
        fs::create_dir_all(&self.dir).map_err(|_| WRITE_FAILURE)?;
        let mut temp = tempfile::NamedTempFile::new_in(&self.dir).map_err(|_| WRITE_FAILURE)?;
        let bytes = serde_json::to_vec(&book).map_err(|_| WRITE_FAILURE)?;
        if bytes.len() > 16 * 1024 * 1024 {
            return Err("本轮账本已达到容量上限，未提交修改。".into());
        }
        temp.write_all(&bytes).map_err(|_| WRITE_FAILURE)?;
        temp.as_file().sync_all().map_err(|_| WRITE_FAILURE)?;
        temp.persist(self.path()).map_err(|_| WRITE_FAILURE)?;
        self.book = book;
        self.revision += 1;
        Ok(())
    }

    fn next_id(&mut self) -> String {
        self.serial += 1;
        format!(
            "{}-{}-{}",
            chrono::Utc::now().timestamp_nanos_opt().unwrap_or_default(),
            std::process::id(),
            self.serial
        )
    }

    fn check(&self, s: &LogSnapshot, scope: &str, run: Option<&str>) -> Result<(), String> {
        if scope.is_empty() || scope != self.book.scope || scope != session_key(s) {
            return Err("区服、赛季或日志会话已改变，请重新选择地图。".into());
        }
        if self.read_failed {
            return Err(READ_FAILURE.into());
        }
        if let Some(id) = run {
            if id.is_empty()
                || !(s.active_run.as_ref().is_some_and(|r| r.run_id == id)
                    || s.recent_runs.iter().any(|r| r.run_id == id))
            {
                return Err("该地图不在本轮记录中，请重新选择。".into());
            }
        }
        Ok(())
    }

    pub(crate) fn preview(
        &mut self,
        s: &LogSnapshot,
        scope: &str,
        run: &str,
        text: &str,
        market: &MarketUpdatedPayload,
    ) -> Result<FarmPreview, String> {
        self.check(s, scope, Some(run))?;
        let quotes = identify(text, market, &s.realm, &s.league)?;
        let preview = FarmPreview {
            token: self.next_id(),
            quotes,
            updated_at: market.updated_at.clone(),
            source: market.source.clone(),
        };
        self.pending.retain(|p| p.created.elapsed() < PREVIEW_TTL);
        if self.pending.len() >= 16 {
            self.pending.pop_front();
        }
        self.pending.push_back(Pending {
            created: Instant::now(),
            run: run.into(),
            preview: preview.clone(),
        });
        Ok(preview)
    }

    pub(crate) fn commit(
        &mut self,
        s: &LogSnapshot,
        scope: &str,
        run: &str,
        token: &str,
        rows: Vec<CommitRow>,
        cost: f64,
    ) -> Result<(), String> {
        self.check(s, scope, Some(run))?;
        let cost_only = rows.is_empty();
        if !valid_price(cost) || rows.len() > 100 || (cost_only && cost == 0.0) {
            return Err("请选择预览中的物品或输入有效投入。".into());
        }
        // Standalone costs have no quote preview. An id scoped to the form
        // survives a lost IPC response without booking the same spend twice.
        if cost_only {
            let valid = token.strip_prefix("cost:").is_some_and(|key| {
                key.len() == 36 && key.bytes().all(|c| c.is_ascii_hexdigit() || c == b'-')
            });
            if !valid {
                return Err("投入确认标识无效。".into());
            }
            if let Some(existing) = self.book.entries.iter().find(|e| e.id == token) {
                return if existing.kind == "cost"
                    && existing.run_id == run
                    && existing.quote.unit_ex == Some(cost)
                {
                    Ok(())
                } else {
                    Err("该投入标识已使用，请核对明细。".into())
                };
            }
        }
        if rows.len() + self.book.entries.len() + usize::from(cost > 0.0) > MAX_ENTRIES {
            return Err("本轮最多记录 5000 条，未更改原账本。".into());
        }
        let mut items = vec![];
        if !rows.is_empty() {
            let preview = &self
                .pending
                .iter()
                .find(|p| {
                    p.preview.token == token && p.run == run && p.created.elapsed() < PREVIEW_TTL
                })
                .ok_or("预览已过期、已提交或归属地图不一致，请重新预览。")?
                .preview;
            let mut seen = HashSet::new();
            for row in rows {
                if !seen.insert(row.index)
                    || !(1..=1_000_000).contains(&row.quantity)
                    || !row.unit_ex.is_none_or(valid_price)
                {
                    return Err("数量、单价或行号不正确。".into());
                }
                let mut q = preview
                    .quotes
                    .get(row.index)
                    .ok_or("无效的预览行号。")?
                    .clone();
                q.quantity = row.quantity;
                if q.unit_ex != row.unit_ex {
                    q.unit_ex = row.unit_ex;
                    q.source = if q.unit_ex.is_some() {
                        "manual"
                    } else {
                        "unpriced"
                    }
                    .into();
                    q.reason = if q.unit_ex.is_some() {
                        "手动确认单价"
                    } else {
                        "已清空报价，待估价"
                    }
                    .into();
                } else if q.unit_ex.is_some() && !preview.updated_at.is_empty() {
                    q.reason.push_str(&format!(" · {}", preview.updated_at));
                }
                items.push(("loot", q));
            }
        }
        if cost > 0.0 {
            items.push((
                "cost",
                Quote {
                    name: "单图投入".into(),
                    quantity: 1,
                    unit_ex: Some(cost),
                    source: "manual".into(),
                    reason: "手动记录投入".into(),
                },
            ));
        }
        let at = chrono::Utc::now().timestamp_millis() as f64 / 1000.0;
        let mut entries = self.book.entries.clone();
        for (kind, quote) in items {
            entries.push(FarmEntry {
                id: if cost_only {
                    token.to_owned()
                } else {
                    self.next_id()
                },
                run_id: run.into(),
                at,
                kind: kind.into(),
                quote,
            });
        }
        self.save(entries)?;
        self.pending.retain(|p| p.preview.token != token);
        Ok(())
    }

    pub(crate) fn undo(&mut self, s: &LogSnapshot, scope: &str, id: &str) -> Result<(), String> {
        self.check(s, scope, None)?;
        let mut entries = self.book.entries.clone();
        let index = entries
            .iter()
            .position(|e| e.id == id)
            .ok_or("该条记录已撤销或不在本轮。")?;
        entries.remove(index);
        self.save(entries)
    }

    pub(crate) fn set_price(
        &mut self,
        s: &LogSnapshot,
        scope: &str,
        id: &str,
        unit_ex: f64,
    ) -> Result<(), String> {
        self.check(s, scope, None)?;
        if !valid_price(unit_ex) {
            return Err("请输入有效的 E 单价。".into());
        }
        let mut entries = self.book.entries.clone();
        let entry = entries
            .iter_mut()
            .find(|row| row.id == id && row.kind == "loot")
            .ok_or("原物品已撤销或不属于本轮。")?;
        if entry.quote.unit_ex.is_some() {
            return Err("这件物品已定价，请核对明细。".into());
        }
        entry.quote.unit_ex = Some(unit_ex);
        entry.quote.source = "manual".into();
        entry.quote.reason = "手动补价".into();
        self.save(entries)
    }

    pub(crate) fn attach(&mut self, s: &mut LogSnapshot, market: &MarketUpdatedPayload) {
        self.attach_summary(s, market);
        s.farm.entries = self.book.entries.iter().rev().cloned().collect();
        s.farm.entries_omitted = false;
    }

    // Only an initial read or an explicit edit requires shipping every row.
    // The clock and market refresh events carry counters and a book revision.
    pub(crate) fn attach_summary(&mut self, s: &mut LogSnapshot, market: &MarketUpdatedPayload) {
        self.activate(session_key(s));
        let d2e = valid_rate(market, &s.realm, &s.league);
        let warning = if self.read_failed {
            READ_FAILURE
        } else if !market.available {
            "本服行情未就绪，可手填 E 单价或暂记待估。"
        } else if !market.league.eq_ignore_ascii_case(&s.league) {
            "当前赛季和行情赛季不同，已停用自动报价与换算。"
        } else if market.stale {
            "本服行情过期，请刷新。已确认的 E 单价保留，暂不折算 D。"
        } else if d2e.is_none() {
            "本服行情来源或汇率未通过校验，暂不折算 D。"
        } else {
            ""
        };
        let mut farm = FarmSummary {
            scope: if self.read_failed {
                String::new()
            } else {
                self.book.scope.clone()
            },
            revision: self.revision,
            entries_omitted: !self.book.entries.is_empty(),
            elapsed_sec: s
                .total_map_sec
                .saturating_add(s.active_run.as_ref().map_or(0, |r| r.elapsed_sec)),
            source: market.source.clone(),
            updated_at: market.updated_at.clone(),
            warning: warning.into(),
            d2e,
            ..Default::default()
        };
        for e in &self.book.entries {
            match e.quote.unit_ex {
                None => farm.unpriced += 1,
                Some(price) if e.kind == "cost" => farm.cost_ex += price,
                Some(price) => {
                    farm.priced += 1;
                    farm.income_ex += price * e.quote.quantity as f64;
                }
            }
        }
        farm.net_ex = farm.income_ex - farm.cost_ex;
        if farm.priced > 0 || farm.cost_ex > 0.0 {
            farm.net_div = d2e.map(|rate| farm.net_ex / rate);
            if farm.elapsed_sec >= 60 {
                let hourly = farm.net_ex * 3600.0 / farm.elapsed_sec as f64;
                farm.ex_per_hour = Some(hourly);
                farm.div_per_hour = d2e.map(|rate| hourly / rate);
            }
        }
        s.net_div = farm.net_div.unwrap_or_default();
        s.div_per_hour = farm.div_per_hour.unwrap_or_default();
        s.farm = farm;
    }
}

mod validation;
pub(crate) use validation::self_check;
