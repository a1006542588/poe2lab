//! Pure Rust PoE2 1.0 Offline Affix & Weight Encyclopedia (`Ctrl+K`).
//!
//! - Loads `poe2_affix_catalog.json` OR `poe2_mods.jsonl` with a rich built-in PoE2 1.0 core fallback catalog
//! - Sub-millisecond 5-axis filtering:
//!   1. Item Category (Bows, Wands, Body Armours, Boots, Rings, Amulets, etc.)
//!   2. Attribute Variant (`str`, `dex`, `int`, `str_dex`, `str_int`, `dex_int`)
//!   3. POE Elemental/Mechanic Tags with live dynamic facet counts
//!   4. Source (`base`, `essence`, `desecrated`, `rune`)
//!   5. Item Level Bracket (`1_45`, `46_65`, `66_75`, `76_81`, `82_plus` or custom `max_ilvl`)
//! - Sorting by Weight Share, iLvl, Tier Count, or Name
//! - Full Family Tier Ladder + One-Click Export Payloads to Market Search (`Alt+S`) and Custom Affix Coloring!

use regex::Regex;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::Path;

// =========================================================================
// Data Model
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AttributeVariant {
    All,
    Str,
    Dex,
    Int,
    StrDex,
    StrInt,
    DexInt,
}

impl Default for AttributeVariant {
    fn default() -> Self {
        Self::All
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AffixSource {
    All,
    Base,
    Essence,
    Desecrated,
    Rune,
}

impl Default for AffixSource {
    fn default() -> Self {
        Self::All
    }
}

impl AffixSource {
    pub fn from_raw(s: &str) -> Self {
        let low = s.trim().to_ascii_lowercase();
        if low.contains("essence") || low.contains("精髓") {
            Self::Essence
        } else if low.contains("desecrat") || low.contains("abyss") || low.contains("亵渎") || low.contains("深渊") {
            Self::Desecrated
        } else if low.contains("rune") || low.contains("soul") || low.contains("符文") || low.contains("灵核") {
            Self::Rune
        } else {
            Self::Base
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum IlvlBracket {
    All,
    Lv1To45,
    Lv46To65,
    Lv66To75,
    Lv76To81,
    Lv82Plus,
}

impl Default for IlvlBracket {
    fn default() -> Self {
        Self::All
    }
}

impl IlvlBracket {
    pub fn matches(self, ilvl: u16) -> bool {
        match self {
            Self::All => true,
            Self::Lv1To45 => ilvl <= 45,
            Self::Lv46To65 => (46..=65).contains(&ilvl),
            Self::Lv66To75 => (66..=75).contains(&ilvl),
            Self::Lv76To81 => (76..=81).contains(&ilvl),
            Self::Lv82Plus => ilvl >= 82,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AffixSortBy {
    WeightShareDesc,
    IlvlDesc,
    IlvlAsc,
    TierCountDesc,
    NameAsc,
}

impl Default for AffixSortBy {
    fn default() -> Self {
        Self::WeightShareDesc
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AffixRecord {
    pub category_group: String,
    pub category: String,
    pub category_slug: String,
    #[serde(default)]
    pub attribute_variant: AttributeVariant,
    pub source: AffixSource,
    /// `"prefix"` or `"suffix"` (or `"socketable"`).
    pub affix_type: String,
    pub name: String,
    pub level: u16,
    /// Original catalog rank, independent of item level and query filters. Zero = unknown.
    #[serde(default)]
    pub tier_rank: usize,
    pub text: String,
    pub mod_family: String,
    pub weight: u32,
    pub tags: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AffixQuery {
    #[serde(default)]
    pub category: Option<String>,
    #[serde(default)]
    pub attribute_variant: AttributeVariant,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub source: AffixSource,
    #[serde(default)]
    pub ilvl_bracket: IlvlBracket,
    /// Optional explicit max iLvl filter (e.g., item is iLvl 81 -> only show tiers with `level <= 81`).
    #[serde(default)]
    pub max_ilvl: Option<u16>,
    /// Optional `"prefix"` or `"suffix"` filter.
    #[serde(default)]
    pub affix_type: Option<String>,
    #[serde(default)]
    pub search_text: Option<String>,
    #[serde(default)]
    pub sort_by: AffixSortBy,
}

impl Default for AffixQuery {
    fn default() -> Self {
        Self {
            category: None,
            attribute_variant: AttributeVariant::All,
            tags: Vec::new(),
            source: AffixSource::All,
            ilvl_bracket: IlvlBracket::All,
            max_ilvl: None,
            affix_type: None,
            search_text: None,
            sort_by: AffixSortBy::WeightShareDesc,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AffixTierRow {
    /// T1 is the best catalog tier. Zero means no verified rank, not T0.
    pub tier_rank: usize,
    pub name: String,
    pub level: u16,
    pub text: String,
    pub weight: u32,
    pub weight_share_pct: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AffixFamilySummary {
    pub family_id: String,
    pub category: String,
    pub category_slug: String,
    pub attribute_variant: AttributeVariant,
    pub source: AffixSource,
    pub affix_type: String,
    pub mod_family: String,
    pub top_tier_text: String,
    pub tier_count: usize,
    pub min_ilvl: u16,
    pub max_ilvl: u16,
    pub total_weight: u32,
    pub weight_share_pct: f64,
    pub tags: Vec<String>,
    pub tiers: Vec<AffixTierRow>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TagCountFacet {
    pub tag: String,
    pub family_count: usize,
    pub tier_count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AffixQueryResponse {
    pub total_matching_families: usize,
    pub total_matching_tiers: usize,
    pub pool_total_weight: u64,
    pub categories: Vec<String>,
    pub tag_facets: Vec<TagCountFacet>,
    pub families: Vec<AffixFamilySummary>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketSearchExportPayload {
    pub category_slug: String,
    pub affix_type: String,
    pub mod_family: String,
    pub stat_text: String,
    pub min_value: Option<f64>,
    pub max_value: Option<f64>,
    pub min_ilvl: u16,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CustomAffixColorExportPayload {
    pub mod_family: String,
    pub category_slug: String,
    pub color_id: String,
    pub min_tier_ilvl: u16,
    pub display_label: String,
}

// =========================================================================
// Raw JSON / JSONL Deserializer
// =========================================================================

#[derive(Debug, Deserialize)]
struct RawModEntry {
    #[serde(default)]
    category_group: String,
    #[serde(default)]
    category: String,
    #[serde(default)]
    category_slug: String,
    #[serde(default)]
    attribute_variant: Option<String>,
    #[serde(default)]
    source: String,
    #[serde(default)]
    source_key: String,
    #[serde(default)]
    affix_type: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    level: u16,
    #[serde(default, alias = "tier_rank")]
    t: serde_json::Value,
    #[serde(default, alias = "tier_total")]
    tt: serde_json::Value,
    #[serde(default)]
    text: String,
    #[serde(default)]
    mod_family: serde_json::Value,
    #[serde(default = "default_weight")]
    weight: u32,
    #[serde(default)]
    tags: Vec<String>,
}

fn default_weight() -> u32 {
    1000
}

/// Malformed or absent tier metadata must not discard the rest of the catalog.
pub fn catalog_tier_rank(t: &serde_json::Value, tt: &serde_json::Value) -> usize {
    match (t.as_u64(), tt.as_u64()) {
        (Some(rank), Some(total)) if rank > 0 && rank <= total => {
            usize::try_from(rank).unwrap_or(0)
        }
        _ => 0,
    }
}

fn infer_attribute_variant(slug: &str, cat: &str, raw_opt: Option<&str>) -> AttributeVariant {
    if let Some(raw) = raw_opt {
        match raw.trim().to_ascii_lowercase().as_str() {
            "str" => return AttributeVariant::Str,
            "dex" => return AttributeVariant::Dex,
            "int" => return AttributeVariant::Int,
            "str_dex" => return AttributeVariant::StrDex,
            "str_int" => return AttributeVariant::StrInt,
            "dex_int" => return AttributeVariant::DexInt,
            _ => {}
        }
    }
    let s = format!("{} {}", slug, cat).to_ascii_lowercase();
    if s.contains("str_dex") || s.contains("armour/evasion") || s.contains("护甲/闪避") {
        AttributeVariant::StrDex
    } else if s.contains("str_int") || s.contains("armour/energy") || s.contains("护甲/护盾") {
        AttributeVariant::StrInt
    } else if s.contains("dex_int") || s.contains("evasion/energy") || s.contains("闪避/护盾") {
        AttributeVariant::DexInt
    } else if s.contains("_str") || s.contains("mace") || s.contains("tower_shield") || s.contains("护甲") {
        AttributeVariant::Str
    } else if s.contains("_dex") || s.contains("bow") || s.contains("quiver") || s.contains("spear") || s.contains("闪避") {
        AttributeVariant::Dex
    } else if s.contains("_int") || s.contains("wand") || s.contains("foci") || s.contains("focus") || s.contains("护盾") {
        AttributeVariant::Int
    } else {
        AttributeVariant::All
    }
}

fn normalize_affix_type(s: &str) -> String {
    let low = s.trim().to_ascii_lowercase();
    if low == "prefix" || s.contains("前缀") || s.contains("前綴") {
        "prefix".to_string()
    } else if low == "suffix" || s.contains("后缀") || s.contains("後綴") {
        "suffix".to_string()
    } else {
        low
    }
}

fn convert_raw_mod(r: RawModEntry) -> AffixRecord {
    let fam = match &r.mod_family {
        serde_json::Value::String(s) => s.clone(),
        serde_json::Value::Array(arr) => arr
            .first()
            .and_then(|v| v.as_str())
            .unwrap_or("Unknown")
            .to_string(),
        _ => "Unknown".to_string(),
    };
    let src_str = if !r.source_key.is_empty() {
        r.source_key.as_str()
    } else {
        r.source.as_str()
    };
    AffixRecord {
        category_group: r.category_group,
        attribute_variant: infer_attribute_variant(
            &r.category_slug,
            &r.category,
            r.attribute_variant.as_deref(),
        ),
        category: r.category,
        category_slug: r.category_slug,
        source: AffixSource::from_raw(src_str),
        affix_type: normalize_affix_type(&r.affix_type),
        name: r.name,
        level: r.level,
        tier_rank: catalog_tier_rank(&r.t, &r.tt),
        text: r.text,
        mod_family: fam,
        weight: r.weight.max(1),
        tags: r.tags,
    }
}

// =========================================================================
// Encyclopedia Engine
// =========================================================================

#[derive(Debug, Clone)]
pub struct AffixEncyclopedia {
    records: Vec<AffixRecord>,
    categories: Vec<String>,
}

impl Default for AffixEncyclopedia {
    fn default() -> Self {
        Self::builtin()
    }
}

impl AffixEncyclopedia {
    pub fn from_records(records: Vec<AffixRecord>) -> Self {
        let mut cats: HashSet<String> = HashSet::new();
        for r in &records {
            if !r.category_slug.is_empty() {
                cats.insert(r.category_slug.clone());
            }
        }
        let mut categories: Vec<String> = cats.into_iter().collect();
        categories.sort();
        Self {
            records,
            categories,
        }
    }

    /// Loads `poe2_affix_catalog.json` (array or `{"records": [...]}`) OR `poe2_mods.jsonl`.
    /// Falls back gracefully to built-in PoE2 1.0 core catalog if file is absent or empty!
    pub fn load_or_fallback(path: &Path) -> Self {
        if !path.is_file() {
            return Self::builtin();
        }
        let Ok(raw) = fs::read_to_string(path) else {
            return Self::builtin();
        };
        let trimmed = raw.trim_start_matches('\u{feff}').trim();
        let mut records = Vec::new();
        if trimmed.starts_with('[') {
            if let Ok(arr) = serde_json::from_str::<Vec<RawModEntry>>(trimmed) {
                records = arr.into_iter().map(convert_raw_mod).collect();
            }
        } else if trimmed.starts_with('{') && !trimmed.contains('\n') {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(trimmed) {
                if let Some(arr) = val.get("records").or_else(|| val.get("mods")).and_then(|v| v.as_array()) {
                    for item in arr {
                        if let Ok(rm) = serde_json::from_value::<RawModEntry>(item.clone()) {
                            records.push(convert_raw_mod(rm));
                        }
                    }
                }
            }
        } else {
            // JSONL format (`output/poe2_mods.jsonl`)
            for line in trimmed.lines() {
                let l = line.trim();
                if l.is_empty() {
                    continue;
                }
                if let Ok(rm) = serde_json::from_str::<RawModEntry>(l) {
                    records.push(convert_raw_mod(rm));
                }
            }
        }
        if records.is_empty() {
            Self::builtin()
        } else {
            Self::from_records(records)
        }
    }

    pub fn record_count(&self) -> usize {
        self.records.len()
    }

    /// Sub-millisecond 5-axis filter + live dynamic tag counts + family tier ladder grouping!
    pub fn query(&self, q: &AffixQuery) -> AffixQueryResponse {
        let cat_filter = q
            .category
            .as_deref()
            .map(|s| s.trim().to_ascii_lowercase())
            .filter(|s| !s.is_empty() && s != "all");
        let type_filter = q
            .affix_type
            .as_deref()
            .map(|s| s.trim().to_ascii_lowercase())
            .filter(|s| !s.is_empty() && s != "all");
        let search_lower = q
            .search_text
            .as_deref()
            .map(|s| s.trim().to_ascii_lowercase())
            .filter(|s| !s.is_empty());
        let req_tags_lower: Vec<String> = q
            .tags
            .iter()
            .map(|t| t.trim().to_ascii_lowercase())
            .filter(|t| !t.is_empty())
            .collect();

        // Axis 1, 2, 4, 5, type, search (pre-tag filter for accurate live dynamic tag facets!)
        let pre_tag_matches: Vec<&AffixRecord> = self
            .records
            .iter()
            .filter(|r| {
                if let Some(ref cf) = cat_filter {
                    if r.category_slug.to_ascii_lowercase() != *cf
                        && r.category.to_ascii_lowercase() != *cf
                    {
                        return false;
                    }
                }
                if q.attribute_variant != AttributeVariant::All
                    && r.attribute_variant != AttributeVariant::All
                    && r.attribute_variant != q.attribute_variant
                {
                    return false;
                }
                if q.source != AffixSource::All && r.source != q.source {
                    return false;
                }
                if !q.ilvl_bracket.matches(r.level) {
                    return false;
                }
                if let Some(max_lv) = q.max_ilvl {
                    if r.level > max_lv {
                        return false;
                    }
                }
                if let Some(ref tf) = type_filter {
                    if r.affix_type != *tf {
                        return false;
                    }
                }
                if let Some(ref sq) = search_lower {
                    let hit = r.text.to_ascii_lowercase().contains(sq)
                        || r.name.to_ascii_lowercase().contains(sq)
                        || r.mod_family.to_ascii_lowercase().contains(sq)
                        || r.tags.iter().any(|t| t.to_ascii_lowercase().contains(sq));
                    if !hit {
                        return false;
                    }
                }
                true
            })
            .collect();

        // Apply Axis 3 (POE Elemental/Mechanic Tags — multi-select AND)
        let matched: Vec<&AffixRecord> = if req_tags_lower.is_empty() {
            pre_tag_matches.clone()
        } else {
            pre_tag_matches
                .iter()
                .copied()
                .filter(|r| {
                    req_tags_lower.iter().all(|rt| {
                        r.tags
                            .iter()
                            .any(|tag| tag.to_ascii_lowercase() == *rt || tag.to_ascii_lowercase().contains(rt))
                    })
                })
                .collect()
        };

        // Compute live dynamic tag counts over the filtered pool
        let mut tag_tier_counts: BTreeMap<String, usize> = BTreeMap::new();
        let mut tag_family_sets: BTreeMap<String, HashSet<String>> = BTreeMap::new();
        for r in &matched {
            let fkey = format!("{}|{}|{}", r.category_slug, r.affix_type, r.mod_family);
            for t in &r.tags {
                *tag_tier_counts.entry(t.clone()).or_insert(0) += 1;
                tag_family_sets
                    .entry(t.clone())
                    .or_default()
                    .insert(fkey.clone());
            }
        }
        let mut tag_facets: Vec<TagCountFacet> = tag_tier_counts
            .into_iter()
            .map(|(tag, tier_count)| {
                let family_count = tag_family_sets.get(&tag).map(|s| s.len()).unwrap_or(0);
                TagCountFacet {
                    tag,
                    family_count,
                    tier_count,
                }
            })
            .collect();
        tag_facets.sort_by(|a, b| {
            b.family_count
                .cmp(&a.family_count)
                .then_with(|| a.tag.cmp(&b.tag))
        });

        let pool_total_weight: u64 = matched.iter().map(|r| r.weight as u64).sum();

        // Group into Full Family Tier Ladders
        let mut grouped: HashMap<(String, String, AffixSource, String), Vec<&AffixRecord>> =
            HashMap::new();
        for r in &matched {
            grouped
                .entry((
                    r.category_slug.clone(),
                    r.affix_type.clone(),
                    r.source,
                    r.mod_family.clone(),
                ))
                .or_default()
                .push(r);
        }

        let mut families: Vec<AffixFamilySummary> = Vec::with_capacity(grouped.len());
        for ((cat_slug, affix_type, source, mod_family), mut rows) in grouped {
            // Preserve gaps and ties in the original ladder. Unknown ranks sort last.
            rows.sort_by(|a, b| {
                (a.tier_rank == 0, a.tier_rank)
                    .cmp(&(b.tier_rank == 0, b.tier_rank))
                    .then_with(|| b.level.cmp(&a.level))
                    .then_with(|| a.name.cmp(&b.name))
            });
            let total_weight: u32 = rows.iter().map(|r| r.weight).sum();
            let weight_share_pct = if pool_total_weight > 0 {
                ((total_weight as f64 / pool_total_weight as f64) * 10000.0).round() / 100.0
            } else {
                0.0
            };
            let tiers: Vec<AffixTierRow> = rows
                .iter()
                .map(|r| {
                    let row_pct = if pool_total_weight > 0 {
                        ((r.weight as f64 / pool_total_weight as f64) * 10000.0).round() / 100.0
                    } else {
                        0.0
                    };
                    AffixTierRow {
                        tier_rank: r.tier_rank,
                        name: r.name.clone(),
                        level: r.level,
                        text: r.text.clone(),
                        weight: r.weight,
                        weight_share_pct: row_pct,
                    }
                })
                .collect();

            let first = rows[0];
            let min_ilvl = rows.iter().map(|r| r.level).min().unwrap_or(0);
            let max_ilvl = rows.iter().map(|r| r.level).max().unwrap_or(0);
            let mut merged_tags: Vec<String> = rows
                .iter()
                .flat_map(|r| r.tags.iter().cloned())
                .collect::<HashSet<_>>()
                .into_iter()
                .collect();
            merged_tags.sort();

            families.push(AffixFamilySummary {
                family_id: format!("{}::{}::{}", cat_slug, affix_type, mod_family),
                category: first.category.clone(),
                category_slug: cat_slug,
                attribute_variant: first.attribute_variant,
                source,
                affix_type,
                mod_family,
                top_tier_text: first.text.clone(),
                tier_count: tiers.len(),
                min_ilvl,
                max_ilvl,
                total_weight,
                weight_share_pct,
                tags: merged_tags,
                tiers,
            });
        }

        // Apply sorting
        match q.sort_by {
            AffixSortBy::WeightShareDesc => {
                families.sort_by(|a, b| {
                    b.weight_share_pct
                        .partial_cmp(&a.weight_share_pct)
                        .unwrap_or(std::cmp::Ordering::Equal)
                        .then_with(|| a.mod_family.cmp(&b.mod_family))
                });
            }
            AffixSortBy::IlvlDesc => {
                families.sort_by(|a, b| {
                    b.max_ilvl
                        .cmp(&a.max_ilvl)
                        .then_with(|| a.mod_family.cmp(&b.mod_family))
                });
            }
            AffixSortBy::IlvlAsc => {
                families.sort_by(|a, b| {
                    a.min_ilvl
                        .cmp(&b.min_ilvl)
                        .then_with(|| a.mod_family.cmp(&b.mod_family))
                });
            }
            AffixSortBy::TierCountDesc => {
                families.sort_by(|a, b| {
                    b.tier_count
                        .cmp(&a.tier_count)
                        .then_with(|| a.mod_family.cmp(&b.mod_family))
                });
            }
            AffixSortBy::NameAsc => {
                families.sort_by(|a, b| a.mod_family.cmp(&b.mod_family));
            }
        }

        AffixQueryResponse {
            total_matching_families: families.len(),
            total_matching_tiers: matched.len(),
            pool_total_weight,
            categories: self.categories.clone(),
            tag_facets,
            families,
        }
    }

    /// One-click export payload for Market Search (`Alt+S`).
    pub fn export_to_market_search(
        family: &AffixFamilySummary,
        tier_index: usize,
    ) -> MarketSearchExportPayload {
        let tier = family
            .tiers
            .get(tier_index)
            .or_else(|| family.tiers.first());
        let stat_text = tier
            .map(|t| t.text.clone())
            .unwrap_or_else(|| family.top_tier_text.clone());
        let (min_value, max_value) = extract_roll_bounds(&stat_text);
        MarketSearchExportPayload {
            category_slug: family.category_slug.clone(),
            affix_type: family.affix_type.clone(),
            mod_family: family.mod_family.clone(),
            stat_text,
            min_value,
            max_value,
            min_ilvl: tier.map(|t| t.level).unwrap_or(family.max_ilvl),
        }
    }

    /// One-click export payload for Custom Affix Coloring in `patch_engine`.
    pub fn export_to_custom_affix_coloring(
        family: &AffixFamilySummary,
        color_id: &str,
        min_tier_ilvl: u16,
    ) -> CustomAffixColorExportPayload {
        CustomAffixColorExportPayload {
            mod_family: family.mod_family.clone(),
            category_slug: family.category_slug.clone(),
            color_id: color_id.to_string(),
            min_tier_ilvl,
            display_label: format!("[{}] {}", family.category, family.top_tier_text),
        }
    }

    /// Built-in PoE2 1.0 core affix catalog fallback covering key Weapons, Armours (STR/DEX/INT/Hybrids),
    /// Jewellery, Boots, and Base/Essence/Desecrated/Rune sources.
    pub fn builtin() -> Self {
        let mk = |grp: &str,
                  cat: &str,
                  slug: &str,
                  attr: AttributeVariant,
                  src: AffixSource,
                  at: &str,
                  name: &str,
                  lv: u16,
                  txt: &str,
                  fam: &str,
                  wt: u32,
                  tags: &[&str]| AffixRecord {
            category_group: grp.into(),
            category: cat.into(),
            category_slug: slug.into(),
            attribute_variant: attr,
            source: src,
            affix_type: at.into(),
            name: name.into(),
            level: lv,
            tier_rank: 0,
            text: txt.into(),
            mod_family: fam.into(),
            weight: wt,
            tags: tags.iter().map(|s| s.to_string()).collect(),
        };
        // The fallback is only a sample. Declare known ranks explicitly, including gaps.
        let ranked = |tier_rank, mut row: AffixRecord| {
            row.tier_rank = tier_rank;
            row
        };

        let records = vec![
            // --- Bows (DEX) ---
            ranked(1, mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "prefix", "无情的", 82, "物理伤害提高 (170—179)%", "LocalPhysicalDamagePercent", 25, &["物理", "伤害", "攻击"])),
            ranked(2, mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "prefix", "强横的", 75, "物理伤害提高 (155—169)%", "LocalPhysicalDamagePercent", 50, &["物理", "伤害", "攻击"])),
            ranked(3, mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "prefix", "残酷的", 60, "物理伤害提高 (135—154)%", "LocalPhysicalDamagePercent", 100, &["物理", "伤害", "攻击"])),
            ranked(1, mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "prefix", "汽化的", 81, "附加 (1—12) - (202—234) 闪电伤害", "LocalAddedLightningDamage", 120, &["元素", "闪电", "伤害", "攻击"])),
            ranked(2, mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "prefix", "电殛的", 75, "附加 (1—10) - (157—196) 闪电伤害", "LocalAddedLightningDamage", 300, &["元素", "闪电", "伤害", "攻击"])),
            mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "suffix", "神射手之", 82, "所有投射物技能等级 +(4—5)", "ProjectileSkillGemLevel", 120, &["宝石", "攻击"]),
            mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "suffix", "游侠之", 65, "所有投射物技能等级 +3", "ProjectileSkillGemLevel", 350, &["宝石", "攻击"]),
            mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Base, "suffix", "名声之", 78, "攻击速度提高 (23—25)%", "LocalAttackSpeed", 400, &["速度", "攻击"]),
            mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Essence, "prefix", "完美闪电精髓", 80, "附加 (12—18) 到 (220—260) 点闪电伤害", "LocalAddedLightningDamage", 1000, &["元素", "闪电", "伤害", "攻击"]),
            mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Desecrated, "suffix", "深渊亵渎·额外箭矢", 82, "弓类攻击额外发射 1 支箭矢", "AdditionalArrows", 150, &["攻击", "深渊"]),
            mk("双手武器", "弓", "Bows", AttributeVariant::Dex, AffixSource::Rune, "prefix", "完美铁之符文", 1, "物理伤害提高 25%", "RuneLocalPhysicalDamage", 1000, &["物理", "伤害", "符文"]),

            // --- Wands (INT) ---
            mk("单手武器", "法杖", "Wands", AttributeVariant::Int, AffixSource::Base, "suffix", "大法师之", 82, "所有闪电法术技能等级 +5", "LightningSpellSkillGemLevel", 100, &["元素", "闪电", "法术", "宝石"]),
            mk("单手武器", "法杖", "Wands", AttributeVariant::Int, AffixSource::Base, "suffix", "唤雷者之", 70, "所有闪电法术技能等级 +4", "LightningSpellSkillGemLevel", 300, &["元素", "闪电", "法术", "宝石"]),
            mk("单手武器", "法杖", "Wands", AttributeVariant::Int, AffixSource::Base, "prefix", "符文之", 80, "法术伤害提高 (90—109)%", "SpellDamage", 300, &["法术", "伤害"]),
            mk("单手武器", "法杖", "Wands", AttributeVariant::Int, AffixSource::Base, "suffix", "熟练之", 78, "施法速度提高 (28—32)%", "CastSpeed", 450, &["速度", "法术"]),

            // --- Body Armours (INT / STR / DEX_INT) ---
            mk("护甲", "胸甲", "Body Armours", AttributeVariant::Int, AffixSource::Base, "prefix", "无懈之", 82, "能量护盾提高 (101—110)%", "LocalEnergyShieldPercent", 200, &["防御", "能量护盾"]),
            mk("护甲", "胸甲", "Body Armours", AttributeVariant::Int, AffixSource::Base, "prefix", "璀璨之", 72, "能量护盾提高 (83—100)%", "LocalEnergyShieldPercent", 500, &["防御", "能量护盾"]),
            mk("护甲", "胸甲", "Body Armours", AttributeVariant::Str, AffixSource::Base, "prefix", "主宰之", 82, "+(150—169) 最大生命", "MaximumLife", 350, &["生命"]),
            mk("护甲", "胸甲", "Body Armours", AttributeVariant::DexInt, AffixSource::Base, "prefix", "精魂之", 80, "+(51—60) 精魂", "Spirit", 180, &["精魂"]),
            mk("护甲", "胸甲", "Body Armours", AttributeVariant::Str, AffixSource::Base, "suffix", "混沌之", 81, "+(31—35)% 混沌抗性", "ChaosResistance", 250, &["混沌", "抗性"]),
            mk("护甲", "胸甲", "Body Armours", AttributeVariant::Str, AffixSource::Base, "suffix", "火山之", 76, "+(41—45)% 火焰抗性", "FireResistance", 600, &["元素", "火焰", "抗性"]),

            // --- Boots (All / DEX / INT) ---
            ranked(1, mk("护甲", "鞋子", "Boots", AttributeVariant::All, AffixSource::Base, "prefix", "地狱的", 82, "移动速度提高 35%", "MovementVelocity", 1000, &["速度"])),
            ranked(2, mk("护甲", "鞋子", "Boots", AttributeVariant::All, AffixSource::Base, "prefix", "猎豹的", 65, "移动速度提高 30%", "MovementVelocity", 1000, &["速度"])),
            ranked(3, mk("护甲", "鞋子", "Boots", AttributeVariant::All, AffixSource::Base, "prefix", "瞪羚的", 46, "移动速度提高 25%", "MovementVelocity", 1000, &["速度"])),
            ranked(4, mk("护甲", "鞋子", "Boots", AttributeVariant::All, AffixSource::Base, "prefix", "种马的", 33, "移动速度提高 20%", "MovementVelocity", 1000, &["速度"])),

            // --- Amulets & Rings ---
            mk("饰品", "项链", "Amulets", AttributeVariant::All, AffixSource::Base, "suffix", "先祖之", 82, "所有法术技能等级 +3", "AllSpellSkillGemLevel", 80, &["法术", "宝石"]),
            mk("饰品", "项链", "Amulets", AttributeVariant::All, AffixSource::Base, "prefix", "圣灵之", 78, "+(45—50) 精魂", "Spirit", 200, &["精魂"]),
            mk("饰品", "戒指", "Rings", AttributeVariant::All, AffixSource::Base, "prefix", "贪婪之", 80, "物品稀有度提高 (22—25)%", "ItemRarity", 300, &["掉落", "稀有度"]),
            mk("饰品", "戒指", "Rings", AttributeVariant::All, AffixSource::Base, "suffix", "全抗之", 78, "+(15—16)% 所有元素抗性", "AllElementalResistances", 350, &["元素", "抗性"]),
        ];
        Self::from_records(records)
    }
}

fn extract_roll_bounds(text: &str) -> (Option<f64>, Option<f64>) {
    let re_range = Regex::new(r"\((\d+(?:\.\d+)?)\s*[—\-~]\s*(\d+(?:\.\d+)?)\)").unwrap();
    if let Some(caps) = re_range.captures(text) {
        let lo = caps[1].parse::<f64>().ok();
        let hi = caps[2].parse::<f64>().ok();
        return (lo, hi);
    }
    let re_single = Regex::new(r"(\d+(?:\.\d+)?)").unwrap();
    if let Some(caps) = re_single.captures(text) {
        let v = caps[1].parse::<f64>().ok();
        return (v, v);
    }
    (None, None)
}

// =========================================================================
// Unit Tests
// =========================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn catalog_ladder_preserves_ties_gaps_and_unknown_ranks() {
        let entries: Vec<RawModEntry> = serde_json::from_value(serde_json::json!([
            {"level": 82, "text": "unranked"},
            {"level": 70, "text": "fourth", "t": 4, "tt": 4},
            {"level": 60, "text": "second", "t": 2, "tt": 4},
            {"level": 62, "text": "second variant", "t": 2, "tt": 4},
            {"level": 50, "t": 3, "tt": 2},
            {"level": 40, "t": 1},
            {"level": 30, "t": 0, "tt": 4},
            {"level": 20, "t": -1, "tt": 4},
            {"level": 10, "t": "1", "tt": 4}
        ]))
        .unwrap();
        let enc = AffixEncyclopedia::from_records(entries.into_iter().map(convert_raw_mod).collect());
        let res = enc.query(&AffixQuery::default());
        let family = &res.families[0];
        assert_eq!(family.top_tier_text, "second variant");
        assert_eq!(
            family.tiers.iter().map(|t| t.tier_rank).collect::<Vec<_>>(),
            [2, 2, 4, 0, 0, 0, 0, 0, 0]
        );
        let export = AffixEncyclopedia::export_to_market_search(family, 2);
        assert_eq!(export.stat_text, "fourth");
        assert_eq!(export.min_ilvl, 70);
    }

    #[test]
    fn filtering_a_partial_ladder_never_promotes_the_first_visible_tier() {
        let enc = AffixEncyclopedia::builtin();
        let res = enc.query(&AffixQuery {
            category: Some("Boots".into()),
            max_ilvl: Some(65),
            ..AffixQuery::default()
        });
        let family = &res.families[0];
        assert_eq!(family.tier_count, 3);
        assert_eq!(family.tiers[0].tier_rank, 2);
        assert_eq!(family.tiers[1].tier_rank, 3);
        assert_eq!(family.tiers[2].tier_rank, 4);
        let search = enc.query(&AffixQuery {
            search_text: Some("瞪羚".into()),
            ..AffixQuery::default()
        });
        assert_eq!(search.families[0].tiers[0].tier_rank, 3);
    }

    #[test]
    fn five_axis_filtering_and_dynamic_tag_facets_and_tier_ladders() {
        let enc = AffixEncyclopedia::builtin();
        assert!(enc.record_count() >= 25);

        // Filter Bows + Base + iLvl 82+
        let res = enc.query(&AffixQuery {
            category: Some("Bows".into()),
            attribute_variant: AttributeVariant::Dex,
            source: AffixSource::Base,
            ilvl_bracket: IlvlBracket::Lv82Plus,
            sort_by: AffixSortBy::IlvlDesc,
            ..AffixQuery::default()
        });
        assert_eq!(res.total_matching_families, 2);
        assert!(res.tag_facets.iter().any(|f| f.tag == "物理" && f.family_count == 1));
        assert!(res.tag_facets.iter().any(|f| f.tag == "宝石" && f.family_count == 1));

        // Filter all Bows by tag `闪电` across Base & Essence
        let light_res = enc.query(&AffixQuery {
            category: Some("Bows".into()),
            tags: vec!["闪电".into()],
            sort_by: AffixSortBy::TierCountDesc,
            ..AffixQuery::default()
        });
        assert_eq!(light_res.total_matching_families, 2); // Base family (2 tiers) + Essence family (1 tier)
        let base_fam = light_res
            .families
            .iter()
            .find(|f| f.source == AffixSource::Base)
            .unwrap();
        assert_eq!(base_fam.tier_count, 2);
        assert_eq!(base_fam.tiers[0].tier_rank, 1);
        assert!(base_fam.tiers[0].level > base_fam.tiers[1].level);

        // One-click exports
        let mkt = AffixEncyclopedia::export_to_market_search(base_fam, 0);
        assert_eq!(mkt.category_slug, "Bows");
        assert_eq!(mkt.min_value, Some(1.0));
        assert_eq!(mkt.max_value, Some(12.0));

        let clr = AffixEncyclopedia::export_to_custom_affix_coloring(base_fam, "gold", 81);
        assert_eq!(clr.color_id, "gold");
        assert_eq!(clr.min_tier_ilvl, 81);
    }

    #[test]
    fn loads_real_poe2_mods_jsonl_when_present() {
        let p = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../output/poe2_mods.jsonl");
        if p.is_file() {
            let enc = AffixEncyclopedia::load_or_fallback(&p);
            assert!(enc.record_count() > 1000, "Expected >1000 real PoE2 mods");
            let t0 = std::time::Instant::now();
            let res = enc.query(&AffixQuery {
                category: Some("Daggers".into()),
                tags: vec!["属性".into()],
                ..AffixQuery::default()
            });
            let elapsed_ms = t0.elapsed().as_millis();
            assert!(res.total_matching_families >= 1);
            assert!(elapsed_ms < 250, "Query should be ultra-fast, took {}ms", elapsed_ms);
        }
    }
}
