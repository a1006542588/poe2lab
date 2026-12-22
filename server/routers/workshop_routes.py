"""流放实验室 · 实用工坊 API 路由（掉落过滤 + 国际服汉化 + 国服/国际服功能补丁）。"""
from __future__ import annotations

from typing import Any
from urllib.parse import quote
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from engine.agent import DEFAULT_RUNTIME_SETTINGS
from server.ai_budget import get_user_daily_quota, guest_cancel_uid, reserve, reserve_guest
from server.atlas import get_atlas_db
from server.auth import get_client_ip, get_optional_user
from server.billing import concurrency_guard, guest_concurrency_guard, micro_to_cny, precheck_user_balance, settle_chat_usage
from server.chat_service import execute_agent_chat
from server.database import get_db
from server.model_display import mask_public_model_label
from server.models import LLMModel, User, UserCloudVault
from server.poe_ninja import load_poe_ninja_cache
from server.scope_guard import POE2_SCOPE_SYSTEM_GUARD, check_poe2_scope
from server.workshop import (
    build_ini_config,
    build_localization_pack,
    build_loot_filter,
    build_regex_string,
    build_utility_patch_bundle,
    diagnose_workshop_issue,
    get_workshop_catalog,
    package_filter_zip,
    package_ini_zip,
    package_localization_client_zip,
    package_utility_patch_zip,
    parse_loot_filter,
    validate_loot_filter_text,
)

router = APIRouter(prefix="/api/workshop", tags=["workshop"])


def _attachment_headers(filename: str) -> dict[str, str]:
    ascii_fallback = "".join(ch if 32 <= ord(ch) < 127 and ch not in '\\/"' else "_" for ch in filename) or "poe2lab_export"
    return {
        "Content-Disposition": f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(filename)}',
        "Cache-Control": "no-store",
    }


def _load_market_snap():
    from server.poe_ninja import load_cn_market_cache

    atlas = get_atlas_db()
    try:
        raw_snap = load_poe_ninja_cache(atlas, auto_refresh=False)
        snap = dict(raw_snap) if isinstance(raw_snap, dict) else {}
    except Exception:
        snap = {}
    try:
        cn_snap = load_cn_market_cache()
        cn_items = (cn_snap.get("items") or []) if isinstance(cn_snap, dict) else []
        cn_count = int((cn_snap.get("item_count") if isinstance(cn_snap, dict) else 0) or len(cn_items))
        # 仅当国服缓存具备完整 ≥50 项实盘数据时才覆盖国际服实时行情；否则国服过滤分档统一参考国际服 30 分钟实时行情
        if isinstance(cn_snap, dict) and cn_count >= 50:
            cn_by_name: dict[str, dict[str, Any]] = {}
            for ci in cn_items:
                if not isinstance(ci, dict):
                    continue
                if ci.get("name_cn"):
                    cn_by_name[str(ci["name_cn"]).strip()] = ci
                if ci.get("name_en"):
                    cn_by_name[str(ci["name_en"]).strip().lower()] = ci
            snap["cn_live"] = {
                "available": True,
                "source": cn_snap.get("source") or "poe.game.qq.com",
                "league": cn_snap.get("league") or "",
                "updated_at": cn_snap.get("updated_at_iso") or "",
                "rates": cn_snap.get("rates") or {},
                "item_count": cn_count,
                "prices_map": cn_by_name,
                "items": cn_items,
            }
    except Exception:
        pass
    return atlas, snap


def _load_user_custom_prices_cn(db: Session | None, user: User | None) -> dict[str, Any] | None:
    """从已登录用户的云端漫游保险库读取国服自定义物价配置（overlay_prefs.price_patch_options.custom_prices.cn）。"""
    if db is None or user is None:
        return None
    try:
        import json as _json

        v = db.scalar(select(UserCloudVault).where(UserCloudVault.user_id == user.id))
        if v is None or not (v.overlay_prefs_json or "").strip():
            return None
        prefs = _json.loads(v.overlay_prefs_json)
        if not isinstance(prefs, dict):
            return None
        ppo = prefs.get("price_patch_options")
        if isinstance(ppo, dict):
            cp = ppo.get("custom_prices")
            if isinstance(cp, dict):
                cn_cp = cp.get("cn") if isinstance(cp.get("cn"), dict) else cp
                if isinstance(cn_cp, dict) and cn_cp:
                    return cn_cp
        cp_top = prefs.get("custom_prices")
        if isinstance(cp_top, dict):
            cn_cp = cp_top.get("cn") if isinstance(cp_top.get("cn"), dict) else cp_top
            if isinstance(cn_cp, dict) and cn_cp:
                return cn_cp
    except Exception:
        return None
    return None


@router.get("/catalog")
def api_workshop_catalog(
    realm: str = "",
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    atlas, snap = _load_market_snap()
    user_cp = _load_user_custom_prices_cn(db, user)
    res = get_workshop_catalog(atlas, snap, user_custom_prices=user_cp)
    if realm:
        res["active_realm"] = "cn" if str(realm).strip().lower() in ("cn", "cn_zh") else "global"
    return res


_DESKTOP_MANIFEST_CACHE: dict[str, Any] = {"mtime": -1.0, "data": None, "etag": ""}


def _load_desktop_manifest() -> tuple[dict[str, Any], str]:
    """读取 downloads/desktop_manifest.json（按 mtime 内存缓存，零磁盘/CPU 抖动），供桌面端低流量增量更新。"""
    import hashlib
    import json as _json
    import os as _os
    import time as _time
    from engine.agent import ROOT

    dl_dir = ROOT / "downloads"
    manifest_path = dl_dir / "desktop_manifest.json"
    zip_path = dl_dir / "PoE2Lab_Overlay_Win64.zip"
    mirror_base = (_os.environ.get("DESKTOP_MIRROR_BASE_URL") or "").strip().rstrip("/")

    if manifest_path.is_file():
        mt = manifest_path.stat().st_mtime
        if _DESKTOP_MANIFEST_CACHE["data"] is not None and _DESKTOP_MANIFEST_CACHE["mtime"] == mt:
            data = dict(_DESKTOP_MANIFEST_CACHE["data"])
            if mirror_base:
                data["mirror_base_url"] = mirror_base
            return data, str(_DESKTOP_MANIFEST_CACHE["etag"])
        try:
            raw_bytes = manifest_path.read_bytes()
            data = _json.loads(raw_bytes.decode("utf-8"))
            if isinstance(data, dict):
                if mirror_base:
                    data["mirror_base_url"] = mirror_base
                etag = '"' + hashlib.sha256(raw_bytes).hexdigest()[:16] + '"'
                _DESKTOP_MANIFEST_CACHE.update({"mtime": mt, "data": data, "etag": etag})
                return dict(data), etag
        except Exception:
            pass

    # Fallback: synthesize minimal manifest from PoE2Lab_Overlay_Win64.zip if manifest JSON absent
    fallback = {
        "core_version": "1.3.0",
        "hotfix_version": "1.3.0.0",
        "min_core_for_hotfix": "1.3.0",
        "hotfix_url": "",
        "hotfix_size_bytes": 0,
        "hotfix_size_kb": 0.0,
        "hotfix_sha256": "",
        "core_exe_url": "/downloads/PoE2LabOverlay.exe" if (dl_dir / "PoE2LabOverlay.exe").is_file() else "",
        "core_exe_size_bytes": (dl_dir / "PoE2LabOverlay.exe").stat().st_size if (dl_dir / "PoE2LabOverlay.exe").is_file() else 0,
        "core_exe_size_mb": f"{(dl_dir / 'PoE2LabOverlay.exe').stat().st_size / (1024 * 1024):.1f} MB" if (dl_dir / "PoE2LabOverlay.exe").is_file() else "0.0 MB",
        "core_exe_sha256": "",
        "core_zip_url": "/downloads/PoE2Lab_Overlay_Win64.zip" if zip_path.is_file() else "",
        "core_zip_size_bytes": zip_path.stat().st_size if zip_path.is_file() else 0,
        "core_zip_size_mb": f"{zip_path.stat().st_size / (1024 * 1024):.1f} MB" if zip_path.is_file() else "0.0 MB",
        "core_zip_sha256": "",
        "mirror_base_url": mirror_base,
        "changelog": [],
        "updated_at": _time.strftime("%Y-%m-%d %H:%M", _time.localtime(zip_path.stat().st_mtime)) if zip_path.is_file() else "",
    }
    return fallback, '"fallback-130"'


@router.get("/desktop_manifest")
def api_workshop_desktop_manifest(request: Request):
    """桌面端应用内自动检查更新接口（<1KB，支持 ETag 304 零流量校验 + 区分 ~60KB 热更新与底座升级）。"""
    import json as _json

    data, etag = _load_desktop_manifest()
    if (request.headers.get("if-none-match") or "").strip() == etag:
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "public, max-age=180"})
    body = _json.dumps(data, ensure_ascii=False).encode("utf-8")
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"ETag": etag, "Cache-Control": "public, max-age=180"},
    )


@router.get("/desktop_info")
def api_workshop_desktop_info():
    """返回本站直链托管的「流放实验室桌面悬浮助手」官方安装包 (Setup.exe) 与便携版 (.zip) 元信息。"""
    import hashlib
    import time as _time
    from engine.agent import ROOT

    manifest, _ = _load_desktop_manifest()
    ver = str(manifest.get("core_version") or "2.0.0")
    setup_path = ROOT / "downloads" / "PoE2Lab_Overlay_Setup.exe"
    zip_path = ROOT / "downloads" / "PoE2Lab_Overlay_Win64.zip"
    primary_path = setup_path if setup_path.exists() else zip_path
    if not primary_path.exists():
        return {
            "available": False,
            "version": ver,
            "hotfix_version": str(manifest.get("hotfix_version") or ver),
            "filename": "PoE2Lab_Overlay_Setup.exe",
            "download_url": "/downloads/PoE2Lab_Overlay_Setup.exe",
            "setup_available": False,
            "setup_url": "/downloads/PoE2Lab_Overlay_Setup.exe",
            "zip_url": "/downloads/PoE2Lab_Overlay_Win64.zip",
            "size_bytes": 0,
            "size_mb": "0.0 MB",
            "updated_at": "",
            "sha256_short": "",
        }
    st = primary_path.stat()
    sha_full = str(manifest.get("setup_sha256") if primary_path == setup_path else manifest.get("core_zip_sha256") or "")
    if not sha_full:
        h = hashlib.sha256()
        with primary_path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        sha_full = h.hexdigest()
    return {
        "available": True,
        "version": ver,
        "hotfix_version": str(manifest.get("hotfix_version") or ver),
        "hotfix_size_kb": manifest.get("hotfix_size_kb", 0),
        "filename": primary_path.name,
        "download_url": f"/downloads/{primary_path.name}",
        "setup_available": setup_path.exists(),
        "setup_filename": setup_path.name,
        "setup_url": f"/downloads/{setup_path.name}",
        "setup_size_mb": f"{setup_path.stat().st_size / (1024 * 1024):.1f} MB" if setup_path.exists() else "",
        "zip_available": zip_path.exists(),
        "zip_url": f"/downloads/{zip_path.name}",
        "zip_size_mb": f"{zip_path.stat().st_size / (1024 * 1024):.1f} MB" if zip_path.exists() else "",
        "size_bytes": st.st_size,
        "size_mb": f"{st.st_size / (1024 * 1024):.1f} MB",
        "updated_at": _time.strftime("%Y-%m-%d %H:%M", _time.localtime(st.st_mtime)),
        "sha256_short": sha_full[:16].upper(),
    }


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
    enable_price_voice: bool = False
    build_archetype: str = ""
    workbench_class: str = ""
    highlight_bases: list[str] = Field(default_factory=list)
    custom_sounds: dict[str, str] = Field(default_factory=dict)
    voice_lines: dict[str, str] = Field(default_factory=dict)
    uploaded_sounds: list[dict[str, str]] = Field(default_factory=list)
    sound_volume: int = Field(default=260, ge=0, le=300)
    style_overrides: dict[str, Any] = Field(default_factory=dict)
    item_tier_overrides: dict[str, str] = Field(default_factory=dict)
    tier_thresholds: dict[str, float] = Field(default_factory=dict)
    unid_tier_rules: dict[str, Any] = Field(default_factory=dict)
    compat_price_patch: bool | None = None
    sandbox_area_level: int = Field(default=79, ge=1, le=84)
    custom_rules: list[dict[str, Any]] = Field(default_factory=list)
    raw_override_text: str = Field(default="", max_length=2_000_000)
    user_custom_prices: dict[str, Any] | None = None
    format: str = "filter"  # filter | zip


class FilterParseReq(BaseModel):
    raw_text: str = Field(default="", max_length=2_000_000)


class FilterSimulateReq(BaseModel):
    filter_text: str = Field(default="", max_length=2_000_000)
    drops: list[dict[str, Any]] | None = None
    area_level: int = Field(default=79, ge=1, le=84)
    server_lang: str = "global_en"


class FilterLintReq(BaseModel):
    raw_text: str = Field(default="", max_length=2_000_000)
    server_lang: str = "global_en"


class FilterParseDropReq(BaseModel):
    raw_text: str = Field(..., min_length=4, max_length=12000)
    server_lang: str = "global_en"


class FilterAiRuleReq(BaseModel):
    instruction: str = Field(..., min_length=2, max_length=1000)
    server_lang: str = "global_en"
    model_slug: str = ""


class FilterShareReq(BaseModel):
    title: str = Field(..., min_length=2, max_length=140)
    description: str = Field(default="", max_length=500)
    filter_config: dict[str, Any]


@router.post("/filter/preview")
def api_filter_preview(
    req: FilterConfigReq,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    atlas, snap = _load_market_snap()
    cfg = req.model_dump()
    if cfg.get("user_custom_prices") is None:
        user_cp = _load_user_custom_prices_cn(db, user)
        if user_cp:
            cfg["user_custom_prices"] = user_cp
    return build_loot_filter(atlas, snap, cfg)


@router.post("/filter/parse")
def api_filter_parse(req: FilterParseReq):
    return parse_loot_filter(req.raw_text)


@router.post("/filter/simulate")
def api_filter_simulate(req: FilterSimulateReq):
    from server.filter_studio import simulate_filter_drops

    lang = "cn_zh" if req.server_lang == "cn_zh" else "global_en"
    return simulate_filter_drops(req.filter_text, req.drops, area_level=req.area_level, lang=lang)


@router.post("/filter/lint")
def api_filter_lint(req: FilterLintReq):
    from server.filter_studio import lint_and_fix_filter_text

    lang = "cn_zh" if req.server_lang == "cn_zh" else "global_en"
    return lint_and_fix_filter_text(req.raw_text, lang=lang)


@router.post("/filter/parse_item_drop")
def api_filter_parse_item_drop(req: FilterParseDropReq):
    from server.filter_studio import parse_pasted_drop_for_sandbox

    atlas = get_atlas_db()
    lang = "cn_zh" if req.server_lang == "cn_zh" else "global_en"
    return parse_pasted_drop_for_sandbox(atlas, req.raw_text, lang=lang)


@router.post("/filter/ai_rule")
def api_filter_ai_rule(
    req: FilterAiRuleReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """一句话 AI 自然语言生成 PoE2 1.0 Pro 过滤规则积木（自动强制过官服 1.0 白名单，杜绝游戏报错）。"""
    from engine.agent import call_chat_api
    from server.filter_studio import build_ai_filter_rule_prompt, sanitize_ai_generated_rules
    from server.request_context import scoped_request_context
    from server.vision_verifier import extract_json_object

    ok_scope, refusal = check_poe2_scope([{"role": "user", "content": f"PoE2 掉落过滤器规则：{req.instruction}"}], has_tree_context=True)
    if not ok_scope:
        raise HTTPException(status_code=400, detail=refusal)

    model_cfg = _resolve_diag_model(db, req.model_slug)
    if not model_cfg or not (model_cfg.api_key or "").strip():
        raise HTTPException(status_code=503, detail="当前未启用云端 AI 模型")

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"
    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(status_code=402, detail=f"可用额度不足（当前 ¥{micro_to_cny(bal_micro):.4f}）")
    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="当前有一条 AI 请求正在执行，请稍候")

    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="workshop_diagnose")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="workshop_diagnose")
    except Exception:
        guard.release(guard_key)
        raise

    atlas = get_atlas_db()
    lang = "cn_zh" if req.server_lang == "cn_zh" else "global_en"
    prompt_txt = build_ai_filter_rule_prompt(req.instruction, lang, atlas)
    request_id = uuid.uuid4().hex
    try:
        with scoped_request_context(usage_collector=budget):
            raw_json = call_chat_api(
                model_cfg.base_url,
                model_cfg.api_key,
                model_cfg.model_name,
                [{"role": "user", "content": prompt_txt}],
                tools=None,
                max_tokens=2200,
                temperature=0.1,
                timeout=45,
                stage="filter_ai_rule",
            )
        content = (((raw_json.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        parsed_obj = extract_json_object(content)
        if not isinstance(parsed_obj, dict):
            raise HTTPException(status_code=422, detail="AI 未能生成结构化规则，请把需求描述得更具体一些（如底材名/物等/颜色）")

        clean = sanitize_ai_generated_rules(parsed_obj, lang=lang)
        if not clean["rules"]:
            raise HTTPException(status_code=422, detail="生成的规则未命中 PoE2 1.0 官方白名单底材或分类，请确认物品名称后重试")

        usage_summary = budget.summary()
        if user is not None:
            cost_micro, rem_micro = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=f"fltr-{request_id[:10]}",
                model_cfg=model_cfg,
                mode="workshop_diagnose",
                usage_summary=usage_summary,
                budget=budget,
                status="ok",
            )
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "quota": get_user_daily_quota(db, user.id),
            }
        else:
            cost_micro, quota_info = budget.settle(db, mode="workshop_diagnose", usage_summary=usage_summary, status="ok")
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "quota": quota_info,
            }
        clean["billing"] = billing_out
        return clean
    except Exception as exc:
        db.rollback()
        err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
        budget.abort("workshop_diagnose", request_id, error_msg=err_txt)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"AI 生成过滤规则失败：{exc}") from exc
    finally:
        guard.release(guard_key)


@router.post("/filter/share")
def api_filter_share_create(
    req: FilterShareReq,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """生成可点击与一键导入的 PoE2 1.0 掉落过滤方案分享短链（免费登录即可创建）。"""
    import json as _json
    import secrets as _sec
    import string as _str
    from server.models import SharedBuild

    if user is None:
        raise HTTPException(status_code=401, detail="免费注册/登录流放实验室账号后，即可一键生成过滤方案分享短链发给群友抄作业！")

    alphabet = _str.ascii_lowercase + _str.digits
    sid = "".join(_sec.choice(alphabet) for _ in range(8))
    for _ in range(5):
        if not db.scalar(select(SharedBuild.id).where(SharedBuild.share_id == sid)):
            break
        sid = "".join(_sec.choice(alphabet) for _ in range(8))

    cfg_clean = dict(req.filter_config or {})
    cfg_clean.pop("uploaded_sounds", None)  # 不在数据库塞大体积音频 base64
    cfg_str = _json.dumps(cfg_clean, ensure_ascii=False)
    if len(cfg_str) > 90_000:
        raise HTTPException(status_code=413, detail="过滤配置过大，请精简自定义规则后再分享")

    lang_lbl = "国服简体" if cfg_clean.get("server_lang") == "cn_zh" else "国际服英文"
    strict_lbl = f"{int(cfg_clean.get('strictness', 2))} 档严格度"
    md = (
        f"## 🎯 PoE2 1.0 Pro 掉落过滤方案：{req.title.strip()}\n"
        f"- **作者**：{user.username} · **服区**：{lang_lbl} · **严格度**：{strict_lbl}\n"
        f"- **说明**：{req.description.strip() or '由流放实验室 Pro 掉落过滤编辑器定制生成，100% 官服白名单校验零报错。'}\n\n"
        f"👉 **[点此一键导入到 Pro 过滤编辑器预览/微调/导出](https://poe2lab.cc/?filter_share={sid})**\n"
    )
    sb = SharedBuild(
        share_id=sid,
        user_id=user.id,
        author_name=user.username,
        title=f"[过滤方案] {req.title.strip()}"[:140],
        question="PoE2 1.0 Pro 掉落过滤方案分享",
        answer_md=md,
        class_name="掉落过滤",
        ascendancy_name=lang_lbl,
        tags_json=_json.dumps(["掉落过滤", lang_lbl, strict_lbl], ensure_ascii=False),
        guide_json=cfg_str,
        is_public=False,
    )
    db.add(sb)
    db.commit()
    return {
        "ok": True,
        "share_id": sid,
        "import_url": f"https://poe2lab.cc/?filter_share={sid}",
        "preview_url": f"https://poe2lab.cc/s/{sid}",
        "message": "过滤方案分享链接已生成并复制！群友点开即可一键导入预览或同步到桌面助手！",
    }


@router.get("/filter/share/{share_id}")
def api_filter_share_load(share_id: str, db: Session = Depends(get_db)):
    import json as _json
    from server.models import SharedBuild

    sb = db.scalar(select(SharedBuild).where(SharedBuild.share_id == share_id.strip()))
    if not sb or not (sb.guide_json or "").strip():
        raise HTTPException(status_code=404, detail="未找到对应的过滤分享方案")
    try:
        cfg = _json.loads(sb.guide_json)
    except Exception:
        raise HTTPException(status_code=400, detail="分享方案数据格式损坏")
    sb.views = int(sb.views or 0) + 1
    db.commit()
    return {
        "ok": True,
        "share_id": sb.share_id,
        "title": sb.title,
        "author": sb.author_name,
        "filter_config": cfg,
    }


@router.post("/filter/export")
def api_filter_export(
    req: FilterConfigReq,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    atlas, snap = _load_market_snap()
    cfg = req.model_dump()
    if cfg.get("user_custom_prices") is None:
        user_cp = _load_user_custom_prices_cn(db, user)
        if user_cp:
            cfg["user_custom_prices"] = user_cp
    res = build_loot_filter(atlas, snap, cfg)
    final_text = req.raw_override_text.strip() if (req.raw_override_text or "").strip() else res["filter_text"]
    if req.format == "zip":
        data = package_filter_zip(
            res["filename"],
            final_text,
            lang=req.server_lang,
            voice_lines=req.voice_lines,
            uploaded_sounds=req.uploaded_sounds,
            voice_manifest=res.get("voice_manifest"),
        )
        zip_name = res["filename"].rsplit(".", 1)[0] + "_PoE2Lab.zip"
        return Response(content=data, media_type="application/zip", headers=_attachment_headers(zip_name))
    return Response(
        content=final_text.encode("utf-8"),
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
def api_patch_bundle_preview(
    req: PatchBundleReq,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    atlas, snap = _load_market_snap()
    cfg = req.model_dump()
    if cfg.get("realm") == "cn":
        user_cp = _load_user_custom_prices_cn(db, user)
        if user_cp:
            cfg["user_custom_prices"] = user_cp
    return build_utility_patch_bundle(atlas, snap, cfg)


@router.post("/patch/bundle/export")
def api_patch_bundle_export(
    req: PatchBundleReq,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    atlas, snap = _load_market_snap()
    cfg = req.model_dump()
    if cfg.get("realm") == "cn":
        user_cp = _load_user_custom_prices_cn(db, user)
        if user_cp:
            cfg["user_custom_prices"] = user_cp
    bundle = build_utility_patch_bundle(atlas, snap, cfg)
    ini_res = build_ini_config({"preset": req.ini_preset, "realm": req.realm, "values": req.ini_values}) if req.include_ini else None
    regex_res = build_regex_string(req.regex_cfg) if req.regex_cfg else None
    data = package_utility_patch_zip(bundle, ini_res=ini_res, regex_res=regex_res)
    realm_tag = "国服" if req.realm == "cn" else "国际服"
    return Response(
        content=data,
        media_type="application/zip",
        headers=_attachment_headers(f"PoE2Lab_{realm_tag}功能补丁定制包.zip"),
    )


class FilterValidateReq(BaseModel):
    raw_text: str = Field(default="", max_length=2_000_000)


@router.post("/filter/validate")
def api_filter_validate(req: FilterValidateReq):
    return validate_loot_filter_text(req.raw_text)


class WorkshopDiagnoseReq(BaseModel):
    category: str = "auto"  # auto | filter | i18n | patch
    error_text: str = Field(default="", max_length=12_000)
    filter_text: str = Field(default="", max_length=500_000)
    use_ai: bool = True
    model_slug: str = ""


def _resolve_diag_model(db: Session, slug: str) -> LLMModel | None:
    if slug:
        m = db.scalar(select(LLMModel).where(LLMModel.slug == slug, LLMModel.enabled.is_(True)))
        if m:
            return m
    m = db.scalar(select(LLMModel).where(LLMModel.enabled.is_(True), LLMModel.is_default.is_(True)))
    if m:
        return m
    return db.scalar(select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order.asc(), LLMModel.id.asc()))


@router.post("/diagnose")
def api_workshop_diagnose(
    req: WorkshopDiagnoseReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """工坊安装/使用报错智能诊断：秒级本地规则 + .filter 逐行校验（免费），支持公测登录 20 次/天与游客 3 次/天 AI 解读。"""
    if not (req.error_text.strip() or req.filter_text.strip()):
        return {"ok": False, "error": "请粘贴报错信息、症状描述或 .filter 规则代码后再诊断。"}

    local = diagnose_workshop_issue(
        category=req.category,
        error_text=req.error_text,
        filter_text=req.filter_text,
    )
    out: dict[str, Any] = {
        "ok": True,
        "local": {
            "category": local["category"],
            "matched_count": local["matched_count"],
            "matched_rules": local["matched_rules"],
            "filter_audit": local["filter_audit"],
            "line_snippet": local["line_snippet"],
        },
        "ai_status": "skipped",
        "ai_reply": "",
        "ai_note": "",
        "billing": None,
        "chat_handoff_prompt": local["ai_prompt"],
    }

    if not req.use_ai:
        return out

    if req.error_text.strip():
        ok_scope, refusal = check_poe2_scope(
            [{"role": "user", "content": f"PoE2 实用工坊报错排查：{req.error_text.strip()}"}],
            has_tree_context=True,
        )
        if not ok_scope:
            out["ai_status"] = "out_of_scope"
            out["ai_note"] = refusal
            return out

    model_cfg = _resolve_diag_model(db, req.model_slug)
    if not model_cfg or not (model_cfg.api_key or "").strip():
        out["ai_status"] = "no_model"
        out["ai_note"] = "当前未启用云端 AI 模型，已返回本地规则精准诊断。"
        return out

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"

    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            out["ai_status"] = "insufficient_balance"
            out["ai_note"] = f"可用额度不足（当前 ¥{micro_to_cny(bal_micro):.4f}），已为你保留上方完整本地诊断结果。"
            return out

    if not guard.acquire(guard_key):
        out["ai_status"] = "busy"
        out["ai_note"] = "您当前有另一条 AI 请求正在执行，请稍候重试，上方本地诊断可先参考。"
        return out

    request_id = uuid.uuid4().hex
    budget = None
    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="workshop_diagnose")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="workshop_diagnose")
        sys_prompt = (
            "你是《流放之路2》(PoE2 1.0) 客户端、掉落过滤器(.filter)、国际服汉化(油猴/LibGGPK3/PoeChinese3)与性能补丁排障专家。"
            "始终用中文给出准确、可执行、分步骤的修复方案，明确标注路径、编码或语法修改前后对比。"
            + POE2_SCOPE_SYSTEM_GUARD
        )
        exec_uid = user.id if user is not None else guest_cancel_uid(guest_ip)
        diag_rs = {
            **DEFAULT_RUNTIME_SETTINGS,
            "require_tool_first": False,
            "single_max_steps": 1,
            "request_timeout_sec": 120,
        }
        res, usage_summary, elapsed = execute_agent_chat(
            user_id=exec_uid,
            request_id=request_id,
            user_messages=[{"role": "user", "content": local["ai_prompt"]}],
            base_url=model_cfg.base_url,
            api_key=model_cfg.api_key,
            model_name=model_cfg.model_name,
            fast_model_name=model_cfg.fast_model_name or "",
            mode="single",
            concise=False,
            runtime_settings=diag_rs,
            custom_logic=None,
            unique_tags={},
            collector=budget,
            allowed_tools=[],
            custom_system_prompt=sys_prompt,
        )
        if budget.summary()["calls_count"]:
            usage_summary = budget.summary()
        if user is not None:
            cost_micro, rem_micro = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=f"wkdiag-{request_id[:12]}",
                model_cfg=model_cfg,
                mode="workshop_diagnose",
                usage_summary=usage_summary,
                budget=budget,
                status="ok",
            )
            quota_info = get_user_daily_quota(db, user.id)
            out["billing"] = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "balance_cny": round(micro_to_cny(rem_micro), 4),
                "quota": quota_info,
            }
        else:
            cost_micro, quota_info = budget.settle(
                db, mode="workshop_diagnose", usage_summary=usage_summary, status="ok"
            )
            out["billing"] = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "quota": quota_info,
            }
        out["ai_status"] = "ok"
        out["ai_reply"] = (res.get("reply") or "").strip()
        out["elapsed_sec"] = elapsed
    except HTTPException as exc:
        if budget is not None:
            budget.abort("workshop_diagnose", request_id, error_msg=f"HTTP {exc.status_code}: {exc.detail}")
        out["ai_status"] = "login_required" if exc.status_code == 401 else "quota_exceeded"
        out["ai_note"] = str(exc.detail)
    except Exception as exc:
        if budget is not None:
            budget.abort("workshop_diagnose", request_id, error_msg=f"{type(exc).__name__}: {exc}")
        out["ai_status"] = "error"
        out["ai_note"] = f"云端 AI 暂时连接失败（{exc}），已为你保留上方完整本地规则诊断（本次未扣减公测次数）。"
    finally:
        guard.release(guard_key)

    return out


class VisionScanReq(BaseModel):
    mode: str = Field(default="item")  # item | ground | stash
    image_data_url: str = Field(default="", max_length=6_000_000)
    realm: str = Field(default="global")  # global | cn
    tab_name: str = Field(default="", max_length=64)
    model_slug: str = Field(default="")


@router.post("/vision/scan")
def api_workshop_vision_scan(
    req: VisionScanReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """统一多模态视觉 AI 识图 + 1.0 AtlasDB / 592 实时市价数据库核对接口（装备 / 地面掉落 / 私人仓库图标）。"""
    import re as _re
    from engine.agent import call_chat_api
    from server.request_context import scoped_request_context
    from server.vision_verifier import (
        build_ground_vision_prompt,
        build_item_vision_prompt,
        build_stash_vision_prompt,
        extract_json_object,
        verify_vision_ground_drops,
        verify_vision_item,
        verify_vision_stash,
    )

    img_url = (req.image_data_url or "").strip()
    if not _re.match(r"^data:image/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=\s]+$", img_url, _re.IGNORECASE):
        raise HTTPException(status_code=400, detail="请提供有效的 PNG / JPG / WEBP 截图数据")

    mode = (req.mode or "item").strip().lower()
    if mode not in ("item", "ground", "stash"):
        raise HTTPException(status_code=400, detail="不支持的视觉模式，仅支持 item / ground / stash")
    realm = "cn" if req.realm == "cn" else "global"

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"

    # 多模态视觉 AI 公平配额：游客 5 次/天体验，免费登录账号立即解锁 30 次/天高速通道 + 永不过期视觉加油包（不扣每日 20 次构筑对话额度）
    from server.routers.desktop_sync_routes import get_vision_quota
    vq_before = get_vision_quota(db, user, guest_ip)
    if vq_before["total_available"] <= 0:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail=f"今日游客免费 {vq_before['daily_limit']} 次 AI 视觉识图已用完！免费注册/登录流放实验室账号，立即解锁每日 {vq_before['member_limit']} 次高速 AI 识图 + 云端资产同步（不扣每日构筑提问次数）！",
            )
        raise HTTPException(
            status_code=429,
            detail=f"今日 AI 视觉识图次数（{vq_before['daily_limit']} 次）及加油包已达上限，将于明日 00:00 自动重置（前往「功能许愿池」提交好建议被采纳可赢永不过期视觉加油包！）。",
        )

    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(status_code=402, detail=f"可用额度不足（当前余额 ¥{micro_to_cny(bal_micro):.4f}）")

    model_cfg = _resolve_diag_model(db, req.model_slug)
    if model_cfg is None or not (model_cfg.api_key or "").strip():
        raise HTTPException(status_code=503, detail="未配置可用的视觉 AI 模型")

    atlas, snap = _load_market_snap()
    if mode == "item":
        prompt_txt = build_item_vision_prompt(atlas)
    elif mode == "ground":
        prompt_txt = build_ground_vision_prompt(snap)
    else:
        prompt_txt = build_stash_vision_prompt(snap)

    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="当前已有一条视觉 AI 请求正在处理中，请稍候")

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
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_txt},
                    {"type": "image_url", "image_url": {"url": img_url}},
                ],
            }
        ]
        with scoped_request_context(usage_collector=budget):
            raw_json = call_chat_api(
                model_cfg.base_url,
                model_cfg.api_key,
                model_cfg.model_name,
                messages,
                tools=None,
                max_tokens=3200,
                temperature=0.1,
                timeout=50,
                stage=f"vision_{mode}",
            )
        content = (raw_json.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        parsed_obj = extract_json_object(content)
        if not isinstance(parsed_obj, dict):
            raise HTTPException(status_code=422, detail="视觉 AI 未从截图中提取到有效结构化内容，请确保画面清晰完整后重试")

        if mode == "item":
            verified = verify_vision_item(parsed_obj, atlas, snap)
        elif mode == "ground":
            verified = verify_vision_ground_drops(parsed_obj, snap, realm=realm)
        else:
            verified = verify_vision_stash(parsed_obj, snap, realm=realm, tab_name=req.tab_name)

        usage_summary = budget.summary()
        if user is not None:
            cost_micro, rem_micro = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=f"vis-{mode}-{request_id[:10]}",
                model_cfg=model_cfg,
                mode="craft_ocr",
                usage_summary=usage_summary,
                budget=budget,
                status="ok",
            )
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "balance_cny": round(micro_to_cny(rem_micro), 4),
                "quota": get_user_daily_quota(db, user.id),
            }
        else:
            cost_micro, quota_info = budget.settle(db, mode="craft_ocr", usage_summary=usage_summary, status="ok")
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "quota": quota_info,
            }
        verified["billing"] = billing_out
        verified["vision_quota"] = get_vision_quota(db, user, guest_ip)
        return verified
    except Exception as exc:
        db.rollback()
        err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
        budget.abort("craft_ocr", request_id, error_msg=err_txt)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"AI 视觉识图失败：{exc}") from exc
    finally:
        guard.release(guard_key)


_DROP_SOURCES_CACHE: dict[str, Any] = {"mtime": -1.0, "data": None}


def _load_drop_sources_data() -> dict[str, Any]:
    import json as _json
    from pathlib import Path as _Path
    p = _Path(__file__).resolve().parent.parent / "drop_sources.json"
    if not p.is_file():
        return {"version": "1.0", "bosses": [], "items": [], "count": 0}
    try:
        mt = p.stat().st_mtime
        if _DROP_SOURCES_CACHE["data"] is not None and _DROP_SOURCES_CACHE["mtime"] == mt:
            return _DROP_SOURCES_CACHE["data"]
        data = _json.loads(p.read_text(encoding="utf-8"))
        _DROP_SOURCES_CACHE["mtime"] = mt
        _DROP_SOURCES_CACHE["data"] = data
        return data
    except Exception:
        return {"version": "1.0", "bosses": [], "items": [], "count": 0}


@router.get("/drop_sources")
def api_workshop_drop_sources(
    prices_only: int = 0,
    boss: str = "",
    q: str = "",
    monster_level: int = 0,
):
    """返回 PoE2 1.0 全物品 Boss 掉落池 + 最低掉落怪物等级数据，并叠加最新 30 分钟实时市价。"""
    base = _load_drop_sources_data()
    _, snap = _load_market_snap()
    price_map: dict[str, dict[str, float]] = {}
    for row in (snap.get("items") or []):
        if not isinstance(row, dict):
            continue
        en = str(row.get("name_en") or "").strip().lower()
        if not en:
            continue
        d = round(float(row.get("divine") or row.get("divine_value") or 0), 2)
        e = round(float(row.get("exalted") or row.get("exalted_value") or 0), 1)
        prev = price_map.get(en)
        if not prev or d > prev["d"] or (d == prev["d"] and e > prev["e"]):
            price_map[en] = {"d": d, "e": e}

    if prices_only:
        return {
            "ok": True,
            "league": snap.get("league") or "",
            "updated_at": snap.get("updated_at_iso") or "",
            "prices": price_map,
        }

    boss_f = boss.strip().lower()
    q_words = [w for w in q.strip().lower().split() if w]
    mlvl = int(monster_level or 0)
    out_items: list[dict[str, Any]] = []
    for raw in (base.get("items") or []):
        en_low = str(raw.get("en") or "").lower()
        if boss_f and str(raw.get("boss_id") or "").lower() != boss_f:
            continue
        if mlvl > 0:
            dl = int(raw.get("drop_level") or 0)
            dm = int(raw.get("drop_level_max") or 0)
            if dl <= 0 or dl > mlvl or (dm > 0 and mlvl > dm):
                continue
        if q_words:
            hay = f"{raw.get('en','')} {raw.get('cn','')} {raw.get('base','')} {raw.get('source_cn','')}".lower()
            if not all(w in hay for w in q_words):
                continue
        item = dict(raw)
        pm = price_map.get(en_low)
        if pm:
            item["d"] = pm["d"]
            item["e"] = pm["e"]
        out_items.append(item)

    out_items.sort(key=lambda x: (-float(x.get("d") or 0), -float(x.get("e") or 0), str(x.get("en") or "")))
    return {
        "ok": True,
        "version": base.get("version") or "1.0",
        "league": snap.get("league") or "",
        "updated_at": snap.get("updated_at_iso") or base.get("updated_at") or "",
        "bosses": base.get("bosses") or [],
        "count": len(out_items),
        "items": out_items,
    }
