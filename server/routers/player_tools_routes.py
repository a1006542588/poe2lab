"""流放实验室 · 玩家 0-Token 高频工具路由 (v7.0).

路由：
- POST /api/tools/appraise_item       单件鉴宝精评 + 海报数据
- POST /api/tools/batch_appraise      仓库批量鉴宝（「垃圾还是宝？」1–12 件）
- GET  /api/tools/trade_presets       Weighted Sum 预设与官方 Stat 清单
- POST /api/tools/weighted_trade      官方市集 Weighted Sum 双服一键搜漏链接
- POST /api/tools/anoint_lookup       957 涂油省钱反查（已有情感反推 + 目标属性最省钱平替）
- GET  /api/tools/farming_roi         1.0 异界打金策略 ROI（国际服 vs 腾讯国服实时利润对比）
- POST /api/tools/build_wizard        1.0 新手/回归 30 秒选流派向导
- POST /api/tools/death_checkup       暴毙一键体检诊室（3 步低成本改车单 + 市集搜漏）
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from server.atlas import get_atlas_db
from server.player_tools import (
    TRADE2_SLOT_OPTIONS,
    TRADE2_STATS,
    WEIGHTED_PRESETS,
    appraise_single_item,
    batch_appraise_items,
    build_weighted_trade_search,
    compute_farming_roi,
    lookup_anoints_with_prices,
    run_build_wizard,
    run_death_checkup,
)

router = APIRouter(prefix="/api/tools", tags=["player-tools"])


class AppraiseReq(BaseModel):
    raw_text: str = Field(..., min_length=4, max_length=60000)
    realm: str = "intl"


class AnointLookupReq(BaseModel):
    query: str = ""
    owned_emotions: list[str] = Field(default_factory=list)
    max_budget_ex: float = 0.0
    realm: str = "intl"
    only_anoint_only: bool = False
    limit: int = Field(default=40, ge=1, le=80)


class WizardReq(BaseModel):
    goal: str = "allround"
    playstyle: str = "any"
    budget: str = "starter"


@router.post("/appraise_item")
def api_appraise_item(req: AppraiseReq):
    atlas = get_atlas_db()
    return appraise_single_item(atlas, req.raw_text, realm=req.realm)


@router.post("/batch_appraise")
def api_batch_appraise(req: AppraiseReq):
    atlas = get_atlas_db()
    res = batch_appraise_items(atlas, req.raw_text, realm=req.realm)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "批量解析失败")
    return res


@router.get("/trade_presets")
def api_trade_presets():
    return {
        "ok": True,
        "slots": [{"key": k, **v} for k, v in TRADE2_SLOT_OPTIONS.items()],
        "stats": [{"key": k, **v} for k, v in TRADE2_STATS.items()],
        "presets": [{"key": k, **v} for k, v in WEIGHTED_PRESETS.items()],
    }


@router.post("/weighted_trade")
def api_weighted_trade(body: dict[str, Any]):
    atlas = get_atlas_db()
    return build_weighted_trade_search(atlas, body or {})


@router.post("/anoint_lookup")
def api_anoint_lookup(req: AnointLookupReq):
    atlas = get_atlas_db()
    return lookup_anoints_with_prices(
        atlas,
        query=req.query,
        owned_emotions=req.owned_emotions,
        max_budget_ex=req.max_budget_ex,
        realm=req.realm,
        only_anoint_only=req.only_anoint_only,
        limit=req.limit,
    )


@router.get("/farming_roi")
def api_farming_roi(maps_per_hour: float = Query(default=16.0, ge=4.0, le=40.0)):
    atlas = get_atlas_db()
    return compute_farming_roi(atlas, maps_per_hour=maps_per_hour)


@router.post("/build_wizard")
def api_build_wizard(req: WizardReq):
    return run_build_wizard(goal=req.goal, playstyle=req.playstyle, budget=req.budget)


@router.post("/death_checkup")
def api_death_checkup(body: dict[str, Any]):
    atlas = get_atlas_db()
    return run_death_checkup(atlas, body or {})
