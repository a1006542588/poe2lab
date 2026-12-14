"""流放实验室 · 实用工坊 API 路由（掉落过滤 + 国际服汉化 + 国服/国际服功能补丁）。"""
from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field

from server.atlas import get_atlas_db
from server.poe_ninja import load_poe_ninja_cache
from server.workshop import (
    build_ini_config,
    build_localization_pack,
    build_loot_filter,
    build_regex_string,
    build_utility_patch_bundle,
    get_workshop_catalog,
    package_filter_zip,
    package_ini_zip,
    package_localization_client_zip,
    package_utility_patch_zip,
    parse_loot_filter,
)

router = APIRouter(prefix="/api/workshop", tags=["workshop"])


def _attachment_headers(filename: str) -> dict[str, str]:
    ascii_fallback = "".join(ch if 32 <= ord(ch) < 127 and ch not in '\\/"' else "_" for ch in filename) or "poe2lab_export"
    return {
        "Content-Disposition": f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(filename)}',
        "Cache-Control": "no-store",
    }


def _load_market_snap():
    atlas = get_atlas_db()
    try:
        snap = load_poe_ninja_cache(atlas, auto_refresh=False)
    except Exception:
        snap = {}
    return atlas, snap


@router.get("/catalog")
def api_workshop_catalog():
    atlas, snap = _load_market_snap()
    return get_workshop_catalog(atlas, snap)


class FilterConfigReq(BaseModel):
    filter_name: str = ""
    strictness: int = Field(default=2, ge=0, le=5)
    server_lang: str = "global_en"
    theme: str = "sanctum_gold"
    use_live_market: bool = True
    min_waystone_tier: int = Field(default=5, ge=1, le=16)
    min_skill_gem_level: int = Field(default=14, ge=1, le=20)
    min_base_ilvl: int = Field(default=78, ge=1, le=86)
    min_gold: int = Field(default=250, ge=0, le=50000)
    show_salvage: bool = True
    show_scrolls: bool = False
    show_rare_jewelry: bool = True
    build_archetype: str = ""
    workbench_class: str = ""
    highlight_bases: list[str] = Field(default_factory=list)
    custom_sounds: dict[str, str] = Field(default_factory=dict)
    sound_volume: int = Field(default=260, ge=0, le=300)
    style_overrides: dict[str, Any] = Field(default_factory=dict)
    custom_rules: list[dict[str, Any]] = Field(default_factory=list)
    format: str = "filter"  # filter | zip


class FilterParseReq(BaseModel):
    raw_text: str = Field(default="", max_length=2_000_000)


@router.post("/filter/preview")
def api_filter_preview(req: FilterConfigReq):
    atlas, snap = _load_market_snap()
    return build_loot_filter(atlas, snap, req.model_dump())


@router.post("/filter/parse")
def api_filter_parse(req: FilterParseReq):
    return parse_loot_filter(req.raw_text)


@router.post("/filter/export")
def api_filter_export(req: FilterConfigReq):
    atlas, snap = _load_market_snap()
    res = build_loot_filter(atlas, snap, req.model_dump())
    if req.format == "zip":
        data = package_filter_zip(res["filename"], res["filter_text"], lang=req.server_lang)
        zip_name = res["filename"].rsplit(".", 1)[0] + "_PoE2Lab.zip"
        return Response(content=data, media_type="application/zip", headers=_attachment_headers(zip_name))
    return Response(
        content=res["filter_text"].encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers=_attachment_headers(res["filename"]),
    )


class LocalizationReq(BaseModel):
    mode: str = "bilingual"  # zh_cn | bilingual | zh_cn_slang
    scopes: list[str] = Field(default_factory=lambda: ["currency", "uniques", "skills", "bases", "ui"])
    custom_overrides: dict[str, str] = Field(default_factory=dict)
    font_name: str = "HarmonyOS Sans SC / 思源黑体"
    format: str = "userscript"  # userscript | glossary_json | client_patch_zip


@router.post("/i18n/preview")
def api_i18n_preview(req: LocalizationReq):
    atlas, snap = _load_market_snap()
    pack = build_localization_pack(atlas, snap, req.model_dump())
    # 预览接口不返回整份 200KB glossary，避免列表卡顿
    return {
        "ok": True,
        "mode": pack["mode"],
        "entry_count": pack["entry_count"],
        "custom_count": pack["custom_count"],
        "font_name": pack["font_name"],
        "generated_at": pack["generated_at"],
        "preview_pairs": pack["preview_pairs"],
        "userscript_preview": pack["userscript"][:1800] + "\n// ... (完整脚本含 " + str(pack["entry_count"]) + " 条词库，请点导出下载)",
    }


@router.post("/i18n/export")
def api_i18n_export(req: LocalizationReq):
    atlas, snap = _load_market_snap()
    pack = build_localization_pack(atlas, snap, req.model_dump())
    if req.format == "glossary_json":
        import json
        payload = json.dumps(pack["glossary"], ensure_ascii=False, indent=2).encode("utf-8")
        return Response(
            content=payload,
            media_type="application/json; charset=utf-8",
            headers=_attachment_headers(f"poe2lab_glossary_{pack['mode']}.json"),
        )
    if req.format == "client_patch_zip":
        data = package_localization_client_zip(pack)
        return Response(
            content=data,
            media_type="application/zip",
            headers=_attachment_headers(f"PoE2Lab_国际服汉化定制包_{pack['mode']}.zip"),
        )
    return Response(
        content=pack["userscript"].encode("utf-8"),
        media_type="application/javascript; charset=utf-8",
        headers=_attachment_headers(f"poe2lab_trade_i18n_{pack['mode']}.user.js"),
    )


class RegexReq(BaseModel):
    server_lang: str = "cn_zh"  # cn_zh | global_en
    avoid_ids: list[str] = Field(default_factory=list)
    want_ids: list[str] = Field(default_factory=list)
    gear_ids: list[str] = Field(default_factory=list)
    custom_avoid: str = ""
    custom_want: str = ""


@router.post("/patch/regex")
def api_patch_regex(req: RegexReq):
    return build_regex_string(req.model_dump())


class IniConfigReq(BaseModel):
    preset: str = "fps_turbo"
    realm: str = "global"  # global | cn
    values: dict[str, Any] = Field(default_factory=dict)
    format: str = "zip"  # ini | zip


@router.post("/patch/ini/preview")
def api_patch_ini_preview(req: IniConfigReq):
    return build_ini_config(req.model_dump())


@router.post("/patch/ini/export")
def api_patch_ini_export(req: IniConfigReq):
    res = build_ini_config(req.model_dump())
    if req.format == "ini":
        return Response(
            content=res["ini_text"].encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers=_attachment_headers(f"poe2_config_{res['preset']}.ini"),
        )
    data = package_ini_zip(res)
    return Response(
        content=data,
        media_type="application/zip",
        headers=_attachment_headers(f"PoE2Lab_性能优化配置_{res['preset']}.zip"),
    )


class PatchBundleReq(BaseModel):
    realm: str = "global"
    enable_danger_red: bool = True
    enable_price_tags: bool = True
    price_unit: str = "exalted"
    min_price_ex: float = 5.0
    danger_prefix: str = "【致命】"
    danger_color: str = "#FF4D5A"
    price_color: str = "#F2CE84"
    font_choice: str = "HarmonyOS Sans SC"
    avoid_ids: list[str] = Field(default_factory=list)
    include_ini: bool = True
    ini_preset: str = "fps_turbo"
    ini_values: dict[str, Any] = Field(default_factory=dict)
    regex_cfg: dict[str, Any] = Field(default_factory=dict)


@router.post("/patch/bundle/preview")
def api_patch_bundle_preview(req: PatchBundleReq):
    atlas, snap = _load_market_snap()
    return build_utility_patch_bundle(atlas, snap, req.model_dump())


@router.post("/patch/bundle/export")
def api_patch_bundle_export(req: PatchBundleReq):
    atlas, snap = _load_market_snap()
    bundle = build_utility_patch_bundle(atlas, snap, req.model_dump())
    ini_res = build_ini_config({"preset": req.ini_preset, "realm": req.realm, "values": req.ini_values}) if req.include_ini else None
    regex_res = build_regex_string(req.regex_cfg) if req.regex_cfg else None
    data = package_utility_patch_zip(bundle, ini_res=ini_res, regex_res=regex_res)
    realm_tag = "国服" if req.realm == "cn" else "国际服"
    return Response(
        content=data,
        media_type="application/zip",
        headers=_attachment_headers(f"PoE2Lab_{realm_tag}功能补丁定制包.zip"),
    )
