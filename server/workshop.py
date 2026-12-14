"""流放实验室 · 实用工坊后端引擎（1.0 掉落过滤 + 国际服汉化定制 + 国服/国际服功能补丁）。

零外部依赖（仅用标准库 + 本站 1.0 全量图鉴与实时 poe.ninja 市价快照）：
1. 掉落过滤工坊：支持 6 档严格度、国服/国际服中英切换、实时市价自动分档、按职业/天赋构筑台高亮专属底材、
   解析/编辑玩家已有 .filter 文件、导出 .filter 或含 Windows 一键安装 .bat 的 ZIP。
2. 国际服汉化定制工坊：基于本站 2.2 万+ 1.0 中英词库，支持纯简中/中英双语/简称黑话与用户自定义词条覆盖，
   导出零风险浏览器油猴汉化脚本 (.user.js)、PoB2/查价 JSON 词典、以及配合开源 LibGGPK3/VPatchGGPK3 的补丁资源包 (.zip)。
3. 国服 & 国际服功能补丁工坊：零风险 poe2_production_Config.ini 帧率/音效/画质配置生成器（含自动备份与还原 .bat）、
   <=250 字符双语异界石避坑/淘金正则生成器、以及配合开源 VPatchGGPK3 的致命词缀染红 + 实时市价标注文本补丁包 (.zip)。
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone
from typing import Any

# PoE2 1.0 官方物品大类（英文 -> 简体中文），供国际服/国服 .filter 切换使用
POE2_CLASS_EN_TO_CN: dict[str, str] = {
    "Stackable Currency": "可堆叠通货",
    "Currency": "通货",
    "Waystones": "引路石",
    "Tablets": "碑牌",
    "Map Fragments": "地图碎片",
    "Pinnacle Keys": "巅峰钥匙",
    "Trial Coins": "试炼币",
    "Expedition Logbooks": "探险日志",
    "Relics": "圣物",
    "Omen": "预兆",
    "Socketable": "可镶嵌物",
    "Skill Gems": "技能宝石",
    "Support Gems": "辅助宝石",
    "Spirit Gems": "精魂宝石",
    "Uncut Skill Gems": "未雕刻技能宝石",
    "Uncut Support Gems": "未雕刻辅助宝石",
    "Uncut Spirit Gems": "未雕刻精魂宝石",
    "Jewels": "珠宝",
    "Amulets": "项链",
    "Rings": "戒指",
    "Belts": "腰带",
    "Charms": "咒符",
    "Life Flasks": "生命药剂",
    "Mana Flasks": "魔力药剂",
    "Body Armours": "胸甲",
    "Helmets": "头盔",
    "Gloves": "手套",
    "Boots": "鞋子",
    "Shields": "盾牌",
    "Bucklers": "轻盾",
    "Foci": "法器",
    "Quivers": "箭袋",
    "Bows": "弓",
    "Crossbows": "战弩",
    "Wands": "法杖",
    "Staves": "长杖",
    "Quarterstaves": "细杖",
    "Sceptres": "权杖",
    "Claws": "爪",
    "Daggers": "匕首",
    "One Hand Swords": "单手剑",
    "Two Hand Swords": "双手剑",
    "One Hand Axes": "单手斧",
    "Two Hand Axes": "双手斧",
    "One Hand Maces": "单手锤",
    "Two Hand Maces": "双手锤",
    "Spears": "战矛",
    "Flails": "连枷",
    "Traps": "陷阱",
}

# 图鉴中文底材分类 -> PoE2 .filter 英文 Class
ATLAS_CAT_TO_FILTER_CLASS_EN: dict[str, str] = {
    "弓类": "Bows",
    "箭袋": "Quivers",
    "战弩": "Crossbows",
    "法杖": "Wands",
    "长杖": "Staves",
    "细杖": "Quarterstaves",
    "节杖": "Quarterstaves",
    "权杖": "Sceptres",
    "法器": "Foci",
    "爪类": "Claws",
    "匕首": "Daggers",
    "单手剑": "One Hand Swords",
    "双手剑": "Two Hand Swords",
    "单手斧": "One Hand Axes",
    "双手斧": "Two Hand Axes",
    "单手锤": "One Hand Maces",
    "双手锤": "Two Hand Maces",
    "战矛": "Spears",
    "连枷": "Flails",
    "陷阱": "Traps",
    "盾牌": "Shields",
    "轻盾": "Bucklers",
    "护甲": "Body Armours",
    "头盔": "Helmets",
    "手套": "Gloves",
    "鞋子": "Boots",
    "项链": "Amulets",
    "戒指": "Rings",
    "腰带": "Belts",
    "咒符": "Charms",
    "珠宝": "Jewels",
    "生命药剂": "Life Flasks",
    "魔力药剂": "Mana Flasks",
}

# 4 套可视化配色主题（RGBA 字符串）
FILTER_THEMES: dict[str, dict[str, Any]] = {
    "sanctum_gold": {
        "name": "流放实验室 · 圣殿暗金",
        "desc": "暗黑玄武底 + 锻金/绯红高对比，贴合 PoE2 原生质感",
        "t0": {"text": "255 245 220 255", "bg": "175 24 38 255", "border": "255 215 110 255", "size": 45, "beam": "Red", "icon": "0 Red Star", "sound": "6 300"},
        "t1": {"text": "255 224 130 255", "bg": "76 22 28 248", "border": "242 206 132 255", "size": 42, "beam": "Yellow", "icon": "0 Yellow Diamond", "sound": "1 300"},
        "t2": {"text": "242 206 132 255", "bg": "26 20 14 240", "border": "216 168 90 255", "size": 38, "beam": "White Temp", "icon": "1 Yellow Circle", "sound": "2 240"},
        "t3": {"text": "210 185 140 255", "bg": "18 15 20 218", "border": "125 98 58 220", "size": 32, "beam": "", "icon": "", "sound": ""},
        "unique_hi": {"text": "255 245 235 255", "bg": "175 96 37 255", "border": "255 220 150 255", "size": 43, "beam": "Brown", "icon": "0 Brown Star", "sound": "3 300"},
        "unique_std": {"text": "235 145 78 255", "bg": "32 18 12 240", "border": "195 110 48 255", "size": 38, "beam": "Brown Temp", "icon": "1 Brown Star", "sound": "3 220"},
        "waystone_hi": {"text": "255 255 255 255", "bg": "120 35 125 250", "border": "245 190 255 255", "size": 42, "beam": "Purple", "icon": "0 Purple Square", "sound": "4 280"},
        "waystone_mid": {"text": "235 225 255 255", "bg": "38 22 52 240", "border": "175 130 225 255", "size": 37, "beam": "Purple Temp", "icon": "1 Purple Square", "sound": "4 180"},
        "gem": {"text": "130 245 235 255", "bg": "12 42 48 242", "border": "92 199 191 255", "size": 40, "beam": "Cyan", "icon": "1 Cyan Triangle", "sound": "5 240"},
        "build_base": {"text": "165 255 215 255", "bg": "14 44 36 245", "border": "92 214 146 255", "size": 40, "beam": "Green", "icon": "1 Green Hexagon", "sound": "11 220"},
        "rare_hi": {"text": "255 232 140 255", "bg": "34 28 16 232", "border": "216 168 90 230", "size": 35, "beam": "", "icon": "", "sound": ""},
        "salvage": {"text": "190 215 255 255", "bg": "20 26 42 225", "border": "130 175 240 230", "size": 33, "beam": "", "icon": "2 Blue Cross", "sound": ""},
    },
    "neversink_classic": {
        "name": "经典 NeverSink 红白高亮",
        "desc": "全球玩家最熟悉的白底红字镜子/神圣高视觉冲击方案",
        "t0": {"text": "255 0 0 255", "bg": "255 255 255 255", "border": "255 0 0 255", "size": 45, "beam": "Red", "icon": "0 Red Star", "sound": "6 300"},
        "t1": {"text": "255 255 255 255", "bg": "240 90 35 255", "border": "255 255 255 255", "size": 43, "beam": "Red", "icon": "0 Red Diamond", "sound": "1 300"},
        "t2": {"text": "0 0 0 255", "bg": "249 150 25 255", "border": "0 0 0 255", "size": 39, "beam": "Orange Temp", "icon": "1 Orange Circle", "sound": "2 250"},
        "t3": {"text": "0 0 0 255", "bg": "213 159 100 225", "border": "0 0 0 255", "size": 33, "beam": "", "icon": "", "sound": ""},
        "unique_hi": {"text": "175 96 37 255", "bg": "255 255 255 255", "border": "175 96 37 255", "size": 45, "beam": "Red", "icon": "0 Brown Star", "sound": "6 300"},
        "unique_std": {"text": "175 96 37 255", "bg": "53 13 13 240", "border": "175 96 37 255", "size": 38, "beam": "Brown Temp", "icon": "1 Brown Star", "sound": "3 230"},
        "waystone_hi": {"text": "255 0 0 255", "bg": "255 255 255 255", "border": "255 0 0 255", "size": 42, "beam": "Red", "icon": "0 Red Square", "sound": "4 280"},
        "waystone_mid": {"text": "0 0 0 255", "bg": "235 235 235 245", "border": "0 0 0 255", "size": 37, "beam": "White Temp", "icon": "1 White Square", "sound": "4 190"},
        "gem": {"text": "30 200 200 255", "bg": "20 20 20 245", "border": "30 200 200 255", "size": 40, "beam": "Cyan", "icon": "1 Cyan Triangle", "sound": "5 240"},
        "build_base": {"text": "255 255 255 255", "bg": "20 110 80 250", "border": "120 255 200 255", "size": 40, "beam": "Green", "icon": "1 Green Hexagon", "sound": "11 220"},
        "rare_hi": {"text": "255 255 119 255", "bg": "35 35 15 235", "border": "220 200 80 230", "size": 35, "beam": "", "icon": "", "sound": ""},
        "salvage": {"text": "200 220 255 255", "bg": "25 35 60 225", "border": "120 180 255 230", "size": 33, "beam": "", "icon": "2 Blue Cross", "sound": ""},
    },
    "cyber_teal": {
        "name": "秘法星图 · 青紫霓虹",
        "desc": "深空靛蓝 + 秘法青/星云紫高辨识度，刷暗色调异界图不漏件",
        "t0": {"text": "255 255 255 255", "bg": "210 20 95 255", "border": "110 255 245 255", "size": 45, "beam": "Pink", "icon": "0 Pink Star", "sound": "6 300"},
        "t1": {"text": "115 255 245 255", "bg": "28 24 68 250", "border": "115 255 245 255", "size": 42, "beam": "Cyan", "icon": "0 Cyan Diamond", "sound": "1 300"},
        "t2": {"text": "210 185 255 255", "bg": "24 18 44 242", "border": "165 120 255 255", "size": 38, "beam": "Purple Temp", "icon": "1 Purple Circle", "sound": "2 240"},
        "t3": {"text": "165 185 215 255", "bg": "14 18 28 220", "border": "85 110 150 220", "size": 32, "beam": "", "icon": "", "sound": ""},
        "unique_hi": {"text": "255 235 190 255", "bg": "155 68 22 255", "border": "255 210 120 255", "size": 43, "beam": "Orange", "icon": "0 Orange Star", "sound": "3 300"},
        "unique_std": {"text": "245 160 95 255", "bg": "30 16 14 240", "border": "215 125 60 255", "size": 38, "beam": "Orange Temp", "icon": "1 Orange Star", "sound": "3 220"},
        "waystone_hi": {"text": "255 255 255 255", "bg": "20 118 145 250", "border": "140 250 255 255", "size": 42, "beam": "Cyan", "icon": "0 Cyan Square", "sound": "4 280"},
        "waystone_mid": {"text": "195 240 255 255", "bg": "16 42 58 240", "border": "95 195 225 255", "size": 37, "beam": "Blue Temp", "icon": "1 Blue Square", "sound": "4 180"},
        "gem": {"text": "160 255 215 255", "bg": "12 46 38 242", "border": "95 235 175 255", "size": 40, "beam": "Green", "icon": "1 Green Triangle", "sound": "5 240"},
        "build_base": {"text": "255 242 150 255", "bg": "45 32 10 245", "border": "250 205 90 255", "size": 40, "beam": "Yellow", "icon": "1 Yellow Hexagon", "sound": "11 220"},
        "rare_hi": {"text": "235 225 155 255", "bg": "22 24 32 230", "border": "165 155 100 225", "size": 35, "beam": "", "icon": "", "sound": ""},
        "salvage": {"text": "185 225 255 255", "bg": "18 28 45 225", "border": "110 170 235 225", "size": 33, "beam": "", "icon": "2 Blue Cross", "sound": ""},
    },
    "minimal_clean": {
        "name": "极简护眼 · 低饱和清透",
        "desc": "长时间连刷不刺眼，重要掉落靠尺寸、光柱与清晰边框一眼分辨",
        "t0": {"text": "255 250 240 255", "bg": "155 42 52 252", "border": "250 225 170 255", "size": 44, "beam": "Red", "icon": "0 Red Star", "sound": "6 300"},
        "t1": {"text": "248 228 175 255", "bg": "48 36 24 245", "border": "225 182 105 255", "size": 40, "beam": "Yellow", "icon": "0 Yellow Diamond", "sound": "1 280"},
        "t2": {"text": "225 212 185 255", "bg": "24 22 26 238", "border": "175 148 98 245", "size": 36, "beam": "White Temp", "icon": "1 White Circle", "sound": "2 210"},
        "t3": {"text": "175 170 162 255", "bg": "18 18 22 210", "border": "95 92 88 190", "size": 30, "beam": "", "icon": "", "sound": ""},
        "unique_hi": {"text": "255 235 210 255", "bg": "138 78 36 250", "border": "240 190 130 255", "size": 42, "beam": "Brown", "icon": "0 Brown Star", "sound": "3 280"},
        "unique_std": {"text": "215 148 92 255", "bg": "28 20 16 235", "border": "170 105 55 235", "size": 36, "beam": "Brown Temp", "icon": "1 Brown Star", "sound": "3 190"},
        "waystone_hi": {"text": "245 245 252 255", "bg": "62 48 88 245", "border": "205 185 240 255", "size": 40, "beam": "Purple", "icon": "0 Purple Square", "sound": "4 250"},
        "waystone_mid": {"text": "215 215 228 255", "bg": "28 26 36 235", "border": "135 125 160 230", "size": 35, "beam": "White Temp", "icon": "1 White Square", "sound": "4 160"},
        "gem": {"text": "160 228 222 255", "bg": "18 34 38 238", "border": "105 185 180 240", "size": 38, "beam": "Cyan Temp", "icon": "1 Cyan Triangle", "sound": "5 210"},
        "build_base": {"text": "175 235 200 255", "bg": "18 38 30 240", "border": "105 190 142 245", "size": 38, "beam": "Green Temp", "icon": "1 Green Hexagon", "sound": "11 190"},
        "rare_hi": {"text": "225 212 145 255", "bg": "24 22 18 222", "border": "155 140 88 205", "size": 33, "beam": "", "icon": "", "sound": ""},
        "salvage": {"text": "185 205 232 255", "bg": "20 24 34 218", "border": "115 145 185 210", "size": 31, "beam": "", "icon": "2 Blue Cross", "sound": ""},
    },
}

STRICTNESS_PRESETS: list[dict[str, Any]] = [
    {"level": 0, "id": "soft", "name": "0 · 开荒全显", "en": "Soft", "desc": "剧情 1–6 章专用，保留药剂/蓝装/所有低阶通货，高价物标亮"},
    {"level": 1, "id": "regular", "name": "1 · 常规过渡", "en": "Regular", "desc": "刚进异界 T1–T5，隐藏低级白装，保留全部通货、金装与分解装"},
    {"level": 2, "id": "semi_strict", "name": "2 · 进阶刷图（推荐）", "en": "Semi-Strict", "desc": "T6–T12 日常主力，隐藏普通蓝白装与过低引路石，保留高物等好底子"},
    {"level": 3, "id": "strict", "name": "3 · 严格速刷", "en": "Strict", "desc": "T13–T15 效率刷图，屏蔽低价值碎片与普通金装，仅显高阶底材与主力通货"},
    {"level": 4, "id": "very_strict", "name": "4 · 极严打宝", "en": "Very-Strict", "desc": "满配速刷/高稀有度打宝，仅留高阶通货、T14+引路石、极品底子与暗金"},
    {"level": 5, "id": "uber_strict", "name": "5 · 终局极简", "en": "Uber-Strict", "desc": "高密度爆图专用，仅保留高价通货、T15+引路石、高价值暗金与顶级专属底材"},
]

# 职业/BD 专属底材推荐预设（对应图鉴 category 与主属性方向）
BUILD_BASE_ARCHETYPES: dict[str, dict[str, Any]] = {
    "ranger_bow": {"label": "锐眼 / 追猎者 · 弓箭手（弓 + 箭袋 + 闪避装）", "classes": ["游侠", "锐眼", "追猎者", "女猎手", "亚马逊"], "cats": ["弓类", "箭袋", "头盔", "护甲", "手套", "鞋子", "项链", "戒指"], "attr": "dex"},
    "duelist_sword": {"label": "万兵之主 / 断罪骁骑 · 近战刀剑盾（双手剑 + 单手剑 + 盾/护甲）", "classes": ["决斗者", "万兵之主", "断罪骁骑"], "cats": ["双手剑", "单手剑", "盾牌", "轻盾", "头盔", "护甲", "手套", "鞋子", "腰带"], "attr": "str_dex"},
    "shadow_trap": {"label": "潜伏者 / 暗影大师 · 匕首与陷阱（匕首 + 陷阱 + 闪避/护盾）", "classes": ["暗影", "潜伏者", "暗影大师"], "cats": ["匕首", "陷阱", "爪类", "弓类", "头盔", "护甲", "手套", "鞋子", "项链"], "attr": "dex_int"},
    "monk_qstaff": {"label": "夏乌拉追随者 / 武圣 · 武僧（细杖/弓 + 闪避护盾）", "classes": ["行者", "武僧", "夏乌拉追随者", "武圣", "祈求者"], "cats": ["节杖", "弓类", "箭袋", "头盔", "护甲", "手套", "鞋子", "戒指"], "attr": "dex_int"},
    "witch_caster": {"label": "巫妖 / 驱炎使 / 命源法师 / 风暴编织者 · 法系纯盾（法杖 + 法器 + 纯盾）", "classes": ["女巫", "魔法师", "巫妖", "驱炎使", "命源法师", "风暴编织者", "塑时术师"], "cats": ["法杖", "法器", "长杖", "权杖", "头盔", "护甲", "手套", "鞋子", "项链", "戒指"], "attr": "int"},
    "merc_xbow": {"label": "战术家 / 古灵使徒 · 战弩手（战弩 + 护甲闪避）", "classes": ["佣兵", "战术家", "古灵使徒斗士", "猎巫人"], "cats": ["战弩", "头盔", "护甲", "手套", "鞋子", "项链", "戒指"], "attr": "str_dex"},
    "warrior_slam": {"label": "泰坦 / 奇塔弗匠师 / 战争使者 · 重甲锤盾（双手锤 + 盾牌 + 护甲）", "classes": ["野蛮人", "战士", "泰坦", "奇塔弗匠师", "战争使者"], "cats": ["双手锤", "单手锤", "盾牌", "头盔", "护甲", "手套", "鞋子", "腰带"], "attr": "str"},
    "druid_shape": {"label": "神谕者 / 萨满 / 灵魂行者 · 变身与驯兽（护甲护盾 + 项链/法杖/长杖）", "classes": ["德鲁伊", "神谕者", "萨满", "灵魂行者"], "cats": ["长杖", "权杖", "法器", "头盔", "护甲", "手套", "鞋子", "项链", "戒指"], "attr": "str_int"},
}

# 国际服社区常用简称表（可用于汉化双语/简称增强）
COMMUNITY_SLANG_MAP: dict[str, str] = {
    "Mirror of Kalandra": "卡兰德的魔镜 [镜子]",
    "Divine Orb": "神圣石 [D]",
    "Exalted Orb": "崇高石 [E]",
    "Chaos Orb": "混沌石 [C]",
    "Orb of Alchemy": "点金石 [点金]",
    "Regal Orb": "富豪石 [富豪]",
    "Vaal Orb": "瓦尔宝珠 [瓦]",
    "Orb of Annulment": "剥离石 [剥离]",
    "Orb of Chance": "机会石 [机会]",
    "Gemcutter's Prism": "宝石匠的棱镜 [GCP]",
    "Glassblower's Bauble": "玻璃弹珠",
    "Artificer's Orb": "工匠石 [打孔]",
    "Lesser Jeweller's Orb": "低级工匠宝珠 [3孔]",
    "Greater Jeweller's Orb": "高级工匠宝珠 [4孔]",
    "Perfect Jeweller's Orb": "完美工匠宝珠 [5孔]",
    "Fracturing Orb": "破裂宝珠 [锁词]",
    "Hinekora's Lock": "希内库拉的发丝 [预言锁]",
    "Headhunter": "猎首 [HH]",
    "Mageblood": "法师之血 [法血/MB]",
    "Astramentis": "群星之戒/星芒",
    "Ingenuity": "独创腰带",
}

# 官方国际服交易站 & poe.ninja 常见界面/筛选短语中文化（补充到用户脚本）
UI_PHRASE_MAP: dict[str, str] = {
    "Trade": "交易市集",
    "Search Listed Items": "搜索挂单装备",
    "Bulk Item Exchange": "批量通货兑换",
    "Type Filters": "物品类别筛选",
    "Weapon Filters": "武器数值筛选",
    "Armour Filters": "护甲防御筛选",
    "Socket Filters": "插槽筛选",
    "Requirements": "需求筛选",
    "Waystone Filters": "引路石筛选",
    "Miscellaneous": "其他属性",
    "Stat Filters": "词缀条件筛选",
    "Add Stat Filter": "添加词缀条件",
    "Add Stat Group": "添加词缀分组",
    "Weighted Sum": "加权求和",
    "Count": "至少命中条数",
    "Not": "排除（不包含）",
    "Item Category": "装备分类",
    "Item Rarity": "稀有度",
    "Item Level": "物品等级 (物等)",
    "Quality": "品质",
    "Corrupted": "已腐化",
    "Mirrored": "已复制",
    "Unidentified": "未鉴定",
    "Fractured Item": "已破裂词缀",
    "Physical DPS": "物理秒伤 (pDPS)",
    "Elemental DPS": "元素秒伤 (eDPS)",
    "Total DPS": "总秒伤 (DPS)",
    "Attacks per Second": "每秒攻击次数",
    "Critical Hit Chance": "暴击率",
    "Armour": "护甲",
    "Evasion": "闪避值",
    "Energy Shield": "能量护盾",
    "Block": "格挡率",
    "Spirit": "精魂",
    "Direct Whisper": "直接密语购买",
    "Whisper": "密语",
    "Exact Price": "一口价",
    "Asking Price": "标价",
    "Online Only": "仅看在线",
    "Instant Buyout": "一口价直购",
    "Passive Tree": "天赋树",
    "Ascendancy": "升华职业",
    "Main Skills": "核心技能",
    "Keystones": "核心大天赋",
    "Items": "装备配装",
    "Jewels": "珠宝",
    "Flasks": "药剂",
    "Charms": "咒符",
    "Level": "等级",
    "Life": "生命",
    "Deflection": "偏转",
    "Characters": "角色数",
}

# 异界石高危避坑 & 高收益 & 淘金正则规则库（同时支持国服简体 & 国际服英文短匹配，保证 <= 250 字符！）
REGEX_PRESETS: dict[str, list[dict[str, Any]]] = {
    "waystone_avoid": [
        {"id": "no_regen", "label": "无法回复生命/魔力/护盾", "desc": "血法/万蓝/续航流致命", "en": "cannot reg", "cn": "无法回复", "danger": "high"},
        {"id": "less_recovery", "label": "生命/护盾恢复率大幅降低", "desc": "回盾/秒回流重伤", "en": "less recovery", "cn": "恢复率", "danger": "high"},
        {"id": "minus_max_res", "label": "玩家最大元素抗性降低", "desc": "极易被元素技能秒杀", "en": "maximum player res", "cn": "最大元素抗性", "danger": "high"},
        {"id": "ele_pen", "label": "怪物伤害穿透元素抗性", "desc": "高压 Boss / 攻坚极危", "en": "penetrates", "cn": "穿透", "danger": "high"},
        {"id": "ele_weakness", "label": "玩家受元素要害诅咒", "desc": "抗性溢出不足时危险", "en": "elemental weakness", "cn": "元素要害", "danger": "mid"},
        {"id": "temp_chains", "label": "玩家受时空锁链诅咒", "desc": "移速攻速变慢影响手感", "en": "temporal chains", "cn": "时空锁链", "danger": "mid"},
        {"id": "crit_extra", "label": "怪物暴击率与暴击伤害加成", "desc": "无免暴时极易暴毙", "en": "critical hit", "cn": "暴击", "danger": "high"},
        {"id": "extra_chaos", "label": "怪物获得额外混沌伤害", "desc": "低混抗/非 CI 极危", "en": "extra chaos", "cn": "额外混沌", "danger": "high"},
        {"id": "burn_ground", "label": "燃烧地面", "desc": "持续烧血打断回盾", "en": "burning ground", "cn": "燃烧地面", "danger": "mid"},
        {"id": "chill_ground", "label": "冰缓地面", "desc": "大幅减速拖慢刷图", "en": "chilled ground", "cn": "冰缓地面", "danger": "mid"},
        {"id": "shock_ground", "label": "感电地面", "desc": "承受额外伤害易猝死", "en": "shocked ground", "cn": "感电地面", "danger": "mid"},
        {"id": "less_armour", "label": "玩家护甲值降低", "desc": "战士/护甲流克星", "en": "less armour", "cn": "护甲降低", "danger": "mid"},
        {"id": "less_block", "label": "玩家格挡几率降低", "desc": "盾墙/格挡流克星", "en": "less block", "cn": "格挡", "danger": "mid"},
        {"id": "less_cdr", "label": "玩家冷却回复速度降低", "desc": "触发流/冷却流克星", "en": "cooldown recovery", "cn": "冷却回复", "danger": "mid"},
        {"id": "ailment_avoid", "label": "怪物元素异常门槛大幅提高", "desc": "冰弓/感电/点燃流难触发", "en": "ailment threshold", "cn": "异常门槛", "danger": "mid"},
        {"id": "monster_proj", "label": "怪物发射额外投射物", "desc": "弹幕叠加容易瞬间融化", "en": "additional proj", "cn": "额外投射物", "danger": "high"},
    ],
    "waystone_want": [
        {"id": "high_rarity", "label": "物品稀有度 ≥ 80%（双位数高打宝）", "desc": "筛高稀有度打宝引路石", "en": "rarity: \\+([89]\\d|\\d{3})%", "cn": "稀有度.*([89]\\d|\\d{3})%"},
        {"id": "high_waystone", "label": "引路石掉落几率 ≥ 200%", "desc": "续图/刷高阶图必备", "en": "waystone.*\\+[2-9]\\d\\d%", "cn": "引路石.*[2-9]\\d\\d%"},
        {"id": "pack_size", "label": "怪物群规模加成", "desc": "增加全图怪物密度", "en": "pack size", "cn": "怪物群"},
        {"id": "rare_monsters", "label": "更多稀有怪物", "desc": "猎首/打宝收益最高", "en": "rare monsters", "cn": "稀有怪物"},
        {"id": "delirium", "label": "已涂抹惊悸迷雾", "desc": "快速筛出涂油图", "en": "delirious", "cn": "惊悸"},
    ],
    "vendor_gear": [
        {"id": "ms_boots", "label": "高移速鞋子 (25% / 30% / 35%)", "desc": "开荒与商人淘移速鞋", "en": "(25|30|35)%.*movement", "cn": "(25|30|35)%.*移动速度"},
        {"id": "plus_skill", "label": "所有技能等级 +1/+2/+3/+4/+5", "desc": "武器/项链/法器极品前缀", "en": "\\+[1-5] to level of all", "cn": "所有.*技能等级 \\+[1-5]"},
        {"id": "spirit_mod", "label": "带精魂词缀（胸甲/项链/权杖）", "desc": "召唤/光环/双捷核心词缀", "en": "\\+\\d+ to spirit", "cn": "\\+\\d+ 精魂"},
        {"id": "sockets_salvage", "label": "带孔装备（拆工匠石碎片）", "desc": "商人快速扫带孔白蓝装", "en": "sockets", "cn": "插槽"},
        {"id": "quality_salvage", "label": "高品质装备（拆磨刀石/护甲片）", "desc": "商人快速扫品质装", "en": "quality: \\+", "cn": "品质:"},
        {"id": "rarity_gear", "label": "物品稀有度词缀（打宝装）", "desc": "头/戒/手/鞋打宝筛选", "en": "rarity of items found", "cn": "物品稀有度"},
    ],
}

# poe2_production_Config.ini 推荐预设模板
INI_PRESETS: dict[str, dict[str, Any]] = {
    "fps_turbo": {
        "name": "团战极速稳帧（推荐中低配 / 刷裂隙迷雾）",
        "desc": "开启 DX12 + 动态剔除 + 动态分辨率 60FPS + 降阴影光照 + 关闭环境音防音频线程掉帧",
        "values": {
            "renderer_type": "DirectX12",
            "dynamic_culling": "true",
            "dynamic_resolution_fps": "60",
            "use_dynamic_resolution": "true",
            "shadows_type": "hardware_3_samples",
            "global_illumination_detail": "0",
            "water_detail": "0",
            "antialias_mode": "0",
            "texture_filtering": "1",
            "vsync": "false",
            "frame_cap_enabled": "true",
            "frame_cap": "144",
            "background_frame_cap_enabled": "true",
            "background_frame_cap": "30",
            "sound_channel_count": "low",
            "ambient_sound_volume2": "0",
            "reverb_enabled2": "false",
            "networking_type": "lockstep",
            "screen_shake_v2": "false",
            "show_corpse_targeting": "false",
        },
    },
    "balanced": {
        "name": "均衡清晰（主流独显日常推荐）",
        "desc": "DX12 + 适中阴影与纹理过滤 + 关闭屏幕震动 + 中等音效通道",
        "values": {
            "renderer_type": "DirectX12",
            "dynamic_culling": "true",
            "dynamic_resolution_fps": "60",
            "use_dynamic_resolution": "true",
            "shadows_type": "hardware_7_samples",
            "global_illumination_detail": "1",
            "water_detail": "1",
            "antialias_mode": "1",
            "texture_filtering": "4",
            "vsync": "false",
            "frame_cap_enabled": "true",
            "frame_cap": "165",
            "background_frame_cap_enabled": "true",
            "background_frame_cap": "30",
            "sound_channel_count": "medium",
            "ambient_sound_volume2": "35",
            "reverb_enabled2": "false",
            "networking_type": "lockstep",
            "screen_shake_v2": "false",
            "show_corpse_targeting": "true",
        },
    },
    "laptop_cool": {
        "name": "笔记本降温省电（防过热降频卡顿）",
        "desc": "锁定前台 75FPS / 后台 20FPS + 动态分辨率 55FPS + 精简光影与音频",
        "values": {
            "renderer_type": "Vulkan",
            "dynamic_culling": "true",
            "dynamic_resolution_fps": "55",
            "use_dynamic_resolution": "true",
            "shadows_type": "hardware_3_samples",
            "global_illumination_detail": "0",
            "water_detail": "0",
            "antialias_mode": "0",
            "texture_filtering": "1",
            "vsync": "false",
            "frame_cap_enabled": "true",
            "frame_cap": "75",
            "background_frame_cap_enabled": "true",
            "background_frame_cap": "20",
            "sound_channel_count": "low",
            "ambient_sound_volume2": "0",
            "reverb_enabled2": "false",
            "networking_type": "auto",
            "screen_shake_v2": "false",
            "show_corpse_targeting": "false",
        },
    },
    "stream_hq": {
        "name": "高画质录屏 / 直播展示",
        "desc": "保留高阴影与全局光照，稳定 120FPS 锁帧并关闭震屏",
        "values": {
            "renderer_type": "DirectX12",
            "dynamic_culling": "false",
            "dynamic_resolution_fps": "60",
            "use_dynamic_resolution": "false",
            "shadows_type": "hardware_13_samples",
            "global_illumination_detail": "2",
            "water_detail": "1",
            "antialias_mode": "2",
            "texture_filtering": "8",
            "vsync": "false",
            "frame_cap_enabled": "true",
            "frame_cap": "120",
            "background_frame_cap_enabled": "true",
            "background_frame_cap": "30",
            "sound_channel_count": "high",
            "ambient_sound_volume2": "50",
            "reverb_enabled2": "true",
            "networking_type": "lockstep",
            "screen_shake_v2": "false",
            "show_corpse_targeting": "true",
        },
    },
}

INI_KEY_SECTION: dict[str, str] = {
    "renderer_type": "DISPLAY",
    "dynamic_culling": "DISPLAY",
    "dynamic_resolution_fps": "DISPLAY",
    "use_dynamic_resolution": "DISPLAY",
    "shadows_type": "DISPLAY",
    "global_illumination_detail": "DISPLAY",
    "water_detail": "DISPLAY",
    "antialias_mode": "DISPLAY",
    "texture_filtering": "DISPLAY",
    "vsync": "DISPLAY",
    "frame_cap_enabled": "DISPLAY",
    "frame_cap": "DISPLAY",
    "background_frame_cap_enabled": "DISPLAY",
    "background_frame_cap": "DISPLAY",
    "sound_channel_count": "SOUND",
    "ambient_sound_volume2": "SOUND",
    "reverb_enabled2": "SOUND",
    "networking_type": "NETWORKING",
    "screen_shake_v2": "UI",
    "show_corpse_targeting": "UI",
}


def _quote_list(names: list[str]) -> str:
    seen: list[str] = []
    for n in names:
        s = str(n or "").strip().replace('"', "")
        if s and s not in seen:
            seen.append(s)
    return " ".join(f'"{x}"' for x in seen)


def _cls_name(en_name: str, lang: str) -> str:
    if lang == "cn_zh":
        return POE2_CLASS_EN_TO_CN.get(en_name, en_name)
    return en_name


def _item_name(item: dict[str, Any], lang: str) -> str:
    if lang == "cn_zh":
        return (item.get("name_cn") or item.get("name") or item.get("name_en") or "").strip()
    return (item.get("name_en") or item.get("name") or "").strip()


def _base_attr_bucket(base: dict[str, Any]) -> str:
    stats = base.get("stats") or {}
    has_ar = any("护甲" in k for k in stats)
    has_ev = any("闪避" in k for k in stats)
    has_es = any("护盾" in k for k in stats)
    parts = []
    if has_ar:
        parts.append("str")
    if has_ev:
        parts.append("dex")
    if has_es:
        parts.append("int")
    return "_".join(parts) if parts else "any"


def resolve_build_bases(atlas, archetype_id: str = "", class_name: str = "", custom_bases: list[str] | None = None, lang: str = "global_en") -> list[dict[str, str]]:
    """根据职业/升华或用户手工选择的底材，返回高阶 1.0 做装底材列表（含中英文名与分类）。"""
    picked_arch = BUILD_BASE_ARCHETYPES.get(archetype_id)
    if not picked_arch and class_name:
        for aid, spec in BUILD_BASE_ARCHETYPES.items():
            if any(c in class_name for c in spec["classes"]):
                picked_arch = spec
                break

    results: list[dict[str, str]] = []
    seen_en: set[str] = set()

    # 1) 用户手工点选的底材优先纳入
    custom_set = {s.strip() for s in (custom_bases or []) if str(s or "").strip()}
    if custom_set:
        for b in atlas.bases:
            n_cn = (b.get("name") or "").strip()
            n_en = (b.get("name_en") or "").strip()
            if n_cn in custom_set or n_en in custom_set or b.get("slug") in custom_set:
                if n_en and n_en not in seen_en:
                    seen_en.add(n_en)
                    results.append({
                        "name_cn": n_cn or n_en,
                        "name_en": n_en,
                        "category": b.get("category", ""),
                        "req_level": int(b.get("req_level") or 0),
                    })

    # 2) 按职业流派自动筛选每个部位等级最高的 3 个 1.0 终局底材
    if picked_arch:
        target_cats = picked_arch["cats"]
        attr_pref = picked_arch["attr"]
        by_cat: dict[str, list[dict[str, Any]]] = {}
        for b in atlas.bases:
            cat = b.get("category") or ""
            if cat not in target_cats or not b.get("name_en"):
                continue
            # 护甲防具按主属性匹配（武器/首饰全收）
            if cat in ("头盔", "护甲", "手套", "鞋子"):
                bucket = _base_attr_bucket(b)
                if attr_pref == "dex" and bucket not in ("dex", "dex_int", "str_dex"):
                    continue
                if attr_pref == "int" and bucket not in ("int", "dex_int", "str_int"):
                    continue
                if attr_pref == "str" and bucket not in ("str", "str_dex", "str_int"):
                    continue
                if attr_pref == "dex_int" and bucket not in ("dex", "int", "dex_int"):
                    continue
                if attr_pref == "str_dex" and bucket not in ("str", "dex", "str_dex"):
                    continue
                if attr_pref == "str_int" and bucket not in ("str", "int", "str_int"):
                    continue
            by_cat.setdefault(cat, []).append(b)
        for cat in target_cats:
            cands = sorted(by_cat.get(cat, []), key=lambda x: (int(x.get("req_level") or 0), x.get("name_en", "")), reverse=True)
            for b in cands[:3]:
                n_en = (b.get("name_en") or "").strip()
                if n_en and n_en not in seen_en:
                    seen_en.add(n_en)
                    results.append({
                        "name_cn": (b.get("name") or n_en).strip(),
                        "name_en": n_en,
                        "category": cat,
                        "req_level": int(b.get("req_level") or 0),
                    })
    return results


def get_workshop_catalog(atlas, ninja_snap: dict[str, Any] | None = None) -> dict[str, Any]:
    """返回实用工坊前端所需的全量元数据、预设、实时市价分档预览和精选 1.0 底材池。"""
    snap = ninja_snap or {}
    items = snap.get("items") or []
    rates = snap.get("rates") or {"divine_to_exalted": 150.0, "divine_to_chaos": 5.0}

    # 按当前市价把经济物品归入 T0 / T1 / T2 / T3 统计（排除带等级括号的未雕刻宝石，宝石由专门规则按 ItemLevel 处理）
    t0, t1, t2, t3 = [], [], [], []
    for it in items:
        en_nm = (it.get("name_en") or "").strip()
        if not en_nm or it.get("category") == "未雕刻宝石" or "(" in en_nm or "（" in (it.get("name_cn") or ""):
            continue
        div_v = float(it.get("divine") or 0.0)
        ex_v = float(it.get("exalted") or 0.0)
        row = {
            "name_en": en_nm,
            "name_cn": it.get("name_cn", ""),
            "category": it.get("category", ""),
            "divine": round(div_v, 4),
            "exalted": round(ex_v, 2),
        }
        if div_v >= 0.95 or en_nm in ("Mirror of Kalandra", "Divine Orb", "Hinekora's Lock", "Perfect Jeweller's Orb"):
            t0.append(row)
        elif div_v >= 0.15 or en_nm in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
            t1.append(row)
        elif ex_v >= 2.0 or en_nm in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
            t2.append(row)
        else:
            t3.append(row)

    # 精选每个底材类别的顶级 1.0 底材供前端点选搜索
    bases_compact = []
    for b in atlas.bases:
        if not b.get("name_en"):
            continue
        bases_compact.append({
            "name_cn": b.get("name", ""),
            "name_en": b.get("name_en", ""),
            "category": b.get("category", ""),
            "req_level": int(b.get("req_level") or 0),
            "attr": _base_attr_bucket(b),
        })
    bases_compact.sort(key=lambda x: (x["category"], -x["req_level"], x["name_en"]))

    # 精选展示词典样本（让用户在汉化台直接浏览和覆盖）
    glossary_sample = []
    for en, slang in COMMUNITY_SLANG_MAP.items():
        cn_clean = re.sub(r"\s*\[.*?\]$", "", slang).strip()
        glossary_sample.append({"en": en, "cn": cn_clean, "slang": slang, "group": "核心通货与热门暗金"})
    for sk in atlas.skills[:20]:
        if sk.get("english_name") and sk.get("name"):
            glossary_sample.append({"en": sk["english_name"], "cn": sk["name"], "slang": sk["name"], "group": "热门技能宝石"})

    return {
        "ok": True,
        "league": snap.get("league", "Conquerors of Wraeclast"),
        "league_cn": snap.get("league_cn", "1.0 瓦尔克拉斯征服者"),
        "market_updated_at": snap.get("updated_at_iso", ""),
        "rates": rates,
        "market_tiers": {
            "t0_count": len(t0),
            "t1_count": len(t1),
            "t2_count": len(t2),
            "t3_count": len(t3),
            "t0_top": sorted(t0, key=lambda x: -x["divine"])[:16],
            "t1_top": sorted(t1, key=lambda x: -x["divine"])[:20],
            "t2_top": sorted(t2, key=lambda x: -x["exalted"])[:16],
        },
        "strictness_presets": STRICTNESS_PRESETS,
        "themes": {k: {"name": v["name"], "desc": v["desc"], "palette": {pk: pv for pk, pv in v.items() if isinstance(pv, dict)}} for k, v in FILTER_THEMES.items()},
        "build_archetypes": {k: {"label": v["label"], "cats": v["cats"], "attr": v["attr"]} for k, v in BUILD_BASE_ARCHETYPES.items()},
        "bases_count": len(bases_compact),
        "bases": bases_compact,
        "atlas_stats": {
            "bases": len(atlas.bases),
            "uniques": len(atlas.uniques),
            "skills": len(atlas.skills),
            "mods": len(atlas.mods),
            "market_items": len(items),
        },
        "glossary_sample": glossary_sample,
        "regex_presets": REGEX_PRESETS,
        "ini_presets": INI_PRESETS,
        "open_source_refs": [
            {"name": "NeverSink-Filter-for-PoE2", "url": "https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2", "role": "PoE2 官方语法标准掉落过滤参考"},
            {"name": "aianlinb/LibGGPK3 (PoeChinese3 / VPatchGGPK3)", "url": "https://github.com/aianlinb/LibGGPK3", "role": "开源 Content.ggpk 与 Steam/Epic Bundles2 汉化/资源打包工具"},
            {"name": "Kvan7/Exiled-Exchange-2", "url": "https://github.com/Kvan7/Exiled-Exchange-2", "role": "开源 PoE2 游戏内 Ctrl+D 查价悬浮窗"},
            {"name": "MooHuiDev/poe-zh-trade-tools-pro", "url": "https://github.com/MooHuiDev/poe-zh-trade-tools-pro", "role": "开源官方市集浏览器汉化扩展参考"},
            {"name": "weixiao030/poe2_price", "url": "https://github.com/weixiao030/poe2_price", "role": "开源通货/暗金市价标注思路参考"},
        ],
    }


def _emit_style_lines(st: dict[str, Any], custom_sound: str = "", sound_volume: int = 260) -> list[str]:
    lines: list[str] = []
    if st.get("size"):
        lines.append(f"    SetFontSize {int(st['size'])}")
    if st.get("text"):
        lines.append(f"    SetTextColor {st['text']}")
    if st.get("border"):
        lines.append(f"    SetBorderColor {st['border']}")
    if st.get("bg"):
        lines.append(f"    SetBackgroundColor {st['bg']}")
    if st.get("beam"):
        lines.append(f"    PlayEffect {st['beam']}")
    if st.get("icon"):
        lines.append(f"    MinimapIcon {st['icon']}")
    if custom_sound:
        vol = max(0, min(300, int(sound_volume)))
        safe_fn = custom_sound.strip().replace('"', "")
        lines.append(f'    CustomAlertSound "{safe_fn}" {vol}')
    elif st.get("sound"):
        lines.append(f"    PlayAlertSound {st['sound']}")
    return lines


def _format_rule_block(action: str, comment: str, conditions: list[str], style: dict[str, Any], custom_sound: str = "", sound_volume: int = 260) -> str:
    out = [f"# {comment}"] if comment else []
    out.append(action)
    for c in conditions:
        out.append(f"    {c}")
    out.extend(_emit_style_lines(style, custom_sound=custom_sound, sound_volume=sound_volume))
    return "\n".join(out)


def build_loot_filter(atlas, ninja_snap: dict[str, Any] | None, cfg: dict[str, Any]) -> dict[str, Any]:
    """根据用户可视化配置生成完整可用的 PoE2 1.0 `.filter` 文本与预览卡片样本。"""
    strictness = max(0, min(5, int(cfg.get("strictness", 2))))
    lang = "cn_zh" if cfg.get("server_lang") == "cn_zh" else "global_en"
    theme_id = cfg.get("theme") if cfg.get("theme") in FILTER_THEMES else "sanctum_gold"
    theme = FILTER_THEMES[theme_id]
    use_live_market = bool(cfg.get("use_live_market", True))
    min_waystone_tier = max(1, min(16, int(cfg.get("min_waystone_tier", 1 if strictness <= 1 else (5 if strictness == 2 else (11 if strictness == 3 else 14))))))
    min_skill_gem_lvl = max(1, min(20, int(cfg.get("min_skill_gem_level", 1 if strictness <= 1 else (14 if strictness == 2 else (18 if strictness == 3 else 19))))))
    min_base_ilvl = max(1, min(86, int(cfg.get("min_base_ilvl", 78 if strictness <= 2 else 82))))
    min_gold = max(0, int(cfg.get("min_gold", 0 if strictness == 0 else (100 if strictness == 1 else (250 if strictness == 2 else (600 if strictness == 3 else 1200))))))
    show_salvage = bool(cfg.get("show_salvage", strictness <= 3))
    show_scrolls = bool(cfg.get("show_scrolls", strictness <= 1))
    show_rare_jewelry = bool(cfg.get("show_rare_jewelry", strictness <= 3))
    custom_sounds = cfg.get("custom_sounds") or {}
    sound_vol = max(0, min(300, int(cfg.get("sound_volume", 260))))
    style_overrides = cfg.get("style_overrides") or {}
    custom_rules = cfg.get("custom_rules") or []
    filter_name = (cfg.get("filter_name") or f"PoE2Lab_1.0_{STRICTNESS_PRESETS[strictness]['id']}_{'CN' if lang == 'cn_zh' else 'EN'}").strip()
    filter_name = re.sub(r'[\\/:*?"<>|]+', "_", filter_name)[:64]

    def st(key: str) -> dict[str, Any]:
        base_st = dict(theme[key])
        ov = style_overrides.get(key)
        if isinstance(ov, dict):
            for k in ("text", "bg", "border", "size", "beam", "icon", "sound"):
                if k in ov and ov[k] is not None:
                    base_st[k] = ov[k]
        return base_st

    snap = ninja_snap or {}
    market_items = snap.get("items") or []
    t0_names, t1_names, t2_names, t3_names = [], [], [], []
    if use_live_market and market_items:
        for it in market_items:
            en = (it.get("name_en") or "").strip()
            if not en or it.get("category") == "未雕刻宝石" or "(" in en or "（" in (it.get("name_cn") or ""):
                continue
            nm = _item_name(it, lang)
            if not nm:
                continue
            div_v = float(it.get("divine") or 0.0)
            ex_v = float(it.get("exalted") or 0.0)
            if div_v >= 0.95 or en in ("Mirror of Kalandra", "Divine Orb", "Hinekora's Lock", "Perfect Jeweller's Orb"):
                t0_names.append(nm)
            elif div_v >= 0.15 or en in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
                t1_names.append(nm)
            elif ex_v >= 2.0 or en in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
                t2_names.append(nm)
            else:
                t3_names.append(nm)
    else:
        defaults = [
            (["Mirror of Kalandra", "Divine Orb", "Perfect Jeweller's Orb", "Hinekora's Lock"],
             ["卡兰德的魔镜", "神圣石", "完美工匠宝珠", "希内库拉的发丝"], t0_names),
            (["Chaos Orb", "Orb of Annulment", "Orb of Chance", "Greater Jeweller's Orb", "Fracturing Orb"],
             ["混沌石", "剥离石", "机会石", "高级工匠宝珠", "破裂宝珠"], t1_names),
            (["Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"],
             ["崇高石", "点金石", "富豪石", "瓦尔宝珠", "宝石匠的棱镜", "工匠石", "低级工匠宝珠"], t2_names),
            (["Orb of Transmutation", "Orb of Augmentation", "Blacksmith's Whetstone", "Armourer's Scrap", "Glassblower's Bauble"],
             ["蜕变石", "增幅石", "磨刀石", "护甲片", "玻璃弹珠"], t3_names),
        ]
        for en_l, cn_l, dest in defaults:
            dest.extend(cn_l if lang == "cn_zh" else en_l)

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    blocks: list[str] = [
        "# ============================================================================",
        f"# PoE2 Lab · 流放实验室 1.0 专属掉落过滤器 — {filter_name}",
        f"# 生成时间: {now_iso} | 版本: PoE2 1.0 瓦尔克拉斯征服者",
        f"# 语言模式: {'国服简体中文 (CN)' if lang == 'cn_zh' else '国际服英文 (Global EN)'} | 严格度: {STRICTNESS_PRESETS[strictness]['name']} | 主题: {theme['name']}",
        f"# 实时市价分档: {'已开启 (' + str(len(market_items)) + ' 项 poe.ninja 实时物价)' if use_live_market else '静态默认分档'}",
        "# 安装路径: %USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\",
        "# 在线定制与更新: https://poe2lab.cc/",
        "# ============================================================================",
        "",
    ]

    # 0) 用户自定义置顶规则（或导入修改的规则）
    if custom_rules:
        blocks.append("# ======================== [0] 用户自定义规则（最高优先级） ========================")
        for idx, r in enumerate(custom_rules, 1):
            if r.get("enabled", True) is False:
                continue
            act = r.get("action") if r.get("action") in ("Show", "Hide", "Minimal") else "Show"
            conds = []
            for c in (r.get("conditions") or []):
                cs = str(c).strip()
                if cs:
                    conds.append(cs)
            r_style = r.get("style") or {}
            blocks.append(_format_rule_block(
                act,
                r.get("comment") or f"自定义规则 #{idx}",
                conds,
                r_style,
                custom_sound=r.get("custom_sound", ""),
                sound_volume=sound_vol,
            ))
            blocks.append("")

    # 1) 实时市价分档通货/预兆/符文/门票/血脉辅助
    blocks.append("# ======================== [1] 经济通货与实时市价分档 ========================")
    if t0_names:
        blocks.append(_format_rule_block(
            "Show", "T0 镜子 / 神圣 / 顶级高价值掉落 (>= 1 Divine)",
            [f"BaseType {_quote_list(t0_names)}"],
            st("t0"), custom_sound=custom_sounds.get("t0", ""), sound_volume=sound_vol,
        ))
        blocks.append("")
    if t1_names:
        blocks.append(_format_rule_block(
            "Show", "T1 高价值通货 / 顶级预兆 / 极品门票 (>= 0.15 Divine)",
            [f"BaseType {_quote_list(t1_names)}"],
            st("t1"), custom_sound=custom_sounds.get("t1", ""), sound_volume=sound_vol,
        ))
        blocks.append("")
    if t2_names:
        blocks.append(_format_rule_block(
            "Show", "T2 主力做装与常用通货 (>= 2E 或崇高/点金/富豪/瓦尔)",
            [f"BaseType {_quote_list(t2_names)}"],
            st("t2"), custom_sound=custom_sounds.get("t2", ""), sound_volume=sound_vol,
        ))
        blocks.append("")

    # 鉴定卷轴
    scroll_name = "知识卷轴" if lang == "cn_zh" else "Scroll of Wisdom"
    blocks.append(_format_rule_block(
        "Show" if show_scrolls else "Hide",
        "鉴定卷轴（开荒/常规显示，后期隐藏）",
        [f'BaseType "{scroll_name}"'],
        st("t3") if show_scrolls else {"size": 24},
    ))
    blocks.append("")

    if t3_names:
        hide_t3 = strictness >= 4
        blocks.append(_format_rule_block(
            "Hide" if hide_t3 else "Show",
            "T3 低阶消耗通货 / 碎片（极严以上自动隐藏）",
            [f"BaseType {_quote_list(t3_names[:90])}"],
            {"size": 24} if hide_t3 else st("t3"),
        ))
        blocks.append("")

    # 金币过滤
    gold_name = "金币" if lang == "cn_zh" else "Gold"
    if min_gold > 0:
        blocks.append(_format_rule_block(
            "Show", f"大额金币堆 (>= {min_gold})",
            [f'BaseType == "{gold_name}"', f"StackSize >= {min_gold}"],
            {"text": "242 206 132 255", "bg": "20 16 10 215", "border": "165 130 62 180", "size": 34},
        ))
        blocks.append(_format_rule_block(
            "Hide", f"小额金币 (< {min_gold}) 隐藏保持屏幕整洁",
            [f'BaseType == "{gold_name}"'],
            {"size": 24},
        ))
    else:
        blocks.append(_format_rule_block(
            "Show", "全部金币显示",
            [f'BaseType == "{gold_name}"'],
            {"text": "235 200 120 255", "bg": "18 14 10 205", "border": "135 105 50 160", "size": 32},
        ))
    blocks.append("")

    # 2) 暗金装备（传奇）
    blocks.append("# ======================== [2] 传奇暗金装备 ========================")
    chase_uniques_en = ["Heavy Belt", "Stellar Amulet", "Sapphire Ring", "Gold Ring", "Emerald Ring", "Ruby Ring", "Ornate Belt", "Utility Belt"]
    chase_uniques_cn = ["重革腰带", "恒星护身符", "蓝玉戒指", "金光戒指", "翠玉戒指", "红玉戒指", "华丽腰带", "实用腰带"]
    blocks.append(_format_rule_block(
        "Show", "高价值底子暗金（猎首/独创/星芒等热门传奇底子）",
        ["Rarity Unique", f"BaseType == {_quote_list(chase_uniques_cn if lang == 'cn_zh' else chase_uniques_en)}"],
        st("unique_hi"), custom_sound=custom_sounds.get("unique", ""), sound_volume=sound_vol,
    ))
    blocks.append("")
    blocks.append(_format_rule_block(
        "Show", "其他全部暗金传奇",
        ["Rarity Unique"],
        st("unique_std"),
    ))
    blocks.append("")

    # 3) 异界终局：引路石、碑牌、巅峰门票、试炼币
    blocks.append("# ======================== [3] 异界引路石 / 碑牌 / 终局门票 ========================")
    blocks.append(_format_rule_block(
        "Show", "T15–T16 高阶引路石（顶级红图）",
        [f'Class == "{_cls_name("Waystones", lang)}"', "WaystoneTier >= 15"],
        st("waystone_hi"), custom_sound=custom_sounds.get("waystone", ""), sound_volume=sound_vol,
    ))
    blocks.append("")
    blocks.append(_format_rule_block(
        "Show", f"目标阶位引路石 (T{min_waystone_tier}–T14)",
        [f'Class == "{_cls_name("Waystones", lang)}"', f"WaystoneTier >= {min_waystone_tier}"],
        st("waystone_mid"),
    ))
    blocks.append("")
    if min_waystone_tier > 1:
        blocks.append(_format_rule_block(
            "Hide", f"低于 T{min_waystone_tier} 的低阶引路石",
            [f'Class == "{_cls_name("Waystones", lang)}"', f"WaystoneTier < {min_waystone_tier}"],
            {"size": 24},
        ))
        blocks.append("")
    endgame_classes = [_cls_name(c, lang) for c in ("Tablets", "Pinnacle Keys", "Map Fragments", "Trial Coins", "Expedition Logbooks", "Relics")]
    blocks.append(_format_rule_block(
        "Show", "先驱碑牌 / 巅峰钥匙 / 试炼币 / 探险日志 / 圣物",
        [f"Class == {_quote_list(endgame_classes)}"],
        st("waystone_hi"),
    ))
    blocks.append("")

    # 4) 技能宝石与精魂宝石
    blocks.append("# ======================== [4] 未雕刻技能 / 精魂 / 辅助宝石 ========================")
    gem_classes = [_cls_name(c, lang) for c in ("Skill Gems", "Support Gems", "Spirit Gems", "Uncut Skill Gems", "Uncut Support Gems", "Uncut Spirit Gems")]
    blocks.append(_format_rule_block(
        "Show", "满级 20 级极品技能/精魂宝石",
        [f"Class == {_quote_list(gem_classes)}", "ItemLevel >= 20"],
        st("t0"), custom_sound=custom_sounds.get("t0", ""), sound_volume=sound_vol,
    ))
    blocks.append("")
    blocks.append(_format_rule_block(
        "Show", f"目标等级以上宝石 (>= Lv.{min_skill_gem_lvl})",
        [f"Class == {_quote_list(gem_classes)}", f"ItemLevel >= {min_skill_gem_lvl}"],
        st("gem"),
    ))
    blocks.append("")
    if min_skill_gem_lvl > 1:
        blocks.append(_format_rule_block(
            "Hide", f"低于 Lv.{min_skill_gem_lvl} 的低级宝石",
            [f"Class == {_quote_list(gem_classes)}", f"ItemLevel < {min_skill_gem_lvl}"],
            {"size": 24},
        ))
        blocks.append("")

    # 5) 珠宝与专属 BD 做装底材高亮
    blocks.append("# ======================== [5] 珠宝 & 本 BD 专属高物等做装底材 ========================")
    blocks.append(_format_rule_block(
        "Show", "全部珠宝（高价值词缀 / 腐化潜力）",
        [f'Class == "{_cls_name("Jewels", lang)}"'],
        st("gem"),
    ))
    blocks.append("")

    build_bases = resolve_build_bases(
        atlas,
        archetype_id=str(cfg.get("build_archetype") or ""),
        class_name=str(cfg.get("workbench_class") or ""),
        custom_bases=cfg.get("highlight_bases") or [],
        lang=lang,
    )
    if build_bases:
        base_names = [b["name_cn"] if lang == "cn_zh" else b["name_en"] for b in build_bases]
        blocks.append(_format_rule_block(
            "Show",
            f"当前 BD / 手工勾选专属做装底材（共 {len(base_names)} 种，物等 >= {min_base_ilvl}）",
            ["Rarity <= Rare", f"ItemLevel >= {min_base_ilvl}", f"BaseType {_quote_list(base_names)}"],
            st("build_base"), custom_sound=custom_sounds.get("build_base", ""), sound_volume=sound_vol,
        ))
        blocks.append("")

    # 6) 拆解材料装（带孔 / 高品质）与稀有首饰
    blocks.append("# ======================== [6] 拆解材料装 & 稀有装备 ========================")
    if show_salvage:
        blocks.append(_format_rule_block(
            "Show", "带插槽装备（拆解获取工匠石碎片）",
            ["Sockets >= 1", "Rarity <= Rare"],
            st("salvage"),
        ))
        blocks.append("")
        blocks.append(_format_rule_block(
            "Show", "带品质装备 >= 10%（拆解获取磨刀石/护甲片/秘法蚀刻师）",
            ["Quality >= 10", "Rarity <= Rare"],
            st("salvage"),
        ))
        blocks.append("")

    if show_rare_jewelry:
        jew_classes = [_cls_name(c, lang) for c in ("Amulets", "Rings", "Belts")]
        blocks.append(_format_rule_block(
            "Show", "稀有首饰（项链 / 戒指 / 腰带）",
            ["Rarity Rare", f"Class == {_quote_list(jew_classes)}"],
            st("rare_hi"),
        ))
        blocks.append("")

    # 高阶普通通货兜底（确保新赛季新增通货/预兆/符文绝不被误隐藏！）
    fallback_curr_classes = [_cls_name(c, lang) for c in ("Stackable Currency", "Currency", "Omen", "Socketable")]
    blocks.append(_format_rule_block(
        "Show", "其余未列出的通货 / 预兆 / 符文 / 灵魂核心（安全兜底防漏新通货）",
        [f"Class == {_quote_list(fallback_curr_classes)}"],
        st("t2"),
    ))
    blocks.append("")

    # 7) 兜底隐藏低价值蓝白/普通黄装
    blocks.append("# ======================== [7] 装备兜底显示 / 屏蔽 ========================")
    if strictness <= 1:
        blocks.append(_format_rule_block("Show", "开荒/常规模式保留所有稀有装备", ["Rarity Rare"], st("rare_hi")))
        blocks.append("")
        if strictness == 0:
            blocks.append(_format_rule_block("Show", "开荒模式保留魔法装备", ["Rarity Magic"], {"text": "140 175 255 255", "bg": "14 18 28 210", "size": 30}))
        else:
            blocks.append(_format_rule_block("Hide", "常规模式隐藏普通白/蓝装（按 Alt 随时查看）", ["Rarity <= Magic", "AreaLevel >= 65"], {"size": 24}))
    else:
        blocks.append(_format_rule_block("Hide", "进阶及以上隐藏未命中的低阶稀有/蓝/白装（高价值与专属底材已由上方规则保留）", ["Rarity <= Rare", "AreaLevel >= 65"], {"size": 24}))
    blocks.append("")

    filter_text = "\n".join(blocks)

    # 构造地面掉落实时可视化预览样本
    preview_drops = [
        {"tier": "t0", "label": "神圣石" if lang == "cn_zh" else "Divine Orb", "sub": "T0 镜子/神圣级 · 大光柱+星标", "style": st("t0"), "visible": True},
        {"tier": "t1", "label": "混沌石" if lang == "cn_zh" else "Chaos Orb", "sub": "T1 高价通货 · 菱形标", "style": st("t1"), "visible": True},
        {"tier": "t2", "label": "崇高石" if lang == "cn_zh" else "Exalted Orb", "sub": "T2 主力做装通货", "style": st("t2"), "visible": True},
        {"tier": "unique_hi", "label": "重革腰带 (暗金)" if lang == "cn_zh" else "Heavy Belt (Unique)", "sub": "热门传奇底子", "style": st("unique_hi"), "visible": True},
        {"tier": "waystone_hi", "label": "引路石 (T15)" if lang == "cn_zh" else "Waystone (Tier 15)", "sub": "终局高阶红图", "style": st("waystone_hi"), "visible": True},
        {"tier": "gem", "label": f"未雕刻技能宝石 (Lv.{min_skill_gem_lvl})" if lang == "cn_zh" else f"Uncut Skill Gem (Lv.{min_skill_gem_lvl})", "sub": "目标等级宝石", "style": st("gem"), "visible": True},
        {"tier": "build_base", "label": (build_bases[0]["name_cn"] if lang == "cn_zh" else build_bases[0]["name_en"]) if build_bases else ("双弦弓" if lang == "cn_zh" else "Dualstring Bow"), "sub": f"BD 专属底材 (物等 {min_base_ilvl}+)", "style": st("build_base"), "visible": bool(build_bases)},
        {"tier": "t3", "label": "增幅石" if lang == "cn_zh" else "Orb of Augmentation", "sub": "T3 低阶通货" + ("（当前严格度已隐藏）" if strictness >= 4 else ""), "style": st("t3"), "visible": strictness < 4},
    ]

    return {
        "ok": True,
        "filename": f"{filter_name}.filter",
        "filter_text": filter_text,
        "line_count": filter_text.count("\n") + 1,
        "build_bases": build_bases,
        "market_summary": {
            "t0": len(t0_names), "t1": len(t1_names), "t2": len(t2_names), "t3": len(t3_names),
        },
        "preview_drops": preview_drops,
    }


def parse_loot_filter(raw_text: str) -> dict[str, Any]:
    """解析玩家上传/粘贴的已有 .filter 文件，提取结构化规则供网页可视化编辑与重导出。"""
    lines = (raw_text or "").replace("\r\n", "\n").split("\n")
    rules: list[dict[str, Any]] = []
    pending_comments: list[str] = []
    current: dict[str, Any] | None = None

    STYLE_KEYS = {
        "SetTextColor": "text",
        "SetBackgroundColor": "bg",
        "SetBorderColor": "border",
        "SetFontSize": "size",
        "PlayEffect": "beam",
        "MinimapIcon": "icon",
        "PlayAlertSound": "sound",
        "PlayAlertSoundPositional": "sound",
    }

    def flush():
        nonlocal current
        if current is not None:
            rules.append(current)
            current = None

    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if s.startswith("#"):
            c_txt = s.lstrip("#").strip()
            if c_txt and not set(c_txt) <= {"=", "-", "*"} and "====" not in c_txt:
                if current is None:
                    pending_comments.append(c_txt)
            continue
        # Strip inline comment
        code = s.split("#", 1)[0].strip()
        if not code:
            continue
        head = code.split()[0]
        if head in ("Show", "Hide", "Minimal"):
            flush()
            current = {
                "id": f"imp_{len(rules) + 1}",
                "enabled": True,
                "action": head,
                "comment": pending_comments[-1] if pending_comments else f"导入规则 #{len(rules) + 1}",
                "conditions": [],
                "style": {},
                "custom_sound": "",
            }
            pending_comments = []
            continue
        if current is None:
            continue
        rest = code[len(head):].strip()
        if head in STYLE_KEYS:
            key = STYLE_KEYS[head]
            current["style"][key] = int(rest) if key == "size" and rest.isdigit() else rest
        elif head in ("CustomAlertSound", "CustomAlertSoundOptional"):
            m = re.match(r'"([^"]+)"', rest)
            current["custom_sound"] = m.group(1) if m else rest.split()[0].strip('"')
        else:
            current["conditions"].append(code)

    flush()
    return {
        "ok": True,
        "rule_count": len(rules),
        "rules": rules[:160],
        "truncated": len(rules) > 160,
    }


def package_filter_zip(filename: str, filter_text: str, lang: str = "global_en") -> bytes:
    """打包 `.filter` + Windows 一键安装 `.bat` + 图文说明。"""
    safe_fn = filename if filename.endswith(".filter") else f"{filename}.filter"
    bat = f"""@echo off
chcp 65001 >nul
echo ============================================================
echo   PoE2 Lab · 流放实验室 1.0 掉落过滤器一键安装脚本
echo   目标文件: {safe_fn}
echo ============================================================
set "DST=%USERPROFILE%\\Documents\\My Games\\Path of Exile 2"
if not exist "%DST%" mkdir "%DST%"
copy /Y "%~dp0{safe_fn}" "%DST%\\{safe_fn}" >nul
if %ERRORLEVEL%==0 (
  echo [成功] 已复制到: %DST%\\{safe_fn}
  echo.
  echo 下一步: 打开游戏 -> ESC -> 选项 -> 游戏 -> 物品过滤器 -> 选择 {safe_fn} 并点刷新！
) else (
  echo [失败] 请手动将 {safe_fn} 复制到 %DST%
)
echo.
pause
"""
    readme = f"""流放实验室 · PoE2 1.0 掉落过滤器安装说明
============================================
文件名: {safe_fn}
适用服区: {'国服简体中文' if lang == 'cn_zh' else '国际服英文'}

【方式一：一键安装（推荐）】
1. 解压本压缩包到任意文件夹；
2. 双击运行「一键安装过滤器.bat」即可自动复制到 PoE2 过滤器目录；
3. 进入游戏按 ESC -> 选项 -> 游戏 -> 物品过滤器下拉框选中本文件 -> 点击刷新即可生效。

【方式二：手动安装】
将 {safe_fn} 复制到:
C:\\Users\\<你的Windows用户名>\\Documents\\My Games\\Path of Exile 2\\

【常见问题】
- 国际服请使用英文版导出；国服简体客户端请使用国服中文版导出，避免 BaseType 语言不匹配。
- 在线修改与同步最新 1.0 实时市价分档：https://poe2lab.cc/
"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(safe_fn, filter_text.encode("utf-8"))
        zf.writestr("一键安装过滤器.bat", bat.encode("utf-8"))
        zf.writestr("安装说明.txt", readme.encode("utf-8"))
    return buf.getvalue()


def build_localization_pack(atlas, ninja_snap: dict[str, Any] | None, cfg: dict[str, Any]) -> dict[str, Any]:
    """根据用户自定义配置构造国际服汉化词典、油猴脚本(.user.js)及客户端补丁包数据。"""
    mode = cfg.get("mode") if cfg.get("mode") in ("zh_cn", "bilingual", "zh_cn_slang") else "bilingual"
    scopes = set(cfg.get("scopes") or ["currency", "uniques", "skills", "bases", "ui"])
    custom_overrides = cfg.get("custom_overrides") or {}
    font_name = (cfg.get("font_name") or "HarmonyOS Sans SC / 思源黑体").strip()

    def fmt_pair(en: str, cn: str) -> str:
        if mode == "zh_cn_slang" and en in COMMUNITY_SLANG_MAP:
            return COMMUNITY_SLANG_MAP[en]
        if mode == "bilingual":
            return f"{cn} ({en})" if cn != en else cn
        return cn

    glossary: dict[str, str] = {}
    if "ui" in scopes:
        for en, cn in UI_PHRASE_MAP.items():
            glossary[en] = cn
    if "currency" in scopes:
        for it in (ninja_snap or {}).get("items") or []:
            en, cn = (it.get("name_en") or "").strip(), (it.get("name_cn") or "").strip()
            if en and cn:
                glossary[en] = fmt_pair(en, cn)
        for en, slang in COMMUNITY_SLANG_MAP.items():
            cn_clean = re.sub(r"\s*\[.*?\]$", "", slang).strip()
            glossary.setdefault(en, fmt_pair(en, cn_clean))
    if "skills" in scopes:
        for sk in atlas.skills:
            en, cn = (sk.get("english_name") or "").strip(), (sk.get("name") or "").strip()
            if en and cn:
                glossary[en] = fmt_pair(en, cn)
    if "bases" in scopes:
        for b in atlas.bases:
            en, cn = (b.get("name_en") or "").strip(), (b.get("name") or "").strip()
            if en and cn:
                glossary[en] = fmt_pair(en, cn)
    if "uniques" in scopes:
        for u in atlas.uniques:
            slug = (u.get("slug") or "").strip()
            cn = (u.get("name") or "").strip()
            if slug and cn:
                en_guess = slug.replace("_", " ")
                glossary[en_guess] = fmt_pair(en_guess, cn)

    # 应用用户手工自定义覆盖词条（最高优先级）
    applied_custom = 0
    for k, v in custom_overrides.items():
        ks, vs = str(k or "").strip(), str(v or "").strip()
        if ks and vs:
            glossary[ks] = vs
            applied_custom += 1

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    dict_json = json.dumps(glossary, ensure_ascii=False)

    userscript = f"""// ==UserScript==
// @name         PoE2 Lab · 流放实验室 自定义国际服网页汉化（市集 + poe.ninja）
// @namespace    https://poe2lab.cc/
// @version      1.0.{datetime.now(timezone.utc).strftime('%Y%m%d')}
// @description  零封号风险：将 PoE2 官方交易市集与 poe.ninja 网页实时替换为你的自定义中文化/双语术语库（按 Alt+T 一键开关对照）。
// @author       PoE2 Lab (https://poe2lab.cc/)
// @match        https://www.pathofexile.com/trade2*
// @match        https://pathofexile.com/trade2*
// @match        https://poe.ninja/poe2*
// @grant        none
// @run-at       document-idle
// ==/UserScript==

(function() {{
  'use strict';
  const MODE = {json.dumps(mode)};
  const DICT = {dict_json};
  const KEYS = Object.keys(DICT).sort((a, b) => b.length - a.length);
  const LOWER_MAP = Object.create(null);
  for (const k of KEYS) LOWER_MAP[k.toLowerCase()] = DICT[k];

  let enabled = true;
  const ORIGINALS = new WeakMap();

  function translateText(text) {{
    const trimmed = text.trim();
    if (!trimmed || trimmed.length > 160) return text;
    const exact = LOWER_MAP[trimmed.toLowerCase()];
    if (exact) return text.replace(trimmed, exact);
    return text;
  }}

  function walk(root) {{
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {{
      acceptNode(node) {{
        const p = node.parentElement;
        if (!p || /^(SCRIPT|STYLE|TEXTAREA|INPUT|CODE|PRE)$/.test(p.tagName)) return NodeFilter.FILTER_REJECT;
        return node.nodeValue && node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      }}
    }});
    let n;
    while ((n = walker.nextNode())) {{
      if (enabled) {{
        if (!ORIGINALS.has(n)) ORIGINALS.set(n, n.nodeValue);
        const nextVal = translateText(ORIGINALS.get(n));
        if (nextVal !== n.nodeValue) n.nodeValue = nextVal;
      }} else if (ORIGINALS.has(n)) {{
        const orig = ORIGINALS.get(n);
        if (orig !== n.nodeValue) n.nodeValue = orig;
      }}
    }}
  }}

  let timer = null;
  const schedule = () => {{
    clearTimeout(timer);
    timer = setTimeout(() => walk(document.body), 160);
  }};

  const obs = new MutationObserver(schedule);
  obs.observe(document.documentElement, {{ childList: true, subtree: true }});
  walk(document.body);

  // Alt+T 一键切换中/英文原版对照
  window.addEventListener('keydown', (e) => {{
    if (e.altKey && e.key.toLowerCase() === 't') {{
      enabled = !enabled;
      walk(document.body);
      const toast = document.createElement('div');
      toast.textContent = enabled ? 'PoE2 Lab 汉化：已开启 (' + MODE + ')' : 'PoE2 Lab 汉化：已临时恢复英文原版';
      Object.assign(toast.style, {{
        position: 'fixed', right: '18px', bottom: '18px', zIndex: 999999,
        padding: '8px 14px', borderRadius: '8px', background: '#141117', color: '#F2CE84',
        border: '1px solid #D8A85A', fontSize: '13px', boxShadow: '0 8px 24px rgba(0,0,0,0.6)'
      }});
      document.body.appendChild(toast);
      setTimeout(() => toast.remove(), 1800);
    }}
  }});
}})();
"""

    preview_pairs = [
        {"en": en, "mapped": glossary.get(en, en)}
        for en in ["Mirror of Kalandra", "Divine Orb", "Exalted Orb", "Chaos Orb", "Ice Shot", "Cyclone", "Dualstring Bow", "Stat Filters", "Direct Whisper"]
        if en in glossary
    ]
    # 也把用户自定义词条展示在预览顶部
    for k, v in list(custom_overrides.items())[:8]:
        ks, vs = str(k or "").strip(), str(v or "").strip()
        if ks and vs:
            preview_pairs.insert(0, {"en": ks, "mapped": vs, "custom": True})

    return {
        "ok": True,
        "mode": mode,
        "entry_count": len(glossary),
        "custom_count": applied_custom,
        "font_name": font_name,
        "generated_at": now_iso,
        "glossary": glossary,
        "userscript": userscript,
        "preview_pairs": preview_pairs,
    }


def package_localization_client_zip(pack: dict[str, Any]) -> bytes:
    """导出配合开源 LibGGPK3 / PoeChinese3 / VPatchGGPK3 使用的客户端汉化自定义补丁包 ZIP。"""
    manifest = {
        "generator": "PoE2 Lab · 流放实验室 (https://poe2lab.cc/)",
        "generated_at": pack["generated_at"],
        "mode": pack["mode"],
        "entry_count": pack["entry_count"],
        "custom_override_count": pack["custom_count"],
        "recommended_font": pack["font_name"],
        "upstream_open_source_tool": "https://github.com/aianlinb/LibGGPK3/releases",
        "disclaimer": "修改客户端资源文件在理论层面可能涉及 GGG 服务条款 (ToS) 灰区；每次游戏版本更新后可能需重新应用。请务必先备份原文件。",
    }
    tsv_lines = ["# English\tCustom_Chinese"] + [f"{k}\t{v}" for k, v in pack["glossary"].items()]
    readme = f"""流放实验室 · 国际服自定义汉化补丁资源包（配合开源 LibGGPK3 / PoeChinese3）
================================================================================
生成时间: {pack['generated_at']}
词库条数: {pack['entry_count']} 条（含你的自定义覆盖 {pack['custom_count']} 条）
显示模式: {pack['mode']} | 推荐中文字体: {pack['font_name']}

【零风险方案（先看这里）】
如果你只想看懂国际服官方交易站 (pathofexile.com/trade2) 和 poe.ninja：
直接安装本包里的 `poe2lab_trade_i18n.user.js` 到 Chrome/Edge 油猴插件（Tampermonkey）即可，
完全不修改任何游戏客户端文件，100% 零封号风险，且支持按 Alt+T 随时切换中英对照！

【游戏客户端本体汉化步骤（配合开源 LibGGPK3 / PoeChinese3）】
1. 前往官方开源仓库下载最新版 PoeChinese3 / VPatchGGPK3（注意核对版本号）：
   https://github.com/aianlinb/LibGGPK3/releases
2. 完全关闭游戏与杀毒误报拦截，建议先备份 Steam/独立客户端索引文件；
3. 客户端区分：
   - 独立版 (Standalone): 将游戏目录下的 `Content.ggpk` 拖入 `PoeChinese3_win-x64.exe`
   - Steam / Epic 版: 将游戏目录 `Bundles2\\_.index.bin` 拖入 `PoeChinese3_win-x64.exe`
4. 启动游戏，在登录界面右上角选择映射语言国旗即可显示中文；
5. 本包附带的 `custom_glossary.json` 与 `custom_glossary.tsv` 保留了你在网页中定制的双语/简称词库，
   可供 VPatchGGPK3 或个人社区文本覆写脚本直接读取合并，也可直接导入查价插件 / PoB2 对照。

【合规与安全提示】
- 本站仅提供公开中英词库与标准配置文件，不打包闭源二进制可执行文件，严格遵守开源协议。
- 修改本地客户端 Bundles2/GGPK 在 GGG ToS 上属于社区灰区，请自行评估并做好备份；大版本更新后需重打。
"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("patch_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("custom_glossary.json", json.dumps(pack["glossary"], ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("custom_glossary.tsv", "\n".join(tsv_lines).encode("utf-8"))
        zf.writestr("poe2lab_trade_i18n.user.js", pack["userscript"].encode("utf-8"))
        zf.writestr("README_安装与风险说明.txt", readme.encode("utf-8"))
    return buf.getvalue()


def build_regex_string(cfg: dict[str, Any]) -> dict[str, Any]:
    """生成严格校验 <= 250 字符的 PoE2 游戏内搜索框正则（支持国服简体 & 国际服英文）。"""
    lang = "cn" if cfg.get("server_lang") == "cn_zh" else "en"
    avoid_ids = set(cfg.get("avoid_ids") or [])
    want_ids = set(cfg.get("want_ids") or [])
    gear_ids = set(cfg.get("gear_ids") or [])
    custom_avoid = [s.strip() for s in str(cfg.get("custom_avoid") or "").splitlines() if s.strip()]
    custom_want = [s.strip() for s in str(cfg.get("custom_want") or "").splitlines() if s.strip()]

    avoid_tokens: list[str] = []
    for item in REGEX_PRESETS["waystone_avoid"]:
        if item["id"] in avoid_ids:
            avoid_tokens.append(item[lang])
    avoid_tokens.extend(custom_avoid)

    want_tokens: list[str] = []
    for item in REGEX_PRESETS["waystone_want"]:
        if item["id"] in want_ids:
            want_tokens.append(item[lang])
    for item in REGEX_PRESETS["vendor_gear"]:
        if item["id"] in gear_ids:
            want_tokens.append(item[lang])
    want_tokens.extend(custom_want)

    parts: list[str] = []
    if avoid_tokens:
        joined = "|".join(dict.fromkeys(avoid_tokens))
        parts.append(f'"!{joined}"')
    if want_tokens:
        joined_w = "|".join(dict.fromkeys(want_tokens))
        parts.append(f'"{joined_w}"')

    regex_str = " ".join(parts)
    char_len = len(regex_str)
    return {
        "ok": True,
        "regex": regex_str,
        "length": char_len,
        "max_length": 250,
        "within_limit": char_len <= 250,
        "avoid_count": len(avoid_tokens),
        "want_count": len(want_tokens),
    }


def build_ini_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """生成 poe2_production_Config.ini 性能优化配置片段及自动备份+合并写入 .bat 脚本。"""
    preset_id = cfg.get("preset") if cfg.get("preset") in INI_PRESETS else "fps_turbo"
    values = dict(INI_PRESETS[preset_id]["values"])
    overrides = cfg.get("values") or {}
    for k, v in overrides.items():
        if k in INI_KEY_SECTION and v is not None:
            values[k] = str(v).strip()

    realm = "cn" if cfg.get("realm") == "cn" else "global"
    by_section: dict[str, list[tuple[str, str]]] = {}
    for k, v in values.items():
        sec = INI_KEY_SECTION.get(k, "DISPLAY")
        by_section.setdefault(sec, []).append((k, v))

    lines = [
        "; ============================================================",
        f"; PoE2 Lab · 流放实验室 性能优化配置 ({INI_PRESETS[preset_id]['name']})",
        f"; 适用服区: {'国服 / WeGame' if realm == 'cn' else '国际服 (Steam / 独立客户端)'}",
        "; ============================================================",
    ]
    for sec in ("DISPLAY", "SOUND", "NETWORKING", "UI"):
        kvs = by_section.get(sec) or []
        if not kvs:
            continue
        lines.append(f"[{sec}]")
        for k, v in kvs:
            lines.append(f"{k}={v}")
        lines.append("")
    ini_text = "\n".join(lines)

    # PowerShell 安全合并脚本（先备份 .bak，再按节精准替换/写入，不破坏玩家原有键位与账号配置！）
    ps_pairs = "; ".join(f"@('{INI_KEY_SECTION[k]}','{k}','{v}')" for k, v in values.items())
    apply_bat = f"""@echo off
chcp 65001 >nul
echo ============================================================
echo   PoE2 Lab · poe2_production_Config.ini 安全优化脚本
echo   （自动备份原配置为 .bak，绝不覆盖按键绑定与画质外的私人项）
echo ============================================================
set "CFG=%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini"
if not exist "%CFG%" (
  echo [提示] 未在默认目录找到 poe2_production_Config.ini：
  echo        %CFG%
  echo 请先运行一次游戏生成配置文件，或手动对照同目录下的 poe2_config_patch.ini 修改。
  pause
  exit /b 1
)
copy /Y "%CFG%" "%CFG%.poe2lab.bak" >nul
echo [1/2] 已自动备份原配置至: %CFG%.poe2lab.bak
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p = $env:CFG; $lines = [System.Collections.Generic.List[string]](Get-Content -LiteralPath $p -Encoding UTF8); " ^
  "$updates = @({ps_pairs}); " ^
  "foreach ($u in $updates) {{ " ^
  "  $sec='['+$u[0]+']'; $k=$u[1]; $v=$u[2]; $inSec=$false; $done=$false; $secIdx=-1; " ^
  "  for ($i=0; $i -lt $lines.Count; $i++) {{ " ^
  "    $t = $lines[$i].Trim(); " ^
  "    if ($t -match '^\\[.+\\]$') {{ $inSec = ($t -eq $sec); if ($inSec) {{ $secIdx = $i }} ; continue }} " ^
  "    if ($inSec -and $t -match ('^' + [regex]::Escape($k) + '\\s*=')) {{ $lines[$i] = $k + '=' + $v; $done=$true; break }} " ^
  "  }} " ^
  "  if (-not $done) {{ if ($secIdx -ge 0) {{ $lines.Insert($secIdx + 1, $k + '=' + $v) }} else {{ $lines.Add($sec); $lines.Add($k + '=' + $v) }} }} " ^
  "}} " ^
  "Set-Content -LiteralPath $p -Value $lines -Encoding UTF8"
echo [2/2] 已完成配置合并！如需还原请双击「一键还原原配置.bat」。
pause
"""
    restore_bat = """@echo off
chcp 65001 >nul
set "CFG=%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini"
if exist "%CFG%.poe2lab.bak" (
  copy /Y "%CFG%.poe2lab.bak" "%CFG%" >nul
  echo [成功] 已恢复备份配置！
) else (
  echo [提示] 未找到备份文件 %CFG%.poe2lab.bak
)
pause
"""
    return {
        "ok": True,
        "preset": preset_id,
        "ini_text": ini_text,
        "apply_bat": apply_bat,
        "restore_bat": restore_bat,
        "values": values,
    }


def package_ini_zip(ini_res: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("poe2_config_patch.ini", ini_res["ini_text"].encode("utf-8"))
        zf.writestr("安全合并写入配置.bat", ini_res["apply_bat"].encode("utf-8"))
        zf.writestr("一键还原原配置.bat", ini_res["restore_bat"].encode("utf-8"))
    return buf.getvalue()


def build_utility_patch_bundle(atlas, ninja_snap: dict[str, Any] | None, cfg: dict[str, Any]) -> dict[str, Any]:
    """构造国服/国际服视觉文本功能补丁包（致命词缀染红 + 通货实时市价标注 + 字体配置），配合开源 VPatchGGPK3。"""
    realm = "cn" if cfg.get("realm") == "cn" else "global"
    enable_danger_red = bool(cfg.get("enable_danger_red", True))
    enable_price_tags = bool(cfg.get("enable_price_tags", True))
    price_unit = "divine" if cfg.get("price_unit") == "divine" else "exalted"
    min_price_ex = float(cfg.get("min_price_ex", 5.0))
    danger_prefix = (cfg.get("danger_prefix") or "【致命】").strip()
    danger_color = (cfg.get("danger_color") or "#FF4D5A").strip()
    price_color = (cfg.get("price_color") or "#F2CE84").strip()
    font_choice = (cfg.get("font_choice") or "HarmonyOS Sans SC").strip()
    avoid_ids = set(cfg.get("avoid_ids") or [x["id"] for x in REGEX_PRESETS["waystone_avoid"] if x.get("danger") == "high"])

    danger_rules = []
    if enable_danger_red:
        for item in REGEX_PRESETS["waystone_avoid"]:
            if item["id"] in avoid_ids:
                danger_rules.append({
                    "id": item["id"],
                    "match_cn": item["cn"],
                    "match_en": item["en"],
                    "label": item["label"],
                    "styled_preview": f"<corrupted>{{{danger_prefix}{item['label']}}}",
                    "hex_color": danger_color,
                })

    price_tags = []
    if enable_price_tags:
        for it in (ninja_snap or {}).get("items") or []:
            ex_v = float(it.get("exalted") or 0.0)
            div_v = float(it.get("divine") or 0.0)
            if ex_v < min_price_ex:
                continue
            tag = f"{div_v:.2f}D" if (price_unit == "divine" or div_v >= 1.0) else f"{round(ex_v)}E"
            base_nm = (it.get("name_cn") if realm == "cn" else it.get("name_en")) or it.get("name_en") or ""
            price_tags.append({
                "name_en": it.get("name_en", ""),
                "name_cn": it.get("name_cn", ""),
                "category": it.get("category", ""),
                "price_label": tag,
                "annotated": f"{base_nm} [≈{tag}]",
                "exalted": round(ex_v, 2),
                "divine": round(div_v, 4),
            })
        price_tags.sort(key=lambda x: -x["exalted"])

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return {
        "ok": True,
        "realm": realm,
        "generated_at": now_iso,
        "danger_count": len(danger_rules),
        "price_tag_count": len(price_tags),
        "danger_rules": danger_rules,
        "price_tags": price_tags[:180],
        "font_choice": font_choice,
        "danger_color": danger_color,
        "price_color": price_color,
    }


def package_utility_patch_zip(bundle: dict[str, Any], ini_res: dict[str, Any] | None = None, regex_res: dict[str, Any] | None = None) -> bytes:
    """将文本高亮 + 市价标注 + 可选 INI 优化与正则打包为标准 ZIP。"""
    readme = f"""流放实验室 · 国服 / 国际服功能补丁定制包
====================================================================
生成时间: {bundle['generated_at']}
目标服区: {'国服简体 (CN)' if bundle['realm'] == 'cn' else '国际服 (Global)'}
包含内容:
1. danger_mod_highlights.json — {bundle['danger_count']} 条高危异界石词缀染红与警告标签配置
2. live_price_annotations.json — {bundle['price_tag_count']} 项 poe.ninja 实时市价标注数据
3. font_and_theme.json — 字体替换与高亮配色参数 ({bundle['font_choice']})
4. poe2_config_patch.ini & 安全合并写入配置.bat — 零风险帧率/画质/音效配置（含一键还原脚本）
5. waystone_regex.txt — 异界石避坑与淘金游戏内搜索框正则（零风险，直接复制粘贴）

【使用与安全合规说明】
- 本包中的 INI 帧率优化与搜索框正则均为 100% 游戏官方原生功能，绝对零封号风险。
- 文本高亮/市价标注/字体替换数据需配合开源工具（如 https://github.com/aianlinb/LibGGPK3 的 VPatchGGPK3）
  写入客户端文本资源；修改客户端文件存在 GGG/腾讯服务条款灰区，且每次版本大更后会被覆盖，请务必先备份。
- 本站严守合规底线，绝不提供内存修改、开图去雾、视距拉远或自动脚本等任何违规功能。
"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("danger_mod_highlights.json", json.dumps(bundle["danger_rules"], ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("live_price_annotations.json", json.dumps(bundle["price_tags"], ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("font_and_theme.json", json.dumps({
            "realm": bundle["realm"],
            "font_choice": bundle["font_choice"],
            "danger_color": bundle["danger_color"],
            "price_color": bundle["price_color"],
        }, ensure_ascii=False, indent=2).encode("utf-8"))
        if ini_res:
            zf.writestr("poe2_config_patch.ini", ini_res["ini_text"].encode("utf-8"))
            zf.writestr("安全合并写入配置.bat", ini_res["apply_bat"].encode("utf-8"))
            zf.writestr("一键还原原配置.bat", ini_res["restore_bat"].encode("utf-8"))
        if regex_res and regex_res.get("regex"):
            zf.writestr("waystone_regex.txt", f"# 复制下方整行粘贴到 PoE2 游戏内搜索框 ({regex_res['length']}/250 字符)\n{regex_res['regex']}\n".encode("utf-8"))
        zf.writestr("README_使用与合规说明.txt", readme.encode("utf-8"))
    return buf.getvalue()
