"""流放实验室桌面端 v1.5.1 · 云端同步、悬浮窗 AI 问做装、全服搬砖时薪榜、视觉配额与在线战报短链路由。"""
from __future__ import annotations

import json
import secrets
import string
import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from engine.agent import call_chat_api
from server.ai_budget import (
    day_start,
    get_guest_daily_quota,
    get_user_daily_quota,
    next_day_start_cst,
    reserve,
    reserve_guest,
)
from server.atlas import get_atlas_db
from server.auth import get_client_ip, get_current_user, get_optional_user
from server.billing import (
    GUEST_DAILY_VISION_LIMIT,
    MEMBER_DAILY_VISION_LIMIT,
    concurrency_guard,
    guest_concurrency_guard,
    micro_to_cny,
    precheck_user_balance,
    settle_chat_usage,
)
from server.database import get_db
from server.model_display import mask_public_model_label
from server.models import (
    Conversation,
    FarmingStrategyReport,
    GuestUsageLog,
    LLMModel,
    Message,
    SharedBuild,
    UsageLog,
    User,
    UserCloudVault,
    utcnow,
)
from server.poe_ninja import load_poe_ninja_cache
from server.request_context import scoped_request_context
from server.scope_guard import POE2_SCOPE_SYSTEM_GUARD

router = APIRouter(prefix="/api/desktop", tags=["desktop-sync"])

_SENSITIVE_KEYS = {
    "poesessid",
    "cn_poesessid",
    "global_poesessid",
    "auth_token",
    "password",
    "api_key",
    "cookie",
}


def _strip_sensitive(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            str(k): _strip_sensitive(v)
            for k, v in obj.items()
            if str(k).strip().lower() not in _SENSITIVE_KEYS
        }
    if isinstance(obj, list):
        return [_strip_sensitive(x) for x in obj[:200]]
    return obj


def _safe_loads(raw: str | None, default: Any) -> Any:
    try:
        v = json.loads(raw or "")
        return v if type(v) is type(default) else default
    except Exception:
        return default


def _resolve_model(db: Session, slug: str = "") -> LLMModel | None:
    if slug:
        m = db.scalar(select(LLMModel).where(LLMModel.slug == slug, LLMModel.enabled.is_(True)))
        if m and (m.api_key or "").strip():
            return m
    m = db.scalar(select(LLMModel).where(LLMModel.is_default.is_(True), LLMModel.enabled.is_(True)))
    if m and (m.api_key or "").strip():
        return m
    return db.scalar(select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order.asc(), LLMModel.id.asc()))


def get_vision_quota(db: Session, user: User | None, guest_ip: str) -> dict[str, Any]:
    """查询今日多模态视觉 AI 识图配额（游客 5 次/天，免费注册登录解锁 30 次/天 + 永不过期视觉加油包，不占构筑对话次数）。"""
    now = utcnow()
    start = day_start(now)
    if user is not None:
        used = int(
            db.scalar(
                select(func.count(UsageLog.id)).where(
                    UsageLog.user_id == user.id,
                    UsageLog.mode == "craft_ocr",
                    UsageLog.status == "ok",
                    UsageLog.created_at >= start,
                )
            )
            or 0
        )
        limit = MEMBER_DAILY_VISION_LIMIT
        remaining_today = max(0, limit - used)
        bonus_remaining = max(
            0,
            int(db.scalar(select(User.bonus_vision_quota).where(User.id == user.id)) or 0),
        )
        return {
            "is_guest": False,
            "used_today": used,
            "daily_limit": limit,
            "remaining_today": remaining_today,
            "bonus_remaining": bonus_remaining,
            "total_available": remaining_today + bonus_remaining,
            "member_limit": MEMBER_DAILY_VISION_LIMIT,
            "resets_at": next_day_start_cst(now).isoformat(),
        }
    key = (guest_ip or "unknown")[:64]
    used = int(
        db.scalar(
            select(func.count(GuestUsageLog.id)).where(
                GuestUsageLog.guest_key == key,
                GuestUsageLog.mode == "craft_ocr",
                GuestUsageLog.status == "ok",
                GuestUsageLog.created_at >= start,
            )
        )
        or 0
    )
    limit = GUEST_DAILY_VISION_LIMIT
    remaining_today = max(0, limit - used)
    return {
        "is_guest": True,
        "used_today": used,
        "daily_limit": limit,
        "remaining_today": remaining_today,
        "bonus_remaining": 0,
        "total_available": remaining_today,
        "member_limit": MEMBER_DAILY_VISION_LIMIT,
        "resets_at": next_day_start_cst(now).isoformat(),
    }


@router.get("/vision_quota")
def api_desktop_vision_quota(
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    return {"ok": True, "vision_quota": get_vision_quota(db, user, get_client_ip(request))}


# =========================================================================
# 1. 云端漫游保险库 (Web <-> Desktop 一键同步，绝不存 POESESSID)
# =========================================================================

def _vault_to_dict(v: UserCloudVault | None) -> dict[str, Any]:
    if v is None:
        return {
            "campaign": {},
            "stash_history": {},
            "farming_ledger": {},
            "price_alerts": [],
            "pob_profile": {},
            "filter_preset": {},
            "overlay_prefs": {},
            "updated_at": "",
        }
    return {
        "campaign": _safe_loads(v.campaign_json, {}),
        "stash_history": _safe_loads(v.stash_history_json, {}),
        "farming_ledger": _safe_loads(v.farming_ledger_json, {}),
        "price_alerts": _safe_loads(v.price_alerts_json, []),
        "pob_profile": _safe_loads(v.pob_profile_json, {}),
        "filter_preset": _safe_loads(v.filter_preset_json, {}),
        "overlay_prefs": _safe_loads(v.overlay_prefs_json, {}),
        "updated_at": v.updated_at.isoformat() if v.updated_at else "",
    }


class VaultUpdateReq(BaseModel):
    campaign: dict[str, Any] | None = None
    stash_history: dict[str, Any] | None = None
    farming_ledger: dict[str, Any] | None = None
    price_alerts: list[dict[str, Any]] | None = None
    pob_profile: dict[str, Any] | None = None
    filter_preset: dict[str, Any] | None = None
    overlay_prefs: dict[str, Any] | None = None


@router.get("/vault")
def api_get_cloud_vault(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    v = db.scalar(select(UserCloudVault).where(UserCloudVault.user_id == user.id))
    return {"ok": True, "username": user.username, "vault": _vault_to_dict(v)}


@router.put("/vault")
def api_put_cloud_vault(
    req: VaultUpdateReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    v = db.scalar(select(UserCloudVault).where(UserCloudVault.user_id == user.id))
    if v is None:
        v = UserCloudVault(user_id=user.id)
        db.add(v)

    def _dump_cap(val: Any, max_chars: int = 120_000) -> str:
        s = json.dumps(_strip_sensitive(val), ensure_ascii=False)
        if len(s) > max_chars:
            raise HTTPException(status_code=413, detail="单模块同步数据超过上限，请精简历史记录后重试")
        return s

    if req.campaign is not None:
        v.campaign_json = _dump_cap(req.campaign, 60_000)
    if req.stash_history is not None:
        v.stash_history_json = _dump_cap(req.stash_history, 120_000)
    if req.farming_ledger is not None:
        v.farming_ledger_json = _dump_cap(req.farming_ledger, 80_000)
    if req.price_alerts is not None:
        v.price_alerts_json = _dump_cap(req.price_alerts[:20], 20_000)
    if req.pob_profile is not None:
        v.pob_profile_json = _dump_cap(req.pob_profile, 60_000)
    if req.filter_preset is not None:
        v.filter_preset_json = _dump_cap(req.filter_preset, 80_000)
    if req.overlay_prefs is not None:
        v.overlay_prefs_json = _dump_cap(req.overlay_prefs, 30_000)

    v.updated_at = utcnow()
    db.commit()
    db.refresh(v)
    return {
        "ok": True,
        "username": user.username,
        "vault": _vault_to_dict(v),
        "message": "云端资产与配置已同步完成！",
    }


# =========================================================================
# 2. 悬浮窗内「一键 AI 问做装 / 值不值得买」（5 秒快答，登录后自动存入网页对话！）
# =========================================================================

class QuickCraftReq(BaseModel):
    raw_item_text: str = Field(..., min_length=6, max_length=12000)
    market_summary: str = Field(default="", max_length=1200)
    goal_hint: str = Field(default="", max_length=400)
    pob_class: str = Field(default="", max_length=64)
    pob_skill: str = Field(default="", max_length=64)
    realm: str = Field(default="global")
    model_slug: str = Field(default="")


@router.post("/quick_craft")
def api_desktop_quick_craft(
    req: QuickCraftReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """桌面悬浮窗内 5 秒极速 AI 做装诊断（不切浏览器直接给做装路线与止损线；登录享 20 次/天并自动存档到网页对话）。"""
    atlas = get_atlas_db()
    parsed = atlas.parse_pasted_item(req.raw_item_text)
    if parsed.get("error"):
        raise HTTPException(status_code=400, detail=parsed["error"])

    model_cfg = _resolve_model(db, req.model_slug)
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
        raise HTTPException(status_code=429, detail="您当前有一条 AI 请求正在执行，请稍候片刻")

    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="craft_advisor")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="craft_advisor")
    except Exception:
        guard.release(guard_key)
        raise

    try:
        snap = load_poe_ninja_cache(atlas, auto_refresh=False) or {}
    except Exception:
        snap = {}
    rates = snap.get("rates") or {}
    d2e = rates.get("divine_to_exalted") or 180
    realm_zh = "腾讯国服" if req.realm == "cn" else "国际服"

    pool = parsed.get("craft_pool_summary") or {}
    item_title = parsed.get("name") or parsed.get("base_name") or "装备"
    sys_prompt = (
        "你是《流放之路 2（PoE2 1.0）》桌面悬浮窗极速做装顾问。玩家正在游戏里打图或逛集市，"
        "需要**短小精悍、一眼看懂、零废话**的实战建议（总字数严格控制在 240–380 字以内，适合悬浮小窗阅读）。\n"
        "请严格按以下 4 行结构用简体中文输出：\n"
        "1. **【胚子定性】**：一句话判断这件装备当前价值定位（直接卖/自用过渡/值得继续做/直接分解）及前后缀空位。\n"
        "2. **【最优下一步】**：给 1–3 步具体 PoE2 1.0 做装动作（如精准崇高、亵渎锁骨、消减/右旋/左旋预兆、精华或瓦尔），标明预期赌什么词缀。\n"
        "3. **【止损与预算】**：明确给出继续做的参考通货预算和什么情况下立刻停手别上头。\n"
        "4. **【一句拍板】**：给玩家最果断的操作建议（例如“直接挂 1.2D 卖，买成品更划算”或“留空前缀，上强效崇高赌物理%”）。\n"
        + POE2_SCOPE_SYSTEM_GUARD
    )
    user_prompt = (
        f"当前区服：{realm_zh}（参考汇率 1D≈{d2e}E）\n"
        + (f"玩家流派：{req.pob_class} / {req.pob_skill}\n" if (req.pob_class or req.pob_skill) else "")
        + (f"查价实时行情：{req.market_summary}\n" if req.market_summary else "")
        + (f"玩家补充诉求：{req.goal_hint}\n" if req.goal_hint else "")
        + f"1.0 本地解析摘要：部位={pool.get('category') or '未知'}，物等={parsed.get('item_level') or '未知'}，"
        f"已占约 {pool.get('estimated_prefixes_used', '?')}前/{pool.get('estimated_suffixes_used', '?')}后，"
        f"剩余约 {pool.get('open_prefix_slots_est', '?')}前/{pool.get('open_suffix_slots_est', '?')}后。\n\n"
        f"装备原始文本：\n{req.raw_item_text[:3500]}"
    )

    request_id = uuid.uuid4().hex
    try:
        with scoped_request_context(usage_collector=budget):
            raw_json = call_chat_api(
                model_cfg.base_url,
                model_cfg.api_key,
                model_cfg.model_name,
                [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                tools=None,
                max_tokens=1800,
                temperature=0.2,
                timeout=45,
                stage="desktop_quick_craft",
            )
        reply = (((raw_json.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if not reply:
            raise HTTPException(status_code=502, detail="AI 暂未返回有效建议，请重试")

        usage_summary = budget.summary()
        conv_id = ""
        if user is not None:
            conv = Conversation(
                user_id=user.id,
                title=f"[悬浮窗] {item_title[:36]} 做装建议",
                mode="craft_advisor",
                model_slug=model_cfg.slug,
            )
            db.add(conv)
            db.flush()
            conv_id = conv.id
            db.add(Message(conversation_id=conv.id, role="user", content=f"【桌面端悬停装备做装诊断】\n{req.raw_item_text[:2500]}"))
            db.add(
                Message(
                    conversation_id=conv.id,
                    role="assistant",
                    content=reply,
                    model_slug=model_cfg.slug,
                    prompt_tokens=int(usage_summary.get("prompt_tokens") or 0),
                    cached_tokens=int(usage_summary.get("cached_tokens") or 0),
                    completion_tokens=int(usage_summary.get("completion_tokens") or 0),
                )
            )
            cost_micro, rem_micro = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=conv.id,
                model_cfg=model_cfg,
                mode="craft_advisor",
                usage_summary=usage_summary,
                budget=budget,
                status="ok",
            )
            quota_info = get_user_daily_quota(db, user.id)
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "balance_cny": round(micro_to_cny(rem_micro), 4),
                "quota": quota_info,
            }
        else:
            cost_micro, quota_info = budget.settle(db, mode="craft_advisor", usage_summary=usage_summary, status="ok")
            billing_out = {
                "model_name": mask_public_model_label(model_cfg.display_name),
                "cost_cny": round(micro_to_cny(cost_micro), 6),
                "quota": quota_info,
            }

        return {
            "ok": True,
            "item_title": item_title,
            "advice": reply,
            "conversation_id": conv_id,
            "billing": billing_out,
            "upgrade_tip": (
                ""
                if user is not None
                else f"游客今日剩余 {quota_info.get('remaining_today', 0)}/{quota_info.get('daily_limit', 3)} 次 · 免费登录立即解锁 20 次/天并自动同步到网页历史对话！"
            ),
        }
    except Exception as exc:
        db.rollback()
        err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
        budget.abort("craft_advisor", request_id, error_msg=err_txt)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"悬浮窗 AI 做装诊断失败：{exc}") from exc
    finally:
        guard.release(guard_key)


# =========================================================================
# 3. 全服 1.0 搬砖策略实测时薪榜（众包实测 + 基准，游客看 Top 2，登录解锁全榜）
# =========================================================================

_BASE_10_STRATEGIES: list[dict[str, Any]] = [
    {
        "strategy_id": "breach_juiced",
        "strategy_name": "T15 裂隙满油速刷（双裂隙石板 + 稀有度）",
        "cost_per_map_ex": 24.0,
        "avg_map_sec": 195,
        "div_per_hour": 6.4,
        "tier": "S",
        "setup_tip": "优先跑开阔地形（沙滩/草原），裂隙碑牌叠裂隙数量+怪物密度，稳定产出裂隙碎片与高价底材",
    },
    {
        "strategy_id": "ritual_omen",
        "strategy_name": "T15 仪式祭坛摸奖（赌消减/右旋预兆）",
        "cost_per_map_ex": 28.0,
        "avg_map_sec": 240,
        "div_per_hour": 5.8,
        "tier": "S",
        "setup_tip": "点满仪式重随降耗 + 额外延迟，专盯消减预兆/右旋结晶预兆/国王门票，中一次血赚",
    },
    {
        "strategy_id": "delirium_mirror",
        "strategy_name": "T15 迷雾涂油 + 精粹稳刷",
        "cost_per_map_ex": 32.0,
        "avg_map_sec": 215,
        "div_per_hour": 5.3,
        "tier": "A+",
        "setup_tip": "稳定产出各类精粹/涂油液与星团珠宝，收益方差小、极其稳健，适合清图快的 BD",
    },
    {
        "strategy_id": "expedition_logbook",
        "strategy_name": "先祖远征炸碑 + 日志速挖",
        "cost_per_map_ex": 18.0,
        "avg_map_sec": 230,
        "div_per_hour": 4.9,
        "tier": "A+",
        "setup_tip": "主炸工艺通货/日志数量词缀，单图投入低、新手与中配 BD 最友好",
    },
    {
        "strategy_id": "boss_rush",
        "strategy_name": "T15 塔楼 / 城堡速冲 Boss 门票流",
        "cost_per_map_ex": 14.0,
        "avg_map_sec": 125,
        "div_per_hour": 4.6,
        "tier": "A",
        "setup_tip": "高移速 BD 直奔 Boss 刷巅峰门票碎片与 T16 引路石，极度考验跑图速度",
    },
    {
        "strategy_id": "alch_go",
        "strategy_name": "点金白嫖 T15 速清（零碑牌低投入）",
        "cost_per_map_ex": 4.0,
        "avg_map_sec": 150,
        "div_per_hour": 3.2,
        "tier": "B+",
        "setup_tip": "刚进 T15 缺启动资金首选，几乎零亏损风险，顺便囤 T15 引路石与基础通货",
    },
]


class StrategyReportReq(BaseModel):
    realm: str = Field(default="global")
    strategy_id: str = Field(..., min_length=1, max_length=64)
    strategy_name: str = Field(..., min_length=1, max_length=120)
    maps_run: int = Field(..., ge=3, le=500)
    avg_map_sec: float = Field(..., ge=20, le=3600)
    cost_per_map_ex: float = Field(..., ge=0, le=2000)
    div_per_hour: float = Field(..., ge=-5, le=45)
    net_divine: float = Field(default=0.0, ge=-50, le=500)


@router.get("/strategy_board")
def api_desktop_strategy_board(
    realm: str = "global",
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    r = "cn" if realm == "cn" else "global"
    since = utcnow() - timedelta(days=14)
    rows = db.scalars(
        select(FarmingStrategyReport)
        .where(FarmingStrategyReport.realm == r, FarmingStrategyReport.created_at >= since)
        .order_by(desc(FarmingStrategyReport.created_at))
        .limit(400)
    ).all()

    agg: dict[str, dict[str, Any]] = {}
    for base in _BASE_10_STRATEGIES:
        agg[base["strategy_id"]] = {
            **base,
            "sample_count": 0,
            "total_maps": 0,
            "sum_dhr": 0.0,
            "sum_cost": 0.0,
            "sum_sec": 0.0,
            "source_tag": "1.0 社区基准",
        }

    for rep in rows:
        sid = rep.strategy_id
        if sid not in agg:
            agg[sid] = {
                "strategy_id": sid,
                "strategy_name": rep.strategy_name,
                "cost_per_map_ex": rep.cost_per_map_ex,
                "avg_map_sec": rep.avg_map_sec,
                "div_per_hour": rep.div_per_hour,
                "tier": "玩家自创",
                "setup_tip": "社区玩家匿名实测策略（样本持续累积中）",
                "sample_count": 0,
                "total_maps": 0,
                "sum_dhr": 0.0,
                "sum_cost": 0.0,
                "sum_sec": 0.0,
                "source_tag": "玩家实测",
            }
        b = agg[sid]
        b["sample_count"] += 1
        b["total_maps"] += int(rep.maps_run)
        b["sum_dhr"] += float(rep.div_per_hour) * int(rep.maps_run)
        b["sum_cost"] += float(rep.cost_per_map_ex) * int(rep.maps_run)
        b["sum_sec"] += float(rep.avg_map_sec) * int(rep.maps_run)

    items: list[dict[str, Any]] = []
    for b in agg.values():
        if b["total_maps"] > 0:
            # 玩家实测与社区基准平滑融合（样本越多权重越高）
            w_live = min(0.88, b["total_maps"] / (b["total_maps"] + 15.0))
            live_dhr = b["sum_dhr"] / b["total_maps"]
            live_cost = b["sum_cost"] / b["total_maps"]
            live_sec = b["sum_sec"] / b["total_maps"]
            dhr = round(b["div_per_hour"] * (1.0 - w_live) + live_dhr * w_live, 2)
            cost = round(b["cost_per_map_ex"] * (1.0 - w_live) + live_cost * w_live, 1)
            sec = int(round(b["avg_map_sec"] * (1.0 - w_live) + live_sec * w_live))
            src = f"实测 {b['sample_count']} 份 · {b['total_maps']} 图"
        else:
            dhr = round(float(b["div_per_hour"]), 2)
            cost = round(float(b["cost_per_map_ex"]), 1)
            sec = int(b["avg_map_sec"])
            src = b["source_tag"]
        items.append({
            "strategy_id": b["strategy_id"],
            "strategy_name": b["strategy_name"],
            "div_per_hour": dhr,
            "cost_per_map_ex": cost,
            "avg_map_sec": sec,
            "tier": b["tier"],
            "setup_tip": b["setup_tip"],
            "sample_count": b["sample_count"],
            "total_maps": b["total_maps"],
            "source_tag": src,
        })

    items.sort(key=lambda x: x["div_per_hour"], reverse=True)
    is_member = user is not None
    visible = items if is_member else items[:2]
    return {
        "ok": True,
        "realm": r,
        "authenticated": is_member,
        "total_strategies": len(items),
        "locked_count": 0 if is_member else max(0, len(items) - len(visible)),
        "strategies": visible,
    }


@router.post("/strategy_report")
def api_desktop_strategy_report(
    req: StrategyReportReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = "cn" if req.realm == "cn" else "global"
    rep = FarmingStrategyReport(
        user_id=user.id,
        realm=r,
        strategy_id=req.strategy_id.strip()[:64],
        strategy_name=req.strategy_name.strip()[:120],
        maps_run=int(req.maps_run),
        avg_map_sec=float(req.avg_map_sec),
        cost_per_map_ex=float(req.cost_per_map_ex),
        div_per_hour=round(float(req.div_per_hour), 2),
        net_divine=round(float(req.net_divine), 2),
    )
    db.add(rep)
    db.commit()
    return {
        "ok": True,
        "message": f"感谢贡献匿名实测样本（{req.strategy_name} · {req.maps_run}图 · {req.div_per_hour:.2f} D/h），全服时薪榜已刷新！",
    }


# =========================================================================
# 4. 战利品 / 刷图战报一键生成可点击在线分享短链 (/s/{share_id})
# =========================================================================

class DesktopShareCardReq(BaseModel):
    title: str = Field(..., min_length=2, max_length=140)
    kind: str = Field(default="item")  # item | farming | stash
    summary_md: str = Field(..., min_length=6, max_length=16000)
    tags: list[str] = Field(default_factory=list)


def _new_short_id() -> str:
    chars = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(chars) for _ in range(8))


@router.post("/share_card")
def api_desktop_share_card(
    req: DesktopShareCardReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sid = _new_short_id()
    for _ in range(5):
        if not db.scalar(select(SharedBuild.id).where(SharedBuild.share_id == sid)):
            break
        sid = _new_short_id()

    kind_map = {
        "item": "桌面悬浮助手 · 装备鉴宝卡",
        "farming": "桌面悬浮助手 · 1.0 刷图战报",
        "stash": "桌面悬浮助手 · 仓库净资产盘点",
    }
    sb = SharedBuild(
        share_id=sid,
        user_id=user.id,
        author_name=user.username,
        title=req.title.strip()[:140],
        question=kind_map.get(req.kind, "流放实验室桌面悬浮助手分享"),
        answer_md=req.summary_md.strip(),
        class_name="PoE2 1.0",
        ascendancy_name=kind_map.get(req.kind, ""),
        tags_json=json.dumps((req.tags or ["桌面悬浮助手", "1.0"])[:8], ensure_ascii=False),
        is_public=False,  # 仅持有短链的群友可访问，不污染构筑广场列表
    )
    db.add(sb)
    db.commit()
    return {
        "ok": True,
        "share_id": sid,
        "url": f"https://poe2lab.cc/s/{sid}",
        "message": "在线鉴宝/战报短链已生成并复制！",
    }
