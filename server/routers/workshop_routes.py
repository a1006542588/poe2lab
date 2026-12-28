"""流放实验室 · 实用工坊 API 路由（掉落过滤 + 国际服汉化 + 国服/国际服功能补丁）。"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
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
                if isinstance(ci.get("aliases"), (list, tuple)):
                    for al in ci["aliases"]:
                        als = str(al or "").strip()
                        if als:
                            cn_by_name.setdefault(als, ci)
                            cn_by_name.setdefault(als.lower(), ci)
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


@router.get("/tablet_prices")
def api_workshop_tablet_prices(realm: str = "global"):
    """返回 PoE2 1.0 全 8 大先驱碑牌整牌底价、9 块传奇碑牌与分牌种词缀实盘定价矩阵（公开只读、高速内存缓存）。"""
    from server.tablet_market import get_tablet_market_snapshot

    norm_realm = "cn" if str(realm or "global").strip().lower() in ("cn", "cn_zh", "qq") else "global"
    atlas = get_atlas_db()
    return get_tablet_market_snapshot(realm=norm_realm, db=atlas)


_SETUP_FILE = "PoE2Lab_Overlay_Setup.exe"
_ZIP_FILE = "PoE2Lab_Overlay_Win64.zip"


@lru_cache(maxsize=8)
def _desktop_sha256(path: Path, _stamp: tuple[int, int, int]) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _desktop_file_hash(path: Path) -> str:
    """原子替换安装包时，即使文件大小相同也需重新校验。"""
    st = path.stat()
    return _desktop_sha256(path, (st.st_ino, st.st_mtime_ns, st.st_size))


@lru_cache(maxsize=4)
def _read_desktop_manifest(path: Path, _stamp: tuple[int, int, int]) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return data if isinstance(data, dict) else {}


def _desktop_update_ready(data: dict[str, Any], dl_dir: Path) -> bool:
    """兼容旧版 core_exe；仅向客户端公布有清单且可校验的升级包。"""
    if data.get("available") is False:
        return False
    version = data.get("core_version") or data.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[vV]?\d+(?:\.\d+){1,3}", version):
        return False
    prefix = "setup" if data.get("setup_url") else "core_exe"
    url = data.get(f"{prefix}_url")
    digest = data.get(f"{prefix}_sha256")
    if not isinstance(url, str) or not url.strip():
        return False
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
        return False
    # 外部镜像由客户端在下载后核验；本服务不主动访问外部地址。
    if not data.get("mirror_base_url") and not url.startswith(("https://", "http://")):
        if url not in (f"/downloads/{_SETUP_FILE}", "/downloads/PoE2LabOverlay.exe"):
            return False
        path = dl_dir / url.rsplit("/", 1)[1]
        size = path.stat().st_size
        if not size or data.get(f"{prefix}_size_bytes", size) != size:
            return False
        if _desktop_file_hash(path) != digest.lower():
            return False
    if prefix == "core_exe":
        # 旧版清单可能保留空的 setup 字段；Rust 客户端按键是否存在决定回退。
        for key in ("setup_url", "setup_sha256", "setup_size_bytes", "setup_size_mb"):
            data.pop(key, None)
    data["core_version"] = version
    return True


def _load_desktop_manifest() -> tuple[dict[str, Any], str]:
    """版本以实际发布清单为准；3.1.0 与旧版共用固定文件名，不能据此推断版本。"""
    import os as _os
    from engine.agent import ROOT

    dl_dir = ROOT / "downloads"
    manifest_path = dl_dir / "desktop_manifest.json"
    mirror_base = (_os.environ.get("DESKTOP_MIRROR_BASE_URL") or "").strip().rstrip("/")
    data: dict[str, Any] = {}
    try:
        st = manifest_path.stat()
        candidate = dict(_read_desktop_manifest(manifest_path, (st.st_ino, st.st_mtime_ns, st.st_size)))
        if mirror_base:
            candidate["mirror_base_url"] = mirror_base
        if _desktop_update_ready(candidate, dl_dir):
            data = candidate
    except (OSError, ValueError, TypeError):
        pass
    if not data:
        # 旧客户端仅比较版本，不读取 available，故版本和下载链接都要留空。
        data = {
            "available": False, "core_version": "", "hotfix_version": "", "min_core_for_hotfix": "",
            "hotfix_url": "", "hotfix_size_bytes": 0, "hotfix_size_kb": 0.0, "hotfix_sha256": "",
            "mirror_base_url": "", "changelog": [], "updated_at": "",
        }
        for prefix in ("setup", "core_exe", "core_zip"):
            data.update({
                f"{prefix}_url": "", f"{prefix}_size_bytes": 0,
                f"{prefix}_size_mb": "0.0 MB", f"{prefix}_sha256": "",
            })
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    return data, '"' + hashlib.sha256(body).hexdigest()[:16] + '"'


@router.get("/desktop_manifest")
def api_workshop_desktop_manifest(request: Request):
    """桌面端应用内自动检查更新，支持 ETag / 304。"""
    data, etag = _load_desktop_manifest()
    if (request.headers.get("if-none-match") or "").strip() == etag:
        return Response(
            status_code=304,
            headers={"ETag": etag, "Cache-Control": "no-cache, max-age=0, must-revalidate"},
        )
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"ETag": etag, "Cache-Control": "no-cache, max-age=0, must-revalidate"},
    )


@router.get("/desktop_info")
def api_workshop_desktop_info():
    """返回本站直链托管的「流放实验室桌面悬浮助手」官方安装包 (Setup.exe) 与便携版 (.zip) 元信息。"""
    import time as _time
    from engine.agent import ROOT

    manifest, _ = _load_desktop_manifest()
    setup_path = ROOT / "downloads" / _SETUP_FILE
    zip_path = ROOT / "downloads" / _ZIP_FILE
    has_setup = setup_path.is_file() and setup_path.stat().st_size > 0
    has_zip = zip_path.is_file() and zip_path.stat().st_size > 0
    primary_path = setup_path if has_setup else zip_path
    if not has_setup and not has_zip:
        return {
            "available": False,
            "version": "",
            "hotfix_version": "",
            "filename": "",
            "download_url": "",
            "setup_available": False,
            "setup_url": "",
            "zip_available": False,
            "zip_url": "",
            "size_bytes": 0,
            "size_mb": "0.0 MB",
            "updated_at": "",
            "sha256_short": "",
        }
    st = primary_path.stat()
    sha_full = _desktop_file_hash(primary_path)
    expected = (manifest.get("setup_sha256") or manifest.get("core_exe_sha256")) if has_setup else manifest.get("core_zip_sha256")
    ver = str(manifest.get("core_version") or "") if sha_full == str(expected).lower() else ""
    return {
        "available": True,
        "version": ver,
        "hotfix_version": str(manifest.get("hotfix_version") or ver) if ver else "",
        "hotfix_size_kb": manifest.get("hotfix_size_kb", 0),
        "filename": primary_path.name,
        "download_url": f"/downloads/{primary_path.name}",
        "setup_available": has_setup,
        "setup_filename": setup_path.name,
        "setup_url": f"/downloads/{setup_path.name}" if has_setup else "",
        "setup_size_mb": f"{setup_path.stat().st_size / (1024 * 1024):.1f} MB" if has_setup else "",
        "zip_available": has_zip,
        "zip_url": f"/downloads/{zip_path.name}" if has_zip else "",
        "zip_size_mb": f"{zip_path.stat().st_size / (1024 * 1024):.1f} MB" if has_zip else "",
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


@lru_cache(maxsize=1)
def _load_poe2_filter_mods_index() -> list[dict[str, Any]]:
    """懒加载并按 (category_slug, affix_type, mod_family) 归并 19,940 条 PoE2 1.0 官方词缀。"""
    p = Path(__file__).resolve().parent.parent.parent / "output" / "poe2_mods.jsonl"
    if not p.is_file():
        return []
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    try:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s:
                continue
            row = json.loads(s)
            slug = str(row.get("category_slug") or "").strip()
            aff_cn = str(row.get("affix_type") or "").strip()
            if aff_cn == "前缀":
                aff = "prefix"
            elif aff_cn == "后缀":
                aff = "suffix"
            else:
                continue
            fams = row.get("mod_family") or []
            fam = str(fams[0] if isinstance(fams, list) and fams else row.get("name") or "").strip()
            if not fam:
                continue
            lvl = int(row.get("level") or 1)
            txt = str(row.get("text") or "").strip()
            cat_cn = str(row.get("category") or slug).strip()
            key = (slug, aff, fam)
            cur = grouped.get(key)
            if cur is None:
                grouped[key] = {
                    "id": f"{slug}:{aff}:{fam}",
                    "slug": slug,
                    "name": fam,
                    "text": txt,
                    "affixType": aff,
                    "category": cat_cn,
                    "maxIlvl": lvl,
                    "tierCount": 1,
                }
            else:
                cur["tierCount"] += 1
                if lvl >= cur["maxIlvl"]:
                    cur["maxIlvl"] = lvl
                    if txt:
                        cur["text"] = txt
    except Exception:
        return []
    out = list(grouped.values())
    out.sort(key=lambda x: (-int(x["maxIlvl"]), -int(x["tierCount"]), x["name"]))
    return out


@router.get("/filter/mods")
def api_filter_mods_query(slot: str = "", q: str = "", limit: int = 120):
    """按装备部位与中文关键词检索 PoE2 1.0 全量前/后缀词缀组（用于 HasExplicitMod 可视化选择器）。"""
    rows = _load_poe2_filter_mods_index()
    slot_s = (slot or "").strip().lower()
    # 支持大类前缀匹配（如 Boots_dex 匹配 Boots_*，Gloves_str_dex 匹配 Gloves_*，若精确匹配有结果优先精确）
    if slot_s:
        exact = [r for r in rows if r["slug"].lower() == slot_s]
        if exact:
            rows = exact
        else:
            prefix = slot_s.split("_")[0]
            rows = [r for r in rows if r["slug"].lower().startswith(prefix)]
    q_s = (q or "").strip().lower()
    if q_s:
        rows = [
            r
            for r in rows
            if q_s in r["text"].lower() or q_s in r["name"].lower() or q_s in r["category"].lower()
        ]
    lim = max(10, min(300, int(limit or 120)))
    return {"ok": True, "total": len(rows), "items": rows[:lim]}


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


VALID_VISION_MODES: tuple[str, ...] = (
    "item",
    "ground",
    "stash",
    "ritual",
    "expedition",
    "well_of_souls",
    "auto_scene",
)

_VISION_SCENE_EXTRA_ALIASES: tuple[tuple[str, ...], ...] = (
    ("Omen of Whittling", "消减预兆", "削减预兆", "削薄预兆"),
    ("Omen of Sinistral Erasure", "左侧抹除预兆", "左抹除预兆"),
    ("Omen of Dextral Erasure", "右侧抹除预兆", "右抹除预兆"),
    ("Omen of Light", "光明预兆", "光辉预兆"),
    ("Omen of Amelioration", "改善预兆", "改良预兆"),
    ("Omen of Sinistral Annulment", "左侧剥离预兆", "左侧无效预兆"),
    ("Omen of Dextral Annulment", "右侧剥离预兆", "右侧无效预兆"),
    ("Omen of Sinistral Exaltation", "左侧崇高预兆"),
    ("Omen of Dextral Exaltation", "右侧崇高预兆"),
    ("Omen of Greater Exaltation", "高阶崇高预兆", "强效崇高预兆"),
    ("Omen of Greater Annulment", "高阶剥离预兆", "强效剥离预兆"),
    ("Omen of Corruption", "腐化预兆"),
    ("Omen of Resurgence", "复苏预兆"),
    ("Omen of Refreshment", "刷新预兆"),
    ("Audience with the King", "觐见国王", "国王觐见", "觐见仪式"),
    ("Expedition Logbook", "远征日志", "探险日志", "先祖日志"),
    ("Exotic Coinage", "异域硬币", "奇异硬币"),
    ("Ritual Tablet", "仪式先驱碑牌", "祭祀先驱碑牌", "仪式碑牌", "祭祀碑牌", "仪式石板"),
    ("Expedition Tablet", "远征先驱碑牌", "探险先驱碑牌", "远征碑牌", "先祖秘藏碑牌"),
    ("Breach Tablet", "裂隙先驱碑牌", "裂隙碑牌", "裂隙石板"),
    ("Delirium Tablet", "惊悸先驱碑牌", "惊悸碑牌", "谵妄碑牌", "谵妄石板"),
)


def _compute_vision_priority_tag(total_divine: float, total_exalted: float, tier: str = "") -> str:
    if total_divine >= 1.0 or tier in ("t00", "t0"):
        return "必买/必延后"
    if total_exalted >= 20.0:
        return "高价值"
    return "普通"


def _build_vision_custom_price_helper(
    user_custom_prices: dict[str, Any] | None,
    base_d2e: float,
    base_d2c: float,
) -> dict[str, Any]:
    """解析用户国服自定义物价（单品 > 分类倍率 > 汇率/全局倍率），供视觉扫价接口统一覆写。"""
    from server.vision_verifier import _norm_key

    empty = {
        "active": False,
        "d2e": max(1.0, float(base_d2e or 180.0)),
        "d2c": max(1.0, float(base_d2c or 60.0)),
        "rate_overridden": False,
        "global_mult": 1.0,
        "cat_mults": {},
        "items_by_norm": {},
        "custom_catalog": [],
    }
    if not isinstance(user_custom_prices, dict) or not user_custom_prices:
        return empty

    cp = user_custom_prices
    if isinstance(cp.get("cn"), dict) and not any(
        k in cp for k in ("enabled", "de_rate", "dc_rate", "global_mult", "category_mults", "items")
    ):
        cp = cp["cn"]
    if cp.get("enabled") is False:
        return empty

    d2e = max(1.0, float(base_d2e or 180.0))
    d2c = max(1.0, float(base_d2c or 60.0))
    rate_overridden = False
    try:
        raw_de = float(cp.get("de_rate") or 0.0)
        if raw_de > 1.0:
            d2e = min(100_000.0, raw_de)
            rate_overridden = True
    except Exception:
        pass
    try:
        raw_dc = float(cp.get("dc_rate") or 0.0)
        if raw_dc > 1.0:
            d2c = min(100_000.0, raw_dc)
            rate_overridden = True
    except Exception:
        pass

    global_mult = 1.0
    try:
        gm = float(cp.get("global_mult") if cp.get("global_mult") is not None else 1.0)
        if gm > 0:
            global_mult = max(0.05, min(20.0, gm))
    except Exception:
        global_mult = 1.0

    cat_mults: dict[str, float] = {}
    if isinstance(cp.get("category_mults"), dict):
        for ck, cv in cp["category_mults"].items():
            cks = _norm_key(str(ck or ""))
            if not cks:
                continue
            try:
                mv = float(cv)
            except Exception:
                continue
            if mv > 0:
                cat_mults[cks] = max(0.05, min(20.0, mv))

    alias_map: dict[str, tuple[str, ...]] = {}
    for grp in _VISION_SCENE_EXTRA_ALIASES:
        for nm in grp:
            alias_map[_norm_key(nm)] = grp

    raw_items = cp.get("items") if isinstance(cp.get("items"), dict) else {}
    # 若自定义单品覆盖了 Divine Orb / Chaos Orb，优先同步汇率
    for ik, iv in raw_items.items():
        if not isinstance(iv, dict):
            continue
        nk_chk = _norm_key(str(ik or "") or str(iv.get("name_en") or "") or str(iv.get("name_cn") or ""))
        u_raw = str(iv.get("unit") or "E").strip().upper()
        try:
            v_num = float(iv.get("value") or 0.0)
        except Exception:
            v_num = 0.0
        if nk_chk in (_norm_key("Divine Orb"), _norm_key("神圣石")) and u_raw in ("E", "EX", "EXALTED") and v_num > 1.0:
            d2e = min(100_000.0, v_num)
            rate_overridden = True
        elif nk_chk in (_norm_key("Divine Orb"), _norm_key("神圣石")) and u_raw in ("C", "CHAOS") and v_num > 1.0:
            d2c = min(100_000.0, v_num)
            rate_overridden = True

    items_by_norm: dict[str, dict[str, Any]] = {}
    custom_catalog: list[tuple[str, dict[str, Any]]] = []
    for ik, iv in raw_items.items():
        if not isinstance(iv, dict):
            continue
        raw_val = iv.get("value")
        if raw_val is None or raw_val == "":
            continue
        try:
            val_f = float(raw_val)
        except Exception:
            continue
        if val_f < 0:
            continue
        u = str(iv.get("unit") or "E").strip().upper()
        if val_f <= 0:
            div_v, ex_v, suppressed = 0.0, 0.0, True
        elif u in ("D", "DIV", "DIVINE", "神圣", "神圣石"):
            div_v = val_f
            ex_v = div_v * d2e
            suppressed = False
        elif u in ("C", "CHAOS", "混沌", "混沌石"):
            div_v = val_f / max(1.0, d2c)
            ex_v = div_v * d2e
            suppressed = False
        else:
            ex_v = val_f
            div_v = ex_v / max(1.0, d2e)
            suppressed = False

        name_cn = str(iv.get("name_cn") or "").strip()
        name_en = str(iv.get("name_en") or "").strip()
        if not name_cn and not name_en:
            if str(ik).isascii():
                name_en = str(ik).strip()
            else:
                name_cn = str(ik).strip()
        rec = {
            "name_cn": name_cn or name_en or str(ik),
            "name_en": name_en,
            "category": str(iv.get("category") or "自定义物价"),
            "divine": round(div_v, 4),
            "exalted": round(ex_v, 2),
            "suppressed": suppressed,
        }
        for ck_raw in (str(ik), name_cn, name_en):
            nk = _norm_key(ck_raw)
            if not nk:
                continue
            items_by_norm[nk] = rec
            custom_catalog.append((nk, rec))
            for al in alias_map.get(nk, ()):
                ank = _norm_key(al)
                if ank:
                    items_by_norm.setdefault(ank, rec)
                    custom_catalog.append((ank, rec))

    custom_catalog.sort(key=lambda x: len(x[0]), reverse=True)
    active = bool(rate_overridden or abs(global_mult - 1.0) > 1e-6 or cat_mults or items_by_norm)
    return {
        "active": active,
        "d2e": round(d2e, 2),
        "d2c": round(d2c, 2),
        "rate_overridden": rate_overridden,
        "global_mult": round(global_mult, 4),
        "cat_mults": cat_mults,
        "items_by_norm": items_by_norm,
        "custom_catalog": custom_catalog,
    }


def _resolve_vision_item_with_custom(
    name_en: str,
    name_cn: str,
    category: str,
    raw_div: float,
    raw_ex: float,
    cp_helper: dict[str, Any],
) -> tuple[float, float, bool, str, bool]:
    """返回 `(unit_divine, unit_exalted, is_custom, price_source, suppressed)`。"""
    from server.vision_verifier import _norm_key

    if not cp_helper.get("active"):
        return raw_div, raw_ex, False, "", False

    items_by_norm = cp_helper.get("items_by_norm") or {}
    for nm in (name_en, name_cn):
        nk = _norm_key(nm)
        if nk and nk in items_by_norm:
            rec = items_by_norm[nk]
            return float(rec["divine"]), float(rec["exalted"]), True, "cn_custom_item", bool(rec.get("suppressed"))

    d2e = float(cp_helper.get("d2e") or 180.0)
    gm = float(cp_helper.get("global_mult") or 1.0)
    cat_mults = cp_helper.get("cat_mults") or {}
    cat_nk = _norm_key(category)
    if cat_nk and cat_nk in cat_mults and abs(cat_mults[cat_nk] - 1.0) > 1e-6:
        eff_d = round(raw_div * cat_mults[cat_nk] * gm, 4)
        return eff_d, round(eff_d * d2e, 2), True, "cn_custom_category", False

    if cp_helper.get("rate_overridden") or abs(gm - 1.0) > 1e-6:
        nk_en = _norm_key(name_en)
        nk_cn = _norm_key(name_cn)
        if nk_en == _norm_key("Divine Orb") or nk_cn == _norm_key("神圣石"):
            return 1.0, round(d2e, 2), True, "cn_custom_rate", False
        if nk_en == _norm_key("Exalted Orb") or nk_cn == _norm_key("崇高石"):
            return round(1.0 / max(1.0, d2e), 4), 1.0, True, "cn_custom_rate", False
        eff_d = round(raw_div * gm, 4)
        return eff_d, round(eff_d * d2e, 2), True, "cn_custom_rate", False

    return raw_div, raw_ex, False, "", False


def _build_ritual_vision_prompt(snap: dict[str, Any] | None) -> str:
    items = (snap or {}).get("items") or []
    omens = [
        f"{it.get('name_cn')}/{it.get('name_en')}"
        for it in items
        if ("omen" in str(it.get("name_en") or "").lower() or "预兆" in str(it.get("name_cn") or ""))
        and it.get("name_cn")
        and it.get("name_en")
    ][:18]
    top_cur = [
        f"{it.get('name_cn')}/{it.get('name_en')}"
        for it in items[:24]
        if it.get("name_cn") and it.get("name_en")
    ][:18]
    ref_hint = "、".join(omens + top_cur[:12])
    return (
        "你是《流放之路 2（PoE2 1.0）》祭祀祭坛（Ritual Altar / 仪式贡品商店）整页扫价视觉专家。\n"
        "请仔细扫描截图中**祭祀贡品商店面板内的每一个奖品格子**，忽略血球、蓝球、技能栏、聊天窗、小地图与右侧玩家背包：\n"
        "1. 精准辨认每件贡品的完整名称（中文或英文），特别注意各类预兆（Omen，如消减预兆 Omen of Whittling、左右抹除预兆、光明预兆、改善预兆等）、"
        "通货（神圣石/混沌石/崇高石/魔镜/发辫/剥离石/破溃宝珠/完美工匠石/熔炉印记）、觐见国王（Audience with the King）、暗金装备、裂隙/仪式碎片、珠宝、先驱碑牌与引路石；\n"
        "2. 读取物品堆叠数量 stack（单个未标数字填 1）；\n"
        "3. 若格子下方或附近显示了**所需贡品点数**（如 4,850 / 2450），请填入整数 tribute_cost（看不到则填 null）；若顶部显示当前拥有贡品总点数，填入 current_tribute；\n"
        "4. 若该物品带有延后购买标记（黄色/紫色边框或延后图标），标 deferred=true。\n"
        "只返回一个标准 JSON（用 ```json ... ``` 包裹），绝不编造图中不存在的物品：\n"
        "```json\n"
        "{\n"
        '  "scene": "ritual",\n'
        '  "current_tribute": 3250,\n'
        '  "items": [\n'
        '    {"name": "消减预兆", "name_en": "Omen of Whittling", "stack": 1, "tribute_cost": 4850, "deferred": false, "category_hint": "omen"}\n'
        "  ]\n"
        "}\n"
        "```\n"
        f"PoE2 1.0 祭祀高频高价参考：{ref_hint}"
    )


def _build_expedition_vision_prompt(snap: dict[str, Any] | None) -> str:
    items = (snap or {}).get("items") or []
    ref_hint = "、".join(
        f"{it.get('name_cn')}/{it.get('name_en')}"
        for it in items[:28]
        if it.get("name_cn") and it.get("name_en")
    )
    return (
        "你是《流放之路 2（PoE2 1.0）》先祖秘藏（Expedition 远征商人 Tujen/Rog/Gwennen/Dannig 及远征日志奖励）整页扫价视觉专家。\n"
        "请仔细扫描截图中**远征商人商品栏或远征日志/宝箱奖励面板内的所有可见物品**，忽略血球、技能栏、聊天框、小地图与常规 UI：\n"
        "1. 精准辨认通货、远征日志（Expedition Logbook）、异域硬币（Exotic Coinage）、各类文物（Artifacts）、符文/灵魂核心、预兆（Omen）、熔炉印记、暗金、先驱碑牌、引路石；\n"
        "2. 读取整数堆叠数量 stack（默认 1）；若标有兑换文物数量或价格文本，填入 tribute_cost（纯整数或 null）和 cost_text；\n"
        "3. 识别出当前商人名称或场景（如 Tujen / Rog / Gwennen / Dannig / Logbook）填入 vendor_name。\n"
        "只返回一个标准 JSON（用 ```json ... ``` 包裹），绝不编造：\n"
        "```json\n"
        "{\n"
        '  "scene": "expedition",\n'
        '  "vendor_name": "Tujen",\n'
        '  "items": [\n'
        '    {"name": "远征日志", "name_en": "Expedition Logbook", "stack": 1, "tribute_cost": null, "cost_text": "", "category_hint": "logbook"}\n'
        "  ]\n"
        "}\n"
        "```\n"
        f"PoE2 1.0 高频市价物品参考：{ref_hint}"
    )


def _build_well_of_souls_vision_prompt(atlas) -> str:
    cats_preview = "、".join((getattr(atlas, "categories", None) or [])[:30])
    return (
        "你是《流放之路 2（PoE2 1.0）》灵魂之井（Well of Souls）渎灵词缀三选一视觉提取专家。\n"
        "请仔细观察截图中灵魂之井的**渎灵揭露三选一面板**，忽略血球、技能栏与聊天框：\n"
        "1. 提取目标装备名称 item_name（如可见）与底材/装备类型 item_base / item_category（如双弦弓 Dualstring Bow、法杖 Wand、戒指 Ring 等，看不到则留空串）；\n"
        "2. 按面板展示顺序（从上到下或从左到右，index 依次为 0, 1, 2）精准抄录**全部 3 条候选渎灵词缀的完整原文**（中文或英文原样保留精确数字、正负号与百分号；若单条选项含双行复合词缀请用 `; ` 拼接在同一条 text 内）；\n"
        "3. 若选项旁标注了阶位或前后缀提示（如 T1 / 等阶 1 / 前缀 / 后缀），填入 tier_hint 与 affix_type（prefix/suffix/unknown）。\n"
        "只返回一个标准 JSON（用 ```json ... ``` 包裹），绝不编造或改写数值：\n"
        "```json\n"
        "{\n"
        '  "scene": "well_of_souls",\n'
        '  "item_name": "",\n'
        '  "item_base": "Dualstring Bow",\n'
        '  "item_category": "弓",\n'
        '  "choices": [\n'
        '    {"index": 0, "text": "所有投射物技能等级 +2", "tier_hint": "T1", "affix_type": "prefix"},\n'
        '    {"index": 1, "text": "攻击附加 24 - 42 点闪电伤害", "tier_hint": "T2", "affix_type": "prefix"},\n'
        '    {"index": 2, "text": "+28% 火焰抗性", "tier_hint": "T3", "affix_type": "suffix"}\n'
        "  ]\n"
        "}\n"
        "```\n"
        f"常见装备分类参考：{cats_preview}"
    )


def _build_auto_scene_vision_prompt(
    atlas,
    snap: dict[str, Any] | None,
    allow_scenes: list[str] | None = None,
) -> str:
    allowed = [s for s in (allow_scenes or ["ritual", "expedition", "well_of_souls", "ground"]) if s in ("ritual", "expedition", "well_of_souls", "ground")]
    if not allowed:
        allowed = ["ground"]
    if "ground" not in allowed:
        allowed.append("ground")
    items = (snap or {}).get("items") or []
    ref_hint = "、".join(
        f"{it.get('name_cn')}/{it.get('name_en')}"
        for it in items[:26]
        if it.get("name_cn") and it.get("name_en")
    )
    scene_rules = []
    if "ritual" in allowed:
        scene_rules.append('- "ritual"：画面打开了祭祀祭坛/仪式贡品商店（Ritual Altar / Favour / Tribute 贡品网格与延后按钮）')
    if "expedition" in allowed:
        scene_rules.append('- "expedition"：画面打开了先祖秘藏/远征商人（Tujen/Rog/Gwennen/Dannig）或远征日志/文物奖励面板')
    if "well_of_souls" in allowed:
        scene_rules.append('- "well_of_souls"：画面打开了灵魂之井（Well of Souls）渎灵词缀三选一揭露窗口')
    scene_rules.append('- "ground"：普通刷图界面，显示地面物品掉落标签（或未打开上述面板时的默认兜底）')
    return (
        "你是《流放之路 2（PoE2 1.0）》智能多场景视觉识图专家。请先判断这张游戏截图属于哪个场景，然后一次性提取该场景的全部核心结构化数据：\n"
        "可选 detected_scene（仅限以下值）：\n"
        + "\n".join(scene_rules)
        + "\n\n输出要求（只返回一个 ```json ... ``` 包裹的 JSON 对象）：\n"
        "- 若 detected_scene 为 ritual / expedition：填写 `items` 数组（每项含 name, name_en, stack, tribute_cost, deferred, category_hint），ritual 尽量填 `current_tribute`，expedition 尽量填 `vendor_name`；\n"
        "- 若 detected_scene 为 well_of_souls：填写 `item_name`, `item_base`, `item_category` 及 3 条 `choices`（每项含 index: 0..2, text, tier_hint, affix_type）；\n"
        "- 若 detected_scene 为 ground：填写 `drops` 数组（每项含 name, name_en, stack, x_pct, y_pct）。\n"
        "```json\n"
        "{\n"
        '  "detected_scene": "ritual | expedition | well_of_souls | ground",\n'
        '  "current_tribute": null,\n'
        '  "vendor_name": "",\n'
        '  "item_name": "",\n'
        '  "item_base": "",\n'
        '  "item_category": "",\n'
        '  "items": [],\n'
        '  "drops": [],\n'
        '  "choices": []\n'
        "}\n"
        "```\n"
        f"PoE2 1.0 常见高价物品参考：{ref_hint}\n"
        "严禁编造画面中不存在的物品或词缀！"
    )


def _verify_vision_ritual_or_expedition(
    parsed_obj: dict[str, Any],
    atlas,
    snap: dict[str, Any] | None,
    *,
    scene: str,
    realm: str = "global",
    user_custom_prices: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """核验祭祀祭坛 (ritual) 或先祖秘藏 (expedition) 视觉扫描结果：交叉核对 AtlasDB + 1.0 市价库 + 国服用户自定义物价。"""
    import time as _time
    from server.vision_verifier import (
        _build_cn_vision_context,
        _build_market_index,
        _match_market_item,
        _norm_key,
        _resolve_unit_price,
        _safe_int,
    )

    rates_base = (snap or {}).get("rates") or {}
    intl_d2e = float(rates_base.get("divine_to_exalted") or 180.0)
    intl_d2c = float(rates_base.get("divine_to_chaos") or 60.0)
    cn_ctx = _build_cn_vision_context(snap, intl_d2e, intl_d2c) if realm == "cn" else None
    exact_mkt, ord_mkt, d2e, d2c = _build_market_index(snap, cn_ctx=cn_ctx)
    if realm == "cn" and cn_ctx is not None:
        d2e = float(cn_ctx.get("cn_d2e") or d2e)
        d2c = float(cn_ctx.get("cn_d2c") or d2c)

    # 展开仪式/远征专属别名进入市价检索表
    for grp in _VISION_SCENE_EXTRA_ALIASES:
        matched_it = None
        for gnm in grp:
            gnk = _norm_key(gnm)
            if gnk in exact_mkt:
                matched_it = exact_mkt[gnk]
                break
        if matched_it is not None:
            for gnm in grp:
                gnk = _norm_key(gnm)
                if len(gnk) >= 2 and gnk not in exact_mkt:
                    exact_mkt[gnk] = matched_it
                    ord_mkt.append((gnk, matched_it))
    ord_mkt.sort(key=lambda x: len(x[0]), reverse=True)

    cp_helper = _build_vision_custom_price_helper(user_custom_prices if realm == "cn" else None, d2e, d2c)
    if realm == "cn" and cp_helper.get("rate_overridden"):
        d2e = float(cp_helper["d2e"])
        d2c = float(cp_helper["d2c"])

    pob_i18n = None
    try:
        from server.pob_i18n import get_pob_i18n
        pob_i18n = get_pob_i18n(atlas)
    except Exception:
        pob_i18n = None

    raw_rows = parsed_obj.get("items") or parsed_obj.get("drops") or []
    drops_out: list[dict[str, Any]] = []
    unmatched: list[str] = []
    tot_d = 0.0
    tot_e = 0.0
    custom_applied_any = False

    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        nm = str(row.get("name") or row.get("name_cn") or "").strip()
        nm_en = str(row.get("name_en") or "").strip()
        stack = max(1, min(50000, _safe_int(row.get("stack"), 1)))
        if not nm and not nm_en:
            continue

        raw_trib = row.get("tribute_cost")
        tribute_cost = _safe_int(raw_trib, 0) if raw_trib not in (None, "", False) else None
        if tribute_cost is not None and tribute_cost <= 0:
            tribute_cost = None
        cost_text = str(row.get("cost_text") or "").strip()
        deferred = bool(row.get("deferred", False))
        cat_hint = str(row.get("category_hint") or "").strip()

        cands = [nm, nm_en]
        # 若为暗金，尝试通过 AtlasDB 校准官方中英文名后再查市价库
        atlas_unique_name = ""
        if pob_i18n is not None:
            for c_nm in (nm, nm_en):
                if not c_nm:
                    continue
                try:
                    u_obj = pob_i18n.lookup_unique(c_nm)
                    if isinstance(u_obj, dict):
                        u_cn = str(u_obj.get("name") or "").strip()
                        u_en = str(u_obj.get("name_en") or "").strip()
                        if u_cn and u_cn not in cands:
                            cands.append(u_cn)
                            atlas_unique_name = u_cn
                        if u_en and u_en not in cands:
                            cands.append(u_en)
                        break
                except Exception:
                    pass

        hit = _match_market_item(cands, exact_mkt, ord_mkt)

        # 检查是否命中用户自定义国服单品（允许未收录冷门物品！）
        custom_only_rec = None
        if hit is None and cp_helper.get("active"):
            items_by_norm = cp_helper.get("items_by_norm") or {}
            for c_nm in cands:
                nk = _norm_key(c_nm)
                if nk and nk in items_by_norm:
                    custom_only_rec = items_by_norm[nk]
                    break
            if custom_only_rec is None:
                for c_nm in cands:
                    nk = _norm_key(c_nm)
                    if len(nk) < 3:
                        continue
                    for ck, crec in cp_helper.get("custom_catalog") or []:
                        if len(ck) >= 3 and (ck == nk or ck in nk or nk in ck):
                            custom_only_rec = crec
                            break
                    if custom_only_rec is not None:
                        break

        if hit is None and custom_only_rec is None:
            unmatched.append(nm or nm_en)
            continue

        if hit is not None:
            item_cn = str(hit.get("name_cn") or atlas_unique_name or nm or nm_en)
            item_en = str(hit.get("name_en") or nm_en)
            item_cat = str(hit.get("category") or cat_hint or "")
            ud, ue = _resolve_unit_price(hit, snap, realm, d2e, cn_ctx=cn_ctx)
            is_cn_live = bool(
                realm == "cn"
                and cn_ctx
                and (
                    (cn_ctx.get("cn_by_norm") or {}).get(_norm_key(item_cn))
                    or (cn_ctx.get("cn_by_norm") or {}).get(_norm_key(item_en))
                )
            )
            p_source = ("cn_live" if is_cn_live else "cn_scaled") if realm == "cn" else "global"
            is_custom = False
            suppressed = False
            if realm == "cn" and cp_helper.get("active"):
                c_ud, c_ue, c_is, c_src, c_sup = _resolve_vision_item_with_custom(
                    item_en, item_cn, item_cat, ud, ue, cp_helper
                )
                if c_is:
                    ud, ue, is_custom, p_source, suppressed = c_ud, c_ue, True, c_src, c_sup
                    custom_applied_any = True
        else:
            item_cn = str(custom_only_rec.get("name_cn") or nm or nm_en)
            item_en = str(custom_only_rec.get("name_en") or nm_en)
            item_cat = str(custom_only_rec.get("category") or cat_hint or "自定义物价")
            ud = float(custom_only_rec.get("divine") or 0.0)
            ue = float(custom_only_rec.get("exalted") or 0.0)
            is_custom = True
            p_source = "cn_custom_item"
            suppressed = bool(custom_only_rec.get("suppressed"))
            custom_applied_any = True

        if suppressed:
            continue

        line_d = ud * stack
        line_e = ue * stack
        tier = "t00" if line_d >= 5.0 else ("t0" if line_d >= 1.0 else ("t1" if line_d >= 0.2 else ("t2" if line_e >= 10 else "t3")))
        priority_tag = _compute_vision_priority_tag(line_d, line_e, tier)
        badge = f"{line_d:.2f} D" if line_d >= 0.2 else f"{line_e:.0f} E"
        val_per_1k = round((line_d / (tribute_cost / 1000.0)), 3) if (tribute_cost and tribute_cost > 0) else None

        drops_out.append({
            "name_cn": item_cn,
            "name_en": item_en,
            "category": item_cat,
            "matched_text": nm or nm_en,
            "stack": stack,
            "unit_divine": round(ud, 4),
            "unit_exalted": round(ue, 2),
            "total_divine": round(line_d, 3),
            "total_exalted": round(line_e, 1),
            "price_badge": badge,
            "price_source": p_source,
            "is_custom_price": is_custom,
            "tier": tier,
            "priority_tag": priority_tag,
            "tribute_cost": tribute_cost,
            "cost_text": cost_text,
            "deferred": deferred,
            "value_per_1k_tribute": val_per_1k,
            "db_verified": True,
        })
        tot_d += line_d
        tot_e += line_e

    drops_out.sort(key=lambda x: (x["total_divine"], x["total_exalted"]), reverse=True)
    realm_lbl = f"腾讯国服 1D≈{int(round(d2e))}E" if realm == "cn" else f"国际服 1D≈{int(round(d2e))}E"
    scene_title = "🔥 祭祀祭坛贡品扫价" if scene == "ritual" else "⚓ 先祖秘藏奖励扫价"
    cp_note = " · 已套用云端国服自定价" if custom_applied_any else ""
    cur_trib_raw = parsed_obj.get("current_tribute")
    cur_trib = _safe_int(cur_trib_raw, 0) if cur_trib_raw not in (None, "", False) else None
    if cur_trib is not None and cur_trib <= 0:
        cur_trib = None

    return {
        "ok": True,
        "mode": scene,
        "scene": scene,
        "detected_scene": scene,
        "realm": realm,
        "rate_d2e": round(d2e, 2),
        "source": "ai_vision_db",
        "source_label": f"{scene_title} · 1.0 市价库核验（{realm_lbl}{cp_note} · 命中 {len(drops_out)} 项）",
        "current_tribute": cur_trib,
        "vendor_name": str(parsed_obj.get("vendor_name") or "").strip(),
        "custom_prices_applied": custom_applied_any,
        "count": len(drops_out),
        "total_divine": round(tot_d, 2),
        "total_exalted": round(tot_e, 1),
        "drops": drops_out[:40],
        "unmatched": unmatched[:12],
        "scanned_at": _time.strftime("%H:%M:%S"),
    }


def _verify_vision_well_of_souls(
    parsed_obj: dict[str, Any],
    atlas,
    *,
    build_class: str = "",
    build_skill: str = "",
) -> dict[str, Any]:
    """核验灵魂之井（Well of Souls）渎灵词缀三选一提取结果。"""
    import time as _time
    from server.routers.craft_sim_routes import _match_category_for_base

    item_name = str(parsed_obj.get("item_name") or "").strip()
    raw_base = str(parsed_obj.get("item_base") or "").strip()
    raw_cat = str(parsed_obj.get("item_category") or "").strip()
    canon_cat, matched_base = ("", None)
    if raw_base or raw_cat:
        try:
            canon_cat, matched_base = _match_category_for_base(atlas, raw_base, raw_cat)
        except Exception:
            canon_cat, matched_base = raw_cat, None
    item_base = (matched_base.get("name") if isinstance(matched_base, dict) and matched_base.get("name") else raw_base) or ""
    item_category = canon_cat or raw_cat

    raw_choices = parsed_obj.get("choices") or []
    clean_choices: list[dict[str, Any]] = []
    for idx, ch in enumerate(raw_choices[:6]):
        if isinstance(ch, str):
            txt = ch.strip()
            if not txt:
                continue
            clean_choices.append({
                "index": len(clean_choices),
                "text": txt,
                "tier_hint": "",
                "affix_type": "unknown",
            })
        elif isinstance(ch, dict):
            txt = str(ch.get("text") or ch.get("mod_text") or ch.get("label") or "").strip()
            if not txt:
                continue
            c_idx = ch.get("index")
            try:
                norm_idx = int(c_idx) if c_idx is not None else len(clean_choices)
            except Exception:
                norm_idx = len(clean_choices)
            af = str(ch.get("affix_type") or "unknown").strip().lower()
            if af not in ("prefix", "suffix", "unknown"):
                af = "unknown"
            clean_choices.append({
                "index": norm_idx,
                "text": txt,
                "tier_hint": str(ch.get("tier_hint") or ch.get("tier") or "").strip(),
                "affix_type": af,
            })

    # 保证索引连续规范为 0, 1, 2...
    for i, ch in enumerate(clean_choices):
        ch["index"] = i

    return {
        "ok": True,
        "mode": "well_of_souls",
        "scene": "well_of_souls",
        "detected_scene": "well_of_souls",
        "source": "ai_vision_db",
        "source_label": f"🕯️ 灵魂之井渎灵三选一 AI 识别（提取 {len(clean_choices)} 条候选词缀）",
        "item_name": item_name,
        "item_base": item_base,
        "item_category": item_category,
        "build_class": build_class,
        "build_skill": build_skill,
        "choices": clean_choices,
        "count": len(clean_choices),
        "drops": [],
        "total_divine": 0.0,
        "total_exalted": 0.0,
        "scanned_at": _time.strftime("%H:%M:%S"),
    }


def _apply_custom_prices_to_ground_verified(
    verified: dict[str, Any],
    snap: dict[str, Any] | None,
    user_custom_prices: dict[str, Any] | None,
) -> dict[str, Any]:
    """在国服地面掉落扫描结果上叠加云端用户自定义物价，并补充 priority_tag 与 scene 字段。"""
    rates_base = (snap or {}).get("rates") or {}
    d2e = float(verified.get("rate_d2e") or rates_base.get("divine_to_exalted") or 180.0)
    d2c = float(rates_base.get("divine_to_chaos") or 60.0)
    cp_helper = _build_vision_custom_price_helper(user_custom_prices, d2e, d2c)
    drops = list(verified.get("drops") or [])
    out_drops: list[dict[str, Any]] = []
    custom_any = False
    tot_d = 0.0
    tot_e = 0.0

    for d in drops:
        if not isinstance(d, dict):
            continue
        item = dict(d)
        stack = max(1, int(item.get("stack") or 1))
        ud = float(item.get("unit_divine") or 0.0)
        ue = float(item.get("unit_exalted") or 0.0)
        if cp_helper.get("active"):
            c_ud, c_ue, c_is, c_src, c_sup = _resolve_vision_item_with_custom(
                str(item.get("name_en") or ""),
                str(item.get("name_cn") or ""),
                str(item.get("category") or ""),
                ud,
                ue,
                cp_helper,
            )
            if c_is:
                if c_sup:
                    continue
                ud, ue = c_ud, c_ue
                item["unit_divine"] = round(ud, 4)
                item["unit_exalted"] = round(ue, 2)
                item["price_source"] = c_src
                item["is_custom_price"] = True
                custom_any = True
        line_d = ud * stack
        line_e = ue * stack
        tier = "t00" if line_d >= 5.0 else ("t0" if line_d >= 1.0 else ("t1" if line_d >= 0.2 else ("t2" if line_e >= 10 else "t3")))
        item["total_divine"] = round(line_d, 3)
        item["total_exalted"] = round(line_e, 1)
        item["tier"] = tier
        item["price_badge"] = f"{line_d:.2f} D" if line_d >= 0.2 else f"{line_e:.0f} E"
        item["priority_tag"] = _compute_vision_priority_tag(line_d, line_e, tier)
        item.setdefault("is_custom_price", False)
        out_drops.append(item)
        tot_d += line_d
        tot_e += line_e

    out_drops.sort(key=lambda x: (x["total_divine"], x["total_exalted"]), reverse=True)
    verified["drops"] = out_drops[:40]
    verified["count"] = len(out_drops)
    verified["total_divine"] = round(tot_d, 2)
    verified["total_exalted"] = round(tot_e, 1)
    verified["scene"] = "ground"
    verified["detected_scene"] = "ground"
    verified["custom_prices_applied"] = custom_any
    if custom_any and cp_helper.get("rate_overridden"):
        verified["rate_d2e"] = round(float(cp_helper["d2e"]), 2)
    return verified


def _verify_vision_auto_scene(
    parsed_obj: dict[str, Any],
    atlas,
    snap: dict[str, Any] | None,
    *,
    realm: str = "global",
    user_custom_prices: dict[str, Any] | None = None,
    allow_scenes: list[str] | None = None,
    build_class: str = "",
    build_skill: str = "",
) -> dict[str, Any]:
    """智能场景路由：按 AI 分类的 detected_scene 分发至 ritual / expedition / well_of_souls / ground 核验器。"""
    from server.vision_verifier import verify_vision_ground_drops

    det = str(parsed_obj.get("detected_scene") or parsed_obj.get("scene") or "").strip().lower()
    if det not in ("ritual", "expedition", "well_of_souls", "ground"):
        if parsed_obj.get("choices"):
            det = "well_of_souls"
        elif parsed_obj.get("current_tribute") is not None:
            det = "ritual"
        elif str(parsed_obj.get("vendor_name") or "").strip():
            det = "expedition"
        else:
            det = "ground"

    if allow_scenes is not None:
        allowed_set = {s for s in allow_scenes if s in ("ritual", "expedition", "well_of_souls", "ground")}
        if allowed_set and det not in allowed_set:
            det = "ground"

    if det in ("ritual", "expedition"):
        res = _verify_vision_ritual_or_expedition(
            parsed_obj,
            atlas,
            snap,
            scene=det,
            realm=realm,
            user_custom_prices=user_custom_prices,
        )
    elif det == "well_of_souls":
        res = _verify_vision_well_of_souls(
            parsed_obj,
            atlas,
            build_class=build_class,
            build_skill=build_skill,
        )
    else:
        ground_obj = parsed_obj
        if not ground_obj.get("drops") and ground_obj.get("items"):
            ground_obj = {**parsed_obj, "drops": parsed_obj.get("items")}
        res = verify_vision_ground_drops(ground_obj, snap, realm=realm)
        res = _apply_custom_prices_to_ground_verified(res, snap, user_custom_prices if realm == "cn" else None)

    res["mode"] = "auto_scene"
    res["scene"] = det
    res["detected_scene"] = det
    return res


class VisionScanReq(BaseModel):
    mode: str = Field(default="item")  # item | ground | stash | ritual | expedition | well_of_souls | auto_scene
    image_data_url: str = Field(default="", max_length=6_000_000)
    realm: str = Field(default="global")  # global | cn
    tab_name: str = Field(default="", max_length=64)
    model_slug: str = Field(default="")
    build_class: str = Field(default="", max_length=64)
    build_skill: str = Field(default="", max_length=64)
    allow_scenes: list[str] | None = Field(default=None)


@router.post("/vision/scan")
def api_workshop_vision_scan(
    req: VisionScanReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """统一多模态视觉 AI 识图 + 1.0 AtlasDB / 实时市价数据库核对接口（装备 / 地面掉落 / 私人仓库 / 祭祀祭坛 / 先祖秘藏 / 灵魂之井 / 智能场景）。"""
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
    if mode not in VALID_VISION_MODES:
        raise HTTPException(
            status_code=400,
            detail="不支持的视觉模式，仅支持 item / ground / stash / ritual / expedition / well_of_souls / auto_scene",
        )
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
    user_cp_cn = _load_user_custom_prices_cn(db, user) if realm == "cn" else None
    if mode == "item":
        prompt_txt = build_item_vision_prompt(atlas)
    elif mode == "ground":
        prompt_txt = build_ground_vision_prompt(snap)
    elif mode == "stash":
        prompt_txt = build_stash_vision_prompt(snap)
    elif mode == "ritual":
        prompt_txt = _build_ritual_vision_prompt(snap)
    elif mode == "expedition":
        prompt_txt = _build_expedition_vision_prompt(snap)
    elif mode == "well_of_souls":
        prompt_txt = _build_well_of_souls_vision_prompt(atlas)
    else:
        prompt_txt = _build_auto_scene_vision_prompt(atlas, snap, allow_scenes=req.allow_scenes)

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
            verified = _apply_custom_prices_to_ground_verified(verified, snap, user_cp_cn)
        elif mode == "stash":
            verified = verify_vision_stash(parsed_obj, snap, realm=realm, tab_name=req.tab_name)
        elif mode in ("ritual", "expedition"):
            verified = _verify_vision_ritual_or_expedition(
                parsed_obj,
                atlas,
                snap,
                scene=mode,
                realm=realm,
                user_custom_prices=user_cp_cn,
            )
        elif mode == "well_of_souls":
            verified = _verify_vision_well_of_souls(
                parsed_obj,
                atlas,
                build_class=req.build_class,
                build_skill=req.build_skill,
            )
        else:
            verified = _verify_vision_auto_scene(
                parsed_obj,
                atlas,
                snap,
                realm=realm,
                user_custom_prices=user_cp_cn,
                allow_scenes=req.allow_scenes,
                build_class=req.build_class,
                build_skill=req.build_skill,
            )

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
