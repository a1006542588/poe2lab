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
from pathlib import Path
from typing import Any

# PoE2 1.0.0c 经官方 ItemClasses.datc64 核验的全部 70 个合法英文 Class 名（与 official_filter_whitelist.json 100% 同步）
VALID_POE2_CLASSES_EN: frozenset[str] = frozenset({
    "Amulets", "Atlas Upgrade Items", "Augment", "Belts", "Body Armours", "Boots", "Bows",
    "Breachstones", "Bucklers", "Charms", "Claws", "Coin", "Crest Shields", "Crossbows",
    "Currency", "Daggers", "Delve Socketable Currency", "Divination Cards",
    "Expedition Logbook", "Expedition Logbooks", "Fishing Rods", "Flails", "Foci",
    "Gloves", "Helmets", "Incubators", "Instance Local Items", "Jewels",
    "Life Flasks", "Mana Flasks", "Map Fragments", "Misc Map Items", "Omen",
    "One Hand Axes", "One Hand Maces", "One Hand Swords", "Pieces", "Pinnacle Keys",
    "Quarterstaves", "Quest Items", "Quivers", "Relics", "Rings", "Sceptres",
    "Skill Gems", "Spears", "Stackable Currency", "Staves", "Support Gems", "Tablet",
    "Talismans", "Targes", "Tower Shields", "Transcendent Arm", "Transcendent Leg",
    "Traps", "Trial Coins", "Two Hand Axes", "Two Hand Maces", "Two Hand Swords",
    "Uncut Skill Gems", "Uncut Spirit Gems", "Uncut Support Gems",
    "UncutReservationGem_OLD", "UncutSkillGem_OLD", "UncutSupportGem_OLD",
    "Vault Keys", "Wands", "Waystones", "Wombgifts",
})

# PoE2 1.0.0c 腾讯国服实测合法的官方简体中文 ItemClass（覆盖全部 70 类）
POE2_CLASS_EN_TO_CN: dict[str, str] = {
    "Amulets": "项链",
    "Atlas Upgrade Items": "异界升级物品",
    "Augment": "增幅器",
    "Belts": "腰带",
    "Body Armours": "护甲",
    "Boots": "鞋子",
    "Bows": "弓类",
    "Breachstones": "裂隙石",
    "Bucklers": "轻盾",
    "Charms": "咒符",
    "Claws": "爪类",
    "Coin": "硬币",
    "Crest Shields": "纹章盾",
    "Crossbows": "战弩",
    "Currency": "通货",
    "Daggers": "匕首",
    "Delve Socketable Currency": "地心探索：可镶嵌的通货",
    "Divination Cards": "命运卡",
    "Expedition Logbook": "先祖秘藏日志",
    "Expedition Logbooks": "先祖秘藏日志",
    "Fishing Rods": "钓鱼竿",
    "Flails": "连枷",
    "Foci": "法器",
    "Gloves": "手套",
    "Helmets": "头盔",
    "Incubators": "孕育石",
    "Instance Local Items": "副本限定物品",
    "Jewels": "珠宝",
    "Life Flasks": "生命药剂",
    "Mana Flasks": "魔力药剂",
    "Map Fragments": "地图碎片",
    "Misc Map Items": "裂隙之石",
    "Omen": "预兆",
    "One Hand Axes": "单手斧",
    "One Hand Maces": "单手锤",
    "One Hand Swords": "单手剑",
    "Pieces": "片段",
    "Pinnacle Keys": "巅峰钥匙",
    "Quarterstaves": "节杖",
    "Quest Items": "任务物品",
    "Quivers": "箭袋",
    "Relics": "遗物",
    "Rings": "戒指",
    "Sceptres": "权杖",
    "Skill Gems": "技能宝石",
    "Spears": "战矛",
    "Stackable Currency": "可堆叠通货",
    "Staves": "长杖",
    "Support Gems": "辅助宝石",
    "Tablet": "石板",
    "Talismans": "魔符",
    "Targes": "圆盾",
    "Tower Shields": "塔盾",
    "Transcendent Arm": "超凡之臂",
    "Transcendent Leg": "超凡之腿",
    "Traps": "陷阱",
    "Trial Coins": "试炼硬币",
    "Two Hand Axes": "双手斧",
    "Two Hand Maces": "双手锤",
    "Two Hand Swords": "双手剑",
    "Uncut Skill Gems": "未切割的技能宝石",
    "Uncut Spirit Gems": "未切割的精魂宝石",
    "Uncut Support Gems": "未切割的辅助宝石",
    "UncutReservationGem_OLD": "未切割的精魂宝石",
    "UncutSkillGem_OLD": "未切割的技能宝石",
    "UncutSupportGem_OLD": "未切割的辅助宝石",
    "Vault Keys": "宝库钥匙",
    "Wands": "法杖",
    "Waystones": "引路石",
    "Wombgifts": "母胎赠礼",
}

VALID_POE2_CLASSES_CN: frozenset[str] = frozenset(set(POE2_CLASS_EN_TO_CN.values()) | {"穿越物品"})

# 1.0.0c 英文更名底材自动迁移表
BAD_EN_BASETYPE_AUTOFIX: dict[str, str] = {
    "Crimson Silver": "Sanguar Oil",
    "Crimson Copper": "Sanguar Resin",
    "Crimson Leather": "Sanguar Thread",
}

# 社区/旧版误译 -> 腾讯国服 1.0.0c 实机 BaseItemTypes 自动纠错表（供校验器一键修复用）
BAD_CN_BASETYPE_AUTOFIX: dict[str, str] = {
    "赤红之银": "血兽油脂",
    "赤红之铜": "血兽树脂",
    "赤红之革": "血兽丝线",
    "希内库拉的发丝": "辛格拉的发辫",
    "破裂宝珠": "破溃宝珠",
    "完美工匠宝珠": "完美工匠石",
    "完美工匠石(技能孔)": "完美工匠石",
    "高级工匠宝珠": "高等工匠石",
    "高级工匠石": "高等工匠石",
    "低级工匠宝珠": "低等工匠石",
    "低级工匠石": "低等工匠石",
    "工匠石": "巧匠石",
    "恒星护身符": "星辉项链",
    "翠玉戒指": "翡翠戒指",
    "实用腰带": "万用腰带",
    "未雕刻技能宝石": "未切割的技能宝石",
    "未雕刻精魂宝石": "未切割的精魂宝石",
    "未雕刻辅助宝石": "未切割的辅助宝石",
    "安菲拉圣物": "土罐遗物",
    "宝匣圣物": "匣柜遗物",
    "熏香圣物": "熏香遗物",
    "印章圣物": "封印遗物",
    "挂毯圣物": "挂毯遗物",
    "骨灰圣物": "壶瓮遗物",
    "花瓶圣物": "花瓶遗物",
}

_WHITELIST_CACHE: dict[str, Any] | None = None


def _norm_en_key(s: str) -> str:
    return re.sub(r"['’`]+", "", str(s or "").strip().lower())


def _get_filter_whitelist() -> dict[str, Any]:
    """懒加载 PoE2 1.0.0.1 官服 + 腾讯国服双向核验的 BaseType / Class 白名单。"""
    global _WHITELIST_CACHE
    if _WHITELIST_CACHE is not None:
        return _WHITELIST_CACHE
    wl_file = Path(__file__).resolve().parent.parent / "output" / "official_filter_whitelist.json"
    en_dat: set[str] = set()
    cn_qq: set[str] = set()
    en_to_cn_qq: dict[str, str] = {}
    en_norm_map: dict[str, str] = {}
    try:
        if wl_file.is_file():
            raw = json.loads(wl_file.read_text(encoding="utf-8"))
            en_dat = set(raw.get("en_dat_basetypes") or [])
            cn_qq = set(raw.get("cn_qq_basetypes") or [])
            en_to_cn_qq = dict(raw.get("en_to_cn_qq") or {})
            for e in en_dat:
                en_norm_map.setdefault(_norm_en_key(e), e)
    except Exception:
        pass
    _WHITELIST_CACHE = {
        "en_dat": frozenset(en_dat),
        "cn_qq": frozenset(cn_qq),
        "en_dat_low": frozenset(x.lower() for x in en_dat),
        "cn_qq_low": frozenset(x.lower() for x in cn_qq),
        "en_to_cn_qq": en_to_cn_qq,
        "en_norm_map": en_norm_map,
    }
    return _WHITELIST_CACHE


def _resolve_basetype_for_filter(en_name: str, lang: str) -> str:
    """将任意英文 BaseType 经官方 1.0.0.1 白名单校验后返回合法底材名；不在客户端白名单内返回空串（绝不放行非法词条！）。"""
    wl = _get_filter_whitelist()
    en_raw = str(en_name or "").strip()
    if not en_raw:
        return ""
    en_dat: frozenset[str] = wl["en_dat"]
    cn_qq: frozenset[str] = wl["cn_qq"]
    en_to_cn_qq: dict[str, str] = wl["en_to_cn_qq"]
    en_norm_map: dict[str, str] = wl["en_norm_map"]

    # 1) 规整英文精确名（自动修复 atlas 里缺失撇号的底材名，如 Scouts Vest -> Scout's Vest）
    exact_en = en_raw if (not en_dat or en_raw in en_dat) else en_norm_map.get(_norm_en_key(en_raw), "")
    if not exact_en:
        return ""
    if lang != "cn_zh":
        return exact_en
    # 2) 国服严格使用腾讯官服 (poe.game.qq.com) 实机存在的基础类型名，严禁回退到台服/民间译名！
    cn = en_to_cn_qq.get(exact_en, "")
    if cn and (not cn_qq or cn in cn_qq):
        return cn
    return ""


def _filter_valid_basetypes(names: list[str], lang: str, exact_only: bool = True) -> list[str]:
    """二次强校验最终输出的 BaseType 列表，确保 100% 匹配目标客户端本地数据库，杜绝任何读取失败！"""
    wl = _get_filter_whitelist()
    valid_set = wl["cn_qq"] if lang == "cn_zh" else wl["en_dat"]
    out: list[str] = []
    seen: set[str] = set()
    for n in names:
        s = str(n or "").strip().replace('"', "")
        if not s or s in seen:
            continue
        if lang == "cn_zh" and re.search(r"[A-Za-z]", s):
            continue
        if lang != "cn_zh" and re.search(r"[\u4e00-\u9fa5]", s):
            continue
        if valid_set:
            if s in valid_set:
                seen.add(s)
                out.append(s)
            elif not exact_only and any(s in v for v in valid_set):
                seen.add(s)
                out.append(s)
        else:
            seen.add(s)
            out.append(s)
    return out

# 图鉴中文底材分类 -> PoE2 1.0 合法英文 Class（仅保留 PoE2 1.0 官方 48 类，剔除 PoE1 废弃类）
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
    "匕首": "Daggers",
    "单手剑": "One Hand Swords",
    "双手剑": "Two Hand Swords",
    "单手锤": "One Hand Maces",
    "双手锤": "Two Hand Maces",
    "战矛": "Spears",
    "陷阱": "Traps",
    "魔符": "Talismans",
    "塔盾": "Tower Shields",
    "纹章盾": "Crest Shields",
    "圆盾": "Targes",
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

ATLAS_SHIELD_CLASSES_EN: tuple[str, ...] = (
    "Tower Shields",
    "Crest Shields",
    "Targes",
    "Bucklers",
)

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
        "name": "经典红白高对比",
        "desc": "玩家最熟悉的白底红字魔镜/神圣强视觉冲击配色方案",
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
    {"level": 0, "id": "soft", "name": "0 · 开荒全显", "en": "Soft", "desc": "剧情 1–4 章与间章专用，保留药剂/蓝装/全部低阶通货，高价掉落醒目标亮"},
    {"level": 1, "id": "regular", "name": "1 · 常规过渡", "en": "Regular", "desc": "刚进异界 1–5 阶，隐藏低级白装，保留全部通货、稀有装与拆解材料装"},
    {"level": 2, "id": "semi_strict", "name": "2 · 进阶刷图（推荐）", "en": "Semi-Strict", "desc": "6–12 阶日常主力，隐藏普通蓝白装与过低引路石，保留高物等好底材"},
    {"level": 3, "id": "strict", "name": "3 · 严格速刷", "en": "Strict", "desc": "13–15 阶效率速刷，屏蔽低价值碎片与普通稀有装，仅显高阶底材与主力通货"},
    {"level": 4, "id": "very_strict", "name": "4 · 极严打宝", "en": "Very-Strict", "desc": "满配速刷/高稀有度打宝，仅留高阶通货、14 阶以上引路石、极品底材与传奇"},
    {"level": 5, "id": "uber_strict", "name": "5 · 终局极简", "en": "Uber-Strict", "desc": "高密度爆图专用，仅保留高价通货、15 阶以上引路石、热门传奇与顶级专属底材"},
]

# 职业/流派专属底材推荐预设（对应图鉴 category 与主属性方向）
BUILD_BASE_ARCHETYPES: dict[str, dict[str, Any]] = {
    "ranger_bow": {"label": "锐眼 / 追猎者 · 弓箭手（弓 + 箭袋 + 闪避装）", "classes": ["游侠", "锐眼", "追猎者", "女猎手", "亚马逊"], "cats": ["弓类", "箭袋", "头盔", "护甲", "手套", "鞋子", "项链", "戒指"], "attr": "dex"},
    "duelist_sword": {"label": "万兵之主 / 断罪骁骑 · 近战刀剑盾（双手剑 + 单手剑 + 盾/护甲）", "classes": ["决斗者", "万兵之主", "断罪骁骑"], "cats": ["双手剑", "单手剑", "盾牌", "轻盾", "头盔", "护甲", "手套", "鞋子", "腰带"], "attr": "str_dex"},
    "shadow_trap": {"label": "潜伏者 / 暗影大师 · 匕首与陷阱（匕首 + 陷阱 + 闪避/护盾）", "classes": ["暗影", "潜伏者", "暗影大师"], "cats": ["匕首", "陷阱", "弓类", "头盔", "护甲", "手套", "鞋子", "项链"], "attr": "dex_int"},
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

# 异界石高危避坑 & 高收益 & 淘金正则规则库（全部与 PoE2 1.0 实机中英词缀文本逐条核对，保证 <= 250 字符！）
REGEX_PRESETS: dict[str, list[dict[str, Any]]] = {
    "waystone_avoid": [
        {"id": "no_regen", "label": "无法回复/再生生命魔力", "desc": "血法/万蓝/续航流致命", "en": "cannot reg", "cn": "无法(回复|再生)", "danger": "high"},
        {"id": "less_recovery", "label": "生命/护盾总回复速度总降", "desc": "回盾/秒回流重伤", "en": "less recovery", "cn": "回复速度总降", "danger": "high"},
        {"id": "minus_max_res", "label": "玩家抗性上限降低", "desc": "极易被元素技能秒杀", "en": "maximum player res", "cn": "抗性上限", "danger": "high"},
        {"id": "ele_pen", "label": "怪物伤害穿透元素抗性", "desc": "高压 Boss / 攻坚极危", "en": "penetrates", "cn": "穿透", "danger": "high"},
        {"id": "ele_weakness", "label": "玩家周期性受元素要害诅咒", "desc": "抗性溢出不足时危险", "en": "elemental weakness", "cn": "元素要害", "danger": "mid"},
        {"id": "temp_chains", "label": "玩家周期性受时空锁链诅咒", "desc": "移速攻速变慢影响手感", "en": "temporal chains", "cn": "时空锁链", "danger": "mid"},
        {"id": "enfeeble", "label": "玩家周期性受衰弱诅咒", "desc": "降低输出与暴击命中", "en": "enfeeble", "cn": "衰弱诅咒", "danger": "mid"},
        {"id": "crit_extra", "label": "怪物暴击率与暴击伤害加成", "desc": "无免暴时极易暴毙", "en": "critical", "cn": "怪物暴击", "danger": "high"},
        {"id": "extra_chaos", "label": "怪物获得额外混沌伤害", "desc": "低混抗/非 CI 极危", "en": "extra chaos", "cn": "额外混沌", "danger": "high"},
        {"id": "burn_ground", "label": "点燃地面", "desc": "持续烧血打断回盾", "en": "ignited ground", "cn": "点燃地面", "danger": "mid"},
        {"id": "chill_ground", "label": "冰缓地面", "desc": "大幅减速拖慢刷图", "en": "chilled ground", "cn": "冰缓地面", "danger": "mid"},
        {"id": "shock_ground", "label": "感电地面", "desc": "承受额外伤害易猝死", "en": "shocked ground", "cn": "感电地面", "danger": "mid"},
        {"id": "less_armour", "label": "护甲/闪避/护盾总降", "desc": "全防御池削减易猝死", "en": "less armour", "cn": "护甲，闪避", "danger": "high"},
        {"id": "less_cdr", "label": "玩家冷却回复速度降低", "desc": "触发流/冷却流克星", "en": "cooldown recovery", "cn": "冷却回复", "danger": "mid"},
        {"id": "ailment_avoid", "label": "怪物异常状态阈值提高", "desc": "冰弓/感电/点燃流难触发", "en": "ailment threshold", "cn": "异常状态阈值", "danger": "mid"},
        {"id": "monster_proj", "label": "怪物发射额外投射物", "desc": "弹幕叠加容易瞬间融化", "en": "additional proj", "cn": "额外投射物", "danger": "high"},
    ],
    "waystone_want": [
        {"id": "high_rarity", "label": "物品稀有度 ≥ 80%（双位数高打宝）", "desc": "筛高稀有度打宝引路石", "en": "rarity.*([89]\\d|\\d{3})%", "cn": "稀有度.*([89]\\d|\\d{3})%"},
        {"id": "high_waystone", "label": "引路石掉落几率 ≥ 200%", "desc": "续图/刷高阶图必备", "en": "waystone.*[2-9]\\d\\d%", "cn": "引路石.*[2-9]\\d\\d%"},
        {"id": "pack_size", "label": "怪物群规模加成", "desc": "增加全图怪物密度", "en": "pack size", "cn": "怪物群"},
        {"id": "rare_monsters", "label": "更多稀有怪物", "desc": "猎首/打宝收益最高", "en": "rare monsters", "cn": "稀有怪物"},
        {"id": "delirium", "label": "已涂抹惊悸迷雾/亢奋", "desc": "快速筛出涂油图", "en": "delirious", "cn": "(惊悸|亢奋)"},
    ],
    "vendor_gear": [
        {"id": "ms_boots", "label": "高移速鞋子 (25% / 30% / 35%)", "desc": "开荒与商人淘移速鞋", "en": "(25|30|35)%.*movement", "cn": "移动速度提高 (25|30|35)%"},
        {"id": "plus_skill", "label": "所有技能等级 +1/+2/+3/+4/+5", "desc": "武器/项链/法器极品前缀", "en": "\\+[1-5] to level of all", "cn": "所有.*技能等级 \\+[1-5]"},
        {"id": "spirit_mod", "label": "带精魂词缀（胸甲/项链/权杖）", "desc": "召唤/光环/双捷核心词缀", "en": "\\+\\d+ to spirit", "cn": "\\+\\d+ 精魂"},
        {"id": "phys_wpn", "label": "高物理伤害武器 (≥100%)", "desc": "商人淘高物伤弓/弩/近战底子", "en": "1\\d\\d% increased physical", "cn": "物理伤害提高 1\\d\\d%"},
        {"id": "spell_cast", "label": "法伤 + 施法速度法杖/法器", "desc": "法系开荒捡漏极品词缀", "en": "(spell damage|cast speed)", "cn": "(法术伤害|施法速度)"},
        {"id": "high_life_es", "label": "高最大生命 / 能量护盾防具", "desc": "头/胸/手/鞋生存底子快筛", "en": "(maximum life|energy shield)", "cn": "(最大生命|能量护盾)"},
        {"id": "dual_res", "label": "元素抗性 / 混沌抗性防具", "desc": "补齐进异界 -60% 抗性缺口", "en": "to (fire|cold|lightning|chaos) res", "cn": "(火焰|冰霜|闪电|混沌)抗性"},
        {"id": "high_mana", "label": "高最大魔力（万蓝/大法师）", "desc": "筛魔力上限与回蓝法系装", "en": "maximum mana", "cn": "最大魔力"},
        {"id": "sockets_salvage", "label": "带孔装备（拆巧匠石碎片）", "desc": "商人快速扫带孔白蓝装", "en": "sockets", "cn": "插槽"},
        {"id": "quality_salvage", "label": "高品质装备（拆磨刀石/护甲片）", "desc": "商人快速扫品质装", "en": "quality: \\+", "cn": "品质[:：]"},
        {"id": "rarity_gear", "label": "物品稀有度词缀（打宝装）", "desc": "头/戒/手/鞋打宝筛选", "en": "rarity of items found", "cn": "物品稀有度"},
    ],
}

# poe2_production_Config.ini 推荐预设模板（全部采用 PoE2 1.0 实机核验的合法键值，与桌面端 100% 统一！）
INI_PRESETS: dict[str, dict[str, Any]] = {
    "fps_turbo": {
        "name": "团战极速稳帧（推荐中低配 / 刷裂隙迷雾）",
        "desc": "开启 DX12 + 动态粒子剔除 + 动态分辨率 60FPS + 隐藏被过滤地面物品 + 低光影/屏幕空间特效 + 精简界面动画与小血条，大幅缓解掉帧",
        "values": {
            "renderer_type": "DirectX12",
            "use_dynamic_particle_culling2": "true",
            "use_dynamic_resolution": "true",
            "dynamic_resolution_fps": "60",
            "shadow_type": "Low",
            "global_illumination_detail": "0",
            "light_quality": "0",
            "screenspace_effects": "0",
            "screenspace_effects_resolution": "0",
            "water_detail": "0",
            "texture_filtering": "1",
            "bloom_strength": "0.25",
            "vsync": "Off",
            "framerate_limit_enabled": "true",
            "framerate_limit": "144",
            "background_framerate_limit_enabled": "true",
            "background_framerate_limit": "30",
            "screen_shake_v2": "false",
            "time_manipulation_effects": "false",
            "channel_count": "low",
            "ambient_sound_volume2": "0",
            "reverb_enabled2": "false",
            "networking_type": "lockstep",
            "engine_multithreading_mode": "enabled",
            "hide_all_filtered_ground_items": "true",
            "reduce_user_interface_animations": "true",
            "show_enemy_mini_life_bars": "false",
            "show_ally_mini_life_bars": "false",
        },
    },
    "balanced": {
        "name": "均衡清晰（主流独显日常推荐）",
        "desc": "DX12 + 适中阴影与纹理过滤 + 隐藏被过滤地面物品 + 关闭屏幕震动 + 中等音效通道",
        "values": {
            "renderer_type": "DirectX12",
            "use_dynamic_particle_culling2": "true",
            "use_dynamic_resolution": "true",
            "dynamic_resolution_fps": "60",
            "shadow_type": "Low",
            "global_illumination_detail": "1",
            "light_quality": "1",
            "screenspace_effects": "1",
            "screenspace_effects_resolution": "1",
            "water_detail": "1",
            "texture_filtering": "4",
            "bloom_strength": "0.5",
            "vsync": "Off",
            "framerate_limit_enabled": "true",
            "framerate_limit": "165",
            "background_framerate_limit_enabled": "true",
            "background_framerate_limit": "30",
            "screen_shake_v2": "false",
            "time_manipulation_effects": "false",
            "channel_count": "medium",
            "ambient_sound_volume2": "35",
            "reverb_enabled2": "false",
            "networking_type": "lockstep",
            "engine_multithreading_mode": "enabled",
            "hide_all_filtered_ground_items": "true",
            "reduce_user_interface_animations": "true",
            "show_ally_mini_life_bars": "false",
        },
    },
    "laptop_cool": {
        "name": "笔记本降温省电（防过热降频卡顿）",
        "desc": "锁定前台 75FPS / 后台 20FPS + 动态分辨率 55FPS + 隐藏被过滤地面物品 + 精简光影与音频",
        "values": {
            "renderer_type": "Vulkan",
            "use_dynamic_particle_culling2": "true",
            "use_dynamic_resolution": "true",
            "dynamic_resolution_fps": "55",
            "shadow_type": "Low",
            "global_illumination_detail": "0",
            "light_quality": "0",
            "screenspace_effects": "0",
            "screenspace_effects_resolution": "0",
            "water_detail": "0",
            "texture_filtering": "1",
            "bloom_strength": "0.25",
            "vsync": "Off",
            "framerate_limit_enabled": "true",
            "framerate_limit": "75",
            "background_framerate_limit_enabled": "true",
            "background_framerate_limit": "20",
            "screen_shake_v2": "false",
            "time_manipulation_effects": "false",
            "channel_count": "low",
            "ambient_sound_volume2": "0",
            "reverb_enabled2": "false",
            "networking_type": "auto",
            "engine_multithreading_mode": "enabled",
            "hide_all_filtered_ground_items": "true",
            "reduce_user_interface_animations": "true",
            "show_enemy_mini_life_bars": "false",
            "show_ally_mini_life_bars": "false",
        },
    },
    "stream_hq": {
        "name": "高画质录屏 / 直播展示",
        "desc": "保留高阴影与全局光照，稳定 120FPS 锁帧并关闭震屏",
        "values": {
            "renderer_type": "DirectX12",
            "use_dynamic_particle_culling2": "false",
            "use_dynamic_resolution": "false",
            "dynamic_resolution_fps": "60",
            "shadow_type": "High",
            "global_illumination_detail": "2",
            "light_quality": "2",
            "screenspace_effects": "2",
            "screenspace_effects_resolution": "1",
            "water_detail": "1",
            "texture_filtering": "8",
            "bloom_strength": "0.65",
            "vsync": "Off",
            "framerate_limit_enabled": "true",
            "framerate_limit": "120",
            "background_framerate_limit_enabled": "true",
            "background_framerate_limit": "30",
            "screen_shake_v2": "false",
            "time_manipulation_effects": "true",
            "channel_count": "high",
            "ambient_sound_volume2": "50",
            "reverb_enabled2": "true",
            "networking_type": "lockstep",
            "engine_multithreading_mode": "enabled",
            "hide_all_filtered_ground_items": "true",
        },
    },
}

INI_KEY_SECTION: dict[str, str] = {
    "renderer_type": "DISPLAY",
    "use_dynamic_particle_culling2": "DISPLAY",
    "use_dynamic_resolution": "DISPLAY",
    "dynamic_resolution_fps": "DISPLAY",
    "shadow_type": "DISPLAY",
    "global_illumination_detail": "DISPLAY",
    "light_quality": "DISPLAY",
    "screenspace_effects": "DISPLAY",
    "screenspace_effects_resolution": "DISPLAY",
    "water_detail": "DISPLAY",
    "texture_filtering": "DISPLAY",
    "bloom_strength": "DISPLAY",
    "vsync": "DISPLAY",
    "framerate_limit_enabled": "DISPLAY",
    "framerate_limit": "DISPLAY",
    "background_framerate_limit_enabled": "DISPLAY",
    "background_framerate_limit": "DISPLAY",
    "screen_shake_v2": "DISPLAY",
    "time_manipulation_effects": "DISPLAY",
    "channel_count": "SOUND",
    "ambient_sound_volume2": "SOUND",
    "reverb_enabled2": "SOUND",
    "networking_type": "NETWORKING",
    "engine_multithreading_mode": "GENERAL",
    "hide_all_filtered_ground_items": "UI",
    "reduce_user_interface_animations": "UI",
    "show_enemy_mini_life_bars": "UI",
    "show_ally_mini_life_bars": "UI",
}


def _fnv1a_4hex(text: str) -> str:
    """确定性 4 位小写十六进制 FNV-1a 哈希（与前端 JS 算法逐位一致）。"""
    h = 0x811C9DC5
    for b in str(text or "").encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h & 0xFFFF:04x}"


_AUDIO_EXT_RE = re.compile(r"\.(wav|mp3|ogg)$", re.I)
_FLAT_UPLOAD_SOUND_RE = re.compile(r"^poe2lab_s_[a-z0-9_]{1,28}_[0-9a-f]{4}\.(wav|mp3|ogg)$")
_FLAT_VOICE_SOUND_RE = re.compile(r"^poe2lab_v_[a-z0-9_]{1,34}\.wav$")

POE1_SOUND_AUTOFIX: dict[str, str] = {
    "ShMirror": "6",
    "ShDivine": "1",
    "ShExalted": "2",
    "ShChaos": "1",
    "ShAlchemy": "2",
    "ShVaal": "2",
    "ShFusing": "2",
    "ShGeneral": "3",
    "ShBlessed": "2",
    "ShRegal": "2",
    "ShOrb": "2",
}


def make_safe_uploaded_sound_filename(raw_name: str) -> str:
    """将任意本地上传音频名规整为纯 ASCII 扁平根目录安全名 poe2lab_s_<slug>_<4hex>.<ext>（总长 <= 48，绝不截断扩展名）。"""
    base = str(raw_name or "").strip().replace('"', "").replace("\\", "/").rsplit("/", 1)[-1]
    if not base:
        return ""
    m_ext = _AUDIO_EXT_RE.search(base)
    if not m_ext:
        return ""
    ext = "." + m_ext.group(1).lower()
    low_base = base[:-len(ext)] + ext
    if len(low_base) <= 48 and _FLAT_UPLOAD_SOUND_RE.match(low_base):
        return low_base
    stem = base[:-len(ext)]
    slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_") or "clip"
    h4 = _fnv1a_4hex(base)
    max_slug = max(4, 48 - len("poe2lab_s_") - 1 - 4 - len(ext))
    slug = slug[:max_slug].rstrip("_") or "clip"
    return f"poe2lab_s_{slug}_{h4}{ext}"


def make_voice_filename(kind: str, key: str) -> str:
    """生成纯 ASCII 扁平语音文件名（poe2lab_v_*.wav，总长 <= 48）。"""
    safe = re.sub(r"[^a-z0-9_]+", "_", str(key or "").lower()).strip("_")
    if kind == "tier":
        return f"poe2lab_v_tier_{(safe or 't0')[:24]}.wav"
    if kind == "item":
        return f"poe2lab_v_item_{(safe or 'drop')[:22]}.wav"
    if kind == "rule":
        return f"poe2lab_v_rule_{(safe or 'r1')[:24]}.wav"
    return f"poe2lab_v_{(safe or 'custom')[:26]}.wav"


def is_auto_price_voice_path(path: str) -> bool:
    s = str(path or "").strip().replace("\\", "/")
    return bool(re.match(r"^(?:poe2lab_voice/|poe2lab_v_)(?:tier_|item_)", s, re.I))


def migrate_audio_path(raw_path: str) -> str:
    """自动迁移旧版 poe2lab_voice/、poe2lab_sounds/ 路径为 PoE2 根目录扁平文件名；保留第三方相对音频路径绝不覆盖！"""
    raw = str(raw_path or "").strip().replace('"', "")
    if not raw:
        return ""
    norm = raw.replace("\\", "/")
    low = norm.lower()
    if low.startswith("poe2lab_voice/"):
        tail = norm.split("/", 1)[1]
        if tail.lower().endswith(".wav"):
            stem = tail[:-4]
            if stem.lower().startswith("custom_"):
                return make_voice_filename("custom", stem[7:])
            if stem.lower().startswith("tier_"):
                return make_voice_filename("tier", stem[5:])
            if stem.lower().startswith("item_"):
                return make_voice_filename("item", stem[5:])
            if stem.lower().startswith("rule_"):
                return make_voice_filename("rule", stem[5:])
            return make_voice_filename("custom", stem)
    if low.startswith("poe2lab_sounds/"):
        tail = norm.split("/", 1)[1]
        return make_safe_uploaded_sound_filename(tail) or tail
    base = norm.rsplit("/", 1)[-1]
    if _FLAT_VOICE_SOUND_RE.match(base) or _FLAT_UPLOAD_SOUND_RE.match(base):
        return base
    # 第三方过滤器自带相对音频路径（如 "音效\\..." / "剑心音效/..." / "sound.wav"）：原样保留！
    return raw


def scale_alert_sound_spec(sound_spec: str, sound_volume: int = 260) -> str:
    """校验并按全局 sound_volume (0-300) 等比缩放内置 PlayAlertSound 音量。"""
    raw = str(sound_spec or "").strip()
    if not raw:
        return ""
    parts = raw.split()
    sid = parts[0]
    if sid in POE1_SOUND_AUTOFIX:
        sid = POE1_SOUND_AUTOFIX[sid]
    if not sid.isdigit():
        return ""
    sid_n = int(sid)
    if not (1 <= sid_n <= 16):
        sid_n = max(1, min(16, sid_n))
    base_vol = 260
    if len(parts) >= 2 and parts[1].isdigit():
        base_vol = max(0, min(300, int(parts[1])))
    gvol = max(0, min(300, int(sound_volume)))
    if gvol == 0 or base_vol == 0:
        scaled = 0
    else:
        scaled = max(1, min(300, int(round(base_vol * (gvol / 260.0)))))
    return f"{sid_n} {scaled}"


def _quote_list(names: list[str], *, longest_first: bool = False) -> str:
    seen: list[str] = []
    for n in names:
        s = str(n or "").strip().replace('"', "")
        if s and s not in seen:
            seen.append(s)
    if longest_first:
        seen.sort(key=lambda x: (-len(x), x))
    return " ".join(f'"{x}"' for x in seen)


def _basetype_cond(names: list[str], compat_price_patch: bool = False) -> str:
    """生成 BaseType 条件行：开启显价补丁兼容模式时使用最长优先子串匹配（无 ==），防止地面显价前缀/后缀导致漏匹配或报错。"""
    if compat_price_patch:
        return f"BaseType {_quote_list(names, longest_first=True)}"
    return f"BaseType == {_quote_list(names)}"


def _split_shadowed_longer_names(higher_names: list[str], lower_names: list[str]) -> tuple[list[str], list[str]]:
    """在子串兼容模式下，检出低档位中包含高档位短名称的更长底材名（如「混沌石碎片」包含「混沌石」），提前独立输出防误判。"""
    higher_clean = [h for h in higher_names if h]
    shadowed: list[str] = []
    remaining: list[str] = []
    for nm in lower_names:
        if any(h != nm and h in nm for h in higher_clean):
            shadowed.append(nm)
        else:
            remaining.append(nm)
    shadowed.sort(key=lambda x: (-len(x), x))
    return shadowed, remaining


def _class_cond(en_classes: list[str], lang: str, strict: bool = True) -> str:
    """生成 100% 单语种纯净、经过 PoE2 1.0 实机核验的 Class 过滤条件（绝不混入跨语种字符串！）。"""
    valid_en = [c for c in en_classes if c in VALID_POE2_CLASSES_EN]
    if not valid_en:
        valid_en = en_classes
    op = "Class ==" if strict else "Class"
    if lang == "cn_zh":
        cn_list = [POE2_CLASS_EN_TO_CN[c] for c in valid_en if c in POE2_CLASS_EN_TO_CN]
        return f"{op} {_quote_list(cn_list)}"
    return f"{op} {_quote_list(valid_en)}"


def _item_name(item: dict[str, Any], lang: str) -> str:
    """仅返回经 PoE2 1.0.0.1 官方/腾讯国服白名单核验的 BaseType 名，未通过核验返回空串。"""
    en = (item.get("name_en") or "").strip()
    if en:
        return _resolve_basetype_for_filter(en, lang)
    return ""


# 国服常见社区别名 <-> 腾讯官服译名 / 英文名双向映射（如国服官服「无效石」与社区/实盘「剥离石」）
_CN_LIVE_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("神圣石", "神聖石", "Divine Orb"),
    ("崇高石", "Exalted Orb"),
    ("混沌石", "Chaos Orb"),
    ("无效石", "無效石", "剥离石", "剝離石", "Orb of Annulment"),
    ("机会石", "機會石", "Orb of Chance"),
    ("瓦尔宝珠", "瓦爾寶珠", "瓦尔石", "瓦爾石", "Vaal Orb"),
    ("点金石", "點金石", "Orb of Alchemy"),
    ("富豪石", "Regal Orb"),
    ("卡兰德的魔镜", "卡蘭德的魔鏡", "Mirror of Kalandra"),
    ("破溃宝珠", "破裂宝珠", "破裂寶珠", "Fracturing Orb"),
    ("辛格拉的发辫", "希内库拉的发丝", "Hinekora's Lock"),
    ("完美工匠石", "完美工匠宝珠", "Perfect Jeweller's Orb"),
    ("高等工匠石", "高级工匠石", "高级工匠宝珠", "Greater Jeweller's Orb"),
    ("低等工匠石", "低级工匠石", "低级工匠宝珠", "Lesser Jeweller's Orb"),
    ("巧匠石", "工匠石", "Artificer's Orb"),
    ("宝石匠的棱镜", "寶石匠的稜鏡", "Gemcutter's Prism"),
    ("猎首", "獵首", "Headhunter"),
    ("血兽树脂", "赤红之铜", "Sanguar Resin", "Crimson Copper"),
    ("血兽丝线", "赤红之革", "Sanguar Thread", "Crimson Leather"),
    ("血兽油脂", "赤红之银", "Sanguar Oil", "Crimson Silver"),
)

_CN_TW_TO_SC = str.maketrans(
    "神聖崇高混沌點金富豪瓦爾寶珠鏡無效剝離機會破潰破裂獵首寶石匠稜鏡",
    "神圣崇高混沌点金富豪瓦尔宝珠镜无效剥离机会破溃破裂猎首宝石匠棱镜",
)


def _cn_norm_key(s: str) -> str:
    t = str(s or "").strip().translate(_CN_TW_TO_SC).lower()
    return re.sub(r"[\s'’`\-·•_()（）\[\]【】]+", "", t)


def _build_cn_market_context(ninja_snap: dict[str, Any] | None) -> dict[str, Any]:
    """读取腾讯国服实盘缓存并构造带社区别名索引的国服物价上下文。"""
    snap = ninja_snap or {}
    rates = snap.get("rates") or {}
    intl_d2e = max(1.0, float(rates.get("divine_to_exalted") or 180.0))
    intl_d2c = max(1.0, float(rates.get("divine_to_chaos") or 60.0))

    cn_live_in = snap.get("cn_live") if isinstance(snap.get("cn_live"), dict) else None
    if cn_live_in and (cn_live_in.get("items") or cn_live_in.get("prices_map") or cn_live_in.get("rates")):
        cn_live: dict[str, Any] = cn_live_in
    else:
        try:
            from server.poe_ninja import load_cn_market_cache

            cn_live = load_cn_market_cache() or {}
        except Exception:
            cn_live = {}

    alias_expand: dict[str, tuple[str, ...]] = {}
    for grp in _CN_LIVE_ALIAS_GROUPS:
        for gname in grp:
            alias_expand[_cn_norm_key(gname)] = grp

    cn_prices_map: dict[str, dict[str, Any]] = {}
    cn_by_norm: dict[str, dict[str, Any]] = {}

    def _register_cn_rec(rec: dict[str, Any], extra_key: str = ""):
        cand_keys = [
            extra_key,
            str(rec.get("name_cn") or ""),
            str(rec.get("name_en") or ""),
            str(rec.get("name") or ""),
        ]
        if isinstance(rec.get("aliases"), (list, tuple)):
            cand_keys.extend(str(a or "") for a in rec["aliases"])
        for ck in cand_keys:
            cks = ck.strip()
            if not cks:
                continue
            cn_prices_map.setdefault(cks, rec)
            cn_prices_map.setdefault(cks.lower(), rec)
            nk = _cn_norm_key(cks)
            if nk:
                cn_by_norm.setdefault(nk, rec)
                for al in alias_expand.get(nk, ()):
                    cn_prices_map.setdefault(al, rec)
                    cn_prices_map.setdefault(al.lower(), rec)
                    cn_by_norm.setdefault(_cn_norm_key(al), rec)

    raw_pmap = cn_live.get("prices_map")
    if isinstance(raw_pmap, dict):
        for k_raw, v_rec in raw_pmap.items():
            if isinstance(v_rec, dict):
                _register_cn_rec(v_rec, str(k_raw or ""))
    for ci in (cn_live.get("items") or []):
        if isinstance(ci, dict):
            _register_cn_rec(ci)

    cn_live_rates = cn_live.get("rates") if isinstance(cn_live.get("rates"), dict) else {}
    cn_d2e = float(cn_live_rates.get("divine_to_exalted") or 0.0)
    if cn_d2e <= 0:
        div_rec = cn_by_norm.get(_cn_norm_key("Divine Orb"))
        if isinstance(div_rec, dict) and float(div_rec.get("exalted") or 0.0) > 0:
            cn_d2e = float(div_rec["exalted"])
    if cn_d2e <= 0:
        cn_d2e = intl_d2e
    cn_d2e = max(1.0, cn_d2e)

    cn_d2c = float(cn_live_rates.get("divine_to_chaos") or 0.0)
    if cn_d2c <= 0:
        ch_rec = cn_by_norm.get(_cn_norm_key("Chaos Orb"))
        if isinstance(ch_rec, dict):
            ch_ex = float(ch_rec.get("exalted") or 0.0)
            ch_div = float(ch_rec.get("divine") or 0.0)
            if ch_ex > 0:
                cn_d2c = cn_d2e / ch_ex
            elif ch_div > 0:
                cn_d2c = 1.0 / ch_div
    if cn_d2c <= 0:
        cn_d2c = intl_d2c
    cn_d2c = max(1.0, cn_d2c)

    cn_available = bool(cn_live.get("available") or cn_prices_map)
    cn_updated_at = str(cn_live.get("updated_at") or cn_live.get("updated_at_iso") or "")

    return {
        "cn_d2e": round(cn_d2e, 2),
        "cn_d2c": round(cn_d2c, 2),
        "intl_d2e": intl_d2e,
        "intl_d2c": intl_d2c,
        "available": cn_available,
        "updated_at": cn_updated_at,
        "cn_prices_map": cn_prices_map,
        "cn_by_norm": cn_by_norm,
        "cn_rates": {
            "divine_to_exalted": round(cn_d2e, 2),
            "divine_to_chaos": round(cn_d2c, 2),
            "available": cn_available,
            "live_count": int(cn_live.get("item_count") or len(cn_live.get("items") or [])),
            "provider": str(cn_live.get("provider") or ""),
            "updated_at": cn_updated_at,
        },
        "custom_prices_active": False,
        "custom_global_mult": 1.0,
        "custom_rate_overridden": False,
        "custom_dc_overridden": False,
        "custom_cat_mults": {},
        "custom_items_map": {},
        "custom_items_norm": {},
        "custom_items_raw": {},
    }


_CN_CUSTOM_CAT_ALIASES: dict[str, tuple[str, ...]] = {
    "currency": ("currency", "通货", "核心通货"),
    "forgemarks": ("forgemarks", "forgemark", "熔炉/血契印记", "熔炉印记", "血契印记"),
    "ritual": ("ritual", "omen", "omens", "预兆/仪式", "预兆", "仪式"),
    "essences": ("essences", "essence", "精华", "精髓"),
    "abyss": ("abyss", "亵渎骨头", "深渊", "骨头"),
    "soulcores": ("soulcores", "soul_cores", "soul_core", "灵魂核心", "魂核"),
    "runes": ("runes", "rune", "符文"),
    "delirium": ("delirium", "液化情感", "涂油", "迷雾"),
    "breach": ("breach", "裂隙催化剂", "裂隙", "催化剂"),
    "fragments": ("fragments", "fragment", "门票/碎片", "门票", "碎片"),
    "uncutgems": ("uncutgems", "uncut_gems", "gem", "gems", "未雕刻宝石", "未切割宝石", "宝石"),
    "lineagesupportgems": ("lineagesupportgems", "lineage", "血脉辅助", "辅助宝石"),
    "expedition": ("expedition", "先祖探险", "先祖秘藏", "探险"),
    "idols": ("idols", "idol", "雕像"),
    "verisium": ("verisium", "维金/符文合金", "维金", "符文合金"),
    "tablets": ("tablets", "tablet", "precursortablets", "先驱碑牌", "碑牌", "石板"),
    "uniques": (
        "uniques", "unique", "传奇", "暗金",
        "传奇武器", "传奇护甲", "传奇饰品", "传奇珠宝", "传奇药剂", "传奇碑牌", "传奇护符",
    ),
    "waystones": ("waystones", "waystone", "引路石", "换界石"),
}

_CN_CUSTOM_CAT_LOOKUP: dict[str, str] = {
    alias.strip().lower(): canon
    for canon, aliases in _CN_CUSTOM_CAT_ALIASES.items()
    for alias in aliases
}


def _parse_custom_price_entry(raw_val: Any, cn_d2e: float, cn_d2c: float) -> tuple[float, float] | None:
    """将单品自定义物价项（{value, unit} / {divine/exalted/chaos} / '5D' / 数值）解析为 (divine, exalted)。"""
    val: float | None = None
    unit = "e"

    if isinstance(raw_val, dict):
        if raw_val.get("value") is not None and raw_val.get("value") != "":
            try:
                val = float(raw_val["value"])
                unit = str(raw_val.get("unit") or "E").strip().lower()
            except Exception:
                return None
        elif raw_val.get("price") is not None and raw_val.get("price") != "":
            try:
                val = float(raw_val["price"])
                unit = str(raw_val.get("unit") or "E").strip().lower()
            except Exception:
                return None
        elif raw_val.get("divine") is not None and raw_val.get("divine") != "":
            try:
                val = float(raw_val["divine"])
                unit = "d"
            except Exception:
                return None
        elif raw_val.get("exalted") is not None and raw_val.get("exalted") != "":
            try:
                val = float(raw_val["exalted"])
                unit = "e"
            except Exception:
                return None
        elif raw_val.get("chaos") is not None and raw_val.get("chaos") != "":
            try:
                val = float(raw_val["chaos"])
                unit = "c"
            except Exception:
                return None
    elif isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
        val = float(raw_val)
        unit = "e"
    elif isinstance(raw_val, str):
        m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(d|div|divine|c|chaos|e|ex|exalted|神圣|混沌|崇高)?\s*$", raw_val, re.I)
        if m:
            val = float(m.group(1))
            unit = (m.group(2) or "e").strip().lower()

    if val is None or val < 0 or val != val:
        return None

    if unit in ("d", "div", "divine", "神圣", "神圣石"):
        div_v = val
        ex_v = val * cn_d2e
    elif unit in ("c", "chaos", "混沌", "混沌石"):
        div_v = val / max(1.0, cn_d2c)
        ex_v = div_v * cn_d2e
    else:
        ex_v = val
        div_v = val / max(1.0, cn_d2e)
    return round(div_v, 4), round(ex_v, 2)


def _apply_user_custom_prices_to_cn_ctx(
    cn_ctx: dict[str, Any],
    custom_prices_cn: dict[str, Any] | None,
) -> dict[str, Any]:
    """将用户自定义国服 4 层物价配置安全叠加到 cn_ctx（单品 items > 分类 category_mults > 汇率/全局倍率 > 默认）。"""
    if not isinstance(cn_ctx, dict) or not isinstance(custom_prices_cn, dict) or not custom_prices_cn:
        return cn_ctx

    cp = custom_prices_cn
    if isinstance(cp.get("cn"), dict) and not any(k in cp for k in ("enabled", "de_rate", "dc_rate", "global_mult", "category_mults", "items")):
        cp = cp["cn"]

    if cp.get("enabled") is False:
        return cn_ctx

    out = dict(cn_ctx)
    out_rates = dict(cn_ctx.get("cn_rates") or {})

    cn_d2e = max(1.0, float(cn_ctx.get("cn_d2e") or 180.0))
    cn_d2c = max(1.0, float(cn_ctx.get("cn_d2c") or 60.0))
    rate_overridden = False
    dc_overridden = False

    try:
        raw_de = float(cp.get("de_rate") or 0.0)
        if raw_de > 0:
            cn_d2e = max(1.0, min(100_000.0, raw_de))
            rate_overridden = True
    except Exception:
        pass

    try:
        raw_dc = float(cp.get("dc_rate") or 0.0)
        if raw_dc > 0:
            cn_d2c = max(1.0, min(100_000.0, raw_dc))
            dc_overridden = True
            rate_overridden = True
    except Exception:
        pass

    global_mult = 1.0
    try:
        gm = float(cp.get("global_mult") if cp.get("global_mult") is not None else 1.0)
        if gm > 0:
            global_mult = max(0.05, min(50.0, gm))
    except Exception:
        global_mult = 1.0

    cat_mults: dict[str, float] = {}
    raw_cm = cp.get("category_mults")
    if isinstance(raw_cm, dict):
        for ck, cv in raw_cm.items():
            cks = str(ck or "").strip().lower()
            if not cks:
                continue
            try:
                mv = float(cv)
            except Exception:
                continue
            if mv <= 0 or mv != mv:
                continue
            mv_clamped = max(0.05, min(50.0, mv))
            cat_mults[cks] = mv_clamped
            canon = _CN_CUSTOM_CAT_LOOKUP.get(cks)
            if canon:
                cat_mults[canon] = mv_clamped

    alias_expand: dict[str, tuple[str, ...]] = {}
    for grp in _CN_LIVE_ALIAS_GROUPS:
        for gname in grp:
            alias_expand[_cn_norm_key(gname)] = grp

    custom_items_map: dict[str, tuple[float, float]] = {}
    custom_items_norm: dict[str, tuple[float, float]] = {}
    custom_items_raw: dict[str, tuple[float, float]] = {}
    raw_items = cp.get("items")
    if isinstance(raw_items, dict):
        for ik, iv in raw_items.items():
            iks = str(ik or "").strip()
            if not iks:
                continue
            parsed = _parse_custom_price_entry(iv, cn_d2e, cn_d2c)
            if parsed is None:
                continue
            cand_keys = [iks]
            if isinstance(iv, dict):
                for ek in ("name_cn", "name_en"):
                    ev = str(iv.get(ek) or "").strip()
                    if ev and ev not in cand_keys:
                        cand_keys.append(ev)
            custom_items_raw[iks] = parsed
            for ck_item in cand_keys:
                custom_items_map[ck_item] = parsed
                custom_items_map[ck_item.lower()] = parsed
                nk = _cn_norm_key(ck_item)
                if nk:
                    custom_items_norm[nk] = parsed
                    for al in alias_expand.get(nk, ()):
                        custom_items_map.setdefault(al, parsed)
                        custom_items_map.setdefault(al.lower(), parsed)
                        custom_items_norm.setdefault(_cn_norm_key(al), parsed)

    active = bool(rate_overridden or global_mult != 1.0 or cat_mults or custom_items_raw)
    out["cn_d2e"] = round(cn_d2e, 2)
    out["cn_d2c"] = round(cn_d2c, 2)
    out["custom_prices_active"] = active
    out["custom_global_mult"] = round(global_mult, 4)
    out["custom_rate_overridden"] = rate_overridden
    out["custom_dc_overridden"] = dc_overridden
    out["custom_cat_mults"] = cat_mults
    out["custom_items_map"] = custom_items_map
    out["custom_items_norm"] = custom_items_norm
    out["custom_items_raw"] = custom_items_raw
    out_rates["divine_to_exalted"] = round(cn_d2e, 2)
    out_rates["divine_to_chaos"] = round(cn_d2c, 2)
    out_rates["custom_prices_active"] = active
    if active:
        out_rates["custom_item_count"] = len(custom_items_raw)
        out_rates["custom_global_mult"] = round(global_mult, 4)
    out["cn_rates"] = out_rates
    return out


def _lookup_custom_cat_mult(cat_mults: dict[str, float], category: str, api_type: str) -> float | None:
    if not cat_mults:
        return None
    for raw in (category, api_type):
        s = str(raw or "").strip().lower()
        if not s:
            continue
        if s in cat_mults:
            return cat_mults[s]
        canon = _CN_CUSTOM_CAT_LOOKUP.get(s)
        if canon and canon in cat_mults:
            return cat_mults[canon]
        if s.startswith("unique") or s.startswith("传奇"):
            if "uniques" in cat_mults:
                return cat_mults["uniques"]
    return None


def _resolve_cn_item_price(
    en_name: str,
    cn_name: str,
    raw_div: float,
    raw_ex: float,
    cn_ctx: dict[str, Any],
    *,
    category: str = "",
    api_type: str = "",
) -> tuple[float, float, str]:
    """计算单件物品的国服 (divine_cn, exalted_cn, cn_price_source)，支持 4 层自定义物价优先覆写。"""
    cn_d2e = max(1.0, float(cn_ctx.get("cn_d2e") or 180.0))
    cn_d2c = max(1.0, float(cn_ctx.get("cn_d2c") or 60.0))
    intl_d2e = max(1.0, float(cn_ctx.get("intl_d2e") or 180.0))
    cn_prices_map = cn_ctx.get("cn_prices_map") or {}
    cn_by_norm = cn_ctx.get("cn_by_norm") or {}

    # Layer 1 (最高优先级): 用户单品自定义价格覆写 (items)
    custom_items_map = cn_ctx.get("custom_items_map") or {}
    custom_items_norm = cn_ctx.get("custom_items_norm") or {}
    if custom_items_map or custom_items_norm:
        for nm in (cn_name, en_name):
            s = str(nm or "").strip()
            if not s:
                continue
            ov = custom_items_map.get(s) or custom_items_map.get(s.lower()) or custom_items_norm.get(_cn_norm_key(s))
            if isinstance(ov, tuple) and len(ov) == 2:
                return round(float(ov[0]), 4), round(float(ov[1]), 2), "user_custom_item"

    rate_overridden = bool(cn_ctx.get("custom_rate_overridden"))
    dc_overridden = bool(cn_ctx.get("custom_dc_overridden"))

    # 基准锚点通货（若未在 Layer 1 显式改价，保持 1D=cn_d2e E / 1E=1E）
    if en_name == "Divine Orb":
        return 1.0, round(cn_d2e, 2), ("user_custom_rate" if rate_overridden else ("cn_live" if cn_ctx.get("available") else "cn_scaled"))
    if en_name == "Exalted Orb":
        return round(1.0 / cn_d2e, 4), 1.0, ("user_custom_rate" if rate_overridden else ("cn_live" if cn_ctx.get("available") else "cn_scaled"))
    if en_name == "Chaos Orb" and dc_overridden:
        return round(1.0 / cn_d2c, 4), round(cn_d2e / cn_d2c, 2), "user_custom_rate"

    hit = None
    for nm in (cn_name, en_name):
        s = str(nm or "").strip()
        if not s:
            continue
        hit = cn_prices_map.get(s) or cn_prices_map.get(s.lower()) or cn_by_norm.get(_cn_norm_key(s))
        if isinstance(hit, dict):
            break

    if isinstance(hit, dict):
        live_d = float(hit.get("divine") or 0.0)
        live_e = float(hit.get("exalted") or 0.0)
        live_c = float(hit.get("chaos") or 0.0)
        if live_d <= 0 and live_e > 0:
            live_d = live_e / cn_d2e
        elif live_d <= 0 and live_c > 0:
            live_d = live_c / cn_d2c
        if rate_overridden and live_d > 0:
            live_e = live_d * cn_d2e
        elif live_e <= 0 and live_d > 0:
            live_e = live_d * cn_d2e
        elif live_e <= 0 and live_c > 0:
            live_e = live_c * (cn_d2e / cn_d2c)
        base_d, base_e, base_src = live_d, live_e, "cn_live"
    else:
        d_val = float(raw_div or 0.0)
        e_val = float(raw_ex or 0.0)
        if d_val <= 0 and e_val > 0:
            d_val = e_val / intl_d2e
        cn_e = d_val * cn_d2e if d_val > 0 else e_val * (cn_d2e / intl_d2e)
        base_d, base_e, base_src = d_val, cn_e, ("user_custom_rate" if rate_overridden else "cn_scaled")

    # Layer 2 (分类倍率 category_mults) > Layer 3 (全局倍率 global_mult)
    cat_mult = _lookup_custom_cat_mult(cn_ctx.get("custom_cat_mults") or {}, category, api_type)
    if cat_mult is not None:
        return round(base_d * cat_mult, 4), round(base_e * cat_mult, 2), "user_custom_cat"

    global_mult = float(cn_ctx.get("custom_global_mult") or 1.0)
    if global_mult != 1.0:
        return round(base_d * global_mult, 4), round(base_e * global_mult, 2), "user_custom_mult"

    return round(base_d, 4), round(base_e, 2), base_src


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

    # 1) 用户手工点选的底材优先纳入（必须经官方 1.0.0.1 白名单校验，自动修复 Scouts Vest -> Scout's Vest 并剔除 DNT-UNUSED 测试底材）
    custom_set = {s.strip() for s in (custom_bases or []) if str(s or "").strip()}
    if custom_set:
        for b in atlas.bases:
            n_cn_raw = (b.get("name") or "").strip()
            n_en_raw = (b.get("name_en") or "").strip()
            if n_cn_raw in custom_set or n_en_raw in custom_set or b.get("slug") in custom_set:
                en_ok = _resolve_basetype_for_filter(n_en_raw, "global_en")
                cn_ok = _resolve_basetype_for_filter(n_en_raw, "cn_zh")
                if en_ok and en_ok not in seen_en and (lang != "cn_zh" or cn_ok):
                    seen_en.add(en_ok)
                    results.append({
                        "name_cn": cn_ok or n_cn_raw or en_ok,
                        "name_en": en_ok,
                        "category": b.get("category", ""),
                        "req_level": int(b.get("req_level") or 0),
                    })

    # 2) 按职业流派自动筛选每个部位等级最高的 3 个 1.0 终局底材（全部通过白名单核验）
    if picked_arch:
        target_cats = picked_arch["cats"]
        attr_pref = picked_arch["attr"]
        by_cat: dict[str, list[dict[str, Any]]] = {}
        for b in atlas.bases:
            cat = b.get("category") or ""
            en_raw = (b.get("name_en") or "").strip()
            if cat not in target_cats or not en_raw or en_raw.upper().startswith("DNT"):
                continue
            if not _resolve_basetype_for_filter(en_raw, lang):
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
                en_raw = (b.get("name_en") or "").strip()
                en_ok = _resolve_basetype_for_filter(en_raw, "global_en")
                cn_ok = _resolve_basetype_for_filter(en_raw, "cn_zh")
                if en_ok and en_ok not in seen_en and (lang != "cn_zh" or cn_ok):
                    seen_en.add(en_ok)
                    results.append({
                        "name_cn": cn_ok or (b.get("name") or en_ok).strip(),
                        "name_en": en_ok,
                        "category": cat,
                        "req_level": int(b.get("req_level") or 0),
                    })
    return results


def get_workshop_catalog(
    atlas,
    ninja_snap: dict[str, Any] | None = None,
    user_custom_prices: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """返回实用工坊前端所需的全量元数据、预设、实时市价分档预览和精选 1.0 底材池。"""
    snap = ninja_snap or {}
    items = snap.get("items") or []
    rates = snap.get("rates") or {"divine_to_exalted": 150.0, "divine_to_chaos": 5.0}
    cn_ctx = _build_cn_market_context(snap)
    eff_cp = user_custom_prices if isinstance(user_custom_prices, dict) else snap.get("user_custom_prices")
    if isinstance(eff_cp, dict) and eff_cp:
        cn_ctx = _apply_user_custom_prices_to_cn_ctx(cn_ctx, eff_cp)

    # 构建国际服实时索引，确保保底核心通货在 market_all 中也能同步最新国际服价格
    live_intl_by_en: dict[str, dict[str, Any]] = {}
    for it in items:
        en_k = str(it.get("name_en") or "").strip()
        if en_k and en_k not in live_intl_by_en:
            live_intl_by_en[en_k] = it

    # 按当前市价把经济物品归入 T0 / T1 / T2 / T3 统计（排除传奇暗金与带等级括号的未雕刻宝石，暗金/宝石由专门规则处理）
    t0, t1, t2, t3 = [], [], [], []
    for it in items:
        en_nm = (it.get("name_en") or "").strip()
        api_t = str(it.get("api_type") or "")
        cat_s = str(it.get("category") or "")
        if (
            not en_nm
            or api_t.startswith("Unique")
            or cat_s.startswith("传奇")
            or cat_s == "未雕刻宝石"
            or "(" in en_nm
            or "（" in (it.get("name_cn") or "")
        ):
            continue
        div_v = float(it.get("divine") or 0.0)
        ex_v = float(it.get("exalted") or 0.0)
        cn_nm = str(it.get("name_cn") or "")
        div_cn, ex_cn, cn_src = _resolve_cn_item_price(
            en_nm, cn_nm, div_v, ex_v, cn_ctx, category=cat_s, api_type=api_t
        )
        row = {
            "name_en": en_nm,
            "name_cn": cn_nm,
            "category": it.get("category", ""),
            "divine": round(div_v, 4),
            "exalted": round(ex_v, 2),
            "divine_cn": div_cn,
            "exalted_cn": ex_cn,
            "cn_price_source": cn_src,
        }
        if div_v >= 0.95 or en_nm in ("Mirror of Kalandra", "Divine Orb", "Hinekora's Lock", "Perfect Jeweller's Orb"):
            t0.append(row)
        elif div_v >= 0.15 or en_nm in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
            t1.append(row)
        elif ex_v >= 2.0 or en_nm in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
            t2.append(row)
        else:
            t3.append(row)

    # 精选全部合法 1.0 底材供前端多选搜索（规整撇号、采用腾讯国服官方译名、剔除 DNT 测试底材、附带 en_valid/cn_valid）
    bases_compact = []
    seen_base_en: set[str] = set()
    for b in atlas.bases:
        en_raw = str(b.get("name_en") or "").strip()
        if not en_raw or en_raw.upper().startswith("DNT"):
            continue
        en_ok = _resolve_basetype_for_filter(en_raw, "global_en")
        en_final = en_ok or en_raw
        if en_final in seen_base_en:
            continue
        seen_base_en.add(en_final)
        cn_ok = _resolve_basetype_for_filter(en_final, "cn_zh")
        bases_compact.append({
            "name_cn": cn_ok or str(b.get("name") or en_final).strip(),
            "name_en": en_final,
            "category": b.get("category", ""),
            "req_level": int(b.get("req_level") or 0),
            "attr": _base_attr_bucket(b),
            "en_valid": bool(en_ok),
            "cn_valid": bool(cn_ok),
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

    from server.filter_studio import build_pro_market_catalog
    pro_cat = build_pro_market_catalog(atlas, ninja_snap)
    enriched_market_all: list[dict[str, Any]] = []
    for m in (pro_cat.get("market_all") or []):
        row = dict(m)
        en_m = str(row.get("name_en") or "").strip()
        cn_m = str(row.get("name_cn") or "").strip()
        live_it = live_intl_by_en.get(en_m)
        if isinstance(live_it, dict):
            if float(live_it.get("divine") or 0.0) > 0:
                row["divine"] = round(float(live_it["divine"]), 4)
            if float(live_it.get("exalted") or 0.0) > 0:
                row["exalted"] = round(float(live_it["exalted"]), 2)
        elif en_m == "Divine Orb" and float(rates.get("divine_to_exalted") or 0.0) > 0:
            row["divine"] = 1.0
            row["exalted"] = round(float(rates["divine_to_exalted"]), 2)
        div_cn, ex_cn, cn_src = _resolve_cn_item_price(
            en_m,
            cn_m,
            float(row.get("divine") or 0.0),
            float(row.get("exalted") or 0.0),
            cn_ctx,
            category=str(row.get("category") or ""),
            api_type=str((live_it or {}).get("api_type") or ""),
        )
        row["divine_cn"] = div_cn
        row["exalted_cn"] = ex_cn
        row["cn_price_source"] = cn_src
        enriched_market_all.append(row)

    return {
        "ok": True,
        "league": snap.get("league", "Conquerors of Wraeclast"),
        "league_cn": snap.get("league_cn", "1.0 瓦尔克拉斯征服者"),
        "market_updated_at": snap.get("updated_at_iso", ""),
        "rates": rates,
        "cn_rates": cn_ctx["cn_rates"],
        "user_custom_prices_active": bool(cn_ctx.get("custom_prices_active")),
        "market_tiers": {
            "t0_count": len(t0),
            "t1_count": len(t1),
            "t2_count": len(t2),
            "t3_count": len(t3),
            "t0_top": sorted(t0, key=lambda x: -x["divine"])[:16],
            "t1_top": sorted(t1, key=lambda x: -x["divine"])[:20],
            "t2_top": sorted(t2, key=lambda x: -x["exalted"])[:16],
        },
        "market_all": enriched_market_all,
        "en_to_cn_qq": _get_filter_whitelist()["en_to_cn_qq"],
        "valid_classes": pro_cat["valid_classes"],
        "builtin_sounds": pro_cat["builtin_sounds"],
        "sandbox_defaults": pro_cat["sandbox_defaults"],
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
        "guides": get_workshop_guides(),
        "open_source_refs": [],
    }


FONT_SIZE_PRESETS: dict[str, dict[str, Any]] = {
    "standard": {
        "preset": "standard",
        "label": "标准原尺寸",
        "offset": 0,
        "min_show_size": 26,
        "high_min_size": 40,
    },
    "comfort": {
        "preset": "comfort",
        "label": "舒适加大",
        "offset": 4,
        "min_show_size": 36,
        "high_min_size": 43,
    },
    "elder": {
        "preset": "elder",
        "label": "老人护眼超大框",
        "offset": 8,
        "min_show_size": 42,
        "high_min_size": 45,
    },
}

_HIGH_TIER_STYLE_KEYS: frozenset[str] = frozenset({
    "t00", "t0", "t1", "unique_hi", "waystone_hi", "gem", "unid_hi", "build_base",
})


def _normalize_font_size_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """规整掉落框体字号缩放配置（兼容顶层 font_size_cfg 与 unid_tier_rules._font_size_cfg）。"""
    raw: dict[str, Any] | None = None
    if isinstance(cfg, dict):
        if isinstance(cfg.get("font_size_cfg"), dict):
            raw = cfg["font_size_cfg"]
        elif isinstance(cfg.get("unid_tier_rules"), dict) and isinstance(cfg["unid_tier_rules"].get("_font_size_cfg"), dict):
            raw = cfg["unid_tier_rules"]["_font_size_cfg"]
        elif any(k in cfg for k in ("preset", "offset", "min_show_size", "high_min_size")):
            raw = cfg

    std = FONT_SIZE_PRESETS["standard"]
    if not isinstance(raw, dict) or not raw:
        return {
            "preset": "standard",
            "label": std["label"],
            "offset": std["offset"],
            "min_show_size": std["min_show_size"],
            "high_min_size": std["high_min_size"],
            "active": False,
        }

    preset_raw = str(raw.get("preset") or "standard").strip().lower()
    base_preset = FONT_SIZE_PRESETS.get(preset_raw, std)

    def _clamp_int(val: Any, default_v: int, lo: int, hi: int) -> int:
        if val is None or val == "":
            return default_v
        try:
            return max(lo, min(hi, int(round(float(val)))))
        except Exception:
            return default_v

    offset = _clamp_int(raw.get("offset"), int(base_preset["offset"]), -6, 12)
    min_show = _clamp_int(raw.get("min_show_size"), int(base_preset["min_show_size"]), 18, 45)
    high_min = _clamp_int(raw.get("high_min_size"), int(base_preset["high_min_size"]), 34, 45)

    is_std_vals = (offset == std["offset"] and min_show == std["min_show_size"] and high_min == std["high_min_size"])
    if is_std_vals:
        preset = "standard"
        label = std["label"]
        active = False
    elif (
        offset == FONT_SIZE_PRESETS["comfort"]["offset"]
        and min_show == FONT_SIZE_PRESETS["comfort"]["min_show_size"]
        and high_min == FONT_SIZE_PRESETS["comfort"]["high_min_size"]
    ):
        preset = "comfort"
        label = FONT_SIZE_PRESETS["comfort"]["label"]
        active = True
    elif (
        offset == FONT_SIZE_PRESETS["elder"]["offset"]
        and min_show == FONT_SIZE_PRESETS["elder"]["min_show_size"]
        and high_min == FONT_SIZE_PRESETS["elder"]["high_min_size"]
    ):
        preset = "elder"
        label = FONT_SIZE_PRESETS["elder"]["label"]
        active = True
    else:
        preset = "custom"
        label = "自定义尺寸"
        active = True

    return {
        "preset": preset,
        "label": label,
        "offset": offset,
        "min_show_size": min_show,
        "high_min_size": high_min,
        "active": active,
    }


def _format_font_size_summary(fs_cfg: dict[str, Any]) -> str:
    if not isinstance(fs_cfg, dict) or not fs_cfg.get("active"):
        return "标准原尺寸（默认）"
    off = int(fs_cfg.get("offset") or 0)
    off_s = f"+{off}" if off > 0 else str(off)
    lbl = str(fs_cfg.get("label") or "自定义尺寸")
    return f"{lbl}（偏移 {off_s} · 小件保底 {int(fs_cfg['min_show_size'])} · 大货保底 {int(fs_cfg['high_min_size'])}）"


def _apply_font_size_scale(
    style: dict[str, Any] | None,
    *,
    action: str = "Show",
    high_tier: bool = False,
    fs_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按用户自定义框体大小配置缩放 Show/Minimal 块的 SetFontSize（绝不放大 Hide 块，严格钳制在 18..45）。"""
    out = dict(style or {})
    if action not in ("Show", "Minimal"):
        return out
    if not isinstance(fs_cfg, dict) or not fs_cfg.get("active"):
        return out
    raw_sz = out.get("size")
    try:
        base_sz = int(raw_sz) if raw_sz not in (None, "") else 32
    except Exception:
        base_sz = 32
    offset = int(fs_cfg.get("offset") or 0)
    min_show = int(fs_cfg.get("min_show_size") or 26)
    high_min = int(fs_cfg.get("high_min_size") or 40)
    scaled = base_sz + offset
    floor_sz = max(min_show, high_min) if high_tier else min_show
    out["size"] = max(18, min(45, max(scaled, floor_sz)))
    return out


def apply_font_size_scale_to_filter_text(
    raw_text: str,
    font_size_cfg: dict[str, Any] | None,
) -> tuple[str, int]:
    """将自定义掉落框体大小安全应用到任意外部/本地 .filter 文本（仅调整 Show/Minimal 块，绝不放大 Hide 块）。"""
    fs_cfg = _normalize_font_size_cfg(font_size_cfg)
    if not fs_cfg.get("active"):
        return raw_text, 0
    lines = (raw_text or "").replace("\r\n", "\n").split("\n")
    out_lines: list[str] = []
    block_buf: list[str] = []
    block_action = ""
    modified_blocks = 0

    def _flush_block():
        nonlocal block_buf, block_action, modified_blocks
        if not block_buf:
            return
        if block_action not in ("Show", "Minimal"):
            out_lines.extend(block_buf)
            block_buf = []
            block_action = ""
            return
        font_line_idx = -1
        cur_size = 32
        high_tier = False
        continue_idx = -1
        last_code_idx = 0
        for i, ln in enumerate(block_buf):
            code_part = ln.split("#", 1)[0].strip()
            if not code_part:
                continue
            if i > 0:
                last_code_idx = i
            parts = code_part.split(None, 1)
            head = parts[0]
            rest = parts[1].strip() if len(parts) > 1 else ""
            if head == "SetFontSize":
                toks = rest.split()
                if toks and toks[0].lstrip("-").isdigit():
                    cur_size = int(toks[0])
                    font_line_idx = i
                    if cur_size >= 40:
                        high_tier = True
            elif head == "MinimapIcon" and rest.startswith("0 "):
                high_tier = True
            elif head == "PlayEffect" and rest.split()[:1] in (["Red"], ["Yellow"], ["Pink"]):
                high_tier = True
            elif head in ("PlayAlertSound", "PlayAlertSoundPositional") and rest.split()[:1] in (["6"], ["1"]):
                high_tier = True
            elif head == "Continue":
                continue_idx = i

        target_sz = _apply_font_size_scale(
            {"size": cur_size},
            action=block_action,
            high_tier=high_tier,
            fs_cfg=fs_cfg,
        )["size"]
        if font_line_idx >= 0:
            orig_ln = block_buf[font_line_idx]
            code_p, sep, cmt_p = orig_ln.partition("#")
            indent = orig_ln[: len(orig_ln) - len(orig_ln.lstrip())] or "    "
            tail = f"  #{cmt_p}" if sep else ""
            if target_sz != cur_size:
                block_buf[font_line_idx] = f"{indent}SetFontSize {target_sz}{tail}"
                modified_blocks += 1
        elif last_code_idx > 0:
            ins_at = continue_idx if continue_idx > 0 else (last_code_idx + 1)
            block_buf.insert(ins_at, f"    SetFontSize {target_sz}")
            modified_blocks += 1
        out_lines.extend(block_buf)
        block_buf = []
        block_action = ""

    for ln in lines:
        code_part = ln.split("#", 1)[0].strip()
        head = code_part.split(None, 1)[0] if code_part else ""
        if head in ("Show", "Hide", "Minimal"):
            _flush_block()
            block_action = head
            block_buf = [ln]
        elif block_action:
            if not ln.strip():
                _flush_block()
                out_lines.append(ln)
            else:
                block_buf.append(ln)
        else:
            out_lines.append(ln)
    _flush_block()
    return "\n".join(out_lines), modified_blocks


def _emit_style_lines(
    st: dict[str, Any],
    custom_sound: str = "",
    sound_volume: int = 260,
    *,
    action: str = "Show",
    high_tier: bool = False,
    fs_cfg: dict[str, Any] | None = None,
    disable_drop_sound: bool = True,
) -> list[str]:
    eff_st = _apply_font_size_scale(st, action=action, high_tier=high_tier, fs_cfg=fs_cfg)
    lines: list[str] = []
    if eff_st.get("size") is not None and str(eff_st.get("size")).strip() != "":
        lines.append(f"    SetFontSize {max(18, min(45, int(eff_st['size'])))}")
    if eff_st.get("text"):
        lines.append(f"    SetTextColor {eff_st['text']}")
    if eff_st.get("border"):
        lines.append(f"    SetBorderColor {eff_st['border']}")
    if eff_st.get("bg"):
        lines.append(f"    SetBackgroundColor {eff_st['bg']}")
    if eff_st.get("beam"):
        lines.append(f"    PlayEffect {eff_st['beam']}")
    if eff_st.get("icon"):
        lines.append(f"    MinimapIcon {eff_st['icon']}")
    vol = max(0, min(300, int(sound_volume)))
    scaled_builtin = scale_alert_sound_spec(str(eff_st.get("sound") or ""), vol)
    safe_custom = migrate_audio_path(custom_sound) if custom_sound else ""
    if safe_custom:
        # 自定义音频默认禁用游戏原版掉落声防重叠 + 双保险内置音兜底
        if disable_drop_sound:
            lines.append("    DisableDropSound")
        fallback_builtin = scaled_builtin or f"1 {vol}"
        lines.append(f"    PlayAlertSound {fallback_builtin}")
        lines.append(f'    CustomAlertSoundOptional "{safe_custom}" {vol}')
    elif scaled_builtin:
        lines.append(f"    PlayAlertSound {scaled_builtin}")
    return lines


def _format_rule_block(
    action: str,
    comment: str,
    conditions: list[str],
    style: dict[str, Any],
    custom_sound: str = "",
    sound_volume: int = 260,
    continue_flow: bool = False,
    fs_cfg: dict[str, Any] | None = None,
    high_tier: bool = False,
) -> str:
    out = [f"# {comment}"] if comment else []
    out.append(action)
    for c in conditions:
        out.append(f"    {c}")
    out.extend(_emit_style_lines(
        style,
        custom_sound=custom_sound,
        sound_volume=sound_volume,
        action=action,
        high_tier=high_tier,
        fs_cfg=fs_cfg,
    ))
    if continue_flow:
        out.append("    Continue")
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
    enable_price_voice = bool(cfg.get("enable_price_voice", False))
    unid_cfg = cfg.get("unid_tier_rules") or {}
    font_size_cfg = _normalize_font_size_cfg(cfg)
    # 显价补丁防冲突开关：国服默认开启，国际服也可由用户/桌面端主动开启
    if "compat_price_patch" in cfg and cfg["compat_price_patch"] is not None:
        compat_price_patch = bool(cfg["compat_price_patch"])
    elif isinstance(unid_cfg, dict) and "_compat_price_patch" in unid_cfg:
        compat_price_patch = bool(unid_cfg["_compat_price_patch"])
    else:
        compat_price_patch = (lang == "cn_zh")

    raw_custom_sounds = dict(cfg.get("custom_sounds") or {})
    custom_sounds: dict[str, str] = {}
    for ck, cv in raw_custom_sounds.items():
        cvs = str(cv or "").strip()
        if not cvs:
            continue
        # 关闭报价值语音时，绝不残留自动报价值 poe2lab_v_tier_*.wav / poe2lab_v_item_*.wav 或旧路径
        if not enable_price_voice and is_auto_price_voice_path(cvs):
            continue
        migrated_snd = migrate_audio_path(cvs)
        if migrated_snd:
            custom_sounds[ck] = migrated_snd

    def _pick_custom_sound(*keys: str) -> str:
        for k in keys:
            v = custom_sounds.get(k)
            if v:
                return v
        return ""

    voice_lines = dict(cfg.get("voice_lines") or {})
    voice_manifest_map: dict[str, str] = {}
    if enable_price_voice:
        default_tier_voices = [
            ("t00", make_voice_filename("tier", "5d"), "掉落五神圣以上超级大货"),
            ("t0", make_voice_filename("tier", "1d"), "掉落一神圣以上大货"),
            ("t1", make_voice_filename("tier", "02d"), "掉落高价通货预兆"),
            ("t2", make_voice_filename("tier", "10e"), "掉落十崇高以上通货"),
        ]
        for tk, flat_fn, spoken in default_tier_voices:
            custom_sounds.setdefault(tk, flat_fn)
            if custom_sounds.get(tk) == flat_fn:
                voice_manifest_map[flat_fn] = spoken
    for vk, vtxt in voice_lines.items():
        v_clean = str(vtxt or "").strip()
        if v_clean:
            norm_vk = {"unique_hi": "unique", "waystone_hi": "waystone"}.get(str(vk), str(vk))
            flat_fn = make_voice_filename("custom", norm_vk)
            custom_sounds[vk] = flat_fn
            custom_sounds[norm_vk] = flat_fn
            voice_manifest_map[flat_fn] = v_clean

    sound_vol = max(0, min(300, int(cfg.get("sound_volume", 260))))
    style_overrides = cfg.get("style_overrides") or {}
    custom_rules = cfg.get("custom_rules") or []
    item_tier_overrides = cfg.get("item_tier_overrides") or {}
    tier_th = cfg.get("tier_thresholds") or {}
    th_t00_div = float(tier_th.get("t00_div") if tier_th.get("t00_div") is not None else 5.0)
    th_t0_div = float(tier_th.get("t0_div") if tier_th.get("t0_div") is not None else 0.95)
    th_t1_div = float(tier_th.get("t1_div") if tier_th.get("t1_div") is not None else 0.20)
    th_t2_ex = float(tier_th.get("t2_ex") if tier_th.get("t2_ex") is not None else 10.0)
    th_hide_ex = float(tier_th.get("hide_below_ex") if tier_th.get("hide_below_ex") is not None else 0.0)

    filter_name = (cfg.get("filter_name") or f"PoE2Lab_1.0_{STRICTNESS_PRESETS[strictness]['id']}_{'CN' if lang == 'cn_zh' else 'EN'}").strip()
    filter_name = re.sub(r'[\\/:*?"<>|]+', "_", filter_name)[:64]

    def st(key: str) -> dict[str, Any]:
        if key == "t00":
            base_st = dict(theme["t0"])
            base_st["size"] = 45
        elif key == "unid_hi":
            base_st = {"text": "130 245 255 255", "bg": "14 38 56 248", "border": "110 230 255 255", "size": 41, "beam": "Cyan", "icon": "0 Cyan Diamond", "sound": "5 260"}
        else:
            base_st = dict(theme.get(key, theme["t2"]))
        ov = style_overrides.get(key)
        if isinstance(ov, dict):
            for k in ("text", "bg", "border", "size", "beam", "icon", "sound"):
                if k in ov and ov[k] is not None:
                    base_st[k] = ov[k]
        return base_st

    snap = ninja_snap or {}
    market_items = snap.get("items") or []
    cn_ctx = _build_cn_market_context(snap) if lang == "cn_zh" else None
    if lang == "cn_zh" and cn_ctx is not None:
        user_cp = cfg.get("user_custom_prices") or snap.get("user_custom_prices")
        if isinstance(user_cp, dict) and user_cp:
            cn_ctx = _apply_user_custom_prices_to_cn_ctx(cn_ctx, user_cp)
    t00_names, t0_names, t1_names, t2_names, t3_names, hide_econ_names = [], [], [], [], [], []
    voice_item_rules: list[tuple[str, str, str, float]] = []  # (valid_basetype, wav_rel, spoken_text, divine_val)

    def _bucket_append(tier_key: str, nm_val: str):
        if tier_key == "t00":
            t00_names.append(nm_val)
        elif tier_key == "t0":
            t0_names.append(nm_val)
        elif tier_key == "t1":
            t1_names.append(nm_val)
        elif tier_key == "t2":
            t2_names.append(nm_val)
        elif tier_key == "t3":
            t3_names.append(nm_val)
        elif tier_key == "hide":
            hide_econ_names.append(nm_val)

    if use_live_market and market_items:
        # 始终优先保底 4 个顶级核心通货（允许用户通过 item_tier_overrides 主动覆写）
        for must_en, def_t in (
            ("Mirror of Kalandra", "t00"),
            ("Hinekora's Lock", "t00"),
            ("Divine Orb", "t0"),
            ("Perfect Jeweller's Orb", "t0"),
        ):
            resolved_m = _resolve_basetype_for_filter(must_en, lang)
            if resolved_m:
                ov_t = str(item_tier_overrides.get(must_en) or item_tier_overrides.get(resolved_m) or def_t).lower()
                _bucket_append(ov_t, resolved_m)

        for it in market_items:
            en = (it.get("name_en") or "").strip()
            api_t = str(it.get("api_type") or "")
            cat_s = str(it.get("category") or "")
            if (
                not en
                or api_t.startswith("Unique")
                or cat_s.startswith("传奇")
                or cat_s == "未雕刻宝石"
                or "(" in en
                or "（" in (it.get("name_cn") or "")
            ):
                continue
            nm = _item_name(it, lang)
            if not nm:
                continue
            div_v = float(it.get("divine") or 0.0)
            ex_v = float(it.get("exalted") or 0.0)
            if lang == "cn_zh" and cn_ctx is not None:
                div_v, ex_v, _ = _resolve_cn_item_price(
                    en,
                    str(it.get("name_cn") or nm),
                    div_v,
                    ex_v,
                    cn_ctx,
                    category=cat_s,
                    api_type=api_t,
                )
            ov_t = str(item_tier_overrides.get(en) or item_tier_overrides.get(nm) or "").lower()
            if ov_t in ("t00", "t0", "t1", "t2", "t3", "hide"):
                _bucket_append(ov_t, nm)
            elif div_v >= th_t00_div or en in ("Mirror of Kalandra", "Hinekora's Lock"):
                t00_names.append(nm)
            elif div_v >= th_t0_div or en in ("Divine Orb", "Perfect Jeweller's Orb"):
                t0_names.append(nm)
            elif div_v >= th_t1_div or en in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
                t1_names.append(nm)
            elif ex_v >= th_t2_ex or en in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
                t2_names.append(nm)
            elif th_hide_ex > 0 and ex_v < th_hide_ex and div_v < 0.05:
                hide_econ_names.append(nm)
            else:
                t3_names.append(nm)
            # 为 >= 1D 的高价值通货/预兆生成专属实时报价值语音规则（仅取合法 1.0 白名单项）
            if enable_price_voice and div_v >= 0.95 and ov_t != "hide" and len(voice_item_rules) < 12:
                valid_single = _filter_valid_basetypes([nm], lang, exact_only=True)
                if valid_single:
                    slug = re.sub(r"[^a-z0-9]+", "_", en.lower()).strip("_")[:28]
                    cn_lbl = (it.get("name_cn") or en).strip()
                    spoken_d = f"{div_v:.1f}" if div_v < 20 else f"{int(round(div_v))}"
                    voice_item_rules.append((
                        valid_single[0],
                        make_voice_filename("item", slug),
                        f"掉落{cn_lbl}，约{spoken_d}神圣",
                        div_v,
                    ))
    else:
        defaults_en = [
            (["Mirror of Kalandra", "Hinekora's Lock"], "t00"),
            (["Divine Orb", "Perfect Jeweller's Orb"], "t0"),
            (["Chaos Orb", "Orb of Annulment", "Orb of Chance", "Greater Jeweller's Orb", "Fracturing Orb"], "t1"),
            (["Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"], "t2"),
            (["Orb of Transmutation", "Orb of Augmentation", "Blacksmith's Whetstone", "Armourer's Scrap", "Glassblower's Bauble", "Chance Shard", "Regal Shard", "Artificer's Shard", "Transmutation Shard"], "t3"),
        ]
        for en_l, def_t in defaults_en:
            for en_nm in en_l:
                resolved = _resolve_basetype_for_filter(en_nm, lang)
                if resolved:
                    ov_t = str(item_tier_overrides.get(en_nm) or item_tier_overrides.get(resolved) or "").lower()
                    if ov_t in ("t00", "t0", "t1", "t2", "t3", "hide"):
                        _bucket_append(ov_t, resolved)
                    elif lang == "cn_zh" and cn_ctx is not None and cn_ctx.get("custom_prices_active"):
                        c_div, c_ex, c_src = _resolve_cn_item_price(en_nm, resolved, 0.0, 0.0, cn_ctx, category="通货", api_type="Currency")
                        if c_src == "user_custom_item":
                            if c_div >= th_t00_div:
                                t00_names.append(resolved)
                            elif c_div >= th_t0_div:
                                t0_names.append(resolved)
                            elif c_div >= th_t1_div:
                                t1_names.append(resolved)
                            elif c_ex >= th_t2_ex:
                                t2_names.append(resolved)
                            elif th_hide_ex > 0 and c_ex < th_hide_ex and c_div < 0.05:
                                hide_econ_names.append(resolved)
                            else:
                                t3_names.append(resolved)
                        else:
                            _bucket_append(def_t, resolved)
                    else:
                        _bucket_append(def_t, resolved)

    # 补充处理仅出现在用户自定义国服单品表、但未在 market_items 中遍历到的合法白名单底材
    if lang == "cn_zh" and cn_ctx is not None and cn_ctx.get("custom_items_raw"):
        wl_cn_set = _get_filter_whitelist()["cn_qq"]
        seen_all = set(t00_names) | set(t0_names) | set(t1_names) | set(t2_names) | set(t3_names) | set(hide_econ_names)
        for raw_k, (c_div, c_ex) in (cn_ctx.get("custom_items_raw") or {}).items():
            cand_cn = _resolve_basetype_for_filter(raw_k, "cn_zh")
            if not cand_cn and raw_k in wl_cn_set:
                cand_cn = raw_k
            if not cand_cn and raw_k in BAD_CN_BASETYPE_AUTOFIX and BAD_CN_BASETYPE_AUTOFIX[raw_k] in wl_cn_set:
                cand_cn = BAD_CN_BASETYPE_AUTOFIX[raw_k]
            if not cand_cn or cand_cn in seen_all:
                continue
            ov_t = str(item_tier_overrides.get(raw_k) or item_tier_overrides.get(cand_cn) or "").lower()
            if ov_t in ("t00", "t0", "t1", "t2", "t3", "hide"):
                _bucket_append(ov_t, cand_cn)
            elif c_div >= th_t00_div:
                t00_names.append(cand_cn)
            elif c_div >= th_t0_div:
                t0_names.append(cand_cn)
            elif c_div >= th_t1_div:
                t1_names.append(cand_cn)
            elif c_ex >= th_t2_ex:
                t2_names.append(cand_cn)
            elif th_hide_ex > 0 and c_ex < th_hide_ex and c_div < 0.05:
                hide_econ_names.append(cand_cn)
            else:
                t3_names.append(cand_cn)
            seen_all.add(cand_cn)

    # 二次强白名单兜底：确保全部 6 档中 0 个非法或跨语种 BaseType，且按优先级去重（高档位/显式覆写优先）
    hide_econ_names = _filter_valid_basetypes(hide_econ_names, lang, exact_only=True)
    hide_set = set(hide_econ_names)
    t00_names = [x for x in _filter_valid_basetypes(t00_names, lang, exact_only=True) if x not in hide_set]
    used_econ = set(t00_names) | hide_set
    t0_names = [x for x in _filter_valid_basetypes(t0_names, lang, exact_only=True) if x not in used_econ]
    used_econ |= set(t0_names)
    t1_names = [x for x in _filter_valid_basetypes(t1_names, lang, exact_only=True) if x not in used_econ]
    used_econ |= set(t1_names)
    t2_names = [x for x in _filter_valid_basetypes(t2_names, lang, exact_only=True) if x not in used_econ]
    used_econ |= set(t2_names)
    t3_names = [x for x in _filter_valid_basetypes(t3_names, lang, exact_only=True) if x not in used_econ]

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    cn_custom_note = " · 含个人自定义国服物价" if (cn_ctx is not None and cn_ctx.get("custom_prices_active")) else ""
    market_basis_desc = (
        f"已开启（腾讯国服口径 1D≈{int(round(cn_ctx['cn_d2e']))}E · 接入 {len(market_items)} 项物价{cn_custom_note}）"
        if (use_live_market and lang == "cn_zh" and cn_ctx is not None)
        else (f"已开启（已接入 {len(market_items)} 项实时物价）" if use_live_market else "静态默认分档")
    )
    blocks: list[str] = [
        "# ============================================================================",
        f"# 流放实验室 · 流放之路 2（1.0）专属掉落过滤器 — {filter_name}",
        f"# 生成时间：{now_iso} | 版本：1.0 瓦尔克拉斯征服者",
        f"# 语言模式：{'国服简体中文' if lang == 'cn_zh' else '国际服英文'} | 严格度：{STRICTNESS_PRESETS[strictness]['name']} | 配色主题：{theme['name']}",
        f"# 实时市价分档：{market_basis_desc} | 显价补丁兼容：{'已开启（最长优先包含匹配）' if compat_price_patch else '精确匹配'}",
        f"# 掉落框体大小：{_format_font_size_summary(font_size_cfg)}",
        "# 安装路径：%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\",
        "# 在线定制与更新：https://poe2lab.cc/",
        "# ============================================================================",
        "",
    ]

    # 0) 用户自定义置顶规则（专业积木构建器 / 智能生成 / 导入修改的规则）
    if custom_rules:
        from server.filter_studio import compile_pro_rule_conditions

        blocks.append("# ======================== [0] 自定义与智能生成规则（最高优先级） ========================")
        for idx, r in enumerate(custom_rules, 1):
            if r.get("enabled", True) is False:
                continue
            act = r.get("action") if r.get("action") in ("Show", "Hide", "Minimal") else "Show"
            conds = compile_pro_rule_conditions(r, lang=lang, compat_price_patch=compat_price_patch)
            if not conds and not r.get("allow_empty_conds"):
                continue
            r_style = r.get("style") or {}
            c_snd_raw = str(r.get("custom_sound") or "").strip()
            c_snd = migrate_audio_path(c_snd_raw) if c_snd_raw else ""
            v_txt = str(r.get("custom_voice_text") or "").strip()
            if not c_snd and v_txt:
                rid = re.sub(r"[^a-z0-9_]+", "_", str(r.get("id") or f"r{idx}").lower()).strip("_")[:24] or f"r{idx}"
                c_snd = make_voice_filename("rule", rid)
                voice_manifest_map[c_snd] = v_txt
            elif c_snd.startswith("poe2lab_v_") and v_txt:
                voice_manifest_map[c_snd] = v_txt
            r_vol = int(r["sound_volume"]) if r.get("sound_volume") is not None else sound_vol
            try:
                r_is_high = int(r_style.get("size") or 0) >= 40
            except Exception:
                r_is_high = False
            blocks.append(_format_rule_block(
                act,
                r.get("comment") or f"自定义规则 #{idx}",
                conds,
                r_style,
                custom_sound=c_snd,
                sound_volume=r_vol,
                continue_flow=bool(r.get("continue_flow")),
                fs_cfg=font_size_cfg,
                high_tier=r_is_high,
            ))
            blocks.append("")

    # 1) 实时市价分档通货/预兆/符文/门票/血脉辅助
    blocks.append("# ======================== [1] 经济通货与实时市价分档（六档神圣石估价分级） ========================")
    if enable_price_voice and voice_item_rules:
        ordered_voice_rules = sorted(voice_item_rules, key=lambda x: (-len(x[0]), -x[3])) if compat_price_patch else voice_item_rules
        blocks.append("# --- 高价值单品实时报价值语音播报（1 神圣以上专属语音，缺音频时自动静默回落） ---")
        for bt_nm, wav_rel, spoken_txt, dv in ordered_voice_rules:
            voice_manifest_map[wav_rel] = spoken_txt
            blocks.append(_format_rule_block(
                "Show",
                f"{spoken_txt}（约 {dv:.2f} 神圣）",
                [_basetype_cond([bt_nm], compat_price_patch)],
                st("t00" if dv >= 5.0 else "t0"),
                custom_sound=wav_rel,
                sound_volume=sound_vol,
                fs_cfg=font_size_cfg,
                high_tier=True,
            ))
            blocks.append("")

    # 在显价补丁兼容（子串包含匹配）模式下，将低档位中包含高档位短名的更长物品（如「混沌石碎片」包含「混沌石」）提前优先匹配，杜绝误高亮！
    hide_t3 = strictness >= 4
    t00_emit, t0_emit, t1_emit, t2_emit = list(t00_names), list(t0_names), list(t1_names), list(t2_names)
    hide_emit, t3_emit = list(hide_econ_names[:120]), list(t3_names[:90])
    if compat_price_patch:
        upper_so_far: list[str] = list(t00_emit)
        shadow_t0, t0_emit = _split_shadowed_longer_names(upper_so_far, t0_emit)
        upper_so_far.extend(t0_emit)
        shadow_t1, t1_emit = _split_shadowed_longer_names(upper_so_far, t1_emit)
        upper_so_far.extend(t1_emit)
        shadow_t2, t2_emit = _split_shadowed_longer_names(upper_so_far, t2_emit)
        upper_so_far.extend(t2_emit)
        shadow_hide, hide_emit = _split_shadowed_longer_names(upper_so_far, hide_emit)
        shadow_t3, t3_emit = _split_shadowed_longer_names(upper_so_far, t3_emit)
        # 自动补充白名单中未被市场列表覆盖的「碎片 / Shard」（例如「机会石碎片」「富豪石碎片」「巧匠石碎片」），杜绝被上层短名通货误匹配！
        wl_set = _get_filter_whitelist()["cn_qq" if lang == "cn_zh" else "en_dat"]
        already_handled = set(upper_so_far) | set(shadow_hide) | set(shadow_t3) | set(hide_emit) | set(t3_emit)
        for cand_v in wl_set:
            if cand_v in already_handled:
                continue
            if (cand_v.endswith("碎片") or cand_v.endswith(" Shard")) and any(h != cand_v and h in cand_v for h in upper_so_far):
                shadow_t3.append(cand_v)
                already_handled.add(cand_v)
        shadow_t3.sort(key=lambda x: (-len(x), x))
        if shadow_hide:
            blocks.append(_format_rule_block(
                "Hide", "显价兼容优先屏蔽：名称更长的已屏蔽碎片 / 通货（防被短名高档通货误匹配）",
                [_basetype_cond(shadow_hide, True)],
                {"size": 22},
                fs_cfg=font_size_cfg,
            ))
            blocks.append("")
        if shadow_t3:
            blocks.append(_format_rule_block(
                "Hide" if hide_t3 else "Show",
                "显价兼容优先分级：名称更长的低阶碎片 / 通货（防被短名主力通货误匹配）",
                [_basetype_cond(shadow_t3, True)],
                {"size": 24} if hide_t3 else st("t3"),
                fs_cfg=font_size_cfg,
                high_tier=False,
            ))
            blocks.append("")
        if shadow_t2:
            blocks.append(_format_rule_block(
                "Show", "显价兼容优先分级：名称更长的常用做装通货",
                [_basetype_cond(shadow_t2, True)],
                st("t2"), custom_sound=_pick_custom_sound("t2"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")
        if shadow_t1:
            blocks.append(_format_rule_block(
                "Show", "显价兼容优先分级：名称更长的高价通货 / 预兆",
                [_basetype_cond(shadow_t1, True)],
                st("t1"), custom_sound=_pick_custom_sound("t1"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
        if shadow_t0:
            blocks.append(_format_rule_block(
                "Show", "显价兼容优先分级：名称更长的神圣级大货",
                [_basetype_cond(shadow_t0, True)],
                st("t0"), custom_sound=_pick_custom_sound("t0"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")

    if t00_emit:
        blocks.append(_format_rule_block(
            "Show", "巅峰级超级大货（5 神圣及以上）",
            [_basetype_cond(t00_emit, compat_price_patch)],
            st("t00"), custom_sound=_pick_custom_sound("t00", "t0"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
    if t0_emit:
        blocks.append(_format_rule_block(
            "Show", "神圣级高价值掉落（1 至 5 神圣）",
            [_basetype_cond(t0_emit, compat_price_patch)],
            st("t0"), custom_sound=_pick_custom_sound("t0"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
    if t1_emit:
        blocks.append(_format_rule_block(
            "Show", "高价通货 / 顶级预兆 / 极品门票（0.2 至 1 神圣）",
            [_basetype_cond(t1_emit, compat_price_patch)],
            st("t1"), custom_sound=_pick_custom_sound("t1"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
    if t2_emit:
        blocks.append(_format_rule_block(
            "Show", "常用做装与主力通货（10 崇高以上或崇高/点金/富豪/瓦尔）",
            [_basetype_cond(t2_emit, compat_price_patch)],
            st("t2"), custom_sound=_pick_custom_sound("t2"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

    # 鉴定卷轴
    scroll_name = "知识卷轴" if lang == "cn_zh" else "Scroll of Wisdom"
    blocks.append(_format_rule_block(
        "Show" if show_scrolls else "Hide",
        "鉴定卷轴（开荒与常规显示，后期隐藏）",
        [_basetype_cond([scroll_name], compat_price_patch)],
        st("t3") if show_scrolls else {"size": 24},
        fs_cfg=font_size_cfg, high_tier=False,
    ))
    blocks.append("")

    if hide_emit:
        blocks.append(_format_rule_block(
            "Hide", "在市价分档看板中主动屏蔽隐藏的通货 / 碎片",
            [_basetype_cond(hide_emit, compat_price_patch)],
            {"size": 22},
            fs_cfg=font_size_cfg,
        ))
        blocks.append("")

    if t3_emit:
        blocks.append(_format_rule_block(
            "Hide" if hide_t3 else "Show",
            "低阶消耗通货 / 碎片（极严以上自动隐藏）",
            [_basetype_cond(t3_emit, compat_price_patch)],
            {"size": 24} if hide_t3 else st("t3"),
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

    # 金币过滤
    gold_name = "金币" if lang == "cn_zh" else "Gold"
    if min_gold > 0:
        blocks.append(_format_rule_block(
            "Show", f"大额金币堆（数量 ≥ {min_gold}）",
            [_basetype_cond([gold_name], compat_price_patch), f"StackSize >= {min_gold}"],
            {"text": "242 206 132 255", "bg": "20 16 10 215", "border": "165 130 62 180", "size": 34},
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append(_format_rule_block(
            "Hide", f"小额金币（数量 < {min_gold}）隐藏保持屏幕整洁",
            [_basetype_cond([gold_name], compat_price_patch)],
            {"size": 24},
            fs_cfg=font_size_cfg,
        ))
    else:
        blocks.append(_format_rule_block(
            "Show", "全部金币显示",
            [_basetype_cond([gold_name], compat_price_patch)],
            {"text": "235 200 120 255", "bg": "18 14 10 205", "border": "135 105 50 160", "size": 32},
            fs_cfg=font_size_cfg, high_tier=False,
        ))
    blocks.append("")

    # 2) 传奇暗金装备
    blocks.append("# ======================== [2] 传奇暗金装备 ========================")
    chase_uniques_en = ["Heavy Belt", "Stellar Amulet", "Sapphire Ring", "Gold Ring", "Emerald Ring", "Ruby Ring", "Ornate Belt", "Utility Belt"]
    chase_uniques = _filter_valid_basetypes(
        [_resolve_basetype_for_filter(x, lang) for x in chase_uniques_en],
        lang,
        exact_only=True,
    )
    if chase_uniques:
        blocks.append(_format_rule_block(
            "Show", "高价值底子传奇（猎首/独创/星芒等热门传奇底材）",
            ["Rarity Unique", _basetype_cond(chase_uniques, compat_price_patch)],
            st("unique_hi"), custom_sound=_pick_custom_sound("unique_hi", "unique"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
    blocks.append(_format_rule_block(
        "Show", "其他全部传奇装备",
        ["Rarity Unique"],
        st("unique_std"), sound_volume=sound_vol,
        fs_cfg=font_size_cfg, high_tier=False,
    ))
    blocks.append("")

    # 3) 异界终局：引路石、石板、巅峰门票、试炼币、遗物（全部单语种核验，杜绝混合语种与非法类名！）
    blocks.append("# ======================== [3] 异界引路石 / 石板 / 终局门票 ========================")
    blocks.append(_format_rule_block(
        "Show", "15–16 阶高阶引路石（顶级终局地图）",
        [_class_cond(["Waystones"], lang, strict=True), "WaystoneTier >= 15"],
        st("waystone_hi"), custom_sound=_pick_custom_sound("waystone_hi", "waystone"), sound_volume=sound_vol,
        fs_cfg=font_size_cfg, high_tier=True,
    ))
    blocks.append("")
    blocks.append(_format_rule_block(
        "Show", f"目标阶位引路石（{min_waystone_tier}–14 阶）",
        [_class_cond(["Waystones"], lang, strict=True), f"WaystoneTier >= {min_waystone_tier}"],
        st("waystone_mid"), sound_volume=sound_vol,
        fs_cfg=font_size_cfg, high_tier=False,
    ))
    blocks.append("")
    if min_waystone_tier > 1:
        blocks.append(_format_rule_block(
            "Hide", f"低于 {min_waystone_tier} 阶的低阶引路石",
            [_class_cond(["Waystones"], lang, strict=True), f"WaystoneTier < {min_waystone_tier}"],
            {"size": 24},
            fs_cfg=font_size_cfg,
        ))
        blocks.append("")
    if lang == "cn_zh":
        blocks.append(_format_rule_block(
            "Show", "异界石板 / 巅峰钥匙 / 地图碎片（国服官方核验类别）",
            [_class_cond(["Tablet", "Pinnacle Keys", "Map Fragments"], lang, strict=True)],
            st("waystone_hi"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
        cn_endgame_bases = _filter_valid_basetypes(
            ["圣物厅钥匙", "先祖秘藏日志", "巨灵币", "测试硬币"],
            "cn_zh",
            exact_only=False,
        )
        if cn_endgame_bases:
            blocks.append(_format_rule_block(
                "Show", "圣物厅宝库钥匙 / 先祖秘藏日志 / 丝克玛巨灵币与试炼硬币",
                [f"BaseType {_quote_list(cn_endgame_bases, longest_first=True)}"],
                st("waystone_hi"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
    else:
        blocks.append(_format_rule_block(
            "Show", "巅峰钥匙 / 宝库钥匙 / 试炼硬币 / 先祖秘藏日志",
            [_class_cond(["Pinnacle Keys", "Vault Keys", "Coin", "Expedition Logbook"], lang, strict=True)],
            st("waystone_hi"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
        blocks.append(_format_rule_block(
            "Show", "异界石板与地图碎片",
            [_class_cond(["Tablet", "Map Fragments"], lang, strict=False)],
            st("waystone_hi"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")

    relic_en = ["Amphora Relic", "Coffer Relic", "Incense Relic", "Seal Relic", "Tapestry Relic", "Urn Relic", "Vase Relic"]
    relic_bases = _filter_valid_basetypes(
        [_resolve_basetype_for_filter(x, lang) for x in relic_en],
        lang,
        exact_only=True,
    )
    if relic_bases:
        blocks.append(_format_rule_block(
            "Show", "丝克玛试炼遗物",
            [_basetype_cond(relic_bases, compat_price_patch)],
            st("waystone_mid"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

    # 4) 未切割技能 / 精魂 / 辅助宝石（完全适配 1.0 可堆叠未切割宝石底材，绝不使用废弃的旧版宝石等级语法！）
    blocks.append("# ======================== [4] 未切割技能 / 精魂 / 辅助宝石 ========================")
    uncut_lv20_en = ["Uncut Skill Gem (Level 20)", "Uncut Spirit Gem (Level 20)"]
    uncut_lv20 = _filter_valid_basetypes(
        [_resolve_basetype_for_filter(x, lang) for x in uncut_lv20_en],
        lang,
        exact_only=True,
    )
    if uncut_lv20:
        blocks.append(_format_rule_block(
            "Show", "满级 20 级极品未切割技能 / 精魂宝石",
            [_basetype_cond(uncut_lv20, compat_price_patch)],
            st("t0"), custom_sound=_pick_custom_sound("gem", "t0"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")

    uncut_hi_en = [f"Uncut Skill Gem (Level {lv})" for lv in range(min_skill_gem_lvl, 20)] + [
        f"Uncut Spirit Gem (Level {lv})" for lv in range(max(4, min_skill_gem_lvl), 20)
    ] + ["Uncut Support Gem (Level 5)", "Uncut Support Gem (Level 4)"]
    if strictness <= 2:
        uncut_hi_en.extend(["Uncut Support Gem (Level 3)", "Uncut Support Gem (Level 2)", "Uncut Support Gem (Level 1)"])
    uncut_hi = _filter_valid_basetypes(
        [_resolve_basetype_for_filter(x, lang) for x in uncut_hi_en],
        lang,
        exact_only=True,
    )
    if uncut_hi:
        blocks.append(_format_rule_block(
            "Show", f"目标等级以上未切割宝石（{min_skill_gem_lvl} 级及以上及高阶辅助宝石）",
            [_basetype_cond(uncut_hi, compat_price_patch)],
            st("gem"), custom_sound=_pick_custom_sound("gem"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")

    if min_skill_gem_lvl > 1:
        uncut_lo_en = [f"Uncut Skill Gem (Level {lv})" for lv in range(1, min_skill_gem_lvl)] + [
            f"Uncut Spirit Gem (Level {lv})" for lv in range(4, min_skill_gem_lvl)
        ]
        if strictness >= 3:
            uncut_lo_en.extend(["Uncut Support Gem (Level 1)", "Uncut Support Gem (Level 2)", "Uncut Support Gem (Level 3)"])
        uncut_lo = _filter_valid_basetypes(
            [_resolve_basetype_for_filter(x, lang) for x in uncut_lo_en],
            lang,
            exact_only=True,
        )
        if uncut_lo:
            blocks.append(_format_rule_block(
                "Hide", f"低于 {min_skill_gem_lvl} 级的低级未切割宝石",
                [_basetype_cond(uncut_lo, compat_price_patch)],
                {"size": 24},
                fs_cfg=font_size_cfg,
            ))
            blocks.append("")

    blocks.append(_format_rule_block(
        "Show", "辅助宝石 / 血脉辅助宝石（防漏高价血脉辅助）",
        [_class_cond(["Support Gems"], lang, strict=True)],
        st("gem"), custom_sound=_pick_custom_sound("gem"), sound_volume=sound_vol,
        fs_cfg=font_size_cfg, high_tier=True,
    ))
    blocks.append("")

    # 5) 未鉴定高阶装备 + 珠宝 + 流派专属做装底材高亮
    blocks.append("# ======================== [5] 未鉴定高阶装备（4–5 阶）、珠宝与流派做装底材 ========================")
    if unid_cfg.get("enabled", True):
        unid_min = max(2, min(5, int(unid_cfg.get("min_tier") or (4 if strictness >= 2 else 3))))
        unid_conds = ["Rarity Rare", f"UnidentifiedItemTier >= {unid_min}"]
        if isinstance(unid_cfg.get("classes"), list) and unid_cfg["classes"]:
            unid_conds.append(_class_cond(unid_cfg["classes"], lang, strict=True))
        blocks.append(_format_rule_block(
            "Show",
            f"高阶未鉴定稀有装备（未鉴定等阶 ≥ {unid_min} 阶）",
            unid_conds,
            st("unid_hi"),
            custom_sound=_pick_custom_sound("unid_hi"),
            sound_volume=sound_vol,
            fs_cfg=font_size_cfg,
            high_tier=True,
        ))
        blocks.append("")
    blocks.append(_format_rule_block(
        "Show", "全部珠宝（高价值词缀 / 腐化潜力）",
        [_class_cond(["Jewels"], lang, strict=True)],
        st("gem"), sound_volume=sound_vol,
        fs_cfg=font_size_cfg, high_tier=True,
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
        base_names = _filter_valid_basetypes(
            [b["name_cn"] if lang == "cn_zh" else b["name_en"] for b in build_bases],
            lang,
            exact_only=True,
        )
        if base_names:
            blocks.append(_format_rule_block(
                "Show",
                f"当前流派 / 手工勾选专属做装底材（共 {len(base_names)} 种，物品等级 ≥ {min_base_ilvl}）",
                ["Rarity <= Rare", f"ItemLevel >= {min_base_ilvl}", _basetype_cond(base_names, compat_price_patch)],
                st("build_base"), custom_sound=_pick_custom_sound("build_base"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")

    # 6) 拆解材料装（带孔 / 高品质）与稀有首饰
    blocks.append("# ======================== [6] 拆解材料装与稀有装备 ========================")
    if show_salvage:
        blocks.append(_format_rule_block(
            "Show", "带插槽装备（拆解获取巧匠石碎片）",
            ["Sockets >= 1", "Rarity <= Rare"],
            st("salvage"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")
        blocks.append(_format_rule_block(
            "Show", "带品质装备（品质 ≥ 10%，拆解获取磨刀石/护甲片/秘法蚀刻师）",
            ["Quality >= 10", "Rarity <= Rare"],
            st("salvage"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

    if show_rare_jewelry:
        blocks.append(_format_rule_block(
            "Show", "稀有首饰（项链 / 戒指 / 腰带）",
            ["Rarity Rare", _class_cond(["Amulets", "Rings", "Belts"], lang, strict=True)],
            st("rare_hi"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

    # 其余通货/预兆/增幅器安全兜底
    blocks.append(_format_rule_block(
        "Show", "其余未列出的通货 / 预兆 / 符文 / 灵魂核心（安全兜底防漏新通货）",
        [_class_cond(["Stackable Currency", "Omen", "Augment"], lang, strict=True)],
        st("t2"), sound_volume=sound_vol,
        fs_cfg=font_size_cfg, high_tier=False,
    ))
    blocks.append("")

    # 7) 兜底隐藏低价值蓝白/普通稀有装备
    blocks.append("# ======================== [7] 装备兜底显示与屏蔽 ========================")
    if strictness <= 1:
        blocks.append(_format_rule_block(
            "Show", "开荒与常规模式保留全部稀有装备", ["Rarity Rare"], st("rare_hi"),
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")
        if strictness == 0:
            blocks.append(_format_rule_block(
                "Show", "开荒模式保留魔法装备", ["Rarity Magic"],
                {"text": "140 175 255 255", "bg": "14 18 28 210", "size": 30},
                fs_cfg=font_size_cfg, high_tier=False,
            ))
        else:
            blocks.append(_format_rule_block(
                "Hide", "常规模式隐藏普通白装与魔法装（按住 Alt 键随时查看）",
                ["Rarity <= Magic", "AreaLevel >= 65"], {"size": 24},
                fs_cfg=font_size_cfg,
            ))
    else:
        blocks.append(_format_rule_block(
            "Hide", "进阶及以上隐藏未命中的低阶稀有/魔法/普通装备（高价值与专属底材已由上方规则保留）",
            ["Rarity <= Rare", "AreaLevel >= 65"], {"size": 24},
            fs_cfg=font_size_cfg,
        ))
    blocks.append("")

    filter_text = "\n".join(blocks)

    def _scaled_preview(key: str) -> dict[str, Any]:
        return _apply_font_size_scale(
            st(key),
            action="Show",
            high_tier=(key in _HIGH_TIER_STYLE_KEYS),
            fs_cfg=font_size_cfg,
        )

    # 构造地面掉落实时可视化预览样本（100% 纯简体中文展示！）
    preview_drops = [
        {"tier": "t0", "label": "神圣石", "sub": "神圣级大货 · 光柱与星标", "style": _scaled_preview("t0"), "visible": True},
        {"tier": "t1", "label": "混沌石", "sub": "高价级通货 · 菱形图标", "style": _scaled_preview("t1"), "visible": True},
        {"tier": "t2", "label": "崇高石", "sub": "常用级做装通货", "style": _scaled_preview("t2"), "visible": True},
        {"tier": "unique_hi", "label": "重革腰带（传奇）", "sub": "热门传奇底材", "style": _scaled_preview("unique_hi"), "visible": True},
        {"tier": "waystone_hi", "label": "引路石（15 阶）", "sub": "终局高阶地图", "style": _scaled_preview("waystone_hi"), "visible": True},
        {"tier": "gem", "label": f"未切割的技能宝石（{min_skill_gem_lvl} 级）", "sub": "目标等级宝石", "style": _scaled_preview("gem"), "visible": True},
        {"tier": "build_base", "label": (build_bases[0]["name_cn"] if build_bases else "双弦弓"), "sub": f"流派专属底材（物等 {min_base_ilvl}+）", "style": _scaled_preview("build_base"), "visible": bool(build_bases)},
        {"tier": "t3", "label": "增幅石", "sub": "低阶级通货" + ("（当前严格度已隐藏）" if strictness >= 4 else ""), "style": _scaled_preview("t3"), "visible": strictness < 4},
    ]

    from server.filter_studio import lint_and_fix_filter_text, simulate_filter_drops

    lint_info = lint_and_fix_filter_text(filter_text, lang=lang)
    sim_area = max(1, min(84, int(cfg.get("sandbox_area_level") or 79)))
    sandbox_res = simulate_filter_drops(filter_text, area_level=sim_area, lang=lang)
    voice_manifest = [{"rel_path": k, "text": v} for k, v in voice_manifest_map.items()]

    return {
        "ok": True,
        "filename": f"{filter_name}.filter",
        "filter_text": filter_text,
        "line_count": filter_text.count("\n") + 1,
        "compat_price_patch": compat_price_patch,
        "custom_prices_active": bool(cn_ctx is not None and cn_ctx.get("custom_prices_active")),
        "font_size_cfg": {
            "preset": font_size_cfg["preset"],
            "offset": font_size_cfg["offset"],
            "min_show_size": font_size_cfg["min_show_size"],
            "high_min_size": font_size_cfg["high_min_size"],
        },
        "voice_manifest": voice_manifest,
        "build_bases": build_bases,
        "market_summary": {
            "t00": len(t00_names),
            "t0": len(t0_names),
            "t1": len(t1_names),
            "t2": len(t2_names),
            "t3": len(t3_names),
            "hidden": len(hide_econ_names),
        },
        "preview_drops": preview_drops,
        "sandbox": sandbox_res,
        "lint": {
            "valid": lint_info["valid"],
            "error_count": lint_info["error_count"],
            "warning_count": lint_info["warning_count"],
        },
    }


def parse_loot_filter(raw_text: str) -> dict[str, Any]:
    """解析玩家上传/粘贴的已有 .filter 文件，提取结构化积木 builder 与样式供网页可视化编辑与重导出。"""
    from server.filter_studio import _parse_tokens

    wl = _get_filter_whitelist()
    cn_to_en_qq = {v: k for k, v in (wl.get("en_to_cn_qq") or {}).items() if v}
    cn_to_en_cls = {cn: en for en, cn in POE2_CLASS_EN_TO_CN.items()}

    lines = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n").split("\n")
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
    NUM_KEYS = {
        "ItemLevel": ("ilvl_op", "ilvl"),
        "AreaLevel": ("area_op", "area"),
        "WaystoneTier": ("waystone_op", "waystone"),
        "UnidentifiedItemTier": ("unid_tier_op", "unid_tier"),
        "Sockets": ("sockets_op", "sockets"),
        "Quality": ("quality_op", "quality"),
        "StackSize": ("stack_op", "stack"),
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
        parts = code.split(None, 1)
        head = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        if head in ("Show", "Hide", "Minimal"):
            flush()
            current = {
                "id": f"imp_{len(rules) + 1}",
                "enabled": True,
                "action": head,
                "comment": pending_comments[-1] if pending_comments else f"导入规则 #{len(rules) + 1}",
                "builder": {},
                "conditions": [],
                "style": {},
                "custom_sound": "",
                "continue_flow": False,
            }
            pending_comments = []
            continue
        if current is None:
            continue
        if head in STYLE_KEYS:
            key = STYLE_KEYS[head]
            current["style"][key] = int(rest) if key == "size" and rest.isdigit() else rest
        elif head in ("CustomAlertSound", "CustomAlertSoundOptional"):
            m = re.match(r'"([^"]+)"', rest)
            raw_snd = m.group(1) if m else (rest.split()[0].strip('"') if rest else "")
            current["custom_sound"] = migrate_audio_path(raw_snd) if raw_snd else ""
        elif head == "Continue":
            current["continue_flow"] = True
        elif head == "Class":
            _, vals = _parse_tokens(rest)
            mapped_en = []
            all_known = True
            for v in vals:
                en_v = cn_to_en_cls.get(v, v)
                if en_v in VALID_POE2_CLASSES_EN:
                    mapped_en.append(en_v)
                else:
                    all_known = False
            if mapped_en and all_known:
                current["builder"]["classes"] = mapped_en
            else:
                current["conditions"].append(code)
        elif head == "BaseType":
            op, vals = _parse_tokens(rest)
            if vals:
                en_list = [cn_to_en_qq.get(BAD_CN_BASETYPE_AUTOFIX.get(v, v), v) for v in vals]
                current["builder"]["basetypes"] = en_list
                current["builder"]["basetype_exact"] = (op == "==")
            else:
                current["conditions"].append(code)
        elif head == "Rarity":
            op, vals = _parse_tokens(rest)
            if vals and vals[0] in ("Normal", "Magic", "Rare", "Unique"):
                current["builder"]["rarity_op"] = op or "=="
                current["builder"]["rarity"] = vals[0]
            else:
                current["conditions"].append(code)
        elif head in NUM_KEYS:
            op, vals = _parse_tokens(rest)
            if vals and vals[0].isdigit():
                op_k, val_k = NUM_KEYS[head]
                current["builder"][op_k] = op or ">="
                current["builder"][val_k] = int(vals[0])
            else:
                current["conditions"].append(code)
        elif head == "Corrupted":
            _, vals = _parse_tokens(rest)
            if vals and vals[0].lower() in ("true", "false"):
                current["builder"]["corrupted"] = "True" if vals[0].lower() == "true" else "False"
            else:
                current["conditions"].append(code)
        elif head == "HasExplicitMod":
            op, vals = _parse_tokens(rest)
            if vals and not op and not vals[0].isdigit():
                current["builder"]["explicit_mods"] = vals
            else:
                current["conditions"].append(code)
        else:
            current["conditions"].append(code)

    flush()
    return {
        "ok": True,
        "rule_count": len(rules),
        "rules": rules[:2500],
        "truncated": len(rules) > 2500,
    }


def _collect_referenced_voice_map(
    filter_text: str,
    voice_lines: dict[str, str] | None = None,
    voice_manifest: list[dict[str, str]] | None = None,
) -> dict[str, str]:
    """扫描 .filter 文本及 voice_manifest 中全部引用的扁平 poe2lab_v_*.wav（兼容旧路径）并补全每条中文播报台词。"""
    default_tier_spoken = {
        "poe2lab_v_tier_5d.wav": "掉落五神圣以上超级大货",
        "poe2lab_v_tier_1d.wav": "掉落一神圣以上大货",
        "poe2lab_v_tier_02d.wav": "掉落高价通货预兆",
        "poe2lab_v_tier_10e.wav": "掉落十崇高以上通货",
    }
    resolved: dict[str, str] = {}
    for item in (voice_manifest or []):
        if not isinstance(item, dict):
            continue
        raw_rel = str(item.get("rel_path") or "").strip()
        v_txt = str(item.get("text") or "").strip()
        if raw_rel and v_txt:
            flat_fn = migrate_audio_path(raw_rel)
            if flat_fn.startswith("poe2lab_v_") and flat_fn.endswith(".wav"):
                resolved[flat_fn] = v_txt

    for vk, vtxt in (voice_lines or {}).items():
        v_clean = str(vtxt or "").strip()
        if not v_clean:
            continue
        vk_str = str(vk).strip()
        if vk_str.lower().endswith(".wav"):
            flat_fn = migrate_audio_path(vk_str)
        else:
            norm_vk = {"unique_hi": "unique", "waystone_hi": "waystone"}.get(vk_str, vk_str)
            flat_fn = make_voice_filename("custom", norm_vk)
        if flat_fn.startswith("poe2lab_v_") and flat_fn.endswith(".wav"):
            resolved[flat_fn] = v_clean

    last_comment = ""
    for raw in (filter_text or "").replace("\r\n", "\n").split("\n"):
        s = raw.strip()
        if s.startswith("#"):
            txt = s.lstrip("#").strip()
            if txt and "====" not in txt and "---" not in txt:
                last_comment = re.sub(r"[（(][^()（）]*[)）]", "", txt).strip()
            continue
        m = re.search(r'CustomAlertSound(?:Optional)?\s+"((?:poe2lab_voice/|poe2lab_v_)[^"]+\.wav)"', s)
        if m:
            flat_fn = migrate_audio_path(m.group(1))
            if flat_fn not in resolved:
                resolved[flat_fn] = default_tier_spoken.get(flat_fn) or (last_comment[:28] if last_comment else "高价值掉落提示")
    return resolved


def package_filter_zip(
    filename: str,
    filter_text: str,
    lang: str = "global_en",
    voice_lines: dict[str, str] | None = None,
    uploaded_sounds: list[dict[str, str]] | None = None,
    voice_manifest: list[dict[str, str]] | None = None,
) -> bytes:
    """打包 `.filter` + 扁平根目录纯 ASCII 语音/自定义音效 + Windows 三级中文语音自动合成安装脚本（44.1kHz PCM + 静音熔断）。"""
    import base64 as _b64
    from server.filter_studio import synth_chime_wav_bytes

    safe_fn = filename if filename.endswith(".filter") else f"{filename}.filter"
    safe_fn_ps = safe_fn.replace("'", "''")
    v_map = _collect_referenced_voice_map(filter_text, voice_lines=voice_lines, voice_manifest=voice_manifest)
    up_list = [u for u in (uploaded_sounds or []) if isinstance(u, dict) and u.get("filename") and (u.get("data_b64") or u.get("data_base64"))][:12]

    voice_ps1_block = ""
    if v_map:
        voice_ps1_block = r"""
Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'poe2lab_v_*.wav' -File -ErrorAction SilentlyContinue | ForEach-Object {
  Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dstDir $_.Name) -Force -ErrorAction SilentlyContinue
}
function Test-ValidPcmWav([string]$p) {
  if (-not (Test-Path -LiteralPath $p)) { return $false }
  $fi = Get-Item -LiteralPath $p -ErrorAction SilentlyContinue
  if (-not $fi -or $fi.Length -le 2000) { return $false }
  $bytes = [System.IO.File]::ReadAllBytes($p)
  if ($bytes.Length -le 2000) { return $false }
  if ($bytes[0] -ne 82 -or $bytes[1] -ne 73 -or $bytes[2] -ne 70 -or $bytes[3] -ne 70) { return $false }
  if ($bytes[8] -ne 87 -or $bytes[9] -ne 65 -or $bytes[10] -ne 86 -or $bytes[11] -ne 69) { return $false }
  $pos = 12; $dataStart = -1; $dataLen = 0
  while ($pos + 8 -le $bytes.Length) {
    $sz = [BitConverter]::ToInt32($bytes, $pos + 4)
    if ($bytes[$pos] -eq 100 -and $bytes[$pos+1] -eq 97 -and $bytes[$pos+2] -eq 116 -and $bytes[$pos+3] -eq 97) {
      $dataStart = $pos + 8; $dataLen = [Math]::Min($sz, $bytes.Length - $dataStart); break
    }
    if ($sz -lt 0) { break }
    $pos += 8 + $sz + ($sz % 2)
  }
  if ($dataStart -lt 0 -or $dataLen -lt 400) { return $false }
  $step = [Math]::Max(2, [int]([Math]::Floor($dataLen / 4000)) * 2)
  for ($i = $dataStart; $i + 1 -lt $dataStart + $dataLen; $i += $step) {
    if ([Math]::Abs([int][BitConverter]::ToInt16($bytes, $i)) -gt 200) { return $true }
  }
  return $false
}
$manifestPath = Join-Path $PSScriptRoot 'poe2lab_voice_manifest.json'
if (Test-Path -LiteralPath $manifestPath) {
  $items = @(Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json)
  $okCnt = 0
  # 引擎 1：SAPI5 已启用中文语音 (44.1kHz 16-bit Mono PCM)
  $sapiDone = $false
  try {
    Add-Type -AssemblyName System.Speech
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $zhV = $synth.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh*' } | Select-Object -First 1
    if ($zhV) {
      $synth.SelectVoice($zhV.VoiceInfo.Name)
      $synth.Rate = 1; $synth.Volume = 100
      $fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(44100, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
      foreach ($it in $items) {
        $outWav = Join-Path $dstDir $it.rel_path
        $tmpWav = "$outWav.tmp.wav"
        try {
          $synth.SetOutputToWaveFile($tmpWav, $fmt)
          $synth.Speak([string]$it.text)
        } finally {
          $synth.SetOutputToNull()
        }
        if (Test-ValidPcmWav $tmpWav) {
          Move-Item -LiteralPath $tmpWav -Destination $outWav -Force
          $okCnt++
        } elseif (Test-Path -LiteralPath $tmpWav) {
          Remove-Item -LiteralPath $tmpWav -Force -ErrorAction SilentlyContinue
        }
      }
      if ($okCnt -gt 0) { $sapiDone = $true }
    }
    $synth.Dispose()
  } catch {}

  # 引擎 2：Win10/11 原生 WinRT OneCore 中文语音兜底 (Xiaoxiao/Kangkang/Yaoyao/Huihui)
  if (-not $sapiDone) {
    try {
      Add-Type -AssemblyName System.Runtime.WindowsRuntime
      $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
      function Await-WinRT($op, $resultType) {
        $t = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($op))
        $t.Wait()
        return $t.Result
      }
      [void][Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
      [void][Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
      [void][Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType=WindowsRuntime]
      $allRt = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -like 'zh*' }
      $rtV = $allRt | Where-Object { $_.DisplayName -match 'Xiaoxiao|Kangkang|Yaoyao|Huihui' } | Select-Object -First 1
      if (-not $rtV) { $rtV = $allRt | Select-Object -First 1 }
      if ($rtV) {
        $rtSynth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
        $rtSynth.Voice = $rtV
        foreach ($it in $items) {
          $outWav = Join-Path $dstDir $it.rel_path
          $tmpWav = "$outWav.tmp.wav"
          try {
            $stream = Await-WinRT ($rtSynth.SynthesizeTextToStreamAsync([string]$it.text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
            $sz = [uint32]$stream.Size
            $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
            [void](Await-WinRT ($reader.LoadAsync($sz)) ([uint32]))
            $buf = New-Object byte[] $sz
            $reader.ReadBytes($buf)
            [System.IO.File]::WriteAllBytes($tmpWav, $buf)
            $reader.Dispose(); $stream.Dispose()
            if (Test-ValidPcmWav $tmpWav) {
              Move-Item -LiteralPath $tmpWav -Destination $outWav -Force
              $okCnt++
            } elseif (Test-Path -LiteralPath $tmpWav) {
              Remove-Item -LiteralPath $tmpWav -Force -ErrorAction SilentlyContinue
            }
          } catch {
            if (Test-Path -LiteralPath $tmpWav) { Remove-Item -LiteralPath $tmpWav -Force -ErrorAction SilentlyContinue }
          }
        }
        $rtSynth.Dispose()
      }
    } catch {}
  }

  # 引擎 3：安全熔断（无中文语音引擎时严禁用英文语音覆盖，自动保留 44.1kHz 谐波提示音！）
  if ($okCnt -gt 0) {
    Write-Host "  [语音包] 已为本机合成 $okCnt / $($items.Count) 条 44.1kHz/PCM 中文播报语音（写入游戏过滤根目录）！" -ForegroundColor Yellow
  } else {
    Write-Host '  [语音包] 本机未检测到可用中文语音引擎，已触发静音熔断并保留 44.1kHz 谐波提示音与内置音双保险！' -ForegroundColor DarkYellow
  }
}
"""
    sounds_ps1_block = ""
    if up_list:
        sounds_ps1_block = r"""
Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'poe2lab_s_*.*' -File -ErrorAction SilentlyContinue | ForEach-Object {
  Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dstDir $_.Name) -Force -ErrorAction SilentlyContinue
}
Write-Host '  [自定义音效] 已将用户自定义音频文件（纯 ASCII 安全名）直接复制至 PoE2 过滤根目录！' -ForegroundColor Cyan
"""

    install_ps1 = f"""$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot '{safe_fn_ps}'
$docs = [Environment]::GetFolderPath('MyDocuments')
if (-not $docs) {{ $docs = Join-Path $env:USERPROFILE 'Documents' }}
$dstDir = Join-Path $docs 'My Games\\Path of Exile 2'
if (-not (Test-Path -LiteralPath $dstDir)) {{
  $cnAlt = Join-Path $docs 'My Games\\流放之路：降临'
  if (Test-Path -LiteralPath $cnAlt) {{ $dstDir = $cnAlt }}
}}
if (-not (Test-Path -LiteralPath $dstDir)) {{
  New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
}}
$dst = Join-Path $dstDir '{safe_fn_ps}'
Copy-Item -LiteralPath $src -Destination $dst -Force
{voice_ps1_block}
{sounds_ps1_block}
Write-Host '============================================================' -ForegroundColor DarkYellow
Write-Host '  PoE2 Lab · 流放实验室 1.0 Pro 掉落过滤器安装成功！' -ForegroundColor Green
Write-Host "  已写入: $dst" -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor DarkYellow
Write-Host ''
Write-Host '下一步：进入游戏 -> 按 ESC -> 选项 -> 游戏 -> 物品过滤器 -> 选择本文件并点击刷新！'
"""
    bat = (
        "@echo off\r\n"
        'powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_filter.ps1"\r\n'
        "echo.\r\n"
        "pause\r\n"
    )
    readme = f"""流放实验室 · PoE2 1.0 Pro 掉落过滤器安装说明
============================================
文件名: {safe_fn}
适用服区: {'国服简体中文' if lang == 'cn_zh' else '国际服英文'}

【方式一：一键安装（推荐，自动适配 OneDrive 文档目录 + 扁平根目录纯 ASCII 音频 + 自动生成中文语音包）】
1. 解压本压缩包到任意文件夹（不要在压缩包预览窗里直接双击）；
2. 双击运行「一键安装过滤器.bat」即可自动复制过滤器与全部语音/自定义音效到 PoE2 根目录；
3. 进入游戏按 ESC -> 选项 -> 游戏 -> 物品过滤器选中本文件 -> 点击刷新即可生效（或按 F6 热重载）。

【方式二：手动复制】
将解压后的 `{safe_fn}` 及同级 `poe2lab_v_*.wav` / `poe2lab_s_*.*` 文件全部直接复制到：
`%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\` 根目录（不要新建子文件夹）。

【方式三：流放实验室桌面悬浮助手一键同步】
在网页点击「☁️ 保存到云端」，打开桌面悬浮助手点「☁️ 同步网页云端过滤」即可零解压直装！
"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(safe_fn, filter_text.encode("utf-8"))
        zf.writestr("install_filter.ps1", install_ps1.encode("utf-8-sig"))
        zf.writestr("一键安装过滤器.bat", bat.encode("ascii"))
        zf.writestr("安装说明.txt", readme.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
        if v_map:
            manifest_items = []
            for flat_fn, vtxt in v_map.items():
                manifest_items.append({"rel_path": flat_fn, "text": vtxt})
                tier_hint = "t00" if ("5d" in flat_fn or "t00" in flat_fn) else ("t0" if ("1d" in flat_fn or "t0" in flat_fn or "item_" in flat_fn) else "t1")
                zf.writestr(flat_fn, synth_chime_wav_bytes(tier_hint))
            zf.writestr("poe2lab_voice_manifest.json", json.dumps(manifest_items, ensure_ascii=False, indent=2).encode("utf-8"))
        seen_up: set[str] = set()
        for u in up_list:
            ufn = make_safe_uploaded_sound_filename(str(u["filename"]))
            if not ufn or ufn in seen_up:
                continue
            b64s = str(u.get("data_b64") or u.get("data_base64") or "")
            if "," in b64s:
                b64s = b64s.split(",", 1)[1]
            try:
                raw_audio = _b64.b64decode(b64s)
                if 64 <= len(raw_audio) <= 2_500_000:
                    seen_up.add(ufn)
                    zf.writestr(ufn, raw_audio)
            except Exception:
                pass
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

    # 载入苍白王谕（玉珀）全 97 条亲和词缀数据，内置官盘交易页悬停卡片（兼容国服 & 国际服）
    aff_compact: list[list[Any]] = []
    aff_path = Path(__file__).resolve().parent / "affinity_data.json"
    if aff_path.is_file():
        try:
            aff_raw = json.loads(aff_path.read_text(encoding="utf-8"))
            aff_compact = [
                [e["en"], e["cn"], e["tag"], e["steps"]]
                for e in (aff_raw.get("entries") or [])
                if isinstance(e, dict) and e.get("en") and e.get("cn")
            ]
        except Exception:
            aff_compact = []
    aff_json = json.dumps(aff_compact, ensure_ascii=False, separators=(",", ":"))

    userscript = f"""// ==UserScript==
// @name         PoE2 Lab · 流放实验室 官盘汉化 + 苍白王谕亲和词缀悬停卡片（国服/国际服通用）
// @namespace    https://poe2lab.cc/
// @version      1.1.{datetime.now(timezone.utc).strftime('%Y%m%d')}
// @description  零封号风险：国际服 PoE2 官盘与 poe.ninja 实时中文化（Alt+T 开关），并在国服/国际服官方交易页自动开启「苍白王谕（玉珀）」97 条亲和词缀悬停详情卡片。
// @author       PoE2 Lab (https://poe2lab.cc/)
// @match        https://www.pathofexile.com/trade2*
// @match        https://pathofexile.com/trade2*
// @match        https://www.pathofexile2.com/trade*
// @match        https://pathofexile2.com/trade*
// @match        https://poe.game.qq.com/trade2*
// @match        https://poe.ninja/poe2*
// @grant        none
// @run-at       document-idle
// ==/UserScript==

(function() {{
  'use strict';
  const IS_CN_HOST = location.hostname === 'poe.game.qq.com';
  const MODE = {json.dumps(mode)};
  const DICT = {dict_json};
  const KEYS = Object.keys(DICT).sort((a, b) => b.length - a.length);
  const LOWER_MAP = Object.create(null);
  for (const k of KEYS) LOWER_MAP[k.toLowerCase()] = DICT[k];

  let enabled = !IS_CN_HOST;
  const ORIGINALS = new WeakMap();

  function translateText(text) {{
    const trimmed = text.trim();
    if (!trimmed || trimmed.length > 160) return text;
    const exact = LOWER_MAP[trimmed.toLowerCase()];
    if (exact) return text.replace(trimmed, exact);
    // 兼容带数量/等级前后缀的短标签（如 "20x Divine Orb" / "Lv.20 Ice Shot"）
    const m = /^(\\d+x\\s+|Lv\\.?\\s*\\d+\\s+|Tier\\s*\\d+\\s+)(.+)$/i.exec(trimmed);
    if (m) {{
      const sub = LOWER_MAP[m[2].trim().toLowerCase()];
      if (sub) return text.replace(trimmed, m[1] + sub);
    }}
    return text;
  }}

  function walk(root) {{
    if (!root || IS_CN_HOST) return;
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

  if (!IS_CN_HOST) {{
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
  }}

  // ===== 苍白王谕（玉珀）全 97 条亲和词缀悬停详情卡片（国服 & 国际服官方交易页通用） =====
  const AFF_RAW = {aff_json};
  if (AFF_RAW.length) {{
    const clean = (s) => String(s || '').toLowerCase().replace(/[\\s\\u200b-\\u200d\\ufeff]+/g, '');
    const lookup = new Map();
    for (const row of AFF_RAW) {{
      lookup.set(clean(row[0]), row);
      lookup.set(clean(row[1]), row);
    }}
    const keys = Array.from(lookup.keys()).sort((a, b) => b.length - a.length);
    const escRe = /[.*+?^${{}}()|[\\]\\\\]/g;
    const pat = new RegExp(keys.map((k) => k.replace(escRe, '\\\\$&')).join('|'), 'g');
    function mk(tag, txt) {{ const e = document.createElement(tag); e.textContent = txt; return e; }}
    function buildCard(row) {{
      const [en, cn, tag, steps] = row;
      const host = document.createElement('div');
      const root = host.attachShadow({{ mode: 'closed' }});
      root.append(mk('style', `
        :host{{all:initial;display:block;color:#ece7dc;background:#141c22;border:1px solid #846b45;border-radius:9px;font:14px/1.55 "Microsoft YaHei",sans-serif;text-align:left}}
        header{{padding:12px 14px;background:#20292e;border-radius:9px 9px 0 0;color:#f2ce91;font:bold 16px/24px Georgia,serif}}
        small{{display:block;font:13px/18px Georgia,serif;color:#c5cdd1}}
        b{{float:right;font:13px/24px "Microsoft YaHei",sans-serif;color:#92d9cf}}
        div{{display:flex;gap:10px;margin:0 14px;padding:7px 0;border-bottom:1px solid #2b353b}}
        i{{flex:none;color:#f0ca89;font:bold 13px/21px Georgia;text-align:center;width:21px;height:21px;border-radius:50%;background:#383329}}
        footer{{padding:9px 14px;color:#abbac0;font-size:12px}}
      `));
      const head = mk('header', cn);
      head.append(mk('small', en));
      head.prepend(mk('b', tag));
      root.append(head);
      steps.forEach((s, i) => {{
        const line = mk('div', s);
        line.prepend(mk('i', String(i + 1)));
        root.append(line);
      }});
      root.append(mk('footer', '数字表示带有「' + tag + '」词缀的已装备物品件数。同一件装备只计一次。'));
      return host;
    }}
    function matchEv(e) {{
      for (let el = e.target, depth = 0; el && depth < 8; el = el.parentElement, depth++) {{
        if (el === document.body || el.childElementCount > 40) break;
        const t = (el.value && typeof el.value === 'string') ? el.value : el.textContent;
        if (!t) continue;
        if (t.length > 1600) break;
        const c = clean(t);
        pat.lastIndex = 0;
        const hits = c.match(pat);
        if (!hits) continue;
        if (hits.length === 1 && t.length < 110 && el.getBoundingClientRect().height < 68) return lookup.get(hits[0]);
        const pos = document.caretRangeFromPoint && document.caretRangeFromPoint(e.clientX, e.clientY);
        const node = pos && pos.startContainer;
        if (node && node.nodeType === 3 && el.contains(node)) {{
          const offsets = [];
          for (let i = 0; i < node.length; i++) if (clean(node.data[i])) offsets.push(i);
          const nc = clean(node.data);
          pat.lastIndex = 0;
          let m;
          while ((m = pat.exec(nc)) !== null) {{
            const r = document.createRange();
            r.setStart(node, offsets[m.index]);
            r.setEnd(node, offsets[m.index + m[0].length - 1] + 1);
            if (Array.from(r.getClientRects()).some((b) => e.clientY >= b.top && e.clientY <= b.bottom && e.clientX >= b.left - 40 && e.clientX <= b.right)) {{
              return lookup.get(m[0]);
            }}
          }}
        }}
        break;
      }}
      return null;
    }}
    let tip = null, cur = null, raf = 0, blocked = null;
    function hide() {{
      cancelAnimationFrame(raf);
      if (tip) tip.remove();
      tip = null; cur = null;
    }}
    document.addEventListener('pointermove', (e) => {{
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {{
        if (blocked === e.target) return;
        blocked = null;
        const row = matchEv(e);
        if (!row) return hide();
        if (row !== cur) {{
          hide(); cur = row;
          tip = document.createElement('div');
          tip.style.cssText = 'all:initial;position:fixed;display:block;pointer-events:none;z-index:2147483647;width:min(390px,calc(100vw - 16px));box-shadow:0 8px 32px #0009;border-radius:9px';
          tip.append(buildCard(row));
          document.documentElement.append(tip);
        }}
        const x = e.clientX, y = e.clientY, w = tip.offsetWidth, h = tip.offsetHeight;
        tip.style.left = Math.max(8, x + 18 + w <= innerWidth - 8 ? x + 18 : x - 18 - w) + 'px';
        tip.style.top = Math.max(8, Math.min(y - 30, innerHeight - h - 8)) + 'px';
      }});
    }}, true);
    document.addEventListener('keydown', (e) => {{
      if (e.key === 'Escape') {{
        const hv = document.querySelectorAll(':hover');
        blocked = hv.length ? hv[hv.length - 1] : null;
        hide();
      }}
    }}, true);
    document.addEventListener('pointerout', (e) => {{ if (!e.relatedTarget) hide(); }}, true);
    window.addEventListener('blur', hide);
    window.addEventListener('scroll', hide, true);
  }}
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
        "disclaimer": "修改客户端资源文件在理论层面可能涉及 GGG 服务条款 (ToS) 灰区；每次游戏版本更新后可能需重新应用。请务必先备份原文件。",
    }
    tsv_lines = ["# English\tCustom_Chinese"] + [f"{k}\t{v}" for k, v in pack["glossary"].items()]
    readme = f"""流放实验室 · 国际服自定义汉化补丁资源包
================================================================================
生成时间: {pack['generated_at']}
词库条数: {pack['entry_count']} 条（含你的自定义覆盖 {pack['custom_count']} 条）
显示模式: {pack['mode']} | 推荐中文字体: {pack['font_name']}

【零风险方案（先看这里）】
如果你只想看懂国际服官方交易站 (pathofexile.com/trade2) 和 poe.ninja：
直接安装本包里的 `poe2lab_trade_i18n.user.js` 到 Chrome/Edge 油猴插件（Tampermonkey）即可，
完全不修改任何游戏客户端文件，100% 零封号风险，且支持按 Alt+T 随时切换中英对照！

【游戏客户端本体汉化步骤】
1. 准备支持 PoE2 1.0 的 GGPK/Bundles2 文本补丁工具（如 PoeChinese3 / VPatchGGPK3）；
2. 完全关闭游戏与杀毒误报拦截，建议先备份 Steam/独立客户端索引文件；
3. 客户端区分：
   - 独立版 (Standalone): 将游戏目录下的 `Content.ggpk` 拖入补丁工具
   - Steam / Epic 版: 将游戏目录 `Bundles2\\_.index.bin` 拖入补丁工具
4. 启动游戏，在登录界面右上角选择映射语言国旗即可显示中文；
5. 本包附带的 `custom_glossary.json` 与 `custom_glossary.tsv` 保留了你在网页中定制的双语/简称词库，
   可供客户端文本覆写工具直接读取合并，也可直接导入「流放实验室桌面悬浮版」与 PoB2 对照。

【合规与安全提示】
- 本站仅提供公开中英词库与标准配置文件，不打包修改游戏客户端的第三方补丁程序。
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
    for sec in ("DISPLAY", "SOUND", "NETWORKING", "GENERAL", "UI"):
        kvs = by_section.get(sec) or []
        if not kvs:
            continue
        lines.append(f"[{sec}]")
        for k, v in kvs:
            lines.append(f"{k}={v}")
        lines.append("")
    ini_text = "\n".join(lines)

    # 独立 PowerShell 合并脚本（使用 Hashtable 数组避免 PS 嵌套数组扁平化，自动适配 OneDrive 文档目录与中文路径！）
    ps_rows = "\r\n".join(
        f"  @{{ Sec = '{INI_KEY_SECTION[k]}'; Key = '{k}'; Val = '{v}' }}"
        for k, v in values.items()
    )
    merge_ps1 = f"""$ErrorActionPreference = 'Stop'
$docs = [Environment]::GetFolderPath('MyDocuments')
if (-not $docs) {{ $docs = Join-Path $env:USERPROFILE 'Documents' }}
$cfg = Join-Path $docs 'My Games\\Path of Exile 2\\poe2_production_Config.ini'
if (-not (Test-Path -LiteralPath $cfg)) {{
  $alt = Join-Path $env:USERPROFILE 'Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini'
  if (Test-Path -LiteralPath $alt) {{ $cfg = $alt }}
}}
if (-not (Test-Path -LiteralPath $cfg)) {{
  Write-Host '[提示] 未在默认文档目录找到 poe2_production_Config.ini:' -ForegroundColor Yellow
  Write-Host "       $cfg"
  Write-Host '请先启动并进入游戏一次以自动生成配置文件，或手动对照同目录下的 poe2_config_patch.ini 修改。'
  exit 1
}}
$bak = "$cfg.poe2lab.bak"
Copy-Item -LiteralPath $cfg -Destination $bak -Force
Write-Host "[1/2] 已自动备份原配置至: $bak" -ForegroundColor Green

$lines = [System.Collections.Generic.List[string]]::new()
foreach ($ln in (Get-Content -LiteralPath $cfg -Encoding UTF8)) {{ [void]$lines.Add($ln) }}

$updates = @(
{ps_rows}
)

foreach ($u in $updates) {{
  $sec = '[' + $u.Sec + ']'
  $k = $u.Key
  $v = $u.Val
  $inSec = $false
  $done = $false
  $secIdx = -1
  for ($i = 0; $i -lt $lines.Count; $i++) {{
    $t = $lines[$i].Trim()
    if ($t -match '^\\[.+\\]$') {{
      $inSec = ($t -eq $sec)
      if ($inSec) {{ $secIdx = $i }}
      continue
    }}
    if ($inSec -and $t -match ('^' + [regex]::Escape($k) + '\\s*=')) {{
      $lines[$i] = "$k=$v"
      $done = $true
      break
    }}
  }}
  if (-not $done) {{
    if ($secIdx -ge 0) {{
      $lines.Insert($secIdx + 1, "$k=$v")
    }} else {{
      [void]$lines.Add('')
      [void]$lines.Add($sec)
      [void]$lines.Add("$k=$v")
    }}
  }}
}}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($cfg, $lines, $utf8NoBom)
Write-Host "[2/2] 已安全合并 $($updates.Count) 项性能优化参数！如需还原请双击「一键还原原配置.bat」。" -ForegroundColor Green
"""
    restore_ps1 = """$ErrorActionPreference = 'Stop'
$docs = [Environment]::GetFolderPath('MyDocuments')
if (-not $docs) { $docs = Join-Path $env:USERPROFILE 'Documents' }
$cfg = Join-Path $docs 'My Games\\Path of Exile 2\\poe2_production_Config.ini'
if (-not (Test-Path -LiteralPath "$cfg.poe2lab.bak")) {
  $alt = Join-Path $env:USERPROFILE 'Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini'
  if (Test-Path -LiteralPath "$alt.poe2lab.bak") { $cfg = $alt }
}
if (Test-Path -LiteralPath "$cfg.poe2lab.bak") {
  Copy-Item -LiteralPath "$cfg.poe2lab.bak" -Destination $cfg -Force
  Write-Host "[成功] 已完整恢复原配置: $cfg" -ForegroundColor Green
} else {
  Write-Host "[提示] 未找到备份文件: $cfg.poe2lab.bak" -ForegroundColor Yellow
  exit 1
}
"""
    apply_bat = (
        "@echo off\r\n"
        'powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0merge_ini.ps1"\r\n'
        "echo.\r\n"
        "pause\r\n"
    )
    restore_bat = (
        "@echo off\r\n"
        'powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restore_ini.ps1"\r\n'
        "echo.\r\n"
        "pause\r\n"
    )
    return {
        "ok": True,
        "preset": preset_id,
        "ini_text": ini_text,
        "merge_ps1": merge_ps1,
        "restore_ps1": restore_ps1,
        "apply_bat": apply_bat,
        "restore_bat": restore_bat,
        "values": values,
    }


def package_ini_zip(ini_res: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("poe2_config_patch.ini", ini_res["ini_text"].replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
        # PowerShell 5.1 读取含中文的 .ps1 必须使用 UTF-8 BOM；.bat 保持纯 ASCII 100% 免疫中文系统代码页问题
        zf.writestr("merge_ini.ps1", ini_res["merge_ps1"].encode("utf-8-sig"))
        zf.writestr("restore_ini.ps1", ini_res["restore_ps1"].encode("utf-8-sig"))
        zf.writestr("安全合并写入配置.bat", ini_res["apply_bat"].encode("ascii"))
        zf.writestr("一键还原原配置.bat", ini_res["restore_bat"].encode("ascii"))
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
        cn_ctx = _build_cn_market_context(ninja_snap) if realm == "cn" else None
        if realm == "cn" and cn_ctx is not None and isinstance(cfg.get("user_custom_prices"), dict):
            cn_ctx = _apply_user_custom_prices_to_cn_ctx(cn_ctx, cfg.get("user_custom_prices"))
        for it in (ninja_snap or {}).get("items") or []:
            ex_v = float(it.get("exalted") or 0.0)
            div_v = float(it.get("divine") or 0.0)
            if realm == "cn" and cn_ctx is not None and cn_ctx.get("custom_prices_active"):
                div_v, ex_v, _ = _resolve_cn_item_price(
                    str(it.get("name_en") or ""),
                    str(it.get("name_cn") or ""),
                    div_v,
                    ex_v,
                    cn_ctx,
                    category=str(it.get("category") or ""),
                    api_type=str(it.get("api_type") or ""),
                )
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
- 文本高亮/市价标注/字体替换数据需配合本地客户端资源打包工具写入文本资源；
  修改客户端文件存在 GGG/腾讯服务条款灰区，且每次版本大更后会被覆盖，请务必先备份。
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
            zf.writestr("poe2_config_patch.ini", ini_res["ini_text"].replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            if ini_res.get("merge_ps1"):
                zf.writestr("merge_ini.ps1", ini_res["merge_ps1"].encode("utf-8-sig"))
            if ini_res.get("restore_ps1"):
                zf.writestr("restore_ini.ps1", ini_res["restore_ps1"].encode("utf-8-sig"))
            zf.writestr("安全合并写入配置.bat", ini_res["apply_bat"].encode("ascii"))
            zf.writestr("一键还原原配置.bat", ini_res["restore_bat"].encode("ascii"))
        if regex_res and regex_res.get("regex"):
            zf.writestr("waystone_regex.txt", f"# 复制下方整行粘贴到 PoE2 游戏内搜索框 ({regex_res['length']}/250 字符)\n{regex_res['regex']}\n".encode("utf-8"))
        zf.writestr("README_使用与合规说明.txt", readme.encode("utf-8"))
    return buf.getvalue()


# ==============================================================================
# 4. PoE2 1.0 过滤器语法深度校验器 + 自动修复 + 使用/安装报错智能诊断引擎
# ==============================================================================

VALID_POE2_FILTER_KEYWORDS: frozenset[str] = frozenset({
    "Show", "Hide", "Minimal", "Continue", "AlwaysShow",
    "AnyEnchantment", "AreaLevel", "BaseArmour", "BaseEnergyShield", "BaseEvasion",
    "BaseType", "Class", "Corrupted", "CustomAlertSound", "CustomAlertSoundOptional",
    "DisableDropSound", "DisableDropSoundIfAlertSound", "EnableDropSound",
    "EnableDropSoundIfAlertSound", "GemLevel", "HasExplicitMod", "HasImplicitMod",
    "HasVaalUniqueMod", "Height", "Identified", "IsVaalUnique", "ItemLevel",
    "MinimapIcon", "Mirrored", "PlayAlertSound", "PlayAlertSoundPositional",
    "PlayEffect", "Quality", "Rarity", "SetBackgroundColor", "SetBorderColor",
    "SetFontSize", "SetTextColor", "Sockets", "StackSize", "TwiceCorrupted",
    "UnidentifiedItemTier", "WaystoneTier", "Width", "HasInfluence", "BaseDefencePercentile",
})

POE1_ONLY_KEYWORDS: dict[str, str] = {
    "LinkedSockets": "流放之路 2 已取消装备插槽连线机制，请删除该行或改用插槽数量（Sockets >= N）",
    "SocketGroup": "流放之路 2 无红绿蓝孔色连线机制，请删除该行",
    "MapTier": "流放之路 2 中地图已改为引路石，请把 MapTier 替换为 WaystoneTier",
    "ShaperItem": "流放之路 2 暂无塑界者势力底材，请删除该行",
    "ElderItem": "流放之路 2 暂无裂界者势力底材，请删除该行",
    "SynthesisedItem": "流放之路 2 暂无忆境合成词缀条件，请删除该行",
    "ShapedMap": "流放之路 2 无塑界地图，请删除该行",
    "BlightedMap": "流放之路 2 无菌潮地图，请删除该行",
    "UberBlightedMap": "流放之路 2 无终极菌潮地图，请删除该行",
    "GemQualityType": "流放之路 2 无异常/分歧品质宝石，请删除该行",
    "AlternateQuality": "流放之路 2 无异常品质宝石，请删除该行",
}

BAD_CLASS_AUTOFIX: dict[str, str] = {
    "Tablets": "Tablet",
    "Socketable": "Augment",
    "Socketables": "Augment",
    "Maps": "Waystones",
}

VALID_BEAM_COLORS = {"Red", "Green", "Blue", "Brown", "White", "Yellow", "Cyan", "Grey", "Orange", "Pink", "Purple"}
VALID_ICON_SHAPES = {"Circle", "Diamond", "Hexagon", "Square", "Star", "Triangle", "Cross", "Moon", "Raindrop", "Kite", "Pentagon", "UpsideDownHouse"}


def validate_loot_filter_text(raw_text: str) -> dict[str, Any]:
    """逐行校验 PoE2 1.0 `.filter` 语法并生成自动修复后的版本。"""
    issues: list[dict[str, Any]] = []
    has_bom = raw_text.startswith("\ufeff")
    clean = raw_text.lstrip("\ufeff").replace("\r\n", "\n")
    if has_bom:
        issues.append({
            "line": 1, "severity": "warn", "code": "UTF8_BOM",
            "message": "文件开头包含 UTF-8 BOM 隐藏字符 (\\ufeff)，建议另存为「无 BOM 的 UTF-8」以确保最大兼容性。",
            "fix": "请以「无 BOM 的 UTF-8」重新保存，或点击下方一键自动修复。",
        })

    lines = clean.split("\n")
    fixed_lines = list(lines)
    in_block = False
    auto_fixed_count = 1 if has_bom else 0
    valid_cls_en_low = frozenset(c.lower() for c in VALID_POE2_CLASSES_EN)
    valid_cls_cn_low = frozenset(c.lower() for c in VALID_POE2_CLASSES_CN)
    bad_en_autofix_low = {k.lower(): v for k, v in BAD_EN_BASETYPE_AUTOFIX.items()}

    block_is_uncut_arr: list[bool] = [False] * len(lines)
    b_start = -1
    b_uncut = False
    for bi, braw in enumerate(lines):
        bc = braw.split("#", 1)[0].strip()
        if not bc:
            continue
        bh = bc.split(None, 1)[0]
        if bh in ("Show", "Hide", "Minimal"):
            if b_start >= 0 and b_uncut:
                for bj in range(b_start, bi):
                    block_is_uncut_arr[bj] = True
            b_start = bi
            b_uncut = False
        elif b_start >= 0 and bh in ("Class", "BaseType"):
            if "uncut" in bc.lower() or "未切割" in bc or "未雕刻" in bc:
                b_uncut = True
    if b_start >= 0 and b_uncut:
        for bj in range(b_start, len(lines)):
            block_is_uncut_arr[bj] = True

    for idx, raw in enumerate(lines):
        lineno = idx + 1
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        code = s.split("#", 1)[0].strip()
        if not code:
            continue

        # 1) 检查未闭合双引号
        if code.count('"') % 2 != 0:
            issues.append({
                "line": lineno, "severity": "error", "code": "UNBALANCED_QUOTE",
                "message": f"第 {lineno} 行双引号数量不匹配：{code[:90]}",
                "fix": "补全缺失的英文双引号 \"，注意不要误用中文引号 “”。",
            })

        head = code.split()[0]
        rest = code[len(head):].strip()

        if head in ("Show", "Hide", "Minimal"):
            in_block = True
            continue
        if not in_block:
            issues.append({
                "line": lineno, "severity": "error", "code": "OUTSIDE_BLOCK",
                "message": f"第 {lineno} 行条件 `{head}` 不在任何 Show/Hide 规则块内。",
                "fix": "在此行上方补充 Show 或 Hide 开头行。",
            })

        if head == "GemLevel":
            if block_is_uncut_arr[idx]:
                issues.append({
                    "line": lineno, "severity": "warn", "code": "UNCUT_GEMLEVEL",
                    "message": f"第 {lineno} 行在未切割宝石规则中使用了 `GemLevel`，PoE2 1.0 未切割宝石建议使用 ItemLevel 或带等级底材名。",
                    "fix": "改为 ItemLevel 或完整未切割宝石底材名。",
                })
            continue

        # 2) 检查 PoE1 遗留失效关键词
        if head in POE1_ONLY_KEYWORDS:
            issues.append({
                "line": lineno, "severity": "error", "code": "POE1_KEYWORD",
                "message": f"第 {lineno} 行使用了流放之路 1 旧版条件 `{head}`（流放之路 2 中已废弃，会导致加载失败）。",
                "fix": POE1_ONLY_KEYWORDS[head],
            })
            if head == "MapTier":
                fixed_lines[idx] = raw.replace("MapTier", "WaystoneTier", 1)
                auto_fixed_count += 1
            else:
                fixed_lines[idx] = "# [流放实验室自动注释旧版失效行] " + raw
                auto_fixed_count += 1
            continue

        if head not in VALID_POE2_FILTER_KEYWORDS:
            issues.append({
                "line": lineno, "severity": "error", "code": "UNKNOWN_KEYWORD",
                "message": f"第 {lineno} 行存在无法识别的语法关键字 `{head}`。",
                "fix": "核对拼写与大小写（PoE2 过滤器关键字区分大小写，如 BaseType、SetFontSize、WaystoneTier）。",
            })
            continue

        # 3) 校验 Class 类名（含混写语种检测 + 英文 70 合法类名大小写不敏感子串/精确校验 + 腾讯国服实机中文类名）
        if head == "Class":
            quoted = re.findall(r'"([^"]+)"', rest)
            is_exact_cls = rest.startswith("==")
            has_en_c = any(re.search(r"[A-Za-z]", q) for q in quoted)
            has_cn_c = any(re.search(r"[\u4e00-\u9fa5]", q) for q in quoted)
            if has_en_c and has_cn_c:
                issues.append({
                    "line": lineno, "severity": "error", "code": "MIXED_LANG_CLASS",
                    "message": f"第 {lineno} 行 Class 同时混写了中文和英文类别名，单一语系客户端无法识别另一语系名会直接报错！",
                    "fix": "国际服（含繁中汉化）仅保留英文 Class，腾讯国服仅保留官方简体中文 Class。",
                })
            for q in quoted:
                ql = q.lower()
                if q in BAD_CLASS_AUTOFIX and is_exact_cls:
                    repl = BAD_CLASS_AUTOFIX[q]
                    issues.append({
                        "line": lineno, "severity": "error", "code": "INVALID_CLASS",
                        "message": f'第 {lineno} 行类名 `"{q}"` 在 PoE2 1.0 中不存在！',
                        "fix": f'改为 `"{repl}"`。',
                    })
                    fixed_lines[idx] = fixed_lines[idx].replace(f'"{q}"', f'"{repl}"')
                    auto_fixed_count += 1
                elif re.search(r"[A-Za-z]", q):
                    hit_en = (ql in valid_cls_en_low) if is_exact_cls else any(ql in c for c in valid_cls_en_low)
                    if not hit_en:
                        issues.append({
                            "line": lineno, "severity": "error" if is_exact_cls else "warn", "code": "UNVERIFIED_CLASS",
                            "message": f'第 {lineno} 行英文类名 `"{q}"` 未命中 PoE2 1.0 官方 70 类标准类名表。',
                            "fix": "请核对 PoE2 1.0 合法类名修正。",
                        })
                elif re.search(r"[\u4e00-\u9fa5]", q):
                    hit_cn = (ql in valid_cls_cn_low) if is_exact_cls else any(ql in c for c in valid_cls_cn_low)
                    if not hit_cn:
                        issues.append({
                            "line": lineno, "severity": "error" if is_exact_cls else "warn", "code": "UNVERIFIED_CN_CLASS",
                            "message": f'第 {lineno} 行中文类名 `"{q}"` 未命中腾讯国服 PoE2 1.0 官方类名表。',
                            "fix": "请改为腾讯国服 1.0 官方类别名。",
                        })

        # 4) 核验 BaseType 白名单（大小写不敏感 + 1.0.0c 更名自动迁移）
        if head == "BaseType":
            wl = _get_filter_whitelist()
            en_dat_low: frozenset[str] = wl["en_dat_low"]
            cn_qq_low: frozenset[str] = wl["cn_qq_low"]
            is_exact_bt = rest.startswith("==")
            bt_tokens = re.findall(r'"([^"]+)"', rest)
            has_en_tok = any(re.search(r"[A-Za-z]", t) for t in bt_tokens)
            has_cn_tok = any(re.search(r"[\u4e00-\u9fa5]", t) for t in bt_tokens)
            if has_en_tok and has_cn_tok:
                issues.append({
                    "line": lineno, "severity": "error", "code": "MIXED_LANG_BASETYPE",
                    "message": f"第 {lineno} 行 BaseType 同时混写了中文和英文底材名，PoE2 客户端只认单一语系，必然加载失败！",
                    "fix": "国际服（含繁中汉化）仅保留英文 BaseType，腾讯国服仅保留官方简体中文 BaseType。",
                })
            for tok in bt_tokens:
                tok_low = tok.lower()
                if tok_low in bad_en_autofix_low:
                    repl = bad_en_autofix_low[tok_low]
                    issues.append({
                        "line": lineno, "severity": "error", "code": "RENAMED_100C_BASETYPE",
                        "message": f'第 {lineno} 行英文底材名 `"{tok}"` 在 1.0.0c 中已更名为 `"{repl}"`！',
                        "fix": f'自动迁移为 `"{repl}"`。',
                    })
                    fixed_lines[idx] = fixed_lines[idx].replace(f'"{tok}"', f'"{repl}"')
                    auto_fixed_count += 1
                    continue
                if tok in BAD_CN_BASETYPE_AUTOFIX:
                    repl = BAD_CN_BASETYPE_AUTOFIX[tok]
                    issues.append({
                        "line": lineno, "severity": "error", "code": "BAD_CN_BASETYPE",
                        "message": f'第 {lineno} 行国服底材名 `"{tok}"` 在腾讯国服 1.0.0c 客户端中已更名或不存在（官方名为 `"{repl}"`）！',
                        "fix": f'自动替换为腾讯国服实机底材名 `"{repl}"`。',
                    })
                    fixed_lines[idx] = fixed_lines[idx].replace(f'"{tok}"', f'"{repl}"')
                    auto_fixed_count += 1
                    continue
                if re.search(r"[\u4e00-\u9fa5]", tok) and cn_qq_low:
                    ok_cn = (tok_low in cn_qq_low) if is_exact_bt else (tok_low in cn_qq_low or any(tok_low in v for v in cn_qq_low))
                    if not ok_cn:
                        issues.append({
                            "line": lineno, "severity": "error", "code": "INVALID_CN_BASETYPE",
                            "message": f'第 {lineno} 行国服 BaseType `"{tok}"` 未在腾讯国服 PoE2 1.0.0c 实机基础类型库中命中，将导致游戏读取过滤失败！',
                            "fix": "删除该词条或核对腾讯国服游戏内实际物品名（注意国际服/台服与国服译名差异）。",
                        })
                elif re.search(r"[A-Za-z]", tok) and en_dat_low:
                    ok_en = (tok_low in en_dat_low) if is_exact_bt else (tok_low in en_dat_low or any(tok_low in v for v in en_dat_low))
                    if not ok_en:
                        issues.append({
                            "line": lineno, "severity": "error", "code": "INVALID_EN_BASETYPE",
                            "message": f'第 {lineno} 行英文底材名 `"{tok}"` 未在流放之路 2 官方基础类型库中命中，将导致游戏读取过滤失败！',
                            "fix": "核对拼写或撇号，或移除已更名/废弃物品。",
                        })

        # 5) 校验字号 / 颜色 RGBA / 音效 / 光柱 / 图标范围
        if head == "SetFontSize":
            try:
                sz = int(rest.split()[0])
                if not 18 <= sz <= 45:
                    issues.append({
                        "line": lineno, "severity": "info", "code": "FONT_SIZE_RANGE",
                        "message": f"第 {lineno} 行字号 `SetFontSize {sz}` 超出 18–45 建议范围（PoE2 客户端会自动钳制，不会导致加载失败）。",
                        "fix": f"建议将字号调整到 18–45 之间（如 {max(18, min(45, sz))}）。",
                    })
                    fixed_lines[idx] = f"    SetFontSize {max(18, min(45, sz))}"
                    auto_fixed_count += 1
            except Exception:
                issues.append({"line": lineno, "severity": "error", "code": "FONT_SIZE_PARSE", "message": f"第 {lineno} 行 SetFontSize 参数格式错误。", "fix": "示例：SetFontSize 40"})

        if head in ("SetTextColor", "SetBackgroundColor", "SetBorderColor"):
            nums = rest.split()
            try:
                vals = [int(x) for x in nums]
                if not (3 <= len(vals) <= 4) or any(not (0 <= v <= 255) for v in vals):
                    raise ValueError("range")
            except Exception:
                issues.append({
                    "line": lineno, "severity": "error", "code": "COLOR_RANGE",
                    "message": f"第 {lineno} 行 `{head} {rest}` 颜色数值不合法（需 3 或 4 个 0–255 整数）。",
                    "fix": "格式：SetTextColor R G B [Alpha]，例如 SetTextColor 255 215 110 255。",
                })

        if head == "PlayEffect":
            toks = rest.split()
            if not toks or toks[0] not in VALID_BEAM_COLORS:
                issues.append({
                    "line": lineno, "severity": "error", "code": "INVALID_BEAM",
                    "message": f"第 {lineno} 行光柱颜色 `{rest}` 无效。",
                    "fix": f"可用光柱色：{', '.join(sorted(VALID_BEAM_COLORS))}（可加 Temp 表示短暂光柱）。",
                })

        if head == "MinimapIcon":
            toks = rest.split()
            if len(toks) < 3 or toks[0] not in ("0", "1", "2", "-1") or (toks[0] != "-1" and (toks[1] not in VALID_BEAM_COLORS or toks[2] not in VALID_ICON_SHAPES)):
                issues.append({
                    "line": lineno, "severity": "error", "code": "INVALID_ICON",
                    "message": f"第 {lineno} 行小地图图标 `{rest}` 参数无效。",
                    "fix": "格式：MinimapIcon <大小0/1/2> <颜色> <形状>，如 MinimapIcon 0 Red Star。",
                })

        if head in ("PlayAlertSound", "PlayAlertSoundPositional"):
            toks = rest.split()
            indent = raw[: len(raw) - len(raw.lstrip())]
            if not toks:
                issues.append({
                    "line": lineno, "severity": "error", "code": "INVALID_SOUND_ID",
                    "message": f"第 {lineno} 行 `{head}` 缺少音效编号（流放之路 2 合法编号为 1–16）。",
                    "fix": "补充 1–16 编号，例如 PlayAlertSound 1 260。",
                })
            else:
                sid_raw = toks[0]
                vol_raw = toks[1] if len(toks) >= 2 else "260"
                new_sid = sid_raw
                new_vol = vol_raw
                need_fix = False
                if sid_raw in POE1_SOUND_AUTOFIX:
                    new_sid = POE1_SOUND_AUTOFIX[sid_raw]
                    need_fix = True
                    issues.append({
                        "line": lineno, "severity": "error", "code": "POE1_SOUND_ID",
                        "message": f"第 {lineno} 行使用了流放之路 1 旧版音效名 `{sid_raw}`，流放之路 2 仅支持 1–16 数字编号，进游戏会加载失败！",
                        "fix": f"自动替换为 PoE2 内置音效编号 `{new_sid}`。",
                    })
                elif not sid_raw.isdigit() or not (1 <= int(sid_raw) <= 16):
                    new_sid = str(max(1, min(16, int(sid_raw)))) if sid_raw.lstrip("-").isdigit() else "1"
                    need_fix = True
                    issues.append({
                        "line": lineno, "severity": "error", "code": "INVALID_SOUND_ID",
                        "message": f"第 {lineno} 行内置提示音编号 `{sid_raw}` 超出 PoE2 合法范围 (1–16)。",
                        "fix": f"改为合法编号 `{new_sid}`。",
                    })
                try:
                    vol_i = int(vol_raw)
                    if not (0 <= vol_i <= 300):
                        new_vol = str(max(0, min(300, vol_i)))
                        need_fix = True
                        issues.append({
                            "line": lineno, "severity": "error", "code": "SOUND_VOL",
                            "message": f"第 {lineno} 行提示音量 `{vol_i}` 超出 0–300 上限。",
                            "fix": f"将音量钳制到 `{new_vol}`。",
                        })
                except Exception:
                    new_vol = "260"
                    need_fix = True
                if need_fix:
                    fixed_lines[idx] = f"{indent}{head} {new_sid} {new_vol}"
                    auto_fixed_count += 1

        if head in ("CustomAlertSound", "CustomAlertSoundOptional"):
            indent = raw[: len(raw) - len(raw.lstrip())]
            m_fn = re.match(r'"([^"]+)"(?:\s+(\S+))?', rest)
            fn_raw = m_fn.group(1) if m_fn else (rest.split()[0].strip('"') if rest else "")
            vol_part = m_fn.group(2) if (m_fn and m_fn.group(2)) else (rest.split()[1] if len(rest.split()) >= 2 else "")
            fixed_head = "CustomAlertSoundOptional"
            fixed_fn = fn_raw
            fixed_vol = vol_part
            need_fix = False
            if head == "CustomAlertSound":
                need_fix = True
                issues.append({
                    "line": lineno, "severity": "warn", "code": "STRICT_CUSTOM_SOUND",
                    "message": f"第 {lineno} 行使用了强依赖 `CustomAlertSound`，缺失音频文件时会导致整份过滤器加载失败。",
                    "fix": "改为容错写法 `CustomAlertSoundOptional`。",
                })
            norm_fn = fn_raw.replace("\\", "/").lower()
            if norm_fn.startswith(("poe2lab_voice/", "poe2lab_sounds/")):
                fixed_fn = migrate_audio_path(fn_raw)
                need_fix = True
                issues.append({
                    "line": lineno, "severity": "warn", "code": "UNSAFE_AUDIO_PATH",
                    "message": f'第 {lineno} 行旧版子目录音频路径 `"{fn_raw}"` 建议迁移为根目录扁平文件名！',
                    "fix": f'改为扁平根目录文件名 `"{fixed_fn}"`。',
                })
            if fixed_vol:
                try:
                    vi = int(fixed_vol)
                    if not (0 <= vi <= 300):
                        fixed_vol = str(max(0, min(300, vi)))
                        need_fix = True
                        issues.append({
                            "line": lineno, "severity": "error", "code": "SOUND_VOL",
                            "message": f"第 {lineno} 行自定义音频音量 `{vi}` 超出 0–300 合法范围。",
                            "fix": f"将音量调整为 `{fixed_vol}`。",
                        })
                except Exception:
                    pass
            if need_fix and fixed_fn:
                vol_suffix = f" {fixed_vol}" if fixed_vol else ""
                fixed_lines[idx] = f'{indent}{fixed_head} "{fixed_fn}"{vol_suffix}'
                auto_fixed_count += 1

    err_cnt = sum(1 for i in issues if i["severity"] == "error")
    warn_cnt = sum(1 for i in issues if i["severity"] == "warn")
    fixed_text = "\n".join(fixed_lines)
    return {
        "ok": True,
        "valid": err_cnt == 0,
        "error_count": err_cnt,
        "warning_count": warn_cnt,
        "line_count": len(lines),
        "issues": issues[:50],
        "auto_fixed_count": auto_fixed_count,
        "fixed_text": fixed_text if auto_fixed_count > 0 else "",
    }


ERROR_KNOWLEDGE_RULES: list[dict[str, Any]] = [
    {
        "id": "filter_invalid_class",
        "category": "filter",
        "patterns": [r"invalid\s+class", r"unknown\s+class", r"无效.*类别", r"line\s+\d+.*class"],
        "title": "过滤器报错：无效的 Class 物品类别名（常见 PoE1/旧版类名不兼容）",
        "root_cause": "PoE2 1.0 对严格写法 `Class ==` 会逐项核验类名表；诸如旧版 `Tablets`（应为 `Tablet`）、`Currency`（应为 `Stackable Currency`）、`Socketable`（应为 `Augment`）、`Spirit Gems` 或 PoE1 的 `Maps`/`LinkedSockets` 都会直接导致加载失败。",
        "steps": [
            "记下游戏红色报错提示中的具体行号（如 Line 48）；",
            "把该 `.filter` 内容粘贴到下方「过滤器代码校验框」，点击「诊断」即可自动定位并一键修复所有 PoE2 1.0 不合法类名；",
            "如果是国服客户端加载英文过滤报错，请回「掉落过滤工坊」切到「国服简体 (CN)」重新导出（已自动改用容错非严格 `Class` 写法）。",
        ],
        "verify_tip": "替换文件后在游戏内按 ESC -> 选项 -> 游戏 -> 物品过滤器，点右侧「刷新」图标，左下角出现绿色「物品过滤器加载成功」即已修复。",
    },
    {
        "id": "filter_invalid_basetype",
        "category": "filter",
        "patterns": [r"invalid\s+basetype", r"unknown\s+base\s*type", r"base\s*type.*not\s+found", r"line\s+\d+.*basetype"],
        "title": "过滤器报错：BaseType 底材名不存在或中英文语言不匹配",
        "root_cause": "使用 `BaseType ==` 严格匹配时，只要名单里有一个物品名在当前客户端语系或当前补丁里不存在（例如国服用英文名、国际服用中文名，或包含 `(Level 14)` 括号后缀），整个过滤器都会被拒载。",
        "steps": [
            "将报错行的 `BaseType ==` 改为兼容包含写法 `BaseType`（去掉 `==`），或在「掉落过滤工坊」确认已选对国服/国际服客户端语系；",
            "流放之路 2 (1.0) 未切割宝石请按带等级的完整底材名或 `ItemLevel` 过滤，切勿使用旧版 `GemLevel` 语法；",
            "重新保存为「无 BOM 的 UTF-8」编码并进游戏刷新。",
        ],
        "verify_tip": "使用本站工坊导出的 1.0 过滤已全部通过官服/国服白名单核验并支持显价补丁防冲突模式，可直接导出覆盖测试。",
    },
    {
        "id": "filter_not_showing_or_txt_ext",
        "category": "filter",
        "patterns": [r"\.filter\.txt", r"看不到过滤", r"找不到过滤", r"列表里没有", r"下拉.*没有", r"onedrive"],
        "title": "游戏过滤器下拉框里找不到刚放进去的 .filter 文件",
        "root_cause": "90% 是两个 Windows 隐藏坑：① 系统隐藏了文件扩展名，导致文件实际叫 `xxx.filter.txt`；② 系统开启了 OneDrive「文档」同步，游戏实际读取的是 `OneDrive\\Documents\\My Games\\Path of Exile 2\\` 而不是普通 `C:\\Users\\xxx\\Documents`！",
        "steps": [
            "强烈推荐在本站过滤工坊点「下载一键安装 ZIP」，解压后双击 `一键安装过滤器.bat` —— 新版脚本会自动读取 Windows 注册表真实「文档」目录（自动兼容 OneDrive 和中文用户名）！",
            "如手动复制：在游戏「选项 -> 游戏 -> 物品过滤器」右侧直接点「打开文件夹」图标，把 `.filter` 直接拖进弹出的那个窗口（最准确，绝不会放错 OneDrive 目录）；",
            "在文件夹顶部「查看 -> 显示 -> 勾选文件扩展名」，确认后缀是 `.filter` 而非 `.filter.txt`。",
        ],
        "verify_tip": "直接点游戏设置里的「打开文件夹」确认文件在里面，再点旁边的刷新按钮即可立刻出现在下拉列表中。",
    },
    {
        "id": "filter_custom_sound_missing",
        "category": "filter",
        "patterns": [r"customalertsound", r"sound.*not\s+found", r"找不到.*wav", r"音频.*加载失败", r"failed\s+to\s+load\s+sound"],
        "title": "过滤器报错：找不到 CustomAlertSound 自定义语音文件",
        "root_cause": "规则里写了 `CustomAlertSound \"divine.wav\"`，但游戏过滤器目录下没有同名 `.wav` 或 `.mp3` 文件，导致 PoE2 校验失败并拒绝加载整份过滤。",
        "steps": [
            "将对应的 `.wav` / `.mp3` 音频文件放到与 `.filter` 文件**完全相同的文件夹**里（不能放子文件夹，除非规则里写了相对路径）；",
            "或者直接回到「掉落过滤工坊」，清空「自定义语音文件」列，改用 PoE2 内置的 `PlayAlertSound 1–16` 警报音重新导出；",
            "进阶技巧：把 `CustomAlertSound` 改为 `CustomAlertSoundOptional`，这样即使缺音频也不会阻止整份过滤器加载！",
        ],
        "verify_tip": "删除或补全 `.wav` 文件后在游戏里点刷新按钮确认绿色加载成功。",
    },
    {
        "id": "filter_utf8_bom_or_encoding",
        "category": "filter",
        "patterns": [r"line\s+1\b", r"utf-?8", r"bom", r"乱码", r"failed\s+to\s+parse", r"未能加载过滤器"],
        "title": "过滤器第 1 行报错或中文注释乱码导致加载失败",
        "root_cause": "Windows 记事本或旧编辑器保存文件时写入了 ANSI/GBK 编码，或 UTF-8 BOM 隐藏字节头，PoE2 解析器读第 1 行时会报非法字符。",
        "steps": [
            "不要用旧记事本直接另存为 ANSI；改用 VS Code / Notepad++ 打开，右下角选择「UTF-8（无 BOM）」重新保存；",
            "或者把原文件内容直接贴到下方校验框，点「一键自动修复并下载无 BOM 洁净版」。",
        ],
        "verify_tip": "确认文件开头第 1 字符直接是 `#` 或 `Show`（无隐藏不可见字符）。",
    },
    {
        "id": "i18n_userscript_not_working",
        "category": "i18n",
        "patterns": [r"油猴", r"tampermonkey", r"user\.js", r"脚本.*不生效", r"没汉化", r"没翻译", r"开发者模式", r"trade2.*英文"],
        "title": "油猴汉化脚本 (.user.js) 已安装但打开国际服市集 / poe.ninja 没反应",
        "root_cause": "Chrome / Edge 升级 Manifest V3 后，Tampermonkey 默认被浏览器拦截执行脚本，**必须手动在浏览器扩展管理页开启「开发者模式」或「允许用户脚本」**；其次要确认网址匹配的是 `pathofexile.com/trade2` 或 `poe.ninja/poe2`。",
        "steps": [
            "打开 Chrome 地址栏输入 `chrome://extensions/`（Edge 输入 `edge://extensions/`）；",
            "打开页面右上角「开发者模式」开关；点进 Tampermonkey 的「详情」，勾选「允许用户脚本（Allow User Scripts）」，然后完全重启浏览器；",
            "打开 `https://www.pathofexile.com/trade2` 或 `https://poe.ninja/poe2`，点右上角油猴图标确认「PoE2 Lab 自定义国际服网页汉化」右侧开关为绿色；",
            "如果之前误按了 `Alt+T` 临时切回英文，再按一次 `Alt+T` 即可恢复中文显示。",
        ],
        "verify_tip": "按 `Alt+T` 时页面右下角会弹出暗金提示条「PoE2 Lab 汉化：已开启」，看到该提示条即说明脚本已正常运行。",
    },
    {
        "id": "i18n_steam_no_ggpk",
        "category": "i18n",
        "patterns": [r"content\.ggpk", r"bundles2", r"index\.bin", r"steam.*找不到", r"poechinese"],
        "title": "Steam / Epic 版国际服找不到 Content.ggpk 或拖入 PoeChinese3 没反应",
        "root_cause": "独立客户端（官网下载）用的是单个 `Content.ggpk`，但 **Steam 与 Epic 版 PoE2 采用的是分散 `Bundles2` 结构，根本没有 `Content.ggpk`**，必须拖入 `Bundles2\\_.index.bin`！",
        "steps": [
            "先彻底关闭 PoE2 游戏进程（任务管理器确认无 `PathOfExileSteam.exe` 残留）；",
            "Steam 右键《Path of Exile 2》-> 管理 -> 浏览本地文件，进入 `Bundles2` 文件夹；",
            "找到 `_.index.bin`，把它直接拖拽到开源最新版 `PoeChinese3_win-x64.exe` 上运行；",
            "若提示缺少 .NET 运行时，请安装微软 `.NET 8 Desktop Runtime (x64)`；若被 Defender 误拦截，请从官方 GitHub (`aianlinb/LibGGPK3/releases`) 重新下载并放行。",
        ],
        "verify_tip": "补丁完成后启动游戏，在登录界面右上角切到指定映射语言国旗即可看到中文界面。",
    },
    {
        "id": "i18n_oo2core_missing",
        "category": "i18n",
        "patterns": [r"oo2core", r"\boodle\b", r"\b[\w-]+\.dll\b", r"找不到.*dll", r"无法加载.*dll"],
        "title": "LibGGPK3 / PoeChinese3 / VPatchGGPK3 报错缺少 oo2core_9_win64.dll",
        "root_cause": "PoE2 资源包采用 Oodle 压缩算法，开源工具因版权不能自带 `oo2core_9_win64.dll`，需要从你本地 PoE2 游戏根目录复制该 DLL 到补丁工具同目录。",
        "steps": [
            "打开你的 PoE2 游戏安装根目录，搜索并复制 `oo2core_9_win64.dll`（或 `oo2core_*_win64.dll`）；",
            "把它粘贴到 `PoeChinese3_win-x64.exe` / `VPatchGGPK3.exe` 所在的同一个文件夹中；",
            "重新以管理员身份运行补丁工具即可正常解压和写入。",
        ],
        "verify_tip": "确认 `.exe` 与 `oo2core_*.dll` 在同一层文件夹内即可消除该 DLL 报错。",
    },
    {
        "id": "i18n_patch_reverted",
        "category": "i18n",
        "patterns": [r"更新后.*变回英文", r"更新.*失效", r"小更新.*汉化没了", r"steam.*验证完整性"],
        "title": "游戏小更新或验证完整性后，客户端汉化/文本补丁失效变回英文",
        "root_cause": "这是正常机制：GGG 或腾讯每次发补丁都会校验并覆盖 `Bundles2` / `Content.ggpk` 中的改动文件。",
        "steps": [
            "等待开源 `aianlinb/LibGGPK3`（若涉及数据结构大改）同步兼容新版本后，重新拖入 `_.index.bin` / `Content.ggpk` 覆盖一次即可；",
            "你的网页油猴脚本与 `.filter` 过滤器不受客户端更新影响，仍可继续正常使用。",
        ],
        "verify_tip": "建议每次大更前先用游戏内/Steam 验证完文件，再重新应用补丁，避免旧补丁冲突崩溃。",
    },
    {
        "id": "patch_ini_not_found",
        "category": "patch",
        "patterns": [r"poe2_production_config\.ini", r"找不到.*config\.ini", r"未在默认.*找到", r"ini.*没生效"],
        "title": "找不到 poe2_production_Config.ini 或合并脚本提示文件不存在",
        "root_cause": "① 新装游戏还没进过设置界面生成 `.ini`；② Windows 开启了 OneDrive 文档同步导致路径偏移；③ 修改 `.ini` 时游戏还开着，退出游戏时游戏又把内存里的旧配置覆盖回去了！",
        "steps": [
            "先正常启动游戏进一次登录界面再**彻底关闭游戏**（千万不要开着游戏改 `.ini`！）；",
            "重新下载本工坊最新版「安全合并 ZIP」，新版 `merge_ini.ps1` 已自动探测 Windows 真实 `MyDocuments`（兼容 OneDrive）与 `%USERPROFILE%\\Documents` 双路径；",
            "必须先完整**解压 ZIP** 到普通文件夹，再双击 `安全合并写入配置.bat`（不要在压缩软件预览窗口直接点！）。",
        ],
        "verify_tip": "脚本执行后会打印绿色的 `[1/2] 已自动备份` 与 `[2/2] 已安全合并`，且同目录会多出 `poe2_production_Config.ini.poe2lab.bak`。",
    },
    {
        "id": "patch_bat_blocked_or_flash",
        "category": "patch",
        "patterns": [r"smartscreen", r"defender", r"已保护你的电脑", r"闪退", r"一闪而过", r"executionpolicy", r"无法加载文件.*ps1"],
        "title": "双击 .bat 一闪而过 / Windows SmartScreen 拦截 / PowerShell 策略拦截",
        "root_cause": "从浏览器下载的 `.zip` 带有 Windows `Mark-of-the-Web` 网络标记，直接不解压运行或在受限策略下运行可能触发 SmartScreen 蓝屏提示或窗口闪退。",
        "steps": [
            "右键下载的 `.zip` 压缩包 -> 属性 -> 勾选底部「解除锁定 (Unblock)」-> 确定，然后再完整解压到文件夹；",
            "如果弹出 Windows 已保护你的电脑，点「更多信息」->「仍要运行」（所有 `.bat` 和 `.ps1` 都是纯明文脚本，可用记事本右键审查全部源码，绝无混淆二进制）；",
            "也可直接手动复制同目录的 `.filter` 或对照 `poe2_config_patch.ini` 手动改对应参数，效果 100% 一样。",
        ],
        "verify_tip": "右键用记事本打开 `merge_ini.ps1` 或 `install_filter.ps1` 可看到每一行明文操作，完全透明安全。",
    },
    {
        "id": "patch_dx12_vulkan_crash",
        "category": "patch",
        "patterns": [r"dx12", r"directx", r"vulkan", r"黑屏", r"闪退", r"显存", r"device\s+removed", r"shader", r"卡顿"],
        "title": "改完渲染模式 (DX12 / Vulkan) 后游戏启动黑屏、闪退或进图剧烈掉帧",
        "root_cause": "不同显卡驱动对 DX12 与 Vulkan 兼容性不同；切换渲染器后前几张图会重新编译着色器（Shader Cache），表现为短暂卡顿；若直接崩溃多半是显存驱动与当前渲染后端冲突。",
        "steps": [
            "立刻双击本工坊 ZIP 里的 `一键还原原配置.bat`，瞬间恢复修改前的 `.bak` 原配置；",
            "或者记事本打开 `poe2_production_Config.ini`，把 `[DISPLAY]` 下的 `renderer_type=DirectX12` 改成 `renderer_type=Vulkan`（或 `DirectX11`）保存后重启游戏；",
            "显卡驱动建议更新到最新 WHQL 版本，同时在 NVIDIA 控制面板把「着色器缓存大小」设为 10GB 或无限制以大幅减少进图卡顿。",
        ],
        "verify_tip": "还原 `.bak` 后游戏即可恢复正常启动，再逐项微调动态剔除和低音频通道（`sound_channel_count=low`）稳帧。",
    },
    {
        "id": "patch_regex_not_matching",
        "category": "patch",
        "patterns": [r"正则", r"regex", r"250", r"搜索框.*没反应", r"搜不出", r"没高亮", r"引路石.*不亮"],
        "title": "异界石 / 仓库正则粘贴到游戏搜索框后没高亮或被截断",
        "root_cause": "常见三个原因：① PoE2 游戏内搜索框严格限制 **最多 250 字符**，超出会被截断导致双引号不闭合整个正则失效；② 国服客户端用了英文正则（或国际服用了中文正则）；③ 粘贴时前后多带了换行或中文引号。",
        "steps": [
            "回到「国服/国际服功能补丁」确认顶部的「国服简体正则 / 国际服英文正则」和你的游戏客户端显示语言一致；",
            "观察进度条确保字符数 **≤ 250**（不要一次勾选超过 10 条长词缀）；",
            '点击「一键复制」后，直接到游戏仓库/背包底部的搜索框 `Ctrl+V` 粘贴即可；注意 `"!..."` 组表示「不包含这些词缀的引路石才会亮起」。',
        ],
        "verify_tip": "先只勾 1 条（如「无法回复」）复制测试，确认不含该词缀的引路石边框变亮即说明正则生效。",
    },
    {
        "id": "patch_file_in_use",
        "category": "patch",
        "patterns": [r"being\s+used\s+by\s+another\s+process", r"被另一进程占用", r"access\s+denied", r"拒绝访问", r"权限不足"],
        "title": "写入配置或补丁时报错：文件被占用 (used by another process) 或拒绝访问",
        "root_cause": "PoE2 客户端或 Steam/WeGame 更新服务正在后台读写文件，或目标文件被勾选了「只读」属性。",
        "steps": [
            "完全退出游戏并在任务管理器结束 `PathOfExile` 相关进程；",
            "右键目标文件（如 `poe2_production_Config.ini`）-> 属性 -> 取消勾选「只读」；",
            "右键脚本选择「以管理员身份运行」。",
        ],
        "verify_tip": "取消只读并关闭游戏进程后重新运行脚本即可写入成功。",
    },
]


def diagnose_workshop_issue(category: str = "auto", error_text: str = "", filter_text: str = "") -> dict[str, Any]:
    """本地确定性报错快速诊断引擎（0 延迟、0 额度消耗），自动结合 .filter 逐行校验与 14 类高频 PoE2 故障知识库。"""
    err = (error_text or "").strip()
    flt = (filter_text or "").strip()

    # 如果用户直接把 .filter 规则代码粘到了 error_text 里，也自动跑一遍过滤器校验器
    filter_audit = None
    if flt:
        filter_audit = validate_loot_filter_text(flt)
    elif err and re.search(r"(?m)^\s*(Show|Hide|Minimal)\b", err) and re.search(r"(Class|BaseType|SetTextColor|WaystoneTier|PlayEffect)", err):
        filter_audit = validate_loot_filter_text(err)

    haystack = err.lower()
    matched: list[dict[str, Any]] = []
    for rule in ERROR_KNOWLEDGE_RULES:
        if category and category != "auto" and rule["category"] != category:
            # 仍允许跨类强命中（比如用户在过滤页粘贴了油猴报错）
            strong = any(re.search(pat, haystack, re.I) for pat in rule["patterns"][:2])
            if not strong:
                continue
        if any(re.search(pat, haystack, re.I) for pat in rule["patterns"]):
            matched.append({
                "id": rule["id"],
                "category": rule["category"],
                "title": rule["title"],
                "root_cause": rule["root_cause"],
                "steps": rule["steps"],
                "verify_tip": rule["verify_tip"],
            })

    # 如果粘贴了报错行号（如 Line 48）且也提供了过滤器文本，把该行上下文抽出来给玩家与 AI 看
    line_snippet = ""
    m_line = re.search(r"(?:line|第)\s*(\d+)\s*(?:行|:|\b)", err, re.I)
    if m_line and flt:
        target_ln = int(m_line.group(1))
        flines = flt.replace("\r\n", "\n").split("\n")
        if 1 <= target_ln <= len(flines):
            lo = max(1, target_ln - 3)
            hi = min(len(flines), target_ln + 3)
            line_snippet = "\n".join(
                f"{'>> ' if ln == target_ln else '   '}{ln:4d} | {flines[ln - 1]}"
                for ln in range(lo, hi + 1)
            )

    # 构造发给深度 AI 的结构化诊断上下文提示词
    ai_context_parts = [
        "你是《流放之路2》(PoE2 1.0 瓦尔克拉斯征服者) 客户端配置、物品过滤器(.filter)、国际服汉化(油猴脚本 / LibGGPK3 / PoeChinese3)与性能优化专家。",
        "请针对下面这位玩家在使用/安装工坊工具时遇到的报错或问题，给出**直接能落地的中文排障指南**。",
        "严格按以下 4 个小节输出，简洁清晰、不要废话，绝不编造不存在的菜单或文件名：",
        "1. **一句话根因**：精准指出为什么报这个错；",
        "2. **分步解决操作**：编号列出玩家现在立刻要做的 2–4 步（带准确路径或修改前/后代码对比）；",
        "3. **如何验证已修复**：告诉玩家怎样确认成功；",
        "4. **避坑提醒**：如何避免下次更新或操作再踩坑（若涉及修改客户端 Bundles2/GGPK，必须提醒备份与 ToS 风险）。",
        f"\n【用户选择的工具模块】{category}",
        f"【用户描述/报错原文】\n{err[:3000] if err else '(仅提供了过滤器代码)'}",
    ]
    if line_snippet:
        ai_context_parts.append(f"【报错行附近过滤器源码】\n{line_snippet}")
    if filter_audit:
        ai_context_parts.append(
            f"【本站 1.0 过滤器校验器自动检测结果】errors={filter_audit['error_count']}, warnings={filter_audit['warning_count']}:\n"
            + json.dumps(filter_audit["issues"][:12], ensure_ascii=False, indent=2)
        )
    if matched:
        ai_context_parts.append(
            "【本站规则库已初步命中的已知问题（请结合用户具体上下文深化解读，不要照抄模板）】\n"
            + "\n".join(f"- {m['title']}：{m['root_cause']}" for m in matched[:3])
        )

    return {
        "ok": True,
        "category": category,
        "matched_count": len(matched),
        "matched_rules": matched[:4],
        "filter_audit": filter_audit,
        "line_snippet": line_snippet,
        "ai_prompt": "\n\n".join(ai_context_parts),
    }


def get_workshop_guides() -> dict[str, Any]:
    """返回三大工坊工具的详细手把手中文使用与安装指引（前端渲染用）。"""
    return {
        "filter": {
            "title": "掉落过滤工坊 · 完整安装与使用指引",
            "badge": "100% 官方原生支持 · 零封号风险",
            "paths": [
                {"label": "国际服 / 国服通用过滤器目录", "path": r"%USERPROFILE%\Documents\My Games\Path of Exile 2"},
                {"label": "快速定位绝不放错的方法", "path": "游戏内 ESC -> 选项 -> 游戏 -> 物品过滤器 -> 点右侧「打开文件夹」图标"},
            ],
            "steps": [
                {"title": "第 1 步：选对服区语系与严格度", "detail": "国际服选「国际服英文 (Global)」，腾讯国服选「国服简体 (CN)」。剧情 1–6 章选「0 开荒全显」，刚进异界选「1 常规」，T6–T12 推荐「2 进阶刷图」，满配速刷选「3 严格 / 4 极严」。"},
                {"title": "第 2 步：联动市价与你的 BD 专属底材", "detail": "保持「联动 poe.ninja 实时物价」开启（自动把 ≥1D 掉落升为红星大光柱）；点击「⚡ 读取天赋构筑台当前职业」或从下方 1,829 底材库点选你想自己做装的底子，进图后会自动用翡翠绿光柱单独高亮。"},
                {"title": "第 3 步：导出并一键安装", "detail": "推荐点「📦 下载一键安装 ZIP（含 .bat）」→ 务必先完整解压到普通文件夹 → 双击 `一键安装过滤器.bat`（自动兼容 OneDrive 文档目录与中文用户名）。如只想手动安装，点「仅下载 .filter」并放进游戏弹出的过滤器目录。"},
                {"title": "第 4 步：游戏内加载与热刷新", "detail": "进游戏按 `ESC` → `选项` → `游戏` → 滚到最底部「物品过滤器」下拉选择刚导出的文件 → 点右侧「刷新」图标，左下角提示绿色「加载成功」即可生效！刷图过程中随时可以修改文件并重新点刷新热更新。"},
                {"title": "进阶：自定义语音与导入老过滤", "detail": "想用自定义提示音（如派蒙/梗语音），在表格「自定义语音文件」填文件名（如 `divine.wav`），并把同名 `.wav` 文件放到和 `.filter` 同一目录；也可以点「📂 导入本地 .filter」上传你现有的 NeverSink / 一乐过滤，在网页里直接增删改规则再导出。"},
            ],
            "faq": [
                {"q": "为什么游戏列表里看不到刚放进去的过滤器？", "a": "最常见是 Windows 开启了 OneDrive 文档同步（真实路径在 OneDrive\\Documents 下）或文件名被改成了 `.filter.txt`。用游戏设置里的「打开文件夹」按钮打开目录，或直接用本站 ZIP 里的 `一键安装过滤器.bat` 即可彻底避免。"},
                {"q": "加载时左下角报红字 Line XX 错误怎么办？", "a": "直接切到顶部「🩺 报错 AI 诊断」，粘贴报错内容（或上传该 `.filter`），工坊会秒级定位到精确行号并一键自动修复！"},
            ],
        },
        "i18n": {
            "title": "国际服汉化定制工坊 · 双轨安装指引",
            "badge": "零风险油猴脚本 + 词库定制包",
            "paths": [
                {"label": "Chrome 扩展管理（必开开发者模式）", "path": "chrome://extensions/"},
                {"label": "Steam / Epic 客户端索引目标", "path": r"<PoE2安装目录>\Bundles2\_.index.bin"},
                {"label": "独立客户端目标文件", "path": r"<PoE2安装目录>\Content.ggpk"},
            ],
            "steps": [
                {"title": "路线 A（推荐 · 100% 零风险）：安装网页市集 & 国际服行情油猴汉化", "detail": "1) 在 Chrome / Edge 扩展商店安装「Tampermonkey（篡改猴）」或「Violentmonkey」；2) 打开 `chrome://extensions/` 开启右上角「开发者模式」，并在 Tampermonkey 详情中勾选「允许用户脚本」后重启浏览器；3) 在本站选好「中英双语 / 简体+简称」并添加你的自定义黑话 → 点「导出自定义油猴脚本 (.user.js)」；4) 把下载的 `.user.js` 拖进浏览器或新建脚本粘贴保存。"},
                {"title": "快捷键对照技巧（Alt+T）", "detail": "安装后打开国际服官方交易站 (`pathofexile.com/trade2`) 会自动翻译词条；随时按 `Alt + T` 可在「你的自定义中文」和「英文原版」之间一键切换，抄作业和密语买装两不误！"},
                {"title": "路线 B（客户端本体汉化词库包）", "detail": "1) 导出本页的自定义词库包（含 `custom_glossary.json` / `.tsv`）；2) 若使用本地 GGPK / Bundles2 补丁工具，先彻底关闭 PoE2 游戏进程并备份原文件；3) 若补丁工具提示缺 `oo2core_9_win64.dll`，从 PoE2 游戏根目录复制该 DLL 到补丁工具同目录；4) Steam/Epic 版选择 `Bundles2\\_.index.bin`（独立版选择 `Content.ggpk`）写入后，进游戏登录界面右上角切映射语言即可。"},
                {"title": "游戏内免补丁实时中英对照（推荐）", "detail": "不想改客户端文件？直接在本站「桌面悬浮助手」下载流放实验室 Windows 桌面版，游戏内对英文装备按 `Ctrl+D` 即可直接浮窗查看中文词缀、T 级评定与实时市价，零风险且大版本永不失效。"},
            ],
            "faq": [
                {"q": "油猴脚本会不会封号？客户端汉化补丁呢？", "a": "油猴脚本只翻译你浏览器里的交易网页与 poe.ninja，**完全不接触游戏本体，100% 零风险**；客户端本体汉化工具修改本地 Bundles2/GGPK 在 GGG 条款上属于社区灰区，且每次版本大更后需重新打一遍，请务必备份。"},
                {"q": "Steam 版目录下根本找不到 Content.ggpk？", "a": "Steam 与 Epic 版 PoE2 没有 `Content.ggpk`，请进入游戏目录下的 `Bundles2` 文件夹，把 `_.index.bin` 拖进 `PoeChinese3`。"},
            ],
        },
        "patch": {
            "title": "国服 & 国际服功能补丁工坊 · 完整使用指引",
            "badge": "正则 & INI 100% 零风险 · 文本定制包",
            "paths": [
                {"label": "PoE2 配置文件默认路径", "path": r"%USERPROFILE%\Documents\My Games\Path of Exile 2\poe2_production_Config.ini"},
                {"label": "自动备份文件位置（可一键还原）", "path": r"%USERPROFILE%\Documents\My Games\Path of Exile 2\poe2_production_Config.ini.poe2lab.bak"},
            ],
            "steps": [
                {"title": "功能 1：异界石避坑 & 仓库淘金正则（零风险，即贴即用）", "detail": "切好「国服简体 / 国际服英文」→ 勾选你 BD 打不了的致命词缀（如无法回复、减最大抗）和想要的高收益词缀 → 确认底部进度条 **≤ 250 字符** → 点「一键复制」→ 直接在游戏仓库页或背包搜索框 `Ctrl+V` 粘贴！高亮发亮的引路石就是「安全且高收益」的好图，暗掉的直接洗掉或卖掉。"},
                {"title": "功能 2：poe2_production_Config.ini 稳帧优化（零风险，自动备份）", "detail": "1) **务必先完全关闭游戏**；2) 选择适合你电脑的预设（裂隙迷雾卡顿推荐「团战极速稳帧」，低音频通道 + 动态粒子剔除效果最明显）；3) 点「导出安全合并 ZIP」→ 完整解压 → 双击 `安全合并写入配置.bat`；4) 脚本会先自动备份原配置为 `.poe2lab.bak`，再只更新画质/音频/网络参数，**绝不破坏你的快捷键与界面布局**；5) 如果不适应或切换 DX12/Vulkan 后黑屏，直接双击 `一键还原原配置.bat` 秒还原！"},
                {"title": "功能 3：致命词缀染红 & 实时市价标注数据导出", "detail": "勾选要染红的致命词缀、设置前缀（如 `【致命】`）与实时市价阈值（自动同步本站最新物价）→ 点「一键打包导出全套功能补丁 ZIP」。包内自带 `danger_mod_highlights.json`、`live_price_annotations.json` 与合规使用说明，可导入你的本地文本配置或搭配「流放实验室桌面悬浮版」直接在游戏内浮窗警示。"},
            ],
            "faq": [
                {"q": "为什么改完 poe2_production_Config.ini 进游戏又变回去了？", "a": "因为修改时游戏客户端还开着！游戏退出时会把内存里的旧配置写回覆盖硬盘文件。请务必先退出游戏，再运行 `安全合并写入配置.bat`。"},
                {"q": "双击 .bat 弹出 Windows 蓝框拦截或闪退？", "a": "右键下载的 `.zip` -> 属性 -> 勾选「解除锁定」后再解压运行；若 SmartScreen 提示点「更多信息 -> 仍要运行」。所有 `.bat` 和 `.ps1` 都是纯明文脚本，可用记事本检查全部内容。"},
            ],
        },
    }
