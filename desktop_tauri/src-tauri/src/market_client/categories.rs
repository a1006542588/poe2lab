use super::{extract_scope_and_clean, is_tablet_stat_hint, MarketDictItem, MarketDictStat};
use once_cell::sync::Lazy;
use serde::Deserialize;
use std::collections::HashMap;

// The two overlays use the same file. Keep the last gate here for old saved searches.
#[derive(Deserialize)]
struct Catalog {
    categories: Vec<(String, String, String)>,
    profiles: HashMap<String, Vec<String>>,
}

static CATALOG: Lazy<Catalog> = Lazy::new(|| {
    serde_json::from_str(include_str!("categories.json")).expect("invalid trade category catalog")
});

pub(super) struct Profile<'a> {
    category: &'a str,
    fields: Option<&'static Vec<String>>,
}

impl<'a> Profile<'a> {
    pub(super) fn new(category: &'a str) -> Self {
        let fields = CATALOG
            .categories
            .iter()
            .find(|(name, _, _)| name == category)
            .and_then(|(_, _, profile)| CATALOG.profiles.get(profile));
        Self { category, fields }
    }

    pub(super) fn allows(&self, field: &str) -> bool {
        let key = match field {
            "pdps" | "edps" | "damage" | "aps" | "crit" => "dps",
            "reload_time" => {
                return self.fields.is_none()
                    || matches!(self.category, "weapon" | "weapon.crossbow")
            }
            "ar" | "ev" | "es" | "ward" => "defence",
            "total_augment_sockets" => "rune_sockets",
            "sanctum_gold" => return self.fields.is_none() || self.category == "map.barya",
            "ultimatum_hint" => return self.fields.is_none() || self.category == "map.ultimatum",
            f if f.starts_with("map_") => "waystone",
            "identified" | "unidentified_tier" => "rarity",
            "twice_corrupted" => "corrupted",
            "fractured_item" | "desecrated" | "sanctified" | "mutated" | "veiled" | "crafted"
            | "mirrored" | "foreseeing" => "craft",
            _ => field,
        };
        self.fields
            .is_none_or(|fields| fields.iter().any(|v| v == key))
    }

    pub(super) fn allows_stat(&self, stat: &MarketDictStat) -> bool {
        if self.fields.is_none() {
            return true;
        }
        if !self.allows("mods") {
            return false;
        }
        for (tag, group) in [
            ("(Weapons)", "weapon"),
            ("(Armour)", "armour"),
            ("(Jewel)", "jewel"),
            ("(Jewellery)", "accessory"),
        ] {
            if stat.en.contains(tag) {
                return self.category.starts_with(group);
            }
        }
        if stat.en.starts_with("Area contains ")
            || stat.en.contains(" in Map")
            || stat.en.contains(" in your Maps")
        {
            return self.category.starts_with("map");
        }
        let (_, scope) = extract_scope_and_clean(&stat.en);
        match scope {
            "local_weapon" => self.category.starts_with("weapon"),
            "local_shield" => self.allows("block"),
            "local_armour" => self.allows("defence"),
            "tablet" => self.allows("tablet") || self.category == "map",
            _ if self.allows("tablet") => {
                is_tablet_stat_hint(&stat.en) || is_tablet_stat_hint(&stat.cn)
            }
            _ => true,
        }
    }
}

/// Subtypes are absent from many dictionary records. Use the *base* suffix,
/// never the unique name or a substring such as `bow` inside `crossbow`.
pub(super) fn base_category(base: &str, group: &str) -> &'static str {
    let s = base.trim().to_lowercase();
    let suffix = s.split_whitespace().last().unwrap_or("");
    if group == "gem" || s.starts_with("uncut ") && s.contains("gem") {
        return "gem";
    }
    if group == "currency" {
        return if s.starts_with("omen of ") {
            "currency.omen"
        } else {
            "currency"
        };
    }
    if group == "map" && s.contains("waystone") {
        return "map.waystone";
    }
    match suffix {
        "bow" | "greatbow" | "warbow" | "shortbow" => "weapon.bow",
        "crossbow" | "cannon" => "weapon.crossbow",
        "wand" => "weapon.wand",
        "staff" => "weapon.staff",
        "quarterstaff" => "weapon.warstaff",
        "sceptre" => "weapon.sceptre",
        "spear" => "weapon.spear",
        "mace" | "hammer" | "club" | "warpick" | "pick" => "weapon.onemace",
        "greatmace" | "greathammer" | "greatclub" | "maul" | "sledge" => "weapon.twomace",
        "shortsword" | "sword" | "falchion" | "sabre" | "cutlass" => "weapon.onesword",
        "greatsword" | "longsword" | "claymore" => "weapon.twosword",
        "axe" | "hatchet" | "cleaver" => "weapon.oneaxe",
        "greataxe" | "halberd" | "glaive" => "weapon.twoaxe",
        "dagger" | "dirk" | "shank" | "kris" | "knife" => "weapon.dagger",
        "flail" => "weapon.flail",
        "talisman" => "weapon.talisman",
        "amulet" | "pendant" => "accessory.amulet",
        "ring" => "accessory.ring",
        "belt" => "accessory.belt",
        "quiver" => "armour.quiver",
        "shield" | "targe" | "defender" | "fortress" => "armour.shield",
        "buckler" => "armour.buckler",
        "focus" => "armour.focus",
        "boots" | "shoes" | "sandals" | "slippers" | "greaves" | "sabatons" | "cuisses"
        | "leggings" => "armour.boots",
        "gloves" | "bracers" | "wraps" | "mitts" | "gauntlets" | "manchettes" | "cuffs"
        | "bands" => "armour.gloves",
        "helmet" | "helm" | "visage" | "hood" | "cap" | "mask" | "circlet" | "tiara"
        | "greathelm" | "visor" | "crown" => "armour.helmet",
        "armour" | "mail" | "robe" | "vest" | "coat" | "plate" | "cuirass" => "armour.chest",
        "diamond" | "ruby" | "emerald" | "sapphire" | "jewel" => "jewel",
        "charm" => "flask.charm",
        "flask" if s.contains("life") => "flask.life",
        "flask" if s.contains("mana") => "flask.mana",
        "tablet" => "map.tablet",
        "logbook" => "map.logbook",
        "barya" => "map.barya",
        "ultimatum" => "map.ultimatum",
        _ => "",
    }
}

pub(super) fn dictionary_category(item: &MarketDictItem) -> &str {
    let cat = base_category(&item.t, &item.g);
    if cat.is_empty() || !cat.starts_with(&item.g) {
        &item.g
    } else {
        cat
    }
}
