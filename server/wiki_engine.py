"""PoE2 Foundry Karpathy-style LLM-Wiki 知识库加载、目录生成与双语检索检索引擎。

自动加载并缓存 `output/wiki/` 下所有编号知识页（`00_*.md` .. `99_*.md`，忽略 `_` 前缀临时文件），
提供面向 Agent 工具调用的五大核心能力：
- `list_wiki_pages()`：返回全部知识页元数据、章节标题列表与字符数；
- `get_wiki_toc_compact()`：生成 <= 850 字符的紧凑中文导航目录，供直接注入系统提示词；
- `search_wiki(query, top_k=6)`：支持中英双语、短语/词元/中文二元组与同义词扩展的章节级精准评分检索；
- `read_wiki_page(slug, section="")`：支持模糊 slug 与章节定位的全文/分节精读；
- `get_crafting_wiki_snippet(category="", mode="from_scratch")`：从 02 做装圣经与 06 官方术语词典中精准抽取指定部位与模式的高密做装规则摘要（<= 1800 字符）；
- `reload_wiki_cache()`：强制热重载本地 Wiki 缓存。
"""
from __future__ import annotations

import datetime as _dt
import math
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WIKI_DIR = Path(__file__).resolve().parent.parent / "output" / "wiki"

_NUMBERED_MD_RE = re.compile(r"^(\d+).*\.md$", re.IGNORECASE)
_CHAPTER_NUM_RE = re.compile(r"^(?:ch|chapter|第)?(\d+)(?:章)?$", re.IGNORECASE)
_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_TOKEN_RE = re.compile(r"[+\-]?\d+(?:\.\d+)?%?(?:\*[a-z]+)?|[a-z][a-z0-9_\-']*[\+]?", re.IGNORECASE)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_PLUS_NUM_RE = re.compile(r"\+\d+")

# 轻量高精度 PoE2 双语同义词扩展（仅作辅助加分，精确命中始终优先）
_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("grim feast", "幽冥盛宴", "冷酷盛宴", "饕餮飨宴"),
    ("whittling", "omen of whittling", "消减预兆", "消减", "雕削预兆"),
    ("omen of light", "光明预兆"),
    ("homogenising", "均质崇高", "均质", "同质化崇高", "同质化加冕", "同质化"),
    ("catalysing", "catalysing exaltation", "催化崇高预兆", "催化剂", "breach ring", "裂隙戒指"),
    ("sanctification", "sanctified", "圣化预兆", "圣化"),
    ("alloy", "alloys", "合金", "天界合金", "君王合金", "超凡合金", "工艺词缀"),
    ("runic ward", "ward", "符文结界", "verisium", "符文锻造", "runeforged", "runemastered"),
    ("socket-bound", "socket bound", "绑定符文", "绑定词缀", "众神之智", "斯鲁德", "梅德维德", "乌崔德"),
    ("sacrifice", "orb of sacrifice", "献祭宝珠", "architect", "建筑师宝珠", "瓦尔神庙", "atziri", "阿兹里"),
    ("recombinator", "重组器", "合成器"),
    ("ange", "alva", "通货交易所", "异步交易", "集市", "merchant"),
    ("campaign", "剧情", "永久增益", "抗性惩罚", "passives", "毒液密室", "永久精魂", "100精魂", "60精魂", "精魂不够"),
    ("trial", "trials", "sekhemas", "丝克玛", "荣誉", "混沌试炼", "试炼大师", "zarokh", "升华试炼"),
    ("atlas", "waystone", "引路石", "tablet", "石碑", "高塔", "tower", "异界大师", "hilda", "doryani", "jado"),
    ("pinnacle", "boss", "arbiter", "仲裁者", "xesht", "裂隙", "ritual", "仪式", "simulacrum", "迷雾", "olroth", "先祖", "kulemak", "深渊"),
    ("block", "格挡", "parry", "招架", "dodge", "翻滚", "heavy stun", "重晕"),
    ("curse", "诅咒", "blasphemy", "亵渎", "flammability", "易燃"),
    ("conquerors", "wraeclast", "征服者", "瓦尔克拉斯征服者", "forgemark", "bloodvial", "aldur", "奥杜尔", "奥杜尔秘符", "禁忌仪式", "forbidden rites"),
    ("alchemy", "orb of alchemy", "点金石", "炼金石"),
    ("transmutation", "transmute", "蜕变石", "高阶蜕变石", "高级蜕变石", "完美蜕变石"),
    ("augmentation", "augment", "增幅石", "高阶增幅石", "高级增幅石", "完美增幅石"),
    ("regal", "富豪石", "加冕预兆"),
    ("exalted", "exalt", "崇高石"),
    ("chaos", "混沌石"),
    ("annulment", "annul", "剥离石"),
    ("divine", "神圣石"),
    ("chance", "机会石", "机遇预兆"),
    ("artificer", "工匠石"),
    ("essence", "精华", "完美精华", "结晶预兆"),
    ("glossary", "术语", "防幻觉", "错称", "红黑榜"),
    ("fracturing", "fracture", "破裂宝珠", "破裂"),
    ("desecration", "desecrated", "渎灵", "亵渎", "深渊骨头"),
    ("wand", "法杖"),
    ("staff", "长杖"),
    ("bow", "弓", "弓类", "双弦弓"),
    ("crossbow", "战弩"),
    ("sceptre", "权杖"),
    ("quarterstaff", "节杖"),
    ("spear", "战矛"),
    ("mace", "双手锤", "单手锤", "魔符"),
    ("amulet", "项链"),
    ("ring", "戒指"),
    ("belt", "腰带"),
    ("boots", "鞋子"),
    ("helmet", "头盔"),
    ("body armour", "胸甲", "护甲"),
    ("gloves", "手套"),
    ("focus", "法器"),
    ("quiver", "箭袋"),
    ("shield", "盾牌", "轻盾"),
    ("prefix", "sinistral", "前缀", "左旋"),
    ("suffix", "dextral", "后缀", "右旋"),
    ("armour", "护甲"),
    ("evasion", "闪避"),
    ("deflection", "偏转"),
    ("acrobatics", "移灵换影"),
    ("energy shield", "es", "能量护盾", "护盾"),
    ("spirit", "精魂"),
    ("charm", "咒符"),
    ("flask", "药剂"),
    ("lineage", "血脉辅助"),
    ("corruption", "vaal", "腐化", "瓦尔"),
    ("conversion", "转化"),
    ("penetration", "穿透"),
    ("exposure", "曝露"),
    ("shock", "感电"),
    ("ignite", "点燃"),
    ("freeze", "冰冻"),
    ("electrocute", "触电"),
    ("poison", "中毒"),
    ("bleed", "bleeding", "流血"),
    ("armour break", "破甲"),
    ("economy", "poe.ninja", "市价", "价格", "经济", "止损", "做装还是买"),
    ("craft", "crafting", "做装", "预兆", "词缀", "物等"),
    ("mechanics", "机制"),
    ("meta", "builds", "流派", "升华", "构建师", "构筑", "联动", "蓝图", "pob", "poe.ninja"),
    ("gemling", "古灵", "古灵使徒斗士", "嵌宝美玉", "gemstudded", "奇术灌输", "美德壁垒", "三色平票", "凑色"),
    ("cast on dodge", "躲闪时施放", "灰烬连射", "ember fusillade", "飞行法令", "decree of flight", "黑焰血誓", "blackflame"),
    ("the stars answer", "群星召唤", "符文猎手的呼唤", "runeseeker", "幻梦者之掌", "palm of the dreamer", "失神项链", "absent amulet"),
    ("uhtred", "乌崔德", "乌崔德的出走", "乌崔德的预兆", "乌崔德的占卜", "达拉的渴望", "dialla"),
    ("atziri", "阿兹里的圣礼", "低血", "处决", "苦痛灵曲", "拉其塔之流", "rakiata", "阿图鲁伊", "阿拉卡力", "献祭之心", "血法师", "命源法师"),
    ("smith", "奇塔弗匠师", "匠人的杰作", "白板胸甲", "盾墙", "共振护盾", "诸天之锤", "厄罗克的熔炼术"),
    ("tactician", "战术家", "可靠的计划", "双生视界", "画师之侍", "三位一体", "电光散射", "震爆弹药"),
    ("spirit walker", "灵魂行者", "驯服野兽", "布鲁特斯之脑", "灵魂容器", "动物园", "纯伙伴"),
    ("martial artist", "武圣", "符文经脉", "虚空魅影", "旋龙", "与亡共舞", "幽灵舞步"),
    ("lich", "巫妖", "精华吸取", "瘟疫", "黑暗塑像", "康复", "convalescence"),
    ("deadeye", "锐眼", "闪电箭矢", "引雷针", "恐喙鸟坐骑", "裂隙领主的融合体"),
    ("pathfinder", "追猎者", "毒爆箭", "瓦斯之箭", "倾压剧毒", "明恩的慧心"),
    ("math", "formula", "公式", "乘区", "ehp", "dps", "pob2", "pob算法", "数值计算", "品质总增", "200%暴伤"),
    ("coupling", "攻防同源", "因果闭环", "搭配法则", "为什么这么搭", "为什么要这样搭配", "协同机制"),
    ("anti-synergy", "反向红线", "反向搭配", "冲突", "反例", "避坑", "负协同"),
    ("upgrade", "边际收益", "升级顺序", "升级优先级", "换装顺序", "性价比"),
    ("filter", "loot filter", "过滤器", "掉落过滤", "pro filter", "pro编辑器", "waystonetier", "unidentifieditemtier", "customalertsoundoptional", "中文语音包", "掉落沙盒", "invalid basetype", "reloaditemfilter", "光柱"),
    ("regex", "正则", "避坑正则", "250字符", "商人淘金"),
    ("ini", "稳帧", "掉帧", "卡顿", "channel_count", "poe2_production_config.ini", "vulkan", "directx12"),
    ("cn_server", "腾讯国服", "国服", "腾讯国服实盘", "国服实盘", "国服市价", "双服市价", "降临", "poesessid", "官盘汇率", "wegame", "highq", "官方ai助手"),
    ("overlay", "桌面悬浮助手", "悬浮查价", "无边框窗口化", "windowed fullscreen", "client.txt", "流放之路(511)", "alt+d", "alt+x", "alt+b", "镂空网格", "反压价", "一键藏身处"),
    ("monte carlo", "蒙特卡洛", "期望成本", "p50", "p90", "非酋保底", "止损线", "换装对比"),
    ("localization", "汉化", "国际服汉化", "全简中", "官方繁中", "双包隔离", "zh_patch", "油猴", "tampermonkey", "oo2core_9_win64.dll", "bundles2", "content.ggpk"),
    ("client_patch", "功能补丁", "补丁工坊", "游戏内显价", "碑牌图标", "未切割宝石", "阿拉伯数字", "仅刷市价", "兼容更新", "彻底覆盖", "第三方补丁", "3221226505", "0xc0000409", "无损还原"),
    ("ai_vision", "ai识图", "视觉识图", "截图识装", "地面扫价", "仓库估价", "战报图", "鉴宝图", "云端漫游", "自动更新", "热更新"),
    ("wishlist", "许愿池", "需求反馈", "加油包", "永不过期", "助力", "共创勋章", "免费额度"),
    ("pale sovereign", "pale sovereign's demand", "苍白王谕", "玉珀", "亲和", "affinity", "赛薇拉", "sevira"),
    ("forgemark", "熔炉印记", "血瓶", "bloodvial", "重铸台", "reforging bench", "锻造台", "forgemaster"),
    ("duelist", "决斗者", "万兵之主", "断罪骁骑", "shadow", "暗影", "暗影大师", "潜伏者"),
    ("community_share", "社区广场", "抄作业", "构筑广场", "分享码"),
)

_SYNONYM_MAP: dict[str, set[str]] = {}
for _grp in _SYNONYM_GROUPS:
    for _term in _grp:
        _SYNONYM_MAP.setdefault(_term.lower(), set()).update(t.lower() for t in _grp if t.lower() != _term.lower())

# 模糊 slug 常见别名映射
_SLUG_ALIASES: dict[str, str] = {
    "index": "00_index",
    "toc": "00_index",
    "home": "00_index",
    "iron": "00_index",
    "laws": "00_index",
    "索引": "00_index",
    "铁律": "00_index",
    "mechanics": "01_core_mechanics_poe2",
    "core": "01_core_mechanics_poe2",
    "mechanism": "01_core_mechanics_poe2",
    "机制": "01_core_mechanics_poe2",
    "核心机制": "01_core_mechanics_poe2",
    "crafting": "02_crafting_bible_poe2",
    "craft": "02_crafting_bible_poe2",
    "omen": "02_crafting_bible_poe2",
    "omens": "02_crafting_bible_poe2",
    "bible": "02_crafting_bible_poe2",
    "做装": "02_crafting_bible_poe2",
    "预兆": "02_crafting_bible_poe2",
    "词缀": "02_crafting_bible_poe2",
    "meta": "03_meta_builds_and_creators",
    "builds": "03_meta_builds_and_creators",
    "build": "03_meta_builds_and_creators",
    "creators": "03_meta_builds_and_creators",
    "ascendancy": "03_meta_builds_and_creators",
    "流派": "03_meta_builds_and_creators",
    "升华": "03_meta_builds_and_creators",
    "构建师": "03_meta_builds_and_creators",
    "math": "04_damage_and_defense_math",
    "damage": "04_damage_and_defense_math",
    "defense": "04_damage_and_defense_math",
    "dps": "04_damage_and_defense_math",
    "ehp": "04_damage_and_defense_math",
    "formula": "04_damage_and_defense_math",
    "公式": "04_damage_and_defense_math",
    "伤害": "04_damage_and_defense_math",
    "防御": "04_damage_and_defense_math",
    "economy": "05_economy_and_craft_vs_buy",
    "market": "05_economy_and_craft_vs_buy",
    "valuation": "05_economy_and_craft_vs_buy",
    "buy": "05_economy_and_craft_vs_buy",
    "craft_vs_buy": "05_economy_and_craft_vs_buy",
    "经济": "05_economy_and_craft_vs_buy",
    "市价": "05_economy_and_craft_vs_buy",
    "估值": "05_economy_and_craft_vs_buy",
    "止损": "05_economy_and_craft_vs_buy",
    "glossary": "06_official_glossary_and_anti_hallucination",
    "terminology": "06_official_glossary_and_anti_hallucination",
    "anti_hallucination": "06_official_glossary_and_anti_hallucination",
    "currency": "06_official_glossary_and_anti_hallucination",
    "术语": "06_official_glossary_and_anti_hallucination",
    "词典": "06_official_glossary_and_anti_hallucination",
    "防幻觉": "06_official_glossary_and_anti_hallucination",
    "红黑榜": "06_official_glossary_and_anti_hallucination",
    "点金石": "06_official_glossary_and_anti_hallucination",
    "炼金石": "06_official_glossary_and_anti_hallucination",
    "campaign": "07_campaign_trials_and_progression",
    "acts": "07_campaign_trials_and_progression",
    "trials": "07_campaign_trials_and_progression",
    "trial": "07_campaign_trials_and_progression",
    "sekhemas": "07_campaign_trials_and_progression",
    "progression": "07_campaign_trials_and_progression",
    "剧情": "07_campaign_trials_and_progression",
    "开荒": "07_campaign_trials_and_progression",
    "试炼": "07_campaign_trials_and_progression",
    "升华试炼": "07_campaign_trials_and_progression",
    "丝克玛": "07_campaign_trials_and_progression",
    "永久增益": "07_campaign_trials_and_progression",
    "atlas": "08_endgame_atlas_and_pinnacle_bosses",
    "endgame": "08_endgame_atlas_and_pinnacle_bosses",
    "waystone": "08_endgame_atlas_and_pinnacle_bosses",
    "tablet": "08_endgame_atlas_and_pinnacle_bosses",
    "boss": "08_endgame_atlas_and_pinnacle_bosses",
    "pinnacle": "08_endgame_atlas_and_pinnacle_bosses",
    "异界": "08_endgame_atlas_and_pinnacle_bosses",
    "终局": "08_endgame_atlas_and_pinnacle_bosses",
    "图鉴": "08_endgame_atlas_and_pinnacle_bosses",
    "石碑": "08_endgame_atlas_and_pinnacle_bosses",
    "引路石": "08_endgame_atlas_and_pinnacle_bosses",
    "巅峰": "08_endgame_atlas_and_pinnacle_bosses",
    "aldur": "09_runes_of_aldur_and_latest_mechanics",
    "runes": "09_runes_of_aldur_and_latest_mechanics",
    "ward": "09_runes_of_aldur_and_latest_mechanics",
    "alloy": "09_runes_of_aldur_and_latest_mechanics",
    "conquerors": "09_runes_of_aldur_and_latest_mechanics",
    "latest": "09_runes_of_aldur_and_latest_mechanics",
    "符文结界": "09_runes_of_aldur_and_latest_mechanics",
    "合金": "09_runes_of_aldur_and_latest_mechanics",
    "奥杜尔": "09_runes_of_aldur_and_latest_mechanics",
    "奥杜尔秘符": "09_runes_of_aldur_and_latest_mechanics",
    "奥尔杜尔": "09_runes_of_aldur_and_latest_mechanics",
    "禁忌仪式": "09_runes_of_aldur_and_latest_mechanics",
    "征服者": "09_runes_of_aldur_and_latest_mechanics",
    "瓦尔克拉斯征服者": "09_runes_of_aldur_and_latest_mechanics",
    "synergy": "10_real_meta_build_blueprints_and_synergies",
    "synergies": "10_real_meta_build_blueprints_and_synergies",
    "blueprints": "10_real_meta_build_blueprints_and_synergies",
    "pob": "10_real_meta_build_blueprints_and_synergies",
    "gemling": "10_real_meta_build_blueprints_and_synergies",
    "联动": "10_real_meta_build_blueprints_and_synergies",
    "实战": "10_real_meta_build_blueprints_and_synergies",
    "搭配": "10_real_meta_build_blueprints_and_synergies",
    "构筑协同": "10_real_meta_build_blueprints_and_synergies",
    "round1_a": "11_bd_kb_round1_triggers_mana_monk_blood",
    "round1_1": "11_bd_kb_round1_triggers_mana_monk_blood",
    "bd01": "11_bd_kb_round1_triggers_mana_monk_blood",
    "bd02": "11_bd_kb_round1_triggers_mana_monk_blood",
    "bd03": "11_bd_kb_round1_triggers_mana_monk_blood",
    "bd04": "11_bd_kb_round1_triggers_mana_monk_blood",
    "bd05": "11_bd_kb_round1_triggers_mana_monk_blood",
    "round1_b": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "round1_2": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "bd06": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "bd07": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "bd08": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "bd09": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "bd10": "12_bd_kb_round1_poison_summon_xbow_dot_tank",
    "pob2_calc": "13_pob2_calc_engine_and_formulas",
    "pob_calc": "13_pob2_calc_engine_and_formulas",
    "calc": "13_pob2_calc_engine_and_formulas",
    "pob": "13_pob2_calc_engine_and_formulas",
    "tools": "18_tools_filter_regex_ini_and_troubleshooting",
    "filter": "18_tools_filter_regex_ini_and_troubleshooting",
    "regex": "18_tools_filter_regex_ini_and_troubleshooting",
    "ini": "18_tools_filter_regex_ini_and_troubleshooting",
    "overlay": "18_tools_filter_regex_ini_and_troubleshooting",
    "troubleshooting": "18_tools_filter_regex_ini_and_troubleshooting",
    "过滤": "18_tools_filter_regex_ini_and_troubleshooting",
    "正则": "18_tools_filter_regex_ini_and_troubleshooting",
    "稳帧": "18_tools_filter_regex_ini_and_troubleshooting",
    "排障": "18_tools_filter_regex_ini_and_troubleshooting",
    "悬浮": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "desktop": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "patch_workshop": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "client_patch": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "global_zh": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "wishlist": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "vision": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "补丁工坊": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "功能补丁": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "国际服汉化": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "许愿池": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "识图": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "桌面助手": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "第三方补丁": "19_desktop_patch_workshop_ai_vision_and_wishlist",
    "算法": "13_pob2_calc_engine_and_formulas",
    "计算引擎": "13_pob2_calc_engine_and_formulas",
    "coupling": "14_meta_synergy_archetypes_and_coupling_laws",
    "laws60": "14_meta_synergy_archetypes_and_coupling_laws",
    "anti_synergy": "14_meta_synergy_archetypes_and_coupling_laws",
    "攻防同源": "14_meta_synergy_archetypes_and_coupling_laws",
    "搭配法则": "14_meta_synergy_archetypes_and_coupling_laws",
    "反向红线": "14_meta_synergy_archetypes_and_coupling_laws",
    "为什么这么搭": "14_meta_synergy_archetypes_and_coupling_laws",
    "bd_casters": "15_deep_bd_analysis_casters_and_triggers",
    "casters": "15_deep_bd_analysis_casters_and_triggers",
    "法术拆解": "15_deep_bd_analysis_casters_and_triggers",
    "触发拆解": "15_deep_bd_analysis_casters_and_triggers",
    "bd_ranged": "16_deep_bd_analysis_ranged_monk_agility",
    "ranged": "16_deep_bd_analysis_ranged_monk_agility",
    "monk": "16_deep_bd_analysis_ranged_monk_agility",
    "弓矛弩拆解": "16_deep_bd_analysis_ranged_monk_agility",
    "武僧拆解": "16_deep_bd_analysis_ranged_monk_agility",
    "bd_tanks": "17_deep_bd_analysis_tanks_minions_totems",
    "minions": "17_deep_bd_analysis_tanks_minions_totems",
    "totems": "17_deep_bd_analysis_tanks_minions_totems",
    "坦克拆解": "17_deep_bd_analysis_tanks_minions_totems",
    "召唤拆解": "17_deep_bd_analysis_tanks_minions_totems",
    "图腾拆解": "17_deep_bd_analysis_tanks_minions_totems",
    "forgemark": "20_conquerors_1_0_forgemarks_and_affinities",
    "forgemarks": "20_conquerors_1_0_forgemarks_and_affinities",
    "bloodvial": "20_conquerors_1_0_forgemarks_and_affinities",
    "affinity": "20_conquerors_1_0_forgemarks_and_affinities",
    "affinities": "20_conquerors_1_0_forgemarks_and_affinities",
    "pale_sovereign": "20_conquerors_1_0_forgemarks_and_affinities",
    "熔炉印记": "20_conquerors_1_0_forgemarks_and_affinities",
    "血瓶": "20_conquerors_1_0_forgemarks_and_affinities",
    "苍白王谕": "20_conquerors_1_0_forgemarks_and_affinities",
    "玉珀": "20_conquerors_1_0_forgemarks_and_affinities",
    "亲和": "20_conquerors_1_0_forgemarks_and_affinities",
    "drop_sources": "21_pinnacle_bosses_trials_and_drop_sources",
    "unique_jewels": "21_pinnacle_bosses_trials_and_drop_sources",
    "sevira": "21_pinnacle_bosses_trials_and_drop_sources",
    "限定掉落": "21_pinnacle_bosses_trials_and_drop_sources",
    "掉落来源": "21_pinnacle_bosses_trials_and_drop_sources",
    "暗金珠宝": "21_pinnacle_bosses_trials_and_drop_sources",
    "赛薇拉": "21_pinnacle_bosses_trials_and_drop_sources",
}

_CJK_STOP_CHARS = set("的了吗呢吧啊呀在是和与或及跟把被让对将就也都还要能会可这那之为什么如何怎么请问一下")


@dataclass
class WikiSection:
    slug: str
    page_title: str
    level: int  # 2 for ##, 3 for ###, 0 for intro
    heading: str  # raw heading title
    full_heading: str  # "H2 / H3" for search context
    content: str  # full text of this section (for H2 includes children; for search leaf chunks only own content)
    leaf_content: str  # own content only (no child duplication)
    content_lower: str
    heading_lower: str
    cjk_bigrams: set[str] = field(default_factory=set)
    tags_lower: str = ""


@dataclass
class WikiPage:
    slug: str
    path: Path
    title: str
    summary: str
    tags: list[str]
    headings: list[str]
    body: str
    char_count: int
    updated_at: str
    # 用于 read_wiki_page(slug, section) 的层级块（含完整 H2 块与独立 H3 块）
    read_sections: list[WikiSection] = field(default_factory=list)
    # 用于 search_wiki 的叶子索引块（避免 H2 与其下 H3 双重重复命中）
    search_chunks: list[WikiSection] = field(default_factory=list)


_CACHE_LOCK = threading.RLock()
_PAGES_CACHE: list[WikiPage] | None = None
_PAGES_BY_SLUG: dict[str, WikiPage] = {}


def _extract_cjk_bigrams(text: str) -> set[str]:
    out: set[str] = set()
    for run in _CJK_RUN_RE.findall(text or ""):
        n = len(run)
        if n == 1:
            if run not in _CJK_STOP_CHARS:
                out.add(run)
        else:
            for i in range(n - 1):
                bg = run[i : i + 2]
                if bg[0] in _CJK_STOP_CHARS and bg[1] in _CJK_STOP_CHARS:
                    continue
                out.add(bg)
    return out


def _parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    m = _FRONTMATTER_RE.match(raw)
    if not m:
        return {}, raw
    meta_block = m.group(1)
    body = raw[m.end() :]
    meta: dict[str, Any] = {}
    for line in meta_block.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip().lower()
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            items = [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
            meta[k] = items
        else:
            meta[k] = v.strip("\"'")
    return meta, body


def _parse_wiki_file(path: Path) -> WikiPage:
    raw = path.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(raw)
    slug = path.stem
    tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
    tags_str = " ".join(str(t) for t in tags).lower()

    lines = body.splitlines()
    h1_title = ""
    headings: list[str] = []

    # 切分 H2 与 H3 结构
    # 先记录所有标题行位置
    heading_positions: list[tuple[int, int, str]] = []
    for idx, ln in enumerate(lines):
        hm = _HEADING_RE.match(ln)
        if not hm:
            continue
        lvl = len(hm.group(1))
        title_txt = hm.group(2).strip()
        if lvl == 1 and not h1_title:
            h1_title = title_txt
        elif lvl in (2, 3):
            headings.append(title_txt)
            heading_positions.append((idx, lvl, title_txt))

    title = str(meta.get("title") or h1_title or slug).strip()
    summary = str(meta.get("summary") or "").strip()
    if not summary:
        # 取首个非标题非引用段落作为摘要
        for ln in lines:
            s = ln.strip()
            if s and not s.startswith("#") and not s.startswith(">") and not s.startswith("---"):
                summary = s[:160]
                break

    mtime_str = _dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    updated_at = str(meta.get("updated") or mtime_str).strip()

    read_sections: list[WikiSection] = []
    search_chunks: list[WikiSection] = []

    # 生成完整 read_sections（H2 涵盖其全部 H3 子块，H3 为独立子块）与去重 search_chunks（叶子块）
    current_h2 = ""
    total_lines = len(lines)

    for pos_i, (start_ln, lvl, h_text) in enumerate(heading_positions):
        if lvl == 2:
            current_h2 = h_text
            # 完整 H2 块一直延伸到下一个 H2
            end_h2 = total_lines
            for nxt_ln, nxt_lvl, _ in heading_positions[pos_i + 1 :]:
                if nxt_lvl <= 2:
                    end_h2 = nxt_ln
                    break
            full_h2_text = "\n".join(lines[start_ln:end_h2]).strip()

            # 叶子内容：仅到下一个任意标题 (H2 或 H3)
            end_leaf = heading_positions[pos_i + 1][0] if pos_i + 1 < len(heading_positions) else total_lines
            leaf_text = "\n".join(lines[start_ln:end_leaf]).strip()

            sec_read = WikiSection(
                slug=slug,
                page_title=title,
                level=2,
                heading=h_text,
                full_heading=h_text,
                content=full_h2_text,
                leaf_content=leaf_text,
                content_lower=full_h2_text.lower(),
                heading_lower=h_text.lower(),
                cjk_bigrams=_extract_cjk_bigrams(f"{h_text}\n{full_h2_text}"),
                tags_lower=tags_str,
            )
            read_sections.append(sec_read)

            # 若该 H2 下没有紧邻的 H3，或者 H2 自身在首个 H3 前有实质正文，则把叶子块加入搜索索引
            has_child_h3 = (pos_i + 1 < len(heading_positions) and heading_positions[pos_i + 1][1] == 3)
            body_without_heading = "\n".join(lines[start_ln + 1 : end_leaf]).strip()
            if (not has_child_h3) or len(body_without_heading) >= 40:
                search_chunks.append(
                    WikiSection(
                        slug=slug,
                        page_title=title,
                        level=2,
                        heading=h_text,
                        full_heading=h_text,
                        content=leaf_text,
                        leaf_content=leaf_text,
                        content_lower=leaf_text.lower(),
                        heading_lower=h_text.lower(),
                        cjk_bigrams=_extract_cjk_bigrams(f"{h_text}\n{leaf_text}"),
                        tags_lower=tags_str,
                    )
                )
        elif lvl == 3:
            end_h3 = heading_positions[pos_i + 1][0] if pos_i + 1 < len(heading_positions) else total_lines
            h3_text = "\n".join(lines[start_ln:end_h3]).strip()
            full_h = f"{current_h2} / {h_text}" if current_h2 else h_text
            sec_h3 = WikiSection(
                slug=slug,
                page_title=title,
                level=3,
                heading=h_text,
                full_heading=full_h,
                content=h3_text,
                leaf_content=h3_text,
                content_lower=h3_text.lower(),
                heading_lower=full_h.lower(),
                cjk_bigrams=_extract_cjk_bigrams(f"{full_h}\n{h3_text}"),
                tags_lower=tags_str,
            )
            read_sections.append(sec_h3)
            search_chunks.append(sec_h3)

    if not search_chunks:
        # 兜底：整页作为单一块
        whole = WikiSection(
            slug=slug,
            page_title=title,
            level=0,
            heading=title,
            full_heading=title,
            content=body.strip(),
            leaf_content=body.strip(),
            content_lower=body.lower(),
            heading_lower=title.lower(),
            cjk_bigrams=_extract_cjk_bigrams(body),
            tags_lower=tags_str,
        )
        read_sections.append(whole)
        search_chunks.append(whole)

    return WikiPage(
        slug=slug,
        path=path,
        title=title,
        summary=summary,
        tags=tags,
        headings=headings,
        body=body.strip(),
        char_count=len(body.strip()),
        updated_at=updated_at,
        read_sections=read_sections,
        search_chunks=search_chunks,
    )


def _ensure_loaded() -> list[WikiPage]:
    global _PAGES_CACHE, _PAGES_BY_SLUG
    with _CACHE_LOCK:
        if _PAGES_CACHE is not None:
            return _PAGES_CACHE
        pages: list[WikiPage] = []
        if WIKI_DIR.exists():
            def _chapter_sort_key(path: Path) -> tuple[int, str]:
                m = _NUMBERED_MD_RE.match(path.name)
                return (int(m.group(1)) if m else 9999, path.name.lower())

            md_files = sorted(
                (
                    p for p in WIKI_DIR.iterdir()
                    if p.is_file() and not p.name.startswith("_") and _NUMBERED_MD_RE.match(p.name)
                ),
                key=_chapter_sort_key,
            )
            for p in md_files:
                try:
                    pages.append(_parse_wiki_file(p))
                except Exception:
                    continue
        _PAGES_CACHE = pages
        _PAGES_BY_SLUG = {pg.slug: pg for pg in pages}
        return _PAGES_CACHE


def reload_wiki_cache() -> dict[str, Any]:
    """强制重载 `output/wiki/` 下的全部编号 Markdown 知识页。"""
    global _PAGES_CACHE, _PAGES_BY_SLUG
    with _CACHE_LOCK:
        _PAGES_CACHE = None
        _PAGES_BY_SLUG = {}
        pages = _ensure_loaded()
    return {
        "reloaded": True,
        "page_count": len(pages),
        "slugs": [p.slug for p in pages],
    }


def list_wiki_pages() -> list[dict[str, Any]]:
    """列出全部可用 Wiki 知识页的元数据与章节大纲。"""
    pages = _ensure_loaded()
    return [
        {
            "slug": p.slug,
            "title": p.title,
            "summary": p.summary,
            "headings": list(p.headings),
            "char_count": p.char_count,
            "updated_at": p.updated_at,
        }
        for p in pages
    ]


def get_wiki_toc_compact() -> str:
    """生成紧凑中文知识库目录（动态覆盖全部编号专题页，含 22/23 及未来新增章节），供直接注入 AI 系统提示词。"""
    pages = _ensure_loaded()
    if not pages:
        return "【PoE2 Wiki 知识库】当前无已加载知识页。"

    header = f"【PoE2 本地权威 Wiki 共 {len(pages)} 篇（调用 search_wiki / read_wiki_page 查证，严禁凭旧记忆瞎猜）】"
    lines = [header]
    max_budget = 3200
    per_page_budget = max(64, (max_budget - len(header) - len(pages) * 2) // max(1, len(pages)))

    for p in pages:
        short_title = re.sub(r"\s*\([^)]*\)\s*", "", p.title).strip()
        short_sum = p.summary.replace("\n", " ").strip()
        line = f"- `{p.slug}`：{short_title}｜{short_sum}" if short_sum else f"- `{p.slug}`：{short_title}"
        if len(line) > per_page_budget:
            line = line[: per_page_budget - 1].rstrip("，、；|｜ ") + "…"
        lines.append(line)

    toc = "\n".join(lines)
    # 动态上限：确保尾部章节（如 22/23+）绝不会被硬截断丢失
    hard_cap = max(max_budget + 120, len(header) + len(pages) * (per_page_budget + 2))
    if len(toc) > hard_cap:
        toc = toc[: hard_cap - 1] + "…"
    return toc


def _tokenize_query(query: str) -> tuple[list[str], list[str], set[str], set[str]]:
    """拆解双语查询为：(核心词元列表, 纯英文/数字词元, 中文二元组集合, 同义词扩展词集合)。"""
    q = (query or "").strip()
    q_low = q.lower()

    # 1) 按空白切分的原始词块 + 正则提取的英数/中文片段
    raw_parts = [p.strip() for p in re.split(r"[\s,，、/；;|]+", q_low) if p.strip()]
    en_tokens: list[str] = []
    for t in _TOKEN_RE.findall(q_low):
        if len(t) >= 2 or t.startswith("+"):
            if t not in en_tokens:
                en_tokens.append(t)
    for t in _PLUS_NUM_RE.findall(q_low):
        if t not in en_tokens:
            en_tokens.append(t)

    cjk_terms: list[str] = []
    for run in _CJK_RUN_RE.findall(q):
        # 过滤纯虚词
        cleaned = "".join(ch for ch in run if ch not in _CJK_STOP_CHARS)
        if len(cleaned) >= 2 and cleaned not in cjk_terms:
            cjk_terms.append(cleaned)
        elif len(run) >= 2 and run not in cjk_terms:
            cjk_terms.append(run)
        elif len(run) == 1 and run not in _CJK_STOP_CHARS and run not in cjk_terms:
            cjk_terms.append(run)

    # 合并主词元（用于覆盖度统计）
    core_terms: list[str] = []
    for p in raw_parts:
        if len(p) >= 2 or p.startswith("+"):
            if p not in core_terms:
                core_terms.append(p)
    for t in en_tokens + cjk_terms:
        if t not in core_terms:
            core_terms.append(t)

    # 2) 中文二元组
    q_bigrams = _extract_cjk_bigrams(q)

    # 3) 双语同义词扩展（仅作为补充，不覆盖主词元）
    expanded: set[str] = set()
    check_pool = set(core_terms) | {q_low}
    # 支持多词英文短语命中（如 "grim feast", "omen of light"）
    for key, syns in _SYNONYM_MAP.items():
        if key in check_pool or (len(key) >= 4 and key in q_low):
            for s in syns:
                if s not in check_pool:
                    expanded.add(s)

    return core_terms, en_tokens, q_bigrams, expanded


def _build_snippet(section: WikiSection, terms: list[str], max_chars: int = 900) -> str:
    """从命中章节中抽取最高信息密度片段（<= max_chars），表格命中自动保留表头。"""
    text = section.content.strip()
    if len(text) <= max_chars:
        return text

    lines = text.splitlines()
    if not lines:
        return text[:max_chars]

    # 对每一行按命中词元数打分
    line_scores: list[tuple[int, int]] = []
    for idx, ln in enumerate(lines):
        ln_low = ln.lower()
        sc = 0
        for t in terms:
            if t and t in ln_low:
                sc += 3 if len(t) >= 3 else 2
        # 标题行略加分
        if idx == 0 and ln.startswith("#"):
            sc += 1
        line_scores.append((idx, sc))

    best_idx = max(line_scores, key=lambda x: x[1])[0]

    # 检测命中行是否处于 Markdown 表格中；若是，优先保留表头两行
    selected_lines: list[str] = []
    used_len = 0

    def _try_add(line: str) -> bool:
        nonlocal used_len
        add_len = len(line) + (1 if selected_lines else 0)
        if used_len + add_len > max_chars - 3:
            return False
        selected_lines.append(line)
        used_len += add_len
        return True

    # 总是保留章节标题首行
    if lines[0].startswith("#"):
        _try_add(lines[0])

    # 如果命中行在表格里，寻找表格头部
    table_header_idxs: list[int] = []
    if best_idx < len(lines) and lines[best_idx].lstrip().startswith("|"):
        k = best_idx
        while k > 0 and lines[k - 1].lstrip().startswith("|"):
            k -= 1
        if k + 1 < len(lines) and "---" in lines[k + 1]:
            table_header_idxs = [k, k + 1]
            for hi in table_header_idxs:
                if hi != 0:
                    _try_add(lines[hi])

    # 从最佳命中行附近展开（优先选高分命中行及其紧邻上下文）
    added_idxs = set([0] if lines[0].startswith("#") else []) | set(table_header_idxs)
    # 收集所有命中行，按得分降序 + 行号升序挑选关键上下文
    hit_idxs = [i for i, sc in line_scores if sc > 0 and i not in added_idxs]
    if best_idx not in added_idxs:
        window_start = max(0, best_idx - 1)
    else:
        window_start = best_idx

    # 若命中行分散在表格不同行，把高分命中行依次纳入；否则连续展开上下文窗口
    if table_header_idxs and len(hit_idxs) > 1:
        top_hits = sorted(hit_idxs, key=lambda i: (-line_scores[i][1], i))
        chosen_order = sorted(top_hits[:8])
        for i in chosen_order:
            if not _try_add(lines[i]):
                break
    else:
        for i in range(window_start, len(lines)):
            if i in added_idxs:
                continue
            if not _try_add(lines[i]):
                break

    snippet = "\n".join(selected_lines).strip()
    if len(snippet) < len(text) and not snippet.endswith("…"):
        if len(snippet) <= max_chars - 1:
            snippet += "…"
        else:
            snippet = snippet[: max_chars - 1] + "…"
    return snippet[:max_chars]


def search_wiki(query: str, top_k: int = 6) -> dict[str, Any]:
    """双语（中+英）章节级智能检索：结合整句短语、词元 TF、标题加权、中文二元组与词覆盖率评分。"""
    pages = _ensure_loaded()
    q = (query or "").strip()
    if not q:
        return {"query": q, "total_matches": 0, "results": []}

    q_low = q.lower()
    core_terms, en_tokens, q_bigrams, expanded = _tokenize_query(q)
    top_k = max(1, min(int(top_k or 6), 20))

    scored: list[tuple[float, WikiSection]] = []
    # 用于覆盖度统计的独立查询原子
    coverage_units = list(dict.fromkeys(core_terms)) if core_terms else [q_low]

    for pg in pages:
        page_title_low = pg.title.lower()
        pg_tag_set = {str(t).strip().lower() for t in pg.tags if str(t).strip()}
        for sec in pg.search_chunks:
            score = 0.0
            matched_units = 0

            # 1) 完整查询短语精确命中（最高权重）
            if len(q_low) >= 3:
                if q_low in sec.heading_lower:
                    score += 40.0
                elif q_low in sec.content_lower:
                    score += 24.0

            # 2) 核心词元精确打分（标题 3x + 页面标题/标签加权 + 正文对数 TF）
            for term in coverage_units:
                if not term:
                    continue
                hit = False
                if term in sec.heading_lower:
                    score += 14.0 if len(term) >= 2 else 8.0
                    hit = True
                if term in pg_tag_set:
                    score += 6.5
                    hit = True
                elif term in page_title_low:
                    score += 5.5
                    hit = True
                elif term in sec.tags_lower:
                    score += 4.5
                cnt = sec.content_lower.count(term)
                if cnt > 0:
                    # 含符号数字如 +5 / 35% 精准高分
                    base_w = 10.0 if (term.startswith("+") or len(term) >= 3) else 6.5
                    score += base_w * (1.0 + 0.45 * math.log(1 + cnt))
                    hit = True
                if hit:
                    matched_units += 1

            # 3) 中文二元组重叠得分（解决未分词连写中文查询，如「护甲元素公式」「法杖后缀物等」）
            if q_bigrams and sec.cjk_bigrams:
                inter_bg = q_bigrams & sec.cjk_bigrams
                if inter_bg:
                    bg_ratio = len(inter_bg) / max(1, len(q_bigrams))
                    score += 18.0 * bg_ratio + 1.5 * min(len(inter_bg), 8)
                    # 标题命中二元组额外加权
                    h_bgs = _extract_cjk_bigrams(sec.full_heading)
                    h_inter = q_bigrams & h_bgs
                    if h_inter:
                        score += 6.0 * (len(h_inter) / max(1, len(q_bigrams)))

            # 4) 双语同义词扩展加分（中搜英 / 英搜中无缝命中）
            syn_hits = 0
            for syn in expanded:
                if syn in sec.heading_lower:
                    score += 8.0
                    syn_hits += 1
                elif syn in sec.content_lower:
                    score += 4.5
                    syn_hits += 1
                if syn_hits >= 4:
                    break

            # 5) 多词覆盖率乘数奖励（同时命中更多查询词的章节排名远高于单词重复堆砌）
            if len(coverage_units) >= 2 and matched_units > 0:
                cov = matched_units / len(coverage_units)
                score *= (0.72 + 0.68 * cov)
                if matched_units == len(coverage_units):
                    score += 12.0

            if score >= 5.5:
                scored.append((score, sec))

    scored.sort(key=lambda x: (-x[0], x[1].slug, x[1].full_heading))

    snippet_terms = list(dict.fromkeys(coverage_units + list(expanded)))
    results = []
    for sc, sec in scored[:top_k]:
        results.append(
            {
                "slug": sec.slug,
                "title": sec.page_title,
                "heading": sec.full_heading,
                "score": round(sc, 2),
                "snippet": _build_snippet(sec, snippet_terms, max_chars=900),
            }
        )

    return {
        "query": q,
        "total_matches": len(scored),
        "results": results,
    }


def _resolve_page(slug: str) -> WikiPage | None:
    pages = _ensure_loaded()
    if not pages:
        return None
    raw = (slug or "").strip()
    if not raw:
        return pages[0]
    low = raw.lower().removesuffix(".md")

    # 1) 精确 slug 命中
    if low in _PAGES_BY_SLUG:
        return _PAGES_BY_SLUG[low]

    # 2) 别名表命中
    if low in _SLUG_ALIASES and _SLUG_ALIASES[low] in _PAGES_BY_SLUG:
        return _PAGES_BY_SLUG[_SLUG_ALIASES[low]]

    # 3) 数字编号前缀命中（支持 "2"、"02"、"22"、"23"、"ch22"、"chapter23"、"第22章" -> "22_..."）
    ch_m = _CHAPTER_NUM_RE.match(low)
    if ch_m:
        pref = f"{int(ch_m.group(1)):02d}_"
        for pg in pages:
            if pg.slug.startswith(pref):
                return pg

    # 4) 模糊子串 / 词元 / 标题 / 标签打分匹配（自动兼容 22/23 及未来新增章节的 frontmatter tags）
    best_pg: WikiPage | None = None
    best_score = 0.0
    q_parts = [p for p in re.split(r"[\s_\-/]+", low) if p]
    for pg in pages:
        sc = 0.0
        slug_low = pg.slug.lower()
        title_low = pg.title.lower()
        tag_set = {str(t).strip().lower() for t in pg.tags if str(t).strip()}
        tags_blob = " ".join(tag_set)
        if low in tag_set:
            sc += 55.0
        if low in slug_low:
            sc += 50.0
        if low in title_low:
            sc += 40.0
        if low in tags_blob:
            sc += 35.0
        for part in q_parts:
            if part in _SLUG_ALIASES and _SLUG_ALIASES[part] == pg.slug:
                sc += 30.0
            if part in tag_set:
                sc += 24.0
            if part in slug_low:
                sc += 18.0
            if part in title_low:
                sc += 15.0
            if part in tags_blob:
                sc += 12.0
        if sc > best_score:
            best_score = sc
            best_pg = pg

    return best_pg if best_score >= 12.0 else None


def read_wiki_page(slug: str, section: str = "") -> dict[str, Any]:
    """读取指定 Wiki 知识页全文或匹配章节（支持模糊 slug 如 'crafting'、'mechanics'、'做装'）。"""
    pages = _ensure_loaded()
    pg = _resolve_page(slug)
    if pg is None:
        return {
            "found": False,
            "error": f"未找到匹配 '{slug}' 的 Wiki 知识页。",
            "available_pages": [{"slug": p.slug, "title": p.title} for p in pages],
        }

    sec_q = (section or "").strip()
    if not sec_q:
        return {
            "found": True,
            "slug": pg.slug,
            "title": pg.title,
            "summary": pg.summary,
            "section": "",
            "headings": list(pg.headings),
            "content": pg.body,
            "char_count": pg.char_count,
            "updated_at": pg.updated_at,
        }

    # 按章节模糊匹配（优先精确/子串命中标题，次优二元组/词元命中）
    sec_low = sec_q.lower()
    sec_bgs = _extract_cjk_bigrams(sec_q)
    sec_tokens = [t for t in re.split(r"[\s_\-/，、]+", sec_low) if t]

    best_sec: WikiSection | None = None
    best_sc = 0.0
    for sec in pg.read_sections:
        sc = 0.0
        h_low = sec.heading.lower()
        fh_low = sec.full_heading.lower()
        if sec_low == h_low or sec_low == fh_low:
            sc += 100.0
        elif sec_low in h_low:
            sc += 65.0
        elif sec_low in fh_low:
            sc += 50.0
        else:
            for t in sec_tokens:
                if t in h_low:
                    sc += 22.0
                elif t in fh_low:
                    sc += 15.0
            if sec_bgs:
                h_bgs = _extract_cjk_bigrams(sec.full_heading)
                if h_bgs:
                    sc += 25.0 * (len(sec_bgs & h_bgs) / max(1, len(sec_bgs)))
        # 同分优先匹配 H2 完整大节
        if sc > best_sc or (sc == best_sc and sc > 0 and best_sec and sec.level < best_sec.level):
            best_sc = sc
            best_sec = sec

    if best_sec is None or best_sc < 12.0:
        return {
            "found": False,
            "slug": pg.slug,
            "title": pg.title,
            "error": f"知识页 '{pg.slug}' 中未找到匹配 '{sec_q}' 的章节。",
            "available_headings": list(pg.headings),
        }

    return {
        "found": True,
        "slug": pg.slug,
        "title": pg.title,
        "summary": pg.summary,
        "section": best_sec.full_heading,
        "headings": list(pg.headings),
        "content": best_sec.content,
        "char_count": len(best_sec.content),
        "updated_at": pg.updated_at,
    }


_CATEGORY_TABLE_ALIASES: dict[str, list[str]] = {
    "法杖": ["法杖"],
    "wand": ["法杖"],
    "长杖": ["长杖"],
    "staff": ["长杖"],
    "弓": ["弓类"],
    "弓类": ["弓类"],
    "双弦弓": ["弓类"],
    "bow": ["弓类"],
    "战弩": ["战弩"],
    "弩": ["战弩"],
    "crossbow": ["战弩"],
    "权杖": ["权杖"],
    "sceptre": ["权杖"],
    "节杖": ["节杖"],
    "细杖": ["节杖"],
    "quarterstaff": ["节杖"],
    "战矛": ["战矛"],
    "长矛": ["战矛"],
    "矛": ["战矛"],
    "spear": ["战矛"],
    "双手锤": ["双手锤"],
    "单手锤": ["双手锤"],
    "锤": ["双手锤"],
    "魔符": ["双手锤"],
    "mace": ["双手锤"],
    "talisman": ["双手锤"],
    "项链": ["项链"],
    "护符": ["项链"],
    "amulet": ["项链"],
    "戒指": ["戒指"],
    "ring": ["戒指"],
    "腰带": ["腰带"],
    "belt": ["腰带"],
    "鞋子": ["鞋子"],
    "鞋": ["鞋子"],
    "靴": ["鞋子"],
    "boots": ["鞋子"],
    "头盔": ["头盔"],
    "头": ["头盔"],
    "helmet": ["头盔"],
    "helm": ["头盔"],
    "胸甲": ["胸甲"],
    "护甲": ["胸甲"],
    "身体护甲": ["胸甲"],
    "衣服": ["胸甲"],
    "body armour": ["胸甲"],
    "body_armour": ["胸甲"],
    "chest": ["胸甲"],
    "armour": ["胸甲"],
    "手套": ["手套"],
    "手": ["手套"],
    "gloves": ["手套"],
    "法器": ["法器"],
    "focus": ["法器"],
    "箭袋": ["箭袋"],
    "quiver": ["箭袋"],
    "盾牌": ["盾牌"],
    "盾": ["盾牌"],
    "轻盾": ["盾牌"],
    "shield": ["盾牌"],
    "buckler": ["盾牌"],
    "防具": ["胸甲", "鞋子", "头盔", "手套"],
    "饰品": ["项链", "戒指", "腰带"],
    "武器": ["法杖", "弓类", "权杖"],
}


def _strip_md_inline(text: str) -> str:
    """去除 Markdown 粗体/删除线/反引号标记并压缩空白，便于紧凑注入提示词。"""
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", text or "")
    s = re.sub(r"~~(.+?)~~", r"\1", s)
    s = s.replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def _parse_md_table_rows(section_text: str) -> list[list[str]]:
    """解析 Markdown 章节中的表格数据行（跳过表头与分隔线）。"""
    rows: list[list[str]] = []
    in_table = False
    passed_sep = False
    for raw_line in (section_text or "").splitlines():
        ln = raw_line.strip()
        if ln.startswith("|") and ln.endswith("|"):
            cells = [_strip_md_inline(c) for c in ln[1:-1].split("|")]
            if not in_table:
                in_table = True
                passed_sep = False
                continue
            if not passed_sep and all(re.fullmatch(r":?-+:?", c.replace(" ", "")) for c in cells if c):
                passed_sep = True
                continue
            if passed_sep:
                rows.append(cells)
        else:
            if in_table:
                in_table = False
                passed_sep = False
    return rows


def _find_section_content(page: WikiPage | None, keyword: str) -> str:
    if page is None:
        return ""
    kw = keyword.lower()
    for sec in page.read_sections:
        if kw in sec.heading_lower or kw in sec.full_heading.lower():
            return sec.content
    return ""


def _resolve_category_targets(category: str) -> list[str]:
    raw = (category or "").strip()
    if not raw:
        return []
    # 剥离属性括号，如 "鞋子(dex_int)" -> "鞋子", "护甲(str)" -> "护甲"
    cleaned = re.sub(r"[\(（][^)）]*[\)）]", "", raw).strip()
    low = cleaned.lower()
    if low in _CATEGORY_TABLE_ALIASES:
        return _CATEGORY_TABLE_ALIASES[low]
    if raw.lower() in _CATEGORY_TABLE_ALIASES:
        return _CATEGORY_TABLE_ALIASES[raw.lower()]
    # 子串回退匹配（按长度降序，优先匹配更具体的部位）
    for alias in sorted(_CATEGORY_TABLE_ALIASES.keys(), key=len, reverse=True):
        if alias in low:
            return _CATEGORY_TABLE_ALIASES[alias]
    return []


def _bone_type_for_category(category: str, matched_keys: list[str]) -> str:
    probe = f"{category} {' '.join(matched_keys)}".lower()
    if any(k in probe for k in ("项链", "戒指", "腰带", "护符", "amulet", "ring", "belt")):
        return "锁骨 (Collarbone：啃噬≤64/遗存无下限/远古≥40/异变锁骨专属异界池)"
    if any(k in probe for k in ("珠宝", "jewel")):
        return "遗存头骨 (Preserved Cranium)"
    if any(k in probe for k in ("胸甲", "护甲", "鞋子", "头盔", "手套", "法器", "盾牌", "轻盾", "armour", "boots", "helmet", "gloves", "focus", "shield")):
        return "肋骨 (Rib：啃噬≤64/遗存无下限/远古≥40)"
    if any(k in probe for k in ("法杖", "长杖", "弓", "战弩", "权杖", "节杖", "战矛", "锤", "魔符", "箭袋", "wand", "staff", "bow", "crossbow", "sceptre", "spear", "mace", "quiver")):
        return "颚骨 (Jawbone：啃噬≤64/遗存无下限/远古≥40)"
    return "颚骨(武器/箭袋) / 肋骨(防具) / 锁骨(饰品，啃噬≤64/遗存0/远古≥40)"


def get_crafting_wiki_snippet(category: str = "", mode: str = "from_scratch") -> str:
    """从 02 做装圣经与 06 官方术语词典中动态抽取高密做装摘要（~1,200–1,800 字符上限）。

    Args:
        category: 装备部位（支持中文/英文及带括号子类，如 '法杖'、'弓类'、'鞋子(dex)'、'护甲(int)'、'项链'、'箭袋'、'盾牌' 等）。
        mode: 做装模式：'from_scratch' / 'reverse_finished'（白底起手规则）或 'continue_base'（半成品续做与消减陷阱）。
    """
    _ensure_loaded()
    p02 = _PAGES_BY_SLUG.get("02_crafting_bible_poe2")
    p06 = _PAGES_BY_SLUG.get("06_official_glossary_and_anti_hallucination")

    norm_mode = (mode or "from_scratch").strip().lower()
    is_continue = norm_mode in ("continue_base", "continue", "semi_finished", "semi")
    mode_label = "半成品续做 (continue_base)" if is_continue else f"白底起手 ({norm_mode or 'from_scratch'})"
    cat_display = (category or "通用全装备").strip()

    parts: list[str] = [f"【PoE2 做装圣经与官方防幻觉摘要｜部位：{cat_display}｜模式：{mode_label}】"]

    # 1) 从 02_crafting_bible_poe2 §2 动态抽取目标部位精确 T1 物等与前后缀断点行
    bp_section = _find_section_content(p02, "全核心部位 T1 物等")
    bp_rows = _parse_md_table_rows(bp_section)
    target_keys = _resolve_category_targets(category)

    matched_rows: list[list[str]] = []
    if target_keys and bp_rows:
        for tk in target_keys:
            for row in bp_rows:
                if len(row) >= 5 and tk in row[0]:
                    if row not in matched_rows:
                        matched_rows.append(row)
                    break

    bone_hint = _bone_type_for_category(category, target_keys)
    parts.append("▸ [T1 物等与前后缀断点｜来源：02_crafting_bible_poe2]")
    if matched_rows:
        compact_multi = len(matched_rows) > 1
        for row in matched_rows[:4]:
            slot_lbl, rec_ilvl, pre_t1, suf_t1, trap = row[0], row[1], row[2], row[3], row[4]
            if compact_multi:
                parts.append(f"• {slot_lbl}（{rec_ilvl}）｜前：{pre_t1[:85]}｜后：{suf_t1[:85]}｜坑：{trap[:70]}")
            else:
                parts.append(f"• {slot_lbl}｜推荐毕业物等：{rec_ilvl}｜适用亵渎骨头：{bone_hint}")
                parts.append(f"  - 核心前缀 T1：{pre_t1}")
                parts.append(f"  - 核心后缀 T1：{suf_t1}")
                parts.append(f"  - 物等/消减陷阱：{trap}")
        if any(k in (category or "") for k in ("单手锤", "魔符")):
            parts.append("  - 注：单手锤/魔符核心近战/物理 T1 断点与双手锤同源（物理% iLvl 82、+近战技能后缀 iLvl 81）。")
    else:
        parts.append(
            f"• 通用断点：法杖/长杖 iLvl 81+（+5/+7单系后缀）；弓/战弩/权杖/节杖/战矛/锤/鞋 iLvl 82+（T1物理%/35%移速/+2箭）；"
            f"胸甲 iLvl 81-82+（元素护甲/偏转/单抗）；项链 iLvl 75（+3技能）/82（T1全属性抗性）；适用亵渎骨头：{bone_hint}。"
        )
        parts.append("• 通用前后缀铁律：武器点伤/物理%/法伤/额外伤、防具生命/魔力/防御/精魂/35%移速 = 前缀；所有单属性+X技能等级、攻速/施法、双暴、额外箭矢、抗性/属性/偏转/元素护甲 = 后缀。")

    # 2) 按模式从 02 §3.1 / §4 与 06 §2-4 动态抽取白底起手或半成品规则
    if not is_continue:
        opening_sec = _find_section_content(p02, "白装底材正统起手选择矩阵") or _find_section_content(p06, "高物等白底装备起手决策红黑榜")
        opening_rows = _parse_md_table_rows(opening_sec)
        parts.append("▸ [白底正统起手与流转规则｜来源：02 §3.1 & 06 §4]")
        if opening_rows and len(opening_rows) >= 3:
            # 02 §3.1 表格式：场景 | 推荐起手 | 承接路线 | 避坑红线
            for r in opening_rows[:3]:
                if len(r) >= 4:
                    parts.append(f"• {r[0]}：{r[1]} → {r[2]}（{r[3]}）")
        else:
            parts.append("• 90% 高物等白底首选：高阶/完美蜕变石 + 高阶/完美增幅石（0.5.0下限 ≥44 / ≥70）筛选 T1/T2 蓝装胚子 → 强效精华（0.3+ 仅蓝→黄！）或高阶/完美富豪石（≥35/≥50）升黄 → 凑 ≥4 条可破裂非渎灵词用破裂宝珠锁低权核心词（或直接市集买预破裂底材更省）。")
            parts.append("• 0.5.0 单工艺词缀上限：精华与 13 种合金共享 1 条工艺词缀槽（不可叠加，除非镶 Astrid's Creativity），渎灵独立 1 槽；重组器已禁用；高物等白底严禁第 1 步无脑点金（点金支持白/蓝装重随但无词缀等级保底）。")
        parts.append("• 合法稀有度流转：白装用品质/打孔/蜕变/点金/机会；蓝装用增幅/富豪/普通或强效精华(蓝→黄)/点金/剥离；黄装后方可用崇高(配左/右旋/强效/催化崇高预兆)/混沌/破裂(≥4可破裂词)/完美精华或13种合金(配左/右旋结晶)/亵渎骨头(配死灵+回响)/圣化/瓦尔。")
    else:
        parts.append("▸ [半成品续做与消减预兆避坑｜来源：02 & 06]")
        parts.append("• 稀有度红线：必须从当前真实稀有度与已有前后缀推进——若已是稀有黄装，第 1 步严禁推荐蜕变/增幅/点金/富豪或非完美精华！")
        parts.append(
            f"• 半成品主力改造：空槽用崇高（配左/右旋/强效/催化崇高预兆）；保半边替废词用完美精华或 13 种合金 + 左/右旋结晶预兆（0.5.0 仅限 1 条工艺词缀！）；"
            f"留 1 槽拍远古{bone_hint.split('（')[0].split('(')[0].strip()}（≥40 下限，配死灵 + 深渊回响，高价装歪词用光明预兆+剥离无损重洗）；≥4 条可破裂非渎灵词优先评估破裂宝珠（1.0+ 渎灵不可破裂）。"
        )
        parts.append("• 消减预兆 (Omen of Whittling) 高危陷阱：按内部 mod level 最低删词而非界面 T 级！点前必核对高亮红框，严防误删低物等 T1（箭袋+1投射物 Lv5、弓/战弩攻速 Lv37、头+2召唤/手+2近战/法器+2法术 Lv41、项链精魂 Lv54）。")
        parts.append("• 收尾红线：终局可选圣化预兆+神圣石(80–120%永久锁)或瓦尔宝珠；腐化后仍可换普通符文/灵核，但 0.5.4 起 6 种远征绑定符文禁止插入已腐化/圣化装。")

    # 3) 从 06_official_glossary_and_anti_hallucination 校验并注入核心术语与防幻觉铁律
    glossary_sec = _find_section_content(p06, "全通货官方标准中英文对照表")
    has_alch_rule = ("点金石" in glossary_sec and "Orb of Alchemy" in glossary_sec)
    parts.append("▸ [官方标准术语与 AI 防幻觉红线｜来源：06_official_glossary_and_anti_hallucination]")
    alch_line = (
        "• 通货译名红线：Orb of Alchemy = 点金石（严禁错称「炼金石」；仅左旋/右旋炼金预兆是预兆名）；"
        "Omen of Whittling = 消减预兆（绝非雕削预兆）；Chaos Orb = 混沌石（PoE2 移1增1，绝非 PoE1 全洗）；"
        "Orb of Annulment = 剥离石；Fracturing Orb = 破裂宝珠；Artificer's Orb = 工匠石。"
    )
    if not has_alch_rule:
        alch_line = "• 通货译名红线：alchemy = 点金石（绝非炼金石）；whittling = 消减预兆；chaos = 移1增1混沌石。"
    parts.append(alch_line)
    parts.append("• 左右旋与 1.0 前后缀铁律：左旋 (Sinistral) = 前缀，右旋 (Dextral) = 后缀；Patch 1.0.0 起法杖(+3全/+4单)、长杖(+4全/+5单)、法器(+1全) 的 +法术技能等级与法伤总增(More) 在前缀，其余部位（弓/弩/近战/权杖/项链/头/手/箭袋）+技能等级在后缀；高阶双工艺需空孔镶嵌「阿斯特丽德的创造」解锁 2 条工艺槽，可配合 1.0 熔炉印记。")
    parts.append("• 禁用/移除禁区：同质化预兆 (0.4.0 移除)、远征重组器 (0.5.0 禁用)、PoE2 无改造石/重铸石/工艺台锁前后缀，严禁推荐。")

    snippet = "\n".join(parts).strip()
    max_chars = 2100
    if len(snippet) > max_chars:
        snippet = snippet[: max_chars - 1].rstrip("，、；|｜ \n") + "…"
    return snippet
