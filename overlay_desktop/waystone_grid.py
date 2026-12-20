"""PoE2 国际服官方接口 · 引路石图标直显词缀数量引擎（12×5 背包 & 12×12 / 24×24 仓库页）。

严格合规定位与区服边界：
- 仅支持国际服官方接口（`https://www.pathofexile.com`，`realm == "global"`）；腾讯国服暂未开放 PoE2 仓库/背包 API，在国服模式下严禁发起任何网络请求，并明确提示「仅国际服官方接口支持」。
- 零内存读取、零客户端注入、零自动化点击宏；纯官方 Web API + 透明点击穿透 `hollow_grid.py` 渲染。
- 精确统计 PoE2 引路石显性词缀数：优先使用 `item["extended"]["mods"]["explicit"]` 精确计算真实词缀条数（自动规避 PoE2 复合双行词缀被误算为 2 条），缺失时自动回退至 `explicitMods` 去重 + 已知双行复合词缀归并算法，同时提取前后缀数、腐化、亢奋%、掉率%、剩余复活数与致命高危词缀。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

try:
    from tablet_engine import GRID_MODES, is_poe2_character
except Exception:
    GRID_MODES = {
        "bag": (12, 5, "背包 12×5"),
        "stash12": (12, 12, "仓库 12×12"),
        "stash24": (24, 24, "大仓 24×24"),
    }

    def is_poe2_character(ch: dict[str, Any]) -> bool:
        if not isinstance(ch, dict):
            return False
        realm = str(ch.get("realm") or "").strip().lower()
        return (not realm) or realm == "poe2"


GLOBAL_HOST = "https://www.pathofexile.com"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PoE2Lab/2.10"
CN_UNSUPPORTED_MSG = "引路石仓库词缀数直显仅支持国际服官方接口（腾讯国服暂未开放 PoE2 仓库/背包 API）"

WAYSTONE_GRID_LABELS: dict[str, tuple[int, int, str]] = {
    "bag": (12, 5, "引路石背包 12×5"),
    "stash12": (12, 12, "引路石仓库 12×12"),
    "stash24": (24, 24, "引路石大仓 24×24"),
}

# PoE2 致命/高危地图词缀检测表（中英双语匹配，保护玩家避免误入废图暴毙）
WAYSTONE_LETHAL_HAZARDS: list[tuple[str, str]] = [
    ("无法回复", r"(?:cannot\s+regenerate|无法回复|无法再生|無法回復)"),
    ("回复总降", r"(?:less\s+recovery\s+rate|回复速度总降|回復速度總降)"),
    ("降最大抗性", r"(?:minus\s+\d+%.*maximum.*resistance|-\d+%\s+maximum\s+(?:player\s+)?resistance|maximum\s+(?:player\s+)?resistances?\s+(?:are\s+)?reduced|最大.*抗性.*(?:-|降低)|抗性上限.*(?:-|降低)|抗性上限)"),
    ("元素穿透", r"(?:monsters?\s+penetrate|damage\s+penetrates.*resistance|穿透.*元素抗性|抗性穿透)"),
    ("暴击爆伤", r"(?:monsters?\s+have.*critical\s+(?:hit|strike)|monster\s+critical\s+damage|怪物.*暴击)"),
    ("元素要害", r"(?:cursed\s+with\s+elemental\s+weakness|元素要害)"),
    ("元素曝露", r"(?:inflict.*elemental\s+exposure|apply.*exposure|元素曝露|元素暴露)"),
    ("时空锁链", r"(?:cursed\s+with\s+temporal\s+chains|时空锁链|時空鎖鏈)"),
    ("元素/物理反射", r"(?:reflect.*(?:elemental|physical)|反射.*(?:元素|物理))"),
    ("危险地面", r"(?:patches\s+of\s+(?:burning|shocked|chilled|desecrated)\s+ground|(?:燃烧|感电|冰缓|亵渎|点燃)地面|(?:燃燒|感電|冰緩|褻瀆|點燃)地面)"),
    ("防御大降", r"(?:players?\s+have.*less\s+(?:armour|evasion|defences?)|护甲.*(?:降低|总降)|闪避.*(?:降低|总降))"),
    ("额外混沌伤", r"(?:extra\s+chaos\s+damage|额外混沌伤害|額外混沌傷害)"),
    ("无法偷取", r"(?:cannot\s+leech|不能偷取|无法偷取|無法偷取)"),
]

# 当 API 响应缺少 extended.mods.explicit 时，识别 PoE2 已知的「单条词缀占两行文本」复合词缀并归并
_HYBRID_LINE_PAIRS: list[tuple[str, str]] = [
    (
        r"(?:monsters?\s+have.*critical\s+(?:hit|strike)\s+chance|怪物.*暴击率)",
        r"(?:monster\s+critical\s+damage\s+(?:bonus|multiplier)|怪物.*暴击伤害)",
    ),
    (
        r"(?:increased\s+quantity\s+of\s+items\s+found|物品数量提高)",
        r"(?:increased\s+rarity\s+of\s+items\s+found|物品稀有度提高)",
    ),
    (
        r"(?:less\s+recovery\s+rate\s+of\s+life|生命回复速度总降)",
        r"(?:less\s+recovery\s+rate\s+of\s+energy\s+shield|能量护盾回复速度总降)",
    ),
    (
        r"(?:extra\s+damage\s+as\s+fire|额外火焰伤害)",
        r"(?:chance\s+to\s+ignite|ignite\s+magnitude|点燃)",
    ),
    (
        r"(?:extra\s+damage\s+as\s+cold|额外冰霜伤害)",
        r"(?:chance\s+to\s+freeze|freeze\s+buildup|chill\s+magnitude|冰冻|冰缓)",
    ),
    (
        r"(?:extra\s+damage\s+as\s+lightning|额外闪电伤害)",
        r"(?:chance\s+to\s+shock|shock\s+magnitude|感电)",
    ),
    (
        r"(?:players?\s+have.*less\s+armour|护甲.*(?:降低|总降))",
        r"(?:players?\s+have.*(?:less\s+evasion|reduced\s+block)|(?:闪避|格挡).*(?:降低|总降))",
    ),
    (
        r"(?:monsters?\s+have.*increased\s+accuracy|怪物命中)",
        r"(?:players?\s+have.*less\s+evasion|闪避.*(?:降低|总降))",
    ),
    (
        r"(?:increased\s+monster\s+attack\s+speed|怪物攻击速度)",
        r"(?:increased\s+monster\s+cast\s+speed|怪物施法速度)",
    ),
]

_FRAME_RARITY_EN = {0: "Normal", 1: "Magic", 2: "Rare", 3: "Unique"}
_FRAME_RARITY_CN = {0: "普通", 1: "魔法", 2: "稀有", 3: "传奇"}


def _normalize_realm(realm: str | None) -> str:
    return "cn" if str(realm or "").strip().lower() == "cn" else "global"


def is_global_realm_supported(realm: str | None) -> tuple[bool, str]:
    if _normalize_realm(realm) == "cn":
        return False, CN_UNSUPPORTED_MSG
    return True, ""


def _parse_int_from_text(text: str, default: int = 0) -> int:
    m = re.search(r"(-?\d+)", str(text or ""))
    return int(m.group(1)) if m else default


def _extract_property_value(props: list[Any], name_patterns: tuple[str, ...]) -> str:
    for pr in props or []:
        if not isinstance(pr, dict):
            continue
        pn = str(pr.get("name") or "").strip().lower()
        if any(pat in pn for pat in name_patterns):
            vals = pr.get("values") or []
            if isinstance(vals, list) and vals:
                first = vals[0]
                if isinstance(first, list) and first:
                    return str(first[0]).strip()
                if isinstance(first, str):
                    return first.strip()
    return ""


def _is_waystone_obj(item_obj: dict[str, Any]) -> bool:
    """严格判断官方 JSON 物品是否为 PoE2 引路石（绝不把碑牌/石板或含引路石词缀的装备误判为引路石）。"""
    if not isinstance(item_obj, dict):
        return False
    base = str(item_obj.get("baseType") or "").strip()
    tline = str(item_obj.get("typeLine") or "").strip()
    hdr_low = f"{base} {tline}".lower()

    # 先排除先驱碑牌/石板
    if any(k in hdr_low for k in ("tablet", "precursor", "碑牌", "石板")):
        return False

    if any(k in hdr_low for k in ("waystone", "引路石", "换界石", "換界石")):
        return True

    cat = item_obj.get("category")
    if isinstance(cat, str) and any(k in cat.lower() for k in ("waystone", "引路石")):
        return True
    if isinstance(cat, dict):
        cat_keys = " ".join(str(k).lower() for k in cat.keys())
        if "waystone" in cat_keys:
            return True

    tier_prop = _extract_property_value(
        item_obj.get("properties") or [],
        ("waystone tier", "引路石阶数", "换界石阶级", "換界石階級"),
    )
    return bool(tier_prop)


def _count_explicit_mods_fallback(explicit_entries: list[str]) -> int:
    """当缺少 extended.mods.explicit 时，对 explicitMods 列表进行去重 + 已知双行复合词缀归并。"""
    clean_entries: list[str] = []
    seen: set[str] = set()
    for raw in explicit_entries:
        s = str(raw or "").strip()
        if not s:
            continue
        norm = re.sub(r"\s+", " ", s.lower())
        if norm in seen:
            continue
        seen.add(norm)
        clean_entries.append(s)

    if not clean_entries:
        return 0

    # GGG API 有时把复合词缀的 2 行放在同一个元素里（用 \n 拼接）——此时天然只占 1 个元素；
    # 若 2 行被拆成了相邻或同物品的 2 个独立元素，则按已知双行复合对进行两两归并。
    used_indices: set[int] = set()
    merges = 0
    low_entries = [e.lower() for e in clean_entries]

    for pat_a, pat_b in _HYBRID_LINE_PAIRS:
        idx_a = -1
        idx_b = -1
        for i, txt in enumerate(low_entries):
            if i in used_indices or "\n" in txt:
                continue
            if idx_a < 0 and re.search(pat_a, txt, re.I):
                idx_a = i
                continue
            if idx_b < 0 and re.search(pat_b, txt, re.I):
                idx_b = i
        if idx_a >= 0 and idx_b >= 0 and idx_a != idx_b:
            used_indices.add(idx_a)
            used_indices.add(idx_b)
            merges += 1

    return max(1, len(clean_entries) - merges)


def _extract_affix_counts(item_obj: dict[str, Any]) -> tuple[int, int | None, int | None, str]:
    """提取精确显性词缀数、(前缀数, 后缀数) 与数据来源标记。

    优先级：
    1. `item_obj["extended"]["mods"]["explicit"]`（最精确：复合双行词缀也只计 1 条，并可解析 P/S 前后缀）
    2. 回退 `explicitMods`（+ `fracturedMods`/`desecratedMods`）去重与已知双行复合词缀归并
    """
    ext = item_obj.get("extended")
    ext_mods = ext.get("mods") if isinstance(ext, dict) else None
    raw_explicit_lines = [str(x) for x in (item_obj.get("explicitMods") or []) if str(x or "").strip()]
    raw_fractured_lines = [str(x) for x in (item_obj.get("fracturedMods") or []) if str(x or "").strip()]
    raw_desecrated_lines = [str(x) for x in (item_obj.get("desecratedMods") or []) if str(x or "").strip()]

    if isinstance(ext_mods, dict) and isinstance(ext_mods.get("explicit"), list):
        ext_exp = ext_mods.get("explicit") or []
        ext_frac = ext_mods.get("fractured") if isinstance(ext_mods.get("fractured"), list) else []
        ext_des = ext_mods.get("desecrated") if isinstance(ext_mods.get("desecrated"), list) else []

        # 若 extended.mods.explicit 非空，或物品本身确实无显性词缀（白图），直接信任 extended 精确计数
        if len(ext_exp) > 0 or len(ext_frac) > 0 or len(ext_des) > 0 or not (raw_explicit_lines or raw_fractured_lines or raw_desecrated_lines):
            combined_mods = list(ext_exp) + list(ext_frac) + list(ext_des)
            p_cnt = 0
            s_cnt = 0
            has_tier_meta = False
            for m in combined_mods:
                if not isinstance(m, dict):
                    continue
                t_str = str(m.get("tier") or "").strip().upper()
                m_type = str(m.get("type") or "").strip().lower()
                if t_str.startswith("P") or m_type == "prefix":
                    p_cnt += 1
                    has_tier_meta = True
                elif t_str.startswith("S") or m_type == "suffix":
                    s_cnt += 1
                    has_tier_meta = True
            return (
                len(combined_mods),
                p_cnt if has_tier_meta else None,
                s_cnt if has_tier_meta else None,
                "extended",
            )

    # 回退：使用 explicitMods (+ fractured / desecrated) 做复合词缀归并
    all_raw = raw_explicit_lines + raw_fractured_lines + raw_desecrated_lines
    cnt = _count_explicit_mods_fallback(all_raw)
    return cnt, None, None, "explicit_mods"


def analyze_waystone_item(item_obj: dict[str, Any]) -> dict[str, Any] | None:
    """精确解析单件官方 JSON 引路石，返回兼容 `hollow_grid.py` 的单元格渲染载荷；非引路石返回 None。"""
    if not _is_waystone_obj(item_obj):
        return None

    props = item_obj.get("properties") or []
    base = str(item_obj.get("baseType") or "").strip()
    tline = str(item_obj.get("typeLine") or base).strip()
    name = str(item_obj.get("name") or "").strip()

    # 1. 引路石阶位 (Tier 1-16)
    tier_str = _extract_property_value(props, ("waystone tier", "引路石阶数", "换界石阶级", "換界石階級"))
    tier = _parse_int_from_text(tier_str, 0)
    if tier <= 0:
        for txt in (tline, base, name):
            m = re.search(r"Tier\s*(\d+)", txt, re.I) or re.search(r"(\d+)\s*[阶階]", txt)
            if m:
                tier = int(m.group(1))
                break
    tier = max(1, min(16, tier if tier > 0 else 1))

    # 2. 精确词缀条数与前后缀统计
    mod_count, prefix_count, suffix_count, mod_count_source = _extract_affix_counts(item_obj)

    # 3. 腐化、亢奋%、引路石掉率%、剩余复活次数、稀有度
    corrupted = bool(item_obj.get("corrupted"))
    frame_type = int(item_obj.get("frameType") or 0)
    raw_rarity = str(item_obj.get("rarity") or "").strip()
    if raw_rarity in ("Normal", "Magic", "Rare", "Unique"):
        rarity = raw_rarity
        rarity_cn = {"Normal": "普通", "Magic": "魔法", "Rare": "稀有", "Unique": "传奇"}[raw_rarity]
    else:
        rarity = _FRAME_RARITY_EN.get(frame_type, "Rare" if mod_count >= 3 else ("Magic" if mod_count >= 1 else "Normal"))
        rarity_cn = _FRAME_RARITY_CN.get(frame_type, "稀有" if mod_count >= 3 else ("魔法" if mod_count >= 1 else "普通"))

    enchant_mods = [str(x) for x in (item_obj.get("enchantMods") or []) if str(x or "").strip()]
    implicit_mods = [str(x) for x in (item_obj.get("implicitMods") or []) if str(x or "").strip()]
    explicit_mods = [str(x) for x in (item_obj.get("explicitMods") or []) if str(x or "").strip()]
    fractured_mods = [str(x) for x in (item_obj.get("fracturedMods") or []) if str(x or "").strip()]
    desecrated_mods = [str(x) for x in (item_obj.get("desecratedMods") or []) if str(x or "").strip()]

    # 展开全部文本行用于提取数值与高危词缀
    all_lines: list[str] = []
    for entry in enchant_mods + implicit_mods + explicit_mods + fractured_mods + desecrated_mods:
        for ln in str(entry).splitlines():
            s = ln.strip()
            if s:
                all_lines.append(s)

    delirious_pct = 0
    for ln in enchant_mods + all_lines:
        m_del = re.search(r"(\d+)%\s*Delirious", ln, re.I) or re.search(r"(\d+)%\s*亢奋", ln)
        if m_del:
            delirious_pct = max(delirious_pct, int(m_del.group(1)))

    drop_prop = _extract_property_value(props, ("waystone drop chance", "引路石掉落几率", "引路石掉落機率", "換界石掉落機率"))
    waystone_drop_pct = _parse_int_from_text(drop_prop, 0)
    if waystone_drop_pct <= 0:
        for ln in all_lines:
            m_wd = re.search(r"(\d+)%\s+increased\s+Waystones?\s+found", ln, re.I) or re.search(r"引路石掉落几率.*?(\d+)%", ln)
            if m_wd:
                waystone_drop_pct = max(waystone_drop_pct, int(m_wd.group(1)))

    revives_prop = _extract_property_value(props, ("revives available", "revives", "可用复活", "剩余复活", "復活次數"))
    revives: int | None = _parse_int_from_text(revives_prop, 0) if revives_prop != "" else None

    # 4. 致命高危词缀匹配
    hazard_labels: list[str] = []
    for ln in all_lines:
        for h_label, h_pat in WAYSTONE_LETHAL_HAZARDS:
            if re.search(h_pat, ln, re.I) and h_label not in hazard_labels:
                hazard_labels.append(h_label)
    is_dangerous = len(hazard_labels) > 0

    col = int(item_obj.get("x") or 0)
    row = int(item_obj.get("y") or 0)
    key = f"{col},{row}"

    price_label = f"{mod_count}词"
    action_tag = "危" if is_dangerous else (f"{mod_count}词" if mod_count > 0 else "白")
    title = f"T{tier} · {mod_count}词" + (" (腐化)" if corrupted else "")

    summary_parts = [f"T{tier}", f"{mod_count}词"]
    if prefix_count is not None or suffix_count is not None:
        summary_parts.append(f"{prefix_count or 0}前{suffix_count or 0}后")
    if corrupted:
        summary_parts.append("腐化")
    if delirious_pct > 0:
        summary_parts.append(f"{delirious_pct}%亢奋")
    if waystone_drop_pct > 0:
        summary_parts.append(f"掉率+{waystone_drop_pct}%")
    if revives is not None:
        summary_parts.append(f"{revives}复活")
    if is_dangerous:
        summary_parts.append("高危:" + "/".join(hazard_labels[:2]))

    return {
        "ok": True,
        "kind": "waystone_mod",
        "col": col,
        "row": row,
        "key": key,
        "mod_count": mod_count,
        "mod_count_source": mod_count_source,
        "prefix_count": prefix_count,
        "suffix_count": suffix_count,
        "tier": tier,
        "corrupted": corrupted,
        "delirious_pct": delirious_pct,
        "waystone_drop_pct": waystone_drop_pct,
        "revives": revives,
        "rarity": rarity,
        "rarity_cn": rarity_cn,
        "is_dangerous": is_dangerous,
        "hazard_labels": hazard_labels,
        "title": title,
        "name": name or tline,
        "base_type": base or tline,
        "summary": " · ".join(summary_parts),
        "price_label": price_label,
        "action_tag": action_tag,
        "short_badge": f"T{tier}",
        "matched": True,
        "dimmed": False,
        "mods": all_lines[:14],
    }


def _colour_to_hex(colour: Any) -> str:
    if isinstance(colour, dict):
        r = max(0, min(255, int(colour.get("r") or 0)))
        g = max(0, min(255, int(colour.get("g") or 0)))
        b = max(0, min(255, int(colour.get("b") or 0)))
        return f"#{r:02x}{g:02x}{b:02x}"
    if isinstance(colour, str) and colour.startswith("#"):
        return colour
    return "#d8a85a"


def _http_get_json(url: str, poesessid: str, timeout: int = 12) -> tuple[bool, Any, str]:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Cookie": f"POESESSID={poesessid.strip()}",
        "Accept": "application/json",
    }
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return True, json.loads(raw), ""
    except urllib.error.HTTPError as he:
        code = int(getattr(he, "code", 0) or 0)
        if code in (401, 403):
            return False, None, f"国际服 POESESSID 失效或无权限访问（HTTP {code}），请重新从浏览器复制登录后的 POESESSID。"
        if code == 429:
            return False, None, "触发 GGG 官方接口限流（HTTP 429），请等待 15–30 秒后再重试。"
        if code == 404:
            return False, None, "未找到对应国际服账号或赛区数据（HTTP 404），请检查设置中的国际服赛区名与账号名。"
        return False, None, f"国际服官方接口返回异常（HTTP {code}）：{str(he)[:90]}"
    except Exception as exc:
        return False, None, f"连接国际服官方接口失败：{str(exc)[:110]}"


class WaystoneGridManager:
    """国际服专属引路石仓库/背包词缀数直显状态机（支持 12×5 背包、12×12 普通仓与 24×24 四倍大仓 + 零请求即时筛选）。"""

    def __init__(self, cfg: Any):
        self.cfg = cfg
        self.tabs: list[dict[str, Any]] = []
        self.selected_tab_index: int = -1  # -1 = 当前角色背包 12×5; >=0 = 仓库页索引
        self.selected_tab_name: str = "当前角色背包 (12×5)"
        self.grid_mode: str = "stash12"  # "bag" | "stash12" | "stash24"
        self.all_cells: dict[str, dict[str, Any]] = {}
        self.min_mods: int = int(cfg.get("ws_min_mods") or 0) if cfg else 0
        self.safe_only: bool = bool(cfg.get("ws_safe_only", False)) if cfg else False
        self.corrupted_only: bool = bool(cfg.get("ws_corrupted_only", False)) if cfg else False
        self.is_demo: bool = False
        self.account_name: str = str(cfg.get("account_name_global") or "").strip() if cfg else ""
        self.character_name: str = str(cfg.get("bag_character_name") or "").strip() if cfg else ""
        self.league: str = str(cfg.get("global_league") or "Conquerors of Wraeclast").strip() if cfg else "Conquerors of Wraeclast"
        self.last_updated: str = ""
        self.status_hint: str = "国际服官方接口就绪：点击「拉取仓库页」选择你的引路石仓库页，一键直显 8词/9词 数量！"

    @property
    def cols(self) -> int:
        return WAYSTONE_GRID_LABELS.get(self.grid_mode, WAYSTONE_GRID_LABELS["stash12"])[0]

    @property
    def rows(self) -> int:
        return WAYSTONE_GRID_LABELS.get(self.grid_mode, WAYSTONE_GRID_LABELS["stash12"])[1]

    @property
    def mode_label(self) -> str:
        return WAYSTONE_GRID_LABELS.get(self.grid_mode, WAYSTONE_GRID_LABELS["stash12"])[2]

    @property
    def total_slots(self) -> int:
        return self.cols * self.rows

    def _active_realm(self) -> str:
        return _normalize_realm(self.cfg.get("realm") if self.cfg else "global")

    def _resolve_global_account(self, poesessid: str, account_name: str = "") -> tuple[bool, str, str]:
        acct = (account_name or "").strip()
        if acct:
            return True, acct, ""
        # 1) 优先官方 /api/profile
        ok, data, err = _http_get_json(f"{GLOBAL_HOST}/api/profile", poesessid, timeout=10)
        if ok and isinstance(data, dict):
            nm = str(data.get("name") or "").strip()
            if nm:
                return True, nm, ""
        # 2) 回退 /character-window/get-account-name
        ok2, data2, err2 = _http_get_json(f"{GLOBAL_HOST}/character-window/get-account-name", poesessid, timeout=10)
        if ok2 and isinstance(data2, dict):
            nm2 = str(data2.get("accountName") or "").strip()
            if nm2:
                return True, nm2, ""
        return False, "", err or err2 or "无法自动获取国际服账号名，请在设置中填写国际服账号名（如 Exile#1234）与有效的 POESESSID。"

    def list_stash_tabs(
        self,
        poesessid: str,
        league: str,
        account_name: str = "",
        *,
        realm: str | None = None,
    ) -> dict[str, Any]:
        """仅国际服：拉取官方 PoE2 仓库页列表并自动识别 12×12 普通仓与 24×24 四倍大仓。"""
        eff_realm = _normalize_realm(realm if realm is not None else self._active_realm())
        supported, guard_err = is_global_realm_supported(eff_realm)
        if not supported:
            self.status_hint = guard_err
            return {"ok": False, "cn_unsupported": True, "error": guard_err, "tabs": [], "snapshot": self.get_snapshot()}

        ck = (poesessid or "").strip()
        if not ck:
            err = "请先在「双服·热键 → 国际服配置」填入本机国际服 POESESSID（仅存本机，用于拉取个人仓库页）。"
            self.status_hint = err
            return {"ok": False, "needs_cookie": True, "error": err, "tabs": [], "snapshot": self.get_snapshot()}

        lg = (league or self.league or "Standard").strip()
        ok_acc, acct, err_acc = self._resolve_global_account(ck, account_name)
        if not ok_acc:
            self.status_hint = err_acc
            return {"ok": False, "error": err_acc, "tabs": [], "snapshot": self.get_snapshot()}

        url = (
            f"{GLOBAL_HOST}/character-window/get-stash-items?realm=poe2"
            f"&league={urllib.parse.quote(lg, safe='')}"
            f"&accountName={urllib.parse.quote(acct, safe='')}"
            f"&tabs=1&tabIndex=0"
        )
        ok, data, err = _http_get_json(url, ck, timeout=12)
        if not ok or not isinstance(data, dict):
            self.status_hint = err or "拉取国际服仓库页列表失败。"
            return {"ok": False, "error": self.status_hint, "tabs": [], "snapshot": self.get_snapshot()}

        raw_tabs = data.get("tabs")
        if not isinstance(raw_tabs, list):
            self.status_hint = "国际服仓库接口未返回 tabs 列表（请确认国际服赛区名正确，如 Conquerors of Wraeclast 或 Standard）。"
            return {"ok": False, "error": self.status_hint, "tabs": [], "snapshot": self.get_snapshot()}

        parsed: list[dict[str, Any]] = []
        for idx, t in enumerate(raw_tabs):
            if not isinstance(t, dict):
                continue
            tab_type = str(t.get("type") or "NormalStash")
            if tab_type == "Folder":
                continue
            is_quad = (tab_type == "QuadStash") or ("quad" in tab_type.lower())
            parsed.append({
                "index": int(t.get("i", idx)),
                "name": str(t.get("n") or f"Tab #{idx + 1}"),
                "type": tab_type,
                "is_quad": is_quad,
                "cols": 24 if is_quad else 12,
                "rows": 24 if is_quad else 12,
                "grid_mode": "stash24" if is_quad else "stash12",
                "colour": _colour_to_hex(t.get("colour")),
            })

        self.tabs = parsed
        self.account_name = acct
        self.league = lg
        self.last_updated = time.strftime("%H:%M:%S")
        self.status_hint = f"已拉取国际服「{acct} · {lg}」共 {len(parsed)} 个仓库页，请选择你的引路石仓库页并点「一键直读词缀数」！"
        return {
            "ok": True,
            "account": acct,
            "league": lg,
            "tabs": parsed,
            "tab_count": len(parsed),
            "snapshot": self.get_snapshot(),
        }

    def sync_waystone_tab(
        self,
        poesessid: str,
        league: str,
        tab_index: int = -1,
        mode: str = "auto",
        account_name: str = "",
        char_name: str = "",
        detected_char: str = "",
        *,
        realm: str | None = None,
    ) -> dict[str, Any]:
        """仅国际服：读取角色背包 (tab_index == -1) 或指定仓库页 (tab_index >= 0) 全部引路石并计算精确词缀数。"""
        eff_realm = _normalize_realm(realm if realm is not None else self._active_realm())
        supported, guard_err = is_global_realm_supported(eff_realm)
        if not supported:
            self.status_hint = guard_err
            return {"ok": False, "cn_unsupported": True, "error": guard_err, "snapshot": self.get_snapshot()}

        ck = (poesessid or "").strip()
        if not ck:
            err = "请先在「双服·热键 → 国际服配置」填入本机国际服 POESESSID，或先点「演示」预览引路石词缀数直显效果。"
            self.status_hint = err
            return {"ok": False, "needs_cookie": True, "error": err, "snapshot": self.get_snapshot()}

        lg = (league or self.league or "Standard").strip()
        ok_acc, acct, err_acc = self._resolve_global_account(ck, account_name)
        if not ok_acc:
            self.status_hint = err_acc
            return {"ok": False, "error": err_acc, "snapshot": self.get_snapshot()}

        t_idx = int(tab_index)
        raw_items: list[dict[str, Any]] = []
        resolved_mode = "stash12"
        tab_name = "当前角色背包 (12×5)"
        chosen_char = (char_name or self.character_name or "").strip()

        if t_idx == -1:
            # 12×5 当前角色背包：先查 PoE2 角色列表，再拉 get-items
            url_c = f"{GLOBAL_HOST}/character-window/get-characters?realm=poe2&accountName={urllib.parse.quote(acct, safe='')}"
            ok_c, raw_chars, err_c = _http_get_json(url_c, ck, timeout=10)
            if not ok_c or not isinstance(raw_chars, list):
                self.status_hint = err_c or "拉取国际服 PoE2 角色列表失败。"
                return {"ok": False, "error": self.status_hint, "snapshot": self.get_snapshot()}
            poe2_chars = [c for c in raw_chars if is_poe2_character(c)]
            if not poe2_chars:
                self.status_hint = "未在当前国际服账号下查到 PoE2 角色。"
                return {"ok": False, "error": self.status_hint, "snapshot": self.get_snapshot()}

            det = (detected_char or "").strip()
            poe2_chars.sort(
                key=lambda c: (
                    0 if (chosen_char and str(c.get("name") or "") == chosen_char) else 1,
                    0 if (det and str(c.get("name") or "") == det) else 1,
                    0 if (lg and lg.lower() in str(c.get("league") or "").lower()) else 1,
                    -int(c.get("lastLoginTime") or 0),
                    -int(c.get("level") or 0),
                )
            )
            chosen_char = str(poe2_chars[0].get("name") or "")
            url_it = (
                f"{GLOBAL_HOST}/character-window/get-items?realm=poe2"
                f"&accountName={urllib.parse.quote(acct, safe='')}"
                f"&character={urllib.parse.quote(chosen_char, safe='')}"
            )
            ok_i, data_i, err_i = _http_get_json(url_it, ck, timeout=12)
            if not ok_i or not isinstance(data_i, dict):
                self.status_hint = err_i or "拉取国际服角色背包失败。"
                return {"ok": False, "error": self.status_hint, "snapshot": self.get_snapshot()}
            raw_items = [
                it for it in (data_i.get("items") or [])
                if isinstance(it, dict) and str(it.get("inventoryId") or "") == "MainInventory"
            ]
            resolved_mode = "bag"
            tab_name = f"背包 · {chosen_char} (12×5)"
            self.character_name = chosen_char
        else:
            # 12×12 / 24×24 仓库页
            url_st = (
                f"{GLOBAL_HOST}/character-window/get-stash-items?realm=poe2"
                f"&league={urllib.parse.quote(lg, safe='')}"
                f"&accountName={urllib.parse.quote(acct, safe='')}"
                f"&tabs=1&tabIndex={t_idx}"
            )
            ok_s, data_s, err_s = _http_get_json(url_st, ck, timeout=12)
            if not ok_s or not isinstance(data_s, dict):
                self.status_hint = err_s or "拉取国际服仓库页内容失败。"
                return {"ok": False, "error": self.status_hint, "snapshot": self.get_snapshot()}

            # 同步刷新 tabs 缓存与自动识别 QuadStash
            is_quad = bool(data_s.get("quadLayout"))
            raw_tabs = data_s.get("tabs")
            if isinstance(raw_tabs, list) and raw_tabs:
                parsed_tabs: list[dict[str, Any]] = []
                for idx, t in enumerate(raw_tabs):
                    if not isinstance(t, dict):
                        continue
                    ttype = str(t.get("type") or "NormalStash")
                    if ttype == "Folder":
                        continue
                    q = (ttype == "QuadStash") or ("quad" in ttype.lower())
                    ti = int(t.get("i", idx))
                    tn = str(t.get("n") or f"Tab #{idx + 1}")
                    parsed_tabs.append({
                        "index": ti,
                        "name": tn,
                        "type": ttype,
                        "is_quad": q,
                        "cols": 24 if q else 12,
                        "rows": 24 if q else 12,
                        "grid_mode": "stash24" if q else "stash12",
                        "colour": _colour_to_hex(t.get("colour")),
                    })
                    if ti == t_idx:
                        tab_name = tn
                        if q:
                            is_quad = True
                if parsed_tabs:
                    self.tabs = parsed_tabs
            else:
                for t in self.tabs:
                    if int(t.get("index", -99)) == t_idx:
                        tab_name = str(t.get("name") or f"仓库页 #{t_idx + 1}")
                        if t.get("is_quad"):
                            is_quad = True
                        break
                else:
                    tab_name = f"仓库页 #{t_idx + 1}"

            raw_items = [it for it in (data_s.get("items") or []) if isinstance(it, dict)]
            if not is_quad and any(int(it.get("x") or 0) >= 12 or int(it.get("y") or 0) >= 12 for it in raw_items):
                is_quad = True

            if mode in ("stash12", "stash24", "bag"):
                resolved_mode = mode
            else:
                resolved_mode = "stash24" if is_quad else "stash12"

        self.grid_mode = resolved_mode
        self.selected_tab_index = t_idx
        self.selected_tab_name = tab_name
        self.account_name = acct
        self.league = lg
        self.is_demo = False

        analyzed_cells: dict[str, dict[str, Any]] = {}
        max_c = self.cols
        max_r = self.rows
        for it in raw_items:
            cell = analyze_waystone_item(it)
            if not cell:
                continue
            c = int(cell["col"])
            r = int(cell["row"])
            if 0 <= c < max_c and 0 <= r < max_r:
                analyzed_cells[f"{c},{r}"] = cell

        self.all_cells = analyzed_cells
        self.last_updated = time.strftime("%H:%M:%S")
        snap = self.get_snapshot()
        tot = snap["total_waystones"]
        if tot == 0:
            self.status_hint = f"已读取「{tab_name}」（共 {len(raw_items)} 件物品），当前页暂未发现引路石。"
        else:
            self.status_hint = (
                f"已直读「{tab_name}」共 {tot} 张引路石："
                f"9词+ {snap['count_9plus']} 张 · 8词 {snap['count_8']} 张 · 6-7词 {snap['count_6_7']} 张"
                + (f" · 含高危词 {snap['count_dangerous']} 张" if snap["count_dangerous"] else "")
            )
        snap["status_hint"] = self.status_hint
        return {
            "ok": True,
            "account": acct,
            "league": lg,
            "tab_index": t_idx,
            "tab_name": tab_name,
            "grid_mode": resolved_mode,
            "total_items": len(raw_items),
            "total_waystones": tot,
            "snapshot": snap,
        }

    def set_filter(
        self,
        *,
        min_mods: int | None = None,
        safe_only: bool | None = None,
        corrupted_only: bool | None = None,
    ) -> dict[str, Any]:
        """零网络请求即时切换词缀数/安全/腐化筛选，不匹配的引路石自动压暗，只让目标图高亮发亮！"""
        if min_mods is not None:
            self.min_mods = max(0, min(12, int(min_mods)))
        if safe_only is not None:
            self.safe_only = bool(safe_only)
        if corrupted_only is not None:
            self.corrupted_only = bool(corrupted_only)

        if self.cfg:
            try:
                self.cfg.update({
                    "ws_min_mods": self.min_mods,
                    "ws_safe_only": self.safe_only,
                    "ws_corrupted_only": self.corrupted_only,
                })
            except Exception:
                pass

        snap = self.get_snapshot()
        if snap["total_waystones"] > 0:
            f_parts: list[str] = []
            if self.min_mods > 0:
                f_parts.append(f"≥{self.min_mods}词")
            if self.safe_only:
                f_parts.append("屏蔽高危词")
            if self.corrupted_only:
                f_parts.append("仅腐化")
            f_desc = " + ".join(f_parts) if f_parts else "全部显示"
            self.status_hint = f"筛选已更新（{f_desc}）：高亮命中 {snap['matched_count']} / {snap['total_waystones']} 张引路石！"
            snap["status_hint"] = self.status_hint
        return snap

    def clear(self) -> dict[str, Any]:
        self.all_cells.clear()
        self.is_demo = False
        self.last_updated = time.strftime("%H:%M:%S")
        self.status_hint = "已清空当前引路石词缀数覆盖层。"
        return self.get_snapshot()

    def load_demo_waystones(self, mode: str = "stash12") -> dict[str, Any]:
        """离线演示模式：生成逼真的 9词/8词/6-7词/低词/高危引路石矩阵，支持 12×5、12×12 与 24×24 预览。"""
        m = mode if mode in WAYSTONE_GRID_LABELS else "stash12"
        self.grid_mode = m
        self.is_demo = True
        self.selected_tab_name = f"演示 · {self.mode_label}"
        self.all_cells.clear()

        def _mk_ws(
            x: int,
            y: int,
            *,
            tier: int,
            mod_specs: list[tuple[str, str]],
            corrupted: bool = False,
            delirious: int = 0,
            drop_pct: int = 180,
            revives: int = 1,
            use_extended: bool = True,
        ) -> dict[str, Any]:
            exps: list[str] = []
            ext_list: list[dict[str, Any]] = []
            for tier_tag, line in mod_specs:
                exps.append(line)
                ext_list.append({"tier": tier_tag, "name": f"Mod_{tier_tag}"})
            frame_t = 0 if not mod_specs else (1 if len(mod_specs) <= 2 else 2)
            obj: dict[str, Any] = {
                "x": x,
                "y": y,
                "name": "Demo Waystone" if frame_t == 2 else "",
                "typeLine": f"Waystone (Tier {tier})",
                "baseType": f"Waystone (Tier {tier})",
                "frameType": frame_t,
                "corrupted": corrupted,
                "properties": [
                    {"name": "Waystone Tier", "values": [[str(tier), 0]]},
                    {"name": "Waystone Drop Chance", "values": [[f"+{drop_pct}%", 1]]},
                    {"name": "Revives Available", "values": [[str(revives), 0]]},
                ],
                "enchantMods": [f"Players in Area are {delirious}% Delirious"] if delirious > 0 else [],
                "explicitMods": exps,
            }
            if use_extended:
                obj["extended"] = {"mods": {"explicit": ext_list}}
            return obj

        # 构造多样化的真实 PoE2 引路石模板（涵盖安全 9 词、高危 9 词、安全 8 词、高危 8 词、6-7 词、4 词、白图）
        safe_9_mods = [
            ("P1", "22% increased Quantity of Items found in this Area\n58% increased Rarity of Items found in this Area"),
            ("P2", "36% increased Pack Size"),
            ("P3", "42% increased number of Rare Monsters"),
            ("P4", "Area contains 2 additional Breaches"),
            ("S1", "Monsters have 38% increased Life"),
            ("S2", "Monsters deal 28% extra Damage as Cold"),
            ("S3", "Monsters have 22% increased Attack and Cast Speed"),
            ("S4", "Area contains 3 additional Packs of Magic Monsters"),
            ("S5", "Monsters have +30% to Elemental Resistances"),
        ]
        danger_9_mods = safe_9_mods[:-2] + [
            ("S4", "Players cannot Regenerate Life, Mana or Energy Shield"),
            ("S5", "-12% maximum Player Resistances"),
        ]
        safe_8_mods = safe_9_mods[:4] + safe_9_mods[4:8]
        danger_8_mods = safe_8_mods[:-1] + [
            ("S4", "Monsters Penetrate 25% Elemental Resistances"),
        ]
        danger_8_crit = safe_8_mods[:-1] + [
            ("S4", "Monsters have 320% increased Critical Hit Chance\n+45% to Monster Critical Damage Bonus"),
        ]
        mid_7_mods = safe_8_mods[:7]
        mid_6_mods = safe_8_mods[:6]
        danger_6_mods = mid_6_mods[:-1] + [("S3", "Area has patches of Burning Ground")]
        low_4_mods = safe_8_mods[:4]
        low_3_mods = safe_8_mods[:3]
        magic_2_mods = safe_8_mods[:2]

        templates = [
            (16, safe_9_mods, True, 45, 420, 0),
            (15, safe_8_mods, True, 30, 340, 0),
            (15, mid_6_mods, False, 0, 210, 1),
            (15, low_4_mods, False, 0, 140, 2),
            (15, danger_8_mods, True, 20, 355, 0),
            (15, mid_7_mods, True, 0, 260, 1),
            (15, low_3_mods, False, 0, 110, 3),
            (16, danger_9_mods, True, 60, 460, 0),
            (15, safe_8_mods, True, 0, 315, 0),
            (15, danger_6_mods, False, 0, 205, 1),
            (14, magic_2_mods, False, 0, 75, 4),
            (15, danger_8_crit, True, 35, 360, 0),
            (15, [], False, 0, 0, 6),
        ]

        # 刻意分布布局，既有成片密集区又有零散空格，直观展示 9词紫金 / 8词鎏金 / 6-7词青绿 / 致命红标效果
        c_max = self.cols
        r_max = self.rows
        if m == "stash12":
            # 12×12 经典满页布局（铺 72 张引路石，前 6 行 + 右侧点缀，确保所有级别都有醒目位置）
            preset_slots: dict[tuple[int, int], int] = {
                (0, 0): 0, (1, 0): 1, (2, 0): 2, (3, 0): 4, (4, 0): 0, (5, 0): 3,
                (6, 0): 5, (7, 0): 1, (8, 0): 7, (9, 0): 6, (10, 0): 8, (11, 0): 2,
                (0, 1): 1, (1, 1): 2, (2, 1): 11, (3, 1): 0, (4, 1): 3, (5, 1): 5,
                (6, 1): 8, (7, 1): 9, (8, 1): 2, (9, 1): 1, (10, 1): 10, (11, 1): 0,
                (0, 2): 3, (1, 2): 5, (2, 2): 1, (3, 2): 6, (4, 2): 4, (5, 2): 2,
                (6, 2): 0, (7, 2): 3, (8, 2): 8, (9, 2): 5, (10, 2): 12, (11, 2): 1,
                (0, 3): 2, (1, 3): 0, (2, 3): 3, (3, 3): 8, (4, 3): 9, (5, 3): 1,
                (6, 3): 6, (7, 3): 7, (8, 3): 2, (9, 3): 0, (10, 3): 5, (11, 3): 3,
                (0, 4): 8, (1, 4): 6, (2, 4): 5, (3, 4): 2, (4, 4): 1, (5, 4): 11,
                (6, 4): 3, (7, 4): 0, (8, 4): 10, (9, 4): 8, (10, 4): 2, (11, 4): 5,
                (0, 5): 4, (1, 5): 3, (2, 5): 0, (3, 5): 5, (4, 5): 2, (5, 5): 8,
                (6, 5): 1, (7, 5): 2, (8, 5): 6, (9, 5): 3, (10, 5): 0, (11, 5): 9,
                (1, 7): 0, (2, 7): 1, (5, 7): 8, (6, 7): 7, (9, 7): 5, (10, 7): 1,
                (1, 8): 2, (2, 8): 4, (5, 8): 0, (6, 8): 3, (9, 8): 8, (10, 8): 2,
            }
            for (x, y), tidx in preset_slots.items():
                tier, mspecs, corr, deli, drop_p, revs = templates[tidx]
                cell = analyze_waystone_item(
                    _mk_ws(x, y, tier=tier, mod_specs=mspecs, corrupted=corr, delirious=deli, drop_pct=drop_p, revives=revs)
                )
                if cell:
                    self.all_cells[cell["key"]] = cell
        elif m == "stash24":
            # 24×24 四倍大仓密集演示（前 10 行共 ~180 张，验证超密格子数字清晰度）
            idx = 0
            for y in range(min(10, r_max)):
                for x in range(c_max):
                    if (x + y * 3) % 7 == 0:
                        continue
                    tier, mspecs, corr, deli, drop_p, revs = templates[idx % len(templates)]
                    cell = analyze_waystone_item(
                        _mk_ws(x, y, tier=tier, mod_specs=mspecs, corrupted=corr, delirious=deli, drop_pct=drop_p, revives=revs)
                    )
                    if cell:
                        self.all_cells[cell["key"]] = cell
                    idx += 1
        else:
            # 12×5 角色背包演示
            idx = 0
            for y in range(r_max):
                for x in range(min(8, c_max)):
                    if (x == 3 and y == 2) or (x == 6 and y == 4):
                        continue
                    tier, mspecs, corr, deli, drop_p, revs = templates[idx % len(templates)]
                    cell = analyze_waystone_item(
                        _mk_ws(x, y, tier=tier, mod_specs=mspecs, corrupted=corr, delirious=deli, drop_pct=drop_p, revives=revs)
                    )
                    if cell:
                        self.all_cells[cell["key"]] = cell
                    idx += 1

        self.last_updated = time.strftime("%H:%M:%S")
        snap = self.get_snapshot()
        self.status_hint = (
            f"已载入 {self.mode_label} 演示（共 {snap['total_waystones']} 张："
            f"9词 {snap['count_9plus']} · 8词 {snap['count_8']} · 高危 {snap['count_dangerous']}），"
            "试试点上方「8词+」「9词+」与「屏蔽致命高危词」即时筛图！"
        )
        snap["status_hint"] = self.status_hint
        return snap

    def _cell_matches_filter(self, cell: dict[str, Any]) -> bool:
        mc = int(cell.get("mod_count") or 0)
        if self.min_mods > 0 and mc < self.min_mods:
            return False
        if self.safe_only and bool(cell.get("is_dangerous")):
            return False
        if self.corrupted_only and not bool(cell.get("corrupted")):
            return False
        return True

    def get_snapshot(self) -> dict[str, Any]:
        realm = self._active_realm()
        filter_active = bool(self.min_mods > 0 or self.safe_only or self.corrupted_only)

        rendered_cells: dict[str, dict[str, Any]] = {}
        count_9plus = 0
        count_8 = 0
        count_6_7 = 0
        count_low = 0
        count_safe_8plus = 0
        count_dangerous = 0
        matched_count = 0

        for k, raw in self.all_cells.items():
            mc = int(raw.get("mod_count") or 0)
            dang = bool(raw.get("is_dangerous"))
            if mc >= 9:
                count_9plus += 1
            elif mc == 8:
                count_8 += 1
            elif mc >= 6:
                count_6_7 += 1
            else:
                count_low += 1
            if mc >= 8 and not dang:
                count_safe_8plus += 1
            if dang:
                count_dangerous += 1

            ok_match = self._cell_matches_filter(raw)
            if ok_match:
                matched_count += 1
            c_copy = dict(raw)
            c_copy["matched"] = ok_match
            c_copy["dimmed"] = bool(filter_active and not ok_match)
            rendered_cells[k] = c_copy

        return {
            "ok": True,
            "panel_mode": "waystone_mods",
            "realm": realm,
            "is_cn_realm": realm == "cn",
            "cn_unsupported_msg": CN_UNSUPPORTED_MSG if realm == "cn" else "",
            "grid_mode": self.grid_mode,
            "mode_label": self.mode_label,
            "cols": self.cols,
            "rows": self.rows,
            "total_slots": self.total_slots,
            "is_demo": self.is_demo,
            "tabs": list(self.tabs),
            "selected_tab_index": self.selected_tab_index,
            "selected_tab_name": self.selected_tab_name,
            "account_name": self.account_name,
            "character_name": self.character_name,
            "league": self.league,
            "min_mods": self.min_mods,
            "safe_only": self.safe_only,
            "corrupted_only": self.corrupted_only,
            "filter_active": filter_active,
            "total_waystones": len(self.all_cells),
            "matched_count": matched_count,
            "count_9plus": count_9plus,
            "count_8": count_8,
            "count_6_7": count_6_7,
            "count_low": count_low,
            "count_safe_8plus": count_safe_8plus,
            "count_dangerous": count_dangerous,
            "last_updated": self.last_updated,
            "status_hint": self.status_hint,
            "cells": rendered_cells,
        }
