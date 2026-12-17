"""PoE2 真实构筑数值计算引擎（PoB2 Core Calc Engine · 同步 PathOfBuilding-PoE2 v0.25.0+ / PoE2 1.0.0）

覆盖《流放之路 2》(1.0.0 正式版 & PoB2 v0.25.0+) 完整公式：
- 基础角色曲线：每级 +12 生命、+4 魔力、+6 命中；1 力量 = +2 生命；1 智慧 = +2 魔力；1 敏捷 = +6 命中；基础精魂 100；终局异界元素抗性惩罚 -60%；完整支持 1.0 全部 10 大基础职业（含决斗者、暗影）。
- 防御公式：PoE2 护甲减伤 PDR = Armour / (Armour + 10 * RawHit)（参考击中 2500，上限 90%，支持负护甲破甲）；闪避公式；PoB2 精确偏转公式（chanceToNotDeflect = acc / (acc + defl * 0.12) * 150 - 50，减伤 40%，上限 95%）；格挡默认上限 50%；抗性上限 75%（最高 90%）；混沌击中对 ES 造成 2× 双倍伤害；异灵之体 CI / 心灵升华 MoM / 异能魔力 EB / 钢铁反射 IR / 拥抱黑夜（夜卫 Nightguard）/ 凋零崩解 / 奥法箭术 / 1.0 重做苦痛灵曲 等基石自动生效。
- 进攻与 1.0 战斗机制：支持 1.0 法杖/长杖/法器「总增法术伤害」前缀与全部独立 MORE 乘区；支持 1.0 附加攻击时间 (`Added Attack Time`) 攻速模型与双持平均攻速；支持 PoB2 v0.25.0 同步的 1.0 战斗减益公式（死亡凋零 +5%/层 DoT 易伤、暴击弱点 +1%/层最终暴击率上限 10 层 8s、必爆重掷 -50% 暴伤、完全粉碎护甲 +25% 物理易伤 15s、曝露 -30% 元素抗性、流血 30%/s 8s、中毒 20%/s 4s、点燃 20%/s 5s、PoE2 1s 偷取算法）。
- 供三端共用：1) 天赋盘手动点天赋实时重算；2) PoB2 角色导入全属性计算；3) AI 构筑师工具直算校验。
"""
from __future__ import annotations

import math
import re
from typing import Any

from server.atlas import get_atlas_db

# PoE2 1.0.0 全 10 大基础职业初始属性（中英文映射）
_CLASS_BASE_ATTRS: dict[str, tuple[int, int, int]] = {
    "战士": (15, 7, 7),
    "Warrior": (15, 7, 7),
    "野蛮人": (15, 7, 7),
    "Marauder": (15, 7, 7),
    "游侠": (7, 15, 7),
    "Ranger": (7, 15, 7),
    "女巫": (7, 7, 15),
    "Witch": (7, 7, 15),
    "魔巫": (7, 7, 15),
    "Sorceress": (7, 7, 15),
    "武僧": (7, 11, 11),
    "行者": (7, 11, 11),
    "Monk": (7, 11, 11),
    "佣兵": (11, 11, 7),
    "Mercenary": (11, 11, 7),
    "女猎手": (7, 15, 7),
    "Huntress": (7, 15, 7),
    "德鲁伊": (11, 7, 11),
    "Druid": (11, 7, 11),
    # 1.0.0 新增职业：决斗者 (力敏) & 暗影 (敏智)
    "决斗者": (11, 11, 7),
    "Duelist": (11, 11, 7),
    "暗影": (7, 11, 11),
    "Shadow": (7, 11, 11),
    "圣堂武僧": (11, 7, 11),
    "Templar": (11, 7, 11),
}

# PoB2 v0.25.0 (src/Data/Misc.lua) / PoE2 1.0.0 官方基础常数表
V1_0_MECHANICS_CONSTANTS: dict[str, Any] = {
    "pob2_sync_version": "v0.25.0+1.0-export",
    "armour_ratio": 10,
    "deflection_dmg_reduction_pct": 40.0,
    "deflection_chance_cap_pct": 95.0,
    "block_base_cap_pct": 50.0,
    "base_crit_damage_bonus_pct": 100.0,
    "withered_dot_taken_per_stack_pct": 5.0,
    "withered_max_stacks": 10,
    "critical_weakness_final_crit_per_stack_pct": 1.0,
    "critical_weakness_max_stacks": 10,
    "critical_weakness_duration_sec": 8.0,
    "inevitable_crit_reroll_penalty_pct": -50.0,
    "fully_broken_armour_phys_taken_pct": 25.0,
    "fully_broken_armour_duration_sec": 15.0,
    "exposure_default_res_pct": -30.0,
    "bleed_base_pct_per_sec": 30.0,
    "bleed_duration_monster_sec": 8.0,
    "bleed_duration_player_sec": 5.0,
    "poison_base_pct_per_sec": 20.0,
    "poison_duration_sec": 4.0,
    "ignite_base_pct_per_sec": 20.0,
    "ignite_duration_sec": 5.0,
    "impale_max_stacks": 20,
    "leech_base_duration_sec": 1.0,
    "leech_effective_max_dmg": 40000,
    "max_charm_slots": 6,
    "weapon_sets": 3,
    "opening_blows_life_pct": {"normal": 65, "magic": 80, "rare": 90, "unique": 95},
}

# 纯点天赋未选技能时，按职业给一个合理的代表预览技能，确保点每一点天赋都能看到真实 DPS 变动
_CLASS_DEFAULT_SKILL: dict[str, str] = {
    "魔巫": "电球",
    "Sorceress": "电球",
    "女巫": "混沌箭",
    "Witch": "混沌箭",
    "游侠": "闪电箭",
    "Ranger": "闪电箭",
    "女猎手": "闪电长矛",
    "Huntress": "闪电长矛",
    "佣兵": "闪电箭",
    "Mercenary": "闪电箭",
    "战士": "裂地重击",
    "Warrior": "裂地重击",
    "武僧": "幽寒打",
    "行者": "幽寒打",
    "Monk": "幽寒打",
    "德鲁伊": "火焰风暴",
    "Druid": "火焰风暴",
    "决斗者": "剑挥砍",
    "Duelist": "剑挥砍",
    "暗影": "毒蛇打击",
    "Shadow": "毒蛇打击",
}

_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
_RANGE_RE = re.compile(r"\(?\s*(\d+(?:\.\d+)?)\s*[—\-–~]\s*(\d+(?:\.\d+)?)\s*\)?")


def _interp_range(text: str, level: int = 20) -> list[float]:
    """从 PoE2 宝石文案 '(5—226) - (8—339)' 中按技能等级(1..20)插值出 min/max 数值。"""
    lv = max(1, min(30, int(level or 20)))
    ratio = (min(lv, 20) - 1) / 19.0
    out: list[float] = []
    for m in _RANGE_RE.finditer(text):
        lo, hi = float(m.group(1)), float(m.group(2))
        val = lo + (hi - lo) * ratio
        if lv > 20:
            # PoE2 20 级以上每 +1 级约 11.5% 指数成长
            val *= (1.115 ** (lv - 20))
        out.append(val)
    return out


def _first_num(text: str) -> float:
    m = _NUM_RE.search(text or "")
    return float(m.group(1)) if m else 0.0


def _avg_range_or_num(text: str) -> float:
    m = _RANGE_RE.search(text or "")
    if m:
        return (float(m.group(1)) + float(m.group(2))) / 2.0
    return _first_num(text)


def _strip_markup(s: str) -> str:
    # 将 raw_tree_cn 样式的 [Fire|火焰] 清理为 火焰
    return re.sub(r"\[[^|\]]+\|([^\]]+)\]", r"\1", str(s or "")).strip()


def _find_skill_record(atlas, name: str) -> dict[str, Any] | None:
    if not name:
        return None
    q = name.strip().lower()
    exact = None
    partial = None
    for s in atlas.skills:
        nm = (s.get("name") or "").strip().lower()
        en = (s.get("english_name") or "").strip().lower()
        if nm == q or en == q:
            exact = s
            break
        if not partial and (q in nm or q in en):
            partial = s
    return exact or partial


def _extract_skill_profile(atlas, skill_name: str, gem_level: int = 20) -> dict[str, Any]:
    """从 AtlasDB.skills 提取技能基础伤害、标签、暴击率、施放/攻击时间与辅助联动类型。"""
    rec = _find_skill_record(atlas, skill_name)
    if not rec:
        # 兜底法术模板
        return {
            "name": skill_name or "电球",
            "english_name": "",
            "is_attack": False,
            "is_spell": True,
            "tags": ["法术", "闪电", "投射物"],
            "base_min": 42.0 * (1.115 ** max(0, gem_level - 10)),
            "base_max": 195.0 * (1.115 ** max(0, gem_level - 10)),
            "dmg_type": "闪电",
            "attack_dmg_pct": 100.0,
            "cast_time": 0.65,
            "base_crit": 9.0,
            "level": gem_level,
        }

    tags_str = f"{rec.get('type_line') or ''} {rec.get('tags') or ''}"
    tags = [t.strip() for t in re.split(r"[,，\s/]+", tags_str) if t.strip()]
    is_attack = "攻击" in tags_str or "Attack" in tags_str
    is_spell = ("法术" in tags_str or "Spell" in tags_str) and not is_attack

    cast_time = 0.70
    added_attack_time = 0.0
    base_crit = 7.0
    attack_dmg_pct = 135.0
    for prop in rec.get("properties") or []:
        p = _strip_markup(prop)
        if "附加攻击时间" in p or "Added Attack Time" in p:
            v = _first_num(p)
            if v > 0:
                added_attack_time = v
        elif "施放时间" in p or "攻击时间" in p:
            v = _first_num(p)
            if v > 0:
                cast_time = v
        elif "暴击率" in p:
            v = _first_num(p)
            if v > 0:
                base_crit = v
        elif "攻击伤害" in p:
            vals = _interp_range(p, gem_level)
            attack_dmg_pct = vals[0] if vals else (_first_num(p) or attack_dmg_pct)

    base_min, base_max = 0.0, 0.0
    dmg_type = "物理"
    dmg_hits: list[tuple[float, float, str]] = []
    for line in rec.get("explicit_mods") or []:
        ln = _strip_markup(line)
        m = re.search(r"造成\s*(.+?)\s*(物理|火焰|冰霜|闪电|混沌)伤害", ln)
        if m:
            vals = _interp_range(m.group(1), gem_level)
            if len(vals) >= 2:
                dmg_hits.append((vals[0], vals[1], m.group(2)))
            else:
                nums = [float(x) for x in _NUM_RE.findall(m.group(1))]
                if len(nums) >= 2:
                    dmg_hits.append((nums[0], nums[1], m.group(2)))
        elif "攻击伤害" in ln and is_attack:
            vals = _interp_range(ln, gem_level)
            if vals:
                attack_dmg_pct = max(attack_dmg_pct, vals[0])
    if dmg_hits:
        # 优先选择与技能标签一致的主伤害行（避免把 PoE2 灌注变体伤害叠加两次）
        preferred = next((h for h in dmg_hits if h[2] in tags_str), dmg_hits[0])
        base_min, base_max, dmg_type = preferred

    if not is_attack and base_max <= 0:
        # 持续伤害 / 召唤 / 特殊技能给出合理等级基线
        scale = 1.115 ** max(0, gem_level - 1)
        base_min, base_max = 26.0 * scale, 48.0 * scale
        for el in ("火焰", "冰霜", "闪电", "混沌", "物理"):
            if el in tags_str:
                dmg_type = el
                break

    return {
        "name": rec.get("name") or skill_name,
        "english_name": rec.get("english_name") or "",
        "is_attack": is_attack,
        "is_spell": is_spell or not is_attack,
        "tags": tags,
        "base_min": round(base_min, 1),
        "base_max": round(base_max, 1),
        "dmg_type": dmg_type,
        "attack_dmg_pct": round(attack_dmg_pct, 1),
        "cast_time": max(0.15, cast_time),
        "added_attack_time": round(added_attack_time, 3),
        "base_crit": base_crit,
        "level": gem_level,
    }


def _collect_item_local_and_global(atlas, item: dict[str, Any]) -> tuple[dict[str, float], list[str]]:
    """计算单件穿戴装备的本地基础防御/武器属性，并返回全局词缀列表。"""
    slot = str(item.get("slot") or "")
    base_name = str(item.get("base") or item.get("base_name") or "").strip()
    cat = str(item.get("category") or "")
    quality = float(item.get("quality") or 0)
    qual_mult = 1.0 + max(0.0, quality) / 100.0

    # 从底材库反查底材基础属性
    base_rec = None
    if base_name:
        bn_l = base_name.lower()
        for b in atlas.bases:
            if (b.get("name") or "").lower() == bn_l or (b.get("name_en") or "").lower() == bn_l:
                base_rec = b
                break

    lines: list[str] = []
    # 严防 PoB2 解析后的装备同时携带 explicits 与 prefixes/suffixes 导致词缀双算！
    exp_keys = ("explicits", "explicit_mods", "unique_mods") if (item.get("explicits") or item.get("explicit_mods")) else ("prefixes", "suffixes", "unique_mods")
    for k in ("implicits", "implicit_mods") + exp_keys:
        for entry in item.get(k) or []:
            if isinstance(entry, dict):
                txt = entry.get("text") or entry.get("rolled_text") or entry.get("template_text") or ""
            else:
                txt = str(entry or "")
            txt = _strip_markup(txt)
            if txt:
                lines.append(txt)
    for r in item.get("runes") or []:
        if isinstance(r, dict) and r.get("text"):
            lines.append(_strip_markup(r["text"]))
    if item.get("vaal_enchant"):
        lines.append(_strip_markup(item["vaal_enchant"]))

    is_armour = any(k in (slot + cat + (base_rec.get("group") or "" if base_rec else "")) for k in ("护甲", "胸甲", "头盔", "手套", "鞋子", "盾", "法器", "轻盾", "防具", "副手"))
    is_weapon = ("主手" in slot or "武器" in slot or any(k in (cat + (base_rec.get("group") or "" if base_rec else "")) for k in ("武器", "锤", "斧", "剑", "弓", "弩", "细杖", "长矛", "法杖", "长杖", "节杖", "爪", "匕首")))

    metrics = (base_rec.get("_metrics") or {}) if base_rec else {}
    st = (base_rec.get("stats") or {}) if base_rec else {}
    local_out: dict[str, float] = {
        "armour": 0.0, "evasion": 0.0, "es": 0.0, "block": 0.0, "spirit": 0.0,
        "weapon_avg": 0.0, "weapon_aps": 0.0, "weapon_crit": 0.0,
    }
    global_lines: list[str] = []

    b_arm = float(metrics.get("armour") or 0)
    b_eva = float(metrics.get("evasion") or 0)
    b_es = float(metrics.get("es") or 0)
    b_blk = float(metrics.get("block") or 0)
    b_spi = float(metrics.get("spirit") or 0)

    loc_arm_f, loc_arm_p = 0.0, 0.0
    loc_eva_f, loc_eva_p = 0.0, 0.0
    loc_es_f, loc_es_p = 0.0, 0.0
    loc_blk_p, loc_spi_p = 0.0, 0.0

    # 武器本地解析
    b_phys_m = _RANGE_RE.search(st.get("物理伤害", "")) if st else None
    w_pmin = float(b_phys_m.group(1)) if b_phys_m else 0.0
    w_pmax = float(b_phys_m.group(2)) if b_phys_m else 0.0
    w_aps = float(metrics.get("aps") or 0)
    w_crit = float(metrics.get("crit") or 0)
    w_pflat_lo, w_pflat_hi, w_pinc = 0.0, 0.0, 0.0
    w_ele_avg = 0.0
    w_aps_inc, w_crit_flat, w_crit_inc = 0.0, 0.0, 0.0
    is_caster_wep = any(k in (base_name + cat) for k in ("法杖", "长杖", "权杖", "Wand", "Staff", "Sceptre"))

    for ln in lines:
        consumed_local = False
        if is_armour:
            if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*护甲", ln)):
                loc_arm_f += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"\+(\d+(?:\.\d+)?)\s*闪避值?", ln)):
                loc_eva_f += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"\+(\d+(?:\.\d+)?)\s*(?:最大)?能量护盾", ln)):
                loc_es_f += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"护甲.*?提高\s*(\d+(?:\.\d+)?)%", ln)):
                loc_arm_p += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"闪避值?.*?提高\s*(\d+(?:\.\d+)?)%", ln)):
                loc_eva_p += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"能量护盾.*?提高\s*(\d+(?:\.\d+)?)%", ln)):
                loc_es_p += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"格挡几率提高\s*(\d+(?:\.\d+)?)%", ln)):
                loc_blk_p += float(m.group(1)); consumed_local = True
        if is_weapon and not is_caster_wep and w_aps > 0:
            if (m := re.search(r"附加\s*(\d+(?:\.\d+)?)\s*[-–—~到至]\s*(\d+(?:\.\d+)?)\s*点?(物理|火焰|冰霜|闪电|混沌)伤害", ln)):
                lo, hi, el = float(m.group(1)), float(m.group(2)), m.group(3)
                if el == "物理":
                    w_pflat_lo += lo; w_pflat_hi += hi
                else:
                    w_ele_avg += (lo + hi) / 2.0
                consumed_local = True
            elif (m := re.search(r"物理伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
                w_pinc += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"攻击速度提高\s*(\d+(?:\.\d+)?)%", ln)):
                w_aps_inc += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"暴击率\s*\+\s*(\d+(?:\.\d+)?)%", ln)):
                w_crit_flat += float(m.group(1)); consumed_local = True
            elif (m := re.search(r"暴击率提高\s*(\d+(?:\.\d+)?)%", ln)):
                w_crit_inc += float(m.group(1)); consumed_local = True
        if b_spi > 0 and (m := re.search(r"精魂提高\s*(\d+(?:\.\d+)?)%", ln)):
            loc_spi_p += float(m.group(1)); consumed_local = True

        if not consumed_local:
            global_lines.append(ln)

    if is_armour:
        if b_arm > 0 or loc_arm_f > 0:
            local_out["armour"] = (b_arm + loc_arm_f) * (1.0 + loc_arm_p / 100.0) * qual_mult
        if b_eva > 0 or loc_eva_f > 0:
            local_out["evasion"] = (b_eva + loc_eva_f) * (1.0 + loc_eva_p / 100.0) * qual_mult
        if b_es > 0 or loc_es_f > 0:
            local_out["es"] = (b_es + loc_es_f) * (1.0 + loc_es_p / 100.0) * qual_mult
        if b_blk > 0:
            local_out["block"] = min(75.0, b_blk * (1.0 + loc_blk_p / 100.0))
    if b_spi > 0:
        local_out["spirit"] = b_spi * (1.0 + loc_spi_p / 100.0) * (qual_mult if is_caster_wep else 1.0)
    if is_weapon and not is_caster_wep and w_aps > 0:
        p_avg = (((w_pmin + w_pflat_lo) + (w_pmax + w_pflat_hi)) / 2.0) * (1.0 + w_pinc / 100.0) * qual_mult
        local_out["weapon_avg"] = p_avg + w_ele_avg
        local_out["weapon_aps"] = w_aps * (1.0 + w_aps_inc / 100.0)
        local_out["weapon_crit"] = (w_crit + w_crit_flat) * (1.0 + w_crit_inc / 100.0)

    # 若装备本身携带游戏内直接导出的 properties（如剪贴板直接复制的已计算物理/元素伤/攻速/护甲/闪避/护盾），优先以其真实面板兜底/覆盖
    props = item.get("properties") or []
    if props:
        p_arm = p_eva = p_es = p_blk = p_spi = 0.0
        p_dmg_avg = 0.0
        p_aps = 0.0
        p_crit = 0.0
        p_reload = 0.0
        for pln in props:
            ps = _strip_markup(str(pln or ""))
            if not ps:
                continue
            if re.match(r"^(?:护甲|Armour)\s*[:：]", ps, re.I):
                p_arm = max(p_arm, _first_num(ps))
            elif re.match(r"^(?:闪避值?|閃避值?|Evasion Rating|Evasion)\s*[:：]", ps, re.I):
                p_eva = max(p_eva, _first_num(ps))
            elif re.match(r"^(?:能量护盾|能量護盾|Energy Shield)\s*[:：]", ps, re.I):
                p_es = max(p_es, _first_num(ps))
            elif re.match(r"^(?:格挡几率|格擋機率|Block chance)\s*[:：]", ps, re.I):
                p_blk = max(p_blk, _first_num(ps))
            elif re.match(r"^(?:精魂|Spirit)\s*[:：]", ps, re.I):
                p_spi = max(p_spi, _first_num(ps))
            elif re.match(r"^(?:物理伤害|物理傷害|元素伤害|元素傷害|火焰伤害|火焰傷害|冰霜伤害|冰冷伤害|闪电伤害|閃電傷害|混沌伤害|混沌傷害|Physical Damage|Elemental Damage|Fire Damage|Cold Damage|Lightning Damage|Chaos Damage)\s*[:：]", ps, re.I):
                for rm in _RANGE_RE.finditer(ps):
                    p_dmg_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
            elif re.match(r"^(?:每秒攻击次数|每秒攻擊次數|攻击速度|Attacks per Second)\s*[:：]", ps, re.I):
                p_aps = max(p_aps, _first_num(ps))
            elif re.match(r"^(?:暴击率|暴擊率|基础暴击率|Critical Hit Chance)\s*[:：]", ps, re.I):
                p_crit = max(p_crit, _first_num(ps))
            elif re.match(r"^(?:装填时间|裝填時間|Reload Time)\s*[:：]", ps, re.I):
                p_reload = max(p_reload, _first_num(ps))
        if p_arm > 0:
            local_out["armour"] = p_arm
        if p_eva > 0:
            local_out["evasion"] = p_eva
        if p_es > 0:
            local_out["es"] = p_es
        if p_blk > 0:
            local_out["block"] = p_blk
        if p_spi > 0:
            local_out["spirit"] = p_spi
        if p_dmg_avg > 0 and not is_caster_wep:
            local_out["weapon_avg"] = p_dmg_avg
            local_out["weapon_aps"] = p_aps if p_aps > 0 else (local_out["weapon_aps"] or (round(1.0 / max(0.35, p_reload), 2) if p_reload > 0 else 1.4))
            local_out["weapon_crit"] = p_crit if p_crit > 0 else (local_out["weapon_crit"] or 5.0)

    return local_out, global_lines


def calculate_pob2_build(
    *,
    class_name: str = "",
    ascendancy_name: str = "",
    level: int = 90,
    main_node_ids: list[str] | None = None,
    asc_node_ids: list[str] | None = None,
    anoint_node_id: str = "",
    equipment: list[dict[str, Any]] | None = None,
    jewels: list[dict[str, Any]] | None = None,
    skills: list[dict[str, Any]] | None = None,
    selected_skill: str = "",
    extra_stat_lines: list[str] | None = None,
    combat_config: dict[str, Any] | None = None,
    variant_choices: dict[str, str] | None = None,
) -> dict[str, Any]:
    """实时计算 PoE2 1.0.0 构筑的完整伤害、防御、有效生命 EHP、抗性与属性面板（同步 PoB2 v0.25.0+）。"""
    atlas = get_atlas_db()
    nodes_by_id = atlas.passive_view(class_name.strip(), ascendancy_name.strip())
    cfg = dict(combat_config or {})

    lv = max(1, min(100, int(level or 90)))
    base_str, base_dex, base_int = _CLASS_BASE_ATTRS.get(class_name.strip(), (10, 10, 10))

    # 1) 汇总所有天赋节点、升华与涂油词缀
    all_node_ids: list[str] = []
    seen_nid: set[str] = set()
    for raw_id in [*(main_node_ids or []), *(asc_node_ids or []), *([anoint_node_id] if anoint_node_id else [])]:
        sid = str(raw_id or "").strip()
        if sid and sid not in seen_nid:
            seen_nid.add(sid)
            all_node_ids.append(sid)

    passive_lines: list[str] = []
    keystones: list[str] = []
    notables_count = 0
    v_choices = {str(k): str(v) for k, v in (variant_choices or {}).items() if v}
    for nid in all_node_ids:
        node = nodes_by_id.get(nid)
        if not node:
            continue
        if node.get("is_keystone") or node.get("isKeystone") or node.get("node_type") == "基石天赋":
            keystones.append(node.get("name") or nid)
        if node.get("is_notable") or node.get("isNotable") or node.get("node_type") == "核心天赋":
            notables_count += 1
        variants = node.get("variants") or []
        if variants:
            # 多选升华大点：只汇总基础词条 + 用户选定的那一个分支，绝不把所有互斥分支累加在一起
            for st in node.get("stats") or []:
                ln = _strip_markup(st)
                if ln and not ln.startswith(("多选一升华节点", "选项 ")):
                    passive_lines.append(ln)
            chosen_eff = v_choices.get(nid)
            chosen_obj = next((vo for vo in variants if str(vo.get("effect")) == chosen_eff), None)
            if chosen_obj:
                for st in chosen_obj.get("stats") or []:
                    ln = _strip_markup(st)
                    if ln:
                        passive_lines.append(ln)
        else:
            for st in node.get("stats") or []:
                ln = _strip_markup(st)
                if ln:
                    passive_lines.append(ln)

    # 2) 汇总全身装备（先算本地护甲/闪避/ES/武器DPS，再汇入全局词缀；自动忽略副武器组 Swap 避免双算，双持攻击武器按 1.0 规则取平均攻速）
    gear_armour = 0.0
    gear_evasion = 0.0
    gear_es = 0.0
    helmet_es = 0.0
    gear_block = 0.0
    gear_spirit = 0.0
    active_weapons: list[tuple[float, float, float]] = []
    gear_global_lines: list[str] = []

    for it in equipment or []:
        if not isinstance(it, dict):
            continue
        slot_s = str(it.get("slot") or "")
        if any(sw in slot_s for sw in ("Swap", "副武器组", "武器组 II", "武器组 III", "Set 2", "Set 3")):
            continue
        loc, gl = _collect_item_local_and_global(atlas, it)
        gear_armour += loc["armour"]
        gear_evasion += loc["evasion"]
        gear_es += loc["es"]
        if "头盔" in slot_s or "Helmet" in slot_s:
            helmet_es += loc["es"]
        gear_block = max(gear_block, loc["block"])
        gear_spirit += loc["spirit"]
        if loc["weapon_avg"] > 0 and loc["weapon_aps"] > 0:
            active_weapons.append((loc["weapon_avg"], loc["weapon_aps"], loc["weapon_crit"]))
        gear_global_lines.extend(gl)

    # 1.0 天赋「欺诈面具」：已装备头盔每拥有 1 点物品能量护盾，提供 +1 基础闪避值
    if helmet_es > 0 and any("头盔每拥有" in ln and "能量护盾" in ln and "闪避" in ln for ln in passive_lines):
        gear_evasion += helmet_es

    if len(active_weapons) >= 2:
        # PoE2 1.0.0 双持规则：同时双武器击中统一取两把武器平均攻速与均伤
        main_weapon_avg = sum(w[0] for w in active_weapons[:2]) / 2.0
        main_weapon_aps = sum(w[1] for w in active_weapons[:2]) / 2.0
        main_weapon_crit = sum(w[2] for w in active_weapons[:2]) / 2.0
    elif len(active_weapons) == 1:
        main_weapon_avg, main_weapon_aps, main_weapon_crit = active_weapons[0]
    else:
        main_weapon_avg = main_weapon_aps = main_weapon_crit = 0.0

    for jw in jewels or []:
        if not isinstance(jw, dict):
            continue
        jw_keys = ("implicits", "explicits") if jw.get("explicits") else ("implicits", "prefixes", "suffixes")
        for k in jw_keys:
            for entry in jw.get(k) or []:
                txt = entry.get("text") if isinstance(entry, dict) else str(entry or "")
                txt = _strip_markup(txt)
                if txt:
                    gear_global_lines.append(txt)

    # 3) 解析全局属性桶（天赋 + 装备全局 + 珠宝 + 额外词缀），统一兼容简中与 1.0 poe2db 词序（增加 X% Y / 偏斜值 / 冰冷 / 智能）
    raw_global_lines = passive_lines + gear_global_lines + [_strip_markup(x) for x in (extra_stat_lines or []) if x]
    all_global_lines: list[str] = []
    for raw_ln in raw_global_lines:
        for sub_ln in str(raw_ln).splitlines():
            s = sub_ln.strip()
            if not s:
                continue
            s = (
                s.replace("冰冷", "冰霜")
                .replace("偏斜值", "偏转值")
                .replace("智能", "智慧")
                .replace("获得等同于", "获得相当于")
                .replace("获得等同", "获得相当于")
                .replace("生命上限", "最大生命")
                .replace("魔力上限", "最大魔力")
                .replace("能量护盾上限", "最大能量护盾")
                .replace("护甲值和闪避值", "护甲和闪避值")
                .replace("弓类技能伤害提高", "投射物伤害提高")
            )
            # 统一将「增加 20% 闪避值 / 移动速度 / 攻击速度 / 暴击伤害加成...」改写为标准后缀式「...提高 20%」
            m_inc = re.match(r"^(?:移动时)?增加\s*(\d+(?:\.\d+)?)%\s*(.+)$", s)
            if m_inc:
                pct_s, subj = m_inc.group(1), m_inc.group(2).strip()
                if "移动时" in s and "闪避" in subj:
                    all_global_lines.append(f"闪避值提高 {pct_s}%")
                elif "技能速度" in subj:
                    all_global_lines.append(f"攻击速度提高 {pct_s}%")
                    all_global_lines.append(f"施法速度提高 {pct_s}%")
                elif "暴击伤害加成" in subj and "对你的击中" not in s:
                    all_global_lines.append(f"暴击伤害加成提高 {pct_s}%")
                elif "弓" in subj and "伤害" in subj:
                    all_global_lines.append(f"投射物伤害提高 {pct_s}%")
                else:
                    all_global_lines.append(f"{subj}提高 {pct_s}%")
            elif "获得相当于" in s and "闪避值的偏转值" in s:
                m_df = re.search(r"(\d+(?:\.\d+)?)%\s*闪避值的偏转值", s)
                if m_df:
                    all_global_lines.append(f"获得相当于闪避值 {m_df.group(1)}% 的偏转值")
                else:
                    all_global_lines.append(s)
            elif (m_dual := re.search(r"\+(\d+)\s*点?(力量|敏捷|智慧)与(力量|敏捷|智慧)", s)):
                v_d = m_dual.group(1)
                all_global_lines.append(f"+{v_d} {m_dual.group(2)}")
                all_global_lines.append(f"+{v_d} {m_dual.group(3)}")
            else:
                all_global_lines.append(s)

    acc = {
        "str_flat": 0.0, "dex_flat": 0.0, "int_flat": 0.0,
        "str_inc": 0.0, "dex_inc": 0.0, "int_inc": 0.0,
        "life_flat": 0.0, "life_inc": 0.0,
        "mana_flat": 0.0, "mana_inc": 0.0,
        "es_flat": 0.0, "es_inc": 0.0,
        "armour_flat": 0.0, "armour_inc": 0.0,
        "evasion_flat": 0.0, "evasion_inc": 0.0,
        "spirit_flat": 0.0, "spirit_inc": 0.0,
        "block_flat": 0.0, "block_inc": 0.0, "max_block_add": 0.0,
        "deflection_from_eva_pct": 0.0,
        "fire_res": 0.0, "cold_res": 0.0, "light_res": 0.0, "chaos_res": 0.0,
        "max_fire_res": 0.0, "max_cold_res": 0.0, "max_light_res": 0.0, "max_chaos_res": 0.0,
        "move_speed": 0.0,
        "inc_all": 0.0, "inc_spell": 0.0, "inc_attack": 0.0,
        "inc_proj": 0.0, "inc_area": 0.0, "inc_melee": 0.0,
        "inc_phys": 0.0, "inc_fire": 0.0, "inc_cold": 0.0, "inc_light": 0.0,
        "inc_ele": 0.0, "inc_chaos": 0.0, "inc_minion": 0.0, "inc_dot": 0.0,
        "gain_extra": 0.0,
        "cast_speed": 0.0, "atk_speed": 0.0,
        "crit_chance_inc": 0.0, "crit_chance_flat": 0.0, "crit_bonus": 0.0,
        "skill_level_all": 0, "skill_level_spell": 0, "skill_level_proj": 0,
        "skill_level_melee": 0, "skill_level_fire": 0, "skill_level_cold": 0,
        "skill_level_light": 0, "skill_level_chaos": 0, "skill_level_minion": 0,
        "ele_pen": 0.0,
        "flat_spell_dmg": 0.0, "flat_atk_dmg": 0.0,
    }
    more_mults: list[tuple[str, float]] = []
    # 1.0 独立总增（MORE）词缀池（含法杖/长杖/法器新前缀「法术伤害总增 X%」及元素/物理/混沌/攻击/全局总增）
    gear_more_buckets: dict[str, float] = {
        "all": 1.0, "spell": 1.0, "attack": 1.0, "phys": 1.0,
        "fire": 1.0, "cold": 1.0, "light": 1.0, "ele": 1.0, "chaos": 1.0, "dot": 1.0,
    }

    for ln in all_global_lines:
        # 跳过“对你的击中...”这类负面受击减免误判为自身暴伤
        if ln.startswith("对你的击中"):
            continue
        # 属性
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*(?:全属性|所有属性)", ln)):
            v = float(m.group(1)); acc["str_flat"] += v; acc["dex_flat"] += v; acc["int_flat"] += v
        elif (m := re.search(r"(?:全属性|所有属性)提高\s*(\d+(?:\.\d+)?)%", ln)):
            v = float(m.group(1)); acc["str_inc"] += v; acc["dex_inc"] += v; acc["int_inc"] += v
        else:
            if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*力量", ln)): acc["str_flat"] += float(m.group(1))
            if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*敏捷", ln)): acc["dex_flat"] += float(m.group(1))
            if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*智慧", ln)): acc["int_flat"] += float(m.group(1))
            if (m := re.search(r"力量提高\s*(\d+(?:\.\d+)?)%", ln)): acc["str_inc"] += float(m.group(1))
            if (m := re.search(r"敏捷提高\s*(\d+(?:\.\d+)?)%", ln)): acc["dex_inc"] += float(m.group(1))
            if (m := re.search(r"智慧提高\s*(\d+(?:\.\d+)?)%", ln)): acc["int_inc"] += float(m.group(1))

        # 生命 / 魔力 / 精魂 / 防御全局
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*最大生命", ln)): acc["life_flat"] += float(m.group(1))
        if (m := re.search(r"最大生命提高\s*(\d+(?:\.\d+)?)%", ln)): acc["life_inc"] += float(m.group(1))
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*最大魔力", ln)): acc["mana_flat"] += float(m.group(1))
        if (m := re.search(r"最大魔力提高\s*(\d+(?:\.\d+)?)%", ln)): acc["mana_inc"] += float(m.group(1))
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*精魂", ln)): acc["spirit_flat"] += float(m.group(1))
        if (m := re.search(r"精魂(?:上限)?提高\s*(\d+(?:\.\d+)?)%", ln)): acc["spirit_inc"] += float(m.group(1))
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*(?:最大)?能量护盾", ln)): acc["es_flat"] += float(m.group(1))
        if (m := re.search(r"(?:最大)?能量护盾(?:上限)?提高\s*(\d+(?:\.\d+)?)%", ln)): acc["es_inc"] += float(m.group(1))
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*护甲", ln)): acc["armour_flat"] += float(m.group(1))
        if (m := re.search(r"护甲(?:值)?提高\s*(\d+(?:\.\d+)?)%", ln)): acc["armour_inc"] += float(m.group(1))
        if (m := re.search(r"\+(\d+(?:\.\d+)?)\s*闪避值?", ln)): acc["evasion_flat"] += float(m.group(1))
        if (m := re.search(r"闪避值?提高\s*(\d+(?:\.\d+)?)%", ln)): acc["evasion_inc"] += float(m.group(1))
        if (m := re.search(r"护甲和能量护盾提高\s*(\d+(?:\.\d+)?)%", ln)):
            v = float(m.group(1)); acc["armour_inc"] += v; acc["es_inc"] += v
        if (m := re.search(r"闪避值和能量护盾提高\s*(\d+(?:\.\d+)?)%", ln)):
            v = float(m.group(1)); acc["evasion_inc"] += v; acc["es_inc"] += v
        if (m := re.search(r"护甲和闪避值?提高\s*(\d+(?:\.\d+)?)%", ln)):
            v = float(m.group(1)); acc["armour_inc"] += v; acc["evasion_inc"] += v
        if (m := re.search(r"格挡几率提高\s*(\d+(?:\.\d+)?)%", ln)): acc["block_inc"] += float(m.group(1))
        if (m := re.search(r"最大格挡几率\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*最大格挡几率", ln)):
            acc["max_block_add"] += float(m.group(1))
        elif (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*格挡几率", ln)): acc["block_flat"] += float(m.group(1))
        if (m := re.search(r"获得相当于闪避值\s*(\d+(?:\.\d+)?)%\s*的偏转值", ln)):
            acc["deflection_from_eva_pct"] += float(m.group(1))
        if (m := re.search(r"移动速度提高\s*(\d+(?:\.\d+)?)%", ln)): acc["move_speed"] += float(m.group(1))

        # 抗性与最大抗性
        if (m := re.search(r"(?:全元素抗性\s*\+\s*(\d+(?:\.\d+)?)%|\+(\d+(?:\.\d+)?)%\s*全元素抗性)", ln)):
            v = float(m.group(1) or m.group(2))
            acc["fire_res"] += v; acc["cold_res"] += v; acc["light_res"] += v
        elif (m := re.search(r"最大(?:所有)?元素抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*最大(?:所有)?元素抗性", ln)):
            v = float(m.group(1))
            acc["max_fire_res"] += v; acc["max_cold_res"] += v; acc["max_light_res"] += v
        else:
            if (m := re.search(r"最大火焰抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*最大火焰抗性", ln)):
                acc["max_fire_res"] += float(m.group(1))
            elif (m := re.search(r"火焰抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*火焰抗性", ln)):
                acc["fire_res"] += float(m.group(1))
            if (m := re.search(r"最大冰霜抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*最大冰霜抗性", ln)):
                acc["max_cold_res"] += float(m.group(1))
            elif (m := re.search(r"冰霜抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*冰霜抗性", ln)):
                acc["cold_res"] += float(m.group(1))
            if (m := re.search(r"最大闪电抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*最大闪电抗性", ln)):
                acc["max_light_res"] += float(m.group(1))
            elif (m := re.search(r"闪电抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*闪电抗性", ln)):
                acc["light_res"] += float(m.group(1))
            if (m := re.search(r"最大混沌抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*最大混沌抗性", ln)):
                acc["max_chaos_res"] += float(m.group(1))
            elif (m := re.search(r"混沌抗性\s*\+\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"\+(\d+(?:\.\d+)?)%\s*混沌抗性", ln)):
                acc["chaos_res"] += float(m.group(1))

        # 进攻增伤桶（含 1.0 法杖/长杖/法器「总增 / 额外提高」独立 MORE 前缀解析）
        if (m := re.search(r"法术伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["spell"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"法术伤害(?:提高|增加)\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_spell"] += float(m.group(1))
        if (m := re.search(r"攻击伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["attack"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"攻击伤害(?:提高|增加)\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_attack"] += float(m.group(1))
        if (m := re.search(r"投射物伤害提高\s*(\d+(?:\.\d+)?)%", ln)): acc["inc_proj"] += float(m.group(1))
        if (m := re.search(r"范围伤害提高\s*(\d+(?:\.\d+)?)%", ln)): acc["inc_area"] += float(m.group(1))
        if (m := re.search(r"近战伤害提高\s*(\d+(?:\.\d+)?)%", ln)): acc["inc_melee"] += float(m.group(1))
        if (m := re.search(r"物理伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["phys"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"物理伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_phys"] += float(m.group(1))
        if (m := re.search(r"火焰伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["fire"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"火焰伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_fire"] += float(m.group(1))
        if (m := re.search(r"冰霜伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["cold"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"冰霜伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_cold"] += float(m.group(1))
        if (m := re.search(r"闪电伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["light"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"闪电伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_light"] += float(m.group(1))
        if (m := re.search(r"元素伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["ele"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"元素伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_ele"] += float(m.group(1))
        if (m := re.search(r"混沌伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["chaos"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"混沌伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_chaos"] += float(m.group(1))
        if (m := re.search(r"召唤物伤害提高\s*(\d+(?:\.\d+)?)%", ln)): acc["inc_minion"] += float(m.group(1))
        if (m := re.search(r"持续伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["dot"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"持续伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_dot"] += float(m.group(1))
        if (m := re.search(r"(?:^|造成的|所有|击中)伤害(?:总增|额外提高)\s*(\d+(?:\.\d+)?)%", ln)):
            gear_more_buckets["all"] *= (1.0 + float(m.group(1)) / 100.0)
        elif (m := re.search(r"(?:^|击中)伤害提高\s*(\d+(?:\.\d+)?)%", ln)):
            acc["inc_all"] += float(m.group(1))

        # 额外获得元素/混沌伤害（独立乘区）
        if (m := re.search(r"获得相当于伤害\s*(\d+(?:\.\d+)?)%\s*的额外", ln)):
            acc["gain_extra"] += float(m.group(1))

        # 攻速 / 施法速度 / 暴击 / 穿透
        if (m := re.search(r"施法速度提高\s*(\d+(?:\.\d+)?)%", ln)): acc["cast_speed"] += float(m.group(1))
        if (m := re.search(r"攻击速度提高\s*(\d+(?:\.\d+)?)%", ln)): acc["atk_speed"] += float(m.group(1))
        if (m := re.search(r"(?:法术|攻击)?暴击率提高\s*(\d+(?:\.\d+)?)%", ln)): acc["crit_chance_inc"] += float(m.group(1))
        if (m := re.search(r"暴击率\s*\+\s*(\d+(?:\.\d+)?)%", ln)): acc["crit_chance_flat"] += float(m.group(1))
        if (m := re.search(r"暴击伤害加成提高\s*(\d+(?:\.\d+)?)%", ln)): acc["crit_bonus"] += float(m.group(1))
        if (m := re.search(r"穿透\s*(\d+(?:\.\d+)?)%\s*(?:火焰|冰霜|闪电|元素)抗性", ln)):
            acc["ele_pen"] += float(m.group(1))

        # 点伤（饰品/手套/珠宝）
        if (m := re.search(r"攻击附加\s*(\d+(?:\.\d+)?)\s*[-–—~到至]\s*(\d+(?:\.\d+)?)", ln)):
            acc["flat_atk_dmg"] += (float(m.group(1)) + float(m.group(2))) / 2.0
        elif (m := re.search(r"法术附加\s*(\d+(?:\.\d+)?)\s*[-–—~到至]\s*(\d+(?:\.\d+)?)", ln)):
            acc["flat_spell_dmg"] += (float(m.group(1)) + float(m.group(2))) / 2.0

        # 技能等级 +X
        if (m := re.search(r"(?:所有)?([\u4e00-\u9fa5]*?)技能等级\s*\+\s*(\d+)", ln)):
            kind, lv_add = m.group(1), int(m.group(2))
            if "火焰" in kind: acc["skill_level_fire"] += lv_add
            elif "冰霜" in kind: acc["skill_level_cold"] += lv_add
            elif "闪电" in kind: acc["skill_level_light"] += lv_add
            elif "混沌" in kind: acc["skill_level_chaos"] += lv_add
            elif "投射物" in kind: acc["skill_level_proj"] += lv_add
            elif "近战" in kind: acc["skill_level_melee"] += lv_add
            elif "召唤" in kind: acc["skill_level_minion"] += lv_add
            elif "法术" in kind: acc["skill_level_spell"] += lv_add
            else: acc["skill_level_all"] += lv_add

    # 4) 最终属性计算
    final_str = int(round((base_str + acc["str_flat"]) * (1.0 + acc["str_inc"] / 100.0)))
    final_dex = int(round((base_dex + acc["dex_flat"]) * (1.0 + acc["dex_inc"] / 100.0)))
    final_int = int(round((base_int + acc["int_flat"]) * (1.0 + acc["int_inc"] / 100.0)))

    # 5) 核心基石与防御计算（PoE2 1.0.0 真实机制 & PoB2 v0.25.0）
    ks_set = set(keystones)
    has_ci = any("异灵之体" in k or "Chaos Inoculation" in k for k in ks_set)
    has_mom = any("心灵升华" in k or "Mind Over Matter" in k for k in ks_set)
    has_eb = any("异能魔力" in k or "Eldritch Battery" in k for k in ks_set)
    has_ir = any("钢铁反射" in k or "霸体" in k or "Iron Reflexes" in k for k in ks_set)
    has_bm = any("祭血术" in k or "Blood Magic" in k for k in ks_set)
    has_pa = any("苦痛灵曲" in k or "Pain Attunement" in k for k in ks_set)
    has_rt = any("坚毅之心" in k or "Resolute Technique" in k for k in ks_set)
    has_turtle = any("灵龟护符" in k or "Turtle Charm" in k for k in ks_set)
    # 1.0.0 新增基石：拥抱黑夜（无精魂，夜卫 = 100 + 10*Lv）、凋零衰解（凋零改加混沌击中易伤，无法造 DoT）、秘能箭术
    has_embrace_night = any("拥抱黑夜" in k or "Embrace the Night" in k for k in ks_set)
    has_withering_disint = any("凋零衰解" in k or "凋零崩解" in k or "Withering Disintegration" in k for k in ks_set)
    has_arcane_archery = any("秘能箭术" in k or "奥法箭术" in k or "Arcane Archery" in k for k in ks_set)

    # PoE2: 每级 +12 生命，每点力量 +2 生命
    raw_life = (28.0 + 12.0 * lv + 2.0 * final_str + acc["life_flat"]) * (1.0 + acc["life_inc"] / 100.0)
    final_life = 1 if has_ci else int(round(max(1.0, raw_life)))

    # PoE2: 能量护盾 = (装备本地ES + 全局ES点伤) * (1 + es_inc%)
    raw_es = (gear_es + acc["es_flat"]) * (1.0 + acc["es_inc"] / 100.0)

    # PoE2: 每级 +4 魔力，每点智慧 +2 魔力
    raw_mana = (34.0 + 4.0 * lv + 2.0 * final_int + acc["mana_flat"]) * (1.0 + acc["mana_inc"] / 100.0)
    if has_eb:
        raw_mana += raw_es
        raw_es = 0.0
    final_es = int(round(max(0.0, raw_es)))
    final_mana = 0 if has_bm else int(round(max(0.0, raw_mana)))

    final_nightguard = (100 + 10 * lv) if has_embrace_night else 0
    final_spirit = 0 if has_embrace_night else int(round((100.0 + gear_spirit + acc["spirit_flat"]) * (1.0 + acc["spirit_inc"] / 100.0)))

    # 护甲与闪避（钢铁反射将闪避并入护甲；0.3.0+ 杂技已移除，原生闪避可躲非红光全击中）
    raw_eva = (gear_evasion + acc["evasion_flat"]) * (1.0 + acc["evasion_inc"] / 100.0)
    raw_arm = (gear_armour + acc["armour_flat"]) * (1.0 + acc["armour_inc"] / 100.0)
    if has_ir:
        raw_arm = (gear_armour + gear_evasion + acc["armour_flat"] + acc["evasion_flat"]) * (
            1.0 + (acc["armour_inc"] + acc["evasion_inc"]) / 100.0
        )
        raw_eva = 0.0
    final_armour = int(round(max(0.0, raw_arm)))
    final_evasion = int(round(max(0.0, raw_eva)))

    # 0.3.0+ 默认格挡上限 50%，可通过最大格挡词缀或战争使者灵龟护符提升至最高 75%
    block_cap = 75.0 if has_turtle else min(75.0, 50.0 + acc["max_block_add"])
    final_block = min(block_cap, (gear_block + acc["block_flat"]) * (1.0 + acc["block_inc"] / 100.0)) if (gear_block + acc["block_flat"]) > 0 else 0.0

    # PoE2 护甲减伤（相对 2500 标准 T15 物理重击，ArmourRatio = 10）
    ref_phys_hit = 2500.0
    pdr = min(0.90, final_armour / (final_armour + 10.0 * ref_phys_hit)) if final_armour > 0 else 0.0
    # PoE2 闪避率（相对 Lv.82 怪物命中 ~1800）
    monster_acc = 1800.0
    evade_chance = 0.0
    if final_evasion > 0:
        evade_chance = max(0.05, min(0.95, 1.0 - monster_acc / (monster_acc + (final_evasion / 4.0) ** 0.9)))

    # PoB2 CalcDefence.lua 精确偏转概率公式：chanceToNotDeflect = acc / (acc + defl * 0.12) * 150 - 50，减伤 40%，上限 95%
    deflection_val = final_evasion * (acc["deflection_from_eva_pct"] / 100.0)
    if deflection_val >= 1.0:
        chance_not_deflect = (monster_acc / (monster_acc + deflection_val * 0.12)) * 150.0 - 50.0
        deflection_chance = max(0.0, min(0.95, (100.0 - round(chance_not_deflect)) / 100.0))
    else:
        deflection_chance = 0.0

    # 抗性（PoE2 终局默认 -60% 元素惩罚，上限 75% + 最大抗性，最高 90%）
    max_fire = min(90, int(round(75 + acc["max_fire_res"])))
    max_cold = min(90, int(round(75 + acc["max_cold_res"])))
    max_light = min(90, int(round(75 + acc["max_light_res"])))
    max_chaos = min(90, int(round(75 + acc["max_chaos_res"])))
    raw_fire_res = int(round(-60 + acc["fire_res"]))
    raw_cold_res = int(round(-60 + acc["cold_res"]))
    raw_light_res = int(round(-60 + acc["light_res"]))
    raw_chaos_res = 100 if has_ci else int(round(acc["chaos_res"]))
    eff_fire = min(max_fire, raw_fire_res)
    eff_cold = min(max_cold, raw_cold_res)
    eff_light = min(max_light, raw_light_res)
    eff_chaos = 100 if has_ci else min(max_chaos, raw_chaos_res)

    # 有效承伤池与 Max Hit / EHP（PoE2 铁律：混沌击中对 ES 造成 2× 双倍伤害；拥抱黑夜的夜卫优先保留吸收）
    eff_pool = float(final_life + final_es + final_nightguard + (final_mana if has_mom else 0))
    eff_chaos_pool = float(final_life + (final_es / 2.0) + final_nightguard + (final_mana if has_mom else 0))
    phys_max_hit = int(round(eff_pool / max(0.10, 1.0 - pdr)))
    fire_max_hit = int(round(eff_pool / max(0.10, 1.0 - eff_fire / 100.0)))
    cold_max_hit = int(round(eff_pool / max(0.10, 1.0 - eff_cold / 100.0)))
    light_max_hit = int(round(eff_pool / max(0.10, 1.0 - eff_light / 100.0)))
    chaos_max_hit = 999999 if has_ci else int(round(eff_chaos_pool / max(0.10, 1.0 - eff_chaos / 100.0)))

    avg_ele_taken = ((1.0 - eff_fire / 100.0) + (1.0 - eff_cold / 100.0) + (1.0 - eff_light / 100.0)) / 3.0
    defl_mult = 1.0 - 0.40 * deflection_chance
    avg_mit_taken = max(0.12, (0.35 * (1.0 - pdr) + 0.65 * avg_ele_taken) * defl_mult)
    avoid_mult = 1.0 / max(0.18, (1.0 - final_block / 100.0) * (1.0 - evade_chance * 0.65))
    ehp = int(round((eff_pool / avg_mit_taken) * min(4.5, avoid_mult)))

    # 6) 确定当前主技能与连接的辅助宝石
    active_group = None
    active_gem_name = (selected_skill or "").strip()
    active_gem_lv = 20
    linked_supports: list[str] = []

    if skills:
        for sg in skills:
            gems = sg.get("gems") or []
            if not gems:
                continue
            if active_gem_name:
                if any((g.get("name") or "").lower() == active_gem_name.lower() or (g.get("name_en") or "").lower() == active_gem_name.lower() for g in gems):
                    active_group = sg
                    break
            elif sg.get("enabled", True) and not active_group:
                active_group = sg
        if active_group:
            gems = active_group.get("gems") or []
            main_g = next((g for g in gems if not g.get("is_support")), gems[0])
            if not active_gem_name:
                active_gem_name = main_g.get("name") or main_g.get("name_en") or ""
            active_gem_lv = int(main_g.get("level") or 20)
            linked_supports = [
                (g.get("name") or g.get("name_en") or "")
                for g in gems
                if g is not main_g and g.get("enabled", True) and (g.get("name") or g.get("name_en"))
            ]

    if not active_gem_name:
        active_gem_name = _CLASS_DEFAULT_SKILL.get(class_name.strip(), "电球")

    sk = _extract_skill_profile(atlas, active_gem_name, active_gem_lv)
    tag_set = set(sk["tags"])

    # 解析连接辅助宝石的真实总增 / 速度 / 暴击加成
    sup_more_mult = 1.0
    sup_speed_inc = 0.0
    sup_crit_inc = 0.0
    sup_extra_gain = 0.0
    applied_supports: list[str] = []
    for s_name in linked_supports:
        s_rec = _find_skill_record(atlas, s_name)
        if not s_rec:
            continue
        applied_supports.append(s_rec.get("name") or s_name)
        for line in s_rec.get("explicit_mods") or []:
            ln = _strip_markup(line)
            if (m := re.search(r"伤害总增\s*(\d+(?:\.\d+)?)%", ln)) or (m := re.search(r"总增\s*(\d+(?:\.\d+)?)%\s*[\u4e00-\u9fa5]*伤害", ln)):
                v = float(m.group(1))
                sup_more_mult *= (1.0 + v / 100.0)
                more_mults.append((s_rec.get("name") or s_name, round(1.0 + v / 100.0, 3)))
            elif (m := re.search(r"伤害总降\s*(\d+(?:\.\d+)?)%", ln)):
                v = float(m.group(1))
                sup_more_mult *= max(0.25, 1.0 - v / 100.0)
            if (m := re.search(r"(?:施放|攻击)速度(?:总增|提高)\s*(\d+(?:\.\d+)?)%", ln)):
                sup_speed_inc += float(m.group(1))
            if (m := re.search(r"暴击率(?:总增|提高)\s*(\d+(?:\.\d+)?)%", ln)):
                sup_crit_inc += float(m.group(1))
            if (m := re.search(r"获得相当于.*?(\d+(?:\.\d+)?)%\s*的额外", ln)):
                sup_extra_gain += float(m.group(1))

    # 7) 按技能标签精准叠加技能等级与 % Increased 乘区
    lv_bonus = acc["skill_level_all"]
    if sk["is_spell"]: lv_bonus += acc["skill_level_spell"]
    if "投射物" in tag_set: lv_bonus += acc["skill_level_proj"]
    if "近战" in tag_set: lv_bonus += acc["skill_level_melee"]
    if "火焰" in tag_set or sk["dmg_type"] == "火焰": lv_bonus += acc["skill_level_fire"]
    if "冰霜" in tag_set or sk["dmg_type"] == "冰霜": lv_bonus += acc["skill_level_cold"]
    if "闪电" in tag_set or sk["dmg_type"] == "闪电": lv_bonus += acc["skill_level_light"]
    if "混沌" in tag_set or sk["dmg_type"] == "混沌": lv_bonus += acc["skill_level_chaos"]
    if "召唤物" in tag_set: lv_bonus += acc["skill_level_minion"]

    eff_gem_level = sk["level"] + lv_bonus
    lv_scale = 1.115 ** lv_bonus if lv_bonus > 0 else 1.0

    # 基础单次均伤与 1.0 附加攻击时间（Added Attack Time）攻速管线
    if sk["is_attack"]:
        # 攻击技能使用主手武器均伤（未穿武器时按等级给一把基准武器均伤，确保纯点天赋实时可见增量）
        base_wep = main_weapon_avg if main_weapon_avg > 0 else (35.0 + lv * 2.4)
        base_avg_hit = (base_wep + acc["flat_atk_dmg"]) * (sk["attack_dmg_pct"] / 100.0) * lv_scale
        wep_base_time = (1.0 / main_weapon_aps) if main_weapon_aps > 0 else sk["cast_time"]
        # 1.0.0 附加攻击时间规则：总基础时间 = 武器时间 + 附加攻击时间，全局攻速完整缩放整段攻击时间
        eff_base_time = max(0.15, wep_base_time + float(sk.get("added_attack_time") or 0.0))
        base_rate = 1.0 / eff_base_time
        base_crit = main_weapon_crit if main_weapon_crit > 0 else sk["base_crit"]
        speed_inc = acc["atk_speed"] + sup_speed_inc
    else:
        base_avg_hit = (((sk["base_min"] + sk["base_max"]) / 2.0) + acc["flat_spell_dmg"]) * lv_scale
        base_rate = 1.0 / sk["cast_time"]
        base_crit = sk["base_crit"]
        speed_inc = acc["cast_speed"] + sup_speed_inc

    # 标签精准匹配的 Increased 增伤总和 & 1.0 独立 MORE 词缀池（含法杖/长杖/法器「总增法术伤害」前缀）
    tot_inc = acc["inc_all"]
    gear_more_mult = gear_more_buckets["all"]
    if sk["is_spell"]:
        tot_inc += acc["inc_spell"]
        gear_more_mult *= gear_more_buckets["spell"]
    if sk["is_attack"]:
        tot_inc += acc["inc_attack"]
        gear_more_mult *= gear_more_buckets["attack"]
    if "投射物" in tag_set: tot_inc += acc["inc_proj"]
    if "效果区域" in tag_set: tot_inc += acc["inc_area"]
    if "近战" in tag_set: tot_inc += acc["inc_melee"]
    if "召唤物" in tag_set: tot_inc += acc["inc_minion"]
    if sk["dmg_type"] == "物理" or "物理" in tag_set:
        tot_inc += acc["inc_phys"]
        gear_more_mult *= gear_more_buckets["phys"]
    if sk["dmg_type"] == "火焰" or "火焰" in tag_set:
        tot_inc += acc["inc_fire"] + acc["inc_ele"]
        gear_more_mult *= gear_more_buckets["fire"] * gear_more_buckets["ele"]
    elif sk["dmg_type"] == "冰霜" or "冰霜" in tag_set:
        tot_inc += acc["inc_cold"] + acc["inc_ele"]
        gear_more_mult *= gear_more_buckets["cold"] * gear_more_buckets["ele"]
    elif sk["dmg_type"] == "闪电" or "闪电" in tag_set:
        tot_inc += acc["inc_light"] + acc["inc_ele"]
        gear_more_mult *= gear_more_buckets["light"] * gear_more_buckets["ele"]
    elif sk["dmg_type"] == "混沌" or "混沌" in tag_set:
        tot_inc += acc["inc_chaos"]
        gear_more_mult *= gear_more_buckets["chaos"]

    # 1.0.0 战斗减益与易伤乘区（同步 PoB2 v0.25.0 PR #2658 / #2659 / #2662 / #2692）
    wither_stacks = max(0, min(10, int(cfg.get("withered_stacks") or 0)))
    cw_stacks = max(0, min(10, int(cfg.get("critical_weakness_stacks") or 0)))
    armour_broken = bool(cfg.get("armour_fully_broken"))
    has_exposure = bool(cfg.get("exposure"))
    inevitable_crits = bool(cfg.get("inevitable_crits"))
    is_low_life = bool(cfg.get("low_life"))

    # Gain as Extra + 1.0 曝露(-30% 基础 / 对首领 -15%) + 穿透(止步 0%) + 1.0 完全破甲(+25% 物理易伤) + 1.0 死亡凋零
    gain_mult = 1.0 + (acc["gain_extra"] + sup_extra_gain) / 100.0
    boss_res = 30.0
    exposure_drop = 15.0 if (has_exposure and sk["dmg_type"] in ("火焰", "冰霜", "闪电")) else 0.0
    eff_boss_res = max(0.0, (boss_res - exposure_drop) - acc["ele_pen"])
    if boss_res - exposure_drop < 0.0:
        eff_boss_res = boss_res - exposure_drop
    res_mult = (1.0 - eff_boss_res / 100.0) / (1.0 - boss_res / 100.0) if sk["dmg_type"] in ("火焰", "冰霜", "闪电") else 1.0

    # 敌方易伤桶：1.0 完全粉碎护甲 +25% 物理易伤；1.0 死亡凋零默认仅加成 DoT (+5%/层)，仅点「凋零崩解」基石才加成混沌击中
    enemy_taken_inc = 0.0
    if armour_broken and sk["dmg_type"] == "物理":
        enemy_taken_inc += 25.0
    if wither_stacks > 0 and has_withering_disint and sk["dmg_type"] == "混沌":
        enemy_taken_inc += 5.0 * wither_stacks
    enemy_taken_mult = 1.0 + enemy_taken_inc / 100.0

    # 1.0 重做苦痛灵曲：低血受击后造成的伤害总增 20%（原为低血法术暴伤 1.30x）
    pa_dmg_mult = 1.20 if (has_pa and is_low_life) else 1.0

    total_more = sup_more_mult * gear_more_mult * gain_mult * res_mult * enemy_taken_mult * pa_dmg_mult

    # 暴击计算（PoE2 1.0：基础暴伤 +100% 即 200%；暴击弱点 PR#2659 改为最终暴率 +1%/层，上限 10 层；必爆 PR#2692 每次重掷 -50% 暴伤）
    if has_rt:
        eff_crit = 0.0
        crit_mult = 1.0
        crit_factor = 1.0
    else:
        scaled_crit = (base_crit + acc["crit_chance_flat"]) * (1.0 + (acc["crit_chance_inc"] + sup_crit_inc) / 100.0)
        eff_crit = max(0.0, min(100.0, scaled_crit + cw_stacks * 1.0))
        crit_bonus_pct = 100.0 * (1.0 + acc["crit_bonus"] / 100.0)
        if inevitable_crits and eff_crit > 0.0:
            p = eff_crit / 100.0
            # PoB2 PR #2692: 每次非暴击重掷叠加 -50% 暴伤加成（0 次重掷 100%，1 次重掷 50%，2 次重掷 0%）
            exp_bonus_ratio = 1.0 * p + 0.5 * (1.0 - p) * p
            crit_mult = 1.0 + (crit_bonus_pct / 100.0) * exp_bonus_ratio
            crit_factor = crit_mult
            eff_crit = 100.0
        else:
            crit_mult = 1.0 + crit_bonus_pct / 100.0
            crit_factor = 1.0 - eff_crit / 100.0 + (eff_crit / 100.0) * crit_mult

    non_crit_hit = base_avg_hit * (1.0 + tot_inc / 100.0) * total_more
    avg_hit = non_crit_hit * crit_factor
    rate = base_rate * (1.0 + speed_inc / 100.0)
    total_dps = avg_hit * rate

    # 1.0 异常 DoT 基准参考（按 PoB2 v0.25.0 Misc.lua：流血 30%/s 8s、中毒 20%/s 4s、点燃 20%/s 5s、死亡凋零 +5%/层 DoT 易伤）
    dot_taken_mult = 0.0 if has_withering_disint else (1.0 + 0.05 * wither_stacks) * gear_more_buckets["dot"] * (1.0 + acc["inc_dot"] / 100.0)
    bleed_dps_est = round(non_crit_hit * 0.30 * dot_taken_mult, 1) if (sk["dmg_type"] == "物理" and not has_withering_disint) else 0.0
    poison_dps_est = round(non_crit_hit * 0.20 * dot_taken_mult, 1) if (sk["dmg_type"] in ("物理", "混沌") and not has_withering_disint) else 0.0
    ignite_dps_est = round(non_crit_hit * 0.20 * dot_taken_mult, 1) if (sk["dmg_type"] == "火焰" and not has_withering_disint) else 0.0

    return {
        "ok": True,
        "summary": {
            "class_name": class_name or "自由构筑",
            "ascendancy_name": ascendancy_name or "",
            "level": lv,
            "allocated_nodes": len(all_node_ids),
            "notables_count": notables_count,
            "keystones": keystones,
            "equipped_count": len(equipment or []),
            "jewels_count": len(jewels or []),
        },
        "active_skill": {
            "name": sk["name"],
            "english_name": sk["english_name"],
            "mode": "攻击" if sk["is_attack"] else "法术",
            "dmg_type": sk["dmg_type"],
            "tags": sk["tags"],
            "base_level": sk["level"],
            "level_bonus": lv_bonus,
            "effective_level": eff_gem_level,
            "supports": applied_supports,
        },
        "offense": {
            "total_dps": round(total_dps, 1),
            "avg_hit": round(avg_hit, 1),
            "non_crit_hit": round(non_crit_hit, 1),
            "base_avg_hit": round(base_avg_hit, 1),
            "rate": round(rate, 2),
            "speed_inc_pct": round(speed_inc, 1),
            "total_inc_pct": round(tot_inc, 1),
            "total_more_mult": round(total_more, 3),
            "gain_extra_pct": round(acc["gain_extra"] + sup_extra_gain, 1),
            "crit_chance_pct": round(eff_crit, 2),
            "crit_mult_pct": round(crit_mult * 100.0, 1),
            "ele_pen_pct": round(acc["ele_pen"], 1),
            "gear_more_mult": round(gear_more_mult, 3),
            "bleed_dps_est": bleed_dps_est,
            "poison_dps_est": poison_dps_est,
            "ignite_dps_est": ignite_dps_est,
            "dot_disabled": has_withering_disint,
        },
        "defense": {
            "life": final_life,
            "energy_shield": final_es,
            "mana": final_mana,
            "spirit": final_spirit,
            "nightguard": final_nightguard,
            "armour": final_armour,
            "evasion": final_evasion,
            "phys_dr_pct": round(pdr * 100.0, 1),
            "evade_chance_pct": round(evade_chance * 100.0, 1),
            "deflection_chance_pct": round(deflection_chance * 100.0, 1),
            "block_chance_pct": round(final_block, 1),
            "block_cap_pct": round(block_cap, 1),
            "ehp": ehp,
            "phys_max_hit": phys_max_hit,
            "fire_max_hit": fire_max_hit,
            "cold_max_hit": cold_max_hit,
            "light_max_hit": light_max_hit,
            "chaos_max_hit": chaos_max_hit,
            "fire_res": eff_fire,
            "cold_res": eff_cold,
            "light_res": eff_light,
            "chaos_res": eff_chaos,
            "fire_res_uncapped": raw_fire_res,
            "cold_res_uncapped": raw_cold_res,
            "light_res_uncapped": raw_light_res,
            "max_res": [max_fire, max_cold, max_light, max_chaos],
            "move_speed_pct": round(acc["move_speed"], 1),
        },
        "attributes": {
            "str": final_str,
            "dex": final_dex,
            "int": final_int,
            "accuracy": final_dex * 6,
        },
        "v1_0_mechanics": V1_0_MECHANICS_CONSTANTS,
        "notes": [
            "同步 PoB2 v0.25.0+ / PoE2 1.0.0：暴击基础 200%、暴击弱点 +1%/层最终暴率(上限 10 层 8s)、必爆重掷 -50% 暴伤、穿透止步 0%、曝露基础 -30%、完全破甲 +25% 物理易伤(15s)",
            "同步 1.0 机制：死亡凋零改为 +5%/层 DoT 易伤（凋零衰解转混沌击中）、法杖/长杖/法器支持总增法伤前缀、护甲 10× 公式、PoB2 精确偏转公式、格挡默认 50%、混沌击中 2× 伤 ES、附加攻击时间与双持平均攻速",
        ],
    }


# ---------------------------------------------------------------------------
# Module 1: Ctrl+C 游戏装备对比当前 PoB2 构筑 (ExileLens / poe2-upgrade-checker 思路)
# ---------------------------------------------------------------------------
_SLOT_CANON_MAP: dict[str, tuple[str, list[str]]] = {
    "weapon1": ("主手武器", ["Weapon 1", "主手", "主手武器", "Weapon", "武器"]),
    "weapon2": ("副手/盾/箭袋", ["Weapon 2", "副手", "副手/盾/箭袋", "Offhand", "Quiver", "Shield", "Focus"]),
    "helmet": ("头盔", ["Helmet", "头盔"]),
    "body": ("胸甲", ["Body Armour", "胸甲", "护甲"]),
    "gloves": ("手套", ["Gloves", "手套"]),
    "boots": ("鞋子", ["Boots", "鞋子"]),
    "amulet": ("项链", ["Amulet", "项链"]),
    "ring1": ("戒指 1", ["Ring 1", "戒指 1", "左戒", "Ring"]),
    "ring2": ("戒指 2", ["Ring 2", "戒指 2", "右戒"]),
    "belt": ("腰带", ["Belt", "腰带"]),
}

_CAT_TO_SLOT_KEY: list[tuple[tuple[str, ...], str]] = [
    (("箭袋", "盾牌", "轻盾", "法器", "Quiver", "Shield", "Buckler", "Focus"), "weapon2"),
    (("法杖", "长杖", "权杖", "弓", "战弩", "剑", "斧", "锤", "匕首", "爪", "节杖", "矛", "连枷", "陷阱", "Wand", "Staff", "Sceptre", "Bow", "Crossbow", "Sword", "Axe", "Mace", "Dagger", "Claw", "Quarterstaff", "Spear", "Flail"), "weapon1"),
    (("头盔", "Helmet"), "helmet"),
    (("胸甲", "护甲", "Body Armour"), "body"),
    (("手套", "Gloves"), "gloves"),
    (("鞋子", "Boots"), "boots"),
    (("项链", "Amulet"), "amulet"),
    (("戒指", "Ring"), "ring1"),
    (("腰带", "Belt"), "belt"),
]


def _normalize_slot_key(raw_slot: str) -> str:
    s = (raw_slot or "").strip()
    if not s or s.lower() == "auto":
        return ""
    low = s.lower()
    if low in _SLOT_CANON_MAP:
        return low
    for key, (label, aliases) in _SLOT_CANON_MAP.items():
        if low == label.lower() or any(low == a.lower() for a in aliases):
            return key
    for key, (_, aliases) in _SLOT_CANON_MAP.items():
        if any(a.lower() in low for a in aliases):
            return key
    return ""


def _infer_slot_key_from_category(category: str, base_name: str, raw_class: str = "") -> str:
    hay = f"{category} {base_name} {raw_class}"
    for kws, key in _CAT_TO_SLOT_KEY:
        if any(k.lower() in hay.lower() for k in kws):
            return key
    return "weapon1"


def _build_trade2_search(item_name: str, base_name: str, base_en: str, rarity: str, ilvl: int, mods_cn: list[str], realm: str = "intl") -> dict[str, Any]:
    """基于 exile-mcp 确定性搜装思路，构造官方 Trade2 国际服/国服检索链接与关键词。"""
    import json
    from urllib.parse import quote

    is_unique = rarity == "unique"
    query_obj: dict[str, Any] = {"query": {"status": {"option": "available"}, "stats": [{"type": "and", "filters": []}]}, "sort": {"price": "asc"}}
    if is_unique and (base_en or item_name):
        query_obj["query"]["name"] = item_name
    if base_en:
        query_obj["query"]["type"] = base_en
    if ilvl and ilvl >= 60 and not is_unique:
        query_obj["query"]["filters"] = {"type_filters": {"filters": {"ilvl": {"min": max(1, ilvl - 2)}}}}

    league_slug = "Conquerors of Wraeclast"
    try:
        from server.poe_ninja import load_poe_ninja_cache
        snap = load_poe_ninja_cache(get_atlas_db(), auto_refresh=False)
        if snap and snap.get("league"):
            league_slug = str(snap["league"])
    except Exception:
        pass

    q_param = quote(json.dumps(query_obj, ensure_ascii=False, separators=(",", ":")))
    intl_url = f"https://www.pathofexile.com/trade2/search/poe2/{quote(league_slug)}?q={q_param}"

    cn_league = "瓦尔克拉斯征服者"
    cn_query: dict[str, Any] = {"query": {"status": {"option": "available"}, "stats": [{"type": "and", "filters": []}]}, "sort": {"price": "asc"}}
    if is_unique and item_name:
        cn_query["query"]["name"] = item_name
    if base_name:
        cn_query["query"]["type"] = base_name
    cn_q_param = quote(json.dumps(cn_query, ensure_ascii=False, separators=(",", ":")))
    cn_url = f"https://poe.game.qq.com/trade2/search/poe2/{quote(cn_league)}?q={cn_q_param}"
    return {
        "league": cn_league if realm == "cn" else league_slug,
        "intl_url": intl_url,
        "cn_url": cn_url,
        "copy_name_cn": item_name if is_unique else (base_name or item_name),
        "copy_name_en": base_en or base_name or item_name,
        "recommended_filters": mods_cn[:4],
    }


_CMP_ROLL_RANGE_RE = re.compile(r"\s*[\(（]\s*[+-]?\d+(?:\.\d+)?\s*(?:[-–—~至]\s*[+-]?\d+(?:\.\d+)?)\s*[\)）]")
_CMP_TAIL_TAG_RE = re.compile(
    r"\s*[\(（](?:implicit|fractured|desecrated|enchant|crafted|augmented|unmet|lightning|fire|cold|chaos|physical|rune|基底|固定|破裂|破碎|亵渎|渎灵|锁定|附魔|符文|工艺|强化)[\)）]\s*",
    re.I,
)
_CMP_TIER_RE = re.compile(r"(?:等阶|阶层|阶级|tier)\s*[:：]?\s*(\d+)", re.I)
_CMP_PROP_LINE_RE = re.compile(
    r"^(?:护甲|護甲|闪避值?|閃避值?|能量护盾|能量護盾|格挡几率|格擋機率|精魂|品质|品質|"
    r"物理伤害|物理傷害|元素伤害|元素傷害|闪电伤害|閃電傷害|火焰伤害|火焰傷害|冰霜伤害|冰冷伤害|混沌伤害|混沌傷害|"
    r"攻击速度|每秒攻击次数|每秒攻擊次數|暴击率|暴擊率|基础暴击率|装填时间|裝填時間|武器范围|射程|"
    r"Armour|Evasion Rating|Evasion|Energy Shield|Block chance|Spirit|Quality|"
    r"Physical Damage|Elemental Damage|Lightning Damage|Fire Damage|Cold Damage|Chaos Damage|"
    r"Attacks per Second|Critical Hit Chance|Reload Time|Weapon Range)\s*[:：]",
    re.I,
)


_CMP_UNSCALABLE_RE = re.compile(
    r"\s*[-–—]\s*(?:数值不可调整|數值不可調整|不可缩放|不可縮放|unscalable(?:\s+value)?)\s*$",
    re.I,
)
_CMP_NON_MOD_RE = re.compile(
    r"^(?:可以在|可於|可于|放入|放置於|放置于|右键点击|右鍵點擊|按住|can be used|can be socketed|travel to this map|place into|right click|shift click|hold ctrl|note\s*[:：]|备注\s*[:：]|備註\s*[:：]|sanctified|已圣化|已聖化|unmodifiable|无法修改|無法修改)",
    re.I,
)


def _cmp_clean_mod_line(line: str) -> str:
    s = _CMP_UNSCALABLE_RE.sub("", line or "")
    s = _CMP_ROLL_RANGE_RE.sub("", s)
    s = _CMP_TAIL_TAG_RE.sub(" ", s)
    s = _CMP_UNSCALABLE_RE.sub("", s)
    s = re.sub(r"\s*%", "%", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _cmp_parse_adv_header(line: str) -> dict[str, Any] | None:
    s = (line or "").strip()
    if not (s.startswith("{") and s.endswith("}")):
        return None
    inner = s[1:-1].strip()
    low = inner.lower()
    kind = "explicit"
    affix = ""
    if "基底" in inner or "implicit" in low:
        kind = "implicit"
        affix = "基底"
    elif "附魔" in inner or "enchant" in low:
        kind = "enchant"
        affix = "附魔"
    elif "破碎" in inner or "破裂" in inner or "fractured" in low:
        kind = "fractured"
    elif "亵渎" in inner or "desecrated" in low:
        kind = "desecrated"
    if "前缀" in inner or "prefix" in low:
        affix = "前缀"
    elif "后缀" in inner or "suffix" in low:
        affix = "后缀"
    tm = _CMP_TIER_RE.search(inner)
    return {"kind": kind, "affix": affix, "tier": int(tm.group(1)) if tm else None}


def _extract_item_local_stats(prop_lines: list[str]) -> dict[str, Any]:
    """直接从剪贴板基础属性区精准计算武器 pDPS / eDPS / Total DPS 与护甲本地三维。"""
    phys_avg = ele_avg = chaos_avg = 0.0
    aps = crit = reload_time = 0.0
    armour = evasion = energy_shield = block = spirit = 0.0
    for raw_ln in prop_lines:
        ln = _cmp_clean_mod_line(raw_ln)
        if not ln:
            continue
        if re.match(r"^(?:物理伤害|物理傷害|Physical Damage)\s*[:：]", ln, re.I):
            for rm in _RANGE_RE.finditer(ln):
                phys_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
        elif re.match(r"^(?:元素伤害|元素傷害|火焰伤害|火焰傷害|冰霜伤害|冰冷伤害|闪电伤害|閃電傷害|Elemental Damage|Fire Damage|Cold Damage|Lightning Damage)\s*[:：]", ln, re.I):
            for rm in _RANGE_RE.finditer(ln):
                ele_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
        elif re.match(r"^(?:混沌伤害|混沌傷害|Chaos Damage)\s*[:：]", ln, re.I):
            for rm in _RANGE_RE.finditer(ln):
                chaos_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
        elif re.match(r"^(?:每秒攻击次数|每秒攻擊次數|攻击速度|Attacks per Second)\s*[:：]", ln, re.I):
            aps = max(aps, _first_num(ln))
        elif re.match(r"^(?:暴击率|暴擊率|基础暴击率|Critical Hit Chance)\s*[:：]", ln, re.I):
            crit = max(crit, _first_num(ln))
        elif re.match(r"^(?:装填时间|裝填時間|Reload Time)\s*[:：]", ln, re.I):
            reload_time = max(reload_time, _first_num(ln))
        elif re.match(r"^(?:护甲|護甲|Armour)\s*[:：]", ln, re.I):
            armour = max(armour, _first_num(ln))
        elif re.match(r"^(?:闪避值?|閃避值?|Evasion Rating|Evasion)\s*[:：]", ln, re.I):
            evasion = max(evasion, _first_num(ln))
        elif re.match(r"^(?:能量护盾|能量護盾|Energy Shield)\s*[:：]", ln, re.I):
            energy_shield = max(energy_shield, _first_num(ln))
        elif re.match(r"^(?:格挡几率|格擋機率|Block chance)\s*[:：]", ln, re.I):
            block = max(block, _first_num(ln))
        elif re.match(r"^(?:精魂|Spirit)\s*[:：]", ln, re.I):
            spirit = max(spirit, _first_num(ln))

    eff_aps = aps if aps > 0 else (round(1.0 / max(0.35, reload_time), 2) if reload_time > 0 else 0.0)
    pdps = round(phys_avg * eff_aps, 1) if (phys_avg > 0 and eff_aps > 0) else 0.0
    edps = round(ele_avg * eff_aps, 1) if (ele_avg > 0 and eff_aps > 0) else 0.0
    cdps = round(chaos_avg * eff_aps, 1) if (chaos_avg > 0 and eff_aps > 0) else 0.0
    total_dps = round(pdps + edps + cdps, 1)
    return {
        "pdps": pdps,
        "edps": edps,
        "cdps": cdps,
        "total_dps": total_dps,
        "aps": round(aps, 2),
        "reload_time": round(reload_time, 2),
        "crit": round(crit, 2),
        "armour": int(round(armour)),
        "evasion": int(round(evasion)),
        "energy_shield": int(round(energy_shield)),
        "block": round(block, 1),
        "spirit": int(round(spirit)),
    }


def compare_pob2_item(
    *,
    raw_item_text: str,
    slot_override: str = "",
    class_name: str = "",
    ascendancy_name: str = "",
    level: int = 90,
    main_node_ids: list[str] | None = None,
    asc_node_ids: list[str] | None = None,
    anoint_node_id: str = "",
    equipment: list[dict[str, Any]] | None = None,
    jewels: list[dict[str, Any]] | None = None,
    skills: list[dict[str, Any]] | None = None,
    selected_skill: str = "",
    combat_config: dict[str, Any] | None = None,
    realm: str = "intl",
) -> dict[str, Any]:
    """解析游戏内 Ctrl+C 装备文本，替换进当前 PoB2 角色槽位，秒算换装前后 DPS / EHP / 抗性 / 属性变化与市集搜装链接。"""
    from server.mod_intel import get_mod_intel, resolve_base_and_category
    from server.pob_i18n import get_pob_i18n, translate_mod_en_to_cn

    raw = (raw_item_text or "").strip()
    if len(raw) < 6:
        return {"ok": False, "error": "请先在 PoE2 游戏内对准装备按 Ctrl+C 复制，再粘贴到上方文本框。"}

    atlas = get_atlas_db()
    i18n = get_pob_i18n(atlas)

    # 1) 分段解析 PoE2 剪贴板文本（兼容中文/英文客户端及 PoE2 高级说明 { 前缀属性 (等阶: X) } 与 (15-19) 数值区间）
    sections = [
        [ln.strip() for ln in blk.splitlines() if ln.strip()]
        for blk in re.split(r"\r?\n\s*-{4,}\s*\r?\n", raw)
        if blk.strip()
    ]
    item_class_raw = ""
    rarity = "rare"
    item_name = ""
    base_name = ""
    ilvl = 82
    quality = 0
    corrupted = False
    prop_lines: list[str] = []
    implicit_lines: list[str] = []
    explicit_entries: list[tuple[str, dict[str, Any] | None]] = []

    if sections:
        hdr = sections[0]
        name_lines: list[str] = []
        for ln in hdr:
            if re.match(r"^(?:物品类别|物品種類|Item Class)\s*[:：]", ln, re.I):
                item_class_raw = re.split(r"[:：]", ln, 1)[1].strip()
            elif re.match(r"^(?:稀\s*有\s*度|Rarity)\s*[:：]", ln, re.I):
                rv = re.split(r"[:：]", ln, 1)[1].strip().lower()
                if "传奇" in rv or "傳奇" in rv or "unique" in rv:
                    rarity = "unique"
                elif "魔法" in rv or "magic" in rv:
                    rarity = "magic"
                elif "普通" in rv or "normal" in rv:
                    rarity = "normal"
                else:
                    rarity = "rare"
            else:
                name_lines.append(ln)
        if len(name_lines) >= 2:
            item_name, base_name = name_lines[0], name_lines[1]
        elif len(name_lines) == 1:
            item_name = base_name = name_lines[0]

    for sec in sections[1:]:
        joined = "\n".join(sec)
        if any(re.match(r"^(?:需求|Requirements)\b", ln, re.I) for ln in sec):
            continue
        if any(re.match(r"^(?:插槽|Sockets)\s*[:：]", ln, re.I) for ln in sec):
            continue
        if len(sec) == 1 and re.match(r"^(?:物品等级|物品等級|Item Level)\s*[:：]\s*(\d+)", sec[0], re.I):
            ilvl = int(re.search(r"(\d+)", sec[0]).group(1))
            continue
        if any(re.match(r"^(?:已腐化|已汙染|Corrupted)$", ln, re.I) for ln in sec):
            corrupted = True
            continue
        if any(_CMP_PROP_LINE_RE.match(ln) for ln in sec):
            for ln in sec:
                if _cmp_parse_adv_header(ln) is not None:
                    continue
                qm = re.match(r"^(?:品质|品質|Quality)\s*[:：]\s*\+?(\d+)%", ln, re.I)
                if qm:
                    quality = int(qm.group(1))
                prop_lines.append(ln)
            continue
        if any(ln.startswith("「") or ln.startswith('"') for ln in sec) and len(sec) <= 3 and not re.search(r"\d", joined):
            continue

        cur_hdr: dict[str, Any] | None = None
        sec_is_implicit = "(implicit)" in joined.lower() or "(固定)" in joined or "(基底)" in joined
        for ln in sec:
            adv_hdr = _cmp_parse_adv_header(ln)
            if adv_hdr is not None:
                cur_hdr = adv_hdr
                continue
            if re.match(r"^(?:物品等级|物品等級|Item Level)\s*[:：]\s*(\d+)", ln, re.I):
                ilvl = int(re.search(r"(\d+)", ln).group(1))
                continue
            if re.match(r"^(?:未鉴定|Unidentified|可交易|Mirrored|已复制|已镜像|无法交易|不能交易|Cannot be traded)", ln, re.I):
                continue
            if _CMP_NON_MOD_RE.match(ln.strip()) and not cur_hdr:
                continue
            if _CMP_PROP_LINE_RE.match(ln):
                prop_lines.append(ln)
                continue
            clean = _cmp_clean_mod_line(ln)
            if not clean:
                continue
            is_imp = sec_is_implicit or (cur_hdr and cur_hdr.get("kind") in ("implicit", "enchant")) or ("(rune)" in ln.lower() or "(enchant)" in ln.lower() or "(附魔)" in ln or "(implicit)" in ln.lower())
            if is_imp:
                implicit_lines.append(clean)
            else:
                explicit_entries.append((clean, dict(cur_hdr) if cur_hdr else None))

    explicit_lines = [x[0] for x in explicit_entries]

    # 英文底材/词缀自动本地化（确保英文客户端粘贴也能正确进 pob2_calc 算分！）
    base_en = base_name if re.search(r"[A-Za-z]{3,}", base_name) else ""
    base_cn = i18n.translate_base(base_name) if base_en else base_name
    item_name_cn = item_name
    if rarity == "unique" and re.search(r"[A-Za-z]{3,}", item_name):
        u_rec = i18n.lookup_unique(item_name)
        if u_rec and u_rec.get("name"):
            item_name_cn = u_rec["name"]
    if not base_en:
        for b in atlas.bases:
            if b.get("name") == base_cn and b.get("english_name"):
                base_en = b["english_name"]
                break

    def _tr_line(ln: str) -> str:
        if re.search(r"[A-Za-z]{3,}", ln):
            tr = translate_mod_en_to_cn(ln, i18n)
            return tr or ln
        return ln

    prop_cn = [_tr_line(x) for x in prop_lines]
    imp_cn = [_tr_line(x) for x in implicit_lines]
    exp_cn = [_tr_line(x) for x in explicit_lines]
    local_stats = _extract_item_local_stats(prop_lines)

    _non_equip_hay = f"{item_class_raw} {base_name} {base_cn} {item_name}".lower()
    if any(
        k in _non_equip_hay
        for k in ("tablet", "waystone", "relic", "logbook", "barya", "ultimatum", "碑牌", "石板", "引路石", "换界石", "換界石", "圣物", "聖物", "日志", "日誌")
    ):
        return {
            "ok": False,
            "non_equippable": True,
            "slot_key": "",
            "slot_label": "",
            "error": "非穿戴装备（碑牌/引路石/圣物），不参与 PoB2 装备槽位换装对比。",
        }

    cat, matched_base = resolve_base_and_category(atlas, base_cn or item_name_cn, item_class_raw)
    slot_key = _normalize_slot_key(slot_override) or _infer_slot_key_from_category(cat, base_cn, item_class_raw)
    slot_label, slot_aliases = _SLOT_CANON_MAP.get(slot_key, ("主手武器", ["Weapon 1", "主手"]))

    # 词缀前后缀与 T 级鉴定（若剪贴板自带 PoE2 高级说明等阶，优先采信游戏真实等阶！）
    intel = get_mod_intel(atlas)
    classified_mods: list[dict[str, Any]] = []
    for idx_m, ln in enumerate(exp_cn):
        hdr_info = explicit_entries[idx_m][1] if idx_m < len(explicit_entries) else None
        cls = intel.classify_mod_line(cat, ln, ilvl_hint=ilvl) if cat else {}
        affix_final = (hdr_info.get("affix") if hdr_info and hdr_info.get("affix") else "") or cls.get("affix_type") or ""
        tier_final = (hdr_info.get("tier") if hdr_info and hdr_info.get("tier") is not None else None)
        if tier_final is None:
            tier_final = cls.get("tier")
        classified_mods.append({
            "text": ln,
            "affix_type": affix_final,
            "tier": tier_final,
            "tier_total": cls.get("tier_total"),
            "mod_name": cls.get("name") or cls.get("mod_name") or "",
        })

    candidate_item: dict[str, Any] = {
        "slot": slot_aliases[0],
        "name": item_name_cn or base_cn or "待测装备",
        "base": base_cn or (matched_base.get("name") if matched_base else ""),
        "rarity": rarity,
        "item_level": ilvl,
        "quality": quality,
        "corrupted": corrupted,
        "properties": prop_cn,
        "implicits": imp_cn,
        "explicits": exp_cn,
    }

    # 2) 计算换装前（当前角色）与换装后（替换对应槽位）的完整面板
    base_equip = [dict(x) for x in (equipment or []) if isinstance(x, dict)]
    has_pob_baseline = bool(base_equip)
    replaced_item = None
    swapped_equip: list[dict[str, Any]] = []
    replaced_flag = False
    for it in base_equip:
        it_slot_key = _normalize_slot_key(str(it.get("slot") or ""))
        if not replaced_flag and it_slot_key == slot_key:
            replaced_item = {
                "slot": it.get("slot") or slot_label,
                "name": it.get("name") or it.get("base") or "原装备",
                "base": it.get("base") or "",
                "rarity": it.get("rarity") or "rare",
                "explicits": (it.get("explicits") or [])[:8],
            }
            swapped_equip.append(candidate_item)
            replaced_flag = True
        else:
            swapped_equip.append(it)
    if not replaced_flag:
        swapped_equip.append(candidate_item)

    common_kw = dict(
        class_name=class_name,
        ascendancy_name=ascendancy_name,
        level=level,
        main_node_ids=main_node_ids,
        asc_node_ids=asc_node_ids,
        anoint_node_id=anoint_node_id,
        jewels=jewels,
        skills=skills,
        selected_skill=selected_skill,
        combat_config=combat_config,
    )
    before = calculate_pob2_build(equipment=base_equip, **common_kw)
    after = calculate_pob2_build(equipment=swapped_equip, **common_kw)

    def _pct(a: float, b: float) -> float:
        if abs(a) < 1e-6:
            return 100.0 if b > 0 else 0.0
        return round((b - a) / a * 100.0, 2)

    b_off, a_off = before["offense"], after["offense"]
    b_def, a_def = before["defense"], after["defense"]
    b_att, a_att = before["attributes"], after["attributes"]

    deltas = {
        "dps": round(a_off["total_dps"] - b_off["total_dps"], 1),
        "dps_pct": _pct(b_off["total_dps"], a_off["total_dps"]),
        "avg_hit": round(a_off["avg_hit"] - b_off["avg_hit"], 1),
        "ehp": round(a_def["ehp"] - b_def["ehp"], 1),
        "ehp_pct": _pct(b_def["ehp"], a_def["ehp"]),
        "life": int(a_def["life"] - b_def["life"]),
        "energy_shield": int(a_def["energy_shield"] - b_def["energy_shield"]),
        "mana": int(a_def["mana"] - b_def["mana"]),
        "spirit": int(a_def["spirit"] - b_def["spirit"]),
        "armour": int(a_def["armour"] - b_def["armour"]),
        "evasion": int(a_def["evasion"] - b_def["evasion"]),
        "phys_max_hit": int(a_def["phys_max_hit"] - b_def["phys_max_hit"]),
        "fire_res": int(a_def["fire_res"] - b_def["fire_res"]),
        "cold_res": int(a_def["cold_res"] - b_def["cold_res"]),
        "light_res": int(a_def["light_res"] - b_def["light_res"]),
        "chaos_res": int(a_def["chaos_res"] - b_def["chaos_res"]),
        "move_speed_pct": round(a_def["move_speed_pct"] - b_def["move_speed_pct"], 1),
        "str": int(a_att["str"] - b_att["str"]),
        "dex": int(a_att["dex"] - b_att["dex"]),
        "int": int(a_att["int"] - b_att["int"]),
    }

    t1_cnt = sum(1 for m in classified_mods if m.get("tier") == 1)
    t2_cnt = sum(1 for m in classified_mods if m.get("tier") == 2)
    warnings: list[str] = []

    if not has_pob_baseline:
        # 未导入 PoB2 角色码时，不拿 Lv.90 虚拟模板硬减出误导性的 "-94.5% DPS"，改为诚实的单件实测强度评估！
        if slot_key in ("weapon1", "weapon2"):
            deltas["dps"] = 0.0
            deltas["dps_pct"] = 0.0
        parts: list[str] = []
        if local_stats["total_dps"] > 0:
            sub = []
            if local_stats["pdps"] > 0:
                sub.append(f"物理 {local_stats['pdps']:.0f}")
            if local_stats["edps"] > 0:
                sub.append(f"元素 {local_stats['edps']:.0f}")
            if local_stats["cdps"] > 0:
                sub.append(f"混沌 {local_stats['cdps']:.0f}")
            parts.append(f"面板秒伤 {local_stats['total_dps']:.1f} DPS" + (f" ({'/'.join(sub)})" if sub else ""))
        def_bits = []
        if local_stats["armour"] > 0:
            def_bits.append(f"护甲 {local_stats['armour']}")
        if local_stats["evasion"] > 0:
            def_bits.append(f"闪避 {local_stats['evasion']}")
        if local_stats["energy_shield"] > 0:
            def_bits.append(f"护盾 {local_stats['energy_shield']}")
        if def_bits:
            parts.append(" · ".join(def_bits))
        if deltas["life"] > 0:
            parts.append(f"+{deltas['life']} 生命")
        if deltas["spirit"] > 0:
            parts.append(f"+{deltas['spirit']} 精魂")
        res_add = max(0, deltas["fire_res"]) + max(0, deltas["cold_res"]) + max(0, deltas["light_res"])
        if res_add > 0:
            parts.append(f"+{res_add}% 总元素抗")
        if t1_cnt or t2_cnt:
            parts.append(f"高阶词缀 {t1_cnt}×T1 / {t2_cnt}×T2")
        summary_body = " ｜ ".join(parts) if parts else f"{slot_label} · 已解析 {len(classified_mods)} 条词缀"
        verdict = f"{summary_body}（在设置页绑定 PoB2 角色码后可算精确换装 %DPS/%EHP）"
        verdict_level = "inspect"
    else:
        for rk, rlbl in (("fire_res", "火焰抗性"), ("cold_res", "冰霜抗性"), ("light_res", "闪电抗性")):
            if a_def[rk] < 75 and a_def[rk] < b_def[rk]:
                warnings.append(f"换装后{rlbl}降至 {a_def[rk]}%（未满 75%，需用符文/珠宝补 {75 - a_def[rk]}%）")
        if deltas["spirit"] < 0:
            warnings.append(f"精魂减少 {abs(deltas['spirit'])} 点，请检查常驻光环/精魂宝石是否够开")
        for ak, albl in (("str", "力量"), ("dex", "敏捷"), ("int", "智慧")):
            if deltas[ak] <= -15:
                warnings.append(f"{albl}下降 {abs(deltas[ak])} 点，留意技能宝石与装备穿戴需求")

        if deltas["dps_pct"] >= 3.0 and deltas["ehp_pct"] >= 0:
            verdict = f"强烈建议换装：DPS {deltas['dps_pct']:+.1f}%，有效生命 {deltas['ehp_pct']:+.1f}%"
            verdict_level = "upgrade"
        elif deltas["dps_pct"] >= 3.0 and deltas["ehp_pct"] < 0:
            verdict = f"进攻提升（DPS {deltas['dps_pct']:+.1f}%），生存略降（EHP {deltas['ehp_pct']:+.1f}%），可按需权衡"
            verdict_level = "tradeoff"
        elif deltas["ehp_pct"] >= 5.0 and deltas["dps_pct"] >= -2.0:
            verdict = f"防御显著提升（EHP {deltas['ehp_pct']:+.1f}%），输出基本持平（{deltas['dps_pct']:+.1f}%）"
            verdict_level = "upgrade"
        elif deltas["dps_pct"] <= -2.0 and deltas["ehp_pct"] <= -2.0:
            verdict = f"不建议替换：DPS（{deltas['dps_pct']:+.1f}%）与 EHP（{deltas['ehp_pct']:+.1f}%）均低于当前装备"
            verdict_level = "downgrade"
        elif deltas["dps_pct"] <= -5.0:
            verdict = f"输出明显下降：DPS {deltas['dps_pct']:+.1f}% ｜ EHP {deltas['ehp_pct']:+.1f}%"
            verdict_level = "downgrade"
        else:
            verdict = f"接近平替：DPS {deltas['dps_pct']:+.1f}% ｜ EHP {deltas['ehp_pct']:+.1f}%"
            verdict_level = "sidegrade"

    return {
        "ok": True,
        "has_pob_baseline": has_pob_baseline,
        "slot_key": slot_key,
        "slot_label": slot_label,
        "slot_options": [{"key": k, "label": v[0]} for k, v in _SLOT_CANON_MAP.items()],
        "local_stats": local_stats,
        "parsed_item": {
            "name": candidate_item["name"],
            "base_name": candidate_item["base"],
            "base_en": base_en,
            "category": cat,
            "rarity": rarity,
            "item_level": ilvl,
            "quality": quality,
            "corrupted": corrupted,
            "implicits": imp_cn,
            "classified_mods": classified_mods,
            "t1_count": t1_cnt,
            "t2_count": t2_cnt,
        },
        "replaced_item": replaced_item,
        "active_skill": after["active_skill"]["name"],
        "before": {"offense": b_off, "defense": b_def, "attributes": b_att},
        "after": {"offense": a_off, "defense": a_def, "attributes": a_att},
        "deltas": deltas,
        "verdict": verdict,
        "verdict_level": verdict_level,
        "warnings": warnings,
        "trade_search": _build_trade2_search(
            candidate_item["name"], candidate_item["base"], base_en, rarity, ilvl, exp_cn, realm=realm
        ),
    }
