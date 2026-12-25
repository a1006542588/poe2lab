//! The compact catalog has roll ranges and native modifier families, not
//! Trade2 IDs. Use it only after the item's slot and source have been checked.
use super::{find_resource_file, HashMap, Lazy, MarketDictStat, ParsedModLine, Regex};
use serde::Deserialize;

#[derive(Deserialize)]
struct Catalog {
    categories: Vec<Category>,
    affix_types: Vec<String>,
    sources: Vec<String>,
    mods: Vec<Modifier>,
}
#[derive(Deserialize)]
struct Category {
    slug: String,
}
#[derive(Deserialize, Default)]
#[serde(default)]
struct Modifier {
    c: usize,
    a: usize,
    s: usize,
    en: String,
    f: Vec<String>,
    n: String,
    t: u32,
    tt: u32,
    r: Vec<[f64; 2]>,
}

fn slot(slug: &str) -> Option<&'static str> {
    Some(
        match slug
            .trim_end_matches("_int")
            .trim_end_matches("_dex")
            .trim_end_matches("_str")
        {
            "Foci" => "armour.focus",
            "Shields" => "armour.shield",
            "Bucklers" => "armour.buckler",
            "Quivers" => "armour.quiver",
            "Helmets" => "armour.helmet",
            "Gloves" => "armour.gloves",
            "Body_Armours" => "armour.chest",
            "Boots" => "armour.boots",
            "Rings" => "accessory.ring",
            "Belts" => "accessory.belt",
            "Amulets" => "accessory.amulet",
            "One_Hand_Maces" => "weapon.onemace",
            "Two_Hand_Maces" => "weapon.twomace",
            "One_Hand_Swords" => "weapon.onesword",
            "Two_Hand_Swords" => "weapon.twosword",
            "Wands" => "weapon.wand",
            "Staves" => "weapon.staff",
            "Sceptres" => "weapon.sceptre",
            "Bows" => "weapon.bow",
            "Crossbows" => "weapon.crossbow",
            "Talismans" => "weapon.talisman",
            "Daggers" => "weapon.dagger",
            "Spears" => "weapon.spear",
            "Quarterstaves" => "weapon.warstaff",
            _ => return None,
        },
    )
}

#[derive(PartialEq)]
struct Tier {
    side: String,
    source: String,
    name: String,
    tier: u32,
    total: u32,
    bounds: [f64; 2],
}
type Index = HashMap<&'static str, HashMap<String, Vec<Tier>>>;
const REDUCED_REQUIREMENTS: &str = "#% reduced Attribute Requirements";

fn template(s: &str) -> &str {
    s.trim_end_matches(" (Local)").trim_start_matches('+')
}

static INDEX: Lazy<Index> = Lazy::new(|| {
    let mut index = Index::new();
    let Some(catalog) = find_resource_file("poe2_affix_catalog.json")
        .and_then(|p| std::fs::read(p).ok())
        .and_then(|bytes| serde_json::from_slice::<Catalog>(&bytes).ok())
    else {
        return index;
    };
    for m in catalog.mods {
        let Some(slot) = catalog.categories.get(m.c).and_then(|c| slot(&c.slug)) else {
            continue;
        };
        let Some(side) = catalog
            .affix_types
            .get(m.a)
            .filter(|s| matches!(s.as_str(), "prefix" | "suffix"))
        else {
            continue;
        };
        let Some(source) = catalog.sources.get(m.s) else {
            continue;
        };
        let &[bounds] = m.r.as_slice() else { continue };
        // This family has only Chinese descriptions in the offline catalogue.
        let en = if m.en.is_empty() && m.f.iter().any(|f| f == "LocalAttributeRequirements") {
            REDUCED_REQUIREMENTS
        } else {
            template(&m.en)
        };
        if m.t == 0 || m.t > m.tt || en.matches('#').count() != 1 || en.contains(['\n', '/']) {
            continue;
        }
        let entry = Tier {
            side: side.clone(),
            source: source.clone(),
            name: m.n,
            tier: m.t,
            total: m.tt,
            bounds,
        };
        let list = index
            .entry(slot)
            .or_default()
            .entry(en.to_owned())
            .or_default();
        if !list.contains(&entry) {
            list.push(entry);
        }
    }
    index
});

static ROLL_BOUNDS: Lazy<Regex> = Lazy::new(|| {
    Regex::new(
        r"(?i)[(（]\s*([+-]?\d+(?:\.\d+)?)%?\s*(?:[-–—~至到]|to)\s*([+-]?\d+(?:\.\d+)?)%?\s*[)）]",
    )
    .unwrap()
});

/// No numeric value or patch-provided [T1…] tag is evidence of crafting.
/// Keep ambiguous originals visible and exclude them from automatic filters.
pub(super) fn enrich(
    line: &mut ParsedModLine,
    stat: &MarketDictStat,
    category: &str,
    header: Option<&str>,
    tagged: bool,
) {
    if !matches!(line.kind.as_str(), "explicit" | "fractured") {
        return;
    }
    // The catalogue bounds are positive magnitudes; keep the negative
    // Trade2 roll intact on the line that will be sent to the market.
    let Some(mut value) = line.roll_val else { return };
    let en = if line.stat_inverted && stat.en == "#% increased Attribute Requirements" {
        value = -value;
        REDUCED_REQUIREMENTS
    } else {
        template(&stat.en)
    };
    let Some(rows) = INDEX.get(category).and_then(|slot| slot.get(en)) else {
        return;
    };
    let both_sides =
        rows.iter().any(|r| r.side == "prefix") && rows.iter().any(|r| r.side == "suffix");
    let bounds = ROLL_BOUNDS
        .captures(&line.raw)
        .and_then(|c| Some([c[1].parse::<f64>().ok()?, c[2].parse().ok()?]));
    if header.is_none() && !tagged {
        if both_sides {
            line.affix = None;
            line.kind = "unknown".to_string();
            line.stat_id = None;
            line.source_hint =
                Some("同名词缀可能来自前缀、后缀或工艺；请用高级复制提供来源。".into());
        }
        return;
    }
    let header = header.unwrap_or_default();
    let named = |r: &Tier| !r.name.is_empty() && header.contains(&r.name);
    let by_name = rows.iter().any(named);
    let mut hits = rows.iter().filter(|r| {
        (!by_name || named(r))
            && line.affix.as_deref().is_none_or(|s| s == r.side)
            && line.tier.is_none_or(|n| n == r.tier)
            && bounds.is_none_or(|b| b == r.bounds)
            && (r.bounds[0]..=r.bounds[1]).contains(&value)
    });
    let Some(row) = hits.next() else { return };
    // Even an exact numeric fit does not tell a normal and an essence affix apart.
    if hits.next().is_some() || (!by_name && bounds.is_none()) {
        return;
    }
    line.affix = Some(row.side.clone());
    line.tier = Some(row.tier);
    let source = if by_name {
        format!("{} · {} · ", row.source, row.name)
    } else {
        String::new()
    };
    line.source_hint = Some(format!(
        "{source}T{}/{} · 范围 {}–{}",
        row.tier, row.total, row.bounds[0], row.bounds[1]
    ));
}

#[cfg(test)]
mod tests {
    use super::super::parse_item_clipboard;

    #[test]
    fn identical_rarity_rolls_need_source_not_price_patch_tags() {
        let parse = |s: &str| {
            parse_item_clipboard(&format!(
                "物品类别：戒指\n稀有度：稀有\n魔暴 圆环\n三相戒指\n--------\n{s}"
            ))
        };
        let plain = parse("[T1稀有] 物品稀有度提高 16%\n[T1稀有] 物品稀有度提高 15%");
        assert_eq!(plain.explicits.len(), 2);
        assert!(plain
            .explicits
            .iter()
            .all(|m| m.stat_id.is_none() && m.tier.is_none() && m.kind == "unknown"));
        let marked = parse(concat!(
            "{ 后缀词缀 “考古之” }\n物品稀有度提高 16(15—18)%\n",
            "{ 工艺的 后缀词缀 }\n物品稀有度提高 15(15—18)%\n",
            "{ 前缀词缀 “囤宝者的” }\n物品稀有度提高 16(16—19)%"
        ));
        let crafted = marked
            .explicits
            .iter()
            .find(|m| m.kind == "crafted")
            .unwrap();
        assert_eq!(crafted.stat_id.as_deref(), Some("crafted.stat_3917489142"));
        assert_eq!(
            (crafted.tier, crafted.affix.as_deref()),
            (None, Some("suffix"))
        );
        for (side, name) in [("prefix", "囤宝者的"), ("suffix", "考古之")] {
            let line = marked
                .explicits
                .iter()
                .find(|m| m.kind == "explicit" && m.affix.as_deref() == Some(side))
                .unwrap();
            assert_eq!(line.tier, Some(1));
            assert!(line
                .source_hint
                .as_ref()
                .is_some_and(|s| s.contains(name) && s.contains("T1/3")));
        }
        let inline = parse("[工艺] 物品稀有度提高 17%\n物品稀有度提高 16% （工藝的）");
        assert_eq!(inline.explicits.len(), 2);
        assert!(inline
            .explicits
            .iter()
            .all(|m| m.stat_id.as_deref() == Some("crafted.stat_3917489142")));
    }
}
