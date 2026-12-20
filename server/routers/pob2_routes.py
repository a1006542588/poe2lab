"""PoB2（Path of Building 2）分享码导入/导出、实时攻防计算与自定义伤害乘区公式路由。"""
from __future__ import annotations

import json
import math
import re
import threading
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from server.ai_budget import get_user_daily_quota, reserve, reserve_guest
from server.atlas import get_atlas_db
from server.auth import get_client_ip, get_optional_user
from server.billing import (
    concurrency_guard,
    guest_concurrency_guard,
    micro_to_cny,
    precheck_user_balance,
    settle_chat_usage,
)
from server.database import get_db
from server.model_display import mask_public_model_label
from server.models import DamageFormula, LLMModel, User
from server.pob2 import export_pob2_code, parse_pob2_build
from server.pob2_calc import calculate_pob2_build, compare_pob2_item
from server.scope_guard import check_poe2_scope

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


# ===========================================================================
# 天赋构筑台 · 悬浮自定义伤害乘区公式计算器（预设 + 社区库 + AI 推断）
# ===========================================================================
VALID_BUCKET_MODES = ("inc_pool", "more_each", "factor_mul", "crit_bucket")
VALID_CRIT_ROLES = ("", "base_crit", "inc_crit", "crit_bonus", "flat_crit_mult")

BUILTIN_FORMULA_PRESETS: list[dict[str, Any]] = [
    {
        "preset_id": "fire_ignite",
        "title": "火焰风暴 · 点燃乘区公式",
        "skill_name": "火焰风暴",
        "damage_type": "火焰/点燃",
        "base_value": 100.0,
        "author_name": "流放实验室 1.0 预设",
        "is_preset": True,
        "notes": "PoE2 1.0 点燃由击中火焰伤害推导（无双重加成 Double Dipping）；击中加算增伤池与点燃幅度池分属独立乘区，1.0 法杖/长杖法术伤害前缀为独立总增(More)。",
        "buckets": [
            {
                "id": "b_fire_inc",
                "name": "加算增伤池 (火/元/法)",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_fi_1", "kind": "tree", "label": "火焰伤害", "stat_key": "增加#%火焰伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_fi_2", "kind": "tree", "label": "元素伤害", "stat_key": "增加#%元素伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_fi_3", "kind": "tree", "label": "法术伤害", "stat_key": "增加#%法术伤害", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_fire_more",
                "name": "1.0 法杖总增 & 辅助总增",
                "mode": "more_each",
                "enabled": True,
                "terms": [
                    {"id": "t_fm_1", "kind": "manual", "label": "法杖/长杖法术总增", "stat_key": "", "value": 40.0, "unit": "%", "enabled": True},
                    {"id": "t_fm_2", "kind": "manual", "label": "元素集中/辅助总增", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_ign_mag",
                "name": "点燃幅度乘区 (独立加算池)",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_ig_1", "kind": "tree", "label": "点燃幅度", "stat_key": "增加#%点燃幅度", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_ig_2", "kind": "tree", "label": "异常状态幅度", "stat_key": "增加#%你所施加之异常状态的幅度", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_ig_3", "kind": "manual", "label": "燃烧辅助幅度", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_ign_eff",
                "name": "点燃效率 & 曝露减抗",
                "mode": "factor_mul",
                "enabled": True,
                "terms": [
                    {"id": "t_ie_1", "kind": "manual", "label": "点燃效率倍率", "stat_key": "", "value": 1.5, "unit": "×", "enabled": True},
                    {"id": "t_ie_2", "kind": "manual", "label": "元素曝露/减抗倍率", "stat_key": "", "value": 1.3, "unit": "×", "enabled": False},
                ],
            },
        ],
    },
    {
        "preset_id": "ele_hit_crit",
        "title": "电球 / 彗星 · 元素直击暴击公式",
        "skill_name": "电球",
        "damage_type": "元素直击/暴击",
        "base_value": 100.0,
        "author_name": "流放实验室 1.0 预设",
        "is_preset": True,
        "notes": "PoE2 基础暴击伤害加成为 +100%（200% 暴伤），天赋「增加#%暴击伤害加成」按比例缩放该 +100% 基础加成；暴击期望 = 1 + 暴率 × (暴伤倍率 - 1)。",
        "buckets": [
            {
                "id": "b_ec_inc",
                "name": "元素/法术加算增伤池",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_ec_1", "kind": "tree", "label": "闪电伤害", "stat_key": "增加#%闪电伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_ec_2", "kind": "tree", "label": "元素伤害", "stat_key": "增加#%元素伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_ec_3", "kind": "tree", "label": "法术伤害", "stat_key": "增加#%法术伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_ec_4", "kind": "tree", "label": "投射物伤害", "stat_key": "增加#%投射物伤害", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_ec_more",
                "name": "1.0 法杖总增 & 额外点伤",
                "mode": "more_each",
                "enabled": True,
                "terms": [
                    {"id": "t_ecm_1", "kind": "manual", "label": "1.0 法杖法术总增", "stat_key": "", "value": 45.0, "unit": "%", "enabled": True},
                    {"id": "t_ecm_2", "kind": "manual", "label": "大法师/额外闪电伤", "stat_key": "", "value": 35.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_ec_crit",
                "name": "暴击期望乘区",
                "mode": "crit_bucket",
                "enabled": True,
                "terms": [
                    {"id": "t_ecc_1", "kind": "manual", "label": "基础暴击率", "stat_key": "", "value": 9.0, "unit": "%", "role": "base_crit", "enabled": True},
                    {"id": "t_ecc_2", "kind": "tree", "label": "暴击率提高", "stat_key": "增加#%暴击率", "value": 0.0, "unit": "%", "role": "inc_crit", "enabled": True},
                    {"id": "t_ecc_3", "kind": "tree", "label": "暴击伤害加成", "stat_key": "增加#%暴击伤害加成", "value": 0.0, "unit": "%", "role": "crit_bonus", "enabled": True},
                    {"id": "t_ecc_4", "kind": "tree", "label": "法术暴伤加成", "stat_key": "增加#%法术暴击伤害加成", "value": 0.0, "unit": "%", "role": "crit_bonus", "enabled": True},
                ],
            },
            {
                "id": "b_ec_spd",
                "name": "施法/技能速度乘区",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_ecs_1", "kind": "tree", "label": "施法速度", "stat_key": "增加#%施法速度", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_ecs_2", "kind": "tree", "label": "技能速度", "stat_key": "增加#%技能速度", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
        ],
    },
    {
        "preset_id": "phys_melee_rage",
        "title": "裂地重击 / 剑挥砍 · 物理近战怒火公式",
        "skill_name": "裂地重击",
        "damage_type": "物理近战",
        "base_value": 100.0,
        "author_name": "流放实验室 1.0 预设",
        "is_preset": True,
        "notes": "PoE2 每层盛怒(怒火)提供 1% 独立总增攻击伤害(More)；1.0 完全粉碎护甲提供 15 秒 +25% 物理击中易伤，与盛怒互为独立乘区。",
        "buckets": [
            {
                "id": "b_pm_inc",
                "name": "物理/近战/攻击加算池",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_pm_1", "kind": "tree", "label": "物理伤害", "stat_key": "增加#%物理伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pm_2", "kind": "tree", "label": "近战伤害", "stat_key": "增加#%近战伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pm_3", "kind": "tree", "label": "攻击伤害", "stat_key": "增加#%攻击伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pm_4", "kind": "tree", "label": "攻击范围伤害", "stat_key": "增加#%攻击范围伤害", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_pm_more",
                "name": "盛怒(怒火) & 辅助总增",
                "mode": "more_each",
                "enabled": True,
                "terms": [
                    {"id": "t_pmm_1", "kind": "manual", "label": "盛怒/怒火 (30层)", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True},
                    {"id": "t_pmm_2", "kind": "manual", "label": "残暴/重击辅助总增", "stat_key": "", "value": 35.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_pm_fac",
                "name": "1.0 破甲易伤 & 余震期望",
                "mode": "factor_mul",
                "enabled": True,
                "terms": [
                    {"id": "t_pmf_1", "kind": "manual", "label": "完全破甲 (+25%易伤)", "stat_key": "", "value": 1.25, "unit": "×", "enabled": True},
                    {"id": "t_pmf_2", "kind": "manual", "label": "余震/战吼强化倍率", "stat_key": "", "value": 1.3, "unit": "×", "enabled": False},
                ],
            },
            {
                "id": "b_pm_spd",
                "name": "攻击速度乘区",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_pms_1", "kind": "tree", "label": "攻击速度", "stat_key": "增加#%攻击速度", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
        ],
    },
    {
        "preset_id": "proj_lightning",
        "title": "闪电箭矢 / 引雷针 · 投射物闪电公式",
        "skill_name": "闪电箭",
        "damage_type": "投射物/闪电",
        "base_value": 100.0,
        "author_name": "流放实验室 1.0 预设",
        "is_preset": True,
        "notes": "PoE2 物理转闪电后仅吃最终闪电/元素与通用攻击/投射物增伤，不再重复吃转化前的物理增伤（无 Double Dipping）。",
        "buckets": [
            {
                "id": "b_pl_inc",
                "name": "闪电/投射物/弓加算池",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_pl_1", "kind": "tree", "label": "闪电伤害", "stat_key": "增加#%闪电伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pl_2", "kind": "tree", "label": "投射物伤害", "stat_key": "增加#%投射物伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pl_3", "kind": "tree", "label": "攻击伤害", "stat_key": "增加#%攻击伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pl_4", "kind": "tree", "label": "攻击元素伤害", "stat_key": "增加#%攻击元素伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pl_5", "kind": "tree", "label": "持弓伤害", "stat_key": "持弓类武器时增加#%伤害", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_pl_more",
                "name": "感电易伤 & 辅助总增",
                "mode": "more_each",
                "enabled": True,
                "terms": [
                    {"id": "t_plm_1", "kind": "manual", "label": "感电易伤 (基础20%)", "stat_key": "", "value": 20.0, "unit": "%", "enabled": True},
                    {"id": "t_plm_2", "kind": "manual", "label": "辅助宝石总增", "stat_key": "", "value": 35.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_pl_crit",
                "name": "暴击期望乘区",
                "mode": "crit_bucket",
                "enabled": True,
                "terms": [
                    {"id": "t_plc_1", "kind": "manual", "label": "弓基础暴击率", "stat_key": "", "value": 8.0, "unit": "%", "role": "base_crit", "enabled": True},
                    {"id": "t_plc_2", "kind": "tree", "label": "暴击率提高", "stat_key": "增加#%暴击率", "value": 0.0, "unit": "%", "role": "inc_crit", "enabled": True},
                    {"id": "t_plc_3", "kind": "tree", "label": "暴击伤害加成", "stat_key": "增加#%暴击伤害加成", "value": 0.0, "unit": "%", "role": "crit_bonus", "enabled": True},
                    {"id": "t_plc_4", "kind": "tree", "label": "攻击暴伤加成", "stat_key": "增加#%攻击伤害的暴击伤害加成", "value": 0.0, "unit": "%", "role": "crit_bonus", "enabled": True},
                ],
            },
            {
                "id": "b_pl_spd",
                "name": "弓攻击速度乘区",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_pls_1", "kind": "tree", "label": "攻击速度", "stat_key": "增加#%攻击速度", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_pls_2", "kind": "tree", "label": "弓攻击速度", "stat_key": "弓增加#%攻击速度", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
        ],
    },
    {
        "preset_id": "chaos_wither_dot",
        "title": "混沌箭 / 精华吸取 · 混沌凋零持续公式",
        "skill_name": "混沌箭",
        "damage_type": "混沌/持续",
        "base_value": 100.0,
        "author_name": "流放实验室 1.0 预设",
        "is_preset": True,
        "notes": "PoE2 1.0 死亡凋零每层提供 +5% 持续伤害易伤（10 层上限 = +50%）；若点出 1.0 基石「凋零衰解」则转为混沌击中易伤且禁用持续伤害。",
        "buckets": [
            {
                "id": "b_cw_inc",
                "name": "混沌/法术加算增伤池",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_cw_1", "kind": "tree", "label": "混沌伤害", "stat_key": "增加#%混沌伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_cw_2", "kind": "tree", "label": "法术伤害", "stat_key": "增加#%法术伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_cw_3", "kind": "tree", "label": "通用伤害", "stat_key": "增加#%伤害", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_cw_more",
                "name": "1.0 死亡凋零易伤 & 辅助总增",
                "mode": "more_each",
                "enabled": True,
                "terms": [
                    {"id": "t_cwm_1", "kind": "manual", "label": "死亡凋零 10层 (+50%)", "stat_key": "", "value": 50.0, "unit": "%", "enabled": True},
                    {"id": "t_cwm_2", "kind": "manual", "label": "极速腐化/辅助总增", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_cw_ail",
                "name": "中毒/凋零幅度池 (毒体系开关)",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_cwa_1", "kind": "tree", "label": "中毒幅度", "stat_key": "增加#%你所施加之中毒的幅度", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_cwa_2", "kind": "tree", "label": "凋零幅度", "stat_key": "增加#%凋零幅度", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_cw_fac",
                "name": "绝望诅咒减抗倍率",
                "mode": "factor_mul",
                "enabled": True,
                "terms": [
                    {"id": "t_cwf_1", "kind": "manual", "label": "绝望减混抗倍率", "stat_key": "", "value": 1.25, "unit": "×", "enabled": True},
                ],
            },
        ],
    },
    {
        "preset_id": "minion_dmg",
        "title": "骷髅纵火者 / 灵体 · 召唤物伤公式",
        "skill_name": "召唤骷髅纵火者",
        "damage_type": "召唤物",
        "base_value": 100.0,
        "author_name": "流放实验室 1.0 预设",
        "is_preset": True,
        "notes": "召唤物不吃人物自身法术/元素伤害词缀，仅吃「召唤生物」与「盟友」词条；在场召唤数量、苦痛奉献与减抗诅咒为最强独立乘区。",
        "buckets": [
            {
                "id": "b_mn_inc",
                "name": "召唤/盟友加算增伤池",
                "mode": "inc_pool",
                "enabled": True,
                "terms": [
                    {"id": "t_mn_1", "kind": "tree", "label": "召唤生物伤害", "stat_key": "增加#%召唤生物造成的伤害", "value": 0.0, "unit": "%", "enabled": True},
                    {"id": "t_mn_2", "kind": "tree", "label": "盟友伤害", "stat_key": "增加#%盟友造成的伤害", "value": 0.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_mn_more",
                "name": "召唤辅助 & 奉献总增",
                "mode": "more_each",
                "enabled": True,
                "terms": [
                    {"id": "t_mnm_1", "kind": "manual", "label": "辅助宝石总增", "stat_key": "", "value": 35.0, "unit": "%", "enabled": True},
                    {"id": "t_mnm_2", "kind": "manual", "label": "苦痛奉献总增", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True},
                ],
            },
            {
                "id": "b_mn_fac",
                "name": "在场数量 & 减抗易伤",
                "mode": "factor_mul",
                "enabled": True,
                "terms": [
                    {"id": "t_mnf_1", "kind": "manual", "label": "在场召唤数量倍率", "stat_key": "", "value": 6.0, "unit": "×", "enabled": True},
                    {"id": "t_mnf_2", "kind": "manual", "label": "易燃/曝露减抗倍率", "stat_key": "", "value": 1.3, "unit": "×", "enabled": True},
                ],
            },
        ],
    },
]

_FORMULA_UPVOTE_LOCK = threading.Lock()
_FORMULA_UPVOTED_KEYS: set[tuple[str, int]] = set()


def _safe_float(val: Any, default: float = 0.0, lo: float = -1e7, hi: float = 1e9) -> float:
    try:
        f = float(val)
        if not math.isfinite(f):
            return default
        return max(lo, min(hi, f))
    except (TypeError, ValueError):
        return default


def _infer_crit_role(label: str, stat_key: str, raw_role: str = "") -> str:
    r = (raw_role or "").strip()
    if r in VALID_CRIT_ROLES and r:
        return r
    blob = f"{label} {stat_key}".lower()
    if any(k in blob for k in ("暴击伤害", "暴伤", "crit_bonus", "crit dmg", "critical damage")):
        if "倍率" in blob or "crit_mult" in blob:
            return "flat_crit_mult"
        return "crit_bonus"
    if any(k in blob for k in ("基础暴击", "最终暴击", "暴击弱点", "base_crit")):
        return "base_crit"
    if any(k in blob for k in ("暴击率", "暴击几率", "crit_chance", "inc_crit")):
        return "inc_crit"
    return "crit_bonus"


def _sanitize_formula_buckets(raw_buckets: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_buckets, list):
        return []
    clean_buckets: list[dict[str, Any]] = []
    for bi, raw_b in enumerate(raw_buckets[:16]):
        if not isinstance(raw_b, dict):
            continue
        mode = str(raw_b.get("mode") or "inc_pool").strip()
        if mode not in VALID_BUCKET_MODES:
            mode = "inc_pool"
        bid = str(raw_b.get("id") or f"b_{bi + 1}_{uuid.uuid4().hex[:6]}")[:40]
        bname = str(raw_b.get("name") or f"乘区 {bi + 1}").strip()[:60] or f"乘区 {bi + 1}"
        enabled = bool(raw_b.get("enabled", True))
        raw_terms = raw_b.get("terms")
        clean_terms: list[dict[str, Any]] = []
        if isinstance(raw_terms, list):
            for ti, raw_t in enumerate(raw_terms[:24]):
                if not isinstance(raw_t, dict):
                    continue
                kind = "tree" if str(raw_t.get("kind") or "manual").strip() == "tree" else "manual"
                stat_key = str(raw_t.get("stat_key") or "").strip()[:160]
                label = str(raw_t.get("label") or stat_key or f"词条 {ti + 1}").strip()[:80]
                if not label:
                    continue
                if kind == "tree" and not stat_key:
                    kind = "manual"
                default_unit = "×" if (mode == "factor_mul" and kind == "manual") else "%"
                unit = str(raw_t.get("unit") or default_unit).strip()[:8] or default_unit
                val = _safe_float(raw_t.get("value", 0.0), 0.0, lo=-10000.0, hi=1e7)
                t_obj: dict[str, Any] = {
                    "id": str(raw_t.get("id") or f"t_{bi}_{ti}_{uuid.uuid4().hex[:5]}")[:40],
                    "kind": kind,
                    "label": label,
                    "stat_key": stat_key if kind == "tree" else "",
                    "value": round(val, 4),
                    "unit": unit,
                    "enabled": bool(raw_t.get("enabled", True)),
                }
                if mode == "crit_bucket":
                    t_obj["role"] = _infer_crit_role(label, stat_key, str(raw_t.get("role") or ""))
                clean_terms.append(t_obj)
        clean_buckets.append({
            "id": bid,
            "name": bname,
            "mode": mode,
            "enabled": enabled,
            "terms": clean_terms,
        })
    return clean_buckets


def evaluate_damage_formula(base_value: float, buckets: list[dict[str, Any]]) -> dict[str, Any]:
    """与前端完全一致的乘区求值器：计算总伤害、各桶倍率及人类可读表达式。"""
    base = max(0.0, _safe_float(base_value, 100.0, lo=0.0, hi=1e9))
    total = base
    expr_parts: list[str] = [f"{base:g}"]
    bucket_results: list[dict[str, Any]] = []

    for bk in buckets:
        mode = bk.get("mode", "inc_pool")
        enabled = bool(bk.get("enabled", True))
        terms = [t for t in (bk.get("terms") or []) if t.get("enabled", True)]
        mult = 1.0
        part_str = ""

        if enabled and terms:
            if mode == "inc_pool":
                s_pct = sum(_safe_float(t.get("value"), 0.0) for t in terms)
                mult = max(0.0, 1.0 + s_pct / 100.0)
                t_desc = " + ".join(f"{t['label']}({_safe_float(t.get('value')):g}%)" for t in terms[:5])
                if len(terms) > 5:
                    t_desc += f" + …({len(terms)}项)"
                part_str = f"(1 + {t_desc})"
            elif mode == "more_each":
                sub_parts = []
                for t in terms:
                    v = _safe_float(t.get("value"), 0.0)
                    mult *= max(0.0, 1.0 + v / 100.0)
                    sub_parts.append(f"(1 + {t['label']} {v:g}%)")
                part_str = " × ".join(sub_parts[:4]) + (" × …" if len(sub_parts) > 4 else "")
            elif mode == "factor_mul":
                sub_parts = []
                for t in terms:
                    v = _safe_float(t.get("value"), 1.0)
                    if t.get("unit") == "%" or (t.get("kind") == "tree" and "%" in str(t.get("stat_key") or "")):
                        f_val = max(0.0, 1.0 + v / 100.0)
                        sub_parts.append(f"{t['label']}(×{f_val:.2f})")
                    else:
                        f_val = max(0.0, v)
                        sub_parts.append(f"{t['label']}({f_val:g})")
                    mult *= f_val
                part_str = " × ".join(sub_parts[:4]) + (" × …" if len(sub_parts) > 4 else "")
            elif mode == "crit_bucket":
                base_crit = sum(_safe_float(t.get("value"), 0.0) for t in terms if t.get("role") == "base_crit")
                has_base = any(t.get("role") == "base_crit" for t in terms)
                if not has_base:
                    base_crit = 10.0
                inc_crit = sum(_safe_float(t.get("value"), 0.0) for t in terms if t.get("role") == "inc_crit")
                eff_crit = max(0.0, min(1.0, (base_crit / 100.0) * (1.0 + inc_crit / 100.0)))
                flat_mults = [_safe_float(t.get("value"), 0.0) for t in terms if t.get("role") == "flat_crit_mult"]
                if flat_mults:
                    crit_extra = max(0.0, (sum(flat_mults) - 100.0) / 100.0)
                else:
                    inc_bonus = sum(_safe_float(t.get("value"), 0.0) for t in terms if t.get("role") == "crit_bonus")
                    crit_extra = max(0.0, 1.0 * (1.0 + inc_bonus / 100.0))
                mult = 1.0 + eff_crit * crit_extra
                part_str = f"暴击期望(×{mult:.2f})"

        if enabled and part_str:
            total *= mult
            expr_parts.append(part_str)
        bucket_results.append({"id": bk.get("id"), "mult": round(mult, 4), "enabled": enabled})

    formula_expr = " × ".join(expr_parts)[:590]
    return {
        "total": round(total, 2),
        "formula_expr": formula_expr,
        "bucket_results": bucket_results,
    }


def _enrich_preset(preset: dict[str, Any]) -> dict[str, Any]:
    out = dict(preset)
    ev = evaluate_damage_formula(float(out.get("base_value") or 100.0), out.get("buckets") or [])
    out["formula_expr"] = ev["formula_expr"]
    return out


def _serialize_formula_row(row: DamageFormula, user: User | None) -> dict[str, Any]:
    try:
        buckets = json.loads(row.buckets_json or "[]")
        if not isinstance(buckets, list):
            buckets = []
    except Exception:
        buckets = []
    is_owner = bool(user is not None and row.user_id is not None and row.user_id == user.id)
    is_admin = bool(user is not None and user.role == "admin")
    return {
        "id": row.id,
        "user_id": row.user_id,
        "author_name": row.author_name or "流放者",
        "title": row.title,
        "skill_name": row.skill_name or "",
        "damage_type": row.damage_type or "",
        "base_value": float(row.base_value or 100.0),
        "buckets": buckets,
        "formula_expr": row.formula_expr or "",
        "notes": row.notes or "",
        "is_public": bool(row.is_public),
        "upvotes": int(row.upvotes or 0),
        "can_edit": is_owner or is_admin,
        "can_delete": is_owner or is_admin,
        "created_at": row.created_at.isoformat() if row.created_at else "",
        "updated_at": row.updated_at.isoformat() if row.updated_at else "",
    }


def _resolve_formula_model(db: Session, slug: str = "") -> LLMModel | None:
    if slug:
        m = db.scalar(select(LLMModel).where(LLMModel.slug == slug, LLMModel.enabled.is_(True)))
        if m:
            return m
    m = db.scalar(select(LLMModel).where(LLMModel.enabled.is_(True), LLMModel.is_default.is_(True)))
    if m:
        return m
    return db.scalar(select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order.asc(), LLMModel.id.asc()))


class DamageFormulaSaveReq(BaseModel):
    id: int | None = None
    title: str = Field(..., min_length=1, max_length=120)
    skill_name: str = Field(default="", max_length=80)
    damage_type: str = Field(default="", max_length=48)
    base_value: float = Field(default=100.0, ge=0.0, le=1e9)
    buckets: list[dict[str, Any]] = Field(default_factory=list)
    formula_expr: str = Field(default="", max_length=600)
    notes: str = Field(default="", max_length=4000)
    is_public: bool = True


class FormulaAiInferReq(BaseModel):
    skill_name: str = Field(default="", max_length=80)
    class_name: str = Field(default="", max_length=64)
    ascendancy_name: str = Field(default="", max_length=64)
    tree_stats: list[dict[str, Any]] = Field(default_factory=list)
    current_formula_expr: str = Field(default="", max_length=600)
    user_hint: str = Field(default="", max_length=600)
    model_slug: str = Field(default="", max_length=64)


@router.get("/formulas")
def api_pob_formulas_list(
    skill: str = "",
    mine: int = 0,
    limit: int = 40,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """获取社区公开伤害乘区公式、当前用户个人公式与 6 套官方 1.0 内置预设。"""
    lim = max(1, min(int(limit or 40), 100))
    presets = [_enrich_preset(p) for p in BUILTIN_FORMULA_PRESETS]
    skill_q = (skill or "").strip()

    if mine:
        if user is None:
            return {
                "ok": True,
                "require_login": True,
                "is_logged_in": False,
                "count": 0,
                "formulas": [],
                "presets": presets,
            }
        stmt = select(DamageFormula).where(DamageFormula.user_id == user.id)
    else:
        if user is not None:
            stmt = select(DamageFormula).where(
                or_(DamageFormula.is_public.is_(True), DamageFormula.user_id == user.id)
            )
        else:
            stmt = select(DamageFormula).where(DamageFormula.is_public.is_(True))

    if skill_q:
        pat = f"%{skill_q}%"
        stmt = stmt.where(
            or_(
                DamageFormula.skill_name.ilike(pat),
                DamageFormula.title.ilike(pat),
                DamageFormula.damage_type.ilike(pat),
                DamageFormula.notes.ilike(pat),
            )
        )

    stmt = stmt.order_by(DamageFormula.upvotes.desc(), DamageFormula.updated_at.desc(), DamageFormula.id.desc()).limit(lim)
    rows = db.execute(stmt).scalars().all()
    items = [_serialize_formula_row(r, user) for r in rows]
    return {
        "ok": True,
        "is_logged_in": user is not None,
        "count": len(items),
        "formulas": items,
        "presets": presets,
    }


@router.post("/formulas")
def api_pob_formulas_save(
    req: DamageFormulaSaveReq,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """保存或更新自定义伤害乘区公式至云端数据库（公开公式会自动沉淀到社区库与 AI RAG 知识库）。"""
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="免费登录后即可保存公式到云端与社区公式库（当前方案已自动缓存在本机浏览器）。",
        )

    title = req.title.strip()
    if len(title) < 2:
        raise HTTPException(status_code=400, detail="公式标题至少需要 2 个字符")

    clean_buckets = _sanitize_formula_buckets(req.buckets)
    if not clean_buckets:
        raise HTTPException(status_code=400, detail="请至少配置 1 个有效乘区桶后再保存")

    buckets_str = json.dumps(clean_buckets, ensure_ascii=False)
    if len(buckets_str) > 40_000:
        raise HTTPException(status_code=413, detail="公式乘区数据过大，请精简后再保存")

    ev = evaluate_damage_formula(req.base_value, clean_buckets)
    formula_expr = (req.formula_expr or "").strip()[:590] or ev["formula_expr"]

    if req.id is not None:
        row = db.get(DamageFormula, int(req.id))
        if not row:
            raise HTTPException(status_code=404, detail="要更新的公式不存在")
        if row.user_id != user.id and user.role != "admin":
            raise HTTPException(status_code=403, detail="无权修改他人的公式，你可以另存为自己的新公式")
        row.title = title[:120]
        row.skill_name = req.skill_name.strip()[:80]
        row.damage_type = req.damage_type.strip()[:48]
        row.base_value = float(req.base_value)
        row.buckets_json = buckets_str
        row.formula_expr = formula_expr
        row.notes = req.notes.strip()[:4000]
        row.is_public = bool(req.is_public)
        db.commit()
        db.refresh(row)
        return {"ok": True, "updated": True, "formula": _serialize_formula_row(row, user)}

    row = DamageFormula(
        user_id=user.id,
        author_name=user.username[:48],
        title=title[:120],
        skill_name=req.skill_name.strip()[:80],
        damage_type=req.damage_type.strip()[:48],
        base_value=float(req.base_value),
        buckets_json=buckets_str,
        formula_expr=formula_expr,
        notes=req.notes.strip()[:4000],
        is_public=bool(req.is_public),
        upvotes=0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"ok": True, "updated": False, "formula": _serialize_formula_row(row, user)}


@router.post("/formulas/{formula_id}/upvote")
def api_pob_formulas_upvote(
    formula_id: int,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """给社区公开伤害公式点赞。"""
    row = db.get(DamageFormula, int(formula_id))
    if not row:
        raise HTTPException(status_code=404, detail="未找到该伤害公式")
    if not row.is_public and (user is None or (row.user_id != user.id and user.role != "admin")):
        raise HTTPException(status_code=404, detail="未找到该伤害公式")

    actor = f"u:{user.id}" if user is not None else f"ip:{get_client_ip(request)}"
    key = (actor, row.id)
    with _FORMULA_UPVOTE_LOCK:
        if len(_FORMULA_UPVOTED_KEYS) > 50_000:
            _FORMULA_UPVOTED_KEYS.clear()
        if key in _FORMULA_UPVOTED_KEYS:
            return {"ok": True, "id": row.id, "upvotes": int(row.upvotes or 0), "already_upvoted": True}
        _FORMULA_UPVOTED_KEYS.add(key)

    row.upvotes = int(row.upvotes or 0) + 1
    db.commit()
    return {"ok": True, "id": row.id, "upvotes": int(row.upvotes or 0), "already_upvoted": False}


@router.delete("/formulas/{formula_id}")
def api_pob_formulas_delete(
    formula_id: int,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """删除自己创建的（或管理员删除任意）伤害公式。"""
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录后再删除公式")
    row = db.get(DamageFormula, int(formula_id))
    if not row:
        raise HTTPException(status_code=404, detail="公式不存在")
    if row.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="仅作者本人或管理员可删除该公式")
    db.delete(row)
    db.commit()
    return {"ok": True, "id": formula_id}


def _short_stat_label(stat_key: str) -> str:
    s = (stat_key or "").strip()
    s = re.sub(r"^增加#%", "", s)
    s = re.sub(r"^提高#%", "", s)
    s = re.sub(r"#%", "", s)
    s = s.replace("造成的伤害", "伤害").replace("你所施加之", "").strip()
    return s[:22] or stat_key[:22]


def _local_rule_infer_formula(req: FormulaAiInferReq, atlas) -> dict[str, Any]:
    """无云端 LLM 配置时的 PoE2 1.0 确定性规则乘区推断降级引擎。"""
    sk_name = (req.skill_name or "").strip() or "当前技能"
    hint_blob = f"{sk_name} {req.class_name} {req.ascendancy_name} {req.user_hint}".lower()

    is_minion = any(w in hint_blob for w in ("召唤", "骷髅", "灵体", "僵尸", "minion", "spectre", "arsonist"))
    is_ignite = any(w in hint_blob for w in ("点燃", "燃烧", "ignite", "火风", "火焰风暴", "火球"))
    is_poison = any(w in hint_blob for w in ("中毒", "剧毒", "毒爆", "poison", "毒蛇"))
    is_bleed = any(w in hint_blob for w in ("流血", "bleed"))
    is_chaos = any(w in hint_blob for w in ("混沌", "凋零", "精华吸取", "chaos", "wither")) or is_poison
    is_fire = any(w in hint_blob for w in ("火", "燃", "fire", "ignite", "熔")) or is_ignite
    is_light = any(w in hint_blob for w in ("电", "雷", "spark", "lightning"))
    is_cold = any(w in hint_blob for w in ("冰", "寒", "霜", "彗星", "cold", "ice"))
    is_phys = any(w in hint_blob for w in ("物理", "裂地", "重击", "剑", "锤", "近战", "phys", "melee")) or is_bleed
    is_spell = any(w in hint_blob for w in ("法术", "电球", "火花", "彗星", "火焰风暴", "混沌箭", "魔巫", "女巫", "spell"))
    is_attack = any(w in hint_blob for w in ("箭", "弓", "弩", "剑", "重击", "长矛", "打", "近战", "攻击", "attack", "bow")) and not is_spell

    inc_terms: list[dict[str, Any]] = []
    ail_terms: list[dict[str, Any]] = []
    crit_terms: list[dict[str, Any]] = []
    spd_terms: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []

    for idx, st in enumerate(req.tree_stats[:80]):
        k = str(st.get("key") or "").strip()
        val = _safe_float(st.get("value"), 0.0)
        if not k:
            continue
        lbl = _short_stat_label(k)
        # 排除防御/回复/抗性/属性等非伤害词缀
        if any(d in k for d in ("生命", "护盾", "魔力", "护甲", "闪避", "抗性", "格挡", "回复", "移速", "移动速度", "力量", "敏捷", "智慧", "精魂", "晕眩", "门槛", "药剂", "护符")):
            if "穿透" not in k and "暴击" not in k and "伤害" not in k:
                excluded.append({"label": lbl, "reason": "防御/生存/属性类词条，不直接计入输出乘区"})
                continue
        if is_minion:
            if "召唤" in k or "盟友" in k:
                if "伤害" in k:
                    inc_terms.append({"id": f"ti_{idx}", "kind": "tree", "label": lbl, "stat_key": k, "value": val, "unit": "%", "enabled": True})
                continue
            if "伤害" in k:
                excluded.append({"label": lbl, "reason": "PoE2 召唤物不继承人物自身伤害词缀，仅吃召唤/盟友词条"})
            continue

        if "暴击" in k and ("加成" in k or "暴击率" in k) and "对你" not in k and "减少" not in k:
            role = "crit_bonus" if "加成" in k else "inc_crit"
            if (is_spell and "攻击" in k) or (is_attack and "法术" in k):
                excluded.append({"label": lbl, "reason": "技能类型不匹配（法术/攻击互斥）"})
            else:
                crit_terms.append({"id": f"tc_{idx}", "kind": "tree", "label": lbl, "stat_key": k, "value": val, "unit": "%", "role": role, "enabled": True})
            continue
        if any(a in k for a in ("点燃幅度", "中毒的幅度", "流血幅度", "凋零幅度", "异常状态的幅度", "点燃造成伤害的速度")):
            ail_terms.append({"id": f"ta_{idx}", "kind": "tree", "label": lbl, "stat_key": k, "value": val, "unit": "%", "enabled": True})
            continue
        if any(sp in k for sp in ("施法速度", "攻击速度", "技能速度")):
            if (is_spell and "攻击速度" in k and "施法" not in k) or (is_attack and "施法速度" in k and "攻击" not in k):
                excluded.append({"label": lbl, "reason": "速度类型与当前主技能不匹配"})
            else:
                spd_terms.append({"id": f"ts_{idx}", "kind": "tree", "label": lbl, "stat_key": k, "value": val, "unit": "%", "enabled": True})
            continue
        if "伤害" in k and "减少" not in k and "承受" not in k and "补偿" not in k and "召唤" not in k:
            # 简单元素/类型过滤
            if is_fire and any(x in k for x in ("冰冷", "闪电", "混沌")):
                excluded.append({"label": lbl, "reason": "元素/伤害类型与火焰技能不匹配"})
            elif is_light and any(x in k for x in ("火焰", "冰冷", "混沌")):
                excluded.append({"label": lbl, "reason": "元素/伤害类型与闪电技能不匹配"})
            elif is_cold and any(x in k for x in ("火焰", "闪电", "混沌")):
                excluded.append({"label": lbl, "reason": "元素/伤害类型与冰霜技能不匹配"})
            elif is_chaos and any(x in k for x in ("火焰", "冰冷", "闪电", "元素")):
                excluded.append({"label": lbl, "reason": "元素词条不加成纯混沌伤害"})
            elif (is_spell and ("攻击" in k or "近战" in k or "弓" in k)) or (is_attack and "法术" in k):
                excluded.append({"label": lbl, "reason": "法术与攻击标签互斥"})
            else:
                inc_terms.append({"id": f"td_{idx}", "kind": "tree", "label": lbl, "stat_key": k, "value": val, "unit": "%", "enabled": True})

    buckets: list[dict[str, Any]] = [
        {"id": "ai_inc", "name": "加算增伤池 (天赋自动归纳)", "mode": "inc_pool", "enabled": True, "terms": inc_terms[:12]},
    ]
    more_terms: list[dict[str, Any]] = []
    if is_spell:
        more_terms.append({"id": "ai_m1", "kind": "manual", "label": "1.0 法杖/长杖法术总增", "stat_key": "", "value": 40.0, "unit": "%", "enabled": True})
    if is_attack and is_phys:
        more_terms.append({"id": "ai_m_rage", "kind": "manual", "label": "盛怒/怒火 (30层 More)", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True})
    if is_chaos:
        more_terms.append({"id": "ai_m_wither", "kind": "manual", "label": "1.0 死亡凋零 10层 (+50%)", "stat_key": "", "value": 50.0, "unit": "%", "enabled": True})
    more_terms.append({"id": "ai_m_sup", "kind": "manual", "label": "核心辅助总增", "stat_key": "", "value": 30.0, "unit": "%", "enabled": True})
    buckets.append({"id": "ai_more", "name": "独立总增乘区 (More)", "mode": "more_each", "enabled": True, "terms": more_terms})

    if ail_terms or is_ignite or is_poison or is_bleed:
        buckets.append({"id": "ai_ail", "name": "异常幅度池 (PoE2 独立乘区)", "mode": "inc_pool", "enabled": True, "terms": ail_terms[:8]})
    if crit_terms and not (is_ignite or is_poison or is_bleed or is_minion):
        buckets.append({
            "id": "ai_crit",
            "name": "暴击期望乘区",
            "mode": "crit_bucket",
            "enabled": True,
            "terms": [{"id": "ai_bc", "kind": "manual", "label": "技能基础暴击率", "stat_key": "", "value": 8.0, "unit": "%", "role": "base_crit", "enabled": True}] + crit_terms[:6],
        })
    if spd_terms:
        buckets.append({"id": "ai_spd", "name": "速度/频次乘区", "mode": "inc_pool", "enabled": True, "terms": spd_terms[:4]})

    dtype = "召唤物" if is_minion else ("火焰/点燃" if is_ignite else ("混沌/持续" if is_chaos else ("闪电击中" if is_light else ("冰霜击中" if is_cold else ("物理近战" if is_phys else "元素直击")))))
    clean_b = _sanitize_formula_buckets(buckets)
    ev = evaluate_damage_formula(100.0, clean_b)
    return {
        "ok": True,
        "source": "local_rules",
        "title": f"{sk_name} · {dtype}乘区公式",
        "skill_name": sk_name,
        "damage_type": dtype,
        "base_value": 100.0,
        "buckets": clean_b,
        "formula_expr": ev["formula_expr"],
        "explanation": "已基于 PoE2 1.0 伤害乘区法则（加算池归并、独立 More 拆分、无转化双重加成、暴击期望公式）为您自动分类当前天赋树已激活词条。",
        "excluded_stats": excluded[:12],
    }


@router.post("/formulas/ai_infer")
def api_pob_formulas_ai_infer(
    req: FormulaAiInferReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """🤖 AI 推断 PoE2 1.0 伤害乘区公式：结合技能数据库、Hybrid RAG 百科与当前已点天赋词条，输出可直接一键应用的乘区桶 JSON。"""
    from engine.agent import call_chat_api
    from server.rag_engine import hybrid_rag_search
    from server.request_context import scoped_request_context
    from server.vision_verifier import extract_json_object

    if req.user_hint.strip():
        ok_scope, refusal = check_poe2_scope(
            [{"role": "user", "content": f"PoE2 伤害乘区公式推断：{req.skill_name} {req.user_hint}"}],
            has_tree_context=True,
        )
        if not ok_scope:
            raise HTTPException(status_code=400, detail=refusal)

    atlas = get_atlas_db()
    model_cfg = _resolve_formula_model(db, req.model_slug)
    if not model_cfg or not (model_cfg.api_key or "").strip():
        fallback = _local_rule_infer_formula(req, atlas)
        fallback["notice"] = "当前未启用云端 AI 模型，已通过 PoE2 1.0 本地乘区规则引擎即时为您生成可联动公式。"
        return fallback

    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"
    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(status_code=402, detail=f"可用额度不足（当前 ¥{micro_to_cny(bal_micro):.4f}）")
    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="当前已有一条 AI 请求正在执行，请稍候重试")

    try:
        if user is not None:
            budget = reserve(db, user.id, model_cfg, mode="workshop_diagnose")
            db.commit()
        else:
            budget = reserve_guest(db, guest_ip, model_cfg, mode="workshop_diagnose")
    except Exception:
        guard.release(guard_key)
        raise

    # 检索技能上下文 + Hybrid RAG 机制依据
    skill_q = (req.skill_name or "").strip()
    skill_ctx = ""
    if skill_q:
        q_low = skill_q.lower()
        hit_sk = next(
            (s for s in atlas.skills if (s.get("name") or "").lower() == q_low or (s.get("english_name") or "").lower() == q_low),
            None,
        ) or next(
            (s for s in atlas.skills if q_low in (s.get("name") or "").lower() or q_low in (s.get("english_name") or "").lower()),
            None,
        )
        if hit_sk:
            skill_ctx = (
                f"【图鉴技能核验】{hit_sk.get('name')} ({hit_sk.get('english_name', '')})\n"
                f"- 标签：{hit_sk.get('tags', '')}\n"
                f"- 属性：{' | '.join((hit_sk.get('properties') or [])[:8])}\n"
                f"- 说明：{(hit_sk.get('description') or '')[:260]}\n"
                f"- 词条：{'；'.join((hit_sk.get('explicit_mods') or [])[:8])}"
            )

    rag_snips = ""
    try:
        rag_q = " ".join(x for x in (skill_q, req.ascendancy_name, req.user_hint, "伤害乘区 公式") if x).strip()
        if rag_q:
            rag_res = hybrid_rag_search(rag_q, doc_types=["skill", "wiki", "formula", "ascendancy"], top_k=4, diversify=True)
            lines = []
            for h in (rag_res.get("results") or [])[:4]:
                lines.append(f"[{h.get('doc_type_label', '')}] {h.get('title', '')}：{(h.get('content') or '')[:320]}")
            if lines:
                rag_snips = "\n".join(lines)
    except Exception:
        rag_snips = ""

    # 整理用户当前已点天赋统计列表，要求 AI 对 kind='tree' 的词条严格引用精确 stat_key
    valid_stat_map: dict[str, dict[str, Any]] = {}
    tree_lines: list[str] = []
    for st in (req.tree_stats or [])[:80]:
        k = str(st.get("key") or "").strip()
        if not k:
            continue
        v = _safe_float(st.get("value"), 0.0)
        cnt = int(st.get("count") or 1)
        txt = str(st.get("text") or k).strip()
        valid_stat_map[k] = {"key": k, "value": v, "text": txt, "unit": "%" if "%" in k else ""}
        tree_lines.append(f'- stat_key="{k}" | 当前汇总="{txt}" | 数值={v:g} | 节点数={cnt}')

    sys_prompt = (
        "你是《流放之路 2》(PoE2 1.0) 顶级数值理论与伤害乘区工程师。你必须严格遵守以下 PoE2 1.0 伤害机制铁律：\n"
        "1. 严禁转化双重加成 (No Double Dipping)：PoE2 转化后的伤害只吃最终类型的增加/总增，绝不重复吃转化前的伤害类型。\n"
        "2. 加算池 vs 独立总增：所有「增加/提高(Increased)」属于同一个加算池 `(1 + Σ%)`；不同来源的「总增/额外提高(More)」属于独立乘法 `∏(1 + %)`。\n"
        "3. 1.0 法杖/长杖/法器前缀「法术伤害」在 PoE2 1.0 已改为独立总增 (More)，可作为手动 More 项提示。\n"
        "4. PoE2 异常状态（点燃/流血/中毒）基于击中伤害幅度推导，击中增伤池与「异常幅度/点燃幅度/中毒幅度」池互为独立乘区；点燃效率/持续加速/减抗易伤可用 factor_mul 或 more_each 表示。\n"
        "5. 盛怒(怒火/Rage)每层提供 +1% 独立总增攻击伤害 (More)，仅对攻击生效。\n"
        "6. 暴击期望乘区 (mode='crit_bucket') 遵循 `1 + eff_crit_chance × (crit_mult - 1)`，其中 PoE2 基础暴伤加成为 +100%，词条角色 role 可取 'base_crit' | 'inc_crit' | 'crit_bonus' | 'flat_crit_mult'。\n"
        "7. 召唤物只吃「召唤生物/盟友」伤害，绝不把人物自身法术/火焰伤害放进召唤物乘区。\n"
        "8. 输出必须是严格合法的单个 JSON 对象，不要包含任何 Markdown 围栏以外的废话。对于来自天赋树的词条 (kind='tree')，其 stat_key 必须逐字精确等于下方输入列表里的 stat_key！"
    )

    user_prompt = (
        f"请为以下 PoE2 1.0 角色构建最精确、直观的「自定义伤害乘区公式」：\n"
        f"- 主技能：{skill_q or '未指定（请结合职业/天赋推断）'}\n"
        f"- 职业 / 升华：{req.class_name or '未知'} / {req.ascendancy_name or '未选升华'}\n"
        f"- 当前公式参考：{req.current_formula_expr or '无'}\n"
        f"- 玩家补充说明：{req.user_hint or '无'}\n\n"
        + (f"{skill_ctx}\n\n" if skill_ctx else "")
        + (f"【本地知识库参考】\n{rag_snips}\n\n" if rag_snips else "")
        + "【玩家天赋树当前已点词条列表（kind='tree' 必须精确引用以下 stat_key）】\n"
        + ("\n".join(tree_lines) if tree_lines else "（当前暂未点天赋，可主要给推荐的手动乘区与常见天赋 stat_key 模板）")
        + "\n\n请严格返回如下 JSON 结构：\n"
        "{\n"
        '  "title": "简短公式名称（如：火焰风暴点燃乘区公式）",\n'
        '  "skill_name": "主技能名",\n'
        '  "damage_type": "伤害类型（如：火焰/点燃、闪电直击、物理近战）",\n'
        '  "base_value": 100,\n'
        '  "buckets": [\n'
        "    {\n"
        '      "id": "b_1",\n'
        '      "name": "乘区名称",\n'
        '      "mode": "inc_pool | more_each | factor_mul | crit_bucket",\n'
        '      "enabled": true,\n'
        '      "terms": [\n'
        '        {"id": "t_1", "kind": "tree", "label": "简短中文名", "stat_key": "精确复制上面的stat_key", "value": 0, "unit": "%", "role": "", "enabled": true},\n'
        '        {"id": "t_2", "kind": "manual", "label": "例如怒火/法杖总增/点燃效率", "stat_key": "", "value": 30, "unit": "%或×", "role": "", "enabled": true}\n'
        "      ]\n"
        "    }\n"
        "  ],\n"
        '  "explanation": "2-4 句话解释乘区划分逻辑、边际收益瓶颈与 1.0 避坑要点",\n'
        '  "excluded_stats": [{"label": "被排除的词条名", "reason": "为什么不纳入该技能公式"}]\n'
        "}"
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
                max_tokens=2600,
                temperature=0.15,
                timeout=50,
                stage="formula_ai_infer",
            )
        content = (((raw_json.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        parsed = extract_json_object(content)
        if not isinstance(parsed, dict) or not isinstance(parsed.get("buckets"), list):
            raise HTTPException(status_code=422, detail="AI 未返回有效的乘区公式结构，请补充主技能名后重试")

        clean_buckets = _sanitize_formula_buckets(parsed.get("buckets"))
        # 将 kind='tree' 的 stat_key 精确校准到用户传入的 tree_stats（并同步当前真实数值）
        for bk in clean_buckets:
            for tm in bk.get("terms") or []:
                if tm.get("kind") != "tree":
                    continue
                sk = tm.get("stat_key") or ""
                if sk in valid_stat_map:
                    tm["value"] = valid_stat_map[sk]["value"]
                    if valid_stat_map[sk]["unit"]:
                        tm["unit"] = valid_stat_map[sk]["unit"]
                elif valid_stat_map:
                    # 容错模糊匹配：若 AI 略微改写了模板，尝试按关键词回溯到精确 key
                    norm_sk = re.sub(r"[#%\s+]+", "", sk)
                    matched_k = next(
                        (vk for vk in valid_stat_map if norm_sk and (norm_sk in re.sub(r"[#%\s+]+", "", vk) or re.sub(r"[#%\s+]+", "", vk) in norm_sk)),
                        None,
                    )
                    if matched_k:
                        tm["stat_key"] = matched_k
                        tm["value"] = valid_stat_map[matched_k]["value"]

        base_val = _safe_float(parsed.get("base_value"), 100.0, lo=1.0, hi=1e8)
        ev = evaluate_damage_formula(base_val, clean_buckets)

        raw_excl = parsed.get("excluded_stats")
        excl_clean: list[dict[str, str]] = []
        if isinstance(raw_excl, list):
            for ex in raw_excl[:20]:
                if isinstance(ex, dict) and (ex.get("label") or ex.get("stat")):
                    excl_clean.append({
                        "label": str(ex.get("label") or ex.get("stat") or "")[:80],
                        "reason": str(ex.get("reason") or "不适用于当前伤害类型")[:180],
                    })

        usage_summary = budget.summary()
        if user is not None:
            cost_micro, _rem = settle_chat_usage(
                db,
                user_id=user.id,
                conversation_id=f"form-{request_id[:10]}",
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

        return {
            "ok": True,
            "source": "ai",
            "title": str(parsed.get("title") or f"{skill_q or '自定义'}伤害乘区公式").strip()[:120],
            "skill_name": str(parsed.get("skill_name") or skill_q).strip()[:80],
            "damage_type": str(parsed.get("damage_type") or "自定义").strip()[:48],
            "base_value": base_val,
            "buckets": clean_buckets,
            "formula_expr": ev["formula_expr"],
            "explanation": str(parsed.get("explanation") or "").strip()[:1200],
            "excluded_stats": excl_clean,
            "billing": billing_out,
        }
    except Exception as exc:
        db.rollback()
        err_txt = f"HTTP {exc.status_code}: {exc.detail}" if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
        budget.abort("workshop_diagnose", request_id, error_msg=err_txt)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"AI 推断伤害乘区失败：{exc}") from exc
    finally:
        guard.release(guard_key)
