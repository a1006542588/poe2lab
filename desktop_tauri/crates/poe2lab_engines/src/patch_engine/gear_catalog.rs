//! Match *whole* item modifier clauses, not isolated words such as "攻击".
//! A description is shared by many bases and tiers. Only its colour family
//! can be inferred here; the caller checks the CSD stat and its context.
use regex::Regex;
use serde::Deserialize;
use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

#[derive(Deserialize)]
struct Catalog {
    mods: Vec<Modifier>,
}

#[derive(Deserialize)]
struct Modifier {
    cn: String,
}

static FAMILIES: LazyLock<HashMap<String, &'static str>> = LazyLock::new(|| {
    let Ok(catalog) = serde_json::from_slice::<Catalog>(include_bytes!(
        "../../../../src-tauri/resources/poe2_affix_catalog.json"
    )) else {
        // Preserve native descriptions if a replacement catalog has an
        // incompatible schema. The coverage test catches this at build time.
        return HashMap::new();
    };
    let mut seen = HashSet::new();
    let mut families = HashMap::new();
    for modifier in &catalog.mods {
        // Hybrid mods have multiple independent CSD descriptions.
        for clause in modifier.cn.split(" / ") {
            if !seen.insert(clause) {
                continue;
            }
            if let Some(key) = template(clause) {
                let family = classify(&key);
                families.entry(key).or_insert(family);
            }
        }
    }
    families
});

static LINK: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\[(?:[^\[\]|]+\|)?([^\[\]|]+)\]").unwrap());
static VALUE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"\{[0-9]*(?::[+-]?[d%]?)?\}|\([+-]?[0-9.]+[—–~][+-]?[0-9.]+\)|[0-9]+(?:\.[0-9]+)?")
        .unwrap()
});
static T2S: LazyLock<HashMap<char, char>> =
    LazyLock::new(crate::font_vfx_engine::builtin_poe2_t2s_char_map);

fn template(desc: &str) -> Option<String> {
    if desc.contains(['<', '>', '#']) || !desc.contains(|ch| matches!(ch, '\u{4e00}'..='\u{9fff}'))
    {
        return None;
    }
    // Keep placeholder positions, count, units, separators and direction:
    // 附加 (2—4) - (6—10) 物理伤害 and 附加 {0} - {1} [Physical|物理]伤害
    // both become 附加#-#物理伤害, never 附加#物理伤害.
    let visible = LINK.replace_all(desc, "$1");
    let values = VALUE.replace_all(&visible, "#");
    let key: String = values
        .chars()
        .filter(|ch| !ch.is_whitespace() && *ch != '+')
        .map(|ch| T2S.get(&ch).copied().unwrap_or(ch))
        .collect();
    if key.contains(['{', '}', '[', ']']) || (!key.contains('#') && key.chars().count() < 4) {
        return None;
    }
    Some(key)
}

/// Only classify known catalog clauses; never run this on arbitrary client text.
fn classify(key: &str) -> &'static str {
    const GROUPS: &[(&str, &[&str])] = &[
        ("skill", &["技能等级", "技能宝石等级"]),
        (
            "minion",
            &["召唤生物", "在场的友军", "在场范围内的友军", "伙伴", "幽影"],
        ),
        ("projectile", &["投射物", "弩箭", "箭矢"]),
        ("critical", &["暴击"]),
        ("speed", &["速度"]),
        ("resistance", &["抗性"]),
        ("attribute", &["敏捷", "智慧", "力量", "全属性"]),
        (
            "defence",
            &[
                "能量护盾",
                "格挡",
                "护甲",
                "闪避",
                "偏转",
                "符文结界",
                "减免",
                "晕眩阈值",
            ],
        ),
        ("life", &["生命"]),
        ("mana", &["魔力"]),
        ("spell", &["法术", "施法"]),
        ("physical", &["物理"]),
        ("elemental", &["火焰", "闪电", "冰霜", "元素", "混沌"]),
        ("attack", &["攻击", "命中", "近战", "弓类"]),
    ];
    for &(family, words) in GROUPS {
        if words.iter().any(|word| key.contains(*word)) {
            return family;
        }
    }
    "utility"
}

pub(super) fn matching_family(desc: &str) -> Option<&'static str> {
    let key = template(desc)?;
    FAMILIES.get(&key).copied()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bow_includes_mixed_rolls_low_values_and_reduced_requirements() {
        for (desc, family) in [
            ("[Physical|物理]伤害提高 {0}%", "physical"),
            ("附加 {0} - {1} [Physical|物理]伤害", "physical"),
            ("{0:+d} [Accuracy|命中]值", "attack"),
            ("[Attributes|属性]需求降低 {0}%", "utility"),
            ("所有[Projectile|投射物]技能等级 {0:+d}", "skill"),
            ("{0:+d} [Dexterity|敏捷]", "attribute"),
            ("弓类[Attack|攻击]有 {0:+d}% 的[Surpassing|溢出]几率发射一个额外[Projectile|投射物]", "projectile"),
        ] {
            assert_eq!(matching_family(desc), Some(family), "{desc}");
        }
    }

    #[test]
    fn catalog_is_present_and_matches_multiple_equipment_families() {
        assert!(FAMILIES.len() > 800, "check embedded catalog schema");
        for (desc, family) in [
            ("物理傷害提高 61%", "physical"),
            ("附加 9 - 15 [火焰]伤害", "elemental"),
            ("[火焰]抗性 {0:+d}%", "resistance"),
            ("{0:+d} [能量护盾]上限", "defence"),
            ("{0:+d} 生命上限", "life"),
            ("{0:+d} 魔力上限", "mana"),
            ("[攻击]速度提高 {}%", "speed"),
            ("[暴击]率提高 {:d}%", "critical"),
            ("在场的友军的攻击速度提高 {0}%", "minion"),
            ("[法术]伤害提高 {0}%", "spell"),
        ] {
            assert_eq!(matching_family(desc), Some(family), "{desc}");
        }
    }

    #[test]
    fn reject_partial_malformed_and_ambiguous_text() {
        for desc in [
            "怪物的物理伤害提高 {0}%",
            "附加 {0} 物理伤害",
            "附加 {0} - {1} 物理伤害提高",
            "[物理]伤害提高 {0}",
            "[属性]需求提高 {0}%",
            "{bad} 敏捷",
            "{0} [Dexterity|敏捷",
            "<rgb(255,0,0)>{0} 敏捷",
            "霸体",
            "终结",
            "{0:+d} to Dexterity",
        ] {
            assert_eq!(matching_family(desc), None, "{desc}");
        }
    }
}
