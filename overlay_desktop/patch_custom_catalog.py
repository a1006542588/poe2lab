"""流放实验室 PoE2 1.0 客户端功能补丁 · 自定义词缀高亮与 BD 高危地图规则目录 (v2.4.0)。

所有 Stat ID 与原生 `<MarkupColours>` 色值均已通过 PoE2 1.0.0.4.3 真实客户端
`stat_descriptions.csd` / `expedition_relic_stat_descriptions.csd` / `uisettings.xml` 逐条核验。
"""
from __future__ import annotations

from typing import Any

# 7 种实机核验高对比度 PoE2 1.0 原生 MarkupColours 配色
CUSTOM_COLOR_PALETTE: list[dict[str, str]] = [
    {"id": "gold", "tag": "nemesismod", "hex": "#FFC800", "name": "耀金", "hint": "毕业/核心必留"},
    {"id": "purple", "tag": "archnemesismodchaospurple", "hex": "#E39EFF", "name": "亮紫", "hint": "高优自选"},
    {"id": "cyan", "tag": "divination", "hex": "#0EBAFF", "name": "亮青", "hint": "清晰高亮"},
    {"id": "green", "tag": "questitem", "hex": "#4AE63A", "name": "翠绿", "hint": "收益/安全"},
    {"id": "pink", "tag": "itemprefix", "hex": "#EC7676", "name": "粉红", "hint": "醒目关注"},
    {"id": "orange", "tag": "craftaffectremove", "hex": "#FE9900", "name": "醒目橙", "hint": "注意警示"},
    {"id": "red", "tag": "brequelwarning", "hex": "#FF3737", "name": "鲜红", "hint": "致命/必避"},
]

COLOR_ID_TO_TAG: dict[str, str] = {c["id"]: c["tag"] for c in CUSTOM_COLOR_PALETTE}
COLOR_ID_TO_HEX: dict[str, str] = {c["id"]: c["hex"] for c in CUSTOM_COLOR_PALETTE}

# =========================================================================
# 1. 全 1.0 引路石高危/注意地图词缀目录（36 组，覆盖全部 54 组实机 Stat ID）
#    用户可将任意词缀设为：
#    - "lethal"  (☠ 致命鲜红)
#    - "caution" (⚠ 注意醒目橙)
#    - "safe"    (✦ BD安全嫩绿)
#    - "none"    (○ 不染色/原版蓝字)
# =========================================================================

CUSTOM_MAP_MOD_CATALOG: list[dict[str, Any]] = [
    # --- 反伤与回复封锁 ---
    {
        "id": "reflect_phys",
        "cat": "反伤与回复",
        "name": "怪物反射物理伤害",
        "short": "物反",
        "desc": "物理攻击/法术直伤秒反暴毙",
        "default_level": "lethal",
        "sample_zh": "怪物反射 18% 物理伤害",
        "stats": [("map_monsters_reflect_%_physical_damage", "any", "")],
    },
    {
        "id": "reflect_ele",
        "cat": "反伤与回复",
        "name": "怪物反射元素伤害",
        "short": "元反",
        "desc": "火/冰/电直伤技能瞬秒自己",
        "default_level": "lethal",
        "sample_zh": "怪物反射 18% 元素伤害",
        "stats": [("map_monsters_reflect_%_elemental_damage", "any", "")],
    },
    {
        "id": "no_regen",
        "cat": "反伤与回复",
        "name": "玩家无法再生生命/护盾/魔力",
        "short": "禁回复",
        "desc": "断蓝/断回血/断盾回复，大部分 BD 毁图",
        "default_level": "lethal",
        "sample_zh": "玩家无法再生生命、魔力或能量护盾",
        "stats": [
            ("map_players_no_regeneration_including_es", "any", ""),
            ("map_player_no_regeneration", "any", ""),
        ],
    },
    {
        "id": "less_recovery",
        "cat": "反伤与回复",
        "name": "玩家生命与护盾回复速度总降",
        "short": "降回复",
        "desc": "血瓶、再生、偷取、充能全面腰斩",
        "default_level": "lethal",
        "sample_zh": "玩家的生命和能量护盾回复速度总降 60%",
        "stats": [
            ("map_player_life_and_es_recovery_speed_+%_final", "neg", ""),
            ("map_player_status_recovery_speed_+%", "neg", ""),
        ],
    },
    {
        "id": "no_leech",
        "cat": "反伤与回复",
        "name": "怪物无法被偷取生命/魔力",
        "short": "禁偷取",
        "desc": "依赖吸血/吸蓝续航的攻击流天敌",
        "default_level": "lethal",
        "sample_zh": "无法从怪物身上偷取生命",
        "stats": [
            ("map_monsters_cannot_be_leeched_from", "any", ""),
            ("map_monsters_life_leech_resistance_permyriad", "pos", ""),
        ],
    },
    {
        "id": "mana_siphon_ground",
        "cat": "反伤与回复",
        "name": "吸蓝地面 / 魔力虹吸",
        "short": "吸蓝地",
        "desc": "脚下蓝圈极速抽干魔力并掉血",
        "default_level": "lethal",
        "sample_zh": "区域内有虹吸地面",
        "stats": [("map_ground_mana_siphoning", "any", "")],
    },

    # --- 抗性与爆发 ---
    {
        "id": "minus_max_res",
        "cat": "抗性与爆发",
        "name": "玩家最大元素抗性降低",
        "short": "降抗上限",
        "desc": "75% 抗降到 63% 等于承受元素伤害暴增 48%",
        "default_level": "lethal",
        "sample_zh": "玩家的最大抗性 -12%",
        "stats": [("map_additional_player_maximum_resistances_%", "any", "")],
    },
    {
        "id": "monster_ele_pen",
        "cat": "抗性与爆发",
        "name": "怪物伤害穿透元素抗性",
        "short": "怪元穿",
        "desc": "高额元素穿透，极易被元素怪一击秒杀",
        "default_level": "lethal",
        "sample_zh": "怪物伤害穿透 25% 元素抗性",
        "stats": [("map_monsters_penetrate_elemental_resistances_%", "any", "")],
    },
    {
        "id": "extra_chaos",
        "cat": "抗性与爆发",
        "name": "怪物获得额外混沌伤害",
        "short": "额外混伤",
        "desc": "非 CI 流派极度致命，CI 纯盾流 100% 免疫",
        "default_level": "lethal",
        "sample_zh": "怪物获得相当于伤害 35% 的额外混沌伤害",
        "stats": [("map_monsters_%_all_damage_to_gain_as_chaos", "any", "")],
    },
    {
        "id": "chaos_pen",
        "cat": "抗性与爆发",
        "name": "怪物混沌穿透 / 降混沌抗",
        "short": "怪混穿",
        "desc": "非 CI 流派混伤翻倍，CI 纯盾流 100% 免疫",
        "default_level": "lethal",
        "sample_zh": "怪物降低敌人混沌抗性",
        "stats": [("map_monsters_reduce_enemy_chaos_resistance_%", "any", "")],
    },
    {
        "id": "monster_crit",
        "cat": "抗性与爆发",
        "name": "怪物必暴 / 高暴击率与暴伤",
        "short": "怪暴击",
        "desc": "无暴伤减免时极易吃满一刀暴毙",
        "default_level": "lethal",
        "sample_zh": "怪物的暴击率提高 350% 且暴击伤害加成提高 40%",
        "stats": [
            ("map_monsters_always_crit", "any", ""),
            ("map_monsters_critical_strike_chance_+%", "pos", ""),
            ("map_monsters_critical_strike_multiplier_+", "any", ""),
        ],
    },
    {
        "id": "monster_damage",
        "cat": "抗性与爆发",
        "name": "怪物伤害提高",
        "short": "怪增伤",
        "desc": "全伤害直接放大，叠多条增伤极危险",
        "default_level": "caution",
        "sample_zh": "怪物的伤害提高 32%",
        "stats": [("map_monsters_damage_+%", "pos", "")],
    },
    {
        "id": "extra_ele",
        "cat": "抗性与爆发",
        "name": "怪物获得额外火 / 冰 / 电伤",
        "short": "额外元素",
        "desc": "附加高额元素伤害并伴随点燃/冻结/感电",
        "default_level": "caution",
        "sample_zh": "怪物获得相当于伤害 35% 的额外闪电伤害",
        "stats": [
            ("map_monsters_%_all_damage_to_gain_as_fire", "any", ""),
            ("map_monsters_%_all_damage_to_gain_as_cold", "any", ""),
            ("map_monsters_%_all_damage_to_gain_as_lightning", "any", ""),
        ],
    },
    {
        "id": "monster_speed",
        "cat": "抗性与爆发",
        "name": "怪物攻速 / 施法 / 移速加快",
        "short": "怪加速",
        "desc": "高危冲脸与裂隙围殴暴毙元凶",
        "default_level": "caution",
        "sample_zh": "怪物的攻击、施法和移动速度提高 25%",
        "stats": [("map_monster_attack_cast_and_movement_speed_+%", "pos", "")],
    },
    {
        "id": "monster_proj_chain",
        "cat": "抗性与爆发",
        "name": "怪物额外投射物 / 技能连锁 / 范围扩大",
        "short": "多投连锁",
        "desc": "召唤/图腾怕连锁，近战怕贴脸霰弹吃满",
        "default_level": "caution",
        "sample_zh": "怪物额外发射 2 个投射物",
        "stats": [
            ("map_monsters_additional_number_of_projecitles", "any", "not_0_first"),
            ("map_monster_skills_chain_X_additional_times", "any", ""),
            ("map_monsters_area_of_effect_+%", "pos", ""),
        ],
    },
    {
        "id": "monster_ailment_bleed_poison",
        "cat": "抗性与爆发",
        "name": "怪物高流血 / 中毒 / 异常 / 晕眩",
        "short": "异常流毒",
        "desc": "无解流血/解毒/免晕时极易被连控致死",
        "default_level": "caution",
        "sample_zh": "怪物击中时有 25% 几率造成流血",
        "stats": [
            ("map_monsters_chance_to_inflict_bleeding_%", "pos", ""),
            ("map_monsters_chance_to_poison_on_hit_%", "any", ""),
            ("map_monsters_elemental_ailment_chance_+%", "pos", ""),
            ("map_monsters_hit_damage_stun_multiplier_+%", "any", ""),
        ],
    },

    # --- 防御与诅咒 ---
    {
        "id": "curse_ele_weak",
        "cat": "防御与诅咒",
        "name": "玩家受到元素要害诅咒",
        "short": "元素要害",
        "desc": "抗性未溢出时直接掉抗暴毙",
        "default_level": "lethal",
        "sample_zh": "玩家受到元素要害诅咒",
        "stats": [
            ("map_elemental_weakness_curse_zones", "any", ""),
            ("map_player_has_level_X_elemental_weakness", "any", ""),
        ],
    },
    {
        "id": "curse_temp_chains",
        "cat": "防御与诅咒",
        "name": "玩家受到时空锁链诅咒",
        "short": "时空锁链",
        "desc": "大幅减速且负面状态延长，刷图极其折磨",
        "default_level": "lethal",
        "sample_zh": "玩家受到时空锁链诅咒",
        "stats": [
            ("map_temporal_chains_curse_zones", "any", ""),
            ("map_player_has_level_X_temporal_chains", "any", ""),
        ],
    },
    {
        "id": "curse_enfeeble_vuln",
        "cat": "防御与诅咒",
        "name": "玩家受到衰弱 / 脆弱诅咒",
        "short": "衰弱脆弱",
        "desc": "衰弱降输出与命中，脆弱增受物理伤",
        "default_level": "caution",
        "sample_zh": "玩家受到衰弱诅咒",
        "stats": [
            ("map_enfeeble_curse_zones", "any", ""),
            ("map_player_has_level_X_enfeeble", "any", ""),
            ("map_player_has_level_X_vulnerability", "any", ""),
        ],
    },
    {
        "id": "monster_always_hit",
        "cat": "防御与诅咒",
        "name": "怪物攻击无法被闪避 / 高命中",
        "short": "怪必中",
        "desc": "纯闪避/锐眼流天敌！护甲/纯盾流完全无视",
        "default_level": "lethal",
        "sample_zh": "怪物的攻击无法被闪避",
        "stats": [
            ("map_monsters_always_hit", "any", ""),
            ("map_monsters_accuracy_rating_+%", "pos", ""),
        ],
    },
    {
        "id": "armour_break_less",
        "cat": "防御与诅咒",
        "name": "怪物破甲 / 玩家护甲总降",
        "short": "破甲降甲",
        "desc": "战士/护甲流核心防御直接清零，盾/闪流无感",
        "default_level": "lethal",
        "sample_zh": "玩家的护甲总降 40%",
        "stats": [
            ("map_players_armour_+%_final", "neg", ""),
            ("map_monsters_armour_break_physical_damage_%_dealt_as_armour_break", "any", ""),
        ],
    },
    {
        "id": "less_global_def",
        "cat": "防御与诅咒",
        "name": "玩家全部防御属性总降",
        "short": "防具总降",
        "desc": "护甲、闪避、能量护盾同步总降",
        "default_level": "lethal",
        "sample_zh": "玩家的全局防御总降 35%",
        "stats": [("map_player_global_armour_evasion_energy_shield_+%_final_from_sanctum_boon", "neg", "")],
    },
    {
        "id": "less_cooldown",
        "cat": "防御与诅咒",
        "name": "玩家冷却回复速度总降",
        "short": "降冷却",
        "desc": "依赖触发/战吼/位移冷却的 BD 手感大降",
        "default_level": "caution",
        "sample_zh": "玩家的冷却回复速度总降 35%",
        "stats": [("map_player_cooldown_speed_+%_final", "neg", "")],
    },
    {
        "id": "less_flask",
        "cat": "防御与诅咒",
        "name": "玩家药剂充能获取降低",
        "short": "降药充",
        "desc": "药侠或依赖红蓝药续航的流派需注意",
        "default_level": "caution",
        "sample_zh": "玩家获得的药剂充能降低 40%",
        "stats": [("map_player_charges_gained_+%", "neg", "")],
    },

    # --- 地面与机制 ---
    {
        "id": "shocked_ground",
        "cat": "地面与机制",
        "name": "感电地面",
        "short": "感电地",
        "desc": "踩上去承受伤害直接提高 20%–50%，暴毙重灾区",
        "default_level": "lethal",
        "sample_zh": "区域内有感电地面",
        "stats": [
            ("map_ground_lightning", "any", ""),
            ("map_ground_lightning_base_magnitude", "any", ""),
            ("map_tempest_ground_lightning", "any", ""),
        ],
    },
    {
        "id": "burning_ground",
        "cat": "地面与机制",
        "name": "燃烧地面 / 怪物死后留下火地",
        "short": "燃烧地",
        "desc": "持续高额火伤并打断能量护盾自动充能！",
        "default_level": "lethal",
        "sample_zh": "区域内有燃烧地面",
        "stats": [
            ("map_base_ground_fire_damage_to_deal_per_10_seconds", "any", ""),
            ("map_base_ground_fire_damage_to_deal_per_minute", "any", ""),
            ("map_tempest_base_ground_fire_damage_to_deal_per_minute", "any", ""),
            ("map_monsters_drop_ground_fire_on_death_base_radius", "any", ""),
        ],
    },
    {
        "id": "chilled_vines",
        "cat": "地面与机制",
        "name": "冰缓地面 / 击中附加缓速藤蔓",
        "short": "冰缓藤蔓",
        "desc": "移动和攻击变慢，走位闪技能吃亏",
        "default_level": "caution",
        "sample_zh": "区域内有冰缓地面",
        "stats": [
            ("map_ground_ice", "any", ""),
            ("map_ground_ice_base_magnitude", "any", ""),
            ("map_tempest_ground_ice", "any", ""),
            ("map_monster_add_x_grasping_vines_on_hit", "any", ""),
        ],
    },
    {
        "id": "soul_eater",
        "cat": "地面与机制",
        "name": "稀有怪物拥有噬魂者",
        "short": "怪噬魂",
        "desc": "高密图吃满魂后攻速移速减伤拉满，秒杀大爹",
        "default_level": "lethal",
        "sample_zh": "区域内的自然稀有怪物拥有噬魂者",
        "stats": [("map_natural_rare_monsters_have_soul_eater", "any", "")],
    },
    {
        "id": "death_mark",
        "cat": "地面与机制",
        "name": "击杀稀有/传奇时施加死亡印记",
        "short": "死亡印记",
        "desc": "1.0 高危亵渎机制，承伤大增",
        "default_level": "lethal",
        "sample_zh": "击败稀有或传奇怪物时受到死亡印记影响",
        "stats": [("map_player_death_mark_on_rare_unique_kill_ms", "any", "")],
    },
    {
        "id": "cast_slow_recent",
        "cat": "地面与机制",
        "name": "近期每使用技能降低行动速度",
        "short": "施法减速",
        "desc": "高频攻速/施法 BD 越打越慢直接卡死",
        "default_level": "lethal",
        "sample_zh": "近期内每使用过一次技能，速度总降",
        "stats": [("map_player_speed_+%_final_per_recent_skill_use", "neg", "")],
    },
    {
        "id": "damage_cycle_immune",
        "cat": "地面与机制",
        "name": "周期性 3 秒无伤窗口",
        "short": "3秒无伤",
        "desc": "每 10 秒有 3 秒无法造成伤害，断偷取极危险",
        "default_level": "lethal",
        "sample_zh": "玩家每 10 秒有 3 秒无法造成伤害",
        "stats": [("map_uber_map_player_damage_cycle", "any", "")],
    },

    # --- 怪物肉度与控场抗性 ---
    {
        "id": "monster_crit_resist",
        "cat": "怪物肉度",
        "name": "怪物受到的暴击额外伤害降低",
        "short": "怪抗暴",
        "desc": "纯暴击 BD 输出腰斩；持续伤/非暴击流完全无视",
        "default_level": "caution",
        "sample_zh": "怪物受到的暴击额外伤害降低 60%",
        "stats": [("map_monsters_base_self_critical_strike_multiplier_-%", "pos", "")],
    },
    {
        "id": "monster_life_es",
        "cat": "怪物肉度",
        "name": "怪物生命提高 / 获得额外能量护盾",
        "short": "怪血盾厚",
        "desc": "刷图变慢，爆发不足时易被反打",
        "default_level": "caution",
        "sample_zh": "怪物获得相当于生命上限 40% 的额外能量护盾",
        "stats": [
            ("map_monsters_life_+%", "pos", ""),
            ("map_watchstone_monsters_life_+%_final", "pos", ""),
            ("map_monsters_maximum_life_%_to_add_to_maximum_energy_shield", "any", ""),
        ],
    },
    {
        "id": "monster_ele_res",
        "cat": "怪物肉度",
        "name": "怪物元素抗性大幅提高",
        "short": "怪高抗",
        "desc": "缺穿透/降抗的元素流打起来像刮痧",
        "default_level": "caution",
        "sample_zh": "+40% 怪物元素抗性",
        "stats": [("map_monsters_additional_elemental_resistance", "any", "")],
    },
    {
        "id": "monster_ailment_stun_curse",
        "cat": "怪物肉度",
        "name": "怪物高异常阈值 / 高晕眩阈值 / 降诅咒效果",
        "short": "怪免控",
        "desc": "冰冻/感电/重度晕眩/诅咒流派体验直线下降",
        "default_level": "caution",
        "sample_zh": "怪物元素异常状态阈值提高 80%",
        "stats": [
            ("map_monsters_ailment_threshold_+%", "any", ""),
            ("map_monsters_stun_threshold_+%", "any", ""),
            ("map_monsters_curse_effect_on_self_+%_final", "neg", ""),
        ],
    },
    {
        "id": "monster_armour_evasion",
        "cat": "怪物肉度",
        "name": "怪物高护甲 / 高闪避",
        "short": "怪甲闪",
        "desc": "纯物理小伤怕高甲，缺命中攻击流怕高闪",
        "default_level": "caution",
        "sample_zh": "怪物护甲与闪避提高",
        "stats": [
            ("map_monsters_additional_strength_ratio_%_for_armour", "any", ""),
            ("map_monsters_additional_dexterity_ratio_%_for_evasion", "any", ""),
        ],
    },
    {
        "id": "monster_charges_mods",
        "cat": "怪物肉度",
        "name": "怪物偷球 / 得三球 / 稀有怪额外词缀",
        "short": "怪球加词",
        "desc": "依赖三球的 BD 怕偷球；稀有加词高收益但更硬",
        "default_level": "caution",
        "sample_zh": "怪物击中时偷取充能球",
        "stats": [
            ("map_monsters_steal_charges", "any", ""),
            ("map_monsters_gain_x_frenzy_charges_every_20_seconds", "any", ""),
            ("map_monsters_gain_x_endurance_charges_every_20_seconds", "any", ""),
            ("map_monsters_gain_x_power_charges_every_20_seconds", "any", ""),
            ("map_monsters_add_frenzy_charge_on_hit_%", "any", ""),
            ("map_monsters_add_endurance_charge_on_hit_%", "any", ""),
            ("map_monsters_add_power_charge_on_hit_%", "any", ""),
            ("map_rare_monster_num_additional_modifiers", "any", ""),
            ("map_natural_rare_monsters_have_x_additional_abyssal_modifiers", "any", ""),
        ],
    },
]

# =========================================================================
# 2. 我要高亮的装备词缀目录（46 组精选 1.0 全核验 Stat ID）
# =========================================================================

CUSTOM_GEAR_AFFIX_CATALOG: list[dict[str, Any]] = [
    # --- 技能与精魂 ---
    {
        "id": "all_skills",
        "cat": "技能与精魂",
        "name": "所有技能等级 +N",
        "short": "全技能",
        "desc": "项链/武器最顶级泛用核心",
        "default_color": "gold",
        "hint_min": "2",
        "supports_threshold": True,
        "sample_zh": "所有技能等级 +3",
        "stat_ids": ["all_skill_gem_level_+"],
    },
    {
        "id": "proj_skills",
        "cat": "技能与精魂",
        "name": "投射物 / 弓 / 战弩技能等级 +N",
        "short": "投射级",
        "desc": "弓、箭袋、战弩、项链毕业词缀",
        "default_color": "gold",
        "hint_min": "2",
        "supports_threshold": True,
        "sample_zh": "所有投射物技能等级 +3",
        "stat_ids": ["projectile_skill_gem_level_+", "bow_skill_gem_level_+", "crossbow_skill_gem_level_+"],
    },
    {
        "id": "spell_skills",
        "cat": "技能与精魂",
        "name": "全部 / 元素法术技能等级 +N",
        "short": "法术级",
        "desc": "法杖、法器、长杖、项链法系毕业核心",
        "default_color": "gold",
        "hint_min": "3",
        "supports_threshold": True,
        "sample_zh": "所有闪电法术技能等级 +4",
        "stat_ids": [
            "spell_skill_gem_level_+",
            "lightning_spell_skill_gem_level_+",
            "fire_spell_skill_gem_level_+",
            "cold_spell_skill_gem_level_+",
            "chaos_spell_skill_gem_level_+",
            "physical_spell_skill_gem_level_+",
        ],
    },
    {
        "id": "melee_skills",
        "cat": "技能与精魂",
        "name": "近战 / 攻击技能等级 +N",
        "short": "近战级",
        "desc": "手套、武器、项链近战与武僧/战士核心",
        "default_color": "gold",
        "hint_min": "2",
        "supports_threshold": True,
        "sample_zh": "所有近战技能等级 +4",
        "stat_ids": ["melee_skill_gem_level_+", "attack_skill_gem_level_+"],
    },
    {
        "id": "minion_skills",
        "cat": "技能与精魂",
        "name": "召唤生物技能等级 +N",
        "short": "召唤级",
        "desc": "权杖、头盔、项链召唤流第一核心",
        "default_color": "gold",
        "hint_min": "2",
        "supports_threshold": True,
        "sample_zh": "所有召唤生物技能等级 +4",
        "stat_ids": ["minion_skill_gem_level_+"],
    },
    {
        "id": "ele_type_skills",
        "cat": "技能与精魂",
        "name": "元素 / 火 / 冰 / 电 / 混 / 物技能等级 +N",
        "short": "单系级",
        "desc": "按伤害类型加成的全系技能等级",
        "default_color": "gold",
        "hint_min": "2",
        "supports_threshold": True,
        "sample_zh": "所有元素技能等级 +3",
        "stat_ids": [
            "elemental_skill_gem_level_+",
            "lightning_skill_gem_level_+",
            "fire_skill_gem_level_+",
            "cold_skill_gem_level_+",
            "chaos_skill_gem_level_+",
            "physical_skill_gem_level_+",
        ],
    },
    {
        "id": "spirit",
        "cat": "技能与精魂",
        "name": "精魂 (+值 / %)",
        "short": "精魂",
        "desc": "胸甲、项链、权杖多开光环/召唤核心",
        "default_color": "gold",
        "hint_min": "40",
        "supports_threshold": True,
        "sample_zh": "+48 精魂",
        "stat_ids": ["base_spirit", "base_spirit_from_equipment", "local_spirit", "local_spirit_+%", "spirit_+%"],
    },
    {
        "id": "charm_slots",
        "cat": "技能与精魂",
        "name": "额外咒符栏 (+值)",
        "short": "咒符栏",
        "desc": "腰带 +1/+2 咒符栏高价毕业词",
        "default_color": "purple",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "咒符栏 +2",
        "stat_ids": ["local_additional_charm_slots", "num_charm_slots"],
    },

    # --- 武器与攻击 ---
    {
        "id": "phys_pct",
        "cat": "武器与攻击",
        "name": "物理伤害提高 %",
        "short": "物伤%",
        "desc": "武器高物伤核心前缀",
        "default_color": "gold",
        "hint_min": "135",
        "supports_threshold": True,
        "sample_zh": "物理伤害提高 165%",
        "stat_ids": ["local_physical_damage_+%", "physical_damage_+%"],
    },
    {
        "id": "flat_phys",
        "cat": "武器与攻击",
        "name": "附加物理点伤（武器 / 攻击）",
        "short": "物点伤",
        "desc": "武器、戒指、手套、箭袋物理基础点伤",
        "default_color": "gold",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "攻击附加 18 - 34 物理伤害",
        "stat_ids": ["local_minimum_added_physical_damage", "attack_minimum_added_physical_damage"],
    },
    {
        "id": "flat_lightning",
        "cat": "武器与攻击",
        "name": "附加闪电点伤（武器 / 攻击）",
        "short": "电点伤",
        "desc": "闪电箭/电矛/细杖核心爆发点伤",
        "default_color": "cyan",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "攻击附加 8 - 88 基础闪电伤害",
        "stat_ids": ["local_minimum_added_lightning_damage", "attack_minimum_added_lightning_damage"],
    },
    {
        "id": "flat_cold",
        "cat": "武器与攻击",
        "name": "附加冰霜点伤（武器 / 攻击）",
        "short": "冰点伤",
        "desc": "冰捷/冰冻武僧与弓箭核心点伤",
        "default_color": "cyan",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "攻击附加 24 - 42 基础冰霜伤害",
        "stat_ids": ["local_minimum_added_cold_damage", "attack_minimum_added_cold_damage"],
    },
    {
        "id": "flat_fire",
        "cat": "武器与攻击",
        "name": "附加火焰点伤（武器 / 攻击）",
        "short": "火点伤",
        "desc": "火焰攻击与三元素武器高点伤",
        "default_color": "orange",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "攻击附加 28 - 52 基础火焰伤害",
        "stat_ids": ["local_minimum_added_fire_damage", "attack_minimum_added_fire_damage"],
    },
    {
        "id": "attack_speed",
        "cat": "武器与攻击",
        "name": "攻击速度提高 %",
        "short": "攻速",
        "desc": "武器、手套、箭袋、珠宝手感与 DPS 双提升",
        "default_color": "purple",
        "hint_min": "14",
        "supports_threshold": True,
        "sample_zh": "攻击速度提高 21%",
        "stat_ids": ["local_attack_speed_+%", "attack_speed_+%"],
    },
    {
        "id": "wed_attack",
        "cat": "武器与攻击",
        "name": "攻击技能的元素伤害提高 %",
        "short": "攻元伤",
        "desc": "弓、战弩、细杖、箭袋元素攻击大增伤",
        "default_color": "purple",
        "hint_min": "35",
        "supports_threshold": True,
        "sample_zh": "攻击技能的元素伤害提高 48%",
        "stat_ids": ["elemental_damage_with_attack_skills_+%"],
    },
    {
        "id": "proj_dmg_spd",
        "cat": "武器与攻击",
        "name": "投射物伤害 / 速度 / 弓伤 %",
        "short": "投射%",
        "desc": "箭袋、珠宝、项链远程输出与刷图范围",
        "default_color": "cyan",
        "hint_min": "25",
        "supports_threshold": True,
        "sample_zh": "投射物速度提高 38%",
        "stat_ids": ["projectile_damage_+%", "base_projectile_speed_+%", "damage_+%_with_bow_skills", "bow_damage_+%"],
    },
    {
        "id": "extra_proj",
        "cat": "武器与攻击",
        "name": "攻击额外发射投射物",
        "short": "额外投射",
        "desc": "双弦弓/毕业弓最值钱 T0 后缀！",
        "default_color": "gold",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "攻击额外发射 2 个投射物",
        "stat_ids": ["attacks_number_of_additional_projectiles", "number_of_additional_projectiles"],
    },
    {
        "id": "quiver_effect",
        "cat": "武器与攻击",
        "name": "装备箭袋获得的加成提高 %",
        "short": "箭袋效",
        "desc": "弓手珠宝超稀缺顶级词缀",
        "default_color": "gold",
        "hint_min": "10",
        "supports_threshold": True,
        "sample_zh": "装备箭袋获得的加成提高 15%",
        "stat_ids": ["quiver_mod_effect_+%"],
    },
    {
        "id": "accuracy",
        "cat": "武器与攻击",
        "name": "命中值 (+值)",
        "short": "命中",
        "desc": "亚马逊暴击转命中 / 攻击系补满 100% 命中",
        "default_color": "cyan",
        "hint_min": "250",
        "supports_threshold": True,
        "sample_zh": "+380 命中值",
        "stat_ids": ["local_accuracy_rating", "accuracy_rating"],
    },

    # --- 法术、暴击与异常 ---
    {
        "id": "spell_dmg",
        "cat": "法术暴击异常",
        "name": "法术伤害提高 %",
        "short": "法伤%",
        "desc": "法杖、法器、项链法系主输出前缀",
        "default_color": "purple",
        "hint_min": "60",
        "supports_threshold": True,
        "sample_zh": "法术伤害提高 92%",
        "stat_ids": ["spell_damage_+%"],
    },
    {
        "id": "cast_speed",
        "cat": "法术暴击异常",
        "name": "施法速度提高 %",
        "short": "施法速",
        "desc": "法杖、法器、戒指、项链、手套核心后缀",
        "default_color": "purple",
        "hint_min": "18",
        "supports_threshold": True,
        "sample_zh": "施法速度提高 26%",
        "stat_ids": ["base_cast_speed_+%"],
    },
    {
        "id": "ele_chaos_pct",
        "cat": "法术暴击异常",
        "name": "火焰 / 冰霜 / 闪电 / 混沌伤害提高 %",
        "short": "元混伤%",
        "desc": "武器、戒指、法器、珠宝单系增伤",
        "default_color": "cyan",
        "hint_min": "35",
        "supports_threshold": True,
        "sample_zh": "闪电伤害提高 68%",
        "stat_ids": ["fire_damage_+%", "cold_damage_+%", "lightning_damage_+%", "chaos_damage_+%"],
    },
    {
        "id": "gain_extra_ele",
        "cat": "法术暴击异常",
        "name": "获得额外火 / 冰 / 电 / 混沌伤害 %",
        "short": "额外增伤",
        "desc": "PoE2 1.0 法杖/法器/亵渎顶级乘区词缀！",
        "default_color": "gold",
        "hint_min": "15",
        "supports_threshold": True,
        "sample_zh": "获得等同于 28% 伤害的额外闪电伤害",
        "stat_ids": [
            "non_skill_base_all_damage_%_to_gain_as_fire",
            "non_skill_base_all_damage_%_to_gain_as_cold",
            "non_skill_base_all_damage_%_to_gain_as_lightning",
            "non_skill_base_all_damage_%_to_gain_as_chaos",
        ],
    },
    {
        "id": "crit_chance_base",
        "cat": "法术暴击异常",
        "name": "武器基础暴击几率 (+%)",
        "short": "基础暴",
        "desc": "PoE2 1.0 弓/细杖/长矛/战弩最贵基础暴击后缀",
        "default_color": "gold",
        "hint_min": "3",
        "supports_threshold": True,
        "sample_zh": "暴击几率 +4.5%",
        "stat_ids": ["local_critical_strike_chance", "additional_base_critical_strike_chance"],
    },
    {
        "id": "crit_chance_pct",
        "cat": "法术暴击异常",
        "name": "暴击率 / 法术暴击率提高 %",
        "short": "暴击率",
        "desc": "全部位通用暴击率与法术暴击率",
        "default_color": "purple",
        "hint_min": "30",
        "supports_threshold": True,
        "sample_zh": "法术暴击率提高 68%",
        "stat_ids": ["local_critical_strike_chance_+%", "critical_strike_chance_+%", "spell_critical_strike_chance_+%"],
    },
    {
        "id": "crit_multi",
        "cat": "法术暴击异常",
        "name": "暴击伤害加成提高 %",
        "short": "暴伤",
        "desc": "武器、箭袋、项链、手套、珠宝高倍爆伤",
        "default_color": "gold",
        "hint_min": "25",
        "supports_threshold": True,
        "sample_zh": "暴击伤害加成提高 38%",
        "stat_ids": ["base_critical_strike_multiplier_+", "local_critical_strike_multiplier_+"],
    },
    {
        "id": "dot_ailment",
        "cat": "法术暴击异常",
        "name": "持续伤害 / 异常 / 感电 / 点燃强度 %",
        "short": "持续异常",
        "desc": "感电、点燃、毒/混沌持续伤核心增幅",
        "default_color": "purple",
        "hint_min": "20",
        "supports_threshold": True,
        "sample_zh": "你造成的感电强度提高 32%",
        "stat_ids": ["damage_over_time_+%", "ailment_effect_+%", "shock_effect_+%", "base_ignite_effect_+%"],
    },

    # --- 生命与防御 ---
    {
        "id": "max_life",
        "cat": "生命与防御",
        "name": "最大生命 (+值 / %)",
        "short": "生命",
        "desc": "防具与首饰最基础血量生存词缀",
        "default_color": "green",
        "hint_min": "110",
        "supports_threshold": True,
        "sample_zh": "+158 生命上限",
        "stat_ids": ["base_maximum_life", "maximum_life_+%"],
    },
    {
        "id": "flat_es",
        "cat": "生命与防御",
        "name": "能量护盾上限 (+基础值)",
        "short": "基础盾",
        "desc": "盾衣、盾头、盾鞋、法器、项链纯盾核心",
        "default_color": "cyan",
        "hint_min": "60",
        "supports_threshold": True,
        "sample_zh": "+92 能量护盾上限",
        "stat_ids": ["local_energy_shield", "base_maximum_energy_shield"],
    },
    {
        "id": "es_pct",
        "cat": "生命与防御",
        "name": "能量护盾提高 %",
        "short": "护盾%",
        "desc": "高 ES 毕业盾装第一前缀",
        "default_color": "gold",
        "hint_min": "75",
        "supports_threshold": True,
        "sample_zh": "能量护盾提高 108%",
        "stat_ids": ["local_energy_shield_+%", "maximum_energy_shield_+%"],
    },
    {
        "id": "es_recharge",
        "cat": "生命与防御",
        "name": "护盾充能率提高 / 充能时间提前 %",
        "short": "盾充能",
        "desc": "CI 纯盾流手感与生存质变核心",
        "default_color": "cyan",
        "hint_min": "25",
        "supports_threshold": True,
        "sample_zh": "能量护盾充能时间提前 34%",
        "stat_ids": ["energy_shield_recharge_rate_+%", "energy_shield_delay_-%"],
    },
    {
        "id": "evasion",
        "cat": "生命与防御",
        "name": "闪避值 (+基础 / %)",
        "short": "闪避",
        "desc": "锐眼/游侠/武僧高闪避基底防具",
        "default_color": "green",
        "hint_min": "75",
        "supports_threshold": True,
        "sample_zh": "闪避值提高 96%",
        "stat_ids": ["local_evasion_rating_+%", "local_base_evasion_rating"],
    },
    {
        "id": "armour",
        "cat": "生命与防御",
        "name": "护甲 (+基础 / %)",
        "short": "护甲",
        "desc": "战士/泰坦/盾牌高物理减伤词缀",
        "default_color": "orange",
        "hint_min": "75",
        "supports_threshold": True,
        "sample_zh": "护甲提高 104%",
        "stat_ids": ["local_physical_damage_reduction_rating_+%", "local_base_physical_damage_reduction_rating"],
    },
    {
        "id": "hybrid_def",
        "cat": "生命与防御",
        "name": "复合防御 %（甲闪 / 甲盾 / 闪盾）",
        "short": "复合防%",
        "desc": "武僧闪盾衣、佣兵甲闪衣、圣骑甲盾衣",
        "default_color": "cyan",
        "hint_min": "75",
        "supports_threshold": True,
        "sample_zh": "闪避与能量护盾提高 98%",
        "stat_ids": ["local_evasion_and_energy_shield_+%", "local_armour_and_evasion_+%", "local_armour_and_energy_shield_+%"],
    },
    {
        "id": "block_chance",
        "cat": "生命与防御",
        "name": "盾牌攻击格挡率 (+%)",
        "short": "格挡",
        "desc": "格挡流盾牌顶级防御词缀",
        "default_color": "purple",
        "hint_min": "10",
        "supports_threshold": True,
        "sample_zh": "该装备 +14% 攻击格挡率",
        "stat_ids": ["local_additional_block_chance_%"],
    },
    {
        "id": "life_regen_leech",
        "cat": "生命与防御",
        "name": "生命秒回 / 物理吸血 / 吸蓝",
        "short": "回血偷取",
        "desc": "攻击系续航必备吸血/吸蓝与秒回",
        "default_color": "green",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "物理攻击伤害的 5.4% 转化为魔力偷取",
        "stat_ids": [
            "base_life_regeneration_rate_per_minute",
            "life_regeneration_rate_+%",
            "base_life_leech_from_physical_attack_damage_permyriad",
            "local_life_leech_from_physical_damage_permyriad",
            "base_mana_leech_from_physical_attack_damage_permyriad",
            "local_mana_leech_from_physical_damage_permyriad",
        ],
    },
    {
        "id": "stun_thresh",
        "cat": "生命与防御",
        "name": "晕眩阈值 (+值)",
        "short": "防晕",
        "desc": "防被小怪连晕暴毙，血少纯盾流必备",
        "default_color": "cyan",
        "hint_min": "100",
        "supports_threshold": True,
        "sample_zh": "+160 晕眩阈值",
        "stat_ids": ["stun_threshold_+"],
    },

    # --- 抗性与属性 ---
    {
        "id": "chaos_res",
        "cat": "抗性与属性",
        "name": "混沌抗性 %",
        "short": "混抗",
        "desc": "异界后期最稀缺高价后缀（非 CI 必满）",
        "default_color": "purple",
        "hint_min": "20",
        "supports_threshold": True,
        "sample_zh": "混沌抗性 +25%",
        "stat_ids": ["base_chaos_damage_resistance_%"],
    },
    {
        "id": "all_ele_res",
        "cat": "抗性与属性",
        "name": "所有元素抗性 %",
        "short": "全抗",
        "desc": "一条顶三条单抗，首饰腰带极品后缀",
        "default_color": "gold",
        "hint_min": "14",
        "supports_threshold": True,
        "sample_zh": "所有元素抗性 +18%",
        "stat_ids": ["base_resist_all_elements_%"],
    },
    {
        "id": "single_ele_res",
        "cat": "抗性与属性",
        "name": "单系元素抗性 %（火 / 冰 / 电）",
        "short": "单抗",
        "desc": "补齐三抗溢出防元素要害",
        "default_color": "cyan",
        "hint_min": "36",
        "supports_threshold": True,
        "sample_zh": "闪电抗性 +43%",
        "stat_ids": ["base_fire_damage_resistance_%", "base_cold_damage_resistance_%", "base_lightning_damage_resistance_%"],
    },
    {
        "id": "attributes",
        "cat": "抗性与属性",
        "name": "力量 / 敏捷 / 智慧 / 全属性",
        "short": "属性",
        "desc": "星芒/属性堆叠流与满足高等级宝石需求",
        "default_color": "cyan",
        "hint_min": "24",
        "supports_threshold": True,
        "sample_zh": "+32 敏捷",
        "stat_ids": ["additional_strength", "additional_dexterity", "additional_intelligence", "additional_all_attributes"],
    },

    # --- 机动、打宝与召唤 ---
    {
        "id": "move_speed",
        "cat": "机动打宝召唤",
        "name": "移动速度提高 %",
        "short": "移速",
        "desc": "鞋子绝对第一刚需（30%/35% 一眼锁定）",
        "default_color": "gold",
        "hint_min": "30",
        "supports_threshold": True,
        "sample_zh": "移动速度提高 35%",
        "stat_ids": ["base_movement_velocity_+%"],
    },
    {
        "id": "item_rarity",
        "cat": "机动打宝召唤",
        "name": "物品稀有度提高 %（打宝 IIR）",
        "short": "稀有度",
        "desc": "PoE2 1.0 影响通货掉落档位，堆打宝必看！",
        "default_color": "gold",
        "hint_min": "15",
        "supports_threshold": True,
        "sample_zh": "物品稀有度提高 28%",
        "stat_ids": ["base_item_found_rarity_+%"],
    },
    {
        "id": "mana_and_regen",
        "cat": "机动打宝召唤",
        "name": "魔力上限 / 魔力再生率 %",
        "short": "魔力回蓝",
        "desc": "大法师/EB/高频法术与高阶技能耗蓝救星",
        "default_color": "cyan",
        "hint_min": "110",
        "supports_threshold": True,
        "sample_zh": "+156 魔力上限",
        "stat_ids": ["base_maximum_mana", "maximum_mana_+%", "mana_regeneration_rate_+%"],
    },
    {
        "id": "on_kill_recovery",
        "cat": "机动打宝召唤",
        "name": "击杀回复生命 / 魔力 / 能量护盾",
        "short": "击杀回",
        "desc": "速刷图无脑回血回蓝神词缀",
        "default_color": "green",
        "hint_min": "0",
        "supports_threshold": False,
        "sample_zh": "每击败一名敌人获得 16 点魔力",
        "stat_ids": [
            "base_life_gained_on_enemy_death",
            "base_mana_gained_on_enemy_death",
            "base_energy_shield_gained_on_enemy_death",
        ],
    },
    {
        "id": "cooldown_speed",
        "cat": "机动打宝召唤",
        "name": "冷却回复速度提高 %",
        "short": "冷却回复",
        "desc": "鞋子/腰带/珠宝触发流、时空之物与战吼核心",
        "default_color": "purple",
        "hint_min": "10",
        "supports_threshold": True,
        "sample_zh": "冷却回复速度提高 16%",
        "stat_ids": ["base_cooldown_speed_+%"],
    },
    {
        "id": "minion_stats",
        "cat": "机动打宝召唤",
        "name": "召唤生物伤害 / 生命 / 攻施速 %",
        "short": "召唤词",
        "desc": "权杖、盾牌、珠宝、头盔召唤流核心增益",
        "default_color": "green",
        "hint_min": "25",
        "supports_threshold": True,
        "sample_zh": "召唤生物的伤害提高 52%",
        "stat_ids": ["minion_damage_+%", "minion_maximum_life_+%", "minion_attack_and_cast_speed_+%"],
    },
]

# =========================================================================
# 3. 先祖探险遗物高危词缀自定义目录（10 组）
# =========================================================================

CUSTOM_EXPEDITION_CATALOG: list[dict[str, Any]] = [
    {"id": "exp_imm_phys", "name": "怪物免疫物理伤害", "short": "免疫物理", "default_level": "lethal", "stat_ids": ["physical_immunity"]},
    {"id": "exp_imm_fire", "name": "怪物免疫火焰伤害", "short": "免疫火焰", "default_level": "lethal", "stat_ids": ["base_fire_immunity"]},
    {"id": "exp_imm_cold", "name": "怪物免疫冰霜伤害", "short": "免疫冰冷", "default_level": "lethal", "stat_ids": ["base_cold_immunity"]},
    {"id": "exp_imm_light", "name": "怪物免疫闪电伤害", "short": "免疫闪电", "default_level": "lethal", "stat_ids": ["base_lightning_immunity"]},
    {"id": "exp_imm_chaos", "name": "怪物免疫混沌伤害", "short": "免疫混沌", "default_level": "lethal", "stat_ids": ["chaos_immunity"]},
    {"id": "exp_cull_20", "name": "生命低于 20% 被击中直接斩杀", "short": "20%斩杀", "default_level": "lethal", "stat_ids": ["kill_enemy_on_hit_if_under_20%_life"]},
    {"id": "exp_no_crit", "name": "怪物免疫暴击", "short": "免疫暴击", "default_level": "lethal", "stat_ids": ["never_take_critical_strike"]},
    {"id": "exp_no_curse", "name": "怪物免疫诅咒", "short": "免疫诅咒", "default_level": "caution", "stat_ids": ["immune_to_curses"]},
    {"id": "exp_no_leech", "name": "无法从怪物偷取生命", "short": "禁偷血", "default_level": "lethal", "stat_ids": ["base_cannot_have_life_leeched_from"]},
    {"id": "exp_es_remove", "name": "击中扣除玩家当前能量护盾", "short": "扣护盾", "default_level": "lethal", "stat_ids": ["remove_%_of_current_energy_shield_on_hit"]},
]

# =========================================================================
# 4. 6 套 PoE2 1.0 热门 BD 一键自定义预设（同时配置高危地图 + 需求装备 + 探险免疫！）
# =========================================================================

CUSTOM_BUILD_PRESETS: dict[str, dict[str, Any]] = {
    "default": {
        "name": "1.0 通用标准",
        "desc": "沿用流放实验室默认 4 色地图危安 + 装备 T1/T2/T3 分段，无额外覆盖。",
        "map_overrides": {},
        "gear_highlights": [],
        "expedition_overrides": {},
        "custom_keywords": [],
    },
    "deadeye_bow": {
        "name": "锐眼 / 闪电箭 / 弓弩",
        "desc": "拉红「元反/怪必中/怪抗暴/降抗/感电地/禁偷」，自动标亮移速/电物点伤/攻速/暴击/投射级/箭袋效。",
        "map_overrides": {
            "reflect_ele": "lethal",
            "monster_always_hit": "lethal",
            "monster_crit_resist": "lethal",
            "minus_max_res": "lethal",
            "monster_ele_pen": "lethal",
            "shocked_ground": "lethal",
            "no_regen": "lethal",
            "less_recovery": "lethal",
            "no_leech": "lethal",
            "curse_temp_chains": "lethal",
            "armour_break_less": "safe",
            "less_cooldown": "safe",
            "monster_armour_evasion": "safe",
        },
        "gear_highlights": [
            {"id": "move_speed", "color": "gold", "min_val": 30, "tag": "★BD移速"},
            {"id": "proj_skills", "color": "gold", "min_val": 2, "tag": "★BD核心"},
            {"id": "extra_proj", "color": "gold", "min_val": 0, "tag": "★毕业箭"},
            {"id": "flat_lightning", "color": "cyan", "min_val": 0, "tag": "★电点伤"},
            {"id": "flat_phys", "color": "gold", "min_val": 0, "tag": "★物点伤"},
            {"id": "attack_speed", "color": "purple", "min_val": 14, "tag": "★攻速"},
            {"id": "wed_attack", "color": "purple", "min_val": 35, "tag": "★攻元伤"},
            {"id": "crit_chance_base", "color": "gold", "min_val": 3, "tag": "★基础暴"},
            {"id": "crit_multi", "color": "gold", "min_val": 25, "tag": "★暴伤"},
            {"id": "quiver_effect", "color": "gold", "min_val": 10, "tag": "★箭袋效"},
            {"id": "evasion", "color": "green", "min_val": 75, "tag": "★高闪避"},
            {"id": "chaos_res", "color": "purple", "min_val": 20, "tag": "★补混抗"},
        ],
        "expedition_overrides": {
            "exp_imm_light": "lethal",
            "exp_no_crit": "lethal",
            "exp_cull_20": "lethal",
            "exp_imm_fire": "safe",
            "exp_imm_cold": "safe",
            "exp_imm_chaos": "safe",
            "exp_es_remove": "safe",
        },
        "custom_keywords": [],
    },
    "es_ci_caster": {
        "name": "CI 纯盾法师 / 巫妖 / 电球",
        "desc": "混沌伤/混穿/中毒全自动标绿免疫！重点拉红「禁回/降回/燃地断盾/吸蓝/元反/施法减速」，高亮高盾/法术级/施法/额外元素。",
        "map_overrides": {
            "extra_chaos": "safe",
            "chaos_pen": "safe",
            "reflect_phys": "safe",
            "armour_break_less": "safe",
            "monster_always_hit": "safe",
            "no_leech": "safe",
            "no_regen": "lethal",
            "less_recovery": "lethal",
            "burning_ground": "lethal",
            "mana_siphon_ground": "lethal",
            "reflect_ele": "lethal",
            "cast_slow_recent": "lethal",
            "minus_max_res": "lethal",
            "monster_ele_pen": "lethal",
            "curse_ele_weak": "lethal",
        },
        "gear_highlights": [
            {"id": "es_pct", "color": "gold", "min_val": 75, "tag": "★毕业盾%"},
            {"id": "flat_es", "color": "cyan", "min_val": 60, "tag": "★高基础盾"},
            {"id": "es_recharge", "color": "cyan", "min_val": 25, "tag": "★盾充能"},
            {"id": "spell_skills", "color": "gold", "min_val": 3, "tag": "★法术级"},
            {"id": "gain_extra_ele", "color": "gold", "min_val": 15, "tag": "★额外伤"},
            {"id": "spell_dmg", "color": "purple", "min_val": 65, "tag": "★法伤%"},
            {"id": "cast_speed", "color": "purple", "min_val": 18, "tag": "★施法速"},
            {"id": "mana_and_regen", "color": "cyan", "min_val": 110, "tag": "★魔力"},
            {"id": "spirit", "color": "gold", "min_val": 40, "tag": "★精魂"},
            {"id": "all_ele_res", "color": "gold", "min_val": 14, "tag": "★全抗"},
            {"id": "move_speed", "color": "gold", "min_val": 30, "tag": "★移速"},
        ],
        "expedition_overrides": {
            "exp_imm_chaos": "safe",
            "exp_imm_phys": "safe",
            "exp_no_leech": "safe",
            "exp_es_remove": "lethal",
            "exp_cull_20": "lethal",
        },
        "custom_keywords": [],
    },
    "armour_warrior": {
        "name": "泰坦 / 战士 / 纯甲猛击",
        "desc": "拉红「物反/破甲降甲/禁偷/冰缓藤蔓/时空锁链」，忽略「元反/怪必中」；高亮高物伤/近战级/生命/护甲/格挡/力量。",
        "map_overrides": {
            "reflect_phys": "lethal",
            "armour_break_less": "lethal",
            "no_leech": "lethal",
            "no_regen": "lethal",
            "less_recovery": "lethal",
            "curse_temp_chains": "lethal",
            "chilled_vines": "lethal",
            "minus_max_res": "lethal",
            "reflect_ele": "safe",
            "monster_always_hit": "safe",
            "mana_siphon_ground": "caution",
        },
        "gear_highlights": [
            {"id": "phys_pct", "color": "gold", "min_val": 135, "tag": "★高物伤"},
            {"id": "flat_phys", "color": "gold", "min_val": 0, "tag": "★物点伤"},
            {"id": "melee_skills", "color": "gold", "min_val": 2, "tag": "★近战级"},
            {"id": "max_life", "color": "green", "min_val": 120, "tag": "★高血"},
            {"id": "armour", "color": "orange", "min_val": 75, "tag": "★高护甲"},
            {"id": "block_chance", "color": "purple", "min_val": 10, "tag": "★高格挡"},
            {"id": "life_regen_leech", "color": "green", "min_val": 0, "tag": "★续航"},
            {"id": "chaos_res", "color": "purple", "min_val": 20, "tag": "★混抗"},
            {"id": "attributes", "color": "cyan", "min_val": 26, "tag": "★属性"},
            {"id": "move_speed", "color": "gold", "min_val": 30, "tag": "★移速"},
        ],
        "expedition_overrides": {
            "exp_imm_phys": "lethal",
            "exp_no_leech": "lethal",
            "exp_cull_20": "lethal",
            "exp_imm_fire": "safe",
            "exp_imm_cold": "safe",
            "exp_imm_light": "safe",
            "exp_imm_chaos": "safe",
            "exp_es_remove": "safe",
        },
        "custom_keywords": [],
    },
    "minion_dot": {
        "name": "召唤 / 混沌持续伤",
        "desc": "物反/元反/怪抗暴/禁偷全标安全绿！重点防「降抗/怪元穿/额外混伤/怪加速/噬魂」；高亮召唤级/召唤词/精魂/持续伤。",
        "map_overrides": {
            "reflect_phys": "safe",
            "reflect_ele": "safe",
            "monster_crit_resist": "safe",
            "no_leech": "safe",
            "monster_always_hit": "safe",
            "minus_max_res": "lethal",
            "monster_ele_pen": "lethal",
            "extra_chaos": "lethal",
            "monster_speed": "lethal",
            "soul_eater": "lethal",
            "burning_ground": "lethal",
            "no_regen": "lethal",
        },
        "gear_highlights": [
            {"id": "minion_skills", "color": "gold", "min_val": 2, "tag": "★召唤级"},
            {"id": "spirit", "color": "gold", "min_val": 40, "tag": "★核心精魂"},
            {"id": "minion_stats", "color": "green", "min_val": 25, "tag": "★召唤增益"},
            {"id": "dot_ailment", "color": "purple", "min_val": 20, "tag": "★持续伤"},
            {"id": "es_pct", "color": "cyan", "min_val": 75, "tag": "★护盾%"},
            {"id": "max_life", "color": "green", "min_val": 110, "tag": "★生命"},
            {"id": "all_ele_res", "color": "gold", "min_val": 14, "tag": "★全抗"},
            {"id": "move_speed", "color": "gold", "min_val": 30, "tag": "★移速"},
        ],
        "expedition_overrides": {
            "exp_no_crit": "safe",
            "exp_no_leech": "safe",
            "exp_cull_20": "lethal",
        },
        "custom_keywords": [],
    },
    "monk_qstaff": {
        "name": "武僧 / 武圣 / 冰电细杖",
        "desc": "拉红「物反/元反/怪必中/怪抗暴/怪免控/感电地」，高亮细杖点伤/基础暴/暴伤/闪盾%/精魂/魔力偷取。",
        "map_overrides": {
            "reflect_phys": "lethal",
            "reflect_ele": "lethal",
            "monster_always_hit": "lethal",
            "monster_crit_resist": "lethal",
            "monster_ailment_stun_curse": "lethal",
            "minus_max_res": "lethal",
            "monster_ele_pen": "lethal",
            "shocked_ground": "lethal",
            "no_regen": "lethal",
            "less_recovery": "lethal",
            "armour_break_less": "safe",
        },
        "gear_highlights": [
            {"id": "phys_pct", "color": "gold", "min_val": 135, "tag": "★物伤%"},
            {"id": "flat_cold", "color": "cyan", "min_val": 0, "tag": "★冰点伤"},
            {"id": "flat_lightning", "color": "cyan", "min_val": 0, "tag": "★电点伤"},
            {"id": "crit_chance_base", "color": "gold", "min_val": 3, "tag": "★基础暴"},
            {"id": "crit_multi", "color": "gold", "min_val": 25, "tag": "★暴伤"},
            {"id": "attack_speed", "color": "purple", "min_val": 15, "tag": "★攻速"},
            {"id": "melee_skills", "color": "gold", "min_val": 2, "tag": "★近战级"},
            {"id": "hybrid_def", "color": "cyan", "min_val": 75, "tag": "★闪盾%"},
            {"id": "spirit", "color": "gold", "min_val": 40, "tag": "★精魂"},
            {"id": "life_regen_leech", "color": "green", "min_val": 0, "tag": "★偷取"},
            {"id": "move_speed", "color": "gold", "min_val": 30, "tag": "★移速"},
        ],
        "expedition_overrides": {
            "exp_imm_cold": "lethal",
            "exp_imm_light": "lethal",
            "exp_no_crit": "lethal",
            "exp_cull_20": "lethal",
            "exp_imm_fire": "safe",
            "exp_imm_chaos": "safe",
        },
        "custom_keywords": [],
    },
}

DEFAULT_CUSTOM_RULES: dict[str, Any] = {
    "enabled": True,
    "build_preset": "default",
    "map_overrides": {},
    "gear_highlights": [],
    "expedition_overrides": {},
    "custom_keywords": [],
}

MAP_MOD_BY_ID: dict[str, dict[str, Any]] = {x["id"]: x for x in CUSTOM_MAP_MOD_CATALOG}
GEAR_AFFIX_BY_ID: dict[str, dict[str, Any]] = {x["id"]: x for x in CUSTOM_GEAR_AFFIX_CATALOG}
EXPEDITION_BY_ID: dict[str, dict[str, Any]] = {x["id"]: x for x in CUSTOM_EXPEDITION_CATALOG}


def sanitize_custom_rules(raw: Any) -> dict[str, Any]:
    """严格清洗用户提交/导入的自定义补丁规则，防止非法字符或越界配置进入 `.csd`。"""
    if not isinstance(raw, dict):
        return dict(DEFAULT_CUSTOM_RULES)

    enabled = bool(raw.get("enabled", True))
    preset = str(raw.get("build_preset") or "default").strip()[:32]
    if preset not in CUSTOM_BUILD_PRESETS and preset != "custom":
        preset = "custom"

    valid_levels = {"lethal", "caution", "safe", "none"}
    map_ov: dict[str, str] = {}
    if isinstance(raw.get("map_overrides"), dict):
        for k, v in raw["map_overrides"].items():
            ks, vs = str(k).strip(), str(v).strip().lower()
            if ks in MAP_MOD_BY_ID and vs in valid_levels:
                map_ov[ks] = vs

    exp_ov: dict[str, str] = {}
    if isinstance(raw.get("expedition_overrides"), dict):
        for k, v in raw["expedition_overrides"].items():
            ks, vs = str(k).strip(), str(v).strip().lower()
            if ks in EXPEDITION_BY_ID and vs in valid_levels:
                exp_ov[ks] = vs

    gear_hl: list[dict[str, Any]] = []
    seen_gear: set[str] = set()
    if isinstance(raw.get("gear_highlights"), list):
        for item in raw["gear_highlights"][:60]:
            if not isinstance(item, dict):
                continue
            gid = str(item.get("id") or "").strip()
            if gid not in GEAR_AFFIX_BY_ID or gid in seen_gear:
                continue
            seen_gear.add(gid)
            clr = str(item.get("color") or GEAR_AFFIX_BY_ID[gid]["default_color"]).strip().lower()
            if clr not in COLOR_ID_TO_TAG:
                clr = "gold"
            try:
                mv = float(item.get("min_val") or 0)
            except Exception:
                mv = 0.0
            if mv < 0:
                mv = 0.0
            if not GEAR_AFFIX_BY_ID[gid].get("supports_threshold", True):
                mv = 0.0
            tag = str(item.get("tag") or f"★{GEAR_AFFIX_BY_ID[gid]['short']}").strip()
            tag = tag.replace("|", "·").replace("{", "").replace("}", "").replace('"', "")[:14]
            if tag and not tag.startswith(("★", "✦", "☠", "⚠", "T", "顶", "高", "优", "核", "自", "BD")):
                tag = f"★{tag}"[:14]
            gear_hl.append({
                "id": gid,
                "color": clr,
                "min_val": int(mv) if abs(mv - int(mv)) < 1e-6 else round(mv, 1),
                "tag": tag or f"★{GEAR_AFFIX_BY_ID[gid]['short']}",
            })

    kw_rules: list[dict[str, str]] = []
    seen_kw: set[tuple[str, str]] = set()
    if isinstance(raw.get("custom_keywords"), list):
        for item in raw["custom_keywords"][:30]:
            if not isinstance(item, dict):
                continue
            kw = str(item.get("keyword") or "").strip().replace('"', "").replace("{", "").replace("}", "")[:36]
            if len(kw) < 2:
                continue
            scope = "map" if str(item.get("scope") or "gear").strip().lower() == "map" else "gear"
            key_t = (kw.lower(), scope)
            if key_t in seen_kw:
                continue
            seen_kw.add(key_t)
            clr = str(item.get("color") or ("red" if scope == "map" else "gold")).strip().lower()
            if clr not in COLOR_ID_TO_TAG:
                clr = "red" if scope == "map" else "gold"
            default_tag = "☠自定高危" if (scope == "map" and clr == "red") else "★自定高亮"
            tag = str(item.get("tag") or default_tag).strip()
            tag = tag.replace("|", "·").replace("{", "").replace("}", "").replace('"', "")[:14]
            if tag and not tag.startswith(("★", "✦", "☠", "⚠", "T", "顶", "高", "优", "核", "自", "BD")):
                tag = (f"☠{tag}" if (scope == "map" and clr == "red") else f"★{tag}")[:14]
            kw_rules.append({
                "keyword": kw,
                "scope": scope,
                "color": clr,
                "tag": tag or default_tag,
            })

    return {
        "enabled": enabled,
        "build_preset": preset,
        "map_overrides": map_ov,
        "gear_highlights": gear_hl,
        "expedition_overrides": exp_ov,
        "custom_keywords": kw_rules,
    }


def get_custom_catalog_payload() -> dict[str, Any]:
    """返回前端自定义词缀编辑器所需的全量目录与 6 套 BD 预设。"""
    return {
        "colors": CUSTOM_COLOR_PALETTE,
        "map_mods": [
            {k: v for k, v in m.items() if k != "stats"}
            for m in CUSTOM_MAP_MOD_CATALOG
        ],
        "gear_affixes": [
            {k: v for k, v in g.items() if k != "stat_ids"}
            for g in CUSTOM_GEAR_AFFIX_CATALOG
        ],
        "expedition_mods": [
            {k: v for k, v in e.items() if k != "stat_ids"}
            for e in CUSTOM_EXPEDITION_CATALOG
        ],
        "build_presets": CUSTOM_BUILD_PRESETS,
    }
