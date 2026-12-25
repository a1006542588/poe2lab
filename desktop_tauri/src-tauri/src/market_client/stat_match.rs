//! A translation is a search key, not a unique stat identifier. Resolve a
//! bucket only after checking the source, the item's slot and the original
//! Trade2 scope. No load-order tie breaker and no fallback to a pseudo stat.
use super::{
    categories::Profile, clipboard_roll, extract_scope_and_clean, loose_stat_skeleton,
    norm_stat_skeleton, HashMap, HashSet, Lazy, MarketDictStat, OfflineMarketIndex, Regex,
};

static TOKEN: Lazy<Regex> = Lazy::new(|| Regex::new(r"#|\d+(?:\.\d+)?").unwrap());

#[derive(Default)]
pub(super) struct StatIndex {
    exact: HashMap<String, Vec<Candidate>>,
    area: HashMap<String, Vec<Candidate>>,
    multiline: HashSet<String>,
    local_for: HashMap<String, String>,
}

#[derive(Clone, PartialEq)]
struct Candidate {
    id: String,
    // E.g. "#% increased Attack Speed per 10 Dexterity": 10 is not a roll.
    constants: Vec<(usize, String)>,
}

impl Candidate {
    fn fits(&self, text: &str) -> bool {
        self.constants.iter().all(|(i, literal)| {
            TOKEN
                .find_iter(text)
                .nth(*i)
                .is_some_and(|m| m.as_str() == literal)
        })
    }
}

impl StatIndex {
    pub(super) fn insert(&mut self, id: &str, text: &str, t2s: &HashMap<char, char>) {
        if text.is_empty() || id.starts_with("pseudo.") {
            return;
        }
        let key = norm_stat_skeleton(text, t2s);
        if key.is_empty() {
            return;
        }
        if let Some((first, _)) = text.split_once('\n') {
            self.multiline.insert(norm_stat_skeleton(first, t2s));
        }
        let entry = Candidate {
            id: id.to_owned(),
            constants: TOKEN
                .find_iter(text)
                .enumerate()
                .filter(|(_, m)| m.as_str() != "#")
                .map(|(i, m)| (i, m.as_str().to_owned()))
                .collect(),
        };
        let bucket = self.exact.entry(key.clone()).or_default();
        if !bucket.contains(&entry) {
            bucket.push(entry.clone());
            if let Some(loose) = loose_stat_skeleton(&key) {
                self.area.entry(loose).or_default().push(entry);
            }
        }
    }

    // Use the English Trade2 record, even when CN/TW omits "(Local)".
    // Only suppress the global sibling if a matching local source exists.
    pub(super) fn bind_scopes(&mut self, stats: &HashMap<String, MarketDictStat>) {
        let mut local = HashMap::new();
        for stat in stats.values().filter(|s| s.en.contains("(Local)")) {
            let (text, _) = extract_scope_and_clean(&stat.en);
            local.insert((&stat.t, text.trim().to_owned()), &stat.id);
        }
        for stat in stats.values() {
            if let Some(id) = local.get(&(&stat.t, stat.en.clone())) {
                self.local_for.insert(stat.id.clone(), (*id).clone());
            }
        }
    }
}

fn source(kind: &str) -> &str {
    if kind == "rune" {
        "augment"
    } else {
        kind
    }
}

impl OfflineMarketIndex {
    /// Only a complete, known multi-line Trade2 record can consume a following
    /// line. Never cross a modifier header or the clipboard's section divider.
    pub(super) fn join_stat_lines(
        &self,
        text: &mut String,
        remaining: &[String],
        kind: &str,
        category: &str,
        unique: bool,
    ) -> usize {
        if remaining.is_empty()
            || !self
                .stat_index
                .multiline
                .contains(&norm_stat_skeleton(text, &self.t2s_map))
        {
            return 0;
        }
        let mut combined = text.clone();
        for (i, next) in remaining.iter().take(3).enumerate() {
            if next.starts_with(['{', '｛']) || (category == "map.tablet" && kind == "implicit") {
                break;
            }
            combined.push('\n');
            combined.push_str(next);
            if self
                .candidates(&combined, kind, category, unique, false)
                .len()
                == 1
            {
                *text = combined;
                return i + 1;
            }
        }
        0
    }

    pub(super) fn compatible_stat(
        &self,
        stat: &MarketDictStat,
        profile: &Profile<'_>,
        unique: Option<bool>,
    ) -> bool {
        if !profile.allows_item_stat(stat, unique) {
            return false;
        }
        if !profile.specific_slot() {
            return true;
        }
        !self
            .stat_index
            .local_for
            .get(&stat.id)
            .and_then(|id| self.stats_by_id.get(id))
            .is_some_and(|local| profile.allows_item_stat(local, unique))
    }

    fn candidates<'a>(
        &'a self,
        text: &str,
        kind: &str,
        category: &str,
        unique: bool,
        loose: bool,
    ) -> Vec<&'a MarketDictStat> {
        let sk = norm_stat_skeleton(text, &self.t2s_map);
        let mut keys = vec![sk.clone()];
        // English and Chinese often place the one variable at opposite ends.
        if sk.matches('#').count() == 1 {
            if let Some(s) = sk.strip_prefix('#') {
                keys.push(format!("{s}#"));
            } else if let Some(s) = sk.strip_suffix('#') {
                keys.push(format!("#{s}"));
            }
        }
        let index = if loose {
            keys.extend(loose_stat_skeleton(&sk));
            &self.stat_index.area
        } else {
            &self.stat_index.exact
        };
        let profile = Profile::new(category);
        let (_, scope) = extract_scope_and_clean(text);
        for key in keys {
            let mut matches = Vec::new();
            for entry in index.get(&key).into_iter().flatten() {
                let Some(stat) = self.stats_by_id.get(&entry.id) else {
                    continue;
                };
                if source(&stat.t) != source(kind)
                    || !entry.fits(text)
                    || !self.compatible_stat(stat, &profile, Some(unique))
                {
                    continue;
                }
                let (_, expected) = extract_scope_and_clean(&stat.en);
                if scope == "global" && expected.starts_with("local")
                    || scope.starts_with("local") && scope != expected
                {
                    continue;
                }
                if !matches.iter().any(|s: &&MarketDictStat| s.id == stat.id) {
                    matches.push(stat);
                }
            }
            if !matches.is_empty() {
                return matches;
            }
        }
        Vec::new()
    }

    pub fn match_mod_to_stat(
        &self,
        text: &str,
        kind: &str,
        category: &str,
    ) -> Option<(String, Option<String>, bool)> {
        self.match_item_stat(text, kind, category, false)
    }

    pub fn match_item_stat(
        &self,
        text: &str,
        kind: &str,
        category: &str,
        unique: bool,
    ) -> Option<(String, Option<String>, bool)> {
        if category.is_empty() || !Profile::new(category).allows("mods") {
            return None;
        }
        let mut found = self.candidates(text, kind, category, unique, false);
        if found.is_empty() && matches!(category, "map" | "map.tablet" | "map.waystone") {
            found = self.candidates(text, kind, category, unique, true);
        }
        let mut inverted = false;
        if found.is_empty() {
            let lower = text.to_ascii_lowercase();
            for (from, to) in [
                ("reduced", "increased"),
                ("less", "more"),
                ("slower", "faster"),
                ("降低", "提高"),
                ("减少", "提高"),
                ("降低", "增加"),
                ("减少", "增加"),
                ("减慢", "加快"),
                ("更少", "更多"),
            ] {
                if lower.contains(from) {
                    found.extend(self.candidates(
                        &lower.replace(from, to),
                        kind,
                        category,
                        unique,
                        false,
                    ));
                }
            }
            inverted = true;
        }
        let first = found.first()?;
        if found.iter().any(|s| s.id != first.id) {
            return None;
        }
        Some((
            first.id.clone(),
            (!first.cn.is_empty()).then(|| first.cn.clone()),
            inverted,
        ))
    }

    /// Unknown text remains visible. Only hide lines positively associated
    /// with an incompatible category, never ambiguities within this category.
    pub fn incompatible_mod(&self, text: &str, kind: &str, cat: &str, unique: bool) -> bool {
        let profile = Profile::new(cat);
        let key = norm_stat_skeleton(text, &self.t2s_map);
        let mut known = false;
        for entry in self.stat_index.exact.get(&key).into_iter().flatten() {
            let Some(stat) = self.stats_by_id.get(&entry.id) else {
                continue;
            };
            if source(&stat.t) != source(kind) || !entry.fits(text) {
                continue;
            }
            if self.compatible_stat(stat, &profile, Some(unique)) {
                return false;
            }
            known |= profile.known_elsewhere(stat);
        }
        known
    }

    pub(super) fn variable_text(&self, text: &str, sid: &str) -> Option<String> {
        let stat = self.stats_by_id.get(sid)?;
        if !stat.en.contains('#') {
            return Some(String::new());
        }
        if !stat.en.contains(|c: char| c.is_ascii_digit())
            && !stat.cn.contains(|c: char| c.is_ascii_digit())
        {
            return None;
        }
        let key = norm_stat_skeleton(text, &self.t2s_map);
        let entry = self
            .stat_index
            .exact
            .get(&key)?
            .iter()
            .find(|c| c.id == sid && c.fits(text))?;
        let mut out = text.to_owned();
        let tokens: Vec<_> = TOKEN.find_iter(text).collect();
        for (i, _) in entry.constants.iter().rev() {
            out.replace_range(tokens.get(*i)?.range(), "");
        }
        Some(out)
    }

    pub(super) fn stat_roll(&self, text: &str, sid: &str) -> Option<f64> {
        clipboard_roll(self.variable_text(text, sid).as_deref().unwrap_or(text))
    }
}

#[cfg(test)]
mod tests {
    use super::super::{build_trade2_search_payload, parse_item_clipboard, shared_offline_index};
    use serde_json::json;

    fn matched(cat: &str, source: &str, text: &str) -> Option<String> {
        shared_offline_index()
            .match_mod_to_stat(text, source, cat)
            .map(|v| v.0)
    }

    #[test]
    fn one_description_resolves_by_slot_and_source_not_row_order() {
        for text in [
            "18% increased Attack Speed",
            "攻击速度提高 18%",
            "增加18%攻擊速度",
        ] {
            for (cat, id) in [
                ("weapon.bow", "210067635"),
                ("weapon.crossbow", "210067635"),
                ("armour.gloves", "681332047"),
                ("accessory.ring", "681332047"),
                ("jewel", "681332047"),
            ] {
                assert_eq!(
                    matched(cat, "explicit", text),
                    Some(format!("explicit.stat_{id}")),
                    "{text} {cat}"
                );
            }
        }
        for (cat, kind, text, expected) in [
            (
                "armour.gloves",
                "implicit",
                "+42 to maximum Life",
                "implicit.stat_3299347043",
            ),
            (
                "armour.gloves",
                "rune",
                "生命上限 +42",
                "rune.stat_3299347043",
            ),
            (
                "armour.gloves",
                "rune",
                "Bonded: +42 to maximum Life",
                "rune.stat_2280525771",
            ),
            (
                "armour.gloves",
                "crafted",
                "+42 to maximum Life",
                "crafted.stat_3299347043",
            ),
            (
                "armour.gloves",
                "desecrated",
                "+42 to maximum Life",
                "desecrated.stat_3299347043",
            ),
            (
                "weapon.bow",
                "fractured",
                "攻击速度提高 18%",
                "fractured.stat_210067635",
            ),
            (
                "weapon.bow",
                "explicit",
                "暴击率提高 28%",
                "explicit.stat_2375316951",
            ),
            (
                "armour.gloves",
                "explicit",
                "28% increased Critical Hit Chance",
                "explicit.stat_587431675",
            ),
            (
                "weapon.wand",
                "explicit",
                "28% more Spell Damage",
                "explicit.stat_586295982",
            ),
            (
                "weapon.staff",
                "explicit",
                "28% more Spell Damage",
                "explicit.stat_2886964002",
            ),
            (
                "armour.focus",
                "explicit",
                "法术伤害总增 28%",
                "explicit.stat_3217704906",
            ),
            (
                "armour.chest",
                "explicit",
                "+32 to Spirit",
                "explicit.stat_3981240776",
            ),
            (
                "armour.chest",
                "rune",
                "+32 to Spirit",
                "rune.stat_2704225257",
            ),
            (
                "accessory.belt",
                "explicit",
                "Has 2 Charm Slots",
                "explicit.stat_2582079000",
            ),
            (
                "jewel",
                "explicit",
                "24% increased Armour",
                "explicit.stat_2866361420",
            ),
            (
                "armour.chest",
                "explicit",
                "24% increased Armour",
                "explicit.stat_1062208444",
            ),
            (
                "flask.charm",
                "explicit",
                "20% increased Duration",
                "explicit.stat_2541588185",
            ),
            (
                "flask.life",
                "explicit",
                "20% increased Duration",
                "explicit.stat_1256719186",
            ),
            (
                "weapon.bow",
                "explicit",
                "附加 3 至 20 火焰伤害",
                "explicit.stat_709508406",
            ),
            (
                "armour.gloves",
                "explicit",
                "攻击附加 3 - 20 火焰伤害",
                "explicit.stat_1573130764",
            ),
            (
                "armour.gloves",
                "explicit",
                "所有近战技能的等级 +2",
                "explicit.stat_9187492",
            ),
            (
                "armour.gloves",
                "explicit",
                "所有投射物技能的等级 +2",
                "explicit.stat_1202301673",
            ),
        ] {
            assert_eq!(
                matched(cat, kind, text).as_deref(),
                Some(expected),
                "{cat} {kind} {text}"
            );
        }
    }

    #[test]
    fn no_wrong_source_or_out_of_slot_fallback() {
        for (cat, source, text) in [
            (
                "armour.gloves",
                "implicit",
                "+2 to Level of all Melee Skills",
            ),
            ("armour.gloves", "explicit", "35% increased Movement Speed"),
            (
                "armour.boots",
                "explicit",
                "+2 to Level of all Melee Skills",
            ),
            ("weapon.bow", "explicit", "+95 to maximum Life"),
            ("weapon.wand", "explicit", "18% increased Attack Speed"),
            ("accessory.ring", "rune", "15% increased Attack Speed"),
            ("flask.life", "explicit", "10% increased Armour"),
            ("map.tablet", "explicit", "Monsters are Armoured"),
            ("map.waystone", "explicit", "+95 to maximum Life"),
            (
                "gem.activegem",
                "explicit",
                "+3 to Level of all Spell Skills",
            ),
            (
                "jewel",
                "explicit",
                "5% increased Quantity of Items found in Map",
            ),
            ("currency", "explicit", "+95 to maximum Life"),
            ("weapon.bow", "explicit", "Grants Lesser Molten Affinity"),
            (
                "armour.gloves",
                "explicit",
                "10% total Elemental Resistance",
            ),
        ] {
            assert_eq!(matched(cat, source, text), None, "{cat} {text}");
        }
        let item = parse_item_clipboard(concat!(
            "Item Class: Gloves\nRarity: Rare\nTest\nLinen Wraps\n--------\n",
            "+84 to maximum Life\nMonsters are Armoured\n+3 to Level of all Spell Skills\n",
            "35% increased Movement Speed\n+43 unknown new stat",
        ));
        assert_eq!(item.explicits.len(), 2, "{:?}", item.explicits);
        assert_eq!(
            item.explicits[0].stat_id.as_deref(),
            Some("explicit.stat_3299347043")
        );
        assert_eq!(item.explicits[1].stat_id, None);
        assert!(item.explicits[1].clean.contains("unknown"));
    }

    #[test]
    fn fixed_numbers_are_not_rolls_and_multi_line_stats_do_not_consume_neighbors() {
        let idx = shared_offline_index();
        for (text, id) in [
            ("每 10 敏捷使攻击速度提高 2%", "explicit.stat_889691035"),
            ("每 20 敏捷使攻击速度提高 2%", "explicit.stat_720908147"),
        ] {
            let found = idx
                .match_item_stat(text, "explicit", "armour.gloves", true)
                .unwrap();
            assert_eq!(found.0, id);
            assert_eq!(idx.stat_roll(text, id), Some(2.0));
        }
        assert_eq!(
            idx.match_item_stat(
                "每 75 敏捷使攻击速度提高 2%",
                "explicit",
                "armour.gloves",
                true
            ),
            None
        );
        let jewel = parse_item_clipboard(concat!(
            "Item Class: Jewels\nRarity: Unique\nTest\nDiamond\n--------\n",
            "Remembrancing 1234 songworthy deeds by the line of Medved\n",
            "Passives in radius are Conquered by the Kalguur\nGrants Lesser Molten Affinity",
        ));
        assert_eq!(jewel.explicits.len(), 2);
        assert_eq!(
            jewel.explicits[0].stat_id.as_deref(),
            Some("explicit.stat_3418580811|22")
        );
        assert_eq!(jewel.explicits[0].roll_val, Some(1234.0));
        assert_eq!(
            jewel.explicits[1].stat_id.as_deref(),
            Some("explicit.stat_1867001943|1")
        );
    }

    #[test]
    fn map_loose_matches_are_scoped_and_tied_ids_unselected() {
        assert_eq!(
            matched("armour.gloves", "explicit", "物品稀有度提高 18%").as_deref(),
            Some("explicit.stat_3917489142")
        );
        assert_eq!(
            matched("map.tablet", "explicit", "物品稀有度提高 18%").as_deref(),
            Some("explicit.stat_2306002879")
        );
        assert_eq!(
            matched(
                "map.tablet",
                "explicit",
                "7% increased Quantity of Items found in your Maps"
            )
            .as_deref(),
            Some("explicit.stat_2390685262")
        );
        assert_eq!(
            matched("map.waystone", "explicit", "Monsters are Armoured").as_deref(),
            Some("explicit.stat_2539290279")
        );
        let tied = "Delirium Fog in Map lasts 6 additional seconds before dissipating";
        assert_eq!(matched("map.tablet", "explicit", tied), None);
        assert!(!shared_offline_index().incompatible_mod(tied, "explicit", "map.tablet", false));
    }

    #[test]
    fn suggestions_and_outgoing_search_use_the_same_slot_and_complete_option_id() {
        let idx = shared_offline_index();
        for (category, valid, wrong) in [
            (
                "armour.gloves",
                "explicit.stat_681332047",
                "explicit.stat_210067635",
            ),
            (
                "weapon.bow",
                "explicit.stat_210067635",
                "explicit.stat_681332047",
            ),
        ] {
            let rows = idx.suggest_stats("攻速", 40, &format!("category:{category}:rare"));
            assert!(rows.iter().any(|r| r["id"] == valid));
            assert!(!rows.iter().any(|r| r["id"] == wrong));
            for realm in ["cn", "global"] {
                let body = build_trade2_search_payload(
                    &json!({
                        "item_category":category, "rarity":"rare",
                        "stat_groups":[{"type":"and","filters":[{"id":wrong},{"id":valid,"min":12},
                            {"id":"pseudo.pseudo_number_of_uses_remaining"},{"id":"explicit.stat_1867001943|1"},
                            {"id":"explicit.stat_0000000"}]}]
                    }),
                    realm,
                    &idx,
                );
                assert_eq!(
                    body["query"]["stats"][0]["filters"],
                    json!([{"id":valid,"value":{"min":12.0}}])
                );
            }
        }
        let forgemark = build_trade2_search_payload(
            &json!({
                "category":"armour.gloves","stat_groups":[{"filters":[
                    {"id":"explicit.forgemarked|1"},{"id":"explicit.forgemarked|4","min":500},
                    {"id":"explicit.forgemarked|10"},{"id":"explicit.forgemarked|9999"}]}]
            }),
            "global",
            &idx,
        );
        assert_eq!(
            forgemark["query"]["stats"][0]["filters"],
            json!([{"id":"explicit.forgemarked","value":{"option":4}}])
        );
        assert!(idx
            .suggest_stats("Power Siphon", 20, "category:armour.gloves")
            .is_empty());
        assert!(idx
            .suggest_stats("Power Siphon", 20, "category:weapon.wand")
            .iter()
            .any(|r| r["id"] == "skill.power_siphon"));
    }
}
