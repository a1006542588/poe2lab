"""PoE2 1.0 碑牌（先驱石板）& 引路石智能估价、做装指南与 12×5 背包网格估价/F2 上架助手。

100% 合规声明：
- 零内存读取、零客户端注入、零无人值守鼠标连点宏。
- 支持三种合法数据来源：
  1. 官方角色背包 API（GET /character-window/get-items，需本机 POESESSID，0.3s 一次性读取 12×5 全部 60 格精确坐标与词缀）
  2. 游戏内无感扫包模式（悬停背包格子按 Ctrl+C / Ctrl+D 自动按当前鼠标位置贴上透明网格价签）
  3. 演示数据一键预览（直观查看 12×5 网格贴价与 F2 引导上架流程）
- F2 快捷上架严格遵循「一次按键一次动作」：高亮下一件待卖格子 + 自动复制推荐标价到剪贴板，玩家手动 Ctrl+点击放入商人并 Ctrl+V 填价。
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from typing import Any

# PoE2 1.0 官方 8 大先驱碑牌（石板）基础行情与权重配置（单位：崇高石 E，按 1D=180E 基准动态缩放）
TABLET_TYPES: dict[str, dict[str, Any]] = {
    "breach": {
        "name_cn": "裂隙石板",
        "short": "裂隙",
        "keywords": ("裂隙石板", "裂隙碑牌", "breach precursor tablet", "breach tablet"),
        "base_ex": 6.0,
        "core_mods": [
            ("额外裂隙几率", r"(?:额外.*裂隙|additional\s+breach)", 1.35, "T0 裂隙神词"),
            ("裂隙怪物密度", r"(?:裂隙.*(?:怪物密度|群落规模|monster\s+density|pack\s+size))", 0.95, "高产裂隙密度"),
            ("裂隙碎片数量", r"(?:裂隙.*(?:裂片|碎片|splinter))", 0.70, "裂片加成"),
        ],
        "craft_tip": "裂隙石板 T0 目标：【物品数量% (Quant)】+【额外裂隙几率% / 裂隙怪群密度%】+【稀有怪数量%】。剩余次数 ≥12 才值得洗，双金词直接挂 0.8D–3D！",
    },
    "ritual": {
        "name_cn": "驱灵仪式石板",
        "short": "仪式",
        "keywords": ("驱灵仪式石板", "仪式石板", "仪式碑牌", "ritual precursor tablet", "ritual tablet"),
        "base_ex": 7.0,
        "core_mods": [
            ("额外驱灵祭坛", r"(?:额外.*(?:驱灵|祭坛)|additional\s+ritual)", 1.40, "T0 额外祭坛"),
            ("重骰费用/次数", r"(?:重骰|reroll|刷新.*(?:费用|次数))", 1.15, "T0 免费/减费重骰"),
            ("延后费用降低", r"(?:延后|defer)", 0.85, "延后减费"),
            ("预兆出现几率", r"(?:预兆|omen)", 1.45, "T0 预兆几率"),
        ],
        "craft_tip": "仪式石板 T0 目标：【预兆出现几率%】+【免费/减费重骰】+【物品数量% / 延后减费】。双机制词可直接卖 1D–4D，专为刷消减/左旋/右旋预兆！",
    },
    "delirium": {
        "name_cn": "惊悸迷雾石板",
        "short": "惊悸",
        "keywords": ("惊悸迷雾石板", "惊悸石板", "迷雾石板", "delirium precursor tablet", "delirium tablet"),
        "base_ex": 5.0,
        "core_mods": [
            ("破溃之镜碎片", r"(?:破溃之镜碎片|拟像碎片|simulacrum\s+splinter)", 1.05, "碎片增产"),
            ("亢奋度/奖励进度", r"(?:亢奋|奖励|delirious|reward)", 0.95, "惊悸奖励提速"),
            ("惊悸怪群规模", r"(?:惊悸.*怪(?:物)?群|delirium.*pack)", 0.85, "惊悸怪群"),
        ],
        "craft_tip": "惊悸石板主打【物品数量%】+【破溃之镜碎片% / 惊悸怪群规模%】，搭配涂油 T15 稳定刷拟像门票与液化情感。",
    },
    "expedition": {
        "name_cn": "先祖秘藏石板",
        "short": "先祖",
        "keywords": ("先祖秘藏石板", "先祖石板", "探险石板", "expedition precursor tablet", "expedition tablet"),
        "base_ex": 5.0,
        "core_mods": [
            ("探险日志掉率", r"(?:日志|logbook)", 1.35, "T0 日志掉率"),
            ("先祖神器数量", r"(?:神器|artifact)", 0.95, "神器增产"),
            ("炸药范围/数量", r"(?:炸药|explosive)", 0.80, "炸药扩容"),
            ("符文怪物数量", r"(?:符文怪物|runic\s+monster)", 1.15, "T1 符文怪加成"),
        ],
        "craft_tip": "先祖石板 T0 目标：【探险日志掉率%】+【符文怪物数量%】+【物品数量%】，日志单本高价，双核心极易卖出高价。",
    },
    "overseer": {
        "name_cn": "霸主石板",
        "short": "霸主",
        "keywords": ("霸主石板", "首领石板", "overseer precursor tablet", "overseer tablet"),
        "base_ex": 8.0,
        "core_mods": [
            ("首领物品数量", r"(?:首领.*物品数量|boss.*quantity)", 1.40, "T0 首领数量"),
            ("首领物品稀有度", r"(?:首领.*物品稀有度|boss.*rarity)", 1.00, "首领稀有度"),
            ("首领掉落引路石", r"(?:首领.*引路石|boss.*waystone)", 0.85, "首领补图"),
        ],
        "craft_tip": "霸主石板专攻首领速刷与高阶引路石续航，核心词：【首领物品数量%】+【全局物品数量%】+【稀有怪%】，14 次以上满词极值钱！",
    },
    "irradiated": {
        "name_cn": "能量辐照石板",
        "short": "辐照",
        "keywords": ("能量辐照石板", "辐照石板", "先驱石板", "irradiated precursor tablet", "precursor tablet"),
        "base_ex": 5.0,
        "core_mods": [
            ("区域等级+1", r"(?:区域等级|怪物等级|area\s+level)", 1.10, "Lv+1 高物等"),
            ("神殿/保险箱", r"(?:神殿|宝箱|保险箱|shrine|strongbox)", 0.80, "额外机制"),
        ],
        "craft_tip": "能量辐照石板（通用先驱碑牌）用来给全图+1 区域等级（刷 82 物等底材必备）并叠【物品数量% + 稀有怪%】，单出 T1 数量即可卖 30E–1.5D！",
    },
    "abyss": {
        "name_cn": "深渊石板",
        "short": "深渊",
        "keywords": ("深渊石板", "深渊碑牌", "abyss precursor tablet", "abyss tablet"),
        "base_ex": 6.5,
        "core_mods": [
            ("深渊骨头/宝箱", r"(?:深渊.*(?:宝箱|骨|裂隙|trove|hoard|bone))", 1.20, "深渊骨头增产"),
            ("深渊怪物数量", r"(?:深渊.*怪物|abyss.*monster)", 0.90, "深渊怪群"),
        ],
        "craft_tip": "深渊石板专刷亵渎骨头（遗存/远古颚骨/肋骨/锁骨）与深渊暗金，优先保留【物品数量% + 深渊怪物/宝箱 + 稀有怪%】。",
    },
    "temple": {
        "name_cn": "神庙石板",
        "short": "神庙",
        "keywords": ("神庙石板", "神庙碑牌", "瓦尔神庙石板", "temple precursor tablet", "temple tablet"),
        "base_ex": 6.0,
        "core_mods": [
            ("神庙房间/建筑", r"(?:神庙|瓦尔|temple|vaal)", 1.05, "神庙收益"),
        ],
        "craft_tip": "神庙石板配【物品数量% + 稀有怪物% + 稀有度%】收益最佳，单废词建议 3 合 1 重铸台洗新牌。",
    },
}

# 通用碑牌 T0/T1 溢价词缀（适用全部 8 种石板）
UNIVERSAL_TABLET_MODS: list[tuple[str, str, float, str]] = [
    ("quant", r"(?:物品数量提高|quantity\s+of\s+items\s+found\s+in\s+your\s+maps\s+is\s+increased\s+by|increased\s+quantity\s+of\s+items)", 18.0, "物品数量"),
    ("rare_mon", r"(?:稀有怪物(?:数量)?提高|increased\s+number\s+of\s+rare\s+monsters|rare\s+monsters\s+in\s+your\s+maps)", 2.2, "稀有怪物"),
    ("iir", r"(?:物品稀有度提高|increased\s+rarity\s+of\s+items)", 1.35, "物品稀有度"),
    ("pack_size", r"(?:怪物群(?:落)?规模提高|increased\s+pack\s+size)", 3.5, "怪群规模"),
    ("waystone_qty", r"(?:引路石(?:数量|掉落).*提高|waystones?\s+found.*increased)", 0.75, "引路石掉率"),
    ("magic_mon", r"(?:魔法怪物(?:数量)?提高|magic\s+monsters)", 0.55, "魔法怪物"),
    ("xp_gain", r"(?:经验值?提高|increased\s+experience)", 0.90, "经验加成"),
    ("essence", r"(?:精华|essence)", 1.4, "额外精华"),
    ("strongbox", r"(?:保险箱|稀有宝箱|strongbox)", 1.5, "额外保险箱"),
    ("shrine", r"(?:神殿|shrine)", 1.2, "额外神殿"),
    ("gold", r"(?:金币|gold\s+found)", 0.65, "金币加成"),
]

# 引路石高危词缀识别（自动警示玩家避免暴毙）
WAYSTONE_HAZARDS: list[tuple[str, str]] = [
    ("元素反射", r"(?:反射.*元素|reflect.*elemental)"),
    ("物理反射", r"(?:反射.*物理|reflect.*physical)"),
    ("降低最大抗性", r"(?:最大.*抗性.*(?:降低|-)|minus.*maximum.*resistance|-\d+%\s+maximum)"),
    ("无法回复/偷取", r"(?:无法回复|不能偷取|cannot\s+regenerate|cannot\s+leech)"),
    ("怪物暴击+爆伤", r"(?:怪物.*暴击|monsters\s+have.*critical)"),
    ("元素要害/时空锁链", r"(?:玩家被.*诅咒|cursed\s+with\s+(?:elemental\s+weakness|temporal\s+chains|enfeeble))"),
    ("燃烧/感电地面", r"(?:燃烧地面|感电地面|冰缓地面|burning\s+ground|shocked\s+ground)"),
    ("怪物额外混沌伤", r"(?:获得.*额外混沌|extra\s+chaos\s+damage)"),
    ("护甲/闪避大幅降低", r"(?:玩家的护甲|玩家的闪避|less\s+armour|less\s+evasion)"),
]

_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def detect_tablet_type(text_blob: str) -> str | None:
    low = (text_blob or "").lower()
    for tkey, cfg in TABLET_TYPES.items():
        if any(k in low for k in cfg["keywords"]):
            return tkey
    if "石板" in low or "碑牌" in low or "precursor tablet" in low or "tablet" in low:
        return "irradiated"
    return None


def detect_waystone_tier(text_blob: str) -> int:
    m = re.search(r"(?:引路石阶数|換界石階級|换界石阶级|Waystone\s+Tier)\s*[:：]?\s*(\d+)", text_blob or "", re.I)
    if m:
        return int(m.group(1))
    m2 = re.search(r"引路石\s*[\(（]\s*(\d+)\s*阶\s*[\)）]", text_blob or "")
    if m2:
        return int(m2.group(1))
    m3 = re.search(r"Waystone\s*\(Tier\s*(\d+)\)", text_blob or "", re.I)
    if m3:
        return int(m3.group(1))
    return 0


def _roman_tier(t: int) -> str:
    table = {
        1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII",
        9: "IX", 10: "X", 11: "XI", 12: "XII", 13: "XIII", 14: "XIV", 15: "XV", 16: "XVI",
    }
    return table.get(int(t or 0), f"T{t}" if t else "图")


def _fmt_price_label(ex_val: float, d2e: float, d2c: float) -> tuple[str, float]:
    """智能格式化为游戏内最直观的短价签：1D / 1.9D / 25C / 5E / 1C。"""
    ex = max(0.0, float(ex_val or 0.0))
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe  # 通常 ~3E = 1C
    div_val = ex / d2e_safe

    if div_val >= 0.95:
        lbl = f"{div_val:.1f}D" if abs(div_val - round(div_val)) >= 0.08 else f"{int(round(div_val))}D"
        return lbl, round(div_val, 3)
    if ex >= e_per_c * 2.0 and ex >= 6.0:
        c_val = max(1, int(round(ex / e_per_c)))
        # 与市场习惯对齐：低于 6E 常用 E 标价，高于 ~6E/高阶引路石常用 C 标价
        return f"{c_val}C", round(div_val, 3)
    if ex >= 1.0:
        return f"{int(round(ex))}E", round(div_val, 3)
    return "—", 0.0


def _extract_first_num(line: str, default: float = 1.0) -> float:
    m = _NUM_RE.search(line or "")
    return float(m.group(1)) if m else default


def appraise_tablet_or_waystone(
    raw_text: str = "",
    *,
    item_obj: dict[str, Any] | None = None,
    d2e: float = 180.0,
    d2c: float = 60.0,
) -> dict[str, Any]:
    """精准解析与估价单件 PoE2 1.0 碑牌（石板）或引路石，返回透明网格价签 + 核心词缀 + 做装建议。"""
    if item_obj and not raw_text:
        # 兼容官方 get-items 返回的 JSON 结构
        name = str(item_obj.get("name") or "").strip()
        tline = str(item_obj.get("typeLine") or item_obj.get("baseType") or "").strip()
        props = []
        for pr in (item_obj.get("properties") or []):
            pn = str(pr.get("name") or "")
            vals = [str(v[0]) for v in (pr.get("values") or []) if isinstance(v, list) and v]
            if pn:
                props.append(f"{pn}: {' '.join(vals)}" if vals else pn)
        imps = [str(x) for x in (item_obj.get("implicitMods") or [])]
        exps = [str(x) for x in (item_obj.get("explicitMods") or [])]
        ench = [str(x) for x in (item_obj.get("enchantMods") or [])]
        corrupted = bool(item_obj.get("corrupted"))
        ilvl = int(item_obj.get("ilvl") or 0)
        rarity_id = int(item_obj.get("frameType") or 0)
        rarity_zh = {0: "普通", 1: "魔法", 2: "稀有", 3: "传奇", 5: "通货"}.get(rarity_id, "稀有")
        blob = "\n".join([name, tline] + props + imps + ench + exps)
        all_mods = imps + ench + exps
    else:
        blob = (raw_text or "").replace("\r\n", "\n").strip()
        lines = [ln.strip() for ln in blob.splitlines() if ln.strip()]
        tline = ""
        name = ""
        rarity_zh = "稀有"
        ilvl = 0
        corrupted = ("已腐化" in blob) or ("Corrupted" in blob)
        all_mods = []
        for ln in lines:
            low = ln.lower()
            if low.startswith(("稀 有 度:", "稀有度:", "rarity:")):
                rv = re.split(r"[:：]", ln, 1)[1].strip().lower()
                if "魔" in rv or "magic" in rv:
                    rarity_zh = "魔法"
                elif "普" in rv or "normal" in rv:
                    rarity_zh = "普通"
                elif "传" in rv or "unique" in rv:
                    rarity_zh = "传奇"
                else:
                    rarity_zh = "稀有"
            elif low.startswith(("物品等级:", "item level:")):
                ilvl = int(_extract_first_num(ln, 0))
            elif not ln.startswith(("-", "{", "物品类别", "Item Class", "需求", "Requirements")):
                if not name:
                    name = ln
                elif not tline and len(ln) <= 36 and not re.search(r"[:：\d%+]", ln):
                    tline = ln
                else:
                    all_mods.append(ln)
        if not tline:
            tline = name

    scale = max(0.5, float(d2e or 180.0) / 180.0)
    t_key = detect_tablet_type(f"{name}\n{tline}\n{blob}")
    ws_tier = detect_waystone_tier(blob)

    # ==================== 分支 A：先驱碑牌（石板） ====================
    if t_key:
        tcfg = TABLET_TYPES[t_key]
        # 提取剩余使用次数（PoE2 0.3+/1.0 碑牌默认 10~18 次，次数直接决定价值乘数）
        uses = 10
        m_uses = re.search(r"(?:剩余次数|Uses\s+Remaining|(\d+)\s+Maps?\s+in\s+Range)\s*[:：]?\s*(\d+)?", blob, re.I)
        if m_uses:
            u_str = m_uses.group(2) or m_uses.group(1) or "10"
            uses = max(1, min(30, int(u_str)))

        ex_val = float(tcfg["base_ex"]) * scale
        highlights: list[str] = [f"剩余 {uses} 次"]
        quant_val = 0.0
        rare_mon_val = 0.0
        spec_hits = 0
        gold_mod_count = 0

        for ln in all_mods:
            low_ln = ln.lower()
            val = _extract_first_num(ln, 1.0)
            matched_spec = False
            for label, pat, weight, tag_note in tcfg["core_mods"]:
                if re.search(pat, low_ln, re.I):
                    bonus = max(4.0, val * weight) * scale
                    ex_val += bonus
                    highlights.append(f"{label} +{int(val) if val.is_integer() else val}")
                    spec_hits += 1
                    gold_mod_count += 1
                    matched_spec = True
                    break
            if matched_spec:
                continue
            for mkey, pat, w_per_unit, label in UNIVERSAL_TABLET_MODS:
                if re.search(pat, low_ln, re.I):
                    if mkey == "quant":
                        quant_val = max(quant_val, val)
                        # PoE2 1.0 物品数量% 呈非线性暴涨（6% 起飞，8%–10% 直接值神圣！）
                        q_ex = (val ** 1.65) * 3.8 * scale
                        ex_val += q_ex
                        highlights.insert(0, f"物品数量 +{int(val)}%")
                        gold_mod_count += 1
                    elif mkey == "rare_mon":
                        rare_mon_val = max(rare_mon_val, val)
                        ex_val += val * w_per_unit * scale
                        highlights.append(f"稀有怪物 +{int(val)}%")
                        if val >= 18:
                            gold_mod_count += 1
                    else:
                        ex_val += val * w_per_unit * scale
                        if mkey in ("iir", "pack_size", "waystone_qty", "essence", "strongbox"):
                            highlights.append(f"{label} +{int(val)}%")
                    break

        # 双金词协同溢价（例如 Quant + 稀有怪 / Quant + 额外裂隙 = 价格翻倍！）
        if quant_val >= 6 and (rare_mon_val >= 18 or spec_hits >= 1):
            ex_val *= 1.85
        elif gold_mod_count >= 2:
            ex_val *= 1.45

        # 剩余使用次数乘数（15 次以上溢价明显，低于 6 次折价）
        uses_mult = max(0.45, min(1.55, uses / 11.0))
        ex_val = round(ex_val * uses_mult, 1)
        price_label, price_div = _fmt_price_label(ex_val, d2e, d2c)

        if price_div >= 0.45:
            action_tag = "爆"
            advice = f"极品神牌（预估 {price_label}）！核心词条已成，建议直接上架市集或留作满油 T16 核心，切忌乱瓦！"
        elif ex_val >= 12.0 * scale:
            action_tag = "卖"
            advice = tcfg["craft_tip"]
        elif rarity_zh == "普通" or len(all_mods) <= 1:
            action_tag = "洗"
            advice = "胚子词缀未满：若剩余次数 ≥12 可上蜕变+增幅赌「物品数量% / 稀有怪%」；低次数直接 3 合 1 重铸。"
        else:
            action_tag = "卖" if ex_val >= 5.0 * scale else "洗"
            advice = "普通过渡碑牌：可直接 3–8E 快速出货，或凑 3 块废牌进重铸台 3 合 1 洗新胚子。"

        return {
            "ok": True,
            "kind": "tablet",
            "tablet_type": t_key,
            "title_cn": f"{tcfg['name_cn']} ({uses}次)",
            "base_cn": tcfg["name_cn"],
            "short_badge": tcfg["short"],
            "tier": uses,
            "uses": uses,
            "rarity": rarity_zh,
            "corrupted": corrupted,
            "price_ex": ex_val,
            "price_div": price_div,
            "price_label": price_label,
            "buyout_value": str(round(price_div, 2) if price_div >= 0.95 else int(round(ex_val))),
            "buyout_currency": "divine" if price_div >= 0.95 else ("chaos" if price_label.endswith("C") else "exalted"),
            "buyout_num": re.sub(r"[^0-9.]", "", price_label) or "1",
            "action_tag": action_tag,
            "is_jackpot": price_div >= 0.45,
            "highlight_tags": highlights[:5],
            "hazards": [],
            "mods": all_mods[:8],
            "craft_advice": advice,
            "per_map_cost_ex": round(ex_val / max(1, uses), 2),
        }

    # ==================== 分支 B：引路石（Waystone T1–T16） ====================
    if ws_tier > 0 or "引路石" in blob or "waystone" in blob.lower():
        tier = ws_tier or 15
        drop_pct = 0.0
        iir_pct = 0.0
        pack_pct = 0.0
        quant_pct = 0.0
        deli_pct = 0.0
        hazards: list[str] = []

        m_drop = re.search(r"(?:引路石掉落几率|Waystone\s+Drop\s+Chance)\s*[:：]?\s*\+?(\d+)%", blob, re.I)
        if m_drop:
            drop_pct = float(m_drop.group(1))
        for ln in all_mods:
            low_ln = ln.lower()
            val = _extract_first_num(ln, 0.0)
            if re.search(r"(?:物品稀有度|item\s+rarity|rarity\s+of\s+items)", low_ln):
                iir_pct += val
            elif re.search(r"(?:怪物群|pack\s+size)", low_ln):
                pack_pct += val
            elif re.search(r"(?:物品数量|item\s+quantity|quantity\s+of\s+items)", low_ln):
                quant_pct += val
            elif re.search(r"(?:亢奋|delirious)", low_ln):
                deli_pct = max(deli_pct, val)
            for h_name, h_pat in WAYSTONE_HAZARDS:
                if re.search(h_pat, low_ln, re.I) and h_name not in hazards:
                    hazards.append(h_name)

        # 效能评分（对齐玩家常见「引路石掉率 + 稀有度 + 怪群 + 数量」综合打分）
        eff_score = int(round(iir_pct * 0.55 + pack_pct * 1.4 + quant_pct * 2.5 + deli_pct * 0.6))

        # 基于阶位与词缀强度计算 1.0 实时估价（单位：E）
        tier_base_ex = {
            16: 22.0, 15: 3.5, 14: 2.0, 13: 1.5, 12: 1.0,
        }.get(tier, 0.8 if tier >= 10 else 0.3)
        ex_val = tier_base_ex * scale
        if tier >= 15:
            if iir_pct >= 90:
                ex_val += (iir_pct - 60) * 0.45 * scale
            elif iir_pct >= 50:
                ex_val += 4.0 * scale
            if quant_pct >= 10:
                ex_val += quant_pct * 2.8 * scale
            if pack_pct >= 25:
                ex_val += (pack_pct - 15) * 0.6 * scale
            if deli_pct >= 40:
                ex_val += deli_pct * 0.55 * scale
            # 极品三高（高稀 + 高量 + 高怪群 / 高涂油 T16）直冲神圣价！
            if (tier == 16 and (iir_pct >= 100 or quant_pct >= 15 or deli_pct >= 60)) or (iir_pct >= 130 and pack_pct >= 30 and not hazards):
                ex_val = max(ex_val, d2e * 1.0)
            if len(hazards) >= 2:
                ex_val *= 0.65

        ex_val = round(ex_val, 1)
        price_label, price_div = _fmt_price_label(ex_val, d2e, d2c)
        if price_div >= 0.45:
            action_tag = "爆"
        elif ex_val >= 2.5 * scale:
            action_tag = "卖"
        else:
            action_tag = "留"

        hl: list[str] = [f"T{tier}"]
        if drop_pct > 0:
            hl.append(f"引路石掉率 +{int(drop_pct)}%")
        if iir_pct > 0:
            hl.append(f"稀有度 +{int(iir_pct)}%")
        if quant_pct > 0:
            hl.append(f"数量 +{int(quant_pct)}%")
        if pack_pct > 0:
            hl.append(f"怪群 +{int(pack_pct)}%")
        if deli_pct > 0:
            hl.append(f"惊悸涂油 {int(deli_pct)}%")
        if eff_score > 0:
            hl.append(f"效能 {eff_score}")

        advice = (
            f"极品 T{tier} 暴富图（预估 {price_label}），建议配满油裂隙/仪式碑牌自刷或高价挂市集！"
            if price_div >= 0.45
            else (
                f"注意含高危词缀（{'、'.join(hazards[:2])}），非免疫 BD 建议降价出售或换图！"
                if hazards
                else f"T{tier} 标准打金图（效能 {eff_score}），可按 {price_label} 批量上架或留作日常速刷。"
            )
        )

        return {
            "ok": True,
            "kind": "waystone",
            "title_cn": f"引路石 T{tier}" + (" (腐化)" if corrupted else ""),
            "base_cn": f"引路石（{tier} 阶）",
            "short_badge": _roman_tier(tier),
            "tier": tier,
            "rarity": rarity_zh,
            "corrupted": corrupted,
            "price_ex": ex_val,
            "price_div": price_div,
            "price_label": price_label,
            "buyout_value": str(round(price_div, 2) if price_div >= 0.95 else int(round(ex_val))),
            "buyout_currency": "divine" if price_div >= 0.95 else ("chaos" if price_label.endswith("C") else "exalted"),
            "buyout_num": re.sub(r"[^0-9.]", "", price_label) or "1",
            "action_tag": action_tag,
            "is_jackpot": price_div >= 0.45,
            "highlight_tags": hl[:5],
            "hazards": hazards,
            "mods": all_mods[:8],
            "waystone_metrics": {
                "tier": tier,
                "drop_pct": int(drop_pct),
                "iir_pct": int(iir_pct),
                "pack_pct": int(pack_pct),
                "quant_pct": int(quant_pct),
                "deli_pct": int(deli_pct),
                "eff_score": eff_score,
            },
            "craft_advice": advice,
            "per_map_cost_ex": ex_val,
        }

    return {"ok": False, "kind": "other", "error": "该物品不是碑牌（石板）或引路石"}


def get_tablet_crafting_guide() -> dict[str, Any]:
    """返回 PoE2 1.0 完整碑牌（先驱石板）做装流程与 8 大石板溢价词缀速查表。"""
    return {
        "title": "PoE2 1.0 先驱碑牌（石板）做装与高价筛选铁律",
        "steps": [
            {
                "step": "1",
                "title": "挑高次数胚子（决定上限）",
                "detail": "优先留【剩余使用次数 ≥ 12 次】的裂隙、驱灵仪式、能量辐照、惊悸迷雾、霸主石板；低次数（≤8 次）白/废牌不浪费通货，直接攒 3 块进重铸台 3 合 1 刷新次数！",
            },
            {
                "step": "2",
                "title": "蜕变 + 增幅赌 T1 核心金词",
                "detail": "白石板先点蜕变石 → 增幅石看蓝装 2 词。核心只认 4 类词：① 物品数量提高 (Quant ≥6% 为 T0！)；② 稀有怪物数量提高 (≥20%)；③ 专属核心机制词（额外裂隙 / 预兆几率 / 免费重骰 / 探险日志 / 首领数量）；④ 物品稀有度 / 怪群规模。",
            },
            {
                "step": "3",
                "title": "富豪升黄 + 崇高补满 4 词",
                "detail": "蓝装命中【物品数量%】或任意 T0 机制词 → 直接点富豪石升金！若金装出现「数量 + 稀有怪 / 机制词」双核心，务必点崇高石补满 4 词，价格直接从几十 E 跃升至 1D–4D！",
            },
            {
                "step": "4",
                "title": "止损与 3 合 1 零成本循环",
                "detail": "不要对着双废词石板硬砸混沌石！ PoE2 1.0 废碑牌最省钱的处理方式是「3 块同类石板进重铸台 3 合 1」换 1 块全新未鉴定石板，等同免费无限重 roll！",
            },
            {
                "step": "5",
                "title": "瓦尔腐化决策（防毁神牌）",
                "detail": "单核心 15–30E 过渡牌可瓦赌超上限数值或额外次数；已经成型 0.8D+ 的双 T1 数量神牌切勿乱瓦，直接挂异步市集或留给满油 T16 刷图收益最高！",
            },
        ],
        "tablets": [
            {
                "key": k,
                "name_cn": v["name_cn"],
                "short": v["short"],
                "craft_tip": v["craft_tip"],
                "top_mods": [m[0] for m in v["core_mods"]] + ["物品数量%", "稀有怪物数量%"],
            }
            for k, v in TABLET_TYPES.items()
        ],
    }


def _default_inventory_rect(screen_w: int = 1920, screen_h: int = 1080) -> list[int]:
    """按 PoE2 标准 16:9 界面比例估算右下角 12×5 背包格子默认屏幕矩形 [x, y, w, h]（可在 UI 一键精准校准）。"""
    sw = max(1024, int(screen_w or 1920))
    sh = max(720, int(screen_h or 1080))
    # PoE2 1080p 标准 12×5 背包区域约为 x=1272, y=588, w=632, h=264（随高度等比缩放）
    scale = sh / 1080.0
    w = int(round(632 * scale))
    h = int(round(264 * scale))
    x = int(round(sw - 16 * scale - w))
    y = int(round(588 * scale))
    return [x, y, w, h]


class BagValuationManager:
    """12×5 背包批量估价状态机 + 官方背包 API 拉取 + F2 合规逐件上架队列。"""

    COLS = 12
    ROWS = 5

    def __init__(self, cfg: Any):
        self.cfg = cfg
        self.cells: dict[str, dict[str, Any]] = {}  # "col,row" -> cell_data
        self.scan_mode_active: bool = False
        self.list_queue: list[str] = []  # ordered cell keys
        self.list_cursor: int = -1
        self.last_source: str = ""
        self.last_updated: str = ""

    def get_rect(self, screen_w: int = 1920, screen_h: int = 1080) -> list[int]:
        saved = self.cfg.get("bag_grid_rect")
        if isinstance(saved, list) and len(saved) == 4 and all(isinstance(v, (int, float)) for v in saved) and saved[2] >= 240 and saved[3] >= 100:
            return [int(v) for v in saved]
        return _default_inventory_rect(screen_w, screen_h)

    def set_rect(self, rect: list[int]) -> list[int]:
        clean = [int(rect[0]), int(rect[1]), max(240, int(rect[2])), max(100, int(rect[3]))]
        self.cfg.update({"bag_grid_rect": clean})
        return clean

    def clear(self) -> dict[str, Any]:
        self.cells.clear()
        self.list_queue = []
        self.list_cursor = -1
        self.last_updated = time.strftime("%H:%M:%S")
        return self.get_snapshot()

    def _rebuild_queue(self) -> None:
        sellable = [
            (k, v)
            for k, v in self.cells.items()
            if v.get("action_tag") in ("爆", "卖") and float(v.get("price_ex") or 0) > 0
        ]
        # 优先按价值从高到低上架，先把 1D+ 出货极品挂上去！
        sellable.sort(key=lambda kv: (-float(kv[1].get("price_ex") or 0), kv[1].get("row", 0), kv[1].get("col", 0)))
        self.list_queue = [k for k, _ in sellable]
        if self.list_cursor >= len(self.list_queue):
            self.list_cursor = -1

    def put_cell(self, col: int, row: int, appraisal: dict[str, Any]) -> dict[str, Any]:
        c = max(0, min(self.COLS - 1, int(col)))
        r = max(0, min(self.ROWS - 1, int(row)))
        key = f"{c},{r}"
        entry = dict(appraisal)
        entry["col"] = c
        entry["row"] = r
        entry["key"] = key
        self.cells[key] = entry
        self.last_updated = time.strftime("%H:%M:%S")
        self._rebuild_queue()
        return entry

    def ingest_clipboard_at_cursor(
        self,
        raw_text: str,
        cursor_x: int,
        cursor_y: int,
        *,
        d2e: float = 180.0,
        d2c: float = 60.0,
        screen_w: int = 1920,
        screen_h: int = 1080,
    ) -> dict[str, Any]:
        """根据当前鼠标屏幕坐标自动映射到 12×5 对应格子并贴价签（兼容碑牌/引路石）。"""
        res = appraise_tablet_or_waystone(raw_text, d2e=d2e, d2c=d2c)
        if not res.get("ok"):
            return res
        rx, ry, rw, rh = self.get_rect(screen_w, screen_h)
        if rx <= cursor_x <= (rx + rw) and ry <= cursor_y <= (ry + rh):
            col = int((cursor_x - rx) / max(1.0, rw / self.COLS))
            row = int((cursor_y - ry) / max(1.0, rh / self.ROWS))
        else:
            # 鼠标不在校准框内时，顺次放入下一个空格
            col, row = 0, 0
            for rr in range(self.ROWS):
                found_empty = False
                for cc in range(self.COLS):
                    if f"{cc},{rr}" not in self.cells:
                        col, row = cc, rr
                        found_empty = True
                        break
                if found_empty:
                    break
        entry = self.put_cell(col, row, res)
        self.last_source = "游戏内扫包贴标"
        return {"ok": True, "cell": entry, "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c)}

    def fetch_official_inventory(
        self,
        *,
        realm: str,
        cookie: str,
        account_name: str = "",
        character_name: str = "",
        d2e: float = 180.0,
        d2c: float = 60.0,
    ) -> dict[str, Any]:
        """通过官方 character-window API（零内存读取、100% 合规）一次性拉取角色 12×5 背包全部碑牌/引路石并批量估价。"""
        ck = (cookie or "").strip()
        if not ck:
            return {"ok": False, "error": "请先在「双服·热键」设置中填写本机 POESESSID，或使用「游戏内扫包模式」悬停 Ctrl+C 逐格贴价。"}
        host = "https://poe.game.qq.com" if realm == "cn" else "https://www.pathofexile.com"
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PoE2Lab/2.0",
            "Cookie": f"POESESSID={ck}",
            "Accept": "application/json",
        }
        acct = (account_name or "").strip()
        char = (character_name or "").strip()
        try:
            if not acct:
                req_p = urllib.request.Request(f"{host}/api/profile", headers=hdrs)
                with urllib.request.urlopen(req_p, timeout=10) as r:
                    prof = json.loads(r.read().decode("utf-8", "replace"))
                    acct = str(prof.get("name") or "").strip()
            if not char:
                req_c = urllib.request.Request(f"{host}/character-window/get-characters?realm=poe2", headers=hdrs)
                with urllib.request.urlopen(req_c, timeout=10) as r:
                    chars = json.loads(r.read().decode("utf-8", "replace"))
                if isinstance(chars, list) and chars:
                    # 优先选当前赛季最高级角色
                    chars.sort(key=lambda c: (-int(c.get("lastLoginTime") or 0), -int(c.get("level") or 0)))
                    char = str(chars[0].get("name") or "").strip()
            if not acct or not char:
                return {"ok": False, "error": "未能自动获取到 PoE2 角色名，请在「双服·热键」页填好账号名或使用「游戏内扫包模式」。"}

            url_it = (
                f"{host}/character-window/get-items?realm=poe2"
                f"&accountName={urllib.parse.quote(acct)}&character={urllib.parse.quote(char)}"
            )
            req_i = urllib.request.Request(url_it, headers=hdrs)
            with urllib.request.urlopen(req_i, timeout=12) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))

            raw_items = [
                it for it in (data.get("items") or [])
                if str(it.get("inventoryId") or "") == "MainInventory"
            ]
            self.cells.clear()
            priced_cnt = 0
            for it in raw_items:
                gx = int(it.get("x") or 0)
                gy = int(it.get("y") or 0)
                app = appraise_tablet_or_waystone(item_obj=it, d2e=d2e, d2c=d2c)
                if app.get("ok"):
                    self.put_cell(gx, gy, app)
                    priced_cnt += 1
            self.last_source = f"官盘背包同步 ({char})"
            self.last_updated = time.strftime("%H:%M:%S")
            if priced_cnt == 0:
                return {
                    "ok": True,
                    "empty_notice": f"已读取角色「{char}」背包（共 {len(raw_items)} 件物品），其中暂未检测到碑牌或引路石；若角色名不符请在设置修改，或直接在游戏内按 Ctrl+C 扫包。",
                    "character": char,
                    "account": acct,
                    "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c),
                }
            return {
                "ok": True,
                "character": char,
                "account": acct,
                "priced_count": priced_cnt,
                "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c),
            }
        except Exception as exc:
            return {"ok": False, "error": f"拉取官方背包失败：{str(exc)[:120]}（可直接开启「游戏内扫包模式」零依赖使用）"}

    def load_demo_bag(self, d2e: float = 180.0, d2c: float = 60.0) -> dict[str, Any]:
        """载入 60 格 1.0 引路石 + 裂隙/仪式碑牌高颜值演示背包，直观体验 12×5 透明贴价与 F2 上架。"""
        self.cells.clear()
        samples = [
            "引路石（15 阶）\n稀 有 度: 稀有\n引路石掉落几率: +85%\n物品稀有度提高 145%\n怪物群规模提高 34%\n物品数量提高 16%",
            "裂隙石板\n稀 有 度: 稀有\n为一张地图增加异界裂隙\n剩余次数：16\n物品数量提高 9%\n地图内稀有怪物数量提高 28%\n地图有 32% 的几率包含一个额外的裂隙",
            "驱灵仪式石板\n稀 有 度: 稀有\n为一张地图增加驱灵祭坛\n剩余次数：14\n物品数量提高 8%\n地图中的预兆出现几率提高 45%\n重骰祭坛费用降低 25%",
            "引路石（15 阶）\n稀 有 度: 稀有\n引路石掉落几率: +72%\n物品稀有度提高 82%\n怪物群规模提高 18%",
            "引路石（15 阶）\n稀 有 度: 稀有\n引路石掉落几率: +55%\n物品稀有度提高 42%",
            "霸主石板\n稀 有 度: 稀有\n强化一张地图中的地图首领\n剩余次数：15\n地图首领掉落的物品数量提高 24%\n物品数量提高 7%",
            "引路石（15 阶）\n稀 有 度: 稀有\n引路石掉落几率: +65%\n物品稀有度提高 58%\n怪物群规模提高 20%",
            "惊悸迷雾石板\n稀 有 度: 稀有\n为一张地图增加惊悸迷雾之镜\n剩余次数：12\n地图中的惊悸迷雾生成的破溃之镜碎片提高 32%",
            "先祖秘藏石板\n稀 有 度: 稀有\n为一张地图增加卡古兰先祖秘藏\n剩余次数：13\n地图内怪物掉落的先祖秘藏神器数量提高 26%",
            "引路石（15 阶）\n稀 有 度: 稀有\n引路石掉落几率: +40%\n物品稀有度提高 30%",
        ]
        # 填充 60 格（左下角放 1 件 1.9D 出货极品，其余为多样化碑牌 + T15 引路石）
        idx = 0
        for r in range(self.ROWS):
            for c in range(self.COLS):
                if r == 4 and c == 0:
                    raw = samples[1]  # 极品裂隙神牌 1.9D+
                elif r == 0 and c == 6:
                    raw = samples[2]  # 极品仪式神牌
                elif r == 2 and c == 8:
                    raw = samples[5]  # 霸主神牌
                elif r == 3 and c == 10:
                    continue  # 留 1 个未定价空格展示「? 1」效果
                else:
                    raw = samples[3 + (idx % 7)]
                app = appraise_tablet_or_waystone(raw, d2e=d2e, d2c=d2c)
                if app.get("ok"):
                    self.put_cell(c, r, app)
                idx += 1
        self.last_source = "1.0 引路石 + 碑牌整包演示"
        self.last_updated = time.strftime("%H:%M:%S")
        return self.get_snapshot(d2e=d2e, d2c=d2c)

    def step_list_next(self) -> dict[str, Any]:
        """F2 合规逐件上架步进：高亮下一件待卖格子 + 返回应复制的推荐标价（一次按键一次辅助，绝不自动移动鼠标）。"""
        self._rebuild_queue()
        if not self.list_queue:
            return {"ok": False, "error": "当前背包暂无待上架的已定价碑牌/引路石，请先扫包或载入演示！"}
        self.list_cursor = (self.list_cursor + 1) % len(self.list_queue)
        key = self.list_queue[self.list_cursor]
        cell = self.cells.get(key) or {}
        pos_str = f"第 {int(cell.get('row', 0)) + 1} 行 · 第 {int(cell.get('col', 0)) + 1} 列"
        price_lbl = cell.get("price_label") or "—"
        buyout_num = cell.get("buyout_num") or "1"
        return {
            "ok": True,
            "index": self.list_cursor + 1,
            "total": len(self.list_queue),
            "key": key,
            "cell": cell,
            "clipboard_text": buyout_num,
            "message": f"第 {self.list_cursor + 1}/{len(self.list_queue)} 件（{pos_str}）· {cell.get('title_cn')} · 定价 {price_lbl}（数字 {buyout_num} 已复制，放入商人按 Ctrl+V 填价，再按 F2 下一件）",
        }

    def get_snapshot(self, d2e: float = 180.0, d2c: float = 60.0) -> dict[str, Any]:
        d2e_safe = max(20.0, float(d2e or 180.0))
        items = list(self.cells.values())
        total_ex = round(sum(float(x.get("price_ex") or 0) for x in items), 1)
        total_div = round(total_ex / d2e_safe, 2)
        sell_items = [x for x in items if x.get("action_tag") in ("爆", "卖")]
        sell_div = round(sum(float(x.get("price_ex") or 0) for x in sell_items) / d2e_safe, 2)
        jackpots = sorted([x for x in items if x.get("is_jackpot")], key=lambda x: -float(x.get("price_ex") or 0))
        tablet_cnt = sum(1 for x in items if x.get("kind") == "tablet")
        ws_cnt = sum(1 for x in items if x.get("kind") == "waystone")

        active_key = ""
        if 0 <= self.list_cursor < len(self.list_queue):
            active_key = self.list_queue[self.list_cursor]

        realm = self.cfg.get("realm") or "global"
        league = (self.cfg.get("cn_league") or "瓦尔克拉斯征服者") if realm == "cn" else (self.cfg.get("global_league") or "Conquerors of Wraeclast")
        top_jp = jackpots[0] if jackpots else None
        top_jp_summary = ""
        if top_jp:
            top_jp_summary = f"出货 ×{len(jackpots)} 最高 {top_jp.get('price_label')} · {top_jp.get('title_cn')} · {' · '.join((top_jp.get('highlight_tags') or [])[:2])}"

        return {
            "total_ex": total_ex,
            "total_div": total_div,
            "priced_count": len(items),
            "unpriced_count": max(0, 60 - len(items)),
            "sell_count": len(sell_items),
            "sell_div": sell_div,
            "tablet_count": tablet_cnt,
            "waystone_count": ws_cnt,
            "jackpot_count": len(jackpots),
            "top_jackpot_summary": top_jp_summary,
            "league": league,
            "scan_mode_active": self.scan_mode_active,
            "active_list_key": active_key,
            "list_index": self.list_cursor + 1 if active_key else 0,
            "list_total": len(self.list_queue),
            "last_source": self.last_source,
            "last_updated": self.last_updated,
            "rect": self.get_rect(),
            "cells": self.cells,
        }
