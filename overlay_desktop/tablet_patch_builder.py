"""PoE2 1.0 动态 5 档物价真彩色引擎 + 8 大碑牌独立模板/私有 CSD 隔离构建器 (v2.10.6.0)。

核心能力（100% 原创 MIT 净室实现）：
1. 动态 5 档真彩色价签引擎：
   - 基于当前赛季全市场对数分位数 + 实时 D/C/E 汇率自动推导 5 档颜色边界：
     - `low` (E 档)：默认原色（支持用户自定义 RGB）
     - `chaos` (常规 C)：原生 `<cold>{...}`（通货交易所浅色按钮依然清晰）
     - `high_chaos` (高价 C)：原生 `<prophecy>{...}` 紫色
     - `divine` (常规 D)：原生 `<rare>{...}` 金色
     - `top_divine` (顶价 T0 D)：原生双层 `<fire>{<gradient:rare>{...}}` 上红下金渐变（自定义时纯色）
   - 支持 5 档逐档自定义 6 位 HEX 色值 (`#RRGGBB` -> `<rgb(r,g,b)>`)，并独立控制物品名配色与碑牌词缀配色。
2. 8 大碑牌独立 `.it` 模板 + 私有 `.csd` 隔离：
   - 利用 `BaseItemTypes.datc64` 偏移 `+40` (`InheritsFrom`) 将 8 种碑牌分别指向：
     - `metadata/items/toweraugments/poe2lab/{kind}.it`
     - `data/statdescriptions/poe2lab/{kind}_tablet_stat_descriptions.csd`
   - 完全不修改公共 `tablet_stat_descriptions.csd`，同一词缀（如怪物效用/怪物稀有度）可在 8 种碑牌上显示完全不同的真实底材行情价，且 100% 兼容第三方词缀/字体补丁！
   - 碑牌词缀统一采用 `[<color>{{价格}}|原词缀]` 链接结构，完美兼容 Ctrl+C 查价（流放实验室 / EE2 / Overlay II / 易刷）单次剥离还原原词缀。
   - 严格保证英文 `BaseItemTypes.datc64` 的 `Name` 列 100% 原版不变（仅改 8 行 `InheritsFrom` 指针），绝不影响 NeverSink / FilterBlade 掉落过滤！
3. 精准价格标签剥离器：
   - 仅剥离严格符合价格/流放实验室标签格式的内容（含单层/多层嵌套色标、`[价格|原名]`、`=价格`、`[价格] 原名`），完整保留第三方补丁的装饰前缀（`◆`/`★`/`✿`）、方括号标注（`[L1]`/`[丰富宝箱]`）及尾部换行！
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
import re
import struct
from typing import Any, Iterable

# =========================================================================
# 1. 动态 5 档物价真彩色引擎（BaseItemTypes / Words / 碑牌私有 CSD 通用）
# =========================================================================

PRICE_TIERS: tuple[str, ...] = ("low", "chaos", "high_chaos", "divine", "top_divine")

DEFAULT_PRICE_PALETTE: dict[str, str] = {
    "low": "auto",
    "chaos": "auto",
    "high_chaos": "auto",
    "divine": "auto",
    "top_divine": "auto",
}

# PoE2 原生 5 档色标（顶价 D 使用原生双层上红下金渐变 <fire>{<gradient:rare>{...}}）
_NATIVE_TIER_TAGS: dict[str, tuple[str, ...]] = {
    "low": (),
    "chaos": ("cold",),
    "high_chaos": ("prophecy",),
    "divine": ("rare",),
    "top_divine": ("fire", "gradient:rare"),
}

_HEX6_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")
_PLAIN_PRICE_NUM_RE = re.compile(
    r"^\s*(?:<)?([0-9]+(?:\.[0-9]+)?)(?:~([0-9]+(?:\.[0-9]+)?))?([^\d\s~*<>|\[\]{}=·]+)\*?\s*$"
)


def sanitize_price_palette(raw: Any) -> dict[str, str]:
    out = dict(DEFAULT_PRICE_PALETTE)
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",")]
        if len(parts) == 5:
            raw = dict(zip(PRICE_TIERS, parts))
        else:
            return out
    if not isinstance(raw, dict):
        return out
    for tier in PRICE_TIERS:
        val = str(raw.get(tier) or "auto").strip()
        if not val or val.lower() == "auto":
            out[tier] = "auto"
            continue
        m = _HEX6_RE.match(val)
        if m:
            out[tier] = "#" + m.group(1).upper()
        else:
            out[tier] = "auto"
    return out


@dataclass(frozen=True)
class PriceColorThresholds:
    t0_divine: float = 10.0
    high_c_chaos: float = 10.0
    divine_exalted: float = 180.0
    chaos_exalted: float = 3.0
    source: str = "default"
    palette: tuple[tuple[str, str], ...] = tuple(DEFAULT_PRICE_PALETTE.items())

    def palette_dict(self) -> dict[str, str]:
        return dict(self.palette)

    def to_report_dict(self) -> dict[str, Any]:
        return {
            "t0_divine": round(self.t0_divine, 2),
            "high_c_chaos": round(self.high_c_chaos, 2),
            "divine_exalted": round(self.divine_exalted, 2),
            "chaos_exalted": round(self.chaos_exalted, 2),
            "source": self.source,
            "palette": self.palette_dict(),
        }


def _log_percentile(values: list[float], q: float) -> float:
    ordered = sorted(v for v in values if v > 0.0 and math.isfinite(v))
    if not ordered:
        return 0.0
    pos = (len(ordered) - 1) * q
    lo = int(math.floor(pos))
    hi = min(len(ordered) - 1, lo + 1)
    frac = pos - lo
    return math.exp(math.log(ordered[lo]) * (1.0 - frac) + math.log(ordered[hi]) * frac)


def compute_price_color_thresholds(
    exalted_values: Iterable[float],
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    palette: dict[str, str] | None = None,
    t0_floor_divine: float = 3.0,
) -> PriceColorThresholds:
    """根据当前全市场物品价格分布（崇高石计价）与实时 D/C/E 汇率自动推导 5 档动态边界。"""
    de = max(20.0, float(d2e or 180.0))
    dc = max(1.0, float(d2c or 60.0))
    ce = de / dc
    pal = sanitize_price_palette(palette)

    d_vals: list[float] = []
    c_vals: list[float] = []
    for ex_v in exalted_values:
        try:
            v = float(ex_v or 0.0)
        except Exception:
            continue
        if v <= 0.0 or not math.isfinite(v):
            continue
        div_v = v / de
        ch_v = v / ce if ce > 0 else 0.0
        if div_v >= 1.0:
            d_vals.append(div_v)
        elif ch_v >= 1.0:
            c_vals.append(ch_v)

    used_market = False
    # 过滤单件魔镜级极端值 (>200D) 防止小样本市场把 T0 阈值拉高到魔镜价之上
    d_core = [v for v in d_vals if v <= 200.0] or d_vals
    if len(d_core) >= 8:
        t0_divine = max(_log_percentile(d_core, 0.85), t0_floor_divine)
        used_market = True
    elif len(d_core) >= 2:
        t0_divine = min(25.0, max(t0_floor_divine, _log_percentile(d_core, 0.50) * 1.5))
        used_market = True
    else:
        t0_divine = min(25.0, max(t0_floor_divine, math.sqrt(de) * 0.8))

    if dc > 1.0:
        geo_c = math.sqrt(dc)
        cap_c = dc * 0.85
        rate_c = max(geo_c, dc * 0.25)
        if len(c_vals) >= 8:
            high_c_chaos = min(cap_c, max(_log_percentile(c_vals, 0.80), geo_c))
            used_market = True
        else:
            high_c_chaos = min(cap_c, rate_c)
    else:
        high_c_chaos = max(_log_percentile(c_vals, 0.80), 2.0) if len(c_vals) >= 8 else 10.0

    return PriceColorThresholds(
        t0_divine=round(t0_divine, 2),
        high_c_chaos=round(high_c_chaos, 2),
        divine_exalted=round(de, 2),
        chaos_exalted=round(ce, 4),
        source="dynamic-market+rates" if used_market else "dynamic-rates",
        palette=tuple((k, pal[k]) for k in PRICE_TIERS),
    )


def classify_price_tier(
    ex_val: float,
    thresholds: PriceColorThresholds,
    *,
    unit_hint: str = "",
) -> str:
    """将物品的崇高价值判定为 5 档之一：low / chaos / high_chaos / divine / top_divine。"""
    ex = float(ex_val or 0.0)
    if ex <= 0.0 or not math.isfinite(ex):
        return "low"
    de = max(20.0, thresholds.divine_exalted)
    ce = max(0.01, thresholds.chaos_exalted)
    div_v = ex / de
    ch_v = ex / ce

    uh = (unit_hint or "").strip().upper()
    if uh == "D" or div_v >= 0.995:
        return "top_divine" if div_v >= thresholds.t0_divine else "divine"
    if uh == "C" or (ch_v >= 0.995 and ce > 1.01):
        return "high_chaos" if ch_v >= thresholds.high_c_chaos else "chaos"
    return "low"


def style_price_text(
    price_text: str,
    tier: str,
    thresholds: PriceColorThresholds | None = None,
    *,
    csd: bool = False,
) -> str:
    """用 PoE2 原生 `<tag>{...}`（DAT 单花括号）或 `<tag>{{...}}`（CSD 双花括号）包裹纯价格文本。"""
    clean = (price_text or "").strip()
    if not clean:
        return clean
    if tier not in _NATIVE_TIER_TAGS:
        return clean
    pal = thresholds.palette_dict() if thresholds else DEFAULT_PRICE_PALETTE
    color_spec = pal.get(tier, "auto")

    if color_spec != "auto":
        m = _HEX6_RE.match(color_spec)
        if m:
            hx = m.group(1)
            r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
            tags: tuple[str, ...] = (f"rgb({r},{g},{b})",)
        else:
            tags = _NATIVE_TIER_TAGS[tier]
    else:
        tags = _NATIVE_TIER_TAGS[tier]

    if csd and tier in ("divine", "top_divine"):
        tags = ("b",) + tags

    if not tags:
        return clean

    op, cl = ("{{", "}}") if csd else ("{", "}")
    out = clean
    for tag in reversed(tags):
        out = f"<{tag}>{op}{out}{cl}"
    return out


def infer_tier_from_label(
    label: str,
    thresholds: PriceColorThresholds,
    *,
    label_d: str = "D",
    label_c: str = "C",
    label_e: str = "E",
) -> str:
    """从已格式化的价签（如 `1.5D`、`18C`、`1~3D*`、`5神`）推断其 5 档色阶。"""
    s = (label or "").strip().rstrip("*")
    m = _PLAIN_PRICE_NUM_RE.match(s)
    if not m:
        return "low"
    lo = float(m.group(1))
    hi = float(m.group(2)) if m.group(2) else lo
    val = math.sqrt(lo * hi) if (lo > 0 and hi > 0 and hi != lo) else lo
    unit = m.group(3).strip()
    u_up = unit.upper()
    d_set = {"D", "DIV", "神", label_d.upper()}
    c_set = {"C", "混", label_c.upper()}
    e_set = {"E", "EX", "崇", label_e.upper()}
    if u_up in d_set:
        return "top_divine" if val >= thresholds.t0_divine else "divine"
    if u_up in c_set:
        return "high_chaos" if val >= thresholds.high_c_chaos else "chaos"
    if u_up in e_set:
        return "low"
    return "low"


# =========================================================================
# 2. 精准价格标签剥离器（完整保留第三方补丁的 ◆/★/[L1]/[丰富宝箱]/尾部换行！）
# =========================================================================

_MARKUP_TAG_RE = r"<[A-Za-z][A-Za-z0-9_:,()+\-\s]*>"
_ANY_PRICE_ATOM_RE = (
    r"(?:<)?[0-9]+(?:\.[0-9]+)?(?:~[0-9]+(?:\.[0-9]+)?)?(?:[CDEcde]|DIV|EX|神|混|崇|魔镜)\*?"
)
_STYLED_PRICE_ATOM_RE = (
    rf"(?:{_ANY_PRICE_ATOM_RE}"
    rf"|{_MARKUP_TAG_RE}\{{{_ANY_PRICE_ATOM_RE}\}}"
    rf"|{_MARKUP_TAG_RE}\{{{_MARKUP_TAG_RE}\{{{_ANY_PRICE_ATOM_RE}\}}\}}"
    rf"|{_MARKUP_TAG_RE}\{{{_MARKUP_TAG_RE}\{{{_MARKUP_TAG_RE}\{{{_ANY_PRICE_ATOM_RE}\}}\}}\}})"
)
_TABLET_RARITY_LEGACY_RE = rf"[普魔稀]{_ANY_PRICE_ATOM_RE}(?:[ \t]+[普魔稀]{_ANY_PRICE_ATOM_RE}){{0,2}}"

# 1) `[价格|原名]`（支持 1-3 层原生色标及旧版普/魔/稀碑牌价）
_MARKUP_LINK_PRICE_RE = re.compile(
    rf"^(\s*)\[(?:{_STYLED_PRICE_ATOM_RE}|{_TABLET_RARITY_LEGACY_RE})\|(.+)\](\s*)$",
    re.DOTALL,
)
# 2) `=价格` / `=T15·价格` / `=碑牌·价格` / `=价格·用途`（支持带原生色标）
_EQUALS_PRICE_TAG_RE = re.compile(
    rf"\s*=(?:(?:T\d{{1,2}}|碑牌)(?:·{_STYLED_PRICE_ATOM_RE})?|{_STYLED_PRICE_ATOM_RE}(?:·[^=\[\]|]{{1,18}})?)(?=\s*\Z)"
)
# 3) 兼容其他常见后缀：`[<<价格>>]`、`[价格| ]`、`<<[价格]>>`、`\n[价格]`
_COMPAT_SUFFIX_PRICE_RE = re.compile(
    rf"(?:\[<<{_STYLED_PRICE_ATOM_RE}>>\]|\[{_STYLED_PRICE_ATOM_RE}\| \]|<<\[{_ANY_PRICE_ATOM_RE}\]>>|(?:\r?\n)\[{_ANY_PRICE_ATOM_RE}\])(?=\s*\Z)"
)
# 4) 严格前置/后置 `[价格]` / `[T15·价格]` / `[碑牌·价格]` / `[价格·用途]`（绝不误伤第三方 `[L1]` / `[丰富宝箱]`！）
_STRICT_PRICE_INNER_RE = (
    rf"(?:(?:T\d{{1,2}}|碑牌)(?:·{_STYLED_PRICE_ATOM_RE})?"
    rf"|{_STYLED_PRICE_ATOM_RE}(?:·[^\[\]|]{{1,18}})?)"
)
_STRICT_PREFIX_BRACKET_RE = re.compile(rf"^\[{_STRICT_PRICE_INNER_RE}\]\s*")
_STRICT_SUFFIX_BRACKET_RE = re.compile(rf"\s*\[{_STRICT_PRICE_INNER_RE}\](?=\s*\Z)")


def strip_price_tags_surgically(
    text: str,
    *,
    known_purpose_tags: set[str] | None = None,
) -> str:
    """精准剥离各版本物价标签与本工具功能简称，100% 保留第三方补丁的装饰前缀、方括号标注（如 [L1]/[丰富宝箱]）及尾部换行！"""
    if not text:
        return ""
    # 保留原始尾部空白/换行（部分第三方字体补丁刻意在物品名末尾加换行）
    core_end = len(text.rstrip(" \t\r\n"))
    trailing_ws = text[core_end:]
    s = text[:core_end]
    if not s:
        return text

    for _ in range(5):
        prev = s
        # 1) 剥离 `[<color>{price}|原名]` 链接包装
        m_link = _MARKUP_LINK_PRICE_RE.match(s)
        if m_link:
            s = (m_link.group(1) + m_link.group(2) + m_link.group(3)).rstrip(" \t\r\n")
            continue
        # 2) 剥离兼容后缀 (`[<<1D>>]`, `[<rare>{1D}| ]`, `<<[1D]>>`, `\n[1D]`)
        s = _COMPAT_SUFFIX_PRICE_RE.sub("", s).rstrip(" \t\r\n")
        # 3) 剥离 `=价格` 后缀（含着色版）
        s = _EQUALS_PRICE_TAG_RE.sub("", s).rstrip(" \t\r\n")
        # 4) 剥离严格的 `[价格]` / `[T15·价格]` / `[碑牌·价格]` / `[价格·用途]` 前后括号
        s = _STRICT_PREFIX_BRACKET_RE.sub("", s)
        s = _STRICT_SUFFIX_BRACKET_RE.sub("", s).rstrip(" \t\r\n")
        # 5) 若传入了已知的流放实验室功能/底材简称集合（如 `[只消前缀]`、`[毕业弓底]`），精准匹配后才剥离，绝不误删第三方 `[L1]`/`[丰富宝箱]`！
        if known_purpose_tags:
            m_pre = re.match(r"^\[([^\[\]|]{1,24})\]\s*", s)
            if m_pre and m_pre.group(1).strip() in known_purpose_tags:
                s = s[m_pre.end():]
            m_suf = re.search(r"\s*\[([^\[\]|]{1,24})\]$", s)
            if m_suf and m_suf.group(1).strip() in known_purpose_tags:
                s = s[:m_suf.start()].rstrip(" \t\r\n")
            m_eq = re.search(r"\s*=([^=\[\]|]{1,24})$", s)
            if m_eq and m_eq.group(1).strip() in known_purpose_tags:
                s = s[:m_eq.start()].rstrip(" \t\r\n")
        if s == prev:
            break

    return s + trailing_ws


def format_unique_link_name(orig_name: str, styled_price: str) -> str:
    """使用 PoE2 原生 `[<color>{价格}|原名]` 格式，兼顾视觉高亮、防缩字与第三方查价器自动还原。"""
    if not orig_name or not styled_price:
        return orig_name
    core_end = len(orig_name.rstrip(" \t\r\n"))
    trailing_ws = orig_name[core_end:]
    body = orig_name[:core_end]
    # 避免原名中意外包含未成对括号破坏链接
    if "[" in body or "]" in body or "|" in body:
        return f"{body}={styled_price}{trailing_ws}"
    return f"[{styled_price}|{body}]{trailing_ws}"


# =========================================================================
# 3. 8 大碑牌独立模板 (.it) + 私有词缀描述 (.csd) 隔离构建器
# =========================================================================

ORIGINAL_TABLET_INHERITS = "Metadata/Items/TowerAugments/TowerAugment"
POE2LAB_TABLET_INHERITS_PREFIX = "Metadata/Items/TowerAugments/PoE2Lab/"
LEGACY_TABLET_INHERITS_PREFIXES = (
    "Metadata/Items/TowerAugments/PoE2Lab/",
    "Metadata/Items/TowerAugments/Poe2Price/",
    "Metadata/Items/TowerAugments/PriceTest20260920/",
)

# Metadata/Items/TowerAugment/{raw}Augment -> (CanonicalKey, lowercase_kind)
TABLET_META_SPECS: dict[str, tuple[str, str]] = {
    "Metadata/Items/TowerAugment/BreachAugment": ("Breach", "breach"),
    "Metadata/Items/TowerAugment/ExpeditionAugment": ("Expedition", "expedition"),
    "Metadata/Items/TowerAugment/DeliriumAugment": ("Delirium", "delirium"),
    "Metadata/Items/TowerAugment/RitualAugment": ("Ritual", "ritual"),
    "Metadata/Items/TowerAugment/GenericAugment": ("Irradiated", "irradiated"),
    "Metadata/Items/TowerAugment/MapBossAugment": ("Overseer", "overseer"),
    "Metadata/Items/TowerAugment/AbyssAugment": ("Abyss", "abyss"),
    "Metadata/Items/TowerAugment/IncursionAugment": ("Temple", "temple"),
}

TABLET_SCHEMAS: dict[int, tuple[int, int]] = {
    360: (104, 34),
    365: (104, 36),
}

_CSD_BLOCKS_RE = re.compile(r"(?m)(?=^description[ \t]*\r?$)")
_CSD_LANG_RE = re.compile(r'^\s*lang\s+"([^"]+)"')
_CSD_LINE_RE = re.compile(r'^(\s*)([#\d|+\-. ]+?)\s+"([^"\r\n]*)"([^\r\n]*)(\r?\n|$)$')
_CSD_CHINESE_LANGS = {"Traditional Chinese", "Simplified Chinese"}


def _decode_text_resource(raw: bytes) -> tuple[str, str, bytes]:
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le"), "utf-16-le", b"\xff\xfe"
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8"), "utf-8", b"\xef\xbb\xbf"
    return raw.decode("utf-8"), "utf-8", b""


def _find_or_append_dat_string(tbl: Any, text: str) -> int:
    """在 Datc64Table.var_data 中复用已有精确 UTF-16LE 字符串（完整支持奇偶相对偏移），否则追加并补 4 字节双空。"""
    # 1) 优先复用已有表行（如 InheritsFrom 列）的精确原始指针，零误判且兼容奇数相对偏移
    if tbl.row_len >= 48:
        for r in range(tbl.row_count):
            if tbl.read_string(r, 40) == text:
                return int(tbl.get_u64(r, 40))
    # 2) 次选在 var_data 中查找带 4 字节或 2 字节前导空边界的精确匹配
    encoded = text.encode("utf-16-le") + b"\x00\x00"
    pos = tbl.var_data.find(encoded, 8)
    while pos >= 8:
        if pos == 8 or tbl.var_data[pos - 2 : pos] == b"\x00\x00":
            return pos
        pos = tbl.var_data.find(encoded, pos + 1)
    if len(tbl.var_data) % 2 == 1:
        tbl.var_data.append(0)
    if len(tbl.var_data) >= 4 and tbl.var_data[-4:] != b"\x00\x00\x00\x00":
        tbl.var_data.extend(b"\x00\x00\x00\x00")
    off = len(tbl.var_data)
    tbl.var_data.extend(text.encode("utf-16-le") + b"\x00\x00\x00\x00")
    return off


def clean_tablet_inherits_in_baseitems(raw_bytes: bytes, dat_cls: Any) -> tuple[bytes, int]:
    """将 BaseItemTypes.datc64 中 8 种碑牌的 InheritsFrom (+40) 指针还原为官方默认 TowerAugment。"""
    if not any(p.encode("utf-16-le") in raw_bytes for p in LEGACY_TABLET_INHERITS_PREFIXES):
        return raw_bytes, 0
    tbl = dat_cls(raw_bytes)
    if tbl.row_len < 48:
        return raw_bytes, 0
    changed = 0
    orig_ptr: int | None = None
    for r in range(tbl.row_count):
        rid = tbl.read_string(r, 0) or ""
        if rid not in TABLET_META_SPECS:
            continue
        cur_inh = tbl.read_string(r, 40) or ""
        if cur_inh != ORIGINAL_TABLET_INHERITS and any(
            cur_inh.lower().startswith(pref.lower()) for pref in LEGACY_TABLET_INHERITS_PREFIXES
        ):
            if orig_ptr is None:
                orig_ptr = _find_or_append_dat_string(tbl, ORIGINAL_TABLET_INHERITS)
            tbl.set_u64(r, 40, orig_ptr)
            changed += 1
    return (tbl.to_bytes(), changed) if changed else (raw_bytes, 0)


def redirect_tablet_inherits_in_baseitems(
    raw_bytes: bytes,
    active_kinds: set[str],
    dat_cls: Any,
) -> tuple[bytes, int]:
    """将 BaseItemTypes.datc64 中 8 种碑牌的 InheritsFrom (+40) 定向到私有 `Metadata/Items/TowerAugments/PoE2Lab/{kind}`。

    安全铁律：若某行 InheritsFrom 已被未知第三方补丁改写，绝不强行覆盖，安全跳过该行。
    """
    if not active_kinds:
        return raw_bytes, 0
    tbl = dat_cls(raw_bytes)
    if tbl.row_len < 48:
        return raw_bytes, 0
    changed = 0
    for r in range(tbl.row_count):
        rid = tbl.read_string(r, 0) or ""
        spec = TABLET_META_SPECS.get(rid)
        if not spec:
            continue
        _canon, kind = spec
        if kind not in active_kinds:
            continue
        cur_inh = tbl.read_string(r, 40) or ""
        is_safe = cur_inh == ORIGINAL_TABLET_INHERITS or any(
            cur_inh.lower().startswith(pref.lower()) for pref in LEGACY_TABLET_INHERITS_PREFIXES
        )
        if not is_safe:
            continue
        target_inh = f"{POE2LAB_TABLET_INHERITS_PREFIX}{kind}"
        if cur_inh == target_inh:
            changed += 1
            continue
        ptr = _find_or_append_dat_string(tbl, target_inh)
        tbl.set_u64(r, 40, ptr)
        changed += 1
    return tbl.to_bytes(), changed


def assert_english_baseitems_names_unchanged(
    orig_en_bytes: bytes,
    patched_en_bytes: bytes,
    dat_cls: Any,
) -> None:
    """写入前强制断言：英文根目录 BaseItemTypes.datc64 的所有物品显示名 100% 保持原版（绝不破坏掉落过滤！）。"""
    orig_tbl = dat_cls(orig_en_bytes)
    new_tbl = dat_cls(patched_en_bytes)
    if orig_tbl.row_count != new_tbl.row_count or orig_tbl.row_len != new_tbl.row_len:
        raise ValueError("English BaseItemTypes layout changed unexpectedly")
    for r in range(orig_tbl.row_count):
        if (orig_tbl.read_string(r, 32) or "") != (new_tbl.read_string(r, 32) or ""):
            raise ValueError(
                f"Safety guard tripped: English BaseType row {r} display name was modified!"
            )


def _read_dat_array(tbl: Any, row: int, offset: int, fmt: str = "Q", stride: int = 16) -> list[int]:
    if offset + 16 > tbl.row_len:
        return []
    count, ptr = struct.unpack_from("<QQ", tbl.fixed_rows, row * tbl.row_len + offset)
    if count == 0 or count > 10000:
        return []
    if ptr + count * stride > len(tbl.var_data):
        return []
    return [
        struct.unpack_from("<" + fmt, tbl.var_data, ptr + i * stride)[0]
        for i in range(count)
    ]


def extract_spawnable_tablet_stats(
    *,
    baseitems_bytes: bytes,
    mods_bytes: bytes,
    stats_bytes: bytes,
    tags_bytes: bytes,
    dat_cls: Any,
) -> dict[str, dict[str, list[tuple[int, int]]]]:
    """直接从玩家当前客户端的 BaseItemTypes / Mods / Stats / Tags 解析 8 种碑牌各自真实可生成的 Stat ID 与数值区间。

    返回：`{canon_tablet_key: {stat_id: [(min_val, max_val), ...]}}`；若表结构发生未知大变更则返回空字典触发安全降级。
    """
    try:
        bases = dat_cls(baseitems_bytes)
        mods = dat_cls(mods_bytes)
        stats = dat_cls(stats_bytes)
        tags = dat_cls(tags_bytes)
    except Exception:
        return {}

    schema = TABLET_SCHEMAS.get(bases.row_len)
    if not schema or mods.row_len != 693 or stats.row_len != 106 or tags.row_len != 44:
        return {}
    tags_off, domain = schema

    base_tags: dict[str, set[str]] = {}
    for r in range(bases.row_count):
        rid = bases.read_string(r, 0) or ""
        spec = TABLET_META_SPECS.get(rid)
        if not spec:
            continue
        canon, _kind = spec
        t_indices = _read_dat_array(bases, r, tags_off, fmt="Q", stride=16)
        t_names = {
            (tags.read_string(ti, 0) or "")
            for ti in t_indices
            if 0 <= ti < tags.row_count
        }
        t_names.discard("")
        t_names.add("default")
        base_tags[canon] = t_names

    if not base_tags:
        return {}

    result: dict[str, dict[str, list[tuple[int, int]]]] = {k: {} for k in base_tags}
    for r in range(mods.row_count):
        if mods.get_i32(r, 94) != domain:
            continue
        gen = mods.get_i32(r, 106)
        if gen not in (1, 2):  # 1=prefix, 2=suffix
            continue
        stat_idx = mods.get_u64(r, 30)
        if not (0 <= stat_idx < stats.row_count):
            continue
        stat_id = stats.read_string(stat_idx, 0) or ""
        if not stat_id:
            continue
        w_tag_idxs = _read_dat_array(mods, r, 158, fmt="Q", stride=16)
        weights = _read_dat_array(mods, r, 677, fmt="i", stride=4)
        if len(w_tag_idxs) != len(weights):
            continue
        w_tags = [
            (tags.read_string(ti, 0) or "") if 0 <= ti < tags.row_count else ""
            for ti in w_tag_idxs
        ]
        s_min, s_max = struct.unpack_from("<ii", mods.fixed_rows, r * mods.row_len + 126)
        rng = (min(s_min, s_max), max(s_min, s_max))
        for canon, allowed in base_tags.items():
            wt = next((w for t, w in zip(w_tags, weights) if t in allowed), 0)
            if wt > 0:
                result[canon].setdefault(stat_id, []).append(rng)

    return result if any(result.values()) else {}


def _clean_unmatched_close_brackets_zh(text: str) -> str:
    """清理游戏官方简/繁中 CSD 译文中偶发的孤立右方括号 `]`（如不稳定裂隙），同时保留所有成对 `[Key|Display]` 链接。"""
    out_lines: list[str] = []
    cur_lang = ""
    for line in text.splitlines(keepends=True):
        if line.startswith("description"):
            cur_lang = ""
        m_lang = _CSD_LANG_RE.match(line)
        if m_lang:
            cur_lang = m_lang.group(1)
        m_rec = _CSD_LINE_RE.match(line)
        if cur_lang in _CSD_CHINESE_LANGS and m_rec:
            content: list[str] = []
            depth = 0
            for ch in m_rec.group(3):
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    if depth == 0:
                        continue
                    depth -= 1
                content.append(ch)
            line = f'{m_rec.group(1)}{m_rec.group(2)} "{"".join(content)}"{m_rec.group(4)}{m_rec.group(5)}'
        out_lines.append(line)
    return "".join(out_lines)


def _format_tablet_csd_price_link(
    orig_inner: str,
    price_label: str,
    tier: str,
    stat_id: str,
    thresholds: PriceColorThresholds | None,
    *,
    colorize_affixes: bool = True,
    csd_mode: str = "color_and_tag",
) -> str:
    """将单条碑牌词缀渲染为 Ctrl+C 友好的 `[<color>{{价格}}|原词缀]`，同时完整兼容第三方 `<AT1>{{...}}` 样式。"""
    if csd_mode == "color_only":
        if not colorize_affixes or tier == "low":
            return orig_inner
        return style_price_text(orig_inner, tier, thresholds, csd=True)

    # 剥离内层 `[Key|Display]` 防止嵌套 `[` 破坏外层价格链接（保留外层所有 `<tag>{{...}}` 色彩！）
    flat = re.sub(r"\[([^\[\]|]+)(?:\|([^\[\]|]+))?\]", lambda m: m.group(2) or m.group(1), orig_inner)
    flat = flat.replace("]", "")
    if stat_id == "map_unstable_breach_enrage_x_additional_rare_monsters":
        flat = flat.replace("地圖內的不穩定裂痕會在穩定後生成", "不穩定裂痕在穩定後會生成")
    if "[" in flat or "|" in flat or any(ch in price_label for ch in '[]|"\r\n'):
        return orig_inner

    rendered_price = (
        style_price_text(price_label, tier, thresholds, csd=True)
        if colorize_affixes
        else price_label
    )
    return f"[{rendered_price}|{flat}]"


def validate_csd_block_counts(text: str) -> None:
    """严格核验 CSD 每个语言子块的条目计数，防止任何错位导致客户端加载异常。"""
    if any(ord(ch) < 32 and ch not in "\r\n\t" for ch in text):
        raise ValueError("Generated CSD contains invalid control characters")
    for block in _CSD_BLOCKS_RE.split(text):
        if not block.startswith("description"):
            continue
        lines = block.splitlines(keepends=True)
        bounds = [0] + [i for i, ln in enumerate(lines) if _CSD_LANG_RE.match(ln)] + [len(lines)]
        for i in range(len(bounds) - 1):
            sec = lines[bounds[i] : bounds[i + 1]]
            start = 2 if i == 0 else 1
            count = next((int(ln.strip()) for ln in sec[start:] if ln.strip().isdigit()), None)
            recs = sum(bool(_CSD_LINE_RE.match(ln)) for ln in sec)
            if count is None or count != recs:
                hdr = lines[1].strip() if len(lines) > 1 else "?"
                raise ValueError(f"CSD count mismatch on {hdr} section {i}: declared={count}, actual={recs}")


def _price_single_csd_block_for_tablet(
    block: str,
    stat_quotes: dict[str, dict[str, Any]],
    thresholds: PriceColorThresholds | None,
    *,
    colorize_affixes: bool = True,
    csd_mode: str = "color_and_tag",
    apply_english: bool = False,
) -> tuple[str, int]:
    """对单个 CSD description 块按指定碑牌底材的词缀报价改写中（及可选英）文分支。"""
    lines = block.splitlines(keepends=True)
    if len(lines) < 3 or not re.match(r"^\s*1\s+\S+\s*$", lines[1]):
        return block, 0
    stat_id = lines[1].split()[1]
    quote = stat_quotes.get(stat_id)
    if not quote:
        return block, 0

    price_label = str(quote.get("label") or "").strip()
    tier = str(quote.get("tier") or "low").strip()
    polarity = str(quote.get("polarity") or "pos").strip().lower()
    if not price_label:
        return block, 0

    sections: list[list[str]] = [[]]
    sec_names: list[str] = [""]
    for ln in lines:
        m_lg = _CSD_LANG_RE.match(ln)
        if m_lg:
            sec_names.append(m_lg.group(1))
            sections.append([])
        sections[-1].append(ln)

    # 检测部分国服第三方 V7.9/V9.x 功能补丁将默认段直接改成了纯中文且移除 lang 块
    en_recs = [m for ln in sections[0] if (m := _CSD_LINE_RE.match(ln))]
    chinese_default = (
        len(sections) == 1
        and bool(en_recs)
        and all(re.search(r"[\u3400-\u9fff]", m.group(3)) for m in en_recs)
    )

    changes = 0
    for sec_idx, sec in enumerate(sections):
        lang_name = sec_names[sec_idx]
        target_sec = (
            (chinese_default and sec_idx == 0)
            or (lang_name in _CSD_CHINESE_LANGS)
            or (apply_english and sec_idx == 0)
        )
        if not target_sec:
            continue

        for pos, ln in enumerate(sec):
            m = _CSD_LINE_RE.match(ln)
            if not m:
                continue
            indent, rng_tok, inner, suffix, eol = m.groups()
            s_low = suffix.lower()
            is_neg = ("#|-1" in rng_tok) or ("negate 1" in s_low)
            if polarity == "pos" and is_neg:
                continue
            if polarity == "neg" and not is_neg:
                continue
            new_inner = _format_tablet_csd_price_link(
                inner,
                price_label,
                tier,
                stat_id,
                thresholds,
                colorize_affixes=colorize_affixes,
                csd_mode=csd_mode,
            )
            if new_inner != inner:
                sec[pos] = f'{indent}{rng_tok} "{new_inner}"{suffix}{eol}'
                changes += 1

    if changes == 0:
        return block, 0
    return "".join("".join(s) for s in sections), changes


def build_isolated_tablet_resources(
    *,
    template_it_bytes: bytes,
    template_csd_bytes: bytes,
    map_csd_bytes: bytes | None = None,
    global_csd_bytes: bytes | None = None,
    per_tablet_quotes: dict[str, dict[str, dict[str, Any]]],
    spawnable_stats: dict[str, dict[str, list[tuple[int, int]]]] | None = None,
    thresholds: PriceColorThresholds | None = None,
    colorize_affixes: bool = True,
    csd_mode: str = "color_and_tag",
    apply_english: bool = False,
) -> tuple[dict[str, bytes], set[str], dict[str, int]]:
    """生成 8 种碑牌各自的私有 `.it` 与私有 `.csd` 字节映射。

    返回 `(virtual_path_to_bytes, active_lowercase_kinds, per_tablet_edit_counts)`。
    """
    it_text, it_enc, it_bom = _decode_text_resource(template_it_bytes)
    base_csd_text, csd_enc, csd_bom = _decode_text_resource(template_csd_bytes)
    orig_blocks = _CSD_BLOCKS_RE.split(base_csd_text)

    existing_stats: set[str] = set()
    for blk in orig_blocks:
        if blk.startswith("description"):
            blines = blk.splitlines()
            if len(blines) >= 2:
                existing_stats.add(blines[1].strip())

    # 仅按需从 map_stat_descriptions / stat_descriptions 摘取已绑定且在主表缺失的补充词缀块，避免膨胀！
    all_wanted_stats: set[str] = set()
    for qmap in per_tablet_quotes.values():
        all_wanted_stats.update(qmap.keys())

    supplements: list[tuple[str, str]] = []
    for raw_sup in (map_csd_bytes, global_csd_bytes):
        if not raw_sup:
            continue
        try:
            sup_txt, _, _ = _decode_text_resource(raw_sup)
        except Exception:
            continue
        for blk in _CSD_BLOCKS_RE.split(sup_txt):
            if not blk.startswith("description"):
                continue
            blines = blk.splitlines()
            if len(blines) < 2:
                continue
            hdr_key = blines[1].strip()
            parts = hdr_key.split()
            if len(parts) == 2 and parts[0] == "1" and parts[1] in all_wanted_stats and hdr_key not in existing_stats:
                existing_stats.add(hdr_key)
                supplements.append((parts[1], blk))

    out_files: dict[str, bytes] = {}
    active_kinds: set[str] = set()
    per_tablet_edits: dict[str, int] = {}

    for _meta_id, (canon, kind) in TABLET_META_SPECS.items():
        quotes_raw = per_tablet_quotes.get(canon) or per_tablet_quotes.get(kind) or {}
        if not quotes_raw:
            continue

        # 若已从当前客户端 Mods/Stats/Tags 提取出真实可生成词缀集合，严格过滤仅保留该底材能出的词缀！
        if spawnable_stats and canon in spawnable_stats and spawnable_stats[canon]:
            allowed_sids = set(spawnable_stats[canon].keys())
            quotes = {sid: q for sid, q in quotes_raw.items() if sid in allowed_sids}
            if not quotes:
                quotes = dict(quotes_raw)
        else:
            quotes = dict(quotes_raw)

        out_blocks: list[str] = []
        edits = 0
        for blk in orig_blocks:
            mod_blk, cnt = _price_single_csd_block_for_tablet(
                blk,
                quotes,
                thresholds,
                colorize_affixes=colorize_affixes,
                csd_mode=csd_mode,
                apply_english=apply_english,
            )
            out_blocks.append(mod_blk)
            edits += cnt

        for sup_sid, sup_blk in supplements:
            if sup_sid not in quotes:
                continue
            mod_blk, cnt = _price_single_csd_block_for_tablet(
                sup_blk,
                quotes,
                thresholds,
                colorize_affixes=colorize_affixes,
                csd_mode=csd_mode,
                apply_english=apply_english,
            )
            if cnt > 0:
                out_blocks.append(mod_blk)
                edits += cnt

        if edits == 0:
            continue

        final_csd = _clean_unmatched_close_brackets_zh("".join(out_blocks))
        validate_csd_block_counts(final_csd)

        csd_vpath = f"data/statdescriptions/poe2lab/{kind}_tablet_stat_descriptions.csd"
        it_vpath = f"metadata/items/toweraugments/poe2lab/{kind}.it"
        new_it, repl_cnt = re.subn(
            r"(?i)data/statdescriptions/tablet_stat_descriptions\.csd",
            csd_vpath,
            it_text,
        )
        if repl_cnt != 1:
            continue

        out_files[csd_vpath] = csd_bom + final_csd.encode(csd_enc)
        out_files[it_vpath] = it_bom + new_it.encode(it_enc)
        active_kinds.add(kind)
        per_tablet_edits[canon] = edits

    return out_files, active_kinds, per_tablet_edits


# =========================================================================
# 4. 离线/本地保底的 8 大碑牌分底材差异化词缀报价生成器（后端不可达时兜底）
# =========================================================================

# 8 种碑牌对共用高价值词缀的真实市场差异倍率（例如祭祀的怪物效用/重骰远贵于辐照/神庙！）
_SHARED_STAT_TABLET_MULT: dict[str, dict[str, float]] = {
    "map_monster_potency_+%": {
        "Ritual": 1.75, "Breach": 1.35, "Delirium": 1.25, "Expedition": 1.15,
        "Overseer": 1.30, "Abyss": 1.15, "Irradiated": 0.90, "Temple": 0.85,
    },
    "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": {
        "Ritual": 1.45, "Breach": 1.50, "Delirium": 1.35, "Expedition": 1.10,
        "Overseer": 1.25, "Abyss": 1.20, "Irradiated": 1.00, "Temple": 0.85,
    },
    "map_item_drop_rarity_+%": {
        "Ritual": 1.40, "Breach": 1.45, "Delirium": 1.30, "Expedition": 1.10,
        "Overseer": 1.35, "Abyss": 1.15, "Irradiated": 1.00, "Temple": 0.90,
    },
    "map_item_drop_quantity_+%": {
        "Ritual": 1.55, "Breach": 1.60, "Delirium": 1.40, "Expedition": 1.20,
        "Overseer": 1.35, "Abyss": 1.25, "Irradiated": 1.05, "Temple": 0.95,
    },
    "map_pack_size_+%": {
        "Ritual": 1.45, "Breach": 1.35, "Delirium": 1.25, "Expedition": 1.15,
        "Overseer": 1.10, "Abyss": 1.15, "Irradiated": 0.95, "Temple": 0.85,
    },
    "map_experience_gain_+%": {
        "Ritual": 0.90, "Breach": 1.30, "Delirium": 1.20, "Expedition": 0.85,
        "Overseer": 1.05, "Abyss": 1.00, "Irradiated": 1.25, "Temple": 0.80,
    },
}


def build_per_tablet_affix_quotes(
    *,
    tablet_market: dict[str, Any] | None,
    fallback_stat_meta: dict[str, tuple[str, str, str, float, float, str]],
    d2e: float,
    d2c: float,
    format_price_fn: Any,
    thresholds: PriceColorThresholds,
    currency_cfg: dict[str, Any] | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """合并后端 `/api/workshop/tablet_prices` 真实分底材行情与本地 8 底材差异化保底矩阵，输出统一报价字典。"""
    scale = max(0.5, float(d2e or 180.0) / 180.0)
    srv_affixes = (tablet_market or {}).get("affix_prices") if isinstance(tablet_market, dict) else None
    out: dict[str, dict[str, dict[str, Any]]] = {}

    for _meta_id, (canon, _kind) in TABLET_META_SPECS.items():
        qmap: dict[str, dict[str, Any]] = {}
        # 1) 本地 86 条活跃词缀 × 8 底材差异倍率保底
        for sid, (_tcode, _clr, _lbl, lo_ex, hi_ex, pol) in fallback_stat_meta.items():
            mult = (_SHARED_STAT_TABLET_MULT.get(sid) or {}).get(canon, 1.0)
            lo_v = max(1.0, lo_ex * scale * mult)
            hi_v = max(lo_v, hi_ex * scale * mult)
            lo_s = format_price_fn(lo_v, d2e=d2e, d2c=d2c, min_exalted=1.0, currency_cfg=currency_cfg)
            hi_s = format_price_fn(hi_v, d2e=d2e, d2c=d2c, min_exalted=1.0, currency_cfg=currency_cfg)
            if not lo_s:
                continue
            label = f"{lo_s}~{hi_s}" if (hi_s and hi_s != lo_s) else lo_s
            mid_ex = math.sqrt(lo_v * hi_v)
            qmap[sid] = {
                "label": label,
                "mid_ex": mid_ex,
                "tier": classify_price_tier(mid_ex, thresholds),
                "polarity": pol,
                "source": "calibrated_per_tablet",
            }

        # 2) 若后端提供了该底材的真实分底材实时行情，优先覆盖！
        if isinstance(srv_affixes, dict):
            srv_for_tab = srv_affixes.get(canon) or srv_affixes.get(canon.lower()) or {}
            if isinstance(srv_for_tab, dict):
                for sid, rec in srv_for_tab.items():
                    if not isinstance(rec, dict):
                        continue
                    lo_ex = float(rec.get("lo_ex") or rec.get("exalted") or 0.0)
                    hi_ex = float(rec.get("hi_ex") or lo_ex)
                    if lo_ex <= 0.0 and float(rec.get("divine") or 0.0) > 0.0:
                        lo_ex = float(rec["divine"]) * max(20.0, d2e)
                        hi_ex = float(rec.get("hi_divine") or rec["divine"]) * max(20.0, d2e)
                    if lo_ex <= 0.0:
                        continue
                    hi_ex = max(lo_ex, hi_ex)
                    lo_s = format_price_fn(lo_ex, d2e=d2e, d2c=d2c, min_exalted=1.0, currency_cfg=currency_cfg)
                    hi_s = format_price_fn(hi_ex, d2e=d2e, d2c=d2c, min_exalted=1.0, currency_cfg=currency_cfg)
                    if not lo_s:
                        continue
                    star = "*" if rec.get("low_sample") else ""
                    label = (f"{lo_s}~{hi_s}" if (hi_s and hi_s != lo_s) else lo_s) + star
                    mid_ex = math.sqrt(lo_ex * hi_ex)
                    qmap[sid] = {
                        "label": label,
                        "mid_ex": mid_ex,
                        "tier": classify_price_tier(mid_ex, thresholds),
                        "polarity": str(rec.get("polarity") or (qmap.get(sid) or {}).get("polarity") or "pos"),
                        "source": str(rec.get("source") or "server_tablet_market"),
                    }
        out[canon] = qmap
    return out
