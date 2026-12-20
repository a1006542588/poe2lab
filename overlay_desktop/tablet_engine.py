"""PoE2 1.0 碑牌（先驱石板）& 引路石智能估价、做装指南与 12×5 背包网格估价/F2 上架助手。

100% 合规声明：
- 零内存读取、零客户端注入、零无人值守鼠标连点宏。
- 支持三种合法数据来源：
  1. 官方角色背包 API（GET /character-window/get-items，需本机 POESESSID，0.3s 一次性读取 12×5 全部 60 格精确坐标与词缀）
  2. 游戏内无感扫包模式（悬停背包格子按 Ctrl+C / Ctrl+D 自动按当前鼠标位置贴上透明网格价签）
  3. 演示数据一键预览（直观查看 12×5 网格贴价与 F2 引导上架流程）
- F2 快捷上架严格遵循「一次按键一次动作」：高亮下一件待卖格子 + 自动复制推荐标价到剪贴板，玩家手动 Ctrl+点击放入商人并 Ctrl+V 填价。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from typing import Any

try:
    from trade_client import _lookup_zh_to_en, _to_sc, strip_all_patch_tags
except Exception:
    def strip_all_patch_tags(text: str) -> str:
        return (text or "").strip()

    def _lookup_zh_to_en(text: str) -> str:
        return ""

    def _to_sc(text: str) -> str:
        return text or ""

# 流放之路 1 代专属升华职业（严格用于兜底拦截 PoE1 角色，绝不误读 1 代角色！）
POE1_ONLY_CLASSES = {
    "slayer", "gladiator", "champion", "saboteur", "assassin", "trickster",
    "hierophant", "inquisitor", "guardian", "warden", "elementalist", "occultist",
    "necromancer", "berserker", "juggernaut", "chieftain", "ascendant", "raider",
    "scions", "scion", "templar", "marauder", "duelist",
}

GRID_MODES: dict[str, tuple[int, int, str]] = {
    "bag": (12, 5, "背包 12×5"),
    "stash12": (12, 12, "仓库 12×12"),
    "stash24": (24, 24, "大仓 24×24"),
}

# PoE2 1.0 官方 8 大先驱碑牌（石板）基础行情与权重配置（优先拉取 market_snap / poe.ninja 实时底价，离线时按 base_ex 动态缩放）
TABLET_TYPES: dict[str, dict[str, Any]] = {
    "breach": {
        "name_cn": "裂隙石板",
        "short": "裂隙",
        "market_names": ("Breach Tablet", "Breach Precursor Tablet", "裂隙碑牌", "裂隙石板"),
        "keywords": ("裂隙石板", "裂隙碑牌", "裂痕碑牌", "裂痕石板", "裂隙先驱碑牌", "裂隙先驱石板", "裂痕先驱碑牌", "breach precursor tablet", "breach tablet"),
        "base_ex": 20.0,
        "core_mods": [
            ("额外裂隙几率", r"(?:额外.*(?:裂隙|裂痕)|(?:three\s+)?additional\s+breach(?:es)?)", 1.35, "T0 裂隙神词"),
            ("孕育赠礼数量", r"(?:孕育赠礼|胎贈|胎赠|wombgifts?)", 1.45, "1.0 T0 孕育赠礼"),
            ("虫巢之血数量", r"(?:虫巢之血|巢裔之血|hiveblood)", 1.25, "1.0 T1 虫巢之血"),
            ("裂隙怪物密度", r"(?:(?:裂隙|裂痕).*(?:怪物密度|群落规模|怪物群大小|monster\s+density|pack\s+size)|breaches?.*(?:monster\s+density|pack\s+size))", 1.05, "高产裂隙密度"),
            ("裂隙巢穴/紧握之手", r"(?:裂隙巢穴|裂痕巢穴|紧握之手|抑制之手|不稳定裂隙|不穩定裂痕|breach\s+hives?|clasped\s+hand|unstable\s+breach|vruun)", 1.10, "1.0 裂隙增益"),
            ("裂隙碎片数量", r"(?:(?:裂隙|裂痕).*(?:裂片|碎片)|breach\s+splinters?)", 0.75, "裂片加成"),
        ],
        "craft_tip": "裂隙石板 T0 目标：【物品数量% (Quant)】+【孕育赠礼% / 虫巢之血% / 额外裂隙几率% / 裂隙怪群密度%】+【稀有怪数量%】。剩余次数 ≥10 才值得洗，双金词建议 Ctrl+D 实盘核价！",
    },
    "ritual": {
        "name_cn": "驱灵仪式石板",
        "short": "仪式",
        "market_names": ("Ritual Tablet", "Ritual Precursor Tablet", "祭祀碑牌", "驱灵仪式石板"),
        "keywords": ("驱灵仪式石板", "驱灵仪式碑牌", "驱灵碑牌", "驱灵石板", "仪式石板", "仪式碑牌", "祭祀碑牌", "祭祀石板", "儀式碑牌", "祭祀先驱碑牌", "ritual precursor tablet", "ritual tablet"),
        "base_ex": 28.0,
        "core_mods": [
            ("预兆出现几率", r"(?:预兆|預兆|omens?)", 1.55, "T0 预兆几率"),
            ("重骰次数翻倍", r"(?:twice\s+as\s+many\s+times|次数变为两倍|次數變為雙倍|reroll.*additional\s+time|额外重置恩典一次|額外重骰一次)", 2.20, "1.0 T0 双倍/额外重骰"),
            ("免费/减费重骰", r"(?:cost\s+no\s+tribute|不消耗贡品|不消耗貢禮|rerolling\s+favours|重骰|重置恩典|刷新.*(?:费用|次数))", 1.25, "T0 免费/减费重骰"),
            ("额外驱灵祭坛", r"(?:额外.*(?:驱灵|祭坛|神壇)|additional\s+ritual)", 1.40, "T0 额外祭坛"),
            ("延时费用/重现", r"(?:defer|延后|延时|延遲)", 0.90, "延时减费"),
        ],
        "craft_tip": "仪式石板 T0 目标：【预兆出现几率%】+【重骰次数翻倍 / 免费重骰】+【物品数量% / 延时减费】。双机制词价值极高，务必 Ctrl+D 实盘核价！",
    },
    "delirium": {
        "name_cn": "惊悸迷雾石板",
        "short": "惊悸",
        "market_names": ("Delirium Tablet", "Delirium Precursor Tablet", "迷雾碑牌", "惊悸迷雾石板"),
        "keywords": ("惊悸迷雾石板", "惊悸迷雾碑牌", "惊悸石板", "惊悸碑牌", "迷雾石板", "迷雾碑牌", "迷霧碑牌", "譫妄碑牌", "谵妄碑牌", "谵妄石板", "惊悸先驱碑牌", "delirium precursor tablet", "delirium tablet"),
        "base_ex": 35.0,
        "core_mods": [
            ("破溃之镜碎片", r"(?:mirror\s+shards?|破溃之镜碎片|裂鏡碎片|裂镜碎片)", 1.40, "1.0 T0 魔镜碎片"),
            ("迷雾永不消散", r"(?:never\s+dissipates|永不消散)", 2.00, "1.0 T0 永不消散"),
            ("拟像裂片数量", r"(?:拟像(?:碎片|裂片)|幻像斷片|simulacrum\s+splinters?)", 1.15, "碎片增产"),
            ("亢奋度/奖励进度", r"(?:亢奋|亢奮|奖励进度|额外奖励|破溃之镜|破碎之鏡|delirious|reward\s+progress|additional\s+reward|fracturing\s+mirrors?)", 1.00, "惊悸奖励提速"),
            ("惊悸怪群规模", r"(?:(?:惊悸|譫妄|谵妄).*怪(?:物)?群|delirium.*pack)", 0.90, "惊悸怪群"),
        ],
        "craft_tip": "惊悸石板 1.0 底价极高，主打【物品数量%】+【破溃之镜碎片% / 迷雾永不消散 / 拟像裂片%】，高价牌务必 Ctrl+D 实盘核价！",
    },
    "expedition": {
        "name_cn": "先祖秘藏石板",
        "short": "先祖",
        "market_names": ("Expedition Tablet", "Expedition Precursor Tablet", "探险碑牌", "先祖秘藏石板"),
        "keywords": ("先祖秘藏石板", "先祖秘藏碑牌", "先祖石板", "先祖碑牌", "探险石板", "探险碑牌", "探險碑牌", "探险先驱碑牌", "expedition precursor tablet", "expedition tablet"),
        "base_ex": 10.0,
        "core_mods": [
            ("探险日志掉率", r"(?:日志|日誌|logbooks?)", 1.40, "T0 日志掉率"),
            ("符文怪物复制/数量", r"(?:符文怪物|runic\s+monsters?)", 1.25, "T1 符文怪加成"),
            ("维金残片/哨兵", r"(?:维金|維里西姆|verisium)", 1.10, "1.0 维金加成"),
            ("先祖神器数量", r"(?:神器|文物|artifacts?)", 0.95, "神器增产"),
            ("炸药范围/数量", r"(?:炸药|爆破物|explosives?)", 0.80, "炸药扩容"),
        ],
        "craft_tip": "先祖石板 T0 目标：【探险日志掉率%】+【符文怪物复制/数量%】+【物品数量%】，日志单本高价，双核心极易卖出高价。",
    },
    "overseer": {
        "name_cn": "霸主石板",
        "short": "霸主",
        "market_names": ("Overseer Tablet", "Overseer Precursor Tablet", "霸主碑牌", "霸主石板"),
        "keywords": ("霸主石板", "霸主碑牌", "霸主先驱碑牌", "首领石板", "首领碑牌", "总督碑牌", "總督碑牌", "总督石板", "总督先驱碑牌", "overseer precursor tablet", "overseer tablet"),
        "base_ex": 12.0,
        "core_mods": [
            ("首领物品数量", r"(?:(?:首领|頭目).*物品数量|quantity\s+of\s+items\s+dropped\s+by\s+map\s+boss|boss.*quantity)", 1.45, "T0 首领数量"),
            ("首领物品稀有度", r"(?:(?:首领|頭目).*物品稀有度|rarity\s+of\s+items\s+dropped\s+by\s+map\s+boss|boss.*rarity)", 1.05, "首领稀有度"),
            ("首领掉落引路石", r"(?:(?:首领|頭目).*(?:引路石|換界石)|waystones?.*map\s+boss|boss.*waystone)", 0.90, "首领补图"),
            ("首领阿兹莫里/词缀", r"(?:(?:首领|頭目).*(?:阿兹莫里|额外.*词缀)|map\s+boss.*(?:azmeri|additional\s+modifier))", 1.10, "1.0 首领增产"),
        ],
        "craft_tip": "霸主石板专攻首领速刷与高阶引路石续航，核心词：【首领物品数量%】+【全局物品数量%】+【稀有怪%】，高次数满词极值钱！",
    },
    "abyss": {
        "name_cn": "深渊石板",
        "short": "深渊",
        "market_names": ("Abyss Tablet", "Abyss Precursor Tablet", "深渊碑牌", "深渊石板"),
        "keywords": ("深渊石板", "深渊碑牌", "深淵碑牌", "深渊先驱碑牌", "深渊先驱石板", "abyss precursor tablet", "abyssal precursor tablet", "abyss tablet"),
        "base_ex": 28.0,
        "core_mods": [
            ("深渊巨坑双倍奖励", r"(?:abyss\s+pits?.*twice\s+as\s+likely|深渊巨坑.*双倍|深淵坑洞.*兩倍)", 2.20, "1.0 T0 巨坑双倍奖励"),
            ("渎灵通货掉率", r"(?:desecrated\s+currency|渎灵通货|亵渎通货|褻瀆通貨)", 1.50, "1.0 T0 渎灵通货"),
            ("深渊侵占/额外深渊", r"(?:overrun\s+by\s+the\s+abyssal|被深渊侵占|被深淵佔據|(?:additional|four\s+additional)\s+abyss(?:es)?|额外.*深渊|額外.*深淵)", 1.65, "1.0 T0 深渊侵占"),
            ("绝望深渊/深渊首领", r"(?:abyssal\s+(?:depths|boss)|绝望深渊|無盡深淵|深渊首领|深淵頭目)", 1.35, "1.0 深渊首领/绝望深渊"),
            ("深渊宝箱/怪物", r"(?:abyss(?:es|al)?.*(?:trove|hoard|bone|monsters?|rare|modifiers?)|深渊.*(?:宝箱|骨|怪物|稀有|词缀))", 1.10, "深渊怪群/增产"),
        ],
        "craft_tip": "深渊石板 1.0 底价高企，T0 目标：【深渊巨坑双倍奖励】+【渎灵通货掉率%】+【物品数量% / 额外深渊】，高价牌务必 Ctrl+D 实盘核价！",
    },
    "temple": {
        "name_cn": "神庙石板",
        "short": "神庙",
        "market_names": ("Temple Tablet", "Temple Precursor Tablet", "神庙碑牌", "神庙石板"),
        "keywords": ("神庙石板", "神庙碑牌", "神廟碑牌", "瓦尔神庙石板", "瓦尔神庙碑牌", "神庙先驱碑牌", "神庙先驱石板", "temple precursor tablet", "vaal temple tablet", "temple tablet"),
        "base_ex": 12.0,
        "core_mods": [
            ("瓦尔灯塔怪群/召唤", r"(?:(?:pack\s+size|extra\s+packs?).*vaal\s+beacons?|vaal\s+beacons?.*(?:pack\s+size|summon|extra\s+pack|additional\s+monsters?)|(?:瓦尔灯塔|瓦爾烽塔).*(?:怪物群|召唤|額外|额外))", 1.25, "1.0 瓦尔灯塔怪群"),
            ("瓦尔灯塔水晶/宝箱/传奇", r"(?:(?:additional\s+crystal|chests?|unique).*vaal\s+beacons?|vaal\s+beacons?.*(?:crystal|chests?|unique)|(?:瓦尔灯塔|瓦爾烽塔).*(?:水晶|宝箱|寶箱|传奇|傳奇))", 1.20, "1.0 瓦尔灯塔奖励"),
            ("神庙/瓦尔收益", r"(?:vaal\s+beacons?|瓦尔灯塔|瓦爾烽塔|神庙|temple)", 1.00, "神庙收益"),
        ],
        "craft_tip": "神庙石板配【物品数量% + 瓦尔灯塔怪群/宝箱 + 稀有怪物%】收益最佳，单废词建议 3 合 1 重铸台洗新牌。",
    },
    "irradiated": {
        "name_cn": "能量辐照石板",
        "short": "辐照",
        "market_names": ("Irradiated Tablet", "Irradiated Precursor Tablet", "Precursor Tablet", "辐照碑牌", "能量辐照石板"),
        "keywords": ("能量辐照石板", "能量辐照碑牌", "辐照石板", "辐照碑牌", "輻照碑牌", "辐照先驱碑牌", "irradiated precursor tablet", "irradiated tablet"),
        "base_ex": 22.0,
        "core_mods": [
            ("区域等级+1 / 光耀", r"(?:area\s+level|monster\s+level|radiant|irradiation|区域等级|區域等級|怪物等级|光耀|能量辐照)", 1.45, "1.0 Lv+1 / 光耀高物等"),
            ("神龛/保险箱/精华", r"(?:神殿|神龛|宝箱|保险箱|精华|精髓|shrines?|strongbox(?:es)?|essences?)", 1.00, "额外机制"),
        ],
        "craft_tip": "能量辐照石板（通用先驱碑牌）用来给全图+1 区域等级（刷 82 物等底材必备）并叠【物品数量% + 稀有怪%】，单出 T1 数量建议 Ctrl+D 实盘核价！",
    },
}

# 通用碑牌 T0/T1 溢价词缀（适用全部 8 种石板，完整覆盖 PoE2 1.0 EN `in Map` / `in Area` / `in your Maps` + CN + TW）
UNIVERSAL_TABLET_MODS: list[tuple[str, str, float, str]] = [
    ("quant", r"(?:(?:获取|掉落的|找到的)?物品的?数量(?:提高|增加)|增加\s*\d+%?\s*[^\n]*物品(?:的)?数量|quantity\s+of\s+items\s+found(?:\s+in\s+(?:your\s+maps?|map|areas?))?)", 18.0, "物品数量"),
    ("rare_mon", r"(?:稀有怪物(?:数量)?(?:提高|增加)|增加\s*\d+%?\s*[^\n]*稀有怪物|increased\s+number\s+of\s+rare\s+monsters|rare\s+monsters\s+in\s+(?:your\s+maps?|map|areas?))", 2.2, "稀有怪物"),
    ("rare_extra_mod", r"(?:surpassing\s+chance\s+to\s+have\s+an\s+additional\s+modifier|稀有怪物.*(?:满溢|溢出|滿溢).*额外词缀|rare\s+monsters\s+have\s+\d+\s+additional\s+modifier)", 1.35, "稀有怪额外词缀"),
    ("wombgift", r"(?:wombgifts?|孕育赠礼|胎贈|胎赠)", 1.45, "孕育赠礼"),
    ("hiveblood", r"(?:hiveblood|虫巢之血|巢裔之血)", 1.25, "虫巢之血"),
    ("iir", r"(?:(?:获取|掉落的|找到的)?物品的?稀有度(?:提高|增加)|增加\s*\d+%?\s*[^\n]*物品(?:的)?稀有度|increased\s+rarity\s+of\s+items(?:\s+found)?(?:\s+in\s+(?:your\s+maps?|map|areas?))?)", 1.35, "物品稀有度"),
    ("pack_size", r"(?:怪物群(?:落)?(?:规模|大小)(?:提高|增加)|增加\s*\d+%?\s*[^\n]*怪物群(?:落)?(?:规模|大小)|increased\s+pack\s+size(?:\s+in\s+(?:your\s+maps?|map|areas?))?)", 3.5, "怪群规模"),
    ("waystone_qty", r"(?:(?:引路石|換界石|换界石)(?:数量|數量|掉落).*(?:提高|增加)|增加\s*\d+%?\s*[^\n]*(?:引路石|換界石)|waystones?\s+found.*increased|quantity\s+of\s+waystones?\s+found)", 0.75, "引路石掉率"),
    ("magic_mon", r"(?:魔法怪物(?:数量)?(?:提高|增加)|增加\s*\d+%?\s*[^\n]*魔法怪物|magic\s+monsters)", 0.55, "魔法怪物"),
    ("xp_gain", r"(?:经验值?(?:获取)?(?:提高|增加)|增加\s*\d+%?\s*[^\n]*經驗|increased\s+experience(?:\s+gain)?)", 0.90, "经验加成"),
    ("essence", r"(?:精华|精髓|essences?)", 1.4, "额外精华"),
    ("strongbox", r"(?:保险箱|保險箱|稀有宝箱|strongbox(?:es)?|rare\s+chest)", 1.5, "额外保险箱"),
    ("shrine", r"(?:神殿|神龛|shrines?)", 1.2, "额外神龛"),
    ("azmeri", r"(?:azmeri|阿兹莫里|阿茲莫里)", 1.3, "阿兹莫里之灵"),
    ("rogue_exile", r"(?:rogue\s+exiles?|盗贼流放者|盜賊流亡者)", 1.2, "盗贼流放者"),
    ("gold", r"(?:金币|金幣|gold\s+found)", 0.65, "金币加成"),
]

# 引路石高危词缀识别（自动警示玩家避免暴毙）
WAYSTONE_HAZARDS: list[tuple[str, str]] = [
    ("元素反射", r"(?:反射.*元素|reflect.*elemental)"),
    ("物理反射", r"(?:反射.*物理|reflect.*physical)"),
    ("降低最大抗性", r"(?:最大.*抗性.*(?:降低|-)|minus.*maximum.*resistance|-\d+%\s+maximum)"),
    ("无法回复/偷取", r"(?:无法回复|不能偷取|cannot\s+regenerate|cannot\s+leech)"),
    ("怪物暴击+爆伤", r"(?:怪物.*暴击|monsters\s+have.*critical)"),
    ("元素要害/时空锁链", r"(?:玩家被.*诅咒|cursed\s+with\s+(?:elemental\s+weakness|temporal\s+chains|enfeeble))"),
    ("燃烧/感电地面", r"(?:燃烧地面|感电地面|冰缓地面|burning\s+ground|shocked\s+ground)"),
    ("怪物额外混沌伤", r"(?:获得.*额外混沌|extra\s+chaos\s+damage)"),
    ("护甲/闪避大幅降低", r"(?:玩家的护甲|玩家的闪避|less\s+armour|less\s+evasion)"),
]

_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
_TABLET_USES_LINE_RE = re.compile(
    r"^(?:(?:剩余使用次数|剩餘使用次數|剩余次数|剩餘次數|uses?\s+remaining)\s*[:：]?\s*\d+|\d+\s*(?:uses?\s+remaining|maps?\s+in\s+range)|(?:剩余|剩餘)\s*\d+\s*次(?:使用(?:次数|次數)?)?)$",
    re.I,
)
_TABLET_IMPLICIT_MECH_RE = re.compile(
    r"(?:adds\s+(?:an\s+otherworldy?\s+breach|ritual\s+altars|a\s+mirror\s+of\s+delirium|a\s+kalguuran\s+expedition|abysses|vaal\s+beacons|irradiated)\s+to\s+a\s+map"
    r"|empowers\s+the\s+map\s+boss\s+of\s+a\s+map"
    r"|为一张地图增加|强化一张地图中的地图首领|在地圖內加入|強化帶有頭目的地圖)",
    re.I,
)
_DISK_MARKET_SNAP_CACHE: tuple[float, dict[str, Any]] | None = None


def _load_fallback_market_snap() -> dict[str, Any] | None:
    """当调用方未显式传入 market_snap 时，惰性读取本机最新 market_cache.json 获取 1.0 实时碑牌底价。"""
    global _DISK_MARKET_SNAP_CACHE
    try:
        from config_store import MARKET_CACHE_PATH
        if not MARKET_CACHE_PATH.is_file():
            return None
        mt = float(MARKET_CACHE_PATH.stat().st_mtime)
        if _DISK_MARKET_SNAP_CACHE and _DISK_MARKET_SNAP_CACHE[0] == mt:
            return _DISK_MARKET_SNAP_CACHE[1]
        data = json.loads(MARKET_CACHE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("items"):
            _DISK_MARKET_SNAP_CACHE = (mt, data)
            return data
    except Exception:
        pass
    return None


def _lookup_live_tablet_floor_ex(
    t_key: str,
    market_snap: dict[str, Any] | None,
    d2e: float,
    realm: str = "global",
) -> float:
    """从实时 market_snap (poe.ninja PrecursorTablets / cn_live) 查询指定碑牌的实时崇高石底价。"""
    tcfg = TABLET_TYPES.get(t_key)
    if not tcfg:
        return 0.0
    snap = market_snap if market_snap is not None else _load_fallback_market_snap()
    if not isinstance(snap, dict):
        return 0.0
    d2e_safe = max(20.0, float(d2e or 180.0))
    names_raw = tuple(tcfg.get("market_names") or ())
    names_low = {str(n).strip().lower() for n in names_raw if n}
    names_sc = {_to_sc(str(n)).strip().lower() for n in names_raw if n}
    targets = names_low | names_sc

    # 1) 国服实盘优先查 cn_live.prices_map
    if str(realm or "global").strip().lower() == "cn":
        cn_live = snap.get("cn_live")
        if isinstance(cn_live, dict) and isinstance(cn_live.get("prices_map"), dict):
            pmap = cn_live["prices_map"]
            for nm in names_raw:
                rec = pmap.get(nm) or pmap.get(nm.lower()) or pmap.get(_to_sc(nm))
                if isinstance(rec, dict):
                    ex_v = float(rec.get("exalted") or 0.0)
                    div_v = float(rec.get("divine") or 0.0)
                    if ex_v > 0:
                        return ex_v
                    if div_v > 0:
                        return div_v * d2e_safe

    # 2) 查 poe.ninja / market_snap["items"]（严格排除传奇碑牌 UniqueTablets！）
    for it in (snap.get("items") or []):
        if not isinstance(it, dict):
            continue
        api_t = str(it.get("api_type") or "")
        cat_s = str(it.get("category") or "")
        if api_t.startswith("Unique") or cat_s.startswith("传奇"):
            continue
        en_n = str(it.get("name_en") or it.get("name") or "").strip().lower()
        cn_n = _to_sc(str(it.get("name_cn") or "")).strip().lower()
        if (en_n and en_n in targets) or (cn_n and cn_n in targets):
            div_v = float(it.get("divine") or 0.0)
            ex_v = float(it.get("exalted") or 0.0)
            if div_v > 0:
                return round(div_v * d2e_safe, 2)
            if ex_v > 0:
                return ex_v
    return 0.0


def detect_tablet_type(header_blob: str, item_class: str = "", full_blob: str = "") -> str | None:
    """仅基于物品类别与头部名称识别 8 大先驱碑牌（石板），泛称先驱碑牌结合基底推断真实类型，绝不因普通装备词缀误触发。"""
    low = _to_sc(header_blob or "").lower()
    cls_low = _to_sc(item_class or "").lower()
    # 先按 8 大具体石板匹配（此时 irradiated 不含泛称先驱碑牌，绝不会误吞深渊/神庙！）
    for tkey, cfg in TABLET_TYPES.items():
        if any(k in low for k in cfg["keywords"]):
            return tkey
    is_generic_tablet = (
        any(k in cls_low for k in ("碑牌", "石板", "tablet", "precursor"))
        or any(k in low for k in ("先驱石板", "先驱碑牌", "precursor tablet", "碑牌", "石板", "tablet"))
    )
    if is_generic_tablet:
        body_low = _to_sc(full_blob or "").lower()
        if body_low:
            if any(k in body_low for k in ("otherworldy breach", "otherworldly breach", "异界裂隙", "一個裂痕", "一个裂痕")):
                return "breach"
            if any(k in body_low for k in ("adds ritual altars", "驱灵祭坛", "祭祀神壇", "祭祀神坛")):
                return "ritual"
            if any(k in body_low for k in ("mirror of delirium", "惊悸迷雾之镜", "譫妄之鏡", "谵妄之镜")):
                return "delirium"
            if any(k in body_low for k in ("kalguuran expedition", "卡古兰先祖秘藏", "卡爾葛探險", "卡尔葛探险")):
                return "expedition"
            if any(k in body_low for k in ("empowers the map boss", "强化一张地图中的地图首领", "強化帶有頭目的地圖", "强化带有头目的地图")):
                return "overseer"
            if any(k in body_low for k in ("adds abysses to a map", "增加深渊", "加入一個深淵", "加入一个深渊")):
                return "abyss"
            if any(k in body_low for k in ("adds vaal beacons", "增加瓦尔灯塔", "加入瓦爾烽塔", "加入瓦尔烽塔")):
                return "temple"
        return "irradiated"
    return None


def detect_waystone_tier(text_blob: str) -> int:
    m = re.search(r"(?:引路石阶数|換界石階級|换界石阶级|Waystone\s+Tier)\s*[:：]?\s*(\d+)", text_blob or "", re.I)
    if m:
        return int(m.group(1))
    m2 = re.search(r"(?:引路石|换界石|換界石)\s*[\(（]\s*(?:阶级|階級)?\s*(\d+)\s*(?:阶|階)?\s*[\)）]", text_blob or "")
    if m2:
        return int(m2.group(1))
    m3 = re.search(r"Waystone\s*\(Tier\s*(\d+)\)", text_blob or "", re.I)
    if m3:
        return int(m3.group(1))
    return 0


def _is_waystone_item(item_class: str, header_blob: str, full_blob: str, ws_tier: int) -> bool:
    """严格判断物品本身是否为引路石（绝不因其他装备词缀里提到「引路石掉率」误判为 1 阶引路石！）。"""
    cls_low = (item_class or "").lower()
    hdr_low = (header_blob or "").lower()
    if any(k in cls_low for k in ("引路石", "换界石", "換界石", "waystone")):
        return True
    if any(k in hdr_low for k in ("引路石", "换界石", "換界石", "waystone")):
        return True
    if ws_tier > 0 and re.search(r"^(?:引路石阶数|換界石階級|换界石阶级|Waystone\s+Tier)\s*[:：]", full_blob or "", re.I | re.M):
        return True
    return False


def is_poe2_character(ch: dict[str, Any]) -> bool:
    """严格判定角色是否属于《流放之路 2》（拦截腾讯国服/官网返回的 PoE1 `realm: pc` 旧角色）。"""
    if not isinstance(ch, dict):
        return False
    realm = str(ch.get("realm") or "").strip().lower()
    if realm:
        if realm == "poe2":
            return True
        if realm in ("pc", "xbox", "sony", "poe1"):
            return False
    cls = str(ch.get("class") or "").strip().lower()
    if cls in POE1_ONLY_CLASSES:
        return False
    league = str(ch.get("league") or "").strip()
    if re.match(r"^S\d{2}赛季", league, re.I):
        return False
    return True


def _roman_tier(t: int) -> str:
    table = {
        1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII",
        9: "IX", 10: "X", 11: "XI", 12: "XII", 13: "XIII", 14: "XIV", 15: "XV", 16: "XVI",
    }
    return table.get(int(t or 0), f"T{t}" if t else "图")


def _fmt_price_label(ex_val: float, d2e: float, d2c: float) -> tuple[str, float]:
    """智能格式化为游戏内最直观的短价签：1D / 1.9D / 25C / 5E / 1C。"""
    ex = max(0.0, float(ex_val or 0.0))
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe  # 通常 ~3E = 1C
    div_val = ex / d2e_safe

    if div_val >= 0.95:
        lbl = f"{div_val:.1f}D" if abs(div_val - round(div_val)) >= 0.08 else f"{int(round(div_val))}D"
        return lbl, round(div_val, 3)
    if ex >= e_per_c * 2.0 and ex >= 6.0:
        c_val = max(1, int(round(ex / e_per_c)))
        # 与市场习惯对齐：低于 6E 常用 E 标价，高于 ~6E/高阶引路石常用 C 标价
        return f"{c_val}C", round(div_val, 3)
    if ex >= 1.0:
        return f"{int(round(ex))}E", round(div_val, 3)
    return "—", 0.0


def _extract_first_num(line: str, default: float = 1.0) -> float:
    m = _NUM_RE.search(line or "")
    return float(m.group(1)) if m else default


def appraise_tablet_or_waystone(
    raw_text: str = "",
    *,
    item_obj: dict[str, Any] | None = None,
    market_snap: dict[str, Any] | None = None,
    d2e: float = 180.0,
    d2c: float = 60.0,
    realm: str = "global",
) -> dict[str, Any]:
    """精准解析与估价单件 PoE2 1.0 碑牌（石板）或引路石，支持 market_snap 1.0 实时底价 + 核心词缀溢价估值 + 做装建议。"""
    item_class = ""
    if item_obj and not raw_text:
        # 兼容官方 get-items 返回的 JSON 结构
        name = str(item_obj.get("name") or "").strip()
        tline = str(item_obj.get("typeLine") or item_obj.get("baseType") or "").strip()
        item_class = str(item_obj.get("category") or item_obj.get("itemClass") or "").strip()
        props = []
        for pr in (item_obj.get("properties") or []):
            pn = str(pr.get("name") or "")
            vals = [str(v[0]) for v in (pr.get("values") or []) if isinstance(v, list) and v]
            if pn:
                props.append(f"{pn}: {' '.join(vals)}" if vals else pn)
        imps = [str(x) for x in (item_obj.get("implicitMods") or [])]
        exps = [str(x) for x in (item_obj.get("explicitMods") or [])]
        ench = [str(x) for x in (item_obj.get("enchantMods") or [])]
        corrupted = bool(item_obj.get("corrupted"))
        ilvl = int(item_obj.get("ilvl") or 0)
        rarity_id = int(item_obj.get("frameType") or 0)
        rarity_zh = {0: "普通", 1: "魔法", 2: "稀有", 3: "传奇", 5: "通货"}.get(rarity_id, "稀有")
        blob = "\n".join([name, tline] + props + imps + ench + exps)
        all_mods = imps + ench + exps
    else:
        blob = strip_all_patch_tags(raw_text or "")
        lines = [ln.strip() for ln in blob.splitlines() if ln.strip()]
        tline = ""
        name = ""
        rarity_zh = "稀有"
        ilvl = 0
        corrupted = ("已腐化" in blob) or ("已汙染" in blob) or ("Corrupted" in blob)
        all_mods = []
        in_header_section = True
        for ln in lines:
            if ln.startswith("--------"):
                in_header_section = False
                continue
            low = ln.lower()
            if low.startswith(("物品类别:", "物品类别：", "物品分类:", "物品分类：", "物品種類:", "物品種類：", "物品种类:", "物品种类：", "item class:")):
                item_class = re.split(r"[:：]", ln, 1)[1].strip()
            elif low.startswith(("稀 有 度:", "稀 有 度：", "稀有度:", "稀有度：", "rarity:")):
                rv = re.split(r"[:：]", ln, 1)[1].strip().lower()
                if "魔" in rv or "magic" in rv:
                    rarity_zh = "魔法"
                elif "普" in rv or "normal" in rv:
                    rarity_zh = "普通"
                elif "传" in rv or "傳" in rv or "unique" in rv:
                    rarity_zh = "传奇"
                elif "通" in rv or "currency" in rv:
                    rarity_zh = "通货"
                else:
                    rarity_zh = "稀有"
            elif low.startswith(("物品等级:", "物品等级：", "物品等級:", "物品等級：", "item level:")):
                ilvl = int(_extract_first_num(ln, 0))
            elif in_header_section and not ln.startswith(("{", "需求", "Requirements")):
                if not name:
                    name = ln
                elif not tline and len(ln) <= 44 and not re.search(r"[:：\d%+]", ln):
                    tline = ln
            elif not ln.startswith(("{", "需求", "Requirements")):
                all_mods.append(ln)
        if not tline:
            tline = name

    scale = max(0.5, float(d2e or 180.0) / 180.0)
    header_blob = f"{name}\n{tline}"
    t_key = detect_tablet_type(header_blob, item_class=item_class, full_blob=blob)
    ws_tier = detect_waystone_tier(blob)

    # ==================== 分支 A：先驱碑牌（石板） ====================
    if t_key:
        tcfg = TABLET_TYPES[t_key]
        # 提取剩余使用次数（PoE2 0.3+/1.0 碑牌默认 10~18 次，兼容 EN / 简中 / 繁中）
        uses = 10
        m_uses = re.search(
            r"(?:剩余使用次数|剩餘使用次數|剩余次数|剩餘次數|Uses?\s+Remaining)\s*[:：]?\s*(\d+)"
            r"|(\d+)\s+(?:Uses?\s+Remaining|Maps?\s+in\s+Range)"
            r"|(?:剩余|剩餘)\s*(\d+)\s*次(?:使用(?:次数|次數)?)?",
            blob,
            re.I,
        )
        if m_uses:
            u_str = m_uses.group(1) or m_uses.group(2) or m_uses.group(3) or "10"
            uses = max(1, min(30, int(u_str)))

        # 优先使用 market_snap / poe.ninja 实时底价，避免旧版 5~8E 写死底价严重低估！
        live_base_ex = _lookup_live_tablet_floor_ex(t_key, market_snap=market_snap, d2e=d2e, realm=realm)
        base_floor_ex = live_base_ex if live_base_ex > 0 else (float(tcfg["base_ex"]) * scale)
        ex_val = base_floor_ex
        highlights: list[str] = [f"剩余 {uses} 次"]
        quant_val = 0.0
        rare_mon_val = 0.0
        spec_hits = 0
        gold_mod_count = 0
        explicit_mod_lines: list[str] = []

        for ln in all_mods:
            clean_ln = re.sub(r"\s*[\(（](?:implicit|基底|固定)[\)）]\s*$", "", ln or "", flags=re.I).strip()
            if not clean_ln:
                continue
            if _TABLET_USES_LINE_RE.match(clean_ln) or _TABLET_IMPLICIT_MECH_RE.search(clean_ln):
                continue
            explicit_mod_lines.append(ln)
            low_ln = _to_sc(clean_ln).lower()
            has_num = bool(_NUM_RE.search(clean_ln))
            val = _extract_first_num(clean_ln, 1.0)
            matched_spec = False
            for label, pat, weight, tag_note in tcfg["core_mods"]:
                if re.search(pat, low_ln, re.I):
                    if not has_num:
                        # 布尔 T0 词缀（如重骰次数翻倍 / 深渊巨坑双倍奖励 / 迷雾永不消散 / 深渊侵占）
                        bonus = max(18.0, 14.0 * weight) * scale
                        highlights.append(label)
                    else:
                        bonus = max(6.0, val * weight) * scale
                        suffix = "%" if "%" in clean_ln else ""
                        highlights.append(f"{label} +{int(val) if val.is_integer() else val}{suffix}")
                    ex_val += bonus
                    spec_hits += 1
                    gold_mod_count += 1
                    matched_spec = True
                    break
            if matched_spec:
                continue
            for mkey, pat, w_per_unit, label in UNIVERSAL_TABLET_MODS:
                if re.search(pat, low_ln, re.I):
                    if mkey == "quant":
                        quant_val = max(quant_val, val)
                        # PoE2 1.0 物品数量% 呈非线性暴涨（6% 起飞，8%–10% 直接值神圣！）
                        q_ex = (val ** 1.65) * 3.8 * scale
                        ex_val += q_ex
                        highlights.insert(0, f"物品数量 +{int(val)}%")
                        gold_mod_count += 1
                    elif mkey == "rare_mon":
                        rare_mon_val = max(rare_mon_val, val)
                        ex_val += val * w_per_unit * scale
                        highlights.append(f"稀有怪物 +{int(val)}%")
                        if val >= 18:
                            gold_mod_count += 1
                    else:
                        ex_val += (max(8.0, w_per_unit * 6.0) if not has_num else val * w_per_unit) * scale
                        if mkey in ("iir", "pack_size", "waystone_qty", "essence", "strongbox", "shrine", "wombgift", "hiveblood", "rare_extra_mod", "azmeri", "rogue_exile"):
                            if has_num:
                                suffix = "%" if "%" in clean_ln else ""
                                highlights.append(f"{label} +{int(val) if val.is_integer() else val}{suffix}")
                            else:
                                highlights.append(label)
                        if mkey in ("wombgift", "hiveblood", "pack_size") and val >= 10:
                            gold_mod_count += 1
                    break

        # 双金词协同溢价（例如 Quant + 稀有怪 / Quant + 额外裂隙 = 词缀溢价放大！）
        if quant_val >= 6 and (rare_mon_val >= 18 or spec_hits >= 1):
            ex_val = base_floor_ex + (ex_val - base_floor_ex) * 1.85 + base_floor_ex * 0.35
        elif gold_mod_count >= 2:
            ex_val = base_floor_ex + (ex_val - base_floor_ex) * 1.45 + base_floor_ex * 0.15

        # 剩余使用次数乘数（以 10 次为 1.0x 基准，15 次以上溢价明显，低次数残牌折价）
        uses_mult = max(0.45, min(1.55, uses / 10.0))
        ex_val = round(ex_val * uses_mult, 1)
        price_label, price_div = _fmt_price_label(ex_val, d2e, d2c)

        if price_div >= 0.45:
            action_tag = "爆"
            advice = f"高价先驱碑牌（预估 {price_label}）！核心词条已成，强烈建议按 Ctrl+D 实盘核价后挂单，切忌乱瓦！"
        elif ex_val >= 12.0 * scale:
            action_tag = "卖"
            advice = tcfg["craft_tip"]
        elif rarity_zh == "普通" or len(explicit_mod_lines) <= 1:
            action_tag = "洗"
            advice = "胚子词缀未满：若剩余次数 ≥10 可上蜕变+增幅赌「物品数量% / 稀有怪%」；低次数直接 3 合 1 重铸。"
        else:
            action_tag = "卖" if ex_val >= 5.0 * scale else "洗"
            advice = "普通过渡碑牌：可按实时底价出货，或凑 3 块废牌进重铸台 3 合 1 洗新胚子。"

        return {
            "ok": True,
            "kind": "tablet",
            "tablet_type": t_key,
            "price_source": "1.0 实时底价+词缀估值（建议高价牌 Ctrl+D 实盘核价）",
            "base_price_live": bool(live_base_ex > 0),
            "base_floor_ex": round(base_floor_ex, 1),
            "title_cn": f"{tcfg['name_cn']} ({uses}次)",
            "base_cn": tcfg["name_cn"],
            "short_badge": tcfg["short"],
            "tier": uses,
            "uses": uses,
            "rarity": rarity_zh,
            "corrupted": corrupted,
            "price_ex": ex_val,
            "price_div": price_div,
            "price_label": price_label,
            "buyout_value": str(round(price_div, 2) if price_div >= 0.95 else int(round(ex_val))),
            "buyout_currency": "divine" if price_div >= 0.95 else ("chaos" if price_label.endswith("C") else "exalted"),
            "buyout_num": re.sub(r"[^0-9.]", "", price_label) or "1",
            "action_tag": action_tag,
            "is_jackpot": price_div >= 0.45,
            "highlight_tags": highlights[:5],
            "hazards": [],
            "mods": (explicit_mod_lines or all_mods)[:8],
            "craft_advice": advice,
            "per_map_cost_ex": round(ex_val / max(1, uses), 2),
        }

    # ==================== 分支 B：引路石（Waystone T1–T16） ====================
    if _is_waystone_item(item_class, header_blob, blob, ws_tier):
        tier = ws_tier or 15
        drop_pct = 0.0
        iir_pct = 0.0
        pack_pct = 0.0
        quant_pct = 0.0
        deli_pct = 0.0
        hazards: list[str] = []

        m_drop = re.search(r"(?:引路石掉落几率|Waystone\s+Drop\s+Chance)\s*[:：]?\s*\+?(\d+)%", blob, re.I)
        if m_drop:
            drop_pct = float(m_drop.group(1))
        for ln in all_mods:
            low_ln = ln.lower()
            val = _extract_first_num(ln, 0.0)
            if re.search(r"(?:物品稀有度|item\s+rarity|rarity\s+of\s+items)", low_ln):
                iir_pct += val
            elif re.search(r"(?:怪物群|pack\s+size)", low_ln):
                pack_pct += val
            elif re.search(r"(?:物品数量|item\s+quantity|quantity\s+of\s+items)", low_ln):
                quant_pct += val
            elif re.search(r"(?:亢奋|delirious)", low_ln):
                deli_pct = max(deli_pct, val)
            for h_name, h_pat in WAYSTONE_HAZARDS:
                if re.search(h_pat, low_ln, re.I) and h_name not in hazards:
                    hazards.append(h_name)

        # 效能评分（对齐玩家常见「引路石掉率 + 稀有度 + 怪群 + 数量」综合打分）
        eff_score = int(round(iir_pct * 0.55 + pack_pct * 1.4 + quant_pct * 2.5 + deli_pct * 0.6))

        # 基于阶位与词缀强度计算 1.0 实时估价（单位：E）
        tier_base_ex = {
            16: 22.0, 15: 3.5, 14: 2.0, 13: 1.5, 12: 1.0,
        }.get(tier, 0.8 if tier >= 10 else 0.3)
        ex_val = tier_base_ex * scale
        if tier >= 15:
            if iir_pct >= 90:
                ex_val += (iir_pct - 60) * 0.45 * scale
            elif iir_pct >= 50:
                ex_val += 4.0 * scale
            if quant_pct >= 10:
                ex_val += quant_pct * 2.8 * scale
            if pack_pct >= 25:
                ex_val += (pack_pct - 15) * 0.6 * scale
            if deli_pct >= 40:
                ex_val += deli_pct * 0.55 * scale
            # 极品三高（高稀 + 高量 + 高怪群 / 高涂油 T16）直冲神圣价！
            if (tier == 16 and (iir_pct >= 100 or quant_pct >= 15 or deli_pct >= 60)) or (iir_pct >= 130 and pack_pct >= 30 and not hazards):
                ex_val = max(ex_val, d2e * 1.0)
            if len(hazards) >= 2:
                ex_val *= 0.65

        ex_val = round(ex_val, 1)
        price_label, price_div = _fmt_price_label(ex_val, d2e, d2c)
        if price_div >= 0.45:
            action_tag = "爆"
        elif ex_val >= 2.5 * scale:
            action_tag = "卖"
        else:
            action_tag = "留"

        hl: list[str] = [f"T{tier}"]
        if drop_pct > 0:
            hl.append(f"引路石掉率 +{int(drop_pct)}%")
        if iir_pct > 0:
            hl.append(f"稀有度 +{int(iir_pct)}%")
        if quant_pct > 0:
            hl.append(f"数量 +{int(quant_pct)}%")
        if pack_pct > 0:
            hl.append(f"怪群 +{int(pack_pct)}%")
        if deli_pct > 0:
            hl.append(f"惊悸涂油 {int(deli_pct)}%")
        if eff_score > 0:
            hl.append(f"效能 {eff_score}")

        advice = (
            f"极品 T{tier} 暴富图（预估 {price_label}），建议配满油裂隙/仪式碑牌自刷或高价挂市集！"
            if price_div >= 0.45
            else (
                f"注意含高危词缀（{'、'.join(hazards[:2])}），非免疫 BD 建议降价出售或换图！"
                if hazards
                else f"T{tier} 标准打金图（效能 {eff_score}），可按 {price_label} 批量上架或留作日常速刷。"
            )
        )

        return {
            "ok": True,
            "kind": "waystone",
            "title_cn": f"引路石 T{tier}" + (" (腐化)" if corrupted else ""),
            "base_cn": f"引路石（{tier} 阶）",
            "short_badge": _roman_tier(tier),
            "tier": tier,
            "rarity": rarity_zh,
            "corrupted": corrupted,
            "price_ex": ex_val,
            "price_div": price_div,
            "price_label": price_label,
            "buyout_value": str(round(price_div, 2) if price_div >= 0.95 else int(round(ex_val))),
            "buyout_currency": "divine" if price_div >= 0.95 else ("chaos" if price_label.endswith("C") else "exalted"),
            "buyout_num": re.sub(r"[^0-9.]", "", price_label) or "1",
            "action_tag": action_tag,
            "is_jackpot": price_div >= 0.45,
            "highlight_tags": hl[:5],
            "hazards": hazards,
            "mods": all_mods[:8],
            "waystone_metrics": {
                "tier": tier,
                "drop_pct": int(drop_pct),
                "iir_pct": int(iir_pct),
                "pack_pct": int(pack_pct),
                "quant_pct": int(quant_pct),
                "deli_pct": int(deli_pct),
                "eff_score": eff_score,
            },
            "craft_advice": advice,
            "per_map_cost_ex": ex_val,
        }

    return {"ok": False, "kind": "other", "error": "该物品不是碑牌（石板）或引路石"}


def appraise_bag_or_stash_item(
    raw_text: str = "",
    *,
    item_obj: dict[str, Any] | None = None,
    market_snap: dict[str, Any] | None = None,
    d2e: float = 180.0,
    d2c: float = 60.0,
    realm: str = "global",
) -> dict[str, Any]:
    """统一估价背包/仓库单格物品：优先碑牌与引路石，其次匹配 1.0 实时 530+ 通货/预兆/符文/灵魂核心/碎片/暗金市价（含堆叠数量）。

    当 realm == 'cn' 时，市场快查优先命中 `market_snap['cn_live']['prices_map']` 国服实盘价格；
    未命中且条目有 `divine > 0` 时按传入国服汇率 `d2e` 重算 `exalted`。
    """
    active_realm = "cn" if str(realm or "global").strip().lower() == "cn" else "global"
    # P0-1: 复用统一补丁清洗器，剥离神圣石=248E / ◆混沌石=12E / [12E] / 【2.5D】 等补丁标
    clean_raw = strip_all_patch_tags(raw_text or "")
    tw = appraise_tablet_or_waystone(
        clean_raw,
        item_obj=item_obj,
        market_snap=market_snap,
        d2e=d2e,
        d2c=d2c,
        realm=active_realm,
    )
    if tw.get("ok"):
        tw["realm"] = active_realm
        return tw

    # 提取头部名称 + 堆叠数量，查 1.0 实时行情库（让 12×12 / 24×24 仓库页与背包通用估价直接可用！）
    blob = clean_raw
    if not blob and not item_obj:
        return tw

    name = ""
    base = ""
    stack_size = 1
    if item_obj and not blob:
        name = str(item_obj.get("name") or "").strip()
        base = str(item_obj.get("typeLine") or item_obj.get("baseType") or "").strip()
        stack_size = max(1, int(item_obj.get("stackSize") or 1))
    else:
        header_lines: list[str] = []
        for ln in blob.splitlines():
            s = ln.strip()
            if not s:
                continue
            if s.startswith("--------"):
                break
            low = s.lower()
            if low.startswith(("物品类别", "物品分类", "物品種類", "物品种类", "item class", "稀 有 度", "稀有度", "rarity")):
                continue
            header_lines.append(s)
        if header_lines:
            name = header_lines[0]
            base = header_lines[1] if len(header_lines) >= 2 else name
        m_st = re.search(r"(?:堆叠数量|堆疊數量|Stack\s+Size)\s*[:：]?\s*(\d+)", blob, re.I)
        if m_st:
            stack_size = max(1, int(m_st.group(1)))

    cands = [x.strip() for x in (name, base) if x and len(x.strip()) >= 2]
    if not cands:
        return {"ok": False, "kind": "other", "error": "无法识别该物品名称"}

    # 内置高频通货兜底表（即使行情未加载完也秒出准确价）
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe
    builtin_ex = {
        "神圣石": d2e_safe, "divine orb": d2e_safe,
        "崇高石": 1.0, "exalted orb": 1.0,
        "混沌石": round(e_per_c, 2), "chaos orb": round(e_per_c, 2),
        "卡兰德的魔镜": d2e_safe * 420.0, "mirror of kalandra": d2e_safe * 420.0,
        "机会石": round(e_per_c * 1.5, 2), "orb of chance": round(e_per_c * 1.5, 2),
        "无効石": round(e_per_c * 3.0, 2), "无效石": round(e_per_c * 3.0, 2), "剥离石": round(e_per_c * 3.0, 2), "orb of annulment": round(e_per_c * 3.0, 2),
        "完美工匠石": d2e_safe * 1.2, "perfect jeweller's orb": d2e_safe * 1.2,
        "高阶工匠石": round(e_per_c * 4.0, 2), "greater jeweller's orb": round(e_per_c * 4.0, 2),
    }

    unit_ex = 0.0
    matched_title = name or base
    price_source = "builtin"

    def _norm_mkt_key(s: str) -> str:
        return re.sub(r"[\s''`\-·•_]+", "", str(s or "").strip().lower())

    cand_lows: set[str] = set()
    cand_norms: set[str] = set()
    for c in cands:
        cl = c.lower()
        cand_lows.add(cl)
        cand_norms.add(_norm_mkt_key(c))
        sc = _to_sc(c)
        if sc:
            cand_lows.add(sc.lower())
            cand_norms.add(_norm_mkt_key(sc))
        en_c = _lookup_zh_to_en(c)
        if en_c:
            cand_lows.add(en_c.lower())
            cand_norms.add(_norm_mkt_key(en_c))
    cand_norms.discard("")

    def _cn_rec_ex(rec: dict[str, Any]) -> float:
        re_v = float(rec.get("exalted") or 0.0)
        if re_v > 0:
            return re_v
        rd_v = float(rec.get("divine") or 0.0)
        if rd_v > 0:
            return rd_v * d2e_safe
        rc_v = float(rec.get("chaos") or 0.0)
        if rc_v > 0:
            return rc_v * e_per_c
        return 0.0

    # 1) 国服优先查 cn_live.prices_map 实盘价格
    cn_prices_map: dict[str, Any] = {}
    cn_by_norm: dict[str, dict[str, Any]] = {}
    if active_realm == "cn" and isinstance(market_snap, dict):
        cn_live = market_snap.get("cn_live")
        if isinstance(cn_live, dict) and isinstance(cn_live.get("prices_map"), dict):
            cn_prices_map = cn_live["prices_map"]
            for k_raw, rec in cn_prices_map.items():
                if not isinstance(rec, dict):
                    continue
                for ck in (str(k_raw or ""), str(rec.get("name_cn") or ""), str(rec.get("name_en") or ""), str(rec.get("name") or "")):
                    nk = _norm_mkt_key(ck)
                    if nk:
                        cn_by_norm.setdefault(nk, rec)
            for c_key in list(cand_lows):
                hit_cn = cn_prices_map.get(c_key)
                if isinstance(hit_cn, dict):
                    ex_v = _cn_rec_ex(hit_cn)
                    if ex_v > 0:
                        unit_ex = ex_v
                        matched_title = str(hit_cn.get("name_cn") or hit_cn.get("name") or matched_title)
                        price_source = "cn_live"
                        break
            if unit_ex <= 0:
                for c_orig in cands:
                    hit_cn = cn_prices_map.get(c_orig) or cn_prices_map.get(_to_sc(c_orig))
                    if isinstance(hit_cn, dict):
                        ex_v = _cn_rec_ex(hit_cn)
                        if ex_v > 0:
                            unit_ex = ex_v
                            matched_title = str(hit_cn.get("name_cn") or hit_cn.get("name") or matched_title)
                            price_source = "cn_live"
                            break
            if unit_ex <= 0:
                for nk in cand_norms:
                    hit_cn = cn_by_norm.get(nk)
                    if isinstance(hit_cn, dict):
                        ex_v = _cn_rec_ex(hit_cn)
                        if ex_v > 0:
                            unit_ex = ex_v
                            matched_title = str(hit_cn.get("name_cn") or hit_cn.get("name") or matched_title)
                            price_source = "cn_live"
                            break

    # 2) 查标准市场行情表（国服未命中 cn_live 且有 divine > 0 时按传入国服 d2e 重算 exalted）
    if unit_ex <= 0 and isinstance(market_snap, dict):
        mkt_items = market_snap.get("items") or []
        for it in mkt_items:
            if not isinstance(it, dict):
                continue
            cn_n = str(it.get("name_cn") or "").strip().lower()
            en_n = str(it.get("name_en") or it.get("name") or "").strip().lower()
            if (cn_n and (cn_n in cand_lows or _norm_mkt_key(cn_n) in cand_norms)) or (
                en_n and (en_n in cand_lows or _norm_mkt_key(en_n) in cand_norms)
            ):
                if active_realm == "cn":
                    cross_cn = (
                        cn_prices_map.get(it.get("name_cn") or "")
                        or cn_prices_map.get(cn_n)
                        or cn_prices_map.get(it.get("name_en") or "")
                        or cn_prices_map.get(en_n)
                        or cn_by_norm.get(_norm_mkt_key(cn_n))
                        or cn_by_norm.get(_norm_mkt_key(en_n))
                    )
                    if isinstance(cross_cn, dict):
                        ex_v = _cn_rec_ex(cross_cn)
                        if ex_v > 0:
                            unit_ex = ex_v
                            matched_title = str(cross_cn.get("name_cn") or it.get("name_cn") or it.get("name") or name)
                            price_source = "cn_live"
                            break
                    div_v = float(it.get("divine") or 0.0)
                    if div_v > 0:
                        ex_v = div_v * d2e_safe
                        price_source = "cn_rate_scaled"
                    else:
                        ex_v = float(it.get("exalted") or 0.0)
                        price_source = "cn_fallback_ex"
                else:
                    ex_v = float(it.get("exalted") or 0.0)
                    if ex_v <= 0 and float(it.get("divine") or 0.0) > 0:
                        ex_v = float(it.get("divine")) * d2e_safe
                    price_source = "global_market"
                if ex_v > 0:
                    unit_ex = ex_v
                    matched_title = str(it.get("name_cn") or it.get("name") or name)
                    break

    # 3) 离线 / 高频核心通货兜底（按传入 d2e / e_per_c 计算）
    if unit_ex <= 0:
        for cand in cands:
            clow = _to_sc(cand).lower()
            if clow in builtin_ex:
                unit_ex = builtin_ex[clow]
                matched_title = cand
                price_source = "builtin"
                break

    if unit_ex <= 0:
        return {"ok": False, "kind": "other", "error": f"「{matched_title}」非碑牌/引路石且未命中通货/暗金定价表（如需查稀有装备请按 Ctrl+D）"}

    total_ex = round(unit_ex * stack_size, 1)
    price_label, price_div = _fmt_price_label(total_ex, d2e_safe, d2c_safe)
    action_tag = "爆" if price_div >= 0.45 else ("卖" if total_ex >= 2.0 else "留")
    short_b = matched_title[:2] if len(matched_title) <= 4 else matched_title[:2]
    if stack_size > 1:
        short_b = f"×{stack_size}"
    return {
        "ok": True,
        "kind": "currency",
        "realm": active_realm,
        "price_source": price_source,
        "title_cn": f"{matched_title} ×{stack_size}" if stack_size > 1 else matched_title,
        "base_cn": matched_title,
        "short_badge": short_b,
        "tier": 0,
        "stack_size": stack_size,
        "rarity": "通货/暗金",
        "corrupted": False,
        "price_ex": total_ex,
        "price_div": price_div,
        "price_label": price_label,
        "buyout_value": str(round(price_div, 2) if price_div >= 0.95 else int(round(total_ex))),
        "buyout_currency": "divine" if price_div >= 0.95 else ("chaos" if price_label.endswith("C") else "exalted"),
        "buyout_num": re.sub(r"[^0-9.]", "", price_label) or "1",
        "action_tag": action_tag,
        "is_jackpot": price_div >= 0.45,
        "highlight_tags": [f"单价 {unit_ex:.1f}E", f"数量 ×{stack_size}"] if stack_size > 1 else [f"1.0 市价 {price_label}"],
        "hazards": [],
        "mods": [],
        "craft_advice": f"实时 1.0 市价估算：总计约 {price_label}（{total_ex:.1f}E），可直接按 F2 复制数字上架或纳入总估值。",
        "per_map_cost_ex": 0.0,
    }


def get_tablet_crafting_guide() -> dict[str, Any]:
    """返回 PoE2 1.0 完整碑牌（先驱石板）做装流程与 8 大石板溢价词缀速查表。"""
    return {
        "title": "PoE2 1.0 先驱碑牌（石板）做装与高价筛选铁律",
        "steps": [
            {
                "step": "1",
                "title": "挑高次数胚子（决定上限）",
                "detail": "优先留【剩余使用次数 ≥ 12 次】的裂隙、驱灵仪式、能量辐照、惊悸迷雾、霸主石板；低次数（≤8 次）白/废牌不浪费通货，直接攒 3 块进重铸台 3 合 1 刷新次数！",
            },
            {
                "step": "2",
                "title": "蜕变 + 增幅赌 T1 核心金词",
                "detail": "白石板先点蜕变石 → 增幅石看蓝装 2 词。核心只认 4 类词：① 物品数量提高 (Quant ≥6% 为 T0！)；② 稀有怪物数量提高 (≥20%)；③ 专属核心机制词（额外裂隙 / 预兆几率 / 免费重骰 / 探险日志 / 首领数量）；④ 物品稀有度 / 怪群规模。",
            },
            {
                "step": "3",
                "title": "富豪升黄 + 崇高补满 4 词",
                "detail": "蓝装命中【物品数量%】或任意 T0 机制词 → 直接点富豪石升金！若金装出现「数量 + 稀有怪 / 机制词」双核心，务必点崇高石补满 4 词，价格直接从几十 E 跃升至 1D–4D！",
            },
            {
                "step": "4",
                "title": "止损与 3 合 1 零成本循环",
                "detail": "不要对着双废词石板硬砸混沌石！ PoE2 1.0 废碑牌最省钱的处理方式是「3 块同类石板进重铸台 3 合 1」换 1 块全新未鉴定石板，等同免费无限重 roll！",
            },
            {
                "step": "5",
                "title": "瓦尔腐化决策（防毁神牌）",
                "detail": "单核心 15–30E 过渡牌可瓦赌超上限数值或额外次数；已经成型 0.8D+ 的双 T1 数量神牌切勿乱瓦，直接挂异步市集或留给满油 T16 刷图收益最高！",
            },
        ],
        "tablets": [
            {
                "key": k,
                "name_cn": v["name_cn"],
                "short": v["short"],
                "craft_tip": v["craft_tip"],
                "top_mods": [m[0] for m in v["core_mods"]] + ["物品数量%", "稀有怪物数量%"],
            }
            for k, v in TABLET_TYPES.items()
        ],
    }


def _default_inventory_rect(screen_w: int = 1920, screen_h: int = 1080) -> list[int]:
    """按 PoE2 标准 16:9 界面比例估算右下角 12×5 背包格子默认屏幕矩形 [x, y, w, h]（可在 UI 一键精准校准）。"""
    sw = max(1024, int(screen_w or 1920))
    sh = max(720, int(screen_h or 1080))
    scale = sh / 1080.0
    w = int(round(632 * scale))
    h = int(round(264 * scale))
    x = int(round(sw - 16 * scale - w))
    y = int(round(588 * scale))
    return [x, y, w, h]


def _default_stash_rect(screen_w: int = 1920, screen_h: int = 1080) -> list[int]:
    """按 PoE2 标准 16:9 界面比例估算左侧 12×12 / 24×24 仓库页默认屏幕矩形 [x, y, w, h]（可在 UI 一键精准校准）。"""
    sw = max(1024, int(screen_w or 1920))
    sh = max(720, int(screen_h or 1080))
    scale = sh / 1080.0
    side = int(round(632 * scale))
    x = int(round(18 * scale))
    y = int(round(162 * scale))
    return [x, y, side, side]


class BagValuationManager:
    """游戏内镂空透明 12×5 背包 & 12×12 / 24×24 仓库页批量估价状态机 + PoE2 角色校验 + F2 合规逐件上架队列。"""

    COLS = 12
    ROWS = 5

    def __init__(self, cfg: Any):
        self.cfg = cfg
        self.mode: str = str(cfg.get("bag_grid_mode") or "bag")
        if self.mode not in GRID_MODES:
            self.mode = "bag"
        self.cells: dict[str, dict[str, Any]] = {}  # "col,row" -> cell_data
        self.scan_mode_active: bool = False
        self.is_demo: bool = False
        self.list_queue: list[str] = []  # ordered cell keys
        self.list_cursor: int = -1
        self.last_source: str = ""
        self.last_updated: str = ""
        self.status_hint: str = ""
        self.available_characters: list[dict[str, Any]] = []
        self._last_scan_sig: tuple[int, int, str] | None = None
        self._last_scan_ts: float = 0.0

    @property
    def cols(self) -> int:
        return GRID_MODES.get(self.mode, GRID_MODES["bag"])[0]

    @property
    def rows(self) -> int:
        return GRID_MODES.get(self.mode, GRID_MODES["bag"])[1]

    @property
    def mode_label(self) -> str:
        return GRID_MODES.get(self.mode, GRID_MODES["bag"])[2]

    @property
    def total_slots(self) -> int:
        return self.cols * self.rows

    def set_mode(self, mode: str) -> str:
        m = mode if mode in GRID_MODES else "bag"
        if m != self.mode:
            self.mode = m
            self.cfg.update({"bag_grid_mode": m})
            # 切换背包/仓库网格时清理越界格子并重建队列
            valid_cells = {}
            for k, v in self.cells.items():
                if int(v.get("col", 0)) < self.cols and int(v.get("row", 0)) < self.rows:
                    valid_cells[k] = v
            self.cells = valid_cells
            self._rebuild_queue()
        return self.mode

    def get_rect(self, screen_w: int = 1920, screen_h: int = 1080, mode: str | None = None) -> list[int]:
        use_mode = mode or self.mode
        cfg_key = "bag_grid_rect" if use_mode == "bag" else "stash_grid_rect"
        saved = self.cfg.get(cfg_key)
        if isinstance(saved, list) and len(saved) == 4 and all(isinstance(v, (int, float)) for v in saved) and saved[2] >= 200 and saved[3] >= 100:
            return [int(v) for v in saved]
        return _default_inventory_rect(screen_w, screen_h) if use_mode == "bag" else _default_stash_rect(screen_w, screen_h)

    def set_rect(self, rect: list[int], mode: str | None = None) -> list[int]:
        use_mode = mode or self.mode
        cfg_key = "bag_grid_rect" if use_mode == "bag" else "stash_grid_rect"
        clean = [int(rect[0]), int(rect[1]), max(200, int(rect[2])), max(100, int(rect[3]))]
        self.cfg.update({cfg_key: clean})
        return clean

    def clear(self) -> dict[str, Any]:
        self.cells.clear()
        self.is_demo = False
        self.list_queue = []
        self.list_cursor = -1
        self._last_scan_sig = None
        self.last_updated = time.strftime("%H:%M:%S")
        return self.get_snapshot()

    def _rebuild_queue(self) -> None:
        sellable = [
            (k, v)
            for k, v in self.cells.items()
            if v.get("action_tag") in ("爆", "卖") and float(v.get("price_ex") or 0) > 0
        ]
        # 优先按价值从高到低上架，先把 1D+ 出货极品挂上去！
        sellable.sort(key=lambda kv: (-float(kv[1].get("price_ex") or 0), kv[1].get("row", 0), kv[1].get("col", 0)))
        self.list_queue = [k for k, _ in sellable]
        if self.list_cursor >= len(self.list_queue):
            self.list_cursor = -1

    def put_cell(self, col: int, row: int, appraisal: dict[str, Any]) -> dict[str, Any]:
        c = max(0, min(self.cols - 1, int(col)))
        r = max(0, min(self.rows - 1, int(row)))
        key = f"{c},{r}"
        entry = dict(appraisal)
        entry["col"] = c
        entry["row"] = r
        entry["key"] = key
        self.cells[key] = entry
        self.last_updated = time.strftime("%H:%M:%S")
        self._rebuild_queue()
        return entry

    def ingest_clipboard_at_cursor(
        self,
        raw_text: str,
        cursor_x: int,
        cursor_y: int,
        *,
        market_snap: dict[str, Any] | None = None,
        d2e: float = 180.0,
        d2c: float = 60.0,
        screen_w: int = 1920,
        screen_h: int = 1080,
        realm: str = "",
    ) -> dict[str, Any]:
        """根据当前鼠标屏幕坐标精确映射到当前网格对应格子并贴价签（仅接受框内悬停，彻底杜绝框外连扫误填 0,0）。"""
        use_realm = realm if realm in ("global", "cn") else (self.cfg.get("realm") or "global")
        res = appraise_bag_or_stash_item(raw_text, market_snap=market_snap, d2e=d2e, d2c=d2c, realm=use_realm)
        if not res.get("ok"):
            return res

        rx, ry, rw, rh = self.get_rect(screen_w, screen_h)
        pad = 14
        if not ((rx - pad) <= cursor_x <= (rx + rw + pad) and (ry - pad) <= cursor_y <= (ry + rh + pad)):
            self.status_hint = f"检测到「{res.get('title_cn')} · {res.get('price_label')}」，但鼠标未在校准框内 — 请点「校准框位」对齐{self.mode_label}后再悬停按 Ctrl+C！"
            return {
                "ok": False,
                "outside_grid": True,
                "appraisal": res,
                "error": self.status_hint,
                "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c),
            }

        col = max(0, min(self.cols - 1, int((cursor_x - rx) / max(1.0, rw / self.cols))))
        row = max(0, min(self.rows - 1, int((cursor_y - ry) / max(1.0, rh / self.rows))))

        # 严格去重：同一格子同一件物品在 4 秒内不重复写入
        item_hash = hashlib.sha1((raw_text or "").encode("utf-8", "ignore")).hexdigest()[:16]
        sig = (col, row, item_hash)
        now = time.monotonic()
        if self._last_scan_sig == sig and (now - self._last_scan_ts) < 4.0:
            return {"ok": True, "duplicate": True, "cell": self.cells.get(f"{col},{row}"), "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c)}

        if self.is_demo:
            self.cells.clear()
            self.is_demo = False
        self._last_scan_sig = sig
        self._last_scan_ts = now
        entry = self.put_cell(col, row, res)
        self.last_source = f"游戏内扫{self.mode_label}"
        self.status_hint = f"已贴价 第{row + 1}行第{col + 1}列 · {entry.get('title_cn')} → {entry.get('price_label')}"
        return {"ok": True, "cell": entry, "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c)}

    def list_poe2_characters(
        self,
        *,
        realm: str,
        cookie: str,
        account_name: str = "",
        detected_char: str = "",
    ) -> dict[str, Any]:
        """查询官方账号下的 PoE2 角色列表，并严格过滤拦截流放之路 1 代角色（realm != 'poe2'）。"""
        ck = (cookie or "").strip()
        if not ck:
            return {"ok": False, "error": "请先在「双服·热键」设置中填写本机 POESESSID。"}
        host = "https://poe.game.qq.com" if realm == "cn" else "https://www.pathofexile.com"
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PoE2Lab/2.0",
            "Cookie": f"POESESSID={ck}",
            "Accept": "application/json",
        }
        acct = (account_name or "").strip()
        try:
            if not acct:
                req_p = urllib.request.Request(f"{host}/api/profile", headers=hdrs)
                with urllib.request.urlopen(req_p, timeout=10) as r:
                    prof = json.loads(r.read().decode("utf-8", "replace"))
                    acct = str(prof.get("name") or "").strip()
            url_c = f"{host}/character-window/get-characters?realm=poe2"
            if acct:
                url_c += f"&accountName={urllib.parse.quote(acct)}"
            req_c = urllib.request.Request(url_c, headers=hdrs)
            with urllib.request.urlopen(req_c, timeout=10) as r:
                raw_chars = json.loads(r.read().decode("utf-8", "replace"))
            if not isinstance(raw_chars, list):
                return {"ok": False, "error": "官网角色接口未返回列表数据（可能 POESESSID 已过期或账号隐私未开启）。"}

            poe2_chars = [c for c in raw_chars if is_poe2_character(c)]
            poe1_chars = [c for c in raw_chars if not is_poe2_character(c)]

            if not poe2_chars and poe1_chars:
                sample = poe1_chars[0]
                poe1_sorted = sorted(poe1_chars, key=lambda c: -int(c.get("lastLoginTime") or 0))
                sample = poe1_sorted[0]
                s_name = str(sample.get("name") or "")
                s_league = str(sample.get("league") or "1代区")
                msg = (
                    f"已自动拦截 1 代旧角色（官网仅返回了流放之路 1 角色如「{s_name} · {s_league}」）："
                    f"{'腾讯国服官网暂未开放 PoE2 角色背包 API，' if realm == 'cn' else '当前账号未查到 PoE2 角色，'}"
                    "请直接使用「扫包：开」（悬停格子按 Ctrl+C 秒贴价）或「校准框位 + 悬停贴价」，零 API 依赖且 100% 精准！"
                )
                self.available_characters = []
                return {
                    "ok": False,
                    "poe1_only_blocked": True,
                    "account": acct,
                    "blocked_count": len(poe1_chars),
                    "blocked_sample": f"{s_name} ({s_league})",
                    "error": msg,
                }

            target_league = (self.cfg.get("cn_league") or "瓦尔克拉斯征服者") if realm == "cn" else (self.cfg.get("global_league") or "Conquerors of Wraeclast")
            pref_char = str(self.cfg.get("bag_character_name") or "").strip()
            det_char = (detected_char or "").strip()

            def _rank(c: dict[str, Any]) -> tuple[int, int, int, int, int]:
                nm = str(c.get("name") or "")
                lg = str(c.get("league") or "")
                return (
                    0 if (pref_char and nm == pref_char) else 1,
                    0 if (det_char and nm == det_char) else 1,
                    0 if (target_league and target_league.lower() in lg.lower()) else 1,
                    -int(c.get("lastLoginTime") or 0),
                    -int(c.get("level") or 0),
                )

            poe2_chars.sort(key=_rank)
            self.available_characters = [
                {
                    "name": str(c.get("name") or ""),
                    "league": str(c.get("league") or ""),
                    "class": str(c.get("class") or ""),
                    "level": int(c.get("level") or 0),
                    "realm": str(c.get("realm") or "poe2"),
                }
                for c in poe2_chars
            ]
            return {"ok": True, "account": acct, "characters": self.available_characters}
        except Exception as exc:
            return {"ok": False, "error": f"拉取 PoE2 角色列表失败：{str(exc)[:120]}"}

    def fetch_official_inventory(
        self,
        *,
        realm: str,
        cookie: str,
        account_name: str = "",
        character_name: str = "",
        detected_char: str = "",
        market_snap: dict[str, Any] | None = None,
        d2e: float = 180.0,
        d2c: float = 60.0,
    ) -> dict[str, Any]:
        """通过官方 character-window API（零内存读取、100% 合规）一次性拉取 PoE2 角色 12×5 背包全部物品并批量估价（严格拦截 PoE1 旧角色）。"""
        ck = (cookie or "").strip()
        if not ck:
            return {"ok": False, "error": "请先在「双服·热键」设置中填写本机 POESESSID，或直接点击「扫包：开」在游戏内悬停 Ctrl+C 贴价。"}

        listed = self.list_poe2_characters(
            realm=realm,
            cookie=ck,
            account_name=account_name,
            detected_char=detected_char,
        )
        if not listed.get("ok"):
            self.status_hint = str(listed.get("error") or "")
            return {**listed, "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c)}

        acct = str(listed.get("account") or account_name or "").strip()
        chars = listed.get("characters") or []
        char = (character_name or "").strip()
        if char:
            if not any(c["name"] == char for c in chars):
                char = chars[0]["name"] if chars else char
        elif chars:
            char = chars[0]["name"]

        if not acct or not char:
            return {"ok": False, "error": "未找到可用的 PoE2 角色，请直接使用「扫包：开」悬停按 Ctrl+C 零依赖贴价！"}

        host = "https://poe.game.qq.com" if realm == "cn" else "https://www.pathofexile.com"
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PoE2Lab/2.0",
            "Cookie": f"POESESSID={ck}",
            "Accept": "application/json",
        }
        try:
            url_it = (
                f"{host}/character-window/get-items?realm=poe2"
                f"&accountName={urllib.parse.quote(acct)}&character={urllib.parse.quote(char)}"
            )
            req_i = urllib.request.Request(url_it, headers=hdrs)
            with urllib.request.urlopen(req_i, timeout=12) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))

            raw_items = [
                it for it in (data.get("items") or [])
                if str(it.get("inventoryId") or "") == "MainInventory"
            ]
            self.set_mode("bag")
            self.cells.clear()
            self.is_demo = False
            priced_cnt = 0
            for it in raw_items:
                gx = int(it.get("x") or 0)
                gy = int(it.get("y") or 0)
                app = appraise_bag_or_stash_item(item_obj=it, market_snap=market_snap, d2e=d2e, d2c=d2c, realm=realm)
                if app.get("ok"):
                    self.put_cell(gx, gy, app)
                    priced_cnt += 1
            self.cfg.update({"bag_character_name": char})
            self.last_source = f"官盘 PoE2 同步 ({char})"
            self.last_updated = time.strftime("%H:%M:%S")
            if priced_cnt == 0:
                self.status_hint = f"已读取 PoE2 角色「{char}」背包（共 {len(raw_items)} 件），暂无碑牌/引路石/通货可定价。"
                return {
                    "ok": True,
                    "empty_notice": self.status_hint,
                    "character": char,
                    "characters": chars,
                    "account": acct,
                    "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c),
                }
            self.status_hint = f"已同步 PoE2 角色「{char}」背包，共定价 {priced_cnt} 件！"
            return {
                "ok": True,
                "character": char,
                "characters": chars,
                "account": acct,
                "priced_count": priced_cnt,
                "snapshot": self.get_snapshot(d2e=d2e, d2c=d2c),
            }
        except Exception as exc:
            return {"ok": False, "error": f"拉取官方背包失败：{str(exc)[:120]}（可直接开启「扫包：开」零依赖使用）"}

    def load_demo_bag(self, d2e: float = 180.0, d2c: float = 60.0) -> dict[str, Any]:
        """载入当前网格模式（12×5 背包 或 12×12/24×24 仓库）1.0 引路石 + 碑牌 + 通货高颜值演示数据。"""
        self.cells.clear()
        self.is_demo = True
        samples = [
            "物品类别: 引路石\n稀 有 度: 稀有\n引路石（15 阶）\n--------\n引路石阶数: 15\n引路石掉落几率: +85%\n--------\n物品稀有度提高 145%\n怪物群规模提高 34%\n物品数量提高 16%",
            "物品类别: 先驱碑牌\n稀 有 度: 稀有\n裂隙石板\n--------\n剩余次数: 16\n--------\n物品数量提高 9%\n地图内稀有怪物数量提高 28%\n地图有 32% 的几率包含一个额外的裂隙",
            "物品类别: 先驱碑牌\n稀 有 度: 稀有\n驱灵仪式石板\n--------\n剩余次数: 14\n--------\n物品数量提高 8%\n地图中的预兆出现几率提高 45%\n重骰祭坛费用降低 25%",
            "物品类别: 引路石\n稀 有 度: 稀有\n引路石（15 阶）\n--------\n引路石阶数: 15\n引路石掉落几率: +72%\n--------\n物品稀有度提高 82%\n怪物群规模提高 18%",
            "物品类别: 引路石\n稀 有 度: 稀有\n引路石（15 阶）\n--------\n引路石阶数: 15\n引路石掉落几率: +55%\n--------\n物品稀有度提高 42%",
            "物品类别: 先驱碑牌\n稀 有 度: 稀有\n霸主石板\n--------\n剩余次数: 15\n--------\n地图首领掉落的物品数量提高 24%\n物品数量提高 7%",
            "物品类别: 引路石\n稀 有 度: 稀有\n引路石（15 阶）\n--------\n引路石阶数: 15\n引路石掉落几率: +65%\n--------\n物品稀有度提高 58%\n怪物群规模提高 20%",
            "物品类别: 先驱碑牌\n稀 有 度: 稀有\n惊悸迷雾石板\n--------\n剩余次数: 12\n--------\n地图中的惊悸迷雾生成的破溃之镜碎片提高 32%",
            "物品类别: 先驱碑牌\n稀 有 度: 稀有\n先祖秘藏石板\n--------\n剩余次数: 13\n--------\n地图内怪物掉落的先祖秘藏神器数量提高 26%",
            "物品类别: 引路石\n稀 有 度: 稀有\n引路石（15 阶）\n--------\n引路石阶数: 15\n引路石掉落几率: +40%\n--------\n物品稀有度提高 30%",
        ]
        max_r = min(self.rows, 6 if self.mode != "bag" else self.rows)
        max_c = min(self.cols, 12)
        idx = 0
        for r in range(max_r):
            for c in range(max_c):
                if r == (max_r - 1) and c == 0:
                    raw = samples[1]  # 极品裂隙神牌 1.9D+
                elif r == 0 and c == 6:
                    raw = samples[2]  # 极品仪式神牌
                elif r == 2 and c == 8:
                    raw = samples[5]  # 霸主神牌
                elif r == 3 and c == 10:
                    continue  # 留 1 个未定价空格展示「? 1」效果
                else:
                    raw = samples[3 + (idx % 7)]
                app = appraise_tablet_or_waystone(raw, d2e=d2e, d2c=d2c)
                if app.get("ok"):
                    self.put_cell(c, r, app)
                idx += 1
        self.last_source = f"1.0 {self.mode_label}演示"
        self.status_hint = f"已载入 {self.mode_label} 演示数据（真镂空穿透模式）：点「校准框位」可拖动边框贴合游戏背包/仓库，按 F2 体验逐件上架！"
        self.last_updated = time.strftime("%H:%M:%S")
        return self.get_snapshot(d2e=d2e, d2c=d2c)

    def step_list_next(self) -> dict[str, Any]:
        """F2 合规逐件上架步进：高亮下一件待卖格子 + 返回应复制的推荐标价（一次按键一次辅助，绝不自动移动鼠标）。"""
        self._rebuild_queue()
        if not self.list_queue:
            return {"ok": False, "error": "当前背包暂无待上架的已定价碑牌/引路石，请先扫包或载入演示！"}
        self.list_cursor = (self.list_cursor + 1) % len(self.list_queue)
        key = self.list_queue[self.list_cursor]
        cell = self.cells.get(key) or {}
        pos_str = f"第 {int(cell.get('row', 0)) + 1} 行 · 第 {int(cell.get('col', 0)) + 1} 列"
        price_lbl = cell.get("price_label") or "—"
        buyout_num = cell.get("buyout_num") or "1"
        return {
            "ok": True,
            "index": self.list_cursor + 1,
            "total": len(self.list_queue),
            "key": key,
            "cell": cell,
            "clipboard_text": buyout_num,
            "message": f"第 {self.list_cursor + 1}/{len(self.list_queue)} 件（{pos_str}）· {cell.get('title_cn')} · 定价 {price_lbl}（数字 {buyout_num} 已复制，放入商人按 Ctrl+V 填价，再按 F2 下一件）",
        }

    def get_snapshot(self, d2e: float = 180.0, d2c: float = 60.0) -> dict[str, Any]:
        d2e_safe = max(20.0, float(d2e or 180.0))
        items = list(self.cells.values())
        total_ex = round(sum(float(x.get("price_ex") or 0) for x in items), 1)
        total_div = round(total_ex / d2e_safe, 2)
        sell_items = [x for x in items if x.get("action_tag") in ("爆", "卖")]
        sell_div = round(sum(float(x.get("price_ex") or 0) for x in sell_items) / d2e_safe, 2)
        jackpots = sorted([x for x in items if x.get("is_jackpot")], key=lambda x: -float(x.get("price_ex") or 0))
        tablet_cnt = sum(1 for x in items if x.get("kind") == "tablet")
        ws_cnt = sum(1 for x in items if x.get("kind") == "waystone")
        cur_cnt = sum(1 for x in items if x.get("kind") == "currency")

        active_key = ""
        if 0 <= self.list_cursor < len(self.list_queue):
            active_key = self.list_queue[self.list_cursor]

        realm = self.cfg.get("realm") or "global"
        league = (self.cfg.get("cn_league") or "瓦尔克拉斯征服者") if realm == "cn" else (self.cfg.get("global_league") or "Conquerors of Wraeclast")
        top_jp = jackpots[0] if jackpots else None
        top_jp_summary = ""
        if top_jp:
            top_jp_summary = f"出货 ×{len(jackpots)} 最高 {top_jp.get('price_label')} · {top_jp.get('title_cn')} · {' · '.join((top_jp.get('highlight_tags') or [])[:2])}"

        return {
            "mode": self.mode,
            "mode_label": self.mode_label,
            "cols": self.cols,
            "rows": self.rows,
            "total_slots": self.total_slots,
            "is_demo": self.is_demo,
            "total_ex": total_ex,
            "total_div": total_div,
            "priced_count": len(items),
            "unpriced_count": max(0, self.total_slots - len(items)),
            "sell_count": len(sell_items),
            "sell_div": sell_div,
            "tablet_count": tablet_cnt,
            "waystone_count": ws_cnt,
            "currency_count": cur_cnt,
            "jackpot_count": len(jackpots),
            "top_jackpot_summary": top_jp_summary,
            "league": league,
            "scan_mode_active": self.scan_mode_active,
            "active_list_key": active_key,
            "list_index": self.list_cursor + 1 if active_key else 0,
            "list_total": len(self.list_queue),
            "last_source": self.last_source,
            "last_updated": self.last_updated,
            "status_hint": self.status_hint,
            "selected_character": str(self.cfg.get("bag_character_name") or ""),
            "available_characters": list(self.available_characters),
            "auto_hide_outside_game": bool(self.cfg.get("bag_auto_hide_outside_game", True)),
            "rect": self.get_rect(),
            "cells": self.cells,
        }
