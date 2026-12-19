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
from server.routers.wishlist_routes import BADGE_CATALOG, badge_icon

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


def _serialize_share(s: SharedBuild, include_body: bool = False, author_badge: str = "") -> dict:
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

    clean_badge = (author_badge or "").strip()
    out = {
        "share_id": s.share_id,
        "url": f"/s/{s.share_id}",
        "author_name": s.author_name,
        "author_badge": clean_badge,
        "author_badge_label": BADGE_CATALOG.get(clean_badge, ""),
        "author_badge_icon": badge_icon(clean_badge),
        "title": s.title,
        "question": s.question[:200] if not include_body else s.question,
        "class_name": s.class_name,
        "ascendancy_name": s.ascendancy_name,
        "has_build_tree": bool(s.build_hash) or bool(guide_obj),
        "has_staged_guide": bool(guide_obj),
        "tags": tags,
        "views": s.views,
        "likes": int(getattr(s, "likes", 0) or 0),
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
    raw_title = req.title.strip()
    raw_md = req.answer_md.strip()
    # 若分享标题仍是截断的原始提问（含反引号或以指令词开头），自动优先采用正文清晰一级标题
    if not raw_title or "`" in raw_title or raw_title.endswith("-") or raw_title.startswith(("请调", "请帮我", "请按", "请为我")):
        first_line = raw_md.splitlines()[0].strip() if raw_md else ""
        if first_line.startswith("# "):
            cand = first_line[2:].strip().strip("#").replace("`", "").replace("**", "").strip()
            if len(cand) >= 4:
                raw_title = cand
    item = SharedBuild(
        share_id=sid,
        user_id=user.id,
        author_name=user.username,
        title=raw_title[:160],
        question=req.question.strip(),
        answer_md=raw_md,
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
    return {"ok": True, "share": _serialize_share(item, include_body=True, author_badge=user.equipped_badge or "")}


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
    elif sort == "likes":
        stmt = stmt.order_by(desc(SharedBuild.likes), desc(SharedBuild.views), desc(SharedBuild.id))
    else:
        stmt = stmt.order_by(desc(SharedBuild.id))
    rows = db.execute(stmt.limit(60)).scalars().all()
    author_ids = list({s.user_id for s in rows if s.user_id is not None})
    badge_map: dict[int, str] = {}
    if author_ids:
        for uid, eq_b in db.execute(select(User.id, User.equipped_badge).where(User.id.in_(author_ids))).all():
            badge_map[int(uid)] = (eq_b or "").strip()
    return {"items": [_serialize_share(s, include_body=False, author_badge=badge_map.get(s.user_id, "")) for s in rows]}


@router.get("/api/shares/{share_id}")
def get_share_detail(share_id: str, db: Session = Depends(get_db)):
    item = db.execute(select(SharedBuild).where(SharedBuild.share_id == share_id.strip())).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="该构筑分享不存在或已被删除")
    item.views += 1
    db.commit()
    author_badge = (
        db.scalar(select(User.equipped_badge).where(User.id == item.user_id)) or ""
        if item.user_id is not None
        else ""
    )
    return {"share": _serialize_share(item, include_body=True, author_badge=author_badge)}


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


class LikeShareReq(BaseModel):
    delta: int = Field(default=1, ge=-1, le=1)


@router.post("/api/shares/{share_id}/like")
def like_share(
    share_id: str,
    req: LikeShareReq | None = None,
    db: Session = Depends(get_db),
):
    """社区构筑广场一键点赞/取消点赞（0-Token 轻互动）。"""
    item = db.execute(select(SharedBuild).where(SharedBuild.share_id == share_id.strip())).scalar_one_or_none()
    if not item or not item.is_public:
        raise HTTPException(status_code=404, detail="该构筑分享不存在")
    delta = 1 if req is None else (1 if req.delta >= 0 else -1)
    cur = int(getattr(item, "likes", 0) or 0)
    item.likes = max(0, cur + delta)
    db.commit()
    return {"ok": True, "share_id": item.share_id, "likes": item.likes}


class PublishBuildReq(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    class_name: str = Field(default="", max_length=64)
    ascendancy_name: str = Field(default="", max_length=64)
    main_skill: str = Field(default="", max_length=80)
    budget_tier: str = Field(default="平价成型 (5–20D)", max_length=64)
    pob_code: str = Field(default="", max_length=200000)
    summary: str = Field(default="", max_length=600)
    notes_md: str = Field(..., min_length=10, max_length=40000)
    tags: list[str] = Field(default_factory=list)


@router.post("/api/shares/publish_build")
def publish_community_build(
    req: PublishBuildReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """玩家直接投稿自己的 PoE2 1.0 构筑到社区构筑广场（支持自动解析 PoB2 码并附带实测面板）。"""
    from server.pob2 import parse_pob2_build
    from server.pob2_calc import calculate_pob2_build

    class_name = req.class_name.strip()[:64]
    asc_name = req.ascendancy_name.strip()[:64]
    main_skill = req.main_skill.strip()[:80]
    pob_code = req.pob_code.strip()
    build_hash = ""
    pob_summary_md = ""

    if pob_code:
        atlas = get_atlas_db()
        try:
            parsed = parse_pob2_build(atlas, pob_code)
            if not class_name and parsed.get("class_name"):
                class_name = str(parsed.get("class_name"))[:64]
            if not asc_name and parsed.get("ascendancy_name"):
                asc_name = str(parsed.get("ascendancy_name"))[:64]
            node_ids = parsed.get("passives") or []
            if node_ids:
                build_hash = ",".join(str(x) for x in node_ids[:400])
            calc = calculate_pob2_build(
                class_name=class_name or str(parsed.get("class_name") or ""),
                ascendancy_name=asc_name or str(parsed.get("ascendancy_name") or ""),
                level=int(parsed.get("level") or 90),
                main_node_ids=node_ids,
                asc_node_ids=parsed.get("asc_passives") or [],
                equipment=parsed.get("equipment") or [],
                jewels=parsed.get("jewels") or [],
                skills=parsed.get("skills") or [],
            )
            off = calc.get("offense") or {}
            df = calc.get("defense") or {}
            pob_summary_md = (
                f"\n> **PoB2 实测导入摘要**：Lv.{parsed.get('level') or 90} {asc_name or class_name}"
                f" · 天赋 {len(node_ids)} 点 · 生命 {int(df.get('life') or 0)} / 护盾 {int(df.get('energy_shield') or 0)}"
                f" · 抗性 {int(df.get('fire_res') or 0)}/{int(df.get('cold_res') or 0)}/{int(df.get('light_res') or 0)}/{int(df.get('chaos_res') or 0)}%"
                f" · 估算主技能 DPS {int(off.get('total_dps') or 0):,}\n\n"
            )
        except Exception:
            # PoB2 解析失败不阻塞投稿，保留原文说明
            pob_summary_md = "\n> 已附带构筑分享码（可在构筑沙盘手动导入）。\n\n"

    clean_tags = [str(t).strip()[:24] for t in (req.tags or [])[:6] if str(t).strip()]
    if "1.0 玩家投稿" not in clean_tags:
        clean_tags.insert(0, "1.0 玩家投稿")
    if main_skill and main_skill not in clean_tags and len(clean_tags) < 8:
        clean_tags.append(main_skill[:24])
    if req.budget_tier.strip() and len(clean_tags) < 8:
        clean_tags.append(req.budget_tier.strip()[:24])

    header_lines = []
    if req.summary.strip():
        header_lines.append(f"**构筑亮点**：{req.summary.strip()}")
    meta_parts = []
    if asc_name or class_name:
        meta_parts.append(f"职业/升华：{asc_name or class_name}")
    if main_skill:
        meta_parts.append(f"核心技能：{main_skill}")
    if req.budget_tier.strip():
        meta_parts.append(f"参考造价：{req.budget_tier.strip()}")
    if meta_parts:
        header_lines.append(" · ".join(meta_parts))

    full_md = ("\n\n".join(header_lines) + "\n" if header_lines else "") + pob_summary_md + req.notes_md.strip()
    if pob_code and len(pob_code) <= 12000:
        full_md += f"\n\n### PoB2 构筑分享码\n```text\n{pob_code}\n```\n"

    sid = _gen_share_id()
    while db.execute(select(SharedBuild.id).where(SharedBuild.share_id == sid)).first():
        sid = _gen_share_id()

    item = SharedBuild(
        share_id=sid,
        user_id=user.id,
        author_name=user.username,
        title=req.title.strip()[:160],
        question=req.summary.strip()[:500] or f"玩家投稿 · {asc_name or class_name} · {main_skill}",
        answer_md=full_md[:40000],
        class_name=class_name,
        ascendancy_name=asc_name,
        build_hash=build_hash,
        tags_json=json.dumps(clean_tags[:8], ensure_ascii=False),
        guide_json="",
        is_public=True,
        likes=1,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"ok": True, "share": _serialize_share(item, include_body=True, author_badge=user.equipped_badge or "")}
