//! Colour common item descriptions without inferring a slot, source or tier.
//! A numeric selector controls the roll; `negate 1` only controls formatting.
use super::{
    colorize_placeholder_only, csd_min_ranges, gear_catalog, wrap_csd_color, CsdColorMode,
    CsdPatchConfig, GearBand, CLR_LETHAL, CLR_ROLL_NEUTRAL,
};
use regex::Regex;
use std::sync::LazyLock;

const BOW_PROJECTILE: &str =
    "chance_to_fire_1_additional_projectile_%_with_rollover_with_bow_attacks";
const REDUCED_BURDEN: &str = "rgb(168,238,102)";

// A displayed reduction of 15 is stored as -15. Reflect the selector before
// applying the same visible-value threshold used for positive rolls.
pub(super) fn reduction_ranges(
    range: &str,
    min: f64,
    tail: &str,
) -> Option<(String, Option<String>)> {
    fn reflect(range: &str) -> Option<String> {
        let flip = |s: &str| {
            if s == "#" {
                Some("#".to_string())
            } else {
                Some(s.parse::<i32>().ok()?.checked_neg()?.to_string())
            }
        };
        if let Some((lo, hi)) = range.split_once('|') {
            Some(format!("{}|{}", flip(hi)?, flip(lo)?))
        } else {
            flip(range)
        }
    }
    let (selected, rest) = csd_min_ranges(&reflect(range)?, min, tail)?;
    Some((reflect(&selected)?, rest.as_deref().and_then(reflect)))
}

pub(super) fn beneficial_reduction(id: &str) -> bool {
    matches!(
        id,
        "local_attribute_requirements_+%"
            | "global_equipment_attribute_requirements_+%"
            | "global_item_attribute_requirements_+%"
            | "global_gem_attribute_requirements_+%"
            | "global_weapon_attribute_requirements_+%"
            | "global_gem_attribute_requirements_+%_final_from_gemling"
            | "curse_effect_on_self_+%"
            | "local_left_ring_slot_curse_effect_on_self_+%"
            | "local_right_ring_slot_curse_effect_on_self_+%"
            | "self_bleed_duration_+%"
            | "local_self_bleed_duration_+%_during_flask_effect"
    )
}

// Never assume that lowering an arbitrary statistic penalises the player.
// Map/expedition-specific alerts are also evaluated by their dedicated rules.
pub(super) fn harmful_reduction(id: &str) -> bool {
    matches!(
        id,
        "map_additional_player_maximum_resistances_%"
            | "map_player_maximum_resistances_%"
            | "player_max_res"
            | "base_maximum_fire_damage_resistance_%"
            | "base_maximum_cold_damage_resistance_%"
            | "base_maximum_lightning_damage_resistance_%"
            | "base_maximum_chaos_damage_resistance_%"
            | "base_fire_damage_resistance_%"
            | "base_cold_damage_resistance_%"
            | "base_lightning_damage_resistance_%"
            | "base_chaos_damage_resistance_%"
            | "base_resist_all_elements_%"
    )
}

fn family_color(family: &str) -> &'static str {
    match family {
        "physical" => "rgb(255,159,85)",
        "attack" => "rgb(105,194,255)",
        "skill" => "rgb(219,157,255)",
        "attribute" => "rgb(90,238,168)",
        "projectile" => "rgb(84,228,240)",
        "speed" => "rgb(155,237,192)",
        "life" => "rgb(255,143,155)",
        "mana" => "rgb(122,169,255)",
        "resistance" => "rgb(133,226,210)",
        "defence" => "rgb(150,211,255)",
        "critical" => "rgb(255,152,203)",
        "minion" => "rgb(185,180,255)",
        "spell" => "rgb(203,169,255)",
        "elemental" => "rgb(255,191,135)",
        _ => "rgb(232,211,148)",
    }
}

// IDs are locale-independent. For the rest of the banded stats use their
// catalog family, never a loose substring of the translated description.
pub(super) fn ordinary_color(id: &str, desc: &str) -> &'static str {
    let family = match id {
        "local_physical_damage_+%" => "physical",
        "local_accuracy_rating" | "accuracy_rating" => "attack",
        "additional_dexterity"
        | "additional_strength"
        | "additional_intelligence"
        | "additional_all_attributes"
        | "base_all_attributes" => "attribute",
        "base_maximum_life" => "life",
        "base_maximum_mana" => "mana",
        "base_movement_velocity_+%" => "speed",
        "base_item_found_rarity_+%" | "item_found_rarity_+%" => "utility",
        "local_energy_shield" => "defence",
        _ if id.ends_with("_skill_gem_level_+") => "skill",
        _ if id.ends_with("_damage_resistance_%") => "resistance",
        _ => gear_catalog::matching_family(desc).unwrap_or("utility"),
    };
    family_color(family)
}

pub(super) fn paint(desc: &str, color: &str, badge: &str, mode: CsdColorMode) -> String {
    match mode {
        CsdColorMode::LineOnly => wrap_csd_color(color, desc),
        CsdColorMode::ValueOnly => {
            if desc.contains('{') {
                colorize_placeholder_only(desc, color)
            } else {
                // Leave boolean equipment text unwrapped so PoE2's native
                // Fractured (破溃) / Desecrated / Crafted line color shows through.
                desc.to_owned()
            }
        }
        CsdColorMode::ColorAndTag => {
            // Color only the numeric placeholders (and optional high-roll badge) so
            // the remaining stat text inherits PoE2's native Fractured (破溃) gold color.
            let body = if desc.contains('{') {
                colorize_placeholder_only(desc, color)
            } else {
                desc.to_owned()
            };
            if badge.is_empty() {
                body
            } else {
                format!(
                    "{} {}",
                    wrap_csd_color(color, &format!("[{}]", label(badge))),
                    body
                )
            }
        }
    }
}

fn label(badge: &str) -> String {
    badge
        .replace("T1", "高")
        .replace("T2", "优")
        .replace("T3", "良")
}

fn equipment_candidate(id: &str) -> bool {
    ![
        "map_",
        "monster_",
        "monsters_",
        "sanctum_",
        "expedition_",
        "chest_",
        "strongbox_",
        "atlas_",
        "foretold_",
        "skill_",
        "support_",
        "passive_",
        "delve_",
        "heist_",
        "ultimatum_",
        "area_",
        "shrine_",
        "display_",
    ]
    .iter()
    .any(|prefix| id.starts_with(prefix))
}

/// Permit paired rolls only when the two identifiers describe the same range.
pub(super) fn damage_pair(ids: &[&str]) -> bool {
    let [min, max] = ids else { return false };
    let Some((prefix, damage)) = min.split_once("minimum_added_") else {
        return false;
    };
    matches!(prefix, "" | "local_" | "attack_" | "spell_" | "base_")
        && [
            "physical_damage",
            "fire_damage",
            "cold_damage",
            "lightning_damage",
            "chaos_damage",
        ]
        .iter()
        .any(|kind| damage.starts_with(kind))
        && max.split_once("maximum_added_") == Some((prefix, damage))
}

pub(super) fn unbanded_rows(
    ids: &[&str],
    range: &str,
    desc: &str,
    negative: bool,
    pair: bool,
    mode: CsdColorMode,
) -> Vec<(String, String)> {
    let id = ids[0];
    if pair {
        if range != "# #" || !desc.contains("{0}") || !desc.contains("{1}") {
            return vec![];
        }
        let color = match id {
            "local_minimum_added_physical_damage" => "rgb(255,208,100)",
            "local_minimum_added_fire_damage" => "rgb(255,138,98)",
            "local_minimum_added_cold_damage" => "rgb(117,223,255)",
            "local_minimum_added_lightning_damage" => "rgb(255,237,114)",
            "local_minimum_added_chaos_damage" => "rgb(206,157,255)",
            _ => match gear_catalog::matching_family(desc) {
                Some(family) => family_color(family),
                None => return vec![],
            },
        };
        return vec![(range.to_owned(), paint(desc, color, "", mode))];
    }
    if ids.len() != 1 || !equipment_candidate(id) || range.contains(' ') {
        return vec![];
    }
    let color = if beneficial_reduction(id) {
        if !negative {
            return vec![];
        }
        REDUCED_BURDEN
    } else if id == BOW_PROJECTILE && !negative {
        family_color("projectile")
    } else if let Some(family) = gear_catalog::matching_family(desc) {
        family_color(family)
    } else {
        return vec![];
    };
    let painted = paint(desc, color, "", mode);
    if negative || !desc.contains('{') {
        return vec![(range.to_owned(), painted)];
    }
    // A bare # can also include a penalty. Do not classify zero or negative
    // values as a positive item bonus or re-split the remainder on reapply.
    let Some((positive, rest)) = csd_min_ranges(range, 1.0, "") else {
        return vec![];
    };
    let mut rows = vec![(positive, painted)];
    if let Some(rest) = rest {
        rows.push((rest, desc.to_owned()));
    }
    rows
}

// Reconstruct only the exact markup written by the previous Lab renderer
// (both numeric-only and prior v3.2.x whole-line styles for our exact colors).
// Validate the round-trip before treating an existing tag as ours so imported
// third-party tags like `<rare>` are never touched.
pub(super) fn previous_numbers(
    id: &str,
    desc: &str,
    range: &str,
    bands: &[GearBand],
    pair: bool,
    reduction: bool,
    old_numeric_section: bool,
    cfg: &CsdPatchConfig,
) -> Option<String> {
    static NUMBER: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"<[^<>{}]+>\{\{(\{[0-9]*(?::[+\-.0-9dfg%]+)?\})\}\}").unwrap()
    });
    let unwrap_whole = |text: &str, color: &str| -> Option<String> {
        let body = text
            .strip_prefix(&format!("<{color}>{{{{"))
            .and_then(|s| s.strip_suffix("}}"))?;
        (!body.contains(['<', '>']) && body.contains('{')).then(|| body.to_owned())
    };
    if reduction {
        let color = cfg.color(CLR_LETHAL);
        if let Some(body) = desc
            .strip_prefix(&format!("<{color}>{{{{☠"))
            .and_then(|s| s.strip_suffix("}}"))
        {
            return (!body.contains(['<', '>']) && body.contains('{')).then(|| body.to_owned());
        }
        if let Some(body) = unwrap_whole(desc, REDUCED_BURDEN) {
            return Some(body);
        }
        return numeric_body(desc, color, &NUMBER);
    }
    if pair || !bands.is_empty() {
        if let Some(body) = numeric_body(desc, CLR_ROLL_NEUTRAL, &NUMBER) {
            return Some(body);
        }
    }
    if let Some((_, color, badge)) = bands
        .iter()
        .find(|(r, c, _)| *r == range && !c.is_empty())
    {
        let color = cfg.color(color);
        let tag = wrap_csd_color(color, &format!("[{}]", label(badge)));
        if let Some(rest) = desc.strip_prefix(&tag).and_then(|s| s.strip_prefix(' ')) {
            if let Some(body) = unwrap_whole(rest, color) {
                return Some(body);
            }
            if let Some(body) = numeric_body(rest, color, &NUMBER) {
                return Some(body);
            }
        }
        if let Some(body) = unwrap_whole(desc, color) {
            return Some(body);
        }
        if old_numeric_section {
            if let Some(body) = numeric_body(desc, color, &NUMBER) {
                return Some(body);
            }
        }
    }
    // Migrate previous v3.2.x whole-line ordinary/family tints back to unwrapped
    // text when upgrading to Fractured-safe numeric coloring.
    if let Some(body) = desc
        .strip_prefix("<rgb(")
        .and_then(|rest| rest.split_once(")>{{"))
        .and_then(|(rgb, tail)| {
            let body = tail.strip_suffix("}}")?;
            (!body.contains(['<', '>']) && body.contains('{')).then(|| (format!("rgb({rgb})"), body))
        })
    {
        let (col, inner) = body;
        let expected = if pair {
            match id {
                "local_minimum_added_physical_damage" => "rgb(255,208,100)",
                "local_minimum_added_fire_damage" => "rgb(255,138,98)",
                "local_minimum_added_cold_damage" => "rgb(117,223,255)",
                "local_minimum_added_lightning_damage" => "rgb(255,237,114)",
                "local_minimum_added_chaos_damage" => "rgb(206,157,255)",
                _ => gear_catalog::matching_family(inner).map(family_color).unwrap_or(""),
            }
        } else {
            ordinary_color(id, inner)
        };
        if col == expected {
            return Some(inner.to_owned());
        }
    }
    None
}

fn numeric_body(text: &str, color: &str, re: &Regex) -> Option<String> {
    if !text.contains(color) {
        return None;
    }
    let body = re.replace_all(text, "$1");
    if body == text || body.contains(['<', '>']) || colorize_placeholder_only(&body, color) != text
    {
        return None;
    }
    Some(body.into_owned())
}

#[cfg(test)]
mod tests {
    use super::super::{patch_csd_content, CustomAffixCsdRule};
    use super::*;

    fn compile(text: &str, cfg: &CsdPatchConfig) -> String {
        let (out, _) = patch_csd_content("stat_descriptions.csd", text.as_bytes(), cfg);
        let (again, n) = patch_csd_content("stat_descriptions.csd", &out, cfg);
        assert_eq!(n, 0, "reapplying the same scheme must be a no-op");
        assert_eq!(out, again);
        String::from_utf8(out).unwrap()
    }

    #[test]
    fn negative_display_sign_is_not_a_danger_classifier() {
        let source = concat!(
            "description\n 1 local_attribute_requirements_+%\n 2\n",
            " 1|# \"[Attributes|属性]需求提高 {0}%\"\n",
            " #|-1 \"[Attributes|属性]需求降低 {0}%\" negate 1\n",
            "description\n 1 curse_effect_on_self_+%\n 1\n",
            " #|-1 \"你受到的诅咒效果降低 {0}%\" negate 1 canonical_line\n",
            "description\n 1 unknown_stat\n 1\n #|-1 \"其他 {0}%\" negate 1\n",
            "description\n 1 map_additional_player_maximum_resistances_%\n 1\n",
            " #|-1 \"最大抗性 {0}%\" negate 1\n"
        );
        let mut cfg = CsdPatchConfig::default();
        let text = compile(source, &cfg);
        assert_eq!(text.matches('☠').count(), 1);
        assert!(text.contains("☠减最大抗·"));
        assert!(text.contains("#|-1 \"[Attributes|属性]需求降低 {0}%\" negate 1"));
        cfg.enable_gear_t1_t3 = true;
        let text = compile(source, &cfg);
        assert_eq!(text.matches(REDUCED_BURDEN).count(), 2);
        assert!(text.contains("1|# \"[Attributes|属性]需求提高 {0}%\""));
        assert!(text.contains("#|-1 \"其他 {0}%\" negate 1"));
        cfg.custom_affix_rules.push(CustomAffixCsdRule {
            stat_id: String::new(),
            keyword: "属性需求降低".into(),
            color_hex: "#123456".into(),
            min_val: Some(15.0),
            badge: "★".into(),
        });
        let text = compile(source, &cfg);
        assert!(
            text.contains("#|-15 \"<rgb(18,52,86)>{{★}}[Attributes|属性]需求降低 <rgb(18,52,86)>{{{0}}}%\" negate 1")
        );
        assert!(text
            .contains("-14|-1 \"[Attributes|属性]需求降低 <rgb(168,238,102)>{{{0}}}%\" negate 1"));
    }

    #[test]
    fn catalog_fallback_requires_an_item_context_and_an_exact_template() {
        let source = concat!(
            "description\n 1 item_roll\n 1\n # \"{0:+d} [Dexterity|敏捷]\"\n",
            "description\n 1 map_monster_roll\n 1\n # \"{0:+d} [Dexterity|敏捷]\"\n",
            "description\n 1 unrelated\n 1\n # \"怪物的物理伤害提高 {0}%\"\n",
            "description\n 2 item_roll unrelated\n 1\n # # \"{0:+d} [Dexterity|敏捷]\"\n",
            "description\n 1 local_accuracy_rating\n 1\n 1|346 \"<rare>{{{0:+d}}} 命中值\"\n"
        );
        let mut cfg = CsdPatchConfig {
            enable_gear_t1_t3: true,
            ..Default::default()
        };
        let text = compile(source, &cfg);
        assert_eq!(text.matches("<rgb(").count(), 1);
        assert!(text.contains("1|# \"<rgb(90,238,168)>{{{0:+d}}} [Dexterity|敏捷]\""));
        assert!(text.contains("#|0 \"{0:+d} [Dexterity|敏捷]\""));
        assert!(text.contains("<rare>{{{0:+d}}} 命中值"));
        cfg.enable_gear_t1_t3 = false;
        assert_eq!(compile(source, &cfg), source);
    }

    #[test]
    fn old_low_rolls_and_the_false_skull_upgrade_without_changing_foreign_styles() {
        let source = concat!(
            "description\n 1 local_accuracy_rating\n 2\n",
            " 1|346 \"<rgb(193,201,218)>{{{0:+d}}} [Accuracy|命中]值\"\n",
            " 347|450 \"<rare>{{{0:+d}}} 已有标记\"\n",
            "description\n 1 local_attribute_requirements_+%\n 1\n",
            " #|-1 \"<brequelwarning>{{☠[Attributes|属性]需求降低 {0}%}}\" negate 1\n"
        );
        let mut cfg = CsdPatchConfig {
            enable_gear_t1_t3: true,
            ..Default::default()
        };
        for mode in [
            CsdColorMode::LineOnly,
            CsdColorMode::ColorAndTag,
            CsdColorMode::ValueOnly,
        ] {
            cfg.mode = mode;
            let text = compile(source, &cfg);
            assert!(!text.contains('☠') && !text.contains(CLR_ROLL_NEUTRAL));
            assert!(text.contains("<rare>{{{0:+d}}} 已有标记"));
            if mode == CsdColorMode::LineOnly {
                assert!(text.contains("<rgb(105,194,255)>{{{0:+d} [Accuracy|命中]值}}"));
                assert!(text.contains("<rgb(168,238,102)>{{[Attributes|属性]需求降低 {0}%}}"));
            } else {
                // ValueOnly and ColorAndTag leave description text unwrapped so PoE2 native
                // Fractured (破溃) gold color shows through automatically!
                assert!(text.contains("<rgb(105,194,255)>{{{0:+d}}} [Accuracy|命中]值"));
                assert!(text.contains("[Attributes|属性]需求降低 <rgb(168,238,102)>{{{0}}}%"));
            }
        }
    }

    #[test]
    fn fractured_preservation_unwraps_prior_whole_line_gear_styles_on_reapply() {
        let prior_whole_line = concat!(
            "description\n 1 base_maximum_life\n 2\n",
            " 200|# \"<nemesismod>{{[顶生命]}} <nemesismod>{{{0:+d} 生命上限}}\"\n",
            " 1|99 \"<rgb(255,143,155)>{{{0:+d} 生命上限}}\"\n"
        );
        let cfg = CsdPatchConfig {
            enable_gear_t1_t3: true,
            mode: CsdColorMode::ColorAndTag,
            ..Default::default()
        };
        let text = compile(prior_whole_line, &cfg);
        assert!(text.contains("200|# \"<nemesismod>{{[顶生命]}} <nemesismod>{{{0:+d}}} 生命上限\""));
        assert!(text.contains("1|99 \"<rgb(255,143,155)>{{{0:+d}}} 生命上限\""));
        // Verify description text itself is NOT wrapped inside <...>{{...}}
        assert!(!text.contains("生命上限}}"));
    }

    #[test]
    fn old_zero_rename_numbers_require_a_matching_legacy_section() {
        let high = " 30|# \"<nemesismod>{{{0:+d}}} [Dexterity|敏捷]\"\n";
        let source = format!(
            "description\n 1 additional_dexterity\n 2\n{high} 1|23 \"<rgb(193,201,218)>{{{{{{0:+d}}}}}} [Dexterity|敏捷]\"\n"
        );
        let cfg = CsdPatchConfig {
            enable_gear_t1_t3: true,
            mode: CsdColorMode::LineOnly,
            ..Default::default()
        };
        let text = compile(&source, &cfg);
        assert!(text.contains("<nemesismod>{{{0:+d} [Dexterity|敏捷]}}"));
        assert!(!text.contains("高敏捷"));
        let other = format!("description\n 1 additional_dexterity\n 1\n{high}");
        assert_eq!(compile(&other, &cfg), other);
    }
}
