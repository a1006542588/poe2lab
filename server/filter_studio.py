"""流放实验室 · PoE2 1.0 Pro 掉落过滤专业编辑器核心后端引擎。

六大核心能力：
1. 全量 1.0 市价 6 档目录（T00 / T0 / T1 / T2 / T3 / Hide）+ 48 官方双语 Class + 白名单校验
2. 积木式全条件规则编译器（支持 Show/Hide/Minimal + Continue 穿透 + UnidentifiedItemTier / AreaLevel / Sockets / Quality / Corrupted / HasExplicitMod）
3. 真实 PoE2 1.0 掉落规则引擎 & 沙盒命中溯源器（逐行执行 + Continue 样式叠加链追踪 + 支持直接贴 Ctrl+C 装备测试）
4. 专业代码编辑器实时语法 & 官服/腾讯国服白名单标红校验 + 一键自动修复
5. 「一句话 AI 写过滤规则」结构化生成（自动强制过官服 1.0 白名单，杜绝游戏报错）
6. 语音包清单打包与纯 Python 谐波提示音回落
"""
from __future__ import annotations

import io
import json
import math
import re
import struct
import wave
from typing import Any

from server.workshop import (
    BAD_CN_BASETYPE_AUTOFIX,
    BAD_EN_BASETYPE_AUTOFIX,
    POE1_SOUND_AUTOFIX,
    POE2_CLASS_EN_TO_CN,
    VALID_POE2_CLASSES_CN,
    VALID_POE2_CLASSES_EN,
    _filter_valid_basetypes,
    _get_filter_whitelist,
    _norm_en_key,
    _quote_list,
    _resolve_basetype_for_filter,
    migrate_audio_path,
)

POE2_CLASS_CN_TO_EN: dict[str, str] = {cn: en for en, cn in POE2_CLASS_EN_TO_CN.items()}
_POE2_CLASS_EN_TO_CN_LOW: dict[str, str] = {en.lower(): cn for en, cn in POE2_CLASS_EN_TO_CN.items()}
_POE2_CLASS_CN_TO_EN_LOW: dict[str, str] = {cn.lower(): en for en, cn in POE2_CLASS_EN_TO_CN.items()}
_VALID_CLS_EN_LOW: frozenset[str] = frozenset(c.lower() for c in VALID_POE2_CLASSES_EN)
_VALID_CLS_CN_LOW: frozenset[str] = frozenset(c.lower() for c in VALID_POE2_CLASSES_CN)
_BAD_EN_BASETYPE_AUTOFIX_LOW: dict[str, str] = {k.lower(): v for k, v in BAD_EN_BASETYPE_AUTOFIX.items()}

POE2_BUILTIN_SOUNDS: list[dict[str, Any]] = [
    {"id": "1", "label": "1 · 经典神圣清脆钟声"},
    {"id": "2", "label": "2 · 常用通货轻敲提示"},
    {"id": "3", "label": "3 · 传奇暗金重击回响"},
    {"id": "4", "label": "4 · 异界引路石低鸣"},
    {"id": "5", "label": "5 · 技能宝石晶体声"},
    {"id": "6", "label": "6 · 镜子级超级爆发重音"},
    {"id": "7", "label": "7 · 锐利金属提示"},
    {"id": "8", "label": "8 · 高阶地图共鸣"},
    {"id": "9", "label": "9 · 柔和短促叮咚"},
    {"id": "10", "label": "10 · 特殊碎片空灵音"},
    {"id": "11", "label": "11 · 做装极品底材清音"},
    {"id": "12", "label": "12 · 预兆仪式低沉钟"},
    {"id": "13", "label": "13 · 远征日志脆响"},
    {"id": "14", "label": "14 · 迷雾精华水晶音"},
    {"id": "15", "label": "15 · 巅峰钥匙重锤音"},
    {"id": "16", "label": "16 · 极简提示短音"},
]

POE1_OBSOLETE_KEYWORDS: dict[str, str] = {
    "LinkedSockets": "流放之路 2 已取消装备连孔机制，请改用插槽数量（Sockets）",
    "SocketGroup": "流放之路 2 无装备颜色连孔，请改用插槽数量（Sockets）",
    "ShaperItem": "旧版塑界者势力已移除，请删除此行",
    "ElderItem": "旧版裂界者势力已移除，请删除此行",
    "HasInfluence": "当前版本暂无此势力语法，请删除此行",
    "MapTier": "异界地图已更名为引路石，请改用引路石阶位（WaystoneTier）",
    "SynthesisedItem": "旧版追忆机制已移除，请删除此行",
    "Replica": "旧版仿品机制已移除，请删除此行",
}

RARITY_RANK: dict[str, int] = {
    "normal": 1,
    "普通": 1,
    "magic": 2,
    "魔法": 2,
    "rare": 3,
    "稀有": 3,
    "unique": 4,
    "传奇": 4,
    "傳奇": 4,
}

RARITY_EN_TO_CN: dict[str, str] = {
    "Normal": "普通",
    "Magic": "魔法",
    "Rare": "稀有",
    "Unique": "传奇",
}

ACTION_EN_TO_CN: dict[str, str] = {
    "Show": "显示",
    "Hide": "隐藏",
    "Minimal": "极简",
}

# 默认内置 16 个高覆盖率沙盒掉落测试样本（全部 class_en 均严格属于 PoE2 1.0 官方 48 类！）
DEFAULT_SANDBOX_DROPS: list[dict[str, Any]] = [
    {"id": "sd_mirror", "name_en": "Mirror of Kalandra", "name_cn": "卡兰德的魔镜", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 82, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_divine", "name_en": "Divine Orb", "name_cn": "神圣石", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 80, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_omen", "name_en": "Omen of Whittling", "name_cn": "消减预兆", "class_en": "Omen", "rarity": "Normal", "ilvl": 80, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_chaos", "name_en": "Chaos Orb", "name_cn": "混沌石", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 80, "stack": 2, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_exalt", "name_en": "Exalted Orb", "name_cn": "崇高石", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 80, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_aug", "name_en": "Orb of Augmentation", "name_cn": "增幅石", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 80, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_scroll", "name_en": "Scroll of Wisdom", "name_cn": "知识卷轴", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 79, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_gold_hi", "name_en": "Gold", "name_cn": "金币", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 79, "stack": 1580, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_gold_lo", "name_en": "Gold", "name_cn": "金币", "class_en": "Stackable Currency", "rarity": "Normal", "ilvl": 79, "stack": 85, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_hh", "name_en": "Heavy Belt", "name_cn": "重革腰带", "class_en": "Belts", "rarity": "Unique", "ilvl": 81, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_ws15", "name_en": "Waystone (Tier 15)", "name_cn": "引路石（阶位 15）", "class_en": "Waystones", "rarity": "Rare", "ilvl": 80, "stack": 1, "waystone_tier": 15, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_ws4", "name_en": "Waystone (Tier 4)", "name_cn": "引路石（阶位 4）", "class_en": "Waystones", "rarity": "Normal", "ilvl": 72, "stack": 1, "waystone_tier": 4, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_gem20", "name_en": "Uncut Skill Gem (Level 20)", "name_cn": "未切割的技能宝石（等级 20）", "class_en": "Skill Gems", "rarity": "Normal", "ilvl": 82, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_unid5", "name_en": "Stellar Amulet", "name_cn": "星辉项链", "class_en": "Amulets", "rarity": "Rare", "ilvl": 82, "stack": 1, "waystone_tier": 0, "unid_tier": 5, "sockets": 0, "quality": 0, "corrupted": False},
    {"id": "sd_bow82", "name_en": "Dualstring Bow", "name_cn": "双弦弓", "class_en": "Bows", "rarity": "Rare", "ilvl": 82, "stack": 1, "waystone_tier": 0, "unid_tier": 3, "sockets": 2, "quality": 14, "corrupted": False},
    {"id": "sd_junk", "name_en": "Crude Bow", "name_cn": "粗制弓", "class_en": "Bows", "rarity": "Magic", "ilvl": 79, "stack": 1, "waystone_tier": 0, "unid_tier": 0, "sockets": 0, "quality": 0, "corrupted": False},
]


def build_pro_market_catalog(atlas, ninja_snap: dict[str, Any] | None) -> dict[str, Any]:
    """返回全量白名单校验通过的经济物品列表（供 6 档可视化分档看板自由升降档/隐藏）+ 48 个官方双语 Class。"""
    snap = ninja_snap or {}
    items = snap.get("items") or []
    seen_en: set[str] = set()
    market_all: list[dict[str, Any]] = []

    def _add_item(en_raw: str, cn_raw: str, cat: str, div_v: float, ex_v: float):
        en_ok = _resolve_basetype_for_filter(en_raw, "global_en")
        if not en_ok or en_ok in seen_en:
            return
        seen_en.add(en_ok)
        cn_ok = _resolve_basetype_for_filter(en_ok, "cn_zh")
        if div_v >= 5.0 or en_ok in ("Mirror of Kalandra", "Hinekora's Lock"):
            tier = "t00"
        elif div_v >= 0.95 or en_ok in ("Divine Orb", "Perfect Jeweller's Orb"):
            tier = "t0"
        elif div_v >= 0.20 or en_ok in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
            tier = "t1"
        elif ex_v >= 10.0 or en_ok in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
            tier = "t2"
        else:
            tier = "t3"
        market_all.append({
            "name_en": en_ok,
            "name_cn": cn_ok or (cn_raw or en_ok).strip(),
            "cn_valid": bool(cn_ok),
            "category": cat or "通货",
            "divine": round(float(div_v), 4),
            "exalted": round(float(ex_v), 2),
            "default_tier": tier,
        })

    # 保底 4 大顶级通货始终置前
    _add_item("Mirror of Kalandra", "卡兰德的魔镜", "通货", 1200.0, 216000.0)
    _add_item("Hinekora's Lock", "辛格拉的发辫", "通货", 28.0, 5040.0)
    _add_item("Divine Orb", "神圣石", "通货", 1.0, 180.0)
    _add_item("Perfect Jeweller's Orb", "完美工匠石", "通货", 1.15, 207.0)

    for it in items:
        en = (it.get("name_en") or "").strip()
        api_t = str(it.get("api_type") or "")
        cat_s = str(it.get("category") or "")
        if (
            not en
            or api_t.startswith("Unique")
            or cat_s.startswith("传奇")
            or cat_s == "未雕刻宝石"
            or "(" in en
            or "（" in (it.get("name_cn") or "")
        ):
            continue
        _add_item(en, it.get("name_cn") or "", cat_s or "通货", float(it.get("divine") or 0.0), float(it.get("exalted") or 0.0))

    market_all.sort(key=lambda x: (-x["divine"], -x["exalted"], x["name_en"]))

    classes_list = [
        {"en": en, "cn": POE2_CLASS_EN_TO_CN.get(en, en)}
        for en in sorted(VALID_POE2_CLASSES_EN)
    ]

    return {
        "market_all": market_all,
        "valid_classes": classes_list,
        "builtin_sounds": POE2_BUILTIN_SOUNDS,
        "sandbox_defaults": DEFAULT_SANDBOX_DROPS,
    }


def compile_pro_rule_conditions(
    rule: dict[str, Any],
    lang: str = "global_en",
    compat_price_patch: bool = False,
) -> list[str]:
    """把积木式规则对象的结构化条件（以及兼容手写 conditions 列表）编译为 100% 合法的 PoE2 1.0 条件行。"""
    out: list[str] = []
    # 若有结构化 blocks 字段，优先按结构化编译（保证双语自动转换 + 官服白名单过滤！）
    b = rule.get("builder")
    if isinstance(b, dict) and b:
        classes = [str(c).strip() for c in (b.get("classes") or []) if str(c).strip()]
        if classes:
            mapped_cls: list[str] = []
            for c in classes:
                if lang == "cn_zh":
                    cn_c = POE2_CLASS_EN_TO_CN.get(c, c)
                    if cn_c in VALID_POE2_CLASSES_CN:
                        mapped_cls.append(cn_c)
                else:
                    en_c = POE2_CLASS_CN_TO_EN.get(c, c)
                    if en_c in VALID_POE2_CLASSES_EN:
                        mapped_cls.append(en_c)
            if mapped_cls:
                out.append(f"Class == {_quote_list(mapped_cls)}")

        basetypes = [str(x).strip() for x in (b.get("basetypes") or []) if str(x).strip()]
        if basetypes:
            use_exact = bool(b.get("basetype_exact", True)) and not compat_price_patch
            resolved_bt: list[str] = []
            wl = _get_filter_whitelist()
            cn_to_en = {v: k for k, v in (wl.get("en_to_cn_qq") or {}).items()}
            for bt in basetypes:
                fixed_bt = BAD_CN_BASETYPE_AUTOFIX.get(bt, bt)
                if lang == "cn_zh":
                    cand = _resolve_basetype_for_filter(fixed_bt, "cn_zh") or fixed_bt
                    ok_l = _filter_valid_basetypes([cand], "cn_zh", exact_only=use_exact)
                    if ok_l:
                        resolved_bt.append(ok_l[0])
                else:
                    en_guess = cn_to_en.get(fixed_bt, fixed_bt)
                    cand = _resolve_basetype_for_filter(en_guess, "global_en") or en_guess
                    ok_l = _filter_valid_basetypes([cand], "global_en", exact_only=use_exact)
                    if ok_l:
                        resolved_bt.append(ok_l[0])
            if resolved_bt:
                if use_exact:
                    out.append(f"BaseType == {_quote_list(resolved_bt)}")
                else:
                    out.append(f"BaseType {_quote_list(resolved_bt, longest_first=True)}")

        if b.get("rarity"):
            op = b.get("rarity_op") if b.get("rarity_op") in ("==", "<=", ">=", "<", ">", "=") else "=="
            r_val = str(b["rarity"]).strip()
            if r_val in ("Normal", "Magic", "Rare", "Unique"):
                out.append(f"Rarity {op} {r_val}")

        num_specs = [
            ("ItemLevel", "ilvl_op", "ilvl", 1, 100),
            ("AreaLevel", "area_op", "area", 1, 100),
            ("WaystoneTier", "waystone_op", "waystone", 1, 16),
            ("UnidentifiedItemTier", "unid_tier_op", "unid_tier", 1, 5),
            ("Sockets", "sockets_op", "sockets", 0, 6),
            ("Quality", "quality_op", "quality", 0, 30),
            ("StackSize", "stack_op", "stack", 1, 100000),
        ]
        for kw, op_k, val_k, lo, hi in num_specs:
            val = b.get(val_k)
            if val not in (None, "", 0) or (val == 0 and val_k == "sockets" and b.get(op_k)):
                try:
                    n = max(lo, min(hi, int(val)))
                    op = b.get(op_k) if b.get(op_k) in (">=", "<=", "==", ">", "<", "=") else ">="
                    out.append(f"{kw} {op} {n}")
                except Exception:
                    pass

        if b.get("corrupted") in ("True", "False", True, False):
            c_str = "True" if str(b["corrupted"]).lower() == "true" else "False"
            out.append(f"Corrupted {c_str}")

        mods = [str(m).strip().replace('"', "") for m in (b.get("explicit_mods") or []) if str(m).strip()]
        if mods:
            out.append(f"HasExplicitMod {_quote_list(mods)}")

    # 追加手写扩展条件行（兼容导入规则与极客补充条件）
    for c in (rule.get("conditions") or []):
        cs = str(c).strip()
        if not cs:
            continue
        if compat_price_patch and re.match(r"^BaseType\s+==\s+", cs):
            _, bt_vals = _parse_tokens(cs[len("BaseType"):].strip())
            if bt_vals:
                cs = f"BaseType {_quote_list(bt_vals, longest_first=True)}"
        if cs not in out:
            out.append(cs)
    return out


# =========================================================================
# REAL PoE2 1.0 FILTER EVALUATOR & SANDBOX RULE-TRACE ENGINE
# =========================================================================

_QUOTED_OR_WORD_RE = re.compile(r'"([^"]+)"|(\S+)')


def _parse_tokens(rest: str) -> tuple[str, list[str]]:
    """解析条件右半部分，返回 (op, values)。例如 '== \"Divine Orb\" \"Chaos Orb\"' -> ('==', ['Divine Orb', 'Chaos Orb'])，兼容 >=8 无空格写法。"""
    s = (rest or "").strip()
    op = ""
    for cand in ("==", ">=", "<=", "!=", "=", ">", "<"):
        if s.startswith(cand) and (len(s) == len(cand) or s[len(cand)] in (' ', '"') or s[len(cand)].isdigit()):
            op = cand
            s = s[len(cand):].strip()
            break
    vals = [m.group(1) if m.group(1) is not None else m.group(2) for m in _QUOTED_OR_WORD_RE.finditer(s)]
    return op, vals


def _cmp_num(actual: int, op: str, target: int) -> bool:
    if op in ("", "=", "=="):
        return actual == target
    if op == "!=":
        return actual != target
    if op == ">=":
        return actual >= target
    if op == "<=":
        return actual <= target
    if op == ">":
        return actual > target
    if op == "<":
        return actual < target
    return False


def _match_str_list(actual: str, op: str, targets: list[str]) -> bool:
    act = (actual or "").strip().lower()
    if not targets:
        return False
    if op == "==":
        return any(act == t.strip().lower() for t in targets)
    if op == "!=":
        return all(act != t.strip().lower() for t in targets)
    return any(t.strip().lower() in act for t in targets)


def parse_executable_rules(filter_text: str) -> list[dict[str, Any]]:
    """把完整 `.filter` 文本解析为带行号、Continue 标志与完整样式字典的可执行规则 AST。"""
    lines = (filter_text or "").replace("\r\n", "\n").split("\n")
    rules: list[dict[str, Any]] = []
    pending_comment = ""
    cur: dict[str, Any] | None = None

    STYLE_MAP = {
        "SetTextColor": "text",
        "SetBackgroundColor": "bg",
        "SetBorderColor": "border",
        "SetFontSize": "size",
        "PlayEffect": "beam",
        "MinimapIcon": "icon",
        "PlayAlertSound": "sound",
        "PlayAlertSoundPositional": "sound",
    }

    for lineno, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            if cur is not None:
                rules.append(cur)
                cur = None
            continue
        if s.startswith("#"):
            if cur is not None:
                rules.append(cur)
                cur = None
            txt = s.lstrip("#").strip()
            if txt and "====" not in txt and not set(txt) <= {"=", "-", "*"}:
                pending_comment = txt
            continue
        code_part, _, inline_cmt = s.partition("#")
        code = code_part.strip()
        inline_cmt = inline_cmt.strip()
        if not code:
            continue
        parts = code.split(None, 1)
        head = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        if head in ("Show", "Hide", "Minimal"):
            if cur is not None:
                rules.append(cur)
            cur = {
                "rule_idx": len(rules) + 1,
                "line_no": lineno,
                "action": head,
                "comment": inline_cmt or pending_comment or f"规则 #{len(rules) + 1} (第 {lineno} 行)",
                "conditions": [],
                "style": {},
                "custom_sound": "",
                "continue_flow": False,
                "raw_lines": [raw],
            }
            pending_comment = ""
            continue
        if cur is None:
            continue
        cur["raw_lines"].append(raw)
        if head == "Continue":
            cur["continue_flow"] = True
        elif head in STYLE_MAP:
            sk = STYLE_MAP[head]
            cur["style"][sk] = int(rest) if sk == "size" and rest.isdigit() else rest
        elif head in ("CustomAlertSound", "CustomAlertSoundOptional"):
            m = re.match(r'"([^"]+)"', rest)
            cur["custom_sound"] = m.group(1) if m else rest.split()[0].strip('"')
        else:
            cur["conditions"].append((head, rest))

    if cur is not None:
        rules.append(cur)
    return rules


def _rule_matches_drop(rule: dict[str, Any], drop: dict[str, Any], area_level: int, lang: str) -> bool:
    name_cur = str(drop.get("name_cn" if lang == "cn_zh" else "name_en") or drop.get("name") or "").strip()
    cls_en = str(drop.get("class_en") or "").strip()
    cls_cur = POE2_CLASS_EN_TO_CN.get(cls_en, cls_en) if lang == "cn_zh" else cls_en
    if drop.get("class_cn") and lang == "cn_zh":
        cls_cur = str(drop["class_cn"]).strip()

    rarity_num = RARITY_RANK.get(str(drop.get("rarity") or "Normal").lower(), 1)
    ilvl = int(drop.get("ilvl") or 80)
    stack = int(drop.get("stack") or 1)
    ws_tier = int(drop.get("waystone_tier") or 0)
    unid_tier = int(drop.get("unid_tier") or 0)
    sockets = int(drop.get("sockets") or 0)
    quality = int(drop.get("quality") or 0)
    gem_level = int(drop.get("gem_level") or 0)
    corrupted = bool(drop.get("corrupted", False))
    mods = [str(m).lower() for m in (drop.get("explicit_mods") or [])]

    for head, rest in rule.get("conditions") or []:
        op, vals = _parse_tokens(rest)
        if head == "BaseType":
            if not _match_str_list(name_cur, op, vals):
                return False
        elif head == "Class":
            if not _match_str_list(cls_cur, op, vals):
                return False
        elif head == "Rarity":
            if not vals:
                return False
            tgt = RARITY_RANK.get(vals[0].lower(), 0)
            if not _cmp_num(rarity_num, op, tgt):
                return False
        elif head == "ItemLevel":
            if not vals or not vals[0].isdigit() or not _cmp_num(ilvl, op, int(vals[0])):
                return False
        elif head == "AreaLevel":
            if not vals or not vals[0].isdigit() or not _cmp_num(area_level, op, int(vals[0])):
                return False
        elif head == "StackSize":
            if not vals or not vals[0].isdigit() or not _cmp_num(stack, op, int(vals[0])):
                return False
        elif head == "WaystoneTier":
            if not vals or not vals[0].isdigit() or ws_tier <= 0 or not _cmp_num(ws_tier, op, int(vals[0])):
                return False
        elif head == "UnidentifiedItemTier":
            if not vals or not vals[0].isdigit() or not _cmp_num(unid_tier, op, int(vals[0])):
                return False
        elif head == "Sockets":
            if not vals or not vals[0].isdigit() or not _cmp_num(sockets, op, int(vals[0])):
                return False
        elif head == "Quality":
            if not vals or not vals[0].isdigit() or not _cmp_num(quality, op, int(vals[0])):
                return False
        elif head == "GemLevel":
            if not vals or not vals[0].isdigit() or not _cmp_num(gem_level, op, int(vals[0])):
                return False
        elif head == "Corrupted":
            want = bool(vals and vals[0].lower() == "true")
            if corrupted != want:
                return False
        elif head == "HasExplicitMod":
            if not vals:
                return False
            if vals[0].isdigit():
                target_cnt = int(vals[0])
                patterns = vals[1:]
                cnt_op = op or ">="
                exact_mod = False
                if patterns and patterns[0] in ("==", "="):
                    exact_mod = patterns[0] == "=="
                    patterns = patterns[1:]
                if not patterns:
                    matched_cnt = len(mods)
                else:
                    pats_low = [t.lower() for t in patterns if t]
                    if exact_mod:
                        matched_cnt = sum(1 for m in mods if any(m == p for p in pats_low))
                    else:
                        matched_cnt = sum(1 for m in mods if any(p in m for p in pats_low))
                if not _cmp_num(matched_cnt, cnt_op, target_cnt):
                    return False
            else:
                pats_low = [t.lower() for t in vals if t]
                if op == "==":
                    if not any(any(m == p for p in pats_low) for m in mods):
                        return False
                elif op == "!=":
                    if any(any(p in m for p in pats_low) for m in mods):
                        return False
                else:
                    if not any(any(p in m for p in pats_low) for m in mods):
                        return False
    return True


def simulate_filter_drops(
    filter_text: str,
    drops: list[dict[str, Any]] | None = None,
    *,
    area_level: int = 79,
    lang: str = "global_en",
) -> dict[str, Any]:
    """在真实 PoE2 1.0 规则解释器上跑完所有测试掉落物，输出精确渲染样式与命中规则溯源链！"""
    rules = parse_executable_rules(filter_text)
    test_drops = drops if (isinstance(drops, list) and drops) else DEFAULT_SANDBOX_DROPS

    default_style = {
        "text": "210 210 210 255",
        "bg": "12 12 16 220",
        "border": "90 90 100 180",
        "size": 32,
        "beam": "",
        "icon": "",
        "sound": "",
    }
    results: list[dict[str, Any]] = []
    shown_cnt = 0
    hidden_cnt = 0

    for d in test_drops:
        merged_style = dict(default_style)
        custom_sound = ""
        trace: list[dict[str, Any]] = []
        final_action = "Show"
        matched_terminal: dict[str, Any] | None = None

        for r in rules:
            if _rule_matches_drop(r, d, area_level=area_level, lang=lang):
                for k, v in (r.get("style") or {}).items():
                    if v not in (None, ""):
                        merged_style[k] = v
                if r.get("custom_sound"):
                    custom_sound = r["custom_sound"]
                step_info = {
                    "rule_idx": r["rule_idx"],
                    "line_no": r["line_no"],
                    "action": r["action"],
                    "action_cn": ACTION_EN_TO_CN.get(r["action"], "显示"),
                    "comment": r["comment"],
                    "continue_flow": bool(r.get("continue_flow")),
                    "raw_preview": "\n".join(r["raw_lines"][:12]),
                }
                trace.append(step_info)
                final_action = r["action"]
                if not r.get("continue_flow"):
                    matched_terminal = step_info
                    break

        visible = final_action != "Hide"
        if visible:
            shown_cnt += 1
        else:
            hidden_cnt += 1

        stack_n = int(d.get("stack") or 1)
        unid_n = int(d.get("unid_tier") or 0)
        base_cn = str(d.get("name_cn") or d.get("name") or d.get("name_en") or "未知物品").strip()
        label_cn = base_cn
        if stack_n > 1:
            label_cn = f"{label_cn} ×{stack_n}"
        if unid_n >= 2:
            label_cn = f"{label_cn}（未鉴定 {unid_n} 阶）"

        label = label_cn if lang == "cn_zh" else str(d.get("name_en") or base_cn).strip()
        if lang != "cn_zh":
            if stack_n > 1:
                label = f"{label} ×{stack_n}"
            if unid_n >= 2:
                label = f"{label}（未鉴定 {unid_n} 阶）"

        rar_en = str(d.get("rarity") or "Normal")
        rar_cn = RARITY_EN_TO_CN.get(rar_en, "普通")
        cls_en = str(d.get("class_en") or "")
        cls_cn = str(d.get("class_cn") or POE2_CLASS_EN_TO_CN.get(cls_en, cls_en))

        results.append({
            "id": d.get("id") or f"drop_{len(results)+1}",
            "label": label_cn,
            "label_cn": label_cn,
            "label_raw": label,
            "name_en": d.get("name_en") or "",
            "name_cn": base_cn,
            "class_en": cls_en,
            "class_cn": cls_cn,
            "rarity": rar_en,
            "rarity_cn": rar_cn,
            "ilvl": int(d.get("ilvl") or 80),
            "unid_tier": unid_n,
            "waystone_tier": int(d.get("waystone_tier") or 0),
            "visible": visible,
            "action": final_action,
            "action_cn": ACTION_EN_TO_CN.get(final_action, "显示"),
            "style": merged_style,
            "custom_sound": custom_sound,
            "matched_rule": matched_terminal or (trace[-1] if trace else None),
            "trace_chain": trace,
        })

    return {
        "ok": True,
        "area_level": area_level,
        "total_rules": len(rules),
        "shown_count": shown_cnt,
        "hidden_count": hidden_cnt,
        "results": results,
    }


def parse_pasted_drop_for_sandbox(atlas, raw_text: str, lang: str = "global_en") -> dict[str, Any]:
    """把玩家从游戏内 Ctrl+C 的任意装备文本转为沙盒掉落测试对象！"""
    parsed = atlas.parse_pasted_item(raw_text)
    if parsed.get("error"):
        return {"ok": False, "error": parsed["error"]}

    base_raw = str(parsed.get("base_name") or parsed.get("name") or "").strip()
    # 自动剥离游戏内物价补丁的前缀/后缀标签（如 [251E] 神圣石 或 神圣石=1.00D）
    base_raw = re.sub(r"^(?:\[[^\[\]|]{1,32}\]\s*)", "", base_raw)
    base_raw = re.sub(r"(?:\s*\[[^\[\]|]{1,32}\]|\s*=\s*[\d.]+\s*[DEC神崇]?)$", "", base_raw).strip()
    wl = _get_filter_whitelist()
    cn_to_en = {v: k for k, v in (wl.get("en_to_cn_qq") or {}).items()}
    en_base = _resolve_basetype_for_filter(cn_to_en.get(base_raw, base_raw), "global_en") or base_raw
    cn_base = _resolve_basetype_for_filter(en_base, "cn_zh") or base_raw

    rar_raw = str(parsed.get("rarity") or "Rare").lower()
    rarity = "Unique" if ("传奇" in rar_raw or "unique" in rar_raw) else (
        "Magic" if ("魔法" in rar_raw or "magic" in rar_raw) else (
            "Normal" if ("普通" in rar_raw or "normal" in rar_raw or "通货" in rar_raw or "currency" in rar_raw) else "Rare"
        )
    )
    m_ws = re.search(r"(?:Waystone Tier|引路石阶位|阶位)\s*[:：]?\s*(\d+)", raw_text, re.I)
    m_unid = re.search(r"(?:Unidentified\s*\(?Tier|未鉴定\s*[（(]?等阶)\s*(\d+)", raw_text, re.I)
    m_sock = re.search(r"(?:Sockets|插槽)\s*[:：]\s*(.+)", raw_text, re.I)
    sock_cnt = len(re.findall(r"[SRGBW]", m_sock.group(1))) if m_sock else 0
    m_qual = re.search(r"(?:Quality|品质)\s*[:：]\s*\+?(\d+)%", raw_text, re.I)
    m_stack = re.search(r"(?:Stack Size|堆叠数量)\s*[:：]\s*([\d,]+)", raw_text, re.I)

    cls_guess = ""
    m_cls = re.search(r"(?:Item Class|物品类别)\s*[:：]\s*(.+)", raw_text, re.I)
    if m_cls:
        raw_cls = m_cls.group(1).strip()
        alias_cn = {
            "护身符": "Amulets", "项链": "Amulets", "戒指": "Rings", "腰带": "Belts",
            "引路石": "Waystones", "换界石": "Waystones", "胸甲": "Body Armours",
            "细杖": "Quarterstaves", "盾牌": "Tower Shields", "碑牌": "Tablet",
            "未切割的技能宝石": "Skill Gems", "未切割的精魂宝石": "Skill Gems",
            "未切割的辅助宝石": "Support Gems", "试炼硬币": "Coin",
        }
        if raw_cls in alias_cn:
            cls_guess = alias_cn[raw_cls]
        elif raw_cls in POE2_CLASS_CN_TO_EN:
            cls_guess = POE2_CLASS_CN_TO_EN[raw_cls]
        elif raw_cls in VALID_POE2_CLASSES_EN:
            cls_guess = raw_cls
    if not cls_guess:
        pool_cat = (parsed.get("craft_pool_summary") or {}).get("category") or ""
        if "通货" in rar_raw or "currency" in rar_raw:
            cls_guess = "Stackable Currency"
        elif m_ws:
            cls_guess = "Waystones"
        elif pool_cat in POE2_CLASS_CN_TO_EN:
            cls_guess = POE2_CLASS_CN_TO_EN[pool_cat]
        else:
            cls_guess = "Bows"

    return {
        "ok": True,
        "drop": {
            "id": f"pasted_{abs(hash(raw_text[:80])) % 100000}",
            "name_en": en_base,
            "name_cn": cn_base,
            "class_en": cls_guess,
            "rarity": rarity,
            "ilvl": int(parsed.get("item_level") or 80),
            "stack": int(m_stack.group(1).replace(",", "")) if m_stack else 1,
            "waystone_tier": int(m_ws.group(1)) if m_ws else 0,
            "unid_tier": int(m_unid.group(1)) if m_unid else 0,
            "sockets": sock_cnt,
            "quality": int(m_qual.group(1)) if m_qual else 0,
            "corrupted": bool(parsed.get("corrupted")),
            "explicit_mods": list(parsed.get("explicit_mods") or []),
        },
    }


# =========================================================================
# REAL-TIME CODE EDITOR LINTER + OFFICIAL WHITELIST AUTO-FIXER
# =========================================================================

def lint_and_fix_filter_text(raw_text: str, lang: str = "global_en") -> dict[str, Any]:
    """逐行检查 `.filter` 源码的 PoE2 1.0.0c 语法、PoE1 废弃关键字、以及国际服/腾讯国服官方 70 类白名单合法性，并生成一键修复版源码。"""
    wl = _get_filter_whitelist()
    valid_bt = wl["cn_qq"] if lang == "cn_zh" else wl["en_dat"]
    valid_bt_low = wl.get("cn_qq_low" if lang == "cn_zh" else "en_dat_low") or frozenset(x.lower() for x in valid_bt)
    valid_cls_low = _VALID_CLS_CN_LOW if lang == "cn_zh" else _VALID_CLS_EN_LOW

    has_bom = (raw_text or "").startswith("\ufeff")
    clean_raw = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n")
    lines = clean_raw.split("\n")
    issues: list[dict[str, Any]] = []
    fixed_lines: list[str] = []

    if has_bom:
        issues.append({
            "line": 1,
            "severity": "warn",
            "token": "UTF-8 BOM",
            "message": "文件开头包含 UTF-8 BOM 字节头，建议另存为无 BOM UTF-8 以确保最大兼容性",
            "suggestion": "移除文件开头 BOM 字符",
        })

    # 预扫描每个规则块是否为未切割宝石上下文（用于 GemLevel 判断）
    block_is_uncut: list[bool] = [False] * len(lines)
    blk_start = -1
    blk_uncut = False
    for i, raw_ln in enumerate(lines):
        c_part = raw_ln.split("#", 1)[0].strip()
        if not c_part:
            continue
        h_tok = c_part.split(None, 1)[0]
        if h_tok in ("Show", "Hide", "Minimal"):
            if blk_start >= 0 and blk_uncut:
                for j in range(blk_start, i):
                    block_is_uncut[j] = True
            blk_start = i
            blk_uncut = False
        elif blk_start >= 0 and h_tok in ("Class", "BaseType"):
            low_c = c_part.lower()
            if "uncut" in low_c or "未切割" in c_part or "未雕刻" in c_part:
                blk_uncut = True
    if blk_start >= 0 and blk_uncut:
        for j in range(blk_start, len(lines)):
            block_is_uncut[j] = True

    for lineno, orig in enumerate(lines, 1):
        s = orig.strip()
        if not s or s.startswith("#"):
            fixed_lines.append(orig)
            continue
        code = s.split("#", 1)[0].strip()
        if not code:
            fixed_lines.append(orig)
            continue
        parts = code.split(None, 1)
        head = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        indent = orig[: len(orig) - len(orig.lstrip())]

        if head == "GemLevel":
            if block_is_uncut[lineno - 1]:
                issues.append({
                    "line": lineno,
                    "severity": "warn",
                    "token": head,
                    "message": "未切割宝石在 PoE2 1.0 中建议使用 ItemLevel 或带等级的完整 BaseType 过滤，GemLevel 仅适用于已切割宝石",
                    "suggestion": "改用 ItemLevel 或完整未切割宝石底材名",
                })
            fixed_lines.append(orig)
            continue

        # 1) 检查旧版废弃语法
        if head in POE1_OBSOLETE_KEYWORDS:
            sugg = (
                "改为引路石阶位（WaystoneTier）" if head == "MapTier"
                else ("改为插槽数量（Sockets）" if head == "LinkedSockets" else "删除该行")
            )
            issues.append({
                "line": lineno,
                "severity": "error",
                "token": head,
                "message": POE1_OBSOLETE_KEYWORDS[head],
                "suggestion": sugg,
            })
            if head == "MapTier":
                fixed_lines.append(f"{indent}WaystoneTier {rest}")
            elif head == "LinkedSockets":
                fixed_lines.append(f"{indent}Sockets {rest}")
            else:
                fixed_lines.append(f"{indent}# [流放实验室自动注释旧版废弃项] {code}")
            continue

        # 2) 检查物品类别是否在官方 70 类白名单内（大小写不敏感，非 == 支持子串匹配）
        if head == "Class":
            op, vals = _parse_tokens(rest)
            exact = op == "=="
            good_vals: list[str] = []
            changed = False
            for v in vals:
                v_low = v.lower()
                hit = (v_low in valid_cls_low) if exact else any(v_low in c for c in valid_cls_low)
                if hit:
                    good_vals.append(v)
                else:
                    alt = _POE2_CLASS_EN_TO_CN_LOW.get(v_low) if lang == "cn_zh" else _POE2_CLASS_CN_TO_EN_LOW.get(v_low)
                    if alt and alt.lower() in valid_cls_low:
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": v,
                            "message": f"物品类别「{v}」与当前{'国服简体' if lang=='cn_zh' else '国际服英文'}客户端语言不匹配",
                            "suggestion": f"替换为「{alt}」",
                        })
                        good_vals.append(alt)
                        changed = True
                    elif exact:
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": v,
                            "message": f"流放之路 2 客户端不存在精确物品类别「{v}」，Class == 严格匹配会导致读取过滤失败",
                            "suggestion": "移除无效类别或改用非严格 Class",
                        })
                        changed = True
                    else:
                        issues.append({
                            "line": lineno,
                            "severity": "warn",
                            "token": v,
                            "message": f"物品类别子串「{v}」未命中已知 70 类官方类别（PoE2 非严格 Class 不会报错，但可能不触发）",
                            "suggestion": "核对物品类别名称",
                        })
                        good_vals.append(v)
            if changed:
                if good_vals:
                    fixed_lines.append(f"{indent}Class {op + ' ' if op else ''}{_quote_list(good_vals)}")
                else:
                    fixed_lines.append(f"{indent}# [流放实验室移除无效物品类别] {code}")
                continue

        # 3) 检查底材名称是否在官方/国服白名单内（大小写不敏感 + 1.0.0c 更名自动迁移）
        if head == "BaseType" and valid_bt:
            op, vals = _parse_tokens(rest)
            exact = op == "=="
            good_bt: list[str] = []
            changed = False
            for v in vals:
                v_low = v.lower()
                migrated_en = _BAD_EN_BASETYPE_AUTOFIX_LOW.get(v_low, "") if lang != "cn_zh" else ""
                if migrated_en:
                    issues.append({
                        "line": lineno,
                        "severity": "error",
                        "token": v,
                        "message": f"1.0.0c 已将底材「{v}」更名为「{migrated_en}」",
                        "suggestion": f"自动迁移为「{migrated_en}」",
                    })
                    good_bt.append(migrated_en)
                    changed = True
                    continue
                migrated_cn = BAD_CN_BASETYPE_AUTOFIX.get(v, "") if lang == "cn_zh" else ""
                if migrated_cn and migrated_cn.lower() in valid_bt_low:
                    issues.append({
                        "line": lineno,
                        "severity": "error",
                        "token": v,
                        "message": f"国服底材名「{v}」已更名或需规整为「{migrated_cn}」",
                        "suggestion": f"替换为「{migrated_cn}」",
                    })
                    good_bt.append(migrated_cn)
                    changed = True
                    continue
                hit = (v_low in valid_bt_low) if exact else (v_low in valid_bt_low or any(v_low in item for item in valid_bt_low))
                if hit:
                    good_bt.append(v)
                else:
                    auto_v = BAD_CN_BASETYPE_AUTOFIX.get(v, "") or _resolve_basetype_for_filter(v, lang)
                    if auto_v and auto_v.lower() in valid_bt_low:
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": v,
                            "message": f"底材名「{v}」不在目标客户端白名单中，进游戏会导致加载失败",
                            "suggestion": f"替换为「{auto_v}」",
                        })
                        good_bt.append(auto_v)
                        changed = True
                    else:
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": v,
                            "message": f"未在{'国服简体' if lang=='cn_zh' else '国际服'}官方白名单中找到底材「{v}」",
                            "suggestion": "移除该项",
                        })
                        changed = True
            if changed:
                if good_bt:
                    fixed_lines.append(f"{indent}BaseType {op + ' ' if op else ''}{_quote_list(good_bt)}")
                else:
                    fixed_lines.append(f"{indent}# [流放实验室移除无效底材名] {code}")
                continue

        # 4) 检查内置音效 ID (1-16) 与音量 (0-300)，拦截 PoE1 旧版 ShDivine 等音效名
        if head in ("PlayAlertSound", "PlayAlertSoundPositional"):
            toks = rest.split()
            if not toks:
                issues.append({
                    "line": lineno,
                    "severity": "error",
                    "token": head,
                    "message": "缺少内置提示音编号（PoE2 合法编号为 1–16）",
                    "suggestion": "补全为 PlayAlertSound 1 260",
                })
                fixed_lines.append(f"{indent}{head} 1 260")
                continue
            sid_raw = toks[0]
            vol_raw = toks[1] if len(toks) >= 2 else "260"
            new_sid = sid_raw
            new_vol = vol_raw
            changed = False
            if sid_raw in POE1_SOUND_AUTOFIX:
                new_sid = POE1_SOUND_AUTOFIX[sid_raw]
                changed = True
                issues.append({
                    "line": lineno,
                    "severity": "error",
                    "token": f"{head} {sid_raw}",
                    "message": f"PoE1 旧版内置音效名「{sid_raw}」在流放之路 2 中无效，进游戏会报错拒载",
                    "suggestion": f"替换为 PoE2 内置音 {new_sid}",
                })
            elif not sid_raw.isdigit() or not (1 <= int(sid_raw) <= 16):
                new_sid = str(max(1, min(16, int(sid_raw)))) if sid_raw.lstrip("-").isdigit() else "1"
                changed = True
                issues.append({
                    "line": lineno,
                    "severity": "error",
                    "token": f"{head} {sid_raw}",
                    "message": f"内置提示音编号「{sid_raw}」不在 PoE2 合法范围 1–16 内",
                    "suggestion": f"调整为 {new_sid}",
                })
            try:
                vi = int(vol_raw)
                if not (0 <= vi <= 300):
                    new_vol = str(max(0, min(300, vi)))
                    changed = True
                    issues.append({
                        "line": lineno,
                        "severity": "error",
                        "token": f"{head} {sid_raw} {vol_raw}",
                        "message": f"提示音量 {vi} 超出 0–300 合法范围",
                        "suggestion": f"钳制为 {new_vol}",
                    })
            except Exception:
                new_vol = "260"
                changed = True
            if changed:
                fixed_lines.append(f"{indent}{head} {new_sid} {new_vol}")
                continue

        # 5) 检查自定义音频语法（仅迁移 poe2lab_voice/ 与 poe2lab_sounds/，绝不破坏第三方相对音频路径！）
        if head in ("CustomAlertSound", "CustomAlertSoundOptional"):
            m_fn = re.match(r'"([^"]+)"(?:\s+(\S+))?', rest)
            fn_raw = m_fn.group(1) if m_fn else (rest.split()[0].strip('"') if rest else "")
            vol_part = m_fn.group(2) if (m_fn and m_fn.group(2)) else (rest.split()[1] if len(rest.split()) >= 2 else "")
            fixed_fn = fn_raw
            fixed_vol = vol_part
            changed = False
            if head == "CustomAlertSound":
                changed = True
                issues.append({
                    "line": lineno,
                    "severity": "warn",
                    "token": head,
                    "message": "使用强依赖音频语法（CustomAlertSound）在缺少音频文件时会导致整份过滤器加载失败，建议改用容错音频语法（CustomAlertSoundOptional）",
                    "suggestion": "改为容错音频（CustomAlertSoundOptional）",
                })
            norm_fn = fn_raw.replace("\\", "/").lower()
            if norm_fn.startswith(("poe2lab_voice/", "poe2lab_sounds/")):
                fixed_fn = migrate_audio_path(fn_raw)
                changed = True
                issues.append({
                    "line": lineno,
                    "severity": "warn",
                    "token": fn_raw,
                    "message": f"旧版子目录音频路径「{fn_raw}」建议迁移为根目录扁平文件名",
                    "suggestion": f"改为扁平根目录文件名「{fixed_fn}」",
                })
            if fixed_vol:
                try:
                    vi = int(fixed_vol)
                    if not (0 <= vi <= 300):
                        fixed_vol = str(max(0, min(300, vi)))
                        changed = True
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": f"{head} {vi}",
                            "message": f"自定义音频音量 {vi} 超出 0–300 合法范围",
                            "suggestion": f"钳制为 {fixed_vol}",
                        })
                except Exception:
                    pass
            if changed:
                if fixed_fn:
                    vol_suffix = f" {fixed_vol}" if fixed_vol else ""
                    fixed_lines.append(f'{indent}CustomAlertSoundOptional "{fixed_fn}"{vol_suffix}')
                else:
                    fixed_lines.append(f"{indent}CustomAlertSoundOptional {rest}")
                continue

        # 6) 检查字体大小建议范围 (18-45；超界由游戏自动钳制，绝不标为致命错误)
        if head == "SetFontSize":
            try:
                sz = int(rest.split()[0])
                if sz < 18 or sz > 45:
                    clamped = max(18, min(45, sz))
                    issues.append({
                        "line": lineno,
                        "severity": "info",
                        "token": f"SetFontSize {sz}",
                        "message": f"字体大小 {sz} 超出 18–45 建议范围（PoE2 客户端会自动钳制，不会导致加载失败）",
                        "suggestion": f"建议调整为 {clamped}",
                    })
                    fixed_lines.append(f"{indent}SetFontSize {clamped}")
                    continue
            except Exception:
                pass

        fixed_lines.append(orig)

    err_cnt = sum(1 for x in issues if x["severity"] == "error")
    warn_cnt = sum(1 for x in issues if x["severity"] == "warn")
    return {
        "ok": True,
        "valid": err_cnt == 0,
        "error_count": err_cnt,
        "warning_count": warn_cnt,
        "issues": issues[:80],
        "fixed_text": "\n".join(fixed_lines),
    }


# =========================================================================
# AI NATURAL-LANGUAGE FILTER RULE GENERATOR
# =========================================================================

def build_ai_filter_rule_prompt(instruction: str, lang: str, atlas) -> str:
    cls_preview = "、".join(
        f"{en}({POE2_CLASS_EN_TO_CN.get(en, en)})"
        for en in sorted(VALID_POE2_CLASSES_EN)[:42]
    )
    return (
        "你是《流放之路 2（PoE2 1.0）》顶级掉落过滤器规则工程师。请根据玩家的自然语言需求，生成 1 至 5 条可直接执行的标准 Pro 规则积木 JSON（只输出 ```json ... ``` 代码块）：\n"
        "```json\n"
        "{\n"
        '  "summary": "用一句话总结你为玩家新增了什么规则",\n'
        '  "rules": [\n'
        "    {\n"
        '      "comment": "清晰的中文规则备注",\n'
        '      "group": "custom | currency | unique | endgame | unid | craft | leveling",\n'
        '      "action": "Show | Hide | Minimal",\n'
        '      "continue_flow": false,\n'
        '      "builder": {\n'
        '        "classes": ["Bows"],\n'
        '        "basetypes": ["Dualstring Bow"],\n'
        '        "basetype_exact": true,\n'
        '        "rarity_op": "<=",\n'
        '        "rarity": "Rare",\n'
        '        "ilvl_op": ">=",\n'
        '        "ilvl": 81,\n'
        '        "area_op": ">=",\n'
        '        "area": null,\n'
        '        "waystone_op": ">=",\n'
        '        "waystone": null,\n'
        '        "unid_tier_op": ">=",\n'
        '        "unid_tier": null,\n'
        '        "sockets_op": ">=",\n'
        '        "sockets": 2,\n'
        '        "quality_op": ">=",\n'
        '        "quality": null,\n'
        '        "stack_op": ">=",\n'
        '        "stack": null,\n'
        '        "corrupted": null\n'
        "      },\n"
        '      "style": {\n'
        '        "text": "165 255 215 255",\n'
        '        "bg": "18 42 36 245",\n'
        '        "border": "198 120 255 255",\n'
        '        "size": 42,\n'
        '        "beam": "Purple",\n'
        '        "icon": "0 Purple Square",\n'
        '        "sound": "11 260"\n'
        "      }\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
        f"目标客户端语言：{'腾讯国服简体中文 (cn_zh)' if lang == 'cn_zh' else '国际服英文 (global_en)'}\n"
        f"合法 PoE2 1.0 英文 Class 列表：{cls_preview}\n"
        "铁律：\n"
        "1. `classes` 请尽量填上述合法英文 Class（后端会自动按国服/国际服白名单转换）；`basetypes` 尽量填官方标准底材名（中文或英文均可，后端会自动白名单核对）。\n"
        "2. 仅填写玩家提到的条件字段，没提到的条件必须设为 null 或空数组，绝不画蛇添足！\n"
        "3. `beam` 仅可用 Red / Yellow / White / Orange / Brown / Purple / Cyan / Green / Blue / Pink（可加 Temp，如 `Purple Temp`）；`icon` 格式如 `0 Red Star` / `1 Cyan Triangle`；`size` 范围 18–45。\n"
        "4. 绝不使用 PoE1 废弃语法（禁止 LinkedSockets / MapTier / ShaperItem）。\n\n"
        f"玩家需求：{instruction}"
    )


def sanitize_ai_generated_rules(parsed_obj: dict[str, Any], lang: str = "global_en") -> dict[str, Any]:
    """把 AI 输出的规则积木全部过一遍官方 1.0 白名单校验，保证 100% 合法可加载。"""
    raw_rules = parsed_obj.get("rules") or []
    clean_rules: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_rules[:6], 1):
        if not isinstance(r, dict):
            continue
        act = r.get("action") if r.get("action") in ("Show", "Hide", "Minimal") else "Show"
        grp = r.get("group") if r.get("group") in ("currency", "unique", "endgame", "unid", "craft", "leveling", "custom") else "custom"
        builder = r.get("builder") if isinstance(r.get("builder"), dict) else {}
        compiled_conds = compile_pro_rule_conditions({"builder": builder, "conditions": r.get("conditions") or []}, lang=lang)
        if not compiled_conds:
            continue
        st_in = r.get("style") if isinstance(r.get("style"), dict) else {}
        st_clean: dict[str, Any] = {}
        for k in ("text", "bg", "border", "beam", "icon", "sound"):
            if st_in.get(k):
                st_clean[k] = str(st_in[k]).strip()
        if st_in.get("size"):
            try:
                st_clean["size"] = max(18, min(45, int(st_in["size"])))
            except Exception:
                st_clean["size"] = 36
        clean_rules.append({
            "id": f"ai_rule_{idx}_{abs(hash(str(compiled_conds))) % 10000}",
            "enabled": True,
            "group": grp,
            "action": act,
            "continue_flow": bool(r.get("continue_flow")),
            "comment": str(r.get("comment") or f"AI 生成规则 #{idx}")[:80],
            "builder": builder,
            "conditions": compiled_conds,
            "style": st_clean,
            "custom_sound": str(r.get("custom_sound") or "").strip(),
            "custom_voice_text": str(r.get("custom_voice_text") or "").strip(),
        })
    return {
        "ok": True,
        "summary": str(parsed_obj.get("summary") or f"已生成 {len(clean_rules)} 条经 1.0 白名单核验的过滤规则"),
        "rules": clean_rules,
    }


def synth_chime_wav_bytes(tier: str = "t0") -> bytes:
    """纯 Python 零依赖生成 44.1kHz 16-bit PCM 谐波掉落提示音 WAV（作为自定义语音安装前的兜底音频，确保零缺失文件）。"""
    sr = 44100
    chords = {
        "t00": [(523.25, 0.0, 0.55), (659.25, 0.06, 0.55), (783.99, 0.12, 0.6), (1046.5, 0.18, 0.72)],
        "t0": [(523.25, 0.0, 0.42), (659.25, 0.07, 0.45), (1046.5, 0.14, 0.55)],
        "t1": [(587.33, 0.0, 0.30), (880.0, 0.08, 0.40)],
        "t2": [(493.88, 0.0, 0.22), (659.25, 0.06, 0.25)],
        "unid": [(440.0, 0.0, 0.28), (659.25, 0.08, 0.34), (880.0, 0.16, 0.38)],
    }
    notes = chords.get(tier, chords["t1"])
    dur = max(t + d for _, t, d in notes) + 0.05
    n_samples = int(sr * dur)
    pcm = [0.0] * n_samples
    for freq, start_t, ndur in notes:
        i0 = int(start_t * sr)
        i1 = min(n_samples, int((start_t + ndur) * sr))
        span = max(1, i1 - i0)
        for i in range(i0, i1):
            t = (i - i0) / sr
            env = min(1.0, t / 0.015) * math.exp(-3.8 * ((i - i0) / span))
            pcm[i] += 0.34 * env * (math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for sample in pcm:
            val = max(-32767, min(32767, int(sample * 30000)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()
