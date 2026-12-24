"""全量只读图鉴查询 API 与静态游戏图片服务（游客可免费访问，登录后自动叠加个人暗金标签）。"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from server.atlas import (
    ASC_IMG_DIR,
    ASSETS_DIR,
    BASE_IMG_DIR,
    CRAFTING_IMG_DIR,
    EMO_IMG_DIR,
    PASSIVE_ASSET_DIR,
    SKILL_ICON_DIR,
    UNIQUE_IMG_DIR,
    get_atlas_db,
    get_passive_atlas,
    get_passive_payload,
)
from server.auth import get_optional_user
from server.database import get_db
from server.model_display import (
    mask_public_model_description,
    mask_public_model_label,
    mask_public_model_slug,
)
from server.models import LLMModel, User
from server.chat_service import LocalPreferences
from server.request_context import scoped_request_context
from sqlalchemy import select
from engine.version import get_local_version

router = APIRouter(tags=["atlas"])


@router.get("/api/config")
def api_config(
    user: User | None = Depends(get_optional_user),
    db_sess: Session = Depends(get_db),
):
    atlas = get_atlas_db()
    u_tags = {}

    models = db_sess.execute(
        select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order, LLMModel.id)
    ).scalars().all()
    public_models = [
        {
            "slug": mask_public_model_slug(m.slug),
            "display_name": mask_public_model_label(m.display_name),
            "provider": "midcode",
            "input_price_cny_per_1m": m.input_price_cny_per_1m,
            "cached_input_price_cny_per_1m": m.cached_input_price_cny_per_1m,
            "output_price_cny_per_1m": m.output_price_cny_per_1m,
            "is_default": m.is_default,
            "description": mask_public_model_description(m.description),
            "configured": bool((m.api_key or "").strip()),
        }
        for m in models
    ]
    default_slug = next((m["slug"] for m in public_models if m["is_default"]), public_models[0]["slug"] if public_models else "")

    with scoped_request_context(unique_tags=u_tags):
        custom_tags_list = atlas.all_custom_unique_tags()

    return {
        "version": get_local_version(),
        "edition": "cloud-multiuser",
        "models": public_models,
        "default_model_slug": default_slug,
        "stats": {
            "total_records": len(atlas.mods),
            "category_count": len(atlas.categories),
            "categories": atlas.categories,
            "sources": atlas.sources,
            "unique_count": len(atlas.uniques),
            "unique_tabs": atlas.unique_tabs,
            "unique_classes": atlas.unique_classes,
            "unique_custom_tags": custom_tags_list,
            "skill_count": len(atlas.skills),
            "keyword_count": len(atlas.keywords),
            "passive_count": len(atlas.passive_valid_list),
            "anoint_count": len(atlas.anoints),
            "base_count": len(atlas.bases),
            "base_groups": atlas.base_groups,
            "base_categories": atlas.base_categories,
            "vaal_enchant_count": len(atlas.vaal_enchants),
            "crafting_count": len(atlas.crafting),
        },
        "unique_index": [
            {"name": u.get("name", ""), "slug": u.get("slug", ""), "item_class": u.get("item_class", "")}
            for u in atlas.uniques
            if u.get("name") and u.get("slug")
        ],
        "skill_index": [
            {"name": s.get("name", ""), "slug": s.get("slug", ""), "category": s.get("category", "")}
            for s in atlas.skills
            if s.get("name") and s.get("slug")
        ],
        "base_index": [
            {"name": b.get("name", ""), "slug": b.get("slug", ""), "category": b.get("category", "")}
            for b in atlas.bases
            if b.get("name") and len(b.get("name", "")) >= 3
        ],
    }


@router.get("/api/hover_data")
def api_hover_data(
    scope: str = Query(default="keywords"),
    slug: str = Query(default=""),
):
    atlas = get_atlas_db()
    s_lower = (scope or "keywords").strip().lower()
    payload: dict = {}

    if s_lower in ("keywords", "all"):
        payload["keywords"] = {
            alias: {"name": kw["name"], "description": kw["description"]}
            for alias, kw in atlas.keywords_by_alias.items()
        }
    if s_lower in ("skills", "all"):
        skills_map = {}
        for s in atlas.skills:
            icon_f = s.get("icon_file") or ""
            item = dict(s)
            item["icon_web_path"] = f"/skill-icons/{Path(icon_f).name}" if icon_f else ""
            skills_map[s["slug"]] = item
        payload["skills"] = skills_map
    if s_lower == "skill":
        skill = atlas.skills_by_slug.get(slug.strip())
        if not skill:
            raise HTTPException(status_code=404, detail=f"未找到技能: {slug}")
        icon_f = skill.get("icon_file") or ""
        item = dict(skill)
        item["icon_web_path"] = f"/skill-icons/{Path(icon_f).name}" if icon_f else ""
        payload["skill"] = item
    return payload


@router.get("/api/crafting")
def api_crafting():
    atlas = get_atlas_db()
    items = []
    for c in atlas.crafting:
        obj = dict(c)
        img_f = c.get("image_file") or ""
        if img_f and (CRAFTING_IMG_DIR / Path(img_f).name).exists():
            obj["icon_web_path"] = f"/crafting-images/{Path(img_f).name}"
        else:
            obj["icon_web_path"] = c.get("image_url") or ""
        items.append(obj)
    return {"total": len(items), "categories": atlas.crafting_categories, "items": items}


@router.get("/api/anoints")
def api_anoints():
    atlas = get_atlas_db()
    emos = []
    for e in atlas.emotions:
        obj = dict(e)
        obj["icon_web_path"] = f"/emotion-images/{Path(e['icon_file']).name}" if e.get("icon_file") else ""
        emos.append(obj)
    return {"emotions": emos, "anoints": atlas.anoints}


@router.get("/api/ascendancies")
def api_ascendancies():
    atlas = get_atlas_db()
    items = []
    for a in atlas.ascendancies:
        obj = dict(a)
        obj["icon_web_path"] = f"/ascendancy-images/{Path(a['icon_file']).name}" if a.get("icon_file") else ""
        obj["base_icon_web_path"] = f"/ascendancy-images/{Path(a['base_icon_file']).name}" if a.get("base_icon_file") else ""
        items.append(obj)
    return {"total": len(items), "items": items}


@router.get("/api/passive_graph")
def api_passive_graph():
    return get_passive_payload()


@router.get("/api/passive_atlas")
def api_passive_atlas():
    return get_passive_atlas()


@router.get("/api/unique/{slug}")
def api_unique_detail(
    slug: str,
    user: User | None = Depends(get_optional_user),
    db_sess: Session = Depends(get_db),
):
    atlas = get_atlas_db()
    u_tags = {}
    with scoped_request_context(unique_tags=u_tags):
        item = atlas.get_unique_by_slug(slug.strip())
    if not item:
        raise HTTPException(status_code=404, detail=f"未找到暗金: {slug}")
    return item


@router.get("/api/skill/{slug}")
def api_skill_detail(slug: str):
    atlas = get_atlas_db()
    item = atlas.get_skill_detail(slug.strip())
    if not item:
        raise HTTPException(status_code=404, detail=f"未找到技能: {slug}")
    return item


@router.post("/api/search")
def api_search_mods(body: dict):
    atlas = get_atlas_db()
    kw_str = (body.get("keywords") or "").strip()
    keywords = [k for k in kw_str.split() if k] if kw_str else None
    min_num = body.get("min_number")
    min_num = float(min_num) if min_num not in (None, "") else None
    max_ilvl = body.get("max_ilvl")
    max_ilvl = int(max_ilvl) if max_ilvl not in (None, "") else None
    return atlas.search_mods(
        keywords=keywords,
        category=(body.get("category") or "").strip() or None,
        source=(body.get("source") or "").strip() or None,
        affix_type=(body.get("affix_type") or "").strip() or None,
        max_ilvl=max_ilvl,
        min_number=min_num,
        limit=100,
    )


@router.post("/api/search_uniques")
def api_search_uniques(
    body: dict,
    user: User | None = Depends(get_optional_user),
    db_sess: Session = Depends(get_db),
):
    atlas = get_atlas_db()
    u_tags = {}
    if user:
        try:
            u_tags = LocalPreferences(unique_tags=body.get('unique_tags', {})).unpack()[2]
        except ValueError:
            raise HTTPException(422, '标签格式错误') from None
    kw_str = (body.get("keywords") or "").strip()
    keywords = [k for k in kw_str.split() if k] if kw_str else None
    with scoped_request_context(unique_tags=u_tags):
        return atlas.search_uniques(
            keywords=keywords,
            item_class=(body.get("item_class") or "").strip() or None,
            tab=(body.get("tab") or "").strip() or None,
            custom_tag=(body.get("custom_tag") or "").strip() or None,
            only_cultivated=bool(body.get("only_cultivated")),
            limit=60,
        )


@router.post("/api/passive_path")
def api_passive_path(body: dict):
    atlas = get_atlas_db()
    start = (body.get("start") or "").strip()
    targets = body.get("targets") or []
    if not start or not isinstance(targets, list) or not targets:
        raise HTTPException(status_code=400, detail="需要提供起点 start 和至少一个目标 targets")
    return atlas.shortest_passive_path(start, targets)


@router.post("/api/search_skills")
def api_search_skills(body: dict):
    atlas = get_atlas_db()
    kw_str = (body.get("keywords") or "").strip()
    keywords = [k for k in kw_str.split() if k] if kw_str else None
    res = atlas.search_skills(
        keywords=keywords,
        category=(body.get("category") or "").strip() or None,
        gem_color=(body.get("gem_color") or "").strip() or None,
        tags=body.get("tags") or None,
        compact=True,
        limit=0,
    )
    res["facets"] = atlas.skill_facets
    return res


@router.post("/api/search_bases")
def api_search_bases(body: dict):
    atlas = get_atlas_db()
    kw_str = (body.get("keywords") or "").strip()
    keywords = [k for k in kw_str.split() if k] if kw_str else None
    res = atlas.search_bases(
        keywords=keywords,
        group=(body.get("group") or "").strip() or None,
        category=(body.get("category") or "").strip() or None,
        has_implicit=bool(body.get("has_implicit")),
        sort_by=(body.get("sort_by") or "req_level").strip(),
        limit=120,
    )
    for it in res.get("items", []):
        img_f = it.get("image_file") or ""
        if img_f and (BASE_IMG_DIR / Path(img_f).name).exists():
            it["image_web_path"] = f"/base-images/{Path(img_f).name}"
        else:
            it["image_web_path"] = it.get("image_url") or ""
    return res


@router.post("/api/search_vaal_enchants")
def api_search_vaal_enchants(body: dict):
    atlas = get_atlas_db()
    kw_str = (body.get("keywords") or "").strip()
    keywords = [k for k in kw_str.split() if k] if kw_str else None
    return atlas.search_vaal_enchants(
        category=(body.get("category") or "").strip() or None,
        group=(body.get("group") or "").strip() or None,
        keywords=keywords,
        limit=120,
    )


def _serve_safe_image(base_dir: Path, filename: str, max_age: int = 86400) -> FileResponse:
    safe_name = Path(filename).name
    target = (base_dir / safe_name).resolve()
    if not str(target).startswith(str(base_dir.resolve())) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="资源不存在")
    return FileResponse(target, headers={"Cache-Control": f"public, max-age={max_age}"})


@router.get("/unique-images/{filename}")
def img_unique(filename: str):
    return _serve_safe_image(UNIQUE_IMG_DIR, filename)


@router.get("/skill-icons/{filename}")
def img_skill(filename: str):
    return _serve_safe_image(SKILL_ICON_DIR, filename)


@router.get("/ascendancy-images/{filename}")
def img_asc(filename: str):
    return _serve_safe_image(ASC_IMG_DIR, filename)


@router.get("/emotion-images/{filename}")
def img_emotion(filename: str):
    return _serve_safe_image(EMO_IMG_DIR, filename)


@router.get("/passive-assets/{filename}")
def img_passive(filename: str):
    return _serve_safe_image(PASSIVE_ASSET_DIR, filename, max_age=604800)


@router.get("/base-images/{filename}")
def img_base(filename: str):
    return _serve_safe_image(BASE_IMG_DIR, filename)


@router.get("/crafting-images/{filename}")
def img_crafting(filename: str):
    return _serve_safe_image(CRAFTING_IMG_DIR, filename)


@router.get("/assets/{filename}")
def img_assets(filename: str):
    return _serve_safe_image(ASSETS_DIR, filename)


# ---------------------------------------------------------------------------
# LLM-Wiki 知识库与 poe.ninja 实时市价接口
# ---------------------------------------------------------------------------
_LAST_MARKET_REFRESH_TS = 0.0


@router.get("/api/wiki/pages")
def api_wiki_pages():
    from server.wiki_engine import list_wiki_pages
    pages = list_wiki_pages()
    return {"ok": True, "total": len(pages), "pages": pages}


@router.get("/api/wiki/page/{slug}")
def api_wiki_page(slug: str, section: str = Query(default="")):
    from server.wiki_engine import read_wiki_page
    res = read_wiki_page(slug=slug, section=section)
    if res.get("error"):
        raise HTTPException(status_code=404, detail=res["error"])
    return {"ok": True, **res}


@router.get("/api/wiki/search")
def api_wiki_search(q: str = Query(default=""), top_k: int = Query(default=6, ge=1, le=20)):
    from server.wiki_engine import search_wiki
    res = search_wiki(query=q, top_k=top_k)
    return {"ok": True, **res}


@router.get("/api/market/prices")
def api_market_prices(
    q: str = Query(default=""),
    category: str = Query(default=""),
    limit: int = Query(default=2000, ge=1, le=3000),
):
    from server.poe_ninja import (
        ALL_MARKET_TYPES,
        load_cn_market_cache,
        load_poe_ninja_cache,
        query_market_prices,
        translate_league_cn,
    )
    atlas = get_atlas_db()
    snap = load_poe_ninja_cache(atlas, auto_refresh=False)
    res = query_market_prices(query=q, category=category, limit=limit, db=atlas)
    res["categories"] = [zh for _, zh in ALL_MARKET_TYPES]
    avail = snap.get("available_leagues") or []
    res["available_leagues"] = avail
    res["available_leagues_cn"] = {lg: translate_league_cn(lg) for lg in avail}
    res["meta_builds"] = snap.get("meta_builds") or []
    try:
        from server.main import CN_MARKET_AUTO_STATE, MARKET_AUTO_STATE
        auto_state = dict(MARKET_AUTO_STATE)
        cn_auto_state = dict(CN_MARKET_AUTO_STATE)
    except Exception:
        auto_state = {"interval_sec": 1800, "last_auto_ok_ts": 0.0, "next_refresh_ts": 0.0, "last_error": ""}
        cn_auto_state = {"enabled": False, "interval_sec": 3600, "cookie_expired": False, "last_error": ""}
    res["auto_refresh"] = {
        "enabled": True,
        "interval_min": max(1, int(round(float(auto_state.get("interval_sec") or 1800) / 60))),
        "last_auto_ok_ts": float(auto_state.get("last_auto_ok_ts") or snap.get("updated_at") or 0),
        "next_refresh_ts": float(auto_state.get("next_refresh_ts") or 0),
        "last_error": str(auto_state.get("last_error") or ""),
    }
    cn_snap = load_cn_market_cache()
    cn_by_name: dict[str, dict] = {}
    for ci in (cn_snap.get("items") or []):
        if ci.get("name_cn"):
            cn_by_name[str(ci["name_cn"]).strip()] = ci
        if ci.get("name_en"):
            cn_by_name[str(ci["name_en"]).strip().lower()] = ci
        if isinstance(ci.get("aliases"), (list, tuple)):
            for al in ci["aliases"]:
                als = str(al or "").strip()
                if als:
                    cn_by_name.setdefault(als, ci)
                    cn_by_name.setdefault(als.lower(), ci)
    res["cn_live"] = {
        "available": bool(cn_snap.get("available")),
        "provider": cn_snap.get("provider") or "",
        # Report the origin recorded at sampling time, not the current settings.
        # Older snapshots have no proof of the upstream host.
        "source_host": "poecurrency.top" if cn_snap.get("provider") == "cn_live_api" and cn_snap.get("source_host") == "poecurrency.top" else "",
        "source_mode": cn_snap.get("source_mode") if cn_snap.get("source_mode") in ("public", "validated") else "",
        "source": cn_snap.get("source") or "poe.game.qq.com",
        "league": cn_snap.get("league") or "",
        "updated_at": cn_snap.get("updated_at_iso") or "",
        "updated_at_ts": cn_snap.get("updated_at") or 0,
        "stale": bool(cn_snap.get("stale") or cn_auto_state.get("last_error")),
        "rates": cn_snap.get("rates") or {},
        "item_count": int(cn_snap.get("item_count") or 0),
        "quarantined_count": int(cn_snap.get("quarantined_count") or 0),
        "prices_map": cn_by_name,
        "items": cn_snap.get("items") or [],
        "auto_refresh": {
            "enabled": bool(cn_auto_state.get("enabled")),
            "provider": str(cn_auto_state.get("provider") or cn_snap.get("provider") or ""),
            "interval_min": max(1, int(round(float(cn_auto_state.get("interval_sec") or 1800) / 60))),
            "cookie_expired": bool(cn_auto_state.get("cookie_expired")),
            "last_error": str(cn_auto_state.get("last_error") or ""),
        },
    }
    try:
        from server.tablet_market import get_tablet_market_snapshot

        tm_global = get_tablet_market_snapshot("global", db=atlas)
        tm_cn = get_tablet_market_snapshot("cn", db=atlas)
        res["tablet_market"] = {
            "endpoint": "/api/workshop/tablet_prices",
            "updated_at": tm_global.get("updated_at") or "",
            "affix_count": int(tm_global.get("affix_count") or 0),
            "base_prices": tm_global.get("base_prices") or {},
            "unique_tablets": tm_global.get("unique_tablets") or {},
            "global": tm_global,
            "cn": tm_cn,
        }
    except Exception:
        pass
    return {"ok": True, **res}


@router.get("/api/market/cn_prices")
def api_market_cn_prices():
    from server.poe_ninja import load_cn_market_cache
    return {"ok": True, **load_cn_market_cache()}


@router.post("/api/market/cn_push")
def api_market_cn_push(
    body: dict,
    user: User | None = Depends(get_optional_user),
    x_cn_sync_token: str | None = Header(default=None),
):
    """接收管理员或授权国服采集器推送的腾讯国服实盘通货/预兆报价。"""
    from server.poe_ninja import save_cn_market_cache
    env_tok = (os.environ.get("CN_MARKET_SYNC_TOKEN") or "").strip()
    is_admin = bool(user and getattr(user, "is_admin", False))
    token_ok = bool(env_tok and x_cn_sync_token and x_cn_sync_token.strip() == env_tok)
    if not (is_admin or token_ok):
        raise HTTPException(status_code=403, detail="需要管理员登录或有效的 X-CN-Sync-Token 才能推送国服实盘报价")
    try:
        # A pushed snapshot is not evidence of the provider contacted by this server.
        payload = dict(body) if isinstance(body, dict) else {}
        payload.pop("source_host", None)
        payload.pop("source_mode", None)
        saved = save_cn_market_cache(payload)
        return {"ok": True, "item_count": saved.get("item_count", 0), "updated_at": saved.get("updated_at_iso", ""), "rates": saved.get("rates") or {}}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get("/api/market/meta_builds")
def api_market_meta_builds(
    q: str = Query(default=""),
    ascendancy: str = Query(default=""),
    skill: str = Query(default=""),
    unique: str = Query(default=""),
    budget: str = Query(default=""),
    playstyle: str = Query(default=""),
    season: str = Query(default=""),
    defense: str = Query(default=""),
    sort_by: str = Query(default=""),
    only_round1: bool = Query(default=False),
    limit: int = Query(default=120, ge=1, le=200),
):
    from server.meta_builds import search_meta_builds
    res = search_meta_builds(
        query=q,
        ascendancy=ascendancy,
        skill=skill,
        unique=unique,
        budget=budget,
        playstyle=playstyle,
        season=season,
        defense=defense,
        sort_by=sort_by,
        only_round1=only_round1,
        limit=limit,
    )
    return {"ok": True, **res}


@router.post("/api/market/refresh")
def api_market_refresh(body: dict | None = None):
    import time as _time
    global _LAST_MARKET_REFRESH_TS
    now = _time.time()
    league = ((body or {}).get("league") or "").strip() if isinstance(body, dict) else ""
    if not league and (now - _LAST_MARKET_REFRESH_TS) < 60.0:
        from server.poe_ninja import load_poe_ninja_cache
        snap = load_poe_ninja_cache(get_atlas_db(), auto_refresh=False)
        return {
            "ok": True,
            "cached": True,
            "league": snap.get("league"),
            "updated_at": snap.get("updated_at_iso"),
            "item_count": snap.get("item_count", len(snap.get("items") or [])),
            "rates": snap.get("rates") or {},
        }
    from server.poe_ninja import refresh_poe_ninja_cache
    try:
        snap = refresh_poe_ninja_cache(get_atlas_db(), league=league)
        _LAST_MARKET_REFRESH_TS = now
        return {
            "ok": True,
            "cached": False,
            "league": snap.get("league"),
            "updated_at": snap.get("updated_at_iso"),
            "item_count": snap.get("item_count", 0),
            "rates": snap.get("rates") or {},
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"刷新国际服实时市价失败：{e}")
