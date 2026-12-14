"""流放实验室桌面悬浮助手 · 双区服查价、词缀解析与 Trade2 直连引擎。

支持：
1. 国际服 Global（poe2lab.cc 每 30 分钟自动同步行情 + pathofexile.com/api/trade2 实时在售挂单）
2. 腾讯国服 CN（poe.game.qq.com/api/trade2 本机 POESESSID 直连实时挂单 + 汇率折算兜底）
3. 装备词缀 EN/CN 双语解析 + 对接 poe2lab.cc/api/pob/compare_item 获取 1.0 词缀 T 级与换装 DPS/EHP 差值
4. 管理员可选：一键本机采集国服核心通货/预兆均价并推送至 poe2lab.cc/api/market/cn_push
"""
from __future__ import annotations

import json
import math
import re
import ssl
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from config_store import ConfigStore, MARKET_CACHE_PATH

USER_AGENT = "PoE2LabOverlay/1.1.0 (Windows NT 10.0; Win64; x64)"

# 官盘 Trade2 Stat 索引缓存（7,184 条中英文真实 Stat ID，支持稀有装备勾选词缀精准查价）
_STAT_INDEX_LOADED = False
_STAT_INDEX: dict[tuple[str, str], dict[str, Any]] = {}
_STAT_ANY_INDEX: dict[str, dict[str, Any]] = {}
_NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
_MOD_TAG_RE = re.compile(
    r"\s*[\(（](?:implicit|fractured|desecrated|enchant|crafted|augmented|unmet|lightning|fire|cold|chaos|physical|基底|破裂|破碎|亵渎|附魔|工艺|强化)[\)）]\s*",
    re.I,
)
# PoE2 高级说明行内数值区间，例如 "物理伤害提高 16 (15-19)%" / "附加 3 (1-3) - 37 (28-40) 闪电伤害"
_ROLL_RANGE_RE = re.compile(r"\s*[\(（]\s*[+-]?\d+(?:\.\d+)?\s*(?:[-–—~至]\s*[+-]?\d+(?:\.\d+)?)\s*[\)）]")
_TIER_NUM_RE = re.compile(r"(?:等阶|阶层|阶级|tier)\s*[:：]?\s*(\d+)", re.I)

# 武器/护甲/药剂/引路石的基础属性行（绝不当作可查价词缀显示）
_PROP_LINE_RE = re.compile(
    r"^(?:"
    r"requirements|requires|level|str|dex|int|sockets|item level|stack size|quality|"
    r"physical damage|elemental damage|lightning damage|fire damage|cold damage|chaos damage|"
    r"critical hit chance|attacks per second|reload time|weapon range|"
    r"armour|evasion rating|energy shield|block chance|spirit|charm slots|"
    r"waystone tier|waystone drop chance|monster level|area level|"
    r"right click|shift click|place into|corrupted|unidentified|mirrored|split|cannot be traded|"
    r"需求|需要|等级|力量|敏捷|智慧|插槽|物品等级|堆叠数量|品质|"
    r"物理伤害|元素伤害|闪电伤害|火焰伤害|冰霜伤害|混沌伤害|"
    r"暴击率|基础暴击率|攻击速度|每秒攻击次数|装填时间|武器范围|射程|"
    r"护甲|闪避值|闪避|能量护盾|格挡几率|精魂|护符栏位|魔力消耗|充能|持续时间|恢复|"
    r"引路石阶数|引路石掉落几率|怪物等级|区域等级|"
    r"已腐化|未鉴定|已镜像|已分裂|无法交易|右键点击|按住\s*shift|放入"
    r")\s*(?:[:：]|$)",
    re.I,
)


def _strip_roll_ranges(text: str) -> str:
    """剔除 PoE2 高级说明里的区间括号 (15-19) 与尾部标签，还原简洁干净的单条词缀文本。"""
    s = _ROLL_RANGE_RE.sub("", text or "")
    s = _MOD_TAG_RE.sub(" ", s)
    s = re.sub(r"\s*%", "%", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _parse_mod_header(line: str) -> dict[str, Any] | None:
    """解析 PoE2 高级词缀说明头，例如：
    - `{ 基底词缀 }` / `{ Implicit Modifier }`
    - `{ 破碎的 前缀属性 "捕捉的" (等阶: 8) — 伤害, 元素, 闪电, 攻击 }`
    - `{ 前缀属性 "侍从的" (等阶: 8) — 伤害, 物理, 攻击 }`
    - `{ Suffix Modifier "of the Tempest" (Tier: 2) — Resistance, Lightning }`
    """
    s = (line or "").strip()
    if not (s.startswith("{") and s.endswith("}")):
        return None
    inner = s[1:-1].strip()
    low = inner.lower()
    kind = "explicit"
    affix = ""
    if "基底" in inner or "implicit" in low:
        kind = "implicit"
        affix = "基"
    elif "附魔" in inner or "enchant" in low:
        kind = "enchant"
        affix = "附"
    elif "破碎" in inner or "破裂" in inner or "fractured" in low:
        kind = "fractured"
    elif "亵渎" in inner or "desecrated" in low:
        kind = "desecrated"

    if "前缀" in inner or "prefix" in low:
        affix = "前"
    elif "后缀" in inner or "suffix" in low:
        affix = "后"

    m_t = _TIER_NUM_RE.search(inner)
    tier = int(m_t.group(1)) if m_t else None
    return {"kind": kind, "affix": affix, "tier": tier}


def _build_tier_badge(kind: str, affix: str, tier: int | None) -> str:
    if kind == "implicit":
        return f"基T{tier}" if tier else "基底"
    if kind == "enchant":
        return "附魔"
    if kind == "fractured":
        return f"碎T{tier}" if tier else "破裂"
    if kind == "desecrated":
        return f"亵T{tier}" if tier else "亵渎"
    if tier:
        return f"{affix}T{tier}" if affix else f"T{tier}"
    return affix or ""

_HIGH_PRIORITY_MOD_HINTS = (
    "skill", "技能等级", "spirit", "精魂", "movement speed", "移动速度",
    "maximum life", "最大生命", "生命上限", "energy shield", "能量护盾",
    "resistance", "抗性", "attack speed", "攻击速度", "cast speed", "施法速度",
    "critical", "暴击", "physical damage", "物理伤害", "spell damage", "法术伤害",
    "additional arrow", "额外发射", "rarity", "稀有度",
)


def _norm_stat_skeleton(text: str) -> str:
    s = _strip_roll_ranges(text or "")
    s = _NUM_RE.sub("#", s)
    s = s.lower()
    # 统一中文与英文常见同义写法（如 最大生命 <-> 生命上限）
    s = s.replace("最大生命", "生命上限").replace("最大魔力", "魔力上限").replace("最大能量护盾", "能量护盾上限")
    s = re.sub(r"[\+\-%\s,:：·，。\(\)（）\[\]【】]+", "", s)
    return s


def _ensure_stat_index() -> None:
    global _STAT_INDEX_LOADED
    if _STAT_INDEX_LOADED:
        return
    _STAT_INDEX_LOADED = True
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    p = base_dir / "assets" / "trade2_stats_map.json"
    if not p.exists():
        return
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(rows, list):
        return
    # 优先级：explicit > implicit > fractured > desecrated > pseudo
    priority = {"explicit": 5, "implicit": 4, "fractured": 3, "desecrated": 2, "pseudo": 1}
    for row in rows:
        sid = str(row.get("id") or "").strip()
        stype = str(row.get("t") or "explicit").strip()
        if not sid:
            continue
        for raw_txt in (row.get("en") or "", row.get("cn") or ""):
            sk = _norm_stat_skeleton(raw_txt)
            if not sk:
                continue
            key = (stype, sk)
            if key not in _STAT_INDEX:
                _STAT_INDEX[key] = row
            prev = _STAT_ANY_INDEX.get(sk)
            if (prev is None) or (priority.get(stype, 0) > priority.get(str(prev.get("t") or ""), 0)):
                _STAT_ANY_INDEX[sk] = row


def match_mod_to_trade2_stat(raw_line: str, zh_line: str = "", kind: str = "explicit") -> dict[str, Any]:
    """将游戏内粘贴的单条英文/中文词缀精准映射到官方 GGG/腾讯 Trade2 Stat ID 与默认 85% 下限。"""
    _ensure_stat_index()
    clean_raw = _strip_roll_ranges(raw_line or "")
    nums = [abs(float(x)) for x in _NUM_RE.findall(clean_raw)]
    roll_val: float | None = None
    if len(nums) >= 2 and (" to " in clean_raw.lower() or "至" in clean_raw or "-" in clean_raw):
        roll_val = round((nums[0] + nums[1]) / 2.0, 2)
    elif nums:
        roll_val = nums[0]

    min_val: float | None = None
    if roll_val is not None:
        if roll_val <= 6 and float(roll_val).is_integer():
            min_val = int(roll_val)
        elif roll_val < 5:
            min_val = round(roll_val * 0.85, 2)
        else:
            min_val = int(math.floor(roll_val * 0.85))

    hit = None
    for cand in (raw_line, zh_line):
        if not cand:
            continue
        sk = _norm_stat_skeleton(cand)
        if not sk:
            continue
        cands_sk = [sk]
        # 兼容中文词缀数值前置/后置两种写法（如 "+34% 闪电抗性" <-> "闪电抗性 +34%"）
        if sk.startswith("#") and sk.count("#") == 1:
            cands_sk.append(sk[1:] + "#")
        elif sk.endswith("#") and sk.count("#") == 1:
            cands_sk.append("#" + sk[:-1])
        for k_sk in cands_sk:
            hit = _STAT_INDEX.get((kind, k_sk)) or _STAT_INDEX.get(("explicit", k_sk)) or _STAT_ANY_INDEX.get(k_sk)
            if hit:
                break
        if hit:
            break

    blob = f"{raw_line} {zh_line}".lower()
    is_hi = any(h in blob for h in _HIGH_PRIORITY_MOD_HINTS)
    return {
        "stat_id": str(hit.get("id") or "") if hit else "",
        "stat_cn": str(hit.get("cn") or "") if hit else "",
        "roll_val": roll_val,
        "min_val": min_val,
        "default_checked": bool(hit and is_hi),
    }

RARITY_MAP = {
    "normal": "普通",
    "magic": "魔法",
    "rare": "稀有",
    "unique": "传奇",
    "currency": "通货",
    "gem": "宝石",
    "普通": "普通",
    "魔法": "魔法",
    "稀有": "稀有",
    "传奇": "传奇",
    "暗金": "传奇",
    "通货": "通货",
    "宝石": "宝石",
}

# 常用英文词缀快速中文对照表（免改客户端即可在悬浮窗秒懂国际服装备）
EN_MOD_GLOSSARY: list[tuple[str, str]] = [
    ("to Maximum Life", "最大生命"),
    ("to Maximum Mana", "最大魔力"),
    ("to Maximum Energy Shield", "最大能量护盾"),
    ("increased Energy Shield", "提高能量护盾"),
    ("increased Armour", "提高护甲"),
    ("increased Evasion Rating", "提高闪避值"),
    ("increased Physical Damage", "提高物理伤害"),
    ("Adds ", "附加 "),
    ("Physical Damage", "物理伤害"),
    ("Lightning Damage", "闪电伤害"),
    ("Fire Damage", "火焰伤害"),
    ("Cold Damage", "冰霜伤害"),
    ("Chaos Damage", "混沌伤害"),
    ("to Level of all Projectile Skills", "所有投射物技能等级"),
    ("to Level of all Lightning Spell Skills", "所有闪电法术技能等级"),
    ("to Level of all Cold Spell Skills", "所有冰霜法术技能等级"),
    ("to Level of all Fire Spell Skills", "所有火焰法术技能等级"),
    ("to Level of all Spell Skills", "所有法术技能等级"),
    ("to Level of all Melee Skills", "所有近战技能等级"),
    ("to Level of all Minion Skills", "所有召唤生物技能等级"),
    ("to Level of all Skill Gems", "所有技能宝石等级"),
    ("increased Attack Speed", "提高攻击速度"),
    ("increased Cast Speed", "提高施法速度"),
    ("increased Movement Speed", "提高移动速度"),
    ("increased Critical Hit Chance", "提高暴击率"),
    ("to Critical Hit Chance", "基础暴击率"),
    ("to Critical Damage Bonus", "暴击伤害加成"),
    ("increased Elemental Damage with Attacks", "攻击元素伤害提高"),
    ("increased Spell Damage", "法术伤害提高"),
    ("to Spirit", "精魂"),
    ("to all Elemental Resistances", "全元素抗性"),
    ("to Fire Resistance", "火焰抗性"),
    ("to Cold Resistance", "冰霜抗性"),
    ("to Lightning Resistance", "闪电抗性"),
    ("to Chaos Resistance", "混沌抗性"),
    ("to Strength", "力量"),
    ("to Dexterity", "敏捷"),
    ("to Intelligence", "智慧"),
    ("to all Attributes", "全属性"),
    ("increased Rarity of Items found", "物品稀有度提高"),
    ("Gain ", "获得 "),
    ("Damage as Extra ", "额外伤害为"),
    ("Leeches ", "偷取 "),
    ("Mana Regeneration Rate", "魔力回复速度"),
    ("Life Regeneration per second", "每秒生命回复"),
    ("Bow Attacks fire an additional Arrow", "弓类攻击额外发射箭矢"),
    ("(implicit)", "（基底）"),
    ("(fractured)", "（破裂）"),
    ("(desecrated)", "（亵渎）"),
    ("(enchant)", "（附魔）"),
]

CN_SYNC_CORE_ITEMS: list[tuple[str, str, str]] = [
    ("神圣石", "Divine Orb", "通货"),
    ("崇高石", "Exalted Orb", "通货"),
    ("混沌石", "Chaos Orb", "通货"),
    ("剥离石", "Orb of Annulment", "通货"),
    ("破裂宝珠", "Fracturing Orb", "通货"),
    ("瓦尔宝珠", "Vaal Orb", "通货"),
    ("机会石", "Orb of Chance", "通货"),
    ("点金石", "Orb of Alchemy", "通货"),
    ("富豪石", "Regal Orb", "通货"),
    ("完美崇高石", "Perfect Exalted Orb", "通货"),
    ("高级崇高石", "Greater Exalted Orb", "通货"),
    ("完美混沌石", "Perfect Chaos Orb", "通货"),
    ("完美工匠石(技能孔)", "Perfect Jeweller's Orb", "通货"),
    ("消减预兆", "Omen of Whittling", "预兆/仪式"),
    ("左旋崇高预兆", "Omen of Sinistral Exaltation", "预兆/仪式"),
    ("右旋崇高预兆", "Omen of Dextral Exaltation", "预兆/仪式"),
    ("左旋消抹预兆", "Omen of Sinistral Erasure", "预兆/仪式"),
    ("右旋消抹预兆", "Omen of Dextral Erasure", "预兆/仪式"),
    ("光明预兆", "Omen of Light", "预兆/仪式"),
    ("深渊回响预兆", "Omen of Abyssal Echoes", "预兆/仪式"),
]

SAMPLE_ITEMS: dict[str, str] = {
    "en_bow": """Item Class: Bows
Rarity: Rare
Storm Bite
Dualstring Bow
--------
Physical Damage: 118-246 (augmented)
Critical Hit Chance: 6.45% (augmented)
Attacks per Second: 1.48 (augmented)
--------
Requirements:
Level: 78
Dex: 174
--------
Item Level: 82
--------
Bow Attacks fire an additional Arrow (implicit)
--------
142% increased Physical Damage
Adds 24 to 48 Physical Damage
Adds 12 to 186 Lightning Damage
+4 to Level of all Projectile Skills
+1.45% to Critical Hit Chance
22% increased Attack Speed""",
    "en_omen": """Item Class: Stackable Currency
Rarity: Currency
Omen of Whittling
--------
Stack Size: 3/10
--------
While this item is active in your inventory your next Chaos Orb will remove the lowest level modifier.""",
    "cn_amulet": """物品类别: 护身符
稀 有 度: 稀有
启迪之瞳
青玉护身符
--------
物品等级: 81
--------
+26 敏捷 (implicit)
--------
+44 精魂
+88 最大生命
所有投射物技能等级 +2
+21% 全元素抗性
+34% 闪电抗性
+28 敏捷""",
    "cn_divine": """物品类别: 可堆叠通货
稀 有 度: 通货
神圣石
--------
堆叠数量: 5/20
--------
重置一件物品上随机词缀的数值""",
}


def translate_mod_quick(line: str) -> str:
    txt = (line or "").strip()
    if not txt or re.search(r"[\u4e00-\u9fff]", txt):
        return txt
    out = txt
    for en, cn in EN_MOD_GLOSSARY:
        out = out.replace(en, cn)
    return out


def parse_item_clipboard(raw_text: str) -> dict[str, Any]:
    """解析国际服(EN)与腾讯国服(CN) PoE2 游戏内 Ctrl+C 装备文本。"""
    text = (raw_text or "").replace("\r\n", "\n").strip()
    if not text:
        return {"ok": False, "error": "剪贴板为空，请将鼠标悬停在游戏装备上按 Ctrl+D"}

    blocks = [
        [ln.strip() for ln in blk.splitlines() if ln.strip()]
        for blk in re.split(r"\n-{4,}\n", text)
        if blk.strip()
    ]
    if not blocks:
        return {"ok": False, "error": "未识别到有效的装备区块"}

    header = blocks[0]
    item_class = ""
    rarity_raw = ""
    name_lines: list[str] = []
    for ln in header:
        low = ln.lower()
        if low.startswith("item class:") or ln.startswith("物品类别:") or ln.startswith("物品类别："):
            item_class = re.split(r"[:：]", ln, 1)[1].strip()
        elif low.startswith("rarity:") or ln.startswith("稀 有 度:") or ln.startswith("稀有度:") or ln.startswith("稀有度："):
            rarity_raw = re.split(r"[:：]", ln, 1)[1].strip()
        else:
            name_lines.append(ln)

    rarity_zh = RARITY_MAP.get(rarity_raw.lower(), RARITY_MAP.get(rarity_raw, rarity_raw or "稀有"))
    name = name_lines[0] if name_lines else ""
    base_type = name_lines[1] if len(name_lines) >= 2 else (name_lines[0] if name_lines else "")
    if rarity_zh in ("通货", "宝石", "普通", "魔法"):
        base_type = name

    ilvl = 0
    stack_size = 1
    stack_max = 1
    quality = 0
    corrupted = False
    is_cn = bool(re.search(r"[\u4e00-\u9fff]", text))

    implicits: list[dict[str, str]] = []
    explicits: list[dict[str, str]] = []
    meta_lines: list[str] = []

    skip_prefixes = (
        "requirements", "需求", "level:", "等级:", "等级：", "str:", "dex:", "int:",
        "力量:", "敏捷:", "智慧:", "sockets:", "插槽:", "item level:", "物品等级:", "物品等级：",
        "stack size:", "堆叠数量:", "quality:", "品质:", "corrupted", "已腐化",
        "unidentified", "未鉴定", "physical damage:", "elemental damage:", "critical hit chance:",
        "attacks per second:", "armour:", "evasion rating:", "energy shield:", "block chance:",
        "物理伤害:", "元素伤害:", "暴击率:", "每秒攻击次数:", "护甲:", "闪避值:", "能量护盾:",
        "right click", "右键点击", "shift click", "按住 shift", "place into",
    )

    for idx, blk in enumerate(blocks[1:], start=1):
        blk_mods: list[tuple[str, dict[str, Any] | None]] = []
        is_meta_blk = False
        cur_hdr: dict[str, Any] | None = None
        for ln in blk:
            low = ln.lower()
            m_ilvl = re.match(r"^(?:item level|物品等级)\s*[:：]\s*(\d+)", ln, re.I)
            if m_ilvl:
                ilvl = int(m_ilvl.group(1))
                is_meta_blk = True
                continue
            m_stack = re.match(r"^(?:stack size|堆叠数量)\s*[:：]\s*([\d,]+)(?:\s*/\s*([\d,]+))?", ln, re.I)
            if m_stack:
                stack_size = max(1, int(m_stack.group(1).replace(",", "")))
                if m_stack.group(2):
                    stack_max = max(1, int(m_stack.group(2).replace(",", "")))
                is_meta_blk = True
                continue
            m_qual = re.match(r"^(?:quality|品质)\s*[:：]\s*\+?(\d+)%", ln, re.I)
            if m_qual:
                quality = int(m_qual.group(1))
                is_meta_blk = True
                continue
            if low in ("corrupted", "已腐化"):
                corrupted = True
                is_meta_blk = True
                continue
            # 解析 PoE2 高级词缀说明头 { 前缀属性 "..." (等阶: 8) — ... }，挂到后续词缀上而不单独占行！
            hdr = _parse_mod_header(ln)
            if hdr is not None:
                cur_hdr = hdr
                continue
            # 跳过武器/护甲/药剂基础属性行与提示说明行（如 闪电伤害: 3-37 / 装填时间: 0.85）
            if _PROP_LINE_RE.match(ln) or any(low.startswith(sp) for sp in skip_prefixes):
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            # 跳过武器/底材纯冒号属性行（例如 "XXX: 12-34 (augmented)"）
            if re.match(r"^[^+\d]{2,16}[:：]\s*\d", ln) and not cur_hdr:
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            blk_mods.append((ln, dict(cur_hdr) if cur_hdr else None))

        if not blk_mods or (is_meta_blk and not any(h is not None for _, h in blk_mods) and not any("+" in x or "%" in x or "附加" in x or "Adds" in x for x, _ in blk_mods)):
            continue
        # 跳过纯通货说明文案
        if rarity_zh == "通货":
            continue
        for ln, hdr in blk_mods:
            tag = (hdr or {}).get("kind") or "explicit"
            affix = (hdr or {}).get("affix") or ""
            tier = (hdr or {}).get("tier")
            low_ln = ln.lower()
            if tag == "explicit":
                if "(implicit)" in low_ln or "（基底）" in ln or "(基底)" in ln:
                    tag = "implicit"
                    affix = affix or "基"
                elif "(fractured)" in low_ln or "(破裂)" in ln or "（破裂）" in ln or "(破碎)" in ln or "（破碎）" in ln:
                    tag = "fractured"
                elif "(desecrated)" in low_ln or "(亵渎)" in ln or "（亵渎）" in ln:
                    tag = "desecrated"
                elif "(enchant)" in low_ln or "(附魔)" in ln or "（附魔）" in ln:
                    tag = "enchant"
                    affix = affix or "附"

            clean_ln = _strip_roll_ranges(ln)
            if not clean_ln:
                continue
            zh_line = translate_mod_quick(clean_ln)
            st_match = match_mod_to_trade2_stat(clean_ln, zh_line, kind=tag)
            disp_zh = (
                st_match["stat_cn"].replace("#", str(st_match["roll_val"]))
                if (
                    not is_cn
                    and st_match["stat_cn"]
                    and st_match["roll_val"] is not None
                    and "#" in st_match["stat_cn"]
                    and st_match["stat_cn"].count("#") == 1
                )
                else zh_line
            )
            entry = {
                "raw": clean_ln,
                "zh": disp_zh,
                "kind": tag,
                "affix": affix,
                "tier": tier,
                "tier_badge": _build_tier_badge(tag, affix, tier),
                "stat_id": st_match["stat_id"],
                "roll_val": st_match["roll_val"],
                "min_val": st_match["min_val"],
                "default_checked": st_match["default_checked"],
            }
            if tag == "implicit":
                implicits.append(entry)
            else:
                explicits.append(entry)

    return {
        "ok": True,
        "raw_text": text,
        "is_cn": is_cn,
        "item_class": item_class,
        "rarity": rarity_zh,
        "rarity_raw": rarity_raw,
        "name": name,
        "base_type": base_type,
        "ilvl": ilvl,
        "quality": quality,
        "stack_size": stack_size,
        "stack_max": stack_max,
        "corrupted": corrupted,
        "meta_lines": meta_lines[:10],
        "implicits": implicits,
        "explicits": explicits,
    }


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
) -> dict[str, Any]:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    data_bytes = None
    if body is not None:
        data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method=method)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


class TradeClient:
    """统一管理国际服 + 腾讯国服实时市价、直连 Trade2 挂单与 poe2lab.cc 换装算伤。"""

    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self.market_snap: dict[str, Any] = {}
        self.last_market_fetch: float = 0.0
        self._pob_cache_code: str = ""
        self._pob_cache_profile: dict[str, Any] = {}
        self._load_disk_cache()

    def _load_disk_cache(self) -> None:
        if MARKET_CACHE_PATH.exists():
            try:
                self.market_snap = json.loads(MARKET_CACHE_PATH.read_text(encoding="utf-8"))
                self.last_market_fetch = float(self.market_snap.get("_fetched_ts") or 0)
            except Exception:
                self.market_snap = {}

    def sync_market(self, force: bool = False) -> dict[str, Any]:
        """从 poe2lab.cc 拉取 30 分钟自动更新的实时行情（含国际服全量 + 可选国服实盘）。"""
        now = time.time()
        if not force and self.market_snap.get("items") and (now - self.last_market_fetch) < 1500:
            return self.get_market_summary()
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        url = f"{base}/api/market/prices?limit=450"
        try:
            data = _http_json(url, timeout=14.0)
            if data.get("items"):
                data["_fetched_ts"] = now
                self.market_snap = data
                self.last_market_fetch = now
                MARKET_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                MARKET_CACHE_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                if data.get("league") and not self.cfg.get("global_league"):
                    self.cfg.update({"global_league": data["league"]})
        except Exception as exc:
            return {**self.get_market_summary(), "sync_error": str(exc)[:180]}
        return self.get_market_summary()

    def get_market_summary(self) -> dict[str, Any]:
        snap = self.market_snap or {}
        rates = snap.get("rates") or {}
        cn_live = snap.get("cn_live") or {}
        return {
            "ok": bool(snap.get("items")),
            "league": snap.get("league") or self.cfg.get("global_league") or "Standard",
            "league_cn": snap.get("league_cn") or "标准永恒",
            "available_leagues": snap.get("available_leagues") or [],
            "available_leagues_cn": snap.get("available_leagues_cn") or {},
            "updated_at": snap.get("updated_at") or "离线缓存",
            "rates": {
                "divine_to_exalted": float(rates.get("divine_to_exalted") or 150),
                "divine_to_chaos": float(rates.get("divine_to_chaos") or 60),
            },
            "item_count": len(snap.get("items") or []),
            "auto_refresh": snap.get("auto_refresh") or {"interval_min": 30},
            "cn_live": {
                "available": bool(cn_live.get("available")),
                "item_count": int(cn_live.get("item_count") or 0),
                "updated_at": cn_live.get("updated_at") or "",
                "rates": cn_live.get("rates") or {},
            },
            "top_items": (snap.get("items") or [])[:40],
        }

    def _find_market_item(self, name: str, base_type: str = "") -> dict[str, Any] | None:
        items = self.market_snap.get("items") or []
        if not items:
            return None
        targets = [t.strip().lower() for t in (name, base_type) if t and t.strip()]
        if not targets:
            return None
        for it in items:
            en = str(it.get("name_en") or "").strip().lower()
            cn = str(it.get("name_cn") or "").strip().lower()
            if en in targets or cn in targets:
                return it
        # 宽松包含匹配（仅针对长度 >= 4 且非通用词汇）
        for it in items:
            en = str(it.get("name_en") or "").strip().lower()
            cn = str(it.get("name_cn") or "").strip().lower()
            for t in targets:
                if len(t) >= 4 and (t == en or t == cn or (en and en in t) or (cn and cn in t)):
                    return it
        return None

    def query_official_trade2(
        self,
        parsed: dict[str, Any],
        realm: str,
        custom_filters: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """直接请求官方 Trade2 搜索 API（国际服 pathofexile.com / 腾讯国服 poe.game.qq.com），支持稀有装备词缀精准筛选。"""
        is_cn = realm == "cn"
        host = "https://poe.game.qq.com" if is_cn else "https://www.pathofexile.com"
        league = (
            self.cfg.get("cn_league") or "瓦尔克拉斯征服者"
            if is_cn
            else (self.cfg.get("global_league") or self.market_snap.get("league") or "Standard")
        )
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()

        # 构造精准 Trade2 查询条件
        rarity = parsed.get("rarity") or ""
        name = (parsed.get("name") or "").strip()
        base_type = (parsed.get("base_type") or "").strip()
        ilvl = int(parsed.get("ilvl") or 0)

        stat_filters: list[dict[str, Any]] = []
        for f in (custom_filters or []):
            sid = str(f.get("stat_id") or "").strip()
            if not sid:
                continue
            val_obj: dict[str, Any] = {}
            if f.get("min") not in (None, ""):
                try:
                    val_obj["min"] = float(f["min"])
                except Exception:
                    pass
            stat_filters.append({"id": sid, "value": val_obj} if val_obj else {"id": sid})

        query_obj: dict[str, Any] = {
            "status": {"option": "available"},
            "stats": [{"type": "and", "filters": stat_filters}],
        }
        if rarity == "传奇" and name and base_type and name != base_type:
            query_obj["name"] = name
            query_obj["type"] = base_type
        elif rarity in ("通货", "宝石", "传奇"):
            query_obj["type"] = base_type or name
        else:
            # 稀有装备：勾选了精确词缀时不锁死底材名，以免漏掉同部位高价同款；未勾选词缀时按底材+物等查
            if base_type and not stat_filters:
                query_obj["type"] = base_type
            elif base_type and len(stat_filters) <= 2:
                query_obj["type"] = base_type
            if ilvl >= 70 and not stat_filters:
                query_obj["filters"] = {
                    "misc_filters": {
                        "filters": {"ilvl": {"min": max(1, ilvl - 2)}}
                    }
                }

        q_encoded = urllib.parse.quote(json.dumps({"query": query_obj, "sort": {"price": "asc"}}, ensure_ascii=False, separators=(",", ":")))
        portal_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}?q={q_encoded}"

        if is_cn and not cookie_val:
            return {
                "queried": False,
                "needs_cookie": True,
                "portal_url": portal_url,
                "league": league,
                "applied_mods_count": len(stat_filters),
                "message": "腾讯国服官方集市需要本机 POESESSID 才能直拉精确挂单（仅存本机，在「设置」页 30 秒填入即可）。点下方「在官方集市查看」已自动带入你勾选的词缀条件！",
                "listings": [],
            }

        search_url = f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}"
        hdrs: dict[str, str] = {"Origin": host, "Referer": portal_url}
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"

        try:
            search_res = _http_json(
                search_url,
                method="POST",
                body={"query": query_obj, "sort": {"price": "asc"}},
                headers=hdrs,
                timeout=10.0,
            )
            qid = search_res.get("id") or ""
            ids = (search_res.get("result") or [])[:10]
            total = int(search_res.get("total") or 0)
            result_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}/{qid}" if qid else portal_url
            if not ids:
                return {
                    "queried": True,
                    "total": total,
                    "league": league,
                    "portal_url": result_url,
                    "listings": [],
                    "message": "官方集市当前在线挂单数为 0（可点击下方按钮放宽条件搜索）",
                }
            fetch_url = f"{host}/api/trade2/fetch/{','.join(ids)}?query={urllib.parse.quote(qid)}&realm=poe2"
            fetch_res = _http_json(fetch_url, method="GET", headers=hdrs, timeout=10.0)
            listings: list[dict[str, Any]] = []
            norm_ex_prices: list[float] = []
            rates = (self.market_snap.get("rates") or {})
            d2e = float(rates.get("divine_to_exalted") or self.cfg.get("cn_de_rate") or 150)
            d2c = float(rates.get("divine_to_chaos") or 60)

            for entry in (fetch_res.get("result") or []):
                lst = entry.get("listing") or {}
                price = lst.get("price") or {}
                amt = float(price.get("amount") or 0)
                cur = str(price.get("currency") or "").lower()
                if amt <= 0:
                    continue
                acct = (lst.get("account") or {}).get("name") or ""
                indexed = str(lst.get("indexed") or "")
                ex_eq = amt
                if "divine" in cur:
                    ex_eq = amt * d2e
                elif "chaos" in cur and d2c > 0:
                    ex_eq = amt * (d2e / d2c)
                norm_ex_prices.append(ex_eq)
                listings.append({
                    "amount": amt,
                    "currency": cur,
                    "exalted_eq": round(ex_eq, 1),
                    "account": acct,
                    "indexed": indexed[:16].replace("T", " "),
                })

            summary = {}
            if norm_ex_prices:
                summary = {
                    "min_ex": round(min(norm_ex_prices), 1),
                    "median_ex": round(statistics.median(norm_ex_prices), 1),
                    "min_div": round(min(norm_ex_prices) / max(1.0, d2e), 2),
                    "median_div": round(statistics.median(norm_ex_prices) / max(1.0, d2e), 2),
                }
            return {
                "queried": True,
                "total": total,
                "league": league,
                "portal_url": result_url,
                "applied_mods_count": len(stat_filters),
                "summary": summary,
                "listings": listings[:8],
            }
        except urllib.error.HTTPError as he:
            code = he.code
            if code in (401, 403):
                hint = "POESESSID 已失效或触发风控，请重新从浏览器复制登录后的 POESESSID"
            elif code == 429:
                hint = "官方集市查询频率受限（429），请等待 5 秒后重试"
            else:
                hint = f"官方集市接口返回 HTTP {code}（请检查赛区名「{league}」是否正确）"
            return {"queried": False, "portal_url": portal_url, "league": league, "error": hint, "listings": []}
        except Exception as exc:
            return {"queried": False, "portal_url": portal_url, "league": league, "error": f"直连集市超时或受限：{str(exc)[:120]}", "listings": []}

    def _ensure_pob_profile(self) -> dict[str, Any]:
        code = (self.cfg.get("pob_code") or "").strip()
        if not code or len(code) < 12:
            self._pob_cache_code = ""
            self._pob_cache_profile = {}
            return {}
        if code == self._pob_cache_code and self._pob_cache_profile:
            return self._pob_cache_profile
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        try:
            prof = _http_json(f"{base}/api/pob/import", method="POST", body={"code": code}, timeout=12.0)
            if isinstance(prof, dict) and prof.get("class_name"):
                self._pob_cache_code = code
                self._pob_cache_profile = prof
                return prof
        except Exception:
            pass
        return {}

    def compare_with_poe2lab(self, raw_text: str) -> dict[str, Any]:
        """调用 poe2lab.cc/api/pob/compare_item 获取 1.0 词缀解析、换装 DPS/EHP 差值与精准搜装链接。"""
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        prof = self._ensure_pob_profile()
        payload: dict[str, Any] = {
            "raw_item_text": raw_text,
            "realm": "cn" if self.cfg.get("realm") == "cn" else "intl",
            "class_name": prof.get("class_name") or self.cfg.get("pob_class") or "游侠",
            "ascendancy_name": prof.get("ascendancy_name") or "",
            "selected_skill": self.cfg.get("pob_skill") or "闪电箭",
            "level": int(prof.get("level") or self.cfg.get("pob_level") or 90),
            "main_node_ids": prof.get("main_node_ids") or [],
            "asc_node_ids": prof.get("asc_node_ids") or [],
            "equipment": prof.get("equipment") or [],
            "jewels": prof.get("jewels") or [],
            "skills": prof.get("skills") or [],
        }
        try:
            return _http_json(f"{base}/api/pob/compare_item", method="POST", body=payload, timeout=10.0)
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:140]}

    def price_check_item(self, raw_text: str, *, fetch_live_trade: bool = True) -> dict[str, Any]:
        """全链路装备估价 + 词缀 T 级 + 换装评估 + 双区服市集查询。"""
        parsed = parse_item_clipboard(raw_text)
        if not parsed.get("ok"):
            return parsed

        realm = self.cfg.get("realm") or "global"
        if not self.market_snap.get("items"):
            self.sync_market(force=False)

        rates = (self.market_snap.get("rates") or {})
        intl_de = float(rates.get("divine_to_exalted") or 150)
        intl_dc = float(rates.get("divine_to_chaos") or 60)
        cn_de = max(1.0, float(self.cfg.get("cn_de_rate") or intl_de))
        cn_mult = max(0.1, float(self.cfg.get("cn_mult") or 1.0))

        # 1) 命中本地实时通货/预兆/精华/骨头/符文市价
        mkt_hit = self._find_market_item(parsed.get("name") or "", parsed.get("base_type") or "")
        market_quote = None
        if mkt_hit:
            cn_live_map = (self.market_snap.get("cn_live") or {}).get("prices_map") or {}
            cn_real = cn_live_map.get(mkt_hit.get("name_cn") or "") or cn_live_map.get((mkt_hit.get("name_en") or "").lower())
            raw_d = float(mkt_hit.get("divine") or 0)
            if realm == "cn" and cn_real:
                unit_d = float(cn_real.get("divine") or raw_d)
                unit_e = float(cn_real.get("exalted") or unit_d * cn_de)
                unit_c = float(cn_real.get("chaos") or unit_d * intl_dc)
                source_tag = "腾讯国服 · 实盘同步"
            elif realm == "cn":
                unit_d = raw_d * cn_mult
                unit_e = unit_d * cn_de
                unit_c = unit_d * intl_dc
                source_tag = f"腾讯国服 · 折算参考 (1D={int(cn_de)}E)"
            else:
                unit_d = raw_d
                unit_e = float(mkt_hit.get("exalted") or raw_d * intl_de)
                unit_c = float(mkt_hit.get("chaos") or raw_d * intl_dc)
                source_tag = "国际服 · 30分钟实时同步"

            stack = int(parsed.get("stack_size") or 1)
            market_quote = {
                "name_cn": mkt_hit.get("name_cn") or parsed.get("name"),
                "name_en": mkt_hit.get("name_en") or "",
                "category": mkt_hit.get("category") or "",
                "source_tag": source_tag,
                "unit_divine": round(unit_d, 4),
                "unit_chaos": round(unit_c, 2),
                "unit_exalted": round(unit_e, 2),
                "stack_size": stack,
                "total_divine": round(unit_d * stack, 3),
                "total_exalted": round(unit_e * stack, 1),
                "change_7d_pct": float(mkt_hit.get("change_7d_pct") or 0),
                "volume_div": float(mkt_hit.get("volume_div") or 0),
            }

        # 2) 对非纯堆叠通货，并发/快速获取 1.0 换装对比 + 词缀 T 级补全
        compare_res: dict[str, Any] = {}
        if parsed.get("rarity") != "通货":
            compare_res = self.compare_with_poe2lab(raw_text)
            # 若游戏未开启高级说明（普通 Ctrl+C 不含等阶），自动用云端估算的 T 级补全到每条词缀
            srv_mods = (compare_res.get("item") or {}).get("mods_detail") or compare_res.get("mod_tiers") or []
            if isinstance(srv_mods, list) and srv_mods:
                for idx_m, m in enumerate(parsed.get("explicits") or []):
                    if m.get("tier") is None and idx_m < len(srv_mods) and isinstance(srv_mods[idx_m], dict):
                        st = srv_mods[idx_m].get("tier")
                        if isinstance(st, int) and st > 0:
                            m["tier"] = st
                            if not m.get("affix") and srv_mods[idx_m].get("affix"):
                                m["affix"] = "前" if "prefix" in str(srv_mods[idx_m]["affix"]).lower() or "前" in str(srv_mods[idx_m]["affix"]) else ("后" if "suffix" in str(srv_mods[idx_m]["affix"]).lower() or "后" in str(srv_mods[idx_m]["affix"]) else "")
                            m["tier_badge"] = _build_tier_badge(m.get("kind") or "explicit", m.get("affix") or "", st)

        # 3) 官方 Trade2 实时在售挂单查询
        trade_res: dict[str, Any] = {}
        if fetch_live_trade:
            # 若通货已在国际服命中实时行情，不浪费 Trade2 频控，只提供直达链接；国服或暗金/稀有可直查
            if realm == "global" and market_quote and parsed.get("rarity") == "通货":
                lg = self.cfg.get("global_league") or self.market_snap.get("league") or "Standard"
                trade_res = {
                    "queried": False,
                    "portal_url": f"https://www.pathofexile.com/trade2/search/poe2/{urllib.parse.quote(lg)}",
                    "league": lg,
                    "message": "已直接命中每 30 分钟自动同步的国际服实时批量行情（无需消耗官方集市频控）。",
                    "listings": [],
                }
            else:
                trade_res = self.query_official_trade2(parsed, realm)

        return {
            "ok": True,
            "realm": realm,
            "parsed": parsed,
            "market_quote": market_quote,
            "compare": compare_res,
            "trade": trade_res,
            "checked_at": time.strftime("%H:%M:%S"),
        }

    def price_check_filtered_mods(self, parsed: dict[str, Any], selected_filters: list[dict[str, Any]]) -> dict[str, Any]:
        """按用户在 Ctrl+D 面板中勾选的词缀与自定义下限值，直查国际服/国服官方 Trade2 同款实盘挂单。"""
        realm = self.cfg.get("realm") or "global"
        trade_res = self.query_official_trade2(parsed or {}, realm, custom_filters=selected_filters or [])
        return {
            "ok": True,
            "realm": realm,
            "trade": trade_res,
            "checked_at": time.strftime("%H:%M:%S"),
        }

    def sync_cn_prices_to_server(self) -> dict[str, Any]:
        """使用本机国服 POESESSID 礼貌采集核心 20 项通货/预兆实盘均价并推送至 poe2lab.cc。"""
        cookie = (self.cfg.get("cn_poesessid") or "").strip()
        if not cookie:
            return {"ok": False, "error": "请先在上方填写你本机的腾讯国服 POESESSID"}
        sync_tok = (self.cfg.get("cn_sync_token") or "").strip()
        if not sync_tok:
            return {"ok": False, "error": "请填写管理员国服推送密钥（CN_MARKET_SYNC_TOKEN）"}

        league = (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
        host = "https://poe.game.qq.com"
        hdrs = {
            "Cookie": f"POESESSID={cookie}",
            "Origin": host,
            "Referer": f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}",
        }
        # 先探查神圣石对崇高石的基准汇率（直接查神圣石挂单中位价）
        collected: list[dict[str, Any]] = []
        d2e = float(self.cfg.get("cn_de_rate") or 180)

        for idx, (cn_name, en_name, cat_zh) in enumerate(CN_SYNC_CORE_ITEMS):
            if idx > 0:
                time.sleep(1.3)  # 严格限速保护账号不触发 429
            try:
                sres = _http_json(
                    f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}",
                    method="POST",
                    body={"query": {"status": {"option": "online"}, "type": cn_name}, "sort": {"price": "asc"}},
                    headers=hdrs,
                    timeout=10.0,
                )
                ids = (sres.get("result") or [])[:8]
                qid = sres.get("id") or ""
                if not ids:
                    continue
                fres = _http_json(
                    f"{host}/api/trade2/fetch/{','.join(ids)}?query={urllib.parse.quote(qid)}&realm=poe2",
                    method="GET",
                    headers=hdrs,
                    timeout=10.0,
                )
                ex_vals: list[float] = []
                for ent in (fres.get("result") or []):
                    pr = (ent.get("listing") or {}).get("price") or {}
                    amt = float(pr.get("amount") or 0)
                    cur = str(pr.get("currency") or "").lower()
                    if amt <= 0:
                        continue
                    if "exalted" in cur:
                        ex_vals.append(amt)
                    elif "divine" in cur:
                        ex_vals.append(amt * d2e)
                if not ex_vals:
                    continue
                med_ex = round(statistics.median(ex_vals), 2)
                if en_name == "Divine Orb" and med_ex > 10:
                    d2e = med_ex
                collected.append({
                    "name_cn": cn_name,
                    "name_en": en_name,
                    "category": cat_zh,
                    "exalted": med_ex,
                    "divine": round(1.0 if en_name == "Divine Orb" else (med_ex / max(1.0, d2e)), 4),
                    "listings": int(sres.get("total") or len(ex_vals)),
                })
            except Exception:
                continue

        if not collected:
            return {"ok": False, "error": "未能从国服集市拉取到有效报价，请检查 POESESSID 与国服赛区名是否正确"}

        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        try:
            push_res = _http_json(
                f"{base}/api/market/cn_push",
                method="POST",
                body={
                    "league": league,
                    "rates": {"divine_to_exalted": round(d2e, 2), "divine_to_chaos": round(d2e / 2.6, 2)},
                    "items": collected,
                },
                headers={"X-CN-Sync-Token": sync_tok},
                timeout=12.0,
            )
            self.cfg.update({"cn_de_rate": round(d2e, 1)})
            self.sync_market(force=True)
            return {"ok": True, "pushed": len(collected), "d2e": round(d2e, 1), "server": push_res}
        except Exception as exc:
            return {"ok": False, "error": f"已采到 {len(collected)} 项，但推送服务器失败：{exc}"}
