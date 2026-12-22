"""流放实验室 PoE2 1.0 · 游戏内中文市集搜索与实时双语转译引擎（100% 合规：零内存读取、零进程注入）。

核心能力：
1. 离线秒级双语检索：内置 4,381 件 PoE2 1.0 官方物品（99.9% 简中覆盖 + 俗称别名）与 9,456 条官方 Trade2 词缀（99.2% 简中覆盖 + 玩家简称同义词）。
2. 全功能 1.0 Trade2 筛选构建器：支持 68 类官方装备分类、稀有度、物等/品质、武器 DPS/pDPS/eDPS/攻速/暴击、防具护甲/闪避/护盾/精魂/插槽、终局引路石阶位、宝石等级/插槽、腐化/分裂/亵渎状态、多词缀组（AND / 至少满足 COUNT / 排除 NOT）与价格/币种/上架时间/卖家筛选。
3. 实时结果全中文卡片转译：把国际服英文挂单的装备名、底材、基底/附魔/符文/分裂/显性/亵渎词缀按 9,456 条官方模板自动还原为简体中文（并保留英文原文供一键切换「简体 / 中英双语」），自动计算 pDPS / eDPS / 实时 D:E 折算价与相对上架时间。
4. 零额外搜索分页（内存缓存 query_id + result_ids，支持「加载更多」免重查防 429）+ 常用 1.0 快捷预设 + 本地收藏夹与最近搜索历史。
"""
from __future__ import annotations

import json
import math
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config_store import ConfigStore, DEFAULT_CONFIG
from price_engine import _to_stat_filter, denoise_trade_listings, score_item_mods
from trade_client import (
    TradeClient,
    _TRADE_CUR_SHORT,
    _http_json_with_headers,
    build_trade2_stat_filter,
    format_trade_network_error,
    parse_item_clipboard,
    resolve_unique_for_realm,
    sync_trade_net_config_from_store,
    translate_item_text_for_realm,
)

# 确保 ConfigStore.update() 支持持久化卖家黑名单（无需修改 config_store.py）
DEFAULT_CONFIG.setdefault("market_blacklist", [])


def _resource_path(rel: str) -> Path:
    mod_dir = Path(__file__).resolve().parent
    candidates: list[Path] = [
        mod_dir / rel,
        mod_dir.parent / rel,
    ]
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(Path(meipass) / rel)
        candidates.append(Path(sys.executable).resolve().parent / rel)
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


# ---------------------------------------------------------------------------
# 官方 PoE2 1.0 全量筛选元信息（100% 校验自 https://www.pathofexile.com/api/trade2/data/filters）
# ---------------------------------------------------------------------------
MARKET_CATEGORIES: list[dict[str, Any]] = [
    {"group": "不限", "options": [{"id": "", "cn": "全部物品类型", "en": "Any"}]},
    {
        "group": "武器 · 远程与施法",
        "options": [
            {"id": "weapon", "cn": "任意武器", "en": "Any Weapon"},
            {"id": "weapon.ranged", "cn": "任意远程武器", "en": "Any Ranged Weapon"},
            {"id": "weapon.bow", "cn": "弓", "en": "Bow"},
            {"id": "weapon.crossbow", "cn": "战弩 / 十字弓", "en": "Crossbow"},
            {"id": "weapon.caster", "cn": "任意法术武器", "en": "Any Caster Weapon"},
            {"id": "weapon.wand", "cn": "法杖", "en": "Wand"},
            {"id": "weapon.sceptre", "cn": "权杖 / 短杖", "en": "Sceptre"},
            {"id": "weapon.staff", "cn": "长杖", "en": "Staff"},
            {"id": "weapon.trap", "cn": "陷阱 · 1.0新", "en": "Trap"},
            {"id": "weapon.rod", "cn": "钓鱼竿", "en": "Fishing Rod"},
        ],
    },
    {
        "group": "武器 · 近战与变形",
        "options": [
            {"id": "weapon.warstaff", "cn": "细杖 / 节杖", "en": "Quarterstaff"},
            {"id": "weapon.spear", "cn": "战矛 / 长锋", "en": "Spear"},
            {"id": "weapon.talisman", "cn": "魔符 (德鲁伊)", "en": "Talisman"},
            {"id": "weapon.unarmed", "cn": "空手 / 徒手", "en": "Unarmed"},
            {"id": "weapon.onemace", "cn": "单手锤", "en": "One-Handed Mace"},
            {"id": "weapon.twomace", "cn": "双手锤", "en": "Two-Handed Mace"},
            {"id": "weapon.onesword", "cn": "单手剑", "en": "One-Handed Sword"},
            {"id": "weapon.twosword", "cn": "双手剑", "en": "Two-Handed Sword"},
            {"id": "weapon.oneaxe", "cn": "单手斧", "en": "One-Handed Axe"},
            {"id": "weapon.twoaxe", "cn": "双手斧", "en": "Two-Handed Axe"},
            {"id": "weapon.claw", "cn": "爪", "en": "Claw"},
            {"id": "weapon.dagger", "cn": "匕首", "en": "Dagger"},
            {"id": "weapon.flail", "cn": "连枷", "en": "Flail"},
            {"id": "weapon.onemelee", "cn": "任意单手近战", "en": "Any One-Handed Melee"},
            {"id": "weapon.twomelee", "cn": "任意双手近战", "en": "Any Two-Handed Melee"},
        ],
    },
    {
        "group": "防具与副手",
        "options": [
            {"id": "armour", "cn": "任意防具", "en": "Any Armour"},
            {"id": "armour.helmet", "cn": "头盔", "en": "Helmet"},
            {"id": "armour.chest", "cn": "胸甲", "en": "Body Armour"},
            {"id": "armour.gloves", "cn": "手套", "en": "Gloves"},
            {"id": "armour.boots", "cn": "鞋子", "en": "Boots"},
            {"id": "armour.quiver", "cn": "箭袋", "en": "Quiver"},
            {"id": "armour.focus", "cn": "法器", "en": "Focus"},
            {"id": "armour.shield", "cn": "任意盾牌", "en": "Any Shield"},
            {"id": "armour.towershield", "cn": "塔盾", "en": "Tower Shield"},
            {"id": "armour.targe", "cn": "圆盾", "en": "Targe"},
            {"id": "armour.crestshield", "cn": "纹章盾", "en": "Crest Shield"},
            {"id": "armour.buckler", "cn": "轻盾", "en": "Buckler"},
        ],
    },
    {
        "group": "首饰 · 珠宝 · 药剂",
        "options": [
            {"id": "accessory", "cn": "任意首饰", "en": "Any Accessory"},
            {"id": "accessory.amulet", "cn": "项链 / 护身符", "en": "Amulet"},
            {"id": "accessory.ring", "cn": "戒指", "en": "Ring"},
            {"id": "accessory.belt", "cn": "腰带", "en": "Belt"},
            {"id": "jewel", "cn": "珠宝", "en": "Any Jewel"},
            {"id": "flask", "cn": "任意药剂 / 咒符", "en": "Any Flask"},
            {"id": "flask.life", "cn": "生命药剂", "en": "Life Flask"},
            {"id": "flask.mana", "cn": "魔力药剂", "en": "Mana Flask"},
            {"id": "flask.charm", "cn": "咒符 / 护符", "en": "Charm"},
        ],
    },
    {
        "group": "终局 · 宝石 · 通货",
        "options": [
            {"id": "map", "cn": "任意终局地图 / 门票", "en": "Any Endgame Item"},
            {"id": "map.waystone", "cn": "引路石 (换界石)", "en": "Waystone"},
            {"id": "map.tablet", "cn": "先驱碑牌 (石板)", "en": "Tablet"},
            {"id": "map.fragment", "cn": "地图碎片 / Boss门票", "en": "Map Fragment"},
            {"id": "map.bosskey", "cn": "巅峰首领门票", "en": "Pinnacle Key"},
            {"id": "map.breachstone", "cn": "裂隙石", "en": "Breachstone"},
            {"id": "map.logbook", "cn": "探险日志", "en": "Logbook"},
            {"id": "map.barya", "cn": "试炼硬币 (Barya)", "en": "Barya"},
            {"id": "map.ultimatum", "cn": "混沌试炼门票", "en": "Ultimatum Key"},
            {"id": "card", "cn": "命运卡", "en": "Divination Card"},
            {"id": "sanctum.relic", "cn": "圣所遗物", "en": "Relic"},
            {"id": "gem", "cn": "任意宝石", "en": "Any Gem"},
            {"id": "gem.activegem", "cn": "技能宝石", "en": "Skill Gem"},
            {"id": "gem.supportgem", "cn": "辅助宝石", "en": "Support Gem"},
            {"id": "gem.metagem", "cn": "精魂 / 元宝石", "en": "Meta Gem"},
            {"id": "currency", "cn": "任意通货", "en": "Any Currency"},
            {"id": "currency.omen", "cn": "预兆 (Omen)", "en": "Omen"},
            {"id": "currency.socketable", "cn": "任意镶嵌物 (符文/核心)", "en": "Any Augment"},
            {"id": "currency.rune", "cn": "符文", "en": "Rune"},
            {"id": "currency.soulcore", "cn": "灵魂核心", "en": "Soul Core"},
            {"id": "currency.idol", "cn": "神像", "en": "Idol"},
        ],
    },
]

MARKET_RARITIES: list[dict[str, str]] = [
    {"id": "", "cn": "不限稀有度", "en": "Any"},
    {"id": "unique", "cn": "传奇暗金", "en": "Unique"},
    {"id": "rare", "cn": "稀有 (黄装)", "en": "Rare"},
    {"id": "magic", "cn": "魔法 (蓝装)", "en": "Magic"},
    {"id": "normal", "cn": "普通 (白底)", "en": "Normal"},
    {"id": "nonunique", "cn": "非传奇", "en": "Any Non-Unique"},
    {"id": "uniquefoil", "cn": "闪光传奇 (Foil)", "en": "Unique (Foil)"},
]

MARKET_STATUSES: list[dict[str, str]] = [
    {"id": "securable", "cn": "仅异步直购 (传送藏身处秒买)", "en": "Instant Buyout"},
    {"id": "available", "cn": "直购 + 在线面交 (推荐)", "en": "Instant Buyout & In Person"},
    {"id": "onlineleague", "cn": "仅当前赛区在线面交", "en": "Online in League"},
    {"id": "online", "cn": "在线面交 (全赛区)", "en": "Online"},
    {"id": "any", "cn": "全部 (含离线)", "en": "Any"},
]

MARKET_CURRENCIES: list[dict[str, str]] = [
    {"id": "", "cn": "不限 (按崇高 E 折算)", "en": "Exalted Equivalent"},
    {"id": "exalted_divine", "cn": "崇高石或神圣石 (E/D)", "en": "Exalted or Divine"},
    {"id": "exalted", "cn": "仅崇高石 (E)", "en": "Exalted Orb"},
    {"id": "divine", "cn": "仅神圣石 (D)", "en": "Divine Orb"},
    {"id": "chaos", "cn": "仅混沌石 (C)", "en": "Chaos Orb"},
    {"id": "annul", "cn": "剥离石", "en": "Orb of Annulment"},
    {"id": "vaal", "cn": "瓦尔宝珠", "en": "Vaal Orb"},
    {"id": "alch", "cn": "点金石", "en": "Orb of Alchemy"},
    {"id": "regal", "cn": "富豪石", "en": "Regal Orb"},
    {"id": "transmute", "cn": "蜕变石", "en": "Orb of Transmutation"},
    {"id": "aug", "cn": "增幅石", "en": "Orb of Augmentation"},
    {"id": "mirror", "cn": "卡兰德的魔镜", "en": "Mirror"},
]

MARKET_INDEXED_OPTIONS: list[dict[str, str]] = [
    {"id": "", "cn": "不限上架时间", "en": "Any Time"},
    {"id": "1hour", "cn": "1 小时内", "en": "1 Hour"},
    {"id": "3hours", "cn": "3 小时内", "en": "3 Hours"},
    {"id": "12hours", "cn": "12 小时内", "en": "12 Hours"},
    {"id": "1day", "cn": "1 天内", "en": "1 Day"},
    {"id": "3days", "cn": "3 天内", "en": "3 Days"},
    {"id": "1week", "cn": "1 周内", "en": "1 Week"},
    {"id": "2weeks", "cn": "2 周内", "en": "2 Weeks"},
    {"id": "1month", "cn": "1 个月内", "en": "1 Month"},
    {"id": "2months", "cn": "2 个月内", "en": "2 Months"},
]

MARKET_SALE_TYPES: list[dict[str, str]] = [
    {"id": "", "cn": "仅一口价 / 标价", "en": "Buyout or Fixed Price"},
    {"id": "any", "cn": "全部 (含无标价)", "en": "Any"},
    {"id": "priced_with_info", "cn": "带标价备注", "en": "Price with Note"},
    {"id": "unpriced", "cn": "仅无标价 / 面议", "en": "No Listed Price"},
]

MARKET_ULTIMATUM_HINTS: list[dict[str, str]] = [
    {"id": "", "cn": "不限试炼提示", "en": "Any"},
    {"id": "Victorious", "cn": "凯旋 (Victorious)", "en": "Victorious"},
    {"id": "Cowardly", "cn": "怯懦 (Cowardly)", "en": "Cowardly"},
    {"id": "Deadly", "cn": "致命 (Deadly)", "en": "Deadly"},
]

MARKET_SORT_OPTIONS: list[dict[str, str]] = [
    {"id": "price_asc", "cn": "价格从低到高", "en": "Price ↑"},
    {"id": "price_desc", "cn": "价格从高到低", "en": "Price ↓"},
    {"id": "statgroup_0_desc", "cn": "按加权总分 ↓", "en": "Weighted Sum ↓"},
    {"id": "indexed_desc", "cn": "最新上架优先", "en": "Newest"},
    {"id": "dps_desc", "cn": "总 DPS 从高到低", "en": "DPS ↓"},
    {"id": "pdps_desc", "cn": "物理 pDPS 从高到低", "en": "pDPS ↓"},
    {"id": "edps_desc", "cn": "元素 eDPS 从高到低", "en": "eDPS ↓"},
    {"id": "damage_desc", "cn": "单次伤害 ↓", "en": "Damage ↓"},
    {"id": "aps_desc", "cn": "攻速 ↓", "en": "APS ↓"},
    {"id": "crit_desc", "cn": "暴击率 ↓", "en": "Crit ↓"},
    {"id": "es_desc", "cn": "能量护盾 ↓", "en": "ES ↓"},
    {"id": "ev_desc", "cn": "闪避值 ↓", "en": "Evasion ↓"},
    {"id": "ar_desc", "cn": "护甲值 ↓", "en": "Armour ↓"},
    {"id": "ward_desc", "cn": "符文结界 ↓", "en": "Ward ↓"},
    {"id": "block_desc", "cn": "格挡率 ↓", "en": "Block ↓"},
    {"id": "spirit_desc", "cn": "精魂 ↓", "en": "Spirit ↓"},
    {"id": "ilvl_desc", "cn": "物品等级 ↓", "en": "iLvl ↓"},
    {"id": "quality_desc", "cn": "品质 ↓", "en": "Quality ↓"},
    {"id": "fee_asc", "cn": "金币手续费 ↑", "en": "Gold Fee ↑"},
    {"id": "stack_desc", "cn": "堆叠数量 ↓", "en": "Stack Size ↓"},
]

STAT_TYPE_CN: dict[str, str] = {
    "pseudo": "综合",
    "explicit": "显性",
    "implicit": "基底",
    "enchant": "附魔",
    "rune": "符文",
    "augment": "符文",
    "fractured": "分裂",
    "desecrated": "亵渎",
    "crafted": "工艺",
    "sanctum": "圣所",
    "skill": "技能",
}

# 玩家日常简称 → 官方简体关键词展开（提升搜索命中率，避免记错词条）
_STAT_SYNONYMS: list[tuple[str, str]] = [
    ("移速", "移动速度"),
    ("攻速", "攻击速度"),
    ("施速", "施法速度"),
    ("爆率", "暴击几率"),
    ("暴率", "暴击几率"),
    ("爆伤", "暴击伤害"),
    ("暴伤", "暴击伤害"),
    ("血量", "生命上限"),
    ("最大生命", "生命上限"),
    ("生命上限", "最大生命"),
    ("蓝量", "魔力上限"),
    ("最大魔力", "魔力上限"),
    ("魔力上限", "最大魔力"),
    ("物点", "物理伤害"),
    ("火点", "火焰伤害"),
    ("冰点", "冰霜伤害"),
    ("电点", "闪电伤害"),
    ("火抗", "火焰抗性"),
    ("冰抗", "冰霜抗性"),
    ("电抗", "闪电抗性"),
    ("混抗", "混沌抗性"),
    ("全抗", "所有元素抗性"),
    ("总抗", "总元素抗性"),
    ("掉宝", "物品稀有度"),
    ("护盾", "能量护盾"),
    ("es", "能量护盾"),
    ("精神", "精魂"),
    ("魔寻", "物品稀有度"),
    # PoE2 1.0 新增术语同义词
    ("渎灵", "亵渎"),
    ("亵渎", "渎灵"),
    ("破裂", "分裂"),
    ("分裂", "破裂"),
    ("空前", "空前缀"),
    ("空前缀", "空前缀位"),
    ("空后", "空后缀"),
    ("空后缀", "空后缀位"),
    ("次数", "碑牌剩余使用次数"),
    ("结界", "符文结界"),
    ("涂油", "配置"),
    ("箭矢", "额外箭矢"),
    ("额外箭矢", "箭矢"),
    ("换界石", "引路石"),
    ("引路石", "换界石"),
    ("削切", "消减"),
    ("消减", "削切"),
    ("偏转", "偏转值"),
    ("咒符", "护符"),
    ("护符", "咒符"),
]

# 1.0 玩家高频一键快捷预设
MARKET_QUICK_PRESETS: list[dict[str, Any]] = [
    {
        "id": "headhunter",
        "label": "猎首腰带",
        "tag": "暗金",
        "params": {"item_name": "Headhunter", "item_type": "Heavy Belt", "item_label": "猎首 · 重革腰带", "status": "available"},
    },
    {
        "id": "ingenuity",
        "label": "独创腰带",
        "tag": "暗金",
        "params": {"item_name": "Ingenuity", "item_type": "Utility Belt", "item_label": "独创 · 实用腰带", "status": "available"},
    },
    {
        "id": "howa",
        "label": "智行之手",
        "tag": "暗金",
        "params": {"item_name": "Hand of Wisdom and Action", "item_label": "智行之手（全底材）", "status": "available"},
    },
    {
        "id": "wand_plus4",
        "label": "+4单系法杖(iLvl81+)",
        "tag": "1.0法系",
        "params": {
            "category": "weapon.wand",
            "rarity": "rare",
            "ilvl_min": 81,
            "status": "available",
            "sort": "price_asc",
            "stat_groups": [
                {
                    "type": "count",
                    "min": 1,
                    "filters": [
                        {"id": "explicit.stat_1545858329", "t": "explicit", "type_cn": "显性", "cn": "所有闪电法术技能等级 #", "min": 4},
                        {"id": "explicit.stat_591105508", "t": "explicit", "type_cn": "显性", "cn": "所有火焰法术技能等级 #", "min": 4},
                        {"id": "explicit.stat_2254480358", "t": "explicit", "type_cn": "显性", "cn": "所有冰霜法术技能等级 #", "min": 4},
                        {"id": "explicit.stat_4226189338", "t": "explicit", "type_cn": "显性", "cn": "所有混沌法术技能等级 #", "min": 4},
                        {"id": "explicit.stat_1600707273", "t": "explicit", "type_cn": "显性", "cn": "所有物理法术技能等级 #", "min": 4},
                        {"id": "explicit.stat_124131830", "t": "explicit", "type_cn": "显性", "cn": "所有法术技能等级 #", "min": 4},
                    ],
                }
            ],
        },
    },
    {
        "id": "high_pdps_bow",
        "label": "高物伤弓 (pDPS≥400)",
        "tag": "武器",
        "params": {
            "category": "weapon.bow",
            "rarity": "rare",
            "pdps_min": 400,
            "status": "available",
            "sort": "price_asc",
        },
    },
    {
        "id": "ms_boots",
        "label": "35%移速+高血双抗鞋",
        "tag": "防具",
        "params": {
            "category": "armour.boots",
            "rarity": "rare",
            "status": "available",
            "stat_groups": [
                {
                    "type": "and",
                    "filters": [
                        {"id": "explicit.stat_2250533757", "t": "explicit", "type_cn": "显性", "cn": "移动速度提高 #%", "min": 35},
                        {"id": "pseudo.pseudo_total_life", "t": "pseudo", "type_cn": "综合", "cn": "+# 最大生命值", "min": 80},
                        {"id": "pseudo.pseudo_total_elemental_resistance", "t": "pseudo", "type_cn": "综合", "cn": "+#% 总元素抗性", "min": 60},
                    ],
                }
            ],
        },
    },
    {
        "id": "ward_chest",
        "label": "高结界胸甲(Ward≥350)",
        "tag": "1.0防御",
        "params": {
            "category": "armour.chest",
            "ward_min": 350,
            "status": "available",
            "sort": "ward_desc",
        },
    },
    {
        "id": "tri_res_ring",
        "label": "高血三抗戒指 (≥90%抗)",
        "tag": "首饰",
        "params": {
            "category": "accessory.ring",
            "rarity": "rare",
            "status": "available",
            "stat_groups": [
                {
                    "type": "and",
                    "filters": [
                        {"id": "pseudo.pseudo_total_life", "t": "pseudo", "type_cn": "综合", "cn": "+# 最大生命值", "min": 70},
                        {"id": "pseudo.pseudo_total_elemental_resistance", "t": "pseudo", "type_cn": "综合", "cn": "+#% 总元素抗性", "min": 90},
                    ],
                }
            ],
        },
    },
    {
        "id": "spirit_amulet",
        "label": "精魂+高血项链",
        "tag": "首饰",
        "params": {
            "category": "accessory.amulet",
            "rarity": "rare",
            "status": "available",
            "stat_groups": [
                {
                    "type": "and",
                    "filters": [
                        {"id": "explicit.stat_3981240776", "t": "explicit", "type_cn": "显性", "cn": "+# 精魂", "min": 40},
                        {"id": "pseudo.pseudo_total_life", "t": "pseudo", "type_cn": "综合", "cn": "+# 最大生命值", "min": 60},
                    ],
                }
            ],
        },
    },
    {
        "id": "t15_6mod_waystone",
        "label": "6词T15引路石",
        "tag": "1.0终局",
        "params": {
            "category": "map.waystone",
            "map_tier_min": 15,
            "map_tier_max": 15,
            "status": "available",
            "stat_groups": [
                {
                    "type": "and",
                    "filters": [
                        {"id": "pseudo.pseudo_number_of_affix_mods", "t": "pseudo", "type_cn": "综合", "cn": "# 条总词缀", "min": 6},
                    ],
                }
            ],
        },
    },
    {
        "id": "breach_tablet_10",
        "label": "10次满裂隙碑牌",
        "tag": "1.0终局",
        "params": {
            "item_type": "Breach Tablet",
            "item_label": "裂隙碑牌",
            "status": "available",
            "stat_groups": [
                {
                    "type": "and",
                    "filters": [
                        {"id": "pseudo.pseudo_number_of_uses_remaining", "t": "pseudo", "type_cn": "综合", "cn": "碑牌剩余使用次数 #", "min": 10},
                    ],
                }
            ],
        },
    },
    {
        "id": "fractured_open_suffix",
        "label": "iLvl82+预破裂空后缀胚子",
        "tag": "1.0做装",
        "params": {
            "rarity": "rare",
            "ilvl_min": 82,
            "fractured_item": "true",
            "corrupted": "false",
            "status": "available",
            "stat_groups": [
                {
                    "type": "and",
                    "filters": [
                        {"id": "pseudo.pseudo_number_of_empty_suffix_mods", "t": "pseudo", "type_cn": "综合", "cn": "# 个空后缀位", "min": 1},
                    ],
                }
            ],
        },
    },
    {
        "id": "double_corrupt_gem21",
        "label": "双瓦21级技能宝石",
        "tag": "1.0宝石",
        "params": {
            "category": "gem.activegem",
            "gem_level_min": 21,
            "twice_corrupted": "true",
            "status": "available",
        },
    },
    {
        "id": "logbook_79",
        "label": "Lv79+探险日志",
        "tag": "1.0终局",
        "params": {
            "category": "map.logbook",
            "area_level_min": 79,
            "status": "available",
        },
    },
    {
        "id": "t15_waystone",
        "label": "T15 终局引路石",
        "tag": "终局",
        "params": {"category": "map.waystone", "map_tier_min": 15, "map_tier_max": 15, "status": "available"},
    },
    {
        "id": "whittling_omen",
        "label": "削切预兆",
        "tag": "做装",
        "params": {"item_type": "Omen of Whittling", "item_label": "削切预兆", "status": "available"},
    },
]

_NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
_BRACKET_RE = re.compile(r"\[([^|\]]+)\|([^\]]+)\]|\[([^\]]+)\]")


def _clean_poe_markup(text: str) -> str:
    """清理 PoE2 接口返回的 [Key|Display] 链接语法为可读文本。"""
    if "[" not in text:
        return text
    return _BRACKET_RE.sub(lambda m: m.group(2) or m.group(3) or m.group(1) or "", text)


def _norm_template_key(text: str) -> str:
    """将任意英文词缀数值归一化为 # 模板键，便于 O(1) 哈希精确命中官方中文模板。"""
    s = _clean_poe_markup(text).strip()
    # 移除括号范围提示 (10-15)
    s = re.sub(r"\(\s*[+-]?\d+(?:\.\d+)?\s*[-–]\s*[+-]?\d+(?:\.\d+)?\s*\)", "", s)
    # 先把数值替换为 #
    s = _NUM_RE.sub("#", s)
    # 规范 +/-# 与多余空格
    s = re.sub(r"\+\s*#", "+#", s)
    s = re.sub(r"-\s*#", "-#", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _strip_sign_template_key(tpl_key: str) -> str:
    return tpl_key.replace("+#", "#").replace("-#", "#")


def _format_relative_time(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        s = iso_str.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
        if diff < 60:
            return f"{diff}秒前"
        if diff < 3600:
            return f"{diff // 60}分钟前"
        if diff < 86400:
            return f"{diff // 3600}小时前"
        return f"{diff // 86400}天前"
    except Exception:
        return iso_str[:16].replace("T", " ")


def _parse_opt_float(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except Exception:
        return None


def _parse_opt_int(v: Any) -> int | None:
    if v is None or v == "":
        return None
    try:
        return int(float(v))
    except Exception:
        return None


class MarketSearchEngine:
    """游戏内中文市集搜索、缓存分页与全中文结果转译引擎。"""

    def __init__(self, cfg: ConfigStore, trade: TradeClient) -> None:
        self.cfg = cfg
        self.trade = trade
        self._loaded = False
        self._items: list[dict[str, Any]] = []
        self._stats: list[dict[str, Any]] = []
        self._stats_by_id: dict[str, dict[str, Any]] = {}
        self._en_to_cn_item: dict[str, str] = {}
        self._cn_to_en_item: dict[str, dict[str, Any]] = {}
        self._mod_tpl_exact: dict[str, str] = {}
        self._mod_tpl_nosign: dict[str, str] = {}
        self._search_sessions: dict[str, dict[str, Any]] = {}  # qid -> {ids, realm, league, host, portal_url, total, ts}

    # ------------------------------------------------------------------
    # 1. 懒加载并构建 O(1) 索引（约 25ms）
    # ------------------------------------------------------------------
    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True

        # 0) 97 条 PoE2 1.0 苍白王谕（玉珀）亲和词缀权威表（支持热更新独立覆盖旧版 assets/trade2_*.json）
        aff_by_sid: dict[str, dict[str, Any]] = {}
        aff_by_en: dict[str, dict[str, Any]] = {}
        for cand_aff in (Path(__file__).resolve().parent / "affinity_data.json", _resource_path("affinity_data.json")):
            if cand_aff.is_file():
                try:
                    aff_raw = json.loads(cand_aff.read_text(encoding="utf-8"))
                    for ae in (aff_raw.get("entries") or []):
                        if not isinstance(ae, dict):
                            continue
                        en_k = str(ae.get("en") or "").strip()
                        sid_k = str(ae.get("stat_id") or "").strip()
                        if en_k:
                            aff_by_en[en_k.lower()] = ae
                        if sid_k:
                            aff_by_sid[sid_k] = ae
                    break
                except Exception:
                    pass

        # 1) 4,381 件 PoE2 1.0 物品双语词典
        items_p = _resource_path("assets/trade2_items_map.json")
        if items_p.is_file():
            try:
                raw_items = json.loads(items_p.read_text(encoding="utf-8"))
                if isinstance(raw_items, list):
                    for it in raw_items:
                        if not isinstance(it, dict):
                            continue
                        en_n = str(it.get("n") or "").strip()
                        en_t = str(it.get("t") or "").strip()
                        cn = str(it.get("cn") or "").strip()
                        nc = str(it.get("nc") or "").strip()
                        tc = str(it.get("tc") or "").strip()
                        alias = str(it.get("a") or "").strip()
                        if en_n == "Pale Sovereign's Demand":
                            nc = "苍白王谕"
                            cn = "苍白王谕 · 宝钻"
                            extra_a = "苍白王谕 玉珀 苍白君主的号令 亲和珠宝 亲和宝钻 宝钻"
                            if "玉珀" not in alias:
                                alias = (alias + " " + extra_a).strip()
                        is_u = bool(it.get("u"))
                        rec = {
                            "g": str(it.get("g") or ""),
                            "n": en_n,
                            "t": en_t,
                            "cn": cn or en_n or en_t,
                            "nc": nc,
                            "tc": tc,
                            "u": is_u,
                            "d": str(it.get("d") or ""),
                            "a": alias,
                            "_hay_cn": f"{cn} {nc} {tc} {alias}".lower(),
                            "_hay_en": f"{en_n} {en_t}".lower(),
                        }
                        self._items.append(rec)
                        if en_n and (nc or cn):
                            self._en_to_cn_item.setdefault(en_n.lower(), nc or cn.split(" · ")[0])
                        if en_t and (tc or (cn and not is_u)):
                            self._en_to_cn_item.setdefault(en_t.lower(), tc or cn)
                        # 反向中文全名/别名直达（用于用户打完中文直接回车搜索）
                        for k_cn in (cn, nc, (cn.split(" · ")[0] if " · " in cn else "")):
                            kl = k_cn.strip().lower()
                            if kl:
                                # 优先保留传奇暗金或精确底材
                                prev = self._cn_to_en_item.get(kl)
                                if prev is None or (is_u and not prev.get("u")):
                                    self._cn_to_en_item[kl] = rec
                        if alias:
                            for al_tok in alias.split():
                                kl = al_tok.strip().lower()
                                if kl and kl not in self._cn_to_en_item:
                                    self._cn_to_en_item[kl] = rec
            except Exception:
                pass

        # 补充 item_zh_en_map.json 里的额外译名
        zh_map_p = _resource_path("item_zh_en_map.json")
        if zh_map_p.is_file():
            try:
                zm = json.loads(zh_map_p.read_text(encoding="utf-8"))
                for en_k, cn_v in (zm.get("en_to_cn") or {}).items():
                    if en_k and cn_v:
                        self._en_to_cn_item.setdefault(str(en_k).lower(), str(cn_v))
            except Exception:
                pass

        # 2) 9,456 条 PoE2 1.0 Trade2 词缀词典 + 英文实盘词缀反查模板
        stats_p = _resource_path("assets/trade2_stats_map.json")
        if stats_p.is_file():
            try:
                raw_stats = json.loads(stats_p.read_text(encoding="utf-8"))
                if isinstance(raw_stats, list):
                    # 优先级：explicit > implicit > enchant > rune > pseudo > 其他（避免 pseudo 覆盖显性模板）
                    prio_order = {"explicit": 0, "implicit": 1, "enchant": 2, "augment": 3, "rune": 3, "desecrated": 4, "fractured": 5, "crafted": 6, "pseudo": 7}
                    seen_tpl_prio: dict[str, int] = {}
                    for st in raw_stats:
                        if not isinstance(st, dict):
                            continue
                        sid = str(st.get("id") or "").strip()
                        stype = str(st.get("t") or "explicit").strip()
                        en_txt = str(st.get("en") or "").strip()
                        cn_txt = str(st.get("cn") or "").strip() or en_txt
                        if not sid or not en_txt:
                            continue
                        # 苍白王谕 97 条亲和词缀动态正版汉化 + 标签/效果反查索引（兼容旧包热更）
                        aff_meta = aff_by_sid.get(sid)
                        if not aff_meta and en_txt.startswith("Grants ") and en_txt.endswith(" Affinity"):
                            aff_meta = aff_by_en.get(en_txt[7:].strip().lower())
                        aff_hay = ""
                        aff_tag = ""
                        if aff_meta:
                            cn_txt = f"获得 {aff_meta['cn']}"
                            aff_tag = str(aff_meta.get("tag") or "")
                            aff_hay = " ".join([
                                aff_tag,
                                str(aff_meta.get("cn") or ""),
                                str(aff_meta.get("en") or ""),
                                "苍白王谕 玉珀 亲和",
                                *[str(x) for x in (aff_meta.get("steps") or [])],
                            ]).lower()
                        # 跳过内部未使用 DNT 词条进入搜索联想，但保留 ID 字典
                        is_dnt = en_txt.upper().startswith("DNT") or "[DNT" in en_txt.upper()
                        rec = {
                            "id": sid,
                            "t": stype,
                            "type_cn": STAT_TYPE_CN.get(stype, stype),
                            "en": en_txt,
                            "cn": cn_txt,
                            "_cn_l": cn_txt.lower(),
                            "_en_l": en_txt.lower(),
                            "_aff_hay": aff_hay,
                            "_aff_tag": aff_tag,
                            "_dnt": is_dnt,
                        }
                        self._stats.append(rec)
                        self._stats_by_id[sid] = rec

                        # 构建实盘结果英文词缀 -> 中文模板哈希表
                        has_cjk = any("\u4e00" <= c <= "\u9fff" for c in cn_txt)
                        if has_cjk and not is_dnt:
                            pr = prio_order.get(stype, 9)
                            for line_en, line_cn in zip(en_txt.splitlines(), cn_txt.splitlines()):
                                tk = _norm_template_key(line_en)
                                if not tk:
                                    continue
                                if pr <= seen_tpl_prio.get(tk, 99):
                                    seen_tpl_prio[tk] = pr
                                    self._mod_tpl_exact[tk] = line_cn.strip()
                                    ns = _strip_sign_template_key(tk)
                                    self._mod_tpl_nosign.setdefault(ns, line_cn.strip())
                            # 完整多行也登记一份
                            if "\n" in en_txt:
                                tk_full = _norm_template_key(en_txt)
                                if tk_full and pr <= seen_tpl_prio.get(tk_full, 99):
                                    seen_tpl_prio[tk_full] = pr
                                    self._mod_tpl_exact[tk_full] = cn_txt.strip()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # 2. 元数据、收藏夹与最近搜索
    # ------------------------------------------------------------------
    def get_bootstrap_meta(self) -> dict[str, Any]:
        self._ensure_loaded()
        realm = str(self.cfg.get("realm") or "global")
        is_cn = realm == "cn"
        live_gl = (self.trade.market_snap.get("league") or "").strip()
        cfg_gl = (self.cfg.get("global_league") or "").strip()
        league = (
            (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
            if is_cn
            else ((live_gl if cfg_gl in ("", "Standard") and live_gl else cfg_gl) or "Conquerors of Wraeclast")
        )
        has_cookie = bool((self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip())
        d2e, d2c = self._get_rates(is_cn)
        return {
            "ok": True,
            "realm": realm,
            "league": league,
            "has_cookie": has_cookie,
            "rates": {"d2e": round(d2e, 1), "d2c": round(d2c, 1)},
            "items_count": len(self._items),
            "stats_count": len(self._stats),
            "categories": MARKET_CATEGORIES,
            "rarities": MARKET_RARITIES,
            "statuses": MARKET_STATUSES,
            "currencies": MARKET_CURRENCIES,
            "indexed_options": MARKET_INDEXED_OPTIONS,
            "sale_types": MARKET_SALE_TYPES,
            "ultimatum_hints": MARKET_ULTIMATUM_HINTS,
            "sort_options": MARKET_SORT_OPTIONS,
            "presets": MARKET_QUICK_PRESETS,
            "bookmarks": list(self.cfg.get("market_bookmarks") or []),
            "history": list(self.cfg.get("market_history") or []),
            "blacklist": self.get_blacklist(),
            "bilingual": bool(self.cfg.get("market_bilingual", False)),
            "opacity": float(self.cfg.get("market_opacity", 0.96) or 0.96),
        }

    def get_blacklist(self) -> list[str]:
        raw = self.cfg.get("market_blacklist")
        if not isinstance(raw, list):
            return []
        out: list[str] = []
        seen: set[str] = set()
        for a in raw:
            s = str(a or "").strip()
            sl = s.lower()
            if s and sl not in seen:
                seen.add(sl)
                out.append(s)
        return out

    def add_blacklist(self, account: str) -> dict[str, Any]:
        acct = str(account or "").strip()[:80]
        if not acct:
            return {"ok": False, "error": "卖家账号为空", "blacklist": self.get_blacklist()}
        bl = self.get_blacklist()
        if acct.lower() not in {x.lower() for x in bl}:
            bl.insert(0, acct)
            bl = bl[:200]
            self.cfg.update({"market_blacklist": bl})
        return {"ok": True, "account": acct, "blacklist": bl}

    def remove_blacklist(self, account: str) -> dict[str, Any]:
        acct = str(account or "").strip().lower()
        bl = [x for x in self.get_blacklist() if x.lower() != acct]
        self.cfg.update({"market_blacklist": bl})
        return {"ok": True, "blacklist": bl}

    def save_bookmark(self, title: str, params: dict[str, Any]) -> dict[str, Any]:
        bms = list(self.cfg.get("market_bookmarks") or [])
        clean_title = (title or "").strip()[:48] or self._summarize_params(params)
        bm_id = f"bm_{int(time.time() * 1000)}"
        bms.insert(0, {"id": bm_id, "title": clean_title, "params": params, "ts": int(time.time())})
        bms = bms[:30]
        self.cfg.update({"market_bookmarks": bms})
        return {"ok": True, "bookmarks": bms}

    def delete_bookmark(self, bm_id: str) -> dict[str, Any]:
        bms = [b for b in (self.cfg.get("market_bookmarks") or []) if str(b.get("id")) != str(bm_id)]
        self.cfg.update({"market_bookmarks": bms})
        return {"ok": True, "bookmarks": bms}

    def _record_history(self, params: dict[str, Any], total: int) -> list[dict[str, Any]]:
        hist = list(self.cfg.get("market_history") or [])
        summary = self._summarize_params(params)
        # 去重相同标题
        hist = [h for h in hist if h.get("title") != summary]
        hist.insert(0, {"id": f"h_{int(time.time() * 1000)}", "title": summary, "total": int(total), "params": params, "ts": int(time.time())})
        hist = hist[:15]
        self.cfg.update({"market_history": hist})
        return hist

    def _summarize_params(self, params: dict[str, Any]) -> str:
        parts: list[str] = []
        lbl = str(params.get("item_label") or params.get("item_name") or params.get("item_type") or params.get("term") or "").strip()
        if lbl:
            parts.append(lbl)
        cat = str(params.get("category") or "").strip()
        if cat and not lbl:
            for g in MARKET_CATEGORIES:
                for o in g["options"]:
                    if o["id"] == cat:
                        parts.append(o["cn"])
                        break
        rar = str(params.get("rarity") or "").strip()
        if rar and rar != "unique":
            for r in MARKET_RARITIES:
                if r["id"] == rar:
                    parts.append(r["cn"].split(" ")[0])
                    break
        if _parse_opt_float(params.get("pdps_min")):
            parts.append(f"pDPS≥{params['pdps_min']}")
        elif _parse_opt_float(params.get("dps_min")):
            parts.append(f"DPS≥{params['dps_min']}")
        if _parse_opt_int(params.get("map_tier_min")):
            parts.append(f"T{params['map_tier_min']}+")
        stat_cnt = sum(
            1
            for grp in (params.get("stat_groups") or [])
            if isinstance(grp, dict) and not grp.get("disabled")
            for f in (grp.get("filters") or [])
            if isinstance(f, dict) and f.get("id") and not f.get("disabled")
        )
        if stat_cnt:
            parts.append(f"{stat_cnt}条词缀")
        pmax = _parse_opt_float(params.get("price_max"))
        if pmax is not None:
            pcur = str(params.get("price_currency") or "")
            pcur_lbl = _TRADE_CUR_SHORT.get(pcur, "E") if pcur else "E"
            parts.append(f"≤{int(pmax) if pmax.is_integer() else pmax}{pcur_lbl}")
        return " · ".join(parts)[:48] or "全部物品检索"

    # ------------------------------------------------------------------
    # 3. 极速中文/英文/俗称联想（物品 & 词缀）
    # ------------------------------------------------------------------
    def suggest_items(self, query: str, limit: int = 18, category_group: str = "") -> list[dict[str, Any]]:
        self._ensure_loaded()
        q = (query or "").strip().lower()
        if not q:
            return []
        tokens = [t for t in re.split(r"[\s·,/]+", q) if t]
        if not tokens:
            return []

        item_syns = (("换界石", "引路石"), ("換界石", "引路石"), ("石板", "碑牌"), ("削切", "消减"))
        token_groups: list[list[str]] = []
        for tok in tokens:
            alts = [tok]
            for a, b in item_syns:
                if a in tok:
                    rep = tok.replace(a, b)
                    if rep not in alts:
                        alts.append(rep)
            token_groups.append(alts)

        scored: list[tuple[int, dict[str, Any]]] = []
        cg_low = (category_group or "").split(".")[0].lower()
        for it in self._items:
            if cg_low and it["g"] != cg_low:
                continue
            hay_cn = it["_hay_cn"]
            hay_en = it["_hay_en"]
            if not all(any((a in hay_cn or a in hay_en) for a in alts) for alts in token_groups):
                continue
            cn_l = it["cn"].lower()
            nc_l = it["nc"].lower()
            en_n_l = it["n"].lower()
            en_t_l = it["t"].lower()
            score = 0
            if q in (cn_l, nc_l, en_n_l, en_t_l):
                score += 1000
            elif cn_l.startswith(q) or nc_l.startswith(q) or en_n_l.startswith(q) or en_t_l.startswith(q):
                score += 650
            elif it["a"] and any(q == a_tok for a_tok in it["a"].lower().split()):
                score += 900
            elif it["a"] and q in it["a"].lower():
                score += 520
            else:
                score += 200
            if it["u"]:
                score += 80
            # 更短的精准命中更靠前
            score -= min(120, len(it["cn"]) * 2)
            scored.append((score, it))

        scored.sort(key=lambda x: (-x[0], len(x[1]["cn"]), x[1]["t"]))
        out: list[dict[str, Any]] = []
        for _, it in scored[: max(1, min(40, int(limit)))]:
            out.append(
                {
                    "g": it["g"],
                    "name": it["n"],
                    "type": it["t"],
                    "cn": it["cn"],
                    "unique": it["u"],
                    "disc": it["d"],
                    "en": f"{it['n']} {it['t']}".strip() if it["n"] else it["t"],
                }
            )
        return out

    def suggest_stats(self, query: str, limit: int = 24, stat_type: str = "") -> list[dict[str, Any]]:
        self._ensure_loaded()
        q = (query or "").strip().lower()
        if not q:
            return []
        raw_tokens = [t for t in re.split(r"[\s,/]+", q) if t]
        if not raw_tokens:
            return []

        # 同义词展开（保留原词 + 展开词，任一命中即可）
        expanded_groups: list[list[str]] = []
        for tok in raw_tokens:
            alts = [tok]
            for abbr, full in _STAT_SYNONYMS:
                if tok == abbr or (len(tok) >= 2 and abbr == tok):
                    if full not in alts:
                        alts.append(full)
                elif abbr in tok and len(abbr) >= 2:
                    rep = tok.replace(abbr, full)
                    if rep not in alts:
                        alts.append(rep)
            expanded_groups.append(alts)

        type_prio = {
            "pseudo": 120,
            "explicit": 110,
            "implicit": 95,
            "enchant": 85,
            "augment": 75,
            "rune": 75,
            "desecrated": 70,
            "fractured": 55,
            "crafted": 50,
            "skill": 60,
            "sanctum": 45,
        }
        want_type = (stat_type or "").strip().lower()
        scored: list[tuple[int, dict[str, Any]]] = []
        for st in self._stats:
            if st["_dnt"]:
                continue
            if want_type and st["t"] != want_type:
                continue
            cn_l = st["_cn_l"]
            en_l = st["_en_l"]
            aff_hay = st.get("_aff_hay") or ""
            ok = True
            matched_aff_effect_only = False
            for alts in expanded_groups:
                hit_direct = any((a in cn_l or a in en_l) for a in alts)
                if hit_direct:
                    continue
                if aff_hay and any((a in aff_hay) for a in alts):
                    matched_aff_effect_only = True
                    continue
                ok = False
                break
            if not ok:
                continue
            score = type_prio.get(st["t"], 40)
            best_hit_kw = ""
            if q in cn_l:
                best_hit_kw = q
            else:
                for alts in expanded_groups:
                    for a in alts:
                        if a in cn_l:
                            best_hit_kw = a
                            break
                    if best_hit_kw:
                        break
            if best_hit_kw:
                score += 180
                if (
                    cn_l.startswith(best_hit_kw)
                    or cn_l.startswith("# " + best_hit_kw)
                    or cn_l.startswith("+# " + best_hit_kw)
                    or cn_l.startswith("#% " + best_hit_kw)
                    or cn_l.startswith("+#% " + best_hit_kw)
                ):
                    score += 130
            elif q in en_l:
                score += 140
            elif matched_aff_effect_only:
                # 通过亲和具体效果反查命中（如搜「偏转」「抗性上限」），略低于直接词缀但保证可见
                score += 60
            # 更简短通用的词缀排前面（如 "# 生命上限" 排在长句词缀之前）
            score -= min(130, len(st["cn"]) * 3)
            scored.append((score, st))

        scored.sort(key=lambda x: (-x[0], len(x[1]["cn"]), x[1]["id"]))
        out: list[dict[str, Any]] = []
        for _, st in scored[: max(1, min(40, int(limit)))]:
            row_out: dict[str, Any] = {
                "id": st["id"],
                "t": st["t"],
                "type_cn": st["type_cn"],
                "cn": st["cn"],
                "en": st["en"],
            }
            if st.get("_aff_tag"):
                row_out["aff_tag"] = st["_aff_tag"]
            out.append(row_out)
        return out

    # ------------------------------------------------------------------
    # 4. 英文实盘词缀 -> 简体中文转译（支持 PoE2 1.0 富对象 hash 直查 + 数值/T级/区间还原！）
    # ------------------------------------------------------------------
    @staticmethod
    def _fill_numbers_into_template(en_text: str, cn_tpl: str, en_tpl: str = "") -> str:
        if "#" not in cn_tpl:
            return cn_tpl
        # 若英文模板本身包含常量数字（如 "for 20 seconds"），优先用英文模板构造正则精确捕获 # 对应的真实值（数字或文本）
        vals: list[str] = []
        if en_tpl and "#" in en_tpl:
            try:
                esc = re.escape(en_tpl)
                # 把转义后的 \+# / \-# / \# 换成非贪婪捕获组
                pat = re.sub(r"(?:\\\+|\\-)?\\#", r"(.+?)", esc)
                m = re.match(r"^(?:Bonded:\s*)?" + pat + r"$", en_text, flags=re.I)
                if m:
                    vals = [g.strip() for g in m.groups()]
            except Exception:
                vals = []
        if not vals:
            # 过滤掉已经在中文模板中作为常量出现的数字（防止 "持续 20 秒" 的 20 被误填入前面文字占位符）
            const_nums = set(_NUM_RE.findall(cn_tpl))
            raw_nums = _NUM_RE.findall(en_text)
            vals = [n for n in raw_nums if n not in const_nums] or raw_nums
        if not vals:
            return cn_tpl
        idx = 0

        def _repl(m: re.Match[str]) -> str:
            nonlocal idx
            if idx >= len(vals):
                return m.group(0)
            val = vals[idx]
            idx += 1
            prefix = m.group(1) or ""
            if prefix == "+" and (val.startswith("+") or val.startswith("-")):
                return val
            if prefix == "-" and val.startswith("-"):
                return val
            return prefix + val

        return re.sub(r"([+-])?#", _repl, cn_tpl)

    def translate_mod_line(self, en_line: str, stat_hash: str = "") -> str:
        self._ensure_loaded()
        clean = _clean_poe_markup(str(en_line or "")).strip()
        if not clean:
            return ""
        # 已经是中文直接返回
        if any("\u4e00" <= c <= "\u9fff" for c in clean):
            return clean

        # 优先路径 1：PoE2 1.0 官盘直接提供的精确 stat hash（O(1) 零误差查表！）
        if stat_hash:
            sid = stat_hash.strip()
            if sid.startswith("stat."):
                sid = sid[5:]
            cand_ids = [sid]
            if "." in sid:
                pref, suf = sid.split(".", 1)
                if pref == "rune":
                    cand_ids.append(f"augment.{suf}")
                cand_ids.append(f"explicit.{suf}")
                cand_ids.append(f"implicit.{suf}")
                cand_ids.append(f"enchant.{suf}")
            for cid in cand_ids:
                st_rec = self._stats_by_id.get(cid)
                if st_rec and any("\u4e00" <= c <= "\u9fff" for c in st_rec["cn"]):
                    tpl_cn = st_rec["cn"]
                    # 若词缀描述为 "Bonded: ..." 保留契约前缀提示
                    bonded_pref = "契约：" if clean.lower().startswith("bonded:") and not tpl_cn.startswith(("契约", "命定")) else ""
                    return bonded_pref + self._fill_numbers_into_template(clean, tpl_cn, en_tpl=st_rec.get("en") or "")

        # 路径 2：归一化英文数值模板反查
        tk = _norm_template_key(clean)
        tpl = self._mod_tpl_exact.get(tk) or self._mod_tpl_nosign.get(_strip_sign_template_key(tk))
        if not tpl:
            base = re.sub(r"\s*\((?:implicit|enchant|crafted|fractured|desecrated|rune|augmented|unmet)\)\s*$", "", clean, flags=re.I).strip()
            if base != clean:
                tk2 = _norm_template_key(base)
                tpl = self._mod_tpl_exact.get(tk2) or self._mod_tpl_nosign.get(_strip_sign_template_key(tk2))
                clean = base
        if not tpl and clean.lower().startswith("bonded:"):
            sub_clean = clean[7:].strip()
            sub_cn = self.translate_mod_line(sub_clean)
            if sub_cn != sub_clean:
                return f"契约：{sub_cn}"
        if not tpl:
            m_alloc = re.match(r"^Allocates\s+(.+)$", clean, flags=re.I)
            if m_alloc:
                pn = m_alloc.group(1).strip()
                pcn = self._en_to_cn_item.get(pn.lower())
                if pcn:
                    return f"配置 {pcn}"
            return clean

        return self._fill_numbers_into_template(clean, tpl)

    def translate_item_name(self, text: str) -> str:
        self._ensure_loaded()
        s = (text or "").strip()
        if not s or any("\u4e00" <= c <= "\u9fff" for c in s):
            return s
        hit = self._en_to_cn_item.get(s.lower())
        if hit:
            return hit
        # 处理 "Waystone (Tier 15)" -> "引路石（阶位 15）"
        m_ws = re.match(r"^Waystone\s*\(Tier\s*(\d+)\)$", s, flags=re.I)
        if m_ws:
            return f"引路石（阶位 {m_ws.group(1)}）"
        return s

    # ------------------------------------------------------------------
    # 5. 构建官方 Trade2 Query Payload
    # ------------------------------------------------------------------
    def _resolve_free_term(self, term: str) -> tuple[str, str, str]:
        """用户没点下拉、直接输入中文或英文回车时，自动从 4,381 物品词典解析 (name_en, type_en, fallback_term)。"""
        self._ensure_loaded()
        t = (term or "").strip()
        if not t:
            return "", "", ""
        tl = t.lower()
        exact = self._cn_to_en_item.get(tl)
        if exact:
            return exact["n"], exact["t"], ""
        # 精确英文命中
        for it in self._items:
            if tl == it["n"].lower() or tl == it["t"].lower():
                return it["n"], it["t"], ""
        # 模糊联想首选（仅当用户输入包含中文或命中高分暗金/底材时自动解析，防止把中文发给国际服报错）
        sug = self.suggest_items(t, limit=1)
        if sug:
            top = sug[0]
            if any("\u4e00" <= c <= "\u9fff" for c in t):
                return top["name"], top["type"], ""
        return "", "", t

    def build_trade2_payload(self, params: dict[str, Any], realm: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """将前端简体筛选对象转为 100% 符合 GGG PoE2 1.0 官方 schema 的 JSON body。"""
        self._ensure_loaded()
        is_cn = realm == "cn"

        status_opt = str(params.get("status") or ("securable" if is_cn else "available")).strip().lower()
        if is_cn:
            status_opt = "securable"
        elif status_opt not in ("available", "securable", "onlineleague", "online", "any"):
            status_opt = "available"

        query_obj: dict[str, Any] = {"status": {"option": status_opt}}

        item_name = str(params.get("item_name") or "").strip()
        item_type = str(params.get("item_type") or "").strip()
        item_disc = str(params.get("item_disc") or "").strip()
        free_term = str(params.get("term") or "").strip()
        resolved_note = ""

        if not item_name and not item_type and free_term:
            rn, rt, fb = self._resolve_free_term(free_term)
            if rn or rt:
                item_name, item_type = rn, rt
                resolved_note = f"已自动识别「{free_term}」→ {rn or rt}"
            elif fb and not any("\u4e00" <= c <= "\u9fff" for c in fb):
                query_obj["term"] = fb
            elif fb and is_cn:
                query_obj["term"] = fb

        # 若为国服且前端给了英文名，自动翻成简中底材/暗金名
        if is_cn:
            if item_name:
                item_name = self.translate_item_name(item_name)
            if item_type:
                item_type = self.translate_item_name(item_type)

        if item_name:
            query_obj["name"] = item_name
        if item_type:
            if item_disc:
                query_obj["type"] = {"option": item_type, "discriminator": item_disc}
            else:
                query_obj["type"] = item_type

        # Stat groups (全 6 种官方 Trade2 运算符: and / not / if / count / weight / weight2)
        stats_payload: list[dict[str, Any]] = []
        ui_to_payload_idx: dict[int, int] = {}
        weight_groups: list[dict[str, Any]] = []

        def _fmt_num(val: float) -> int | float:
            return int(val) if float(val).is_integer() else round(float(val), 4)

        for ui_idx, grp in enumerate(params.get("stat_groups") or []):
            if not isinstance(grp, dict) or grp.get("disabled"):
                continue
            gtype = str(grp.get("type") or "and").strip().lower()
            if gtype not in ("and", "not", "if", "count", "weight", "weight2"):
                gtype = "and"
            g_filters: list[dict[str, Any]] = []
            w_filter_specs: list[dict[str, Any]] = []
            for f in (grp.get("filters") or []):
                if not isinstance(f, dict) or f.get("disabled"):
                    continue
                sid = str(f.get("id") or "").strip()
                if not sid:
                    continue
                mn = _parse_opt_float(f.get("min"))
                mx = _parse_opt_float(f.get("max"))
                wt = _parse_opt_float(f.get("weight"))
                extra_v: dict[str, Any] = {}
                if gtype in ("weight", "weight2"):
                    eff_wt = 1.0 if wt is None else wt
                    extra_v["weight"] = _fmt_num(eff_wt)
                    w_filter_specs.append({"id": sid.split("|", 1)[0] if "|" in sid else sid, "min": mn, "max": mx, "weight": eff_wt})
                sf_obj = build_trade2_stat_filter(sid, min_val=mn, max_val=mx, extra=extra_v or None)
                if sf_obj:
                    g_filters.append(sf_obj)
            if g_filters:
                out_idx = len(stats_payload)
                ui_to_payload_idx[ui_idx] = out_idx
                gobj: dict[str, Any] = {"type": gtype, "filters": g_filters}
                gmn = _parse_opt_float(grp.get("min"))
                gmx = _parse_opt_float(grp.get("max"))
                if gtype in ("count", "weight", "weight2"):
                    gv: dict[str, Any] = {}
                    if gmn is not None:
                        gv["min"] = _fmt_num(gmn)
                    if gmx is not None:
                        gv["max"] = _fmt_num(gmx)
                    if gv:
                        gobj["value"] = gv
                if gtype in ("weight", "weight2"):
                    weight_groups.append({
                        "payload_idx": out_idx,
                        "ui_idx": ui_idx,
                        "type": gtype,
                        "min": gmn,
                        "max": gmx,
                        "filters": w_filter_specs,
                    })
                stats_payload.append(gobj)
        has_real_stats = bool(stats_payload)
        if not stats_payload:
            stats_payload = [{"type": "and", "filters": []}]
        query_obj["stats"] = stats_payload

        # Helper to build min/max range filter
        def _rng(min_k: str, max_k: str) -> dict[str, Any] | None:
            mn = _parse_opt_float(params.get(min_k))
            mx = _parse_opt_float(params.get(max_k))
            out: dict[str, Any] = {}
            if mn is not None:
                out["min"] = int(mn) if mn.is_integer() else mn
            if mx is not None:
                out["max"] = int(mx) if mx.is_integer() else mx
            return out or None

        filters_obj: dict[str, Any] = {}

        # 1) type_filters
        tf: dict[str, Any] = {}
        cat = str(params.get("category") or "").strip()
        if cat:
            tf["category"] = {"option": cat}
        rar = str(params.get("rarity") or "").strip()
        if rar:
            tf["rarity"] = {"option": rar}
        for fk, mnk, mxk in (("ilvl", "ilvl_min", "ilvl_max"), ("quality", "quality_min", "quality_max")):
            r = _rng(mnk, mxk)
            if r:
                tf[fk] = r
        if tf:
            filters_obj["type_filters"] = {"filters": tf}

        # 2) equipment_filters (完整 PoE2 1.0 全部 15 项装备数值)
        ef: dict[str, Any] = {}
        for fk in (
            "damage", "aps", "crit", "dps", "pdps", "edps", "reload_time",
            "ar", "ev", "es", "ward", "block", "spirit",
            "rune_sockets", "total_augment_sockets",
        ):
            r = _rng(f"{fk}_min", f"{fk}_max")
            if r:
                ef[fk] = r
        if ef:
            filters_obj["equipment_filters"] = {"filters": ef}

        # 3) req_filters
        rf: dict[str, Any] = {}
        for fk in ("lvl", "str", "dex", "int"):
            r = _rng(f"req_{fk}_min", f"req_{fk}_max")
            if r:
                rf[fk] = r
        if rf:
            filters_obj["req_filters"] = {"filters": rf}

        # 4) map_filters (完整 PoE2 1.0 终局异界 / 碑牌 / 试炼)
        mf: dict[str, Any] = {}
        for fk in (
            "map_tier", "map_packsize", "map_magic_monsters",
            "map_iir", "map_rare_monsters", "map_revives", "map_bonus",
        ):
            r = _rng(f"{fk}_min", f"{fk}_max")
            if r:
                mf[fk] = r
        ult_hint = str(params.get("ultimatum_hint") or "").strip()
        if ult_hint in ("Victorious", "Cowardly", "Deadly"):
            mf["ultimatum_hint"] = {"option": ult_hint}
        if mf:
            filters_obj["map_filters"] = {"filters": mf}

        # 5) misc_filters (完整 PoE2 1.0 杂项范围 + 11 项状态布尔)
        msf: dict[str, Any] = {}
        for fk in ("gem_level", "gem_sockets", "area_level", "stack_size", "sanctum_gold", "unidentified_tier"):
            r = _rng(f"{fk}_min", f"{fk}_max")
            if r:
                msf[fk] = r
        # 同时兼容 fractured 与 fractured_item 两种键名
        frac_val = str(params.get("fractured_item") if params.get("fractured_item") not in (None, "") else (params.get("fractured") or "")).strip().lower()
        if frac_val in ("true", "false"):
            msf["fractured_item"] = {"option": frac_val}
        for param_k, api_k in (
            ("corrupted", "corrupted"),
            ("desecrated", "desecrated"),
            ("sanctified", "sanctified"),
            ("twice_corrupted", "twice_corrupted"),
            ("mutated", "mutated"),
            ("veiled", "veiled"),
            ("crafted", "crafted"),
            ("identified", "identified"),
            ("mirrored", "mirrored"),
            ("foreseeing", "foreseeing"),
        ):
            val = str(params.get(param_k) or "").strip().lower()
            if val in ("true", "false"):
                msf[api_k] = {"option": val}
        if msf:
            filters_obj["misc_filters"] = {"filters": msf}

        # 6) trade_filters
        trf: dict[str, Any] = {}
        price_obj: dict[str, Any] = {}
        pcur = str(params.get("price_currency") or "").strip()
        if pcur:
            price_obj["option"] = pcur
        pmn = _parse_opt_float(params.get("price_min"))
        pmx = _parse_opt_float(params.get("price_max"))
        if pmn is not None:
            price_obj["min"] = int(pmn) if pmn.is_integer() else pmn
        if pmx is not None:
            price_obj["max"] = int(pmx) if pmx.is_integer() else pmx
        if price_obj:
            trf["price"] = price_obj
        fee_r = _rng("fee_min", "fee_max")
        if fee_r:
            trf["fee"] = fee_r
        idx_opt = str(params.get("indexed") or "").strip()
        if idx_opt:
            trf["indexed"] = {"option": idx_opt}
        acct = str(params.get("account") or "").strip()
        if acct:
            trf["account"] = {"input": acct}
        if str(params.get("collapse") or "").strip().lower() == "true":
            trf["collapse"] = {"option": "true"}
        sale_type = str(params.get("sale_type") or "").strip()
        if sale_type:
            trf["sale_type"] = {"option": sale_type}
        if trf:
            filters_obj["trade_filters"] = {"filters": trf}

        if filters_obj:
            query_obj["filters"] = filters_obj

        # Sort (全部官方排序键 + 动态 statgroup.<idx> 精确映射)
        sort_id = str(params.get("sort") or "price_asc").strip().lower()
        sort_map: dict[str, dict[str, str]] = {
            "price_asc": {"price": "asc"},
            "price_desc": {"price": "desc"},
            "indexed_desc": {"indexed": "desc"},
            "dps_desc": {"dps": "desc"},
            "pdps_desc": {"pdps": "desc"},
            "edps_desc": {"edps": "desc"},
            "damage_desc": {"damage": "desc"},
            "aps_desc": {"aps": "desc"},
            "crit_desc": {"crit": "desc"},
            "es_desc": {"es": "desc"},
            "ev_desc": {"ev": "desc"},
            "ar_desc": {"ar": "desc"},
            "ward_desc": {"ward": "desc"},
            "block_desc": {"block": "desc"},
            "spirit_desc": {"spirit": "desc"},
            "ilvl_desc": {"ilvl": "desc"},
            "quality_desc": {"quality": "desc"},
            "fee_asc": {"fee": "asc"},
            "stack_desc": {"stack_size": "desc"},
        }
        sort_statgroup: tuple[int, str] | None = None
        if sort_id in ("statgroup_desc", "statgroup_asc"):
            sdir = "asc" if sort_id.endswith("_asc") else "desc"
            if has_real_stats:
                target_idx = weight_groups[0]["payload_idx"] if weight_groups else 0
                sort_obj = {f"statgroup.{target_idx}": sdir}
                sort_statgroup = (target_idx, sdir)
            else:
                sort_obj = {"price": "asc"}
        else:
            m_sg = re.match(r"^statgroup[._](\d+)(?:[._:](asc|desc))?$", sort_id)
            if m_sg:
                req_idx = int(m_sg.group(1))
                sdir = m_sg.group(2) or "desc"
                if has_real_stats:
                    # 优先将 UI 词缀组下标精确映射到跳过空/禁用组后的 stats_payload 下标
                    if sort_id == "statgroup_0_desc" and weight_groups and (
                        0 not in ui_to_payload_idx
                        or stats_payload[ui_to_payload_idx[0]].get("type") not in ("weight", "weight2")
                    ):
                        target_idx = weight_groups[0]["payload_idx"]
                    elif req_idx in ui_to_payload_idx:
                        target_idx = ui_to_payload_idx[req_idx]
                    elif req_idx < len(stats_payload):
                        target_idx = req_idx
                    elif weight_groups:
                        target_idx = weight_groups[0]["payload_idx"]
                    else:
                        target_idx = 0
                    sort_obj = {f"statgroup.{target_idx}": sdir}
                    sort_statgroup = (target_idx, sdir)
                else:
                    sort_obj = {"price": "asc"}
            else:
                sort_obj = sort_map.get(sort_id, {"price": "asc"})

        body = {"query": query_obj, "sort": sort_obj}
        meta = {
            "resolved_note": resolved_note,
            "weight_groups": weight_groups,
            "has_weight_group": bool(weight_groups),
            "sort_statgroup": sort_statgroup,
            "sort_id": sort_id,
            "ui_to_payload_idx": ui_to_payload_idx,
        }
        return body, meta

    # ------------------------------------------------------------------
    # 6. 转译单条 Trade2 Fetch 挂单为完整简体中文卡片数据
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_mod_numeric_val(en_s: str) -> float | None:
        s = _clean_poe_markup(str(en_s or "")).strip()
        if not s:
            return None
        nums = [float(x) for x in _NUM_RE.findall(s)]
        if not nums:
            return None
        if len(nums) >= 2 and re.search(r"\d\s*(?:to|-|–|—)\s*\d", s, re.I):
            return round((abs(nums[0]) + abs(nums[1])) / 2.0, 2)
        return nums[0]

    def _parse_fetched_entry(self, entry: dict[str, Any], d2e: float, d2c: float, is_cn: bool = False) -> dict[str, Any]:
        lst = entry.get("listing") or {}
        item = entry.get("item") or {}
        price = lst.get("price") or {}
        amt = float(price.get("amount") or 0)
        cur = str(price.get("currency") or "").lower()
        amt_disp = int(amt) if amt > 0 and float(amt).is_integer() else (round(amt, 2) if amt > 0 else 0)
        cur_short = _TRADE_CUR_SHORT.get(cur, cur.upper()[:6] if cur else "")

        ex_eq = self.trade.currency_to_exalted(cur, amt, is_cn=is_cn) if amt > 0 else 0.0
        div_eq = round(ex_eq / d2e, 2) if d2e > 0 and ex_eq > 0 else 0.0

        acct_obj = lst.get("account") or {}
        online_obj = acct_obj.get("online")
        is_online = bool(online_obj)
        status_tag = ""
        if isinstance(online_obj, dict) and online_obj.get("status"):
            status_tag = str(online_obj.get("status"))
        hideout_token = str(lst.get("hideout_token") or "").strip()
        whisper_token = str(lst.get("whisper_token") or "").strip()
        whisper_txt = str(lst.get("whisper") or "").strip()
        fee_gold = int(lst.get("fee") or 0)
        is_instant = bool(hideout_token or fee_gold > 0 or str(lst.get("method") or "").lower() == "instant")
        indexed_iso = str(lst.get("indexed") or "")

        raw_name = str(item.get("name") or "").strip()
        raw_type = str(item.get("baseType") or item.get("typeLine") or "").strip()
        cn_name = self.translate_item_name(raw_name) if raw_name else ""
        cn_type = self.translate_item_name(raw_type) if raw_type else ""
        frame_type = int(item.get("frameType") or 0)  # 0 normal, 1 magic, 2 rare, 3 unique, 4 gem, 5 currency, 9 foil
        rarity_map = {0: "normal", 1: "magic", 2: "rare", 3: "unique", 4: "gem", 5: "currency", 9: "unique"}
        rarity_cls = rarity_map.get(frame_type, "normal")

        # 提取核心数值（pDPS / eDPS / DPS / AR / EV / ES / Ward / Block / Spirit）
        ext = item.get("extended") or {}
        stats_summary: list[dict[str, str]] = []
        has_block_summary = False
        for k_ext, lbl in (
            ("dps", "总DPS"),
            ("pdps", "物DPS"),
            ("edps", "元DPS"),
            ("ar", "护甲"),
            ("ev", "闪避"),
            ("es", "护盾"),
            ("ward", "结界"),
            ("block", "格挡"),
        ):
            v = ext.get(k_ext)
            if v is not None and float(v) > 0:
                fv = float(v)
                v_str = str(int(round(fv)) if fv >= 10 else round(fv, 1))
                if k_ext == "block":
                    v_str += "%"
                    has_block_summary = True
                stats_summary.append({"k": lbl, "v": v_str})

        # 提取物品属性行（品质/精魂/结界/格挡/暴击/攻速/引路石阶位/宝石等级）
        prop_badges: list[str] = []
        has_ward_summary = any(s["k"] == "结界" for s in stats_summary)
        for prop in (item.get("properties") or []):
            pname = _clean_poe_markup(str(prop.get("name") or "")).strip()
            vals = prop.get("values") or []
            pval = str(vals[0][0]) if vals and isinstance(vals[0], list) and vals[0] else ""
            if not pval:
                continue
            pl = pname.lower()
            if "spirit" in pl or "精魂" in pl:
                stats_summary.append({"k": "精魂", "v": pval})
            elif ("ward" in pl or "结界" in pl) and not has_ward_summary:
                stats_summary.append({"k": "结界", "v": pval})
                has_ward_summary = True
            elif "quality" in pl or "品质" in pl or "品質" in pl:
                prop_badges.append(f"品质 {pval}")
            elif "waystone tier" in pl or "引路石" in pl:
                prop_badges.append(f"T{pval}")
            elif "level" in pl and frame_type == 4:
                prop_badges.append(f"Lv.{pval}")
            elif "attacks per second" in pl:
                prop_badges.append(f"攻速 {pval}")
            elif "critical" in pl:
                prop_badges.append(f"暴击 {pval}")
            elif "block" in pl and not has_block_summary:
                prop_badges.append(f"格挡 {pval}")
                has_block_summary = True

        ilvl = int(item.get("ilvl") or 0)
        sockets = item.get("sockets") or []
        socket_cnt = len(sockets) if isinstance(sockets, list) else 0
        stack_size = int(item.get("stackSize") or 0)

        affix_tier_seen: set[tuple[str, str]] = set()
        affix_p_fallback = 0
        affix_s_fallback = 0
        affix_seq = 0

        def _tx_mods(field_name: str, kind: str) -> list[dict[str, Any]]:
            nonlocal affix_p_fallback, affix_s_fallback, affix_seq
            res_list: list[dict[str, Any]] = []
            is_affix_kind = kind in ("explicit", "fractured", "desecrated", "crafted")
            for raw_entry in (item.get(field_name) or []):
                stat_hash = ""
                tier_tag = ""
                tier_rank = 99
                roll_range = ""
                if isinstance(raw_entry, dict):
                    en_s = _clean_poe_markup(str(raw_entry.get("description") or raw_entry.get("text") or "")).strip()
                    stat_hash = str(raw_entry.get("hash") or "").strip()
                    sub_mods = raw_entry.get("mods") or []
                    if isinstance(sub_mods, dict):
                        sub_mods = [sub_mods]
                    tiers: list[str] = []
                    ranges: list[str] = []
                    for sm in sub_mods:
                        if not isinstance(sm, dict):
                            continue
                        t_raw = str(sm.get("tier") or "").strip().upper()
                        sm_name = str(sm.get("name") or "").strip()
                        if t_raw:
                            if t_raw.startswith("P") and t_raw[1:].isdigit():
                                n = int(t_raw[1:])
                                tiers.append(f"前T{n}")
                                tier_rank = min(tier_rank, n)
                                if is_affix_kind:
                                    affix_seq += 1
                                    dedup_k = (sm_name or f"_anon_{affix_seq}", t_raw)
                                    if dedup_k not in affix_tier_seen:
                                        affix_tier_seen.add(dedup_k)
                                        affix_p_fallback += 1
                            elif t_raw.startswith("S") and t_raw[1:].isdigit():
                                n = int(t_raw[1:])
                                tiers.append(f"后T{n}")
                                tier_rank = min(tier_rank, n)
                                if is_affix_kind:
                                    affix_seq += 1
                                    dedup_k = (sm_name or f"_anon_{affix_seq}", t_raw)
                                    if dedup_k not in affix_tier_seen:
                                        affix_tier_seen.add(dedup_k)
                                        affix_s_fallback += 1
                            else:
                                tiers.append(t_raw)
                        mags = sm.get("magnitudes") or []
                        if isinstance(mags, dict):
                            mags = [mags]
                        for mg in mags:
                            if not isinstance(mg, dict):
                                continue
                            mn_v = str(mg.get("min") or "").strip()
                            mx_v = str(mg.get("max") or "").strip()
                            if mn_v and mx_v and mn_v != mx_v:
                                ranges.append(f"{mn_v}-{mx_v}")
                    if tiers:
                        tier_tag = "+".join(tiers[:2])
                    if ranges:
                        roll_range = " / ".join(ranges[:2])
                else:
                    en_s = _clean_poe_markup(str(raw_entry or "")).strip()
                if not en_s:
                    continue
                cn_s = self.translate_mod_line(en_s, stat_hash=stat_hash)
                is_bonded = bool(
                    en_s.lower().startswith("bonded:")
                    or cn_s.startswith(("命定:", "命定：", "契约:", "契约："))
                )
                m_obj: dict[str, Any] = {"kind": kind, "cn": cn_s, "en": en_s}
                rval = self._extract_mod_numeric_val(en_s)
                if rval is not None:
                    m_obj["roll_val"] = rval
                if tier_tag:
                    m_obj["tier"] = tier_tag
                    m_obj["tier_rank"] = tier_rank
                if roll_range:
                    m_obj["range"] = roll_range
                if stat_hash:
                    m_obj["stat_id"] = stat_hash[5:] if stat_hash.startswith("stat.") else stat_hash
                if is_bonded:
                    m_obj["bonded"] = True
                    m_obj["bonded_tip"] = "仅萨满升华/特定暗金生效"
                res_list.append(m_obj)
            return res_list

        mods: list[dict[str, Any]] = []
        mods.extend(_tx_mods("enchantMods", "enchant"))
        mods.extend(_tx_mods("runeMods", "rune"))
        mods.extend(_tx_mods("implicitMods", "implicit"))
        mods.extend(_tx_mods("fracturedMods", "fractured"))
        mods.extend(_tx_mods("explicitMods", "explicit"))
        mods.extend(_tx_mods("desecratedMods", "desecrated"))
        mods.extend(_tx_mods("craftedMods", "crafted"))

        # 计算稀有装备空前缀 / 空后缀（优先采用 extended.mods，其次回退词缀 P*/S* 等阶）
        open_prefixes: int | None = None
        open_suffixes: int | None = None
        if frame_type == 2:
            ext_p = 0
            ext_s = 0
            ext_mods_map = ext.get("mods") if isinstance(ext.get("mods"), dict) else {}
            for em_k in ("explicit", "fractured", "desecrated", "crafted"):
                for em in (ext_mods_map.get(em_k) or []):
                    if not isinstance(em, dict):
                        continue
                    tr = str(em.get("tier") or "").strip().upper()
                    if tr.startswith("P") and tr[1:].isdigit():
                        ext_p += 1
                    elif tr.startswith("S") and tr[1:].isdigit():
                        ext_s += 1
            p_cnt = ext_p if (ext_p + ext_s) > 0 else affix_p_fallback
            s_cnt = ext_s if (ext_p + ext_s) > 0 else affix_s_fallback
            if (p_cnt + s_cnt) > 0:
                tl_low = f"{raw_type} {cn_type}".lower()
                max_side = 2 if any(k in tl_low for k in ("jewel", "tablet", "珠宝", "碑牌", "石板")) else 3
                open_prefixes = max(0, max_side - p_cnt)
                open_suffixes = max(0, max_side - s_cnt)

        flags: list[str] = []
        if item.get("twiceCorrupted") or item.get("twice_corrupted"):
            flags.append("双瓦")
        elif item.get("corrupted"):
            flags.append("已腐化")
        if item.get("mutated"):
            flags.append("瓦尔培育")
        if item.get("sanctified"):
            flags.append("已圣化")
        if item.get("desecrated") or item.get("desecratedMods"):
            flags.append("已亵渎")
        if item.get("veiled"):
            flags.append("未揭示")
        if item.get("foreseeing"):
            flags.append("已预视")
        if item.get("fractured") or item.get("fracturedMods"):
            flags.append("已分裂")
        if item.get("duplicated"):
            flags.append("已镜像")
        if item.get("foilVariation") is not None or frame_type == 9:
            flags.append("闪光")
        if item.get("identified") is False:
            flags.append("未鉴定")
        if item.get("unidentifiedTier"):
            flags.append(f"未鉴定 T{item['unidentifiedTier']}")

        return {
            "id": str(entry.get("id") or ""),
            "name_cn": cn_name,
            "name_en": raw_name,
            "type_cn": cn_type,
            "type_en": raw_type,
            "rarity": rarity_cls,
            "icon": str(item.get("icon") or ""),
            "ilvl": ilvl,
            "sockets": socket_cnt,
            "stack_size": stack_size,
            "stats_summary": stats_summary[:7],
            "prop_badges": prop_badges[:6],
            "flags": flags,
            "open_prefixes": open_prefixes,
            "open_suffixes": open_suffixes,
            "mods": mods,
            "amount": amt_disp,
            "currency": cur,
            "currency_short": cur_short,
            "exalted_eq": round(ex_eq, 1),
            "divine_eq": div_eq,
            "account": str(acct_obj.get("name") or ""),
            "ign": str(acct_obj.get("lastCharacterName") or acct_obj.get("name") or ""),
            "is_online": is_online,
            "online_status": status_tag,
            "is_instant_buyout": is_instant,
            "fee": fee_gold,
            "indexed_rel": _format_relative_time(indexed_iso),
            "indexed_iso": indexed_iso,
            "hideout_token": hideout_token,
            "whisper_token": whisper_token,
            "whisper": whisper_txt,
            "stash_name": str((lst.get("stash") or {}).get("name") or ""),
        }

    # ------------------------------------------------------------------
    # 6.5 本地加权总分计算（支持 v1 严格越界淘汰 + v2 越界记0分）& 价格分布去噪统计
    # ------------------------------------------------------------------
    def _extract_item_stat_values(self, card: dict[str, Any]) -> tuple[dict[str, float], dict[str, float]]:
        """从已解析卡片中提取 exact stat_id -> 数值、suffix -> 数值，并计算常用 pseudo.* 综合值。"""
        exact_vals: dict[str, float] = {}
        suffix_vals: dict[str, float] = {}

        fire_res = 0.0
        cold_res = 0.0
        light_res = 0.0
        chaos_res = 0.0
        all_ele_res = 0.0
        flat_life = 0.0
        flat_mana = 0.0
        flat_es = 0.0
        inc_es = 0.0
        inc_ms = 0.0
        str_val = 0.0
        dex_val = 0.0
        int_val = 0.0
        all_attr = 0.0
        affix_count = 0
        fractured_count = 0
        desecrated_count = 0
        crafted_count = 0
        implicit_count = 0
        enchant_count = 0
        uses_rem = 0.0

        for m in (card.get("mods") or []):
            kind = str(m.get("kind") or "explicit")
            if kind in ("explicit", "fractured", "desecrated", "crafted"):
                affix_count += 1
            if kind == "fractured":
                fractured_count += 1
            elif kind == "desecrated":
                desecrated_count += 1
            elif kind == "crafted":
                crafted_count += 1
            elif kind == "implicit":
                implicit_count += 1
            elif kind == "enchant":
                enchant_count += 1

            val = m.get("roll_val")
            if val is None:
                val = self._extract_mod_numeric_val(str(m.get("en") or m.get("cn") or ""))
            sid = str(m.get("stat_id") or "").strip()
            if sid and val is not None:
                fv = float(val)
                exact_vals[sid] = exact_vals.get(sid, 0.0) + fv
                if "." in sid:
                    suf = sid.split(".", 1)[1]
                    suffix_vals[suf] = suffix_vals.get(suf, 0.0) + fv

            en_l = str(m.get("en") or "").lower()
            cn_l = str(m.get("cn") or "").lower()
            if val is None:
                continue
            fv = float(val)
            if "to all elemental resistances" in en_l or "所有元素抗性" in cn_l or "全元素抗性" in cn_l:
                all_ele_res += fv
            elif "to fire and cold resistances" in en_l:
                fire_res += fv
                cold_res += fv
            elif "to fire and lightning resistances" in en_l:
                fire_res += fv
                light_res += fv
            elif "to cold and lightning resistances" in en_l:
                cold_res += fv
                light_res += fv
            elif "to fire resistance" in en_l or "火焰抗性" in cn_l:
                fire_res += fv
            elif "to cold resistance" in en_l or "冰霜抗性" in cn_l:
                cold_res += fv
            elif "to lightning resistance" in en_l or "闪电抗性" in cn_l:
                light_res += fv
            elif "to chaos resistance" in en_l or "混沌抗性" in cn_l:
                chaos_res += fv
            elif "to maximum life" in en_l or ("最大生命" in cn_l and "%" not in cn_l) or ("生命上限" in cn_l and "%" not in cn_l):
                flat_life += fv
            elif "to maximum mana" in en_l or ("最大魔力" in cn_l and "%" not in cn_l) or ("魔力上限" in cn_l and "%" not in cn_l):
                flat_mana += fv
            elif "to maximum energy shield" in en_l or ("能量护盾" in cn_l and "%" not in cn_l and "提高" not in cn_l):
                flat_es += fv
            elif "increased maximum energy shield" in en_l:
                inc_es += fv
            elif "increased movement speed" in en_l or "移动速度提高" in cn_l:
                inc_ms += fv
            elif "to all attributes" in en_l or "所有属性" in cn_l or "全属性" in cn_l:
                all_attr += fv
            elif "to strength and dexterity" in en_l:
                str_val += fv
                dex_val += fv
            elif "to strength and intelligence" in en_l:
                str_val += fv
                int_val += fv
            elif "to dexterity and intelligence" in en_l:
                dex_val += fv
                int_val += fv
            elif "to strength" in en_l or (re.search(r"[+#]\s*力量$", cn_l) is not None):
                str_val += fv
            elif "to dexterity" in en_l or (re.search(r"[+#]\s*敏捷$", cn_l) is not None):
                dex_val += fv
            elif "to intelligence" in en_l or (re.search(r"[+#]\s*智慧$", cn_l) is not None):
                int_val += fv
            elif "uses remaining" in en_l or "剩余使用次数" in cn_l or "剩余次数" in cn_l:
                uses_rem = max(uses_rem, fv)

        tot_str = str_val + all_attr
        tot_dex = dex_val + all_attr
        tot_int = int_val + all_attr
        tot_fire = fire_res + all_ele_res
        tot_cold = cold_res + all_ele_res
        tot_light = light_res + all_ele_res
        tot_ele = tot_fire + tot_cold + tot_light
        tot_res = tot_ele + chaos_res
        # PoE2 中每 1 点力量提供 +2 生命上限
        tot_life = flat_life + tot_str * 2.0
        tot_mana = flat_mana + tot_int * 2.0

        pseudo_map: dict[str, float] = {
            "pseudo.pseudo_total_fire_resistance": tot_fire,
            "pseudo.pseudo_total_cold_resistance": tot_cold,
            "pseudo.pseudo_total_lightning_resistance": tot_light,
            "pseudo.pseudo_total_elemental_resistance": tot_ele,
            "pseudo.pseudo_total_chaos_resistance": chaos_res,
            "pseudo.pseudo_total_resistance": tot_res,
            "pseudo.pseudo_total_all_elemental_resistances": all_ele_res,
            "pseudo.pseudo_total_strength": tot_str,
            "pseudo.pseudo_total_dexterity": tot_dex,
            "pseudo.pseudo_total_intelligence": tot_int,
            "pseudo.pseudo_total_all_attributes": all_attr,
            "pseudo.pseudo_total_attributes": tot_str + tot_dex + tot_int,
            "pseudo.pseudo_total_life": tot_life,
            "pseudo.pseudo_total_mana": tot_mana,
            "pseudo.pseudo_total_energy_shield": flat_es,
            "pseudo.pseudo_increased_energy_shield": inc_es,
            "pseudo.pseudo_increased_movement_speed": inc_ms,
            "pseudo.pseudo_number_of_affix_mods": float(affix_count),
            "pseudo.pseudo_number_of_fractured_mods": float(fractured_count),
            "pseudo.pseudo_number_of_desecrated_mods": float(desecrated_count),
            "pseudo.pseudo_number_of_crafted_mods": float(crafted_count),
            "pseudo.pseudo_number_of_implicit_mods": float(implicit_count),
            "pseudo.pseudo_number_of_enchant_mods": float(enchant_count),
            "pseudo.pseudo_number_of_uses_remaining": uses_rem,
        }
        if card.get("open_prefixes") is not None:
            pseudo_map["pseudo.pseudo_number_of_empty_prefix_mods"] = float(card["open_prefixes"])
        if card.get("open_suffixes") is not None:
            pseudo_map["pseudo.pseudo_number_of_empty_suffix_mods"] = float(card["open_suffixes"])
        if card.get("open_prefixes") is not None and card.get("open_suffixes") is not None:
            pseudo_map["pseudo.pseudo_number_of_empty_affix_mods"] = float(card["open_prefixes"] + card["open_suffixes"])

        for pk, pv in pseudo_map.items():
            if pv != 0.0:
                exact_vals[pk] = pv
        return exact_vals, suffix_vals

    def _evaluate_weight_groups(
        self,
        items: list[dict[str, Any]],
        weight_groups: list[dict[str, Any]],
        *,
        filter_items: bool,
        sort_statgroup: tuple[int, str] | None = None,
    ) -> list[dict[str, Any]]:
        """在本地按官方 v1(weight) / v2(weight2) 语义精确计算每件挂单的加权总分。"""
        if not weight_groups or not items:
            return items

        primary_pidx = sort_statgroup[0] if sort_statgroup else weight_groups[0]["payload_idx"]
        out: list[dict[str, Any]] = []
        for card in items:
            exact_vals, suffix_vals = self._extract_item_stat_values(card)
            passed = True
            primary_score: float | None = None

            for wg in weight_groups:
                gtype = wg["type"]  # "weight" or "weight2"
                g_score = 0.0
                for flt in wg["filters"]:
                    sid = flt["id"]
                    val: float | None = exact_vals.get(sid)
                    if val is None and "." in sid and not sid.startswith("pseudo."):
                        val = suffix_vals.get(sid.split(".", 1)[1])
                    if val is None:
                        continue
                    fmin = flt.get("min")
                    fmax = flt.get("max")
                    out_of_bounds = (fmin is not None and val < fmin) or (fmax is not None and val > fmax)
                    if out_of_bounds:
                        if gtype == "weight":
                            # v1: 单条词缀越界即淘汰该挂单
                            passed = False
                            break
                        # v2 (weight2): 越界仅记 0 分，不淘汰
                        continue
                    g_score += val * float(flt.get("weight", 1.0))
                if not passed:
                    break
                if filter_items:
                    if wg.get("min") is not None and g_score < float(wg["min"]):
                        passed = False
                        break
                    if wg.get("max") is not None and g_score > float(wg["max"]):
                        passed = False
                        break
                if wg["payload_idx"] == primary_pidx or primary_score is None:
                    primary_score = g_score

            if filter_items and not passed:
                continue
            if primary_score is not None:
                card["weighted_score"] = round(primary_score, 2)
            out.append(card)

        if sort_statgroup:
            _, sdir = sort_statgroup
            reverse = sdir != "asc"
            out.sort(key=lambda x: float(x.get("weighted_score") or 0.0), reverse=reverse)
        return out

    @staticmethod
    def _build_guest_weight_fallback_body(body: dict[str, Any], max_per_group: int | None = None) -> dict[str, Any]:
        """构造游客模式降级查询：将 weight/weight2 组安全转为 count(min=1) 拉取在售候选，再由本地精确算分。"""
        fb = json.loads(json.dumps(body))
        new_stats: list[dict[str, Any]] = []
        for grp in (fb.get("query", {}).get("stats") or []):
            gtype = str(grp.get("type") or "and").lower()
            if gtype in ("weight", "weight2"):
                flts = list(grp.get("filters") or [])
                if max_per_group is not None and len(flts) > max_per_group:
                    flts.sort(
                        key=lambda x: abs(float((x.get("value") or {}).get("weight", 1.0))),
                        reverse=True,
                    )
                    flts = flts[:max_per_group]
                clean_flts = []
                for f in flts:
                    if not f.get("id"):
                        continue
                    opt_v = (f.get("value") or {}).get("option")
                    clean_flts.append({"id": f["id"], "value": {"option": opt_v}} if opt_v is not None else {"id": f["id"]})
                if clean_flts:
                    new_stats.append({"type": "count", "value": {"min": 1}, "filters": clean_flts})
            else:
                new_stats.append(grp)
        fb["query"]["stats"] = new_stats or [{"type": "and", "filters": []}]
        # count 组无法使用 statgroup 排序，先按 price asc 拉取再本地按 weighted_score 排序
        if any(str(k).startswith("statgroup") for k in (fb.get("sort") or {}).keys()):
            fb["sort"] = {"price": "asc"}
        return fb

    def _compute_price_stats(self, items: list[dict[str, Any]], d2e: float) -> dict[str, Any]:
        """利用 price_engine.denoise_trade_listings 计算去噪价格分布 + 5 桶直方图。"""
        if not items:
            return {"count": 0, "suspect_count": 0, "suspect_ids": [], "histogram": []}

        denoise = denoise_trade_listings(items, d2e)
        suspect_ids = [str(it.get("id") or "") for it in items if it.get("suspect") and it.get("id")]
        all_prices = [float(it.get("exalted_eq") or 0) for it in items if float(it.get("exalted_eq") or 0) > 0]
        clean_prices = [
            float(it.get("exalted_eq") or 0)
            for it in items
            if not it.get("suspect") and float(it.get("exalted_eq") or 0) > 0
        ]
        use_prices = sorted(clean_prices) if len(clean_prices) >= 2 else sorted(all_prices)
        if not use_prices:
            return {
                "count": len(items),
                "suspect_count": len(suspect_ids),
                "suspect_ids": suspect_ids,
                "histogram": [],
            }

        p_min = use_prices[0]
        p_max = use_prices[-1]
        p_med = statistics.median(use_prices)
        p75_idx = min(len(use_prices) - 1, max(0, int(round((len(use_prices) - 1) * 0.75))))
        p75 = use_prices[p75_idx]
        p_avg = sum(use_prices) / len(use_prices)

        # 5 桶价格直方图
        buckets: list[dict[str, Any]] = []
        if p_max <= p_min + 1e-6:
            buckets.append({
                "min_ex": round(p_min, 1),
                "max_ex": round(p_max, 1),
                "label": f"{int(round(p_min))}E",
                "count": len(use_prices),
                "pct": 100,
            })
        else:
            step = (p_max - p_min) / 5.0
            counts = [0] * 5
            for v in use_prices:
                bi = min(4, max(0, int((v - p_min) / step)))
                counts[bi] += 1
            max_c = max(counts) or 1
            for bi in range(5):
                lo = p_min + bi * step
                hi = p_max if bi == 4 else (p_min + (bi + 1) * step)
                buckets.append({
                    "min_ex": round(lo, 1),
                    "max_ex": round(hi, 1),
                    "label": f"{int(round(lo))}-{int(round(hi))}E",
                    "count": counts[bi],
                    "pct": int(round(counts[bi] * 100 / max_c)),
                })

        return {
            "count": len(items),
            "raw_min_ex": round(float(denoise.get("min_ex") or p_min), 1),
            "min_ex": round(float(denoise.get("fair_min_ex") or p_min), 1),
            "median_ex": round(float(denoise.get("fair_median_ex") or p_med), 1),
            "median_div": round(float(denoise.get("fair_median_div") or (p_med / max(1.0, d2e))), 2),
            "p75_ex": round(p75, 1),
            "avg_ex": round(p_avg, 1),
            "suspect_count": len(suspect_ids),
            "suspect_ids": suspect_ids,
            "denoise_warning": str(denoise.get("denoise_warning") or ""),
            "histogram": buckets,
        }

    # ------------------------------------------------------------------
    # 7. 执行实时搜索、分页加载、剪贴板导入与实时盯盘
    # ------------------------------------------------------------------
    def _get_rates(self, is_cn: bool) -> tuple[float, float]:
        return self.trade.get_effective_rates(is_cn=is_cn)

    @staticmethod
    def _parse_http_error_body(he: urllib.error.HTTPError) -> tuple[int | None, str, str]:
        raw = ""
        err_code: int | None = None
        err_msg = ""
        try:
            raw = he.read().decode("utf-8", errors="replace").strip()
            if raw:
                ej = json.loads(raw)
                eo = ej.get("error") or {}
                if isinstance(eo, dict):
                    if eo.get("code") is not None:
                        err_code = int(eo.get("code"))
                    err_msg = str(eo.get("message") or "").strip()
        except Exception:
            pass
        return err_code, err_msg, raw

    def _post_search_with_guest_fallback(
        self,
        search_url: str,
        body: dict[str, Any],
        hdrs: dict[str, str],
        host_key: str,
        cookie_val: str,
        meta: dict[str, Any],
    ) -> tuple[dict[str, Any], bool, str]:
        """POST 搜索请求；若游客模式触发 weight/weight2 复杂度限制 (HTTP 400 code=2)，自动降级到本地加权。"""
        try:
            self.trade._rate_limiter.wait_slot(host_key)
            search_res, s_hdrs = _http_json_with_headers(search_url, method="POST", body=body, headers=hdrs, timeout=12.0)
            self.trade._rate_limiter.observe_headers(host_key, s_hdrs)
            self._last_via_cloud_relay = bool(s_hdrs and str(s_hdrs.get("X-PoE2Lab-Via") or "").lower() == "cloud_relay")
            return search_res, False, ""
        except urllib.error.HTTPError as he:
            err_code, err_msg, raw_body = self._parse_http_error_body(he)
            is_too_complex = he.code == 400 and (err_code == 2 or "complex" in err_msg.lower())
            if is_too_complex and not cookie_val and meta.get("has_weight_group"):
                # 游客模式优雅降级：count(min=1) -> 若仍超限则裁剪至权重最高的前 4 条词缀
                for cap in (None, 4):
                    fb_body = self._build_guest_weight_fallback_body(body, max_per_group=cap)
                    try:
                        self.trade._rate_limiter.wait_slot(host_key)
                        fb_res, fb_hdrs = _http_json_with_headers(search_url, method="POST", body=fb_body, headers=hdrs, timeout=12.0)
                        self.trade._rate_limiter.observe_headers(host_key, fb_hdrs)
                        return (
                            fb_res,
                            True,
                            "游客模式已自动本地计算加权总分（绑定 POESESSID 后启用官盘全库加权检索）",
                        )
                    except urllib.error.HTTPError as he2:
                        ec2, em2, _ = self._parse_http_error_body(he2)
                        if cap is None and he2.code == 400 and (ec2 == 2 or "complex" in em2.lower()):
                            continue
                        he2._poe2_parsed_err = (ec2, em2, "")  # type: ignore[attr-defined]
                        raise he2
            # 若官盘拒绝特定排序键（如部分特殊分类不支持 stack_size），自动回退 price asc
            if he.code == 400 and "sort" in err_msg.lower() and body.get("sort") != {"price": "asc"}:
                retry_body = dict(body)
                retry_body["sort"] = {"price": "asc"}
                self.trade._rate_limiter.wait_slot(host_key)
                r_res, r_hdrs = _http_json_with_headers(search_url, method="POST", body=retry_body, headers=hdrs, timeout=12.0)
                self.trade._rate_limiter.observe_headers(host_key, r_hdrs)
                return r_res, False, "当前排序键不受官盘该分类支持，已自动按价格升序展示"
            he._poe2_parsed_err = (err_code, err_msg, raw_body)  # type: ignore[attr-defined]
            raise he

    def _resolve_realm_ctx(self, realm: str) -> tuple[str, bool, str, str, str, str]:
        eff_realm = (realm or str(self.cfg.get("realm") or "global")).strip().lower()
        is_cn = eff_realm == "cn"
        host = "https://poe.game.qq.com" if is_cn else "https://www.pathofexile.com"
        cfg_gl = (self.cfg.get("global_league") or "").strip()
        live_gl = (self.trade.market_snap.get("league") or "").strip()
        league = (
            (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
            if is_cn
            else ((live_gl if cfg_gl in ("", "Standard") and live_gl else cfg_gl) or "Conquerors of Wraeclast")
        )
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()
        host_key = "cn" if is_cn else "global"
        return eff_realm, is_cn, host, league, cookie_val, host_key

    def execute_search(self, params: dict[str, Any], realm: str = "") -> dict[str, Any]:
        """执行官方 Trade2 搜索并拉取首页前 10 条结果（全中文卡片转译 + 去噪统计 + 游客加权兜底）。"""
        if isinstance(params, dict) and params.get("__action") == "diagnose_network":
            return self.trade.diagnose_trade_network()
        sync_trade_net_config_from_store(self.cfg)
        self._ensure_loaded()
        eff_realm, is_cn, host, league, cookie_val, host_key = self._resolve_realm_ctx(realm)

        body, meta = self.build_trade2_payload(params, eff_realm)
        q_json = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        portal_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}?q={urllib.parse.quote(q_json)}"

        if is_cn and not cookie_val:
            return {
                "ok": False,
                "needs_cookie": True,
                "realm": eff_realm,
                "league": league,
                "portal_url": portal_url,
                "error": "腾讯国服官方集市需要本机 POESESSID 才能直拉在售挂单（仅存本机，在主控台「设置」填入即可；也可点「打开官盘 ↗」直接查看）。",
                "items": [],
            }

        search_url = f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}"
        hdrs: dict[str, str] = {"Origin": host, "Referer": portal_url}
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"

        try:
            search_res, used_guest_fb, fb_note = self._post_search_with_guest_fallback(
                search_url, body, hdrs, host_key, cookie_val, meta
            )
            qid = str(search_res.get("id") or "")
            all_ids = [str(x) for x in (search_res.get("result") or []) if x]
            total = int(search_res.get("total") or 0)
            result_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}/{qid}" if qid else portal_url

            notes = [x for x in (meta.get("resolved_note") or "", fb_note) if x]
            resolved_note = " · ".join(notes)

            hist = self._record_history(params, total)
            if not all_ids:
                if qid:
                    self._save_session(qid, all_ids, eff_realm, league, host, result_url, total, meta, used_guest_fb, [])
                return {
                    "ok": True,
                    "query_id": qid,
                    "realm": eff_realm,
                    "league": league,
                    "total": total,
                    "fetched_count": 0,
                    "has_more": False,
                    "portal_url": result_url,
                    "resolved_note": resolved_note,
                    "guest_weight_fallback": used_guest_fb,
                    "price_stats": {"count": 0, "suspect_count": 0, "suspect_ids": [], "histogram": []},
                    "items": [],
                    "history": hist,
                }

            first_batch = all_ids[:10]
            raw_items = self._fetch_batch(host, host_key, qid, first_batch, hdrs, is_cn)
            fetched_cursor = len(first_batch)

            w_groups = meta.get("weight_groups") or []
            sort_sg = meta.get("sort_statgroup")
            if used_guest_fb and w_groups:
                items = self._evaluate_weight_groups(raw_items, w_groups, filter_items=True, sort_statgroup=sort_sg)
                # 若本地过滤后不足 5 条且仍有候选，多拉 1 批（最多 10 条）补充结果
                if len(items) < 5 and len(all_ids) > fetched_cursor:
                    second_batch = all_ids[fetched_cursor : fetched_cursor + 10]
                    more_raw = self._fetch_batch(host, host_key, qid, second_batch, hdrs, is_cn)
                    fetched_cursor += len(second_batch)
                    items = self._evaluate_weight_groups(
                        raw_items + more_raw, w_groups, filter_items=True, sort_statgroup=sort_sg
                    )
            elif w_groups:
                # 已绑 POESESSID 的官盘原生加权结果：同样算出本地加权分方便卡片直观展示，但不二次淘汰官盘结果
                items = self._evaluate_weight_groups(raw_items, w_groups, filter_items=False, sort_statgroup=None)
            else:
                items = raw_items

            d2e, _ = self._get_rates(is_cn)
            price_stats = self._compute_price_stats(items, d2e)

            if qid:
                self._save_session(qid, all_ids, eff_realm, league, host, result_url, total, meta, used_guest_fb, list(items))

            return {
                "ok": True,
                "query_id": qid,
                "realm": eff_realm,
                "league": league,
                "total": total,
                "fetched_count": fetched_cursor,
                "has_more": len(all_ids) > fetched_cursor,
                "portal_url": result_url,
                "resolved_note": resolved_note,
                "via_cloud_relay": bool(getattr(self, "_last_via_cloud_relay", False)),
                "guest_weight_fallback": used_guest_fb,
                "price_stats": price_stats,
                "items": items,
                "history": hist,
            }
        except urllib.error.HTTPError as he:
            return self._format_http_error(he, host_key, eff_realm, league, portal_url)
        except Exception as exc:
            err_msg, is_net_to = format_trade_network_error(exc, host_key, net_mode=str(self.cfg.get("trade_net_mode") or "auto"))
            return {
                "ok": False,
                "realm": eff_realm,
                "league": league,
                "portal_url": portal_url,
                "is_network_timeout": is_net_to,
                "error": err_msg,
                "items": [],
            }

    def _save_session(
        self,
        qid: str,
        all_ids: list[str],
        realm: str,
        league: str,
        host: str,
        portal_url: str,
        total: int,
        meta: dict[str, Any],
        guest_fb: bool,
        items: list[dict[str, Any]],
    ) -> None:
        if len(self._search_sessions) > 20:
            oldest = sorted(self._search_sessions.items(), key=lambda kv: kv[1].get("ts", 0))[0][0]
            self._search_sessions.pop(oldest, None)
        self._search_sessions[qid] = {
            "ids": all_ids,
            "realm": realm,
            "league": league,
            "host": host,
            "portal_url": portal_url,
            "total": total,
            "weight_groups": meta.get("weight_groups") or [],
            "sort_statgroup": meta.get("sort_statgroup"),
            "guest_weight_fallback": guest_fb,
            "items": items,
            "ts": time.time(),
        }

    def fetch_more(
        self,
        query_id: str,
        offset: int = 10,
        count: int = 10,
        limit: int | None = None,
    ) -> dict[str, Any]:
        sess = self._search_sessions.get(str(query_id or ""))
        if not sess:
            return {"ok": False, "error": "搜索会话已过期，请重新点击「搜索市集」"}
        all_ids: list[str] = sess["ids"]
        start = max(0, int(offset))
        n = max(1, min(10, int(limit if limit is not None else count)))
        batch = all_ids[start : start + n]
        if not batch:
            d2e, _ = self._get_rates(sess["realm"] == "cn")
            return {
                "ok": True,
                "query_id": query_id,
                "items": [],
                "fetched_count": len(all_ids),
                "has_more": False,
                "price_stats": self._compute_price_stats(sess.get("items") or [], d2e),
            }

        eff_realm = sess["realm"]
        is_cn = eff_realm == "cn"
        host = sess["host"]
        host_key = "cn" if is_cn else "global"
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()
        hdrs: dict[str, str] = {"Origin": host, "Referer": sess["portal_url"]}
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"
        try:
            raw_items = self._fetch_batch(host, host_key, query_id, batch, hdrs, is_cn)
            w_groups = sess.get("weight_groups") or []
            if w_groups:
                items = self._evaluate_weight_groups(
                    raw_items,
                    w_groups,
                    filter_items=bool(sess.get("guest_weight_fallback")),
                    sort_statgroup=sess.get("sort_statgroup") if sess.get("guest_weight_fallback") else None,
                )
            else:
                items = raw_items
            acc_items = list(sess.get("items") or [])
            seen_ids = {str(x.get("id") or "") for x in acc_items if x.get("id")}
            for it in items:
                iid = str(it.get("id") or "")
                if not iid or iid not in seen_ids:
                    acc_items.append(it)
                    if iid:
                        seen_ids.add(iid)
            sess["items"] = acc_items
            d2e, _ = self._get_rates(is_cn)
            price_stats = self._compute_price_stats(acc_items, d2e)
            new_fetched = start + len(batch)
            return {
                "ok": True,
                "query_id": query_id,
                "items": items,
                "fetched_count": new_fetched,
                "has_more": len(all_ids) > new_fetched,
                "price_stats": price_stats,
            }
        except urllib.error.HTTPError as he:
            return self._format_http_error(he, host_key, eff_realm, sess["league"], sess["portal_url"])
        except Exception as exc:
            return {"ok": False, "error": f"加载更多失败：{str(exc)[:140]}", "items": []}

    def params_from_clipboard(self, raw_text: str) -> dict[str, Any]:
        """解析游戏内 Ctrl+C 剪贴板装备文本，一键生成完整中文市集筛选参数（核心词缀默认勾选，其余暂禁可一键勾选）。"""
        self._ensure_loaded()
        txt = str(raw_text or "").strip()
        if not txt:
            return {"ok": False, "error": "剪贴板为空，请先在游戏内将鼠标悬停装备按 Ctrl+C 复制！"}

        parse_fn = getattr(self.trade, "parse_item_clipboard", None) or parse_item_clipboard
        parsed = parse_fn(txt)
        if not isinstance(parsed, dict) or not parsed.get("ok"):
            return {"ok": False, "error": str((parsed or {}).get("error") or "未识别到有效的 PoE2 装备文本，请在游戏内按 Ctrl+C 复制装备")}

        rarity_zh = str(parsed.get("rarity") or "稀有")
        rar_map = {"传奇": "unique", "稀有": "rare", "魔法": "magic", "普通": "normal"}
        realm = str(self.cfg.get("realm") or "global").strip().lower()
        params: dict[str, Any] = {
            "status": "securable" if realm == "cn" else "available",
            "sort": "price_asc",
        }

        name_raw = str(parsed.get("name") or "").strip()
        base_raw = str(parsed.get("base_type") or "").strip()
        cat = str(parsed.get("trade2_category") or "").strip()
        ilvl = int(parsed.get("ilvl") or 0)
        ls = parsed.get("local_stats") or {}

        if rarity_zh == "传奇" and (name_raw or base_raw):
            if parsed.get("unidentified"):
                en_base, _ = translate_item_text_for_realm(base_raw or name_raw, "global", base_only=True)
                if en_base:
                    params["item_type"] = en_base
                    params["item_label"] = self.translate_item_name(en_base) or base_raw
                params["rarity"] = "unique"
                params["identified"] = "false"
            else:
                en_name, en_base, u_ok = resolve_unique_for_realm(name_raw, base_raw, "global", trade2_category=cat)
                if not u_ok:
                    rn, _, _ = self._resolve_free_term(name_raw)
                    en_name = rn or ""
                if en_name:
                    cn_lbl = self.translate_item_name(en_name) or name_raw
                    params["item_name"] = en_name
                    params["item_label"] = cn_lbl
                if en_base:
                    params["item_type"] = en_base
                params["rarity"] = "unique"
        elif rarity_zh in ("通货", "宝石") and (base_raw or name_raw):
            target_raw = base_raw or name_raw
            en_type, _ = translate_item_text_for_realm(target_raw, "global", base_only=True)
            if not en_type:
                _, rt, _ = self._resolve_free_term(target_raw)
                en_type = rt or target_raw
            params["item_type"] = en_type
            params["item_label"] = self.translate_item_name(en_type) or target_raw
            if int(parsed.get("gem_level") or 0) > 0:
                params["gem_level_min"] = int(parsed["gem_level"])
            if int(parsed.get("sockets") or 0) >= 3:
                params["gem_sockets_min"] = int(parsed["sockets"])
            if int(parsed.get("quality") or 0) >= 15:
                params["quality_min"] = int(parsed["quality"])
            if parsed.get("corrupted"):
                params["corrupted"] = "true"
        else:
            if cat:
                params["category"] = cat
            elif base_raw:
                en_base, _ = translate_item_text_for_realm(base_raw, "global")
                if en_base:
                    params["item_type"] = en_base
                    params["item_label"] = self.translate_item_name(en_base) or base_raw
            if rar_map.get(rarity_zh):
                params["rarity"] = rar_map[rarity_zh]
            if ilvl > 0:
                params["ilvl_min"] = ilvl

            # 武器 / 防具本地数值按 85% 预填下限
            total_dps = float(ls.get("total_dps") or 0)
            pdps = float(ls.get("pdps") or 0)
            if total_dps >= 50:
                if pdps >= 50 and pdps >= total_dps * 0.78:
                    params["pdps_min"] = int(math.floor(pdps * 0.85))
                else:
                    params["dps_min"] = int(math.floor(total_dps * 0.85))
            es_v = float(ls.get("energy_shield") or 0)
            ev_v = float(ls.get("evasion") or 0)
            ar_v = float(ls.get("armour") or 0)
            sp_v = float(ls.get("spirit") or 0)
            if es_v >= 30:
                params["es_min"] = int(math.floor(es_v * 0.85))
            if ev_v >= 80:
                params["ev_min"] = int(math.floor(ev_v * 0.85))
            if ar_v >= 80:
                params["ar_min"] = int(math.floor(ar_v * 0.85))
            if sp_v >= 15:
                params["spirit_min"] = int(math.floor(sp_v * 0.85))

        # 全部已识别词缀：高价值前 2~3 条默认勾选（85% 下限），其余词缀以 disabled=True 加入供玩家一键勾选
        scored_explicits = score_item_mods(parsed)
        all_candidates = list(scored_explicits) + list(parsed.get("implicits") or [])
        has_wep_dps = bool(params.get("dps_min") or params.get("pdps_min"))
        auto_enable_cap = 0 if rarity_zh in ("传奇", "通货", "宝石") else (2 if has_wep_dps else 3)

        filters: list[dict[str, Any]] = []
        seen_sids: set[str] = set()
        enabled_cnt = 0
        for m in all_candidates:
            sid = str(m.get("stat_id") or "").strip()
            if not sid or sid in seen_sids:
                continue
            seen_sids.add(sid)
            sf = _to_stat_filter(m, roll_ratio=0.85)
            st_rec = self._stats_by_id.get(sid)
            raw_pref = sid.split(".")[0] if "." in sid else "explicit"
            disp_t = "augment" if raw_pref == "rune" else (st_rec["t"] if st_rec else raw_pref)
            cn_tpl = (st_rec["cn"] if st_rec else "") or str(m.get("zh") or m.get("raw") or sid)
            en_tpl = (st_rec["en"] if st_rec else "") or str(m.get("raw") or "")
            should_enable = False
            if enabled_cnt < auto_enable_cap and not m.get("is_wep_local_dmg") and m.get("kind") not in ("implicit", "enchant", "rune"):
                should_enable = True
                enabled_cnt += 1
            filters.append({
                "id": sid,
                "t": disp_t,
                "type_cn": STAT_TYPE_CN.get(disp_t, STAT_TYPE_CN.get(raw_pref, "显性")),
                "cn": cn_tpl,
                "en": en_tpl,
                "min": "" if sf.get("min") is None else str(sf["min"]),
                "max": "" if sf.get("max") is None else str(sf["max"]),
                "weight": "",
                "disabled": not should_enable,
            })

        if filters:
            params["stat_groups"] = [{
                "type": "and",
                "min": "",
                "max": "",
                "disabled": False,
                "filters": filters,
            }]

        title_disp = name_raw or base_raw or self._summarize_params(params)
        return {
            "ok": True,
            "params": params,
            "summary": self._summarize_params(params),
            "parsed_title": title_disp,
            "enabled_mods": enabled_cnt,
            "total_mods": len(filters),
        }

    def poll_live_diff(
        self,
        params: dict[str, Any],
        seen_ids: list[str] | None = None,
        realm: str = "",
    ) -> dict[str, Any]:
        """安全轮询实时盯盘：遵守官方限流令牌桶，最多仅拉取 5 条真正新上架的挂单。"""
        sync_trade_net_config_from_store(self.cfg)
        self._ensure_loaded()
        eff_realm, is_cn, host, league, cookie_val, host_key = self._resolve_realm_ctx(realm)
        body, meta = self.build_trade2_payload(params or {}, eff_realm)
        q_json = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        portal_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}?q={urllib.parse.quote(q_json)}"

        if is_cn and not cookie_val:
            return {
                "ok": False,
                "rate_limited": False,
                "retry_after": 0,
                "new_items": [],
                "error": "国服实时盯盘需要先绑定本机 POESESSID",
            }

        search_url = f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}"
        hdrs: dict[str, str] = {"Origin": host, "Referer": portal_url}
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"

        seen_set = {str(x) for x in (seen_ids or []) if x}
        try:
            search_res, used_guest_fb, _ = self._post_search_with_guest_fallback(
                search_url, body, hdrs, host_key, cookie_val, meta
            )
            qid = str(search_res.get("id") or "")
            all_ids = [str(x) for x in (search_res.get("result") or []) if x]
            total = int(search_res.get("total") or 0)
            result_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}/{qid}" if qid else portal_url

            new_ids = [rid for rid in all_ids if rid not in seen_set][:5]
            if not new_ids or not qid:
                return {
                    "ok": True,
                    "query_id": qid,
                    "portal_url": result_url,
                    "total": total,
                    "new_items": [],
                    "new_ids": [],
                    "rate_limited": False,
                    "retry_after": 0,
                }

            raw_new = self._fetch_batch(host, host_key, qid, new_ids, hdrs, is_cn)
            w_groups = meta.get("weight_groups") or []
            if w_groups:
                new_items = self._evaluate_weight_groups(
                    raw_new,
                    w_groups,
                    filter_items=used_guest_fb,
                    sort_statgroup=meta.get("sort_statgroup") if used_guest_fb else None,
                )
            else:
                new_items = raw_new

            return {
                "ok": True,
                "query_id": qid,
                "portal_url": result_url,
                "total": total,
                "new_items": new_items,
                "new_ids": [str(it.get("id") or "") for it in new_items if it.get("id")],
                "rate_limited": False,
                "retry_after": 0,
            }
        except urllib.error.HTTPError as he:
            if he.code == 429:
                ra = he.headers.get("Retry-After") if he.headers else ""
                self.trade._rate_limiter.observe_429(host_key, ra)
                retry_s = int(ra) if (ra and str(ra).isdigit()) else 30
                return {
                    "ok": False,
                    "rate_limited": True,
                    "retry_after": retry_s,
                    "new_items": [],
                    "error": f"实时盯盘触发官方限流（429），已自动退避 {retry_s} 秒",
                }
            err_res = self._format_http_error(he, host_key, eff_realm, league, portal_url)
            err_res.update({"rate_limited": False, "retry_after": 0, "new_items": []})
            return err_res
        except Exception as exc:
            err_msg, is_net_to = format_trade_network_error(exc, host_key, net_mode=str(self.cfg.get("trade_net_mode") or "auto"))
            return {
                "ok": False,
                "rate_limited": False,
                "retry_after": 0,
                "is_network_timeout": is_net_to,
                "new_items": [],
                "error": err_msg,
            }

    def _fetch_batch(
        self,
        host: str,
        host_key: str,
        qid: str,
        batch_ids: list[str],
        hdrs: dict[str, str],
        is_cn: bool,
    ) -> list[dict[str, Any]]:
        fetch_url = f"{host}/api/trade2/fetch/{','.join(batch_ids)}?query={urllib.parse.quote(qid)}&realm=poe2"
        self.trade._rate_limiter.wait_slot(host_key)
        fetch_res, f_hdrs = _http_json_with_headers(fetch_url, method="GET", headers=hdrs, timeout=12.0)
        self.trade._rate_limiter.observe_headers(host_key, f_hdrs)
        if f_hdrs and str(f_hdrs.get("X-PoE2Lab-Via") or "").lower() == "cloud_relay":
            self._last_via_cloud_relay = True
        d2e, d2c = self._get_rates(is_cn)
        items: list[dict[str, Any]] = []
        for entry in (fetch_res.get("result") or []):
            if not isinstance(entry, dict):
                continue
            items.append(self._parse_fetched_entry(entry, d2e, d2c, is_cn=is_cn))
        return items

    def _format_http_error(
        self,
        he: urllib.error.HTTPError,
        host_key: str,
        realm: str,
        league: str,
        portal_url: str,
    ) -> dict[str, Any]:
        code = he.code
        cached = getattr(he, "_poe2_parsed_err", None)
        if isinstance(cached, tuple) and len(cached) == 3:
            err_code, detail, _ = cached
        else:
            err_code, detail, _ = self._parse_http_error_body(he)

        if code in (401, 403):
            msg = "POESESSID 已失效或触发风控，请重新从浏览器复制登录后的 POESESSID（或清空后以游客身份查国际服）"
        elif code == 429:
            ra = he.headers.get("Retry-After") if he.headers else ""
            self.trade._rate_limiter.observe_429(host_key, ra)
            wait_s = f" {ra} 秒" if (ra and str(ra).isdigit()) else "几秒"
            msg = f"官方市集触发频率限制（HTTP 429），请等待{wait_s}后再搜"
        elif code == 400 and (err_code == 2 or "too complex" in (detail or "").lower()):
            msg = (
                "查询条件过于复杂（GGG 错误码 2）：游客模式下官方限制复杂词缀组与加权检索，"
                "建议减少部分词缀或在主控台「设置」绑定本机 POESESSID 解锁官盘全库复杂查询"
            )
        elif code in (502, 503, 504, 520, 521, 522, 523, 524, 525):
            msg = (
                f"官方市集或加速器/代理节点临时抖动（HTTP {code} 网关错误，已自动重试 2 次仍超时）："
                "通常为代理链路瞬断或 GGG 市集高峰排队，并非物品名或赛区填错，请点击「立即重试」或切换加速器/代理节点"
            )
        elif code == 500:
            msg = "官方市集服务器内部临时异常（HTTP 500），请稍等片刻点击「立即重试」或精简部分词缀条件"
        elif code == 404:
            msg = f"官方市集赛区「{league}」不存在或已结算（HTTP 404），请在主控台「设置」核对赛区名"
        else:
            tail = f"：{detail[:110]}" if detail else f"（请检查所选物品名或赛区「{league}」）"
            msg = f"官方市集返回 HTTP {code}{tail}"
        return {"ok": False, "realm": realm, "league": league, "portal_url": portal_url, "error": msg, "items": []}
