"""流放实验室 v1.5 · 统一视觉 AI 识图 + 1.0 AtlasDB / 592 实时市价数据库交叉核对引擎。

覆盖三大实战场景（全部走多模态视觉 AI 识别 + 后端数据库精确校对，彻底消除本地 OCR 错字/漏字/看不懂仓库图标的问题）：
1. mode="item"   : 装备截图识图 → 核对 1.0 AtlasDB 底材/暗金/词缀库 & T 阶 → 输出标准 PoE2 文本供多档组合查价与一键传送买货
2. mode="ground" : 地面掉落全屏识图 → 识别所有发光掉落标签与堆叠数 → 核对 592 项实时市价库精确算每个掉落值多少 D
3. mode="stash"  : 私人仓库页图标+数字识图 → 直接看懂通货页/预兆页/碎片页/倾倒页图标与堆叠数 → 核对实时市价库算全页总价值
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from server.routers.craft_sim_routes import _enrich_mod_list, _match_category_for_base

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", re.IGNORECASE)

# 常见繁转简映射（避免国际服繁中截图与简中市价库漏匹配）
_TW_TO_SC = str.maketrans(
    "神聖崇高混沌點金富豪瓦爾寶珠鏡預兆精華藥劑項鍊護身符長弓細杖長鋒戰弩法杖權杖頭盔胸甲手套鞋子腰帶戒指箭袋盾牌寶石輔助技能階級品質等級傷害攻擊速度暴擊機率抗性護盾閃避護甲生命魔力精魂破潰鎖定褻瀆換界石碑牌裂隙儀式驚悸無效剝離機會破裂獵首稜鏡",
    "神圣崇高混沌点金富豪瓦尔宝珠镜预兆精华药剂项链护身符长弓细杖长锋战弩法杖权杖头盔胸甲手套鞋子腰带戒指箭袋盾牌宝石辅助技能阶级品质等级伤害攻击速度暴击几率抗性护盾闪避护甲生命魔力精魂破溃锁定亵渎换界石碑牌裂隙仪式惊悸无效剥离机会破裂猎首棱镜",
)

# 国服社区别名 <-> 官方译名 / 英文名双向映射
_CN_VISION_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("神圣石", "Divine Orb"),
    ("崇高石", "Exalted Orb"),
    ("混沌石", "Chaos Orb"),
    ("无效石", "剥离石", "Orb of Annulment"),
    ("机会石", "Orb of Chance"),
    ("瓦尔宝珠", "瓦尔石", "Vaal Orb"),
    ("点金石", "Orb of Alchemy"),
    ("富豪石", "Regal Orb"),
    ("卡兰德的魔镜", "Mirror of Kalandra"),
    ("破溃宝珠", "破裂宝珠", "Fracturing Orb"),
    ("辛格拉的发辫", "希内库拉的发丝", "Hinekora's Lock"),
    ("完美工匠石", "完美工匠宝珠", "Perfect Jeweller's Orb"),
    ("高等工匠石", "高级工匠石", "高级工匠宝珠", "Greater Jeweller's Orb"),
    ("低等工匠石", "低级工匠石", "低级工匠宝珠", "Lesser Jeweller's Orb"),
    ("巧匠石", "工匠石", "Artificer's Orb"),
    ("宝石匠的棱镜", "Gemcutter's Prism"),
    ("猎首", "Headhunter"),
)


def _safe_int(val: Any, default: int = 0) -> int:
    if isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return int(val)
    m = re.search(r"-?\d+", str(val or ""))
    return int(m.group(0)) if m else default


def _norm_key(s: str) -> str:
    t = str(s or "").strip().translate(_TW_TO_SC).lower()
    return re.sub(r"[\s''`\-·•_()（）\[\]【】]+", "", t)


def extract_json_object(content: str) -> dict[str, Any] | None:
    txt = str(content or "").strip()
    m = _JSON_FENCE_RE.search(txt)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    lb, rb = txt.find("{"), txt.rfind("}")
    if lb >= 0 and rb > lb:
        try:
            obj = json.loads(txt[lb : rb + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _build_cn_vision_context(snap: dict[str, Any] | None, intl_d2e: float, intl_d2c: float) -> dict[str, Any]:
    """加载腾讯国服实盘缓存（优先 snap.cn_live，缺省自动回落 load_cn_market_cache()）并展开国服社区别名。"""
    s = snap or {}
    cn_live_in = s.get("cn_live") if isinstance(s.get("cn_live"), dict) else None
    if cn_live_in and (cn_live_in.get("items") or cn_live_in.get("prices_map") or cn_live_in.get("rates")):
        cn_live: dict[str, Any] = cn_live_in
    else:
        try:
            from server.poe_ninja import load_cn_market_cache

            cn_live = load_cn_market_cache() or {}
        except Exception:
            cn_live = {}

    alias_expand: dict[str, tuple[str, ...]] = {}
    for grp in _CN_VISION_ALIAS_GROUPS:
        for gname in grp:
            alias_expand[_norm_key(gname)] = grp

    cn_prices_map: dict[str, dict[str, Any]] = {}
    cn_by_norm: dict[str, dict[str, Any]] = {}
    cn_items: list[dict[str, Any]] = []

    def _reg(rec: dict[str, Any], extra_key: str = ""):
        cand_keys = [
            extra_key,
            str(rec.get("name_cn") or ""),
            str(rec.get("name_en") or ""),
            str(rec.get("name") or ""),
        ]
        for ck in cand_keys:
            cks = ck.strip()
            if not cks:
                continue
            cn_prices_map.setdefault(cks, rec)
            cn_prices_map.setdefault(cks.lower(), rec)
            nk = _norm_key(cks)
            if nk:
                cn_by_norm.setdefault(nk, rec)
                for al in alias_expand.get(nk, ()):
                    cn_prices_map.setdefault(al, rec)
                    cn_prices_map.setdefault(al.lower(), rec)
                    cn_by_norm.setdefault(_norm_key(al), rec)

    raw_pmap = cn_live.get("prices_map")
    if isinstance(raw_pmap, dict):
        for k_raw, v_rec in raw_pmap.items():
            if isinstance(v_rec, dict):
                _reg(v_rec, str(k_raw or ""))
    for ci in (cn_live.get("items") or []):
        if isinstance(ci, dict):
            cn_items.append(ci)
            _reg(ci)

    cn_rates = cn_live.get("rates") if isinstance(cn_live.get("rates"), dict) else {}
    cn_d2e = float(cn_rates.get("divine_to_exalted") or 0.0)
    if cn_d2e <= 0:
        div_rec = cn_by_norm.get(_norm_key("Divine Orb"))
        if isinstance(div_rec, dict) and float(div_rec.get("exalted") or 0.0) > 0:
            cn_d2e = float(div_rec["exalted"])
    if cn_d2e <= 0:
        cn_d2e = intl_d2e
    cn_d2e = max(1.0, cn_d2e)

    cn_d2c = float(cn_rates.get("divine_to_chaos") or 0.0)
    if cn_d2c <= 0:
        ch_rec = cn_by_norm.get(_norm_key("Chaos Orb"))
        if isinstance(ch_rec, dict):
            ch_ex = float(ch_rec.get("exalted") or 0.0)
            ch_div = float(ch_rec.get("divine") or 0.0)
            if ch_ex > 0:
                cn_d2c = cn_d2e / ch_ex
            elif ch_div > 0:
                cn_d2c = 1.0 / ch_div
    if cn_d2c <= 0:
        cn_d2c = intl_d2c
    cn_d2c = max(1.0, cn_d2c)

    return {
        "available": bool(cn_live.get("available") or cn_prices_map),
        "updated_at": str(cn_live.get("updated_at") or cn_live.get("updated_at_iso") or ""),
        "cn_d2e": round(cn_d2e, 2),
        "cn_d2c": round(cn_d2c, 2),
        "intl_d2e": max(1.0, float(intl_d2e or 180.0)),
        "cn_prices_map": cn_prices_map,
        "cn_by_norm": cn_by_norm,
        "cn_items": cn_items,
    }


def _build_market_index(
    snap: dict[str, Any] | None,
    cn_ctx: dict[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[tuple[str, dict[str, Any]]], float, float]:
    s = snap or {}
    items = s.get("items") or []
    rates = s.get("rates") or {}
    d2e = float(rates.get("divine_to_exalted") or 180.0)
    d2c = float(rates.get("divine_to_chaos") or 60.0)

    alias_expand: dict[str, tuple[str, ...]] = {}
    for grp in _CN_VISION_ALIAS_GROUPS:
        for gname in grp:
            alias_expand[_norm_key(gname)] = grp

    exact: dict[str, dict[str, Any]] = {}
    ordered: list[tuple[str, dict[str, Any]]] = []

    def _index_item(it: dict[str, Any]):
        for fld in ("name_cn", "name_en"):
            nm = str(it.get(fld) or "").strip()
            nk = _norm_key(nm)
            if len(nk) >= 2 and nk not in exact:
                exact[nk] = it
                ordered.append((nk, it))
            for al in alias_expand.get(nk, ()):
                ank = _norm_key(al)
                if len(ank) >= 2 and ank not in exact:
                    exact[ank] = it
                    ordered.append((ank, it))

    for it in items:
        if isinstance(it, dict):
            _index_item(it)
    if isinstance(cn_ctx, dict):
        for ci in (cn_ctx.get("cn_items") or []):
            if isinstance(ci, dict):
                _index_item(ci)
    ordered.sort(key=lambda x: len(x[0]), reverse=True)
    return exact, ordered, d2e, d2c


def _match_market_item(
    names: list[str],
    exact: dict[str, dict[str, Any]],
    ordered: list[tuple[str, dict[str, Any]]],
) -> dict[str, Any] | None:
    for raw in names:
        nk = _norm_key(raw)
        if not nk or len(nk) < 2:
            continue
        if nk in exact:
            return exact[nk]
    for raw in names:
        nk = _norm_key(raw)
        if len(nk) < 3:
            continue
        for mk, it in ordered:
            if len(mk) >= 3 and (mk == nk or mk in nk or nk in mk):
                return it
    return None


def _resolve_unit_price(
    it: dict[str, Any],
    snap: dict[str, Any] | None,
    realm: str,
    d2e: float,
    cn_ctx: dict[str, Any] | None = None,
) -> tuple[float, float]:
    """根据区服返回 (unit_divine, unit_exalted)；国服优先使用 load_cn_market_cache() 实盘与国服汇率重算。"""
    intl_d2e = max(1.0, float(((snap or {}).get("rates") or {}).get("divine_to_exalted") or d2e or 180.0))
    intl_d2c = max(1.0, float(((snap or {}).get("rates") or {}).get("divine_to_chaos") or 60.0))
    raw_d = float(it.get("divine") or 0.0)
    raw_e = float(it.get("exalted") or (raw_d * intl_d2e))
    if realm == "cn":
        ctx = cn_ctx if isinstance(cn_ctx, dict) else _build_cn_vision_context(snap, intl_d2e, intl_d2c)
        cn_d2e = max(1.0, float(ctx.get("cn_d2e") or d2e or intl_d2e))
        cn_d2c = max(1.0, float(ctx.get("cn_d2c") or intl_d2c))
        cn_map = ctx.get("cn_prices_map") or {}
        cn_by_norm = ctx.get("cn_by_norm") or {}
        en_nm = str(it.get("name_en") or "").strip()
        cn_nm = str(it.get("name_cn") or "").strip()

        hit = None
        for nm in (cn_nm, en_nm):
            if not nm:
                continue
            hit = cn_map.get(nm) or cn_map.get(nm.lower()) or cn_by_norm.get(_norm_key(nm))
            if isinstance(hit, dict):
                break
        if isinstance(hit, dict):
            ud = float(hit.get("divine") or 0.0)
            ue = float(hit.get("exalted") or 0.0)
            uc = float(hit.get("chaos") or 0.0)
            if ud <= 0 and ue > 0:
                ud = ue / cn_d2e
            elif ud <= 0 and uc > 0:
                ud = uc / cn_d2c
            if ue <= 0 and ud > 0:
                ue = ud * cn_d2e
            elif ue <= 0 and uc > 0:
                ue = uc * (cn_d2e / cn_d2c)
            if en_nm == "Divine Orb":
                ud = 1.0
                ue = ue if ue > 0 else cn_d2e
            elif en_nm == "Exalted Orb":
                ue = 1.0
                ud = ud if ud > 0 else (1.0 / cn_d2e)
            return ud, ue

        if en_nm == "Divine Orb":
            return 1.0, cn_d2e
        if en_nm == "Exalted Orb":
            return 1.0 / cn_d2e, 1.0
        eff_d = raw_d if raw_d > 0 else (raw_e / intl_d2e if raw_e > 0 else 0.0)
        eff_e = eff_d * cn_d2e if eff_d > 0 else raw_e * (cn_d2e / intl_d2e)
        return eff_d, eff_e
    return raw_d, raw_e


# =====================================================================
# 1. ITEM TOOLTIP VISION PROMPT + 1.0 ATLASDB CROSS-VERIFICATION
# =====================================================================

def build_item_vision_prompt(atlas) -> str:
    cats_preview = "、".join((atlas.categories or [])[:55])
    return (
        "你是《流放之路 2（PoE2 1.0）》顶级装备截图视觉解析器。请仔细阅读图片中的装备/通货/引路石/碑牌悬浮窗，"
        "提取**全部可见数值与词缀**（不要遗漏武器伤害面板、攻速、护甲/闪避/护盾或物等），并只返回一个标准 JSON（用 ```json ... ``` 包裹）：\n"
        "```json\n"
        "{\n"
        '  "category": "从下方分类列表选最匹配的一项（通货填 通货，引路石填 引路石，石板填 石板）",\n'
        '  "rarity": "currency | normal | magic | rare | unique",\n'
        '  "item_name": "装备名称（稀有/传奇顶部名；蓝白装/通货填底材名）",\n'
        '  "base_name": "底材名称（尽量保留原图中文或英文完整名）",\n'
        '  "item_level": 82,\n'
        '  "quality": 0,\n'
        '  "stack_size": 1,\n'
        '  "corrupted": false,\n'
        '  "panel_stats": {\n'
        '    "physical_damage": "如 142-286（无则空串）",\n'
        '    "elemental_damage": "如 28-54（无则空串）",\n'
        '    "attacks_per_second": "如 1.54（无则空串）",\n'
        '    "crit_chance": "如 8.50%（无则空串）",\n'
        '    "armour": 0,\n'
        '    "evasion": 0,\n'
        '    "energy_shield": 0\n'
        '  },\n'
        '  "implicits": ["基底固有词缀完整文本"],\n'
        '  "prefixes": [{"text": "前缀词缀完整文本（保留具体数值，不要范围括号）", "tier": null, "fractured": false, "desecrated": false}],\n'
        '  "suffixes": [{"text": "后缀词缀完整文本（保留具体数值，不要范围括号）", "tier": null, "fractured": false, "desecrated": false}],\n'
        '  "runes": ["已镶嵌符文或灵魂核心效果"]\n'
        "}\n"
        "```\n"
        f"可选本地分类：{cats_preview}\n"
        "关键规则：\n"
        "1. 若图中开启了高级说明（显示 等阶: X 或 Tier X），请把数字填入 tier 字段；否则填 null（后端将自动查 1.0 数据库校准 T 阶）。\n"
        "2. 金黄色锁定词缀标 fractured=true；深渊绿字渎灵词缀标 desecrated=true。\n"
        "3. 精准抄录所有数字，绝不编造图中不存在的词缀！"
    )


def verify_vision_item(parsed_obj: dict[str, Any], atlas, snap: dict[str, Any] | None) -> dict[str, Any]:
    """把视觉 AI 解析出的装备 JSON 与后端 1.0 AtlasDB（底材/暗金/词缀库）及 592 实时市价库交叉核对，输出校准后的标准 PoE2 文本。"""
    exact_mkt, ord_mkt, _, _ = _build_market_index(snap)
    rarity_raw = str(parsed_obj.get("rarity") or "rare").strip().lower()
    if rarity_raw not in ("currency", "normal", "magic", "rare", "unique"):
        rarity_raw = "rare"

    raw_item_name = str(parsed_obj.get("item_name") or "").strip()
    raw_base_name = str(parsed_obj.get("base_name") or raw_item_name).strip()
    cat_hint = str(parsed_obj.get("category") or "").strip()
    ilvl = _safe_int(parsed_obj.get("item_level"), 80) or 80
    quality = _safe_int(parsed_obj.get("quality"), 0)
    stack_size = max(1, _safe_int(parsed_obj.get("stack_size"), 1))
    corrupted = bool(parsed_obj.get("corrupted"))

    verified_notes: list[str] = []

    # 1) 优先核对通货/预兆/碎片实时市价库
    mkt_hit = _match_market_item([raw_item_name, raw_base_name], exact_mkt, ord_mkt)
    if rarity_raw == "currency" or (mkt_hit and str(mkt_hit.get("category") or "") in ("通货", "预兆", "预兆/仪式", "精华", "亵渎骨头", "符文", "灵魂核心", "催化物", "裂隙", "远征", "巅峰门票")):
        canon_name = (mkt_hit.get("name_cn") if mkt_hit else raw_item_name or raw_base_name) or "通货"
        if mkt_hit:
            verified_notes.append(f"市价库命中「{canon_name}」({mkt_hit.get('name_en') or ''})")
        canonical_text = (
            f"物品类别: 可堆叠通货\n"
            f"稀 有 度: 通货\n"
            f"{canon_name}\n"
            f"--------\n"
            f"堆叠数量: {stack_size}/20\n"
        )
        return {
            "ok": True,
            "mode": "item",
            "db_verified": bool(mkt_hit),
            "verification_summary": " · ".join(verified_notes) or "AI 视觉解析通货",
            "canonical_item_text": canonical_text,
            "verified_item": {
                "category": "通货",
                "rarity": "currency",
                "item_name": canon_name,
                "base_name": canon_name,
                "stack_size": stack_size,
            },
        }

    # 2) 核对 1.0 AtlasDB 底材 & 分类 & 传奇名
    cat, matched_base = _match_category_for_base(atlas, raw_base_name, cat_hint)
    canon_base = (matched_base.get("name") if matched_base else raw_base_name) or raw_item_name
    if matched_base:
        verified_notes.append(f"1.0 底材库校准「{canon_base}」({cat})")

    canon_item_name = raw_item_name or canon_base
    if rarity_raw == "unique":
        try:
            from server.pob_i18n import get_pob_i18n
            u_obj = get_pob_i18n(atlas).lookup_unique(raw_item_name) or get_pob_i18n(atlas).lookup_unique(raw_base_name)
            if u_obj:
                canon_item_name = str(u_obj.get("name") or canon_item_name)
                if u_obj.get("base_name"):
                    canon_base = str(u_obj["base_name"])
                verified_notes.append(f"1.0 暗金库校准「{canon_item_name}」")
        except Exception:
            pass

    # 3) 核对前后缀与官方 1.0 词缀库 T 阶
    raw_mods: list[dict[str, Any]] = []
    for sec_key, af_zh in (("prefixes", "前缀"), ("suffixes", "后缀")):
        for m in (parsed_obj.get(sec_key) or []):
            if isinstance(m, str) and m.strip():
                raw_mods.append({"text": m.strip(), "affix_type": af_zh})
            elif isinstance(m, dict) and str(m.get("text") or m.get("rolled_text") or "").strip():
                txt_m = str(m.get("text") or m.get("rolled_text") or "").strip()
                raw_mods.append({**m, "text": txt_m, "affix_type": af_zh})

    prefixes, suffixes = _enrich_mod_list(atlas, cat, raw_mods, ilvl) if rarity_raw != "unique" else ([], [])
    # 补充回填 AI 从高级说明读出的 tier（仅当 DB 返回 tier=0 时）并避免超过 3P+3S 的地图/特殊装词缀被截断
    ai_tier_by_txt = {
        m["text"]: int(m["tier"])
        for m in raw_mods
        if isinstance(m.get("tier"), int) and m["tier"] > 0
    }
    used_texts: set[str] = set()
    for m in (prefixes + suffixes):
        rt = str(m.get("rolled_text") or m.get("text") or "").strip()
        if rt:
            used_texts.add(rt)
        if int(m.get("tier") or 0) <= 0 and rt in ai_tier_by_txt:
            m["tier"] = ai_tier_by_txt[rt]
    extra_mods: list[dict[str, Any]] = []
    if rarity_raw != "unique":
        for m in raw_mods:
            if m["text"] not in used_texts:
                extra_mods.append({"rolled_text": m["text"], "tier": int(m.get("tier") or 0), "fractured": bool(m.get("fractured")), "desecrated": bool(m.get("desecrated"))})

    all_enriched = prefixes + suffixes + extra_mods
    matched_mod_cnt = sum(1 for m in all_enriched if int(m.get("tier") or 0) > 0)
    if all_enriched:
        verified_notes.append(f"词缀库核对 {matched_mod_cnt}/{len(all_enriched)} 条匹配官方 T 阶")

    # 4) 组装带面板三维/武器 DPS + 校准后前后缀/T 阶的标准 PoE2 装备文本
    rarity_map = {"normal": "普通", "magic": "魔法", "rare": "稀有", "unique": "传奇"}
    head_lines = [
        f"物品类别: {cat or cat_hint or '装备'}",
        f"稀 有 度: {rarity_map.get(rarity_raw, '稀有')}",
    ]
    if canon_item_name and canon_item_name != canon_base:
        head_lines.append(canon_item_name)
    if canon_base:
        head_lines.append(canon_base)

    panel = parsed_obj.get("panel_stats") or {}
    meta_lines: list[str] = []
    if quality > 0:
        meta_lines.append(f"品质: +{quality}% (augmented)")
    if panel.get("physical_damage"):
        meta_lines.append(f"物理伤害: {panel['physical_damage']}")
    if panel.get("elemental_damage"):
        meta_lines.append(f"元素伤害: {panel['elemental_damage']}")
    if panel.get("crit_chance"):
        meta_lines.append(f"攻击暴击率: {panel['crit_chance']}")
    if panel.get("attacks_per_second"):
        meta_lines.append(f"每秒攻击次数: {panel['attacks_per_second']}")
    if _safe_int(panel.get("armour"), 0) > 0:
        meta_lines.append(f"护甲: {_safe_int(panel.get('armour'), 0)}")
    if _safe_int(panel.get("evasion"), 0) > 0:
        meta_lines.append(f"闪避值: {_safe_int(panel.get('evasion'), 0)}")
    if _safe_int(panel.get("energy_shield"), 0) > 0:
        meta_lines.append(f"能量护盾: {_safe_int(panel.get('energy_shield'), 0)}")

    blocks = ["\n".join(head_lines)]
    if meta_lines:
        blocks.append("\n".join(meta_lines))
    blocks.append(f"物品等级: {ilvl}")

    imps = [str(x).strip() for x in (parsed_obj.get("implicits") or []) if str(x).strip()]
    if imps:
        blocks.append("\n".join(f"{x} (implicit)" for x in imps))

    mod_lines: list[str] = []
    if rarity_raw == "unique":
        for m in raw_mods:
            mod_lines.append(m["text"])
    else:
        for af_lbl, group in (("前缀属性", prefixes), ("后缀属性", suffixes), ("词缀属性", extra_mods)):
            for m in group:
                t_txt = str(m.get("rolled_text") or m.get("text") or m.get("template_text") or "").strip()
                if not t_txt:
                    continue
                t_num = int(m.get("tier") or 0)
                flags = []
                if m.get("fractured"):
                    flags.append("破碎的")
                if m.get("desecrated"):
                    flags.append("亵渎的")
                hdr_parts = flags + [af_lbl]
                if t_num > 0:
                    hdr_parts.append(f"(等阶: {t_num})")
                mod_lines.append("{ " + " ".join(hdr_parts) + " }")
                mod_lines.append(t_txt)
    if mod_lines:
        blocks.append("\n".join(mod_lines))
    if corrupted:
        blocks.append("已腐化")

    canonical_text = "\n--------\n".join(blocks)
    return {
        "ok": True,
        "mode": "item",
        "db_verified": bool(matched_base or matched_mod_cnt > 0 or mkt_hit),
        "verification_summary": " · ".join(verified_notes) if verified_notes else "AI 视觉解析完成",
        "canonical_item_text": canonical_text,
        "verified_item": {
            "category": cat,
            "rarity": rarity_raw,
            "item_name": canon_item_name,
            "base_name": canon_base,
            "item_level": ilvl,
            "prefixes": prefixes,
            "suffixes": suffixes,
        },
    }


# =====================================================================
# 2. GROUND DROPS VISION PROMPT + 592 LIVE MARKET DB VERIFICATION
# =====================================================================

def build_ground_vision_prompt(snap: dict[str, Any] | None) -> str:
    top_names = [
        f"{it.get('name_cn')}/{it.get('name_en')}"
        for it in ((snap or {}).get("items") or [])[:35]
        if it.get("name_cn") and it.get("name_en")
    ]
    ref_hint = "、".join(top_names[:25])
    return (
        "你是《流放之路 2（PoE2 1.0）》地面掉落识别器。请仔细扫描这张游戏截图中**地面上显示的所有物品掉落标签**"
        "（忽略技能栏、聊天窗、小地图、血球和悬浮UI），提取所有可见通货、预兆、精华、符文、暗金、引路石、石板、门票名称与堆叠数量，"
        "只返回一个标准 JSON（用 ```json ... ``` 包裹）：\n"
        "```json\n"
        "{\n"
        '  "drops": [\n'
        '    {"name": "图中看到的原名称（中文或英文）", "name_en": "对应英文标准名（如能确定）", "stack": 1, "x_pct": 50, "y_pct": 50}\n'
        "  ]\n"
        "}\n"
        "```\n"
        f"PoE2 1.0 常见高价值掉落参考：{ref_hint}\n"
        "注意：只提取图中真实存在的地面掉落标签，绝不凭空编造！若画面中没有地面掉落标签，返回 {\"drops\": []}。"
    )


def verify_vision_ground_drops(
    parsed_obj: dict[str, Any],
    snap: dict[str, Any] | None,
    realm: str = "global",
) -> dict[str, Any]:
    rates_base = (snap or {}).get("rates") or {}
    intl_d2e = float(rates_base.get("divine_to_exalted") or 180.0)
    intl_d2c = float(rates_base.get("divine_to_chaos") or 60.0)
    cn_ctx = _build_cn_vision_context(snap, intl_d2e, intl_d2c) if realm == "cn" else None
    exact_mkt, ord_mkt, d2e, _ = _build_market_index(snap, cn_ctx=cn_ctx)
    if realm == "cn" and cn_ctx is not None:
        d2e = float(cn_ctx.get("cn_d2e") or d2e)

    drops_out: list[dict[str, Any]] = []
    unmatched: list[str] = []
    tot_d = 0.0
    tot_e = 0.0

    for row in (parsed_obj.get("drops") or []):
        if not isinstance(row, dict):
            continue
        nm = str(row.get("name") or "").strip()
        nm_en = str(row.get("name_en") or "").strip()
        stack = max(1, min(5000, _safe_int(row.get("stack"), 1)))
        if not nm and not nm_en:
            continue
        hit = _match_market_item([nm, nm_en], exact_mkt, ord_mkt)
        if not hit:
            unmatched.append(nm or nm_en)
            continue
        ud, ue = _resolve_unit_price(hit, snap, realm, d2e, cn_ctx=cn_ctx)
        line_d = ud * stack
        line_e = ue * stack
        tier = "t00" if line_d >= 5.0 else ("t0" if line_d >= 1.0 else ("t1" if line_d >= 0.2 else ("t2" if line_e >= 10 else "t3")))
        badge = f"{line_d:.2f} D" if line_d >= 0.2 else f"{line_e:.0f} E"
        is_cn_live = bool(
            realm == "cn"
            and cn_ctx
            and (
                (cn_ctx.get("cn_by_norm") or {}).get(_norm_key(str(hit.get("name_cn") or "")))
                or (cn_ctx.get("cn_by_norm") or {}).get(_norm_key(str(hit.get("name_en") or "")))
            )
        )
        drops_out.append({
            "name_cn": hit.get("name_cn") or nm,
            "name_en": hit.get("name_en") or nm_en,
            "matched_text": nm or nm_en,
            "stack": stack,
            "unit_divine": round(ud, 4),
            "unit_exalted": round(ue, 2),
            "total_divine": round(line_d, 3),
            "total_exalted": round(line_e, 1),
            "price_badge": badge,
            "price_source": ("cn_live" if is_cn_live else "cn_scaled") if realm == "cn" else "global",
            "tier": tier,
            "db_verified": True,
            "x_pct": float(row.get("x_pct") or 50),
            "y_pct": float(row.get("y_pct") or 50),
        })
        tot_d += line_d
        tot_e += line_e

    drops_out.sort(key=lambda x: x["total_divine"], reverse=True)
    realm_lbl = f"腾讯国服 1D≈{int(round(d2e))}E" if realm == "cn" else f"国际服 1D≈{int(round(d2e))}E"
    return {
        "ok": True,
        "mode": "ground",
        "realm": realm,
        "rate_d2e": round(d2e, 2),
        "source": "ai_vision_db",
        "source_label": f"视觉 AI 识别 + 1.0 实时市价库核验（{realm_lbl} · 命中 {len(drops_out)} 项）",
        "count": len(drops_out),
        "total_divine": round(tot_d, 2),
        "total_exalted": round(tot_e, 1),
        "drops": drops_out[:40],
        "unmatched": unmatched[:10],
        "scanned_at": time.strftime("%H:%M:%S"),
    }


# =====================================================================
# 3. STASH TAB ICON + STACK VISION PROMPT + 592 LIVE MARKET DB VERIFICATION
# =====================================================================

def build_stash_vision_prompt(snap: dict[str, Any] | None) -> str:
    top_currency = [
        f"{it.get('name_cn')}({it.get('name_en')})"
        for it in ((snap or {}).get("items") or [])[:45]
        if it.get("name_cn") and it.get("name_en")
    ]
    ref_hint = "、".join(top_currency[:35])
    return (
        "你是《流放之路 2（PoE2 1.0）》仓库页图标与堆叠数量视觉估值专家。"
        "请仔细观察截图中仓库面板里的**每一个非空物品槽位**（包括通货页、预兆页、精华页、碎片页或普通倾倒页）：\n"
        "1. 通过图标外观与位置准确辨认物品名称（如神圣石 Divine Orb、崇高石 Exalted Orb、混沌石 Chaos Orb、完美/高等/低等工匠石、剥离石、破裂宝珠、瓦尔宝珠、点金石、富豪石、蜕变石、增幅石、机会石、卡兰德的魔镜、各类预兆 Omen、精华、裂隙碎片、巅峰门票、知名暗金等）；\n"
        "2. 精准读取该槽位左上角/右下角显示的**整数堆叠数量**（单个物品没有数字则为 1）；\n"
        "3. 空槽位和灰暗占位图标（数量为 0）一律跳过，绝不编造！\n"
        "只返回一个标准 JSON（用 ```json ... ``` 包裹）：\n"
        "```json\n"
        "{\n"
        '  "detected_tab_type": "通货页 | 预兆/仪式页 | 碎片/裂隙页 | 倾倒页 | 普通仓",\n'
        '  "items": [\n'
        '    {"name_cn": "神圣石", "name_en": "Divine Orb", "stack": 18}\n'
        "  ]\n"
        "}\n"
        "```\n"
        f"PoE2 1.0 实时市价库核心物品对照：{ref_hint}"
    )


def verify_vision_stash(
    parsed_obj: dict[str, Any],
    snap: dict[str, Any] | None,
    realm: str = "global",
    tab_name: str = "AI 视觉扫描仓库页",
) -> dict[str, Any]:
    rates_base = (snap or {}).get("rates") or {}
    intl_d2e = float(rates_base.get("divine_to_exalted") or 180.0)
    intl_d2c = float(rates_base.get("divine_to_chaos") or 60.0)
    cn_ctx = _build_cn_vision_context(snap, intl_d2e, intl_d2c) if realm == "cn" else None
    exact_mkt, ord_mkt, d2e, _ = _build_market_index(snap, cn_ctx=cn_ctx)
    if realm == "cn" and cn_ctx is not None:
        d2e = float(cn_ctx.get("cn_d2e") or d2e)

    merged: dict[str, dict[str, Any]] = {}
    unmatched: list[str] = []

    for row in (parsed_obj.get("items") or []):
        if not isinstance(row, dict):
            continue
        cn = str(row.get("name_cn") or row.get("name") or "").strip()
        en = str(row.get("name_en") or "").strip()
        stack = max(0, min(50000, _safe_int(row.get("stack"), 0)))
        if stack <= 0 or (not cn and not en):
            continue
        hit = _match_market_item([cn, en], exact_mkt, ord_mkt)
        if not hit:
            unmatched.append(f"{cn or en}×{stack}")
            continue
        ud, ue = _resolve_unit_price(hit, snap, realm, d2e, cn_ctx=cn_ctx)
        is_cn_live = bool(
            realm == "cn"
            and cn_ctx
            and (
                (cn_ctx.get("cn_by_norm") or {}).get(_norm_key(str(hit.get("name_cn") or "")))
                or (cn_ctx.get("cn_by_norm") or {}).get(_norm_key(str(hit.get("name_en") or "")))
            )
        )
        key = str(hit.get("name_cn") or hit.get("name_en") or cn)
        if key not in merged:
            merged[key] = {
                "name": key,
                "name_cn": hit.get("name_cn") or cn or key,
                "name_en": hit.get("name_en") or en,
                "stack": stack,
                "unit_divine": round(ud, 4),
                "unit_exalted": round(ue, 2),
                "total_divine": round(ud * stack, 3),
                "total_exalted": round(ue * stack, 1),
                "price_source": ("cn_live" if is_cn_live else "cn_scaled") if realm == "cn" else "global",
                "source": "AI 识图 + 市价库核验",
                "listed_price": "私人仓未标价",
                "alert": "",
                "db_verified": True,
            }
        else:
            merged[key]["stack"] += stack
            merged[key]["total_divine"] = round(merged[key]["unit_divine"] * merged[key]["stack"], 3)
            merged[key]["total_exalted"] = round(ue * merged[key]["stack"], 1)

    items_list = sorted(merged.values(), key=lambda x: x["total_divine"], reverse=True)
    tot_d = round(sum(x["total_divine"] for x in items_list), 2)
    tot_e = round(sum(x["total_exalted"] for x in items_list), 1)
    detected_type = str(parsed_obj.get("detected_tab_type") or "").strip()
    final_tab = (tab_name or "").strip() or detected_type or "AI 视觉扫描仓库页"
    realm_lbl = f"腾讯国服 1D≈{int(round(d2e))}E" if realm == "cn" else f"国际服 1D≈{int(round(d2e))}E"

    return {
        "ok": True,
        "mode": "stash",
        "realm": realm,
        "rate_d2e": round(d2e, 2),
        "source": "ai_vision_db",
        "source_label": f"视觉 AI 识别图标+堆叠数 & 1.0 市价库核验（{realm_lbl} · {len(items_list)} 类）",
        "tab_name": final_tab,
        "detected_tab_type": detected_type,
        "item_count": len(items_list),
        "total_divine": tot_d,
        "total_exalted": tot_e,
        "items": items_list,
        "unmatched": unmatched[:12],
        "scanned_at": time.strftime("%Y-%m-%d %H:%M"),
    }
