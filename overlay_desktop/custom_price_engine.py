"""流放实验室桌面悬浮助手 · 自定义物价与汇率统一引擎（双服隔离、纯标准库实现）。

数据持久化于 `cfg["price_patch_options"]["custom_prices"]`，按 `"cn"` / `"global"` 分区隔离存储：
- 4 层优先级：
  1. `custom_item`：单品覆盖（支持 D / C / E 任意单位；`value == 0` 显式表示零价值/屏蔽显价标签；支持用户手动新增冷门/未收录物品）
  2. `custom_category`：品类倍率（`category_mults[category] * global_mult`）
  3. `custom_rate`：自定义基础汇率（`de_rate` / `dc_rate` / `Divine Orb` / `Chaos Orb`）或全局倍率（`global_mult != 1.0`）
  4. `global_ref`：默认参考国际服实时物价
"""
from __future__ import annotations

import math
import re
from typing import Any

MAX_CUSTOM_PRICE_ITEMS = 2000
MAX_CUSTOM_CATEGORIES = 200
MIN_MULT = 0.05
MAX_MULT = 20.0
MAX_ITEM_VALUE = 1_000_000.0
MAX_RATE_VALUE = 100_000.0

TOP25_CN_HOT_ITEMS_EN: tuple[str, ...] = (
    "Divine Orb",
    "Chaos Orb",
    "Exalted Orb",
    "Mirror of Kalandra",
    "Hinekora's Lock",
    "Orb of Annulment",
    "Fracturing Orb",
    "Perfect Jeweller's Orb",
    "Greater Jeweller's Orb",
    "Perfect Exalted Orb",
    "Perfect Chaos Orb",
    "Vaal Orb",
    "Orb of Alchemy",
    "Regal Orb",
    "Gemcutter's Prism",
    "Omen of Whittling",
    "Omen of Light",
    "Omen of Sinistral Erasure",
    "Omen of Dextral Erasure",
    "Undying Hide",
    "Sovereign Iron",
    "Eternal Gold",
    "Breach Tablet",
    "Ritual Tablet",
    "Delirium Tablet",
)

# 繁简高频游戏用字归一化映射，避免繁/简写法差异导致匹配漏项
_TC_TO_SC_TRANS = str.maketrans(
    "聖寶鏡階換獵師靈儀預鑄熔爐銘記鎖髮辮機會瓦爾剝離無破潰裂珠稜鐵黃永恆碑遺跡驚悸隙探險點幣藝匠飾鍊環鎧護靴頭盔雙單傳奇暗金",
    "圣宝镜阶换猎师灵仪预铸熔炉铭记锁发辫机会瓦尔剥离无破溃裂珠棱铁黄永恒碑遗迹惊悸隙探险点币艺匠饰链环铠护靴头盔双单传奇暗金",
)

_NORM_STRIP_RE = re.compile(r"[\s\(\)（）\[\]【】\{\}<>·•\.\-_'’\"`~,，:：;/\\]+")

_WAYSTONE_TIER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"waystone\s*(?:\(\s*)?tier\s*(\d{1,2})\s*\)?", re.IGNORECASE),
    re.compile(r"(?:引路石|换界石|換界石)\s*(?:[\(（]\s*)?(?:第?\s*)?(\d{1,2})\s*[阶階]?\s*[\)）]?", re.IGNORECASE),
    re.compile(r"(\d{1,2})\s*[阶階]\s*(?:引路石|换界石|換界石)", re.IGNORECASE),
    re.compile(r"^t\s*(\d{1,2})$", re.IGNORECASE),
)

_CORE_ITEM_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("Divine Orb", "神圣石", "神聖石"),
    ("Chaos Orb", "混沌石"),
    ("Exalted Orb", "崇高石"),
    ("Mirror of Kalandra", "卡兰德的魔镜", "卡蘭德的魔鏡"),
    ("Hinekora's Lock", "辛格拉的发辫", "辛格拉的髮辮", "希涅科拉的发辫", "希涅科拉的锁"),
    ("Orb of Annulment", "剥离石", "剝離石", "无效石", "無效石"),
    ("Fracturing Orb", "破溃宝珠", "破裂宝珠", "破裂寶珠"),
    ("Perfect Jeweller's Orb", "完美工匠石"),
    ("Greater Jeweller's Orb", "高等工匠石", "高阶工匠石", "高階工匠石"),
    ("Lesser Jeweller's Orb", "低等工匠石", "低阶工匠石", "低階工匠石"),
    ("Perfect Exalted Orb", "完美崇高石"),
    ("Perfect Chaos Orb", "完美混沌石"),
    ("Orb of Chance", "机会石", "機會石"),
    ("Vaal Orb", "瓦尔宝珠", "瓦爾寶珠", "瓦尔石", "瓦爾石"),
    ("Orb of Alchemy", "点金石", "點金石"),
    ("Regal Orb", "富豪石"),
    ("Gemcutter's Prism", "宝石匠的棱镜", "寶石匠的稜鏡"),
    ("Breach Tablet", "裂隙先驱碑牌", "裂隙碑牌", "裂隙石板"),
    ("Ritual Tablet", "仪式先驱碑牌", "仪式碑牌", "仪式石板", "祭祀先驱碑牌", "祭祀碑牌"),
    ("Delirium Tablet", "惊悸先驱碑牌", "惊悸碑牌", "惊悸石板", "谵妄先驱碑牌", "谵妄碑牌", "谵妄石板"),
)


def normalize_price_item_key(name: str) -> str:
    """将中英文物品名归一化为稳定匹配键（去空格、括号、标点并繁转简）。"""
    s = str(name or "").strip().translate(_TC_TO_SC_TRANS).lower()
    if not s:
        return ""
    return _NORM_STRIP_RE.sub("", s)


def parse_waystone_tier(name: str) -> int | None:
    """识别 `Waystone (Tier 15)` / `引路石 (15 阶)` / `引路石(15阶)` / `T15` 等写法中的阶数 (1..16)。"""
    s = str(name or "").strip()
    if not s:
        return None
    for pat in _WAYSTONE_TIER_PATTERNS:
        m = pat.search(s)
        if m:
            try:
                tier = int(m.group(1))
                if 1 <= tier <= 16:
                    return tier
            except Exception:
                continue
    return None


def _build_core_alias_map() -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {}
    for grp in _CORE_ITEM_ALIAS_GROUPS:
        norm_grp = tuple(dict.fromkeys(k for k in (normalize_price_item_key(x) for x in grp) if k))
        for nk in norm_grp:
            out[nk] = norm_grp
    return out


_CORE_ALIAS_BY_NORM: dict[str, tuple[str, ...]] = _build_core_alias_map()
_DIVINE_NORM_KEYS: frozenset[str] = frozenset(_CORE_ALIAS_BY_NORM.get(normalize_price_item_key("Divine Orb"), ()))
_CHAOS_NORM_KEYS: frozenset[str] = frozenset(_CORE_ALIAS_BY_NORM.get(normalize_price_item_key("Chaos Orb"), ()))
_EXALTED_NORM_KEYS: frozenset[str] = frozenset(_CORE_ALIAS_BY_NORM.get(normalize_price_item_key("Exalted Orb"), ()))


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        if math.isnan(v) or math.isinf(v):
            return default
        return v
    except Exception:
        return default


def _safe_ts(val: Any) -> int | float:
    v = _safe_float(val, 0.0)
    if v <= 0.0:
        return 0
    if abs(v - round(v)) < 1e-6:
        return int(round(v))
    return round(v, 3)


def _normalize_unit(raw_unit: Any) -> str:
    u = str(raw_unit or "E").strip().upper()
    if u in ("D", "DIV", "DIVINE", "神圣", "神聖", "神圣石", "神聖石"):
        return "D"
    if u in ("C", "CH", "CHAOS", "混沌", "混沌石"):
        return "C"
    if u in ("E", "EX", "EXA", "EXALTED", "崇高", "崇高石"):
        return "E"
    return "E"


def DEFAULT_REALM_CUSTOM_PRICES(enabled: bool = True) -> dict[str, Any]:
    """返回单个服区的默认自定义物价结构。"""
    return {
        "enabled": bool(enabled),
        "de_rate": 0,
        "dc_rate": 0,
        "global_mult": 1.0,
        "category_mults": {},
        "items": {},
        "updated_at": 0,
    }


def DEFAULT_CUSTOM_PRICES_CFG() -> dict[str, Any]:
    """返回完整的双服自定义物价默认配置。"""
    return {
        "cn": DEFAULT_REALM_CUSTOM_PRICES(True),
        "global": DEFAULT_REALM_CUSTOM_PRICES(False),
    }


def sanitize_realm_custom_prices(raw: Any, *, default_enabled: bool = True) -> dict[str, Any]:
    """严格清洗单个服区的自定义物价配置，保留合法字段与最多 2,000 条单品覆盖。"""
    if not isinstance(raw, dict):
        return DEFAULT_REALM_CUSTOM_PRICES(default_enabled)

    enabled = bool(raw.get("enabled", default_enabled))

    de_raw = _safe_float(raw.get("de_rate"), 0.0)
    de_rate: int | float = 0 if de_raw <= 1.0 else round(min(MAX_RATE_VALUE, de_raw), 2)
    if isinstance(de_rate, float) and abs(de_rate - round(de_rate)) < 1e-6:
        de_rate = int(round(de_rate))

    dc_raw = _safe_float(raw.get("dc_rate"), 0.0)
    dc_rate: int | float = 0 if dc_raw <= 1.0 else round(min(MAX_RATE_VALUE, dc_raw), 2)
    if isinstance(dc_rate, float) and abs(dc_rate - round(dc_rate)) < 1e-6:
        dc_rate = int(round(dc_rate))

    gm_raw = _safe_float(raw.get("global_mult"), 1.0)
    if gm_raw <= 0.0:
        gm_raw = 1.0
    global_mult = round(max(MIN_MULT, min(MAX_MULT, gm_raw)), 4)

    clean_cats: dict[str, float] = {}
    raw_cats = raw.get("category_mults")
    if isinstance(raw_cats, dict):
        for ck, cv in raw_cats.items():
            if len(clean_cats) >= MAX_CUSTOM_CATEGORIES:
                break
            ks = str(ck or "").strip()[:64]
            if not ks:
                continue
            fv = _safe_float(cv, -1.0)
            if fv <= 0.0:
                continue
            clean_cats[ks] = round(max(MIN_MULT, min(MAX_MULT, fv)), 4)

    clean_items: dict[str, dict[str, Any]] = {}
    raw_items = raw.get("items")
    if isinstance(raw_items, dict):
        for ik, iv in raw_items.items():
            if len(clean_items) >= MAX_CUSTOM_PRICE_ITEMS:
                break
            key = str(ik or "").strip()[:120]
            if not key or not isinstance(iv, dict):
                continue
            raw_val = iv.get("value")
            if raw_val is None or raw_val == "":
                continue
            val_f = _safe_float(raw_val, -1.0)
            if val_f < 0.0:
                continue
            val_f = round(min(MAX_ITEM_VALUE, val_f), 4)
            unit = _normalize_unit(iv.get("unit"))
            name_cn = str(iv.get("name_cn") or "").strip()[:120]
            name_en = str(iv.get("name_en") or "").strip()[:120]
            if not name_cn and not name_en:
                if key.isascii():
                    name_en = key
                else:
                    name_cn = key
            entry: dict[str, Any] = {
                "value": val_f,
                "unit": unit,
                "name_cn": name_cn,
                "name_en": name_en,
                "custom": bool(iv.get("custom", False)),
                "updated_at": _safe_ts(iv.get("updated_at")),
            }
            cat_str = str(iv.get("category") or "").strip()[:64]
            if cat_str:
                entry["category"] = cat_str
            clean_items[key] = entry

    return {
        "enabled": enabled,
        "de_rate": de_rate,
        "dc_rate": dc_rate,
        "global_mult": global_mult,
        "category_mults": clean_cats,
        "items": clean_items,
        "updated_at": _safe_ts(raw.get("updated_at")),
    }


def sanitize_custom_prices_cfg(raw: Any) -> dict[str, Any]:
    """清洗双服自定义物价顶层配置，始终返回完整的 `{"cn": ..., "global": ...}`。"""
    if not isinstance(raw, dict):
        return DEFAULT_CUSTOM_PRICES_CFG()

    if "cn" in raw or "global" in raw:
        return {
            "cn": sanitize_realm_custom_prices(raw.get("cn"), default_enabled=True),
            "global": sanitize_realm_custom_prices(raw.get("global"), default_enabled=False),
        }

    # 兼容直接传入单服配置结构的情况：归入 cn 槽位，global 保持默认关闭
    if any(k in raw for k in ("items", "de_rate", "dc_rate", "global_mult", "category_mults", "enabled")):
        return {
            "cn": sanitize_realm_custom_prices(raw, default_enabled=True),
            "global": DEFAULT_REALM_CUSTOM_PRICES(False),
        }

    return DEFAULT_CUSTOM_PRICES_CFG()


def get_realm_custom_prices(cfg_or_ppo: Any, realm: str = "cn") -> dict[str, Any]:
    """兼容从 `ConfigStore`、`price_patch_options`、`custom_prices` 或单服 dict 中提取指定服区的自定义物价配置。"""
    r = "cn" if str(realm or "cn").strip().lower() in ("cn", "cn_zh") else "global"
    default_en = r == "cn"
    if cfg_or_ppo is None:
        return DEFAULT_REALM_CUSTOM_PRICES(default_en)

    raw_cp: Any = None
    if not isinstance(cfg_or_ppo, dict) and hasattr(cfg_or_ppo, "get"):
        try:
            ppo = cfg_or_ppo.get("price_patch_options")
        except Exception:
            ppo = None
        if isinstance(ppo, dict):
            raw_cp = ppo.get("custom_prices")
    elif isinstance(cfg_or_ppo, dict):
        if "price_patch_options" in cfg_or_ppo and isinstance(cfg_or_ppo.get("price_patch_options"), dict):
            raw_cp = cfg_or_ppo["price_patch_options"].get("custom_prices")
        elif "custom_prices" in cfg_or_ppo:
            raw_cp = cfg_or_ppo.get("custom_prices")
        elif "cn" in cfg_or_ppo or "global" in cfg_or_ppo:
            raw_cp = cfg_or_ppo
        elif any(k in cfg_or_ppo for k in ("items", "de_rate", "dc_rate", "global_mult", "category_mults", "enabled")):
            return sanitize_realm_custom_prices(cfg_or_ppo, default_enabled=default_en)

    return sanitize_custom_prices_cfg(raw_cp)[r]


def _extract_effective_realm_cp(realm_cp: Any) -> tuple[dict[str, Any], bool, bool]:
    """返回 `(sanitized_cp, is_enabled, explicitly_disabled)`。"""
    if not isinstance(realm_cp, dict) or not realm_cp:
        return DEFAULT_REALM_CUSTOM_PRICES(False), False, False
    explicitly_disabled = ("enabled" in realm_cp) and (not bool(realm_cp.get("enabled")))
    cp = sanitize_realm_custom_prices(realm_cp, default_enabled=True)
    return cp, bool(cp.get("enabled")), explicitly_disabled


class _CustomItemsIndex:
    """为 `realm_cp["items"]` 构建 O(1) 精确/大小写/归一化/别名/引路石阶数索引。"""

    __slots__ = ("exact", "lower", "norm", "waystone_tier")

    def __init__(self, items_map: dict[str, dict[str, Any]]):
        self.exact: dict[str, tuple[str, dict[str, Any]]] = {}
        self.lower: dict[str, tuple[str, dict[str, Any]]] = {}
        self.norm: dict[str, tuple[str, dict[str, Any]]] = {}
        self.waystone_tier: dict[int, tuple[str, dict[str, Any]]] = {}

        for key, entry in (items_map or {}).items():
            if not isinstance(entry, dict):
                continue
            pair = (key, entry)
            self.exact.setdefault(key, pair)

            cands = (
                key,
                str(entry.get("name_en") or "").strip(),
                str(entry.get("name_cn") or "").strip(),
            )
            for c in cands:
                if not c:
                    continue
                cl = c.lower()
                self.lower.setdefault(cl, pair)
                nk = normalize_price_item_key(c)
                if nk:
                    self.norm.setdefault(nk, pair)
                    for al in _CORE_ALIAS_BY_NORM.get(nk, ()):
                        self.norm.setdefault(al, pair)
                tier = parse_waystone_tier(c)
                if tier is not None:
                    self.waystone_tier.setdefault(tier, pair)

    def lookup(self, *names: str) -> tuple[str, dict[str, Any]] | None:
        clean_names = [str(n or "").strip() for n in names if str(n or "").strip()]
        if not clean_names:
            return None
        for nm in clean_names:
            hit = self.exact.get(nm)
            if hit is not None:
                return hit
        for nm in clean_names:
            hit = self.lower.get(nm.lower())
            if hit is not None:
                return hit
        for nm in clean_names:
            nk = normalize_price_item_key(nm)
            if not nk:
                continue
            hit = self.norm.get(nk)
            if hit is not None:
                return hit
            for al in _CORE_ALIAS_BY_NORM.get(nk, ()):
                hit = self.norm.get(al)
                if hit is not None:
                    return hit
        for nm in clean_names:
            tier = parse_waystone_tier(nm)
            if tier is not None:
                hit = self.waystone_tier.get(tier)
                if hit is not None:
                    return hit
        return None


def find_custom_item_override(realm_cp: dict[str, Any] | None, *names: str) -> tuple[str, dict[str, Any]] | None:
    """在启用中的 `realm_cp["items"]` 中查找匹配的单品覆盖，未命中或未启用返回 `None`。"""
    cp, is_enabled, _ = _extract_effective_realm_cp(realm_cp)
    if not is_enabled or not cp["items"]:
        return None
    idx = _CustomItemsIndex(cp["items"])
    return idx.lookup(*names)


def _entry_to_prices(entry: dict[str, Any], d2e: float, d2c: float) -> tuple[float, float, float, bool]:
    val = _safe_float(entry.get("value"), 0.0)
    if val <= 0.0:
        return 0.0, 0.0, 0.0, True
    unit = _normalize_unit(entry.get("unit"))
    d2e_safe = max(1e-6, float(d2e))
    d2c_safe = max(1e-6, float(d2c))
    if unit == "D":
        div_v = val
        ex_v = div_v * d2e_safe
        ch_v = div_v * d2c_safe
    elif unit == "C":
        ch_v = val
        div_v = ch_v / d2c_safe
        ex_v = div_v * d2e_safe
    else:
        ex_v = val
        div_v = ex_v / d2e_safe
        ch_v = div_v * d2c_safe
    return round(div_v, 4), round(ch_v, 2), round(ex_v, 2), False


def _lookup_category_mult(category: str, cat_mults: dict[str, float]) -> float | None:
    if not category or not cat_mults:
        return None
    cat_s = str(category).strip()
    if cat_s in cat_mults:
        return cat_mults[cat_s]
    cat_low = cat_s.lower()
    cat_nk = normalize_price_item_key(cat_s)
    for k, v in cat_mults.items():
        if k.lower() == cat_low or (cat_nk and normalize_price_item_key(k) == cat_nk):
            return v
    return None


def resolve_effective_custom_rates(
    intl_de: float,
    intl_dc: float,
    realm_cp: dict[str, Any] | None,
    legacy_cn_de: float = 0.0,
    *,
    _idx: _CustomItemsIndex | None = None,
) -> tuple[float, float, bool]:
    """解析生效的 `(d2e, d2c, is_custom_rate)`。

    优先级：
    - `d2e`：`items["Divine Orb"]`（unit=="E" 且 value>1） > `de_rate`（>1） > `legacy_cn_de`（>10） > `intl_de`
    - `d2c`：`dc_rate`（>1） > `items["Chaos Orb"]` 推导（`d2e / chaos_ex` 或 `1 / chaos_div`） > `items["Divine Orb"]`（unit=="C" 且 value>1） > `intl_dc`
    """
    base_de = max(1.0, _safe_float(intl_de, 180.0) or 180.0)
    base_dc = max(1.0, _safe_float(intl_dc, 60.0) or 60.0)
    legacy_de = _safe_float(legacy_cn_de, 0.0)

    cp, is_enabled, explicitly_disabled = _extract_effective_realm_cp(realm_cp)
    if not is_enabled:
        if (not explicitly_disabled) and legacy_de > 10.0:
            return round(min(MAX_RATE_VALUE, legacy_de), 4), round(base_dc, 4), True
        return round(base_de, 4), round(base_dc, 4), False

    idx = _idx if _idx is not None else _CustomItemsIndex(cp["items"])
    div_hit = idx.lookup("Divine Orb", "神圣石")
    chaos_hit = idx.lookup("Chaos Orb", "混沌石")

    # 1) d2e 优先级
    d2e = base_de
    custom_de = False
    if div_hit is not None:
        _, div_entry = div_hit
        div_val = _safe_float(div_entry.get("value"), 0.0)
        if _normalize_unit(div_entry.get("unit")) == "E" and div_val > 1.0:
            d2e = div_val
            custom_de = True
    if not custom_de and _safe_float(cp.get("de_rate"), 0.0) > 1.0:
        d2e = _safe_float(cp.get("de_rate"), base_de)
        custom_de = True
    if not custom_de and legacy_de > 10.0:
        d2e = min(MAX_RATE_VALUE, legacy_de)
        custom_de = True

    # 2) d2c 优先级
    d2c = base_dc
    custom_dc = False
    if _safe_float(cp.get("dc_rate"), 0.0) > 1.0:
        d2c = _safe_float(cp.get("dc_rate"), base_dc)
        custom_dc = True
    elif chaos_hit is not None:
        _, ch_entry = chaos_hit
        ch_val = _safe_float(ch_entry.get("value"), 0.0)
        ch_unit = _normalize_unit(ch_entry.get("unit"))
        if ch_val > 0.0:
            if ch_unit == "E":
                derived = d2e / ch_val
                if derived > 0.01:
                    d2c = min(MAX_RATE_VALUE, derived)
                    custom_dc = True
            elif ch_unit == "D":
                derived = 1.0 / ch_val
                if derived > 0.01:
                    d2c = min(MAX_RATE_VALUE, derived)
                    custom_dc = True
    if not custom_dc and div_hit is not None:
        _, div_entry = div_hit
        div_val = _safe_float(div_entry.get("value"), 0.0)
        if _normalize_unit(div_entry.get("unit")) == "C" and div_val > 1.0:
            d2c = div_val
            custom_dc = True

    return round(d2e, 4), round(d2c, 4), bool(custom_de or custom_dc)


def resolve_item_price_with_custom(
    item_en: str | None,
    item_cn: str | None,
    category: str | None,
    raw_div: float | None,
    raw_ex: float | None,
    *,
    intl_de: float,
    intl_dc: float,
    realm_cp: dict[str, Any] | None,
    legacy_cn_de: float = 0.0,
    legacy_cn_mult: float = 1.0,
    _idx: _CustomItemsIndex | None = None,
    _rates_override: tuple[float, float, bool] | None = None,
) -> dict[str, Any]:
    """按 4 层优先级解析单品最终价格，返回 `{divine, chaos, exalted, source, is_custom, suppressed, is_zero_override, d2e, d2c}`。"""
    base_intl_de = max(1.0, _safe_float(intl_de, 180.0) or 180.0)
    base_intl_dc = max(1.0, _safe_float(intl_dc, 60.0) or 60.0)
    rd = max(0.0, _safe_float(raw_div, 0.0))
    re_v = max(0.0, _safe_float(raw_ex, 0.0))
    if rd <= 0.0 and re_v > 0.0:
        rd = re_v / base_intl_de

    cp, is_enabled, explicitly_disabled = _extract_effective_realm_cp(realm_cp)
    if not is_enabled:
        if (not explicitly_disabled) and (
            _safe_float(legacy_cn_de, 0.0) > 10.0 or abs(_safe_float(legacy_cn_mult, 1.0) - 1.0) > 1e-6
        ):
            d2e_leg, d2c_leg, leg_custom_rate = resolve_effective_custom_rates(
                base_intl_de, base_intl_dc, None, legacy_cn_de=legacy_cn_de
            )
            leg_mult = max(MIN_MULT, min(MAX_MULT, _safe_float(legacy_cn_mult, 1.0) or 1.0))
            if leg_custom_rate or abs(leg_mult - 1.0) > 1e-6:
                eff_d = rd * leg_mult
                eff_e = eff_d * d2e_leg
                eff_c = eff_d * d2c_leg
                return {
                    "divine": round(eff_d, 4),
                    "chaos": round(eff_c, 2),
                    "exalted": round(eff_e, 2),
                    "source": "custom_rate",
                    "is_custom": True,
                    "suppressed": False,
                    "is_zero_override": False,
                    "d2e": d2e_leg,
                    "d2c": d2c_leg,
                }
        eff_e = re_v if re_v > 0.0 else (rd * base_intl_de)
        eff_c = rd * base_intl_dc
        return {
            "divine": round(rd, 4),
            "chaos": round(eff_c, 2),
            "exalted": round(eff_e, 2),
            "source": "global_ref",
            "is_custom": False,
            "suppressed": False,
            "is_zero_override": False,
            "d2e": round(base_intl_de, 4),
            "d2c": round(base_intl_dc, 4),
        }

    idx = _idx if _idx is not None else _CustomItemsIndex(cp["items"])
    if _rates_override is not None:
        d2e, d2c, is_custom_rate = _rates_override
    else:
        d2e, d2c, is_custom_rate = resolve_effective_custom_rates(
            base_intl_de, base_intl_dc, cp, legacy_cn_de=legacy_cn_de, _idx=idx
        )

    # Layer 1: 单品精确/归一化/别名/引路石阶数覆盖
    item_hit = idx.lookup(str(item_en or ""), str(item_cn or ""))
    if item_hit is not None:
        _, entry = item_hit
        div_v, ch_v, ex_v, suppressed = _entry_to_prices(entry, d2e, d2c)
        return {
            "divine": div_v,
            "chaos": ch_v,
            "exalted": ex_v,
            "source": "custom_item",
            "is_custom": True,
            "suppressed": suppressed,
            "is_zero_override": suppressed,
            "d2e": d2e,
            "d2c": d2c,
        }

    g_mult = _safe_float(cp.get("global_mult"), 1.0)
    if abs(g_mult - 1.0) <= 1e-6:
        leg_m = _safe_float(legacy_cn_mult, 1.0)
        if abs(leg_m - 1.0) > 1e-6:
            g_mult = max(MIN_MULT, min(MAX_MULT, leg_m))

    nk_en = normalize_price_item_key(str(item_en or ""))
    nk_cn = normalize_price_item_key(str(item_cn or ""))
    is_divine_self = (nk_en in _DIVINE_NORM_KEYS) or (nk_cn in _DIVINE_NORM_KEYS)
    is_chaos_self = (nk_en in _CHAOS_NORM_KEYS) or (nk_cn in _CHAOS_NORM_KEYS)
    is_exalted_self = (nk_en in _EXALTED_NORM_KEYS) or (nk_cn in _EXALTED_NORM_KEYS)

    # Layer 2: 品类倍率（category_mults[category] * global_mult）
    cat_mult = _lookup_category_mult(str(category or ""), cp["category_mults"])
    if cat_mult is not None and abs(cat_mult - 1.0) > 1e-6 and not (is_divine_self or is_chaos_self or is_exalted_self):
        eff_div = rd * cat_mult * g_mult
        eff_ex = eff_div * d2e
        eff_ch = eff_div * d2c
        return {
            "divine": round(eff_div, 4),
            "chaos": round(eff_ch, 2),
            "exalted": round(eff_ex, 2),
            "source": "custom_category",
            "is_custom": True,
            "suppressed": False,
            "is_zero_override": False,
            "d2e": d2e,
            "d2c": d2c,
        }

    # Layer 3: 自定义基础汇率或全局倍率
    if is_custom_rate or abs(g_mult - 1.0) > 1e-6:
        if is_divine_self:
            eff_div = 1.0
            eff_ex = d2e
            eff_ch = d2c
        elif is_chaos_self:
            eff_ch = 1.0
            eff_div = 1.0 / max(1e-6, d2c)
            eff_ex = d2e / max(1e-6, d2c)
        elif is_exalted_self:
            eff_ex = 1.0
            eff_div = 1.0 / max(1e-6, d2e)
            eff_ch = d2c / max(1e-6, d2e)
        else:
            eff_div = rd * g_mult
            eff_ex = eff_div * d2e
            eff_ch = eff_div * d2c
        return {
            "divine": round(eff_div, 4),
            "chaos": round(eff_ch, 2),
            "exalted": round(eff_ex, 2),
            "source": "custom_rate",
            "is_custom": True,
            "suppressed": False,
            "is_zero_override": False,
            "d2e": d2e,
            "d2c": d2c,
        }

    # Layer 4: 默认国际服参考
    eff_ex = re_v if re_v > 0.0 else (rd * d2e)
    eff_ch = rd * d2c
    return {
        "divine": round(rd, 4),
        "chaos": round(eff_ch, 2),
        "exalted": round(eff_ex, 2),
        "source": "global_ref",
        "is_custom": False,
        "suppressed": False,
        "is_zero_override": False,
        "d2e": d2e,
        "d2c": d2c,
    }


def build_effective_market_items(
    raw_items: list[dict[str, Any]] | None,
    *,
    intl_de: float,
    intl_dc: float,
    realm_cp: dict[str, Any] | None,
    legacy_cn_de: float = 0.0,
    legacy_cn_mult: float = 1.0,
) -> tuple[list[dict[str, Any]], dict[int, float], float, float]:
    """将原始行情列表浅拷贝转换为生效物价列表，同时追加用户新增未收录物品并提取引路石阶数覆写。

    严禁原地修改 `raw_items` 中的任何元素！
    返回 `(effective_items, waystone_tier_overrides, d2e, d2c)`。
    """
    base_intl_de = max(1.0, _safe_float(intl_de, 180.0) or 180.0)
    base_intl_dc = max(1.0, _safe_float(intl_dc, 60.0) or 60.0)
    cp, is_enabled, _ = _extract_effective_realm_cp(realm_cp)
    idx = _CustomItemsIndex(cp["items"]) if is_enabled else _CustomItemsIndex({})
    d2e, d2c, is_custom_rate = resolve_effective_custom_rates(
        base_intl_de, base_intl_dc, realm_cp, legacy_cn_de=legacy_cn_de, _idx=idx
    )
    rates_tuple = (d2e, d2c, is_custom_rate)

    waystone_tier_overrides: dict[int, float] = {}
    if is_enabled and cp["items"]:
        for k_raw, entry in cp["items"].items():
            tier = (
                parse_waystone_tier(k_raw)
                or parse_waystone_tier(str(entry.get("name_en") or ""))
                or parse_waystone_tier(str(entry.get("name_cn") or ""))
            )
            if tier is not None:
                _, _, ws_ex, ws_suppressed = _entry_to_prices(entry, d2e, d2c)
                waystone_tier_overrides[tier] = 0.0 if ws_suppressed else ws_ex

    out_items: list[dict[str, Any]] = []
    matched_cp_keys: set[str] = set()

    for it in (raw_items or []):
        if not isinstance(it, dict):
            continue
        item_en = str(it.get("name_en") or "").strip()
        item_cn = str(it.get("name_cn") or "").strip()
        raw_name = str(it.get("name") or "").strip()
        if not item_en and raw_name and raw_name.isascii():
            item_en = raw_name
        if not item_cn and raw_name and not raw_name.isascii():
            item_cn = raw_name
        cat = str(it.get("category") or it.get("group") or "").strip()

        if is_enabled and cp["items"]:
            hit = idx.lookup(item_en, item_cn, raw_name)
            if hit is not None:
                matched_cp_keys.add(hit[0])

        res = resolve_item_price_with_custom(
            item_en,
            item_cn,
            cat,
            it.get("divine"),
            it.get("exalted"),
            intl_de=base_intl_de,
            intl_dc=base_intl_dc,
            realm_cp=realm_cp,
            legacy_cn_de=legacy_cn_de,
            legacy_cn_mult=legacy_cn_mult,
            _idx=idx,
            _rates_override=rates_tuple,
        )

        copied = dict(it)
        copied["divine"] = res["divine"]
        copied["chaos"] = res["chaos"]
        copied["exalted"] = res["exalted"]
        copied["price_source"] = res["source"]
        copied["is_custom"] = res["is_custom"]
        copied["suppressed"] = res["suppressed"]
        copied["is_zero_override"] = res["is_zero_override"]
        out_items.append(copied)

    # 追加未命中原始行情表的用户自定义单品（包括手动添加的冷门物品 / 未收录物品）
    if is_enabled and cp["items"]:
        for k_raw, entry in cp["items"].items():
            if k_raw in matched_cp_keys:
                continue
            div_v, ch_v, ex_v, suppressed = _entry_to_prices(entry, d2e, d2c)
            name_en = str(entry.get("name_en") or "").strip()
            name_cn = str(entry.get("name_cn") or "").strip()
            if not name_en and k_raw.isascii():
                name_en = k_raw
            if not name_cn and not k_raw.isascii():
                name_cn = k_raw
            if not name_cn:
                name_cn = name_en or k_raw
            out_items.append({
                "id": f"custom::{normalize_price_item_key(k_raw) or k_raw.lower()}",
                "name_en": name_en,
                "name_cn": name_cn,
                "name": name_cn or name_en or k_raw,
                "category": str(entry.get("category") or "自定义物价"),
                "api_type": "CustomItem",
                "divine": div_v,
                "chaos": ch_v,
                "exalted": ex_v,
                "price_source": "custom_item",
                "is_custom": True,
                "suppressed": suppressed,
                "is_zero_override": suppressed,
                "custom": True,
                "custom_key": k_raw,
            })

    return out_items, waystone_tier_overrides, d2e, d2c
