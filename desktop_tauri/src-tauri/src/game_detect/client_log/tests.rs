use super::*;
use std::io::Write;

const GENERATION: &str = r#"Generating level 79 area "MapBloomingField" with seed 123"#;
const ENTRY: &str = "[SCENE] Set Source [盛放田野]";
const HOME: &str = "[SCENE] Set Source [藏身处：运河]";
const WHISPER: &str = "@From Trader: I would like to buy your Sample listed for 2 divine";

fn line(second: i64, msg: &str) -> String {
    let t = Local.timestamp_opt(second, 0).single().unwrap();
    let level = if msg.starts_with("Generating level") {
        "DEBUG"
    } else {
        "INFO"
    };
    format!(
        "{} 1234 00fd [{level} Client 42] {msg}",
        t.format("%Y/%m/%d %H:%M:%S")
    )
}

fn replay(events: &[(i64, &str)], now: i64) -> LogSnapshot {
    let base = local_stamp("2026/12/20 12:00:00").unwrap();
    let lines = events
        .iter()
        .map(|(sec, msg)| line(base + sec, msg))
        .collect::<Vec<_>>();
    parse_log_lines(
        &lines.iter().map(String::as_str).collect::<Vec<_>>(),
        Some((base + now) as f64),
        123.,
        2.,
        55.,
    )
}

#[test]
fn segmented_reentry_retains_id_without_counting_loading_or_town() {
    let events = [
        (0, "[STARTUP] Game Start"),
        (1, GENERATION),
        (2, "[SCENE] Set Source [(null)]"),
        (3, ENTRY),
        (4, "[LOADING SCREEN] (盛放田野) Duration = 1.0 seconds"),
        (5, ": 你已进入 盛放田野。"),
        (6, ": Test has been slain."),
        (7, WHISPER),
        (103, "Connecting to instance server"),
        (
            104,
            r#"Generating level 60 area "HideoutCanal" with seed 2"#,
        ),
        (105, HOME),
        (110, WHISPER),
        (160, GENERATION),
        (163, ENTRY),
        (200, ": You have entered Canal Hideout."),
    ];
    let initial = replay(&events[..8], 80);
    let first = initial.active_run.unwrap();
    assert_eq!(first.elapsed_sec, 77);
    assert_eq!(first.area_id, "MapBloomingField");
    assert_eq!(first.zone, "盛放田野 (Lv.79)");
    let home = replay(&events[..12], 150);
    assert_eq!(
        (home.total_map_sec, home.run_count, home.hideout_sec),
        (100, 1, 45)
    );
    assert_eq!(home.recent_runs[0].run_id, first.run_id);
    let second = replay(&events[..14], 193);
    let active = second.active_run.unwrap();
    assert_eq!(active.run_id, first.run_id);
    assert_eq!(active.elapsed_sec, 130);
    assert_eq!((second.run_count, second.total_map_sec), (0, 0));
    let result = replay(&events, 210);
    assert_eq!(
        (result.total_map_sec, result.hideout_sec, result.run_count),
        (137, 65, 1)
    );
    let r = &result.recent_runs[0];
    assert_eq!((r.portals, r.deaths, r.whispers), (2, 1, 1));
    assert_eq!(
        (
            result.trade_whisper_count,
            result.net_div,
            result.div_per_hour
        ),
        (2, 0., 0.)
    );
}

#[test]
fn only_confirmed_atlas_areas_start_maps() {
    for area in [
        "G1_2",
        "G6_town",
        "HideoutCanal",
        "MapHideoutCanal_Claimable",
        "MapLeaguePortal",
        "MapUberBoss_IronCitadel_Quest",
        "MapUnknown",
        "SanctumTrial",
    ] {
        let generation = format!("Generating level 82 area \"{area}\" with seed 7");
        let s = replay(&[(0, &generation), (1, ENTRY)], 10);
        assert!(!s.in_map, "{area}");
        assert_eq!(s.total_map_sec, 0);
    }
    for input in [
        vec![(0, GENERATION)],
        vec![(0, ENTRY)],
        vec![(0, GENERATION), (100, ENTRY)],
        vec![(0, GENERATION), (1, HOME)],
        vec![(0, GENERATION), (1, "[SCENE] Set Source [Atlas]")],
        vec![(0, GENERATION), (1, "[SCENE] Set Source [第一章]")],
        vec![(0, GENERATION), (1, ": 你已进入克里费尔营地。")],
        vec![
            (
                0,
                "#Notice: Generating level 79 area \"MapBloomingField\" with seed 123",
            ),
            (1, ENTRY),
        ],
        vec![
            (0, GENERATION),
            (1, "@From Test: You have entered Blooming Field."),
        ],
    ] {
        let s = replay(&input, 110);
        assert!(!s.in_map && s.run_count == 0);
    }
    let campaign = replay(
        &[
            (0, r#"Generating level 2 area "G1_2" with seed 7"#),
            (1, "[SCENE] Set Source [克里费尔]"),
        ],
        10,
    );
    assert_eq!(campaign.current_zone, "克里费尔");
    assert_eq!(campaign.hideout_sec, 0);
    let arena = replay(
        &[
            (
                0,
                r#"Generating level 82 area "MapUberBoss_FallenStar" with seed 7"#,
            ),
            (1, "[SCENE] Set Source [舆图]"),
            (2, "[SCENE] Set Source [金司马区废墟]"),
            (3, "[LOADING SCREEN] (金司马区废墟) Duration = 0.8 seconds"),
            (4, ": You have entered Kingsmarch Ruins."),
        ],
        12,
    );
    assert_eq!(arena.active_run.unwrap().elapsed_sec, 10);
    assert_eq!(arena.hideout_sec, 0);
}

#[test]
fn every_catalogued_map_pairs_with_its_scene_and_preserves_its_area_id() {
    let pattern = Regex::new(r#""(Map[^"]+)" => "([^"]+)""#).unwrap();
    let mut checked = 0;
    for entry in pattern.captures_iter(include_str!("../area_names.rs")) {
        let generated = format!(r#"Generating level 79 area "{}" with seed 123"#, &entry[1]);
        let scene = format!("[SCENE] Set Source [{}]", &entry[2]);
        let s = replay(&[(0, &generated), (1, &scene)], 30);
        assert_eq!(
            s.active_run.as_ref().map(|run| run.area_id.as_str()),
            Some(&entry[1])
        );
        checked += 1;
    }
    assert!(checked >= 161);
}

#[test]
fn localized_scene_overrides_id_and_same_name_different_seed_is_new() {
    let other = GENERATION.replace("123", "456");
    let s = replay(
        &[
            (0, GENERATION),
            (1, ": You have entered Blooming Field."),
            (21, &other),
            (23, "[SCENE] Set Source [<label>{[☆标记]} 花田]"),
            (24, "#Chat: : Test has been slain."),
            (25, "@From Test: : 你已进入 藏身处。"),
        ],
        33,
    );
    let active = s.active_run.unwrap();
    assert_eq!(active.zone_cn, "花田");
    assert_eq!(active.elapsed_sec, 10);
    assert_eq!(s.recent_runs[0].zone_cn, "盛放田野");
    assert_ne!(s.recent_runs[0].run_id, active.run_id);
    assert_eq!((s.run_count, s.total_map_sec, s.total_deaths), (1, 20, 0));
    let fallback = replay(
        &[
            (0, GENERATION),
            (
                2,
                "[LOADING SCREEN] (Blooming Field) Duration = 2.1 seconds",
            ),
        ],
        12,
    );
    assert!(fallback.in_map);
    assert_eq!(fallback.active_run.unwrap().elapsed_sec, 10);
}

#[test]
fn offline_and_scene_clear_stop_time_without_losing_the_session() {
    let log = [
        (0, GENERATION),
        (1, ENTRY),
        (11, "[SCENE] Clear"),
        (12, "Connecting to login server"),
        (13, "Abnormal disconnect: server stopped."),
        (130, "Connecting to instance server"),
        (131, GENERATION),
        (132, ENTRY),
        (142, "Abnormal disconnect"),
        (201, "[STARTUP] Game Start"),
    ];
    let offline = replay(&log[..5], 70);
    assert_eq!(offline.status, "offline");
    assert_eq!(offline.total_map_sec, 10);
    assert!(!offline.in_map);
    let after = replay(&log[..9], 180);
    assert_eq!(after.session_id, offline.session_id);
    assert_eq!(
        (
            after.run_count,
            after.total_map_sec,
            after.recent_runs[0].portals
        ),
        (1, 20, 2)
    );
    let next = replay(&log, 220);
    assert_ne!(next.session_id, after.session_id);
    assert_eq!((next.run_count, next.total_map_sec), (0, 0));
    let stale = replay(
        &[(0, GENERATION), (1, ENTRY), (51, ": Test has been slain.")],
        600,
    );
    assert_eq!(stale.status, "offline");
    assert_eq!(stale.total_map_sec, 50);
    assert_eq!(stale.zone_start_ts, 0.);
    let fresh = replay(
        &[
            (0, GENERATION),
            (1, ENTRY),
            (3600, GENERATION),
            (3601, ENTRY),
        ],
        3605,
    );
    assert_eq!(fresh.run_count, 0);
    assert_eq!(fresh.active_run.unwrap().elapsed_sec, 4);
}

#[test]
fn watcher_only_reads_appends_keeps_partial_utf8_and_does_not_replay_whispers() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("Client.txt");
    let watch = ClientLogWatcher::new();
    let path_s = path.to_string_lossy().to_string();
    assert_eq!(watch.set_path(path_s.clone()).status, "missing");
    let start = unix_now() as i64 - 12;
    let first = format!(
        "{}\n{}\n",
        line(start, "[STARTUP] Game Start"),
        line(start + 1, GENERATION)
    );
    let utf8 = format!("{}\r\n", line(start + 2, ENTRY));
    let middle = utf8.find('盛').unwrap() + 1;
    let mut bytes = first.into_bytes();
    bytes.extend_from_slice(&utf8.as_bytes()[..middle]);
    fs::write(&path, bytes).unwrap();
    let s = watch.set_path(path_s.clone());
    assert_eq!(s.status, "idle");
    assert_eq!(watch.state.lock().unwrap().poll().0, false);
    {
        let mut file = fs::OpenOptions::new().append(true).open(&path).unwrap();
        file.write_all(&utf8.as_bytes()[middle..]).unwrap();
        writeln!(file, "{}", line(start + 3, WHISPER)).unwrap();
    }
    let (s, offers) = watch.poll_once(0., 0., 0.);
    assert_eq!(s.active_run.as_ref().unwrap().zone_cn, "盛放田野");
    assert_eq!(offers.len(), 1);
    assert_eq!(watch.state.lock().unwrap().poll().0, false);
    assert!(watch.poll_once(0., 0., 0.).1.is_empty());
    let reopened = ClientLogWatcher::new().set_path(path_s.clone());
    assert_eq!(reopened.session_id, s.session_id);
    assert_eq!(
        reopened.active_run.unwrap().run_id,
        s.active_run.unwrap().run_id
    );
    // A larger replacement cannot be treated as an append to the first session.
    fs::write(
        &path,
        format!(
            "{}\n{}\n{}\n{}\n{}\n",
            line(start + 4, "[STARTUP] Game Start"),
            line(start + 5, WHISPER),
            line(start + 6, WHISPER),
            line(start + 7, WHISPER),
            line(start + 8, HOME)
        ),
    )
    .unwrap();
    let (rotated, offers) = watch.poll_once(0., 0., 0.);
    assert!(offers.is_empty());
    assert!(!rotated.in_map && rotated.run_count == 0);
    assert_eq!(rotated.trade_whisper_count, 3);
    assert_ne!(rotated.session_id, s.session_id);
    fs::write(&path, b"").unwrap();
    assert_eq!(watch.poll_once(0., 0., 0.).0.status, "idle");
    assert_eq!(watch.set_path(String::new()).status, "missing");
    assert!(watch.get_snapshot().path.is_empty());
}

#[test]
fn restart_after_large_session_keeps_start_and_instance_even_at_block_boundary() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("Client.txt");
    let start = unix_now() as i64 - 30;
    let startup = line(start, "  [STARTUP] Game Start");
    let mut bytes = format!("{}\n", line(start - 10, "[STARTUP] Game Start")).into_bytes();
    bytes.extend_from_slice(b"\xff\n");
    let startup_offset = bytes.len() as u64;
    bytes.extend_from_slice(format!("{startup}\r\n").as_bytes());
    bytes.extend_from_slice(
        format!(
            "{}\n{}\n",
            line(start + 1, GENERATION),
            line(start + 2, ENTRY)
        )
        .as_bytes(),
    );
    fs::write(&path, &bytes).unwrap();
    let mut tail = Tail::default();
    tail.read(&path).unwrap();
    let session_id = tail.session.id.clone();
    let run_id = tail.session.runs[0].run_id.clone();
    let target_len = startup_offset + startup.len() as u64 - 3 + 9 * BLOCK - 8 * 512;
    let end = format!(
        "\n{}\n",
        line(start + 5, "@From Trader: [STARTUP] Game Start")
    );
    bytes.resize(target_len as usize - end.len(), b'x');
    bytes.extend_from_slice(end.as_bytes());
    fs::write(&path, &bytes).unwrap();
    assert_eq!(
        Tail::replay_start(&mut File::open(&path).unwrap(), target_len).unwrap(),
        (startup_offset, false)
    );
    let mut restored = Tail::default();
    assert!(restored.read(&path).unwrap().1.is_empty());
    assert_eq!(restored.session.id, session_id);
    assert_eq!(restored.session.runs[0].run_id, run_id);
    assert_eq!(restored.session.active, Some(0));
    assert!(!restored.read(&path).unwrap().0);
}

/// Opt-in smoke test; the paths are supplied by the caller, never persisted.
/// Only aggregate counts leave the test, never character names or log lines.
#[test]
#[ignore = "requires explicitly supplied local CN and global Client.txt paths"]
fn replay_local_logs_read_only() {
    use std::io::{BufRead, BufReader};
    for (realm, key) in [
        ("cn", "POE2_TEST_CN_LOG"),
        ("global", "POE2_TEST_GLOBAL_LOG"),
    ] {
        let path = PathBuf::from(std::env::var_os(key).expect("local fixture not configured"));
        let file = File::open(&path).expect("open local log");
        let mut reader = BufReader::new(file);
        let mut buf = Vec::new();
        let mut session = Session::default();
        let (mut lines, mut generated, mut paired, mut atlas) = (0, 0, 0, 0);
        let mut entries = HashSet::new();
        loop {
            buf.clear();
            if reader.read_until(b'\n', &mut buf).unwrap() == 0 || !buf.ends_with(b"\n") {
                break;
            }
            lines += 1;
            let line = String::from_utf8_lossy(&buf);
            let previous = session.pending.is_some();
            session.ingest(line.trim_end());
            if let Some(g) = &session.pending {
                if !previous {
                    generated += 1;
                    if g.code.starts_with("Map") && area_names::lookup(&g.code).is_some() {
                        atlas += 1;
                    }
                }
            } else if previous && !session.zone.is_empty() {
                paired += 1;
            }
            if let Some(i) = session.active {
                entries.insert(session.runs[i].run_id.clone());
            }
        }
        let mut tail = Tail::default();
        assert!(tail.read(&path).unwrap().1.is_empty());
        assert!(session.id == tail.session.id);
        assert!(session.zone == tail.session.zone);
        assert_eq!(session.runs.len(), tail.session.runs.len());
        assert_eq!(session.hub_sec, tail.session.hub_sec);
        assert!(!tail.read(&path).unwrap().0);
        assert!(generated > 0 && paired > 0);
        assert!(entries.len() <= atlas);
        let snap = session.sample(unix_now(), None);
        assert_eq!((snap.net_div, snap.div_per_hour), (0., 0.));
        println!("{realm}: lines={lines} generated={generated} paired={paired} atlas={atlas} runs={} tail_matches_full=true", entries.len());
    }
}
