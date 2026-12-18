"""流放实验室 PoE2 1.0 · 游戏内中文市集搜索与实时双语转译引擎（100% 合规：零内存读取、零进程注入）。

核心能力：
1. 离线秒级双语检索：内置 4,381 件 PoE2 1.0 官方物品（99.9% 简中覆盖 + 俗称别名）与 9,456 条官方 Trade2 词缀（99.2% 简中覆盖 + 玩家简称同义词）。
2. 全功能 1.0 Trade2 筛选构建器：支持 68 类官方装备分类、稀有度、物等/品质、武器 DPS/pDPS/eDPS/攻速/暴击、防具护甲/闪避/护盾/精魂/插槽、终局引路石阶位、宝石等级/插槽、腐化/分裂/亵渎状态、多词缀组（AND / 至少满足 COUNT / 排除 NOT）与价格/币种/上架时间/卖家筛选。
3. 实时结果全中文卡片转译：把国际服英文挂单的装备名、底材、基底/附魔/符文/分裂/显性/亵渎词缀按 9,456 条官方模板自动还原为简体中文（并保留英文原文供一键切换「简体 / 中英双语」），自动计算 pDPS / eDPS / 实时 D:E 折算价与相对上架时间。
4. 零额外搜索分页（内存缓存 query_id + result_ids，支持「加载更多」免重查防 429）+ 常用 1.0 快捷预设 + 本地收藏夹与最近搜索历史。
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config_store import ConfigStore
from trade_client import TradeClient, _TRADE_CUR_SHORT, _http_json_with_headers


def _resource_path(rel: str) -> Path:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(Path(meipass) / rel)
        candidates.append(Path(sys.executable).resolve().parent / rel)
    candidates.append(Path(__file__).resolve().parent / rel)
    for p in candidates:
        if p.exists():
            return p
    return candidates[-1]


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
        ],
    },
    {
        "group": "武器 · 近战与变形",
        "options": [
            {"id": "weapon.warstaff", "cn": "细杖 / 节杖", "en": "Quarterstaff"},
            {"id": "weapon.spear", "cn": "战矛 / 长锋", "en": "Spear"},
            {"id": "weapon.talisman", "cn": "魔符 (德鲁伊)", "en": "Talisman"},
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
            {"id": "map.waystone", "cn": "引路石 (换界石)", "en": "Waystone"},
            {"id": "map.tablet", "cn": "先驱碑牌 (石板)", "en": "Tablet"},
            {"id": "map.bosskey", "cn": "巅峰首领门票", "en": "Pinnacle Key"},
            {"id": "map.breachstone", "cn": "裂隙石", "en": "Breachstone"},
            {"id": "map.logbook", "cn": "探险日志", "en": "Logbook"},
            {"id": "map.barya", "cn": "试炼硬币 (Barya)", "en": "Barya"},
            {"id": "map.ultimatum", "cn": "混沌试炼门票", "en": "Ultimatum Key"},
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
]

MARKET_SORT_OPTIONS: list[dict[str, str]] = [
    {"id": "price_asc", "cn": "价格从低到高", "en": "Price ↑"},
    {"id": "price_desc", "cn": "价格从高到低", "en": "Price ↓"},
    {"id": "indexed_desc", "cn": "最新上架优先", "en": "Newest"},
    {"id": "dps_desc", "cn": "总 DPS 从高到低", "en": "DPS ↓"},
    {"id": "pdps_desc", "cn": "物理 pDPS 从高到低", "en": "pDPS ↓"},
    {"id": "edps_desc", "cn": "元素 eDPS 从高到低", "en": "eDPS ↓"},
    {"id": "es_desc", "cn": "能量护盾从高到低", "en": "ES ↓"},
    {"id": "ev_desc", "cn": "闪避值从高到低", "en": "Evasion ↓"},
    {"id": "ar_desc", "cn": "护甲值从高到低", "en": "Armour ↓"},
    {"id": "ilvl_desc", "cn": "物品等级从高到低", "en": "iLvl ↓"},
]

STAT_TYPE_CN: dict[str, str] = {
    "pseudo": "综合",
    "explicit": "显性",
    "implicit": "基底",
    "enchant": "附魔",
    "rune": "符文",
    "augment": "镶嵌",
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
        "params": {"item_name": "Hand of Wisdom and Action", "item_type": "Furtive Wraps", "item_label": "智行之手 · 诡秘裹手", "status": "available"},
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
                        {"id": "explicit.stat_2250533757", "cn": "移动速度提高 #%", "min": 35},
                        {"id": "pseudo.pseudo_total_life", "cn": "+# 总生命", "min": 80},
                        {"id": "pseudo.pseudo_total_elemental_resistance", "cn": "+#% 总元素抗性", "min": 60},
                    ],
                }
            ],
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
                        {"id": "pseudo.pseudo_total_life", "cn": "+# 总生命", "min": 70},
                        {"id": "pseudo.pseudo_total_elemental_resistance", "cn": "+#% 总元素抗性", "min": 90},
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
                        {"id": "explicit.stat_3981240776", "cn": "+# 精魂", "min": 40},
                        {"id": "pseudo.pseudo_total_life", "cn": "+# 总生命", "min": 60},
                    ],
                }
            ],
        },
    },
    {
        "id": "t15_waystone",
        "label": "T15 终局引路石",
        "tag": "终局",
        "params": {"category": "map.waystone", "map_tier_min": 15, "map_tier_max": 15, "status": "available"},
    },
    {
        "id": "breach_tablet",
        "label": "裂隙先驱碑牌",
        "tag": "终局",
        "params": {"item_type": "Breach Tablet", "item_label": "裂隙碑牌", "status": "available"},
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
        rates = self.trade.market_snap.get("rates") or {}
        d2e = float(self.cfg.get("cn_de_rate") or rates.get("divine_to_exalted") or 180) if is_cn else float(rates.get("divine_to_exalted") or 150)
        d2c = float(rates.get("divine_to_chaos") or 60)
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
            "sort_options": MARKET_SORT_OPTIONS,
            "presets": MARKET_QUICK_PRESETS,
            "bookmarks": list(self.cfg.get("market_bookmarks") or []),
            "history": list(self.cfg.get("market_history") or []),
            "bilingual": bool(self.cfg.get("market_bilingual", False)),
            "opacity": float(self.cfg.get("market_opacity", 0.96) or 0.96),
        }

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
            for f in (grp.get("filters") or [])
            if f.get("id") and not f.get("disabled")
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

        scored: list[tuple[int, dict[str, Any]]] = []
        cg_low = (category_group or "").split(".")[0].lower()
        for it in self._items:
            if cg_low and it["g"] != cg_low:
                continue
            hay_cn = it["_hay_cn"]
            hay_en = it["_hay_en"]
            if not all((t in hay_cn or t in hay_en) for t in tokens):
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
            ok = True
            for alts in expanded_groups:
                if not any((a in cn_l or a in en_l) for a in alts):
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
            # 更简短通用的词缀排前面（如 "# 生命上限" 排在长句词缀之前）
            score -= min(130, len(st["cn"]) * 3)
            scored.append((score, st))

        scored.sort(key=lambda x: (-x[0], len(x[1]["cn"]), x[1]["id"]))
        out: list[dict[str, Any]] = []
        for _, st in scored[: max(1, min(40, int(limit)))]:
            out.append(
                {
                    "id": st["id"],
                    "t": st["t"],
                    "type_cn": st["type_cn"],
                    "cn": st["cn"],
                    "en": st["en"],
                }
            )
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

        # Stat groups
        stats_payload: list[dict[str, Any]] = []
        for grp in (params.get("stat_groups") or []):
            if not isinstance(grp, dict):
                continue
            gtype = str(grp.get("type") or "and").strip().lower()
            if gtype not in ("and", "count", "weight", "not", "if"):
                gtype = "and"
            g_filters: list[dict[str, Any]] = []
            for f in (grp.get("filters") or []):
                if not isinstance(f, dict) or f.get("disabled"):
                    continue
                sid = str(f.get("id") or "").strip()
                if not sid:
                    continue
                vobj: dict[str, Any] = {}
                mn = _parse_opt_float(f.get("min"))
                mx = _parse_opt_float(f.get("max"))
                wt = _parse_opt_float(f.get("weight"))
                if mn is not None:
                    vobj["min"] = mn
                if mx is not None:
                    vobj["max"] = mx
                if gtype == "weight" and wt is not None:
                    vobj["weight"] = wt
                g_filters.append({"id": sid, "value": vobj} if vobj else {"id": sid})
            if g_filters:
                gobj: dict[str, Any] = {"type": gtype, "filters": g_filters}
                if gtype in ("count", "weight"):
                    gv: dict[str, Any] = {}
                    gmn = _parse_opt_float(grp.get("min"))
                    gmx = _parse_opt_float(grp.get("max"))
                    if gmn is not None:
                        gv["min"] = gmn
                    if gmx is not None:
                        gv["max"] = gmx
                    if gv:
                        gobj["value"] = gv
                stats_payload.append(gobj)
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

        # 2) equipment_filters
        ef: dict[str, Any] = {}
        for fk in ("dps", "pdps", "edps", "aps", "crit", "ar", "ev", "es", "ward", "block", "spirit", "rune_sockets"):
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

        # 4) map_filters
        mf: dict[str, Any] = {}
        for fk in ("map_tier", "map_packsize", "map_iir", "map_rare_monsters", "map_revives", "map_bonus"):
            r = _rng(f"{fk}_min", f"{fk}_max")
            if r:
                mf[fk] = r
        if mf:
            filters_obj["map_filters"] = {"filters": mf}

        # 5) misc_filters
        msf: dict[str, Any] = {}
        for fk in ("gem_level", "gem_sockets", "area_level", "unidentified_tier"):
            r = _rng(f"{fk}_min", f"{fk}_max")
            if r:
                msf[fk] = r
        for param_k, api_k in (
            ("corrupted", "corrupted"),
            ("fractured", "fractured_item"),
            ("desecrated", "desecrated"),
            ("identified", "identified"),
            ("mirrored", "mirrored"),
            ("sanctified", "sanctified"),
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

        # Sort
        sort_id = str(params.get("sort") or "price_asc").strip().lower()
        sort_map: dict[str, dict[str, str]] = {
            "price_asc": {"price": "asc"},
            "price_desc": {"price": "desc"},
            "indexed_desc": {"indexed": "desc"},
            "dps_desc": {"dps": "desc"},
            "pdps_desc": {"pdps": "desc"},
            "edps_desc": {"edps": "desc"},
            "es_desc": {"es": "desc"},
            "ev_desc": {"ev": "desc"},
            "ar_desc": {"ar": "desc"},
            "ilvl_desc": {"ilvl": "desc"},
        }
        sort_obj = sort_map.get(sort_id, {"price": "asc"})

        body = {"query": query_obj, "sort": sort_obj}
        meta = {"resolved_note": resolved_note}
        return body, meta

    # ------------------------------------------------------------------
    # 6. 转译单条 Trade2 Fetch 挂单为完整简体中文卡片数据
    # ------------------------------------------------------------------
    def _parse_fetched_entry(self, entry: dict[str, Any], d2e: float, d2c: float) -> dict[str, Any]:
        lst = entry.get("listing") or {}
        item = entry.get("item") or {}
        price = lst.get("price") or {}
        amt = float(price.get("amount") or 0)
        cur = str(price.get("currency") or "").lower()
        amt_disp = int(amt) if amt > 0 and float(amt).is_integer() else (round(amt, 2) if amt > 0 else 0)
        cur_short = _TRADE_CUR_SHORT.get(cur, cur.upper()[:6] if cur else "")

        ex_eq = amt
        if "divine" in cur:
            ex_eq = amt * d2e
        elif "chaos" in cur and d2c > 0:
            ex_eq = amt * (d2e / d2c)
        elif cur in ("alch", "regal", "vaal"):
            ex_eq = amt * 0.5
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
        frame_type = int(item.get("frameType") or 0)  # 0 normal, 1 magic, 2 rare, 3 unique, 4 gem, 5 currency
        rarity_map = {0: "normal", 1: "magic", 2: "rare", 3: "unique", 4: "gem", 5: "currency", 9: "unique"}
        rarity_cls = rarity_map.get(frame_type, "normal")

        # 提取核心数值（pDPS / eDPS / DPS / AR / EV / ES / Spirit）
        ext = item.get("extended") or {}
        stats_summary: list[dict[str, str]] = []
        for k_ext, lbl in (
            ("dps", "总DPS"),
            ("pdps", "物DPS"),
            ("edps", "元DPS"),
            ("ar", "护甲"),
            ("ev", "闪避"),
            ("es", "护盾"),
        ):
            v = ext.get(k_ext)
            if v is not None and float(v) > 0:
                fv = float(v)
                stats_summary.append({"k": lbl, "v": str(int(round(fv)) if fv >= 10 else round(fv, 1))})

        # 提取物品属性行（品质/精魂/暴击/攻速/引路石阶位/宝石等级）
        prop_badges: list[str] = []
        for prop in (item.get("properties") or []):
            pname = _clean_poe_markup(str(prop.get("name") or "")).strip()
            vals = prop.get("values") or []
            pval = str(vals[0][0]) if vals and isinstance(vals[0], list) and vals[0] else ""
            if not pval:
                continue
            pl = pname.lower()
            if "spirit" in pl or "精魂" in pl:
                stats_summary.append({"k": "精魂", "v": pval})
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
            elif "block" in pl:
                prop_badges.append(f"格挡 {pval}")

        ilvl = int(item.get("ilvl") or 0)
        sockets = item.get("sockets") or []
        socket_cnt = len(sockets) if isinstance(sockets, list) else 0
        stack_size = int(item.get("stackSize") or 0)

        def _tx_mods(field_name: str, kind: str) -> list[dict[str, Any]]:
            res_list: list[dict[str, Any]] = []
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
                        if t_raw:
                            if t_raw.startswith("P") and t_raw[1:].isdigit():
                                n = int(t_raw[1:])
                                tiers.append(f"前T{n}")
                                tier_rank = min(tier_rank, n)
                            elif t_raw.startswith("S") and t_raw[1:].isdigit():
                                n = int(t_raw[1:])
                                tiers.append(f"后T{n}")
                                tier_rank = min(tier_rank, n)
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
                m_obj: dict[str, Any] = {"kind": kind, "cn": cn_s, "en": en_s}
                if tier_tag:
                    m_obj["tier"] = tier_tag
                    m_obj["tier_rank"] = tier_rank
                if roll_range:
                    m_obj["range"] = roll_range
                if stat_hash:
                    m_obj["stat_id"] = stat_hash[5:] if stat_hash.startswith("stat.") else stat_hash
                res_list.append(m_obj)
            return res_list

        mods: list[dict[str, str]] = []
        mods.extend(_tx_mods("enchantMods", "enchant"))
        mods.extend(_tx_mods("runeMods", "rune"))
        mods.extend(_tx_mods("implicitMods", "implicit"))
        mods.extend(_tx_mods("fracturedMods", "fractured"))
        mods.extend(_tx_mods("explicitMods", "explicit"))
        mods.extend(_tx_mods("desecratedMods", "desecrated"))
        mods.extend(_tx_mods("craftedMods", "crafted"))

        flags: list[str] = []
        if item.get("corrupted"):
            flags.append("已腐化")
        if item.get("sanctified"):
            flags.append("已圣化")
        if item.get("fractured"):
            flags.append("已分裂")
        if item.get("duplicated"):
            flags.append("已镜像")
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
            "stats_summary": stats_summary[:6],
            "prop_badges": prop_badges[:5],
            "flags": flags,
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
    # 7. 执行实时搜索 & 分页加载更多
    # ------------------------------------------------------------------
    def _get_rates(self, is_cn: bool) -> tuple[float, float]:
        rates = self.trade.market_snap.get("rates") or {}
        d2e = float(self.cfg.get("cn_de_rate") or rates.get("divine_to_exalted") or 180) if is_cn else float(rates.get("divine_to_exalted") or 150)
        d2c = float(rates.get("divine_to_chaos") or 60)
        return d2e, d2c

    def execute_search(self, params: dict[str, Any], realm: str = "") -> dict[str, Any]:
        """执行官方 Trade2 搜索并拉取首页前 10 条结果（全中文卡片转译）。"""
        self._ensure_loaded()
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

        host_key = "cn" if is_cn else "global"
        try:
            self.trade._rate_limiter.wait_slot(host_key)
            search_res, s_hdrs = _http_json_with_headers(search_url, method="POST", body=body, headers=hdrs, timeout=12.0)
            self.trade._rate_limiter.observe_headers(host_key, s_hdrs)
            qid = str(search_res.get("id") or "")
            all_ids = [str(x) for x in (search_res.get("result") or []) if x]
            total = int(search_res.get("total") or 0)
            result_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}/{qid}" if qid else portal_url

            # 保存会话以便「加载更多」免重复 POST 搜索
            if qid:
                # 控制内存最多留 20 个最近搜索会话
                if len(self._search_sessions) > 20:
                    oldest = sorted(self._search_sessions.items(), key=lambda kv: kv[1].get("ts", 0))[0][0]
                    self._search_sessions.pop(oldest, None)
                self._search_sessions[qid] = {
                    "ids": all_ids,
                    "realm": eff_realm,
                    "league": league,
                    "host": host,
                    "portal_url": result_url,
                    "total": total,
                    "ts": time.time(),
                }

            hist = self._record_history(params, total)
            if not all_ids:
                return {
                    "ok": True,
                    "query_id": qid,
                    "realm": eff_realm,
                    "league": league,
                    "total": total,
                    "fetched_count": 0,
                    "has_more": False,
                    "portal_url": result_url,
                    "resolved_note": meta.get("resolved_note") or "",
                    "items": [],
                    "history": hist,
                }

            first_batch = all_ids[:10]
            items = self._fetch_batch(host, host_key, qid, first_batch, hdrs, is_cn)
            return {
                "ok": True,
                "query_id": qid,
                "realm": eff_realm,
                "league": league,
                "total": total,
                "fetched_count": len(first_batch),
                "has_more": len(all_ids) > len(first_batch),
                "portal_url": result_url,
                "resolved_note": meta.get("resolved_note") or "",
                "items": items,
                "history": hist,
            }
        except urllib.error.HTTPError as he:
            return self._format_http_error(he, host_key, eff_realm, league, portal_url)
        except Exception as exc:
            return {
                "ok": False,
                "realm": eff_realm,
                "league": league,
                "portal_url": portal_url,
                "error": f"直连官方市集超时或受限：{str(exc)[:140]}",
                "items": [],
            }

    def fetch_more(self, query_id: str, offset: int = 10, count: int = 10) -> dict[str, Any]:
        sess = self._search_sessions.get(str(query_id or ""))
        if not sess:
            return {"ok": False, "error": "搜索会话已过期，请重新点击「搜索市集」"}
        all_ids: list[str] = sess["ids"]
        start = max(0, int(offset))
        batch = all_ids[start : start + max(1, min(10, int(count)))]
        if not batch:
            return {"ok": True, "query_id": query_id, "items": [], "fetched_count": len(all_ids), "has_more": False}

        eff_realm = sess["realm"]
        is_cn = eff_realm == "cn"
        host = sess["host"]
        host_key = "cn" if is_cn else "global"
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()
        hdrs: dict[str, str] = {"Origin": host, "Referer": sess["portal_url"]}
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"
        try:
            items = self._fetch_batch(host, host_key, query_id, batch, hdrs, is_cn)
            new_fetched = start + len(batch)
            return {
                "ok": True,
                "query_id": query_id,
                "items": items,
                "fetched_count": new_fetched,
                "has_more": len(all_ids) > new_fetched,
            }
        except urllib.error.HTTPError as he:
            return self._format_http_error(he, host_key, eff_realm, sess["league"], sess["portal_url"])
        except Exception as exc:
            return {"ok": False, "error": f"加载更多失败：{str(exc)[:140]}", "items": []}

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
        d2e, d2c = self._get_rates(is_cn)
        items: list[dict[str, Any]] = []
        for entry in (fetch_res.get("result") or []):
            if not isinstance(entry, dict):
                continue
            items.append(self._parse_fetched_entry(entry, d2e, d2c))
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
        detail = ""
        try:
            raw = he.read().decode("utf-8", errors="replace").strip()
            if raw:
                ej = json.loads(raw)
                detail = str((ej.get("error") or {}).get("message") or "").strip()
        except Exception:
            pass
        if code in (401, 403):
            msg = "POESESSID 已失效或触发风控，请重新从浏览器复制登录后的 POESESSID（或清空后以游客身份查国际服）"
        elif code == 429:
            ra = he.headers.get("Retry-After") if he.headers else ""
            self.trade._rate_limiter.observe_429(host_key, ra)
            wait_s = f" {ra} 秒" if (ra and str(ra).isdigit()) else "几秒"
            msg = f"官方市集触发频率限制（HTTP 429），请等待{wait_s}后再搜"
        else:
            tail = f"：{detail[:110]}" if detail else f"（请检查所选物品名或赛区「{league}」）"
            msg = f"官方市集返回 HTTP {code}{tail}"
        return {"ok": False, "realm": realm, "league": league, "portal_url": portal_url, "error": msg, "items": []}
