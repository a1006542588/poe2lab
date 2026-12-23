//! Pure Rust PoE2 1.0 Expedition (先祖炸坟) Optimal Detonation & 33-Rune Synergy Advisor.
//!
//! - Complete database of PoE2 1.0 Expedition Remnant Modifiers (immunities, bricks, loot multipliers)
//! - Complete database of all 33 Expedition 2.0 Runes (10 Rare + 23 Normal, synergy combos & lethal traps)
//! - Cumulative sequence-multiplier detonation order optimizer (`analyze_expedition_board`)
//! - 33-Rune synergy & Sailing Logbook `奥杜尔之传说` investment advisor (`optimize_expedition_runes`)
//! - Pure Rust Win32 GDI screen capture (`capture_screen_png_bytes`), offline OCR parser, and cloud vision payload builder.

use base64::Engine as _;
use image::{ImageFormat, RgbaImage};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::io::Cursor;

// =========================================================================
// 1. Expedition Remnant Modifiers Database
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RemnantModCategory {
    Immunity,
    MechanicBrick,
    Danger,
    LootMultiplier,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RemnantModDef {
    pub id: String,
    pub category: RemnantModCategory,
    pub bd_tag: String,
    pub name_zh: String,
    pub name_en: String,
    pub match_patterns: Vec<String>,
    /// Cumulative sequence weight: higher means detonating EARLIER multiplies all later chests & runic monsters!
    pub sequence_weight: f64,
    /// Risk penalty deducted from safe score (or immediate FORBIDDEN if matching `bd_avoid_tags`).
    pub danger_penalty: f64,
    pub tactical_note: String,
}

pub fn expedition_remnant_catalog() -> Vec<RemnantModDef> {
    let mk = |id: &str,
              cat: RemnantModCategory,
              bd_tag: &str,
              zh: &str,
              en: &str,
              pats: &[&str],
              weight: f64,
              penalty: f64,
              note: &str| RemnantModDef {
        id: id.into(),
        category: cat,
        bd_tag: bd_tag.into(),
        name_zh: zh.into(),
        name_en: en.into(),
        match_patterns: pats.iter().map(|s| s.to_string()).collect(),
        sequence_weight: weight,
        danger_penalty: penalty,
        tactical_note: note.into(),
    };

    vec![
        // --- Damage & Mechanic Immunities / Bricks ---
        mk("immune_fire", RemnantModCategory::Immunity, "fire", "怪物免疫火焰伤害", "Monsters are Immune to Fire Damage", &["免疫火焰", "火焰免疫", "immune to fire"], 0.0, 100.0, "火伤 BD 绝对禁炸"),
        mk("immune_cold", RemnantModCategory::Immunity, "cold", "怪物免疫冰霜伤害", "Monsters are Immune to Cold Damage", &["免疫冰霜", "免疫冰冷", "冰霜免疫", "immune to cold"], 0.0, 100.0, "冰伤 BD 绝对禁炸"),
        mk("immune_lightning", RemnantModCategory::Immunity, "lightning", "怪物免疫闪电伤害", "Monsters are Immune to Lightning Damage", &["免疫闪电", "闪电免疫", "immune to lightning"], 0.0, 100.0, "电伤 BD 绝对禁炸"),
        mk("immune_physical", RemnantModCategory::Immunity, "physical", "怪物免疫物理伤害", "Monsters are Immune to Physical Damage", &["免疫物理", "物理免疫", "immune to physical"], 0.0, 100.0, "物伤 BD 绝对禁炸"),
        mk("immune_chaos", RemnantModCategory::Immunity, "chaos", "怪物免疫混沌伤害", "Monsters are Immune to Chaos Damage", &["免疫混沌", "混沌免疫", "immune to chaos"], 0.0, 100.0, "毒/混伤 BD 绝对禁炸"),
        mk("immune_crit", RemnantModCategory::MechanicBrick, "crit", "怪物无法被暴击", "Monsters cannot be Critically Hit", &["无法被暴击", "免疫暴击", "cannot be critically", "immune to crit"], 0.0, 85.0, "暴击/暴击施法 BD 毁图"),
        mk("no_leech", RemnantModCategory::MechanicBrick, "leech", "怪物无法被偷取", "Monsters cannot be Leeched from", &["无法偷取", "无法被偷取", "禁偷取", "cannot be leeched"], 0.0, 75.0, "依赖吸血/吸蓝 BD 毁图"),
        mk("immune_curse", RemnantModCategory::MechanicBrick, "curse", "怪物免疫诅咒", "Monsters are Immune to Curses", &["免疫诅咒", "immune to curses"], 0.0, 50.0, "诅咒增伤流慎炸"),
        mk("immune_ailment", RemnantModCategory::MechanicBrick, "ailment", "怪物免疫元素异常", "Monsters are Immune to Elemental Ailments", &["免疫异常", "免疫点燃", "免疫冰冻", "免疫感电", "immune to elemental ailments"], 0.0, 70.0, "点燃/冰冻/感电触发 BD 毁图"),
        mk("cull_20", RemnantModCategory::Danger, "cull_20", "怪物击中斩杀低于20%生命目标", "Monsters Cull targets below 20% Life", &["斩杀", "20%生命", "kill enemies that have 20%", "cull"], 0.0, 65.0, "低血/CI/脆皮高危暴毙"),
        mk("block_100", RemnantModCategory::Danger, "block", "怪物获得高额格挡与法压", "Monsters have 50% Chance to Block", &["格挡攻击", "chance to block"], 0.0, 30.0, "大幅拖慢清怪速度"),
        mk("overwhelm_pdr", RemnantModCategory::Danger, "armour", "怪物击中无视物理减伤", "Monsters Overwhelm 100% Physical Damage Reduction", &["无视物理减伤", "overwhelm"], 0.0, 55.0, "护甲战士流高危"),
        mk("corrupted_blood", RemnantModCategory::Danger, "corrupted_blood", "怪物击中施加腐化之血", "Monsters inflict Corrupted Blood", &["腐化之血", "corrupted blood"], 0.0, 35.0, "无解腐血药水/珠宝时高危"),
        mk("missing_life_regen", RemnantModCategory::Danger, "regen_brick", "怪物每秒回复30%生命", "Monsters Regenerate 30% Life every 4 seconds", &["回复生命", "regenerate", "每秒回复"], 0.0, 45.0, "低秒伤 BD 容易刮痧打不死"),
        mk("no_flask", RemnantModCategory::MechanicBrick, "flask", "玩家药剂无法充能", "Players cannot gain Flask Charges", &["无法获得药剂充能", "cannot gain flask"], 0.0, 50.0, "依赖药剂续航流派高危"),

        // --- High-Value Loot Multipliers (Cumulative Sequence Multipliers!) ---
        mk("runic_double", RemnantModCategory::LootMultiplier, "loot", "符文怪物数量翻倍 / 额外符文怪", "100% Increased number of Runic Monsters / Doubled", &["符文怪物数量", "双倍符文怪", "额外符文", "runic monsters", "runic_double"], 95.0, 0.0, "符文怪倍增，首爆收益乘区最高！"),
        mk("chest_quantity", RemnantModCategory::LootMultiplier, "loot", "挖掘宝箱掉落物品数量提高", "Increased Quantity of Items Dropped by Excavated Chests", &["宝箱数量", "宝箱掉落物品数量", "chest quantity", "chests drop", "excavated chests", "chest_quantity"], 92.0, 0.0, "箱子数量核心乘区，越早炸收益越高！"),
        mk("logbook_drop", RemnantModCategory::LootMultiplier, "loot", "符文怪物掉落先祖秘藏日志几率提高", "Increased Quantity of Logbooks Dropped by Runic Monsters", &["日志", "秘藏日志", "logbook"], 88.0, 0.0, "出高价航海日志核心词缀，优先首炸！"),
        mk("item_quantity", RemnantModCategory::LootMultiplier, "loot", "怪物掉落物品数量提高", "Increased Quantity of Items Dropped by Monsters", &["物品数量", "掉落数量", "quantity of items"], 80.0, 0.0, "全局数量乘区，建议前两爆触发"),
        mk("currency_drop", RemnantModCategory::LootMultiplier, "loot", "额外掉落通货 / 堆叠通货", "Monsters / Chests have chance to drop Additional Currency", &["额外通货", "掉落通货", "additional currency", "currency"], 74.0, 0.0, "稳定通货产出"),
        mk("artifact_quantity", RemnantModCategory::LootMultiplier, "loot", "怪物与宝箱掉落文物数量提高", "Increased Quantity of Artifacts Dropped", &["文物", "artifact"], 68.0, 0.0, "丹宁/图金硬通货补给"),
        mk("pack_size", RemnantModCategory::LootMultiplier, "loot", "先祖怪物群规模提高", "Increased Pack Size of Expedition Monsters", &["怪物群", "怪群规模", "pack size"], 64.0, 0.0, "增加怪密度放大后续掉宝"),
        mk("rare_monsters", RemnantModCategory::LootMultiplier, "loot", "额外稀有符文怪物", "Increased number of Rare Monsters", &["稀有怪物", "rare monsters"], 58.0, 0.0, "提升稀有怪数量"),
        mk("item_rarity", RemnantModCategory::LootMultiplier, "loot", "怪物掉落物品稀有度提高", "Increased Rarity of Items Dropped by Monsters", &["物品稀有度", "掉落稀有度", "rarity of items", "item_rarity"], 42.0, 0.0, "线性稀有度增益，排在数量/双倍符文怪之后"),
        mk("stacked_omens", RemnantModCategory::LootMultiplier, "loot", "宝箱额外掉落预兆/符文/雕像", "Chests have chance to drop Omens / Runes", &["预兆", "符文", "omen", "rune"], 62.0, 0.0, "高价值赛季特产"),
    ]
}

// =========================================================================
// 2. All 33 Expedition 2.0 Runes Database (10 Rare + 23 Normal)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExpeditionRuneDef {
    pub key: String,
    pub is_rare: bool,
    pub zh: String,
    pub tw: String,
    pub en: String,
    pub desc: String,
    /// Tactical tier: `"S"`, `"A"`, `"B"`, `"TRAP"`.
    pub tier: String,
    pub loot_score: i32,
    pub danger_score: i32,
}

pub fn expedition_33_runes_catalog() -> Vec<ExpeditionRuneDef> {
    let mk = |key: &str, is_rare: bool, zh: &str, tw: &str, en: &str, desc: &str, tier: &str, loot: i32, danger: i32| ExpeditionRuneDef {
        key: key.into(),
        is_rare,
        zh: zh.into(),
        tw: tw.into(),
        en: en.into(),
        desc: desc.into(),
        tier: tier.into(),
        loot_score: loot,
        danger_score: danger,
    };

    vec![
        // --- 10 Rare Runes ---
        mk("power", true, "强化", "強化", "Power", "强化遗物上所有其他符文（顶级放大器）", "S", 100, 20),
        mk("time", true, "升稀", "升稀", "Time", "怪物以更高稀有度重生（核心爆装乘区）", "S", 95, 25),
        mk("bond", true, "词缀", "詞綴", "Bond", "稀有怪群+多词缀+转移词缀（超高掉落）", "S", 92, 35),
        mk("death", true, "合怪", "合怪", "Death", "击杀怪物汇聚成更强怪物（高收益+高危）", "A", 86, 55),
        mk("oath", true, "召友", "召友", "Oath", "怪物召唤友方增援（增加怪量）", "A", 76, 25),
        mk("soul", true, "聚魂", "聚魂", "Soul", "吞噬灵魂强化（中收益高伤害）", "B", 60, 45),
        mk("life", true, "共血", "共血", "Life", "怪物共享生命（与合怪/结界同出极肉）", "B", 45, 50),
        mk("ward", true, "结界", "結界", "Ward", "怪物拥有符文保护结界", "B", 40, 45),
        mk("sky", true, "风柱", "風柱", "Sky", "遗物引导元素龙卷风", "B", 38, 40),
        mk("earth", true, "尖塔", "尖塔", "Earth", "遗物引导大地尖塔", "B", 36, 38),
        // --- 23 Normal Runes ---
        mk("opulent", false, "掉宝", "掉寶", "Opulent", "大幅增加怪物稀有度（核心掉宝）", "S", 96, 5),
        mk("rebirth", false, "重生", "重生", "Rebirth", "死亡几率重生（双倍怪+双倍掉宝）", "S", 90, 15),
        mk("wisdom", false, "经验", "經驗", "Wisdom", "大幅增加经验值（冲级核心）", "A", 70, 5),
        mk("protective", false, "护盾", "護盾", "Protective", "间歇获得维里西姆防护罩", "B", 25, 20),
        mk("stone", false, "护甲", "護甲", "Stone", "护甲+晕眩门槛+大地牢狱", "B", 24, 22),
        mk("arcane", false, "能盾", "能盾", "Arcane", "额外能盾+破盾晕眩新星", "B", 24, 28),
        mk("adaptive", false, "适应", "適應", "Adaptive", "获得伤害适应减伤", "B", 20, 30),
        mk("bloodletting", false, "腐血", "腐血", "Bloodletting", "吸血+禁偷取+腐化之血（偷取BD天敌）", "TRAP", 22, 80),
        mk("cyclonic", false, "破防", "破防", "Cyclonic", "击中曝晒+破甲+凋零（全防御蒸发）", "TRAP", 25, 78),
        mk("toxic", false, "剧毒", "劇毒", "Toxic", "全伤中毒+死亡毒爆", "TRAP", 24, 65),
        mk("enrage", false, "激怒", "激怒", "Enrage", "周期性激怒增伤", "B", 22, 42),
        mk("fire", false, "火伤", "火傷", "Fire", "额外火焰伤害", "B", 22, 30),
        mk("cold", false, "冰伤", "冰傷", "Cold", "额外冰霜伤害", "B", 22, 32),
        mk("lightning", false, "电伤", "電傷", "Lightning", "额外闪电伤害", "B", 22, 35),
        mk("tempest", false, "风暴", "風暴", "Tempest", "免感电冰缓+全伤感电冰缓", "B", 22, 45),
        mk("electrocuting", false, "触电", "觸電", "Electrocuting", "闪电触电+感电地面", "B", 22, 48),
        mk("gasp", false, "燃地", "燃地", "Gasp", "额外火伤+点燃+燃烧地面", "B", 22, 40),
        mk("prismatic", false, "三相", "三相", "Prismatic", "全伤三异常+全元素抗性", "B", 24, 46),
        mk("celestial", false, "死爆", "死爆", "Celestial", "死亡几率火/冰/电爆炸（连环猝死）", "TRAP", 26, 85),
        mk("momentum", false, "加速", "加速", "Momentum", "加速+无法减速至基础以下（贴脸秒杀）", "TRAP", 25, 75),
        mk("vision", false, "反诅", "反詛", "Vision", "反射诅咒+反射感电冰缓", "TRAP", 22, 72),
        mk("tidal", false, "浪潮", "浪潮", "Tidal", "遗物引导浪潮", "B", 22, 35),
        mk("moon", false, "月光", "月光", "Moon", "遗物引导映月光束", "B", 22, 35),
    ]
}

// =========================================================================
// 3. Detonation Order Optimization Engine (`analyze_expedition_board`)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DetectedRemnantCard {
    pub id: String,
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
    pub lines: Vec<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ExpeditionPriorityMode {
    MaxLoot,
    LogbookHunt,
    SafeClear,
}

impl Default for ExpeditionPriorityMode {
    fn default() -> Self {
        Self::MaxLoot
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExpeditionBoardRequest {
    pub remnants: Vec<DetectedRemnantCard>,
    /// BD brick/avoid tags, e.g. `["lightning", "crit", "leech"]`.
    #[serde(default)]
    pub bd_avoid_tags: Vec<String>,
    #[serde(default)]
    pub priority_mode: ExpeditionPriorityMode,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum RemnantStatus {
    Recommended,
    Caution,
    Forbidden,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RankedRemnantDecision {
    pub card_id: String,
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
    pub status: RemnantStatus,
    /// `Some(1), Some(2), ...` detonation order for safe remnants; `None` for `FORBIDDEN`!
    pub rank: Option<usize>,
    pub cumulative_score: f64,
    pub matched_loot_mods: Vec<String>,
    pub matched_danger_mods: Vec<String>,
    pub badge_text: String,
    pub tactical_reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExpeditionBoardPlan {
    pub decisions: Vec<RankedRemnantDecision>,
    pub safe_detonation_order: Vec<String>,
    pub forbidden_card_ids: Vec<String>,
    pub placement_summary: String,
}

/// Analyzes all detected expedition remnant cards, flags any BD immunity/brick as `FORBIDDEN`,
/// and ranks safe remnants `#1, #2, #3...` by cumulative early-detonation sequence multiplier!
pub fn analyze_expedition_board(req: &ExpeditionBoardRequest) -> ExpeditionBoardPlan {
    let catalog = expedition_remnant_catalog();
    let avoid_set: HashSet<String> = req
        .bd_avoid_tags
        .iter()
        .map(|s| s.trim().to_ascii_lowercase())
        .collect();

    let mut raw_decisions: Vec<RankedRemnantDecision> = Vec::with_capacity(req.remnants.len());

    for card in &req.remnants {
        let joined_lower = card.lines.join(" | ").to_ascii_lowercase();
        let mut loot_mods: Vec<String> = Vec::new();
        let mut danger_mods: Vec<String> = Vec::new();
        let mut forbidden_reasons: Vec<String> = Vec::new();
        let mut loot_score = 0.0f64;
        let mut danger_penalty = 0.0f64;

        for def in &catalog {
            let hit = def
                .match_patterns
                .iter()
                .any(|pat| joined_lower.contains(&pat.to_ascii_lowercase()));
            if !hit {
                continue;
            }
            match def.category {
                RemnantModCategory::Immunity | RemnantModCategory::MechanicBrick => {
                    danger_mods.push(def.name_zh.clone());
                    if avoid_set.contains(&def.bd_tag.to_ascii_lowercase()) {
                        forbidden_reasons.push(def.name_zh.clone());
                    } else {
                        danger_penalty += def.danger_penalty * 0.25;
                    }
                }
                RemnantModCategory::Danger => {
                    danger_mods.push(def.name_zh.clone());
                    if avoid_set.contains(&def.bd_tag.to_ascii_lowercase()) {
                        forbidden_reasons.push(def.name_zh.clone());
                    } else {
                        let mult = if req.priority_mode == ExpeditionPriorityMode::SafeClear {
                            0.85
                        } else {
                            0.35
                        };
                        danger_penalty += def.danger_penalty * mult;
                    }
                }
                RemnantModCategory::LootMultiplier => {
                    loot_mods.push(def.name_zh.clone());
                    let mut w = def.sequence_weight;
                    if req.priority_mode == ExpeditionPriorityMode::LogbookHunt
                        && (def.id == "logbook_drop" || def.id == "runic_double")
                    {
                        w *= 1.35;
                    }
                    loot_score += w;
                }
            }
        }

        // Synergy bonus when a single remnant combines multiple multiplicative loot mods (e.g., chest_quantity + runic_double)!
        if loot_mods.len() >= 2 {
            loot_score *= 1.0 + 0.20 * (loot_mods.len() as f64 - 1.0);
        }

        if !forbidden_reasons.is_empty() {
            let reason = format!("⛔ 避雷: {}", forbidden_reasons.join(" + "));
            raw_decisions.push(RankedRemnantDecision {
                card_id: card.id.clone(),
                x: card.x,
                y: card.y,
                w: card.w,
                h: card.h,
                status: RemnantStatus::Forbidden,
                rank: None,
                cumulative_score: -999.0,
                matched_loot_mods: loot_mods,
                matched_danger_mods: danger_mods,
                badge_text: reason.clone(),
                tactical_reason: format!(
                    "{} — 会直接导致当前 BD 刮痧/暴毙，严禁纳入爆破范围！",
                    reason
                ),
            });
        } else {
            let net_score = (loot_score - danger_penalty).max(0.0);
            let status = if danger_penalty >= 25.0 {
                RemnantStatus::Caution
            } else {
                RemnantStatus::Recommended
            };
            let reason = if !loot_mods.is_empty() {
                format!(
                    "高倍乘区 [{}]（早炸可放大后续全部宝箱与符文怪）",
                    loot_mods.join(" + ")
                )
            } else {
                "普通增益遗物，顺路纳入爆破即可".to_string()
            };
            raw_decisions.push(RankedRemnantDecision {
                card_id: card.id.clone(),
                x: card.x,
                y: card.y,
                w: card.w,
                h: card.h,
                status,
                rank: None,
                cumulative_score: (net_score * 10.0).round() / 10.0,
                matched_loot_mods: loot_mods,
                matched_danger_mods: danger_mods,
                badge_text: String::new(),
                tactical_reason: reason,
            });
        }
    }

    // Rank safe remnants descending by cumulative_score (tie-break by card_id for determinism)
    let mut safe_indices: Vec<usize> = raw_decisions
        .iter()
        .enumerate()
        .filter(|(_, d)| d.status != RemnantStatus::Forbidden)
        .map(|(i, _)| i)
        .collect();
    safe_indices.sort_by(|&a, &b| {
        raw_decisions[b]
            .cumulative_score
            .partial_cmp(&raw_decisions[a].cumulative_score)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| raw_decisions[a].card_id.cmp(&raw_decisions[b].card_id))
    });

    let mut safe_detonation_order = Vec::new();
    for (pos, idx) in safe_indices.into_iter().enumerate() {
        let rank_num = pos + 1;
        let dec = &mut raw_decisions[idx];
        dec.rank = Some(rank_num);
        dec.badge_text = if dec.status == RemnantStatus::Caution {
            format!("#{} ⚠ 慎炸 ({:.0}分)", rank_num, dec.cumulative_score)
        } else {
            format!("#{} ★ 优先爆破 ({:.0}分)", rank_num, dec.cumulative_score)
        };
        safe_detonation_order.push(dec.card_id.clone());
    }

    let forbidden_card_ids: Vec<String> = raw_decisions
        .iter()
        .filter(|d| d.status == RemnantStatus::Forbidden)
        .map(|d| d.card_id.clone())
        .collect();

    let placement_summary = if safe_detonation_order.is_empty() {
        "当前视野未发现安全高收益遗物，建议直接覆盖大骷髅符文怪与宝箱区。".to_string()
    } else {
        format!(
            "建议爆破链顺序：{}（共避雷 {} 个禁炸遗物）；前 2 枚炸药优先吃满高倍数量/双倍符文怪乘区，再向密集大骷髅与宝箱区延伸！",
            safe_detonation_order
                .iter()
                .enumerate()
                .map(|(i, id)| format!("#{}{}", i + 1, id))
                .collect::<Vec<_>>()
                .join(" → "),
            forbidden_card_ids.len()
        )
    };

    ExpeditionBoardPlan {
        decisions: raw_decisions,
        safe_detonation_order,
        forbidden_card_ids,
        placement_summary,
    }
}

// =========================================================================
// 4. 33-Rune Synergy & Sailing Logbook Advisor (`optimize_expedition_runes`)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RuneAdvisorRequest {
    /// Detected or selected rune keys or Chinese/English names (e.g., `["power", "opulent", "time"]` or `["强化", "掉宝", "升稀"]`).
    pub runes: Vec<String>,
    /// Optional sailing logbook dig-site count (e.g., `0..=6`).
    #[serde(default)]
    pub logbook_dig_sites: Option<u8>,
    /// Optional island WorldArea ID (e.g., `"ExpeditionLogBook_Heath"`).
    #[serde(default)]
    pub island_id: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RuneComboEvaluation {
    pub combo_name: String,
    pub grade: String, // "S" | "A" | "LETHAL_TRAP"
    pub matched_runes: Vec<String>,
    pub advice: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AldurSagaRecommendation {
    pub should_invest: bool,
    pub verdict: String,
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RuneAdvisorReport {
    pub resolved_runes: Vec<ExpeditionRuneDef>,
    pub priority_order: Vec<String>,
    pub synergy_combos: Vec<RuneComboEvaluation>,
    pub lethal_traps: Vec<RuneComboEvaluation>,
    pub overall_grade: String,
    pub aldur_saga_advice: Option<AldurSagaRecommendation>,
}

fn resolve_rune_token<'a>(tok: &str, catalog: &'a [ExpeditionRuneDef]) -> Option<&'a ExpeditionRuneDef> {
    let t = tok.trim();
    if t.is_empty() {
        return None;
    }
    let tl = t.to_ascii_lowercase();
    catalog.iter().find(|r| {
        r.key == tl
            || r.zh == t
            || r.tw == t
            || r.en.eq_ignore_ascii_case(t)
    })
}

/// Evaluates 33-Rune synergy combos (`强化+掉宝+升稀/词缀/重生/合怪` = S-tier),
/// flags lethal traps (`死爆+加速+破防`, `腐血+反诅`), ranks rune priority order,
/// and advises whether to invest `奥杜尔之传说` (`Aldur's Saga`) on a sailing logbook!
pub fn optimize_expedition_runes(req: &RuneAdvisorRequest) -> RuneAdvisorReport {
    let catalog = expedition_33_runes_catalog();
    let mut seen_keys: HashSet<String> = HashSet::new();
    let mut resolved: Vec<ExpeditionRuneDef> = Vec::new();
    for tok in &req.runes {
        if let Some(def) = resolve_rune_token(tok, &catalog) {
            if seen_keys.insert(def.key.clone()) {
                resolved.push(def.clone());
            }
        }
    }

    let has = |k: &str| seen_keys.contains(k);
    let mut synergy_combos: Vec<RuneComboEvaluation> = Vec::new();
    let mut lethal_traps: Vec<RuneComboEvaluation> = Vec::new();

    // S-Tier Loot Synergy: `强化(power) + 掉宝(opulent) + (升稀(time) / 词缀(bond) / 重生(rebirth) / 合怪(death))`
    let core_multipliers: Vec<(&str, &str)> = [
        ("time", "升稀"),
        ("bond", "词缀"),
        ("rebirth", "重生"),
        ("death", "合怪"),
    ]
    .into_iter()
    .filter(|(k, _)| has(k))
    .collect();

    if has("power") && has("opulent") && !core_multipliers.is_empty() {
        let mut matched = vec!["强化".to_string(), "掉宝".to_string()];
        for (_, zh) in &core_multipliers {
            matched.push((*zh).to_string());
        }
        synergy_combos.push(RuneComboEvaluation {
            combo_name: "S级满油爆装神组合（强化 + 掉宝 + 核心倍增）".into(),
            grade: "S".into(),
            matched_runes: matched,
            advice: "顶级掉宝黄金组合！强烈建议优先点亮「强化」放首爆位，再连「掉宝」与「升稀/词缀/重生/合怪」，最大化神圣与暗金爆率！".into(),
        });
    } else if has("power") && (has("opulent") || !core_multipliers.is_empty()) {
        let mut matched = vec!["强化".to_string()];
        if has("opulent") {
            matched.push("掉宝".into());
        }
        for (_, zh) in &core_multipliers {
            matched.push((*zh).to_string());
        }
        synergy_combos.push(RuneComboEvaluation {
            combo_name: "A级高收益增幅组合（强化联动）".into(),
            grade: "A".into(),
            matched_runes: matched,
            advice: "「强化」已联动掉宝/倍增符文，推荐优先连锁触发！".into(),
        });
    }

    if has("wisdom") && (has("rebirth") || has("oath")) {
        synergy_combos.push(RuneComboEvaluation {
            combo_name: "A级冲级刷经验组合（经验 + 重生/召友）".into(),
            grade: "A".into(),
            matched_runes: vec!["经验".into(), if has("rebirth") { "重生".into() } else { "召友".into() }],
            advice: "双倍刷怪叠加经验增益，95→100级效率极高。".into(),
        });
    }

    // Lethal Trap #1: `死爆(celestial) + 加速(momentum) + 破防(cyclonic)`
    if has("celestial") && has("momentum") && has("cyclonic") {
        lethal_traps.push(RuneComboEvaluation {
            combo_name: "☠ 致命连环猝死陷阱（死爆 + 加速 + 破防）".into(),
            grade: "LETHAL_TRAP".into(),
            matched_runes: vec!["死爆".into(), "加速".into(), "破防".into()],
            advice: "加速冲脸 + 破甲曝晒 + 死亡三元素连爆，极易瞬秒满防角色！务必拆开或放弃其中至少 2 枚！".into(),
        });
    } else if has("celestial") && (has("momentum") || has("cyclonic")) {
        lethal_traps.push(RuneComboEvaluation {
            combo_name: "⚠ 高危爆发陷阱（死爆联动加速/破防）".into(),
            grade: "LETHAL_TRAP".into(),
            matched_runes: vec!["死爆".into(), if has("momentum") { "加速".into() } else { "破防".into() }],
            advice: "击杀瞬间务必位移拉开，防被连环元素死爆秒杀。".into(),
        });
    }

    // Lethal Trap #2: `腐血(bloodletting) + 反诅(vision)`
    if has("bloodletting") && has("vision") {
        lethal_traps.push(RuneComboEvaluation {
            combo_name: "☠ 续航崩溃陷阱（腐血 + 反诅）".into(),
            grade: "LETHAL_TRAP".into(),
            matched_runes: vec!["腐血".into(), "反诅".into()],
            advice: "禁偷取 + 腐化之血 + 反射诅咒/异常，攻击续航与自施法诅咒流极度危险！".into(),
        });
    }

    // Lethal Trap #3: `合怪(death) + 共血(life) + 结界(ward)`
    if has("death") && has("life") && has("ward") {
        lethal_traps.push(RuneComboEvaluation {
            combo_name: "⚠ 超级血牛不死怪陷阱（合怪 + 共血 + 结界）".into(),
            grade: "LETHAL_TRAP".into(),
            matched_runes: vec!["合怪".into(), "共血".into(), "结界".into()],
            advice: "怪物血量与护盾呈指数膨胀，非千万 DPS 毕业流派切勿三者同选！".into(),
        });
    }

    // Sort priority order: highest (loot_score - 0.5 * danger_score), Rare runes preferred slightly on tie
    let mut sorted = resolved.clone();
    sorted.sort_by(|a, b| {
        let sa = a.loot_score * 2 - a.danger_score;
        let sb = b.loot_score * 2 - b.danger_score;
        sb.cmp(&sa)
            .then_with(|| b.is_rare.cmp(&a.is_rare))
            .then_with(|| a.key.cmp(&b.key))
    });
    let priority_order: Vec<String> = sorted
        .iter()
        .map(|r| format!("{}({})", r.zh, r.key))
        .collect();

    let overall_grade = if synergy_combos.iter().any(|c| c.grade == "S") {
        "S".to_string()
    } else if !lethal_traps.is_empty() && synergy_combos.is_empty() {
        "DANGER".to_string()
    } else if !synergy_combos.is_empty() {
        "A".to_string()
    } else {
        "B".to_string()
    };

    // Sailing logbook `奥杜尔之传说` (`Aldur's Saga`) investment evaluation
    let aldur_saga_advice = if req.logbook_dig_sites.is_some() || req.island_id.is_some() {
        let digs = req.logbook_dig_sites.unwrap_or(0);
        let island = req.island_id.as_deref().unwrap_or("");
        let is_boss_island = island.contains("Boss");
        let is_s_island = island == "ExpeditionLogBook_Heath";
        let has_s_combo = overall_grade == "S";

        if is_boss_island {
            Some(AldurSagaRecommendation {
                should_invest: false,
                verdict: "❌ 严禁投入「奥杜尔之传说」".into(),
                reason: "BOSS 岛无大坑挖坟位，不吃奥杜尔强化词缀，投入会直接血亏！".into(),
            })
        } else if is_s_island || digs >= 4 || (digs >= 3 && has_s_combo) {
            Some(AldurSagaRecommendation {
                should_invest: true,
                verdict: "✅ 强烈推荐投入「奥杜尔之传说」".into(),
                reason: format!(
                    "当前海岛挖坟坑位充足（{} 坑{}），配合核心掉宝符文投入奥杜尔之传说可大幅放大净收益！",
                    digs,
                    if is_s_island { " + S级天陨荒原必掉加成" } else { "" }
                ),
            })
        } else {
            Some(AldurSagaRecommendation {
                should_invest: false,
                verdict: "⚠ 建议普通直刷，留着奥杜尔给 4+ 坑好岛".into(),
                reason: format!(
                    "当前仅 {} 个挖坟坑位且未凑齐 S 级符文组合，直接裸刷回本更稳。",
                    digs
                ),
            })
        }
    } else {
        None
    };

    RuneAdvisorReport {
        resolved_runes: resolved,
        priority_order,
        synergy_combos,
        lethal_traps,
        overall_grade,
        aldur_saga_advice,
    }
}

// =========================================================================
// 5. Win32 Screen Capture + Offline OCR Parser + Cloud Vision Payload Builder
// =========================================================================

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct ScreenRegion {
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
}

/// Captures the full primary monitor (or specified `ScreenRegion`) into PNG bytes using pure Rust Win32 GDI.
#[cfg(windows)]
pub fn capture_screen_png_bytes(region: Option<ScreenRegion>) -> Result<Vec<u8>, String> {
    use windows_sys::Win32::Graphics::Gdi::{
        BitBlt, CreateCompatibleBitmap, CreateCompatibleDC, DeleteDC, DeleteObject, GetDC,
        GetDIBits, ReleaseDC, SelectObject, BITMAPINFO, BITMAPINFOHEADER, BI_RGB, DIB_RGB_COLORS,
        SRCCOPY,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{GetSystemMetrics, SM_CXSCREEN, SM_CYSCREEN};

    let (x, y, w, h) = match region {
        Some(r) => (r.x, r.y, r.width.max(1) as i32, r.height.max(1) as i32),
        None => unsafe {
            (
                0,
                0,
                GetSystemMetrics(SM_CXSCREEN).max(1),
                GetSystemMetrics(SM_CYSCREEN).max(1),
            )
        },
    };

    unsafe {
        let hdc_screen = GetDC(std::ptr::null_mut());
        if hdc_screen.is_null() {
            return Err("Win32 GetDC failed".into());
        }
        let hdc_mem = CreateCompatibleDC(hdc_screen);
        let hbm = CreateCompatibleBitmap(hdc_screen, w, h);
        let old = SelectObject(hdc_mem, hbm);

        let blt_ok = BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, x, y, SRCCOPY);
        let mut bgra = vec![0u8; (w as usize) * (h as usize) * 4];
        let mut bmi = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: w,
                biHeight: -h, // top-down DIB
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB,
                biSizeImage: 0,
                biXPelsPerMeter: 0,
                biYPelsPerMeter: 0,
                biClrUsed: 0,
                biClrImportant: 0,
            },
            bmiColors: [std::mem::zeroed(); 1],
        };
        let rows = GetDIBits(
            hdc_mem,
            hbm,
            0,
            h as u32,
            bgra.as_mut_ptr() as *mut _,
            &mut bmi,
            DIB_RGB_COLORS,
        );

        SelectObject(hdc_mem, old);
        DeleteObject(hbm);
        DeleteDC(hdc_mem);
        ReleaseDC(std::ptr::null_mut(), hdc_screen);

        if blt_ok == 0 || rows == 0 {
            return Err("Win32 BitBlt / GetDIBits failed".into());
        }

        // Convert BGRA -> RGBA
        let mut rgba = Vec::with_capacity(bgra.len());
        for px in bgra.chunks_exact(4) {
            rgba.push(px[2]);
            rgba.push(px[1]);
            rgba.push(px[0]);
            rgba.push(255);
        }
        let img = RgbaImage::from_raw(w as u32, h as u32, rgba)
            .ok_or_else(|| "Failed creating RgbaImage from GDI buffer".to_string())?;
        let mut png_bytes = Vec::new();
        img.write_to(&mut Cursor::new(&mut png_bytes), ImageFormat::Png)
            .map_err(|e| format!("PNG encode failed: {}", e))?;
        Ok(png_bytes)
    }
}

#[cfg(not(windows))]
pub fn capture_screen_png_bytes(_region: Option<ScreenRegion>) -> Result<Vec<u8>, String> {
    Err("Win32 screen capture is only supported on Windows".into())
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParsedExpeditionOcr {
    pub remnant_cards: Vec<DetectedRemnantCard>,
    pub detected_rune_keys: Vec<String>,
}

/// Offline text/OCR parser splitting blank-line or `---` delimited remnant blocks + scanning for 33-Rune mentions.
pub fn parse_expedition_ocr_text(raw_text: &str) -> ParsedExpeditionOcr {
    let mut cards: Vec<DetectedRemnantCard> = Vec::new();
    let mut cur_lines: Vec<String> = Vec::new();
    let mut idx = 1usize;

    for raw_line in raw_text.lines() {
        let t = raw_line.trim();
        if t.is_empty() || t == "---" || t.starts_with("===") {
            if !cur_lines.is_empty() {
                cards.push(DetectedRemnantCard {
                    id: format!("R{}", idx),
                    x: (idx as i32) * 180,
                    y: 200,
                    w: 160,
                    h: 90,
                    lines: std::mem::take(&mut cur_lines),
                });
                idx += 1;
            }
            continue;
        }
        cur_lines.push(t.to_string());
    }
    if !cur_lines.is_empty() {
        cards.push(DetectedRemnantCard {
            id: format!("R{}", idx),
            x: (idx as i32) * 180,
            y: 200,
            w: 160,
            h: 90,
            lines: cur_lines,
        });
    }

    let low_all = raw_text.to_ascii_lowercase();
    let mut rune_keys: Vec<String> = Vec::new();
    for r in expedition_33_runes_catalog() {
        if raw_text.contains(&r.zh)
            || raw_text.contains(&r.tw)
            || low_all.contains(&r.en.to_ascii_lowercase())
        {
            rune_keys.push(r.key);
        }
    }

    ParsedExpeditionOcr {
        remnant_cards: cards,
        detected_rune_keys: rune_keys,
    }
}

/// Builds a ready-to-send OpenAI/Gemini-compatible cloud multimodal vision JSON payload for Expedition board analysis.
pub fn build_expedition_vision_payload(
    png_bytes: &[u8],
    bd_avoid_tags: &[String],
    model: &str,
) -> Value {
    let b64 = base64::engine::general_purpose::STANDARD.encode(png_bytes);
    let data_uri = format!("data:image/png;base64,{}", b64);
    let avoid_str = if bd_avoid_tags.is_empty() {
        "无指定".to_string()
    } else {
        bd_avoid_tags.join(", ")
    };

    let mut prompt_meta: HashMap<&str, String> = HashMap::new();
    prompt_meta.insert("bd_avoid_tags", avoid_str.clone());

    json!({
        "model": model,
        "temperature": 0.1,
        "response_format": { "type": "json_object" },
        "messages": [
            {
                "role": "system",
                "content": "You are PoE2 Lab 1.0 Expedition Tactical Vision Extractor. Extract all visible Expedition Remnant cards with bounding boxes (x,y,w,h) and verbatim modifier lines, plus any Expedition 2.0 rune names visible on screen. Return strict JSON: {\"remnants\":[{\"id\":\"R1\",\"x\":0,\"y\":0,\"w\":0,\"h\":0,\"lines\":[\"...\"]}],\"runes\":[\"power\",\"opulent\"]}."
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": format!("请识别截图中所有先祖秘藏遗物石碑词条与33符文名称。玩家BD避雷标签: {}", avoid_str)
                    },
                    {
                        "type": "image_url",
                        "image_url": { "url": data_uri }
                    }
                ]
            }
        ]
    })
}

// =========================================================================
// Unit Tests
// =========================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expedition_advisor_flags_lightning_immunity_forbidden_and_ranks_multipliers_first() {
        let req = ExpeditionBoardRequest {
            bd_avoid_tags: vec!["lightning".into(), "crit".into()],
            priority_mode: ExpeditionPriorityMode::MaxLoot,
            remnants: vec![
                DetectedRemnantCard {
                    id: "Card_Immune".into(),
                    x: 100,
                    y: 200,
                    w: 160,
                    h: 90,
                    lines: vec![
                        "怪物免疫闪电伤害".into(),
                        "挖掘宝箱掉落物品数量提高 40%".into(),
                    ],
                },
                DetectedRemnantCard {
                    id: "Card_FlatRarity".into(),
                    x: 320,
                    y: 200,
                    w: 160,
                    h: 90,
                    lines: vec!["怪物掉落物品稀有度提高 40%".into()],
                },
                DetectedRemnantCard {
                    id: "Card_JackpotCombo".into(),
                    x: 540,
                    y: 200,
                    w: 160,
                    h: 90,
                    lines: vec![
                        "挖掘宝箱掉落物品数量提高 35%".into(),
                        "符文怪物数量翻倍".into(),
                    ],
                },
            ],
        };

        let plan = analyze_expedition_board(&req);
        assert_eq!(plan.forbidden_card_ids, vec!["Card_Immune".to_string()]);
        assert_eq!(
            plan.safe_detonation_order,
            vec!["Card_JackpotCombo".to_string(), "Card_FlatRarity".to_string()]
        );

        let immune = plan.decisions.iter().find(|d| d.card_id == "Card_Immune").unwrap();
        assert_eq!(immune.status, RemnantStatus::Forbidden);
        assert!(immune.rank.is_none());
        assert!(immune.badge_text.contains("⛔ 避雷"));

        let top = plan.decisions.iter().find(|d| d.card_id == "Card_JackpotCombo").unwrap();
        assert_eq!(top.rank, Some(1));
        let second = plan.decisions.iter().find(|d| d.card_id == "Card_FlatRarity").unwrap();
        assert_eq!(second.rank, Some(2));
        assert!(top.cumulative_score > second.cumulative_score);
    }

    #[test]
    fn expedition_33_runes_ranks_s_tier_combo_and_flags_lethal_traps() {
        assert_eq!(expedition_33_runes_catalog().len(), 33);

        // S-tier combo: 强化 + 掉宝 + 升稀 + S-tier island logbook
        let rep = optimize_expedition_runes(&RuneAdvisorRequest {
            runes: vec!["强化".into(), "掉宝".into(), "升稀".into()],
            logbook_dig_sites: Some(5),
            island_id: Some("ExpeditionLogBook_Heath".into()),
        });
        assert_eq!(rep.overall_grade, "S");
        assert!(rep.synergy_combos.iter().any(|c| c.grade == "S"));
        assert!(rep.aldur_saga_advice.as_ref().unwrap().should_invest);

        // Lethal trap: 死爆 + 加速 + 破防 + BOSS island
        let trap_rep = optimize_expedition_runes(&RuneAdvisorRequest {
            runes: vec!["死爆".into(), "加速".into(), "破防".into(), "腐血".into(), "反诅".into()],
            logbook_dig_sites: Some(0),
            island_id: Some("ExpeditionSubArea_OlrothBoss".into()),
        });
        assert_eq!(trap_rep.lethal_traps.len(), 2);
        assert!(!trap_rep.aldur_saga_advice.as_ref().unwrap().should_invest);
    }

    #[test]
    fn ocr_parser_and_vision_payload_builder_work() {
        let ocr = parse_expedition_ocr_text(
            "怪物免疫闪电伤害\n符文怪物数量翻倍\n---\n强化 掉宝 升稀\n",
        );
        assert_eq!(ocr.remnant_cards.len(), 2);
        assert!(ocr.detected_rune_keys.contains(&"power".to_string()));
        assert!(ocr.detected_rune_keys.contains(&"opulent".to_string()));
        assert!(ocr.detected_rune_keys.contains(&"time".to_string()));

        let payload = build_expedition_vision_payload(b"\x89PNG\r\n\x1a\n", &["lightning".into()], "gemini-2.5-flash");
        assert_eq!(payload["model"], "gemini-2.5-flash");
        assert!(payload["messages"].as_array().unwrap().len() == 2);
    }
}
