"""玩家免费确定性工具接口（装备 Ctrl+C 解析、做装概率沙盘、技能 6 连校验）与公开 BD 分享广场。"""
from __future__ import annotations

import json
import secrets
import string

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from engine.build_planner import checked_links
from server.atlas import get_atlas_db
from server.auth import get_current_user
from server.database import get_db
from server.models import SharedBuild, User

router = APIRouter(tags=["tools-and-shares"])


# ---------------------------------------------------------------------------
# 免费确定性玩家小工具（0 Token，游客可用，直接导流 AI 深度构筑）
# ---------------------------------------------------------------------------
class ParseItemReq(BaseModel):
    raw_text: str = Field(..., min_length=2, max_length=12000)


class CalcProbReq(BaseModel):
    category: str
    target_keywords: list[str]
    affix_type: str = "前缀"
    item_level: int = 82
    source: str = "基础"
    existing_mod_families: list[str] | None = None


class ValidateLinksReq(BaseModel):
    main_skill: str
    support_gems: list[str] = Field(default_factory=list)


class IncrementalPathReq(BaseModel):
    allocated_ids: list[str] = Field(default_factory=list)
    targets: list[str]
    start_class: str = ""


@router.post("/api/tools/parse_item")
def api_parse_item(req: ParseItemReq):
    atlas = get_atlas_db()
    return atlas.parse_pasted_item(req.raw_text)


@router.post("/api/tools/calc_prob")
def api_calc_prob(req: CalcProbReq):
    atlas = get_atlas_db()
    return atlas.calc_mod_probability(
        category=req.category.strip(),
        target_keywords=[k.strip() for k in req.target_keywords if k and k.strip()],
        affix_type=(req.affix_type or "前缀").strip() or "前缀",
        item_level=req.item_level,
        source=(req.source or "基础").strip(),
        existing_families=req.existing_mod_families,
    )


@router.post("/api/tools/validate_links")
def api_validate_links(req: ValidateLinksReq):
    atlas = get_atlas_db()
    return checked_links(atlas, req.main_skill, req.support_gems)


@router.post("/api/tools/incremental_path")
def api_incremental_path(req: IncrementalPathReq):
    atlas = get_atlas_db()
    return atlas.shortest_passive_path_from_allocated(
        targets=req.targets,
        allocated_ids=req.allocated_ids,
        start_class=req.start_class,
    )


# ---------------------------------------------------------------------------
# 公开分享短链 /s/{share_id} 与社区 BD 广场
# ---------------------------------------------------------------------------
class CreateShareReq(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    question: str = Field(default="", max_length=8000)
    answer_md: str = Field(..., min_length=1, max_length=40000)
    class_name: str = Field(default="", max_length=64)
    ascendancy_name: str = Field(default="", max_length=64)
    build_hash: str = Field(default="", max_length=12000)
    tags: list[str] = Field(default_factory=list)
    guide: dict | None = None
    is_public: bool = False
    confirmed: bool = False


def _gen_share_id() -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(8))


def _plan_summary(stage: dict) -> dict:
    """只返回阶段末规划的数据，避免列表逐条拉取详卡并增加浏览次数。"""
    tree = stage.get("tree") or {}
    items = stage.get("items") or []
    steps = stage.get("steps") or []
    active = stage.get("step", 0)
    step = steps[active] if isinstance(active, int) and 0 <= active < len(steps) else {}
    return {
        "level": stage.get("level"),
        "item_count": len(items),
        "group_count": len(step.get("groups") or []),
        "weapon": next((it.get("base") for it in items if it.get("slot") == "主手"), ""),
        "passives": len(tree.get("passives") or []),
        "ascendancy": len(tree.get("ascendancy_passives") or []),
        "spirit": stage.get("spirit"),
        "attributes": stage.get("attributesLabel") or "",
    }


def _serialize_share(s: SharedBuild, include_body: bool = False) -> dict:
    try:
        tags = json.loads(s.tags_json or "[]")
        if not isinstance(tags, list):
            tags = []
    except Exception:
        tags = []
    guide_obj = None
    if getattr(s, "guide_json", ""):
        try:
            parsed_g = json.loads(s.guide_json)
            if isinstance(parsed_g, dict) and parsed_g.get("stages"):
                guide_obj = parsed_g
        except Exception:
            guide_obj = None

    out = {
        "share_id": s.share_id,
        "url": f"/s/{s.share_id}",
        "author_name": s.author_name,
        "title": s.title,
        "question": s.question[:200] if not include_body else s.question,
        "class_name": s.class_name,
        "ascendancy_name": s.ascendancy_name,
        "has_build_tree": bool(s.build_hash) or bool(guide_obj),
        "has_staged_guide": bool(guide_obj),
        "tags": tags,
        "views": s.views,
        "is_public": s.is_public,
        "created_at": s.created_at.isoformat() if s.created_at else "",
    }
    if guide_obj:
        stages = guide_obj.get("stages") or []
        last_s = stages[-1] if stages else {}
        out["stage_count"] = len(stages)
        out["verified_badge"] = guide_obj.get("verified_badge") or ""
        out["guide_summary"] = guide_obj.get("summary") or ""
        out["final_metrics"] = last_s.get("calc") or {}
        budgets = [(st.get("budget") or "").split("（")[0].strip() for st in (stages[0], last_s)]
        out["budget_range"] = " → ".join(budgets) if all(budgets) else ""
        if guide_obj.get("format") == "poe2lab-guide-1":
            out["plan_summary"] = _plan_summary(last_s)
    if include_body:
        out["answer_md"] = s.answer_md
        out["build_hash"] = s.build_hash
        if guide_obj:
            out["guide"] = guide_obj
    else:
        out["excerpt"] = (guide_obj.get("summary") if guide_obj else "") or (s.answer_md or "").replace("\n", " ")[:180]
    return out


@router.post("/api/shares")
def create_share(
    req: CreateShareReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not req.is_public or not req.confirmed:
        raise HTTPException(400, '请明确确认公开发布')
    sid = _gen_share_id()
    while db.execute(select(SharedBuild.id).where(SharedBuild.share_id == sid)).first():
        sid = _gen_share_id()
    clean_tags = [str(t).strip()[:24] for t in (req.tags or [])[:8] if str(t).strip()]
    item = SharedBuild(
        share_id=sid,
        user_id=user.id,
        author_name=user.username,
        title=req.title.strip()[:160],
        question=req.question.strip(),
        answer_md=req.answer_md.strip(),
        class_name=req.class_name.strip()[:64],
        ascendancy_name=req.ascendancy_name.strip()[:64],
        build_hash=req.build_hash.strip(),
        tags_json=json.dumps(clean_tags, ensure_ascii=False),
        guide_json=json.dumps(req.guide, ensure_ascii=False) if req.guide else "",
        is_public=bool(req.is_public),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"ok": True, "share": _serialize_share(item, include_body=True)}


@router.get("/api/shares")
def list_public_shares(q: str = "", sort: str = "latest", db: Session = Depends(get_db)):
    stmt = select(SharedBuild).where(SharedBuild.is_public.is_(True))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (SharedBuild.title.ilike(like))
            | (SharedBuild.question.ilike(like))
            | (SharedBuild.class_name.ilike(like))
            | (SharedBuild.ascendancy_name.ilike(like))
            | (SharedBuild.tags_json.ilike(like))
        )
    if sort == "views":
        stmt = stmt.order_by(desc(SharedBuild.views), desc(SharedBuild.id))
    else:
        stmt = stmt.order_by(desc(SharedBuild.id))
    rows = db.execute(stmt.limit(60)).scalars().all()
    return {"items": [_serialize_share(s, include_body=False) for s in rows]}


@router.get("/api/shares/{share_id}")
def get_share_detail(share_id: str, db: Session = Depends(get_db)):
    item = db.execute(select(SharedBuild).where(SharedBuild.share_id == share_id.strip())).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="该构筑分享不存在或已被删除")
    item.views += 1
    db.commit()
    return {"share": _serialize_share(item, include_body=True)}


@router.delete("/api/shares/{share_id}")
def delete_share(
    share_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.execute(select(SharedBuild).where(SharedBuild.share_id == share_id.strip())).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="分享不存在")
    if item.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="无权删除他人的分享")
    db.delete(item)
    db.commit()
    return {"ok": True}
