"""PoB2（Path of Building 2）分享码导入与导出路由。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from server.atlas import get_atlas_db
from server.pob2 import export_pob2_code, parse_pob2_build
from server.pob2_calc import calculate_pob2_build, compare_pob2_item

router = APIRouter(prefix="/api/pob", tags=["pob2"])


class PobImportReq(BaseModel):
    code: str = Field("", max_length=300000)
    code_or_url: str = Field("", max_length=300000)


class PobExportReq(BaseModel):
    class_name: str = ""
    ascendancy_name: str = ""
    passives: list[str] = Field(default_factory=list)
    asc_passives: list[str] = Field(default_factory=list)
    main_node_ids: list[str] = Field(default_factory=list)
    asc_node_ids: list[str] = Field(default_factory=list)
    level: int = 90


class PobCalcReq(BaseModel):
    class_name: str = ""
    ascendancy_name: str = ""
    level: int = Field(default=90, ge=1, le=100)
    main_node_ids: list[str] = Field(default_factory=list)
    asc_node_ids: list[str] = Field(default_factory=list)
    anoint_node_id: str = ""
    equipment: list[dict] = Field(default_factory=list)
    jewels: list[dict] = Field(default_factory=list)
    skills: list[dict] = Field(default_factory=list)
    selected_skill: str = ""
    extra_stat_lines: list[str] = Field(default_factory=list)
    combat_config: dict = Field(default_factory=dict)
    variant_choices: dict[str, str] = Field(default_factory=dict)


@router.post("/calculate")
def api_pob_calculate(req: PobCalcReq):
    """基于 PoE2 1.0.0 / PoB2 v0.25.0+ 真实公式，实时计算天赋盘 + 装备 + 珠宝 + 技能的完整攻防面板。"""
    return calculate_pob2_build(
        class_name=req.class_name,
        ascendancy_name=req.ascendancy_name,
        level=req.level,
        main_node_ids=req.main_node_ids,
        asc_node_ids=req.asc_node_ids,
        anoint_node_id=req.anoint_node_id,
        equipment=req.equipment,
        jewels=req.jewels,
        skills=req.skills,
        selected_skill=req.selected_skill,
        extra_stat_lines=req.extra_stat_lines,
        combat_config=req.combat_config,
        variant_choices=req.variant_choices,
    )


@router.post("/import")
def api_pob_import(req: PobImportReq):
    raw = (req.code_or_url or req.code or "").strip()
    if len(raw) < 4:
        raise HTTPException(status_code=400, detail="请输入有效的角色构筑分享码或分享链接")
    atlas = get_atlas_db()
    try:
        res = parse_pob2_build(atlas, raw)
        # 兼容前端/调用方常用字段别名
        res["class_start_id"] = res.get("start_id") or ""
        res["main_node_ids"] = res.get("passives") or []
        res["asc_node_ids"] = res.get("asc_passives") or []
        res["total_pob_nodes"] = int(res.get("matched_count") or 0) + int(res.get("unmatched_count") or 0)
        try:
            res["calculated"] = calculate_pob2_build(
                class_name=res.get("class_name") or "",
                ascendancy_name=res.get("ascendancy_name") or "",
                level=int(res.get("level") or 90),
                main_node_ids=res.get("passives") or [],
                asc_node_ids=res.get("asc_passives") or [],
                equipment=res.get("equipment") or [],
                jewels=res.get("jewels") or [],
                skills=res.get("skills") or [],
            )
        except Exception:
            res["calculated"] = None
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"拉取或解析角色构筑码失败：{e}")


@router.post("/export")
def api_pob_export(req: PobExportReq):
    main_nodes = req.main_node_ids or req.passives
    asc_nodes = req.asc_node_ids or req.asc_passives
    code = export_pob2_code(
        class_name=req.class_name,
        ascendancy_name=req.ascendancy_name,
        passives=main_nodes,
        asc_passives=asc_nodes,
        level=req.level,
    )
    return {"ok": True, "code": code, "node_count": len(main_nodes) + len(asc_nodes)}


class PobCompareItemReq(BaseModel):
    raw_item_text: str = Field(..., min_length=4, max_length=20000)
    slot_override: str = ""
    class_name: str = ""
    ascendancy_name: str = ""
    level: int = Field(default=90, ge=1, le=100)
    main_node_ids: list[str] = Field(default_factory=list)
    asc_node_ids: list[str] = Field(default_factory=list)
    anoint_node_id: str = ""
    equipment: list[dict] = Field(default_factory=list)
    jewels: list[dict] = Field(default_factory=list)
    skills: list[dict] = Field(default_factory=list)
    selected_skill: str = ""
    combat_config: dict = Field(default_factory=dict)
    realm: str = "intl"


@router.post("/compare_item")
def api_pob_compare_item(req: PobCompareItemReq):
    """Ctrl+C 游戏内装备一键对比当前 PoB2/天梯角色：秒算 DPS / EHP / 抗性 / 属性变化与官方 Trade2 搜同款链接。"""
    return compare_pob2_item(
        raw_item_text=req.raw_item_text,
        slot_override=req.slot_override,
        class_name=req.class_name,
        ascendancy_name=req.ascendancy_name,
        level=req.level,
        main_node_ids=req.main_node_ids,
        asc_node_ids=req.asc_node_ids,
        anoint_node_id=req.anoint_node_id,
        equipment=req.equipment,
        jewels=req.jewels,
        skills=req.skills,
        selected_skill=req.selected_skill,
        combat_config=req.combat_config,
        realm=req.realm,
    )
