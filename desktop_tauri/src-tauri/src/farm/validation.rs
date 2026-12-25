//! Offline end-to-end probe. All log lines, prices and paths are fixtures.
use super::*;
use crate::game_detect::parse_log_lines;

fn fixture() -> (LogSnapshot, MarketUpdatedPayload) {
    let mut s = parse_log_lines(&[
        "2026/03/11 12:00:00 1234 00fd [DEBUG Client 42] Generating level 79 area \"MapBloomingField\" with seed 123",
        "2026/03/11 12:00:01 1234 00fd [INFO Client 42] [SCENE] Set Source [盛放田野]",
        "2026/03/11 12:00:07 1234 00fd [INFO Client 42] @From Trader: I would like to buy your Test listed for 44 divine",
        "2026/03/11 12:01:31 1234 00fd [INFO Client 42] Connecting to instance server",
        "2026/03/11 12:01:33 1234 00fd [DEBUG Client 42] Generating level 20 area \"HideoutCanal\" with seed 555",
        "2026/03/11 12:01:34 1234 00fd [INFO Client 42] [SCENE] Set Source [藏身处：运河]",
    ], None, 0., 0., 0.);
    s.path = "fixture/logs/Client.txt".into();
    s.realm = "global".into();
    s.league = "Offline test".into();
    let m = MarketUpdatedPayload {
        source: "poe.ninja".into(),
        source_mode: String::new(),
        available: true,
        stale: false,
        cached_item_count: 0,
        realm: s.realm.clone(),
        league: s.league.clone(),
        updated_at: "fixture".into(),
        d2e: 75.0,
        d2c: 15.0,
        is_custom_rate: false,
        item_count: 1,
        items: vec![serde_json::json!({"name_en":"Divine Orb", "exalted":75.0})],
        ticker_items: vec![],
        watchlist_items: vec![],
    };
    (s, m)
}

fn row(index: usize, quantity: u32, unit_ex: Option<f64>) -> CommitRow {
    CommitRow {
        index,
        quantity,
        unit_ex,
    }
}

pub(crate) fn self_check() -> Result<String, String> {
    let (mut s, mut market) = fixture();
    let temp = tempfile::tempdir().map_err(|e| e.to_string())?;
    let mut ledger = Ledger::new(temp.path().to_owned());
    ledger.attach(&mut s, &market);
    let scope = s.farm.scope.clone();
    let run = s.recent_runs.first().ok_or("no run")?.run_id.clone();
    if s.run_count != 1
        || s.farm.elapsed_sec != 90
        || s.trade_whisper_count != 1
        || !s.farm.entries.is_empty()
        || s.farm.ex_per_hour.is_some()
    {
        return Err("map/whisper accounting mismatch".into());
    }
    let p = ledger.preview(&s, &scope, &run, "神聖石 ×2\nUnknown item", &market)?;
    if p.quotes.len() != 2
        || p.quotes[0].quantity != 2
        || p.quotes[0].unit_ex != Some(75.)
        || p.quotes[1].unit_ex.is_some()
    {
        return Err("stack or quote mismatch".into());
    }
    let rows = vec![row(0, 2, Some(75.)), row(1, 1, None)];
    ledger.commit(&s, &scope, &run, &p.token, rows.clone(), 162.)?;
    if ledger
        .commit(&s, &scope, &run, &p.token, rows, 162.)
        .is_ok()
    {
        return Err("token reuse".into());
    }
    let mut reopened = Ledger::new(temp.path().to_owned());
    market.stale = true;
    reopened.attach(&mut s, &market);
    if s.farm.entries.len() != 3
        || s.farm.net_ex != -12.
        || s.farm.ex_per_hour != Some(-480.)
        || s.farm.unpriced != 1
        || s.farm.net_div.is_some()
    {
        return Err("persistence, loss, stale-rate or hourly mismatch".into());
    }
    let cost = s.farm.entries[0].id.clone();
    reopened.undo(&s, &scope, &cost)?;
    reopened.attach(&mut s, &market);
    if s.farm.net_ex != 150. || s.farm.cost_ex != 0. {
        return Err("undo mismatch".into());
    }
    Ok("90s mapped, whisper excluded, stack ×2, unpriced ×1, negative hourly, stale FX, replay and undo OK".into())
}

#[cfg(test)]
mod tests {
    use super::*;
    const COST_ID: &str = "cost:10000000-0000-0000-0000-000000000001";

    #[test]
    fn packaged_ledger_probe() {
        self_check().unwrap();
    }

    #[test]
    fn fill_unpriced_preserves_the_run_and_bumps_the_heartbeat_revision() {
        let (mut s, m) = fixture();
        let temp = tempfile::tempdir().unwrap();
        let mut ledger = Ledger::new(temp.path().to_owned());
        ledger.attach(&mut s, &m);
        let key = s.farm.scope.clone();
        let run = s.recent_runs[0].run_id.clone();
        let p = ledger.preview(&s, &key, &run, "Unlisted", &m).unwrap();
        ledger
            .commit(&s, &key, &run, &p.token, vec![row(0, 4, None)], 1.)
            .unwrap();
        ledger.attach(&mut s, &m);
        let before = s.farm.clone();
        let id = &before.entries[1].id;
        assert!(ledger
            .set_price(&s, &key, &before.entries[0].id, 5.)
            .is_err());
        assert!(ledger.set_price(&s, &key, id, -1.).is_err());
        ledger.set_price(&s, &key, id, 2.5).unwrap();
        assert!(ledger.set_price(&s, &key, id, 42.).is_err());
        ledger.attach_summary(&mut s, &m);
        assert!(s.farm.entries.is_empty() && s.farm.entries_omitted);
        assert!(s.farm.revision > before.revision);
        assert_eq!((s.farm.unpriced, s.farm.priced, s.farm.net_ex), (0, 1, 9.));
        ledger.attach(&mut s, &m);
        assert!(!s.farm.entries_omitted);
        let after = &s.farm.entries[1];
        assert_eq!(after.id, *id);
        assert_eq!(after.at, before.entries[1].at);
        assert_eq!(after.run_id, run);
        assert_eq!(after.quote.quantity, 4);
    }

    #[test]
    fn scope_and_token_isolation() {
        let (mut s, m) = fixture();
        let temp = tempfile::tempdir().unwrap();
        let mut ledger = Ledger::new(temp.path().to_owned());
        ledger.attach(&mut s, &m);
        let key = s.farm.scope.clone();
        let run = s.recent_runs[0].run_id.clone();
        let mut another = s.recent_runs[0].clone();
        another.run_id = "other".into();
        s.recent_runs.push(another);
        let preview = ledger.preview(&s, &key, &run, "2D", &m).unwrap();
        let rows = vec![row(0, 2, Some(75.))];
        assert!(ledger
            .commit(&s, &key, "other", &preview.token, rows.clone(), 0.)
            .is_err());
        for field in ["realm", "league", "path", "session"] {
            let mut b = s.clone();
            match field {
                "realm" => b.realm = "cn".into(),
                "league" => b.league = "Other".into(),
                "path" => b.path = "other/logs/Client.txt".into(),
                _ => b.session_id = "other".into(),
            }
            ledger.attach(&mut b, &m);
            assert_ne!(b.farm.scope, key);
            assert!(b.farm.entries.is_empty());
            assert!(ledger
                .commit(&b, &key, &run, &preview.token, rows.clone(), 0.)
                .is_err());
        }
        ledger.attach(&mut s, &m);
        assert!(ledger
            .commit(&s, &key, &run, &preview.token, rows.clone(), 0.)
            .is_err());
        let p = ledger.preview(&s, &key, &run, "2D", &m).unwrap();
        ledger.pending[0].created -= PREVIEW_TTL;
        assert!(ledger.commit(&s, &key, &run, &p.token, rows, 0.).is_err());
    }

    #[test]
    fn invalid_batches_are_atomic_and_valid_manual_price_is_frozen() {
        let (mut s, mut m) = fixture();
        let temp = tempfile::tempdir().unwrap();
        let mut ledger = Ledger::new(temp.path().to_owned());
        ledger.attach(&mut s, &m);
        let key = s.farm.scope.clone();
        let run = s.recent_runs[0].run_id.clone();
        let p = ledger.preview(&s, &key, &run, "神圣石\nOther", &m).unwrap();
        let first = row(0, 3, Some(2.25));
        for bad in [
            first.clone(),
            row(2, 1, None),
            row(1, 0, None),
            row(1, 1_000_001, None),
            row(1, 1, Some(f64::NAN)),
            row(1, 1, Some(-0.1)),
        ] {
            assert!(ledger
                .commit(&s, &key, &run, &p.token, vec![first.clone(), bad], 5.)
                .is_err());
            assert!(!ledger.path().exists());
        }
        ledger
            .commit(&s, &key, &run, &p.token, vec![first], 0.)
            .unwrap();
        m.d2e = 135.;
        ledger.attach(&mut s, &m);
        assert_eq!(s.farm.income_ex, 6.75);
        assert_eq!(s.farm.net_div, Some(0.05));
        assert_eq!(s.farm.entries[0].quote.source, "manual");
        let raw = fs::read_to_string(ledger.path()).unwrap();
        for private in ["Client.txt", "Trader", "listed for", "Other", &s.session_id] {
            assert!(!raw.contains(private));
        }
    }

    #[test]
    fn cost_only_and_unpriced_records_do_not_invent_loot_or_hourly() {
        let (mut s, m) = fixture();
        let temp = tempfile::tempdir().unwrap();
        let mut ledger = Ledger::new(temp.path().to_owned());
        ledger.attach(&mut s, &m);
        let key = s.farm.scope.clone();
        let run = s.recent_runs[0].run_id.clone();
        let p = ledger.preview(&s, &key, &run, "Unknown", &m).unwrap();
        ledger
            .commit(&s, &key, &run, &p.token, vec![row(0, 1, None)], 0.)
            .unwrap();
        ledger.attach(&mut s, &m);
        assert_eq!(
            (
                s.farm.priced,
                s.farm.unpriced,
                s.farm.net_div,
                s.farm.ex_per_hour
            ),
            (0, 1, None, None)
        );
        for invalid in [-1., 0., 1e10, f64::INFINITY] {
            assert!(ledger
                .commit(&s, &key, &run, COST_ID, vec![], invalid)
                .is_err());
        }
        ledger.commit(&s, &key, &run, COST_ID, vec![], 5.).unwrap();
        ledger.commit(&s, &key, &run, COST_ID, vec![], 5.).unwrap();
        assert!(ledger.commit(&s, &key, &run, COST_ID, vec![], 7.).is_err());
        s.total_map_sec = 59;
        ledger.attach(&mut s, &m);
        assert_eq!((s.farm.net_ex, s.farm.ex_per_hour), (-5., None));
        s.total_map_sec = 60;
        ledger.attach(&mut s, &m);
        assert_eq!(
            (s.farm.ex_per_hour, s.farm.div_per_hour),
            (Some(-300.), Some(-4.))
        );
    }

    #[test]
    fn failed_write_and_damaged_file_are_never_treated_as_a_new_book() {
        let (mut s, m) = fixture();
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path().join("not-a-dir");
        let mut ledger = Ledger::new(dir.clone());
        ledger.attach(&mut s, &m);
        let key = s.farm.scope.clone();
        let run = s.recent_runs[0].run_id.clone();
        fs::write(dir, b"locked").unwrap();
        assert!(ledger.commit(&s, &key, &run, COST_ID, vec![], 10.).is_err());
        assert!(ledger.book.entries.is_empty());
        let mut ledger = Ledger::new(temp.path().to_owned());
        let file = temp.path().join(format!("{key}.json"));
        fs::write(&file, b"{").unwrap();
        ledger.attach(&mut s, &m);
        assert_eq!(s.farm.warning, READ_FAILURE);
        assert!(ledger.commit(&s, &key, &run, COST_ID, vec![], 10.).is_err());
        assert_eq!(fs::read(file).unwrap(), b"{");
    }
}
