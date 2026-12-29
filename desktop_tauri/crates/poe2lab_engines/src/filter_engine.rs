//! Pure Rust PoE2 1.0 Loot Filter Studio Engine.
//!
//! 100% PoE2 Lab original implementation with zero third-party attribution:
//! - 8 official PoE2 1.0 presets × 6 orthogonal visual themes (= 48 instant combos)
//! - Full per-tier (8 value tiers) RGBA / font size / box-size presets / 12 official minimap shapes /
//!   4 icon strategies / beam modes / 5 female voice packs (`CustomAlertSoundOptional` + `DisableDropSound`)
//! - Complete PoE2 1.0.0c syntax compiler, 70-class accurate linter, and full-trace drop simulator
//! - Zero-truncation third-party `.filter` / `.zip` importer, visual collapsible tree editor,
//!   4-way auto-upgrader, and CN `WeGameFilters\` trap detector & migrator.

use regex::Regex;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::io::{Cursor, Read};
use std::path::{Path, PathBuf};

mod imports;
pub use imports::{resolve_filter_path, FilterBundle};
mod migration;
pub use migration::migrate_cn_wegame_filters;
mod strategy;
pub use strategy::FilterStrategy;

// =========================================================================
// Constants: Official PoE2 1.0 Classes (70), Shapes (12), Colors (11), Voice Packs (5)
// =========================================================================

pub const OFFICIAL_ICON_SHAPES: [&str; 12] = [
    "Circle",
    "Diamond",
    "Hexagon",
    "Square",
    "Star",
    "Triangle",
    "Cross",
    "Moon",
    "Raindrop",
    "Kite",
    "Pentagon",
    "UpsideDownHouse",
];

pub const OFFICIAL_EFFECT_COLORS: [&str; 11] = [
    "Red", "Green", "Blue", "Brown", "White", "Yellow", "Cyan", "Grey", "Orange", "Pink", "Purple",
];

/// All 68 real PoE2 1.0.0c ItemClasses.datc64 classes (EN + CN pairs) for 100% accurate linting & simulation.
pub const OFFICIAL_POE2_CLASSES: [(&str, &str); 68] = [
    ("Amulets", "项链"),
    ("Atlas Upgrade Items", "异界升级物品"),
    ("Augment", "增幅器"),
    ("Belts", "腰带"),
    ("Body Armours", "护甲"),
    ("Boots", "鞋子"),
    ("Bows", "弓类"),
    ("Breachstones", "裂隙石"),
    ("Bucklers", "轻盾"),
    ("Charms", "咒符"),
    ("Claws", "爪类"),
    ("Coin", "硬币"),
    ("Crest Shields", "纹章盾"),
    ("Crossbows", "战弩"),
    ("Currency", "通货"),
    ("Daggers", "匕首"),
    ("Delve Socketable Currency", "地心探索：可镶嵌的通货"),
    ("Divination Cards", "命运卡"),
    ("Expedition Logbook", "先祖秘藏日志"),
    ("Expedition Logbooks", "先祖秘藏日志"),
    ("Fishing Rods", "钓鱼竿"),
    ("Flails", "连枷"),
    ("Foci", "法器"),
    ("Gloves", "手套"),
    ("Helmets", "头盔"),
    ("Incubators", "孕育石"),
    ("Instance Local Items", "副本限定物品"),
    ("Jewels", "珠宝"),
    ("Life Flasks", "生命药剂"),
    ("Mana Flasks", "魔力药剂"),
    ("Map Fragments", "地图碎片"),
    ("Misc Map Items", "裂隙之石"),
    ("Omen", "预兆"),
    ("One Hand Axes", "单手斧"),
    ("One Hand Maces", "单手锤"),
    ("One Hand Swords", "单手剑"),
    ("Pieces", "片段"),
    ("Pinnacle Keys", "巅峰钥匙"),
    ("Quarterstaves", "节杖"),
    ("Quest Items", "任务物品"),
    ("Quivers", "箭袋"),
    ("Relics", "遗物"),
    ("Rings", "戒指"),
    ("Sceptres", "权杖"),
    ("Skill Gems", "技能宝石"),
    ("Spears", "战矛"),
    ("Stackable Currency", "可堆叠通货"),
    ("Staves", "长杖"),
    ("Support Gems", "辅助宝石"),
    ("Tablet", "石板"),
    ("Talismans", "魔符"),
    ("Targes", "圆盾"),
    ("Tower Shields", "塔盾"),
    ("Transcendent Arm", "超凡之臂"),
    ("Transcendent Leg", "超凡之腿"),
    ("Traps", "陷阱"),
    ("Trial Coins", "试炼硬币"),
    ("Two Hand Axes", "双手斧"),
    ("Two Hand Maces", "双手锤"),
    ("Two Hand Swords", "双手剑"),
    ("Uncut Skill Gems", "未切割的技能宝石"),
    ("Uncut Spirit Gems", "未切割的精魂宝石"),
    ("Uncut Support Gems", "未切割的辅助宝石"),
    ("Vault Keys", "宝库钥匙"),
    ("Wands", "法杖"),
    ("Waystones", "引路石"),
    ("Wombgifts", "母胎赠礼"),
    ("Breachstone", "裂隙石"),
];

/// Valid PoE2 1.0.0c class aliases (legacy/substring-compatible official classes).
pub const EXTRA_POE2_1_0_CLASSES: [(&str, &str); 3] = [
    ("UncutReservationGem_OLD", "未切割的精魂宝石"),
    ("UncutSkillGem_OLD", "未切割的技能宝石"),
    ("UncutSupportGem_OLD", "未切割的辅助宝石"),
];

/// 56+ PoE2 1.0.0c new/updated BaseTypes (including Sanguar Oil/Resin/Thread, Forgemarks, Alloys, Bloodvials, Reliquary Keys, Wombgifts, Tablets).
pub const POE2_1_0_NEW_BASETYPES: [&str; 60] = [
    "Sanguar Oil",
    "Sanguar Resin",
    "Sanguar Thread",
    "Crimson Iron",
    "Sanguine Iron",
    "Sovereign Iron",
    "Scarlet Hide",
    "Incurable Hide",
    "Undying Hide",
    "Vermilion Gold",
    "Auric Gold",
    "Eternal Gold",
    "Raw Bloodstone",
    "Bloodvial of Komaki",
    "Bloodvial of Eldra",
    "Bloodvial of Rithva",
    "Bloodvial of Sevira",
    "Bloodstone of Sevira",
    "Verisium",
    "Exceptional Verisium",
    "Corrupted Verisium",
    "Liquid Verisium",
    "Mutated Verisium",
    "Founders Verisium",
    "Runic Alloy",
    "Adaptive Alloy",
    "Protective Alloy",
    "Expansive Alloy",
    "Swift Alloy",
    "Cyclonic Alloy",
    "Prismatic Alloy",
    "Mystic Alloy",
    "Sovereign Alloy",
    "Celestial Alloy",
    "Transcendent Alloy",
    "The Runebinder's Alloy",
    "The Runefather's Alloy",
    "Starlit Ore",
    "Warding Starlit Ore",
    "Veridical Starlit Ore",
    "Revered Starlit Ore",
    "Venerable Starlit Ore",
    "Aldur's Saga",
    "Aldur's Legacy",
    "Medved's Saga",
    "Olroth's Saga",
    "Vorana's Saga",
    "Uhtred's Saga",
    "Medved's Crest of the Circle",
    "Vorana's Crest of the Scythe",
    "Uhtred's Crest of the Chalice",
    "Olroth's Crest of the Sun",
    "Origin Spark",
    "Origin Cradle",
    "Origin Core",
    "Sevira's First Signet",
    "Sevira's Second Signet",
    "Sevira's Third Signet",
    "Abyss Tablet",
    "Breachlord Sac",
];

/// Renamed 1.0.0c BaseTypes: old -> new.
pub const RENAMED_1_0_BASETYPES: [(&str, &str); 3] = [
    ("Crimson Oil", "Sanguar Oil"),
    ("Crimson Resin", "Sanguar Resin"),
    ("Crimson Thread", "Sanguar Thread"),
];

pub const POE1_OBSOLETE_KEYWORDS: [(&str, &str); 8] = [
    ("LinkedSockets", "PoE2 已移除连孔机制，请改用 Sockets"),
    ("SocketGroup", "PoE2 无颜色连孔机制，请改用 Sockets"),
    ("ShaperItem", "PoE1 塑界者势力已移除，请删除此条件"),
    ("ElderItem", "PoE1 裂界者势力已移除，请删除此条件"),
    ("HasInfluence", "PoE2 1.0 暂不支持 PoE1 势力语法，请删除"),
    ("MapTier", "PoE2 已更名为引路石阶位，请改用 WaystoneTier"),
    ("SynthesisedItem", "PoE1 追忆机制已移除，请删除此条件"),
    ("Replica", "PoE1 仿品机制已移除，请删除此条件"),
];

// =========================================================================
// Public Types: Presets, Themes, Tiers, Voice Packs, Appearance Config
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FilterPresetId {
    Campaign,
    EarlyMaps,
    MidMaps,
    #[serde(alias = "default")]
    SpeedFarm,
    #[serde(rename = "endgame_mf_5e", alias = "endgame_mf5e")]
    EndgameMf5e,
    #[serde(rename = "uber_divine_10e", alias = "uber_divine10e")]
    UberDivine10e,
    CraftBases,
    LeagueMechanic,
}

impl FilterPresetId {
    pub fn all() -> &'static [FilterPresetId] {
        &[
            Self::Campaign,
            Self::EarlyMaps,
            Self::MidMaps,
            Self::SpeedFarm,
            Self::EndgameMf5e,
            Self::UberDivine10e,
            Self::CraftBases,
            Self::LeagueMechanic,
        ]
    }

    pub fn id_str(self) -> &'static str {
        match self {
            Self::Campaign => "campaign",
            Self::EarlyMaps => "early_maps",
            Self::MidMaps => "mid_maps",
            Self::SpeedFarm => "speed_farm",
            Self::EndgameMf5e => "endgame_mf_5e",
            Self::UberDivine10e => "uber_divine_10e",
            Self::CraftBases => "craft_bases",
            Self::LeagueMechanic => "league_mechanic",
        }
    }

    pub fn display_name(self) -> &'static str {
        match self {
            Self::Campaign => "1档 · 剧情开荒 Lv1-65",
            Self::EarlyMaps => "2档 · 异界起步 T1-T9",
            Self::MidMaps => "3档 · 异界进阶 T10-T15",
            Self::SpeedFarm => "4档 · 高效速刷 iLvl 80-81",
            Self::EndgameMf5e => "5档 · 终极打宝 iLvl 82+ · 屏蔽<5E",
            Self::UberDivine10e => "6档 · 极速神圣 满油清屏 · 屏蔽<10E",
            Self::CraftBases => "专精A · 做装白胚淘金版",
            Self::LeagueMechanic => "专精B · 裂隙/迷雾/炸坟专精版",
        }
    }

    pub fn description(self) -> &'static str {
        match self {
            Self::Campaign => "剧情全开荒友好，保留所有实用药剂、过渡装备、低阶通货与未切割宝石，零误藏。",
            Self::EarlyMaps => "异界起步 T1-T9，逐步收敛白蓝垃圾装，高亮所有引路石、先驱碑牌与基础做装通货。",
            Self::MidMaps => "T10-T15 刷图进阶，分流高阶未鉴定蓝黄装（UnidentifiedItemTier），过滤低级底材。",
            Self::SpeedFarm => "高效速刷 iLvl 80-81，小额通货启用 StackSize 堆叠门限，屏蔽低价值散落白蓝装。",
            Self::EndgameMf5e => "终极打宝 iLvl 82+，依据实时汇率动态过滤 <5E 通货与低阶底材，聚焦高回报产出。",
            Self::UberDivine10e => "满油高速清屏，依据实时汇率动态屏蔽 <10E 掉落，只留神圣/魔镜/高阶未鉴/顶级底材与巅峰碎片。",
            Self::CraftBases => "做装淘金专精：高亮 iLvl 81-82 顶级白蓝底材、分裂装、精髓、熔炉印记、预兆与优质品质装备。",
            Self::LeagueMechanic => "赛季玩法专精：全力高亮催化剂、母胎赠礼、先祖秘藏日志、先驱碑牌、雕像与裂隙/迷雾碎片。",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FilterPresetMeta {
    pub id: FilterPresetId,
    pub slug: String,
    pub name: String,
    pub description: String,
    pub min_exalted_cutoff: f64,
    pub recommended_ilvl: u16,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FilterThemeId {
    #[serde(alias = "sanctum_gold")]
    ObsidianGold,
    NeonLoot,
    MorandiEye,
    EmeraldMinimal,
    SakuraPastel,
    ColorblindHighContrast,
}

impl FilterThemeId {
    pub fn all() -> &'static [FilterThemeId] {
        &[
            Self::ObsidianGold,
            Self::NeonLoot,
            Self::MorandiEye,
            Self::EmeraldMinimal,
            Self::SakuraPastel,
            Self::ColorblindHighContrast,
        ]
    }

    pub fn id_str(self) -> &'static str {
        match self {
            Self::ObsidianGold => "obsidian_gold",
            Self::NeonLoot => "neon_loot",
            Self::MorandiEye => "morandi_eye",
            Self::EmeraldMinimal => "emerald_minimal",
            Self::SakuraPastel => "sakura_pastel",
            Self::ColorblindHighContrast => "colorblind_high_contrast",
        }
    }

    pub fn display_name(self) -> &'static str {
        match self {
            Self::ObsidianGold => "经典暗黑鎏金",
            Self::NeonLoot => "高对比霓虹打宝",
            Self::MorandiEye => "莫兰迪护眼低饱和",
            Self::EmeraldMinimal => "翡翠暗影极简",
            Self::SakuraPastel => "樱粉糖果清新",
            Self::ColorblindHighContrast => "高反差色弱/长辈友好",
        }
    }

    pub fn description(self) -> &'static str {
        match self {
            Self::ObsidianGold => "深黑玄曜底色搭配鎏金红白高阶分层，贴合 PoE2 原生暗黑美学。",
            Self::NeonLoot => "赛博电光青/品红/烈橙高饱和霓虹，暗场爆装一眼锁死。",
            Self::MorandiEye => "莫兰迪低饱和护眼雾面配色，长时间刷图不刺眼。",
            Self::EmeraldMinimal => "翡翠绿与幽影黑极简体系，清爽克制不遮视野。",
            Self::SakuraPastel => "柔和樱花粉/薰衣草/奶油蓝糖果清新配色，高辨识又治愈。",
            Self::ColorblindHighContrast => "蓝/黄/白/紫安全色盲友好配色（杜绝红绿混淆）+ 默认加大高辨识字框！",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FilterThemeMeta {
    pub id: FilterThemeId,
    pub slug: String,
    pub name: String,
    pub description: String,
    pub default_box_size: BoxSizePreset,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FilterTierId {
    T0MirrorDivine,
    T1HighDiv,
    T2Chaos,
    T3Exalt,
    Unique,
    ExceptionalCraft,
    MapsTablets,
    LowMisc,
}

impl FilterTierId {
    pub fn all() -> &'static [FilterTierId] {
        &[
            Self::T0MirrorDivine,
            Self::T1HighDiv,
            Self::T2Chaos,
            Self::T3Exalt,
            Self::Unique,
            Self::ExceptionalCraft,
            Self::MapsTablets,
            Self::LowMisc,
        ]
    }

    pub fn key(self) -> &'static str {
        match self {
            Self::T0MirrorDivine => "t0_mirror_divine",
            Self::T1HighDiv => "t1_high_div",
            Self::T2Chaos => "t2_chaos",
            Self::T3Exalt => "t3_exalt",
            Self::Unique => "unique",
            Self::ExceptionalCraft => "exceptional_craft",
            Self::MapsTablets => "maps_tablets",
            Self::LowMisc => "low_misc",
        }
    }

    pub fn is_jackpot(self) -> bool {
        matches!(self, Self::T0MirrorDivine | Self::T1HighDiv)
    }

    pub fn is_mid_or_high(self) -> bool {
        !matches!(self, Self::LowMisc)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BoxSizePreset {
    Compact,
    Standard,
    ComfortLarge,
    ElderXl,
}

impl Default for BoxSizePreset {
    fn default() -> Self {
        Self::Standard
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum IconStrategy {
    All,
    MidHigh,
    JackpotOnly,
    None,
}

impl Default for IconStrategy {
    fn default() -> Self {
        Self::All
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VoicePackMeta {
    pub id: String,
    pub name: String,
    pub style_desc: String,
    pub files: BTreeMap<String, String>,
}

// The IDs in the shipped catalogue are the allow-list. Neither a custom filter
// nor a writable copy of the manifest should be able to supply a file path.
pub fn bundled_voice_manifest() -> &'static serde_json::Value {
    static MANIFEST: std::sync::OnceLock<serde_json::Value> = std::sync::OnceLock::new();
    MANIFEST.get_or_init(|| {
        serde_json::from_str(include_str!("../../../src-tauri/resources/voice_packs/voice_packs_manifest.json"))
            .expect("invalid bundled voice catalogue")
    })
}

pub fn voice_cue_filename(id: &str) -> Option<&'static str> {
    let filename = bundled_voice_manifest().get("cues")?.get(id)?.get("file")?.as_str()?;
    (id.starts_with("poe2lab_") && id.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_')
        && filename.strip_suffix(".mp3") == Some(id)).then_some(filename)
}

pub fn is_voice_pack(id: &str) -> bool {
    bundled_voice_manifest()["packs"].as_array().is_some_and(|packs| {
        packs.iter().any(|pack| pack["id"].as_str() == Some(id))
    })
}

/// Validates a sanitized user-imported custom sound filename (`<slug>.<mp3|wav|ogg>`).
/// Strictly forbids path separators, traversal, spaces, quotes, and non-ASCII bytes.
pub fn is_valid_custom_sound_filename(name: &str) -> bool {
    if name.len() < 5 || name.len() > 68 {
        return false;
    }
    let Some((stem, ext)) = name.rsplit_once('.') else {
        return false;
    };
    if !matches!(ext, "mp3" | "wav" | "ogg") {
        return false;
    }
    if stem.is_empty() || stem.len() > 64 {
        return false;
    }
    let bytes = stem.as_bytes();
    bytes[0].is_ascii_alphanumeric()
        && bytes
            .iter()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || *b == b'_' || *b == b'-')
}

pub fn custom_sound_choice_filename(choice: &str) -> Option<&str> {
    let fname = choice.strip_prefix("custom:")?;
    is_valid_custom_sound_filename(fname).then_some(fname)
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TierSound {
    Silent,
    Builtin(u8),
    Voice(String),
    Custom(String),
}

pub fn list_voice_packs() -> Vec<VoicePackMeta> {
    let packs = [
        ("xinglan_sweet", "星岚 · 甜美系女声", "元气清甜播报，出神圣/魔镜超有仪式感"),
        ("feiyue_mature", "绯月 · 御姐知性女声", "冷静利落御姐声线，高强度速刷不吵耳"),
        ("shuangyu_anchor", "霜羽 · 专业主播女声", "咬字清晰播音腔，中英品名播报极准"),
        ("nuomi_cute", "糯米 · 萌系软糖女声", "软萌欢快提示音，掉落惊喜感拉满"),
        ("beibei_dongbei", "贝贝 · 东北幽默女声", "爽朗接地气东北腔，出货直接喊你捡钱"),
    ];
    packs
        .into_iter()
        .map(|(id, name, desc)| {
            let mut files = BTreeMap::new();
            for tier in FilterTierId::all() {
                if matches!(tier, FilterTierId::LowMisc) {
                    continue;
                }
                let short = match tier {
                    FilterTierId::T0MirrorDivine => "t0",
                    FilterTierId::T1HighDiv => "t1",
                    FilterTierId::T2Chaos => "t2",
                    FilterTierId::T3Exalt => "t3",
                    FilterTierId::Unique => "unique",
                    FilterTierId::ExceptionalCraft => "craft",
                    FilterTierId::MapsTablets => "map",
                    FilterTierId::LowMisc => "low",
                };
                files.insert(
                    tier.key().to_string(),
                    format!("poe2lab_v_{}_{}.wav", id, short),
                );
            }
            VoicePackMeta {
                id: id.to_string(),
                name: name.to_string(),
                style_desc: desc.to_string(),
                files,
            }
        })
        .collect()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TierAppearance {
    pub text_color: [u8; 4],
    pub border_color: [u8; 4],
    pub bg_color: [u8; 4],
    pub font_size: u8,
    pub icon_enabled: bool,
    /// Official PoE2 minimap icon sizes: 0 (Large), 1 (Medium), 2 (Small).
    pub icon_size: u8,
    pub icon_color: String,
    pub icon_shape: String,
    /// `"permanent"`, `"temp"`, or `"none"`.
    pub beam_mode: String,
    pub beam_color: String,
    /// Built-in PoE2 alert sound ID (1..=16) used when no voice pack is bound.
    pub builtin_sound_id: Option<u8>,
    /// Empty or "auto", "none", "builtin", or one bundled cue ID (not a filename).
    #[serde(default)]
    pub sound_choice: String,
    /// An empty value follows the global voice. A pinned tier may use any
    /// registered pack for both automatic cues and a hand-selected phrase.
    #[serde(default)]
    pub sound_pack: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FilterAppearanceConfig {
    pub theme: FilterThemeId,
    pub box_size_preset: BoxSizePreset,
    pub font_size_offset: i8,
    pub font_size_min_floor: u8,
    pub jackpot_boost: i8,
    pub icon_strategy: IconStrategy,
    /// Empty string or `"builtin"` uses PoE2 built-in sounds; otherwise one of the 5 PoE2 Lab voice packs.
    pub voice_pack_id: String,
    pub sound_volume: u16,
    #[serde(default)]
    pub strategy: FilterStrategy,
    /// Permit substring matches on price-tagged drops in positive rules.
    pub compat_price_patch: bool,
    pub tiers: BTreeMap<String, TierAppearance>,
}

impl FilterAppearanceConfig {
    pub fn from_theme(theme: FilterThemeId) -> Self {
        let box_size_preset = if theme == FilterThemeId::ColorblindHighContrast {
            BoxSizePreset::ComfortLarge
        } else {
            BoxSizePreset::Standard
        };
        let (pack, volume) = match theme {
            FilterThemeId::ObsidianGold => ("xinglan_sweet", 260),
            FilterThemeId::NeonLoot => ("beibei_dongbei", 285),
            FilterThemeId::MorandiEye => ("feiyue_mature", 195),
            FilterThemeId::EmeraldMinimal => ("shuangyu_anchor", 215),
            FilterThemeId::SakuraPastel => ("nuomi_cute", 240),
            FilterThemeId::ColorblindHighContrast => ("builtin", 300),
        };
        Self {
            theme,
            box_size_preset,
            font_size_offset: 0,
            font_size_min_floor: if theme == FilterThemeId::ColorblindHighContrast { 32 } else { 24 },
            jackpot_boost: 0,
            icon_strategy: IconStrategy::All,
            voice_pack_id: pack.to_string(),
            sound_volume: volume,
            strategy: FilterStrategy::default(),
            compat_price_patch: true,
            tiers: default_tiers_for_theme(theme),
        }
    }

    /// Computes final clamped font size (`18..=45`) for a tier. Strictly NEVER enlarges `Hide` blocks!
    pub fn effective_font_size(&self, tier: FilterTierId, is_hide: bool) -> u8 {
        let base = self
            .tiers
            .get(tier.key())
            .map(|t| t.font_size)
            .unwrap_or(32);
        if is_hide {
            return base.min(24).max(18);
        }
        let preset_delta: i16 = match self.box_size_preset {
            BoxSizePreset::Compact => -4,
            BoxSizePreset::Standard => 0,
            BoxSizePreset::ComfortLarge => 4,
            BoxSizePreset::ElderXl => 10,
        };
        let jackpot_delta: i16 = if tier.is_jackpot() {
            self.jackpot_boost as i16
        } else {
            0
        };
        let mut sz = base as i16 + preset_delta + self.font_size_offset as i16 + jackpot_delta;
        if self.box_size_preset == BoxSizePreset::ElderXl {
            sz = sz.max(42);
        }
        let floor = self.font_size_min_floor.clamp(18, 45) as i16;
        sz = sz.max(floor).clamp(18, 45);
        sz as u8
    }

    pub fn effective_icon(&self, tier: FilterTierId) -> Option<(u8, String, String)> {
        let spec = self.tiers.get(tier.key())?;
        if !spec.icon_enabled {
            return None;
        }
        let allowed = match self.icon_strategy {
            IconStrategy::All => true,
            IconStrategy::MidHigh => tier.is_mid_or_high(),
            IconStrategy::JackpotOnly => tier.is_jackpot(),
            IconStrategy::None => false,
        };
        if !allowed {
            return None;
        }
        let size = spec.icon_size.min(2);
        let color = normalize_effect_color(&spec.icon_color);
        let shape = normalize_icon_shape(&spec.icon_shape);
        Some((size, color, shape))
    }

    pub fn effective_beam(&self, tier: FilterTierId) -> Option<(String, bool)> {
        let spec = self.tiers.get(tier.key())?;
        match spec.beam_mode.to_ascii_lowercase().as_str() {
            "permanent" | "perm" => Some((normalize_effect_color(&spec.beam_color), false)),
            "temp" | "temporary" => Some((normalize_effect_color(&spec.beam_color), true)),
            _ => None,
        }
    }

    pub fn validate_audio(&self) -> Result<(), String> {
        let vp = self.voice_pack_id.trim();
        if !matches!(vp, "" | "none" | "builtin") && !is_voice_pack(vp) {
            return Err("请选择已有的语音包".into());
        }
        for spec in self.tiers.values() {
            if !spec.sound_pack.is_empty() && !is_voice_pack(&spec.sound_pack) {
                return Err("档位音色不在本地语音目录中，请重新选择".into());
            }
            let choice = spec.sound_choice.as_str();
            if !matches!(choice, "" | "auto" | "none" | "builtin")
                && voice_cue_filename(choice).is_none()
                && custom_sound_choice_filename(choice).is_none()
            {
                return Err("档位语句不在本地语音或自定义音效目录中，请重新选择".into());
            }
        }
        Ok(())
    }

    pub fn voice_pack_for_tier(&self, tier: FilterTierId) -> &str {
        let global = self.voice_pack_id.trim();
        if !is_voice_pack(global) {
            return global;
        }
        self.tiers.get(tier.key()).map(|spec| spec.sound_pack.as_str())
            .filter(|id| !id.is_empty()).unwrap_or(global)
    }

    pub fn effective_sound(&self, tier: FilterTierId) -> TierSound {
        let vp = self.voice_pack_for_tier(tier);
        let fallback;
        let spec = match self.tiers.get(tier.key()) {
            Some(spec) => spec,
            None => {
                fallback = default_tiers_for_theme(self.theme);
                &fallback[tier.key()]
            }
        };
        let choice = spec.sound_choice.as_str();
        if self.sound_volume == 0 || vp == "none" || choice == "none" {
            return TierSound::Silent;
        }
        if let Some(fname) = custom_sound_choice_filename(choice) {
            return TierSound::Custom(format!("PoE2Lab_Custom/{fname}"));
        }
        let builtin = || spec.builtin_sound_id.map(|id| TierSound::Builtin(id.clamp(1, 16)))
            .unwrap_or(TierSound::Silent);
        if matches!(vp, "" | "builtin") || choice == "builtin" {
            return builtin();
        }
        if !is_voice_pack(vp) {
            return TierSound::Silent;
        }
        if !matches!(choice, "" | "auto") {
            return voice_cue_filename(choice)
                .map(|file| TierSound::Voice(file.to_string()))
                .unwrap_or(TierSound::Silent);
        }
        static PACKS: std::sync::OnceLock<Vec<VoicePackMeta>> = std::sync::OnceLock::new();
        PACKS.get_or_init(list_voice_packs).iter().find(|p| p.id == vp)
            .and_then(|p| p.files.get(tier.key())).cloned()
            .map(TierSound::Voice).unwrap_or_else(builtin)
    }

    pub fn effective_voice_file(&self, tier: FilterTierId) -> Option<String> {
        match self.effective_sound(tier) {
            TierSound::Voice(file) => Some(file),
            _ => None,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketRates {
    pub divine_to_exalted: f64,
    pub divine_to_chaos: f64,
    /// Optional per-item price overrides in Exalted Orbs (EN BaseType -> Exalted value).
    #[serde(default)]
    pub item_exalted_prices: HashMap<String, f64>,
}

impl Default for MarketRates {
    fn default() -> Self {
        Self {
            divine_to_exalted: 180.0,
            divine_to_chaos: 60.0,
            item_exalted_prices: HashMap::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FilterCompileRequest {
    pub preset: FilterPresetId,
    pub appearance: FilterAppearanceConfig,
    #[serde(default)]
    pub rates: MarketRates,
    #[serde(default)]
    pub custom_rules: Vec<CustomFilterRule>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CustomFilterRule {
    pub id: String,
    pub title: String,
    pub action: String, // "Show" | "Hide" | "Minimal"
    pub tier: FilterTierId,
    #[serde(default)]
    pub classes: Vec<String>,
    #[serde(default)]
    pub base_types: Vec<String>,
    #[serde(default)]
    pub min_ilvl: Option<u16>,
    #[serde(default)]
    pub min_unid_tier: Option<u8>,
    #[serde(default)]
    pub rarity: Option<String>,
    #[serde(default)]
    pub continue_cascade: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledFilterResult {
    pub preset: FilterPresetId,
    pub theme: FilterThemeId,
    pub filter_text: String,
    pub rule_count: usize,
    pub required_voice_files: Vec<String>,
    pub dynamic_cutoff_exalted: f64,
}

pub fn list_filter_presets() -> Vec<FilterPresetMeta> {
    FilterPresetId::all()
        .iter()
        .map(|&id| {
            let (cutoff, ilvl) = match id {
                FilterPresetId::Campaign => (0.0, 1),
                FilterPresetId::EarlyMaps => (0.2, 65),
                FilterPresetId::MidMaps => (1.0, 75),
                FilterPresetId::SpeedFarm => (2.0, 80),
                FilterPresetId::EndgameMf5e => (5.0, 82),
                FilterPresetId::UberDivine10e => (10.0, 82),
                FilterPresetId::CraftBases => (2.0, 81),
                FilterPresetId::LeagueMechanic => (1.5, 78),
            };
            FilterPresetMeta {
                id,
                slug: id.id_str().to_string(),
                name: id.display_name().to_string(),
                description: id.description().to_string(),
                min_exalted_cutoff: cutoff,
                recommended_ilvl: ilvl,
            }
        })
        .collect()
}

pub fn list_filter_themes() -> Vec<FilterThemeMeta> {
    FilterThemeId::all()
        .iter()
        .map(|&id| FilterThemeMeta {
            id,
            slug: id.id_str().to_string(),
            name: id.display_name().to_string(),
            description: id.description().to_string(),
            default_box_size: if id == FilterThemeId::ColorblindHighContrast {
                BoxSizePreset::ComfortLarge
            } else {
                BoxSizePreset::Standard
            },
        })
        .collect()
}

fn mk_tier(
    text: [u8; 4],
    border: [u8; 4],
    bg: [u8; 4],
    font_size: u8,
    icon: Option<(u8, &str, &str)>,
    beam: Option<(&str, &str)>,
    sound: Option<u8>,
) -> TierAppearance {
    let (icon_enabled, icon_size, icon_color, icon_shape) = match icon {
        Some((sz, col, shp)) => (true, sz, col.to_string(), shp.to_string()),
        None => (false, 2, "White".to_string(), "Circle".to_string()),
    };
    let (beam_mode, beam_color) = match beam {
        Some((mode, col)) => (mode.to_string(), col.to_string()),
        None => ("none".to_string(), "White".to_string()),
    };
    TierAppearance {
        text_color: text,
        border_color: border,
        bg_color: bg,
        font_size,
        icon_enabled,
        icon_size,
        icon_color,
        icon_shape,
        beam_mode,
        beam_color,
        builtin_sound_id: sound,
        sound_choice: "auto".into(),
        sound_pack: String::new(),
    }
}

pub fn default_tiers_for_theme(theme: FilterThemeId) -> BTreeMap<String, TierAppearance> {
    let mut m = BTreeMap::new();
    match theme {
        FilterThemeId::ObsidianGold => {
            m.insert("t0_mirror_divine".into(), mk_tier([255, 0, 0, 255], [255, 0, 0, 255], [255, 255, 255, 255], 45, Some((0, "Red", "Star")), Some(("permanent", "Red")), Some(6)));
            m.insert("t1_high_div".into(), mk_tier([255, 215, 0, 255], [255, 215, 0, 255], [40, 12, 12, 245], 42, Some((0, "Yellow", "Diamond")), Some(("permanent", "Yellow")), Some(1)));
            m.insert("t2_chaos".into(), mk_tier([255, 232, 168, 255], [218, 165, 32, 255], [26, 20, 14, 240], 38, Some((1, "Orange", "Circle")), Some(("temp", "Orange")), Some(2)));
            m.insert("t3_exalt".into(), mk_tier([240, 210, 130, 255], [160, 125, 55, 230], [18, 16, 22, 230], 34, Some((2, "Brown", "Hexagon")), Some(("temp", "Brown")), Some(3)));
            m.insert("unique".into(), mk_tier([255, 140, 40, 255], [255, 140, 40, 255], [36, 16, 6, 245], 40, Some((1, "Orange", "Kite")), Some(("permanent", "Orange")), Some(3)));
            m.insert("exceptional_craft".into(), mk_tier([230, 248, 255, 255], [80, 200, 255, 255], [14, 28, 42, 240], 38, Some((1, "Cyan", "Pentagon")), Some(("temp", "Cyan")), Some(2)));
            m.insert("maps_tablets".into(), mk_tier([255, 255, 255, 255], [186, 110, 255, 255], [28, 14, 44, 240], 38, Some((1, "Purple", "Square")), Some(("temp", "Purple")), Some(5)));
            m.insert("low_misc".into(), mk_tier([190, 185, 175, 220], [90, 85, 80, 180], [14, 14, 18, 210], 26, None, None, None));
        }
        FilterThemeId::NeonLoot => {
            m.insert("t0_mirror_divine".into(), mk_tier([255, 0, 128, 255], [0, 255, 255, 255], [255, 255, 255, 255], 45, Some((0, "Pink", "Star")), Some(("permanent", "Pink")), Some(6)));
            m.insert("t1_high_div".into(), mk_tier([0, 255, 255, 255], [255, 0, 220, 255], [14, 8, 34, 248], 42, Some((0, "Cyan", "Diamond")), Some(("permanent", "Cyan")), Some(1)));
            m.insert("t2_chaos".into(), mk_tier([255, 255, 0, 255], [255, 100, 0, 255], [20, 10, 32, 240], 38, Some((1, "Yellow", "Triangle")), Some(("temp", "Yellow")), Some(2)));
            m.insert("t3_exalt".into(), mk_tier([100, 255, 160, 255], [0, 220, 120, 240], [8, 24, 20, 235], 34, Some((2, "Green", "Circle")), Some(("temp", "Green")), Some(3)));
            m.insert("unique".into(), mk_tier([255, 120, 0, 255], [255, 230, 0, 255], [32, 10, 24, 245], 40, Some((1, "Orange", "Kite")), Some(("permanent", "Orange")), Some(3)));
            m.insert("exceptional_craft".into(), mk_tier([160, 240, 255, 255], [0, 180, 255, 255], [10, 22, 48, 245], 38, Some((1, "Blue", "Hexagon")), Some(("temp", "Blue")), Some(2)));
            m.insert("maps_tablets".into(), mk_tier([240, 160, 255, 255], [210, 0, 255, 255], [26, 8, 44, 245], 38, Some((1, "Purple", "Cross")), Some(("temp", "Purple")), Some(5)));
            m.insert("low_misc".into(), mk_tier([175, 200, 220, 215], [70, 110, 140, 175], [10, 14, 24, 210], 26, None, None, None));
        }
        FilterThemeId::MorandiEye => {
            m.insert("t0_mirror_divine".into(), mk_tier([246, 236, 228, 255], [214, 118, 104, 255], [128, 46, 48, 245], 45, Some((0, "Red", "Star")), Some(("permanent", "Red")), Some(6)));
            m.insert("t1_high_div".into(), mk_tier([242, 228, 198, 255], [204, 174, 126, 255], [64, 54, 44, 240], 41, Some((0, "Yellow", "Diamond")), Some(("permanent", "Yellow")), Some(1)));
            m.insert("t2_chaos".into(), mk_tier([218, 228, 224, 255], [136, 168, 160, 245], [40, 50, 52, 235], 37, Some((1, "Cyan", "Circle")), Some(("temp", "Cyan")), Some(2)));
            m.insert("t3_exalt".into(), mk_tier([214, 206, 194, 255], [148, 138, 124, 220], [42, 40, 38, 225], 33, Some((2, "Brown", "Moon")), None, Some(3)));
            m.insert("unique".into(), mk_tier([234, 184, 146, 255], [198, 138, 98, 240], [54, 38, 32, 238], 39, Some((1, "Orange", "Raindrop")), Some(("temp", "Orange")), Some(3)));
            m.insert("exceptional_craft".into(), mk_tier([206, 224, 236, 255], [122, 158, 186, 240], [34, 46, 58, 235], 37, Some((1, "Blue", "Pentagon")), Some(("temp", "Blue")), Some(2)));
            m.insert("maps_tablets".into(), mk_tier([224, 212, 234, 255], [164, 142, 186, 240], [48, 40, 58, 235], 37, Some((1, "Purple", "Square")), Some(("temp", "Purple")), Some(5)));
            m.insert("low_misc".into(), mk_tier([174, 174, 170, 210], [102, 102, 100, 165], [32, 32, 34, 205], 26, None, None, None));
        }
        FilterThemeId::EmeraldMinimal => {
            m.insert("t0_mirror_divine".into(), mk_tier([10, 24, 18, 255], [0, 255, 170, 255], [235, 255, 244, 255], 45, Some((0, "Green", "Star")), Some(("permanent", "Green")), Some(6)));
            m.insert("t1_high_div".into(), mk_tier([120, 255, 198, 255], [32, 218, 146, 255], [10, 36, 26, 245], 42, Some((0, "Green", "Diamond")), Some(("permanent", "Green")), Some(1)));
            m.insert("t2_chaos".into(), mk_tier([186, 248, 226, 255], [70, 180, 150, 240], [12, 28, 26, 235], 37, Some((1, "Cyan", "Circle")), Some(("temp", "Cyan")), Some(2)));
            m.insert("t3_exalt".into(), mk_tier([196, 222, 206, 255], [96, 134, 114, 210], [14, 20, 18, 225], 33, Some((2, "Grey", "Hexagon")), None, Some(3)));
            m.insert("unique".into(), mk_tier([255, 208, 128, 255], [220, 168, 72, 250], [24, 22, 12, 240], 39, Some((1, "Yellow", "Kite")), Some(("temp", "Yellow")), Some(3)));
            m.insert("exceptional_craft".into(), mk_tier([140, 238, 255, 255], [46, 178, 210, 245], [10, 26, 34, 238], 37, Some((1, "Cyan", "UpsideDownHouse")), Some(("temp", "Cyan")), Some(2)));
            m.insert("maps_tablets".into(), mk_tier([234, 255, 242, 255], [92, 224, 160, 245], [14, 34, 28, 238], 37, Some((1, "Green", "Square")), Some(("temp", "Green")), Some(5)));
            m.insert("low_misc".into(), mk_tier([158, 174, 164, 205], [64, 82, 72, 160], [10, 14, 12, 205], 25, None, None, None));
        }
        FilterThemeId::SakuraPastel => {
            m.insert("t0_mirror_divine".into(), mk_tier([255, 64, 146, 255], [255, 110, 180, 255], [255, 244, 250, 255], 45, Some((0, "Pink", "Star")), Some(("permanent", "Pink")), Some(6)));
            m.insert("t1_high_div".into(), mk_tier([255, 198, 228, 255], [255, 138, 198, 255], [58, 20, 44, 245], 42, Some((0, "Pink", "Moon")), Some(("permanent", "Pink")), Some(1)));
            m.insert("t2_chaos".into(), mk_tier([224, 204, 255, 255], [186, 146, 255, 245], [38, 24, 58, 238], 38, Some((1, "Purple", "Raindrop")), Some(("temp", "Purple")), Some(2)));
            m.insert("t3_exalt".into(), mk_tier([255, 234, 196, 255], [236, 192, 132, 230], [44, 30, 34, 230], 34, Some((2, "Yellow", "Circle")), None, Some(3)));
            m.insert("unique".into(), mk_tier([255, 178, 124, 255], [255, 146, 94, 250], [54, 26, 24, 242], 40, Some((1, "Orange", "Kite")), Some(("temp", "Orange")), Some(3)));
            m.insert("exceptional_craft".into(), mk_tier([196, 238, 255, 255], [132, 208, 255, 245], [24, 34, 56, 238], 38, Some((1, "Cyan", "Diamond")), Some(("temp", "Cyan")), Some(2)));
            m.insert("maps_tablets".into(), mk_tier([255, 218, 242, 255], [228, 134, 216, 245], [46, 20, 48, 238], 38, Some((1, "Pink", "Pentagon")), Some(("temp", "Pink")), Some(5)));
            m.insert("low_misc".into(), mk_tier([210, 198, 212, 215], [122, 106, 128, 170], [28, 22, 34, 210], 26, None, None, None));
        }
        FilterThemeId::ColorblindHighContrast => {
            // Colorblind-safe Okabe-Ito inspired palette: Blue, Yellow, White, Purple (ZERO Red/Green confusion!) + larger default boxes!
            m.insert("t0_mirror_divine".into(), mk_tier([0, 32, 96, 255], [0, 114, 255, 255], [255, 240, 0, 255], 45, Some((0, "Yellow", "Star")), Some(("permanent", "Yellow")), Some(6)));
            m.insert("t1_high_div".into(), mk_tier([255, 240, 0, 255], [255, 255, 255, 255], [0, 62, 156, 255], 44, Some((0, "Blue", "Diamond")), Some(("permanent", "Blue")), Some(1)));
            m.insert("t2_chaos".into(), mk_tier([255, 255, 255, 255], [86, 180, 233, 255], [16, 40, 92, 250], 41, Some((1, "Cyan", "Circle")), Some(("temp", "Cyan")), Some(2)));
            m.insert("t3_exalt".into(), mk_tier([240, 228, 66, 255], [204, 192, 48, 245], [20, 24, 40, 245], 38, Some((1, "Yellow", "Triangle")), Some(("temp", "Yellow")), Some(3)));
            m.insert("unique".into(), mk_tier([255, 255, 255, 255], [204, 121, 255, 255], [64, 18, 108, 250], 42, Some((0, "Purple", "Square")), Some(("permanent", "Purple")), Some(3)));
            m.insert("exceptional_craft".into(), mk_tier([120, 220, 255, 255], [255, 255, 255, 255], [12, 32, 68, 248], 40, Some((1, "Cyan", "Hexagon")), Some(("temp", "Cyan")), Some(2)));
            m.insert("maps_tablets".into(), mk_tier([255, 246, 140, 255], [180, 130, 255, 255], [28, 20, 62, 248], 40, Some((1, "Purple", "Cross")), Some(("temp", "Purple")), Some(5)));
            m.insert("low_misc".into(), mk_tier([228, 232, 240, 230], [130, 140, 165, 200], [16, 18, 28, 225], 32, None, None, None));
        }
    }
    m
}

fn normalize_icon_shape(s: &str) -> String {
    for &sh in &OFFICIAL_ICON_SHAPES {
        if sh.eq_ignore_ascii_case(s.trim()) {
            return sh.to_string();
        }
    }
    "Circle".to_string()
}

fn normalize_effect_color(s: &str) -> String {
    for &c in &OFFICIAL_EFFECT_COLORS {
        if c.eq_ignore_ascii_case(s.trim()) {
            return c.to_string();
        }
    }
    "Yellow".to_string()
}

// =========================================================================
// Filter Rule Builder & Official 8-Preset × 6-Theme Compiler
// =========================================================================

fn format_quoted_list(items: &[&str]) -> String {
    items
        .iter()
        .map(|s| format!("\"{}\"", s.replace('"', "")))
        .collect::<Vec<_>>()
        .join(" ")
}

fn format_basetype_cond(items: &[&str], compat_price_patch: bool) -> String {
    // Longest-first ordering prevents short substrings from matching before longer names
    let mut sorted: Vec<&str> = items.to_vec();
    sorted.sort_by(|a, b| b.len().cmp(&a.len()).then_with(|| a.cmp(b)));
    if compat_price_patch {
        format!("    BaseType {}", format_quoted_list(&sorted))
    } else {
        format!("    BaseType == {}", format_quoted_list(&sorted))
    }
}

fn append_style_lines(
    out: &mut String,
    tier: FilterTierId,
    is_hide: bool,
    cfg: &FilterAppearanceConfig,
    used_voice_files: &mut HashSet<String>,
) {
    let spec = cfg
        .tiers
        .get(tier.key())
        .cloned()
        .unwrap_or_else(|| default_tiers_for_theme(cfg.theme).remove(tier.key()).unwrap());
    let fs = cfg.effective_font_size(tier, is_hide);
    out.push_str(&format!("    SetFontSize {}\n", fs));
    out.push_str(&format!(
        "    SetTextColor {} {} {} {}\n",
        spec.text_color[0], spec.text_color[1], spec.text_color[2], spec.text_color[3]
    ));
    out.push_str(&format!(
        "    SetBorderColor {} {} {} {}\n",
        spec.border_color[0], spec.border_color[1], spec.border_color[2], spec.border_color[3]
    ));
    out.push_str(&format!(
        "    SetBackgroundColor {} {} {} {}\n",
        spec.bg_color[0], spec.bg_color[1], spec.bg_color[2], spec.bg_color[3]
    ));
    if is_hide {
        out.push_str("    DisableDropSound\n");
        return;
    }
    if let Some((sz, col, shp)) = cfg.effective_icon(tier) {
        out.push_str(&format!("    MinimapIcon {} {} {}\n", sz, col, shp));
    }
    if let Some((col, is_temp)) = cfg.effective_beam(tier) {
        if is_temp {
            out.push_str(&format!("    PlayEffect {} Temp\n", col));
        } else {
            out.push_str(&format!("    PlayEffect {}\n", col));
        }
    }
    let vol = cfg.sound_volume.min(300);
    match cfg.effective_sound(tier) {
        TierSound::Silent => {}
        TierSound::Voice(vfile) => {
            // Preserve a tier override through the desktop's automatic WAV-to-MP3
            // mapping, even when two tiers chose the very same phrase.
            let pack = cfg.voice_pack_for_tier(tier);
            let vfile = if pack == cfg.voice_pack_id.trim() {
                vfile
            } else {
                format!("PoE2Lab_{pack}/{vfile}")
            };
            out.push_str("    DisableDropSound\n");
            out.push_str(&format!("    CustomAlertSoundOptional \"{}\" {}\n", vfile, vol));
            used_voice_files.insert(vfile);
        }
        TierSound::Custom(cfile) => {
            out.push_str("    DisableDropSound\n");
            out.push_str(&format!("    CustomAlertSoundOptional \"{}\" {}\n", cfile, vol));
            used_voice_files.insert(cfile);
        }
        TierSound::Builtin(id) => out.push_str(&format!("    PlayAlertSound {id} {vol}\n")),
    }
}

/// Compiles one of the 8 Official PoE2 Lab 1.0 Presets × 6 Visual Themes into a valid `.filter` file.
pub fn compile_official_filter(req: &FilterCompileRequest) -> CompiledFilterResult {
    compile_filter_with_uniques(req, &[])
}

pub fn compile_filter_with_uniques(req: &FilterCompileRequest, valuable_unique_bases: &[String]) -> CompiledFilterResult {
    let preset = req.preset;
    let cfg = &req.appearance;
    let d2e = req.rates.divine_to_exalted;
    let d2c = req.rates.divine_to_chaos.max(1.0);

    let dynamic_cutoff_exalted = match preset {
        FilterPresetId::Campaign => 0.0,
        FilterPresetId::EarlyMaps => 0.2,
        FilterPresetId::MidMaps => 1.0,
        FilterPresetId::SpeedFarm => 2.0,
        FilterPresetId::EndgameMf5e => 5.0,
        FilterPresetId::UberDivine10e => 10.0,
        FilterPresetId::CraftBases => 2.0,
        FilterPresetId::LeagueMechanic => 1.5,
    };

    let mut out = String::with_capacity(32 * 1024);
    let mut rule_count = 0usize;
    let mut used_voices: HashSet<String> = HashSet::new();

    // Clean 100% PoE2 Lab Header (ZERO third-party names/groups/attribution)
    out.push_str("# =========================================================================\n");
    out.push_str("# PoE2 Lab 1.0 Official Loot Filter Studio\n");
    out.push_str(&format!("# Preset: {} ({})\n", preset.display_name(), preset.id_str()));
    out.push_str(&format!("# Theme : {} ({})\n", cfg.theme.display_name(), cfg.theme.id_str()));
    if req.rates.divine_to_exalted > 0.0 && req.rates.divine_to_chaos > 0.0 {
        out.push_str(&format!("# Rates : 1D = {d2e}E | 1D = {d2c}C | Cutoff >= {dynamic_cutoff_exalted:.1}E\n"));
    } else {
        out.push_str("# Rates : offline\n");
    }
    out.push_str("# =========================================================================\n\n");

    let mut emit_rule = |section: &str,
                         action: &str,
                         conds: &[String],
                         tier: FilterTierId,
                         cascade: bool,
                         buf: &mut String,
                         voices: &mut HashSet<String>| {
        buf.push_str(&format!("# {}\n", section));
        buf.push_str(action);
        buf.push('\n');
        for c in conds {
            buf.push_str(c);
            buf.push('\n');
        }
        append_style_lines(buf, tier, action == "Hide", cfg, voices);
        if cascade {
            buf.push_str("    Continue\n");
        }
        buf.push('\n');
        rule_count += 1;
    };

    // Quest & Instance Local Items (Always Show — never hide progression!)
    emit_rule(
        "Safety - Quest and Instance Items",
        "Show",
        &[format!(
            "    Class {}",
            format_quoted_list(&["Quest Items", "Instance Local Items"])
        )],
        FilterTierId::MapsTablets,
        false,
        &mut out,
        &mut used_voices,
    );

    for base in &cfg.strategy.locked_bases {
        emit_rule("用户锁定 - 始终显示", "Show", &[format_basetype_cond(&[base], cfg.compat_price_patch)],
            FilterTierId::T1HighDiv, false, &mut out, &mut used_voices);
    }

    // T0 Jackpot Currency & Reliquary Keys
    let t0_bases = [
        "Mirror of Kalandra",
        "Mirror Shard",
        "Hinekora's Lock",
        "Divine Orb",
        "Fracturing Orb",
        "Perfect Jeweller's Orb",
        "Perfect Chaos Orb",
        "Perfect Exalted Orb",
        "An Audience with the King",
        "Origin Core",
        "Bloodstone of Sevira",
        "Aldur's Saga",
    ];
    // The desktop cue mapper selects one recording per block. Keep named drops
    // separate so a Mirror, for example, never triggers the Divine recording.
    for base in t0_bases {
        emit_rule(
            "Currency - T0 Jackpot",
            "Show",
            &[format_basetype_cond(&[base], cfg.compat_price_patch)],
            FilterTierId::T0MirrorDivine,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    // T1 High-Value Currency, Pinnacle Keys, High Omens & Forgemarks
    // Split by voice-cue category so each drop plays its exact matching voice line!
    emit_rule(
        "Currency - T1 Orb of Annulment",
        "Show",
        &[format_basetype_cond(&["Orb of Annulment"], cfg.compat_price_patch)],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Currency - T1 Orb of Chance",
        "Show",
        &[format_basetype_cond(&["Orb of Chance"], cfg.compat_price_patch)],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Currency - T1 Greater High-Tier Orbs",
        "Show",
        &[format_basetype_cond(
            &["Greater Chaos Orb", "Greater Exalted Orb", "Greater Jeweller's Orb"],
            cfg.compat_price_patch,
        )],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Currency - T1 High Value Omens",
        "Show",
        &[format_basetype_cond(
            &[
                "Omen of Whittling",
                "Omen of Dextral Erasure",
                "Omen of Sinistral Erasure",
                "Omen of Dextral Annulment",
                "Omen of Sinistral Annulment",
                "Omen of Light",
                "Omen of Sanctification",
            ],
            cfg.compat_price_patch,
        )],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Currency - T1 1.0 Forgemarks",
        "Show",
        &[format_basetype_cond(
            &["Sanguar Oil", "Sanguar Resin", "Sanguar Thread"],
            cfg.compat_price_patch,
        )],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Currency - T1 Endgame Alloys",
        "Show",
        &[format_basetype_cond(
            &["Transcendent Alloy", "Celestial Alloy"],
            cfg.compat_price_patch,
        )],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Currency - T1 Origin Boss Trophies",
        "Show",
        &[format_basetype_cond(
            &["Origin Cradle", "Origin Spark"],
            cfg.compat_price_patch,
        )],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );

    // Pinnacle & Vault Keys (split so Pinnacle Keys & Reliquary/Vault Keys announce accurately)
    emit_rule(
        "Endgame - Pinnacle Keys",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Pinnacle Keys"]))],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Endgame - Vault Keys",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Vault Keys"]))],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );

    // Uniques (Vaal Uniques & TwiceCorrupted Jackpot + Valuable Bases Split by Category + Standard Uniques)
    emit_rule(
        "Uniques - Vaal and Twice-Corrupted Jackpot",
        "Show",
        &[
            "    Rarity Unique".to_string(),
            "    IsVaalUnique True".to_string(),
        ],
        FilterTierId::T0MirrorDivine,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Uniques - Twice Corrupted Unique",
        "Show",
        &[
            "    Rarity Unique".to_string(),
            "    TwiceCorrupted True".to_string(),
        ],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    let mut uniq_tablets: Vec<&str> = Vec::new();
    let mut uniq_jewels: Vec<&str> = Vec::new();
    let mut uniq_flasks: Vec<&str> = Vec::new();
    let mut uniq_gear: Vec<&str> = Vec::new();
    for base in valuable_unique_bases {
        let low = base.to_ascii_lowercase();
        if low.contains("tablet") {
            uniq_tablets.push(base.as_str());
        } else if low.contains("jewel") || low.contains("time-lost") || low == "diamond" {
            uniq_jewels.push(base.as_str());
        } else if low.contains("flask") || low.contains("charm") {
            uniq_flasks.push(base.as_str());
        } else {
            uniq_gear.push(base.as_str());
        }
    }
    for (label, list) in [
        ("暗金碑牌 - 同底材存在高价变体，未辨识前保护", uniq_tablets),
        ("暗金珠宝 - 同底材存在高价变体，未辨识前保护", uniq_jewels),
        ("暗金药剂咒符 - 同底材存在高价变体，未辨识前保护", uniq_flasks),
        ("暗金 - 同底材存在高价变体，未辨识前保护", uniq_gear),
    ] {
        for bases in list.chunks(12) {
            emit_rule(
                label,
                "Show",
                &["    Rarity Unique".into(), format_basetype_cond(bases, cfg.compat_price_patch)],
                FilterTierId::T1HighDiv,
                false,
                &mut out,
                &mut used_voices,
            );
        }
    }
    emit_rule(
        "Uniques - All Standard Uniques",
        "Show",
        &["    Rarity Unique".to_string()],
        FilterTierId::Unique,
        false,
        &mut out,
        &mut used_voices,
    );

    let currency = strategy::currency_rules(req, dynamic_cutoff_exalted);
    for row in currency.iter().filter(|row| row.protected) {
        emit_rule(&row.reason, row.action, &row.conditions, row.tier, false, &mut out, &mut used_voices);
    }

    // Jewels (Always highlight — high craft & vaal value)
    emit_rule(
        "Jewels - All Endgame Jewels",
        "Show",
        &["    Class \"Jewels\"".to_string()],
        FilterTierId::ExceptionalCraft,
        false,
        &mut out,
        &mut used_voices,
    );

    // Exceptional & Craft Items: Fractured, Enchanted, Mirrored, High Sockets/Quality, Top iLvl 81-82 Bases
    emit_rule(
        "Crafting - Fractured Items",
        "Show",
        &["    FracturedItem True".to_string()],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Crafting - Any Enchantment or Mirrored",
        "Show",
        &["    AnyEnchantment True".to_string()],
        FilterTierId::ExceptionalCraft,
        false,
        &mut out,
        &mut used_voices,
    );
    let craft_bases_top = [
        "Gemini Bow",
        "Dualstring Bow",
        "Obliterator Bow",
        "Bombard Crossbow",
        "Dyad Crossbow",
        "Dueling Wand",
        "Attuned Wand",
        "Siphoning Wand",
        "Rattling Sceptre",
        "Gothic Quarterstaff",
        "Crackling Quarterstaff",
        "Breach Ring",
        "Refined Breach Ring",
        "Amethyst Ring",
        "Prismatic Ring",
        "Stellar Amulet",
        "Solar Amulet",
        "Heavy Belt",
        "Vile Robe",
        "Kamasan Tiara",
    ];
    let craft_min_ilvl = if preset == FilterPresetId::CraftBases { 81 } else { 82 };
    let craft_tier = if preset == FilterPresetId::CraftBases {
        FilterTierId::T1HighDiv
    } else {
        FilterTierId::ExceptionalCraft
    };
    emit_rule(
        "Crafting - Endgame iLvl 81-82 Top Crafting Bases",
        "Show",
        &[
            "    Rarity Normal Magic Rare".to_string(),
            format!("    ItemLevel >= {}", craft_min_ilvl),
            format_basetype_cond(&craft_bases_top, cfg.compat_price_patch),
        ],
        craft_tier,
        false,
        &mut out,
        &mut used_voices,
    );

    if preset == FilterPresetId::CraftBases {
        emit_rule(
            "Crafting - Perfect Essences Priority",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(&["Perfect Essence of"], true),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "Crafting - Greater and Standard Essences Priority",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(&["Greater Essence of", "Essence of"], true),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "Crafting - Omens Priority",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(&["Omen of"], true),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "Crafting - Forgemarks Priority",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(&["Sanguar Oil", "Sanguar Resin", "Sanguar Thread"], true),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    // PoE2 1.0 UnidentifiedItemTier (Magic & Rare SEPARATE!)
    let (magic_unid_min, rare_unid_min) = match preset {
        FilterPresetId::Campaign => (2, 2),
        FilterPresetId::EarlyMaps => (2, 2),
        FilterPresetId::MidMaps => (3, 3),
        FilterPresetId::SpeedFarm | FilterPresetId::CraftBases | FilterPresetId::LeagueMechanic => (4, 3),
        FilterPresetId::EndgameMf5e => (4, 4),
        FilterPresetId::UberDivine10e => (5, 5),
    };
    emit_rule(
        "Unidentified Tiered Gear - High Tier Magic",
        "Show",
        &[
            "    Rarity Magic".to_string(),
            "    Identified False".to_string(),
            format!("    UnidentifiedItemTier >= {}", magic_unid_min),
        ],
        FilterTierId::ExceptionalCraft,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Unidentified Tiered Gear - High Tier Rare",
        "Show",
        &[
            "    Rarity Rare".to_string(),
            "    Identified False".to_string(),
            format!("    UnidentifiedItemTier >= {}", rare_unid_min),
        ],
        if rare_unid_min >= 4 { FilterTierId::T1HighDiv } else { FilterTierId::T2Chaos },
        false,
        &mut out,
        &mut used_voices,
    );

    // High-Defense Armour / Compact Jewellery Catch
    emit_rule(
        "Gear - High Base Energy Shield Craft Bases",
        "Show",
        &[
            format!("    Class {}", format_quoted_list(&["Body Armours", "Helmets", "Foci"])),
            "    ItemLevel >= 81".to_string(),
            "    BaseEnergyShield >= 180".to_string(),
        ],
        FilterTierId::ExceptionalCraft,
        false,
        &mut out,
        &mut used_voices,
    );
    if matches!(preset, FilterPresetId::Campaign | FilterPresetId::EarlyMaps | FilterPresetId::MidMaps) {
        emit_rule(
            "Gear - Compact Rare Jewellery (1x1)",
            "Show",
            &[
                format!("    Class {}", format_quoted_list(&["Rings", "Amulets", "Belts"])),
                "    Rarity Rare".to_string(),
                "    Width <= 2".to_string(),
                "    Height <= 1".to_string(),
            ],
            FilterTierId::T3Exalt,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    // Focus is independent of the eight strictness presets.
    let sailing = cfg.strategy.focus == "sailing";
    let dig = cfg.strategy.focus == "expedition";
    emit_rule("航海 - 传说与航线奖励", "Show",
        &[format_basetype_cond(&["Olroth's Saga", "Vorana's Saga", "Uhtred's Saga", "Medved's Saga"], cfg.compat_price_patch)],
        if sailing { FilterTierId::T0MirrorDivine } else { FilterTierId::T1HighDiv },
        false, &mut out, &mut used_voices);
    emit_rule("挖坟 - 先祖秘藏日志", "Show", &["    Class \"Expedition Logbook\"".into()],
        if sailing || dig || preset == FilterPresetId::LeagueMechanic { FilterTierId::T1HighDiv } else { FilterTierId::MapsTablets },
        false, &mut out, &mut used_voices);
    emit_rule("挖坟 - 先祖碑牌", "Show",
        &[format_basetype_cond(&["Expedition Tablet"], cfg.compat_price_patch)],
        if dig { FilterTierId::T1HighDiv } else { FilterTierId::MapsTablets }, false, &mut out, &mut used_voices);
    emit_rule("挖坟 - 神器与异域铸币", "Show",
        &[format_basetype_cond(&["Exotic Coinage", "Black Scythe Artifact", "Broken Circle Artifact", "Sun Artifact", "Order Artifact"], cfg.compat_price_patch)],
        if dig { FilterTierId::T1HighDiv } else { FilterTierId::MapsTablets }, false, &mut out, &mut used_voices);

    // League Mechanics: put specific named BaseType rules BEFORE broad Class rules so
    // Inscribed Ultimatum / Djinn Barya / Idols never get swallowed by Misc Map Items or Trial Coins!
    let league_tier = if preset == FilterPresetId::LeagueMechanic {
        FilterTierId::T1HighDiv
    } else {
        FilterTierId::MapsTablets
    };
    emit_rule(
        "League Mechanics - Inscribed Ultimatum",
        "Show",
        &[format_basetype_cond(&["Inscribed Ultimatum"], true)],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Djinn Barya",
        "Show",
        &[format_basetype_cond(&["Djinn Barya"], true)],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Idols",
        "Show",
        &[format_basetype_cond(&["Idol"], true)],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Precursor Tablets",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Tablet"]))],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Wombgifts",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Wombgifts"]))],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Omens",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Omen"]))],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Map Fragments and Breachstones",
        "Show",
        &[format!(
            "    Class {}",
            format_quoted_list(&["Map Fragments", "Breachstones", "Misc Map Items"])
        )],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Trial Coins",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Trial Coins"]))],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "League Mechanics - Relics",
        "Show",
        &[format!("    Class {}", format_quoted_list(&["Relics"]))],
        league_tier,
        false,
        &mut out,
        &mut used_voices,
    );

    if preset == FilterPresetId::LeagueMechanic {
        emit_rule(
            "League Mechanics - Breach Catalysts",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(
                    &[
                        "Adaptive Catalyst",
                        "Carapace Catalyst",
                        "Chayula's Catalyst",
                        "Esh's Catalyst",
                        "Flesh Catalyst",
                        "Neural Catalyst",
                        "Reaver Catalyst",
                    ],
                    cfg.compat_price_patch,
                ),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "League Mechanics - Endgame Splinters",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(
                    &["Breach Splinter", "Ritual Splinter", "Runic Splinter"],
                    cfg.compat_price_patch,
                ),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "League Mechanics - Delirium Liquid Emotions",
            "Show",
            &[
                "    Class \"Stackable Currency\"".to_string(),
                format_basetype_cond(
                    &[
                        "Liquid Despair",
                        "Liquid Paranoia",
                        "Concentrated Liquid Isolation",
                        "Concentrated Liquid Suffering",
                    ],
                    cfg.compat_price_patch,
                ),
            ],
            FilterTierId::T1HighDiv,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    // Waystones (Tiered by Preset — split T16 and T15 so T15 never announces "16阶"!)
    let min_waystone_tier: u8 = match preset {
        FilterPresetId::Campaign | FilterPresetId::EarlyMaps => 1,
        FilterPresetId::MidMaps => 10,
        FilterPresetId::SpeedFarm | FilterPresetId::CraftBases | FilterPresetId::LeagueMechanic => 14,
        FilterPresetId::EndgameMf5e | FilterPresetId::UberDivine10e => 15,
    };
    emit_rule(
        "Waystones - Top Tier T16",
        "Show",
        &[
            "    Class \"Waystones\"".to_string(),
            "    WaystoneTier >= 16".to_string(),
        ],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Waystones - Top Tier T15",
        "Show",
        &[
            "    Class \"Waystones\"".to_string(),
            "    WaystoneTier >= 15".to_string(),
        ],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    if min_waystone_tier < 15 {
        emit_rule(
            "Waystones - Active Progression Tiers",
            "Show",
            &[
                "    Class \"Waystones\"".to_string(),
                format!("    WaystoneTier >= {}", min_waystone_tier),
            ],
            FilterTierId::MapsTablets,
            false,
            &mut out,
            &mut used_voices,
        );
    }
    // Uncut Skill / Spirit / Support Gems (with ItemLevel / GemLevel, split by tier & type for accurate voice cues)
    let gem_classes = [
        "Uncut Skill Gems",
        "Uncut Spirit Gems",
        "Uncut Support Gems",
        "Skill Gems",
        "Support Gems",
    ];
    let min_gem_lvl = match preset {
        FilterPresetId::Campaign => 1,
        FilterPresetId::EarlyMaps => 14,
        FilterPresetId::MidMaps => 17,
        FilterPresetId::SpeedFarm | FilterPresetId::CraftBases | FilterPresetId::LeagueMechanic => 19,
        FilterPresetId::EndgameMf5e | FilterPresetId::UberDivine10e => 20,
    };
    emit_rule(
        "Gems - Lv20 Uncut and High GemLevel",
        "Show",
        &[
            format!("    Class {}", format_quoted_list(&gem_classes)),
            "    ItemLevel >= 20".to_string(),
        ],
        FilterTierId::T1HighDiv,
        false,
        &mut out,
        &mut used_voices,
    );
    if min_gem_lvl <= 19 {
        emit_rule(
            "Gems - Lv19 Endgame Gems",
            "Show",
            &[
                format!("    Class {}", format_quoted_list(&gem_classes)),
                "    ItemLevel >= 19".to_string(),
            ],
            FilterTierId::MapsTablets,
            false,
            &mut out,
            &mut used_voices,
        );
    }
    if min_gem_lvl < 19 {
        emit_rule(
            "Gems - Spirit Gems Active Level",
            "Show",
            &[
                format!("    Class {}", format_quoted_list(&["Uncut Spirit Gems"])),
                format!("    ItemLevel >= {}", min_gem_lvl),
            ],
            FilterTierId::MapsTablets,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "Gems - Support Gems Active Level",
            "Show",
            &[
                format!("    Class {}", format_quoted_list(&["Uncut Support Gems", "Support Gems"])),
                format!("    ItemLevel >= {}", min_gem_lvl),
            ],
            FilterTierId::MapsTablets,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "Gems - Skill Gems Active Level",
            "Show",
            &[
                format!("    Class {}", format_quoted_list(&["Uncut Skill Gems", "Skill Gems"])),
                format!("    ItemLevel >= {}", min_gem_lvl),
            ],
            FilterTierId::MapsTablets,
            false,
            &mut out,
            &mut used_voices,
        );
    }
    // Runes, Soul Cores, Augments, Idols (ALL belong to Class "Augment" in PoE2 1.0!)
    // Split by Soul Core / Idol / High Rune / Standard Rune for exact voice cues!
    emit_rule(
        "Socketables - High Value Soul Cores",
        "Show",
        &[
            "    Class \"Augment\"".to_string(),
            format_basetype_cond(&["Soul Core"], true),
        ],
        FilterTierId::T2Chaos,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Socketables - High Value Idols",
        "Show",
        &[
            "    Class \"Augment\"".to_string(),
            format_basetype_cond(&["Idol"], true),
        ],
        FilterTierId::T2Chaos,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Socketables - Greater and Perfect Runes",
        "Show",
        &[
            "    Class \"Augment\"".to_string(),
            format_basetype_cond(&["Greater ", "Perfect ", "Rune of"], true),
        ],
        FilterTierId::T2Chaos,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Socketables - Standard Runes and Augments",
        "Show",
        &["    Class \"Augment\"".to_string()],
        FilterTierId::T3Exalt,
        false,
        &mut out,
        &mut used_voices,
    );

    // User rules apply after protected drops.
    if !cfg.strategy.hidden_bases.is_empty() {
        let names: Vec<_> = cfg.strategy.hidden_bases.iter().map(String::as_str).collect();
        emit_rule("用户隐藏 - 仅精确匹配，保护项优先", "Hide", &[format_basetype_cond(&names, false)],
            FilterTierId::LowMisc, false, &mut out, &mut used_voices);
    }
    for cr in &req.custom_rules {
        let mut conds = Vec::new();
        if !cr.classes.is_empty() {
            let refs: Vec<&str> = cr.classes.iter().map(|s| s.as_str()).collect();
            conds.push(format!("    Class {}", format_quoted_list(&refs)));
        }
        if !cr.base_types.is_empty() {
            let refs: Vec<&str> = cr.base_types.iter().map(|s| s.as_str()).collect();
            conds.push(format_basetype_cond(&refs, cfg.compat_price_patch && cr.action != "Hide"));
        }
        if let Some(ilvl) = cr.min_ilvl {
            conds.push(format!("    ItemLevel >= {}", ilvl));
        }
        if let Some(ut) = cr.min_unid_tier {
            conds.push(format!("    UnidentifiedItemTier >= {}", ut));
        }
        if let Some(ref rar) = cr.rarity {
            conds.push(format!("    Rarity {}", rar));
        }
        let act = match cr.action.as_str() {
            "Hide" => "Hide",
            _ => "Show",
        };
        emit_rule(
            &format!("Custom Rules - {}", cr.title),
            act,
            &conds,
            cr.tier,
            cr.continue_cascade,
            &mut out,
            &mut used_voices,
        );
    }

    for row in currency.iter().filter(|row| !row.protected) {
        emit_rule(&row.reason, row.action, &row.conditions, row.tier, false, &mut out, &mut used_voices);
    }

    // Gold Pile StackSize Filtering
    let gold_min = match preset {
        FilterPresetId::Campaign => 1,
        FilterPresetId::EarlyMaps => 100,
        FilterPresetId::MidMaps => 300,
        FilterPresetId::SpeedFarm | FilterPresetId::CraftBases | FilterPresetId::LeagueMechanic => 800,
        FilterPresetId::EndgameMf5e => 1500,
        FilterPresetId::UberDivine10e => 3000,
    };
    emit_rule(
        "Currency - Gold Piles Above Threshold",
        "Show",
        &[
            format_basetype_cond(&["Gold"], false),
            format!("    StackSize >= {}", gold_min),
        ],
        FilterTierId::LowMisc,
        false,
        &mut out,
        &mut used_voices,
    );
    if gold_min > 1 {
        emit_rule(
            "Currency - Hide Tiny Gold Piles",
            "Hide",
            &[format_basetype_cond(&["Gold"], false)],
            FilterTierId::LowMisc,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    if min_waystone_tier > 1 {
        emit_rule(
            "Waystones - Hide Low Tier Waystones",
            "Hide",
            &[
                "    Class \"Waystones\"".to_string(),
                format!("    WaystoneTier < {}", min_waystone_tier),
            ],
            FilterTierId::LowMisc,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    if min_gem_lvl > 1 {
        emit_rule(
            "Gems - Hide Low Level Gems",
            "Hide",
            &[format!("    Class {}", format_quoted_list(&gem_classes))],
            FilterTierId::LowMisc,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    emit_rule(
        "Crafting - High Quality Salvage (>= 15%)",
        if matches!(preset, FilterPresetId::UberDivine10e) { "Hide" } else { "Show" },
        &["    Quality >= 15".to_string()],
        FilterTierId::ExceptionalCraft,
        false,
        &mut out,
        &mut used_voices,
    );
    emit_rule(
        "Crafting - Multi-Socket Salvage (>= 2 Sockets)",
        if matches!(preset, FilterPresetId::EndgameMf5e | FilterPresetId::UberDivine10e) { "Hide" } else { "Show" },
        &["    Sockets >= 2".to_string()],
        FilterTierId::ExceptionalCraft,
        false,
        &mut out,
        &mut used_voices,
    );

    // Flasks & Charms
    match preset {
        FilterPresetId::Campaign | FilterPresetId::EarlyMaps => {
            emit_rule(
                "Flasks and Charms - Campaign and Early Maps",
                "Show",
                &[format!(
                    "    Class {}",
                    format_quoted_list(&["Life Flasks", "Mana Flasks", "Charms"])
                )],
                FilterTierId::LowMisc,
                false,
                &mut out,
                &mut used_voices,
            );
        }
        _ => {
            emit_rule(
                "Flasks and Charms - Hide Non-Unique Low Quality",
                "Hide",
                &[
                    format!(
                        "    Class {}",
                        format_quoted_list(&["Life Flasks", "Mana Flasks", "Charms"])
                    ),
                    "    Rarity <= Rare".to_string(),
                    "    Quality < 15".to_string(),
                ],
                FilterTierId::LowMisc,
                false,
                &mut out,
                &mut used_voices,
            );
        }
    }

    // 20) Catch-all Endgame Clutter Suppression
    if preset == FilterPresetId::Campaign {
        emit_rule(
            "Catch-All - Show Campaign Rare and Magic Gear",
            "Show",
            &[
                "    AreaLevel <= 65".to_string(),
                "    Rarity >= Magic".to_string(),
            ],
            FilterTierId::LowMisc,
            false,
            &mut out,
            &mut used_voices,
        );
        emit_rule(
            "Catch-All - Hide Normal Clutter After Act 1",
            "Hide",
            &[
                "    AreaLevel >= 12".to_string(),
                "    Rarity Normal".to_string(),
                "    Sockets == 0".to_string(),
                "    Quality == 0".to_string(),
            ],
            FilterTierId::LowMisc,
            false,
            &mut out,
            &mut used_voices,
        );
    } else {
        emit_rule(
            "Catch-All - Hide Unmatched Non-Unique Equipment",
            "Hide",
            &[
                "    Rarity <= Rare".to_string(),
                format!(
                    "    Class {}",
                    format_quoted_list(&[
                        "Body Armours",
                        "Helmets",
                        "Gloves",
                        "Boots",
                        "Bows",
                        "Crossbows",
                        "Wands",
                        "Staves",
                        "Quarterstaves",
                        "Sceptres",
                        "Spears",
                        "One Hand Maces",
                        "Two Hand Maces",
                        "One Hand Swords",
                        "Two Hand Swords",
                        "One Hand Axes",
                        "Two Hand Axes",
                        "Daggers",
                        "Claws",
                        "Flails",
                        "Talismans",
                        "Traps",
                        "Tower Shields",
                        "Crest Shields",
                        "Targes",
                        "Bucklers",
                        "Foci",
                        "Quivers",
                    ])
                ),
            ],
            FilterTierId::LowMisc,
            false,
            &mut out,
            &mut used_voices,
        );
    }

    let mut required_voice_files: Vec<String> = used_voices.into_iter().collect();
    required_voice_files.sort();

    CompiledFilterResult {
        preset,
        theme: cfg.theme,
        filter_text: out,
        rule_count,
        required_voice_files,
        dynamic_cutoff_exalted,
    }
}

// =========================================================================
// Catalog Loader (filter_catalog.json + 70 Official Classes + 1.0.0c BaseTypes)
// =========================================================================

#[derive(Debug, Clone)]
pub struct FilterCatalog {
    pub classes_lower: HashSet<String>,
    pub class_en_to_cn: HashMap<String, String>,
    pub basetypes_lower: HashSet<String>,
    pub cn_to_en: HashMap<String, Vec<String>>,
}

#[derive(Debug, Deserialize)]
struct RawFilterCatalogJson {
    #[serde(default)]
    classes: Vec<RawClassEntry>,
    #[serde(default)]
    en_dat_basetypes: Vec<String>,
    #[serde(default)]
    cn_dat_basetypes: Vec<String>,
    #[serde(default)]
    cn_qq_basetypes: Vec<String>,
    #[serde(default)]
    en_to_cn_qq: HashMap<String, String>,
}

#[derive(Debug, Deserialize)]
struct RawClassEntry {
    #[serde(default)]
    en: String,
    #[serde(default)]
    cn: String,
}

impl Default for FilterCatalog {
    fn default() -> Self {
        Self::builtin()
    }
}

impl FilterCatalog {
    pub fn builtin() -> Self {
        let mut classes_lower = HashSet::new();
        let mut class_en_to_cn = HashMap::new();
        for (en, cn) in OFFICIAL_POE2_CLASSES.iter().chain(EXTRA_POE2_1_0_CLASSES.iter()) {
            classes_lower.insert(en.to_ascii_lowercase());
            classes_lower.insert(cn.to_ascii_lowercase());
            class_en_to_cn.insert(en.to_string(), cn.to_string());
        }
        let mut basetypes_lower = HashSet::new();
        basetypes_lower.extend(strategy::STACKABLE.iter().map(|base| base.to_ascii_lowercase()));
        for bt in POE2_1_0_NEW_BASETYPES {
            basetypes_lower.insert(bt.to_ascii_lowercase());
        }
        for bt in [
            "Mirror of Kalandra",
            "Mirror Shard",
            "Hinekora's Lock",
            "Divine Orb",
            "Fracturing Orb",
            "Perfect Jeweller's Orb",
            "Perfect Chaos Orb",
            "Perfect Exalted Orb",
            "Greater Chaos Orb",
            "Greater Exalted Orb",
            "Greater Jeweller's Orb",
            "Lesser Jeweller's Orb",
            "Chaos Orb",
            "Exalted Orb",
            "Orb of Annulment",
            "Orb of Chance",
            "Orb of Alchemy",
            "Orb of Transmutation",
            "Orb of Augmentation",
            "Regal Orb",
            "Vaal Orb",
            "Artificer's Orb",
            "Gemcutter's Prism",
            "Glassblower's Bauble",
            "Arcanist's Etcher",
            "Blacksmith's Whetstone",
            "Armourer's Scrap",
            "Scroll of Wisdom",
            "Gold",
            "Transmutation Shard",
            "Regal Shard",
            "Chance Shard",
            "Artificer's Shard",
            "Chaos Shard",
            "Exalted Shard",
            "Exotic Coinage", "Black Scythe Artifact", "Broken Circle Artifact", "Sun Artifact", "Order Artifact",
            "Olroth's Saga", "Uhtred's Saga", "Vorana's Saga", "Medved's Saga",
            "An Audience with the King",
            "Omen of Whittling",
            "Omen of Dextral Erasure",
            "Omen of Sinistral Erasure",
            "Omen of Dextral Annulment",
            "Omen of Sinistral Annulment",
            "Omen of Light",
            "Omen of Sanctification",
            "Omen of",
            "Essence of",
            "Greater Essence of",
            "Perfect Essence of",
            "Adaptive Catalyst",
            "Carapace Catalyst",
            "Chayula's Catalyst",
            "Esh's Catalyst",
            "Flesh Catalyst",
            "Neural Catalyst",
            "Reaver Catalyst",
            "Breach Splinter",
            "Ritual Splinter",
            "Runic Splinter",
            "Liquid Despair",
            "Liquid Paranoia",
            "Concentrated Liquid Isolation",
            "Concentrated Liquid Suffering",
            "Gemini Bow",
            "Dualstring Bow",
            "Obliterator Bow",
            "Bombard Crossbow",
            "Dyad Crossbow",
            "Dueling Wand",
            "Attuned Wand",
            "Siphoning Wand",
            "Rattling Sceptre",
            "Gothic Quarterstaff",
            "Crackling Quarterstaff",
            "Breach Ring",
            "Refined Breach Ring",
            "Amethyst Ring",
            "Prismatic Ring",
            "Stellar Amulet",
            "Solar Amulet",
            "Heavy Belt",
            "Vile Robe",
            "Kamasan Tiara",
            "Waystone (Tier 15)",
            "Waystone (Tier 16)",
            "Breach Tablet",
            "Expedition Tablet",
            "Delirium Tablet",
            "Ritual Tablet",
            "Irradiated Tablet",
            "Overseer Tablet",
            "Expedition Logbook",
        ] {
            basetypes_lower.insert(bt.to_ascii_lowercase());
        }
        Self {
            classes_lower,
            class_en_to_cn,
            basetypes_lower,
            cn_to_en: HashMap::new(),
        }
    }

    pub fn load_from_json_path(path: &Path) -> Result<Self, String> {
        let mut cat = Self::builtin();
        let raw = fs::read_to_string(path)
            .map_err(|e| format!("Failed to read filter_catalog.json: {}", e))?;
        let parsed: RawFilterCatalogJson = serde_json::from_str(&raw)
            .map_err(|e| format!("Invalid filter_catalog.json: {}", e))?;
        for c in parsed.classes {
            if !c.en.is_empty() {
                cat.classes_lower.insert(c.en.to_ascii_lowercase());
            }
            if !c.cn.is_empty() {
                cat.classes_lower.insert(c.cn.to_ascii_lowercase());
            }
            if !c.en.is_empty() && !c.cn.is_empty() {
                cat.class_en_to_cn.insert(c.en, c.cn);
            }
        }
        for (en, cn) in parsed.en_to_cn_qq {
            cat.cn_to_en.entry(cn).or_default().push(en);
        }
        for bt in parsed.en_dat_basetypes.into_iter().chain(parsed.cn_dat_basetypes).chain(parsed.cn_qq_basetypes) {
            if !bt.is_empty() {
                cat.basetypes_lower.insert(bt.to_ascii_lowercase());
            }
        }
        Ok(cat)
    }

    pub fn is_valid_class(&self, value: &str, exact: bool) -> bool {
        let low = value.trim().to_ascii_lowercase();
        if low.is_empty() {
            return false;
        }
        if self.classes_lower.contains(&low) {
            return true;
        }
        if !exact {
            return self.classes_lower.iter().any(|c| c.contains(&low));
        }
        false
    }

    pub fn is_known_basetype(&self, value: &str, exact: bool) -> bool {
        let low = value.trim().to_ascii_lowercase();
        if low.is_empty() {
            return false;
        }
        if self.basetypes_lower.contains(&low) {
            return true;
        }
        if !exact {
            return self.basetypes_lower.iter().any(|b| b.contains(&low));
        }
        false
    }
}

// =========================================================================
// Filter Parser (AST for Linter, Simulator & Visual Tree Editor)
// =========================================================================

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FilterAction {
    Show,
    Hide,
    Minimal,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParsedCondition {
    pub line_no: usize,
    pub keyword: String,
    pub operator: Option<String>,
    pub raw_args: String,
    pub tokens: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParsedRule {
    pub index: usize,
    pub start_line: usize,
    pub end_line: usize,
    pub action: FilterAction,
    pub group: String,
    pub subgroup: String,
    pub comment: String,
    pub conditions: Vec<ParsedCondition>,
    pub style_lines: Vec<(usize, String, Vec<String>)>,
    pub has_continue: bool,
    pub raw_lines: Vec<String>,
}

pub fn tokenize_filter_args(raw: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut chars = raw.chars().peekable();
    while let Some(&ch) = chars.peek() {
        if ch.is_whitespace() {
            chars.next();
            continue;
        }
        if ch == '#' {
            break;
        }
        if ch == '"' {
            chars.next();
            let mut buf = String::new();
            while let Some(c) = chars.next() {
                if c == '"' {
                    break;
                }
                buf.push(c);
            }
            out.push(buf);
        } else {
            let mut buf = String::new();
            while let Some(&c) = chars.peek() {
                if c.is_whitespace() || c == '#' {
                    break;
                }
                buf.push(c);
                chars.next();
            }
            if !buf.is_empty() {
                out.push(buf);
            }
        }
    }
    out
}

fn is_comparison_op(tok: &str) -> bool {
    matches!(tok, "==" | "=" | "!=" | ">=" | "<=" | ">" | "<")
}

fn is_style_keyword(kw: &str) -> bool {
    matches!(
        kw,
        "SetFontSize"
            | "SetTextColor"
            | "SetBorderColor"
            | "SetBackgroundColor"
            | "PlayAlertSound"
            | "PlayAlertSoundPositional"
            | "CustomAlertSound"
            | "CustomAlertSoundOptional"
            | "DisableDropSound"
            | "DisableDropSoundIfAlertSound"
            | "EnableDropSound"
            | "EnableDropSoundIfAlertSound"
            | "MinimapIcon"
            | "PlayEffect"
            | "Continue"
    )
}

fn split_category_comment(comment: &str) -> (String, String) {
    let cleaned = comment.trim().trim_start_matches('#').trim();
    if cleaned.is_empty() {
        return ("未分组".to_string(), "通用规则".to_string());
    }
    for sep in [" - ", " / ", " — ", " :: ", ": "] {
        if let Some((a, b)) = cleaned.split_once(sep) {
            let g = a.trim().trim_matches(|c| c == '=' || c == '[' || c == ']').trim();
            let sg = b.trim();
            if !g.is_empty() && !sg.is_empty() {
                return (g.to_string(), sg.to_string());
            }
        }
    }
    (cleaned.to_string(), "默认".to_string())
}

pub fn parse_filter_rules(filter_text: &str) -> Vec<ParsedRule> {
    let mut rules = Vec::new();
    let mut current: Option<ParsedRule> = None;
    let mut last_section_comment = String::new();

    for (idx0, raw_line) in filter_text.lines().enumerate() {
        let line_no = idx0 + 1;
        let trimmed = raw_line.trim_start_matches('\u{feff}').trim();
        if trimmed.is_empty() {
            // Whitespace inside a rule is legal. Only a new action ends it.
            continue;
        }
        if trimmed.starts_with('#') {
            let body = trimmed.trim_start_matches('#').trim();
            if !body.is_empty() && !body.chars().all(|c| c == '=' || c == '-' || c == '*') {
                last_section_comment = body.to_string();
            }
            continue;
        }

        // Strip trailing inline comment outside quotes
        let code_part = strip_inline_comment(trimmed);
        let first_word = code_part.split_whitespace().next().unwrap_or("");
        if matches!(first_word, "Show" | "Hide" | "Minimal") {
            if let Some(mut r) = current.take() {
                r.end_line = line_no.saturating_sub(1);
                rules.push(r);
            }
            let action = match first_word {
                "Hide" => FilterAction::Hide,
                "Minimal" => FilterAction::Minimal,
                _ => FilterAction::Show,
            };
            let inline_comment = trimmed
                .find('#')
                .map(|p| trimmed[p + 1..].trim().to_string())
                .filter(|s| !s.is_empty());
            let effective_comment = inline_comment.unwrap_or_else(|| last_section_comment.clone());
            let (group, subgroup) = split_category_comment(&effective_comment);
            current = Some(ParsedRule {
                index: rules.len(),
                start_line: line_no,
                end_line: line_no,
                action,
                group,
                subgroup,
                comment: effective_comment,
                conditions: Vec::new(),
                style_lines: Vec::new(),
                has_continue: false,
                raw_lines: vec![raw_line.to_string()],
            });
            continue;
        }

        if let Some(ref mut r) = current {
            r.end_line = line_no;
            r.raw_lines.push(raw_line.to_string());
            let mut toks = tokenize_filter_args(&code_part);
            if toks.is_empty() {
                continue;
            }
            let kw = toks.remove(0);
            if kw == "Continue" {
                r.has_continue = true;
                r.style_lines.push((line_no, kw, vec![]));
            } else if is_style_keyword(&kw) {
                r.style_lines.push((line_no, kw, toks));
            } else {
                let raw_args = code_part
                    .strip_prefix(&kw)
                    .unwrap_or("")
                    .trim()
                    .to_string();
                let operator = if toks.first().map(|s| is_comparison_op(s)).unwrap_or(false) {
                    Some(toks.remove(0))
                } else {
                    None
                };
                r.conditions.push(ParsedCondition {
                    line_no,
                    keyword: kw,
                    operator,
                    raw_args,
                    tokens: toks,
                });
            }
        }
    }

    if let Some(r) = current.take() {
        rules.push(r);
    }
    rules
}

fn strip_inline_comment(line: &str) -> String {
    let mut in_quotes = false;
    let mut out = String::with_capacity(line.len());
    for ch in line.chars() {
        if ch == '"' {
            in_quotes = !in_quotes;
        } else if ch == '#' && !in_quotes {
            break;
        }
        out.push(ch);
    }
    out.trim().to_string()
}

// =========================================================================
// 70-Class & PoE2 1.0.0c Accurate Linter
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LintSeverity {
    Error,
    Warning,
    Info,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LintDiagnostic {
    pub line_no: usize,
    pub severity: LintSeverity,
    pub code: String,
    pub message: String,
    pub suggestion: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LintReport {
    pub valid: bool,
    pub error_count: usize,
    pub warning_count: usize,
    pub rule_count: usize,
    pub diagnostics: Vec<LintDiagnostic>,
}

const VALID_POE2_CONDITIONS: &[&str] = &[
    "Class",
    "BaseType",
    "Rarity",
    "ItemLevel",
    "AreaLevel",
    "DropLevel",
    "Quality",
    "Sockets",
    "StackSize",
    "WaystoneTier",
    "GemLevel",
    "Height",
    "Width",
    "BaseArmour",
    "BaseEvasion",
    "BaseEnergyShield",
    "BaseWard",
    "BaseDefencePercentile",
    "UnidentifiedItemTier",
    "Identified",
    "Corrupted",
    "TwiceCorrupted",
    "CorruptedMods",
    "Mirrored",
    "FracturedItem",
    "AnyEnchantment",
    "HasEnchantment",
    "HasExplicitMod",
    "HasImplicitMod",
    "HasEaterOfWorldsImplicit",
    "HasSearingExarchImplicit",
    "IsVaalUnique",
    "HasVaalUniqueMod",
    "EnchantmentPassiveNode",
    "EnchantmentPassiveNum",
    "AlternateQuality",
    "TransfiguredGem",
    "BlightedMap",
    "UberBlightedMap",
    "ElderMap",
    "ShapedMap",
    "ZanaMemory",
    "Scourged",
    "Foulborn",
    "Waystone",
];

pub fn lint_filter(
    filter_text: &str,
    catalog: &FilterCatalog,
    sound_dir: Option<&Path>,
) -> LintReport {
    let rules = parse_filter_rules(filter_text);
    let mut diagnostics = Vec::new();
    let valid_cond_set: HashSet<&str> = VALID_POE2_CONDITIONS.iter().copied().collect();
    let valid_shapes: HashSet<&str> = OFFICIAL_ICON_SHAPES.iter().copied().collect();
    let valid_colors: HashSet<&str> = OFFICIAL_EFFECT_COLORS.iter().copied().collect();

    if rules.is_empty() {
        diagnostics.push(LintDiagnostic {
            line_no: 1, severity: LintSeverity::Error, code: "EMPTY_FILTER".into(),
            message: "过滤器缺少 Show 或 Hide 规则".into(), suggestion: None,
        });
    }
    for (i, line) in filter_text.lines().enumerate() {
        let code = strip_inline_comment(line.trim_start_matches('\u{feff}'));
        let mut words = code.split_whitespace();
        let Some(first) = words.next() else { continue };
        let error = if code.matches('"').count() % 2 != 0 {
            Some(("UNCLOSED_QUOTE", "请检查未闭合的引号"))
        } else if rules.first().is_some_and(|rule| i + 1 < rule.start_line) {
            Some(("OUTSIDE_RULE", "规则动作之前存在未识别指令"))
        } else if matches!(first, "Show" | "Hide" | "Minimal" | "Continue") && words.next().is_some() {
            Some(("INVALID_ACTION", "规则动作应单独占一行"))
        } else {
            None
        };
        if let Some((code, message)) = error {
            diagnostics.push(LintDiagnostic {
                line_no: i + 1, severity: LintSeverity::Error, code: code.into(),
                message: message.into(), suggestion: None,
            });
        }
    }

    for rule in &rules {
        if rule.action == FilterAction::Minimal {
            diagnostics.push(LintDiagnostic {
                line_no: rule.start_line,
                severity: LintSeverity::Error,
                code: "UNSUPPORTED_MINIMAL_ACTION".into(),
                message: "PoE2 1.0 不支持 Minimal 规则动作，游戏加载会直接报错".into(),
                suggestion: Some("请将 Minimal 替换为 Show 或 Hide".into()),
            });
        }
        for cond in &rule.conditions {
            // 1) Obsolete PoE1 keyword check
            if let Some((_, msg)) = POE1_OBSOLETE_KEYWORDS
                .iter()
                .find(|(k, _)| *k == cond.keyword)
            {
                diagnostics.push(LintDiagnostic {
                    line_no: cond.line_no,
                    severity: LintSeverity::Error,
                    code: "POE1_OBSOLETE_KEYWORD".into(),
                    message: format!("旧版 PoE1 关键词 `{}`: {}", cond.keyword, msg),
                    suggestion: None,
                });
                continue;
            }

            if !valid_cond_set.contains(cond.keyword.as_str()) {
                diagnostics.push(LintDiagnostic {
                    line_no: cond.line_no,
                    severity: LintSeverity::Error,
                    code: "UNKNOWN_CONDITION".into(),
                    message: format!("未知或不受支持的过滤条件关键词 `{}`", cond.keyword),
                    suggestion: None,
                });
                continue;
            }

            // 2) Class validation (substring when no ==, exact when ==)
            if cond.keyword == "Class" {
                let exact = cond.operator.as_deref() == Some("==");
                if cond.tokens.is_empty() {
                    diagnostics.push(LintDiagnostic {
                        line_no: cond.line_no,
                        severity: LintSeverity::Error,
                        code: "EMPTY_CLASS".into(),
                        message: "Class 条件缺少物品分类参数".into(),
                        suggestion: None,
                    });
                }
                for tok in &cond.tokens {
                    if !catalog.is_valid_class(tok, exact) {
                        diagnostics.push(LintDiagnostic {
                            line_no: cond.line_no,
                            severity: LintSeverity::Error,
                            code: "UNKNOWN_CLASS".into(),
                            message: format!("未知 PoE2 1.0 物品分类 `{}`", tok),
                            suggestion: Some("请检查拼写或对照官方 70 类列表".into()),
                        });
                    }
                }
            }

            // 3) BaseType 1.0.0c renamed check (`Crimson Oil/Resin/Thread -> Sanguar*`)
            if cond.keyword == "BaseType" {
                if cond.tokens.is_empty() {
                    diagnostics.push(LintDiagnostic {
                        line_no: cond.line_no,
                        severity: LintSeverity::Error,
                        code: "EMPTY_BASETYPE".into(),
                        message: "BaseType 条件缺少底材名称".into(),
                        suggestion: None,
                    });
                }
                for tok in &cond.tokens {
                    for &(old_name, new_name) in &RENAMED_1_0_BASETYPES {
                        if tok.eq_ignore_ascii_case(old_name) {
                            diagnostics.push(LintDiagnostic {
                                line_no: cond.line_no,
                                severity: LintSeverity::Error,
                                code: "RENAMED_1_0_BASETYPE".into(),
                                message: format!(
                                    "PoE2 1.0.0c 已将 `{}` 更名为 `{}`",
                                    old_name, new_name
                                ),
                                suggestion: Some(format!("替换为 \"{}\"", new_name)),
                            });
                        }
                    }
                }
            }

            // 4) Numeric conditions validation
            if matches!(
                cond.keyword.as_str(),
                "ItemLevel"
                    | "AreaLevel"
                    | "DropLevel"
                    | "Quality"
                    | "Sockets"
                    | "StackSize"
                    | "WaystoneTier"
                    | "GemLevel"
                    | "Height"
                    | "Width"
                    | "BaseArmour"
                    | "BaseEvasion"
                    | "BaseEnergyShield"
                    | "UnidentifiedItemTier"
            ) {
                let val_ok = cond
                    .tokens
                    .first()
                    .and_then(|s| s.parse::<i64>().ok())
                    .is_some();
                if !val_ok {
                    diagnostics.push(LintDiagnostic {
                        line_no: cond.line_no,
                        severity: LintSeverity::Error,
                        code: "INVALID_NUMERIC".into(),
                        message: format!("条件 `{}` 需要整数值", cond.keyword),
                        suggestion: None,
                    });
                }
            }

            // 5) Boolean conditions validation
            if matches!(
                cond.keyword.as_str(),
                "Identified"
                    | "Corrupted"
                    | "TwiceCorrupted"
                    | "Mirrored"
                    | "FracturedItem"
                    | "AnyEnchantment"
                    | "IsVaalUnique"
                    | "HasVaalUniqueMod"
            ) {
                let ok = cond
                    .tokens
                    .first()
                    .map(|s| s.eq_ignore_ascii_case("True") || s.eq_ignore_ascii_case("False"))
                    .unwrap_or(false);
                if !ok {
                    diagnostics.push(LintDiagnostic {
                        line_no: cond.line_no,
                        severity: LintSeverity::Error,
                        code: "INVALID_BOOLEAN".into(),
                        message: format!("布尔条件 `{}` 仅接受 True 或 False", cond.keyword),
                        suggestion: None,
                    });
                }
            }

            // 6) HasExplicitMod validation (supports `HasExplicitMod >= N "Mod1" "Mod2"` or `HasExplicitMod "Mod1"`)
            if cond.keyword == "HasExplicitMod" {
                let mut rest = cond.tokens.as_slice();
                if cond.operator.is_some() {
                    if rest.first().and_then(|s| s.parse::<usize>().ok()).is_some() {
                        rest = &rest[1..];
                    } else {
                        diagnostics.push(LintDiagnostic {
                            line_no: cond.line_no,
                            severity: LintSeverity::Error,
                            code: "INVALID_EXPLICIT_MOD_COUNT".into(),
                            message: "HasExplicitMod 使用比较符时必须紧跟整数数量（如 HasExplicitMod >= 2 \"...\"）".into(),
                            suggestion: None,
                        });
                    }
                }
                if rest.is_empty() {
                    diagnostics.push(LintDiagnostic {
                        line_no: cond.line_no,
                        severity: LintSeverity::Error,
                        code: "EMPTY_EXPLICIT_MOD".into(),
                        message: "HasExplicitMod 缺少词缀名称列表".into(),
                        suggestion: None,
                    });
                }
            }
        }

        // Validate style lines
        for (line_no, kw, toks) in &rule.style_lines {
            if matches!(kw.as_str(), "CustomAlertSound" | "CustomAlertSoundOptional")
                && !toks.first().is_some_and(|name| imports::safe_audio_path(name))
            {
                diagnostics.push(LintDiagnostic {
                    line_no: *line_no, severity: LintSeverity::Error, code: "INVALID_AUDIO_PATH".into(),
                    message: "音效必须使用过滤目录内的相对路径".into(), suggestion: None,
                });
                continue;
            }
            if matches!(kw.as_str(), "CustomAlertSound" | "CustomAlertSoundOptional")
                && !toks.first().is_some_and(|name| {
                    !name.is_empty() && !name.starts_with(['/', '\\']) && !name.contains(':')
                        && !name.split(['/', '\\']).any(|part| part == "..")
                })
            {
                diagnostics.push(LintDiagnostic {
                    line_no: *line_no, severity: LintSeverity::Error, code: "INVALID_AUDIO_PATH".into(),
                    message: "音效文件应使用过滤目录下的相对路径".into(), suggestion: None,
                });
                continue;
            }
            match kw.as_str() {
                "SetFontSize" => {
                    let sz = toks.first().and_then(|s| s.parse::<i32>().ok());
                    if !matches!(sz, Some(18..=45)) {
                        diagnostics.push(LintDiagnostic {
                            line_no: *line_no,
                            severity: LintSeverity::Error,
                            code: "INVALID_FONT_SIZE".into(),
                            message: "SetFontSize 必须在 18 到 45 之间".into(),
                            suggestion: Some("设置为 18..45 范围内的整数".into()),
                        });
                    }
                }
                "SetTextColor" | "SetBorderColor" | "SetBackgroundColor" => {
                    if !(3..=4).contains(&toks.len())
                        || !toks.iter().all(|t| t.parse::<u8>().is_ok())
                    {
                        diagnostics.push(LintDiagnostic {
                            line_no: *line_no,
                            severity: LintSeverity::Error,
                            code: "INVALID_COLOR".into(),
                            message: format!("{} 需要 3 或 4 个 0-255 RGBA 数值", kw),
                            suggestion: None,
                        });
                    }
                }
                "MinimapIcon" => {
                    if toks.first().map(|s| s.as_str()) == Some("-1") {
                        continue;
                    }
                    let size_ok = toks
                        .first()
                        .and_then(|s| s.parse::<u8>().ok())
                        .map(|n| n <= 2)
                        .unwrap_or(false);
                    let col_ok = toks
                        .get(1)
                        .map(|s| valid_colors.contains(s.as_str()))
                        .unwrap_or(false);
                    let shp_ok = toks
                        .get(2)
                        .map(|s| valid_shapes.contains(s.as_str()))
                        .unwrap_or(false);
                    if !size_ok || !col_ok || !shp_ok {
                        diagnostics.push(LintDiagnostic {
                            line_no: *line_no,
                            severity: LintSeverity::Error,
                            code: "INVALID_MINIMAP_ICON".into(),
                            message: format!("MinimapIcon 参数无效: {:?}", toks),
                            suggestion: Some(
                                "格式: MinimapIcon <0|1|2> <官方11色> <官方12形状>".into(),
                            ),
                        });
                    }
                }
                "PlayEffect" => {
                    if toks.first().map(|s| s.as_str()) == Some("None") {
                        continue;
                    }
                    let col_ok = toks
                        .first()
                        .map(|s| valid_colors.contains(s.as_str()))
                        .unwrap_or(false);
                    let temp_ok = toks
                        .get(1)
                        .map(|s| s == "Temp")
                        .unwrap_or(true);
                    if !col_ok || !temp_ok {
                        diagnostics.push(LintDiagnostic {
                            line_no: *line_no,
                            severity: LintSeverity::Error,
                            code: "INVALID_PLAY_EFFECT".into(),
                            message: format!("PlayEffect 参数无效: {:?}", toks),
                            suggestion: None,
                        });
                    }
                }
                "CustomAlertSound" => {
                    diagnostics.push(LintDiagnostic {
                        line_no: *line_no,
                        severity: LintSeverity::Warning,
                        code: "NON_OPTIONAL_CUSTOM_SOUND".into(),
                        message: "CustomAlertSound 在音频文件缺失时会导致游戏加载过滤失败".into(),
                        suggestion: Some("建议升级为 CustomAlertSoundOptional".into()),
                    });
                    if let (Some(dir), Some(fname)) = (sound_dir, toks.first()) {
                        if !dir.join(fname).is_file() {
                            diagnostics.push(LintDiagnostic {
                                line_no: *line_no,
                                severity: LintSeverity::Warning,
                                code: "MISSING_SOUND_FILE".into(),
                                message: format!("音效文件不存在: {}", fname),
                                suggestion: None,
                            });
                        }
                    }
                }
                "CustomAlertSoundOptional" => {
                    if let (Some(dir), Some(fname)) = (sound_dir, toks.first()) {
                        if !dir.join(fname).is_file() {
                            diagnostics.push(LintDiagnostic {
                                line_no: *line_no,
                                severity: LintSeverity::Warning,
                                code: "MISSING_SOUND_FILE".into(),
                                message: format!("可选音效文件缺失（游戏会安全跳过）: {}", fname),
                                suggestion: None,
                            });
                        }
                    }
                }
                _ => {}
            }
        }
    }

    let error_count = diagnostics
        .iter()
        .filter(|d| d.severity == LintSeverity::Error)
        .count();
    let warning_count = diagnostics
        .iter()
        .filter(|d| d.severity == LintSeverity::Warning)
        .count();

    LintReport {
        valid: error_count == 0,
        error_count,
        warning_count,
        rule_count: rules.len(),
        diagnostics,
    }
}

// =========================================================================
// Drop Simulator (with Continue Cascade & HasExplicitMod >= N)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SimulatedDropItem {
    pub class: String,
    pub base_type: String,
    pub rarity: String, // Normal | Magic | Rare | Unique
    #[serde(default = "default_ilvl")]
    pub item_level: i64,
    #[serde(default = "default_ilvl")]
    pub area_level: i64,
    #[serde(default)]
    pub drop_level: i64,
    #[serde(default)]
    pub quality: i64,
    #[serde(default)]
    pub sockets: i64,
    #[serde(default = "default_one")]
    pub stack_size: i64,
    #[serde(default)]
    pub waystone_tier: i64,
    #[serde(default)]
    pub gem_level: i64,
    #[serde(default = "default_one")]
    pub width: i64,
    #[serde(default = "default_one")]
    pub height: i64,
    #[serde(default)]
    pub base_armour: i64,
    #[serde(default)]
    pub base_evasion: i64,
    #[serde(default)]
    pub base_energy_shield: i64,
    #[serde(default)]
    pub unidentified_item_tier: i64,
    #[serde(default)]
    pub identified: bool,
    #[serde(default)]
    pub corrupted: bool,
    #[serde(default)]
    pub twice_corrupted: bool,
    #[serde(default)]
    pub mirrored: bool,
    #[serde(default)]
    pub fractured: bool,
    #[serde(default)]
    pub any_enchantment: bool,
    #[serde(default)]
    pub is_vaal_unique: bool,
    #[serde(default)]
    pub has_vaal_unique_mod: bool,
    #[serde(default)]
    pub explicit_mods: Vec<String>,
}

fn default_ilvl() -> i64 {
    82
}
fn default_one() -> i64 {
    1
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DropSimulationResult {
    pub matched: bool,
    pub action: FilterAction,
    pub matched_rule_indices: Vec<usize>,
    pub final_rule_comment: String,
    pub trace: Vec<String>,
    pub uncertain: bool,
    pub font_size: u8,
    pub text_color: [u8; 4],
    pub border_color: [u8; 4],
    pub bg_color: [u8; 4],
    pub minimap_icon: Option<String>,
    pub play_effect: Option<String>,
    pub alert_sound: Option<String>,
    pub drop_sound_disabled: bool,
}

fn rarity_rank(s: &str) -> i64 {
    match s.trim().to_ascii_lowercase().as_str() {
        "normal" | "普通" => 1,
        "magic" | "魔法" => 2,
        "rare" | "稀有" => 3,
        "unique" | "传奇" | "傳奇" => 4,
        _ => 1,
    }
}

fn eval_cmp(lhs: i64, op: Option<&str>, rhs: i64) -> bool {
    match op.unwrap_or("==") {
        "==" | "=" => lhs == rhs,
        "!=" => lhs != rhs,
        ">=" => lhs >= rhs,
        "<=" => lhs <= rhs,
        ">" => lhs > rhs,
        "<" => lhs < rhs,
        _ => lhs == rhs,
    }
}

fn eval_condition(cond: &ParsedCondition, item: &SimulatedDropItem) -> Option<bool> {
    let op = cond.operator.as_deref();
    Some(match cond.keyword.as_str() {
        "Class" => {
            let exact = op == Some("==");
            let item_cls = item.class.to_ascii_lowercase();
            let matched = cond.tokens.iter().any(|t| {
                let tl = t.to_ascii_lowercase();
                if exact { item_cls == tl } else { item_cls.contains(&tl) }
            });
            if op == Some("!=") { !matched } else { matched }
        }
        "BaseType" => {
            let exact = op == Some("==");
            let item_bt = item.base_type.to_ascii_lowercase();
            let matched = cond.tokens.iter().any(|t| {
                let tl = t.to_ascii_lowercase();
                if exact { item_bt == tl } else { item_bt.contains(&tl) }
            });
            if op == Some("!=") { !matched } else { matched }
        }
        "Rarity" => {
            let lhs = rarity_rank(&item.rarity);
            if op.is_some() {
                cond.tokens
                    .first()
                    .map(|t| eval_cmp(lhs, op, rarity_rank(t)))
                    .unwrap_or(false)
            } else {
                cond.tokens.iter().any(|t| rarity_rank(t) == lhs)
            }
        }
        "ItemLevel" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.item_level, op, n)).unwrap_or(false),
        "AreaLevel" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.area_level, op, n)).unwrap_or(false),
        "DropLevel" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.drop_level, op, n)).unwrap_or(false),
        "Quality" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.quality, op, n)).unwrap_or(false),
        "Sockets" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.sockets, op, n)).unwrap_or(false),
        "StackSize" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.stack_size, op, n)).unwrap_or(false),
        "WaystoneTier" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.waystone_tier, op, n)).unwrap_or(false),
        "GemLevel" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.gem_level, op, n)).unwrap_or(false),
        "Width" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.width, op, n)).unwrap_or(false),
        "Height" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.height, op, n)).unwrap_or(false),
        "BaseArmour" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.base_armour, op, n)).unwrap_or(false),
        "BaseEvasion" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.base_evasion, op, n)).unwrap_or(false),
        "BaseEnergyShield" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.base_energy_shield, op, n)).unwrap_or(false),
        "UnidentifiedItemTier" => cond.tokens.first().and_then(|s| s.parse().ok()).map(|n| eval_cmp(item.unidentified_item_tier, op, n)).unwrap_or(false),
        "Identified" => eval_bool(item.identified, cond.tokens.first()),
        "Corrupted" => eval_bool(item.corrupted, cond.tokens.first()),
        "TwiceCorrupted" => eval_bool(item.twice_corrupted, cond.tokens.first()),
        "Mirrored" => eval_bool(item.mirrored, cond.tokens.first()),
        "FracturedItem" => eval_bool(item.fractured, cond.tokens.first()),
        "AnyEnchantment" => eval_bool(item.any_enchantment, cond.tokens.first()),
        "IsVaalUnique" => eval_bool(item.is_vaal_unique, cond.tokens.first()),
        "HasVaalUniqueMod" => eval_bool(item.has_vaal_unique_mod, cond.tokens.first()),
        "HasExplicitMod" => {
            // Proper count evaluator for `HasExplicitMod >= N "ModA" "ModB"`
            let (target_op, target_n, mod_patterns) = if let Some(cmp_op) = op {
                if let Some(n) = cond.tokens.first().and_then(|s| s.parse::<i64>().ok()) {
                    (cmp_op, n, &cond.tokens[1..])
                } else {
                    (">=", 1, cond.tokens.as_slice())
                }
            } else {
                (">=", 1, cond.tokens.as_slice())
            };
            let matched_count = item
                .explicit_mods
                .iter()
                .filter(|m| {
                    let ml = m.to_ascii_lowercase();
                    mod_patterns
                        .iter()
                        .any(|pat| ml.contains(&pat.to_ascii_lowercase()))
                })
                .count() as i64;
            eval_cmp(matched_count, Some(target_op), target_n)
        }
        _ => return None,
    })
}

fn eval_bool(actual: bool, tok: Option<&String>) -> bool {
    match tok.map(|s| s.to_ascii_lowercase()).as_deref() {
        Some("true") => actual,
        Some("false") => !actual,
        _ => false,
    }
}

fn parse_rgba_tokens(toks: &[String]) -> Option<[u8; 4]> {
    if toks.len() < 3 {
        return None;
    }
    let r = toks[0].parse::<u8>().ok()?;
    let g = toks[1].parse::<u8>().ok()?;
    let b = toks[2].parse::<u8>().ok()?;
    let a = toks.get(3).and_then(|s| s.parse::<u8>().ok()).unwrap_or(255);
    Some([r, g, b, a])
}

pub fn simulate_drop(filter_text: &str, item: &SimulatedDropItem) -> DropSimulationResult {
    let rules = parse_filter_rules(filter_text);
    let mut result = DropSimulationResult {
        matched: false,
        action: FilterAction::Show,
        matched_rule_indices: Vec::new(),
        final_rule_comment: String::new(),
        trace: Vec::new(),
        uncertain: false,
        font_size: 32,
        text_color: [220, 220, 220, 255],
        border_color: [0, 0, 0, 0],
        bg_color: [0, 0, 0, 200],
        minimap_icon: None,
        play_effect: None,
        alert_sound: None,
        drop_sound_disabled: false,
    };

    for rule in &rules {
        let mut unknown = Vec::new();
        if rule.conditions.iter().all(|c| match eval_condition(c, item) {
            Some(pass) => pass,
            None => { unknown.push(c.keyword.as_str()); true }
        }) {
            if !unknown.is_empty() {
                result.uncertain = true;
                result.trace.push(format!("#{} 第 {} 行：模拟器未支持 {}，后续结果待游戏验证",
                    rule.index + 1, rule.start_line, unknown.join("、")));
                break;
            }
            let conditions = rule.conditions.iter().map(|c| format!("{} {}", c.keyword, c.raw_args))
                .collect::<Vec<_>>().join(" · ");
            result.trace.push(format!("#{} 第 {} 行 {:?} {} · {}{}",
                rule.index + 1, rule.start_line, rule.action, rule.comment,
                if conditions.is_empty() { "无条件" } else { &conditions },
                if rule.has_continue { " → Continue" } else { "" }));
            result.matched = true;
            result.action = rule.action.clone();
            result.matched_rule_indices.push(rule.index);
            result.final_rule_comment = rule.comment.clone();

            for (_, kw, toks) in &rule.style_lines {
                match kw.as_str() {
                    "SetFontSize" => {
                        if let Some(sz) = toks.first().and_then(|s| s.parse::<u8>().ok()) {
                            result.font_size = sz;
                        }
                    }
                    "SetTextColor" => {
                        if let Some(c) = parse_rgba_tokens(toks) {
                            result.text_color = c;
                        }
                    }
                    "SetBorderColor" => {
                        if let Some(c) = parse_rgba_tokens(toks) {
                            result.border_color = c;
                        }
                    }
                    "SetBackgroundColor" => {
                        if let Some(c) = parse_rgba_tokens(toks) {
                            result.bg_color = c;
                        }
                    }
                    "MinimapIcon" => {
                        if toks.first().map(|s| s.as_str()) == Some("-1") {
                            result.minimap_icon = None;
                        } else {
                            result.minimap_icon = Some(toks.join(" "));
                        }
                    }
                    "PlayEffect" => {
                        if toks.first().map(|s| s.as_str()) == Some("None") {
                            result.play_effect = None;
                        } else {
                            result.play_effect = Some(toks.join(" "));
                        }
                    }
                    "PlayAlertSound" | "PlayAlertSoundPositional" | "CustomAlertSound" | "CustomAlertSoundOptional" => {
                        result.alert_sound = Some(format!("{} {}", kw, toks.join(" ")));
                    }
                    "DisableDropSound" => {
                        result.drop_sound_disabled = true;
                    }
                    "EnableDropSound" => {
                        result.drop_sound_disabled = false;
                    }
                    _ => {}
                }
            }

            if !rule.has_continue {
                break;
            }
        }
    }

    result
}

// =========================================================================
// Third-Party `.filter` / `.zip` Importer & Visual Tree Editor
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ImportUpgradeOptions {
    #[serde(default = "default_true")]
    pub strip_third_party_banners: bool,
    #[serde(default = "default_true")]
    pub upgrade_1_0_basetypes: bool,
    #[serde(default = "default_true")]
    pub upgrade_optional_sound: bool,
    #[serde(default = "default_true")]
    pub compat_price_patch: bool,
    #[serde(default)]
    pub restyle_appearance: Option<FilterAppearanceConfig>,
}

fn default_true() -> bool {
    true
}

impl Default for ImportUpgradeOptions {
    fn default() -> Self {
        Self {
            strip_third_party_banners: true,
            upgrade_1_0_basetypes: true,
            upgrade_optional_sound: true,
            compat_price_patch: true,
            restyle_appearance: None,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FilterTreeRuleNode {
    pub index: usize,
    pub action: FilterAction,
    pub subgroup: String,
    pub comment: String,
    pub condition_count: usize,
    pub has_continue: bool,
    pub font_size: Option<u8>,
    pub raw_block: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FilterTreeGroup {
    pub group_name: String,
    pub rule_count: usize,
    pub rules: Vec<FilterTreeRuleNode>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ImportedFilterReport {
    pub filter_name: String,
    pub upgraded_filter_text: String,
    pub total_rules: usize,
    pub stripped_banner_lines: usize,
    pub upgraded_basetype_count: usize,
    pub upgraded_sound_directives: usize,
    pub normalized_font_sizes: usize,
    pub price_patch_converted_lines: usize,
    pub bundled_audio_files: Vec<String>,
    pub missing_audio_files: Vec<String>,
    pub tree_groups: Vec<FilterTreeGroup>,
}

fn is_third_party_banner_line(line: &str) -> bool {
    let t = line.trim();
    if !t.starts_with('#') {
        return false;
    }
    let low = t.to_ascii_lowercase();
    let markers = [
        "qq群",
        "q群",
        "交流群",
        "粉丝群",
        "微信",
        "公众号",
        "b站",
        "bilibili",
        "douyu",
        "huya",
        "twitch.tv",
        "discord.gg",
        "patreon.com",
        "filterblade",
        "neversink",
        "author:",
        "作者",
        "赞助",
        "爱发电",
        "afdian",
        "淘宝",
        "闲鱼",
        "易刷",
        "国服过滤",
        "版权所有",
    ];
    markers.iter().any(|m| low.contains(m))
}

const FILTER_TEXT_LIMIT: usize = 16 * 1024 * 1024;

fn decode_filter_text(bytes: &[u8]) -> Result<String, String> {
    if bytes.len() > FILTER_TEXT_LIMIT {
        return Err("单个过滤文件超过 16 MiB".into());
    }
    let encoding_error = || "过滤器文本编码无效，请另存为 UTF-8 或带 BOM 的 UTF-16".to_string();
    let text = if bytes.starts_with(&[0xff, 0xfe]) || bytes.starts_with(&[0xfe, 0xff]) {
        if bytes.len() % 2 != 0 {
            return Err(encoding_error());
        }
        let units: Vec<u16> = bytes[2..].chunks_exact(2).map(|b| {
            if bytes[0] == 0xff { u16::from_le_bytes([b[0], b[1]]) }
            else { u16::from_be_bytes([b[0], b[1]]) }
        }).collect();
        String::from_utf16(&units).map_err(|_| encoding_error())?
    } else {
        std::str::from_utf8(bytes).map_err(|_| encoding_error())?
            .trim_start_matches('\u{feff}').to_string()
    };
    if text.contains('\0') {
        return Err(encoding_error());
    }
    Ok(text)
}

/// Imports external `.filter` text OR `.zip` archive bytes with ZERO truncation (supports 2,000+ rules),
/// strips third-party banners, builds collapsible tree groups, audits bundled/missing audio files,
/// and applies 4-way PoE2 1.0 auto-upgrade + optional theme/voice/box-size restyling!
pub fn import_external_filter(
    input_bytes: &[u8],
    source_filename: &str,
    opts: &ImportUpgradeOptions,
) -> Result<ImportedFilterReport, String> {
    if let Some(cfg) = &opts.restyle_appearance {
        cfg.validate_audio()?;
    }
    let (filter_name, raw_text, mut bundled_audio) = if input_bytes.starts_with(b"PK\x03\x04") {
        let bundle = imports::resolve_zip(input_bytes, Some(0))?;
        (bundle.entry_name, bundle.text, bundle.original_sounds)
    } else {
        (source_filename.to_owned(), decode_filter_text(input_bytes)?, Vec::new())
    };

    bundled_audio.sort();
    bundled_audio.dedup();
    let bundled_lower: HashSet<String> = bundled_audio
        .iter()
        .map(|s| s.to_ascii_lowercase())
        .collect();

    // Step 1: Strip third-party author banners/QQ groups
    let mut stripped_banner_lines = 0usize;
    let mut cleaned_lines: Vec<String> = Vec::new();
    for line in raw_text.lines() {
        if opts.strip_third_party_banners && is_third_party_banner_line(line) {
            stripped_banner_lines += 1;
            continue;
        }
        cleaned_lines.push(line.to_string());
    }
    let cleaned_text = cleaned_lines.join("\n");

    // Step 2: Parse ALL rules with zero truncation
    let parsed_rules = parse_filter_rules(&cleaned_text);
    let first = parsed_rules.first().ok_or("未识别到 Show 或 Hide 规则")?;
    for (i, line) in cleaned_text.lines().enumerate() {
        let code = strip_inline_comment(line);
        if code.is_empty() { continue; }
        if code.split_whitespace().next() == Some("Import") {
            return Err(format!("第 {} 行引用其他过滤器，请先合并引用文件再导入", i + 1));
        }
        if i + 1 < first.start_line {
            return Err(format!("第 {} 行存在独立指令，请检查规则开头", i + 1));
        }
    }
    let mut upgraded_basetype_count = 0usize;
    let mut upgraded_sound_directives = 0usize;
    let mut normalized_font_sizes = 0usize;
    let mut price_patch_converted_lines = 0usize;
    let mut referenced_sounds: HashSet<String> = HashSet::new();

    let mut out = String::with_capacity(cleaned_text.len() + 4096);
    out.push_str("# =========================================================================\n");
    out.push_str("# PoE2 Lab 1.0 Imported & Upgraded Loot Filter\n");
    out.push_str(&format!("# Rules: {}\n", parsed_rules.len()));
    out.push_str("# =========================================================================\n\n");

    let mut group_map: BTreeMap<String, Vec<FilterTreeRuleNode>> = BTreeMap::new();
    let re_custom_sound = Regex::new(r#"^(\s*)CustomAlertSound(\s+.*)$"#).unwrap();
    let re_basetype_eq = Regex::new(r#"^(\s*BaseType)\s*==\s*(.+)$"#).unwrap();
    let re_fontsize = Regex::new(r#"^(\s*SetFontSize\s+)(\d+)(.*)$"#).unwrap();

    for rule in &parsed_rules {
        let is_hide = rule.action == FilterAction::Hide;
        let inferred_tier = infer_rule_tier(rule);
        let mut rebuilt_block = String::new();
        if !opts.strip_third_party_banners && !rule.comment.is_empty() {
            rebuilt_block.push_str(&format!("# {} - {}\n", rule.group, rule.subgroup));
        }

        let mut rule_font_size: Option<u8> = None;

        for raw_line in &rule.raw_lines {
            let mut line = if opts.strip_third_party_banners {
                let code = strip_inline_comment(raw_line);
                if code.is_empty() { continue; }
                format!("{}{}", &raw_line[..raw_line.len() - raw_line.trim_start().len()], code)
            } else {
                raw_line.clone()
            };

            // Some older filters used this individual base as a class.
            if opts.upgrade_1_0_basetypes
                && line.trim() == "Class \"Inscribed Ultimatum\""
            {
                line = line.replacen("Class", "BaseType", 1);
                upgraded_basetype_count += 1;
            }
            // 4-way upgrade #1: Crimson Oil/Resin/Thread -> Sanguar*
            if opts.upgrade_1_0_basetypes && line.split_whitespace().next() == Some("BaseType") {
                for &(old_bt, new_bt) in &RENAMED_1_0_BASETYPES {
                    if line.contains(old_bt) {
                        line = line.replace(old_bt, new_bt);
                        upgraded_basetype_count += 1;
                    }
                }
            }

            // 4-way upgrade #2: CustomAlertSound -> CustomAlertSoundOptional + sound audit
            if opts.upgrade_optional_sound {
                if let Some(caps) = re_custom_sound.captures(&line) {
                    line = format!("{}CustomAlertSoundOptional{}", &caps[1], &caps[2]);
                    upgraded_sound_directives += 1;
                }
            }
            if line.trim_start().starts_with("CustomAlertSound") {
                let toks = tokenize_filter_args(line.trim());
                if let Some(fname) = toks.get(1) {
                    let base = fname.replace('\\', "/").rsplit('/').next().unwrap_or(fname).to_string();
                    if !fname.starts_with("PoE2LabImport/") { referenced_sounds.insert(base); }
                }
            }

            // 4-way upgrade #3: Price-patch substring compatibility (remove `==` on BaseType)
            // Never broaden a third-party Hide from exact to substring matching.
            if opts.compat_price_patch && !is_hide {
                if let Some(caps) = re_basetype_eq.captures(&line) {
                    line = format!("{} {}", &caps[1], &caps[2]);
                    price_patch_converted_lines += 1;
                }
            }

            // Opt-in restyling shares the compiler's exact palette, effects and audio.
            // Preserve conditions and move Continue to the end, after the new style.
            if opts.restyle_appearance.is_some() && !is_hide
                && line.split_whitespace().next().is_some_and(is_style_keyword)
            {
                continue;
            }
            if let Some(caps) = re_fontsize.captures(&line) {
                if let Ok(size) = caps[2].parse::<u32>() {
                    let clamped = size.clamp(18, 45);
                    rule_font_size = Some(clamped as u8);
                    if size != clamped {
                        line = format!("{}{}{}", &caps[1], clamped, &caps[3]);
                        normalized_font_sizes += 1;
                    }
                }
            }

            rebuilt_block.push_str(&line);
            rebuilt_block.push('\n');
        }

        if let Some(cfg) = opts.restyle_appearance.as_ref().filter(|_| !is_hide) {
            rule_font_size = Some(cfg.effective_font_size(inferred_tier, false));
            append_style_lines(&mut rebuilt_block, inferred_tier, false, cfg, &mut HashSet::new());
            if rule.has_continue {
                rebuilt_block.push_str("    Continue\n");
            }
        }

        out.push_str(&rebuilt_block);
        out.push('\n');

        group_map
            .entry(rule.group.clone())
            .or_default()
            .push(FilterTreeRuleNode {
                index: rule.index,
                action: rule.action.clone(),
                subgroup: rule.subgroup.clone(),
                comment: rule.comment.clone(),
                condition_count: rule.conditions.len(),
                has_continue: rule.has_continue,
                font_size: rule_font_size,
                raw_block: rebuilt_block,
            });
    }

    let mut missing_audio_files: Vec<String> = referenced_sounds
        .into_iter()
        .filter(|s| !bundled_lower.contains(&s.to_ascii_lowercase()))
        .collect();
    missing_audio_files.sort();

    let mut tree_groups: Vec<FilterTreeGroup> = group_map
        .into_iter()
        .map(|(group_name, rules)| FilterTreeGroup {
            group_name,
            rule_count: rules.len(),
            rules,
        })
        .collect();
    tree_groups.sort_by_key(|group| group.rules[0].index);
    if opts.strip_third_party_banners {
        for (i, group) in tree_groups.iter_mut().enumerate() {
            group.group_name = format!("分组 {}", i + 1);
            for rule in &mut group.rules {
                rule.comment.clear();
                rule.subgroup.clear();
            }
        }
    }

    Ok(ImportedFilterReport {
        filter_name,
        upgraded_filter_text: out,
        total_rules: parsed_rules.len(),
        stripped_banner_lines,
        upgraded_basetype_count,
        upgraded_sound_directives,
        normalized_font_sizes,
        price_patch_converted_lines,
        bundled_audio_files: bundled_audio,
        missing_audio_files,
        tree_groups,
    })
}

fn infer_rule_tier(rule: &ParsedRule) -> FilterTierId {
    if rule.action == FilterAction::Hide {
        return FilterTierId::LowMisc;
    }
    let joined = rule.raw_lines.join(" ").to_ascii_lowercase();
    if joined.contains("mirror of kalandra") || joined.contains("divine orb") || joined.contains("hinekora") {
        return FilterTierId::T0MirrorDivine;
    }
    if joined.contains("rarity unique") {
        return FilterTierId::Unique;
    }
    if joined.contains("waystone") || joined.contains("tablet") || joined.contains("logbook") {
        return FilterTierId::MapsTablets;
    }
    if joined.contains("fractureditem") || joined.contains("unidentifieditemtier") {
        return FilterTierId::ExceptionalCraft;
    }
    if joined.contains("chaos orb") || joined.contains("annulment") {
        return FilterTierId::T2Chaos;
    }
    if joined.contains("exalted orb") {
        return FilterTierId::T3Exalt;
    }
    // Check font size hint
    for (_, kw, toks) in &rule.style_lines {
        if kw == "SetFontSize" {
            if let Some(sz) = toks.first().and_then(|s| s.parse::<u8>().ok()) {
                if sz >= 44 {
                    return FilterTierId::T0MirrorDivine;
                }
                if sz >= 41 {
                    return FilterTierId::T1HighDiv;
                }
                if sz >= 36 {
                    return FilterTierId::T2Chaos;
                }
            }
        }
    }
    FilterTierId::LowMisc
}

// =========================================================================
// CN `WeGameFilters\` Trap Detector & Migrator
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CnFilterEnvReport {
    pub poe2_docs_dir: String,
    pub cn_ini_present: bool,
    pub global_ini_present: bool,
    pub wegame_filters_dir: String,
    pub wegame_trap_detected: bool,
    pub trapped_filter_files: Vec<String>,
    pub active_root_filters: Vec<String>,
    pub recommendation: String,
}

/// Detects the CN WeGame `WeGameFilters\` subfolder trap + `poe2_production1_tc_Config.ini`.
pub fn detect_cn_filter_env(poe2_docs_dir: &Path) -> CnFilterEnvReport {
    let cn_ini = poe2_docs_dir.join("poe2_production1_tc_Config.ini");
    let global_ini = poe2_docs_dir.join("poe2_production_Config.ini");
    let wegame_dir = poe2_docs_dir.join("WeGameFilters");

    let trapped = migration::pending_filters(poe2_docs_dir);

    let mut root_filters = Vec::new();
    if poe2_docs_dir.is_dir() {
        if let Ok(rd) = fs::read_dir(poe2_docs_dir) {
            for ent in rd.flatten() {
                let p = ent.path();
                if p.extension()
                    .and_then(|e| e.to_str())
                    .map(|e| e.eq_ignore_ascii_case("filter"))
                    .unwrap_or(false)
                {
                    if let Some(n) = p.file_name().and_then(|x| x.to_str()) {
                        root_filters.push(n.to_string());
                    }
                }
            }
        }
    }
    root_filters.sort();

    let trap = !trapped.is_empty();
    let rec = if trap {
        "国服 WeGameFilters 内有待处理的过滤器。可将过滤器及其引用的同目录音效复制到文档根目录，保留原件。同名冲突或组合包请使用导入功能另存。".to_string()
    } else if cn_ini.is_file() {
        "已识别国服配置文件 poe2_production1_tc_Config.ini，可直接将过滤写入文档根目录。".to_string()
    } else {
        "标准 PoE2 文档过滤目录正常。".to_string()
    };

    CnFilterEnvReport {
        poe2_docs_dir: poe2_docs_dir.to_string_lossy().into_owned(),
        cn_ini_present: cn_ini.is_file(),
        global_ini_present: global_ini.is_file(),
        wegame_filters_dir: wegame_dir.to_string_lossy().into_owned(),
        wegame_trap_detected: trap,
        trapped_filter_files: trapped,
        active_root_filters: root_filters,
        recommendation: rec,
    }
}

// =========================================================================
// Unit Tests
// =========================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tier_sound_choice_legacy_defaults_precedence_and_roundtrip() {
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
        let tier = FilterTierId::T0MirrorDivine;
        let mut legacy = serde_json::to_value(&cfg).unwrap();
        legacy["tiers"][tier.key()].as_object_mut().unwrap().remove("sound_choice");
        legacy["tiers"][tier.key()].as_object_mut().unwrap().remove("sound_pack");
        let restored: FilterAppearanceConfig = serde_json::from_value(legacy).unwrap();
        assert_eq!(restored.effective_sound(tier), cfg.effective_sound(tier));
        assert_eq!(cfg.effective_sound(tier), TierSound::Voice("poe2lab_v_xinglan_sweet_t0.wav".into()));
        let spec = cfg.tiers.get_mut(tier.key()).unwrap();
        spec.builtin_sound_id = Some(12);
        spec.sound_choice = "builtin".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Builtin(12));
        cfg.tiers.get_mut(tier.key()).unwrap().sound_choice = "poe2lab_salvage".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Voice("poe2lab_salvage.mp3".into()));
        let saved: FilterAppearanceConfig = serde_json::from_str(&serde_json::to_string(&cfg).unwrap()).unwrap();
        assert_eq!(saved.effective_sound(tier), cfg.effective_sound(tier));
        cfg.voice_pack_id = "builtin".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Builtin(12));
        cfg.tiers.get_mut(tier.key()).unwrap().sound_choice = "none".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Silent);
        cfg.tiers.get_mut(tier.key()).unwrap().sound_choice = "builtin".into();
        cfg.voice_pack_id = "none".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Silent);
        cfg.voice_pack_id = "nuomi_cute".into();
        cfg.sound_volume = 0;
        assert_eq!(cfg.effective_sound(tier), TierSound::Silent);
        cfg.sound_volume = 170;
        let low = FilterTierId::LowMisc;
        assert_eq!(cfg.effective_sound(low), TierSound::Silent);
        cfg.tiers.get_mut(low.key()).unwrap().sound_choice = "poe2lab_gem_20".into();
        assert_eq!(cfg.effective_sound(low), TierSound::Voice("poe2lab_gem_20.mp3".into()));
        assert!(cfg.validate_audio().is_ok());
        for invalid in ["poe2lab_not_real", "poe2lab_salvage.mp3", "../poe2lab_quest", "x\"\nHide"] {
            cfg.tiers.get_mut(low.key()).unwrap().sound_choice = invalid.into();
            assert!(cfg.validate_audio().is_err());
            assert_eq!(cfg.effective_sound(low), TierSound::Silent);
        }
    }

    #[test]
    fn pinned_voice_resolves_auto_and_manual_without_overriding_global_mute_or_builtin() {
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
        let tier = FilterTierId::T0MirrorDivine;
        cfg.tiers.get_mut(tier.key()).unwrap().sound_pack = "nuomi_cute".into();
        assert_eq!(cfg.voice_pack_for_tier(tier), "nuomi_cute");
        assert_eq!(cfg.voice_pack_for_tier(FilterTierId::T2Chaos), "xinglan_sweet");
        assert_eq!(cfg.effective_sound(tier), TierSound::Voice("poe2lab_v_nuomi_cute_t0.wav".into()));
        cfg.tiers.get_mut(tier.key()).unwrap().sound_choice = "poe2lab_gem_20".into();
        cfg.voice_pack_id = "feiyue_mature".into();
        let restored: FilterAppearanceConfig = serde_json::from_value(serde_json::to_value(&cfg).unwrap()).unwrap();
        assert_eq!(restored.voice_pack_for_tier(tier), "nuomi_cute");
        assert_eq!(restored.voice_pack_for_tier(FilterTierId::T2Chaos), "feiyue_mature");
        let mut block = String::new();
        append_style_lines(&mut block, tier, false, &restored, &mut HashSet::new());
        assert!(block.contains("\"PoE2Lab_nuomi_cute/poe2lab_gem_20.mp3\""));
        cfg.voice_pack_id = "builtin".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Builtin(6));
        cfg.voice_pack_id = "none".into();
        assert_eq!(cfg.effective_sound(tier), TierSound::Silent);
        cfg.voice_pack_id = "xinglan_sweet".into();
        cfg.sound_volume = 0;
        assert_eq!(cfg.effective_sound(tier), TierSound::Silent);
        cfg.sound_volume = 180;
        for invalid in ["../nuomi_cute", "fake", "none", "builtin", "nuomi_cute/"] {
            cfg.tiers.get_mut(tier.key()).unwrap().sound_pack = invalid.into();
            assert!(cfg.validate_audio().is_err());
        }
    }

    #[test]
    fn import_restyle_respects_explicit_tier_voice_builtin_and_disabled() {
        let text = b"Show\n BaseType \"Divine Orb\"\n PlayAlertSound 1 20\nShow\n BaseType \"Chaos Orb\"\nShow\n BaseType \"Exalted Orb\"\n PlayAlertSound 9 40\n";
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
        cfg.sound_volume = 183;
        cfg.tiers.get_mut("t0_mirror_divine").unwrap().sound_choice = "poe2lab_jewel".into();
        let chaos = cfg.tiers.get_mut("t2_chaos").unwrap();
        chaos.sound_choice = "builtin".into();
        chaos.builtin_sound_id = Some(14);
        cfg.tiers.get_mut("t3_exalt").unwrap().sound_choice = "none".into();
        let opts = ImportUpgradeOptions { restyle_appearance: Some(cfg), ..Default::default() };
        let report = import_external_filter(text, "sample.filter", &opts).unwrap();
        let rules = &report.tree_groups[0].rules;
        assert!(rules[0].raw_block.contains("CustomAlertSoundOptional \"poe2lab_jewel.mp3\" 183"));
        assert!(rules[1].raw_block.contains("PlayAlertSound 14 183"));
        assert!(!rules[2].raw_block.contains("AlertSound"));
        assert_eq!(report.upgraded_filter_text.matches("AlertSound").count(), 2);
    }

    #[test]
    fn desktop_ids_and_six_audio_visual_presets_roundtrip() {
        for &preset in FilterPresetId::all() {
            assert_eq!(serde_json::to_value(preset).unwrap(), preset.id_str());
            assert_eq!(serde_json::from_value::<FilterPresetId>(serde_json::json!(preset.id_str())).unwrap(), preset);
        }
        let mut palettes = HashSet::new();
        let mut sounds = HashSet::new();
        for &theme in FilterThemeId::all() {
            let cfg = FilterAppearanceConfig::from_theme(theme);
            let mut style = String::new();
            append_style_lines(&mut style, FilterTierId::T0MirrorDivine, false, &cfg, &mut HashSet::new());
            palettes.insert(style.lines().find(|s| s.contains("SetTextColor")).unwrap().to_owned());
            sounds.insert(style.lines().find(|s| s.contains("AlertSound")).unwrap().split_whitespace()
                .nth(1).unwrap().to_owned());
        }
        assert_eq!((palettes.len(), sounds.len()), (6, 6));
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
        cfg.voice_pack_id = "builtin".into();
        cfg.sound_volume = 145;
        let spec = cfg.tiers.get_mut("t0_mirror_divine").unwrap();
        spec.builtin_sound_id = Some(16);
        spec.icon_shape = "Raindrop".into();
        spec.icon_color = "Cyan".into();
        let mut style = String::new();
        append_style_lines(&mut style, FilterTierId::T0MirrorDivine, false, &cfg, &mut HashSet::new());
        assert!(style.contains("PlayAlertSound 16 145"));
        assert!(style.contains("MinimapIcon 0 Cyan Raindrop"));
        cfg.voice_pack_id = "none".into();
        style.clear();
        append_style_lines(&mut style, FilterTierId::T0MirrorDivine, false, &cfg, &mut HashSet::new());
        assert!(!style.contains("AlertSound"));
    }

    #[test]
    fn import_preserves_priority_blank_lines_exact_matches_and_utf16() {
        let src = "Show # Z - test\n\n    BaseType == \"A#B\" # private\n    Continue\nHide # A\n    Class \"Rings\"\nShow # Z - other\n    SetFontSize 43\n";
        let opts = ImportUpgradeOptions { compat_price_patch: false, ..Default::default() };
        for big_endian in [false, true] {
            let bytes: Vec<u8> = "\u{feff}".encode_utf16().chain(src.encode_utf16())
                .flat_map(|s| if big_endian { s.to_be_bytes() } else { s.to_le_bytes() }).collect();
            let rep = import_external_filter(&bytes, "sample.filter", &opts).unwrap();
            assert_eq!(rep.total_rules, 3);
            assert_eq!(rep.tree_groups.len(), 2);
            assert_eq!(rep.tree_groups[0].rules[1].index, 2);
            assert!(rep.tree_groups[0].rules[0].has_continue);
            assert!(rep.upgraded_filter_text.contains("BaseType == \"A#B\""));
            assert!(!rep.upgraded_filter_text.contains("private"));
            assert!(rep.tree_groups[0].rules[0].comment.is_empty());
        }
        let cat = FilterCatalog::builtin();
        for invalid in ["", "# no action", "Show\n    BaseType \"a", "Show <\n", "Show\n    SetFontSize 55"] {
            assert!(!lint_filter(invalid, &cat, None).valid);
        }
        assert!(import_external_filter(b"Import \"other.filter\"\nShow\n", "test.filter", &opts).is_err());
    }

    #[test]
    fn restyling_uses_one_sound_keeps_continue_and_does_not_restyle_hide() {
        let src = b"Show\n BaseType == \"Divine Orb\"\n CustomAlertSound \"cue.wav\" 200\n PlayAlertSound 2 250\n Continue\nHide\n SetFontSize 20\n";
        let mut opts = ImportUpgradeOptions {
            restyle_appearance: Some(FilterAppearanceConfig::from_theme(FilterThemeId::ColorblindHighContrast)),
            compat_price_patch: false,
            ..Default::default()
        };
        let report = import_external_filter(src, "test.filter", &opts).unwrap();
        let text = report.upgraded_filter_text;
        assert_eq!(text.matches("AlertSound").count(), 1);
        assert!(text.contains("PlayAlertSound 6 300\n    Continue"));
        assert!(text.contains("Hide\n SetFontSize 20"));
        assert!(text.contains("BaseType == \"Divine Orb\""));
        opts.restyle_appearance.as_mut().unwrap().voice_pack_id = "none".into();
        let report = import_external_filter(src, "test.filter", &opts).unwrap();
        assert!(!report.upgraded_filter_text.contains("AlertSound"));
        assert!(report.upgraded_filter_text.contains("MinimapIcon 0 Yellow Star"));
    }

    #[test]
    #[ignore = "optional local read-only .filter collection check"]
    fn collection_filter_order_and_lint() {
        let mut dirs = vec![PathBuf::from(std::env::var_os("POE2LAB_FILTER_SAMPLES").unwrap())];
        let mut totals = (0, 0, 0);
        let mut errors = BTreeMap::new();
        let cat = FilterCatalog::builtin();
        let opts = ImportUpgradeOptions { compat_price_patch: false, ..Default::default() };
        while let Some(dir) = dirs.pop() {
            for entry in fs::read_dir(dir).unwrap().flatten() {
                let kind = entry.file_type().unwrap();
                if kind.is_dir() { dirs.push(entry.path()); continue; }
                if !kind.is_file() || !entry.file_name().to_string_lossy().to_lowercase().ends_with(".filter") { continue; }
                let bundle = resolve_filter_path(&entry.path(), None).unwrap();
                let report = import_external_filter(bundle.text.as_bytes(), "sample.filter", &opts).unwrap();
                let mut blocks = report.tree_groups.iter().flat_map(|g| &g.rules).collect::<Vec<_>>();
                blocks.sort_by_key(|rule| rule.index);
                let text = blocks.iter().map(|rule| rule.raw_block.as_str()).collect::<Vec<_>>().join("\n");
                let lint = lint_filter(&text, &cat, None);
                assert_eq!(lint.rule_count, report.total_rules);
                totals.0 += 1;
                totals.1 += lint.rule_count;
                totals.2 += usize::from(lint.valid);
                for d in lint.diagnostics {
                    if matches!(d.severity, LintSeverity::Error) {
                        *errors.entry(d.code).or_insert(0) += 1;
                    }
                }
            }
        }
        eprintln!("filters: {}, rules: {}, lint ok: {}, errors: {:?}", totals.0, totals.1, totals.2, errors);
        assert!(totals.0 > 0);
        assert_eq!(totals.2, totals.0, "every imported filter must pass lint: {errors:?}");
    }

    #[test]
    fn all_8_presets_x_6_themes_compile_and_lint_zero_errors() {
        let catalog = FilterCatalog::builtin();
        assert_eq!(FilterPresetId::all().len(), 8);
        assert_eq!(FilterThemeId::all().len(), 6);
        assert_eq!(OFFICIAL_ICON_SHAPES.len(), 12);
        assert_eq!(OFFICIAL_POE2_CLASSES.len(), 68);
        assert_eq!(list_voice_packs().len(), 5);

        let mut combo_count = 0usize;
        for &preset in FilterPresetId::all() {
            for &theme in FilterThemeId::all() {
                let cfg = FilterAppearanceConfig::from_theme(theme);
                let res = compile_official_filter(&FilterCompileRequest {
                    preset,
                    appearance: cfg,
                    rates: MarketRates::default(),
                    custom_rules: vec![],
                });
                assert!(res.rule_count >= 15, "preset {:?} too few rules", preset);
                assert!(!res.filter_text.contains("\nMinimal\n"), "PoE2 1.0 does not support Minimal");
                assert!(!res.filter_text.contains("\"Soul Cores\""), "Class must use Augment");
                assert!(!res.filter_text.contains("\"Socketable\""), "Class must use Augment");
                // Zero third-party branding strings!
                let low = res.filter_text.to_ascii_lowercase();
                assert!(!low.contains("neversink"));
                assert!(!low.contains("filterblade"));
                assert!(!low.contains("qq群"));

                let report = lint_filter(&res.filter_text, &catalog, None);
                assert!(
                    report.valid,
                    "Preset {:?} x Theme {:?} failed lint: {:?}",
                    preset, theme, report.diagnostics
                );
                assert_eq!(report.error_count, 0);
                combo_count += 1;
            }
        }
        assert_eq!(combo_count, 48);
    }

    #[test]
    fn hide_blocks_never_enlarged_even_in_elder_xl() {
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ColorblindHighContrast);
        cfg.box_size_preset = BoxSizePreset::ElderXl;
        cfg.font_size_offset = 10;
        cfg.jackpot_boost = 5;
        assert!(cfg.effective_font_size(FilterTierId::T0MirrorDivine, false) >= 42);
        assert!(cfg.effective_font_size(FilterTierId::LowMisc, true) <= 24);
    }

    #[test]
    fn simulator_supports_1_0_syntax_and_has_explicit_mod_count() {
        let filter = r#"
# Test - High Mod Rare
Show
    Class "Ring"
    Rarity Rare
    HasExplicitMod >= 2 "Life" "Resistance" "Speed"
    UnidentifiedItemTier == 0
    SetFontSize 42
    SetTextColor 255 215 0 255
    MinimapIcon 0 Yellow Star
    PlayEffect Yellow

# Test - Fallback
Hide
    SetFontSize 20
"#;
        let catalog = FilterCatalog::builtin();
        let report = lint_filter(filter, &catalog, None);
        assert!(report.valid, "{:?}", report.diagnostics);

        let good_ring = SimulatedDropItem {
            class: "Rings".into(), // substring match `Class "Ring"`!
            base_type: "Breach Ring".into(),
            rarity: "Rare".into(),
            item_level: 82,
            area_level: 82,
            drop_level: 70,
            quality: 0,
            sockets: 0,
            stack_size: 1,
            waystone_tier: 0,
            gem_level: 0,
            width: 1,
            height: 1,
            base_armour: 0,
            base_evasion: 0,
            base_energy_shield: 0,
            unidentified_item_tier: 0,
            identified: true,
            corrupted: false,
            twice_corrupted: false,
            mirrored: false,
            fractured: false,
            any_enchantment: false,
            is_vaal_unique: false,
            has_vaal_unique_mod: false,
            explicit_mods: vec!["+80 to maximum Life".into(), "+42% to Fire Resistance".into()],
        };
        let sim = simulate_drop(filter, &good_ring);
        assert!(sim.matched);
        assert_eq!(sim.action, FilterAction::Show);
        assert_eq!(sim.font_size, 42);

        let weak_ring = SimulatedDropItem {
            explicit_mods: vec!["+80 to maximum Life".into()],
            ..good_ring
        };
        let sim2 = simulate_drop(filter, &weak_ring);
        assert_eq!(sim2.action, FilterAction::Hide);
    }

    #[test]
    fn third_party_importer_strips_banners_upgrades_1_0_and_preserves_500_plus_rules() {
        let mut big = String::new();
        big.push_str("# 作者: 某第三方大佬 QQ群: 123456789 欢迎加入\n");
        big.push_str("# Generated by FilterBlade / NeverSink\n");
        big.push_str("# 1.0 Legacy - Crimson Materials\n");
        big.push_str("Show\n");
        big.push_str("    BaseType == \"Crimson Oil\" \"Crimson Resin\" \"Crimson Thread\"\n");
        big.push_str("    CustomAlertSound \"drop_high.wav\" 250\n");
        big.push_str("    SetFontSize 38\n\n");

        for i in 0..550 {
            big.push_str(&format!("# Group{} - Sub{}\n", i % 10, i));
            big.push_str("Show\n");
            big.push_str("    Class \"Stackable Currency\"\n");
            big.push_str("    BaseType == \"Chaos Orb\"\n");
            big.push_str("    SetFontSize 36\n\n");
        }

        let mut opts = ImportUpgradeOptions::default();
        let mut style = FilterAppearanceConfig::from_theme(FilterThemeId::NeonLoot);
        style.voice_pack_id = "beibei_dongbei".to_string();
        opts.restyle_appearance = Some(style);

        let rep = import_external_filter(big.as_bytes(), "legacy.filter", &opts).unwrap();
        assert_eq!(rep.total_rules, 551);
        assert_eq!(rep.stripped_banner_lines, 2);
        assert_eq!(rep.upgraded_basetype_count, 3);
        assert_eq!(rep.upgraded_sound_directives, 1);
        assert_eq!(rep.price_patch_converted_lines, 551);
        assert!(rep.upgraded_filter_text.contains("Sanguar Oil"));
        assert!(rep.upgraded_filter_text.contains("Sanguar Resin"));
        assert!(rep.upgraded_filter_text.contains("Sanguar Thread"));
        assert!(!rep.upgraded_filter_text.contains("QQ群"));
        assert!(!rep.upgraded_filter_text.contains("FilterBlade"));
        assert!(rep.upgraded_filter_text.contains("CustomAlertSoundOptional"));
        assert!(rep.upgraded_filter_text.contains("poe2lab_v_beibei_dongbei_"));
        assert!(rep.missing_audio_files.contains(&"drop_high.wav".to_string()));
        assert_eq!(rep.tree_groups.len(), 11);
    }

    #[test]
    fn cn_wegame_trap_detector_works() {
        let tmp = std::env::temp_dir().join("poe2lab_test_cn_trap");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("WeGameFilters")).unwrap();
        fs::write(tmp.join("poe2_production1_tc_Config.ini"), "[DISPLAY]\n").unwrap();
        fs::write(tmp.join("WeGameFilters").join("my_old.filter"), "Show\n").unwrap();

        let rep = detect_cn_filter_env(&tmp);
        assert!(rep.cn_ini_present);
        assert!(rep.wegame_trap_detected);
        assert_eq!(rep.trapped_filter_files, vec!["my_old.filter".to_string()]);

        let migrated = migrate_cn_wegame_filters(&tmp).unwrap();
        assert_eq!(migrated.len(), 1);
        assert!(tmp.join("my_old.filter").is_file());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn loads_real_filter_catalog_and_imports_zip_archive_with_audio_audit() {
        let cat_path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../../overlay_desktop/assets/filter_catalog.json");
        if cat_path.is_file() {
            let cat = FilterCatalog::load_from_json_path(&cat_path).unwrap();
            assert!(cat.is_valid_class("Waystones", true));
            assert!(cat.is_valid_class("Wombgifts", true));
            assert!(cat.is_known_basetype("Divine Orb", true));
            assert!(cat.is_known_basetype("Sanguar Oil", true));
        }

        // Build an in-memory ZIP archive containing a .filter + 1 bundled .wav file
        let mut zip_buf = Cursor::new(Vec::new());
        {
            let mut zw = zip::ZipWriter::new(&mut zip_buf);
            let opts = zip::write::SimpleFileOptions::default();
            zw.start_file("MyFilter/pack.filter", opts).unwrap();
            std::io::Write::write_all(
                &mut zw,
                b"# Currency - Jackpot\nShow\n    BaseType == \"Divine Orb\"\n    CustomAlertSound \"divine.wav\" 280\n    SetFontSize 44\n\n# Currency - Missing\nShow\n    BaseType == \"Chaos Orb\"\n    CustomAlertSound \"missing_clip.wav\" 220\n    SetFontSize 36\n",
            )
            .unwrap();
            zw.start_file("MyFilter/divine.wav", opts).unwrap();
            std::io::Write::write_all(&mut zw, b"RIFF0000WAVE").unwrap();
            zw.finish().unwrap();
        }
        let rep = import_external_filter(
            zip_buf.get_ref(),
            "bundle.zip",
            &ImportUpgradeOptions::default(),
        )
        .unwrap();
        assert_eq!(rep.filter_name, "pack.filter");
        assert_eq!(rep.total_rules, 2);
        assert_eq!(rep.upgraded_sound_directives, 2);
        assert_eq!(rep.bundled_audio_files, vec!["divine.wav".to_string()]);
        assert_eq!(rep.missing_audio_files, vec!["missing_clip.wav".to_string()]);
    }
}
