//! Client.txt is an event stream, not a list of completed maps. Only a paired
//! generation + arrival starts a run. Loading, town and offline time never accrue.
use super::*;
use std::sync::Mutex;
use std::time::Duration;

const PAIR_TIMEOUT: i64 = 90;
const SESSION_GAP: i64 = 30 * 60;
const STALE_AFTER: i64 = 5 * 60;
const MAX_READ: u64 = 8 * 1024 * 1024;
const SCAN_LIMIT: u64 = 64 * 1024 * 1024;
const BLOCK: u64 = 1024 * 1024;
const GUARD: usize = 96;

static HEADER: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"^\u{feff}?([0-9]{4}/[0-9]{2}/[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2})\s+[0-9]+\s+[[:xdigit:]]+\s+\[(?:INFO|DEBUG|WARN|ERROR|CRIT) Client ([0-9]+)\]\s*").unwrap()
});
static STARTUP: Lazy<regex::bytes::Regex> =
    Lazy::new(|| regex::bytes::Regex::new(r"(?-u)\[STARTUP\] Game Start[ \t]*\r?\n").unwrap());
static GENERATE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r#"^Generating level ([0-9]{1,3}) area "([A-Za-z0-9_]{1,100})"(?: with seed ([0-9]+))?\.?$"#).unwrap()
});
static ENTERED: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"^(?:[:：]\s*)?(?:You have entered\s+|你已进入|你已進入|你进入了|你進入了|你已經進入|你已经进入|已进入|已進入|进入区域|進入區域)\s*[:：]?\s*(.{1,160}?)\s*[.。]?$").unwrap()
});
static WHISPER: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)^(?:[:：]\s*)?@(From|To|来自|來自|发给|發給|发送给|發送給|给|給|向)\s+(?:<[^>]+>\s*)?([^:：]{1,80})[:：]\s*(.+)$").unwrap()
});
static DEATH: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"^[:：]\s*([^\s:：<>@]{1,40}?)\s*(?:has been slain|已被击杀|已被擊殺|被击杀了|被擊殺了|被杀死了|被殺死了|阵亡了|陣亡了|死亡了)[.。！!]?$").unwrap()
});
static LEVEL: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"^[:：]\s*([^\s:：<>@]{1,40}?)\s*(?:is now level\s+[0-9]+|现在达到了\s*[0-9]+\s*级|已达到\s*[0-9]+\s*级)[.。！!]?$").unwrap()
});
static MARKUP: Lazy<Regex> =
    Lazy::new(|| Regex::new(r"<[^>]{1,60}>|\{[^{}]{1,64}\}|\[[★☆][^\]]{1,32}\]").unwrap());

fn unix_now() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs_f64()
}

fn local_stamp(stamp: &str) -> Option<i64> {
    let dt = NaiveDateTime::parse_from_str(stamp, "%Y/%m/%d %H:%M:%S").ok()?;
    Local
        .from_local_datetime(&dt)
        .earliest()
        .map(|t| t.timestamp())
}

fn id(prefix: &str, key: String) -> String {
    format!(
        "{prefix}_{:.24}",
        format!("{:x}", Sha256::digest(key.as_bytes()))
    )
}

struct Generation {
    ts: i64,
    code: String,
    level: u32,
    seed: String,
}

#[derive(Default)]
struct Session {
    id: String,
    pid: u32,
    last: i64,
    last_stamp: String,
    disconnected: bool,
    pending: Option<Generation>,
    zone: String,
    zone_start: i64,
    hub: bool,
    hub_sec: u64,
    active: Option<usize>,
    runs: Vec<MapRunRecord>,
    deaths: u32,
    character: String,
    trades: usize,
    whispers: Vec<WhisperEvent>,
}

impl Session {
    fn leave(&mut self, ts: i64) {
        let segment = (ts - self.zone_start).max(0) as u64;
        if let Some(i) = self.active.take() {
            self.runs[i].duration_sec += segment;
            self.runs[i].last_ts = ts as f64;
        } else if self.hub {
            self.hub_sec += segment;
        }
        self.hub = false;
        self.zone.clear();
        self.zone_start = 0;
        self.pending = None;
    }

    fn disconnect(&mut self, ts: i64) {
        self.leave(ts);
        self.disconnected = true;
    }

    fn arrive(&mut self, raw: &str, ts: i64, clock: &str) {
        let cleaned = MARKUP.replace_all(raw, "");
        let name = cleaned.trim();
        if name.is_empty()
            || name.starts_with('(')
            || matches!(
                name,
                "Atlas" | "World Map" | "异界" | "舆图" | "輿圖" | "世界地图" | "世界地圖"
            )
            || name.starts_with("Chapter ")
            || name.starts_with("Act ")
            || (name.starts_with('第') && name.ends_with('章'))
        {
            return;
        }
        let generated = self
            .pending
            .take()
            .filter(|g| (0..=PAIR_TIMEOUT).contains(&(ts - g.ts)));
        let ruins_name = matches!(
            name,
            "金司马区废墟" | "金司馬區廢墟" | "Kingsmarch Ruins" | "Ruins of Kingsmarch"
        );
        if generated.is_none() {
            // Scene, loading-screen and chat events frequently describe the same arrival.
            // Other unpaired scene sources include the atlas, campaign chapter UI, etc.
            if ruins_name || !is_hideout_or_town(name) || self.hub || name == self.zone {
                return;
            }
            self.leave(ts);
            self.zone = translate_zone_to_cn(name);
            self.zone_start = ts;
            self.hub = true;
            return;
        }
        let g = generated.unwrap();
        // This boss arena contains the name of a town, but isn't the town.
        let ruins = g.code == "MapUberBoss_FallenStar" && ruins_name;
        let is_hub = !ruins && (is_hideout_or_town(&g.code) || is_hideout_or_town(name));
        let display = if name
            .chars()
            .any(|ch| ('\u{3400}'..='\u{9fff}').contains(&ch))
        {
            name.to_owned()
        } else {
            area_names::lookup(&g.code)
                .map(str::to_owned)
                .unwrap_or_else(|| translate_zone_to_cn(name))
        };
        self.leave(ts);
        self.zone = display.clone();
        self.zone_start = ts;
        self.hub = is_hub;
        // A high zone level is not evidence of an Atlas map. In particular
        // MapHideout*, MapLeaguePortal, quest variants and campaign IDs are not maps.
        if is_hub
            || !(65..=100).contains(&g.level)
            || !g.code.starts_with("Map")
            || area_names::lookup(&g.code).is_none()
        {
            return;
        }
        let run_id = id("r", format!("{}|{}|{}", self.id, g.code, g.seed));
        if let Some(i) = self.runs.iter().rposition(|r| r.run_id == run_id) {
            let mut previous = self.runs.remove(i);
            previous.portals += 1;
            previous.last_ts = ts as f64;
            self.runs.push(previous);
        } else {
            self.runs.push(MapRunRecord {
                run_id,
                area_id: g.code,
                zone: format!("{display} (Lv.{})", g.level),
                zone_cn: display,
                // Client.txt gives the area level, not the consumed Waystone's tier.
                tier: 0,
                start_time: clock.into(),
                start_ts: ts as f64,
                last_ts: ts as f64,
                duration_sec: 0,
                portals: 1,
                deaths: 0,
                whispers: 0,
                area_level: g.level,
            });
        }
        self.active = Some(self.runs.len() - 1);
    }

    fn ingest(&mut self, line: &str) -> Option<WhisperEvent> {
        let caps = HEADER.captures(line)?;
        let stamp = &caps[1];
        let pid: u32 = caps[2].parse().ok()?;
        let ts = if stamp == self.last_stamp {
            self.last
        } else {
            local_stamp(stamp)?
        };
        let msg = line[caps.get(0)?.end()..].trim_end();
        let starting = msg == "[STARTUP] Game Start";
        let connecting = msg.starts_with("Connecting to instance server");
        let generated = msg.starts_with("Generating level ");
        if starting || pid != self.pid || ts - self.last > SESSION_GAP || self.id.is_empty() {
            *self = Session {
                id: id("s", format!("{pid}|{ts}")),
                pid,
                ..Default::default()
            };
        } else if ts < self.last {
            return None;
        }
        self.last = ts;
        if stamp != self.last_stamp {
            self.last_stamp = stamp.into();
        }
        if connecting || generated {
            self.disconnected = false;
        }
        if self.disconnected || starting {
            return None;
        }
        let clock = &stamp[11..];
        if msg.starts_with("Abnormal disconnect")
            || msg.starts_with("Disconnected from")
            || msg.starts_with("Connecting to login server")
            || msg == "Logout"
            || msg.starts_with("[ENGINE] Shutdown")
            || msg.starts_with(": You have been disconnected")
            || msg.starts_with(": 你已断开连接")
        {
            self.disconnect(ts);
        } else if connecting || (msg == "[SCENE] Clear" && self.pending.is_none()) {
            self.leave(ts);
        } else if generated {
            self.leave(ts);
            let g = GENERATE.captures(msg)?;
            self.pending = Some(Generation {
                ts,
                code: g[2].into(),
                level: g[1].parse().ok()?,
                seed: g
                    .get(3)
                    .map(|v| v.as_str().to_string())
                    .unwrap_or_else(|| format!("unseeded:{ts}")),
            });
        } else if let Some(scene) = msg
            .strip_prefix("[SCENE] Set Source [")
            .and_then(|s| s.strip_suffix(']'))
        {
            if scene == "(null)" && self.pending.is_none() {
                self.leave(ts);
            } else {
                self.arrive(scene, ts, clock);
            }
        } else if let Some((name, _)) = msg
            .strip_prefix("[LOADING SCREEN] (")
            .and_then(|s| s.split_once(") Duration = "))
        {
            self.arrive(name, ts, clock);
        } else if let Some(w) = WHISPER.captures(msg) {
            let outgoing = matches!(
                w[1].to_ascii_lowercase().as_str(),
                "to" | "发给" | "發給" | "发送给" | "發送給" | "给" | "給" | "向"
            );
            let (is_trade, item, price_amount, price_currency) = parse_trade_fields(&w[3]);
            let event = WhisperEvent {
                id: id("w", format!("{}|{ts}|{msg}", self.id)),
                time: clock.into(),
                ts: ts as f64,
                sender: w[2].trim().into(),
                message: w[3].chars().take(180).collect(),
                direction: if outgoing { "buy" } else { "sell" }.into(),
                item,
                is_trade,
                price_amount,
                price_currency,
            };
            if self.whispers.iter().any(|old| old.id == event.id) {
                return None;
            }
            if is_trade {
                self.trades += 1;
                if !outgoing {
                    if let Some(i) = self.active {
                        self.runs[i].whispers += 1;
                    }
                }
            }
            self.whispers.insert(0, event.clone());
            self.whispers.truncate(20);
            return is_trade.then_some(event);
        } else if let Some(entry) = ENTERED.captures(msg) {
            self.arrive(&entry[1], ts, clock);
        } else if let Some(death) = DEATH.captures(msg) {
            if !matches!(&death[1], "你" | "You") {
                self.character = death[1].into();
            }
            self.deaths += 1;
            if let Some(i) = self.active {
                self.runs[i].deaths += 1;
            }
        } else if let Some(level) = LEVEL.captures(msg) {
            self.character = level[1].into();
        }
        None
    }

    fn sample(&self, now: f64, process: Option<bool>) -> LogSnapshot {
        let age = now as i64 - self.last;
        let offline = self.disconnected
            || process == Some(false)
            || (self.last > 0
                && (age
                    > if process == Some(true) {
                        SESSION_GAP
                    } else {
                        STALE_AFTER
                    }
                    || age < -60));
        let until = if offline { self.last } else { now as i64 };
        let seconds = (until - self.zone_start).max(0) as u64;
        let mut snap = LogSnapshot {
            status: if offline {
                "offline"
            } else if self.zone.is_empty() {
                "idle"
            } else {
                "live"
            }
            .into(),
            session_id: self.id.clone(),
            sampled_at: now,
            current_zone: if self.zone.is_empty() {
                "等待进入游戏区域".into()
            } else {
                self.zone.clone()
            },
            zone_start_ts: if offline { 0. } else { self.zone_start as f64 },
            total_deaths: self.deaths,
            detected_character: self.character.clone(),
            hideout_sec: self.hub_sec + if self.hub { seconds } else { 0 },
            trade_whisper_count: self.trades,
            recent_whispers: self.whispers.clone(),
            ..Default::default()
        };
        for (i, r) in self.runs.iter().enumerate().rev() {
            if self.active == Some(i) && !offline {
                snap.in_map = true;
                snap.active_run = Some(ActiveMapRun {
                    run_id: r.run_id.clone(),
                    area_id: r.area_id.clone(),
                    zone: r.zone.clone(),
                    zone_cn: r.zone_cn.clone(),
                    tier: r.tier,
                    start_time: r.start_time.clone(),
                    start_ts: r.start_ts,
                    elapsed_sec: r.duration_sec + seconds,
                    deaths: r.deaths,
                });
                continue;
            }
            let finished = r.duration_sec + if self.active == Some(i) { seconds } else { 0 };
            snap.run_count += 1;
            snap.total_map_sec += finished;
            if snap.run_count == 1 || finished < snap.fast_sec {
                snap.fast_sec = finished;
            }
            if snap.recent_runs.len() < 40 {
                let mut completed = r.clone();
                if self.active == Some(i) {
                    completed.last_ts = until as f64;
                    completed.duration_sec = finished;
                }
                snap.recent_runs.push(completed);
            }
        }
        snap.avg_sec = snap
            .total_map_sec
            .checked_div(snap.run_count as u64)
            .unwrap_or(0);
        let total = snap.total_map_sec
            + snap.hideout_sec
            + snap.active_run.as_ref().map_or(0, |r| r.elapsed_sec);
        if total > 0 {
            snap.hideout_pct = (100. * snap.hideout_sec as f64 / total as f64).round() as u32;
        }
        if total >= 60 {
            snap.maps_per_hour = (36_000. * snap.run_count as f64 / total as f64).round() / 10.;
        }
        snap
    }
}

/// Legacy estimate arguments are intentionally ignored: there are no item pickup
/// records in this stream, and a trade whisper is not a completed transaction.
pub fn parse_log_lines(
    lines: &[&str],
    now_ts: Option<f64>,
    _d2e: f64,
    _cost: f64,
    _loot: f64,
) -> LogSnapshot {
    let mut session = Session::default();
    for line in lines {
        session.ingest(line);
    }
    session.sample(now_ts.unwrap_or_else(unix_now), None)
}

#[derive(PartialEq)]
struct FileStamp {
    len: u64,
    created: Option<SystemTime>,
    modified: Option<SystemTime>,
}

#[derive(Default)]
struct Tail {
    stamp: Option<FileStamp>,
    guard: Vec<u8>,
    partial: Vec<u8>,
    session: Session,
    process: Option<bool>,
    probed_at: f64,
}

impl Tail {
    /// Scan backwards on first open / rotation only. Session IDs must survive a
    /// restart even if the game has appended more than MAX_READ since startup.
    /// Use raw byte positions: a split or malformed UTF-8 character must not
    /// shift the seek position. Overlap covers a startup line across two blocks.
    fn replay_start(file: &mut File, len: u64) -> std::io::Result<(u64, bool)> {
        let limit = len.saturating_sub(SCAN_LIMIT);
        let mut end = len;
        let mut buf = Vec::new();
        while end > limit {
            let offset = end.saturating_sub(BLOCK).max(limit);
            file.seek(SeekFrom::Start(offset))?;
            buf.resize((end - offset) as usize, 0);
            file.read_exact(&mut buf)?;
            let latest = STARTUP
                .find_iter(&buf)
                .filter_map(|m| {
                    let start = match buf[..m.start()].iter().rposition(|&b| b == b'\n') {
                        Some(i) => i + 1,
                        None if offset == 0 => 0,
                        None => return None,
                    };
                    let prefix = std::str::from_utf8(&buf[start..m.start()]).ok()?;
                    (HEADER.find(prefix)?.end() == prefix.len()).then_some(offset + start as u64)
                })
                .last();
            if let Some(start) = latest {
                return Ok((start, false));
            }
            if offset == limit {
                break;
            }
            end = offset + 512;
        }
        let offset = len.saturating_sub(MAX_READ);
        Ok((offset, offset > 0))
    }

    /// A cheap metadata poll when idle. Verify the previous file boundary before
    /// appending, as a rotated replacement can already be larger than its predecessor.
    fn read(&mut self, path: &Path) -> std::io::Result<(bool, Vec<WhisperEvent>)> {
        let md = fs::metadata(path)?;
        if !md.is_file() {
            return Err(std::io::Error::other("not a regular file"));
        }
        let next = FileStamp {
            len: md.len(),
            created: md.created().ok(),
            modified: md.modified().ok(),
        };
        if self.stamp.as_ref() == Some(&next) {
            return Ok((false, vec![]));
        }
        let mut file = File::open(path)?;
        let old_len = self.stamp.as_ref().map_or(0, |s| s.len);
        let mut append = self.stamp.as_ref().is_some_and(|s| {
            s.created == next.created && next.len > old_len && next.len - old_len <= MAX_READ
        });
        if append && !self.guard.is_empty() {
            file.seek(SeekFrom::Start(old_len - self.guard.len() as u64))?;
            let mut prev = vec![0; self.guard.len()];
            file.read_exact(&mut prev)?;
            append = self.guard == prev;
        }
        let (mut offset, mut skip_partial) = if append {
            (old_len, false)
        } else {
            Self::replay_start(&mut file, next.len)?
        };
        file.seek(SeekFrom::Start(offset))?;
        let old_pid = self.session.pid;
        let mut replay = Self::default();
        let target = if append { &mut *self } else { &mut replay };
        let mut trades = Vec::new();
        let mut complete = false;
        let mut bytes = Vec::new();
        while offset < next.len {
            let len = (next.len - offset).min(if append { MAX_READ } else { BLOCK });
            bytes.resize(len as usize, 0);
            file.read_exact(&mut bytes)?;
            offset += len;
            complete |= target.consume(&bytes, &mut skip_partial, append, &mut trades);
        }
        if !append {
            *self = replay;
        }
        self.stamp = Some(next);
        if self.session.pid != old_pid {
            self.probed_at = 0.;
        }
        Ok((complete || !append, trades))
    }

    fn consume(
        &mut self,
        bytes: &[u8],
        skip_partial: &mut bool,
        notify: bool,
        trades: &mut Vec<WhisperEvent>,
    ) -> bool {
        if bytes.len() >= GUARD {
            self.guard = bytes[bytes.len() - GUARD..].to_vec();
        } else {
            self.guard.extend_from_slice(&bytes);
            self.guard.drain(..self.guard.len().saturating_sub(GUARD));
        }
        let mut data = std::mem::take(&mut self.partial);
        data.extend_from_slice(bytes);
        let Some(end) = data.iter().rposition(|&b| b == b'\n') else {
            if data.len() < 64 * 1024 {
                self.partial = data;
            }
            return false;
        };
        if data.len() - end < 64 * 1024 {
            self.partial.extend_from_slice(&data[end + 1..]);
        }
        let mut complete = &data[..=end];
        if *skip_partial {
            complete = &complete[complete.iter().position(|&b| b == b'\n').unwrap() + 1..];
            *skip_partial = false;
        }
        let text = String::from_utf8_lossy(complete);
        for line in text.lines() {
            if let Some(w) = self.session.ingest(line) {
                if notify {
                    trades.push(w);
                }
            }
        }
        true
    }

    fn probe(&mut self, path: &Path, now: f64) {
        if now - self.probed_at >= 5. {
            self.probed_at = now;
            self.process = probe_client(path, self.session.pid);
        }
    }
}

// Query only the PID declared by the latest log, never enumerate installations or
// processes on the polling hot path. Access denied => rely on log freshness.
#[cfg(all(windows, not(test)))]
fn probe_client(path: &Path, pid: u32) -> Option<bool> {
    if pid == 0 {
        return None;
    }
    let parent = path.parent()?;
    let root = if parent.file_name()?.to_str()?.eq_ignore_ascii_case("logs") {
        parent.parent()?
    } else {
        return None;
    };
    let Some((alive, image)) = query_process_alive_and_path(pid) else {
        // A PID that no longer exists is different from an access-denied client.
        return (std::io::Error::last_os_error().raw_os_error() == Some(87)).then_some(false);
    };
    if !alive {
        return Some(false);
    }
    if image.is_empty() {
        return None;
    }
    Some(normalize_win_path_prefix(&image).starts_with(&normalize_win_path_prefix(root.to_str()?)))
}

#[cfg(any(not(windows), test))]
fn probe_client(_: &Path, _: u32) -> Option<bool> {
    None
}

#[derive(Default)]
struct WatchState {
    path: String,
    tail: Tail,
    status: String,
    revision: u64,
}

impl WatchState {
    fn select(&mut self, path: &str) {
        if self.path != path.trim() || self.revision == 0 {
            *self = Self {
                path: path.trim().to_owned(),
                revision: self.revision + 1,
                ..Default::default()
            };
        }
    }

    fn snapshot(&self, now: f64) -> LogSnapshot {
        let mut snap = if matches!(self.status.as_str(), "" | "missing" | "error") {
            LogSnapshot {
                sampled_at: now,
                status: if self.status == "error" {
                    "error"
                } else {
                    "missing"
                }
                .into(),
                current_zone: if self.status == "error" {
                    "读取日志失败"
                } else {
                    "等待配置 Client.txt"
                }
                .into(),
                ..Default::default()
            }
        } else {
            self.tail.session.sample(now, self.tail.process)
        };
        snap.path = self.path.clone();
        snap.watching = !matches!(snap.status.as_str(), "missing" | "error");
        snap
    }

    fn poll(&mut self) -> (bool, LogSnapshot, Vec<WhisperEvent>) {
        let path = Path::new(&self.path);
        let now = unix_now();
        let previous = self.status.clone();
        let mut trades = Vec::new();
        let mut changed = false;
        if self.path.is_empty() {
            self.status = "missing".into();
        } else {
            match self.tail.read(path) {
                Ok((updated, new_trades)) => {
                    changed = updated;
                    self.tail.probe(path, now);
                    self.status = "idle".into();
                    trades = new_trades;
                }
                Err(e) => {
                    self.status = if e.kind() == std::io::ErrorKind::NotFound {
                        "missing"
                    } else {
                        "error"
                    }
                    .into();
                    if self.status == "missing" {
                        self.tail = Tail::default();
                    }
                }
            }
        }
        let snap = self.snapshot(now);
        self.status.clone_from(&snap.status);
        if self.status == "offline" {
            trades.clear();
        }
        (changed || self.status != previous, snap, trades)
    }
}

#[derive(Clone, Default)]
pub struct ClientLogWatcher {
    state: Arc<Mutex<WatchState>>,
    running: Arc<AtomicBool>,
}

impl ClientLogWatcher {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn set_path(&self, path: String) -> LogSnapshot {
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        state.select(&path);
        state.poll().1
    }

    pub fn get_snapshot(&self) -> LogSnapshot {
        self.state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .snapshot(unix_now())
    }

    pub fn poll_once(&self, _d2e: f64, _cost: f64, _loot: f64) -> (LogSnapshot, Vec<WhisperEvent>) {
        let (_, snap, trades) = self.state.lock().unwrap_or_else(|e| e.into_inner()).poll();
        (snap, trades)
    }

    pub fn start_background<F, W>(&self, initial_path: String, on_snapshot: F, on_trade: W)
    where
        F: Fn(LogSnapshot) + Send + Sync + 'static,
        W: Fn(WhisperEvent) + Send + Sync + 'static,
    {
        if self.running.swap(true, Ordering::AcqRel) {
            return;
        }
        {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if state.revision == 0 {
                state.select(&initial_path);
            }
        }
        let watcher = self.clone();
        if std::thread::Builder::new()
            .name("poe2-client-log-tailer".into())
            .spawn(move || {
                let mut emitted = 0;
                let mut last_emit = std::time::Instant::now();
                while watcher.running.load(Ordering::Acquire) {
                    let (revision, (changed, snap, trades)) = {
                        let mut state = watcher.state.lock().unwrap_or_else(|e| e.into_inner());
                        (state.revision, state.poll())
                    };
                    let heartbeat = snap.in_map && last_emit.elapsed() >= Duration::from_secs(4);
                    if (changed || emitted != revision || heartbeat)
                        && watcher.running.load(Ordering::Acquire)
                        && watcher
                            .state
                            .lock()
                            .unwrap_or_else(|e| e.into_inner())
                            .revision
                            == revision
                    {
                        emitted = revision;
                        last_emit = std::time::Instant::now();
                        on_snapshot(snap);
                        for event in trades {
                            on_trade(event);
                        }
                    }
                    std::thread::sleep(Duration::from_millis(1200));
                }
            })
            .is_err()
        {
            self.running.store(false, Ordering::Release);
        }
    }

    pub fn stop(&self) {
        self.running.store(false, Ordering::Release);
    }
}

#[cfg(test)]
mod tests;
