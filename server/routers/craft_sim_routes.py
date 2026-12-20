"""PoE2 真实仿真做装台 + AI 引导式做装蓝图 API 路由。"""
from __future__ import annotations

import asyncio
import json
import re
import threading
import urllib.request
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from server.atlas import BASE_IMG_DIR, UNIQUE_IMG_DIR, get_atlas_db
from server.mod_intel import get_mod_intel, resolve_base_and_category
from server.ai_budget import get_user_daily_quota, guest_cancel_uid, reserve, reserve_guest
from server.request_context import scoped_request_context
from server.auth import get_client_ip, get_optional_user
from server.billing import (
    concurrency_guard,
    guest_concurrency_guard,
    micro_to_cny,
    precheck_user_balance,
    settle_chat_usage,
)
from server.chat_service import execute_agent_chat, LocalPreferences, mark_request_cancelled
from server.crafting_sim import (
    CRAFT_BLUEPRINT_SYSTEM_PROMPT,
    CRAFT_CURRENCIES,
    CRAFT_OMENS,
    apply_craft_action,
    build_blueprint_prompt,
    compute_next_step_odds,
    extract_blueprint_json,
    format_sim_item_for_ai,
    get_essences_for_category,
    get_runes_for_category,
    run_monte_carlo_craft,
    sanitize_poe2_terms,
)
from server import database as database_mod
from server.database import get_db
from server.model_display import mask_public_model_label, mask_public_model_slug
from server.models import LLMModel, User
from server.pob_i18n import get_pob_i18n, translate_mod_en_to_cn
from server.scope_guard import POE2_SCOPE_SYSTEM_GUARD, check_poe2_scope

router = APIRouter(prefix="/api/craft", tags=["craft-sim"])


def _resolve_active_model(db: Session, slug: str = "") -> LLMModel:
    s = (slug or "").strip()
    model: LLMModel | None = None
    if s:
        model = db.execute(select(LLMModel).where(LLMModel.slug == s, LLMModel.enabled.is_(True))).scalar_one_or_none()
        if not model:
            enabled = db.execute(
                select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order, LLMModel.id)
            ).scalars().all()
            model = next((m for m in enabled if mask_public_model_slug(m.slug) == s), None)
    if not model:
        model = db.execute(
            select(LLMModel).where(LLMModel.enabled.is_(True), LLMModel.is_default.is_(True))
        ).scalar_one_or_none()
    if not model:
        model = db.execute(
            select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order, LLMModel.id)
        ).scalars().first()
    if not model:
        raise HTTPException(status_code=503, detail="站点暂未启用任何可用模型，请联系管理员在后台配置")
    if not (model.api_key or "").strip():
        raise HTTPException(status_code=503, detail=f"模型「{mask_public_model_label(model.display_name)}」尚未配置上游接口密钥")
    return model


def _resolve_craft_category_for_base(b: dict, categories: list[str]) -> str:
    """将底材精确映射到做装分类（严格按护甲/闪避/能量护盾与力/敏/智属性分流防具与盾牌，杜绝敏捷靴子混入力量/智慧底材）。"""
    b_cat = (b.get("category") or "").strip()
    if not b_cat:
        return ""
    if b_cat in categories:
        return b_cat

    # 防具与盾牌按真实属性/防御类型精确映射，如 鞋子 -> 鞋子(str) / 鞋子(dex) / 鞋子(int) / 鞋子(str_dex) ...
    if b_cat in ("头盔", "手套", "护甲", "鞋子", "盾牌"):
        m = b.get("_metrics") or {}
        has_str = float(m.get("armour") or 0) > 0
        has_dex = float(m.get("evasion") or 0) > 0
        has_int = float(m.get("es") or 0) > 0
        if not (has_str or has_dex or has_int):
            has_str = int(b.get("req_str") or 0) > 0
            has_dex = int(b.get("req_dex") or 0) > 0
            has_int = int(b.get("req_int") or 0) > 0
        parts = []
        if has_str:
            parts.append("str")
        if has_dex:
            parts.append("dex")
        if has_int:
            parts.append("int")
        if parts:
            key = "_".join(parts)
            cand = f"{b_cat}({key})"
            if cand in categories:
                return cand
            # 三属性或盾牌缺省回退（如 盾牌 仅分 str / str_dex / str_int）
            for p in ("str_dex", "str_int", "dex_int", "str", "dex", "int"):
                if all(tok in parts for tok in p.split("_")) and f"{b_cat}({p})" in categories:
                    return f"{b_cat}({p})"
        return ""

    # 非防具类（武器/饰品等）保留模糊回退匹配
    for mc in categories:
        if b_cat == mc or (("(" not in mc) and (b_cat in mc or mc in b_cat)):
            return mc
    return ""


@router.get("/meta")
def craft_meta():
    """返回所有可做装部位、底材列表、全量通货/亵渎骨头/27 种工艺预兆定义与图标路径。"""
    atlas = get_atlas_db()
    bases_by_cat: dict[str, list[dict]] = {}
    for b in atlas.bases:
        matched_cat = _resolve_craft_category_for_base(b, atlas.categories)
        if not matched_cat:
            continue
        img_f = b.get("image_file") or ""
        img_web = f"/base-images/{Path(img_f).name}" if (img_f and (BASE_IMG_DIR / Path(img_f).name).exists()) else ""
        bases_by_cat.setdefault(matched_cat, []).append({
            "name": b.get("name") or "",
            "name_en": b.get("name_en") or "",
            "req_level": b.get("req_level") or 1,
            "req_str": b.get("req_str"),
            "req_dex": b.get("req_dex"),
            "req_int": b.get("req_int"),
            "requirements": b.get("requirements") or "",
            "implicits": b.get("implicits") or [],
            "properties": b.get("properties") or [],
            "stats": b.get("stats") or {},
            "granted_skills": b.get("granted_skills") or [],
            "metrics": b.get("_metrics") or {},
            "image_web_path": img_web,
        })
    for cat in bases_by_cat:
        bases_by_cat[cat].sort(key=lambda x: (-int(x["req_level"] or 0), x["name"]))

    currencies = [{**c, "icon_url": f"/crafting-images/{c['icon']}"} for c in CRAFT_CURRENCIES]
    omens = [{**o, "icon_url": f"/crafting-images/{o['icon']}"} for o in CRAFT_OMENS]
    return {
        "categories": atlas.categories,
        "bases_by_cat": bases_by_cat,
        "currencies": currencies,
        "omens": omens,
    }


@router.get("/essences")
def craft_essences(category: str):
    atlas = get_atlas_db()
    return {"category": category, "essences": get_essences_for_category(atlas, category.strip())}


@router.get("/runes")
def craft_runes(category: str):
    atlas = get_atlas_db()
    return {"category": category, "runes": get_runes_for_category(atlas, category.strip())}


@router.get("/mods_search")
def craft_mods_search(category: str, affix_type: str = "", q: str = "", ilvl: int = 100):
    """手动编辑词缀器：按部位、前/后缀、物等与关键词检索本地真实词缀库。"""
    atlas = get_atlas_db()
    cat = category.strip()
    af = affix_type.strip()
    kws = [k.strip().lower() for k in q.strip().split() if k.strip()]
    out = []
    for m in atlas.mods:
        if m.get("category") != cat:
            continue
        m_af = m.get("affix_type") or ""
        if m_af not in ("前缀", "后缀"):
            continue
        if af and m_af != af:
            continue
        lvl = int(m.get("level") or 1)
        if lvl > ilvl:
            continue
        src = m.get("source") or "基础"
        if src == "增幅器":
            continue
        text = m.get("text") or ""
        blob = f"{text} {m.get('name','')} {' '.join(m.get('tags') or [])} {src}".lower()
        if kws and not all(k in blob for k in kws):
            continue
        out.append({
            "affix_type": m_af,
            "name": m.get("name") or "",
            "level": lvl,
            "tier": int(m.get("tier") or 0),
            "tier_total": int(m.get("tier_total") or 0),
            "weight": int(m.get("weight") or 0),
            "source": src,
            "mod_family": list(m.get("mod_family") or []),
            "tags": list(m.get("tags") or []),
            "template_text": text,
            "rolled_text": text,
            "desecrated": ("渎灵" in src) or ("异界" in src),
        })
    out.sort(key=lambda x: (-x["level"], -x["weight"], x["template_text"]))
    return {"category": cat, "total": len(out), "items": out[:80]}


class CraftPoolReq(BaseModel):
    item: dict
    affix_filter: str = ""
    target_keywords: list[str] = Field(default_factory=list)
    min_mod_lvl: int = 0
    active_omens: list[str] = Field(default_factory=list)


@router.post("/pool")
def craft_pool(req: CraftPoolReq):
    atlas = get_atlas_db()
    return compute_next_step_odds(
        atlas,
        req.item,
        affix_filter=req.affix_filter.strip() or None,
        target_keywords=req.target_keywords,
        min_mod_lvl=req.min_mod_lvl,
        active_omens=req.active_omens,
    )


class CraftMonteCarloReq(BaseModel):
    category: str = Field(..., min_length=1, max_length=80)
    item_level: int = Field(default=82, ge=1, le=100)
    current_item: dict | None = None
    target_keywords: list[str] = Field(default_factory=list)
    affix_filter: str = ""
    max_tier: int = Field(default=2, ge=0, le=10)
    strategy: str = "chaos_whittling"
    base_cost_ex: float = Field(default=5.0, ge=0, le=50000)
    trials: int = Field(default=2000, ge=200, le=5000)


@router.post("/monte_carlo")
def craft_monte_carlo(req: CraftMonteCarloReq):
    """蒙特卡洛做装期望成本计算器（零 AI 消耗，直连 1.0 权重池与 poe.ninja 实时物价）。"""
    atlas = get_atlas_db()
    return run_monte_carlo_craft(
        atlas,
        category=req.category,
        item_level=req.item_level,
        current_item=req.current_item,
        target_keywords=req.target_keywords,
        affix_filter=req.affix_filter,
        max_tier=req.max_tier,
        strategy=req.strategy,
        base_cost_ex=req.base_cost_ex,
        trials=req.trials,
    )


class CraftApplyReq(BaseModel):
    item: dict
    action: str
    active_omens: list[str] = Field(default_factory=list)
    essence_code: str = ""
    rune_code: str = ""
    target_keywords: list[str] = Field(default_factory=list)


@router.post("/apply")
def craft_apply(req: CraftApplyReq):
    atlas = get_atlas_db()
    res = apply_craft_action(
        atlas,
        req.item,
        req.action,
        active_omens=req.active_omens,
        essence_code=req.essence_code,
        rune_code=req.rune_code,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "做装操作失败")
    remaining_omens = [o for o in req.active_omens if o not in (res.get("consumed_omens") or [])]
    res["pool"] = compute_next_step_odds(
        atlas,
        res["item"],
        target_keywords=req.target_keywords,
        active_omens=remaining_omens,
    )
    return res


def _parse_text_to_sim_item(raw_text: str) -> dict:
    atlas = get_atlas_db()
    parsed = atlas.parse_pasted_item(raw_text)
    if parsed.get("error"):
        raise HTTPException(status_code=400, detail=parsed["error"])
    pool = parsed.get("craft_pool_summary") or {}
    cat = pool.get("category") or (atlas.categories[0] if atlas.categories else "法杖")
    rar_raw = (parsed.get("rarity") or "").lower()
    if "普通" in rar_raw or "normal" in rar_raw:
        rarity = "normal"
    elif "魔法" in rar_raw or "magic" in rar_raw:
        rarity = "magic"
    elif "传奇" in rar_raw or "unique" in rar_raw:
        rarity = "unique"
    else:
        rarity = "rare"

    intel = get_mod_intel(atlas)
    ilvl_eff = int(parsed.get("item_level") or 82)
    prefixes = []
    suffixes = []
    unique_mods = []
    matched_mods: list[dict] = []
    fallback_mods: list[dict] = []
    for entry in (parsed.get("mod_slot_analysis") or []):
        line_txt = (entry.get("line") or "").strip()
        if not line_txt:
            continue
        if rarity == "unique":
            unique_mods.append(line_txt)
            continue
        is_frac = bool(entry.get("fractured")) or "(fractured)" in line_txt.lower() or "破裂" in line_txt
        is_des = bool(entry.get("desecrated")) or "(desecrated)" in line_txt.lower() or "渎灵" in line_txt
        explicit_af_hint = entry.get("affix_hint") or ""
        af_hint = explicit_af_hint or entry.get("affix_type") or ""
        tier_hint = int(entry.get("tier_hint") or 0)
        cls = intel.classify_mod_line(cat, line_txt, ilvl_hint=ilvl_eff, affix_hint=explicit_af_hint)
        af = explicit_af_hint if explicit_af_hint in ("前缀", "后缀") else (cls["affix_type"] if cls.get("matched") else (af_hint if af_hint in ("前缀", "后缀") else cls["affix_type"]))
        tier_val = int(cls["tier"] or 0) if cls.get("matched") else (tier_hint or int(cls["tier"] or 0))
        mod_obj = {
            "affix_type": af,
            "name": cls["name"] or "导入词缀",
            "level": int(cls["level"] or ilvl_eff),
            "tier": tier_val,
            "tier_total": int(cls["tier_total"] or 0),
            "weight": int(cls["weight"] or 0),
            "source": cls["source"] or "导入",
            "mod_family": list(cls["mod_family"] or []),
            "tags": list(cls["tags"] or []),
            "template_text": cls["template_text"] or line_txt,
            "rolled_text": line_txt,
            "fractured": is_frac,
            "desecrated": is_des or ("渎灵" in (cls["source"] or "")),
        }
        if cls.get("matched") or explicit_af_hint in ("前缀", "后缀"):
            matched_mods.append(mod_obj)
        else:
            fallback_mods.append(mod_obj)

    for mod_obj in matched_mods + fallback_mods:
        af = mod_obj["affix_type"]
        if af == "前缀" and len(prefixes) < 3:
            prefixes.append(mod_obj)
        elif af == "后缀" and len(suffixes) < 3:
            suffixes.append(mod_obj)
        elif len(prefixes) < 3:
            mod_obj["affix_type"] = "前缀"
            prefixes.append(mod_obj)
        elif len(suffixes) < 3:
            mod_obj["affix_type"] = "后缀"
            suffixes.append(mod_obj)

    matched_base = parsed.get("matched_base") or {}
    img_web = ""
    img_file = matched_base.get("image_file") or ""
    if img_file:
        fname = Path(img_file).name
        if (BASE_IMG_DIR / fname).exists():
            img_web = f"/base-images/{fname}"

    runes = [{"name": "已镶嵌符文", "text": r} for r in (parsed.get("rune_mods") or []) if r]
    sockets_n = max(int(parsed.get("sockets_count") or 0), len(runes))
    base_name = matched_base.get("name") or parsed.get("base_name") or parsed.get("name") or cat
    item_name = parsed.get("name") or base_name

    return {
        "category": cat,
        "base_name": base_name,
        "item_name": item_name,
        "item_level": ilvl_eff,
        "rarity": rarity,
        "image_web_path": img_web,
        "implicits": parsed.get("implicit_mods") or [],
        "properties": parsed.get("properties") or [],
        "prefixes": prefixes,
        "suffixes": suffixes,
        "unique_mods": unique_mods,
        "vaal_enchant": "",
        "corrupted": bool(parsed.get("corrupted")),
        "destroyed": False,
        "quality": int(parsed.get("quality_num") or 0),
        "sockets": sockets_n,
        "runes": runes,
        "spent": {},
    }


class CraftImportReq(BaseModel):
    raw_text: str = Field(..., min_length=2, max_length=12000)


@router.post("/import")
def craft_import(req: CraftImportReq):
    """将游戏内 Ctrl+C 文本解析并直接装载为仿真做装台可操作装备对象。"""
    atlas = get_atlas_db()
    item = _parse_text_to_sim_item(req.raw_text)
    return {
        "ok": True,
        "item": item,
        "pool": compute_next_step_odds(atlas, item),
    }


def _match_category_for_base(atlas, base_name: str, slot_hint: str = "", kind_hint: str = "") -> tuple[str, dict | None]:
    """根据中/英文底材名、护甲防御属性与 PoB2 槽位精准匹配本地词缀分类与底材图标。"""
    return resolve_base_and_category(atlas, base_name, slot_hint=slot_hint, kind_hint=kind_hint)


def _enrich_mod_list(atlas, category: str, raw_mods: list[dict], ilvl: int) -> tuple[list[dict], list[dict]]:
    """使用 ModIntelIndex（精确数值区间 + T 级分档）将词缀精准归类为前/后缀并填充真实 T1..Tn 等级。"""
    intel = get_mod_intel(atlas)
    prefixes: list[dict] = []
    suffixes: list[dict] = []
    matched_mods: list[dict] = []
    fallback_mods: list[dict] = []

    for entry in raw_mods:
        txt = (entry.get("text") or entry.get("rolled_text") or "").strip()
        if not txt:
            continue
        af_hint = entry.get("affix_type") or ""
        is_frac = bool(entry.get("fractured"))
        is_des = bool(entry.get("desecrated"))
        cls = intel.classify_mod_line(category, txt, ilvl_hint=ilvl, affix_hint=af_hint)
        af = cls["affix_type"]
        mod_obj = {
            "affix_type": af,
            "name": cls["name"] or "导入词缀",
            "level": int(cls["level"] or ilvl),
            "tier": int(cls["tier"] or 0),
            "tier_total": int(cls["tier_total"] or 0),
            "weight": int(cls["weight"] or 0),
            "source": cls["source"] or "导入",
            "mod_family": list(cls["mod_family"] or []),
            "tags": list(cls["tags"] or []),
            "template_text": cls["template_text"] or txt,
            "rolled_text": txt,
            "fractured": is_frac,
            "desecrated": is_des or ("渎灵" in (cls["source"] or "")),
        }
        if cls.get("matched") or af_hint in ("前缀", "后缀"):
            matched_mods.append(mod_obj)
        else:
            fallback_mods.append(mod_obj)

    for mod_obj in matched_mods + fallback_mods:
        af = mod_obj["affix_type"]
        if af == "前缀" and len(prefixes) < 3:
            prefixes.append(mod_obj)
        elif af == "后缀" and len(suffixes) < 3:
            suffixes.append(mod_obj)
        elif len(prefixes) < 3:
            mod_obj["affix_type"] = "前缀"
            prefixes.append(mod_obj)
        elif len(suffixes) < 3:
            mod_obj["affix_type"] = "后缀"
            suffixes.append(mod_obj)
    return prefixes, suffixes


class CraftImportPobItemReq(BaseModel):
    pob_item: dict


@router.post("/import_pob_item")
def craft_import_pob_item(req: CraftImportPobItemReq):
    """直接将 PoB2 解析出的单件装备或珠宝装载进仿真做装台（自动中文化底材与词缀）。"""
    atlas = get_atlas_db()
    i18n = get_pob_i18n(atlas)
    it = req.pob_item or {}
    base_name = str(it.get("base") or it.get("base_en") or it.get("name") or "").strip()
    slot_hint = str(it.get("slot_raw") or it.get("slot") or "")
    kind_hint = str(it.get("kind") or "")
    cat, matched_base = _match_category_for_base(atlas, base_name, slot_hint, kind_hint)
    if not matched_base and it.get("base_en"):
        cat, matched_base = _match_category_for_base(atlas, str(it.get("base_en")), slot_hint, kind_hint)

    img_web = str(it.get("image_web_path") or "").strip()
    if not img_web and str(it.get("rarity") or "").lower() == "unique":
        u_obj = i18n.lookup_unique(str(it.get("name_en") or it.get("name") or ""))
        if u_obj and u_obj.get("image_file"):
            fname = Path(u_obj["image_file"]).name
            if (UNIQUE_IMG_DIR / fname).exists():
                img_web = f"/unique-images/{fname}"
    if not img_web and matched_base and matched_base.get("image_file"):
        fname = Path(matched_base["image_file"]).name
        if (BASE_IMG_DIR / fname).exists():
            img_web = f"/base-images/{fname}"

    ilvl = int(it.get("item_level") or 82)
    rarity = str(it.get("rarity") or "rare").lower()
    if rarity not in ("normal", "magic", "rare", "unique"):
        rarity = "rare"

    explicits = [
        {**e, "text": translate_mod_en_to_cn(str(e.get("text") or ""), i18n)}
        for e in (it.get("explicits") or [])
    ]
    prefixes, suffixes = _enrich_mod_list(atlas, cat, explicits, ilvl) if rarity != "unique" else ([], [])
    unique_mods = [e.get("text") or "" for e in explicits if e.get("text")] if rarity == "unique" else []
    runes = [{"name": "PoB符文", "text": translate_mod_en_to_cn(str(r), i18n)} for r in (it.get("runes") or []) if str(r).strip()]
    sockets = max(int(it.get("sockets") or 0), len(runes))

    sim_item = {
        "category": cat,
        "base_name": (matched_base.get("name") if matched_base else i18n.translate_base(base_name)) or cat,
        "item_name": str(it.get("name") or base_name or cat),
        "item_level": ilvl,
        "rarity": rarity,
        "implicits": [translate_mod_en_to_cn(str(x), i18n) for x in (it.get("implicits") or []) if str(x).strip()],
        "image_web_path": img_web,
        "prefixes": prefixes,
        "suffixes": suffixes,
        "unique_mods": unique_mods,
        "vaal_enchant": "",
        "corrupted": bool(it.get("corrupted")),
        "destroyed": False,
        "quality": int(it.get("quality") or 0),
        "sockets": sockets,
        "runes": runes,
        "spent": {},
    }
    return {
        "ok": True,
        "item": sim_item,
        "pool": compute_next_step_odds(atlas, sim_item),
    }


class CraftImportImageReq(BaseModel):
    image_data_url: str = Field(..., min_length=30, max_length=8_500_000)
    model_slug: str = ""


_IMAGE_DATA_URL_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=\s]+$", re.IGNORECASE)
_JSON_FENCE_OCR_RE = re.compile(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", re.IGNORECASE)


@router.post("/import_image")
def craft_import_image(
    req: CraftImportImageReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """通过视觉模型识别 PoE2 装备截图，直接还原为可做装的仿真台装备（支持公测登录 20 次/天与游客 3 次/天）。"""
    img_url = (req.image_data_url or "").strip()
    if not _IMAGE_DATA_URL_RE.match(img_url):
        raise HTTPException(status_code=400, detail="请上传 PNG / JPG / WEBP 格式的装备截图")

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"

    from server.routers.desktop_sync_routes import get_vision_quota
    vq_before = get_vision_quota(db, user, guest_ip)
    if vq_before["total_available"] <= 0:
        if user is None:
            raise HTTPException(
                status_code=429,
                detail=f"今日游客免费 {vq_before['daily_limit']} 次 AI 视觉识图已用完！免费注册/登录流放实验室账号，立即解锁每日 {vq_before['member_limit']} 次高速 AI 识图（不扣每日构筑提问次数）！",
            )
        raise HTTPException(
            status_code=429,
            detail=f"今日 AI 视觉识图次数（{vq_before['daily_limit']} 次）及加油包已用完，将于明日 00:00 自动重置（前往「功能许愿池」提建议被采纳可赢永不过期视觉加油包！）。",
        )

    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(
                status_code=402,
                detail=f"可用额度不足（当前余额 ¥{micro_to_cny(bal_micro):.4f}），请在账户中兑换卡密或联系管理员充值",
            )

    model_cfg = _resolve_active_model(db, req.model_slug)
    atlas = get_atlas_db()
    cats_preview = "、".join(atlas.categories[:50])

    ocr_instruction = (
        "你是《流放之路 2》（PoE2）装备截图精准识别器。请仔细阅读这张游戏内装备/珠宝悬浮框截图，提取全部信息并**只返回一个标准 JSON 对象**（用 ```json ... ``` 包裹）：\n"
        "```json\n"
        "{\n"
        '  "category": "从下方分类中选最匹配的一项",\n'
        '  "base_name": "底材名（中文优先，如 协调法杖 / 猩红红玉）",\n'
        '  "item_name": "装备名（稀有/传奇名；蓝白装填底材名）",\n'
        '  "rarity": "normal | magic | rare | unique",\n'
        '  "item_level": 82,\n'
        '  "quality": 0,\n'
        '  "sockets": 0,\n'
        '  "corrupted": false,\n'
        '  "implicits": ["基底固有词缀1"],\n'
        '  "runes": ["已镶嵌符文或灵魂核心效果"],\n'
        '  "prefixes": [{"text": "前缀词缀完整文本", "fractured": false, "desecrated": false}],\n'
        '  "suffixes": [{"text": "后缀词缀完整文本", "fractured": false, "desecrated": false}]\n'
        "}\n"
        "```\n"
        f"可选本地分类：{cats_preview}\n"
        "注意：金黄色锁定词缀标记 fractured=true；深渊绿字渎灵词缀标记 desecrated=true；如果图中无法区分前后缀，请严格按 PoE2 1.0.0 规则（1.0 法杖/长杖/法器的 +法术技能等级 与 法术伤害总增(More)、伤害/生命/护盾/护甲/闪避/移速/精魂/命中多为前缀；攻击武器/权杖/项链/头/手/箭袋的 +技能等级、抗性、攻速、施法、暴击、属性、再生、偷取多为后缀）归类。"
    )

    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="您当前有一条 AI 请求正在执行中，请稍候完成后再试")

    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="craft_ocr")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="craft_ocr")
    except Exception:
        guard.release(guard_key)
        raise
    request_id = uuid.uuid4().hex
    try:
        payload = {
            "model": model_cfg.model_name,
            "max_tokens": 1200,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": ocr_instruction},
                        {"type": "image_url", "image_url": {"url": img_url}},
                    ],
                }
            ],
        }
        from engine.agent import call_chat_api
        with scoped_request_context(usage_collector=budget):
            raw_json = call_chat_api(
                model_cfg.base_url,
                model_cfg.api_key,
                model_cfg.model_name,
                payload["messages"],
                tools=None,
                max_tokens=1200,
                temperature=0.1,
                timeout=45,
                stage="craft_ocr",
            )

        content = (raw_json.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        sim_item = _parse_ocr_item(content, atlas)
        pool = compute_next_step_odds(atlas, sim_item)
        usage_summary = budget.summary()
        if user is not None:
            cost_micro, rem_micro = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=f"ocr-{request_id[:12]}",
                model_cfg=model_cfg,
                mode="craft_ocr",
                usage_summary=usage_summary,
                budget=budget,
                status="ok",
            )
            quota_info = get_user_daily_quota(db, user.id)
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "balance_cny": round(micro_to_cny(rem_micro), 4),
                "prompt_tokens": usage_summary["prompt_tokens"],
                "completion_tokens": usage_summary["completion_tokens"],
                "quota": quota_info,
            }
        else:
            cost_micro, quota_info = budget.settle(db, mode="craft_ocr", usage_summary=usage_summary, status="ok")
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "prompt_tokens": usage_summary["prompt_tokens"],
                "completion_tokens": usage_summary["completion_tokens"],
                "quota": quota_info,
            }
    except Exception as exc:
        db.rollback()
        err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
        budget.abort("craft_ocr", request_id, error_msg=err_txt)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"截图识别失败：{exc}") from exc
    finally:
        guard.release(guard_key)

    return {
        "ok": True,
        "item": sim_item,
        "pool": pool,
        "billing": billing_out,
        "vision_quota": get_vision_quota(db, user, guest_ip),
    }


def _parse_ocr_item(content, atlas):
    parsed_obj = None
    m = _JSON_FENCE_OCR_RE.search(content)
    if m:
        try:
            parsed_obj = json.loads(m.group(1))
        except Exception:
            parsed_obj = None
    if parsed_obj is None:
        lb, rb = content.find("{"), content.rfind("}")
        if lb >= 0 and rb > lb:
            try:
                parsed_obj = json.loads(content[lb : rb + 1])
            except Exception:
                parsed_obj = None
    if not isinstance(parsed_obj, dict):
        raise HTTPException(status_code=422, detail="未能从截图中识别出有效装备信息，请截取清晰的装备悬浮窗后再试")

    base_name = str(parsed_obj.get("base_name") or parsed_obj.get("item_name") or "").strip()
    cat_hint = str(parsed_obj.get("category") or "").strip()
    if cat_hint in atlas.categories:
        cat = cat_hint
        _, matched_base = _match_category_for_base(atlas, base_name, cat_hint)
    else:
        cat, matched_base = _match_category_for_base(atlas, base_name, cat_hint)

    img_web = ""
    if str(parsed_obj.get("rarity") or "").lower() == "unique":
        from server.pob_i18n import get_pob_i18n
        u_obj = get_pob_i18n(atlas).lookup_unique(str(parsed_obj.get("item_name") or ""))
        if u_obj and u_obj.get("image_file"):
            fname = Path(u_obj["image_file"]).name
            if (UNIQUE_IMG_DIR / fname).exists():
                img_web = f"/unique-images/{fname}"
    if not img_web and matched_base and matched_base.get("image_file"):
        fname = Path(matched_base["image_file"]).name
        if (BASE_IMG_DIR / fname).exists():
            img_web = f"/base-images/{fname}"

    ilvl = int(parsed_obj.get("item_level") or 82)
    rarity = str(parsed_obj.get("rarity") or "rare").lower()
    if rarity not in ("normal", "magic", "rare", "unique"):
        rarity = "rare"

    raw_mods = []
    for p in (parsed_obj.get("prefixes") or []):
        if isinstance(p, str):
            raw_mods.append({"text": p, "affix_type": "前缀"})
        elif isinstance(p, dict):
            raw_mods.append({**p, "affix_type": "前缀"})
    for s in (parsed_obj.get("suffixes") or []):
        if isinstance(s, str):
            raw_mods.append({"text": s, "affix_type": "后缀"})
        elif isinstance(s, dict):
            raw_mods.append({**s, "affix_type": "后缀"})

    prefixes, suffixes = _enrich_mod_list(atlas, cat, raw_mods, ilvl) if rarity != "unique" else ([], [])
    unique_mods = [m["text"] for m in raw_mods if m.get("text")] if rarity == "unique" else []
    runes = [{"name": "识别符文", "text": str(r)} for r in (parsed_obj.get("runes") or []) if str(r).strip()]
    sockets = max(int(parsed_obj.get("sockets") or 0), len(runes))

    sim_item = {
        "category": cat,
        "base_name": (matched_base.get("name") if matched_base else base_name) or cat,
        "item_name": str(parsed_obj.get("item_name") or base_name or cat),
        "item_level": ilvl,
        "rarity": rarity,
        "implicits": [str(x) for x in (parsed_obj.get("implicits") or []) if str(x).strip()],
        "image_web_path": img_web,
        "prefixes": prefixes,
        "suffixes": suffixes,
        "unique_mods": unique_mods,
        "vaal_enchant": "",
        "corrupted": bool(parsed_obj.get("corrupted")),
        "destroyed": False,
        "quality": int(parsed_obj.get("quality") or 0),
        "sockets": sockets,
        "runes": runes,
        "spent": {},
    }
    return sim_item


class CraftAiPromptReq(BaseModel):
    item: dict
    goal_text: str = ""


@router.post("/ai_prompt")
def craft_ai_prompt(req: CraftAiPromptReq):
    return {"prompt": format_sim_item_for_ai(req.item, req.goal_text)}


class CraftBlueprintReq(BaseModel):
    preferences: LocalPreferences = Field(default_factory=LocalPreferences)
    mode: str = Field("continue_base", description="reverse_finished | continue_base | from_scratch")
    item: dict | None = None
    raw_item_text: str = Field("", max_length=12000)
    goal_text: str = Field("", max_length=2000)
    budget_text: str = Field("", max_length=200)
    model_slug: str = ""


# 蓝图生成已由本地 Python 毫秒级预计算完精确前/后缀权重池、逐项命中率、精华与骨头快照，
# 采用单程直出（tools=None）彻底规避多轮工具循环超时与上游 tool-calling 过载！
_BLUEPRINT_TOOLS: list[str] = []


def _repair_blueprint_if_needed(
    raw_reply: str,
    category: str,
    *,
    base_url: str,
    api_key: str,
    model_name: str,
    on_progress=None,
) -> dict:
    """若主回复未能直接解析出可执行步骤，自动触发 1 次轻量 JSON 结构化修复（tools=None）。"""
    bp = extract_blueprint_json(raw_reply, category=category)
    if bp.get("parsed_ok") or not (raw_reply or "").strip():
        return bp
    if on_progress:
        on_progress("[自愈] 正在将分析结论封装为可执行分步蓝图卡片…")
    try:
        from engine.agent import call_chat_api

        valid_actions = ", ".join([c["id"] for c in CRAFT_CURRENCIES] + ["essence", "rune"])
        valid_omens = ", ".join(o["id"] for o in CRAFT_OMENS if o["id"] not in ("homogen_exalt", "homogen_regal"))
        repair_msgs = [
            {
                "role": "system",
                "content": "你是严格的 JSON 结构化抽取器。请把下面的 PoE2 做装攻略准确转换为一个标准 JSON 对象（只输出 ```json ... ``` 代码块，绝不输出多余解释）。",
            },
            {
                "role": "user",
                "content": (
                    f"目标部位：{category or '装备'}\n"
                    f"合法 action_id：{valid_actions}\n"
                    f"合法 omens：{valid_omens}\n\n"
                    "请把以下做装分析提取为包含 summary / worth_crafting / estimated_cost / stop_loss_tip / steps[4~6] 的 JSON：\n"
                    + raw_reply[:6000]
                ),
            },
        ]
        r_data = call_chat_api(
            base_url,
            api_key,
            model_name,
            repair_msgs,
            tools=None,
            temperature=0.0,
            max_tokens=1800,
            stage="blueprint_json_repair",
        )
        r_txt = ((r_data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        fixed = extract_blueprint_json(r_txt, category=category)
        if fixed.get("parsed_ok"):
            return fixed
    except Exception:
        pass
    return bp


_TARGET_INTENT_KEYWORDS: tuple[str, ...] = (
    "目标", "怎么做", "怎么制作", "双工艺", "反推", "制作", "做装", "成品", "攻略", "路线", "流程", "步骤",
)


def _explicit_mod_count(item: dict | None) -> int:
    if not isinstance(item, dict):
        return 0
    return len(item.get("prefixes") or []) + len(item.get("suffixes") or [])


def _resolve_blueprint_mode_and_item(
    req_mode: str,
    req_item: dict | None,
    parsed_item: dict | None,
    goal_text: str = "",
) -> tuple[str, dict | None, str]:
    """统一裁决蓝图模式与有效装备对象，杜绝 5-6 词成品装备被误当半成品或被左侧残留仿真台底材覆盖。"""
    mode = req_mode if req_mode in ("reverse_finished", "continue_base", "from_scratch") else "continue_base"
    auto_mode_note = ""
    goal_clean = (goal_text or "").strip()

    if mode == "continue_base" and parsed_item is not None:
        mod_cnt = _explicit_mod_count(parsed_item)
        is_target_intent = (not goal_clean) or any(kw in goal_clean for kw in _TARGET_INTENT_KEYWORDS)
        if mod_cnt >= 5 and is_target_intent:
            mode = "reverse_finished"
            auto_mode_note = f"检测到您贴入的是 {mod_cnt} 词成品装备，已自动切换为「成品反推做装路线」模式"
            return mode, parsed_item, auto_mode_note
        # 半成品续做且用户贴入了真实装备文本时，始终优先使用 parsed_item，绝不被左侧残留画布底材覆盖
        return mode, parsed_item, auto_mode_note

    if mode == "reverse_finished":
        return mode, (parsed_item or req_item), auto_mode_note

    return mode, (parsed_item or req_item), auto_mode_note


@router.post("/ai_blueprint")
def craft_ai_blueprint(
    req: CraftBlueprintReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """AI 引导式分步做装蓝图：成品反推 / 半成品续做 / 白底规划（公测免费按次 + 游客试问）。"""
    mode = req.mode if req.mode in ("reverse_finished", "continue_base", "from_scratch") else "continue_base"
    if not req.item and not req.raw_item_text.strip() and not req.goal_text.strip():
        raise HTTPException(status_code=400, detail="请至少提供当前胚子、粘贴装备文本或做装目标描述")
    if req.goal_text.strip():
        ok_scope, refusal = check_poe2_scope(
            [{"role": "user", "content": req.goal_text.strip()}],
            has_tree_context=bool(req.item or req.raw_item_text.strip()),
        )
        if not ok_scope:
            raise HTTPException(status_code=400, detail=refusal)

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"

    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(
                status_code=402,
                detail=f"可用额度不足（当前余额 ¥{micro_to_cny(bal_micro):.4f}），请在账户中兑换卡密或联系管理员充值",
            )

    model_cfg = _resolve_active_model(db, req.model_slug)
    rs, custom_logic, unique_tags = req.preferences.unpack()

    parsed_item = None
    if req.raw_item_text.strip():
        try:
            parsed_item = _parse_text_to_sim_item(req.raw_item_text)
        except HTTPException:
            parsed_item = None

    mode, working_item, auto_mode_note = _resolve_blueprint_mode_and_item(
        req.mode, req.item, parsed_item, req.goal_text
    )
    item_cat = (working_item or parsed_item or {}).get("category") or ""
    atlas = get_atlas_db()
    prompt_text = build_blueprint_prompt(
        mode=mode,
        item=working_item,
        raw_item_text=req.raw_item_text,
        goal_text=req.goal_text,
        budget_text=req.budget_text,
        db=atlas,
    )
    rs = dict(rs)
    rs["require_tool_first"] = False
    rs["single_max_steps"] = 2
    rs["request_timeout_sec"] = max(int(rs.get("request_timeout_sec") or 240), 240)

    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="您当前有一条 AI 请求正在执行中，请稍候完成后再试")

    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="craft_blueprint")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="craft_blueprint")
    except Exception:
        guard.release(guard_key)
        raise
    request_id = uuid.uuid4().hex
    exec_uid = user.id if user is not None else guest_cancel_uid(guest_ip)
    try:
        res, usage_summary, elapsed = execute_agent_chat(
            user_id=exec_uid,
            request_id=request_id,
            user_messages=[{"role": "user", "content": prompt_text}],
            base_url=model_cfg.base_url,
            api_key=model_cfg.api_key,
            model_name=model_cfg.model_name,
            fast_model_name=model_cfg.fast_model_name or "",
            mode="single",
            concise=False,
            runtime_settings=rs,
            collector=budget,
            custom_logic=custom_logic,
            unique_tags=unique_tags,
            allowed_tools=_BLUEPRINT_TOOLS,
            custom_system_prompt=CRAFT_BLUEPRINT_SYSTEM_PROMPT + POE2_SCOPE_SYSTEM_GUARD,
        )
        raw_reply = sanitize_poe2_terms(res.get("reply") or "")
        with scoped_request_context(usage_collector=budget):
            blueprint = _repair_blueprint_if_needed(
                raw_reply,
                item_cat,
                base_url=model_cfg.base_url,
                api_key=model_cfg.api_key,
                model_name=model_cfg.model_name,
            )
        if budget.summary()["calls_count"]:
            usage_summary = budget.summary()
        if user is not None:
            cost_micro, rem_micro = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=f"blueprint-{request_id[:12]}",
                model_cfg=model_cfg,
                mode="craft_blueprint",
                usage_summary=usage_summary,
                budget=budget,
                status="ok",
            )
            quota_info = get_user_daily_quota(db, user.id)
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "balance_cny": round(micro_to_cny(rem_micro), 4),
                "prompt_tokens": int(usage_summary.get("prompt_tokens") or 0),
                "completion_tokens": int(usage_summary.get("completion_tokens") or 0),
                "quota": quota_info,
            }
        else:
            cost_micro, quota_info = budget.settle(db, mode="craft_blueprint", usage_summary=usage_summary, status="ok")
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "prompt_tokens": int(usage_summary.get("prompt_tokens") or 0),
                "completion_tokens": int(usage_summary.get("completion_tokens") or 0),
                "quota": quota_info,
            }
    except Exception as exc:
        db.rollback()
        err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
        budget.abort("craft_blueprint", request_id, error_msg=err_txt)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"生成做装蓝图失败：{exc}") from exc
    finally:
        guard.release(guard_key)

    return {
        "ok": True,
        "mode": mode,
        "auto_mode_note": auto_mode_note,
        "blueprint": blueprint,
        "raw_reply": raw_reply,
        "parsed_item": parsed_item,
        "tool_trace": res.get("tool_trace") or [],
        "elapsed_sec": elapsed,
        "billing": billing_out,
    }


@router.post("/ai_blueprint/stream")
async def craft_ai_blueprint_stream(
    req: CraftBlueprintReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """SSE 流式 AI 分步做装蓝图：实时推送本地权重快照、工具进度、正文流与最终可执行步骤卡片。"""
    mode = req.mode if req.mode in ("reverse_finished", "continue_base", "from_scratch") else "continue_base"
    if not req.item and not req.raw_item_text.strip() and not req.goal_text.strip():
        raise HTTPException(status_code=400, detail="请至少提供当前胚子、粘贴装备文本或做装目标描述")
    if req.goal_text.strip():
        ok_scope, refusal = check_poe2_scope(
            [{"role": "user", "content": req.goal_text.strip()}],
            has_tree_context=bool(req.item or req.raw_item_text.strip()),
        )
        if not ok_scope:
            raise HTTPException(status_code=400, detail=refusal)

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"

    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(
                status_code=402,
                detail=f"可用额度不足（当前余额 ¥{micro_to_cny(bal_micro):.4f}），请在账户中兑换卡密或联系管理员充值",
            )

    model_cfg = _resolve_active_model(db, req.model_slug)
    rs, custom_logic, unique_tags = req.preferences.unpack()
    rs = dict(rs)
    rs["require_tool_first"] = False
    rs["single_max_steps"] = 2
    rs["request_timeout_sec"] = max(int(rs.get("request_timeout_sec") or 240), 240)

    parsed_item = None
    if req.raw_item_text.strip():
        try:
            parsed_item = _parse_text_to_sim_item(req.raw_item_text)
        except HTTPException:
            parsed_item = None

    mode, working_item, auto_mode_note = _resolve_blueprint_mode_and_item(
        req.mode, req.item, parsed_item, req.goal_text
    )
    item_cat = (working_item or parsed_item or {}).get("category") or ""
    atlas = get_atlas_db()
    prompt_text = build_blueprint_prompt(
        mode=mode,
        item=working_item,
        raw_item_text=req.raw_item_text,
        goal_text=req.goal_text,
        budget_text=req.budget_text,
        db=atlas,
    )

    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="您当前有一条 AI 请求正在执行中，请稍候完成后再试")

    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="craft_blueprint")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="craft_blueprint")
    except Exception:
        guard.release(guard_key)
        raise
    request_id = uuid.uuid4().hex
    model_id = model_cfg.id
    model_display = mask_public_model_label(model_cfg.display_name)
    base_url = model_cfg.base_url
    api_key = model_cfg.api_key
    model_name = model_cfg.model_name
    fast_model_name = model_cfg.fast_model_name or ""
    user_id = user.id if user is not None else None
    exec_uid = user.id if user is not None else guest_cancel_uid(guest_ip)
    cat_label = item_cat or "目标装备"

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    def _emit(ev: str, data: dict):
        loop.call_soon_threadsafe(queue.put_nowait, (ev, data))

    def _worker():
        try:
            if auto_mode_note:
                _emit("progress", {"text": f"[自动识别] {auto_mode_note}"})
            _emit("progress", {"text": f"[01] 已预计算「{cat_label}」本地前/后缀权重池、精华与亵渎骨头快照"})
            _emit("progress", {"text": f"[02] 正在连接 {model_display} 推演分步做装蓝图…"})
            res, usage_summary, elapsed = execute_agent_chat(
                user_id=exec_uid,
                request_id=request_id,
                user_messages=[{"role": "user", "content": prompt_text}],
                base_url=base_url,
                api_key=api_key,
                model_name=model_name,
                fast_model_name=fast_model_name,
                mode="single",
                concise=False,
                runtime_settings=rs,
                collector=budget,
                custom_logic=custom_logic,
                unique_tags=unique_tags,
                on_progress=lambda txt: _emit("progress", {"text": txt}),
                on_delta=lambda ch: _emit("delta", {"text": ch}),
                allowed_tools=_BLUEPRINT_TOOLS,
                custom_system_prompt=CRAFT_BLUEPRINT_SYSTEM_PROMPT + POE2_SCOPE_SYSTEM_GUARD,
            )
            if res.get("cancelled"):
                with database_mod.SessionLocal() as sdb:
                    if user_id is not None:
                        m_obj = sdb.get(LLMModel, model_id)
                        settle_chat_usage(
                            sdb,
                            user_id=user_id,
                            conversation_id=f"blueprint-{request_id[:12]}",
                            model_cfg=m_obj,
                            mode="craft_blueprint",
                            usage_summary=usage_summary,
                            budget=budget,
                            status="cancelled",
                        )
                    else:
                        budget.settle(sdb, mode="craft_blueprint", usage_summary=usage_summary, status="cancelled")
                _emit("error", {"error": "已中止生成做装蓝图"})
                return

            raw_reply = sanitize_poe2_terms(res.get("reply") or "")
            with scoped_request_context(usage_collector=budget):
                blueprint = _repair_blueprint_if_needed(
                    raw_reply,
                    item_cat,
                    base_url=base_url,
                    api_key=api_key,
                    model_name=model_name,
                    on_progress=lambda txt: _emit("progress", {"text": txt}),
                )
            if budget.summary()["calls_count"]:
                usage_summary = budget.summary()
            with database_mod.SessionLocal() as sdb:
                if user_id is not None:
                    m_obj = sdb.get(LLMModel, model_id)
                    cost_micro, rem_micro = settle_chat_usage(
                        sdb,
                        user_id=user_id,
                        conversation_id=f"blueprint-{request_id[:12]}",
                        model_cfg=m_obj,
                        mode="craft_blueprint",
                        usage_summary=usage_summary,
                        budget=budget,
                        status="ok",
                    )
                    quota_info = get_user_daily_quota(sdb, user_id)
                    billing_out = {
                        "model_name": model_display,
                        "cost_cny": round(micro_to_cny(cost_micro), 6),
                        "balance_cny": round(micro_to_cny(rem_micro), 4),
                        "prompt_tokens": int(usage_summary.get("prompt_tokens") or 0),
                        "completion_tokens": int(usage_summary.get("completion_tokens") or 0),
                        "quota": quota_info,
                    }
                else:
                    cost_micro, quota_info = budget.settle(
                        sdb, mode="craft_blueprint", usage_summary=usage_summary, status="ok"
                    )
                    billing_out = {
                        "model_name": model_display,
                        "cost_cny": round(micro_to_cny(cost_micro), 6),
                        "prompt_tokens": int(usage_summary.get("prompt_tokens") or 0),
                        "completion_tokens": int(usage_summary.get("completion_tokens") or 0),
                        "quota": quota_info,
                    }
            _emit("done", {
                "ok": True,
                "mode": mode,
                "auto_mode_note": auto_mode_note,
                "blueprint": blueprint,
                "raw_reply": raw_reply,
                "parsed_item": parsed_item,
                "tool_trace": res.get("tool_trace") or [],
                "elapsed_sec": elapsed,
                "billing": billing_out,
            })
        except Exception as exc:
            err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
            budget.abort("craft_blueprint", request_id, error_msg=err_txt)
            _emit("error", {"error": f"生成做装蓝图失败：{exc}"})
        finally:
            guard.release(guard_key)
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=_worker, daemon=True).start()

    async def _gen():
        yield f"event: meta\ndata: {json.dumps({'request_id': request_id, 'model_name': model_display, 'mode': mode, 'auto_mode_note': auto_mode_note}, ensure_ascii=False)}\n\n"
        try:
            while True:
                try:
                    item_ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if item_ev is None:
                    break
                ev_name, payload = item_ev
                yield f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except asyncio.CancelledError:
            mark_request_cancelled(exec_uid, request_id)
            raise

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
