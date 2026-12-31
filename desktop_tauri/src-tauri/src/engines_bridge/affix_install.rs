//! Count final edits, not generated lines that a compatibility merge discarded.
use super::{patch_guard::MergeReport, CsdColorMode, CsdPatchConfig, GearColorScheme, CSD_FILES};
use poe2lab_engines::patch_engine::{patch_client_strings_alt_colors, patch_csd_with_edits};
use std::collections::HashSet;

#[derive(Default)]
pub(super) struct Report {
    pub lines: usize,
    pub custom_lines: usize,
    pub gear: HashSet<String>,
    pub gear_conflicts: usize,
    pub gear_unchanged: usize,
    pub alt: usize,
    pub alt_conflicts: usize,
    pub alt_unchanged: usize,
    pub notes: Vec<String>,
}

pub(super) fn enabled(csd: &CsdPatchConfig) -> bool {
    csd.enable_gear_t1_t3
        || csd.enable_negative_red_alerts
        || csd.enable_reward_alerts
        || csd.enable_foretold_bounty_alerts
        || csd.enable_map_hazards
        || csd.enable_sanctum_expedition_chest_monster
        || !csd.custom_affix_rules.is_empty()
}

pub(super) fn selection(csd: &CsdPatchConfig, alt: bool) -> String {
    let mode = match (csd.enable_gear_t1_t3, csd.gear_color_scheme, csd.mode) {
        (false, _, _) => "关闭",
        (true, GearColorScheme::Category, CsdColorMode::LineOnly) => "分类染色（整行染色，覆盖破溃原色）",
        (true, GearColorScheme::Category, _) => "分类染色（仅染数值，保留破溃原色）",
        (true, GearColorScheme::Tier, CsdColorMode::ValueOnly) => "T级染色（仅染数值，保留破溃原色，不加徽章）",
        (true, GearColorScheme::Tier, CsdColorMode::LineOnly) => "T级染色（整行染色，覆盖破溃原色，不加徽章）",
        (true, GearColorScheme::Tier, CsdColorMode::ColorAndTag) => "T级染色（数值染色 + 高档徽章，保留破溃原色）",
    };
    format!(
        " 装备词缀：{mode}；自定义规则 {} 条；Alt 来源色{}。",
        csd.custom_affix_rules.len(),
        if alt { "开启" } else { "关闭" }
    )
}

pub(super) fn compile(
    csd: &CsdPatchConfig,
    alt_path: Option<&str>,
    allowed: impl Fn(&str) -> bool,
    read: impl Fn(&str) -> Option<Vec<u8>>,
    mut stage: impl FnMut(&str, &[u8]) -> Result<Option<MergeReport>, String>,
) -> Result<Report, String> {
    let mut report = Report::default();
    if let Some(path) = alt_path.filter(|p| allowed(p)) {
        if let Some(raw) = read(path) {
            match patch_client_strings_alt_colors(&raw) {
                Err(_) => report.notes.push("Alt 来源表格式异常，已跳过。".into()),
                Ok((_, 0)) => report
                    .notes
                    .push("Alt 来源色无新增，可能已有样式或未匹配到表头。".into()),
                Ok((out, count)) => {
                    if let Some(merged) = stage(path, &out)? {
                        report.alt = merged.written;
                        report.alt_conflicts = merged.skipped;
                        report.alt_unchanged =
                            count.saturating_sub(merged.written + merged.skipped);
                    } else {
                        report.alt = count;
                    }
                }
            }
        } else {
            report.notes.push("未提取到 Alt 来源表，已跳过。".into());
        }
    }
    if report.alt_conflicts > 0 || report.alt_unchanged > 0 {
        report.notes.push(format!(
            "Alt 来源色：{} 项冲突保留，{} 项已相同。",
            report.alt_conflicts, report.alt_unchanged
        ));
    }
    if !enabled(csd) {
        return Ok(report);
    }

    for &name in CSD_FILES {
        let path = format!("data/statdescriptions/{name}");
        let gear_file = name == "stat_descriptions.csd" && csd.enable_gear_t1_t3;
        if !allowed(&path) {
            if gear_file {
                report
                    .notes
                    .push("装备词缀文件冲突，已保留现有文件。".into());
            }
            continue;
        }
        let Some(raw) = read(&path) else {
            if gear_file {
                report
                    .notes
                    .push("未提取到装备词缀主表，本次未写入装备染色。".into());
            } else {
                report.notes.push(format!("未提取到 {name}，已跳过。"));
            }
            continue;
        };
        let (out, blocks) = patch_csd_with_edits(name, &raw, csd);
        if gear_file && !blocks.values().any(|b| b.gear_stat.is_some()) {
            report
                .notes
                .push("装备词缀无新增，请核对已有样式、自定义规则及游戏版本。".into());
        }
        if blocks.is_empty() {
            continue;
        }
        let merged = stage(&path, &out)?;
        for (ordinal, edit) in blocks {
            if let Some(result) = &merged {
                if !result.csd_written.contains(&ordinal) {
                    if edit.gear_stat.is_some() {
                        if result.csd_conflicts.contains(&ordinal) {
                            report.gear_conflicts += 1;
                        } else {
                            report.gear_unchanged += 1;
                        }
                    }
                    continue;
                }
            }
            report.lines += edit.lines;
            report.custom_lines += edit.custom_lines;
            if let Some(id) = edit.gear_stat {
                report.gear.insert(id);
            }
        }
    }
    if report.gear_conflicts > 0 || report.gear_unchanged > 0 {
        report.notes.push(format!(
            "装备词缀：{} 组冲突保留，{} 组已相同。",
            report.gear_conflicts, report.gear_unchanged
        ));
    }
    if !csd.custom_affix_rules.is_empty() && report.custom_lines == 0 {
        report
            .notes
            .push("自定义词缀无新增，请核对关键词、门槛和已有样式。".into());
    }
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::super::{configure_csd, enforce_preset, fonts, patch_guard};
    use super::*;
    use poe2lab_engines::{
        font_vfx_engine::decode_utf16le_or_utf8,
        patch_engine::{get_patch_preset_config, Datc64Table, PatchPresetBundle},
    };
    use serde_json::json;
    use std::{fs, path::PathBuf};

    const MAIN: &str = "data/statdescriptions/stat_descriptions.csd";
    const ALT: &str = "data/balance/simplified chinese/clientstrings.datc64";

    fn cn_options(preset: PatchPresetBundle) -> CsdPatchConfig {
        let opts = json!({"include_gear_t1_t3":true, "csd_mode":"color_and_tag"});
        let mut bundle = get_patch_preset_config(preset);
        configure_csd(&mut bundle.csd_config, &opts, &json!({}));
        enforce_preset(&mut bundle, preset, "cn").unwrap();
        bundle.csd_config
    }

    #[test]
    fn selection_describes_the_effective_equipment_mode() {
        for preset in [PatchPresetBundle::StandardFull, PatchPresetBundle::Custom] {
            let cfg = cn_options(preset);
            assert!(selection(&cfg, true).contains("T级染色（数值染色 + 高档徽章，保留破溃原色）"));
        }
        let mut cfg = cn_options(PatchPresetBundle::CnZeroRenameV3);
        assert!(selection(&cfg, true).contains("T级染色（仅染数值，保留破溃原色，不加徽章）"));
        cfg.mode = CsdColorMode::LineOnly;
        assert!(selection(&cfg, false).contains("T级染色（整行染色，覆盖破溃原色，不加徽章）"));
        cfg.gear_color_scheme = GearColorScheme::Category;
        assert!(selection(&cfg, false).contains("分类染色（整行染色，覆盖破溃原色）"));
        cfg.mode = CsdColorMode::ValueOnly;
        assert!(selection(&cfg, false).contains("分类染色（仅染数值，保留破溃原色）"));
        cfg.enable_gear_t1_t3 = false;
        assert!(selection(&cfg, false).contains("装备词缀：关闭"));
    }

    #[test]
    fn merge_counts_only_applied_equipment_and_alt_edits() {
        let base = concat!(
            "description\n 1 base_maximum_life\n 1\n # \"{0:+d} 生命上限\"\n",
            "description\n 1 base_movement_velocity_+%\n 1\n 1|# \"移动速度提高 {0}%\"\n",
            "description\n 1 map_player_no_regeneration\n 1\n # \"无法回复\"\n",
        );
        let live = base.replace("生命上限", "已有样式");
        let mut table = Datc64Table::build_synthetic(16, 2);
        for (i, tag) in ["Prefix", "Suffix"].into_iter().enumerate() {
            table.write_string(i, 0, &format!("ModDescriptionLine{tag}"));
            table.write_string(i, 8, &format!("{tag} {{0}}"));
        }
        let mut existing = table.clone();
        existing.write_string(0, 8, "已有前缀 {0}");
        let cfg = cn_options(PatchPresetBundle::StandardFull);
        let dir = tempfile::tempdir().unwrap();
        let report = compile(
            &cfg,
            Some(ALT),
            |p| matches!(p, MAIN | ALT),
            |p| {
                Some(if p == MAIN {
                    base.as_bytes().to_vec()
                } else {
                    table.to_bytes()
                })
            },
            |path, out| {
                let (bytes, merged) = if path == MAIN {
                    patch_guard::merge_resource(path, base.as_bytes(), live.as_bytes(), out)?
                } else {
                    patch_guard::merge_resource(path, &table.to_bytes(), &existing.to_bytes(), out)?
                };
                fonts::stage_builtin(dir.path(), path, &bytes)?;
                Ok(Some(merged))
            },
        )
        .unwrap();
        assert_eq!(
            (report.gear.len(), report.gear_conflicts, report.lines),
            (1, 1, 4)
        );
        assert!(report.gear.contains("base_movement_velocity_+%"));
        assert_eq!((report.alt, report.alt_conflicts), (1, 1));
        let text = decode_utf16le_or_utf8(&fs::read(dir.path().join(MAIN)).unwrap());
        assert!(text.contains("已有样式") && !text.contains("顶生命") && text.contains("高移速"));
        let after = Datc64Table::parse(&fs::read(dir.path().join(ALT)).unwrap()).unwrap();
        assert_eq!(after.read_string(0, 8).unwrap(), "已有前缀 {0}");
        assert_eq!(
            after.read_string(1, 8).unwrap(),
            "<rgb(135,230,162)>{{Suffix {0}}}"
        );
    }

    #[test]
    fn absent_or_unmatched_equipment_is_not_reported_as_installed() {
        let cfg = cn_options(PatchPresetBundle::StandardFull);
        for (input, expected) in [(None, "未提取到装备"), (Some(vec![]), "装备词缀无新增")]
        {
            let report = compile(
                &cfg,
                Some(ALT),
                |p| matches!(p, MAIN | ALT),
                |p| {
                    if p == MAIN {
                        input.clone()
                    } else {
                        Some(vec![0])
                    }
                },
                |_, _| panic!("nothing to stage"),
            )
            .unwrap();
            assert!(report.gear.is_empty() && report.alt == 0);
            assert!(report.notes.join("").contains(expected));
            assert!(report.notes.join("").contains("Alt 来源表格式异常"));
        }
    }

    // Resolve the row that the client's raw roll actually selects. Looking for a
    // colour anywhere in the block would pass even if only the top roll was styled.
    fn selected_row<'a>(body: &'a str, ids: &str, rolls: &[i32]) -> (&'a str, &'a str) {
        let eol = if body.contains("\r\n") { "\r\n" } else { "\n" };
        let header = format!("\t{} {ids}{eol}", rolls.len());
        let block = body
            .split_once(&header)
            .unwrap_or_else(|| panic!("missing stat: {ids}"))
            .1
            .split("\ndescription")
            .next()
            .unwrap();
        let zh = block.split_once("lang \"Simplified Chinese\"").unwrap().1;
        let mut rows = zh.trim_start().lines().map(str::trim);
        let count: usize = rows.next().unwrap().parse().unwrap();
        let rows: Vec<_> = rows
            .take_while(|s| !s.is_empty() && !s.starts_with("lang "))
            .collect();
        assert_eq!(rows.len(), count, "{ids}: incorrect language row count");
        let mut hits = rows.into_iter().filter_map(|row| {
            let (selectors, quoted) = row.split_once('"').unwrap();
            assert_eq!(selectors.split_whitespace().count(), rolls.len(), "{ids}");
            let hit = selectors.split_whitespace().zip(rolls).all(|(s, &roll)| {
                let (lo, hi) = s.split_once('|').unwrap_or((s, s));
                (lo == "#" || roll >= lo.parse::<i32>().unwrap())
                    && (hi == "#" || roll <= hi.parse::<i32>().unwrap())
            });
            hit.then(|| quoted.rsplit_once('"').unwrap())
        });
        let hit = hits
            .next()
            .unwrap_or_else(|| panic!("no row: {ids} {rolls:?}"));
        assert!(hits.next().is_none(), "overlapping rolls: {ids} {rolls:?}");
        hit
    }

    fn check_equipment_rows(vanilla: &str, staged: &str, tagged: bool) {
        let bow: [(&str, &[i32], &str); 7] = [
            (
                "local_physical_damage_+% local_weapon_no_physical_damage",
                &[61, 0],
                "canonical_line",
            ),
            (
                "local_minimum_added_physical_damage local_maximum_added_physical_damage",
                &[9, 15],
                "",
            ),
            ("local_accuracy_rating", &[45], ""),
            ("local_attribute_requirements_+%", &[-15], "negate 1"),
            ("projectile_skill_gem_level_+", &[1], ""),
            ("additional_dexterity", &[16], ""),
            (
                "chance_to_fire_1_additional_projectile_%_with_rollover_with_bow_attacks",
                &[1],
                "",
            ),
        ];
        let mut colours = HashSet::new();
        for (ids, rolls, tail) in bow {
            let (original, original_tail) = selected_row(vanilla, ids, rolls);
            let (text, suffix) = selected_row(staged, ids, rolls);
            println!("  {ids} {rolls:?} \"{text}\"{suffix}");
            assert_eq!(suffix, original_tail, "{ids}");
            assert_eq!(suffix.trim(), tail, "{ids}");
            assert!(!text.contains('☠'), "{ids} is not a hazard");
            let (rgb, inner) = text
                .strip_prefix("<rgb(")
                .and_then(|s| s.split_once(")>{{"))
                .unwrap_or_else(|| panic!("expected whole-line colour: {ids} {text}"));
            let channels: Vec<u8> = rgb.split(',').map(|v| v.parse().unwrap()).collect();
            assert_eq!(channels.len(), 3, "{ids}");
            colours.insert(channels);
            assert_eq!(inner.strip_suffix("}}"), Some(original), "{ids}");
        }
        assert_eq!(colours.len(), bow.len(), "bow colours: {colours:?}");
        for (id, value, badge) in [
            ("local_energy_shield", 91, "顶护盾"),
            ("spell_damage_+%", 39, "顶法伤"),
            ("base_movement_velocity_+%", 35, "高移速"),
            ("base_fire_damage_resistance_%", 41, "高火抗"),
        ] {
            let (original, original_tail) = selected_row(vanilla, id, &[value]);
            let (text, suffix) = selected_row(staged, id, &[value]);
            let prefix = if tagged {
                format!("<nemesismod>{{{{[{badge}]}}}} ")
            } else {
                String::new()
            };
            assert_eq!(
                text,
                format!("{prefix}<nemesismod>{{{{{original}}}}}"),
                "{id}"
            );
            assert_eq!(suffix, original_tail, "{id}");
        }
    }

    #[test]
    #[ignore = "POE2LAB_AFFIX_COPIES points to offline WeGame vanilla and live extracts"]
    fn cn_oneclick_staged_affix_roundtrip() {
        let root = PathBuf::from(std::env::var_os("POE2LAB_AFFIX_COPIES").unwrap());
        let vanilla = decode_utf16le_or_utf8(&fs::read(root.join("vanilla").join(MAIN)).unwrap());
        let (coloured, count) =
            patch_client_strings_alt_colors(&fs::read(root.join("vanilla").join(ALT)).unwrap())
                .unwrap();
        assert_eq!(count, 8);
        let expected_alt = Datc64Table::parse(&coloured).unwrap();
        for sample in ["vanilla", "live"] {
            let source = root.join(sample);
            for preset in [
                PatchPresetBundle::StandardFull,
                PatchPresetBundle::Custom,
                PatchPresetBundle::CnZeroRenameV3,
            ] {
                let cfg = cn_options(preset);
                let dir = tempfile::tempdir().unwrap();
                let report = compile(
                    &cfg,
                    Some(ALT),
                    |_| true,
                    |p| fs::read(source.join(p)).ok(),
                    |path, data| {
                        fonts::stage_builtin(dir.path(), path, data)?;
                        Ok(None)
                    },
                )
                .unwrap();
                println!(
                    "{sample} {preset:?} gear={} alt={} CSD lines={} notes={:?}",
                    report.gear.len(),
                    report.alt,
                    report.lines,
                    report.notes
                );
                assert!(report
                    .notes
                    .iter()
                    .all(|n| report.alt == 0 && n.starts_with("Alt 来源色无新增")));
                assert!(!report.gear.is_empty());
                if sample == "vanilla" {
                    assert_eq!(report.alt, count);
                } else {
                    assert!(matches!(report.alt, 0 | 7));
                }
                let body = decode_utf16le_or_utf8(&fs::read(dir.path().join(MAIN)).unwrap());
                check_equipment_rows(&vanilla, &body, preset != PatchPresetBundle::CnZeroRenameV3);

                // An already-repaired live Alt table need not be staged again.
                let installed = |p: &str| {
                    fs::read(dir.path().join(p))
                        .or_else(|_| fs::read(source.join(p)))
                        .ok()
                };
                let staged = Datc64Table::parse(&installed(ALT).unwrap()).unwrap();
                assert_eq!(staged.row_count, expected_alt.row_count);
                for i in 0..staged.row_count {
                    assert_eq!(
                        staged.read_string(i, 8),
                        expected_alt.read_string(i, 8),
                        "row {i}"
                    );
                }
                let repeat = compile(
                    &cfg,
                    Some(ALT),
                    |_| true,
                    installed,
                    |p, _| panic!("duplicate write: {p}"),
                )
                .unwrap();
                assert_eq!((repeat.lines, repeat.alt), (0, 0));
            }
        }
    }
}
