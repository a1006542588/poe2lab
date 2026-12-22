"""流放实验室 · 社区共建分享广场与站长审核治理路由。

支持 6 类玩家自由分享与一键抄作业：
- cn_prices（国服物价表）
- patch_config（补丁配置）
- loot_filter（掉落过滤）
- build（BD 构筑）
- waystone_regex（引路石正则）
- damage_formula（伤害公式）
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.auth import get_client_ip, get_current_user, get_optional_user, require_admin
from server.database import get_db
from server.models import (
    CommunityShare,
    CommunityShareLike,
    CommunityShareReport,
    User,
    UserNotification,
    utcnow,
)
from server.routers.wishlist_routes import badge_icon, badge_label

router = APIRouter(prefix="/api/community", tags=["community"])
admin_router = APIRouter(prefix="/api/admin/community", tags=["admin-community"])

# ---------------------------------------------------------------------------
# 常量定义
# ---------------------------------------------------------------------------
COMMUNITY_DISCLAIMER_TITLE = "社区共建小贴士"
COMMUNITY_DISCLAIMER_TEXT = (
    "这里是流放者们自由交流、互相抄作业的公开分享广场～ 每一份物价表、补丁配置、掉落过滤与 BD "
    "都由热心玩家结合自己的游戏环境整理。由于版本变动与个人流派差异，导入后建议先自己实测确认一下效果再放心刷图哦！"
    "如果你发现某个方案有明显错误、失效或影响体验，欢迎随时点「纠错反馈」提醒大家；"
    "若同一分享收到的异常反馈较多，管理员会先帮它暂时下架整理，让广场始终保持好用、靠谱。"
)

VALID_CATEGORIES: dict[str, str] = {
    "cn_prices": "国服物价表",
    "patch_config": "补丁配置",
    "loot_filter": "掉落过滤",
    "build": "BD 构筑",
    "waystone_regex": "引路石正则",
    "damage_formula": "伤害公式",
}

VALID_REALMS: frozenset[str] = frozenset({"cn", "global", "both"})

VALID_REPORT_REASONS: dict[str, str] = {
    "outdated_price": "物价过期 / 严重偏差",
    "broken_config": "配置异常 / 无法生效",
    "misleading_build": "构筑或公式存在明显误导",
    "spam_abuse": "广告灌水 / 违规内容",
    "other": "其他问题",
}

SHARE_DAILY_LIMIT = 12
MAX_PAYLOAD_CHARS = 150_000
AUTO_WARNING_REPORT_THRESHOLD = 3
DEFAULT_TAKEDOWN_REASON = "收到较多玩家反馈存在异常或已失效，管理员已暂时下线整理，欢迎核对修正后重新发布"

_SHARE_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_SENSITIVE_KEY_RE = re.compile(
    r"(poesessid|password|passwd|cookie|secret|api_?key|auth_?token|access_?token|refresh_?token|sync_?token|authorization)|(^|[^a-z])token($|[^a-z])",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# 工具函数：安全清洗、元信息摘要、分享码与序列化
# ---------------------------------------------------------------------------
def _iso_utc(dt: datetime | None) -> str:
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def _safe_json_list(raw: str | None) -> list[Any]:
    try:
        v = json.loads(raw or "[]")
        return v if isinstance(v, list) else []
    except Exception:
        return []


def _safe_json_dict(raw: str | None) -> dict[str, Any]:
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def _is_sensitive_key(key: str) -> bool:
    kl = str(key or "").strip().lower()
    if not kl:
        return False
    if kl.endswith("token") and not kl.endswith("tokens"):
        return True
    return bool(_SENSITIVE_KEY_RE.search(kl))


def _strip_sensitive(obj: Any, _depth: int = 0) -> Any:
    """递归剔除 poesessid / password / token / cookie / secret / api_key / auth_token 等敏感字段。"""
    if _depth > 16:
        return None
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            ks = str(k)
            if _is_sensitive_key(ks):
                continue
            out[ks] = _strip_sensitive(v, _depth + 1)
        return out
    if isinstance(obj, list):
        return [_strip_sensitive(x, _depth + 1) for x in obj]
    return obj


def _to_float_or_zero(val: Any) -> float:
    try:
        f = float(val)
        return round(f, 4) if f == f else 0.0
    except Exception:
        return 0.0


def _compute_meta(category: str, payload: dict[str, Any]) -> dict[str, Any]:
    """按分享分类提取紧凑卡片摘要，避免列表接口下发大体积 payload。"""
    if not isinstance(payload, dict):
        return {}

    if category == "cn_prices":
        src = payload
        if isinstance(payload.get("custom_prices"), dict) and isinstance(payload["custom_prices"].get("cn"), dict):
            src = payload["custom_prices"]["cn"]
        elif isinstance(payload.get("cn"), dict):
            src = payload["cn"]
        items = src.get("items")
        cat_mults = src.get("category_mults")
        item_count = len(items) if isinstance(items, (dict, list)) else 0
        cat_mult_count = len(cat_mults) if isinstance(cat_mults, dict) else 0
        de_rate = _to_float_or_zero(src.get("de_rate") or src.get("divine_to_exalted") or 0)
        dc_rate = _to_float_or_zero(src.get("dc_rate") or src.get("divine_to_chaos") or 0)
        global_mult = _to_float_or_zero(src.get("global_mult") if src.get("global_mult") is not None else 1.0) or 1.0
        return {
            "item_count": item_count,
            "de_rate": de_rate,
            "dc_rate": dc_rate,
            "global_mult": global_mult,
            "cat_mult_count": cat_mult_count,
        }

    if category == "loot_filter":
        src = payload.get("filter_config") if isinstance(payload.get("filter_config"), dict) else payload
        fs_cfg = src.get("font_size_cfg") if isinstance(src.get("font_size_cfg"), dict) else {}
        if not fs_cfg and isinstance(src.get("unid_tier_rules"), dict):
            fs_cfg = src["unid_tier_rules"].get("_font_size_cfg") or {}
        strict_val = src.get("strictness")
        try:
            strict_int = int(strict_val) if strict_val is not None else None
        except Exception:
            strict_int = None
        custom_rules = src.get("custom_rules")
        return {
            "strictness": strict_int,
            "theme": str(src.get("theme") or "").strip()[:40],
            "font_preset": str(fs_cfg.get("preset") or src.get("font_preset") or "standard").strip()[:24],
            "server_lang": str(src.get("server_lang") or "").strip()[:20],
            "custom_rule_count": len(custom_rules) if isinstance(custom_rules, list) else 0,
        }

    if category == "patch_config":
        src = payload.get("price_patch_options") if isinstance(payload.get("price_patch_options"), dict) else payload
        pcc = src.get("price_currency_cfg") if isinstance(src.get("price_currency_cfg"), dict) else {}
        cr = src.get("custom_rules") if isinstance(src.get("custom_rules"), dict) else {}
        has_custom = bool(
            (cr.get("map_overrides") and len(cr.get("map_overrides") or {}) > 0)
            or (cr.get("gear_highlights") and len(cr.get("gear_highlights") or []) > 0)
            or (cr.get("expedition_overrides") and len(cr.get("expedition_overrides") or {}) > 0)
            or (cr.get("custom_keywords") and len(cr.get("custom_keywords") or []) > 0)
            or (str(cr.get("build_preset") or "default").strip() not in ("", "default"))
        )
        return {
            "currency_preset": str(pcc.get("preset") or src.get("currency_preset") or "dce").strip()[:24],
            "has_custom_rules": has_custom,
            "icon_style": str(src.get("icon_style") or "").strip()[:32],
            "csd_mode": str(src.get("csd_mode") or "").strip()[:24],
        }

    if category == "waystone_regex":
        presets = payload.get("presets")
        if isinstance(presets, list):
            preset_count = len(presets)
        elif isinstance(presets, dict):
            preset_count = len(presets)
        else:
            avoid_ids = payload.get("avoid_ids") if isinstance(payload.get("avoid_ids"), list) else []
            want_ids = payload.get("want_ids") if isinstance(payload.get("want_ids"), list) else []
            gear_ids = payload.get("gear_ids") if isinstance(payload.get("gear_ids"), list) else []
            preset_count = len(avoid_ids) + len(want_ids) + len(gear_ids) or (1 if str(payload.get("regex") or "").strip() else 0)
        return {
            "preset_count": preset_count,
            "lang": str(payload.get("lang") or payload.get("server_lang") or "").strip()[:20],
            "regex_len": len(str(payload.get("regex") or "").strip()),
        }

    if category == "build":
        return {
            "class_name": str(payload.get("class_name") or payload.get("pob_class") or "").strip()[:48],
            "ascendancy_name": str(payload.get("ascendancy_name") or "").strip()[:48],
            "main_skill": str(payload.get("main_skill") or payload.get("pob_skill") or "").strip()[:64],
            "has_pob": bool(str(payload.get("pob_code") or "").strip()),
        }

    if category == "damage_formula":
        buckets = payload.get("buckets")
        return {
            "skill_name": str(payload.get("skill_name") or "").strip()[:64],
            "damage_type": str(payload.get("damage_type") or "").strip()[:48],
            "bucket_count": len(buckets) if isinstance(buckets, list) else 0,
        }

    return {}


def _generate_share_code(db: Session) -> str:
    for _ in range(12):
        code = "P2L-" + "".join(secrets.choice(_SHARE_CODE_ALPHABET) for _ in range(6))
        exists = db.scalar(select(CommunityShare.id).where(CommunityShare.share_code == code))
        if exists is None:
            return code
    return "P2L-" + "".join(secrets.choice(_SHARE_CODE_ALPHABET) for _ in range(8))


def _find_share(db: Session, share_ref: str) -> CommunityShare | None:
    ref = (share_ref or "").strip()
    if not ref:
        return None
    if ref.isdigit():
        row = db.get(CommunityShare, int(ref))
        if row is not None:
            return row
    ref_up = ref.upper()
    row = db.scalar(select(CommunityShare).where(func.upper(CommunityShare.share_code) == ref_up))
    if row is not None:
        return row
    if not ref_up.startswith("P2L-") and len(ref_up) in (6, 8) and ref_up.isalnum():
        return db.scalar(select(CommunityShare).where(func.upper(CommunityShare.share_code) == f"P2L-{ref_up}"))
    return None


def _batch_enrich_shares(
    db: Session,
    shares: list[CommunityShare],
    current_user: User | None,
) -> tuple[dict[int, str], set[int], set[int]]:
    if not shares:
        return {}, set(), set()
    share_ids = [s.id for s in shares]
    author_ids = list({s.user_id for s in shares if s.user_id is not None})

    author_badges: dict[int, str] = {}
    if author_ids:
        for uid, eq_badge in db.execute(
            select(User.id, User.equipped_badge).where(User.id.in_(author_ids))
        ).all():
            author_badges[int(uid)] = (eq_badge or "").strip()

    liked_ids: set[int] = set()
    reported_ids: set[int] = set()
    if current_user is not None:
        liked_ids = set(
            db.scalars(
                select(CommunityShareLike.share_id).where(
                    CommunityShareLike.user_id == current_user.id,
                    CommunityShareLike.share_id.in_(share_ids),
                )
            ).all()
        )
        reported_ids = set(
            db.scalars(
                select(CommunityShareReport.share_id).where(
                    CommunityShareReport.user_id == current_user.id,
                    CommunityShareReport.share_id.in_(share_ids),
                )
            ).all()
        )

    return author_badges, liked_ids, reported_ids


def _serialize_report(r: CommunityShareReport) -> dict[str, Any]:
    return {
        "id": r.id,
        "share_id": r.share_id,
        "user_id": r.user_id,
        "reporter_name": r.reporter_name,
        "reason_code": r.reason_code,
        "reason_label": VALID_REPORT_REASONS.get(r.reason_code, r.reason_code),
        "detail": r.detail,
        "status": r.status,
        "created_at": _iso_utc(r.created_at),
    }


def _serialize_share(
    s: CommunityShare,
    *,
    current_user: User | None,
    author_badges: dict[int, str],
    liked_ids: set[int],
    reported_ids: set[int],
    include_payload: bool = False,
    include_admin_fields: bool = False,
    open_reports_preview: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    badge = author_badges.get(s.user_id, "") if s.user_id is not None else ""
    is_owner = bool(current_user is not None and s.user_id is not None and s.user_id == current_user.id)
    is_admin = bool(current_user is not None and current_user.role == "admin")
    out: dict[str, Any] = {
        "id": s.id,
        "share_code": s.share_code,
        "user_id": s.user_id,
        "author_name": s.author_name,
        "author_badge": badge,
        "author_badge_label": badge_label(badge),
        "author_badge_icon": badge_icon(badge),
        "category": s.category,
        "category_label": VALID_CATEGORIES.get(s.category, s.category),
        "realm": s.realm,
        "game_version": s.game_version,
        "title": s.title,
        "summary": s.summary,
        "tags": _safe_json_list(s.tags_json),
        "meta": _safe_json_dict(s.meta_json),
        "likes_count": int(s.likes_count or 0),
        "imports_count": int(s.imports_count or 0),
        "views_count": int(s.views_count or 0),
        "report_count": int(s.report_count or 0),
        "status": s.status,
        "is_pinned": bool(s.is_pinned),
        "is_featured": bool(s.is_featured),
        "takedown_reason": s.takedown_reason if (include_admin_fields or is_admin or is_owner) else "",
        "liked_by_me": s.id in liked_ids,
        "reported_by_me": s.id in reported_ids,
        "is_owner": is_owner,
        "created_at": _iso_utc(s.created_at),
        "updated_at": _iso_utc(s.updated_at),
    }
    if include_payload:
        out["payload"] = _safe_json_dict(s.payload_json)
    if include_admin_fields:
        out["moderated_by"] = s.moderated_by
        out["moderated_at"] = _iso_utc(s.moderated_at)
        out["client_ip"] = s.client_ip or ""
        out["open_reports_preview"] = open_reports_preview if open_reports_preview is not None else []
    return out


def _disclaimer_dict() -> dict[str, str]:
    return {
        "title": COMMUNITY_DISCLAIMER_TITLE,
        "text": COMMUNITY_DISCLAIMER_TEXT,
    }


def _categories_list() -> list[dict[str, str]]:
    return [{"id": k, "label": v} for k, v in VALID_CATEGORIES.items()]


# ---------------------------------------------------------------------------
# 请求体 Schema
# ---------------------------------------------------------------------------
class CreateCommunityShareReq(BaseModel):
    category: str = Field(..., min_length=2, max_length=24)
    realm: str = Field(default="cn", max_length=16)
    game_version: str = Field(default="1.0", max_length=24)
    title: str = Field(..., min_length=2, max_length=120)
    summary: str = Field(default="", max_length=600)
    tags: list[str] = Field(default_factory=list)
    payload: dict[str, Any]
    acknowledged_disclaimer: bool = False


class ReportCommunityShareReq(BaseModel):
    reason_code: str = Field(default="other", max_length=32)
    detail: str = Field(default="", max_length=500)


class ModerateCommunityShareReq(BaseModel):
    action: str = Field(..., min_length=2, max_length=32)
    reason: str = Field(default="", max_length=400)


# ---------------------------------------------------------------------------
# 公开 & 玩家端 API (/api/community)
# ---------------------------------------------------------------------------
@router.get("/shares")
def api_list_community_shares(
    category: str = "",
    realm: str = "",
    sort: str = "hot",
    q: str = "",
    mine: int = 0,
    page: int = 1,
    limit: int = 24,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    pg = max(1, int(page or 1))
    lim = max(1, min(60, int(limit or 24)))
    offset = (pg - 1) * lim

    filters = []
    if mine:
        if user is None:
            return {
                "ok": True,
                "items": [],
                "total": 0,
                "page": pg,
                "limit": lim,
                "disclaimer": _disclaimer_dict(),
                "categories": _categories_list(),
            }
        filters.append(CommunityShare.user_id == user.id)
    else:
        filters.append(CommunityShare.status != "taken_down")

    cat_clean = (category or "").strip()
    if cat_clean and cat_clean in VALID_CATEGORIES:
        filters.append(CommunityShare.category == cat_clean)

    realm_clean = (realm or "").strip().lower()
    if realm_clean in ("cn", "global"):
        filters.append(CommunityShare.realm.in_((realm_clean, "both")))
    elif realm_clean == "both":
        filters.append(CommunityShare.realm == "both")

    q_clean = (q or "").strip()
    if q_clean:
        like_pat = f"%{q_clean}%"
        filters.append(
            or_(
                CommunityShare.share_code.ilike(like_pat),
                CommunityShare.title.ilike(like_pat),
                CommunityShare.summary.ilike(like_pat),
                CommunityShare.author_name.ilike(like_pat),
                CommunityShare.tags_json.ilike(like_pat),
            )
        )

    total = int(db.scalar(select(func.count(CommunityShare.id)).where(*filters)) or 0)

    sort_key = (sort or "hot").strip().lower()
    if sort_key == "latest":
        order_cols = (
            desc(CommunityShare.is_pinned),
            desc(CommunityShare.created_at),
            desc(CommunityShare.id),
        )
    elif sort_key == "imports":
        order_cols = (
            desc(CommunityShare.is_pinned),
            desc(CommunityShare.imports_count),
            desc(CommunityShare.likes_count),
            desc(CommunityShare.id),
        )
    else:
        hot_score = CommunityShare.likes_count * 3 + CommunityShare.imports_count * 2
        order_cols = (
            desc(CommunityShare.is_pinned),
            desc(CommunityShare.is_featured),
            desc(hot_score),
            desc(CommunityShare.created_at),
            desc(CommunityShare.id),
        )

    rows = db.scalars(
        select(CommunityShare)
        .where(*filters)
        .order_by(*order_cols)
        .offset(offset)
        .limit(lim)
    ).all()

    author_badges, liked_ids, reported_ids = _batch_enrich_shares(db, list(rows), user)
    items = [
        _serialize_share(
            s,
            current_user=user,
            author_badges=author_badges,
            liked_ids=liked_ids,
            reported_ids=reported_ids,
            include_payload=False,
        )
        for s in rows
    ]

    return {
        "ok": True,
        "items": items,
        "total": total,
        "page": pg,
        "limit": lim,
        "disclaimer": _disclaimer_dict(),
        "categories": _categories_list(),
    }


@router.get("/shares/{share_code}")
def api_get_community_share(
    share_code: str,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_code)
    if share is None:
        raise HTTPException(status_code=404, detail="未找到对应的社区分享")

    is_owner = bool(user is not None and share.user_id is not None and share.user_id == user.id)
    is_admin = bool(user is not None and user.role == "admin")
    if share.status == "taken_down" and not (is_owner or is_admin):
        raise HTTPException(status_code=404, detail="该分享已被管理员下线或已撤回")

    db.execute(
        update(CommunityShare)
        .where(CommunityShare.id == share.id)
        .values(views_count=CommunityShare.views_count + 1)
    )
    db.commit()
    db.refresh(share)

    author_badges, liked_ids, reported_ids = _batch_enrich_shares(db, [share], user)
    return {
        "ok": True,
        "share": _serialize_share(
            share,
            current_user=user,
            author_badges=author_badges,
            liked_ids=liked_ids,
            reported_ids=reported_ids,
            include_payload=True,
        ),
        "disclaimer": _disclaimer_dict(),
    }


@router.post("/shares")
def api_create_community_share(
    req: CreateCommunityShareReq,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not req.acknowledged_disclaimer:
        raise HTTPException(status_code=400, detail="发布前请先阅读并勾选同意社区共建小贴士")

    cat = (req.category or "").strip()
    if cat not in VALID_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"不支持的分享分类：{cat}")

    realm = (req.realm or "cn").strip().lower()
    if realm not in VALID_REALMS:
        raise HTTPException(status_code=400, detail="区服参数仅支持 cn / global / both")

    title = (req.title or "").strip()
    if len(title) < 2 or len(title) > 120:
        raise HTTPException(status_code=400, detail="标题长度需在 2–120 个字符之间")

    summary = (req.summary or "").strip()
    if len(summary) > 600:
        raise HTTPException(status_code=400, detail="简介长度不能超过 600 个字符")

    game_version = (req.game_version or "1.0").strip()[:24] or "1.0"

    if not isinstance(req.payload, dict):
        raise HTTPException(status_code=400, detail="分享载荷必须为有效 JSON 对象")

    if user.role != "admin":
        since = utcnow() - timedelta(hours=24)
        recent_cnt = int(
            db.scalar(
                select(func.count(CommunityShare.id)).where(
                    CommunityShare.user_id == user.id,
                    CommunityShare.created_at >= since,
                )
            )
            or 0
        )
        if recent_cnt >= SHARE_DAILY_LIMIT:
            raise HTTPException(
                status_code=429,
                detail=f"24 小时内最多发布 {SHARE_DAILY_LIMIT} 份社区分享，请稍后再试",
            )

    clean_payload = _strip_sensitive(req.payload)
    if not isinstance(clean_payload, dict):
        clean_payload = {}
    payload_str = json.dumps(clean_payload, ensure_ascii=False)
    if len(payload_str) > MAX_PAYLOAD_CHARS:
        raise HTTPException(
            status_code=413,
            detail=f"分享数据体积超过上限（{MAX_PAYLOAD_CHARS:,} 字符），请精简后再发布",
        )

    clean_tags: list[str] = []
    for t in (req.tags or []):
        ts = str(t or "").strip()[:24]
        if ts and ts not in clean_tags:
            clean_tags.append(ts)
        if len(clean_tags) >= 8:
            break

    meta_obj = _compute_meta(cat, clean_payload)
    share_code = _generate_share_code(db)

    share = CommunityShare(
        share_code=share_code,
        user_id=user.id,
        author_name=user.username,
        category=cat,
        realm=realm,
        game_version=game_version,
        title=title,
        summary=summary,
        tags_json=json.dumps(clean_tags, ensure_ascii=False),
        payload_json=payload_str,
        meta_json=json.dumps(meta_obj, ensure_ascii=False),
        client_ip=get_client_ip(request)[:64],
    )
    db.add(share)
    db.commit()
    db.refresh(share)

    author_badges = {user.id: (user.equipped_badge or "").strip()}
    return {
        "ok": True,
        "share": _serialize_share(
            share,
            current_user=user,
            author_badges=author_badges,
            liked_ids=set(),
            reported_ids=set(),
            include_payload=True,
        ),
        "message": f"分享已发布到社区广场！分享码：{share.share_code}",
    }


@router.delete("/shares/{share_code}")
def api_delete_community_share(
    share_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_code)
    if share is None:
        raise HTTPException(status_code=404, detail="未找到对应的社区分享")

    is_owner = share.user_id is not None and share.user_id == user.id
    if not (is_owner or user.role == "admin"):
        raise HTTPException(status_code=403, detail="仅作者本人或管理员可以删除该分享")

    sid = share.id
    scode = share.share_code
    db.execute(delete(CommunityShareLike).where(CommunityShareLike.share_id == sid))
    db.execute(delete(CommunityShareReport).where(CommunityShareReport.share_id == sid))
    db.delete(share)
    db.commit()
    return {"ok": True, "deleted_id": sid, "deleted_code": scode}


@router.post("/shares/{share_code}/like")
def api_toggle_community_share_like(
    share_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_code)
    if share is None or (share.status == "taken_down" and user.role != "admin"):
        raise HTTPException(status_code=404, detail="未找到对应的社区分享")

    existing = db.scalar(
        select(CommunityShareLike).where(
            CommunityShareLike.share_id == share.id,
            CommunityShareLike.user_id == user.id,
        )
    )
    if existing is not None:
        db.delete(existing)
        db.flush()
        liked = False
    else:
        try:
            db.add(CommunityShareLike(share_id=share.id, user_id=user.id))
            db.flush()
            liked = True
        except IntegrityError:
            db.rollback()
            share = _find_share(db, share_code)
            if share is None:
                raise HTTPException(status_code=404, detail="未找到对应的社区分享")
            liked = True

    cnt = int(
        db.scalar(
            select(func.count(CommunityShareLike.id)).where(CommunityShareLike.share_id == share.id)
        )
        or 0
    )
    share.likes_count = cnt
    db.commit()
    return {
        "ok": True,
        "share_code": share.share_code,
        "liked": liked,
        "likes_count": cnt,
    }


@router.post("/shares/{share_code}/import")
def api_import_community_share(
    share_code: str,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_code)
    if share is None or share.status == "taken_down":
        raise HTTPException(status_code=404, detail="该分享已被管理员下线或已撤回")

    db.execute(
        update(CommunityShare)
        .where(CommunityShare.id == share.id)
        .values(imports_count=CommunityShare.imports_count + 1)
    )
    db.commit()
    db.refresh(share)

    author_badges, liked_ids, reported_ids = _batch_enrich_shares(db, [share], user)
    return {
        "ok": True,
        "imports_count": int(share.imports_count or 0),
        "share": _serialize_share(
            share,
            current_user=user,
            author_badges=author_badges,
            liked_ids=liked_ids,
            reported_ids=reported_ids,
            include_payload=True,
        ),
    }


@router.post("/shares/{share_code}/report")
def api_report_community_share(
    share_code: str,
    req: ReportCommunityShareReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_code)
    if share is None or share.status == "taken_down":
        raise HTTPException(status_code=404, detail="未找到对应的社区分享")

    if share.user_id is not None and share.user_id == user.id:
        raise HTTPException(status_code=400, detail="不能反馈自己发布的分享，如需调整请直接删除后重新发布")

    reason = (req.reason_code or "other").strip()
    if reason not in VALID_REPORT_REASONS:
        raise HTTPException(status_code=400, detail=f"不支持的反馈原因类型：{reason}")

    detail = (req.detail or "").strip()[:500]

    existing = db.scalar(
        select(CommunityShareReport.id).where(
            CommunityShareReport.share_id == share.id,
            CommunityShareReport.user_id == user.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="你已反馈过该分享，管理员正在核查中")

    try:
        db.add(
            CommunityShareReport(
                share_id=share.id,
                user_id=user.id,
                reporter_name=user.username,
                reason_code=reason,
                detail=detail,
                status="open",
            )
        )
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="你已反馈过该分享，管理员正在核查中")

    open_cnt = int(
        db.scalar(
            select(func.count(CommunityShareReport.id)).where(
                CommunityShareReport.share_id == share.id,
                CommunityShareReport.status == "open",
            )
        )
        or 0
    )
    share.report_count = open_cnt
    if share.report_count >= AUTO_WARNING_REPORT_THRESHOLD and share.status == "active":
        share.status = "warning"
    db.commit()
    db.refresh(share)

    return {
        "ok": True,
        "report_count": int(share.report_count or 0),
        "status": share.status,
        "message": "感谢你的纠错反馈！我们会尽快核实处理，共同维护社区质量。",
    }


# ---------------------------------------------------------------------------
# 站长审核治理 API (/api/admin/community)
# ---------------------------------------------------------------------------
@admin_router.get("/shares")
def api_admin_list_community_shares(
    status: str = "all",
    category: str = "",
    q: str = "",
    page: int = 1,
    limit: int = 80,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    status_rows = db.execute(
        select(CommunityShare.status, func.count(CommunityShare.id)).group_by(CommunityShare.status)
    ).all()
    st_counts = {str(st): int(cnt or 0) for st, cnt in status_rows}
    pending_reports = int(
        db.scalar(
            select(func.count(CommunityShareReport.id)).where(CommunityShareReport.status == "open")
        )
        or 0
    )
    stats = {
        "total": sum(st_counts.values()),
        "active": st_counts.get("active", 0),
        "warning": st_counts.get("warning", 0),
        "taken_down": st_counts.get("taken_down", 0),
        "pending_reports": pending_reports,
    }

    filters = []
    st_filter = (status or "all").strip().lower()
    if st_filter == "reported":
        filters.append(CommunityShare.report_count > 0)
    elif st_filter in ("active", "warning", "taken_down"):
        filters.append(CommunityShare.status == st_filter)

    cat_clean = (category or "").strip()
    if cat_clean and cat_clean in VALID_CATEGORIES:
        filters.append(CommunityShare.category == cat_clean)

    q_clean = (q or "").strip()
    if q_clean:
        like_pat = f"%{q_clean}%"
        filters.append(
            or_(
                CommunityShare.share_code.ilike(like_pat),
                CommunityShare.title.ilike(like_pat),
                CommunityShare.summary.ilike(like_pat),
                CommunityShare.author_name.ilike(like_pat),
            )
        )

    pg = max(1, int(page or 1))
    lim = max(1, min(200, int(limit or 80)))
    offset = (pg - 1) * lim

    rows = db.scalars(
        select(CommunityShare)
        .where(*filters)
        .order_by(
            desc(CommunityShare.report_count),
            desc(CommunityShare.created_at),
            desc(CommunityShare.id),
        )
        .offset(offset)
        .limit(lim)
    ).all()

    share_list = list(rows)
    author_badges, liked_ids, reported_ids = _batch_enrich_shares(db, share_list, admin)

    # 批量加载每个分享最新 3 条未处理反馈摘要（零 N+1）
    preview_map: dict[int, list[dict[str, Any]]] = {}
    share_ids = [s.id for s in share_list]
    if share_ids:
        rep_rows = db.scalars(
            select(CommunityShareReport)
            .where(
                CommunityShareReport.share_id.in_(share_ids),
                CommunityShareReport.status == "open",
            )
            .order_by(desc(CommunityShareReport.created_at), desc(CommunityShareReport.id))
        ).all()
        for r in rep_rows:
            bucket = preview_map.setdefault(r.share_id, [])
            if len(bucket) < 3:
                bucket.append(_serialize_report(r))

    items = [
        _serialize_share(
            s,
            current_user=admin,
            author_badges=author_badges,
            liked_ids=liked_ids,
            reported_ids=reported_ids,
            include_payload=False,
            include_admin_fields=True,
            open_reports_preview=preview_map.get(s.id, []),
        )
        for s in share_list
    ]

    return {
        "ok": True,
        "items": items,
        "stats": stats,
        "categories": _categories_list(),
        "report_reasons": [{"id": k, "label": v} for k, v in VALID_REPORT_REASONS.items()],
    }


@admin_router.get("/shares/{share_id}/reports")
def api_admin_get_share_reports(
    share_id: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_id)
    if share is None:
        raise HTTPException(status_code=404, detail="未找到对应的社区分享")

    rows = db.scalars(
        select(CommunityShareReport)
        .where(CommunityShareReport.share_id == share.id)
        .order_by(desc(CommunityShareReport.created_at), desc(CommunityShareReport.id))
    ).all()
    return {
        "ok": True,
        "share_id": share.id,
        "share_code": share.share_code,
        "title": share.title,
        "status": share.status,
        "takedown_reason": share.takedown_reason,
        "reports": [_serialize_report(r) for r in rows],
    }


@admin_router.post("/shares/{share_id}/moderate")
def api_admin_moderate_share(
    share_id: str,
    req: ModerateCommunityShareReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    share = _find_share(db, share_id)
    if share is None:
        raise HTTPException(status_code=404, detail="未找到对应的社区分享")

    action = (req.action or "").strip().lower()
    valid_actions = {
        "takedown",
        "restore",
        "feature",
        "unfeature",
        "pin",
        "unpin",
        "dismiss_reports",
        "delete",
    }
    if action not in valid_actions:
        raise HTTPException(status_code=400, detail=f"不支持的审核操作：{action}")

    now = utcnow()
    if action == "delete":
        sid = share.id
        scode = share.share_code
        db.execute(delete(CommunityShareLike).where(CommunityShareLike.share_id == sid))
        db.execute(delete(CommunityShareReport).where(CommunityShareReport.share_id == sid))
        db.delete(share)
        db.commit()
        return {"ok": True, "action": "delete", "deleted_id": sid, "deleted_code": scode}

    if action == "takedown":
        reason_clean = (req.reason or "").strip()[:400] or DEFAULT_TAKEDOWN_REASON
        share.status = "taken_down"
        share.takedown_reason = reason_clean
        share.moderated_by = admin.id
        share.moderated_at = now
        db.execute(
            update(CommunityShareReport)
            .where(
                CommunityShareReport.share_id == share.id,
                CommunityShareReport.status == "open",
            )
            .values(status="resolved")
        )
        if share.user_id is not None:
            db.add(
                UserNotification(
                    user_id=share.user_id,
                    kind="community_moderation",
                    title=f"你分享的「{share.title[:40]}」已被暂时下架整理",
                    body=f"分享码 {share.share_code} 处理说明：{reason_clean}",
                    link=f"/#community:{share.share_code}",
                    wish_id=None,
                    ref_id=f"community:takedown:{share.id}:{int(now.timestamp())}",
                    meta_json=json.dumps(
                        {
                            "share_id": share.id,
                            "share_code": share.share_code,
                            "action": "takedown",
                            "reason": reason_clean,
                        },
                        ensure_ascii=False,
                    ),
                    is_read=False,
                    popup_shown=True,
                )
            )
    elif action == "restore":
        share.status = "active"
        share.takedown_reason = ""
        share.moderated_by = admin.id
        share.moderated_at = now
        share.report_count = 0
        db.execute(
            update(CommunityShareReport)
            .where(
                CommunityShareReport.share_id == share.id,
                CommunityShareReport.status == "open",
            )
            .values(status="dismissed")
        )
    elif action == "dismiss_reports":
        db.execute(
            update(CommunityShareReport)
            .where(
                CommunityShareReport.share_id == share.id,
                CommunityShareReport.status == "open",
            )
            .values(status="dismissed")
        )
        share.report_count = 0
        if share.status == "warning":
            share.status = "active"
        share.moderated_by = admin.id
        share.moderated_at = now
    elif action == "feature":
        share.is_featured = True
        share.moderated_by = admin.id
        share.moderated_at = now
    elif action == "unfeature":
        share.is_featured = False
        share.moderated_by = admin.id
        share.moderated_at = now
    elif action == "pin":
        share.is_pinned = True
        share.moderated_by = admin.id
        share.moderated_at = now
    elif action == "unpin":
        share.is_pinned = False
        share.moderated_by = admin.id
        share.moderated_at = now

    db.commit()
    db.refresh(share)

    author_badges, liked_ids, reported_ids = _batch_enrich_shares(db, [share], admin)
    return {
        "ok": True,
        "action": action,
        "share": _serialize_share(
            share,
            current_user=admin,
            author_badges=author_badges,
            liked_ids=liked_ids,
            reported_ids=reported_ids,
            include_payload=False,
            include_admin_fields=True,
        ),
    }
