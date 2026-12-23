"""PoE2 Client.txt 本地实时监听与刷图效率引擎（零上传，纯本机只读）。"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

LOG_LINE_RE = re.compile(
    r"^\ufeff?(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+\d+\s+[0-9a-fA-F]+\s+\[[^\]]+\]\s*(.*)$"
)
ENTERED_EN_RE = re.compile(r"[:：]\s*You have entered\s+(.+?)[.。]?\s*$", re.I)
ENTERED_CN_RE = re.compile(
    r"(?:[:：]\s*)?(?:你已进入|你已進入|你进入了|你已經進入|你已经进入|已进入|已進入|进入区域|進入區域)\s*[:：]?\s*(.+?)[.。]?\s*$"
)
GEN_AREA_RE = re.compile(r'Generating\s+level\s+(\d+)\s+area\s+"([^"]+)"', re.I)
DEATH_RE = re.compile(r"(has been slain|已被击杀|被击杀了|被殺死了|阵亡了|你死亡了)", re.IGNORECASE)
CHAR_SELF_EN_RE = re.compile(r":\s*([^\s:：<>]{2,32})\s+(?:has been slain|is now level\s+\d+)", re.I)
CHAR_SELF_CN_RE = re.compile(r"[:：]\s*([^\s:：<>]{2,32})\s*(?:已被击杀|被击杀了|被殺死了|现在达到了\s*\d+\s*级|已达到\s*\d+\s*级)")
WHISPER_RE = re.compile(
    r"@(From|To|来自|來自|发给|發給|发送给|發送給|给|給|向)\s+(?:<[^>]+>\s*)?([^:：]+)[:：]\s*(.+)$",
    re.IGNORECASE,
)
_OUTGOING_WHISPER_TAGS = {"to", "发给", "發給", "发送给", "發送給", "给", "給", "向"}

TRADE_WHISPER_EN_LISTED_IN_RE = re.compile(
    r"I(?:'d|\s+would)\s+like\s+to\s+buy\s+your\s+(.+?)\s+listed\s+for\s+([\d.,]+)\s+([A-Za-z][A-Za-z'\s]{0,30}?)\s+in\s+([^(]+?)(?:\s*\(([^)]+)\))?(?:\s+.*)?$",
    re.IGNORECASE,
)
TRADE_WHISPER_EN_LISTED_SIMPLE_RE = re.compile(
    r"I(?:'d|\s+would)\s+like\s+to\s+buy\s+your\s+(.+?)\s+listed\s+for\s+([\d.,]+)\s+([A-Za-z][A-Za-z' ]{0,24})",
    re.IGNORECASE,
)
TRADE_WHISPER_EN_BULK_RE = re.compile(
    r"I(?:'d|\s+would)\s+like\s+to\s+buy\s+your\s+(.+?)\s+for\s+my\s+([\d.,]+)\s+([A-Za-z][A-Za-z'\s]{0,30}?)(?:\s+in\s+|$)",
    re.IGNORECASE,
)
TRADE_WHISPER_CN_LISTED_RE = re.compile(
    r"(?:想购买|想購買|想买|想買|要买|要買)你在.+?(?:标价|標價|定价|定價)\s*([\d.,]+)\s*((?:卡兰德的魔镜|卡蘭德的魔鏡|[A-Za-z\u4e00-\u9fff]+?))\s*的\s*([^(\n（]+?)(?:\s*[（(]([^）)]+)[）)])?\s*$"
)
TRADE_WHISPER_CN_ALT_RE = re.compile(
    r"(?:想购买|想購買|想买|想買|购买|購買)(?:你的|您的)?\s*(.+?)\s*(?:标价|標價|出价|出價|价格|價格)\s*[:：]?\s*([\d.,]+)\s*([A-Za-z\u4e00-\u9fff]+)(?:\s*[（(]([^）)]+)[）)])?"
)
TRADE_WHISPER_CN_BULK_RE = re.compile(
    r"(?:想用我的|用我的)\s*([\d.,]+)\s*([A-Za-z\u4e00-\u9fff]+)\s*(?:购买|購買|换|換)(?:你的|您的)?\s*([^(\n（]+)"
)
MERCHANT_TRADE_EN_RE = re.compile(
    r"(?:Merchant|Async\s+Trade|Instant\s+Buyout|Your)\s+(.+?)\s+(?:has\s+been\s+sold|was\s+sold|sold)\s+for\s+([\d.,]+)\s+([A-Za-z][A-Za-z' ]{0,24})",
    re.IGNORECASE,
)
MERCHANT_TRADE_CN_RE = re.compile(
    r"(?:你上架的|你的|商人页|商人頁|异步交易|異步交易)\s*(.+?)\s*(?:已售出|已被购买|已被購買)[^0-9]*([\d.,]+)\s*([A-Za-z\u4e00-\u9fff]+)"
)
_STASH_TAB_RE = re.compile(r'(?:stash\s+tab|仓库页|倉庫頁)\s*["“”\'「『]?([^"“”\'」』;,；，]+)["“”\'」』]?', re.I)
_STASH_POS_RE = re.compile(r"(?:left|左)\s*(\d+)\s*[,，;；]?\s*(?:top|上)\s*(\d+)", re.I)

_CURRENCY_META: dict[str, tuple[str, str, float]] = {
    "divine": ("divine", "神圣石", 180.0),
    "div": ("divine", "神圣石", 180.0),
    "divine orb": ("divine", "神圣石", 180.0),
    "divine orbs": ("divine", "神圣石", 180.0),
    "d": ("divine", "神圣石", 180.0),
    "神圣": ("divine", "神圣石", 180.0),
    "神圣石": ("divine", "神圣石", 180.0),
    "神聖": ("divine", "神圣石", 180.0),
    "神聖石": ("divine", "神圣石", 180.0),
    "exalted": ("exalted", "崇高石", 1.0),
    "ex": ("exalted", "崇高石", 1.0),
    "exa": ("exalted", "崇高石", 1.0),
    "exalt": ("exalted", "崇高石", 1.0),
    "exalted orb": ("exalted", "崇高石", 1.0),
    "exalted orbs": ("exalted", "崇高石", 1.0),
    "e": ("exalted", "崇高石", 1.0),
    "崇高": ("exalted", "崇高石", 1.0),
    "崇高石": ("exalted", "崇高石", 1.0),
    "chaos": ("chaos", "混沌石", 3.0),
    "c": ("chaos", "混沌石", 3.0),
    "chaos orb": ("chaos", "混沌石", 3.0),
    "chaos orbs": ("chaos", "混沌石", 3.0),
    "混沌": ("chaos", "混沌石", 3.0),
    "混沌石": ("chaos", "混沌石", 3.0),
    "mirror": ("mirror", "魔镜", 180000.0),
    "mirror of kalandra": ("mirror", "魔镜", 180000.0),
    "魔镜": ("mirror", "魔镜", 180000.0),
    "魔鏡": ("mirror", "魔镜", 180000.0),
    "卡兰德的魔镜": ("mirror", "魔镜", 180000.0),
    "卡蘭德的魔鏡": ("mirror", "魔镜", 180000.0),
    "annul": ("annul", "剥离石", 15.0),
    "orb of annulment": ("annul", "剥离石", 15.0),
    "剥离": ("annul", "剥离石", 15.0),
    "剥离石": ("annul", "剥离石", 15.0),
    "剝離石": ("annul", "剥离石", 15.0),
    "chance": ("chance", "机会石", 8.0),
    "orb of chance": ("chance", "机会石", 8.0),
    "机会石": ("chance", "机会石", 8.0),
    "機會石": ("chance", "机会石", 8.0),
    "vaal": ("vaal", "瓦尔宝珠", 2.0),
    "vaal orb": ("vaal", "瓦尔宝珠", 2.0),
    "瓦尔": ("vaal", "瓦尔宝珠", 2.0),
    "瓦尔宝珠": ("vaal", "瓦尔宝珠", 2.0),
    "瓦爾寶珠": ("vaal", "瓦尔宝珠", 2.0),
    "regal": ("regal", "富豪石", 0.5),
    "regal orb": ("regal", "富豪石", 0.5),
    "富豪": ("regal", "富豪石", 0.5),
    "富豪石": ("regal", "富豪石", 0.5),
    "alchemy": ("alchemy", "点金石", 0.5),
    "alch": ("alchemy", "点金石", 0.5),
    "orb of alchemy": ("alchemy", "点金石", 0.5),
    "点金": ("alchemy", "点金石", 0.5),
    "点金石": ("alchemy", "点金石", 0.5),
    "點金石": ("alchemy", "点金石", 0.5),
    "gold": ("gold", "金币", 0.0),
    "金币": ("gold", "金币", 0.0),
    "金幣": ("gold", "金币", 0.0),
}

NON_MAP_HINTS = (
    "hideout", "藏身处", "藏身處", "clearfell encampment", "清风营地", "清風營地",
    "ardura caravan", "阿杜拉商队", "阿杜拉商隊", "ziggurat encampment", "金字塔营地", "金字塔營地",
    "ziggurat refuge", "金字塔避难所", "金字塔避難所", "高塔避难所", "高塔避難所",
    "kingsmarch", "金司马区", "金司馬區", "the rogue harbour", "登录", "character selection", "角色选择",
    "trial of the sekhemas", "the temple of chaos", "town", "encampment", "refuge", "caravan", "hub",
)

_AREA_CODE_TOWN_RE = re.compile(r"(hideout|town|encampment|refuge|caravan|characterselect|login|hub|kingsmarch)", re.I)

# PoE2 1.0 异界地图 / 高塔 / 要塞 / 巅峰首领 / 试炼 / 藏身处 / 剧情城镇 英文名与内部区域代码 → 官方中文名映射
MAP_EN_TO_CN: dict[str, str] = {
    # 藏身处与城镇
    "limestone hideout": "石灰岩藏身处",
    "canal hideout": "运河藏身处",
    "shrine hideout": "神殿藏身处",
    "felled hideout": "伐木藏身处",
    "dreadnought hideout": "无畏舰藏身处",
    "estate hideout": "庄园藏身处",
    "farmlands hideout": "农田藏身处",
    "prison hideout": "监狱藏身处",
    "ziggurat refuge": "金字塔避难所",
    "ziggurat encampment": "金字塔营地",
    "clearfell encampment": "清风营地",
    "ardura caravan": "阿杜拉商队",
    "kingsmarch": "金司马区",
    "the rogue harbour": "盗贼港湾",
    # 要塞与巅峰首领 / 试炼
    "copper citadel": "青铜要塞（首领）",
    "iron citadel": "钢铁要塞（首领）",
    "stone citadel": "岩石要塞（首领）",
    "the burning monolith": "炽燃巨石（仲裁者）",
    "twisted domain": "扭曲领域（裂隙领主）",
    "crux of nothingness": "虚无核心（迷雾之王）",
    "simulacrum": "拟像裂隙",
    "trial of the sekhemas": "丝克玛试炼",
    "the trial of chaos": "混沌试炼",
    "the temple of chaos": "混沌神殿",
    "moment of zen": "禅意时刻",
    "untainted paradise": "纯净乐园",
    "vaults of kamasa": "卡玛萨宝库",
    "castaway": "荒岛遗民",
    # 异界高塔 (Towers)
    "lost towers": "失落高塔",
    "swamp tower": "沼泽高塔",
    "bluff": "峭壁高塔",
    "mesa": "平顶高塔",
    "alpine ridge": "高山脊高塔",
    "sinking spire": "沉没尖塔",
    # PoE2 1.0 全部异界地图（Endgame Atlas Maps）
    "blooming field": "繁花原野",
    "savannah": "热带草原",
    "steppe": "大草原",
    "sandspit": "沙洲",
    "oasis": "绿洲",
    "crypt": "地穴",
    "augury": "占卜之地",
    "mire": "泥沼",
    "slick": "油泥之地",
    "willow": "柳林",
    "creek": "溪谷",
    "decay": "腐朽之地",
    "sump": "污沼",
    "sun temple": "太阳神殿",
    "forge": "熔炉",
    "channel": "水道",
    "seepage": "渗水坑",
    "ravine": "峡谷",
    "steaming springs": "蒸汽温泉",
    "rustbowl": "锈蚀盆地",
    "vaal factory": "瓦尔工厂",
    "vaal foundry": "瓦尔铸造厂",
    "vaal city": "瓦尔之城",
    "fortress": "要塞",
    "crimson shores": "猩红海岸",
    "sulphuric caverns": "硫磺洞窟",
    "hidden grotto": "隐秘石窟",
    "backwash": "回流湿地",
    "bloodwood": "血木林",
    "rupture": "裂口",
    "headland": "海角",
    "hive": "虫巢",
    "abomination": "憎恶之地",
    "abyss": "深渊裂谷",
    "acropolis": "卫城",
    "arid lake": "干涸湖泊",
    "atoll": "环礁",
    "barrows": "古冢",
    "bastille": "堡垒",
    "beach": "海滩",
    "burial bog": "葬泥沼泽",
    "cabaret": "歌舞厅",
    "canyon": "大峡谷",
    "caverns": "幽暗洞穴",
    "cenotes": "天然井",
    "cliffside": "崖壁",
    "cloister": "修道院",
    "colony": "殖民地",
    "colosseum": "竞技场",
    "conduit": "魔力导管",
    "crater": "陨石坑",
    "creekside": "溪畔",
    "deserted": "荒芜之地",
    "derelict mansion": "废弃庄园",
    "domicile": "居所",
    "dunes": "沙丘",
    "estuary": "河口",
    "excavation": "挖掘场",
    "fields": "原野",
    "flooded mine": "淹水矿井",
    "forest": "密林",
    "fractured lake": "破裂之湖",
    "fungal hollow": "菌丝洞穴",
    "gardens": "花园",
    "ghetto": "贫民窟",
    "glacier": "冰川",
    "graveyard": "墓地",
    "grimhaven": "阴森避风港",
    "grotto": "岩窟",
    "haunted mansion": "闹鬼庄园",
    "highland": "高地",
    "iceberg": "冰山",
    "infested valley": "虫害山谷",
    "jungle valley": "丛林山谷",
    "karst": "喀斯特溶洞",
    "lair": "兽穴",
    "marsh": "湿地",
    "mausoleum": "陵墓",
    "mezzanine": "夹层",
    "mineshaft": "矿道",
    "molten vault": "熔岩宝库",
    "necropolis": "冥城",
    "orchard": "果园",
    "outpost": "前哨站",
    "overgrown": "蔓生遗迹",
    "peninsula": "半岛",
    "plateau": "高原",
    "plaza": "广场",
    "promenade": "林荫道",
    "quarry": "采石场",
    "ramparts": "城墙",
    "reef": "暗礁",
    "ruins": "废墟",
    "sanctuary": "圣殿",
    "scrublands": "灌木荒原",
    "septic": "污浊池",
    "sewers": "下水道",
    "shore": "海岸",
    "shrine": "神祠",
    "silo": "筒仓",
    "spider lair": "蜘蛛巢穴",
    "strand": "海滨",
    "stronghold": "据点",
    "submerged passage": "水下通道",
    "summit": "山巅",
    "temple": "神庙",
    "thicket": "荆棘丛",
    "tomb": "古墓",
    "tower": "高塔",
    "trench": "战壕",
    "tundra": "冻土",
    "undercity": "地下城",
    "vaalsanctum": "瓦尔圣所",
    "wasteland": "荒原",
    "waterways": "水路",
    "wetlands": "湿地荒原",
    "wharf": "码头",
    "woodland": "林地",
    # 剧情常见区
    "clearfell": "清风旷野",
    "mud burrow": "泥潭巢穴",
    "grelwood": "格雷林",
    "red vale": "赤红山谷",
    "grim tangle": "阴森荆棘",
    "cemetery of the eternals": "永恒墓地",
    "hunting grounds": "狩猎场",
    "freythorn": "弗雷荆棘",
    "ogham farmland": "奥格姆农田",
    "ogham village": "奥格姆村庄",
    "ogham manor": "奥格姆庄园",
    "vastiri outskirts": "瓦斯提里郊区",
    "mawduun quarry": "莫顿采石场",
    "traitor's passage": "叛徒通道",
    "halani gates": "哈拉尼之门",
    "keth": "凯斯",
    "the lost city": "失落之城",
    "deshar": "德沙尔",
    "the dreadnought": "无畏舰",
    "sandswept marsh": "风沙沼泽",
    "jungle ruins": "丛林遗迹",
    "infested barrens": "虫害荒地",
    "the drowned city": "沉没之城",
    "utzaal": "乌扎尔",
    "aggorat": "阿戈拉特",
    "the black chambers": "漆黑密室",
}

# PoE2 1.0 开荒剧情自动跟图数据库（奖励 ID 与主控台 CAMPAIGN_10 100% 同步）
CAMPAIGN_ZONES_DB: list[dict[str, Any]] = [
    # ---- Act 1 ----
    {
        "zone_key": "a1_clearfell_encampment",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "清风营地",
        "is_town": True,
        "en_names": ["Clearfell Encampment"],
        "cn_names": ["清风营地", "皆伐营地"],
        "tw_names": ["清風營地", "皆伐營地"],
        "area_codes": ["G1_town"],
        "route_tip": "第一章主城：交任务买移速鞋与药水，出门进清风原野先拿冰抗",
        "rewards": [],
        "next_zone": "清风原野 (Clearfell)",
    },
    {
        "zone_key": "a1_clearfell",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "清风原野",
        "is_town": False,
        "en_names": ["Clearfell"],
        "cn_names": ["清风原野", "清风旷野", "皆伐"],
        "tw_names": ["清風原野", "清風曠野", "皆伐"],
        "area_codes": ["G1_2"],
        "route_tip": "沿边缘找营地BOSS贝拉，击杀后拿+10%冰抗再进泥潭巢穴/格雷林",
        "rewards": [{"id": "a1_beira", "boss": "腐烂群落的贝拉", "label": "永久 +10% 冰霜抗性"}],
        "next_zone": "泥潭巢穴 → 格雷林",
    },
    {
        "zone_key": "a1_mud_burrow",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "泥潭巢穴",
        "is_town": False,
        "en_names": ["Mud Burrow"],
        "cn_names": ["泥潭巢穴", "泥沼巢穴"],
        "tw_names": ["泥潭巢穴", "泥沼巢穴"],
        "area_codes": ["G1_3"],
        "route_tip": "沿墙速找吞噬者击杀拿技能宝石，打完直接回城交任务再去格雷林",
        "rewards": [],
        "next_zone": "格雷林 (The Grelwood)",
    },
    {
        "zone_key": "a1_grelwood",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "格雷林",
        "is_town": False,
        "en_names": ["The Grelwood", "Grelwood"],
        "cn_names": ["格雷林", "格雷伍德"],
        "tw_names": ["格雷林", "格雷伍德"],
        "area_codes": ["G1_4"],
        "route_tip": "先踩中央大树传送点对话，再进赤红山谷拿3枚符文回来解封进阴森荆棘",
        "rewards": [],
        "next_zone": "赤红山谷 → 阴森荆棘",
    },
    {
        "zone_key": "a1_red_vale",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "赤红山谷",
        "is_town": False,
        "en_names": ["The Red Vale", "Red Vale"],
        "cn_names": ["赤红山谷"],
        "tw_names": ["赤紅山谷"],
        "area_codes": ["G1_5"],
        "route_tip": "绕外圈找3座铁锈方尖碑击杀守卫集齐3枚符文，回城附魔后传回格雷林",
        "rewards": [],
        "next_zone": "格雷林 → 阴森荆棘",
    },
    {
        "zone_key": "a1_grim_tangle",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "阴森荆棘",
        "is_town": False,
        "en_names": ["The Grim Tangle", "Grim Tangle"],
        "cn_names": ["阴森荆棘"],
        "tw_names": ["陰森荊棘"],
        "area_codes": ["G1_6"],
        "route_tip": "顺通道直穿寻找出口，小怪可跳过，速进永恒墓地",
        "rewards": [],
        "next_zone": "永恒墓地 (Cemetery of the Eternals)",
    },
    {
        "zone_key": "a1_cemetery",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "永恒墓地",
        "is_town": False,
        "en_names": ["Cemetery of the Eternals", "Mausoleum of the Praetor", "Tomb of the Consort"],
        "cn_names": ["永恒墓地", "执政官陵墓", "王妃古墓"],
        "tw_names": ["永恆墓地", "執政官陵墓", "王妃古墓"],
        "area_codes": ["G1_7", "G1_7_1", "G1_7_2"],
        "route_tip": "清东西两座古墓拿双钥匙，开主墓大门击杀拉克兰进入猎场",
        "rewards": [],
        "next_zone": "猎场 (Hunting Grounds)",
    },
    {
        "zone_key": "a1_hunting_grounds",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "猎场",
        "is_town": False,
        "en_names": ["Hunting Grounds", "The Hunting Grounds"],
        "cn_names": ["猎场", "狩猎场"],
        "tw_names": ["獵場", "狩獵場"],
        "area_codes": ["G1_8"],
        "route_tip": "沿高墙找钟楼BOSS鸦铃拿+2天赋点，顺路进弗雷索恩拿+30精魂后再去农田",
        "rewards": [{"id": "a1_crowbell", "boss": "鸦铃", "label": "永久 +2 天赋技能点"}],
        "next_zone": "弗雷索恩 → 奥格姆农田",
    },
    {
        "zone_key": "a1_freythorn",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "弗雷索恩",
        "is_town": False,
        "en_names": ["Freythorn"],
        "cn_names": ["弗雷索恩", "弗雷荆棘"],
        "tw_names": ["弗雷索恩", "弗雷荊棘"],
        "area_codes": ["G1_9"],
        "route_tip": "激活3座仪式祭坛触发终战，击杀迷雾之王拿永久+30精魂（必做！）",
        "rewards": [{"id": "a1_mistking", "boss": "迷雾之王", "label": "永久 +30 精魂"}],
        "next_zone": "奥格姆农田 (Ogham Farmlands)",
    },
    {
        "zone_key": "a1_ogham_farmlands",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "奥格姆农田",
        "is_town": False,
        "en_names": ["Ogham Farmlands", "Ogham Farmland"],
        "cn_names": ["奥格姆农田"],
        "tw_names": ["奧格姆農田"],
        "area_codes": ["G1_10"],
        "route_tip": "贴边缘找破败小屋捡尤娜的鲁特琴回城换+2天赋点，再进奥格姆村庄",
        "rewards": [{"id": "a1_una", "boss": "尤娜的鲁特琴", "label": "永久 +2 天赋技能点"}],
        "next_zone": "奥格姆村庄 (Ogham Village)",
    },
    {
        "zone_key": "a1_ogham_village",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "奥格姆村庄",
        "is_town": False,
        "en_names": ["Ogham Village", "The Manor Ramparts", "Manor Ramparts"],
        "cn_names": ["奥格姆村庄", "庄园壁垒"],
        "tw_names": ["奧格姆村莊", "莊園壁壘"],
        "area_codes": ["G1_11", "G1_12"],
        "route_tip": "顺坡向上击杀行刑官救蕾莉亚，沿庄园壁垒直通奥格姆庄园",
        "rewards": [],
        "next_zone": "奥格姆庄园 (Ogham Manor)",
    },
    {
        "zone_key": "a1_ogham_manor",
        "act": "Act 1",
        "act_cn": "第一章",
        "name_cn": "奥格姆庄园",
        "is_town": False,
        "en_names": ["Ogham Manor"],
        "cn_names": ["奥格姆庄园"],
        "tw_names": ["奧格姆莊園"],
        "area_codes": ["G1_13"],
        "route_tip": "一层先杀活体仪祭烛台拿+20最大生命，再下潜击杀吉奥诺伯爵进第二章",
        "rewards": [{"id": "a1_candlemass", "boss": "活体仪祭烛台", "label": "永久 +20 最大生命"}],
        "next_zone": "第二章 · 瓦斯提里郊区",
    },
    # ---- Act 2 ----
    {
        "zone_key": "a2_vastiri_outskirts",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "瓦斯提里郊区",
        "is_town": False,
        "en_names": ["Vastiri Outskirts"],
        "cn_names": ["瓦斯提里郊区"],
        "tw_names": ["瓦斯提里郊區"],
        "area_codes": ["G2_1"],
        "route_tip": "沿主道速找拉斯布雷克击杀，解锁阿杜拉商队移动主城",
        "rewards": [],
        "next_zone": "阿杜拉商队 (Ardura Caravan)",
    },
    {
        "zone_key": "a2_ardura_caravan",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "阿杜拉商队",
        "is_town": True,
        "en_names": ["The Ardura Caravan", "Ardura Caravan"],
        "cn_names": ["阿杜拉商队"],
        "tw_names": ["阿杜拉商隊"],
        "area_codes": ["G2_town"],
        "route_tip": "第二章沙漠商队：用沙漠地图台选目的地（采石场→叛徒通道→凯斯/石谷/戴斯哈）",
        "rewards": [],
        "next_zone": "莫顿采石场 / 叛徒通道",
    },
    {
        "zone_key": "a2_mawdun",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "莫顿采石场",
        "is_town": False,
        "en_names": ["Mawdun Quarry", "Mawduun Quarry", "Mawdun Mine"],
        "cn_names": ["莫顿采石场", "莫顿矿坑"],
        "tw_names": ["莫頓採石場", "莫頓礦坑"],
        "area_codes": ["G2_2", "G2_2_1"],
        "route_tip": "直穿采石场进莫顿矿坑解救NPC，随后走叛徒通道开一升华试炼",
        "rewards": [],
        "next_zone": "叛徒通道 (Traitor's Passage)",
    },
    {
        "zone_key": "a2_traitors_passage",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "叛徒通道",
        "is_town": False,
        "en_names": ["Traitor's Passage"],
        "cn_names": ["叛徒通道"],
        "tw_names": ["叛徒通道"],
        "area_codes": ["G2_3"],
        "route_tip": "找封印房间击杀巴尔巴拉拿试炼币解锁丝克玛试炼，再出口进哈拉尼之门",
        "rewards": [],
        "next_zone": "丝克玛试炼 / 哈拉尼之门",
    },
    {
        "zone_key": "a2_trial_sekhemas",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "丝克玛试炼",
        "is_town": False,
        "en_names": ["Trial of the Sekhemas"],
        "cn_names": ["丝克玛试炼"],
        "tw_names": ["絲克瑪試煉"],
        "area_codes": ["Sanctum", "G2_Sanctum"],
        "route_tip": "通关1层丝克玛试炼拿第1次升华(+2升华点)，优先选荣誉回复与水泉房",
        "rewards": [{"id": "a2_trial", "boss": "巴尔巴拉试炼币", "label": "第 1 次升华 (+2 升华点)"}],
        "next_zone": "哈拉尼之门 / 凯斯",
    },
    {
        "zone_key": "a2_halani_gates",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "哈拉尼之门",
        "is_town": False,
        "en_names": ["The Halani Gates", "Halani Gates"],
        "cn_names": ["哈拉尼之门"],
        "tw_names": ["哈拉尼之門"],
        "area_codes": ["G2_4"],
        "route_tip": "沿城门推进击退贾曼拉，回商队解锁凯斯/泰坦石谷/戴斯哈三线",
        "rewards": [],
        "next_zone": "凯斯 (Keth)",
    },
    {
        "zone_key": "a2_keth",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "凯斯",
        "is_town": False,
        "en_names": ["Keth", "The Lost City", "Lost City", "Buried Shrines"],
        "cn_names": ["凯斯", "失落之城", "埋葬神殿"],
        "tw_names": ["凱斯", "失落之城", "埋葬神殿"],
        "area_codes": ["G2_5", "G2_6"],
        "route_tip": "找蛇坑杀卡巴拉拿+2天赋点，刷毒蛇怪拿圣物后再进失落之城取太阳本质",
        "rewards": [{"id": "a2_kabala", "boss": "纠缠之蛇卡巴拉", "label": "永久 +2 天赋技能点"}],
        "next_zone": "泰坦石谷 (Valley of the Titans)",
    },
    {
        "zone_key": "a2_valley_of_titans",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "泰坦石谷",
        "is_town": False,
        "en_names": ["Valley of the Titans", "The Titan Grotto", "Titan Grotto", "Mastodon Badlands"],
        "cn_names": ["泰坦石谷", "泰坦之谷", "泰坦石窟", "乳齿象荒原"],
        "tw_names": ["泰坦石谷", "泰坦之谷", "泰坦石窟", "乳齒象荒原"],
        "area_codes": ["G2_7", "G2_8", "G2_9"],
        "route_tip": "点亮3座封印石碑进石窟，并把两枚圣物镶嵌到石谷祭坛领永久护符/药剂增益",
        "rewards": [{"id": "a2_relic", "boss": "双圣物祭坛", "label": "永久护符充能 / 魔力药剂二选一"}],
        "next_zone": "戴斯哈 (Deshar)",
    },
    {
        "zone_key": "a2_deshar",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "戴斯哈",
        "is_town": False,
        "en_names": ["Deshar", "Path of Mourning"],
        "cn_names": ["戴斯哈", "德沙尔", "哀悼之路"],
        "tw_names": ["戴斯哈", "德沙爾", "哀悼之路"],
        "area_codes": ["G2_10", "G2_11"],
        "route_tip": "沿街搜寻倒地尸体拿遗落的信回商队换+2天赋点，随后进哀悼之路→戴斯哈尖塔",
        "rewards": [{"id": "a2_letter", "boss": "终末之书 (遗落的信)", "label": "永久 +2 天赋技能点"}],
        "next_zone": "戴斯哈尖塔 (Spires of Deshar)",
    },
    {
        "zone_key": "a2_spires_of_deshar",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "戴斯哈尖塔",
        "is_town": False,
        "en_names": ["The Spires of Deshar", "Spires of Deshar"],
        "cn_names": ["戴斯哈尖塔", "德沙尔尖塔"],
        "tw_names": ["戴斯哈尖塔", "德沙爾尖塔"],
        "area_codes": ["G2_12"],
        "route_tip": "先贴边找加鲁坎姐妹神殿拿永久+10%电抗，再找信标回商队吹号角开无畏舰",
        "rewards": [{"id": "a2_sisters", "boss": "加鲁坎姐妹神殿", "label": "永久 +10% 闪电抗性"}],
        "next_zone": "无畏舰 (The Dreadnought)",
    },
    {
        "zone_key": "a2_dreadnought",
        "act": "Act 2",
        "act_cn": "第二章",
        "name_cn": "无畏舰",
        "is_town": False,
        "en_names": ["The Dreadnought", "Dreadnought", "Dreadnought Vanguard"],
        "cn_names": ["无畏舰", "无畏舰先锋"],
        "tw_names": ["無畏艦", "無畏艦先鋒"],
        "area_codes": ["G2_13", "G2_14"],
        "route_tip": "堆高闪电抗性沿甲板直推舰首击杀贾曼拉，二阶段躲沙尘暴进盾，通往第三章",
        "rewards": [],
        "next_zone": "第三章 · 风沙沼泽",
    },
    # ---- Act 3 ----
    {
        "zone_key": "a3_sandswept_marsh",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "风沙沼泽",
        "is_town": False,
        "en_names": ["Sandswept Marsh"],
        "cn_names": ["风沙沼泽"],
        "tw_names": ["風沙沼澤"],
        "area_codes": ["G3_1"],
        "route_tip": "沿左上方向直穿进入金字塔营地，顺路清理门口稀有怪拿补给",
        "rewards": [],
        "next_zone": "金字塔营地 (Ziggurat Encampment)",
    },
    {
        "zone_key": "a3_ziggurat_encampment",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "金字塔营地",
        "is_town": True,
        "en_names": ["Ziggurat Encampment"],
        "cn_names": ["金字塔营地"],
        "tw_names": ["金字塔營地"],
        "area_codes": ["G3_town"],
        "route_tip": "第三章主城：依次清丛林遗迹(+2点)、毒液地穴(永久药剂)、阿扎克泥沼(+30精魂)",
        "rewards": [],
        "next_zone": "丛林遗迹 (Jungle Ruins)",
    },
    {
        "zone_key": "a3_jungle_ruins",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "丛林遗迹",
        "is_town": False,
        "en_names": ["Jungle Ruins"],
        "cn_names": ["丛林遗迹"],
        "tw_names": ["叢林遺跡"],
        "area_codes": ["G3_2"],
        "route_tip": "找巨拳银背猩猩击杀拿+2天赋点（躲开柱子砸地），顺路进毒液地穴再通虫害荒地",
        "rewards": [{"id": "a3_mighty", "boss": "巨拳银背猩猩", "label": "永久 +2 天赋技能点"}],
        "next_zone": "毒液地穴 → 虫害荒地",
    },
    {
        "zone_key": "a3_venom_crypts",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "毒液地穴",
        "is_town": False,
        "en_names": ["The Venom Crypts", "Venom Crypts"],
        "cn_names": ["毒液地穴"],
        "tw_names": ["毒液地穴"],
        "area_codes": ["G3_3"],
        "route_tip": "沿墙搜寻尸体捡毒液瓶，回营地交塞尔维领永久三选一（晕眩/异常/回魔）",
        "rewards": [{"id": "a3_venom", "boss": "塞尔维的毒液药剂", "label": "永久三选一 (晕眩/异常/回魔)"}],
        "next_zone": "虫害荒地 (Infested Barrens)",
    },
    {
        "zone_key": "a3_infested_barrens",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "虫害荒地",
        "is_town": False,
        "en_names": ["Infested Barrens"],
        "cn_names": ["虫害荒地"],
        "tw_names": ["蟲害荒地"],
        "area_codes": ["G3_4"],
        "route_tip": "先踩传送点，优先进阿扎克泥沼拿+30精魂，再走奇美拉湿地拿灵魂核心排水",
        "rewards": [],
        "next_zone": "阿扎克泥沼 → 奇美拉湿地",
    },
    {
        "zone_key": "a3_azak_bog",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "阿扎克泥沼",
        "is_town": False,
        "en_names": ["The Azak Bog", "Azak Bog"],
        "cn_names": ["阿扎克泥沼"],
        "tw_names": ["阿扎克泥沼"],
        "area_codes": ["G3_5"],
        "route_tip": "往高台方向直奔女巫祭坛，击杀伊格纳杜克拿永久+30精魂（备点火抗）",
        "rewards": [{"id": "a3_ignagduk", "boss": "泥沼女巫伊格纳杜克", "label": "永久 +30 精魂"}],
        "next_zone": "奇美拉湿地 (Chimeral Wetlands)",
    },
    {
        "zone_key": "a3_chimeral_wetlands",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "奇美拉湿地",
        "is_town": False,
        "en_names": ["Chimeral Wetlands"],
        "cn_names": ["奇美拉湿地"],
        "tw_names": ["奇美拉濕地"],
        "area_codes": ["G3_6"],
        "route_tip": "击杀奇美拉拿最后通牒解锁混沌试炼，随后进入吉卡尼机械所",
        "rewards": [],
        "next_zone": "混沌试炼 / 吉卡尼机械所",
    },
    {
        "zone_key": "a3_temple_of_chaos",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "混沌试炼",
        "is_town": False,
        "en_names": ["The Temple of Chaos", "Temple of Chaos", "The Trial of Chaos", "Trial of Chaos"],
        "cn_names": ["混沌神殿", "混沌试炼"],
        "tw_names": ["混沌神殿", "混沌試煉"],
        "area_codes": ["Ultimatum", "G3_Ultimatum"],
        "route_tip": "通过4轮试炼击败守卫拿第2次升华(+2升华点)，避开石化/减回复词缀",
        "rewards": [{"id": "a3_chaos", "boss": "奇美拉最后通牒", "label": "第 2 次升华 (+2 升华点)"}],
        "next_zone": "吉卡尼机械所 (Jiquani's Machinarium)",
    },
    {
        "zone_key": "a3_jiquani_machinarium",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "吉卡尼机械所",
        "is_town": False,
        "en_names": ["Jiquani's Machinarium", "Jiquani's Sanctum"],
        "cn_names": ["吉卡尼机械所", "吉卡尼圣所"],
        "tw_names": ["吉卡尼機械所", "吉卡尼聖所"],
        "area_codes": ["G3_7", "G3_8"],
        "route_tip": "多拿1颗灵魂核心开支线门杀黑颚拿+10%火抗，再到圣所启双发电机拿中型核心",
        "rewards": [{"id": "a3_blackjaw", "boss": "残存者黑颚", "label": "永久 +10% 火焰抗性"}],
        "next_zone": "马特兰水道 → 沉没之城",
    },
    {
        "zone_key": "a3_drowned_city",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "沉没之城",
        "is_town": False,
        "en_names": ["The Matlan Waterways", "Matlan Waterways", "The Drowned City", "Drowned City", "The Molten Vault", "The Apex of Filth", "Apex of Filth"],
        "cn_names": ["马特兰水道", "沉没之城", "熔融宝库", "污秽巅峰"],
        "tw_names": ["馬特蘭水道", "沉沒之城", "熔融寶庫", "汙穢巔峰"],
        "area_codes": ["G3_9", "G3_10", "G3_11"],
        "route_tip": "水道拉总闸排水后进沉没之城→污秽巅峰杀女王拿钥匙，回营地进传送门去乌扎尔",
        "rewards": [],
        "next_zone": "乌扎尔 (Utzaal)",
    },
    {
        "zone_key": "a3_utzaal",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "乌扎尔",
        "is_town": False,
        "en_names": ["Utzaal"],
        "cn_names": ["乌扎尔"],
        "tw_names": ["烏扎爾"],
        "area_codes": ["G3_12"],
        "route_tip": "沿主道清到蛇女纳普阿兹（注意长矛收缩圈），击杀后直接进阿戈拉特",
        "rewards": [],
        "next_zone": "阿戈拉特 (Aggorat)",
    },
    {
        "zone_key": "a3_aggorat",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "阿戈拉特",
        "is_town": False,
        "en_names": ["Aggorat"],
        "cn_names": ["阿戈拉特"],
        "tw_names": ["阿戈拉特"],
        "area_codes": ["G3_13"],
        "route_tip": "打怪掉献祭之心后在血祭坛刺杀拿+2天赋点（必拿！），再进漆黑密室",
        "rewards": [{"id": "a3_heart", "boss": "献祭之心祭坛", "label": "永久 +2 天赋技能点"}],
        "next_zone": "漆黑密室 (The Black Chambers)",
    },
    {
        "zone_key": "a3_black_chambers",
        "act": "Act 3",
        "act_cn": "第三章",
        "name_cn": "漆黑密室",
        "is_town": False,
        "en_names": ["The Black Chambers", "Black Chambers"],
        "cn_names": ["漆黑密室"],
        "tw_names": ["漆黑密室"],
        "area_codes": ["G3_14"],
        "route_tip": "沿路直冲多里亚尼机甲战（躲激光与冰火圈），击杀开启第四章卡鲁群岛",
        "rewards": [],
        "next_zone": "第四章 · 金司马区 (Kingsmarch)",
    },
    # ---- Act 4 (Karui Archipelago / Kingsmarch) ----
    {
        "zone_key": "a4_kingsmarch",
        "act": "Act 4",
        "act_cn": "第四章",
        "name_cn": "金司马区",
        "is_town": True,
        "en_names": ["Kingsmarch", "Act 4 Kingsmarch", "Karui Archipelago"],
        "cn_names": ["金司马区", "金斯马奇", "卡鲁群岛"],
        "tw_names": ["金司馬區", "金斯馬奇", "卡魯群島"],
        "area_codes": ["G4_town", "Kingsmarch"],
        "route_tip": "第四章港口主城：找码头出海探索卡鲁群岛，优先拿齐岛屿天赋点与抗性纹身",
        "rewards": [],
        "next_zone": "鲸骨岛 / 希内克拉之眼",
    },
    {
        "zone_key": "a4_karui_isles",
        "act": "Act 4",
        "act_cn": "第四章",
        "name_cn": "卡鲁群岛 · 鲸骨岛",
        "is_town": False,
        "en_names": ["Whakapanu Island", "Isle of Kin", "Kedge Bay", "Singing Caverns", "Abandoned Prison"],
        "cn_names": ["鲸骨岛", "瓦卡帕努岛", "血亲之岛", "锚湾", "歌咏洞窟", "废弃监狱"],
        "tw_names": ["鯨骨島", "瓦卡帕努島", "血親之島", "錨灣", "歌詠洞窟", "廢棄監獄"],
        "area_codes": ["G4_1", "G4_2", "G4_3"],
        "route_tip": "沿群岛海岸绕圈清支线首领拿永久+2天赋点，顺路收集先祖武器碎片",
        "rewards": [{"id": "a4_isle1", "boss": "群岛支线首领", "label": "永久 +2 天赋技能点"}],
        "next_zone": "希内克拉之眼 / 亡者大厅",
    },
    {
        "zone_key": "a4_hinekora",
        "act": "Act 4",
        "act_cn": "第四章",
        "name_cn": "卡鲁群岛 · 元素祭坛",
        "is_town": False,
        "en_names": ["Eye of Hinekora", "Halls of the Dead", "Shrike Island", "Arastas"],
        "cn_names": ["希内克拉之眼", "亡者大厅", "伯劳岛", "阿拉斯塔斯", "元素祭坛"],
        "tw_names": ["希內克拉之眼", "亡者大廳", "伯勞島", "阿拉斯塔斯", "元素祭壇"],
        "area_codes": ["G4_4", "G4_5"],
        "route_tip": "完成亡者试炼与元素祭坛交互，领取永久元素/混沌抗性纹身加成",
        "rewards": [{"id": "a4_isle2", "boss": "群岛抗性纹身试炼", "label": "永久元素/混沌抗性纹身"}],
        "next_zone": "部落之心 / 恩加卡努",
    },
    {
        "zone_key": "a4_heart_of_tribe",
        "act": "Act 4",
        "act_cn": "第四章",
        "name_cn": "卡鲁群岛 · 终章前要塞",
        "is_town": False,
        "en_names": ["Heart of the Tribe", "Ngakanu", "Solitary Confinement", "The Excavation"],
        "cn_names": ["部落之心", "恩加卡努", "孤岛监牢", "挖掘遗址", "终章前要塞"],
        "tw_names": ["部落之心", "恩加卡努", "孤島監牢", "挖掘遺址", "終章前要塞"],
        "area_codes": ["G4_6", "G4_7", "G4_8"],
        "route_tip": "推进部落要塞击杀第四章终战守卫拿+2天赋点，随后进入间章/第五章",
        "rewards": [{"id": "a4_main", "boss": "主线高阶守卫", "label": "永久 +2 天赋技能点"}],
        "next_zone": "第五章 / 间章一",
    },
    # ---- Act 5 / Interlude ----
    {
        "zone_key": "a5_interlude_1",
        "act": "Act 5",
        "act_cn": "间章一",
        "name_cn": "霍尔滕 / 灰烬森林",
        "is_town": False,
        "en_names": ["The Refuge", "Holten", "Ashen Forest", "Wolvenhold", "Scorched Farmlands", "Stones of Serle", "Holten Estate"],
        "cn_names": ["霍尔滕", "灰烬森林", "狼堡", "焦灼农田", "塞尔之石", "间章一"],
        "tw_names": ["霍爾滕", "灰燼森林", "狼堡", "焦灼農田", "塞爾之石", "間章一"],
        "area_codes": ["G5_1", "Int1_"],
        "route_tip": "间章一速通：清支线首领拿永久+2天赋技能书，直推庄园进入间章二",
        "rewards": [{"id": "int_sk1", "boss": "间章技能书 1", "label": "永久 +2 天赋技能点"}],
        "next_zone": "间章二 · 卡里集市",
    },
    {
        "zone_key": "a5_interlude_2",
        "act": "Act 5",
        "act_cn": "间章二",
        "name_cn": "卡里集市 / 奇玛",
        "is_town": False,
        "en_names": ["The Khari Bazaar", "Khari Bazaar", "The Khari Crossing", "Qimah", "Qimah Reservoir", "Sel Khari Sanctuary", "Galai Gates"],
        "cn_names": ["卡里集市", "卡里路口", "奇玛", "奇玛蓄水池", "间章二"],
        "tw_names": ["卡里市集", "卡里路口", "奇瑪", "奇瑪蓄水池", "間章二"],
        "area_codes": ["G5_2", "Int2_"],
        "route_tip": "间章二：击杀隐藏灵体首领拿永久+40精魂(满100基础)并拿技能书+2天赋点",
        "rewards": [
            {"id": "int_spirit40", "boss": "间章隐藏灵体首领", "label": "永久 +40 精魂 (满 100 基础)"},
            {"id": "int_sk2", "boss": "间章技能书 2", "label": "永久 +2 天赋技能点"},
        ],
        "next_zone": "间章三 · 克里亚村",
    },
    {
        "zone_key": "a5_interlude_3",
        "act": "Act 5",
        "act_cn": "间章三",
        "name_cn": "克里亚村 / 冰川潭",
        "is_town": False,
        "en_names": ["Kriar Village", "Glacial Tarn", "Howling Caves", "Etched Ravine", "The Cuachic Vault", "Kriar Peaks"],
        "cn_names": ["克里亚村", "冰川潭", "嚎叫洞穴", "蚀刻峡谷", "间章三"],
        "tw_names": ["克里亞村", "冰川潭", "嚎叫洞穴", "蝕刻峽谷", "間章三"],
        "area_codes": ["G5_3", "Int3_"],
        "route_tip": "间章三：扫清支线拿最后两本技能书(+4天赋点)，出图直通异界避难所开启终局刷图",
        "rewards": [
            {"id": "int_sk3", "boss": "间章技能书 3 & 4", "label": "永久 +4 天赋技能点"},
            {"id": "int_spirit40", "boss": "间章隐藏灵体首领", "label": "永久 +40 精魂 (满 100 基础)"},
        ],
        "next_zone": "异界避难所 · 终局刷图",
    },
]


def _norm_zone_key(s: str) -> str:
    txt = (s or "").strip().lower()
    txt = txt.replace("’", "'").replace("`", "'")
    txt = re.sub(r"\s+", " ", txt).strip(" .。:：")
    return txt


def _build_campaign_index() -> tuple[dict[str, dict[str, Any]], list[tuple[str, dict[str, Any]]]]:
    exact: dict[str, dict[str, Any]] = {}
    code_prefixes: list[tuple[str, dict[str, Any]]] = []
    for entry in CAMPAIGN_ZONES_DB:
        for nm in (
            [entry["name_cn"]]
            + list(entry.get("en_names") or [])
            + list(entry.get("cn_names") or [])
            + list(entry.get("tw_names") or [])
        ):
            nk = _norm_zone_key(nm)
            if nk:
                exact[nk] = entry
                if nk.startswith("the "):
                    exact[nk[4:].strip()] = entry
        for code in entry.get("area_codes") or []:
            ck = str(code or "").strip().lower()
            if ck:
                exact[ck] = entry
                if ck.endswith("_"):
                    code_prefixes.append((ck, entry))
    return exact, code_prefixes


_CAMPAIGN_EXACT_IDX, _CAMPAIGN_CODE_PREFIXES = _build_campaign_index()


def match_campaign_zone(raw_zone: str, area_code: str = "", area_lvl: int = 0) -> dict[str, Any] | None:
    """将客户端日志中的区域名/内部代码匹配为 PoE2 1.0 剧情开荒区域元数据；进入异界终局(Lv.65+)自动返回 None。"""
    lv = int(area_lvl or 0)
    cands: list[str] = []
    for raw in (raw_zone, area_code):
        nk = _norm_zone_key(raw)
        if not nk:
            continue
        cands.append(nk)
        if nk.startswith("the "):
            cands.append(nk[4:].strip())
        no_act = re.sub(r"^act\s*\d+\s*[-:·/ ]*", "", nk).strip()
        if no_act and no_act != nk:
            cands.append(no_act)
        # 兼容 CamelCase 代码（如 G1_Clearfell / ClearfellEncampment）
        camel = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(raw or "").strip()).lower().replace("_", " ").strip()
        if camel and camel not in cands:
            cands.append(camel)

    hit: dict[str, Any] | None = None
    for c in cands:
        if c in _CAMPAIGN_EXACT_IDX:
            hit = _CAMPAIGN_EXACT_IDX[c]
            break
    if hit is None and area_code:
        ac_low = str(area_code).strip().lower()
        for pref, ent in _CAMPAIGN_CODE_PREFIXES:
            if ac_low.startswith(pref):
                hit = ent
                break
    if hit is None:
        return None
    # 异界地图 (Lv.65+) 非剧情城镇区不触发开荒跟图，避免与终局试炼/异界冲突
    if lv >= 65 and not hit.get("is_town"):
        return None
    return {
        "zone_key": hit["zone_key"],
        "act": hit["act"],
        "act_cn": hit.get("act_cn") or hit["act"],
        "name_cn": hit["name_cn"],
        "name_en": (hit.get("en_names") or [""])[0],
        "is_town": bool(hit.get("is_town")),
        "route_tip": hit["route_tip"],
        "rewards": [dict(r) for r in (hit.get("rewards") or [])],
        "next_zone": hit["next_zone"],
        "area_level": lv,
    }


def _normalize_currency_token(raw_cur: str) -> tuple[str, str, float]:
    tok = re.sub(r"\s+", " ", (raw_cur or "").strip()).strip(".,;:!?)）]】").lower()
    if tok in _CURRENCY_META:
        return _CURRENCY_META[tok]
    for k, meta in _CURRENCY_META.items():
        if len(k) >= 2 and (tok.startswith(k) or k in tok):
            return meta
    clean_disp = (raw_cur or "").strip()[:16]
    return clean_disp.lower() or "exalted", clean_disp or "E", 1.0


def _format_stash_hint(raw_stash: str) -> str:
    s = (raw_stash or "").strip()
    if not s:
        return ""
    tm = _STASH_TAB_RE.search(s)
    pm = _STASH_POS_RE.search(s)
    tab = tm.group(1).strip() if tm else ""
    pos = f"L{pm.group(1)}, T{pm.group(2)}" if pm else ""
    if tab and pos:
        return f"{tab} ({pos})"
    return tab or pos or s[:36]


def parse_trade_whisper_message(
    direction: str,
    player: str,
    body: str,
    ts: float,
    ts_str: str,
) -> dict[str, Any] | None:
    """被动解析 PoE2 中/英文交易密语（买单/卖单）或商人直购提示，输出结构化交易单。"""
    text = (body or "").strip()
    if not text:
        return None
    item = ""
    amount_str = ""
    raw_cur = ""
    stash_raw = ""

    m_en1 = TRADE_WHISPER_EN_LISTED_IN_RE.search(text)
    if m_en1:
        item, amount_str, raw_cur, stash_raw = m_en1.group(1), m_en1.group(2), m_en1.group(3), m_en1.group(5) or ""
    else:
        m_en2 = TRADE_WHISPER_EN_LISTED_SIMPLE_RE.search(text)
        if m_en2:
            item, amount_str, raw_cur = m_en2.group(1), m_en2.group(2), m_en2.group(3)
        else:
            m_en3 = TRADE_WHISPER_EN_BULK_RE.search(text)
            if m_en3:
                item, amount_str, raw_cur = m_en3.group(1), m_en3.group(2), m_en3.group(3)
            else:
                m_cn1 = TRADE_WHISPER_CN_LISTED_RE.search(text)
                if m_cn1:
                    amount_str, raw_cur, item, stash_raw = m_cn1.group(1), m_cn1.group(2), m_cn1.group(3), m_cn1.group(4) or ""
                else:
                    m_cn2 = TRADE_WHISPER_CN_ALT_RE.search(text)
                    if m_cn2:
                        item, amount_str, raw_cur, stash_raw = m_cn2.group(1), m_cn2.group(2), m_cn2.group(3), m_cn2.group(4) or ""
                    else:
                        m_cn3 = TRADE_WHISPER_CN_BULK_RE.search(text)
                        if m_cn3:
                            amount_str, raw_cur, item = m_cn3.group(1), m_cn3.group(2), m_cn3.group(3)

    if not item:
        low = text.lower()
        is_generic_trade = any(
            k in low
            for k in (
                "hi, i would like to buy",
                "hi, i'd like to buy",
                "wtb ",
                "listed for",
                "我想买",
                "我想购买",
                "我想購買",
                "标价",
                "標價",
            )
        )
        if not is_generic_trade:
            return None
        item = text[:42]

    try:
        price_amount = float(str(amount_str or "0").replace(",", "")) if amount_str else 0.0
    except Exception:
        price_amount = 0.0
    cur_key, cur_cn, ex_mult = _normalize_currency_token(raw_cur) if raw_cur else ("exalted", "E", 1.0)
    price_ex_est = round(price_amount * ex_mult, 1) if price_amount > 0 else 0.0

    dir_norm = "buy" if direction == "buy" else "sell"
    who = (player or "").strip()[:48]
    clean_item = re.sub(r"\s+", " ", item).strip(" .。\"'“”")[:72]
    sig_src = f"{int(ts)}|{dir_norm}|{who}|{text[:160]}"
    tid = "tr_" + hashlib.sha1(sig_src.encode("utf-8", errors="ignore")).hexdigest()[:12]

    return {
        "id": tid,
        "direction": dir_norm,
        "player": who,
        "item": clean_item,
        "price_amount": round(price_amount, 3) if price_amount % 1 else (int(price_amount) if price_amount else 0),
        "price_currency": cur_key,
        "price_currency_cn": cur_cn,
        "price_exalted_est": price_ex_est,
        "stash": _format_stash_hint(stash_raw),
        "ts": ts,
        "time": ts_str[-8:],
        "raw_text": text[:240],
        "dismissed": False,
    }


def translate_zone_to_cn(raw_zone: str) -> str:
    """将英文地图名或 PoE2 引擎内部代码（如 MapSwampTower / Blooming Field）自动转为流畅中文地图名。"""
    s = (raw_zone or "").strip()
    if not s or re.search(r"[\u4e00-\u9fff]", s):
        return s
    camp_hit = match_campaign_zone(s)
    if camp_hit and camp_hit.get("name_cn"):
        return str(camp_hit["name_cn"])
    # 先处理 CamelCase 内部代码（例如 MapBloomingField -> Blooming Field）
    cleaned = re.sub(r"^(?:Map|Endgame|Tower|Atlas|G\d+_\d+_?)", "", s)
    cleaned = re.sub(r"_+", " ", cleaned)
    cleaned = re.sub(r"([a-z])([A-Z])", r"\1 \2", cleaned).strip()
    for cand in (s.lower(), cleaned.lower()):
        if cand in MAP_EN_TO_CN:
            return MAP_EN_TO_CN[cand]
    # 去掉前缀 "the " 再查
    no_the = re.sub(r"^the\s+", "", cleaned.lower()).strip()
    if no_the in MAP_EN_TO_CN:
        return MAP_EN_TO_CN[no_the]
    # 模糊包含核心地图关键词（如 "Copper Citadel" / "Hideout" / "Tower"）
    low = cleaned.lower()
    if "hideout" in low:
        return "藏身处"
    if "citadel" in low:
        return f"异界要塞 ({cleaned})"
    if "tower" in low:
        return f"异界高塔 ({cleaned})"
    for k, v in MAP_EN_TO_CN.items():
        if len(k) >= 5 and k in low:
            return v
    return cleaned or s


def area_level_to_tier(area_lvl: int) -> int:
    """PoE2 异界区域等级换算引路石阶位：Lv.65=T1 ... Lv.79=T15, Lv.80=T16, Lv.81+=T16+。"""
    lv = int(area_lvl or 0)
    if lv < 65:
        return 0
    return min(16, max(1, lv - 64))


def estimate_default_map_value_ex(area_lvl: int, zone_cn: str = "", d2e: float = 180.0) -> tuple[float, float]:
    """无需玩家手写：按区域等级与地图类型自动推算【默认引路石成本(E), 预期单图产出参考(E)】。"""
    scale = max(0.5, float(d2e or 180.0) / 180.0)
    tier = area_level_to_tier(area_lvl)
    if "要塞" in zone_cn or "仲裁者" in zone_cn:
        return round(25.0 * scale, 1), round(95.0 * scale, 1)
    if tier >= 16:
        return round(22.0 * scale, 1), round(58.0 * scale, 1)
    if tier == 15:
        return round(6.0 * scale, 1), round(28.0 * scale, 1)
    if tier >= 11:
        return round(2.5 * scale, 1), round(14.0 * scale, 1)
    if tier >= 1:
        return round(1.0 * scale, 1), round(6.0 * scale, 1)
    return 0.0, 0.0


def is_hideout_or_town(zone: str) -> bool:
    low = (zone or "").strip().lower()
    if not low:
        return True
    return any(h in low for h in NON_MAP_HINTS)


def is_likely_poe1_path(path_str: str) -> bool:
    """判断路径是否属于《流放之路 1》（严格排除，防止误识别 1 代）。"""
    low = (path_str or "").replace("/", "\\").lower()
    if not low:
        return False
    # 明确包含 2 代特征则不是 1 代
    if any(k in low for k in ("path of exile 2", "pathofexile2", "poe2", "poe 2", "降临", "降臨", "流放之路2", "流放之路 2", "流放2")):
        return False
    # WeGame 1 代固定 Rail ID 为 511，或目录名为 Path of Exile / 流放之路 且不含 2/降临
    low_t = low.rstrip("\\") + "\\"
    if "(511)" in low_t or "\\path of exile\\" in low_t or "\\流放之路\\" in low_t or "\\流放之路(" in low_t:
        return True
    return False


def _is_poe2_game_dir(game_dir: Path) -> bool:
    """判定游戏目录为《流放之路 2》（兼容 Steam/独立端/WeGame 国服与自定义目录名，严格排除 1 代）。"""
    name_low = game_dir.name.lower()
    if "(511)" in name_low:
        return False
    if any(k in name_low for k in ("path of exile 2", "pathofexile2", "poe2", "poe 2", "降临", "降臨", "流放之路2", "流放之路 2", "流放2")):
        return True
    # 若目录名模糊（例如自定义盘符文件夹），检查 PoE2 专属特征（Bundles2 或 PathOfExile* 可执行文件且非 1 代路径）
    if is_likely_poe1_path(str(game_dir)):
        return False
    try:
        has_bundles = (game_dir / "Bundles2" / "_.index.bin").is_file()
        has_poe_exe = False
        for exe in game_dir.glob("*.exe"):
            el = exe.name.lower()
            if "poe2lab" in el or "patcher" in el:
                continue
            if "pathofexile2" in el or "poe2" in el:
                return True
            if "pathofexile" in el:
                has_poe_exe = True
        if has_poe_exe and (has_bundles or (game_dir / "logs" / "Client.txt").is_file() or (game_dir / "logs" / "KakaoClient.txt").is_file()):
            return True
    except Exception:
        pass
    return False


def _detect_running_poe2_dirs() -> list[Path]:
    """零侵入读取当前运行中的 PoE2 游戏进程所在目录（即使装在任意自定义路径也能 100% 瞬间命中）。"""
    dirs: list[Path] = []
    seen: set[str] = set()
    if os.name != "nt":
        return dirs
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32FirstW.restype = wintypes.BOOL
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = wintypes.BOOL
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == wintypes.HANDLE(-1).value:
            return dirs
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                exe_name = (pe.szExeFile or "").lower()
                if ("pathofexile" in exe_name or "poe2" in exe_name) and "poe2lab" not in exe_name and "patcher" not in exe_name:
                    hproc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pe.th32ProcessID)
                    if hproc:
                        try:
                            buf = ctypes.create_unicode_buffer(1024)
                            sz = wintypes.DWORD(1024)
                            if k32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)) and buf.value:
                                p_dir = Path(buf.value).parent
                                for cand_dir in (p_dir, p_dir.parent):
                                    s = str(cand_dir)
                                    if not is_likely_poe1_path(s) and s.lower() not in seen:
                                        seen.add(s.lower())
                                        dirs.append(cand_dir)
                        finally:
                            k32.CloseHandle(hproc)
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k32.CloseHandle(snap)
    except Exception:
        pass
    return dirs


def _registry_poe2_roots() -> list[Path]:
    """从 Windows 注册表读取 Steam / GGG 独立端 / WeGame 真实安装路径（支持任意盘符）。"""
    roots: list[Path] = []
    if os.name != "nt":
        return roots
    try:
        import winreg
    except Exception:
        return roots

    def _add(p: Path) -> None:
        try:
            if p.exists() and p.is_dir():
                roots.append(p)
        except Exception:
            pass

    reg_queries = [
        (winreg.HKEY_CURRENT_USER, r"Software\GrindingGearGames\Path of Exile 2", ("InstallLocation", "InstallDir", "Path")),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\GrindingGearGames\Path of Exile 2", ("InstallLocation", "InstallDir", "Path")),
        (winreg.HKEY_CURRENT_USER, r"Software\Tencent\WeGame", ("InstallPath", "RailAppsPath", "GameInstallPath")),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Tencent\WeGame", ("InstallPath", "RailAppsPath")),
    ]
    for hive, sub, vals in reg_queries:
        try:
            with winreg.OpenKey(hive, sub) as k:
                for vn in vals:
                    try:
                        v, _ = winreg.QueryValueEx(k, vn)
                        if isinstance(v, str) and v.strip():
                            bp = Path(v.strip().strip('"'))
                            _add(bp)
                            _add(bp / "rail_apps")
                            _add(bp.parent / "WeGameApps" / "rail_apps")
                    except Exception:
                        pass
        except Exception:
            pass

    # 扫描标准 Uninstall 注册表中的 Path of Exile 2 / 流放之路：降临 条目
    uninstall_paths = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for hive, sub in uninstall_paths:
        try:
            with winreg.OpenKey(hive, sub) as k:
                i = 0
                while True:
                    try:
                        sk_name = winreg.EnumKey(k, i)
                        i += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(k, sk_name) as sk:
                            dn = ""
                            loc = ""
                            try:
                                dn = str(winreg.QueryValueEx(sk, "DisplayName")[0] or "")
                            except Exception:
                                pass
                            if not any(t in dn.lower() for t in ("path of exile 2", "流放之路：降临", "流放之路降临", "流放之路2")):
                                continue
                            for key_n in ("InstallLocation", "InstallPath"):
                                try:
                                    loc = str(winreg.QueryValueEx(sk, key_n)[0] or "").strip().strip('"')
                                    if loc:
                                        break
                                except Exception:
                                    pass
                            if loc:
                                _add(Path(loc))
                    except Exception:
                        continue
        except Exception:
            pass

    # 扫描 Epic Games Launcher 清单，覆盖自定义盘符的 Epic PathOfExile2 安装目录
    try:
        epic_manifests = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
        if epic_manifests.is_dir():
            import json as _json
            for item_f in epic_manifests.glob("*.item"):
                try:
                    meta = _json.loads(item_f.read_text(encoding="utf-8", errors="ignore"))
                    dn = str(meta.get("DisplayName") or meta.get("AppName") or "").lower()
                    loc = str(meta.get("InstallLocation") or "").strip()
                    if loc and ("path of exile 2" in dn or "pathofexile2" in dn):
                        lp = Path(loc)
                        if (lp / "PathOfExile2" / "Bundles2").is_dir() and not (lp / "Bundles2").is_dir():
                            _add(lp / "PathOfExile2")
                        _add(lp)
                except Exception:
                    continue
    except Exception:
        pass
    return roots


def _steam_library_roots() -> list[Path]:
    """解析注册表与各盘符的 Steam libraryfolders.vdf，自动覆盖用户自定义盘符的 Steam 库。"""
    roots: list[Path] = []
    seen: set[str] = set()
    vdf_candidates: list[Path] = [
        Path(r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"),
        Path(r"C:\Program Files\Steam\steamapps\libraryfolders.vdf"),
    ]
    if os.name == "nt":
        try:
            import winreg
            for hive, sub, vn in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, sub) as k:
                        sp = str(winreg.QueryValueEx(k, vn)[0] or "").strip()
                        if sp:
                            p_steam = Path(sp.replace("/", "\\"))
                            vdf_candidates.insert(0, p_steam / "steamapps" / "libraryfolders.vdf")
                            lib0 = p_steam / "steamapps" / "common"
                            if lib0.exists() and lib0.is_dir() and str(lib0).lower() not in seen:
                                seen.add(str(lib0).lower())
                                roots.append(lib0)
                except Exception:
                    pass
        except Exception:
            pass

    for drv_c in range(ord("C"), ord("Z") + 1):
        drv = Path(f"{chr(drv_c)}:\\")
        if drv.exists():
            for rel in (r"Steam\steamapps\libraryfolders.vdf", r"Games\Steam\steamapps\libraryfolders.vdf", r"SteamLibrary\libraryfolders.vdf"):
                cand = drv / rel
                if cand.exists():
                    vdf_candidates.append(cand)

    for vdf in vdf_candidates:
        if not vdf.exists():
            continue
        try:
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                raw_p = m.group(1).replace("\\\\", "\\")
                lib = Path(raw_p) / "steamapps" / "common"
                if lib.exists() and lib.is_dir() and str(lib).lower() not in seen:
                    seen.add(str(lib).lower())
                    roots.append(lib)
        except Exception:
            pass
    return roots


def _candidate_log_files_in_dir(game_dir: Path) -> list[Path]:
    """在给定游戏目录下检查所有常见 PoE2 日志子路径（含国际服/Epic/WeGame/韩服/子目录）。"""
    out: list[Path] = []
    for rel in (
        Path("logs") / "Client.txt",
        Path("Logs") / "Client.txt",
        Path("logs") / "KakaoClient.txt",
        Path("logs") / "Client_CN.txt",
        Path("PathOfExile2") / "logs" / "Client.txt",
        Path("PathOfExile2") / "Logs" / "Client.txt",
        Path("Client") / "logs" / "Client.txt",
        Path("x64") / "logs" / "Client.txt",
        Path("Client.txt"),
    ):
        p = game_dir / rel
        if p.exists() and p.is_file():
            out.append(p)
    return out


# 腾讯 WeGame 国服客户端磁盘专属目录/文件指纹（国际服 Steam/Epic/独立端绝不会存在）
_CN_DISK_ENTRIES = (
    "AntiCheatExpert",
    "WeGameLauncher",
    "TCLS",
    "TQM64",
    "rail_files",
    "rail_user_data",
    "qbclient64",
    "gamelet",
    "WeGame",
    "wegame",
    "rail_api64.dll",
    "wegame.ini",
    "poe2_helper_sdk.dll",
    "MSDKCore.dll",
    "QQOpenSDK.dll",
    "wxlogin.dll",
    "SSOPlatform.dll",
    "GbSpy64.dll",
    "GameBabyConfig64.dat",
    "rail_game_identify.json",
    "tgp_game_info.ini",
    "Tenio",
    "ACE-BASE",
    "PathOfExile_x64_KG.exe",
)

# 国际服客户端磁盘专属文件指纹（腾讯 WeGame 国服绝不会存在）
_GLOBAL_DISK_FILES = (
    "Content.ggpk",
    "steam_api64.dll",
    "PathOfExileSteam.exe",
    "PathOfExile_x64Steam.exe",
    "PathOfExileEGS.exe",
    "PathOfExileEpic.exe",
    "PathOfExile_x64Epic.exe",
    "EOSSDK-Win64-Shipping.dll",
    "PackCheck.exe",
    "PathOfExile.exe",
)


def read_cn_client_version(game_dir: str | Path) -> str:
    """读取腾讯国服客户端 `TCLS\\mmog_data.xml` 中的 `<Version>` 版本号；缺失或非国服目录返回空串。"""
    raw = str(game_dir or "").strip()
    if not raw:
        return ""
    try:
        root = Path(raw)
        if not root.is_dir():
            return ""
        xml_path = root / "TCLS" / "mmog_data.xml"
        if not xml_path.is_file():
            # 兼容大小写或嵌套子目录
            tcls_dir = next((ch for ch in root.iterdir() if ch.is_dir() and ch.name.lower() == "tcls"), None)
            if tcls_dir is not None:
                xml_path = next(
                    (f for f in tcls_dir.iterdir() if f.is_file() and f.name.lower() == "mmog_data.xml"),
                    xml_path,
                )
        if not xml_path.is_file():
            return ""
        raw_bytes = xml_path.read_bytes()
        text = ""
        if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw_bytes.decode("utf-16", errors="ignore")
        else:
            for enc in ("utf-8-sig", "gb18030", "latin-1"):
                try:
                    text = raw_bytes.decode(enc)
                    break
                except Exception:
                    continue
        if not text:
            return ""
        try:
            import xml.etree.ElementTree as ET

            root_el = ET.fromstring(text.strip())
            for el in root_el.iter():
                tag_name = str(el.tag or "").rsplit("}", 1)[-1].strip().lower()
                if tag_name == "version" and (el.text or "").strip():
                    return (el.text or "").strip()
                if tag_name in ("versioninfo", "mmog_data", "root"):
                    attr_v = el.attrib.get("Version") or el.attrib.get("version") or ""
                    if attr_v.strip():
                        return attr_v.strip()
        except Exception:
            pass
        m = re.search(r"<\s*Version\s*>\s*([^<\r\n]+?)\s*<\s*/\s*Version\s*>", text, re.I)
        if m:
            return m.group(1).strip()
        m_attr = re.search(r'\bVersion\s*=\s*["\']([^"\']+)["\']', text, re.I)
        if m_attr:
            return m_attr.group(1).strip()
    except Exception:
        pass
    return ""


def classify_poe2_dir_realm(game_dir: str) -> str:
    """磁盘真实指纹优先的《流放之路 2》目录服区识别：返回 'cn' / 'global' / 'unknown'。

    修复国际服（Steam/Epic，含带 `Bundles2/HighQ` 或中文路径）被误判为国服的问题：
    (a) 优先检查 100% 明确的国服独有指纹（Client_CN.txt / _CN_DISK_ENTRIES / Bundles2/{Tencent,WeGame,Simplified Chinese} / rail_api/wegame/tgp_game/tenprotect/anticheatexpert/tenio）-> 'cn'；
        绝不把 `Bundles2/HighQ` 当作国服指纹（Steam 国际服同样含 Bundles2/HighQ！）；
    (b) 再检查 100% 明确的国际服独有指纹（steam_api64.dll / PathOfExileSteam.exe / PathOfExileEGS.exe / EOSSDK-Win64-Shipping.dll / Content.ggpk / PackCheck.exe / PathOfExile_x64Epic.exe / PathOfExile.exe）-> 'global'；
    (c) 其次回退平台路径或无国服指纹的 Bundles2/_.index.bin。
    """
    raw = str(game_dir or "").strip()
    if not raw:
        return "unknown"

    # 第一优先级：磁盘真实客户端文件指纹（100% 免疫中文文件夹路径与 Bundles2/HighQ 误判）
    try:
        p = Path(raw)
        if p.is_dir():
            # 支持 Epic 包装目录自动下探至 PathOfExile2\Bundles2
            if not (p / "Bundles2").is_dir() and (p / "PathOfExile2" / "Bundles2").is_dir():
                p = p / "PathOfExile2"

            # (a) 明确国服独有指纹 -> 'cn'
            if (p / "logs" / "Client_CN.txt").is_file():
                return "cn"
            for marker in _CN_DISK_ENTRIES:
                if (p / marker).exists():
                    return "cn"
            has_bundles = (p / "Bundles2" / "_.index.bin").is_file() or (p / "Bundles2").is_dir()
            if has_bundles:
                for cn_b2_sub in ("Tencent", "WeGame", "Simplified Chinese"):
                    if (p / "Bundles2" / cn_b2_sub).exists():
                        return "cn"
            try:
                for ch in p.iterdir():
                    cn_nm = ch.name.lower()
                    if any(tok in cn_nm for tok in ("rail_user_data", "rail_api", "wegame", "tgp_game", "tenprotect", "anticheatexpert", "tenio")):
                        return "cn"
            except Exception:
                pass

            # (b) 明确国际服独有指纹 -> 'global'
            for gfile in _GLOBAL_DISK_FILES:
                if (p / gfile).is_file():
                    return "global"

            # (c) 若目录位于明确腾讯平台路径且不含国际服文件指纹，则判为国服
            low_existing = raw.replace("/", "\\").lower()
            if any(k in low_existing for k in ("wegame", "rail_apps", "\\tgp\\", "2002052", "2002320", "腾讯游戏")):
                return "cn"
            # 真实存在的 PoE2 Bundles2 目录且完全不含上述腾讯国服组件及平台路径 -> 必为国际服（Steam/Epic/自定义中文目录）
            if (p / "Bundles2" / "_.index.bin").is_file():
                return "global"
    except Exception:
        pass

    # 第二优先级（仅磁盘目录不存在或无客户端文件时回退）：只认明确平台启动器特征，绝不按「流放之路/降临」中文名判国服
    low = raw.replace("/", "\\").lower()
    if any(k in low for k in ("steamapps", "\\steam\\", "epic games", "grinding gear games")):
        return "global"
    if any(k in low for k in ("wegame", "rail_apps", "tgp", "2002052", "2002320", "腾讯游戏", "client_cn.txt")):
        return "cn"
    if "steam" in low or "epic" in low:
        return "global"
    return "unknown"


def classify_client_txt_realm(path_str: str) -> str:
    """根据 Client.txt 所属游戏目录真实文件指纹判定归属服区：返回 'cn' / 'global' / 'unknown'。"""
    raw = str(path_str or "").strip()
    if not raw:
        return "unknown"
    try:
        p = Path(raw)
        if p.name.lower() == "client_cn.txt":
            return "cn"
        gdir = p.parent.parent if p.parent.name.lower() == "logs" else p.parent
        det = classify_poe2_dir_realm(str(gdir))
        if det in ("cn", "global"):
            return det
    except Exception:
        pass
    return classify_poe2_dir_realm(raw)


def detect_client_txt_paths(
    extra_dirs: list[str] | None = None,
    prefer_realm: str = "",
) -> list[str]:
    """全维度扫描《流放之路 2》（运行中进程 / 注册表 / Steam VDF / WeGame 国服 / 全盘）的 logs\\Client.txt。

    当指定 prefer_realm ('cn' 或 'global') 时，优先将匹配该服区路径特征的 Client.txt 排在最前，
    同优先级内仍按最近修改时间倒序排列。
    """
    drives = [f"{chr(c)}:\\" for c in range(ord("C"), ord("Z") + 1) if Path(f"{chr(c)}:\\").exists()]
    rel_paths = [
        r"Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Program Files\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Games\SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Games\Path of Exile 2\logs\Client.txt",
        r"Game\Path of Exile 2\logs\Client.txt",
        r"Path of Exile 2\logs\Client.txt",
        r"PoE2\logs\Client.txt",
        r"Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
        r"Program Files\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
        r"Grinding Gear Games\Path of Exile 2\logs\Client.txt",
        r"Program Files\Epic Games\Path of Exile 2\logs\Client.txt",
        r"Program Files\Epic Games\PathOfExile2\logs\Client.txt",
        r"Program Files (x86)\Epic Games\Path of Exile 2\logs\Client.txt",
        r"Program Files (x86)\Epic Games\PathOfExile2\logs\Client.txt",
        r"Epic Games\Path of Exile 2\logs\Client.txt",
        r"Epic Games\PathOfExile2\logs\Client.txt",
        r"WeGameApps\rail_apps\流放之路：降临\logs\Client.txt",
        r"WeGameApps\rail_apps\流放之路降临\logs\Client.txt",
        r"WeGameApps\rail_apps\流放之路2\logs\Client.txt",
        r"WeGameApps\rail_apps\Path of Exile 2\logs\Client.txt",
        r"Program Files (x86)\WeGameApps\rail_apps\流放之路：降临\logs\Client.txt",
        r"Tencent\WeGameApps\rail_apps\流放之路：降临\logs\Client.txt",
        r"腾讯游戏\流放之路：降临\logs\Client.txt",
        r"流放之路：降临\logs\Client.txt",
    ]
    found: list[str] = []
    seen: set[str] = set()

    def _add_if_valid(p: Path) -> None:
        try:
            if not (p.exists() and p.is_file()):
                return
            s = str(p.resolve())
            if is_likely_poe1_path(s):
                return
            if s.lower() not in seen:
                seen.add(s.lower())
                found.append(s)
        except Exception:
            pass

    # 1) 最高优先级：正在运行的游戏进程目录 + 用户已配置的游戏目录
    for raw_d in (extra_dirs or []):
        if raw_d and str(raw_d).strip():
            for lf in _candidate_log_files_in_dir(Path(str(raw_d).strip())):
                _add_if_valid(lf)
    for rdir in _detect_running_poe2_dirs():
        for lf in _candidate_log_files_in_dir(rdir):
            _add_if_valid(lf)

    # 2) 注册表 & Steam libraryfolders.vdf
    for rroot in _registry_poe2_roots():
        for lf in _candidate_log_files_in_dir(rroot):
            _add_if_valid(lf)
        try:
            for ch in rroot.iterdir():
                if ch.is_dir() and _is_poe2_game_dir(ch):
                    for lf in _candidate_log_files_in_dir(ch):
                        _add_if_valid(lf)
        except Exception:
            pass

    for lib in _steam_library_roots():
        for lf in _candidate_log_files_in_dir(lib / "Path of Exile 2"):
            _add_if_valid(lf)

    # 3) 全盘常见安装目录与 WeGame rail_apps 动态子目录扫描
    scan_parent_rels = (
        r"Program Files\Epic Games",
        r"Program Files (x86)\Epic Games",
        r"Epic Games",
        r"WeGameApps\rail_apps",
        r"WeGame\rail_apps",
        r"TGP\rail_apps",
        r"Program Files (x86)\WeGameApps\rail_apps",
        r"Program Files\WeGameApps\rail_apps",
        r"Tencent\WeGameApps\rail_apps",
        r"Games\WeGameApps\rail_apps",
        r"Game\WeGameApps\rail_apps",
        r"Games",
        r"Game",
        r"腾讯游戏",
    )
    for drv in drives:
        for rel in rel_paths:
            _add_if_valid(Path(drv) / rel)
        for prel in scan_parent_rels:
            wg = Path(drv) / prel
            if wg.exists() and wg.is_dir():
                try:
                    for child in wg.iterdir():
                        if child.is_dir() and _is_poe2_game_dir(child):
                            for lf in _candidate_log_files_in_dir(child):
                                _add_if_valid(lf)
                except Exception:
                    pass

    # 按服区偏好（若指定）+ 最近修改时间倒序排列，优先选中目标服区且玩家最近在玩的那一份 Client.txt！
    pref = str(prefer_realm or "").strip().lower()
    if pref in ("cn", "global"):
        def _sort_key(sp: str) -> tuple[int, float]:
            r_tag = classify_client_txt_realm(sp)
            rank = 0 if r_tag == pref else (1 if r_tag == "unknown" else 2)
            try:
                mt = Path(sp).stat().st_mtime if Path(sp).exists() else 0.0
            except Exception:
                mt = 0.0
            return (rank, -mt)

        found.sort(key=_sort_key)
    else:
        found.sort(key=lambda sp: Path(sp).stat().st_mtime if Path(sp).exists() else 0.0, reverse=True)
    return found


def parse_log_lines(lines: list[str], now_ts: float | None = None) -> dict[str, Any]:
    """解析 Client.txt 文本行，输出今日/全量刷图流水、当前图状态与最新交易密语。"""
    now = now_ts or time.time()
    runs: list[dict[str, Any]] = []
    whispers: list[dict[str, Any]] = []
    pending_trades: list[dict[str, Any]] = []
    cur_zone = ""
    cur_zone_start = 0.0
    cur_map: dict[str, Any] | None = None
    cur_campaign_zone: dict[str, Any] | None = None
    hideout_sec = 0.0
    total_deaths = 0
    detected_char = ""
    matched_log_lines = 0
    pending_area_lvl = 0
    pending_area_code = ""
    pending_area_ts = 0.0
    last_chat_enter_ts = -1.0

    def _close_map(end_ts: float) -> None:
        nonlocal cur_map
        if not cur_map:
            return
        dur = max(1, int(end_ts - cur_map["start_ts"]))
        if dur <= 3600:
            cur_map["duration_sec"] = dur
            runs.append(cur_map)
        cur_map = None

    def _record_zone_enter(zone: str, ts: float, ts_str: str, area_lvl: int = 0, area_code: str = "") -> None:
        nonlocal cur_zone, cur_zone_start, cur_map, hideout_sec, cur_campaign_zone
        if cur_zone and cur_zone_start > 0 and is_hideout_or_town(cur_zone):
            gap = max(0.0, ts - cur_zone_start)
            if gap <= 1800:
                hideout_sec += gap

        camp_match = match_campaign_zone(zone, area_code=area_code, area_lvl=area_lvl)
        if camp_match is not None:
            cur_campaign_zone = camp_match
        else:
            # 进入异界地图、藏身处或终局避难所时退出开荒自动跟图状态
            cur_campaign_zone = None

        if is_hideout_or_town(zone):
            if cur_map and (ts - cur_map["last_ts"]) > 600:
                _close_map(cur_map["last_ts"])
        else:
            zone_cn = translate_zone_to_cn(zone)
            tier_n = area_level_to_tier(area_lvl)
            tier_tag = f"T{tier_n}" if tier_n > 0 else ""
            disp_zone = f"{zone_cn} ({tier_tag}·Lv.{area_lvl})" if (area_lvl >= 65 and f"Lv.{area_lvl}" not in zone_cn) else zone_cn
            if cur_map and (cur_map["zone"] == disp_zone or cur_map["zone"].split(" (")[0] == zone_cn) and (ts - cur_map["last_ts"]) <= 600:
                cur_map["portals"] += 1
                cur_map["last_ts"] = ts
            else:
                if cur_map:
                    _close_map(ts)
                est_cost_ex, est_val_ex = estimate_default_map_value_ex(area_lvl, zone_cn)
                cur_map = {
                    "zone": disp_zone,
                    "zone_cn": zone_cn,
                    "tier": tier_n,
                    "start_time": ts_str[-8:],
                    "start_ts": ts,
                    "last_ts": ts,
                    "duration_sec": 0,
                    "portals": 1,
                    "deaths": 0,
                    "whispers": 0,
                    "area_level": area_lvl,
                    "auto_cost_ex": est_cost_ex,
                    "auto_est_value_ex": est_val_ex,
                    "mods_summary": f"{tier_tag} 自动识别（悬停引路石按 Ctrl+C 自动附加词缀与成本）" if tier_tag else "",
                    "hazards": [],
                }
        cur_zone = translate_zone_to_cn(zone)
        cur_zone_start = ts

    # 先扫描一遍是否包含标准聊天区切图文案，若玩家隐藏系统消息或国服改了措辞则自动启用 Generating level 通用引擎兜底！
    has_chat_enter = any(
        ENTERED_EN_RE.search(ln) or ENTERED_CN_RE.search(ln)
        for ln in lines
    )

    for raw in lines:
        m = LOG_LINE_RE.match(raw.strip())
        if not m:
            continue
        matched_log_lines += 1
        ts_str, msg = m.group(1), m.group(2)
        try:
            dt = datetime.strptime(ts_str, "%Y/%m/%d %H:%M:%S")
            ts = dt.timestamp()
        except Exception:
            continue

        # 捕获 PoE2 引擎底层区域生成日志（中英文客户端 100% 都有！）
        gm = GEN_AREA_RE.search(msg)
        if gm:
            pending_area_lvl = int(gm.group(1) or 0)
            pending_area_code = gm.group(2).strip()
            pending_area_ts = ts
            if not has_chat_enter:
                area_code = pending_area_code
                camp_by_code = match_campaign_zone(area_code, area_code=area_code, area_lvl=pending_area_lvl)
                if camp_by_code:
                    _record_zone_enter(camp_by_code["name_cn"], ts, ts_str, pending_area_lvl, area_code=area_code)
                elif _AREA_CODE_TOWN_RE.search(area_code):
                    _record_zone_enter("藏身处 / 城镇", ts, ts_str, 0, area_code=area_code)
                else:
                    clean_code = re.sub(r"^Map", "", area_code)
                    clean_code = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean_code).strip() or area_code
                    _record_zone_enter(clean_code, ts, ts_str, pending_area_lvl, area_code=area_code)
            continue

        # 密语（兼容 @From/@来自 卖单 与 @To/@发给 买单）
        wm = WHISPER_RE.search(msg)
        if wm:
            tag_low = (wm.group(1) or "").strip().lower()
            direction = "buy" if tag_low in _OUTGOING_WHISPER_TAGS else "sell"
            sender = wm.group(2).strip()
            body = wm.group(3).strip()
            parsed_trade = parse_trade_whisper_message(direction, sender, body, ts, ts_str)
            is_trade = bool(parsed_trade) or any(
                k in body.lower()
                for k in ("hi, i would like to buy", "你好", "我想买", "购买", "wtb", "listed for", "神圣", "崇高", "混沌", "divine", "exalted", "chaos")
            )
            if parsed_trade:
                pending_trades.append(parsed_trade)
            if direction == "sell":
                whispers.append({
                    "time": ts_str[-8:],
                    "ts": ts,
                    "sender": sender,
                    "message": body[:180],
                    "is_trade": is_trade,
                    "direction": direction,
                })
                if cur_map and is_trade:
                    cur_map["whispers"] += 1
            continue

        # PoE2 1.0 异步商人直购成交日志（若客户端输出则被动记录）
        mm_en = MERCHANT_TRADE_EN_RE.search(msg)
        mm_cn = MERCHANT_TRADE_CN_RE.search(msg) if not mm_en else None
        if mm_en or mm_cn:
            mm = mm_en or mm_cn
            m_item = (mm.group(1) or "").strip()[:72]
            m_amt_s = (mm.group(2) or "0").replace(",", "")
            m_cur_raw = (mm.group(3) or "").strip()
            try:
                m_amt = float(m_amt_s)
            except Exception:
                m_amt = 0.0
            cur_k, cur_cn, ex_mult = _normalize_currency_token(m_cur_raw)
            sig_m = f"{int(ts)}|merchant|{m_item}|{m_amt}|{cur_k}"
            pending_trades.append({
                "id": "tr_" + hashlib.sha1(sig_m.encode("utf-8", errors="ignore")).hexdigest()[:12],
                "direction": "sell",
                "player": "商人页直购",
                "item": m_item,
                "price_amount": round(m_amt, 3) if m_amt % 1 else (int(m_amt) if m_amt else 0),
                "price_currency": cur_k,
                "price_currency_cn": cur_cn,
                "price_exalted_est": round(m_amt * ex_mult, 1) if m_amt > 0 else 0.0,
                "stash": "Merchant",
                "ts": ts,
                "time": ts_str[-8:],
                "raw_text": msg.strip()[:240],
                "dismissed": False,
            })
            continue

        # 提取当前正在游玩的 PoE2 角色名（升级/死亡等系统日志会自动带角色名）
        cm = CHAR_SELF_EN_RE.search(msg) or CHAR_SELF_CN_RE.search(msg)
        if cm:
            cand_char = cm.group(1).strip()
            if cand_char and not cand_char.lower().startswith(("you", "你", "the")):
                detected_char = cand_char

        # 阵亡
        if DEATH_RE.search(msg):
            total_deaths += 1
            if cur_map:
                cur_map["deaths"] += 1
            continue

        # 进出区域
        em = ENTERED_EN_RE.search(msg) or ENTERED_CN_RE.search(msg)
        if em:
            zone = em.group(1).strip().lstrip(":： ").rstrip(".。")
            near_gen = abs(ts - pending_area_ts) <= 25
            lvl_use = pending_area_lvl if near_gen else 0
            code_use = pending_area_code if near_gen else ""
            last_chat_enter_ts = ts
            _record_zone_enter(zone, ts, ts_str, lvl_use, area_code=code_use)

    # 当前进行中的地图状态
    active_run = None
    if cur_map:
        elapsed = max(0, int(now - cur_map["start_ts"]))
        if not is_hideout_or_town(cur_zone) and elapsed <= 3600:
            active_run = {
                "zone": cur_map["zone"],
                "start_time": cur_map["start_time"],
                "start_ts": cur_map["start_ts"],
                "elapsed_sec": elapsed,
                "deaths": cur_map["deaths"],
            }
        else:
            _close_map(cur_map["last_ts"] + 30)

    total_map_sec = sum(r["duration_sec"] for r in runs)
    avg_sec = int(round(total_map_sec / len(runs))) if runs else 0
    fast_sec = min((r["duration_sec"] for r in runs), default=0)
    total_active = total_map_sec + hideout_sec
    hide_pct = int(round((hideout_sec / total_active) * 100)) if total_active > 0 else 0
    maps_per_hour = round((len(runs) / (total_active / 3600.0)), 1) if total_active >= 60 else (float(len(runs)) if runs else 0.0)
    recent_pending_trades = list(reversed(pending_trades[-8:]))

    return {
        "current_zone": cur_zone or "等待进入游戏区域",
        "in_map": bool(active_run),
        "active_run": active_run,
        "campaign_zone": cur_campaign_zone,
        "is_campaign": bool(cur_campaign_zone),
        "run_count": len(runs),
        "avg_sec": avg_sec,
        "fast_sec": fast_sec,
        "maps_per_hour": maps_per_hour,
        "hideout_sec": int(hideout_sec),
        "hideout_pct": hide_pct,
        "total_deaths": total_deaths,
        "detected_character": detected_char,
        "trade_whisper_count": sum(1 for w in whispers if w["is_trade"]),
        "recent_runs": list(reversed(runs[-40:])),
        "recent_whispers": list(reversed(whispers[-20:])),
        "pending_trades": recent_pending_trades,
    }


DEMO_CLIENT_LOG = """2026/12/14 19:10:02 120001 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
2026/12/14 19:10:42 120042 8a1 [INFO Client 1001] : You have entered Blooming Field.
2026/12/14 19:13:55 120235 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
2026/12/14 19:14:20 120260 8a1 [INFO Client 1001] @From ExileTrader99: Hi, I would like to buy your Omen of Whittling listed for 4 divine in Standard
2026/12/14 19:14:55 120295 8a1 [INFO Client 1001] : You have entered Savannah.
2026/12/14 19:17:44 120464 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
2026/12/14 19:18:10 120490 8a1 [INFO Client 1001] : 你已进入 绝望荒原。
2026/12/14 19:21:05 120665 8a1 [INFO Client 1001] @来自 瓦尔商贩: 你好，我想购买你在瓦尔克拉斯征服者中标价 1 神圣石的 远古颚骨
2026/12/14 19:21:30 120690 8a1 [INFO Client 1001] : 你已进入 藏身处。
2026/12/14 19:22:02 120722 8a1 [INFO Client 1001] : You have entered Mire.
2026/12/14 19:25:18 120918 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
"""


class ClientLogWatcher:
    """后台非阻塞增量监听本地 Client.txt。"""

    def __init__(
        self,
        on_update: Callable[[dict[str, Any]], None] | None = None,
        on_trade_whisper: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.path: str = ""
        self.on_update = on_update
        self.on_trade_whisper = on_trade_whisper
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_size = -1
        self._last_mtime = 0.0
        self._initialized_whispers = False
        self._seen_whisper_keys: set[str] = set()
        # 自动捕获的「待进图引路石 + 已激活碑牌」上下文（零手写！）
        self._pending_waystone: dict[str, Any] | None = None
        self._active_tablets: list[dict[str, Any]] = []
        self._run_meta_by_key: dict[str, dict[str, Any]] = {}
        self._prefer_realm: str = ""
        self.current_campaign_zone: dict[str, Any] | None = None
        self.pending_trades: list[dict[str, Any]] = []
        init_parsed = parse_log_lines([])
        self.snapshot: dict[str, Any] = {
            "watching": False,
            "path": "",
            "detected_paths": detect_client_txt_paths(),
            "pending_map_context": {},
            **init_parsed,
        }

    def attach_map_context(self, appraisal: dict[str, Any]) -> dict[str, Any]:
        """当玩家悬停引路石或碑牌按 Ctrl+C / Ctrl+D 时自动记录其词缀与实时价值，进图时免手写自动挂钩！"""
        if not appraisal or not appraisal.get("ok"):
            return self.get_pending_context()
        kind = appraisal.get("kind")
        if kind == "waystone":
            self._pending_waystone = dict(appraisal)
            self._pending_waystone["captured_at"] = time.strftime("%H:%M:%S")
        elif kind == "tablet":
            # 最多保留最近 3 块激活碑牌（自动按剩余次数摊销单图成本）
            t_copy = dict(appraisal)
            t_copy["captured_at"] = time.strftime("%H:%M:%S")
            self._active_tablets = [t_copy] + [x for x in self._active_tablets if x.get("title_cn") != t_copy.get("title_cn")][:2]
        self._apply_run_meta_to_snapshot()
        return self.get_pending_context()

    def get_pending_context(self) -> dict[str, Any]:
        ws = self._pending_waystone
        tabs = list(self._active_tablets)
        ws_cost = float((ws or {}).get("per_map_cost_ex") or 0.0)
        tab_cost = round(sum(float(t.get("per_map_cost_ex") or 0.0) for t in tabs), 1)
        return {
            "waystone": ws,
            "tablets": tabs,
            "total_auto_cost_ex": round(ws_cost + tab_cost, 1),
            "mods_summary": " · ".join((ws or {}).get("highlight_tags") or []) if ws else "",
            "hazards": list((ws or {}).get("hazards") or []) if ws else [],
        }

    def _apply_run_meta_to_snapshot(self) -> None:
        """把自动捕获到的引路石词缀/碑牌/真实单图成本自动绑定到当前进行中及历史刷图记录。"""
        ctx = self.get_pending_context()
        self.snapshot["pending_map_context"] = ctx
        ar = self.snapshot.get("active_run")
        if isinstance(ar, dict) and ar.get("start_ts"):
            rk = f"{int(ar['start_ts'])}|{ar.get('zone')}"
            if rk not in self._run_meta_by_key and (ctx.get("waystone") or ctx.get("tablets")):
                self._run_meta_by_key[rk] = {
                    "mods_summary": ctx["mods_summary"] or ar.get("mods_summary") or "",
                    "hazards": ctx["hazards"],
                    "auto_cost_ex": ctx["total_auto_cost_ex"],
                    "tablet_names": [t.get("title_cn") for t in ctx["tablets"]],
                }
            meta = self._run_meta_by_key.get(rk)
            if meta:
                ar.update(meta)
        for r in (self.snapshot.get("recent_runs") or []):
            rk = f"{int(r.get('start_ts') or 0)}|{r.get('zone')}"
            meta = self._run_meta_by_key.get(rk)
            if meta:
                r.update(meta)

    def set_path(self, path: str, prefer_realm: str = "") -> dict[str, Any]:
        p = (path or "").strip()
        if prefer_realm in ("cn", "global"):
            self._prefer_realm = prefer_realm
        if p != self.path:
            self._run_meta_by_key.clear()
        self.path = p
        self._last_size = -1
        self._last_mtime = 0.0
        self._initialized_whispers = False
        self._seen_whisper_keys.clear()
        self.snapshot["detected_paths"] = detect_client_txt_paths(prefer_realm=self._prefer_realm)
        self._read_now()
        return self.get_snapshot()

    def load_demo(self) -> dict[str, Any]:
        parsed = parse_log_lines(DEMO_CLIENT_LOG.splitlines())
        self.current_campaign_zone = parsed.get("campaign_zone")
        self.pending_trades = list(parsed.get("pending_trades") or [])
        self.snapshot = {
            "watching": False,
            "demo": True,
            "path": "演示日志 (1.0 国际服 + 国服混合样本)",
            "detected_paths": detect_client_txt_paths(prefer_realm=self._prefer_realm),
            **parsed,
        }
        return self.get_snapshot()

    def start(self, path: str = "", prefer_realm: str = "") -> None:
        if prefer_realm in ("cn", "global"):
            self._prefer_realm = prefer_realm
        if path:
            self.path = path
        elif not self.path:
            found = detect_client_txt_paths(prefer_realm=self._prefer_realm)
            if found:
                self.path = found[0]
        self._read_now()
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="PoE2ClientLogWatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()

    def get_snapshot(self) -> dict[str, Any]:
        snap = dict(self.snapshot)
        snap["campaign_zone"] = self.current_campaign_zone
        snap["is_campaign"] = bool(self.current_campaign_zone)
        snap["pending_trades"] = [dict(t) for t in (self.pending_trades or [])]
        # 实时刷新当前图读秒
        if snap.get("active_run") and snap["active_run"].get("start_ts"):
            ar = dict(snap["active_run"])
            ar["elapsed_sec"] = max(0, int(time.time() - float(ar["start_ts"])))
            snap["active_run"] = ar
        return snap

    def _read_now(self) -> None:
        p = Path(self.path) if self.path else None
        if not p or not p.exists() or not p.is_file():
            empty_parsed = parse_log_lines([])
            self.current_campaign_zone = None
            self.pending_trades = []
            self.snapshot = {
                "watching": False,
                "demo": False,
                "path": self.path,
                "detected_paths": self.snapshot.get("detected_paths") or detect_client_txt_paths(prefer_realm=self._prefer_realm),
                "pending_map_context": self.get_pending_context(),
                **empty_parsed,
            }
            return
        try:
            st = p.stat()
            if st.st_size == self._last_size and st.st_mtime == self._last_mtime:
                return
            self._last_size = st.st_size
            self._last_mtime = st.st_mtime
            # 仅读取末尾 1.5MB，速度极快（<15ms）且覆盖近期刷图记录；自动兼容 UTF-8 / UTF-8-BOM / GB18030
            tail_bytes = 1_500_000
            with p.open("rb") as f:
                if st.st_size > tail_bytes:
                    f.seek(st.st_size - tail_bytes)
                    f.readline()  # 丢弃截断首行
                raw_bytes = f.read()
            raw = raw_bytes.decode("utf-8-sig", errors="replace")
            parsed = parse_log_lines(raw.splitlines())
            if parsed.get("run_count", 0) == 0 and not parsed.get("active_run") and parsed.get("current_zone") == "等待进入游戏区域":
                # 尝试 GB18030 兜底（防止极少数系统/导出日志采用 ANSI/GBK 编码）
                try:
                    raw_gb = raw_bytes.decode("gb18030", errors="replace")
                    parsed_gb = parse_log_lines(raw_gb.splitlines())
                    if parsed_gb.get("run_count", 0) > 0 or parsed_gb.get("active_run") or parsed_gb.get("current_zone") != "等待进入游戏区域":
                        parsed = parsed_gb
                except Exception:
                    pass
            self.current_campaign_zone = parsed.get("campaign_zone")
            self.pending_trades = list(parsed.get("pending_trades") or [])
            self.snapshot = {
                "watching": True,
                "demo": False,
                "path": str(p),
                "detected_paths": self.snapshot.get("detected_paths") or detect_client_txt_paths(),
                **parsed,
            }
            self._apply_run_meta_to_snapshot()
            # 检测新到达的交易密语（首次启动仅登记历史不弹窗，后续新增实时推送交易快捷条）
            whispers = parsed.get("recent_whispers") or []
            if not self._initialized_whispers:
                for w in whispers:
                    self._seen_whisper_keys.add(f"{w.get('ts')}|{w.get('sender')}|{w.get('message')}")
                self._initialized_whispers = True
            else:
                for w in reversed(whispers):
                    key = f"{w.get('ts')}|{w.get('sender')}|{w.get('message')}"
                    if key not in self._seen_whisper_keys:
                        self._seen_whisper_keys.add(key)
                        if w.get("is_trade") and self.on_trade_whisper:
                            try:
                                self.on_trade_whisper(w)
                            except Exception:
                                pass
            if self.on_update:
                self.on_update(self.get_snapshot())
        except Exception:
            pass

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            self._read_now()
            self._stop_evt.wait(1.5)
