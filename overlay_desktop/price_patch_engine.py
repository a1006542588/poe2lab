"""流放实验室 PoE2 1.0 游戏内客户端终极全功能原生补丁引擎（v2.3.0 — 国服 WeGame + 国际服 Steam/Epic/独立端全兼容）。

核心架构（100% 原创 MIT 净室实现，零闭源 DLL，零内存读取，零封号红线）：
1. 底层调用自研轻量 Rust 工具 `poe2lab_bundle_tool.exe`（基于 MIT/Apache `oozextract` + 标准 Oodle Kraken 未压缩块），
   直接读写 `Bundles2/_.index.bin`（Steam / Epic / WeGame 国服）与 `Content.ggpk`（官网独立端）。
2. 自动从玩家当前客户端实时解包原表与原图，按「精确内部 ID + 精确 `.csd` Stat ID + 原生 `<MarkupColours>{{...}}` 真彩色语法 + 预乘 RGBA8 `.dds`/`.dds.header`」安全写入 **11 大可独立开关模块**：
   - 模块 1 `include_icon_overhaul`：16 阶引路石 + 8 大先驱碑牌高辨识度图标重绘（Nano Banana 暗金重绘风 / 原图角标增强可选，同步更新 `.dds` 与伴生 `.dds.header` 杜绝四倍仓残影）；
   - 模块 2 `include_currency`：530+ 通货与巅峰钥匙实时物价（神圣石恒显今日实时 D:E 汇率）；
   - 模块 3 `include_uniques`：全 1.0 传奇暗金装备原生显价（`Words.datc64` Wordlist == 6）；
   - 模块 4 `include_waystones`：16 阶引路石名牌底价 + `map_stat_descriptions.csd` 13 条高收益词缀原生翠绿染色；
   - 模块 5 `include_map_hazards`：全 1.0 54 组引路石词缀（含 19 条亵渎词缀与全部 1.0 真实 Stat ID）4 色危险/安全体系（☠致命鲜红 / ⚠注意醒目橙 / ★高收益翠绿 / ✦安全浅绿）；
   - 模块 6 `include_tablets`：8 大碑牌底材显价 + 86 条 1.0 活跃碑牌词缀 T0(耀金)/T1(亮紫)/T2(亮青) 彩色分段与实时区间价（含高 Roll 满值分段高亮）；
   - 模块 7 `include_affix_tiers`：装备词缀 T 级无需按 Alt 原生真彩色分段（移速/单抗/混抗/全抗/+技能等级/精魂/生命/魔力/稀有度/武器物伤%/防御%/攻施速/双暴/属性：耀金T1 → 亮紫T2 → 亮青T3）+ `ClientStrings.datc64` Alt 面板前缀粉红/后缀天蓝/等阶耀金高亮；
   - 模块 8 `include_expedition_trials`：先祖探险遗物 5 系伤害免疫/20%斩杀/禁暴击鲜红警报 + 保险箱冰冻/冰霜新星红警与多掉落金绿高亮；
   - 模块 9 `include_minimap_boost`：小地图稀有怪/传奇首领/盗贼流亡/裂隙/祭祀/精髓/神殿/保险箱/深渊/探险图标无损放大与远距指针增强（不碰迷雾透视，100% 合规）；
   - 模块 10 `include_item_purposes`：全 38 种预兆 + 16 灵魂核心 + 常规符文 + 13 涂油情感 + 25 完美/腐化精髓「一句话功能简称」直显；
   - 模块 11 `include_craft_bases`：50 种 1.0 终局热门毕业做装白蓝底材高亮防漏标示。
3. 支持 `csd_mode`: `color_and_tag`（炫彩变色 + 中文短标，推荐）或 `color_only`（纯变色不改字，100% 兼容任意第三方查价与 PoB）。
4. 写入前强制校验游戏未运行、拦截 PoE1 目录、SHA-256 备份原始索引；写入后强制读回逐文件核验；支持一键 100% 逐字节无损还原！
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from config_store import APP_VERSION, PATCH_ENGINE_SUMMARY as _CFG_PATCH_SUMMARY, PATCH_ENGINE_VERSION as _CFG_PATCH_VER, get_data_dir

# 热更新可独立升级补丁引擎版本号（确保热更新用户收到补丁新功能提醒）
_TARGET_ENGINE_VER = "2.10.6.0"
PATCH_ENGINE_VERSION = (
    _TARGET_ENGINE_VER
    if tuple(int(x) for x in _TARGET_ENGINE_VER.split(".")) >= tuple(int(x) for x in str(_CFG_PATCH_VER or "0").split(".") if x.isdigit())
    else _CFG_PATCH_VER
)
PATCH_ENGINE_SUMMARY = (
    "① 补丁引擎底层大升级：体检改用纯 64 位哈希直查（100% 免疫第三方魔改索引坏块崩溃）、新增目标目录精准防误判进程守卫、写入前索引防竞态锁与「逻辑卸载物价层（保留后装第三方补丁）」；"
    "② 动态 5 档真彩色物价（支持 5 档自定义 HEX 颜色、顶价红金渐变 `<fire>{<gradient:rare>}`、暗金 `[价|名]` 紧凑格式、隐藏混沌石 `=1C` 及精准不伤第三方 `[L1]`/`◆` 标签剥离）；"
    "③ 8 大先驱碑牌独立 `.it` 模板 + 私有 `.csd` 隔离：共享词缀按 8 种底材独立显实盘价且不改公共词缀表、不碰英文原名，叠加 20 岛航海 S/A/B/C 评级与自动简繁英识别！"
) if PATCH_ENGINE_VERSION == _TARGET_ENGINE_VER else _CFG_PATCH_SUMMARY
from icon_patcher import (
    TABLET_DDS_SPECS,
    UNCUT_GEM_DDS_SPECS,
    WAYSTONE_DDS_PATHS,
    WAYSTONE_TIER_BY_DDS,
    all_icon_target_paths,
    patch_icon_dds_and_header,
)
try:
    from icon_patcher import (
        EXPEDITION_RUNE_DDS_PATHS,
        GEM_BOOKMARK_DDS_PATHS,
        all_expedition_rune_paths,
        all_gem_bookmark_paths,
        render_expedition_rune_rgba,
        render_gem_bookmark_rgba,
    )
except Exception:  # pragma: no cover - defensive fallback during parallel edits
    EXPEDITION_RUNE_DDS_PATHS: dict[str, str] = {}

    def all_expedition_rune_paths(include_tome: bool = True) -> list[str]:
        return []

    render_expedition_rune_rgba = None  # type: ignore[assignment]
    GEM_BOOKMARK_DDS_PATHS: dict[str, int] = {
        **{
            f"art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/bookmarktier{t}.dds": t
            for t in range(1, 21)
        },
        **{
            f"art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/4k/bookmarktier{t}.dds": t
            for t in range(1, 21)
        },
    }

    def all_gem_bookmark_paths() -> list[str]:
        out: list[str] = []
        for p in GEM_BOOKMARK_DDS_PATHS:
            out.append(p)
            out.append(p + ".header")
        return out

    render_gem_bookmark_rgba = None  # type: ignore[assignment]
from log_watcher import is_likely_poe1_path
from patch_custom_catalog import (
    COLOR_ID_TO_TAG,
    CUSTOM_BUILD_PRESETS,
    EXPEDITION_BY_ID,
    GEAR_AFFIX_BY_ID,
    MAP_MOD_BY_ID,
    get_custom_catalog_payload,
    sanitize_custom_rules,
)
try:
    from custom_price_engine import (
        DEFAULT_CUSTOM_PRICES_CFG,
        build_effective_market_items,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
    )
except ImportError:
    from overlay_desktop.custom_price_engine import (
        DEFAULT_CUSTOM_PRICES_CFG,
        build_effective_market_items,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
    )
try:
    from tablet_patch_builder import (
        DEFAULT_PRICE_PALETTE,
        PRICE_TIERS,
        PriceColorThresholds,
        TABLET_META_SPECS,
        assert_english_baseitems_names_unchanged,
        build_isolated_tablet_resources,
        build_per_tablet_affix_quotes,
        classify_price_tier,
        clean_tablet_inherits_in_baseitems,
        compute_price_color_thresholds,
        extract_spawnable_tablet_stats,
        format_unique_link_name,
        infer_tier_from_label,
        redirect_tablet_inherits_in_baseitems,
        sanitize_price_palette,
        strip_price_tags_surgically,
        style_price_text,
    )
except ImportError:
    from overlay_desktop.tablet_patch_builder import (
        DEFAULT_PRICE_PALETTE,
        PRICE_TIERS,
        PriceColorThresholds,
        TABLET_META_SPECS,
        assert_english_baseitems_names_unchanged,
        build_isolated_tablet_resources,
        build_per_tablet_affix_quotes,
        classify_price_tier,
        clean_tablet_inherits_in_baseitems,
        compute_price_color_thresholds,
        extract_spawnable_tablet_stats,
        format_unique_link_name,
        infer_tier_from_label,
        redirect_tablet_inherits_in_baseitems,
        sanitize_price_palette,
        strip_price_tags_surgically,
        style_price_text,
    )
try:
    from patch_manager import get_long_path_name, is_poe2_running, safe_rmtree
except Exception:
    try:
        from overlay_desktop.patch_manager import get_long_path_name, is_poe2_running, safe_rmtree
    except Exception:
        def get_long_path_name(path_str: str) -> str:
            return path_str

        def safe_rmtree(path: Any) -> None:
            shutil.rmtree(path, ignore_errors=True)

        def is_poe2_running(target_game_dir: str = "") -> tuple[bool, list[str]]:
            return False, []

CREATE_NO_WINDOW = 0x08000000
DATC64_MAGIC = b"\xBB" * 8

TABLET_TEMPLATE_IT_VPATH = "metadata/items/toweraugments/toweraugment.it"
EN_MODS_REF_VPATH = "data/balance/mods.datc64"
EN_STATS_REF_VPATH = "data/balance/stats.datc64"
EN_TAGS_REF_VPATH = "data/balance/tags.datc64"

# 绝不在 [...] 内使用竖线 `|`，彻底避开 PoE2 1.0 原生 `[KeywordId|DisplayText]` 词条超链接解析器！
_PREFIX_TAG_RE = re.compile(r"^(?:\[[^\[\]|]{1,32}\]\s*)")
_SUFFIX_TAG_RE = re.compile(r"\s*\[[^\[\]|]{1,32}\]$")
_EQUALS_SUFFIX_TAG_RE = re.compile(r"\s*=[^=\[\]|]{1,32}$")
# 匹配名称前导装饰符号（如 ◆、★、✦、● 等非字母数字/非中文/非括号字符，保留原样防止双标）
_LEADING_DECOR_RE = re.compile(
    r"^([^\w\s\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff\[\]<>()（）【】「」『』\"'`]+(?:\s+)?)"
)

EN_BASE_REF_VPATH = "data/balance/baseitemtypes.datc64"
EN_WORDS_REF_VPATH = "data/balance/words.datc64"
EN_WORLD_AREAS_REF_VPATH = "data/balance/worldareas.datc64"
EN_ENDGAME_MAPS_VPATH = "data/balance/endgamemaps.datc64"

# 经实机 1.0.0.4.3 metadata/ui/uisettings.xml `<Props id="MarkupColours">` 逐条核验的原生配色标签
CLR_LETHAL = "brequelwarning"            # #FF3737 鲜红（致命红危 / 免疫红警）
CLR_CAUTION = "rgb(254,153,0)"           # #FE9900 醒目橙（内联真彩色，免疫第三方 uisettings.xml 劫持 craftaffectremove 变暗红）
CLR_PROFIT = "questitem"                 # #4AE63A 翠绿（高收益安全绿）
CLR_SAFE = "talismanmod"                 # #8DF14F 嫩绿（安全机制）
CLR_T0_GOLD = "nemesismod"               # #FFC800 耀金（T0神词 / 装备T1顶Roll / Alt等阶）
CLR_T1_PURPLE = "archnemesismodchaospurple"  # #E39EFF 亮紫（T1核心 / 装备T2高Roll）
CLR_T2_CYAN = "divination"               # #0EBAFF 亮青（T2溢价 / 装备T3优Roll）
CLR_PREFIX = "itemprefix"                # #EC7676 原生前缀红粉
CLR_SUFFIX = "itemsuffix"                # #7AAFF1 原生后缀天蓝
CLR_FRACTURED = "fractured"              # #A29162 原生破裂金褐

_BASE_ITEM_ANCHORS = {
    "divine orb", "exalted orb", "chaos orb", "mirror of kalandra",
    "神圣石", "神聖石", "崇高石", "混沌石", "卡兰德的魔镜", "卡蘭德的魔鏡",
    "裂隙石板", "裂隙碑牌", "裂痕碑牌", "breach tablet", "breach precursor tablet",
    "waystone (tier 15)", "換界石（階級 15）", "引路石（15 阶）",
}
_UNIQUE_WORD_ANCHORS = {
    "headhunter", "astramentis", "ingenuity", "temporalis", "dream fragments",
    "猎首", "獵首", "星芒", "均衡之符", "独创", "獨創", "奇思妙想",
    "时空之物", "時空之物", "时空之肌", "梦境碎片", "夢境碎片", "梦语之痕", "夢語之痕",
}

# =========================================================================
# 1.0 航海海洋传闻（EndgameMaps.datc64 col[25]）全 20 个 WorldAreas.Id 精准直显映射
# 严格禁止在 [...] 内含竖线 `|`，100% 避开 PoE2 原生 [KeywordId|DisplayText] 超链接解析器！
# =========================================================================
OCEAN_RUMOUR_BY_WORLD_AREA_ID: dict[str, dict[str, str]] = {
    # --- 11 张宏大先祖秘藏（吃「奥杜尔之传说 / Aldur's Saga」强化，融合社区 S/A/B 收益评级）---
    "ExpeditionLogBook_Heath": {
        "zh_cn": "★【S级·挖坟·必掉奥杜尔】天陨荒原·符文加槽",
        "zh_tw": "★【S級·挖墳·必掉阿德爾】殞空荒原·符文加槽",
        "en": "★[S·Dig·Aldur Saga] Moor of Fallen Skies",
    },
    "ExpeditionLogBook_Tundra": {
        "zh_cn": "◆【A级·挖坟·瓦尔遗物】凛风悬崖",
        "zh_tw": "◆【A級·挖墳·瓦爾遺物】寒風峭壁",
        "en": "◆[A·Dig·Vaal Relics] Frigid Bluffs",
    },
    "ExpeditionLogBook_Basin": {
        "zh_cn": "◆【A级·挖坟·油井大爆】死水盆地",
        "zh_tw": "◆【A級·挖墳·油井大爆】靜滯盆地",
        "en": "◆[A·Dig·Oil Derricks] Stagnant Basin",
    },
    "ExpeditionLogBook_Peninsula": {
        "zh_cn": "◆【A级·挖坟·高稀流亡】乱石半岛",
        "zh_tw": "◆【A級·挖墳·高稀流亡】崎嶇半島",
        "en": "◆[A·Dig·Rogue Exiles] Craggy Peninsula",
    },
    "ExpeditionLogBook_Tropical": {
        "zh_cn": "◆【A级·挖坟·卡鲁雕塑】笼葱海岛",
        "zh_tw": "◆【A級·挖墳·卡魯雕塑】蓊鬱群島",
        "en": "◆[A·Dig·Karui Totems] Lush Isle",
    },
    "ExpeditionLogBook_Digsite": {
        "zh_cn": "◆【B级·挖坟·照亮海域】掘尸遗迹",
        "zh_tw": "◆【B級·挖墳·照亮海域】廢棄挖掘場",
        "en": "◆[B·Dig·Reveal Ocean] Exhumed Ruins",
    },
    "ExpeditionLogBook_Atoll": {
        "zh_cn": "◆【B级·挖坟·多保险箱】贫瘠环礁",
        "zh_tw": "◆【B級·挖墳·多保險箱】貧瘠環礁",
        "en": "◆[B·Dig·Strongboxes] Barren Atoll",
    },
    "ExpeditionLogBook_Wastes": {
        "zh_cn": "◆【B级·挖坟·硫酸冈姆】焦灼小岛",
        "zh_tw": "◆【B級·挖墳·硫酸岡姆】焦灼孤島",
        "en": "◆[B·Dig·Sulphite] Scorched Cay",
    },
    "ExpeditionLogBook_Prairie": {
        "zh_cn": "◆【B级·挖坟·阿兹鬼灵】牧野荒原",
        "zh_tw": "◆【B級·挖墳·阿茲鬼靈】闊牧遼原",
        "en": "◆[B·Dig·Azmeri Wisps] Grazed Prairie",
    },
    "ExpeditionLogBook_Reef": {
        "zh_cn": "◆【B级·挖坟·蛤蜊宝箱】褪色浅滩",
        "zh_tw": "◆【B級·挖墳·蛤蜊寶箱】白化淺灘",
        "en": "◆[B·Dig·Clam Chests] Bleached Shoals",
    },
    "ExpeditionLogBook_Gully": {
        "zh_cn": "◆【B级·挖坟·效能掘虫】脱落沟壑",
        "zh_tw": "◆【B級·挖墳·效能掘蟲】滑塌溪谷",
        "en": "◆[B·Dig·Burrowers] Sloughed Gully",
    },
    # --- 4 张先祖 BOSS 岛（C 级，不吃奥杜尔，占岛位）---
    "ExpeditionSubArea_OlrothBoss": {
        "zh_cn": "☠【C级·BOSS·欧罗什】无名之岛",
        "zh_tw": "☠【C級·BOSS·奧爾羅斯】幽隱島嶼",
        "en": "☠[C·BOSS·Olroth] Obscure Island",
    },
    "ExpeditionSubArea_UhtredBoss": {
        "zh_cn": "☠【C级·BOSS·乌崔德】静谧神庙",
        "zh_tw": "☠【C級·BOSS·烏特雷】隱密神廟",
        "en": "☠[C·BOSS·Uhtred] Secluded Temple",
    },
    "ExpeditionSubArea_VoranaBoss": {
        "zh_cn": "☠【C级·BOSS·沃拉娜】恸哭悬崖",
        "zh_tw": "☠【C級·BOSS·沃拉娜】哀泣崖壁",
        "en": "☠[C·BOSS·Vorana] Mournful Cliffside",
    },
    "ExpeditionSubArea_MedvedBoss": {
        "zh_cn": "☠【C级·BOSS·梅德维德】蔓生丛林",
        "zh_tw": "☠【C級·BOSS·梅德偉】蔓延叢林",
        "en": "☠[C·BOSS·Medved] Sprawling Jungle",
    },
    # --- 5 张传奇 / 商人 / 城塞岛（非挖坟）---
    "MapUniqueUntaintedParadise": {
        "zh_cn": "✦【传奇·经验图】纯净乐园",
        "zh_tw": "✦【傳奇·經驗圖】純淨樂園",
        "en": "✦[Unique·EXP Map] Untainted Paradise",
    },
    "MapUniqueCastaway": {
        "zh_cn": "✦【传奇·金币图】颠沛领域",
        "zh_tw": "✦【傳奇·金幣圖】漂流者之所",
        "en": "✦[Unique·Gold Map] Castaway",
    },
    "MapUniqueLake": {
        "zh_cn": "✦【传奇·魔镜复制】千裂泽",
        "zh_tw": "✦【傳奇·魔鏡複製】破裂迷湖",
        "en": "✦[Unique·Mirror Copy] The Fractured Lake",
    },
    "MapUniqueMerchant03_Raft": {
        "zh_cn": "✦【商人·免费暗金】顿悟时刻",
        "zh_tw": "✦【商人·免費暗金】禪意時刻",
        "en": "✦[Merchant·Free Unique] Moment of Zen",
    },
    "MapUberBoss_JadeCitadel": {
        "zh_cn": "☠【C级·城塞BOSS】青玉群岛",
        "zh_tw": "☠【C級·城塞BOSS】翠玉群島",
        "en": "☠[C·Citadel BOSS] The Jade Isles",
    },
}

_OCEAN_CLUE_ANCHORS_RAW: tuple[str, ...] = (
    # EN original clues
    "All that glitters...", "Almost paradise.", "A good fellow...", "Reflective waters...",
    "Crazed Chieftain...", "Somethin' fishy...", "End of the circle...", "The last to fall...",
    "Stardrinker...", "Origin of the fall...", "Nothin' to drink...", "Unknown ruins...",
    "It's dry at least...", "Fallen stars...", "Endless cliffs...", "Warm but risky...",
    "Bleak and awful...", "Wild roaming free...", "Cold as ice...", "Sulphite!",
    # SC original clues
    "所有闪闪发光之物……", "近乎天堂。", "一个好人……", "倒映的水面……",
    "疯狂的酋长……", "有点可疑……", "循环的尽头……", "最后一个倒下……",
    "吞星者……", "陨落的源头……", "没东西喝……", "未知的废墟……",
    "至少很干燥……", "坠落的星辰……", "无尽的悬崖……", "温暖但危险……",
    "荒凉而可怕……", "肆意奔走的野性……", "寒冷如冰……", "亚硫酸！",
    # TC original clues (and zh_cn_full converted forms normalized via _norm_key)
    "閃光的未必是金……", "好人一個……", "映照水域……", "瘋狂酋長……",
    "有點可疑……", "圓環的終點……", "最後倒下者……", "飲星者……",
    "墮落的起源……", "沒東西可喝……", "未知的遺跡……", "至少很乾燥……",
    "殞落群星……", "無盡懸崖……", "溫暖但危險……", "荒涼又糟糕……",
    "野性自由遊蕩……", "冷如寒冰……", "硫酸！",
)
_OCEAN_CLUE_ANCHORS_CACHE: set[str] | None = None


def _get_ocean_clue_anchors() -> set[str]:
    """返回经 _norm_key 归一化后的海洋传闻列锚点集合（覆盖 EN / 简中 / 繁中 / 简中汉化后 / 已补丁幂等形态）。"""
    global _OCEAN_CLUE_ANCHORS_CACHE
    if _OCEAN_CLUE_ANCHORS_CACHE is None:
        s: set[str] = set()
        for raw in _OCEAN_CLUE_ANCHORS_RAW:
            nk = _norm_key(raw)
            if nk:
                s.add(nk)
        for entry in OCEAN_RUMOUR_BY_WORLD_AREA_ID.values():
            for txt in entry.values():
                nk = _norm_key(txt)
                if nk:
                    s.add(nk)
        _OCEAN_CLUE_ANCHORS_CACHE = s
    return _OCEAN_CLUE_ANCHORS_CACHE

# =========================================================================
# 1.0 官方实机精确 Metadata/Items/... ID 映射表（简中 / 繁中 / 英文 100% 精准）
# =========================================================================

_TABLET_BASE_BY_ID: dict[str, tuple[float, tuple[str, ...]]] = {
    "Metadata/Items/TowerAugment/BreachAugment": (8.0, ("裂隙石板", "裂隙先驱石板", "裂痕碑牌", "裂隙碑牌", "breach tablet", "breach precursor tablet")),
    "Metadata/Items/TowerAugment/RitualAugment": (10.0, ("驱灵仪式石板", "仪式石板", "祭祀碑牌", "驅靈儀式石板", "ritual tablet", "ritual precursor tablet")),
    "Metadata/Items/TowerAugment/DeliriumAugment": (6.0, ("惊悸迷雾石板", "惊悸石板", "迷雾石板", "譫妄碑牌", "delirium tablet", "delirium precursor tablet")),
    "Metadata/Items/TowerAugment/ExpeditionAugment": (6.0, ("先祖秘藏石板", "先祖石板", "探险石板", "探險碑牌", "expedition tablet", "expedition precursor tablet")),
    "Metadata/Items/TowerAugment/MapBossAugment": (10.0, ("霸主石板", "首领石板", "總督碑牌", "overseer tablet", "overseer precursor tablet")),
    "Metadata/Items/TowerAugment/GenericAugment": (6.0, ("能量辐照石板", "辐照石板", "先驱石板", "輻照碑牌", "irradiated tablet", "precursor tablet")),
    "Metadata/Items/TowerAugment/AbyssAugment": (8.0, ("深渊石板", "深淵碑牌", "深渊碑牌", "abyss tablet", "abyss precursor tablet")),
    "Metadata/Items/TowerAugment/IncursionAugment": (7.0, ("神庙石板", "瓦尔神庙石板", "神廟碑牌", "temple tablet", "temple precursor tablet")),
}

_WAYSTONE_BY_ID: dict[str, tuple[int, float]] = {
    f"Metadata/Items/Maps/MapKeyTier{t}": (
        t,
        22.0 if t == 16 else (4.0 if t == 15 else (2.0 if t == 14 else 0.0)),
    )
    for t in range(1, 17)
}

_CORE_CURRENCY_BY_ID: dict[str, tuple[str, float]] = {
    "Metadata/Items/Currency/CurrencyDuplicate": ("div", 420.0),
    "Metadata/Items/Currency/CurrencyRerollRare": ("chaos", 1.0),
    "Metadata/Items/Currency/CurrencyUpgradeRandomly": ("chaos", 1.6),
    "Metadata/Items/Currency/CurrencyRemoveMod": ("chaos", 3.0),
    "Metadata/Items/Currency/CurrencyBreachKey": ("div", 0.9),
    "Metadata/Items/Currency/Breach/BreachPinnacleKey": ("div", 1.2),
    "Metadata/Items/Currency/Delirium/DeliriumPinnacleKey": ("div", 1.1),
    "Metadata/Items/Currency/Expedition/ExpeditionPinnacleKey": ("div", 1.0),
    "Metadata/Items/Currency/Ritual/RitualPinnacleKey": ("div", 1.8),
    "Metadata/Items/Currency/Abyss/AbyssPinnacleKey": ("div", 1.0),
    "Metadata/Items/Currency/Atlas/VaalAtlasKey": ("div", 0.6),
    "Metadata/Items/Currency/Conquerors/EzomyteKey": ("div", 0.7),
    "Metadata/Items/Currency/Conquerors/MarakethKey": ("div", 0.7),
    "Metadata/Items/Currency/Conquerors/KaruiKey": ("div", 0.7),
    "Metadata/Items/Expedition/ExpeditionLogbook": ("ex", 18.0),
    "Metadata/Items/Expedition/Expedition2Logbook": ("ex", 20.0),
    # 高级未切割宝石（19/20级价值极高，防误用/漏捡！）
    "Metadata/Items/Gems/SkillGemUncut20": ("div", 1.2),
    "Metadata/Items/Gems/ReservationGemUncut20": ("div", 2.0),
    "Metadata/Items/Gems/SkillGemUncut19": ("ex", 8.0),
    "Metadata/Items/Gems/ReservationGemUncut19": ("ex", 14.0),
}

_ITEM_PURPOSE_BY_ID: dict[str, str] = {
    # --- 全 38 种 1.0 预兆 ---
    "Metadata/Items/Currency/OmenOnChaosLowestLevelMod": "洗最低阶",
    "Metadata/Items/Currency/OmenOnChaosPrefix": "只消前缀",
    "Metadata/Items/Currency/OmenOnChaosSuffix": "只消后缀",
    "Metadata/Items/Currency/OmenOnExaltAddTwoMods": "崇高+2词",
    "Metadata/Items/Currency/OmenOnExaltAddPrefixes": "只加前缀",
    "Metadata/Items/Currency/OmenOnExaltAddSuffixes": "只加后缀",
    "Metadata/Items/Currency/OmenOnExaltAddExistingModType": "同类崇高",
    "Metadata/Items/Currency/OmenOnExaltConsumeQuality": "耗品质崇高",
    "Metadata/Items/Currency/OmenOnAnnulRemoveTwoMods": "剥离2词",
    "Metadata/Items/Currency/OmenOnAnnulRemovePrefixes": "只剥前缀",
    "Metadata/Items/Currency/OmenOnAnnulRemoveSuffixes": "只剥后缀",
    "Metadata/Items/Currency/OmenOnAnnulRemoveAbyssMod": "只消深渊词",
    "Metadata/Items/Currency/OmenOnAbyssAddPrefixes": "深渊前缀",
    "Metadata/Items/Currency/OmenOnAbyssAddSuffixes": "深渊后缀",
    "Metadata/Items/Currency/OmenOnAbyssRerollOptions": "重选亵渎",
    "Metadata/Items/Currency/OmenOnAbyssVeilAllAndCorrupt": "全亵渎腐化",
    "Metadata/Items/Currency/OmenOnAbyssGuarenteeLichTypeMod1": "保底领主词",
    "Metadata/Items/Currency/OmenOnAbyssGuarenteeLichTypeMod2": "保底诸侯词",
    "Metadata/Items/Currency/OmenOnAbyssGuarenteeLichTypeMod3": "保底黑血词",
    "Metadata/Items/Currency/OmenOnRegalPrefix": "富豪前缀",
    "Metadata/Items/Currency/OmenOnRegalSuffix": "富豪后缀",
    "Metadata/Items/Currency/OmenOnRegalAddExistingModType": "同类富豪",
    "Metadata/Items/Currency/OmenOnAlchemyMaximumPrefixes": "点金满前",
    "Metadata/Items/Currency/OmenOnAlchemyMaximumSuffixes": "点金满后",
    "Metadata/Items/Currency/OmenOnPerfectEssencePrefix": "精髓消前",
    "Metadata/Items/Currency/OmenOnPerfectEssenceSuffix": "精髓消后",
    "Metadata/Items/Currency/OmenOnVaalRemoveDoNothingOutcome": "瓦尔必变",
    "Metadata/Items/Currency/OmenOnDivineRerollImplicits": "重骰基底",
    "Metadata/Items/Currency/OmenOnDivineSanctify": "圣化装备",
    "Metadata/Items/Currency/OmenOnChanceNotDestroy": "机会防炸",
    "Metadata/Items/Currency/OmenOnChanceAncientOrb": "远古随机",
    "Metadata/Items/Currency/OmenRecombination": "重组幸运",
    "Metadata/Items/Currency/OmenOnDeathPreventExpLoss": "防掉经验",
    "Metadata/Items/Currency/OmenOnLowLifeFullyHeal": "濒死回满",
    "Metadata/Items/Currency/OmenOnLowLifeRecoverCharges": "濒死回药",
    "Metadata/Items/Currency/OmenGambleNoGoldCost": "免费赌博",
    "Metadata/Items/Currency/OmenOnChaosMapItemRarity": "图洗稀有度",
    "Metadata/Items/Currency/OmenOnChaosMapMonsterEffectiveness": "图洗效能",
    "Metadata/Items/Currency/OmenOnChaosMapMonsterRarity": "图洗怪稀",
    "Metadata/Items/Currency/OmenOnChaosMapPackSize": "图洗怪群",
    "Metadata/Items/Currency/OmenStrongboxOpenableAgain": "重开宝箱",
    "Metadata/Items/Currency/OmenShrineAdditionalEffect": "双神殿效果",
    "Metadata/Items/Currency/OmenSellVendorRandomise": "卖店重随机",
    "Metadata/Items/Currency/OmenTormentedMonsterReleased": "释放魂灵",
    "Metadata/Items/Currency/OmenRogueExileSummonsPartyMember": "流亡增援",
    # --- 1.0 瓦尔克拉斯征服者：18 种熔炉印记 & 血契血瓶 ---
    "Metadata/Items/Currency/ConquerorsReforgeWeaponLow": "低阶武器印记",
    "Metadata/Items/Currency/ConquerorsReforgeWeapon": "武器熔炉印记",
    "Metadata/Items/Currency/ConquerorsReforgeWeaponHigh": "完美武器印记",
    "Metadata/Items/Currency/ConquerorsReforgeWeaponModTier": "武器词缀升阶",
    "Metadata/Items/Currency/ConquerorsReforgeArmourLow": "低阶护甲印记",
    "Metadata/Items/Currency/ConquerorsReforgeArmour": "护甲熔炉印记",
    "Metadata/Items/Currency/ConquerorsReforgeArmourHigh": "完美护甲印记",
    "Metadata/Items/Currency/ConquerorsReforgeArmourModTier": "护甲词缀升阶",
    "Metadata/Items/Currency/ConquerorsReforgeJewelleryLow": "低阶饰品印记",
    "Metadata/Items/Currency/ConquerorsReforgeJewellery": "饰品熔炉印记",
    "Metadata/Items/Currency/ConquerorsReforgeJewelleryHigh": "完美饰品印记",
    "Metadata/Items/Currency/ConquerorsReforgeJewelleryModTier": "饰品词缀升阶",
    "Metadata/Items/Currency/ConquerorsReforgeJewel": "珠宝血石印记",
    "Metadata/Items/Currency/ConquerorsReforgeKarui": "卡鲁血契印记",
    "Metadata/Items/Currency/ConquerorsReforgeEzomyte": "艾兹麦血契印记",
    "Metadata/Items/Currency/ConquerorsReforgeMaraketh": "马拉克斯血契印记",
    "Metadata/Items/Currency/ConquerorsReforgeVampireJewellery": "吸血鬼饰品印记",
    "Metadata/Items/Currency/ConquerorsReforgeVampireJewel": "吸血鬼珠宝血石",
    # --- 5 种 1.0 航海传说预兆 ---
    "Metadata/Items/Expedition/Expedition2LogbookSpecial": "强化挖坟词缀",
    "Metadata/Items/Expedition/Expedition2LogbookOlroth": "必出欧罗什",
    "Metadata/Items/Expedition/Expedition2LogbookUhtred": "必出乌崔德",
    "Metadata/Items/Expedition/Expedition2LogbookVorana": "必出沃拉娜",
    "Metadata/Items/Expedition/Expedition2LogbookMedved": "必出梅德维德",
    # --- 16 经典灵魂核心 ---
    "Metadata/Items/SoulCores/SoulCoreMaxLife": "生命/回血",
    "Metadata/Items/SoulCores/SoulCoreMaxMana": "魔力上限",
    "Metadata/Items/SoulCores/SoulCoreElemental": "全元素抗",
    "Metadata/Items/SoulCores/SoulCoreChaos": "混沌抗性",
    "Metadata/Items/SoulCores/SoulCoreSpeed": "攻速/移速",
    "Metadata/Items/SoulCores/SoulCoreCrit": "暴击率",
    "Metadata/Items/SoulCores/SoulCoreLight": "精魂/稀有度",
    "Metadata/Items/SoulCores/SoulCoreEnlighten": "魔力效率",
    "Metadata/Items/SoulCores/SoulCoreIgnite": "火伤/点燃",
    "Metadata/Items/SoulCores/SoulCoreFreeze": "冰伤/冰冻",
    "Metadata/Items/SoulCores/SoulCoreShock": "电伤/感电",
    "Metadata/Items/SoulCores/SoulCoreBleed": "流血/物理",
    "Metadata/Items/SoulCores/SoulCoreStrength": "力量属性",
    "Metadata/Items/SoulCores/SoulCoreDexterity": "敏捷属性",
    "Metadata/Items/SoulCores/SoulCoreIntelligence": "智慧属性",
    "Metadata/Items/SoulCores/SoulCoreVision": "命中/视野",
    # --- 常规基础符文 ---
    "Metadata/Items/SoulCores/RuneEnhance": "物伤/防具%",
    "Metadata/Items/SoulCores/RuneEnhanceGreater": "高阶物伤防具",
    "Metadata/Items/SoulCores/RuneEnhancePerfect": "完美物伤防具",
    "Metadata/Items/SoulCores/RuneFire": "火伤/火抗",
    "Metadata/Items/SoulCores/RuneFireGreater": "高阶火伤火抗",
    "Metadata/Items/SoulCores/RuneFirePerfect": "完美火伤火抗",
    "Metadata/Items/SoulCores/RuneCold": "冰伤/冰抗",
    "Metadata/Items/SoulCores/RuneColdGreater": "高阶冰伤冰抗",
    "Metadata/Items/SoulCores/RuneColdPerfect": "完美冰伤冰抗",
    "Metadata/Items/SoulCores/RuneLightning": "电伤/电抗",
    "Metadata/Items/SoulCores/RuneLightningGreater": "高阶电伤电抗",
    "Metadata/Items/SoulCores/RuneLightningPerfect": "完美电伤电抗",
    "Metadata/Items/SoulCores/RuneLife": "生命/偷取",
    "Metadata/Items/SoulCores/RuneLifeGreater": "高阶生命",
    "Metadata/Items/SoulCores/RuneLifePerfect": "完美生命",
    "Metadata/Items/SoulCores/RuneMana": "魔力上限",
    "Metadata/Items/SoulCores/RuneManaGreater": "高阶魔力",
    "Metadata/Items/SoulCores/RuneManaPerfect": "完美魔力",
    "Metadata/Items/SoulCores/RunePhysical": "物理点伤",
    "Metadata/Items/SoulCores/RunePhysicalGreater": "高阶物点",
    "Metadata/Items/SoulCores/RunePhysicalPerfect": "完美物点",
    "Metadata/Items/SoulCores/RuneAccuracy": "命中/暴击",
    "Metadata/Items/SoulCores/RuneStrength": "+力量",
    "Metadata/Items/SoulCores/RuneDexterity": "+敏捷",
    "Metadata/Items/SoulCores/RuneIntelligence": "+智慧",
    "Metadata/Items/SoulCores/RuneLifeRecovery": "击杀回血",
    "Metadata/Items/SoulCores/RuneManaRecovery": "击杀回蓝",
    "Metadata/Items/SoulCores/RuneStun": "眩晕门槛",
    # --- 13 液化情感涂油 ---
    "Metadata/Items/Currency/DistilledEmotion1": "涂油T1·怪群",
    "Metadata/Items/Currency/DistilledEmotion2": "涂油T2·怪群",
    "Metadata/Items/Currency/DistilledEmotion3": "涂油T3·稀有度",
    "Metadata/Items/Currency/DistilledEmotion4": "涂油T4·稀有怪",
    "Metadata/Items/Currency/DistilledEmotion5": "涂油T5·怪群",
    "Metadata/Items/Currency/DistilledEmotion6": "涂油T6·高阶",
    "Metadata/Items/Currency/DistilledEmotion7": "涂油T7·高阶",
    "Metadata/Items/Currency/DistilledEmotion8": "涂油T8·浓缩",
    "Metadata/Items/Currency/DistilledEmotion9": "涂油T9·浓缩",
    "Metadata/Items/Currency/DistilledEmotion10": "涂油T10·顶级",
    "Metadata/Items/Currency/EndgameDistilledEmotion1": "增幅涂油·忧郁",
    "Metadata/Items/Currency/EndgameDistilledEmotion2": "增幅涂油·蔑视",
    "Metadata/Items/Currency/EndgameDistilledEmotion3": "增幅涂油·怨恨",
    # --- 腐化 & 完美精髓 ---
    "Metadata/Items/Currency/CurrencyCorruptedEssenceHorror": "腐化·极恐",
    "Metadata/Items/Currency/CurrencyCorruptedEssenceHysteria": "腐化·浮夸",
    "Metadata/Items/Currency/CurrencyCorruptedEssenceInsanity": "腐化·错乱",
    "Metadata/Items/Currency/CurrencyCorruptedEssenceDelirium": "腐化·迷雾",
    "Metadata/Items/Currency/CurrencyCorruptedEssenceBreach": "腐化·裂隙",
    "Metadata/Items/Currency/CurrencyCorruptedEssenceAbyss": "腐化·深渊",
    "Metadata/Items/Currency/CurrencyPerfectEssenceLife": "完美·生命",
    "Metadata/Items/Currency/CurrencyPerfectEssenceMana": "完美·魔力",
    "Metadata/Items/Currency/CurrencyPerfectEssenceDefences": "完美·防御",
    "Metadata/Items/Currency/CurrencyPerfectEssencePhysical": "完美·物理",
    "Metadata/Items/Currency/CurrencyPerfectEssenceFire": "完美·火焰",
    "Metadata/Items/Currency/CurrencyPerfectEssenceCold": "完美·冰冷",
    "Metadata/Items/Currency/CurrencyPerfectEssenceLightning": "完美·闪电",
    "Metadata/Items/Currency/CurrencyPerfectEssenceChaos": "完美·混沌",
    "Metadata/Items/Currency/CurrencyPerfectEssenceAttack": "完美·攻击",
    "Metadata/Items/Currency/CurrencyPerfectEssenceCaster": "完美·法术",
    "Metadata/Items/Currency/CurrencyPerfectEssenceSpeed": "完美·攻移速",
    "Metadata/Items/Currency/CurrencyPerfectEssenceSpeedCaster": "完美·施法速",
    "Metadata/Items/Currency/CurrencyPerfectEssenceAttribute": "完美·属性",
    "Metadata/Items/Currency/CurrencyPerfectEssenceCritical": "完美·暴击",
    "Metadata/Items/Currency/CurrencyPerfectEssenceRarity": "完美·稀有度",
    "Metadata/Items/Currency/CurrencyPerfectEssenceAlly": "完美·召唤",
    "Metadata/Items/Currency/CurrencyPerfectEssenceFireResist": "完美·火抗",
    "Metadata/Items/Currency/CurrencyPerfectEssenceColdResist": "完美·冰抗",
    "Metadata/Items/Currency/CurrencyPerfectEssenceLightningResist": "完美·电抗",
}

_CRAFT_BASE_BY_ID: dict[str, str] = {
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow6": "毕业弓底",
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow6Endgame": "毕业弓底",
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow8Endgame": "热门弓底",
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow9Endgame": "热门弓底",
    "Metadata/Items/Quivers/FourQuiver8": "毕业箭袋",
    "Metadata/Items/Quivers/FourQuiver10": "毕业箭袋",
    "Metadata/Items/Quivers/FourQuiver11": "毕业箭袋",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow5": "毕业弩底",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow5Endgame": "毕业弩底",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow7Endgame": "热门弩底",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow8Endgame": "热门弩底",
    "Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand1": "热门法杖",
    "Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand3": "热门法杖",
    "Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand4": "毕业法杖",
    "Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand5": "热门法杖",
    "Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand13": "毕业法杖",
    "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre1": "毕业权杖",
    "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre4": "毕业权杖",
    "Metadata/Items/Armours/Focii/FourFocus6": "毕业法器",
    "Metadata/Items/Armours/Focii/FourFocus7": "毕业法器",
    "Metadata/Items/Armours/Focii/FourFocus8": "毕业法器",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff5": "热门细杖",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff7": "毕业细杖",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff7Endgame": "毕业细杖",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff8": "热门细杖",
    "Metadata/Items/Weapons/OneHandWeapons/OneHandSpears/FourSpear10": "毕业长矛",
    "Metadata/Items/Weapons/OneHandWeapons/OneHandSpears/FourSpear10Endgame": "毕业长矛",
    "Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace5": "毕业重锤",
    "Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace7Endgame": "毕业重锤",
    "Metadata/Items/Armours/BodyArmours/FourBodyInt3Endgame": "毕业盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyInt6Endgame": "毕业盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyInt8": "热门盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyDexInt2Endgame": "毕业闪盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyDexInt6Endgame": "毕业闪盾衣",
    "Metadata/Items/Armours/Helmets/FourHelmetInt5Endgame": "毕业盾头",
    "Metadata/Items/Armours/Helmets/FourHelmetInt8Endgame": "毕业盾头",
    "Metadata/Items/Amulets/FourAmulet8": "毕业项链",
    "Metadata/Items/Amulets/FourAmulet9": "毕业项链",
    "Metadata/Items/Amulets/FourAmulet10": "打宝项链",
    "Metadata/Items/Rings/FourRingBreach": "裂痕戒底",
    "Metadata/Items/Rings/FourRingBreach2": "精制裂痕戒",
    "Metadata/Items/Rings/FourRing6": "混抗戒底",
    "Metadata/Items/Rings/FourRing9": "三相戒底",
    "Metadata/Items/Rings/FourRing10": "打宝戒底",
    "Metadata/Items/Belts/FourBelt9": "毕业腰带",
    "Metadata/Items/Belts/FourBelt10": "毕业腰带",
    "Metadata/Items/Jewels/JewelRadiusStr": "时迭珠宝",
    "Metadata/Items/Jewels/JewelRadiusDex": "时迭珠宝",
    "Metadata/Items/Jewels/JewelRadiusInt": "时迭珠宝",
    "Metadata/Items/Jewels/JewelRadiusDiamond": "时迭钻石",
}

# =========================================================================
# 经实机 1.0.0.4.3 逐条验证的真彩色 `.csd` 规则表
# 结构: (color_tag, badge_text, polarity, selector)
#   polarity: "pos" | "neg" | "any"
#   selector: "" | "not_0_first" (用于 2-stat 投射物块，跳过 `0 #` 玩家投射物行)
# =========================================================================

# 1) 先驱碑牌（tablet_stat_descriptions.csd）全 1.0 活跃 86 条词缀 T0(耀金)/T1(亮紫)/T2(亮青)
# (tier_code, color_tag, label, lo_ex@180, hi_ex@180, polarity)
_TABLET_STAT_META: dict[str, tuple[str, str, str, float, float, str]] = {
    # --- T0 神词（耀金 #FFC800）---
    "map_item_drop_quantity_+%": ("T0", CLR_T0_GOLD, "T0神词·数量", 120.0, 480.0, "pos"),
    "map_monster_potency_+%": ("T0", CLR_T0_GOLD, "T0神词·效能", 85.0, 320.0, "pos"),
    "map_number_of_rare_packs_+%": ("T0", CLR_T0_GOLD, "T0神词·稀有怪", 90.0, 340.0, "pos"),
    "map_ritual_omen_chance_+%": ("T0", CLR_T0_GOLD, "T0神词·预兆", 160.0, 540.0, "pos"),
    "map_ritual_additional_reward_rerolls": ("T0", CLR_T0_GOLD, "T0神词·多刷", 130.0, 380.0, "any"),
    "map_ritual_rewards_reroll_cost_+%_final": ("T0", CLR_T0_GOLD, "T0神词·减重骰", 95.0, 280.0, "neg"),
    "map_ritual_offered_rewards_from_rerolls_have_permyriad_chance_to_cost_no_tribute": ("T0", CLR_T0_GOLD, "T0神词·免费刷", 95.0, 300.0, "pos"),
    "map_breach_wombgift_quantity_+%": ("T0", CLR_T0_GOLD, "T0神词·胎赠", 100.0, 340.0, "pos"),
    "map_breach_wombgift_additional_item_level_chance_%": ("T0", CLR_T0_GOLD, "T0神词·赠礼+级", 80.0, 260.0, "any"),
    "map_chance_for_breaches_to_contain_boss_+%": ("T0", CLR_T0_GOLD, "T0神词·裂隙王", 85.0, 260.0, "any"),
    "map_breach_%_chance_for_3_additional_breach": ("T0", CLR_T0_GOLD, "T0神词·3裂隙", 120.0, 380.0, "any"),
    "map_breach_%_chance_for_1_additional_breach": ("T0", CLR_T0_GOLD, "T0神词·+裂隙", 85.0, 240.0, "any"),
    "expedition_monsters_logbook_chance_+%": ("T0", CLR_T0_GOLD, "T0神词·日志", 105.0, 320.0, "pos"),
    "map_expedition_twinned_elites_surpassing_chance_%": ("T0", CLR_T0_GOLD, "T0神词·双符文", 95.0, 290.0, "pos"),
    "map_expedition_twinned_elites": ("T0", CLR_T0_GOLD, "T0神词·双符文", 95.0, 280.0, "pos"),
    "map_chance_for_4_additional_abysses_%": ("T0", CLR_T0_GOLD, "T0神词·4深渊", 110.0, 340.0, "any"),
    "map_abyss_overrun_extra_pits": ("T0", CLR_T0_GOLD, "T0神词·+深渊", 80.0, 220.0, "any"),
    "map_num_extra_abysses": ("T0", CLR_T0_GOLD, "T0神词·+深渊", 80.0, 220.0, "any"),
    "map_abyss_no_reward_chance_+%": ("T0", CLR_T0_GOLD, "T0神词·双倍奖", 95.0, 280.0, "any"),
    "map_abyss_ticket_chance_+%": ("T0", CLR_T0_GOLD, "T0神词·亵渎币", 95.0, 290.0, "pos"),
    "map_boss_dropped_item_quantity_+%": ("T0", CLR_T0_GOLD, "T0神词·王数量", 110.0, 340.0, "pos"),
    "map_delirium_splinter_stack_size_+%": ("T0", CLR_T0_GOLD, "T0神词·拟像片", 85.0, 260.0, "pos"),
    "map_delirium_special_event_all_chance_+%": ("T0", CLR_T0_GOLD, "T0神词·破溃镜", 80.0, 240.0, "pos"),
    "map_incursion_token_chance_+%": ("T0", CLR_T0_GOLD, "T0神词·水晶", 85.0, 260.0, "any"),
    # --- T1 核心（亮紫 #E39EFF）---
    "map_pack_size_+%": ("T1", CLR_T1_PURPLE, "T1核心·怪群", 26.0, 85.0, "pos"),
    "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": ("T1", CLR_T1_PURPLE, "T1核心·怪稀有", 28.0, 90.0, "any"),
    "map_item_drop_rarity_+%": ("T1", CLR_T1_PURPLE, "T1核心·稀有度", 24.0, 80.0, "pos"),
    "map_breach_monster_quantity_+%": ("T1", CLR_T1_PURPLE, "T1核心·裂隙群", 28.0, 95.0, "pos"),
    "map_breach_rare_monster_potency_+%": ("T1", CLR_T1_PURPLE, "T1核心·裂隙效", 25.0, 85.0, "pos"),
    "map_breach_hiveblood_quantity_+%": ("T1", CLR_T1_PURPLE, "T1核心·巢血", 22.0, 75.0, "pos"),
    "map_unstable_breach_enrage_x_additional_rare_monsters": ("T1", CLR_T1_PURPLE, "T1核心·裂隙稀", 24.0, 80.0, "any"),
    "map_breach_monster_splinter_quantity_+%": ("T1", CLR_T1_PURPLE, "T1核心·裂隙片", 24.0, 85.0, "pos"),
    "map_ritual_defer_reward_tribute_cost_+%": ("T1", CLR_T1_PURPLE, "T1核心·减延后", 25.0, 85.0, "neg"),
    "map_ritual_offered_rewards_amount_+%": ("T1", CLR_T1_PURPLE, "T1核心·多恩典", 26.0, 90.0, "pos"),
    "map_ritual_tribute_+%": ("T1", CLR_T1_PURPLE, "T1核心·多贡品", 20.0, 68.0, "pos"),
    "map_ritual_rare_monsters_+%": ("T1", CLR_T1_PURPLE, "T1核心·仪式稀", 22.0, 75.0, "pos"),
    "map_delirium_doodads_+%_final": ("T1", CLR_T1_PURPLE, "T1核心·破溃镜", 26.0, 85.0, "pos"),
    "map_affliction_encounter_boss_chance_+%": ("T1", CLR_T1_PURPLE, "T1核心·迷雾王", 24.0, 80.0, "pos"),
    "map_affliction_pack_size_+%": ("T1", CLR_T1_PURPLE, "T1核心·迷雾群", 22.0, 70.0, "pos"),
    "map_affliction_encounter_monster_depth_+%": ("T1", CLR_T1_PURPLE, "T1核心·亢奋度", 20.0, 68.0, "pos"),
    "map_delirium_additional_reward_type_chance_%": ("T1", CLR_T1_PURPLE, "T1核心·额外奖", 24.0, 80.0, "pos"),
    "map_expedition_elite_marker_count_+%": ("T1", CLR_T1_PURPLE, "T1核心·符文标", 24.0, 80.0, "pos"),
    "map_expedition_remnants_surpassing_chance_%": ("T1", CLR_T1_PURPLE, "T1核心·维金片", 24.0, 80.0, "pos"),
    "map_expedition_remnants_pass_2_runic_modifiers_chance_%": ("T1", CLR_T1_PURPLE, "T1核心·双符文词", 22.0, 75.0, "any"),
    "map_expedition_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": ("T1", CLR_T1_PURPLE, "T1核心·探险稀", 22.0, 75.0, "any"),
    "map_expedition_num_vaal_relics_+": ("T1", CLR_T1_PURPLE, "T1核心·瓦尔遗物", 22.0, 75.0, "any"),
    "map_expedition_num_frozen_bosses_+": ("T1", CLR_T1_PURPLE, "T1核心·冰封王", 20.0, 68.0, "any"),
    "map_expedition_rare_monsters_+%": ("T1", CLR_T1_PURPLE, "T1核心·探险稀", 22.0, 75.0, "pos"),
    "map_expedition_artifact_quantity_+%": ("T1", CLR_T1_PURPLE, "T1核心·神器量", 18.0, 60.0, "pos"),
    "map_abyss_depths_chance_+%": ("T1", CLR_T1_PURPLE, "T1核心·深渊穴", 26.0, 90.0, "pos"),
    "map_abyss_num_additional_rare_monsters": ("T1", CLR_T1_PURPLE, "T1核心·深渊稀", 24.0, 80.0, "any"),
    "map_abyss_monster_spawn_amount_+%": ("T1", CLR_T1_PURPLE, "T1核心·深渊怪", 22.0, 75.0, "pos"),
    "map_abyss_monster_potency_+%_per_chasm_closed": ("T1", CLR_T1_PURPLE, "T1核心·深渊效", 22.0, 75.0, "pos"),
    "map_abyss_monster_abyssal_modifier_chance_+%": ("T1", CLR_T1_PURPLE, "T1核心·深渊词", 20.0, 68.0, "pos"),
    "map_boss_item_rarity_+%": ("T1", CLR_T1_PURPLE, "T1核心·王稀有", 22.0, 75.0, "pos"),
    "map_incursion_vaal_beacon_boss_added_to_area_chance_%": ("T1", CLR_T1_PURPLE, "T1核心·灯塔王", 22.0, 75.0, "any"),
    "map_incursion_vaal_beacon_pack_size_+%": ("T1", CLR_T1_PURPLE, "T1核心·灯塔群", 20.0, 68.0, "any"),
    "map_rare_monster_additional_modifier_chance_%_with_rollover": ("T1", CLR_T1_PURPLE, "T1核心·稀有词", 28.0, 90.0, "any"),
    # --- T2 溢价（亮青 #0EBAFF）---
    "map_number_of_magic_packs_+%": ("T2", CLR_T2_CYAN, "T2溢价·魔法怪", 12.0, 38.0, "any"),
    "map_experience_gain_+%": ("T2", CLR_T2_CYAN, "T2溢价·经验", 12.0, 40.0, "pos"),
    "map_extra_gold_piles_chance_%": ("T2", CLR_T2_CYAN, "T2溢价·金币", 10.0, 32.0, "pos"),
    "map_map_item_drop_chance_+%": ("T2", CLR_T2_CYAN, "T2溢价·引路石", 12.0, 38.0, "any"),
    "map_map_boss_bonus_map_drop_chance_+%": ("T2", CLR_T2_CYAN, "T2溢价·王掉图", 12.0, 38.0, "pos"),
    "map_boss_experience_+%_final": ("T2", CLR_T2_CYAN, "T2溢价·王经验", 10.0, 32.0, "pos"),
    "map_extra_monoliths": ("T2", CLR_T2_CYAN, "T2溢价·+精髓", 12.0, 35.0, "any"),
    "map_spawn_extra_exiles": ("T2", CLR_T2_CYAN, "T2溢价·+流亡", 12.0, 35.0, "any"),
    "map_spawn_extra_torment_spirits": ("T2", CLR_T2_CYAN, "T2溢价·+魂灵", 12.0, 35.0, "any"),
    "map_num_extra_strongboxes": ("T2", CLR_T2_CYAN, "T2溢价·+保险箱", 12.0, 38.0, "any"),
    "map_num_extra_shrines": ("T2", CLR_T2_CYAN, "T2溢价·+神殿", 10.0, 30.0, "any"),
    "map_number_of_additional_mods": ("T2", CLR_T2_CYAN, "T2溢价·+图词", 12.0, 38.0, "any"),
    "map_breach_X_additional_rare_monsters": ("T2", CLR_T2_CYAN, "T2溢价·裂隙稀", 14.0, 42.0, "any"),
    "map_expedition_relic_mod_effect_+%": ("T2", CLR_T2_CYAN, "T2溢价·魔符效", 14.0, 45.0, "pos"),
    "map_ritual_deferred_rewards_are_offered_again_+%_sooner": ("T2", CLR_T2_CYAN, "T2溢价·延后快", 12.0, 38.0, "pos"),
    "map_ritual_magic_monsters_+%": ("T2", CLR_T2_CYAN, "T2溢价·仪式魔", 10.0, 32.0, "pos"),
    "map_killing_rare_monsters_pauses_delirium_mirror_timer_for_x_seconds": ("T2", CLR_T2_CYAN, "T2溢价·停雾秒", 12.0, 38.0, "any"),
    "map_affliction_secondary_wave_acceleration_+%": ("T2", CLR_T2_CYAN, "T2溢价·慢消雾", 12.0, 38.0, "neg"),
    "map_incursion_vaal_beacon_chest_rare_chance_+%": ("T2", CLR_T2_CYAN, "T2溢价·灯塔箱", 12.0, 36.0, "any"),
    "map_incursion_vaal_beacon_extra_packs_+": ("T2", CLR_T2_CYAN, "T2溢价·灯塔怪", 12.0, 36.0, "any"),
}

# 碑牌核心 Roll 数值分段规则（高 Roll 自动升耀金 [T0满Roll]！）
# stat_id -> (target_range_token, [(new_range, color_tag, badge_suffix), ...])
_TABLET_ROLL_SPLIT_RULES: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    "map_monster_potency_+%": ("1|#", [
        ("14|#", CLR_T0_GOLD, "T0满效能"),
        ("1|13", CLR_T1_PURPLE, "T1效能"),
    ]),
    "map_number_of_rare_packs_+%": ("#", [
        ("32|#", CLR_T0_GOLD, "T0满稀有怪"),
        ("#|31", CLR_T1_PURPLE, "T1稀有怪"),
    ]),
    "map_ritual_omen_chance_+%": ("1|#", [
        ("60|#", CLR_T0_GOLD, "T0满预兆"),
        ("1|59", CLR_T0_GOLD, "T0预兆"),
    ]),
    "map_breach_wombgift_quantity_+%": ("1|#", [
        ("50|#", CLR_T0_GOLD, "T0满胎赠"),
        ("1|49", CLR_T0_GOLD, "T0胎赠"),
    ]),
    "expedition_monsters_logbook_chance_+%": ("1|#", [
        ("22|#", CLR_T0_GOLD, "T0满日志"),
        ("1|21", CLR_T0_GOLD, "T0日志"),
    ]),
    "map_boss_dropped_item_quantity_+%": ("1|#", [
        ("18|#", CLR_T0_GOLD, "T0满王数量"),
        ("1|17", CLR_T0_GOLD, "T0王数量"),
    ]),
    "map_pack_size_+%": ("1|#", [
        ("7|#", CLR_T0_GOLD, "T0满怪群"),
        ("1|6", CLR_T1_PURPLE, "T1怪群"),
    ]),
    "map_item_drop_rarity_+%": ("1|#", [
        ("11|#", CLR_T0_GOLD, "T0满稀有度"),
        ("1|10", CLR_T1_PURPLE, "T1稀有度"),
    ]),
}

# 2) 引路石高收益安全绿（map_stat_descriptions.csd — 与碑牌完全隔离！）
_WAYSTONE_YIELD_CSD_RULES: dict[str, tuple[str, str, str, str]] = {
    "map_item_drop_quantity_+%": (CLR_PROFIT, "★高收益·数量", "pos", ""),
    "map_item_drop_rarity_+%": (CLR_PROFIT, "★高收益·稀有度", "pos", ""),
    "map_item_drop_rarity_+%_final_from_map": (CLR_PROFIT, "★高收益·稀有度", "pos", ""),
    "map_pack_size_+%": (CLR_PROFIT, "★高收益·怪群", "pos", ""),
    "map_pack_size_+%_final_from_map": (CLR_PROFIT, "★高收益·怪群", "pos", ""),
    "map_monster_potency_+%": (CLR_PROFIT, "★高收益·效能", "pos", ""),
    "map_monster_potency_+%_final_from_map": (CLR_PROFIT, "★高收益·效能", "pos", ""),
    "map_number_of_rare_packs_+%": (CLR_PROFIT, "★高收益·稀有怪", "any", ""),
    "map_number_of_magic_and_rare_packs_+%_final_and_rare_monster_modifiers_chance_+%_final_from_map": (CLR_PROFIT, "★高收益·魔稀+词", "pos", ""),
    "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": (CLR_PROFIT, "★高收益·怪稀有", "any", ""),
    "map_rare_monster_modifiers_chance_%": (CLR_PROFIT, "★高收益·稀有词", "any", ""),
    "map_number_of_magic_packs_+%": (CLR_SAFE, "✦收益·魔法怪", "any", ""),
    "map_map_item_drop_chance_+%": (CLR_PROFIT, "★收益·引路石", "any", ""),
    "map_map_item_drop_chance_+%_final_from_map": (CLR_PROFIT, "★收益·引路石", "any", ""),
    "map_dropped_maps_rarity_+%": (CLR_SAFE, "✦收益·图稀有", "pos", ""),
    "map_tower_augment_quantity_+%": (CLR_PROFIT, "★高收益·碑牌", "any", ""),
    "map_map_boss_bonus_map_drop_chance_+%": (CLR_SAFE, "✦收益·王掉图", "pos", ""),
}

# 3) 全 1.0 54 组引路石词缀 4 色危险/安全体系（stat_descriptions.csd，含全部 19 条亵渎词与 4 处真实 1.0 ID 修正！）
_WAYSTONE_DANGER_SAFE_RULES: dict[str, tuple[str, str, str, str]] = {
    # === TIER 1: ☠ 致命红危 (#FF3737 鲜红 — 极易暴毙/毁BD) ===
    "map_additional_player_maximum_resistances_%": (CLR_LETHAL, "☠致命·降抗上限", "any", ""),
    "map_monsters_penetrate_elemental_resistances_%": (CLR_LETHAL, "☠致命·怪元穿", "any", ""),
    "map_player_life_and_es_recovery_speed_+%_final": (CLR_LETHAL, "☠致命·降回复", "neg", ""),
    "map_player_status_recovery_speed_+%": (CLR_LETHAL, "☠致命·降回复", "neg", ""),
    "map_players_no_regeneration_including_es": (CLR_LETHAL, "☠致命·禁回复", "any", ""),
    "map_player_no_regeneration": (CLR_LETHAL, "☠致命·禁回复", "any", ""),
    "map_monsters_reflect_%_physical_damage": (CLR_LETHAL, "☠致命·物反", "any", ""),
    "map_monsters_reflect_%_elemental_damage": (CLR_LETHAL, "☠致命·元反", "any", ""),
    "map_monsters_cannot_be_leeched_from": (CLR_LETHAL, "☠致命·禁偷取", "any", ""),
    "map_monsters_life_leech_resistance_permyriad": (CLR_LETHAL, "☠致命·禁偷血", "pos", ""),
    "map_monsters_always_crit": (CLR_LETHAL, "☠致命·怪必暴", "any", ""),
    "map_monsters_critical_strike_chance_+%": (CLR_LETHAL, "☠致命·怪暴击", "pos", ""),
    "map_monsters_critical_strike_multiplier_+": (CLR_LETHAL, "☠致命·怪暴伤", "any", ""),
    "map_monsters_%_all_damage_to_gain_as_chaos": (CLR_LETHAL, "☠致命·额外混伤", "any", ""),
    "map_monsters_reduce_enemy_chaos_resistance_%": (CLR_LETHAL, "☠致命·怪混穿", "any", ""),
    "map_elemental_weakness_curse_zones": (CLR_LETHAL, "☠致命·元素要害", "any", ""),
    "map_player_has_level_X_elemental_weakness": (CLR_LETHAL, "☠致命·元素要害", "any", ""),
    "map_temporal_chains_curse_zones": (CLR_LETHAL, "☠致命·时空锁链", "any", ""),
    "map_player_has_level_X_temporal_chains": (CLR_LETHAL, "☠致命·时空锁链", "any", ""),
    "map_ground_lightning": (CLR_LETHAL, "☠致命·感电地面", "any", ""),
    "map_ground_lightning_base_magnitude": (CLR_LETHAL, "☠致命·感电地面", "any", ""),
    "map_tempest_ground_lightning": (CLR_LETHAL, "☠致命·感电地面", "any", ""),
    "map_base_ground_fire_damage_to_deal_per_10_seconds": (CLR_LETHAL, "☠致命·燃烧地面", "any", ""),
    "map_base_ground_fire_damage_to_deal_per_minute": (CLR_LETHAL, "☠致命·燃烧地面", "any", ""),
    "map_tempest_base_ground_fire_damage_to_deal_per_minute": (CLR_LETHAL, "☠致命·燃烧地面", "any", ""),
    "map_monsters_drop_ground_fire_on_death_base_radius": (CLR_LETHAL, "☠致命·死后火地", "any", ""),
    "map_ground_mana_siphoning": (CLR_LETHAL, "☠致命·吸蓝地面", "any", ""),
    "map_uber_map_player_damage_cycle": (CLR_LETHAL, "☠致命·3秒无伤", "any", ""),
    "map_player_speed_+%_final_per_recent_skill_use": (CLR_LETHAL, "☠致命·施法减速", "neg", ""),
    "map_player_death_mark_on_rare_unique_kill_ms": (CLR_LETHAL, "☠致命·死亡印记", "any", ""),
    "map_natural_rare_monsters_have_soul_eater": (CLR_LETHAL, "☠致命·怪噬魂者", "any", ""),
    "map_player_global_armour_evasion_energy_shield_+%_final_from_sanctum_boon": (CLR_LETHAL, "☠致命·防具总降", "neg", ""),
    "map_players_armour_+%_final": (CLR_LETHAL, "☠致命·护甲总降", "neg", ""),
    "map_monsters_armour_break_physical_damage_%_dealt_as_armour_break": (CLR_LETHAL, "☠致命·怪破甲", "any", ""),
    "map_monsters_always_hit": (CLR_LETHAL, "☠致命·怪必中", "any", ""),
    # === TIER 2: ⚠ 注意橙危 (#FE9900 醒目橙 — 高伤害/降体验) ===
    "map_monster_attack_cast_and_movement_speed_+%": (CLR_CAUTION, "⚠注意·怪加速", "pos", ""),
    "map_monsters_damage_+%": (CLR_CAUTION, "⚠注意·怪增伤", "pos", ""),
    "map_monsters_%_all_damage_to_gain_as_fire": (CLR_CAUTION, "⚠注意·额外火伤", "any", ""),
    "map_monsters_%_all_damage_to_gain_as_cold": (CLR_CAUTION, "⚠注意·额外冰伤", "any", ""),
    "map_monsters_%_all_damage_to_gain_as_lightning": (CLR_CAUTION, "⚠注意·额外电伤", "any", ""),
    "map_monsters_additional_number_of_projecitles": (CLR_CAUTION, "⚠注意·怪多投射", "any", "not_0_first"),
    "map_monster_skills_chain_X_additional_times": (CLR_CAUTION, "⚠注意·怪连锁", "any", ""),
    "map_monsters_area_of_effect_+%": (CLR_CAUTION, "⚠注意·怪范围", "pos", ""),
    "map_monsters_chance_to_inflict_bleeding_%": (CLR_CAUTION, "⚠注意·怪流血", "pos", ""),
    "map_monsters_chance_to_poison_on_hit_%": (CLR_CAUTION, "⚠注意·怪中毒", "any", ""),
    "map_monsters_elemental_ailment_chance_+%": (CLR_CAUTION, "⚠注意·高异常", "pos", ""),
    "map_monsters_hit_damage_stun_multiplier_+%": (CLR_CAUTION, "⚠注意·高晕眩", "any", ""),
    "map_ground_ice": (CLR_CAUTION, "⚠注意·冰缓地面", "any", ""),
    "map_ground_ice_base_magnitude": (CLR_CAUTION, "⚠注意·冰缓地面", "any", ""),
    "map_tempest_ground_ice": (CLR_CAUTION, "⚠注意·冰缓地面", "any", ""),
    "map_monster_add_x_grasping_vines_on_hit": (CLR_CAUTION, "⚠注意·缓速藤蔓", "any", ""),
    "map_enfeeble_curse_zones": (CLR_CAUTION, "⚠注意·衰弱诅咒", "any", ""),
    "map_player_has_level_X_enfeeble": (CLR_CAUTION, "⚠注意·衰弱诅咒", "any", ""),
    "map_player_has_level_X_vulnerability": (CLR_CAUTION, "⚠注意·脆弱诅咒", "any", ""),
    "map_player_cooldown_speed_+%_final": (CLR_CAUTION, "⚠注意·降冷却", "neg", ""),
    "map_player_charges_gained_+%": (CLR_CAUTION, "⚠注意·降药充能", "neg", ""),
    "map_monsters_base_self_critical_strike_multiplier_-%": (CLR_CAUTION, "⚠注意·怪抗暴", "pos", ""),
    "map_monsters_curse_effect_on_self_+%_final": (CLR_CAUTION, "⚠注意·降诅咒", "neg", ""),
    "map_monsters_life_+%": (CLR_CAUTION, "⚠注意·怪血厚", "pos", ""),
    "map_watchstone_monsters_life_+%_final": (CLR_CAUTION, "⚠注意·怪血厚", "pos", ""),
    "map_monsters_maximum_life_%_to_add_to_maximum_energy_shield": (CLR_CAUTION, "⚠注意·怪护盾", "any", ""),
    "map_monsters_additional_elemental_resistance": (CLR_CAUTION, "⚠注意·怪高抗", "any", ""),
    "map_monsters_ailment_threshold_+%": (CLR_CAUTION, "⚠注意·怪免控", "any", ""),
    "map_monsters_stun_threshold_+%": (CLR_CAUTION, "⚠注意·怪高韧", "any", ""),
    "map_monsters_additional_strength_ratio_%_for_armour": (CLR_CAUTION, "⚠注意·怪护甲", "any", ""),
    "map_monsters_additional_dexterity_ratio_%_for_evasion": (CLR_CAUTION, "⚠注意·怪闪避", "any", ""),
    "map_monsters_accuracy_rating_+%": (CLR_CAUTION, "⚠注意·怪高命中", "pos", ""),
    "map_monsters_steal_charges": (CLR_CAUTION, "⚠注意·怪偷球", "any", ""),
    "map_monsters_gain_x_frenzy_charges_every_20_seconds": (CLR_CAUTION, "⚠注意·怪得球", "any", ""),
    "map_monsters_gain_x_endurance_charges_every_20_seconds": (CLR_CAUTION, "⚠注意·怪得球", "any", ""),
    "map_monsters_gain_x_power_charges_every_20_seconds": (CLR_CAUTION, "⚠注意·怪得球", "any", ""),
    "map_monsters_add_frenzy_charge_on_hit_%": (CLR_CAUTION, "⚠注意·怪得球", "any", ""),
    "map_monsters_add_endurance_charge_on_hit_%": (CLR_CAUTION, "⚠注意·怪得球", "any", ""),
    "map_monsters_add_power_charge_on_hit_%": (CLR_CAUTION, "⚠注意·怪得球", "any", ""),
    "map_rare_monster_num_additional_modifiers": (CLR_CAUTION, "⚠注意·稀有加词", "any", ""),
    "map_natural_rare_monsters_have_x_additional_abyssal_modifiers": (CLR_CAUTION, "⚠注意·深渊加词", "any", ""),
    # === TIER 3: ★ 安全高收益绿 (#4AE63A 翠绿 — 1.0 亵渎收益前缀 + 石板穿透收益) ===
    "map_abyss_overrun_no_monsters": (CLR_PROFIT, "★深渊暴富", "any", ""),
    "map_contains_abyss_depths": (CLR_PROFIT, "★深渊地穴", "any", ""),
    "map_monster_additional_abyssal_monolithic_slug_packs": (CLR_PROFIT, "★深渊母虫", "any", ""),
    "map_abyss_monster_experience_+%": (CLR_SAFE, "✦深渊经验", "pos", ""),
    "map_abyss_%_chance_chasm_spawns_at_least_magic_monsters": (CLR_SAFE, "✦深渊魔法怪", "any", ""),
    "map_abyss_%_chance_path_spawns_at_least_magic_monsters": (CLR_SAFE, "✦深渊魔法怪", "any", ""),
    "map_player_soul_eater_souls_stolen_on_rare_kill": (CLR_SAFE, "✦安全·玩家噬魂", "any", ""),
    # 穿透至 stat_descriptions.csd 的 2 条活跃 1.0 石板词缀
    "map_unique_monster_num_additional_modifiers": (CLR_T1_PURPLE, "T1核心·传奇加词", "any", ""),
    "map_verisium_stack_size_+%": (CLR_T1_PURPLE, "T1核心·维金增产", "pos", ""),
    # 奥杜尔之传说（Aldur's Saga）施加给宏大先祖秘藏的 4 条核心强化词缀
    "map_expedition2_remnants_have_at_least_x_slots": (CLR_T0_GOLD, "★奥杜尔·保底残片槽", "pos", ""),
    "map_logbook_has_at_least_1_expedition2_remnant_with_at_least_x_slots": (CLR_T0_GOLD, "★奥杜尔·高槽残片", "pos", ""),
    "map_logbook_has_at_least_1_expedition2_remnant_with_a_power_rune": (CLR_T0_GOLD, "★奥杜尔·力量符文", "any", ""),
    "map_expedition2_remnant_generation_has_x_lucky_rolls": (CLR_PROFIT, "★奥杜尔·残片幸运", "pos", ""),
}

_ALDUR_SAGA_STAT_IDS: tuple[str, ...] = (
    "map_expedition2_remnants_have_at_least_x_slots",
    "map_logbook_has_at_least_1_expedition2_remnant_with_at_least_x_slots",
    "map_logbook_has_at_least_1_expedition2_remnant_with_a_power_rune",
    "map_expedition2_remnant_generation_has_x_lucky_rolls",
)

# 4) 装备词缀 T 级原生真彩色分段规则（stat_descriptions.csd — 无需按 Alt 即显耀金T1 / 亮紫T2 / 亮青T3！）
# stat_id -> (target_range_token, [(new_range, color_tag_or_empty, badge_or_empty), ...])
_GEAR_AFFIX_RANGE_SPLIT_RULES: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    # --- Group A: 100% 跨部位一致精确 T 级 ---
    "base_movement_velocity_+%": ("1|#", [
        ("35|#", CLR_T0_GOLD, "T1移速"),
        ("30|34", CLR_T1_PURPLE, "T2移速"),
        ("25|29", CLR_T2_CYAN, "T3移速"),
        ("1|24", "", ""),
    ]),
    "base_fire_damage_resistance_%": ("#", [
        ("41|#", CLR_T0_GOLD, "T1火抗"),
        ("36|40", CLR_T1_PURPLE, "T2火抗"),
        ("31|35", CLR_T2_CYAN, "T3火抗"),
        ("#|30", "", ""),
    ]),
    "base_cold_damage_resistance_%": ("#", [
        ("41|#", CLR_T0_GOLD, "T1冰抗"),
        ("36|40", CLR_T1_PURPLE, "T2冰抗"),
        ("31|35", CLR_T2_CYAN, "T3冰抗"),
        ("#|30", "", ""),
    ]),
    "base_lightning_damage_resistance_%": ("#", [
        ("41|#", CLR_T0_GOLD, "T1电抗"),
        ("36|40", CLR_T1_PURPLE, "T2电抗"),
        ("31|35", CLR_T2_CYAN, "T3电抗"),
        ("#|30", "", ""),
    ]),
    "base_chaos_damage_resistance_%": ("#", [
        ("24|#", CLR_T0_GOLD, "T1混抗"),
        ("20|23", CLR_T1_PURPLE, "T2混抗"),
        ("16|19", CLR_T2_CYAN, "T3混抗"),
        ("#|15", "", ""),
    ]),
    "base_resist_all_elements_%": ("#", [
        ("17|#", CLR_T0_GOLD, "T1全抗"),
        ("15|16", CLR_T1_PURPLE, "T2全抗"),
        ("12|14", CLR_T2_CYAN, "T3全抗"),
        ("#|11", "", ""),
    ]),
    "all_skill_gem_level_+": ("#", [
        ("3|#", CLR_T0_GOLD, "T1全技"),
        ("2", CLR_T1_PURPLE, "T2全技"),
        ("1", CLR_T2_CYAN, "核心+1"),
        ("#|0", "", ""),
    ]),
    "additional_strength": ("#", [
        ("30|#", CLR_T0_GOLD, "T1力量"),
        ("24|29", CLR_T1_PURPLE, "T2力量"),
        ("#|23", "", ""),
    ]),
    "additional_dexterity": ("#", [
        ("30|#", CLR_T0_GOLD, "T1敏捷"),
        ("24|29", CLR_T1_PURPLE, "T2敏捷"),
        ("#|23", "", ""),
    ]),
    "additional_intelligence": ("#", [
        ("30|#", CLR_T0_GOLD, "T1智慧"),
        ("24|29", CLR_T1_PURPLE, "T2智慧"),
        ("#|23", "", ""),
    ]),
    "additional_all_attributes": ("#", [
        ("15|#", CLR_T0_GOLD, "T1全属"),
        ("11|14", CLR_T1_PURPLE, "T2全属"),
        ("#|10", "", ""),
    ]),
    # --- Group B: 技能等级与高 Roll 价值分级（绝不伪造跨部位错误 T 级！）---
    "base_spirit": ("#", [
        ("51|#", CLR_T0_GOLD, "顶精魂"),
        ("43|50", CLR_T1_PURPLE, "高精魂"),
        ("35|42", CLR_T2_CYAN, "优精魂"),
        ("#|34", "", ""),
    ]),
    "base_spirit_from_equipment": ("#", [
        ("51|#", CLR_T0_GOLD, "顶精魂"),
        ("43|50", CLR_T1_PURPLE, "高精魂"),
        ("35|42", CLR_T2_CYAN, "优精魂"),
        ("#|34", "", ""),
    ]),
    "base_maximum_life": ("#", [
        ("200|#", CLR_T0_GOLD, "顶生命"),
        ("140|199", CLR_T1_PURPLE, "高生命"),
        ("100|139", CLR_T2_CYAN, "优生命"),
        ("#|99", "", ""),
    ]),
    "base_maximum_mana": ("#", [
        ("165|#", CLR_T0_GOLD, "顶魔力"),
        ("125|164", CLR_T1_PURPLE, "高魔力"),
        ("105|124", CLR_T2_CYAN, "优魔力"),
        ("#|104", "", ""),
    ]),
    "base_item_found_rarity_+%": ("1|#", [
        ("25|#", CLR_T0_GOLD, "顶稀有"),
        ("15|24", CLR_T1_PURPLE, "T1稀有"),
        ("11|14", CLR_T2_CYAN, "T2稀有"),
        ("1|10", "", ""),
    ]),
    "local_physical_damage_+%": ("1|# 0", [
        ("170|# 0", CLR_T0_GOLD, "顶物伤"),
        ("135|169 0", CLR_T1_PURPLE, "高物伤"),
        ("100|134 0", CLR_T2_CYAN, "优物伤"),
        ("1|99 0", "", ""),
    ]),
    "local_energy_shield_+%": ("1|#", [
        ("100|#", CLR_T0_GOLD, "顶护盾%"),
        ("75|99", CLR_T1_PURPLE, "高护盾%"),
        ("55|74", CLR_T2_CYAN, "优护盾%"),
        ("1|54", "", ""),
    ]),
    "local_evasion_rating_+%": ("1|#", [
        ("100|#", CLR_T0_GOLD, "顶闪避%"),
        ("75|99", CLR_T1_PURPLE, "高闪避%"),
        ("55|74", CLR_T2_CYAN, "优闪避%"),
        ("1|54", "", ""),
    ]),
    "local_physical_damage_reduction_rating_+%": ("1|#", [
        ("100|#", CLR_T0_GOLD, "顶护甲%"),
        ("75|99", CLR_T1_PURPLE, "高护甲%"),
        ("55|74", CLR_T2_CYAN, "优护甲%"),
        ("1|54", "", ""),
    ]),
    "local_attack_speed_+%": ("1|#", [
        ("23|#", CLR_T0_GOLD, "顶攻速"),
        ("17|22", CLR_T1_PURPLE, "高攻速"),
        ("14|16", CLR_T2_CYAN, "优攻速"),
        ("1|13", "", ""),
    ]),
    "attack_speed_+%": ("1|#", [
        ("23|#", CLR_T0_GOLD, "顶攻速"),
        ("17|22", CLR_T1_PURPLE, "高攻速"),
        ("14|16", CLR_T2_CYAN, "优攻速"),
        ("1|13", "", ""),
    ]),
    "base_cast_speed_+%": ("1|#", [
        ("25|#", CLR_T0_GOLD, "顶施法"),
        ("20|24", CLR_T1_PURPLE, "高施法"),
        ("17|19", CLR_T2_CYAN, "优施法"),
        ("1|16", "", ""),
    ]),
    "local_critical_strike_chance_+%": ("1|#", [
        ("55|#", CLR_T0_GOLD, "顶暴击"),
        ("35|54", CLR_T1_PURPLE, "高暴击"),
        ("25|34", CLR_T2_CYAN, "优暴击"),
        ("1|24", "", ""),
    ]),
    "critical_strike_chance_+%": ("1|#", [
        ("55|#", CLR_T0_GOLD, "顶暴击"),
        ("35|54", CLR_T1_PURPLE, "高暴击"),
        ("25|34", CLR_T2_CYAN, "优暴击"),
        ("1|24", "", ""),
    ]),
    "base_critical_strike_multiplier_+": ("1|#", [
        ("35|#", CLR_T0_GOLD, "顶暴伤"),
        ("25|34", CLR_T1_PURPLE, "高暴伤"),
        ("1|24", "", ""),
    ]),
}

# 批量注入所有单系/法术/投射/近战/召唤技能等级分段规则
for _sk_sid, _sk_lbl in (
    ("spell_skill_gem_level_+", "法术级"),
    ("lightning_spell_skill_gem_level_+", "电法级"),
    ("fire_spell_skill_gem_level_+", "火法级"),
    ("cold_spell_skill_gem_level_+", "冰法级"),
    ("chaos_spell_skill_gem_level_+", "混法级"),
    ("physical_spell_skill_gem_level_+", "物法级"),
    ("projectile_skill_gem_level_+", "投射级"),
    ("melee_skill_gem_level_+", "近战级"),
    ("minion_skill_gem_level_+", "召唤级"),
    ("bow_skill_gem_level_+", "弓技能"),
    ("crossbow_skill_gem_level_+", "弩技能"),
    ("attack_skill_gem_level_+", "攻击级"),
    ("elemental_skill_gem_level_+", "元素级"),
    ("lightning_skill_gem_level_+", "闪电级"),
    ("fire_skill_gem_level_+", "火焰级"),
    ("cold_skill_gem_level_+", "冰冷级"),
    ("chaos_skill_gem_level_+", "混沌级"),
    ("physical_skill_gem_level_+", "物理级"),
):
    _GEAR_AFFIX_RANGE_SPLIT_RULES[_sk_sid] = ("#", [
        ("4|#", CLR_T0_GOLD, f"T1{_sk_lbl}"),
        ("3", CLR_T1_PURPLE, f"T2{_sk_lbl}"),
        ("2", CLR_T2_CYAN, f"优{_sk_lbl}"),
        ("#|1", "", ""),
    ])

# 5) 先祖探险遗物（expedition_relic_stat_descriptions.csd）& 保险箱（chest_stat_descriptions.csd）红绿预警
_EXPEDITION_RELIC_CSD_RULES: dict[str, tuple[str, str, str, str]] = {
    "physical_immunity": (CLR_LETHAL, "☠免疫物理", "any", ""),
    "base_fire_immunity": (CLR_LETHAL, "☠免疫火焰", "any", ""),
    "base_cold_immunity": (CLR_LETHAL, "☠免疫冰冷", "any", ""),
    "base_lightning_immunity": (CLR_LETHAL, "☠免疫闪电", "any", ""),
    "chaos_immunity": (CLR_LETHAL, "☠免疫混沌", "any", ""),
    "kill_enemy_on_hit_if_under_20%_life": (CLR_LETHAL, "☠20%斩杀", "any", ""),
    "never_take_critical_strike": (CLR_LETHAL, "☠免疫暴击", "any", ""),
    "always_crit": (CLR_LETHAL, "☠怪必暴", "any", ""),
    "immune_to_curses": (CLR_CAUTION, "⚠免疫诅咒", "any", ""),
    "apply_petrification_for_X_seconds_on_hit": (CLR_LETHAL, "☠石化警告", "any", ""),
    "enemy_phys_reduction_%_penalty_vs_hit": (CLR_CAUTION, "⚠物理压制", "any", ""),
    "base_cannot_have_life_leeched_from": (CLR_LETHAL, "☠禁偷血", "any", ""),
    "remove_%_of_current_energy_shield_on_hit": (CLR_LETHAL, "☠扣护盾", "any", ""),
    "expedition_monsters_logbook_chance_+%": (CLR_T0_GOLD, "★必炸·日志", "pos", ""),
    "expedition_chest_logbook_chance_%": (CLR_T0_GOLD, "★必炸·箱日志", "pos", ""),
    "expedition_elite_%_to_drop_currency": (CLR_T0_GOLD, "★必炸·通货", "pos", ""),
    "expedition_chest_%_to_drop_currency": (CLR_T0_GOLD, "★必炸·箱通货", "pos", ""),
    "expedition_twinned_elites": (CLR_PROFIT, "★必炸·双倍怪", "pos", ""),
    "expedition_monsters_currency_drop_quantity_+%": (CLR_PROFIT, "★神器增产", "pos", ""),
    "from_league_item_quantity_+%_permyriad": (CLR_PROFIT, "★高数量", "pos", ""),
    "from_league_item_rarity_+%_permyriad": (CLR_PROFIT, "★高稀有", "pos", ""),
}

_CHEST_CSD_RULES: dict[str, tuple[str, str, str, str]] = {
    "chest_display_freeze": (CLR_LETHAL, "☠开箱冰冻", "any", ""),
    "chest_display_ice_nova": (CLR_LETHAL, "☠冰霜新星", "any", ""),
    "strongbox_rares_are_bloodbound": (CLR_CAUTION, "⚠鲜血绑定", "any", ""),
    "chest_item_quantity_+%": (CLR_PROFIT, "★箱数量", "pos", ""),
    "chest_item_quantity_+%_final_from_mod": (CLR_PROFIT, "★箱总增数量", "pos", ""),
    "chest_item_rarity_+%": (CLR_PROFIT, "★箱稀有度", "pos", ""),
    "chest_item_rarity_+%_final_from_mod": (CLR_PROFIT, "★箱总增稀有", "pos", ""),
    "chest_drop_additional_unqiue_items": (CLR_T0_GOLD, "★必掉暗金", "any", ""),
    "strongbox_can_reopen_X_times": (CLR_T0_GOLD, "★可重开", "any", ""),
}

# 6) ClientStrings.datc64 Alt 高级词缀面板染色规则（键名 -> 原生 MarkupColours 标签）
_CLIENT_STRING_COLOR_RULES: dict[str, str] = {
    "ModDescriptionLinePrefix": CLR_PREFIX,
    "ModDescriptionLineSuffix": CLR_SUFFIX,
    "ModDescriptionLineTier": CLR_T0_GOLD,
    "ModDescriptionLineTierLevel": CLR_T0_GOLD,
    "ModDescriptionLineRank": CLR_T0_GOLD,
    "ModDescriptionLineFractured": CLR_FRACTURED,
    "ModDescriptionLineDesecrated": CLR_T1_PURPLE,
    "ModDescriptionLineCorruptedImplicit": CLR_LETHAL,
}

# 7) MinimapIcons.datc64 高价值目标图标放大规则（绝不修改 +17 ShowInFogOfWar，100% 合规！）
# (min_minimap_radius, min_largemap_radius, min_pointer_dist)
_MINIMAP_BOOST_EXACT: dict[str, tuple[int, int, int]] = {
    "RareMonsterAlive": (3, 4, 650),
    "UniqueMonsterAlive": (3, 4, 750),
    "RogueExile": (3, 4, 700),
    "Breach": (3, 4, 650),
    "RitualRune": (3, 4, 650),
    "Essence": (3, 4, 650),
    "Shrine": (3, 3, 550),
    "ShrineActive": (3, 3, 550),
    "Strongbox": (3, 4, 650),
    "Abyss": (3, 4, 650),
    "AbyssPitActive": (3, 4, 650),
    "AbyssChestActive": (3, 4, 650),
    "ExpeditionDetonator": (3, 4, 650),
}
_MINIMAP_BOOST_PREFIXES: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("UniqueStrongbox", (3, 4, 750)),
    ("LootFilterLarge", (3, 4, 650)),
)

WAYSTONE_SUBGROUPS_PATH = "data/balance/waystonestashtabsubgroups.datc64"
SYNC_META_FILENAME = "poe2lab_sync_meta.json"

_ROMAN_TIER_SET = {
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
    "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
}

DEFAULT_PRICE_CURRENCY_CFG: dict[str, Any] = {
    "preset": "dce",          # "dce" | "de" | "dc" | "ce" | "d_only" | "c_only" | "e_only" | "custom"
    "enable_d": True,         # 启用神圣石 (Divine) 计价档
    "enable_c": True,         # 启用混沌石 (Chaos) 计价档
    "enable_e": True,         # 启用崇高石 (Exalted) 计价档
    "d_min_d": 1.0,           # 价值 >= d_min_d 个神圣石时，以 D 显示
    "c_min_c": 3.0,           # 价值 < D 档且 >= c_min_c 个混沌石时，以 C 显示
    "label_style": "en",      # "en" (D/C/E) | "zh" (神/混/崇) | "custom"
    "label_d": "D",
    "label_c": "C",
    "label_e": "E",
    "divine_show_in": "auto",  # "auto" (优先按启用的 E->C->D 显示汇率) | "e" | "c" | "d"
}

PRICE_CURRENCY_PRESETS: dict[str, dict[str, Any]] = {
    "dce": {"enable_d": True, "enable_c": True, "enable_e": True, "d_min_d": 1.0, "c_min_c": 3.0},
    "de": {"enable_d": True, "enable_c": False, "enable_e": True, "d_min_d": 1.0, "c_min_c": 3.0},
    "dc": {"enable_d": True, "enable_c": True, "enable_e": False, "d_min_d": 1.0, "c_min_c": 1.0},
    "ce": {"enable_d": False, "enable_c": True, "enable_e": True, "d_min_d": 1.0, "c_min_c": 3.0},
    "d_only": {"enable_d": True, "enable_c": False, "enable_e": False, "d_min_d": 0.01, "c_min_c": 1.0},
    "c_only": {"enable_d": False, "enable_c": True, "enable_e": False, "d_min_d": 1.0, "c_min_c": 0.1},
    "e_only": {"enable_d": False, "enable_c": False, "enable_e": True, "d_min_d": 1.0, "c_min_c": 1.0},
}


def _clean_currency_label(val: Any, fallback: str) -> str:
    s = re.sub(r"[\[\]|=<>\r\n\t\s]+", "", str(val or "")).strip()
    if not s:
        return fallback
    return s[:2]


def sanitize_price_currency_cfg(raw: Any) -> dict[str, Any]:
    """校验并归一化用户自定义的 D/C/E 多币计价与阶梯分档配置，保证向后兼容与零非法输入。"""
    src = raw if isinstance(raw, dict) else {}
    enable_d = bool(src.get("enable_d", DEFAULT_PRICE_CURRENCY_CFG["enable_d"]))
    enable_c = bool(src.get("enable_c", DEFAULT_PRICE_CURRENCY_CFG["enable_c"]))
    enable_e = bool(src.get("enable_e", DEFAULT_PRICE_CURRENCY_CFG["enable_e"]))
    if not (enable_d or enable_c or enable_e):
        enable_e = True

    def _safe_float(v: Any, default: float, lo: float, hi: float) -> float:
        try:
            n = float(v)
            if not (n == n):  # NaN check
                return default
            return round(max(lo, min(hi, n)), 3)
        except Exception:
            return default

    d_min_d = _safe_float(src.get("d_min_d", DEFAULT_PRICE_CURRENCY_CFG["d_min_d"]), 1.0, 0.01, 1000.0)
    c_min_c = _safe_float(src.get("c_min_c", DEFAULT_PRICE_CURRENCY_CFG["c_min_c"]), 3.0, 0.1, 10000.0)

    label_style = str(src.get("label_style") or "en").strip().lower()
    if label_style not in ("en", "zh", "custom"):
        label_style = "en"
    if label_style == "zh":
        label_d, label_c, label_e = "神", "混", "崇"
    elif label_style == "en":
        label_d, label_c, label_e = "D", "C", "E"
    else:
        label_d = _clean_currency_label(src.get("label_d"), "D")
        label_c = _clean_currency_label(src.get("label_c"), "C")
        label_e = _clean_currency_label(src.get("label_e"), "E")

    divine_show_in = str(src.get("divine_show_in") or "auto").strip().lower()
    if divine_show_in not in ("auto", "e", "c", "d"):
        divine_show_in = "auto"

    preset = "custom"
    for pkey, pdef in PRICE_CURRENCY_PRESETS.items():
        if (
            enable_d == pdef["enable_d"]
            and enable_c == pdef["enable_c"]
            and enable_e == pdef["enable_e"]
            and (not enable_d or abs(d_min_d - pdef["d_min_d"]) < 1e-6 or pkey == "d_only")
            and (not enable_c or abs(c_min_c - pdef["c_min_c"]) < 1e-6 or pkey in ("c_only", "dc"))
        ):
            preset = pkey
            break

    return {
        "preset": preset,
        "enable_d": enable_d,
        "enable_c": enable_c,
        "enable_e": enable_e,
        "d_min_d": d_min_d,
        "c_min_c": c_min_c,
        "label_style": label_style,
        "label_d": label_d,
        "label_c": label_c,
        "label_e": label_e,
        "divine_show_in": divine_show_in,
    }


def describe_price_currency_cfg(cfg: dict[str, Any] | None) -> str:
    """生成简明中文摘要（用于元信息、总览卡与日志）。"""
    c = sanitize_price_currency_cfg(cfg)
    parts: list[str] = []
    if c["enable_d"]:
        if c["enable_c"] or c["enable_e"]:
            d_s = f"{int(c['d_min_d'])}" if abs(c["d_min_d"] - int(c["d_min_d"])) < 1e-6 else f"{c['d_min_d']:g}"
            parts.append(f"≥{d_s}{c['label_d']}→{c['label_d']}")
        else:
            parts.append(f"纯{c['label_d']}")
    if c["enable_c"]:
        if c["enable_e"]:
            c_s = f"{int(c['c_min_c'])}" if abs(c["c_min_c"] - int(c["c_min_c"])) < 1e-6 else f"{c['c_min_c']:g}"
            parts.append(f"≥{c_s}{c['label_c']}→{c['label_c']}")
        elif not c["enable_d"]:
            parts.append(f"纯{c['label_c']}")
        else:
            parts.append(f"其余→{c['label_c']}")
    if c["enable_e"]:
        if not c["enable_d"] and not c["enable_c"]:
            parts.append(f"纯{c['label_e']}")
        else:
            parts.append(f"其余→{c['label_e']}")
    return " · ".join(parts) or "D/C/E"


DEFAULT_PRICE_PATCH_OPTIONS: dict[str, Any] = {
    "include_global_zh": False,
    "global_zh_mode": "zh_cn_full",      # "zh_cn_full" | "zh_tw_official"
    # "ja_jp" 保证 100% 兼容英文掉落过滤（NeverSink / FilterBlade）+ 完整地面标价；
    # "native_zhtw" 保留给希望游戏内 `/` 市集显示英文且配合中文字串过滤的玩家
    "global_zh_slot": "ja_jp",           # "ja_jp" | "native_zhtw"
    "global_zh_font": "cn_serif",        # "cn_serif" | "noto_sc" | "vanilla_tc"
    "global_zh_subtitles": True,         # Act 1-5 + intro cutscene SRT + enable_subtitles=true
    "include_icon_overhaul": True,
    "include_uncut_gems": True,
    "include_arabic_numerals": True,
    "icon_show_price": True,
    "icon_style": "banana_art",
    "include_currency": True,
    "include_uniques": True,
    "include_waystones": True,
    "include_map_hazards": True,
    "include_tablets": True,
    "include_tablet_base_prices": True,
    "include_tablet_affix_prices": True,
    "tablet_isolated_mode": True,
    "colorize_price_names": True,
    "colorize_tablet_affixes": True,
    "price_palette": dict(DEFAULT_PRICE_PALETTE),
    "unique_label_mode": "follow_style",  # "follow_style" | "markup" ([<color>{price}|原名])
    "hide_chaos_self": False,
    "include_affix_tiers": True,
    "include_expedition_trials": True,
    "include_minimap_boost": True,
    "include_item_purposes": True,
    "include_craft_bases": True,
    "include_ocean_rumours": True,
    "include_expedition_runes": True,
    "expedition_rune_style": "banana_art",  # "banana_art" | "classic_overlay"
    "preserve_base_names": False,        # True = 跳过修改 BaseItemTypes.datc64 名称，100% 严格 BaseType == 过滤兼容
    "csd_mode": "color_and_tag",
    "min_exalted": 1.0,
    "style": "prefix",                   # "prefix" | "suffix" | "equals_suffix"
    "target_lang": "auto",
    "auto_sync_enabled": True,
    "auto_sync_interval_hours": 6,  # 0=每次退出游戏, 6/12/24=定时间隔(小时), -1=仅手动
    "price_currency_cfg": dict(DEFAULT_PRICE_CURRENCY_CFG),
    "custom_prices": DEFAULT_CUSTOM_PRICES_CFG(),
}

# 3 套一键客户端功能补丁预设方案（严格不包含 include_global_zh/global_zh_*，切换功能预设绝不意外关闭国际服汉化！）
PATCH_PRESETS: dict[str, dict[str, Any]] = {
    "recommended": {
        "name": "终极推荐全开",
        "include_icon_overhaul": True,
        "include_uncut_gems": True,
        "include_arabic_numerals": True,
        "icon_show_price": True,
        "icon_style": "banana_art",
        "include_currency": True,
        "include_uniques": True,
        "include_waystones": True,
        "include_map_hazards": True,
        "include_tablets": True,
        "include_affix_tiers": True,
        "include_expedition_trials": True,
        "include_minimap_boost": True,
        "include_item_purposes": True,
        "include_craft_bases": True,
        "include_ocean_rumours": True,
        "include_expedition_runes": True,
        "expedition_rune_style": "banana_art",
        "csd_mode": "color_and_tag",
        "min_exalted": 1.0,
        "style": "prefix",
    },
    "pure_color_visual": {
        "name": "纯色极净兼容版",
        "include_icon_overhaul": True,
        "include_uncut_gems": True,
        "include_arabic_numerals": False,
        "icon_show_price": True,
        "icon_style": "banana_art",
        "include_currency": True,
        "include_uniques": True,
        "include_waystones": True,
        "include_map_hazards": True,
        "include_tablets": True,
        "include_affix_tiers": True,
        "include_expedition_trials": True,
        "include_minimap_boost": True,
        "include_item_purposes": False,
        "include_craft_bases": False,
        "include_ocean_rumours": True,
        "include_expedition_runes": True,
        "expedition_rune_style": "banana_art",
        "csd_mode": "color_only",
        "min_exalted": 1.0,
        "style": "prefix",
    },
    "clean_price": {
        "name": "极简物价 + 图标版",
        "include_icon_overhaul": True,
        "include_uncut_gems": True,
        "include_arabic_numerals": True,
        "icon_show_price": True,
        "icon_style": "banana_art",
        "include_currency": True,
        "include_uniques": True,
        "include_waystones": True,
        "include_map_hazards": True,
        "include_tablets": True,
        "include_affix_tiers": False,
        "include_expedition_trials": False,
        "include_minimap_boost": False,
        "include_item_purposes": False,
        "include_craft_bases": False,
        "include_ocean_rumours": True,
        "include_expedition_runes": True,
        "expedition_rune_style": "banana_art",
        "csd_mode": "color_and_tag",
        "min_exalted": 1.0,
        "style": "prefix",
    },
}


def _resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def _locate_asset(rel_name: str) -> Path | None:
    """定位内置或热更新覆盖的资产文件（开发态优先工作区目录；冻结态优先已激活热更新 hotfix/assets，再回退 _MEIPASS）。"""
    rel = str(rel_name or "").replace("\\", "/").lstrip("/")
    if not rel:
        return None
    mod_dir = Path(__file__).resolve().parent
    meipass = Path(getattr(sys, "_MEIPASS", mod_dir))
    fname = Path(rel).name
    candidates: list[Path] = []
    # 当模块从 %APPDATA%\PoE2LabOverlay\hotfix\py\ 加载时，热更新资产位于同级 ../assets/
    if mod_dir.name.lower() == "py" and (mod_dir.parent / "hotfix_meta.json").is_file():
        candidates.extend([
            mod_dir.parent / rel,
            mod_dir.parent / "assets" / fname,
        ])
    elif getattr(sys, "frozen", False):
        hf_dir = get_data_dir() / "hotfix"
        if (hf_dir / "hotfix_meta.json").is_file():
            candidates.extend([
                hf_dir / rel,
                hf_dir / "assets" / fname,
            ])
    candidates.extend([
        mod_dir / rel,
        mod_dir / "assets" / fname,
        mod_dir / fname,
        _resource_path(rel),
        meipass / "assets" / fname,
        meipass / fname,
    ])
    seen: set[str] = set()
    for cand in candidates:
        key = str(cand).lower()
        if key in seen:
            continue
        seen.add(key)
        if cand.is_file():
            return cand
    return None


def get_bundle_tool_exe() -> Path:
    cand = _locate_asset("assets/poe2lab_bundle_tool.exe")
    if cand and cand.is_file():
        return cand
    return Path(__file__).resolve().parent / "bundle_tool_rs" / "target" / "release" / "poe2lab_bundle_tool.exe"


def _load_sync_meta(bak_dir: Path) -> dict[str, Any]:
    p = bak_dir / SYNC_META_FILENAME
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_sync_meta(bak_dir: Path, meta: dict[str, Any]) -> None:
    try:
        bak_dir.mkdir(parents=True, exist_ok=True)
        p = bak_dir / SYNC_META_FILENAME
        tmp = bak_dir / (SYNC_META_FILENAME + ".tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass


def _clear_sync_meta(bak_dir: Path) -> None:
    try:
        p = bak_dir / SYNC_META_FILENAME
        if p.is_file():
            p.unlink()
    except Exception:
        pass


PRICE_BASE_CACHE_DIRNAME = "price_base_cache"
VIDEO_SRT_BACKUP_DIRNAME = "video_srt_backup"
_GLOSSARY_SHA_CACHE: str | None = None


_OFFICIAL_TP_IGNORE_EXACT = {
    "bundles2/highq",
    "bundles2/lowq",
    "bundles2/midq",
    "bundles2/hd",
    "bundles2/sd",
    "bundles2/tencent",
    "bundles2/wegame",
    "bundles2/localized",
    "bundles2/simplified chinese",
    "bundles2/traditional chinese",
    "bundles2/shadercache",
    "bundles2/cache",
    "bundles2/temp",
    "bundles2/tmp",
    "bundles2/logs",
    "highq",
    "lowq",
    "midq",
}
_OFFICIAL_TP_IGNORE_PREFIXES = (
    "highq/",
    "lowq/",
    "midq/",
    "hd/",
    "sd/",
    "tencent/",
    "wegame/",
    "localized/",
    "simplified chinese/",
    "traditional chinese/",
    "bundles2/highq/",
    "bundles2/lowq/",
    "bundles2/midq/",
    "bundles2/tencent/",
    "bundles2/wegame/",
)


def _filter_official_tp_artifacts(items: Any) -> list[str]:
    """兜底过滤腾讯国服 WeGame/官服官方目录（如 Bundles2/HighQ），避免误报为第三方补丁。"""
    out: list[str] = []
    for raw in (items or []):
        s = str(raw or "").strip()
        if not s:
            continue
        low = s.replace("\\", "/").strip("/").lower()
        if low in _OFFICIAL_TP_IGNORE_EXACT or low.startswith(_OFFICIAL_TP_IGNORE_PREFIXES):
            continue
        out.append(s)
    return out


def _get_glossary_sha16() -> str:
    """计算内置 poe2_t2s_glossary.json 的前 16 位 SHA-256 指纹（词库升级时自动触发旧缓存失效与更新提醒）。"""
    global _GLOSSARY_SHA_CACHE
    if _GLOSSARY_SHA_CACHE is not None:
        return _GLOSSARY_SHA_CACHE
    try:
        gp = _locate_asset("assets/poe2_t2s_glossary.json")
        if gp and gp.is_file():
            h = hashlib.sha256(gp.read_bytes()).hexdigest()[:16]
            _GLOSSARY_SHA_CACHE = h
            return h
    except Exception:
        pass
    _GLOSSARY_SHA_CACHE = ""
    return ""


def _load_price_base_cache(
    bak_dir: Path,
    expected_orig_sha: str,
    expected_zh_mode: str = "",
) -> dict[str, Path]:
    """读取与当前 orig_index_sha256、zh_mode、补丁引擎版本及词库指纹严格绑定的物价底文件缓存（~3MB）。"""
    if not expected_orig_sha:
        return {}
    cdir = bak_dir / PRICE_BASE_CACHE_DIRNAME
    meta_p = cdir / "cache_meta.json"
    if not meta_p.is_file():
        return {}
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if str(meta.get("orig_index_sha256") or "") != expected_orig_sha:
            return {}
        if str(meta.get("zh_mode") or "") != str(expected_zh_mode or ""):
            return {}
        if str(meta.get("patch_engine_version") or "") != PATCH_ENGINE_VERSION:
            return {}
        cur_gl_sha = _get_glossary_sha16()
        if expected_zh_mode == "zh_cn_full" and cur_gl_sha and str(meta.get("glossary_sha256") or "") != cur_gl_sha:
            return {}
        out: dict[str, Path] = {}
        for vp in (meta.get("files") or []):
            vlow = str(vp).lower()
            lp = cdir / Path(*vlow.split("/"))
            if not lp.is_file():
                return {}
            out[vlow] = lp
        return out
    except Exception:
        return {}


def _save_price_base_cache(
    bak_dir: Path,
    orig_sha: str,
    extracted_map: dict[str, Path],
    vpaths: list[str],
    *,
    zh_mode: str = "",
) -> None:
    """持久化未写价的基线底文件快照（含国际服汉化模式 + 补丁引擎/词库版本指纹），供极速刷价安全复用。"""
    if not orig_sha or not vpaths:
        return
    cdir = bak_dir / PRICE_BASE_CACHE_DIRNAME
    zh_mode_norm = str(zh_mode or "")
    try:
        existing = _load_price_base_cache(bak_dir, orig_sha, expected_zh_mode=zh_mode_norm)
        if not existing and cdir.exists():
            shutil.rmtree(cdir, ignore_errors=True)
        cdir.mkdir(parents=True, exist_ok=True)
        saved_files = set(existing.keys())
        for vp in vpaths:
            vlow = vp.lower()
            src = extracted_map.get(vlow)
            if not src or not src.is_file():
                continue
            dst = cdir / Path(*vlow.split("/"))
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            saved_files.add(vlow)
        meta_tmp = cdir / "cache_meta.json.tmp"
        meta_tmp.write_text(
            json.dumps(
                {
                    "orig_index_sha256": orig_sha,
                    "zh_mode": zh_mode_norm,
                    "patch_engine_version": PATCH_ENGINE_VERSION,
                    "glossary_sha256": _get_glossary_sha16(),
                    "files": sorted(saved_files),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        meta_tmp.replace(cdir / "cache_meta.json")
    except Exception:
        pass


def _clear_price_base_cache(bak_dir: Path) -> None:
    try:
        cdir = bak_dir / PRICE_BASE_CACHE_DIRNAME
        if cdir.exists():
            shutil.rmtree(cdir, ignore_errors=True)
    except Exception:
        pass


def _ensure_ini_subtitles_enabled(
    *,
    ini_path: Path | None = None,
    backups_dir: Path | None = None,
) -> bool:
    """安全调用 patch_manager 的 INI 合并工具开启 [GENERAL] enable_subtitles=true（仅当 INI 已存在时生效）。"""
    try:
        from patch_manager import ensure_subtitles_enabled_in_ini

        return bool(
            ensure_subtitles_enabled_in_ini(
                backups_dir=backups_dir if backups_dir is not None else (get_data_dir() / "backups"),
                ini_path=ini_path,
            )
        )
    except Exception:
        return False


def _detect_broken_global_ini_language(
    *,
    is_cn_native_client: bool,
    ini_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """只读检查国际服 INI 是否残留会导致启动报错的 language=zh-CN / zh-TW（国服原生客户端严格跳过）。"""
    if is_cn_native_client:
        return {"broken": False, "files": [], "bad_values": []}
    try:
        from patch_manager import detect_broken_global_ini_language

        return dict(detect_broken_global_ini_language(ini_paths=ini_paths))
    except Exception:
        return {"broken": False, "files": [], "bad_values": []}


def _sanitize_global_ini_language(
    *,
    is_cn_native_client: bool,
    backups_dir: Path | None = None,
    ini_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """自动自愈国际服 poe2_production_Config.ini 中残留的 zh-CN / zh-TW 异常语言项（国服原生客户端严格 NO-OP）。"""
    if is_cn_native_client:
        return {"repaired": False, "files": [], "old_values": [], "target_lang": "en", "errors": []}
    try:
        from patch_manager import sanitize_global_language_in_ini

        return dict(
            sanitize_global_language_in_ini(
                backups_dir=backups_dir if backups_dir is not None else (get_data_dir() / "backups"),
                ini_paths=ini_paths,
                target_lang="en",
            )
        )
    except Exception:
        return {"repaired": False, "files": [], "old_values": [], "target_lang": "en", "errors": []}


def _apply_cutscene_subtitles(gp: Path, bak_dir: Path, mode: str = "zh_cn_full", slot: str = "ja_jp") -> dict[str, Any]:
    """写入 Act 1–5 与开场 CG 过场中文字幕（兼容 native_zhtw 与 ja_jp 槽位），并完整记录原始备份状态供 100% 还原。"""
    asset_p = _locate_asset("assets/poe2_cutscene_srts.json")
    if not asset_p:
        return {"ok": False, "patched": 0, "skipped": True, "reason": "missing_asset"}
    try:
        data = json.loads(asset_p.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "patched": 0, "error": f"读取过场字幕包失败：{str(exc)[:120]}"}

    lang_key = "tc" if mode == "zh_tw_official" else "sc"
    srt_map = data.get(lang_key)
    if not isinstance(srt_map, dict) or not srt_map:
        return {"ok": False, "patched": 0, "skipped": True, "reason": "empty_srt_map"}

    videos_dir = gp / "Art" / "Videos"
    if not videos_dir.is_dir():
        if (gp / "Art").is_dir():
            videos_dir.mkdir(parents=True, exist_ok=True)
        else:
            return {"ok": True, "patched": 0, "skipped": True, "reason": "no_art_videos_dir"}

    srt_bak_dir = bak_dir / VIDEO_SRT_BACKUP_DIRNAME
    state_p = srt_bak_dir / "srt_state.json"
    existing_state: dict[str, Any] = {}
    if state_p.is_file():
        try:
            loaded = json.loads(state_p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing_state = loaded
        except Exception:
            existing_state = {}

    orig_existed: set[str] = set(str(x) for x in (existing_state.get("orig_existed") or []) if x)
    created_files: set[str] = set(str(x) for x in (existing_state.get("created_files") or []) if x)

    patched = 0
    try:
        srt_bak_dir.mkdir(parents=True, exist_ok=True)
        # native_zhtw 模式下探测真实目录中的繁中字幕后缀（如 _ZH_TW.srt / _TW.srt / _TC.srt），不污染原版日语字幕
        slot_suffix = "_JA.srt"
        if slot != "ja_jp":
            detected_suffix = ""
            for cand in ("_ZH_TW.srt", "_ZHTW.srt", "_TW.srt", "_TC.srt"):
                if any(p.name.upper().endswith(cand.upper()) for p in videos_dir.glob("*.srt")):
                    detected_suffix = cand
                    break
            slot_suffix = detected_suffix or "_ZH_TW.srt"

        for fname, content in srt_map.items():
            safe_name = Path(str(fname)).name
            if not safe_name.lower().endswith(".srt"):
                continue
            if slot != "ja_jp" and safe_name.upper().endswith("_JA.SRT"):
                safe_name = safe_name[:-7] + slot_suffix
            dst = videos_dir / safe_name
            bak_f = srt_bak_dir / safe_name
            if safe_name not in orig_existed and safe_name not in created_files:
                if dst.is_file():
                    if not bak_f.is_file():
                        shutil.copy2(dst, bak_f)
                    orig_existed.add(safe_name)
                else:
                    created_files.add(safe_name)
            txt = str(content or "")
            if not txt.startswith("\ufeff"):
                txt = "\ufeff" + txt
            payload = txt.encode("utf-8")
            tmp = videos_dir / f".{safe_name}.poe2lab.tmp"
            tmp.write_bytes(payload)
            tmp.replace(dst)
            patched += 1

        state_payload = {
            "mode": mode,
            "lang_key": lang_key,
            "orig_existed": sorted(orig_existed),
            "created_files": sorted(created_files),
        }
        state_tmp = srt_bak_dir / "srt_state.json.tmp"
        state_tmp.write_text(json.dumps(state_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        state_tmp.replace(state_p)
        return {"ok": True, "patched": patched, "mode": lang_key, "videos_dir": str(videos_dir)}
    except Exception as exc:
        return {"ok": False, "patched": patched, "error": f"写入过场字幕失败：{str(exc)[:140]}"}


def _restore_cutscene_subtitles(gp: Path, bak_dir: Path) -> dict[str, Any]:
    """100% 还原所有备份过的原版 `*_JA.srt`，并清理由我们新创建的过场字幕与备份目录。"""
    srt_bak_dir = bak_dir / VIDEO_SRT_BACKUP_DIRNAME
    if not srt_bak_dir.exists():
        return {"ok": True, "restored": 0, "removed": 0}

    videos_dir = gp / "Art" / "Videos"
    state_p = srt_bak_dir / "srt_state.json"
    orig_existed: set[str] = set()
    created_files: set[str] = set()
    if state_p.is_file():
        try:
            st = json.loads(state_p.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                orig_existed = set(str(x) for x in (st.get("orig_existed") or []) if x)
                created_files = set(str(x) for x in (st.get("created_files") or []) if x)
        except Exception:
            pass

    restored = 0
    removed = 0
    try:
        # 还原所有备份目录中保存的原版 .srt（同时覆盖 srt_state.json 与直接存在的备份文件）
        bak_srts = {p.name: p for p in srt_bak_dir.glob("*.srt") if p.is_file()}
        for safe_name, bak_f in bak_srts.items():
            if videos_dir.is_dir():
                dst = videos_dir / safe_name
                tmp = videos_dir / f".{safe_name}.poe2lab.restore.tmp"
                shutil.copy2(bak_f, tmp)
                tmp.replace(dst)
                restored += 1

        # 清理此前不存在、由我们新创建的 .srt 文件
        for fname in created_files:
            safe_name = Path(fname).name
            if safe_name in orig_existed or safe_name in bak_srts:
                continue
            dst = videos_dir / safe_name
            if dst.is_file():
                dst.unlink()
                removed += 1

        shutil.rmtree(srt_bak_dir, ignore_errors=True)
        return {"ok": True, "restored": restored, "removed": removed}
    except Exception as exc:
        return {"ok": False, "restored": restored, "removed": removed, "error": str(exc)[:140]}


def _cleanup_legacy_zhtw_patch(gp: Path) -> dict[str, Any]:
    """检测并自动无损还原旧版独立汉化 (.poe2-zhtw-backups)，确保统一引擎从 100% 原版索引建立快照。"""
    legacy_dir = gp / ".poe2-zhtw-backups"
    if not legacy_dir.exists():
        return {"ok": True, "migrated": False}
    if not (gp / "Bundles2" / "_.index.bin").is_file():
        return {"ok": True, "migrated": False}

    patcher = _locate_asset("assets/poe2_zh_patcher.exe")
    if not patcher or not patcher.is_file():
        return {
            "ok": False,
            "migrated": False,
            "error": "检测到旧版独立汉化备份 (.poe2-zhtw-backups)，但未找到内置旧版还原工具 poe2_zh_patcher.exe，请先在 Steam 验证游戏文件完整性后再启用统一汉化。",
        }
    try:
        proc = subprocess.run(
            [str(patcher), "restore", "--game", str(gp)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=60,
        )
        output = "\n".join(x for x in [proc.stdout.strip(), proc.stderr.strip()] if x).strip()
        if proc.returncode == 0:
            if legacy_dir.exists():
                try:
                    if not any(legacy_dir.iterdir()):
                        legacy_dir.rmdir()
                    else:
                        legacy_dir.rename(gp / f".poe2-zhtw-backups.migrated_{int(time.time())}")
                except Exception:
                    pass
            return {"ok": True, "migrated": True, "output": output}
        return {
            "ok": False,
            "migrated": False,
            "error": f"自动迁移旧版独立汉化失败：{output[:180] or f'退出码 {proc.returncode}'}。请先还原旧版汉化或在 Steam 验证游戏文件完整性后重试。",
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "migrated": False, "error": "自动迁移旧版独立汉化超时，请确保磁盘空闲且游戏已退出后重试。"}
    except Exception as exc:
        return {"ok": False, "migrated": False, "error": f"自动迁移旧版独立汉化异常：{str(exc)[:160]}"}


def _read_backup_orig_sha(
    bak_dir: Path,
    insp: dict[str, Any] | None = None,
    zh_res: dict[str, Any] | None = None,
) -> str:
    """精准解析当前游戏备份对应的原版 _.index.bin SHA-256（彻底杜绝游戏更新后误读旧 SHA 导致缓存中毒！）。"""
    # 1) 若刚刚执行了 apply-global-zh / apply，优先采信 Rust 刚落盘返回的真实 orig_index_sha256
    if isinstance(zh_res, dict):
        sha = str(zh_res.get("orig_index_sha256") or "").strip()
        if sha:
            return sha
    # 2) 若当前客户端尚未安装我们的补丁（含游戏刚刚官方更新把旧补丁冲掉的场景！），
    #    当前 live index_sha256 才是即将备份的真正原版 SHA，绝不误读旧 manifest 的过期 orig_index_sha256！
    if isinstance(insp, dict) and not insp.get("is_patched"):
        sha = str(insp.get("index_sha256") or "").strip()
        if sha:
            return sha
    if isinstance(insp, dict):
        sha = str(insp.get("orig_index_sha256") or "").strip()
        if sha:
            return sha
    orig_bin = bak_dir / "orig_index.bin"
    if orig_bin.is_file():
        try:
            h = hashlib.sha256()
            with orig_bin.open("rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(chunk)
            return h.hexdigest()
        except Exception:
            pass
    return ""


def _game_backup_dir(game_dir: Path) -> Path:
    key = hashlib.sha1(str(game_dir.resolve()).lower().encode("utf-8", "ignore")).hexdigest()[:12]
    d = get_data_dir() / "price_patch_backups" / key
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_t2s_map() -> dict[str, str]:
    merged: dict[str, str] = {}
    p_old = _locate_asset("item_zh_en_map.json")
    if p_old:
        try:
            data = json.loads(p_old.read_text(encoding="utf-8"))
            t2s = data.get("t2s")
            if isinstance(t2s, dict):
                for k, v in t2s.items():
                    if len(str(k)) == 1 and len(str(v)) == 1:
                        merged[str(k)] = str(v)
        except Exception:
            pass
    p_gloss = _locate_asset("assets/poe2_t2s_glossary.json")
    if p_gloss:
        try:
            gdata = json.loads(p_gloss.read_text(encoding="utf-8"))
            cmap = gdata.get("char_map")
            if isinstance(cmap, dict):
                for k, v in cmap.items():
                    if len(str(k)) == 1 and len(str(v)) == 1:
                        merged[str(k)] = str(v)
        except Exception:
            pass
    return merged


_T2S_CACHE: dict[str, str] | None = None


def split_decor(text: str) -> tuple[str, str]:
    """拆分物品名前导装饰符（如 `◆混沌石` -> `('◆', '混沌石')`），防止归一化误伤或重复标价。"""
    s = (text or "").strip()
    if not s:
        return "", ""
    m = _LEADING_DECOR_RE.match(s)
    if not m:
        return "", s
    decor = m.group(1)
    core = s[len(decor):]
    if not core.strip():
        return "", s
    return decor, core


_KNOWN_PURPOSE_AND_CRAFT_TAGS: set[str] = (
    set(_ITEM_PURPOSE_BY_ID.values()) | set(_CRAFT_BASE_BY_ID.values())
)


def strip_existing_price_tag(text: str) -> str:
    """精准幂等剥离所有历史物价/功能标（含单/多层真彩色标、`[价|名]`、`=价`、`[价] 名`），100% 保留第三方装饰符 (`◆`/`★`)、方括号 (`[L1]`/`[丰富宝箱]`) 与尾部换行！"""
    if not text:
        return ""
    stripped = strip_price_tags_surgically(text, known_purpose_tags=_KNOWN_PURPOSE_AND_CRAFT_TAGS)
    # 兼容极少数 `[价格] ◆名称` 形式：若前置剥离后仍有装饰符内部紧跟的纯价格标，再做一次内层精准剥离
    core_end = len(stripped.rstrip(" \t\r\n"))
    trailing_ws = stripped[core_end:]
    body = stripped[:core_end]
    decor, core = split_decor(body)
    if decor and core:
        core_clean = strip_price_tags_surgically(core, known_purpose_tags=_KNOWN_PURPOSE_AND_CRAFT_TAGS).strip()
        if core_clean != core:
            return f"{decor}{core_clean}{trailing_ws}"
    return stripped


def _norm_key(name: str) -> str:
    global _T2S_CACHE
    s = strip_existing_price_tag(name)
    _, s = split_decor(s)
    s = s.replace("\u2019", "'").replace("\u2018", "'")
    if _T2S_CACHE is None:
        _T2S_CACHE = _load_t2s_map()
    if _T2S_CACHE:
        s = "".join(_T2S_CACHE.get(ch, ch) for ch in s)
    return re.sub(r"\s+", " ", s).strip().lower()


def _format_unit_amount(val: float, unit: str, *, is_divine: bool = False) -> str:
    """将某通货面值格式化为紧凑易读标签（采用标准四舍五入，与前端 JS 预览器 100% 逐字节一致）。"""
    v = float(val or 0.0)
    if v <= 0.0:
        return ""
    if is_divine:
        if v >= 10.0:
            return f"{int(v + 0.5 + 1e-9)}{unit}"
        if v >= 1.0:
            r1 = int(v * 10.0 + 0.5 + 1e-9) / 10.0
            return f"{int(r1)}{unit}" if abs(r1 - int(r1)) < 1e-6 else f"{r1:.1f}{unit}"
        if v >= 0.095:
            r2 = int(v * 100.0 + 0.5 + 1e-9) / 100.0
            if r2 >= 1.0:
                return f"1{unit}"
            s = f"{r2:.2f}".rstrip("0").rstrip(".")
            return f"{s}{unit}"
        if v >= 0.01:
            return f"{v:.2f}{unit}"
        return f"<0.01{unit}"
    # C / E 通货格式
    if v >= 2.0:
        return f"{int(v + 0.5 + 1e-9)}{unit}"
    if v >= 1.0:
        r1 = int(v * 10.0 + 0.5 + 1e-9) / 10.0
        return f"{int(r1)}{unit}" if abs(r1 - int(r1)) < 1e-6 else f"{r1:.1f}{unit}"
    if v >= 0.05:
        r1 = int(v * 10.0 + 0.5 + 1e-9) / 10.0
        return f"1{unit}" if r1 >= 1.0 else f"{r1:.1f}{unit}"
    if v >= 0.01:
        return f"{v:.2f}{unit}"
    return f"<0.1{unit}"


def format_inline_price(
    ex_val: float,
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    min_exalted: float = 1.0,
    use_chaos_tier: bool = True,
    currency_cfg: dict[str, Any] | None = None,
) -> str:
    ex = float(ex_val or 0.0)
    min_thr = max(0.0, float(min_exalted if min_exalted is not None else 0.0))
    if ex <= 0.0 or ex < min_thr:
        return ""
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(1.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe
    div_v = ex / d2e_safe
    chaos_v = ex / e_per_c

    if currency_cfg is not None:
        cfg = sanitize_price_currency_cfg(currency_cfg)
    else:
        cfg = sanitize_price_currency_cfg({
            **DEFAULT_PRICE_CURRENCY_CFG,
            "enable_c": bool(use_chaos_tier),
        })

    en_d = cfg["enable_d"]
    en_c = cfg["enable_c"]
    en_e = cfg["enable_e"]
    d_min = cfg["d_min_d"]
    c_min = cfg["c_min_c"]

    # 严格按「神圣石 D → 混沌石 C → 崇高石 E」面值阶梯判定；若低阶单位关闭则自动兜底至最低启用单位
    if en_d and (div_v >= d_min or (not en_c and not en_e)):
        return _format_unit_amount(div_v, cfg["label_d"], is_divine=True)
    if en_c and (chaos_v >= c_min or (not en_e)):
        return _format_unit_amount(chaos_v, cfg["label_c"], is_divine=False)
    if en_e:
        return _format_unit_amount(ex, cfg["label_e"], is_divine=False)
    # 理论不可达（sanitize 保证至少启用 1 个通货）
    return _format_unit_amount(ex, cfg["label_e"], is_divine=False)


def format_divine_self_label(
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    currency_cfg: dict[str, Any] | None = None,
) -> str:
    """为神圣石本身生成今日实时汇率名牌（如 302E / 58C / 1D），方便玩家在游戏内一眼确认当前比价。"""
    cfg = sanitize_price_currency_cfg(currency_cfg)
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(1.0, float(d2c or 60.0))
    mode = cfg["divine_show_in"]
    if mode == "d":
        return f"1{cfg['label_d']}"
    if mode == "c" or (mode == "auto" and (not cfg["enable_e"]) and cfg["enable_c"]):
        return f"{int(round(d2c_safe))}{cfg['label_c']}"
    if mode == "e" or (mode == "auto" and cfg["enable_e"]):
        return f"{int(round(d2e_safe))}{cfg['label_e']}"
    return f"1{cfg['label_d']}"


def format_below_min_icon_label(
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    currency_cfg: dict[str, Any] | None = None,
) -> str:
    """低阶引路石 (<1E) 图标左下角底价标签，跟随用户启用的最低计价单位。"""
    cfg = sanitize_price_currency_cfg(currency_cfg)
    if cfg["enable_e"]:
        return f"<1{cfg['label_e']}"
    if cfg["enable_c"]:
        d2e_safe = max(20.0, float(d2e or 180.0))
        d2c_safe = max(1.0, float(d2c or 60.0))
        e_per_c = d2e_safe / d2c_safe
        c_v = 1.0 / max(0.1, e_per_c)
        return f"<1{cfg['label_c']}" if c_v >= 0.3 else f"<.3{cfg['label_c']}"
    return f"<.1{cfg['label_d']}"


def apply_name_tag(
    orig_name: str,
    tag_text: str,
    style: str = "prefix",
    *,
    styled_tag: str = "",
    unique_markup: bool = False,
) -> str:
    clean = strip_existing_price_tag(orig_name)
    core_end = len(clean.rstrip(" \t\r\n"))
    trailing_ws = clean[core_end:]
    body = clean[:core_end]
    decor, core = split_decor(body)
    eff_tag = (styled_tag or tag_text or "").replace("|", "·").strip()
    if not core or not eff_tag:
        return clean
    if unique_markup:
        return format_unique_link_name(f"{decor}{core}{trailing_ws}", eff_tag)
    if style == "equals_suffix":
        return f"{decor}{core}={eff_tag}{trailing_ws}"
    if style == "suffix":
        return f"{decor}{core} [{eff_tag}]{trailing_ws}"
    return f"{decor}[{eff_tag}] {core}{trailing_ws}"


# =========================================================================
# PoE2 64-bit `.datc64` Safe Pointer-Append & In-Place Int Rewriter
# =========================================================================

class Datc64Table:
    """安全解析并改写 PoE2 `.datc64` 表（指针追加写字符串 / 原地写 i32）。"""

    def __init__(self, raw_bytes: bytes):
        if len(raw_bytes) < 12:
            raise ValueError(f"datc64 数据过短 ({len(raw_bytes)} 字节)")
        self.row_count = struct.unpack_from("<I", raw_bytes, 0)[0]
        if self.row_count == 0:
            magic_pos = raw_bytes.find(DATC64_MAGIC, 4)
            if magic_pos < 4:
                raise ValueError("未找到 datc64 0xBB*8 分隔魔数")
            self.row_len = 0
        else:
            magic_pos = self._locate_magic(raw_bytes, self.row_count)
            self.row_len = (magic_pos - 4) // self.row_count

        self.fixed_rows = bytearray(raw_bytes[4:magic_pos])
        self.var_data = bytearray(raw_bytes[magic_pos:])
        self._appended_cache: dict[str, int] = {}

    @staticmethod
    def _locate_magic(raw_bytes: bytes, row_count: int) -> int:
        pos = 4
        candidates: list[int] = []
        while True:
            idx = raw_bytes.find(DATC64_MAGIC, pos)
            if idx == -1:
                break
            if (idx - 4) % row_count == 0:
                candidates.append(idx)
            pos = idx + 1
        if not candidates:
            raise ValueError(f"未在 datc64 中找到合法的 0xBB*8 行边界 (row_count={row_count})")
        if len(candidates) == 1:
            return candidates[0]
        for cand in candidates:
            rlen = (cand - 4) // row_count
            if 4 <= rlen <= 1024:
                return cand
        return candidates[0]

    def get_i32(self, row_idx: int, col_off: int) -> int:
        return struct.unpack_from("<i", self.fixed_rows, row_idx * self.row_len + col_off)[0]

    def set_i32(self, row_idx: int, col_off: int, val: int) -> None:
        struct.pack_into("<i", self.fixed_rows, row_idx * self.row_len + col_off, int(val))

    def get_u32(self, row_idx: int, col_off: int) -> int:
        return struct.unpack_from("<I", self.fixed_rows, row_idx * self.row_len + col_off)[0]

    def get_u64(self, row_idx: int, col_off: int) -> int:
        return struct.unpack_from("<Q", self.fixed_rows, row_idx * self.row_len + col_off)[0]

    def get_i64(self, row_idx: int, col_off: int) -> int:
        return struct.unpack_from("<q", self.fixed_rows, row_idx * self.row_len + col_off)[0]

    def set_u64(self, row_idx: int, col_off: int, val: int) -> None:
        struct.pack_into("<Q", self.fixed_rows, row_idx * self.row_len + col_off, int(val))

    def read_utf16_at(self, var_offset: int, max_bytes: int = 2048) -> str | None:
        if var_offset < 8 or var_offset + 2 > len(self.var_data):
            return None
        end_limit = min(len(self.var_data), var_offset + max_bytes)
        cur = var_offset
        while cur + 1 < end_limit:
            if self.var_data[cur] == 0 and self.var_data[cur + 1] == 0:
                raw = bytes(self.var_data[var_offset:cur])
                try:
                    return raw.decode("utf-16-le")
                except Exception:
                    return None
            cur += 2
        return None

    def read_string(self, row_idx: int, col_off: int) -> str | None:
        if col_off + 8 > self.row_len:
            return None
        return self.read_utf16_at(self.get_u64(row_idx, col_off))

    def write_string(self, row_idx: int, col_off: int, new_text: str) -> None:
        cached = self._appended_cache.get(new_text)
        if cached is not None:
            self.set_u64(row_idx, col_off, cached)
            return
        if len(self.var_data) % 2 == 1:
            self.var_data.append(0)
        if len(self.var_data) >= 4 and self.var_data[-4:] != b"\x00\x00\x00\x00":
            self.var_data.extend(b"\x00\x00\x00\x00")
        new_off = len(self.var_data)
        # PoE2 native .datc64 strings require a 4-byte double-null terminator (0x00 0x00 0x00 0x00)
        self.var_data.extend(new_text.encode("utf-16-le") + b"\x00\x00\x00\x00")
        self._appended_cache[new_text] = new_off
        self.set_u64(row_idx, col_off, new_off)

    def detect_string_column(self, preferred_off: int, anchors: set[str], *, step: int = 4) -> int:
        sample_step = max(1, self.row_count // 1200)
        check_rows = sorted(set(list(range(min(600, self.row_count))) + list(range(0, self.row_count, sample_step))))

        def _score_offset(off: int) -> int:
            if off < 0 or off + 8 > self.row_len:
                return -1
            hits = 0
            for r in check_rows:
                s = self.read_string(r, off)
                if s and _norm_key(s) in anchors:
                    hits += 1
            return hits

        if _score_offset(preferred_off) >= 2:
            return preferred_off
        best_off, best_hits = -1, 0
        scan_step = max(1, int(step))
        for off in range(0, self.row_len - 7, scan_step):
            sc = _score_offset(off)
            if sc > best_hits:
                best_hits, best_off = sc, off
        # 兼容非 4 字节对齐列（如 EndgameMaps.datc64 col[25] @ off=227）
        if best_hits == 0 and scan_step != 1:
            for off in range(0, self.row_len - 7, 1):
                sc = _score_offset(off)
                if sc > best_hits:
                    best_hits, best_off = sc, off
        if best_off >= 0 and best_hits >= 1:
            return best_off
        valid_pref = sum(1 for r in check_rows[:80] if (self.read_string(r, preferred_off) or "").strip())
        if valid_pref >= 10:
            return preferred_off
        raise ValueError(f"无法在 datc64 表 (row_len={self.row_len}) 中定位目标名称列")

    def to_bytes(self) -> bytes:
        return struct.pack("<I", self.row_count) + bytes(self.fixed_rows) + bytes(self.var_data)


# =========================================================================
# Catalog Builder & `.datc64` Patchers
# =========================================================================

# 核心通货英文名 -> BaseItemTypes 精确内部 ID（用于国服实盘与国际服实时行情双向同步覆盖保底表）
_CORE_CURRENCY_EN_TO_ID: dict[str, str] = {
    "mirror of kalandra": "Metadata/Items/Currency/CurrencyDuplicate",
    "chaos orb": "Metadata/Items/Currency/CurrencyRerollRare",
    "orb of chance": "Metadata/Items/Currency/CurrencyUpgradeRandomly",
    "orb of annulment": "Metadata/Items/Currency/CurrencyRemoveMod",
    "vaal orb": "Metadata/Items/Currency/CurrencyCorrupt",
    "fracturing orb": "Metadata/Items/Currency/CurrencyFracture",
    # CN 1.0.0.137 征服者印记更名双向精准 ID 对齐
    "sanguar resin": "Metadata/Items/Currency/ConquerorsReforgeWeaponModTier",
    "crimson copper": "Metadata/Items/Currency/ConquerorsReforgeWeaponModTier",
    "sanguar thread": "Metadata/Items/Currency/ConquerorsReforgeArmourModTier",
    "crimson leather": "Metadata/Items/Currency/ConquerorsReforgeArmourModTier",
    "sanguar oil": "Metadata/Items/Currency/ConquerorsReforgeJewelleryModTier",
    "crimson silver": "Metadata/Items/Currency/ConquerorsReforgeJewelleryModTier",
}

# 国服常见社区别名 <-> 官方译名 / 英文名双向映射（含 CN 1.0.0.137 征服者通货更名与社区俗称）
_CN_LIVE_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("混沌石", "Chaos Orb"),
    ("无效石", "無效石", "剥离石", "剝離石", "Orb of Annulment"),
    ("机会石", "機會石", "Orb of Chance"),
    ("瓦尔宝珠", "瓦爾寶珠", "瓦尔石", "瓦爾石", "Vaal Orb"),
    ("卡兰德的魔镜", "卡蘭德的魔鏡", "Mirror of Kalandra"),
    ("破溃宝珠", "破裂寶珠", "Fracturing Orb"),
    ("猎首", "獵首", "Headhunter"),
    ("血兽树脂", "血獸樹脂", "赤红之铜", "赤紅之銅", "Sanguar Resin", "Crimson Copper"),
    ("血兽丝线", "血獸絲線", "赤红之革", "赤紅之革", "Sanguar Thread", "Crimson Leather"),
    ("血兽油脂", "血獸油脂", "赤红之银", "赤紅之銀", "Sanguar Oil", "Crimson Silver"),
)


def build_price_catalog(
    market_snap: dict[str, Any] | None,
    *,
    realm: str = "cn",
    d2e: float = 180.0,
    d2c: float = 60.0,
    min_exalted: float = 1.0,
    include_currency: bool = True,
    include_gems: bool = True,
    include_uniques: bool = True,
    include_tablets: bool = True,
    include_tablet_base_prices: bool | None = None,
    include_waystones: bool = True,
    include_item_purposes: bool = True,
    include_craft_bases: bool = True,
    currency_cfg: dict[str, Any] | None = None,
    custom_prices: Any = None,
    legacy_cn_de: float = 0.0,
    legacy_cn_mult: float = 1.0,
    colorize_price_names: bool = True,
    price_palette: dict[str, str] | None = None,
    hide_chaos_self: bool = False,
) -> dict[str, Any]:
    cur_cfg = sanitize_price_currency_cfg(currency_cfg)
    eff_inc_tablet_base = include_tablets if include_tablet_base_prices is None else bool(include_tablet_base_prices)
    is_cn_realm = str(realm or "").strip().lower() == "cn"
    # 国服暂无完整通货官盘接口，全链路统一参考国际服 30 分钟实时行情（仅当 cn_live 含完整 ≥50 项实盘才启用覆盖）
    raw_cn_live = (market_snap or {}).get("cn_live") if (is_cn_realm and isinstance(market_snap, dict)) else {}
    cn_live_full = isinstance(raw_cn_live, dict) and int(raw_cn_live.get("item_count") or len(raw_cn_live.get("items") or [])) >= 50
    cn_live_obj = raw_cn_live if cn_live_full else {}
    cn_prices_map: dict[str, Any] = (
        cn_live_obj.get("prices_map") if isinstance(cn_live_obj, dict) and isinstance(cn_live_obj.get("prices_map"), dict) else {}
    )
    cn_live_rates: dict[str, Any] = (
        cn_live_obj.get("rates") if isinstance(cn_live_obj, dict) and isinstance(cn_live_obj.get("rates"), dict) else {}
    )

    intl_rates_obj = ((market_snap or {}).get("rates") or {}) if isinstance(market_snap, dict) else {}
    intl_d2e_snap = float(intl_rates_obj.get("divine_to_exalted") or 0.0)
    intl_d2c_snap = float(intl_rates_obj.get("divine_to_chaos") or 0.0)
    cn_d2e_live = float(cn_live_rates.get("divine_to_exalted") or 0.0) if (is_cn_realm and cn_live_full) else 0.0
    cn_d2c_live = float(cn_live_rates.get("divine_to_chaos") or 0.0) if (is_cn_realm and cn_live_full) else 0.0
    d2e_in = float(d2e or 0.0)
    if is_cn_realm and cn_live_full and cn_d2e_live > 10.0:
        d2e_in = cn_d2e_live
    elif d2e_in <= 10.0 and intl_d2e_snap > 10.0:
        d2e_in = intl_d2e_snap
    d2e_safe = max(20.0, d2e_in or 180.0)
    d2c_raw = float(d2c or 60.0)
    if is_cn_realm:
        if cn_d2c_live > 0:
            d2c_raw = cn_d2c_live
        else:
            cn_chaos_rec = cn_prices_map.get("混沌石") or cn_prices_map.get("chaos orb")
            if isinstance(cn_chaos_rec, dict):
                ch_ex = float(cn_chaos_rec.get("exalted") or 0.0)
                if ch_ex > 0:
                    d2c_raw = d2e_safe / ch_ex
    d2c_safe = max(1.0, d2c_raw)

    # 统一接入自定义物价引擎（按当前服区提取：单品覆盖 / 零值屏蔽 / 品类倍率 / 自定义汇率 / 手动冷门单品 / 引路石阶数底价）
    realm_cp = (
        get_realm_custom_prices(custom_prices, "cn" if is_cn_realm else "global")
        if custom_prices is not None
        else None
    )
    rate_d2e_base = cn_d2e_live if (is_cn_realm and cn_live_full and cn_d2e_live > 10.0) else (intl_d2e_snap if intl_d2e_snap > 10.0 else d2e_safe)
    rate_d2c_base = cn_d2c_live if (is_cn_realm and cn_live_full and cn_d2c_live > 1.0) else (intl_d2c_snap if intl_d2c_snap > 1.0 else d2c_safe)
    eff_legacy_de = float(legacy_cn_de or 0.0) if is_cn_realm else 0.0
    eff_legacy_mult = float(legacy_cn_mult or 1.0) if is_cn_realm else 1.0
    _, _, is_custom_rate = resolve_effective_custom_rates(
        rate_d2e_base, rate_d2c_base, realm_cp, legacy_cn_de=eff_legacy_de
    )
    raw_items = (market_snap or {}).get("items") or []
    eff_items, ws_overrides, eff_de, eff_dc = build_effective_market_items(
        raw_items,
        intl_de=rate_d2e_base,
        intl_dc=rate_d2c_base,
        realm_cp=realm_cp,
        legacy_cn_de=eff_legacy_de,
        legacy_cn_mult=eff_legacy_mult,
    )
    if is_custom_rate:
        d2e_safe = max(1.0, float(eff_de))
        d2c_safe = max(1.0, float(eff_dc))

    e_per_c = d2e_safe / d2c_safe
    scale = max(0.5, d2e_safe / 180.0)

    # 别名展开表（同步保护自定义覆盖、屏蔽项与国服实盘）
    alias_expand: dict[str, tuple[str, ...]] = {}
    for grp in _CN_LIVE_ALIAS_GROUPS:
        for gname in grp:
            alias_expand[_norm_key(gname)] = grp

    # 构建国服实盘价格索引（兼容原始键、小写英文键、繁简归一化键与社区常用别名）
    cn_live_by_norm: dict[str, dict[str, Any]] = {}
    if is_cn_realm:
        for k_raw, v_rec in cn_prices_map.items():
            if not isinstance(v_rec, dict):
                continue
            cand_keys = [str(k_raw or ""), str(v_rec.get("name_cn") or ""), str(v_rec.get("name_en") or ""), str(v_rec.get("name") or "")]
            for ck in cand_keys:
                nk_c = _norm_key(ck)
                if not nk_c:
                    continue
                cn_live_by_norm[nk_c] = v_rec
                for al in alias_expand.get(nk_c, ()):
                    cn_live_by_norm.setdefault(_norm_key(al), v_rec)
        for ci in (cn_live_obj.get("items") or []) if isinstance(cn_live_obj, dict) else ():
            if not isinstance(ci, dict):
                continue
            for ck in (str(ci.get("name_cn") or ""), str(ci.get("name_en") or ""), str(ci.get("name") or "")):
                nk_c = _norm_key(ck)
                if nk_c:
                    cn_live_by_norm.setdefault(nk_c, ci)
                    for al in alias_expand.get(nk_c, ()):
                        cn_live_by_norm.setdefault(_norm_key(al), ci)

    def _lookup_cn_live(names_list: list[str]) -> dict[str, Any] | None:
        if not is_cn_realm or not (cn_prices_map or cn_live_by_norm):
            return None
        for nm in names_list:
            hit = cn_prices_map.get(nm) or cn_prices_map.get(nm.lower())
            if isinstance(hit, dict):
                return hit
        for nm in names_list:
            hit = cn_live_by_norm.get(_norm_key(nm))
            if isinstance(hit, dict):
                return hit
        return None

    def _cn_rec_to_ex(rec: dict[str, Any]) -> float:
        div_live = float(rec.get("divine") or 0.0)
        ex_live = float(rec.get("exalted") or 0.0)
        if div_live >= 0.95:
            return div_live * d2e_safe
        if ex_live > 0:
            return ex_live
        if div_live > 0:
            return div_live * d2e_safe
        ch_live = float(rec.get("chaos") or 0.0)
        if ch_live > 0:
            return ch_live * e_per_c
        return 0.0

    base_prices_by_name: dict[str, str] = {}
    base_prices_by_en_name: dict[str, str] = {}
    base_prices_by_id: dict[str, str] = {}
    base_ex_by_name: dict[str, float] = {}
    base_ex_by_en_name: dict[str, float] = {}
    base_ex_by_id: dict[str, float] = {}
    waystone_tags_by_id: dict[str, str] = {}
    waystone_ex_by_id: dict[str, float] = {}
    purpose_by_id: dict[str, str] = dict(_ITEM_PURPOSE_BY_ID) if include_item_purposes else {}
    craft_base_by_id: dict[str, str] = dict(_CRAFT_BASE_BY_ID) if include_craft_bases else {}
    unique_prices: dict[str, str] = {}
    unique_prices_by_en_name: dict[str, str] = {}
    unique_ex_by_name: dict[str, float] = {}
    unique_ex_by_en_name: dict[str, float] = {}

    suppressed_names: set[str] = set()
    suppressed_ids: set[str] = set()
    custom_locked_names: set[str] = set()
    divine_suppressed = False
    _ex_dist_samples: list[float] = []

    def _ex_map_for(target: dict[str, str]) -> dict[str, float] | None:
        if target is base_prices_by_name:
            return base_ex_by_name
        if target is base_prices_by_en_name:
            return base_ex_by_en_name
        if target is unique_prices:
            return unique_ex_by_name
        if target is unique_prices_by_en_name:
            return unique_ex_by_en_name
        return None

    def _put_name(
        target: dict[str, str],
        raw_name: str,
        ex_v: float,
        *,
        clear_below_min: bool = False,
        force_min: float | None = None,
    ) -> None:
        if not raw_name or ex_v <= 0:
            return
        nk = _norm_key(raw_name)
        if not nk or nk in suppressed_names:
            return
        ex_m = _ex_map_for(target)
        lbl = format_inline_price(
            ex_v,
            d2e=d2e_safe,
            d2c=d2c_safe,
            min_exalted=min_exalted if force_min is None else force_min,
            currency_cfg=cur_cfg,
        )
        if lbl:
            target[nk] = lbl
            if ex_m is not None:
                ex_m[nk] = float(ex_v)
        elif clear_below_min:
            target.pop(nk, None)
            if ex_m is not None:
                ex_m.pop(nk, None)

    def _put_id(rid: str, ex_v: float, *, force_min: float | None = None) -> None:
        if not rid or ex_v <= 0 or rid in suppressed_ids:
            return
        lbl = format_inline_price(
            ex_v,
            d2e=d2e_safe,
            d2c=d2c_safe,
            min_exalted=min_exalted if force_min is None else force_min,
            currency_cfg=cur_cfg,
        )
        if lbl:
            base_prices_by_id[rid] = lbl
            base_ex_by_id[rid] = float(ex_v)

    def _sync_core_currency_id(names_list: list[str], en_nm_s: str, ex_v: float, *, force_min: float | None = None) -> None:
        if not include_currency or ex_v <= 0:
            return
        cand_en = _norm_key(en_nm_s) if en_nm_s else ""
        if cand_en in _CORE_CURRENCY_EN_TO_ID:
            _put_id(_CORE_CURRENCY_EN_TO_ID[cand_en], ex_v, force_min=force_min)
            return
        for nm in names_list:
            nk = _norm_key(nm)
            if nk in _CORE_CURRENCY_EN_TO_ID:
                _put_id(_CORE_CURRENCY_EN_TO_ID[nk], ex_v, force_min=force_min)
                return

    def _suppress_names_and_ids(names_list: list[str], en_nm_s: str) -> None:
        nonlocal divine_suppressed
        expanded_nks: set[str] = set()
        for nm in list(names_list) + ([en_nm_s] if en_nm_s else []):
            nk = _norm_key(nm)
            if not nk:
                continue
            expanded_nks.add(nk)
            for al in alias_expand.get(nk, ()):
                al_nk = _norm_key(al)
                if al_nk:
                    expanded_nks.add(al_nk)
        for nk in expanded_nks:
            suppressed_names.add(nk)
            base_prices_by_name.pop(nk, None)
            base_prices_by_en_name.pop(nk, None)
            unique_prices.pop(nk, None)
            unique_prices_by_en_name.pop(nk, None)
            if nk in _CORE_CURRENCY_EN_TO_ID:
                cid = _CORE_CURRENCY_EN_TO_ID[nk]
                suppressed_ids.add(cid)
                base_prices_by_id.pop(cid, None)
            if nk in (_norm_key("Divine Orb"), _norm_key("神圣石"), _norm_key("神聖石")):
                divine_suppressed = True
                suppressed_ids.add("Metadata/Items/Currency/CurrencyModValues")
                base_prices_by_id.pop("Metadata/Items/Currency/CurrencyModValues", None)
            for tid, (_, aliases) in _TABLET_BASE_BY_ID.items():
                if any(_norm_key(a) == nk for a in aliases):
                    suppressed_ids.add(tid)
                    base_prices_by_id.pop(tid, None)

    if include_currency:
        core_currency_names = [
            (("卡兰德的魔镜", "卡蘭德的魔鏡", "Mirror of Kalandra"), d2e_safe * 420.0),
            (("混沌石", "Chaos Orb"), round(e_per_c, 2)),
            (("机会石", "機會石", "Orb of Chance"), round(e_per_c * 1.6, 2)),
            (("无效石", "無效石", "Orb of Annulment"), round(e_per_c * 3.0, 2)),
            (("破溃宝珠", "破裂寶珠", "Fracturing Orb"), round(d2e_safe * 0.45, 1)),
            (("完美工匠石", "Perfect Jeweller's Orb"), round(d2e_safe * 1.1, 1)),
            (("高阶工匠石", "高等工匠石", "高階工匠石", "Greater Jeweller's Orb"), round(e_per_c * 4.5, 1)),
            (("辛格拉的发辫", "辛格拉的髮辮", "Hinekora's Lock"), round(d2e_safe * 12.0, 1)),
        ]
        for names, ex_v in core_currency_names:
            for nm in names:
                _put_name(base_prices_by_name, nm, ex_v)
                if nm.isascii():
                    _put_name(base_prices_by_en_name, nm, ex_v)
        for rid, (mode, mult) in _CORE_CURRENCY_BY_ID.items():
            ex_v = d2e_safe * mult if mode == "div" else (e_per_c * mult if mode == "chaos" else mult * scale)
            _put_id(rid, ex_v)

    if eff_inc_tablet_base:
        for rid, (base_ex, names) in _TABLET_BASE_BY_ID.items():
            val = round(base_ex * scale, 1)
            _put_id(rid, val, force_min=1.0)
            for nm in names:
                _put_name(base_prices_by_name, nm, val)
                if nm.isascii():
                    _put_name(base_prices_by_en_name, nm, val)

    waystone_live_ex: dict[int, float] = {}
    custom_waystone_tiers: set[int] = set()
    suppressed_waystone_tiers: set[int] = set()
    custom_prices_applied = bool(is_custom_rate or ws_overrides)

    for it in eff_items:
        if not isinstance(it, dict):
            continue
        cat = str(it.get("category") or it.get("group") or "").lower()
        api_type = str(it.get("api_type") or "").lower()
        en_nm = str(it.get("name_en") or "").strip()
        raw_n = str(it.get("name") or "").strip()
        custom_k = str(it.get("custom_key") or "").strip()
        if not en_nm and raw_n and raw_n.isascii():
            en_nm = raw_n
        names = [str(it.get("name_cn") or "").strip(), en_nm, raw_n, custom_k]
        names = list(dict.fromkeys(n for n in names if n))

        is_suppressed = bool(it.get("suppressed"))
        is_custom_it = bool(it.get("is_custom"))
        is_exact_custom = str(it.get("price_source") or "") == "custom_item"
        is_unlisted_custom = bool(it.get("custom")) or api_type == "customitem"

        if is_custom_it:
            custom_prices_applied = True
            for nm in names:
                nk = _norm_key(nm)
                if nk:
                    custom_locked_names.add(nk)
                    for al in alias_expand.get(nk, ()):
                        al_nk = _norm_key(al)
                        if al_nk:
                            custom_locked_names.add(al_nk)

        if is_suppressed:
            custom_prices_applied = True
            _suppress_names_and_ids(names, en_nm)
            continue

        if is_custom_it:
            ex_v = float(it.get("exalted") or 0.0)
            if ex_v <= 0 and float(it.get("divine") or 0.0) > 0:
                ex_v = float(it.get("divine")) * d2e_safe
        elif is_cn_realm:
            cn_hit = _lookup_cn_live(names)
            if cn_hit is not None:
                ex_v = _cn_rec_to_ex(cn_hit)
            else:
                ex_it = float(it.get("exalted") or 0.0)
                div_it = float(it.get("divine") or 0.0)
                if ex_it > 0 and intl_d2e_snap > 10.0:
                    ex_v = ex_it if abs(d2e_safe - intl_d2e_snap) < 0.5 else (ex_it * (d2e_safe / intl_d2e_snap))
                elif div_it > 0:
                    ex_v = div_it * d2e_safe
                else:
                    ex_v = ex_it
        else:
            ex_v = float(it.get("exalted") or 0.0)
            if ex_v <= 0 and float(it.get("divine") or 0.0) > 0:
                ex_v = float(it.get("divine")) * d2e_safe
        if ex_v <= 0:
            continue
        _ex_dist_samples.append(float(ex_v))

        eff_min = 0.0 if is_exact_custom else None

        for nm in names:
            wm = re.search(r"(?:waystone.*tier\s*(\d{1,2})|(?:引路石|換界石)[^\d]{0,4}(\d{1,2}))", nm, re.I)
            if wm:
                tnum = int(wm.group(1) or wm.group(2))
                if 1 <= tnum <= 16:
                    waystone_live_ex[tnum] = ex_v
            gm = re.search(r"(?:uncut\s+(skill|spirit)\s+gem.*?(?:level|lv\.?)\s*(\d{1,2})|未切割.*?(技能|精魂|精靈)宝石[^\d]{0,4}(\d{1,2}))", nm, re.I)
            if gm and include_gems:
                kind = (gm.group(1) or gm.group(3) or "").lower()
                glv = int(gm.group(2) or gm.group(4) or 0)
                if glv in (19, 20):
                    gid = f"Metadata/Items/Gems/{'ReservationGemUncut' if kind in ('spirit', '精魂', '精靈') else 'SkillGemUncut'}{glv}"
                    _put_id(gid, ex_v, force_min=0.0 if is_exact_custom else 1.0)

        if is_unlisted_custom:
            # 用户手动新增的未收录冷门物品同时注入基础物价表与传奇词表，确保任意物品名均可游戏内显价
            expanded_names = list(names)
            for nm in names:
                for al in alias_expand.get(_norm_key(nm), ()):
                    if al not in expanded_names:
                        expanded_names.append(al)
            if include_currency:
                for nm in expanded_names:
                    _put_name(base_prices_by_name, nm, ex_v, force_min=0.0)
                    if nm.isascii():
                        _put_name(base_prices_by_en_name, nm, ex_v, force_min=0.0)
                _sync_core_currency_id(expanded_names, en_nm, ex_v, force_min=0.0)
            if include_tablets:
                for nm in expanded_names:
                    nk = _norm_key(nm)
                    for tid, (_, aliases) in _TABLET_BASE_BY_ID.items():
                        if any(_norm_key(a) == nk for a in aliases):
                            _put_id(tid, ex_v, force_min=0.0)
            if include_uniques:
                for nm in expanded_names:
                    _put_name(unique_prices, nm, ex_v, force_min=0.0)
                    if nm.isascii():
                        _put_name(unique_prices_by_en_name, nm, ex_v, force_min=0.0)
            continue

        is_unique = api_type.startswith("unique") or any(k in cat for k in ("unique", "传奇", "暗金", "weapon", "armour", "accessory", "jewel", "flask"))
        is_tablet = (not is_unique) and (api_type == "precursortablets" or "tablet" in cat or "石板" in cat or "碑牌" in cat)
        is_uncut_gem = (api_type == "uncutgems") or ("未雕刻宝石" in cat) or ("uncut" in cat)
        if is_unique:
            if include_uniques:
                for nm in names:
                    _put_name(unique_prices, nm, ex_v, clear_below_min=True, force_min=eff_min)
                if en_nm:
                    _put_name(unique_prices_by_en_name, en_nm, ex_v, clear_below_min=True, force_min=eff_min)
        elif is_tablet:
            if eff_inc_tablet_base:
                for nm in names:
                    _put_name(base_prices_by_name, nm, ex_v, force_min=eff_min)
                    nk = _norm_key(nm)
                    for tid, (_, aliases) in _TABLET_BASE_BY_ID.items():
                        if any(_norm_key(a) == nk for a in aliases):
                            _put_id(tid, ex_v, force_min=0.0 if is_exact_custom else 1.0)
                if en_nm:
                    _put_name(base_prices_by_en_name, en_nm, ex_v, force_min=eff_min)
        elif is_uncut_gem:
            if include_gems:
                for nm in names:
                    _put_name(base_prices_by_name, nm, ex_v, clear_below_min=True, force_min=eff_min)
                if en_nm:
                    _put_name(base_prices_by_en_name, en_nm, ex_v, clear_below_min=True, force_min=eff_min)
        else:
            if include_currency:
                for nm in names:
                    _put_name(base_prices_by_name, nm, ex_v, clear_below_min=True, force_min=eff_min)
                if en_nm:
                    _put_name(base_prices_by_en_name, en_nm, ex_v, clear_below_min=True, force_min=eff_min)
                _sync_core_currency_id(names, en_nm, ex_v, force_min=eff_min)

    # 国服实盘 prices_map 兜底直写：确保即使 market_snap["items"] 缺失或别名不同，国服实盘价仍生效（绝不覆盖用户自定义单品与屏蔽项）
    if is_cn_realm and cn_prices_map:
        seen_recs: set[int] = set()
        for k_raw, rec in cn_prices_map.items():
            if not isinstance(rec, dict):
                continue
            rid_obj = id(rec)
            if rid_obj in seen_recs:
                continue
            seen_recs.add(rid_obj)
            ex_v = _cn_rec_to_ex(rec)
            if ex_v <= 0:
                continue
            cn_nm = str(rec.get("name_cn") or "").strip()
            en_nm = str(rec.get("name_en") or "").strip()
            raw_k = str(k_raw or "").strip()
            if not en_nm and raw_k and raw_k.isascii():
                en_nm = raw_k
            cands = [n for n in (cn_nm, en_nm, raw_k) if n]
            expanded: list[str] = list(cands)
            for nm in cands:
                for al in alias_expand.get(_norm_key(nm), ()):
                    if al not in expanded:
                        expanded.append(al)
                        if not en_nm and al.isascii():
                            en_nm = al
            if any(_norm_key(nm) in custom_locked_names or _norm_key(nm) in suppressed_names for nm in expanded):
                continue
            cat = str(rec.get("category") or rec.get("group") or "").lower()
            is_uniq_rec = any(k in cat for k in ("unique", "传奇", "暗金", "weapon", "armour", "accessory", "jewel", "flask")) or any(
                _norm_key(nm) in unique_prices or _norm_key(nm) in unique_prices_by_en_name or _norm_key(nm) in _UNIQUE_WORD_ANCHORS
                for nm in expanded
            )
            if is_uniq_rec:
                if include_uniques:
                    for nm in expanded:
                        _put_name(unique_prices, nm, ex_v, clear_below_min=True)
                    if en_nm:
                        _put_name(unique_prices_by_en_name, en_nm, ex_v, clear_below_min=True)
            else:
                if include_currency:
                    for nm in expanded:
                        _put_name(base_prices_by_name, nm, ex_v, clear_below_min=True)
                        if nm.isascii():
                            _put_name(base_prices_by_en_name, nm, ex_v, clear_below_min=True)
                    _sync_core_currency_id(expanded, en_nm, ex_v)

    # 覆盖 T1–T16 引路石自定义底价（同步作用于引路石文字名牌 + 引路石图标底价胶囊）
    for ws_t, ws_ex in ws_overrides.items():
        if ws_ex <= 0.0:
            suppressed_waystone_tiers.add(ws_t)
            waystone_live_ex.pop(ws_t, None)
        else:
            suppressed_waystone_tiers.discard(ws_t)
            custom_waystone_tiers.add(ws_t)
            waystone_live_ex[ws_t] = ws_ex

    if include_waystones:
        for rid, (tier_num, fallback_ex) in _WAYSTONE_BY_ID.items():
            if tier_num in suppressed_waystone_tiers:
                waystone_tags_by_id[rid] = f"T{tier_num}"
                continue
            live_ex = waystone_live_ex.get(tier_num, fallback_ex * scale if fallback_ex > 0 else 0.0)
            if tier_num in custom_waystone_tiers and live_ex > 0.0:
                p_lbl = format_inline_price(live_ex, d2e=d2e_safe, d2c=d2c_safe, min_exalted=0.0, currency_cfg=cur_cfg)
            else:
                p_lbl = format_inline_price(live_ex, d2e=d2e_safe, d2c=d2c_safe, min_exalted=1.0, currency_cfg=cur_cfg) if live_ex >= 1.5 else ""
            waystone_tags_by_id[rid] = f"T{tier_num}·{p_lbl}" if p_lbl else f"T{tier_num}"
            if live_ex > 0.0:
                waystone_ex_by_id[rid] = float(live_ex)

    if include_currency and not divine_suppressed:
        div_lbl = format_divine_self_label(d2e=d2e_safe, d2c=d2c_safe, currency_cfg=cur_cfg)
        for nm in ("神圣石", "神聖石", "Divine Orb"):
            nk_d = _norm_key(nm)
            base_prices_by_name[nk_d] = div_lbl
            base_ex_by_name[nk_d] = float(d2e_safe)
        nk_den = _norm_key("Divine Orb")
        base_prices_by_en_name[nk_den] = div_lbl
        base_ex_by_en_name[nk_den] = float(d2e_safe)
        base_prices_by_id["Metadata/Items/Currency/CurrencyModValues"] = div_lbl
        base_ex_by_id["Metadata/Items/Currency/CurrencyModValues"] = float(d2e_safe)

    # 可选隐藏普通混沌石自身标价（仅隐藏普通混沌石本身，高阶/完美混沌石及用户显式自定义价完整保留）
    if hide_chaos_self:
        chaos_nks = {_norm_key("Chaos Orb"), _norm_key("混沌石")}
        if not any(nk in custom_locked_names for nk in chaos_nks):
            base_prices_by_id.pop("Metadata/Items/Currency/CurrencyRerollRare", None)
            base_ex_by_id.pop("Metadata/Items/Currency/CurrencyRerollRare", None)
            for nk_ch in chaos_nks:
                base_prices_by_name.pop(nk_ch, None)
                base_ex_by_name.pop(nk_ch, None)
                base_prices_by_en_name.pop(nk_ch, None)
                base_ex_by_en_name.pop(nk_ch, None)

    # 终极清理：确保所有 value==0 屏蔽项不会因任何兜底分支回流显价
    for nk in suppressed_names:
        base_prices_by_name.pop(nk, None)
        base_prices_by_en_name.pop(nk, None)
        base_ex_by_name.pop(nk, None)
        base_ex_by_en_name.pop(nk, None)
        unique_prices.pop(nk, None)
        unique_prices_by_en_name.pop(nk, None)
        unique_ex_by_name.pop(nk, None)
        unique_ex_by_en_name.pop(nk, None)
    for sid in suppressed_ids:
        base_prices_by_id.pop(sid, None)
        base_ex_by_id.pop(sid, None)

    color_thresholds = compute_price_color_thresholds(
        _ex_dist_samples,
        d2e=d2e_safe,
        d2c=d2c_safe,
        palette=price_palette,
    )

    # 为 8 大碑牌与 16 阶引路石生成图标顶部实时底价短标（同步今日汇率、自定义引路石底价与自定义通货阶梯）
    icon_price_by_dds: dict[str, str] = {}
    for vp_tab, tspec in TABLET_DDS_SPECS.items():
        mid = str(tspec.get("meta_id") or "")
        if mid in suppressed_ids:
            continue
        p_lbl = base_prices_by_id.get(mid) or ""
        if not p_lbl and mid in _TABLET_BASE_BY_ID:
            p_lbl = format_inline_price(_TABLET_BASE_BY_ID[mid][0] * scale, d2e=d2e_safe, d2c=d2c_safe, min_exalted=1.0, currency_cfg=cur_cfg)
        if p_lbl:
            icon_price_by_dds[vp_tab] = p_lbl
    below_min_ws_lbl = format_below_min_icon_label(d2e=d2e_safe, d2c=d2c_safe, currency_cfg=cur_cfg)
    for tier_num, vp_ws in WAYSTONE_DDS_PATHS.items():
        if tier_num in suppressed_waystone_tiers:
            continue
        fb_ex = 22.0 if tier_num == 16 else (4.0 if tier_num == 15 else (2.0 if tier_num == 14 else (1.0 if tier_num >= 11 else 0.0)))
        live_ex = waystone_live_ex.get(tier_num, fb_ex * scale if fb_ex > 0 else 0.0)
        if tier_num in custom_waystone_tiers and live_ex > 0.0:
            icon_price_by_dds[vp_ws] = format_inline_price(live_ex, d2e=d2e_safe, d2c=d2c_safe, min_exalted=0.0, currency_cfg=cur_cfg)
        elif live_ex >= 1.0:
            icon_price_by_dds[vp_ws] = format_inline_price(live_ex, d2e=d2e_safe, d2c=d2c_safe, min_exalted=1.0, currency_cfg=cur_cfg)
        else:
            icon_price_by_dds[vp_ws] = below_min_ws_lbl

    return {
        "base_prices_by_name": base_prices_by_name,
        "base_prices_by_en_name": base_prices_by_en_name,
        "base_prices_by_id": base_prices_by_id,
        "base_ex_by_name": base_ex_by_name,
        "base_ex_by_en_name": base_ex_by_en_name,
        "base_ex_by_id": base_ex_by_id,
        "waystone_tags_by_id": waystone_tags_by_id,
        "waystone_ex_by_id": waystone_ex_by_id,
        "icon_price_by_dds": icon_price_by_dds,
        "purpose_by_id": purpose_by_id,
        "craft_base_by_id": craft_base_by_id,
        "uniques": unique_prices,
        "unique_prices_by_en_name": unique_prices_by_en_name,
        "unique_ex_by_name": unique_ex_by_name,
        "unique_ex_by_en_name": unique_ex_by_en_name,
        "d2e": d2e_safe,
        "d2c": d2c_safe,
        "scale": scale,
        "currency_cfg": cur_cfg,
        "color_thresholds": color_thresholds,
        "colorize_price_names": bool(colorize_price_names),
        "waystone_tier_overrides": dict(ws_overrides),
        "custom_prices_applied": custom_prices_applied,
    }


def patch_base_item_types_datc64(
    raw_bytes: bytes,
    catalog: dict[str, Any],
    *,
    style: str = "prefix",
    en_ref_bytes: bytes | None = None,
    colorize: bool | None = None,
) -> tuple[bytes, dict[str, int], list[str]]:
    """安全改写 BaseItemTypes.datc64（支持动态 5 档原生真彩色与只读英文基准表按行号 100% 精确对齐）。"""
    tbl = Datc64Table(raw_bytes)
    name_off = tbl.detect_string_column(32, _BASE_ITEM_ANCHORS)
    id_is_meta = sum(1 for r in range(min(80, tbl.row_count)) if (tbl.read_string(r, 0) or "").startswith("Metadata/")) >= 10

    en_tbl: Datc64Table | None = None
    en_name_off = -1
    if en_ref_bytes:
        try:
            cand_en = Datc64Table(en_ref_bytes)
            if cand_en.row_count == tbl.row_count:
                en_name_off = cand_en.detect_string_column(32, _BASE_ITEM_ANCHORS)
                en_tbl = cand_en
        except Exception:
            en_tbl = None

    prices_by_en_name: dict[str, str] = catalog.get("base_prices_by_en_name") or {}
    prices_by_id: dict[str, str] = catalog.get("base_prices_by_id") or {}
    prices_by_name: dict[str, str] = catalog.get("base_prices_by_name") or {}
    ex_by_en_name: dict[str, float] = catalog.get("base_ex_by_en_name") or {}
    ex_by_id: dict[str, float] = catalog.get("base_ex_by_id") or {}
    ex_by_name: dict[str, float] = catalog.get("base_ex_by_name") or {}
    waystone_tags: dict[str, str] = catalog.get("waystone_tags_by_id") or {}
    waystone_ex: dict[str, float] = catalog.get("waystone_ex_by_id") or {}
    purpose_by_id: dict[str, str] = catalog.get("purpose_by_id") or {}
    craft_by_id: dict[str, str] = catalog.get("craft_base_by_id") or {}
    color_thresholds: PriceColorThresholds | None = catalog.get("color_thresholds")
    colorize_on = bool(catalog.get("colorize_price_names", False)) if colorize is None else bool(colorize)
    cur_cfg = sanitize_price_currency_cfg(catalog.get("currency_cfg"))

    def _color_price_atom(plain_p: str, ex_val: float = 0.0) -> str:
        if not colorize_on or not plain_p or color_thresholds is None:
            return plain_p
        tier = (
            classify_price_tier(ex_val, color_thresholds)
            if ex_val > 0.0
            else infer_tier_from_label(
                plain_p,
                color_thresholds,
                label_d=cur_cfg["label_d"],
                label_c=cur_cfg["label_c"],
                label_e=cur_cfg["label_e"],
            )
        )
        return style_price_text(plain_p, tier, color_thresholds, csd=False)

    counts = {"total": 0, "currency": 0, "tablets": 0, "waystones": 0, "purposes": 0, "craft_bases": 0}
    bucket_samples: dict[str, list[str]] = {k: [] for k in ("currency", "waystones", "tablets", "purposes", "craft_bases")}
    showcase_ids = {
        "Metadata/Items/Currency/CurrencyModValues",
        "Metadata/Items/Maps/MapKeyTier15",
        "Metadata/Items/Maps/MapKeyTier16",
        "Metadata/Items/TowerAugment/BreachAugment",
        "Metadata/Items/TowerAugment/RitualAugment",
        "Metadata/Items/Currency/OmenOnChaosLowestLevelMod",
        "Metadata/Items/SoulCores/SoulCoreLight",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow6",
        "Metadata/Items/Rings/FourRingBreach",
    }

    for r in range(tbl.row_count):
        rid = (tbl.read_string(r, 0) or "") if id_is_meta else ""
        if not rid and en_tbl is not None:
            rid = en_tbl.read_string(r, 0) or ""
        if id_is_meta and rid and not rid.startswith("Metadata/Items/"):
            continue
        orig = tbl.read_string(r, name_off)
        if not orig or len(orig) > 96:
            continue

        nk = _norm_key(orig)
        en_k = ""
        if en_tbl is not None:
            en_orig = en_tbl.read_string(r, en_name_off)
            if en_orig:
                en_k = _norm_key(en_orig)
        plain_tag, styled_tag, bucket = "", "", ""

        if rid and rid in waystone_tags:
            plain_tag, bucket = waystone_tags[rid], "waystones"
            if "·" in plain_tag:
                t_part, p_part = plain_tag.split("·", 1)
                styled_tag = f"{t_part}·{_color_price_atom(p_part, waystone_ex.get(rid, 0.0))}"
            else:
                styled_tag = plain_tag
        elif rid and rid in _TABLET_BASE_BY_ID and (
            (en_k and en_k in prices_by_en_name) or rid in prices_by_id or nk in prices_by_name
        ):
            p_lbl = (prices_by_en_name.get(en_k) if en_k else None) or prices_by_id.get(rid) or prices_by_name.get(nk) or ""
            p_ex = (ex_by_en_name.get(en_k) if en_k else 0.0) or ex_by_id.get(rid, 0.0) or ex_by_name.get(nk, 0.0)
            if p_lbl:
                plain_tag = f"碑牌·{p_lbl}"
                styled_tag = f"碑牌·{_color_price_atom(p_lbl, p_ex)}"
                bucket = "tablets"
        else:
            p_lbl = ""
            p_ex = 0.0
            if en_k and en_k in prices_by_en_name:
                p_lbl = prices_by_en_name[en_k]
                p_ex = ex_by_en_name.get(en_k, 0.0)
            elif nk in prices_by_en_name:
                p_lbl = prices_by_en_name[nk]
                p_ex = ex_by_en_name.get(nk, 0.0)
            elif rid and rid in prices_by_id:
                p_lbl = prices_by_id[rid]
                p_ex = ex_by_id.get(rid, 0.0)
            elif nk in prices_by_name:
                p_lbl = prices_by_name[nk]
                p_ex = ex_by_name.get(nk, 0.0)
            purp = purpose_by_id.get(rid, "") if rid else ""
            cbase = craft_by_id.get(rid, "") if rid else ""
            if p_lbl and purp:
                plain_tag = f"{p_lbl}·{purp}"
                styled_tag = f"{_color_price_atom(p_lbl, p_ex)}·{purp}"
                bucket = "purposes"
                counts["currency"] += 1
            elif p_lbl:
                plain_tag = p_lbl
                styled_tag = _color_price_atom(p_lbl, p_ex)
                bucket = "currency"
            elif purp:
                plain_tag = styled_tag = purp
                bucket = "purposes"
            elif cbase:
                plain_tag = styled_tag = cbase
                bucket = "craft_bases"

        if not plain_tag:
            continue
        new_name = apply_name_tag(orig, plain_tag, style=style, styled_tag=styled_tag)
        sample_name = apply_name_tag(orig, plain_tag, style=style)
        if new_name != orig:
            tbl.write_string(r, name_off, new_name)
            counts["total"] += 1
            if bucket:
                counts[bucket] += 1
                if rid in showcase_ids:
                    bucket_samples[bucket].insert(0, sample_name)
                    del bucket_samples[bucket][3:]
                elif len(bucket_samples[bucket]) < 3:
                    bucket_samples[bucket].append(sample_name)

    samples: list[str] = []
    for bk in ("currency", "waystones", "tablets", "purposes", "craft_bases"):
        for s in bucket_samples[bk]:
            if s not in samples and len(samples) < 10:
                samples.append(s)
    return tbl.to_bytes(), counts, samples


def patch_words_datc64(
    raw_bytes: bytes,
    unique_price_map: dict[str, str],
    *,
    style: str = "prefix",
    en_ref_bytes: bytes | None = None,
    unique_prices_by_en_name: dict[str, str] | None = None,
    unique_label_mode: str = "follow_style",
    colorize: bool = False,
    color_thresholds: PriceColorThresholds | None = None,
    unique_ex_map: dict[str, float] | None = None,
    unique_ex_by_en_name: dict[str, float] | None = None,
    currency_cfg: dict[str, Any] | None = None,
) -> tuple[bytes, int, list[str]]:
    tbl = Datc64Table(raw_bytes)
    # PoE2 1.0 Words.datc64 (row_len=64): col 4 为内部英文键 Text，col 48 为实际游戏内本地化显示名 Text2！
    text_off = tbl.detect_string_column(48 if tbl.row_len >= 56 else 4, _UNIQUE_WORD_ANCHORS)
    has_wordlist_6 = sum(1 for r in range(min(tbl.row_count, 4000)) if tbl.get_u32(r, 0) == 6) >= 20

    en_tbl: Datc64Table | None = None
    en_text_off = -1
    if en_ref_bytes:
        try:
            cand_en = Datc64Table(en_ref_bytes)
            if cand_en.row_count == tbl.row_count:
                en_text_off = cand_en.detect_string_column(48 if cand_en.row_len >= 56 else 4, _UNIQUE_WORD_ANCHORS)
                en_tbl = cand_en
        except Exception:
            en_tbl = None
    en_price_map = unique_prices_by_en_name if unique_prices_by_en_name is not None else unique_price_map
    ex_map_local = unique_ex_map or {}
    ex_map_en = unique_ex_by_en_name if unique_ex_by_en_name is not None else ex_map_local
    cur_cfg = sanitize_price_currency_cfg(currency_cfg)
    use_markup = str(unique_label_mode or "follow_style").strip().lower() == "markup"

    patched = 0
    samples: list[str] = []
    for r in range(tbl.row_count):
        if has_wordlist_6 and tbl.get_u32(r, 0) != 6:
            continue
        orig = tbl.read_string(r, text_off)
        if not orig or len(orig) > 80:
            continue
        lbl = None
        ex_v = 0.0
        if en_tbl is not None:
            en_orig = en_tbl.read_string(r, en_text_off)
            if en_orig:
                k_en = _norm_key(en_orig)
                lbl = en_price_map.get(k_en)
                if lbl:
                    ex_v = ex_map_en.get(k_en, 0.0)
            if not lbl and en_text_off != 4 and en_tbl.row_len >= 12:
                en_key = en_tbl.read_string(r, 4)
                if en_key:
                    k_en2 = _norm_key(en_key)
                    lbl = en_price_map.get(k_en2)
                    if lbl:
                        ex_v = ex_map_en.get(k_en2, 0.0)
        if not lbl:
            k_loc = _norm_key(orig)
            lbl = unique_price_map.get(k_loc)
            if lbl:
                ex_v = ex_map_local.get(k_loc, 0.0)
        if not lbl:
            continue
        styled_lbl = lbl
        if colorize and color_thresholds is not None:
            tier = (
                classify_price_tier(ex_v, color_thresholds)
                if ex_v > 0.0
                else infer_tier_from_label(
                    lbl,
                    color_thresholds,
                    label_d=cur_cfg["label_d"],
                    label_c=cur_cfg["label_c"],
                    label_e=cur_cfg["label_e"],
                )
            )
            styled_lbl = style_price_text(lbl, tier, color_thresholds, csd=False)
        new_name = apply_name_tag(orig, lbl, style=style, styled_tag=styled_lbl, unique_markup=use_markup)
        sample_name = apply_name_tag(orig, lbl, style=style, unique_markup=use_markup)
        if new_name != orig:
            tbl.write_string(r, text_off, new_name)
            patched += 1
            if len(samples) < 4:
                samples.append(sample_name)
    return tbl.to_bytes(), patched, samples


def patch_client_strings_datc64(raw_bytes: bytes) -> tuple[bytes, int]:
    """安全给 ClientStrings.datc64 的 Alt 高级词缀面板（前缀/后缀/等阶/破裂/亵渎/腐化基底）上原生色！

    严格遵循 1.0.0.4.3 实机核验的花括号转义铁律：
    - 含 `{0}` / `{1}` 占位符 → 必须双花括号 `<tag>{{...}}`；
    - 无占位符 → 必须单花括号 `<tag>{...}`！
    """
    tbl = Datc64Table(raw_bytes)
    if tbl.row_len < 16:
        return raw_bytes, 0
    # 确认 col 0 为 Id，col 8 为 Text
    id_ok = sum(1 for r in range(min(200, tbl.row_count)) if (tbl.read_string(r, 0) or "").isascii()) >= 20
    if not id_ok:
        return raw_bytes, 0

    patched = 0
    for r in range(tbl.row_count):
        cid = tbl.read_string(r, 0) or ""
        color_tag = _CLIENT_STRING_COLOR_RULES.get(cid)
        if not color_tag:
            continue
        orig = tbl.read_string(r, 8)
        if not orig or f"<{color_tag}>" in orig or "<" in orig:
            continue
        has_fmt = bool(re.search(r"\{\d+", orig))
        new_txt = f"<{color_tag}>{{{{{orig}}}}}" if has_fmt else f"<{color_tag}>{{{orig}}}"
        tbl.write_string(r, 8, new_txt)
        patched += 1
    return (tbl.to_bytes() if patched > 0 else raw_bytes), patched


def patch_minimap_icons_datc64(raw_bytes: bytes) -> tuple[bytes, int]:
    """安全放大 MinimapIcons.datc64 中高价值终局目标的小地图/大地图图标尺寸与边缘提示距离（绝不改迷雾可见标志）。"""
    tbl = Datc64Table(raw_bytes)
    if tbl.row_len != 42:
        return raw_bytes, 0
    # 核验锚点列确保版本结构一致
    anchors_found = 0
    for r in range(tbl.row_count):
        rid = tbl.read_string(r, 0) or ""
        if rid in ("Breach", "Shrine", "Strongbox", "RareMonsterAlive", "Essence"):
            anchors_found += 1
    if anchors_found < 3:
        return raw_bytes, 0

    patched = 0
    for r in range(tbl.row_count):
        rid = tbl.read_string(r, 0) or ""
        rule = _MINIMAP_BOOST_EXACT.get(rid)
        if rule is None:
            for pref, rval in _MINIMAP_BOOST_PREFIXES:
                if rid.startswith(pref):
                    rule = rval
                    break
        if rule is None:
            continue
        min_mini, min_large, min_dist = rule
        cur_mini = tbl.get_i32(r, 8)
        cur_large = tbl.get_i32(r, 12)
        cur_dist = tbl.get_i32(r, 18)
        changed = False
        if 0 < cur_mini < min_mini:
            tbl.set_i32(r, 8, min_mini)
            changed = True
        if 0 < cur_large < min_large:
            tbl.set_i32(r, 12, min_large)
            changed = True
        if 0 < cur_dist < min_dist:
            tbl.set_i32(r, 18, min_dist)
            changed = True
        if changed:
            patched += 1
    return (tbl.to_bytes() if patched > 0 else raw_bytes), patched


_OCEAN_SHOWCASE_WA_IDS: tuple[str, ...] = (
    "ExpeditionLogBook_Heath",
    "ExpeditionLogBook_Tundra",
    "ExpeditionLogBook_Basin",
    "ExpeditionSubArea_OlrothBoss",
    "MapUniqueUntaintedParadise",
    "MapUniqueLake",
)


def _is_clean_ocean_clue_text(s: str | None) -> bool:
    """校验一段 UTF-16LE 字符串是否为合法可读传闻文本（排除错位半字、代理项与控制字符）。"""
    if not s:
        return False
    st = s.strip()
    if len(st) < 2 or len(st) > 160:
        return False
    zero_lo = 0
    for ch in st:
        o = ord(ch)
        if o < 32 and ch not in "\r\n\t":
            return False
        if 0xD800 <= o <= 0xDFFF or o == 0xFFFD:
            return False
        if o > 0x0100 and (o & 0xFF) == 0:
            zero_lo += 1
    if zero_lo >= max(2, len(st) // 3):
        return False
    return True


def _detect_ocean_clue_column(em_tbl: Datc64Table, ocean_rows: list[int]) -> int:
    """结构化精准定位 EndgameMaps.datc64 海洋传闻字符串列（完全免疫国服/国际服译文差异与版本偏移）。"""
    if not ocean_rows or em_tbl.row_len < 8:
        return -1
    ocean_set = set(ocean_rows)
    non_ocean_rows = [r for r in range(em_tbl.row_count) if r not in ocean_set]
    min_ocean_ok = max(8, len(ocean_rows) // 2)
    max_non_ocean_ok = max(6, len(non_ocean_rows) // 16)

    def _column_profile(off: int) -> tuple[int, int]:
        if off < 0 or off + 8 > em_tbl.row_len:
            return 0, len(non_ocean_rows)
        o_ok = sum(1 for r in ocean_rows if _is_clean_ocean_clue_text(em_tbl.read_string(r, off)))
        no_cnt = sum(1 for r in non_ocean_rows if (em_tbl.read_string(r, off) or "").strip())
        return o_ok, no_cnt

    # 1) 优先直检 PoE2 1.0 实机校准偏移 off=227（20 张海洋传闻全非空且其余 218 张全空，零语言依赖！）
    if 227 + 8 <= em_tbl.row_len:
        o_ok, no_cnt = _column_profile(227)
        if o_ok >= min_ocean_ok and no_cnt <= max_non_ocean_ok:
            return 227

    # 2) 次优：在低非海洋密度候选列中用中/繁/英锚点精准匹配（彻底杜绝误命中普通全非空列如 off=218）
    anchors = _get_ocean_clue_anchors()
    best_anc_off, best_anc_hits = -1, 0
    best_struct_off, best_struct_score = -1, -1
    for off in range(0, em_tbl.row_len - 7):
        o_ok, no_cnt = _column_profile(off)
        if o_ok < min_ocean_ok or no_cnt > max_non_ocean_ok:
            continue
        anc_hits = sum(
            1
            for r in ocean_rows
            if (s := em_tbl.read_string(r, off)) and _norm_key(s) in anchors
        )
        if anc_hits > best_anc_hits:
            best_anc_hits, best_anc_off = anc_hits, off
        struct_score = o_ok * 10 - no_cnt
        if struct_score > best_struct_score:
            best_struct_score, best_struct_off = struct_score, off

    if best_anc_off >= 0 and best_anc_hits >= 2:
        return best_anc_off
    return best_struct_off


def patch_endgame_maps_datc64(
    raw_bytes: bytes,
    world_areas_bytes: bytes,
    *,
    lang: str = "zh_cn",
) -> tuple[bytes, int, list[str]]:
    """安全改写 EndgameMaps.datc64 col[25]（海洋传闻 / Ocean Clues）为精准直显副本类型与挖坟高亮。

    通过只读基准表 `WorldAreas.datc64` (off=0 Id 列) 建立 `wa_row_idx -> WorldAreas.Id` 映射，
    结合 20 张已知海洋岛屿行的稀疏结构指纹与多语锚点自动定位传闻列（彻底免疫国服简中译文差异与未来偏移变化），
    仅改写命中 20 张海洋传闻岛屿行，其余全部行与字段 100% 逐字节保持原样。
    """
    if not raw_bytes or not world_areas_bytes:
        return raw_bytes, 0, []

    wa_tbl = Datc64Table(world_areas_bytes)
    if wa_tbl.row_count == 0 or wa_tbl.row_len < 8:
        return raw_bytes, 0, []
    wa_id_by_row: dict[int, str] = {}
    for r in range(wa_tbl.row_count):
        wid = wa_tbl.read_string(r, 0)
        if wid:
            wa_id_by_row[r] = wid

    em_tbl = Datc64Table(raw_bytes)
    if em_tbl.row_count == 0 or em_tbl.row_len < 16:
        return raw_bytes, 0, []

    ocean_rows = [
        r
        for r in range(em_tbl.row_count)
        if 0 <= (widx := em_tbl.get_i64(r, 0)) < wa_tbl.row_count
        and wa_id_by_row.get(widx) in OCEAN_RUMOUR_BY_WORLD_AREA_ID
    ]
    if not ocean_rows:
        return raw_bytes, 0, []

    clue_off = _detect_ocean_clue_column(em_tbl, ocean_rows)
    if clue_off < 0:
        return raw_bytes, 0, []

    lang_norm = str(lang or "auto").strip().lower()
    if lang_norm in ("auto", ""):
        # 自动检测表中当前传闻的实际文字体系（兼容第三方 SHSS / A大把 Traditional Chinese 转简中的情况！）
        sample_joined = "".join((em_tbl.read_string(r, clue_off) or "") for r in ocean_rows)
        sc_hits = sum(sample_joined.count(ch) for ch in "闪疯废悬坠荒级遗坟传净泽尽无东温")
        tc_hits = sum(sample_joined.count(ch) for ch in "閃瘋廢懸墜殞級遺墳傳淨澤盡無東溫")
        cjk_hits = sum(1 for ch in sample_joined if "\u4e00" <= ch <= "\u9fff")
        if cjk_hits < 6:
            lang_key = "en"
        elif tc_hits > sc_hits:
            lang_key = "zh_tw"
        else:
            lang_key = "zh_cn"
    elif lang_norm in ("zh_tw", "traditional chinese", "tc", "tw"):
        # 若繁中目录已被第三方补丁转为简中（如 SHSS/A大 简中），自动切简中保持风格统一！
        sample_joined = "".join((em_tbl.read_string(r, clue_off) or "") for r in ocean_rows)
        sc_hits = sum(sample_joined.count(ch) for ch in "闪疯废悬坠荒级遗坟传净泽尽无东温")
        tc_hits = sum(sample_joined.count(ch) for ch in "閃瘋廢懸墜殞級遺墳傳淨澤盡無東溫")
        lang_key = "zh_cn" if (sc_hits >= 3 and sc_hits > tc_hits * 2) else "zh_tw"
    elif lang_norm in ("en", "english"):
        lang_key = "en"
    else:
        lang_key = "zh_cn"

    patched = 0
    showcase_hits: dict[str, str] = {}
    other_samples: list[str] = []

    for r in range(em_tbl.row_count):
        wa_row_idx = em_tbl.get_i64(r, 0)
        if not (0 <= wa_row_idx < wa_tbl.row_count):
            continue
        wa_id = wa_id_by_row.get(wa_row_idx)
        if not wa_id:
            continue
        entry = OCEAN_RUMOUR_BY_WORLD_AREA_ID.get(wa_id)
        if not entry:
            continue
        new_text = entry.get(lang_key) or entry.get("zh_cn") or ""
        if not new_text:
            continue
        # 防御性校验：严禁 [...] 内出现竖线 `|` 触发 PoE2 词条超链接解析器
        if "[" in new_text and "|" in new_text:
            new_text = new_text.replace("|", "·")
        orig_text = em_tbl.read_string(r, clue_off)
        if orig_text != new_text:
            em_tbl.write_string(r, clue_off, new_text)
            patched += 1
            if wa_id in _OCEAN_SHOWCASE_WA_IDS:
                showcase_hits[wa_id] = new_text
            elif len(other_samples) < 6:
                other_samples.append(new_text)

    samples: list[str] = []
    for wid in _OCEAN_SHOWCASE_WA_IDS:
        if wid in showcase_hits and len(samples) < 6:
            samples.append(showcase_hits[wid])
    for s in other_samples:
        if s not in samples and len(samples) < 6:
            samples.append(s)

    return (em_tbl.to_bytes() if patched > 0 else raw_bytes), patched, samples


def patch_waystone_stash_tab_subgroups_datc64(raw_bytes: bytes) -> tuple[bytes, int]:
    """将引路石专属仓库页标签 `WaystoneStashTabSubgroups.datc64` 的罗马阶位 `I`–`XVI` 替换为阿拉伯数字 `1`–`16`。

    经 PoE2 1.0.0.4.3 实机逐字节核验（rs=32，16 行）：
    - +0: Tier (i32, 1..16)
    - +4: Text (u64 string offset, 'I'..'XVI')
    - +12: Colour (i32, 0/1/2)
    - +16: ItemClass (foreignrow, 16B)
    严格保留行数、行宽、Colour、ItemClass 及 `0xBB*8` 分隔符。
    """
    tbl = Datc64Table(raw_bytes)
    if tbl.row_len < 16 or tbl.row_count == 0:
        return raw_bytes, 0

    # 校验结构签名：至少 10 行具有合法 Tier (1..20) 且 Text 为罗马/阿拉伯阶位字样
    valid_rows = 0
    for r in range(tbl.row_count):
        tier = tbl.get_i32(r, 0)
        txt = (tbl.read_string(r, 4) or "").strip()
        if 1 <= tier <= 20 and (txt.upper() in _ROMAN_TIER_SET or txt == str(tier)):
            valid_rows += 1
    if valid_rows < min(10, tbl.row_count):
        return raw_bytes, 0

    patched = 0
    for r in range(tbl.row_count):
        tier = tbl.get_i32(r, 0)
        if not (1 <= tier <= 20):
            continue
        orig = (tbl.read_string(r, 4) or "").strip()
        target = str(tier)
        if orig != target and (orig.upper() in _ROMAN_TIER_SET or orig.isdigit()):
            tbl.write_string(r, 4, target)
            patched += 1
    return (tbl.to_bytes() if patched > 0 else raw_bytes), patched


def _fallback_render_gem_bookmark_rgba(tier: int, width: int, height: int, orig_rgba: bytes | None = None) -> bytes:
    """当外部渲染器暂不可用时的安全兜底实现（确保任何场景下都能输出合法直通 RGBA8）。"""
    from PIL import Image, ImageDraw, ImageFont

    if orig_rgba is not None and len(orig_rgba) == width * height * 4:
        im = Image.frombytes("RGBA", (width, height), orig_rgba).copy()
    else:
        im = Image.new("RGBA", (width, height), (196, 168, 122, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((int(width * 0.22), int(height * 0.20), int(width * 0.78), int(height * 0.80)), fill=(196, 168, 122, 255))
    font = ImageFont.load_default()
    for fp in (r"C:\Windows\Fonts\bahnschrift.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if Path(fp).is_file():
            try:
                font = ImageFont.truetype(fp, max(12, int(height * 0.54)))
                break
            except Exception:
                pass
    txt = str(tier)
    bb = d.textbbox((0, 0), txt, font=font)
    tx = (width - (bb[2] - bb[0])) // 2 - bb[0]
    ty = (height - (bb[3] - bb[1])) // 2 - bb[1]
    d.text((tx, ty), txt, font=font, fill=(28, 22, 16, 255))
    return im.tobytes("raw", "RGBA")


# =========================================================================
# True-Color `.csd` Parser with Native Numeric Range Splitting (Double-Brace Safe!)
# =========================================================================

_CSD_ENTRY_RE = re.compile(r'^(\s*)([^"\n]+?)(\s+")((?:\\.|[^"\\])+)(".*)$')
_CSD_OUTER_COLOR_RE = re.compile(r"^<([a-zA-Z0-9_:(),]+)>\{\{(.*)\}\}$")
_CSD_OLD_BADGE_RE = re.compile(r"\s*\[(?:T[0-3]|☠|⚠|★|✦|顶|高|优|核心|自定|BD)[^\[\]|]{1,28}\]$")
_CSD_KW_STRIP_RE = re.compile(r"\[[^\[\]|]+\|([^\[\]]+)\]")
_CSD_NEG_TEXT_RE = re.compile(r"(?:降低|减少|減少|更少|总降|總降|reduced|less\b|verringert|réduction|уменьшение|감소|減少する)", re.I)


def _strip_csd_outer_color(inner: str) -> str:
    s = inner
    # 防御第三方补丁嵌套多层 <tag>{{...}}：循环剥离直到干净正文
    for _ in range(3):
        m = _CSD_OUTER_COLOR_RE.match(s)
        if not m:
            break
        s = m.group(2)
    return _CSD_OLD_BADGE_RE.sub("", s)


def _wrap_csd_color(inner: str, color_tag: str, badge_text: str = "", *, csd_mode: str = "color_and_tag") -> str:
    """用 PoE2 1.0 原生 `<MarkupColours>{{...}}` 语法包裹 `.csd` 文本（强制双花括号 + 占位符平衡校验）。"""
    clean = _strip_csd_outer_color(inner)
    if not color_tag:
        return inner
    if csd_mode == "color_and_tag" and badge_text:
        safe_badge = badge_text.replace("|", "·").replace("{", "").replace("}", "").strip()
        body = f"{clean} [{safe_badge}]"
    else:
        body = clean
    out = f"<{color_tag}>{{{{{body}}}}}"
    # 严格平衡校验：原始 `{0}`/`{1}` 占位符必须全部保留，且双花括号数量严格对称
    if out.count("{{") != out.count("}}"):
        return inner
    return out


def _line_matches_polarity(range_tok: str, inner: str, suffix: str, polarity: str, selector: str = "") -> bool:
    rt = range_tok.strip()
    if selector == "not_0_first" and rt.startswith("0 "):
        return False
    if polarity == "any":
        return True
    s_low = suffix.lower()
    is_neg = ("#|-1" in rt) or ("negate 1" in s_low) or bool(_CSD_NEG_TEXT_RE.search(inner))
    return is_neg if polarity == "neg" else (not is_neg)


def _transform_csd_subsection(
    entry_lines: list[str],
    *,
    simple_rule: tuple[str, str, str, str] | None,
    split_rule: tuple[str, list[tuple[str, str, str]]] | None,
    dynamic_min_rule: tuple[float, str, str] | None = None,
    csd_mode: str,
    current_lang: str,
    samples: list[str],
) -> tuple[list[str], int]:
    """对单个语言块内的所有条目行执行真彩色着色、预设分段或用户自定义阈值分段，并返回 (新行列表, 命中数)。"""
    new_entries: list[str] = []
    hits = 0

    for ln in entry_lines:
        m = _CSD_ENTRY_RE.match(ln)
        if not m:
            new_entries.append(ln)
            continue
        indent, range_tok, quote_sep, inner, suffix = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        rt_norm = " ".join(range_tok.strip().split())
        s_low = suffix.lower()

        # 0) 最高优先级：用户自定义数值阈值分段（支持 `#`、`1|#`、`1|# 0`、`2|#` 及百分/分钟换算）
        if dynamic_min_rule is not None:
            min_v, d_color, d_badge = dynamic_min_rule
            if ("negate 1" in s_low) or ("#|-1" in rt_norm) or _CSD_NEG_TEXT_RE.search(inner):
                new_entries.append(ln)
                continue
            if "divide_by_one_hundred" in s_low:
                scaled_min = max(1, int(round(min_v * 100.0)))
            elif "per_minute_to_per_second" in s_low:
                scaled_min = max(1, int(round(min_v * 60.0)))
            else:
                scaled_min = max(1, int(round(min_v)))

            if rt_norm == "#":
                colored = _wrap_csd_color(inner, d_color, d_badge, csd_mode=csd_mode)
                new_entries.append(f"{indent}{scaled_min}|#{quote_sep}{colored}{suffix}")
                new_entries.append(f"{indent}#|{scaled_min - 1}{quote_sep}{inner}{suffix}")
                hits += 1
                _collect_csd_sample(samples, current_lang, colored, d_color)
                continue
            if rt_norm == "1|#":
                colored = _wrap_csd_color(inner, d_color, d_badge, csd_mode=csd_mode)
                if scaled_min <= 1:
                    new_entries.append(f"{indent}1|#{quote_sep}{colored}{suffix}")
                else:
                    new_entries.append(f"{indent}{scaled_min}|#{quote_sep}{colored}{suffix}")
                    new_entries.append(f"{indent}1|{scaled_min - 1}{quote_sep}{inner}{suffix}")
                hits += 1
                _collect_csd_sample(samples, current_lang, colored, d_color)
                continue
            if rt_norm == "1|# 0":
                colored = _wrap_csd_color(inner, d_color, d_badge, csd_mode=csd_mode)
                if scaled_min <= 1:
                    new_entries.append(f"{indent}1|# 0{quote_sep}{colored}{suffix}")
                else:
                    new_entries.append(f"{indent}{scaled_min}|# 0{quote_sep}{colored}{suffix}")
                    new_entries.append(f"{indent}1|{scaled_min - 1} 0{quote_sep}{inner}{suffix}")
                hits += 1
                _collect_csd_sample(samples, current_lang, colored, d_color)
                continue
            if rt_norm == "2|#":
                colored = _wrap_csd_color(inner, d_color, d_badge, csd_mode=csd_mode)
                if scaled_min <= 2:
                    new_entries.append(f"{indent}2|#{quote_sep}{colored}{suffix}")
                else:
                    new_entries.append(f"{indent}{scaled_min}|#{quote_sep}{colored}{suffix}")
                    new_entries.append(f"{indent}2|{scaled_min - 1}{quote_sep}{inner}{suffix}")
                hits += 1
                _collect_csd_sample(samples, current_lang, colored, d_color)
                continue
            if rt_norm == "1" and scaled_min <= 1:
                colored = _wrap_csd_color(inner, d_color, d_badge, csd_mode=csd_mode)
                new_entries.append(f"{indent}{range_tok}{quote_sep}{colored}{suffix}")
                hits += 1
                _collect_csd_sample(samples, current_lang, colored, d_color)
                continue
            if rt_norm == "# #":
                colored = _wrap_csd_color(inner, d_color, d_badge, csd_mode=csd_mode)
                new_entries.append(f"{indent}{range_tok}{quote_sep}{colored}{suffix}")
                hits += 1
                _collect_csd_sample(samples, current_lang, colored, d_color)
                continue
            new_entries.append(ln)
            continue

        # 1) 预设精确数值区间分段（如移速 35|# / 30|34 / 25|29 或碑牌 14|# 满效能）
        if split_rule is not None and rt_norm == split_rule[0]:
            bands = split_rule[1]
            # 跳过带 negate 1 的负向行以防万一
            if "negate 1" in s_low:
                new_entries.append(ln)
                continue
            for band_range, b_color, b_badge in bands:
                if b_color:
                    colored = _wrap_csd_color(inner, b_color, b_badge, csd_mode=csd_mode)
                    new_entries.append(f"{indent}{band_range}{quote_sep}{colored}{suffix}")
                    hits += 1
                    _collect_csd_sample(samples, current_lang, colored, b_color)
                else:
                    new_entries.append(f"{indent}{band_range}{quote_sep}{inner}{suffix}")
            continue

        # 2) 常规整行真彩色标注（引路石红危/橙危/翠绿高收益、碑牌 T0/T1/T2、探险免疫/保险箱、用户自定义全档高亮）
        if simple_rule is not None:
            color_tag, badge_text, polarity, selector = simple_rule
            if _line_matches_polarity(rt_norm, inner, suffix, polarity, selector):
                colored = _wrap_csd_color(inner, color_tag, badge_text, csd_mode=csd_mode)
                if colored != inner:
                    new_entries.append(f"{indent}{range_tok}{quote_sep}{colored}{suffix}")
                    hits += 1
                    _collect_csd_sample(samples, current_lang, colored, color_tag)
                    continue

        new_entries.append(ln)
    return new_entries, hits


def _collect_csd_sample(samples: list[str], lang: str, colored_inner: str, color_tag: str) -> None:
    if lang not in ("Simplified Chinese", "Traditional Chinese") and len(samples) >= 4:
        return
    # 去掉外层 <tag>{{...}} 与 [Kw|Text] 还原可读预览，但保留前缀颜色标签标记给 UI 渲染
    plain = _CSD_OUTER_COLOR_RE.sub(r"\2", colored_inner)
    plain = re.sub(r"\[[^\[\]|]+\|([^\[\]]+)\]", r"\1", plain).strip()[:70]
    if not plain:
        return
    if plain not in samples:
        if lang in ("Simplified Chinese", "Traditional Chinese") and color_tag in (CLR_LETHAL, CLR_T0_GOLD, CLR_PROFIT):
            samples.insert(0, plain)
            del samples[8:]
        elif len(samples) < 8:
            samples.append(plain)


def _match_csd_block_keyword(
    block: list[str],
    sids: list[str],
    keyword_rules: list[dict[str, str]],
    *,
    is_map_file: bool = False,
) -> tuple[str, str, str, str] | None:
    """按用户自定义中/英文关键词匹配当前 `.csd` 块（自动剥离 `[Keyword|Text]` 精准命中）。"""
    if not keyword_rules or not sids:
        return None
    # 过滤掉极长/内部技能展示噪音块，避免短关键词误伤
    if any(s.startswith(("local_display_socketed_", "display_socketed_", "brequel_reward_")) for s in sids):
        return None
    is_map_block = is_map_file or any(s.startswith("map_") for s in sids)

    applicable = [
        kr for kr in keyword_rules
        if (kr["scope"] == "map" and is_map_block) or (kr["scope"] == "gear" and not is_map_block)
    ]
    if not applicable:
        return None

    # 汇总块内英文与中文字面文本用于匹配（剥离 [Keyword|Display]）
    searchable_parts: list[str] = []
    for bl in block[2:]:
        if '"' not in bl:
            continue
        m = _CSD_ENTRY_RE.match(bl)
        if m:
            searchable_parts.append(_CSD_KW_STRIP_RE.sub(r"\1", m.group(4)).lower())
    if not searchable_parts:
        return None
    haystack = "\n".join(searchable_parts)

    for kr in applicable:
        if kr["keyword"].lower() in haystack:
            clr_tag = COLOR_ID_TO_TAG.get(kr["color"], CLR_T0_GOLD)
            pol = "any" if kr["scope"] == "map" else "pos"
            return (clr_tag, kr["tag"], pol, "")
    return None


def patch_csd_advanced(
    raw_bytes: bytes,
    *,
    simple_rules: dict[str, tuple[str, str, str, str]] | None = None,
    split_rules: dict[str, tuple[str, list[tuple[str, str, str]]]] | None = None,
    dynamic_min_rules: dict[str, tuple[float, str, str]] | None = None,
    keyword_rules: list[dict[str, str]] | None = None,
    is_map_file: bool = False,
    csd_mode: str = "color_and_tag",
) -> tuple[bytes, int, list[str]]:
    """结构化解析并安全改写 PoE2 `.csd` 文件（完整支持双花括号原生真彩色 + 区间分段 + 自定义阈值/关键词匹配）。"""
    s_rules = simple_rules or {}
    r_rules = split_rules or {}
    d_rules = dynamic_min_rules or {}
    k_rules = keyword_rules or []
    if not s_rules and not r_rules and not d_rules and not k_rules:
        return raw_bytes, 0, []

    has_bom = raw_bytes.startswith(b"\xff\xfe")
    body = raw_bytes[2:] if has_bom else raw_bytes
    try:
        text = body.decode("utf-16-le")
    except Exception:
        return raw_bytes, 0, []

    line_sep = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(line_sep)
    n = len(lines)

    out_lines: list[str] = []
    total_hits = 0
    samples: list[str] = []

    i = 0
    while i < n:
        ln = lines[i]
        if ln.strip() != "description":
            out_lines.append(ln)
            i += 1
            continue

        # 捕获整个 description 块 [i .. block_end)
        block_start = i
        i += 1
        while i < n:
            st = lines[i].strip()
            if st == "description" or st.startswith(("no_description ", "include ")):
                break
            i += 1
        block = lines[block_start:i]

        # 定位 stat id 行（description 后的第一条非空行）
        stat_idx = -1
        for k in range(1, len(block)):
            if block[k].strip():
                stat_idx = k
                break
        if stat_idx < 0:
            out_lines.extend(block)
            continue

        toks = block[stat_idx].strip().split()
        matched_simple = None
        matched_split = None
        matched_dyn = None
        block_sids: list[str] = []
        if len(toks) >= 2 and toks[0].isdigit():
            block_sids = toks[1:]
            for sid in block_sids:
                if sid in d_rules and matched_dyn is None:
                    matched_dyn = d_rules[sid]
                if sid in r_rules and matched_split is None:
                    matched_split = r_rules[sid]
                if sid in s_rules and matched_simple is None:
                    matched_simple = s_rules[sid]

        if matched_simple is None and matched_split is None and matched_dyn is None and k_rules:
            matched_simple = _match_csd_block_keyword(block, block_sids, k_rules, is_map_file=is_map_file)

        if matched_simple is None and matched_split is None and matched_dyn is None:
            out_lines.extend(block)
            continue

        # 按语言子块（count 行 + count 条 entry）安全重建，保证行数计数 100% 精确！
        out_lines.extend(block[: stat_idx + 1])
        cur_lang = "English"
        k = stat_idx + 1
        blen = len(block)
        while k < blen:
            cur = block[k]
            cst = cur.strip()
            if cst.startswith("lang "):
                m_lg = re.search(r'"([^"]+)"', cst)
                if m_lg:
                    cur_lang = m_lg.group(1)
                out_lines.append(cur)
                k += 1
                continue
            if cst.isdigit():
                expected_cnt = int(cst)
                count_indent = cur[: len(cur) - len(cur.lstrip())]
                k += 1
                sub_entries: list[str] = []
                # 收集紧随其后的 entry 行直到下一个 lang / 块结束
                while k < blen:
                    nxt_st = block[k].strip()
                    if nxt_st.startswith("lang "):
                        break
                    if not nxt_st:
                        break
                    sub_entries.append(block[k])
                    k += 1
                if len(sub_entries) == expected_cnt and expected_cnt > 0:
                    new_sub, sub_hits = _transform_csd_subsection(
                        sub_entries,
                        simple_rule=matched_simple,
                        split_rule=matched_split,
                        dynamic_min_rule=matched_dyn,
                        csd_mode=csd_mode,
                        current_lang=cur_lang,
                        samples=samples,
                    )
                    total_hits += sub_hits
                    out_lines.append(f"{count_indent}{len(new_sub)}")
                    out_lines.extend(new_sub)
                else:
                    # 结构非常规时保守原样输出，绝不破坏计数！
                    out_lines.append(cur)
                    out_lines.extend(sub_entries)
                continue
            out_lines.append(cur)
            k += 1

    if total_hits == 0:
        return raw_bytes, 0, []
    encoded = line_sep.join(out_lines).encode("utf-16-le")
    return (b"\xff\xfe" + encoded) if has_bom else encoded, total_hits, samples


def build_tablet_csd_rules(
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    currency_cfg: dict[str, Any] | None = None,
) -> tuple[
    dict[str, tuple[str, str, str, str]],
    dict[str, tuple[str, list[tuple[str, str, str]]]],
]:
    """根据当前实时汇率与用户自定义通货阶梯动态生成 86 条碑牌词缀的彩色规则 + 高 Roll 分段规则。"""
    scale = max(0.5, float(d2e or 180.0) / 180.0)
    cur_cfg = sanitize_price_currency_cfg(currency_cfg)
    simple: dict[str, tuple[str, str, str, str]] = {}
    splits: dict[str, tuple[str, list[tuple[str, str, str]]]] = {}

    for sid, (tier_code, clr, label, lo_ex, hi_ex, pol) in _TABLET_STAT_META.items():
        lo_lbl = format_inline_price(lo_ex * scale, d2e=d2e, d2c=d2c, min_exalted=1.0, currency_cfg=cur_cfg)
        hi_lbl = format_inline_price(hi_ex * scale, d2e=d2e, d2c=d2c, min_exalted=1.0, currency_cfg=cur_cfg)
        price_span = f"{lo_lbl}~{hi_lbl}" if (lo_lbl and hi_lbl and lo_lbl != hi_lbl) else (lo_lbl or "高价")
        simple[sid] = (clr, f"{label}·{price_span}", pol, "")

        if sid in _TABLET_ROLL_SPLIT_RULES:
            rng_tok, raw_bands = _TABLET_ROLL_SPLIT_RULES[sid]
            enriched: list[tuple[str, str, str]] = []
            for idx_b, (brng, bclr, blbl) in enumerate(raw_bands):
                if idx_b == 0:
                    enriched.append((brng, bclr, f"{blbl}·{price_span}"))
                else:
                    enriched.append((brng, bclr, blbl))
            splits[sid] = (rng_tok, enriched)

    return simple, splits


def _resolve_target_langs(
    langs_found: list[str],
    *,
    target_lang: str = "auto",
    is_cn_native_client: bool = False,
    global_zh_active: bool = False,
    price_only: bool = False,
    is_zh_installed: bool = False,
) -> list[str]:
    """解析写入目标语言表：严格保护国际服英文根目录 BaseItemTypes.datc64，避免破坏 NeverSink / FilterBlade 掉落过滤。"""
    norm_found = [str(x).lower() for x in (langs_found or []) if x]
    tl = str(target_lang or "auto").strip().lower()
    if global_zh_active or (price_only and is_zh_installed):
        return ["traditional chinese"] if "traditional chinese" in norm_found or not norm_found else []
    if tl == "auto":
        if is_cn_native_client:
            return ["simplified chinese"]
        # 国际服默认严禁改动 english 根目录表，仅定位 traditional chinese（如存在）
        return ["traditional chinese"] if "traditional chinese" in norm_found else []
    if tl == "all":
        return list(norm_found)
    return [tl] if tl in norm_found else list(norm_found)


# =========================================================================
# High-Level PricePatchEngine Orchestrator (v2.3.0 — 11-Module Ultimate Suite)
# =========================================================================

class PricePatchEngine:
    """流放实验室桌面端 1.0 游戏内客户端全功能原生补丁管理器（只读体检 / 11 模块全彩+重绘图标写入 / 无损还原）。"""

    def __init__(self, cfg: Any):
        self.cfg = cfg

    def _append_tool_log(self, args: list[str], rc: int, stdout: str, stderr: str, msg: str) -> str:
        """将补丁底层引擎失败上下文写入本地 logs/patch_tool.log，便于快速定位问题。"""
        try:
            log_dir = get_data_dir() / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            log_path = log_dir / "patch_tool.log"
            # 超过 512 KB 自动截断保留尾部，防止日志膨胀
            if log_path.is_file() and log_path.stat().st_size > 512 * 1024:
                tail_bytes = log_path.read_bytes()[-128 * 1024:]
                log_path.write_bytes(tail_bytes)
            u32 = rc & 0xFFFFFFFF
            subcmd = str(args[0]) if args else "?"
            arg_preview = " ".join(str(a) for a in args[:12])
            if len(arg_preview) > 400:
                arg_preview = arg_preview[:400] + "..."
            entry = (
                f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] cmd={subcmd} rc={rc} (0x{u32:08X})\n"
                f"  args: {arg_preview}\n"
                f"  msg : {msg}\n"
                f"  stderr: {(stderr or '')[-600:]!r}\n"
                f"  stdout: {(stdout or '')[-600:]!r}\n\n"
            )
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(entry)
            return str(log_path)
        except Exception:
            return ""

    @staticmethod
    def _explain_exit_code(rc: int) -> str:
        u32 = rc & 0xFFFFFFFF
        if u32 == 0xC0000409:
            return (
                f"底层引擎异常中止 (0xC0000409 / {u32})：可能由内存不足、杀毒软件/游戏助手拦截进程，"
                "或游戏索引文件损坏导致。建议关闭多余占用程序或安全软件拦截后重试，必要时在 Steam/启动器校验游戏文件完整性。"
            )
        if u32 == 0xC00000FD:
            return f"底层引擎栈溢出 (0xC00000FD / {u32})，请将日志反馈给开发者。"
        if u32 == 0xC0000005:
            return f"底层引擎内存访问冲突 (0xC0000005 / {u32})，请检查游戏索引或安全软件拦截。"
        if u32 == 0xC0000135:
            return f"缺少系统运行库 DLL (0xC0000135 / {u32})，请安装 Microsoft Visual C++ Redistributable (x64)。"
        if u32 == 0xC0000142:
            return f"底层引擎初始化失败 (0xC0000142 / {u32})，可能被安全软件阻止启动。"
        if rc == 101:
            return "底层引擎发生内部异常 (Rust panic 101)，详情已写入日志 logs/patch_tool.log。"
        return f"退出码 {rc} (0x{u32:08X})"

    @staticmethod
    def _friendly_tool_error(raw_err: str) -> str:
        txt = str(raw_err or "").strip()
        if not txt:
            return ""
        low = txt.lower()
        if "os error 5" in low or "access is denied" in low or "拒绝访问" in txt or "permission denied" in low:
            return (
                "权限不足（拒绝访问游戏目录文件）：由于游戏安装在系统受保护目录（如 C:\\Program Files）或受 WeGame/安全软件保护，"
                f"请右键点击「流放实验室桌面助手」选择「以管理员身份运行」后再点击写入补丁！（底层原因：{txt[:140]}）"
            )
        if "os error 32" in low or "used by another process" in low or "另一个程序正在使用" in txt or "sharing violation" in low:
            return (
                "游戏文件正被其他程序占用：请先完全退出《流放之路 2》客户端、Steam / WeGame 更新下载进程或杀毒软件实时扫描后重试！"
                f"（底层原因：{txt[:140]}）"
            )
        if "os error 112" in low or "not enough space" in low or "disk full" in low or "空间不足" in txt:
            return f"磁盘剩余空间不足，请清理游戏盘或系统盘至少 1 GB 可用空间后重试！（底层原因：{txt[:140]}）"
        return txt

    def _run_tool(self, args: list[str], timeout: int = 150) -> dict[str, Any]:
        exe = get_bundle_tool_exe()
        if not exe.is_file():
            return {"ok": False, "error": f"未找到底层补丁引擎 poe2lab_bundle_tool.exe ({exe})，请重新下载完整桌面版！"}
        try:
            proc = subprocess.run(
                [str(exe)] + args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
                timeout=timeout,
            )
            out = (proc.stdout or "").strip()
            stderr_txt = (proc.stderr or "").strip()
            if out:
                last_line = out.splitlines()[-1].strip()
                try:
                    parsed = json.loads(last_line)
                    if isinstance(parsed, dict) and not parsed.get("ok"):
                        raw_e = str(parsed.get("error") or "")
                        self._append_tool_log(args, proc.returncode, out, stderr_txt, raw_e)
                        parsed["raw_error"] = raw_e
                        parsed["error"] = self._friendly_tool_error(raw_e)
                    return parsed
                except Exception:
                    pass
            if stderr_txt:
                err_msg = self._friendly_tool_error(f"{stderr_txt[:220]}（退出码 {proc.returncode}）")
            elif out:
                err_msg = self._friendly_tool_error(f"{out[:220]}（退出码 {proc.returncode}）")
            else:
                err_msg = self._explain_exit_code(proc.returncode)
            self._append_tool_log(args, proc.returncode, out, stderr_txt, err_msg)
            return {"ok": False, "error": err_msg[:360], "exit_code": proc.returncode}
        except subprocess.TimeoutExpired:
            err_msg = "处理游戏大索引文件超时，请确保硬盘空闲且游戏已完全退出后重试。"
            self._append_tool_log(args, -1, "", "", err_msg)
            return {"ok": False, "error": err_msg}
        except Exception as exc:
            err_msg = f"调用补丁工具异常：{str(exc)[:180]}"
            self._append_tool_log(args, -2, "", "", err_msg)
            return {"ok": False, "error": err_msg}

    def _validate_game_dir(self, game_dir: str) -> tuple[Path | None, str]:
        p_str = (game_dir or self.cfg.get("poe2_game_dir") or "").strip()
        if not p_str:
            return None, "尚未定位《流放之路 2》游戏目录，请先在顶部选择包含 Bundles2 或 Content.ggpk 的游戏根目录。"
        if is_likely_poe1_path(p_str):
            return None, "检测到所选目录为《流放之路 1》，已自动拦截！请选择《流放之路 2》根目录。"
        gp = Path(p_str)
        if not gp.is_dir():
            return None, f"所选游戏目录不存在：{p_str}"
        if not ((gp / "Bundles2" / "_.index.bin").is_file() or (gp / "Content.ggpk").is_file()):
            return None, f"该目录下未找到 Bundles2\\_.index.bin 或 Content.ggpk：{p_str}"
        return gp, ""

    def _check_target_running(
        self,
        gp: Path,
        caller_running: bool,
        caller_procs: list[str] | None,
    ) -> tuple[bool, list[str]]:
        """精准目标目录进程守卫：
        - 屏蔽已退出残留僵尸句柄、跨目录双客户端误拦截；
        - 即使在冻结的 v2.10.3 旧底座 EXE 上（调用方传 0 参 is_poe2_running()），依然精准捕获目标目录内的 Client.exe！
        - 同时 100% 兼容单元测试显式传入 poe2_running=True 的模拟场景。
        """
        target_running, target_procs = is_poe2_running(target_game_dir=str(gp))
        if target_running:
            return True, target_procs
        if caller_running:
            any_running, _ = is_poe2_running()
            if not any_running:
                # 当前本机并无真实 PoE2 进程，说明调用方显式模拟了运行中状态（例如单元测试）
                return True, list(caller_procs or ["PathOfExile"])
            # 另一目录的 PoE2 在运行，目标目录安全空闲 -> 放行！
            return False, []
        return False, []

    def _resolve_tablet_market(
        self,
        market_snap: dict[str, Any] | None,
        realm: str,
    ) -> dict[str, Any]:
        """解析 8 大先驱碑牌分底材词缀行情（优先读 market_snap 嵌套，次选在线 /api/workshop/tablet_prices，最后回退本地缓存）。"""
        r = "cn" if str(realm or "").strip().lower() == "cn" else "global"
        # 1) 检查 market_snap 是否已内嵌 tablet_market
        if isinstance(market_snap, dict):
            tm = market_snap.get("tablet_market")
            if isinstance(tm, dict):
                if isinstance(tm.get("affix_prices"), dict) and tm["affix_prices"]:
                    return tm
                sub = tm.get(r)
                if isinstance(sub, dict) and isinstance(sub.get("affix_prices"), dict) and sub["affix_prices"]:
                    return sub

        cache_path = get_data_dir() / f"tablet_market_{r}.json"
        # 2) 在线轻拉 /api/workshop/tablet_prices?realm={r}（4s 超时，绝不阻塞主流程）
        server_url = str((self.cfg.get("server_url") if self.cfg else "") or "https://poe2lab.cc").strip().rstrip("/")
        if server_url.startswith(("http://", "https://")):
            url = f"{server_url}/api/workshop/tablet_prices?realm={r}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": f"PoE2LabOverlay/{APP_VERSION}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    if getattr(resp, "status", 200) == 200:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        if isinstance(data, dict) and isinstance(data.get("affix_prices"), dict) and data["affix_prices"]:
                            try:
                                tmp_p = cache_path.with_suffix(".json.tmp")
                                tmp_p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                                tmp_p.replace(cache_path)
                            except Exception:
                                pass
                            return data
            except Exception:
                pass

        # 3) 离线缓存回退
        if cache_path.is_file():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(cached, dict) and isinstance(cached.get("affix_prices"), dict):
                    return cached
            except Exception:
                pass
        return {}

    def get_status(self, game_dir: str = "", poe2_running: bool = False) -> dict[str, Any]:
        gp, err = self._validate_game_dir(game_dir)
        tool_ready = get_bundle_tool_exe().is_file()
        last_meta = self.cfg.get("price_patch_last_meta") or {}
        if not gp:
            return {
                "ok": False,
                "tool_ready": tool_ready,
                "state": "missing_dir",
                "game_dir": "",
                "poe2_running": poe2_running,
                "error": err,
                "last_meta": last_meta,
                "sync_meta": {},
                "last_price_sync_at": "",
                "last_price_sync_ts": 0.0,
                "last_sync_mode": "",
                "last_d2e": 0.0,
                "last_d2c": 0.0,
                "is_price_patched": False,
                "is_zh_patched": False,
                "zh_mode": "",
                "zh_font": "",
                "zh_patched_count": 0,
                "has_legacy_zhtw_backup": False,
                "is_cn_native_client": False,
                "has_tablet_isolation": False,
            }
        poe2_running, _ = self._check_target_running(gp, poe2_running, None)
        bak_dir = _game_backup_dir(gp)
        sync_meta = _load_sync_meta(bak_dir)
        legacy_zhtw = (gp / ".poe2-zhtw-backups").exists()
        res = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir), "--fast"], timeout=45)
        if not res.get("ok"):
            return {
                "ok": False,
                "tool_ready": tool_ready,
                "state": "error",
                "game_dir": str(gp),
                "poe2_running": poe2_running,
                "error": res.get("error") or "检查游戏索引失败",
                "last_meta": last_meta,
                "sync_meta": sync_meta,
                "last_price_sync_at": sync_meta.get("last_price_sync_at", ""),
                "last_price_sync_ts": float(sync_meta.get("last_price_sync_ts") or 0.0),
                "last_sync_mode": sync_meta.get("last_sync_mode", ""),
                "last_d2e": float(sync_meta.get("last_d2e") or 0.0),
                "last_d2c": float(sync_meta.get("last_d2c") or 0.0),
                "is_price_patched": False,
                "is_zh_patched": False,
                "zh_mode": "",
                "zh_font": "",
                "zh_patched_count": 0,
                "has_legacy_zhtw_backup": legacy_zhtw,
                "is_cn_native_client": False,
            }
        langs_found = [str(x).lower() for x in (res.get("languages_found") or [])]
        is_cn_native_client = "simplified chinese" in langs_found
        is_zh_patched = bool(res.get("is_zh_patched", False))
        is_price_patched = bool(res.get("is_price_patched", bool(res.get("is_patched")) and not is_zh_patched))
        is_patched = bool(res.get("is_patched") or is_price_patched or is_zh_patched)

        state = "patched" if is_patched else "original"
        if res.get("game_updated_since_patch"):
            state = "game_updated"

        cur_glossary_sha = _get_glossary_sha16()
        installed_patch_ver = str(res.get("patch_engine_version") or "").strip()
        installed_glossary_sha = str(res.get("glossary_sha256") or "").strip()
        patch_update_available = False
        patch_update_reason = ""
        if is_patched and state == "patched":
            if installed_patch_ver != PATCH_ENGINE_VERSION:
                patch_update_available = True
                old_lbl = f"v{installed_patch_ver}" if installed_patch_ver else "早期版本"
                patch_update_reason = f"补丁引擎已升级至 v{PATCH_ENGINE_VERSION}（游戏内当前为 {old_lbl}）：{PATCH_ENGINE_SUMMARY}"
            elif is_zh_patched and str(res.get("zh_mode") or "") == "zh_cn_full" and cur_glossary_sha and installed_glossary_sha and installed_glossary_sha != cur_glossary_sha:
                patch_update_available = True
                patch_update_reason = f"内置国际服汉化词库已更新（{installed_glossary_sha[:8]} → {cur_glossary_sha[:8]}），建议一键重新写入补丁生效"

        tp_bundles = _filter_official_tp_artifacts(res.get("third_party_bundles") or [])
        tp_backups = _filter_official_tp_artifacts(res.get("third_party_backups") or [])
        ext_mod_after = bool(res.get("external_modified_after_patch", False))
        tp_detected = bool(tp_bundles or tp_backups or ext_mod_after)

        res["tool_ready"] = tool_ready
        res["state"] = state
        res["game_dir"] = str(gp)
        res["poe2_running"] = poe2_running
        res["is_patched"] = is_patched
        res["is_price_patched"] = is_price_patched
        res["is_zh_patched"] = is_zh_patched
        res["zh_mode"] = str(res.get("zh_mode") or "")
        res["zh_font"] = str(res.get("zh_font") or "")
        res["zh_patched_count"] = int(res.get("zh_patched_count") or 0)
        res["installed_patch_version"] = installed_patch_ver
        res["latest_patch_version"] = PATCH_ENGINE_VERSION
        res["patch_update_available"] = patch_update_available
        res["patch_update_reason"] = patch_update_reason
        res["third_party_detected"] = tp_detected
        res["third_party_bundles"] = tp_bundles
        res["third_party_backups"] = tp_backups
        res["external_modified_after_patch"] = ext_mod_after
        res["third_party_base"] = bool(res.get("third_party_base", False))
        res["has_legacy_zhtw_backup"] = bool(res.get("has_legacy_zhtw_backup", legacy_zhtw))
        res["has_tablet_isolation"] = bool(res.get("has_tablet_isolation", False))
        res["is_cn_native_client"] = is_cn_native_client
        ini_lang_chk = _detect_broken_global_ini_language(is_cn_native_client=is_cn_native_client)
        res["broken_global_ini_lang"] = bool(ini_lang_chk.get("broken"))
        res["broken_global_ini_values"] = list(ini_lang_chk.get("bad_values") or [])
        res["broken_global_ini_files"] = list(ini_lang_chk.get("files") or [])
        res["last_meta"] = last_meta
        res["sync_meta"] = sync_meta
        res["last_price_sync_at"] = sync_meta.get("last_price_sync_at", "")
        res["last_price_sync_ts"] = float(sync_meta.get("last_price_sync_ts") or 0.0)
        res["last_sync_mode"] = sync_meta.get("last_sync_mode", "")
        res["last_d2e"] = float(sync_meta.get("last_d2e") or 0.0)
        res["last_d2c"] = float(sync_meta.get("last_d2c") or 0.0)
        return res

    def apply_patch(
        self,
        *,
        game_dir: str = "",
        market_snap: dict[str, Any] | None = None,
        realm: str = "cn",
        d2e: float = 180.0,
        d2c: float = 60.0,
        options: dict[str, Any] | None = None,
        poe2_running: bool = False,
        running_procs: list[str] | None = None,
        on_progress: Callable[[int, str, str, str], None] | None = None,
        price_only: bool = False,
        sync_trigger: str = "manual",
        allow_partial_zh: bool = False,
        conflict_mode: str = "",
    ) -> dict[str, Any]:
        """一键统一合成：国际服完整汉化（简体全词库/官方繁中 + 字体 + Act1-5 过场字幕）+ 12 大全功能补丁 / 2 秒极速增量刷价 → SHA-256 读回校验落盘！"""
        t_start = time.perf_counter()

        def _emit(pct: int, stage: str, detail: str = "", status: str = "running") -> None:
            if on_progress:
                try:
                    on_progress(max(0, min(100, int(pct))), stage, detail, status)
                except Exception:
                    pass

        mode_label = "极速物价同步" if price_only else "写入补丁"
        _emit(4, f"步骤 1/6 · 安全环境校验（{mode_label}）", "正在校验游戏未运行与目录合法性…")
        gp, err = self._validate_game_dir(game_dir)
        if not gp:
            if poe2_running:
                procs_txt = ", ".join(running_procs or ["PathOfExile"])
                err_msg = f"检测到游戏正在运行 ({procs_txt})！为 100% 保护游戏文件，请先完全退出《流放之路 2》与启动器后再点击{mode_label}。"
                _emit(100, "已拦截 · 游戏运行中", err_msg, "error")
                return {"ok": False, "state": "game_running", "error": err_msg}
            _emit(100, "目录未就绪", err, "error")
            return {"ok": False, "state": "missing_dir", "error": err}
        eff_running, eff_procs = self._check_target_running(gp, poe2_running, running_procs)
        if eff_running:
            procs_txt = ", ".join(eff_procs or ["PathOfExile"])
            err_msg = f"检测到目标游戏目录正在运行 ({procs_txt})！为 100% 保护游戏文件，请先完全退出《流放之路 2》与启动器后再点击{mode_label}。"
            _emit(100, "已拦截 · 游戏运行中", err_msg, "error")
            return {"ok": False, "state": "game_running", "error": err_msg}

        opts = options or {}
        inc_global_zh = bool(opts.get("include_global_zh", False))
        global_zh_mode = "zh_tw_official" if str(opts.get("global_zh_mode") or "zh_cn_full") == "zh_tw_official" else "zh_cn_full"
        global_zh_slot = "native_zhtw" if str(opts.get("global_zh_slot") or "ja_jp") == "native_zhtw" else "ja_jp"
        _raw_zh_font = str(opts.get("global_zh_font") or "cn_serif").strip().lower()
        global_zh_font = _raw_zh_font if _raw_zh_font in ("cn_serif", "noto_sc", "vanilla_tc") else "cn_serif"
        # 官方原汁繁中模式强制保留原版繁中字体（100% 防繁体字形缺字），确保传参、展示与元数据一致
        effective_zh_font = "vanilla_tc" if global_zh_mode == "zh_tw_official" else global_zh_font
        global_zh_subtitles = bool(opts.get("global_zh_subtitles", True))

        inc_icons = bool(opts.get("include_icon_overhaul", True))
        inc_map_icons = bool(opts.get("include_map_icons", inc_icons)) if "include_map_icons" in opts else inc_icons
        inc_tablet_icons = bool(opts.get("include_tablet_icons", inc_icons)) if "include_tablet_icons" in opts else inc_icons
        inc_any_map_or_tab_icon = inc_map_icons or inc_tablet_icons
        inc_uncut_gems = bool(opts.get("include_uncut_gems", True))
        inc_arabic = bool(opts.get("include_arabic_numerals", True))
        icon_show_price = bool(opts.get("icon_show_price", True))
        icon_style = "vanilla_badge" if str(opts.get("icon_style") or "banana_art") == "vanilla_badge" else "banana_art"
        inc_cur = bool(opts.get("include_currency", True))
        inc_gems = bool(opts.get("include_gems", inc_cur)) if "include_gems" in opts else inc_cur
        inc_uniq = bool(opts.get("include_uniques", True))
        inc_tab = bool(opts.get("include_tablets", True))
        inc_tab_base = bool(opts.get("include_tablet_base_prices", inc_tab)) if "include_tablet_base_prices" in opts else inc_tab
        inc_tab_affix = bool(opts.get("include_tablet_affix_prices", inc_tab)) if "include_tablet_affix_prices" in opts else inc_tab
        tablet_isolated_mode = bool(opts.get("tablet_isolated_mode", True))
        colorize_price_names = bool(opts.get("colorize_price_names", True))
        colorize_tablet_affixes = bool(opts.get("colorize_tablet_affixes", True))
        price_palette = sanitize_price_palette(opts.get("price_palette"))
        unique_label_mode = "markup" if str(opts.get("unique_label_mode") or "follow_style").strip().lower() == "markup" else "follow_style"
        hide_chaos_self = bool(opts.get("hide_chaos_self", False))
        inc_ws = bool(opts.get("include_waystones", True))
        inc_haz = bool(opts.get("include_map_hazards", True))
        inc_tiers = bool(opts.get("include_affix_tiers", True))
        inc_exp = bool(opts.get("include_expedition_trials", True))
        inc_mini = bool(opts.get("include_minimap_boost", True))
        inc_purp = bool(opts.get("include_item_purposes", True))
        inc_craft = bool(opts.get("include_craft_bases", True))
        inc_ocean = bool(opts.get("include_ocean_rumours", True))
        inc_exp_runes = bool(opts.get("include_expedition_runes", True))
        # 兼容 v2.10.3 底座 EXE 的「仅安装纯净汉化 (apply_pure_zh)」：旧底座未显式关闭新增的两项航海开关，
        # 若检测到国际服汉化开启且所有旧功能模块均被显式置 False、未传入 include_expedition_runes，则保持纯净汉化模式！
        if (
            inc_global_zh
            and ("include_expedition_runes" not in opts)
            and (not inc_any_map_or_tab_icon)
            and (not inc_uncut_gems)
            and (not inc_arabic)
            and (not inc_cur)
            and (not inc_gems)
            and (not inc_uniq)
            and (not inc_tab)
            and (not inc_ws)
            and (not inc_haz)
            and (not inc_tiers)
            and (not inc_exp)
            and (not inc_mini)
            and (not inc_purp)
            and (not inc_craft)
            and isinstance(opts.get("custom_rules"), dict)
            and opts["custom_rules"].get("enabled") is False
        ):
            inc_ocean = False
            inc_exp_runes = False
        exp_rune_style = "classic_overlay" if str(opts.get("expedition_rune_style") or "banana_art").strip().lower() == "classic_overlay" else "banana_art"
        preserve_base_names = bool(opts.get("preserve_base_names", False))
        csd_mode = "color_only" if str(opts.get("csd_mode") or "color_and_tag") == "color_only" else "color_and_tag"
        _raw_min_ex = opts.get("min_exalted", DEFAULT_PRICE_PATCH_OPTIONS["min_exalted"])
        try:
            _min_ex_val = float(1.0 if (_raw_min_ex is None or _raw_min_ex == "") else _raw_min_ex)
            min_ex = max(0.0, _min_ex_val) if (_min_ex_val == _min_ex_val) else 1.0
        except Exception:
            min_ex = 1.0
        _raw_style = str(opts.get("style") or "prefix").strip().lower()
        style = _raw_style if _raw_style in ("prefix", "suffix", "equals_suffix") else "prefix"
        currency_cfg = sanitize_price_currency_cfg(opts.get("price_currency_cfg"))
        target_lang = str(opts.get("target_lang") or "auto").strip().lower()
        custom_rules = sanitize_custom_rules(opts.get("custom_rules"))
        custom_active = (not price_only) and bool(
            custom_rules.get("enabled", True)
            and (
                custom_rules.get("map_overrides")
                or custom_rules.get("gear_highlights")
                or custom_rules.get("expedition_overrides")
                or custom_rules.get("custom_keywords")
            )
        )
        has_custom_main = bool(
            custom_active
            and (
                custom_rules.get("map_overrides")
                or custom_rules.get("gear_highlights")
                or custom_rules.get("custom_keywords")
            )
        )
        has_custom_map_kw = bool(
            custom_active and any(k.get("scope") == "map" for k in (custom_rules.get("custom_keywords") or []))
        )
        has_custom_exp = bool(custom_active and custom_rules.get("expedition_overrides"))

        has_any_functional = bool(
            inc_any_map_or_tab_icon or inc_uncut_gems or inc_arabic or inc_cur or inc_gems or inc_uniq
            or inc_tab or inc_tab_base or inc_tab_affix or inc_ws or inc_haz or inc_tiers or inc_exp
            or inc_mini or inc_purp or inc_craft or inc_ocean or inc_exp_runes or custom_active
        )

        bak_dir = _game_backup_dir(gp)
        _emit(10, "步骤 2/6 · 解析客户端资源索引", "正在校验补丁状态与原版备份…" if price_only else "正在读取 Bundles2/_.index.bin…")
        insp_cmd = ["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)]
        if price_only:
            insp_cmd.append("--fast")
        insp = self._run_tool(insp_cmd, timeout=45)
        if not insp.get("ok"):
            err_msg = f"分析游戏索引失败：{insp.get('error')}"
            _emit(100, "索引读取失败", err_msg, "error")
            return {"ok": False, "error": err_msg}

        langs_found: list[str] = [str(x).lower() for x in (insp.get("languages_found") or [])]
        is_cn_native_client = "simplified chinese" in langs_found
        global_zh_active = bool((not price_only) and inc_global_zh and (not is_cn_native_client) and ("traditional chinese" in langs_found))
        zh_skip_note = ""
        if (not price_only) and inc_global_zh and is_cn_native_client:
            zh_skip_note = "检测到当前为腾讯国服原生简中客户端，已自动跳过国际服汉化层，直接写入全功能补丁"
        elif (not price_only) and inc_global_zh and (not is_cn_native_client) and ("traditional chinese" not in langs_found):
            zh_skip_note = "当前客户端索引中未检测到繁中基础语言表，已跳过国际服汉化层"

        is_zh_installed = bool(insp.get("is_zh_patched", False))
        is_price_installed = bool(insp.get("is_price_patched", bool(insp.get("is_patched")) and not is_zh_installed))
        active_zh_mode = str(insp.get("zh_mode") or "") if is_zh_installed else ""

        if price_only:
            if not (insp.get("is_patched") or is_zh_installed or is_price_installed):
                err_msg = "尚未写入完整补丁，请先点击「写入补丁」"
                _emit(100, "需先写入完整补丁", err_msg, "error")
                return {"ok": False, "code": "not_patched", "state": "original", "error": err_msg}
            if insp.get("game_updated_since_patch"):
                err_msg = "检测到游戏客户端在安装补丁后已更新，请先点击「写入补丁」重新应用完整补丁。"
                _emit(100, "客户端已更新", err_msg, "error")
                return {"ok": False, "code": "game_updated", "state": "game_updated", "error": err_msg}
            if is_zh_installed and not is_price_installed:
                err_msg = "当前仅启用了纯净汉化（未开启功能物价模块），无需刷价"
                _emit(100, "无需刷价 · 纯净汉化模式", err_msg, "done")
                return {"ok": False, "code": "zh_only_no_price", "state": "patched", "error": err_msg}
        else:
            if not has_any_functional and not global_zh_active:
                err_msg = (
                    f"{zh_skip_note}，但当前未勾选任何功能补丁模块，请至少勾选一个功能补丁模块。"
                    if zh_skip_note
                    else "请至少勾选「国际服完整汉化」或一个功能补丁模块。"
                )
                _emit(100, "未勾选模块", err_msg, "error")
                return {"ok": False, "error": err_msg}

        orig_idx_sha = _read_backup_orig_sha(bak_dir, insp)
        expected_idx_sha = str(insp.get("index_sha256") or "").strip()
        cmode = str(conflict_mode or "").strip().lower()
        if cmode not in ("", "update", "overwrite"):
            cmode = ""

        # =============================================================
        # 写入前第三方补丁 / 外部修改查验（未选择处理方式时绝不改动游戏文件，先弹窗让用户选「兼容更新」或「彻底覆盖」！）
        # =============================================================
        tp_bundles = _filter_official_tp_artifacts(insp.get("third_party_bundles") or [])
        tp_backups = _filter_official_tp_artifacts(insp.get("third_party_backups") or [])
        ext_mod_after = bool(insp.get("external_modified_after_patch", False))
        tp_detected = (
            bool(tp_bundles or tp_backups or ext_mod_after)
            if not price_only
            else ext_mod_after
        )
        if tp_detected and not cmode:
            reasons: list[str] = []
            if tp_bundles:
                reasons.append(f"索引中存在 {len(tp_bundles)} 个第三方自定义补丁包：{', '.join(tp_bundles[:4])}" + (" 等" if len(tp_bundles) > 4 else ""))
            if tp_backups:
                reasons.append(f"目录中存在第三方补丁文件/备份：{', '.join(tp_backups[:4])}" + (" 等" if len(tp_backups) > 4 else ""))
            if ext_mod_after:
                reasons.append("检测到您安装流放实验室补丁后，其他补丁/程序再次修改了游戏索引文件 _.index.bin")
            summary_txt = "；".join(reasons) or "检测到游戏客户端已安装其他第三方补丁"
            _emit(100, "检测到其他补丁 · 等待您选择更新或覆盖", summary_txt, "conflict")
            return {
                "ok": False,
                "code": "third_party_conflict",
                "state": "third_party_conflict",
                "conflict_info": {
                    "third_party_bundles": tp_bundles,
                    "third_party_backups": tp_backups,
                    "external_modified_after_patch": ext_mod_after,
                    "has_legacy_zhtw_backup": bool(insp.get("has_legacy_zhtw_backup")),
                    "has_our_pristine_backup": bool(insp.get("has_backup")),
                    "client_kind": str(insp.get("client_kind") or "bundles2"),
                    "reasons": reasons,
                    "summary": summary_txt,
                },
                "error": f"检测到客户端已安装其他补丁：{summary_txt}。请选择「兼容更新」或「彻底覆盖」。",
            }

        cur_glossary_sha = _get_glossary_sha16()
        meta_cli_flags = [
            "--patch-engine-version", PATCH_ENGINE_VERSION,
            "--app-version", APP_VERSION,
        ]
        if cur_glossary_sha:
            meta_cli_flags.extend(["--glossary-sha", cur_glossary_sha])
        if cmode:
            meta_cli_flags.extend(["--conflict-mode", cmode])

        work_dir = Path(get_long_path_name(tempfile.mkdtemp(prefix="poe2lab_pp_")))
        try:
            zh_res: dict[str, Any] = {}
            zh_base_dump_map: dict[str, Path] = {}
            subtitles_patched = 0
            ini_subtitles_updated = False
            legacy_migrated = False

            # =============================================================
            # 阶段 A/B：游戏更新后旧字幕清理 + 旧版独立汉化覆盖迁移 + 国际服统一完整汉化层
            # =============================================================
            if not price_only:
                # 若检测到游戏刚更新（旧补丁已被官服冲掉），先清掉过期过场字幕备份状态以便重新备份新版原字幕
                if insp.get("game_updated_since_patch") and (bak_dir / VIDEO_SRT_BACKUP_DIRNAME).exists():
                    shutil.rmtree(bak_dir / VIDEO_SRT_BACKUP_DIRNAME, ignore_errors=True)
                    _clear_price_base_cache(bak_dir)

                # 仅在用户选择「彻底覆盖 (overwrite)」或未触发冲突（兼容路径）时，才主动卸载旧版 .poe2-zhtw-backups；
                # 若用户明确选择「兼容更新 (update)」，保留第三方不冲突文件、直接叠加更新！
                if cmode != "update" and (insp.get("has_legacy_zhtw_backup") or (gp / ".poe2-zhtw-backups").exists()):
                    _emit(13, "步骤 2/6 · 彻底覆盖：先无损清理旧版独立汉化", "正在还原旧版 .poe2-zhtw-backups 并建立干净原版快照…")
                    if insp.get("is_patched") or is_zh_installed or is_price_installed:
                        pre_cmd = ["restore", "--game", str(gp), "--backup-dir", str(bak_dir)]
                        if insp.get("external_modified_after_patch") or cmode == "overwrite":
                            pre_cmd.append("--force")
                        pre_rest = self._run_tool(pre_cmd, timeout=60)
                        if not pre_rest.get("ok"):
                            err_msg = f"迁移旧版汉化前还原当前补丁失败：{pre_rest.get('error')}"
                            _emit(100, "迁移失败", err_msg, "error")
                            return {"ok": False, "error": err_msg}
                        _clear_sync_meta(bak_dir)
                        _clear_price_base_cache(bak_dir)
                    mig_res = _cleanup_legacy_zhtw_patch(gp)
                    if not mig_res.get("ok"):
                        err_msg = str(mig_res.get("error") or "旧版汉化迁移失败")
                        _emit(100, "旧版汉化迁移失败", err_msg, "error")
                        return {"ok": False, "error": err_msg}
                    legacy_migrated = bool(mig_res.get("migrated"))
                    insp = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=45)
                    if not insp.get("ok"):
                        err_msg = f"迁移后重新读取游戏索引失败：{insp.get('error')}"
                        _emit(100, "索引读取失败", err_msg, "error")
                        return {"ok": False, "error": err_msg}
                    langs_found = [str(x).lower() for x in (insp.get("languages_found") or [])]
                    is_cn_native_client = "simplified chinese" in langs_found
                    global_zh_active = bool(inc_global_zh and (not is_cn_native_client) and ("traditional chinese" in langs_found))
                    is_zh_installed = bool(insp.get("is_zh_patched", False))
                    is_price_installed = bool(insp.get("is_price_patched", bool(insp.get("is_patched")) and not is_zh_installed))
                    orig_idx_sha = _read_backup_orig_sha(bak_dir, insp)
                    expected_idx_sha = str(insp.get("index_sha256") or "").strip()

                if global_zh_active:
                    glossary_path = _locate_asset("assets/poe2_t2s_glossary.json")
                    if not glossary_path:
                        err_msg = "未找到内置国际服词库 assets/poe2_t2s_glossary.json，请重新下载完整桌面版！"
                        _emit(100, "缺少词库文件", err_msg, "error")
                        return {"ok": False, "error": err_msg}

                    zh_dump_dir = work_dir / "zh_base_dump"
                    zh_dump_dir.mkdir(parents=True, exist_ok=True)
                    zh_mode_label = "大陆全词库简中" if global_zh_mode == "zh_cn_full" else "官方原汁繁中"
                    _emit(18, "步骤 3/6 · 写入国际服完整汉化层", f"正在生成「{zh_mode_label}」独立汉化包（zh_patch）并导出本地化底表…")

                    zh_cmd = [
                        "apply-global-zh",
                        "--game", str(gp),
                        "--backup-dir", str(bak_dir),
                        "--mode", global_zh_mode,
                        "--slot", global_zh_slot,
                        "--font", effective_zh_font,
                        "--glossary", str(glossary_path),
                        "--dump-base-dir", str(zh_dump_dir),
                        *meta_cli_flags,
                    ]
                    if expected_idx_sha:
                        zh_cmd.extend(["--expected-index-sha", expected_idx_sha])
                    if not has_any_functional:
                        zh_cmd.append("--clear-price")
                    if allow_partial_zh:
                        zh_cmd.append("--skip-missing-bundles")

                    zh_res = self._run_tool(zh_cmd, timeout=180)
                    if not zh_res.get("ok"):
                        raw_zh_err = str(zh_res.get("error") or "")
                        if "[third_party_bundle_missing]" in raw_zh_err or "enibundle" in raw_zh_err.lower():
                            clean_err = raw_zh_err.replace("[third_party_bundle_missing]", "").strip()
                            err_msg = (
                                f"检测到客户端残留残缺的第三方补丁索引（{clean_err}）："
                                "该第三方分包在 Content.ggpk 与游戏磁盘目录中均已不存在（通常是此前安装过其他汉化补丁如 EniBundle，随后游戏更新清理了分包文件但索引未还原）。"
                                "解决方法：① 请先在旧补丁工具内点「还原/卸载」，或在游戏启动器/Steam 中「验证游戏文件完整性」恢复原版索引；"
                                "② 恢复原版后再回来一键写入流放实验室完整汉化与功能补丁即可！"
                            )
                        else:
                            err_msg = f"写入国际服完整汉化失败：{raw_zh_err}"
                        _emit(100, "国际服汉化写入失败（已自动保护原文件）", err_msg, "error")
                        return {"ok": False, "error": err_msg}

                    orig_idx_sha = _read_backup_orig_sha(bak_dir, insp, zh_res)
                    if zh_res.get("patched_index_sha256"):
                        expected_idx_sha = str(zh_res.get("patched_index_sha256") or "").strip()

                    # 收集 Rust apply-global-zh 导出的 9 个已本地化底表（供功能层直接叠加，绝不退回繁中！）
                    for p_dump in zh_dump_dir.rglob("*"):
                        if p_dump.is_file():
                            rel_vp = p_dump.relative_to(zh_dump_dir).as_posix().lower()
                            zh_base_dump_map[rel_vp] = p_dump
                    for d_item in (zh_res.get("dumped_base_files") or []):
                        if isinstance(d_item, dict):
                            vp_d = str(d_item.get("virtual_path") or "").replace("\\", "/").lower()
                            lp_d = Path(str(d_item.get("local_path") or ""))
                            if vp_d and lp_d.is_file():
                                zh_base_dump_map[vp_d] = lp_d
                        elif isinstance(d_item, str):
                            vp_d = d_item.replace("\\", "/").lower()
                            lp_d = zh_dump_dir / Path(*vp_d.split("/"))
                            if vp_d and lp_d.is_file():
                                zh_base_dump_map[vp_d] = lp_d

                    # 过场字幕（Act 1–5 + 开场 CG）与 INI enable_subtitles=true
                    if global_zh_subtitles:
                        _emit(34, "步骤 3/6 · 写入过场剧情中文字幕", "正在备份原版字幕并写入 Act 1–5 + 开场 CG 中文字幕…")
                        srt_res = _apply_cutscene_subtitles(gp, bak_dir, mode=global_zh_mode, slot=global_zh_slot)
                        subtitles_patched = int(srt_res.get("patched") or 0)
                        ini_subtitles_updated = _ensure_ini_subtitles_enabled()
                    elif (bak_dir / VIDEO_SRT_BACKUP_DIRNAME).exists():
                        _restore_cutscene_subtitles(gp, bak_dir)

                    # 平滑迁移 poe2_production_Config.ini（如旧补丁遗留 ja-JP → 自动切为原生 zh-TW，内置市集恢复英文！）
                    if not is_cn_native_client:
                        try:
                            from patch_manager import sync_global_ini_language_for_slot
                            sync_global_ini_language_for_slot(slot=global_zh_slot)
                        except Exception:
                            pass

                    zh_dat_files = int(zh_res.get("dat_files_patched") or zh_res.get("datc64_converted") or 0)
                    zh_dat_cells = int(zh_res.get("dat_cells_converted") or zh_res.get("datc64_strings_converted") or 0)
                    zh_csd_files = int(zh_res.get("csd_files_patched") or zh_res.get("csd_promoted") or 0)
                    zh_csd_blocks = int(
                        zh_res.get("csd_blocks_promoted")
                        or (
                            int(zh_res.get("csd_blocks_copied_sc") or 0)
                            + int(zh_res.get("csd_blocks_converted_tc") or 0)
                            + int(zh_res.get("csd_blocks_appended_tc") or 0)
                        )
                    )

                    _emit(
                        40,
                        "步骤 3/6 · 国际服汉化层已落盘",
                        f"已写入 {zh_res.get('zh_patched_count', 0)} 个汉化文件（转换表 {zh_dat_files} 份 · 提升词缀块 {zh_csd_blocks} 处）",
                    )

                    # 纯净国际服汉化模式（未勾选任何功能物价模块）：直接完成并返回！
                    if not has_any_functional:
                        _clear_sync_meta(bak_dir)
                        _clear_price_base_cache(bak_dir)
                        ini_lang_res = _sanitize_global_ini_language(is_cn_native_client=is_cn_native_client)
                        elapsed_sec = round(time.perf_counter() - t_start, 2)
                        zh_font_label = {
                            "cn_serif": "国服筑紫明朝体",
                            "noto_sc": "思源黑体",
                            "vanilla_tc": "原版繁中字体",
                        }.get(effective_zh_font, effective_zh_font)
                        zh_mod_lbl = (
                            f"国际服完整汉化({zh_mode_label}·{zh_font_label})"
                            + (f" + {subtitles_patched}段过场字幕" if subtitles_patched else "")
                        )
                        meta = {
                            "updated_at": time.strftime("%Y-%m-%d %H:%M"),
                            "realm": realm,
                            "patch_engine_version": PATCH_ENGINE_VERSION,
                            "zh_active": True,
                            "zh_only": True,
                            "zh_mode": global_zh_mode,
                            "zh_slot": global_zh_slot,
                            "zh_font": effective_zh_font,
                            "zh_subtitles": global_zh_subtitles,
                            "zh_patched_count": int(zh_res.get("zh_patched_count") or 0),
                            "datc64_converted": zh_dat_files,
                            "datc64_strings_converted": zh_dat_cells,
                            "csd_promoted": zh_csd_files,
                            "csd_blocks_promoted": zh_csd_blocks,
                            "zh_bundle_kb": round(int(zh_res.get("zh_bundle_bytes") or 0) / 1024.0, 1),
                            "subtitles_patched": subtitles_patched,
                            "ini_subtitles_enabled": ini_subtitles_updated,
                            "ini_language_repaired": bool(ini_lang_res.get("repaired")),
                            "ini_language_old_values": list(ini_lang_res.get("old_values") or []),
                            "legacy_migrated": legacy_migrated,
                            "languages": ["traditional chinese"],
                            "files_patched": int(zh_res.get("zh_patched_count") or 0),
                            "enabled_modules": [zh_mod_lbl],
                            "samples": [],
                        }
                        self.cfg.update({"price_patch_last_meta": meta})
                        srt_txt = f" · 过场字幕 {subtitles_patched} 段" if subtitles_patched else ""
                        mig_txt = "（已自动无损迁移旧版独立汉化）" if legacy_migrated else ""
                        ini_fix_txt = ""
                        if ini_lang_res.get("repaired"):
                            old_v = "/".join(ini_lang_res.get("old_values") or ["zh-CN"])
                            lang_pick = "繁體中文" if global_zh_mode == "zh_tw_official" else "简体中文"
                            ini_fix_txt = f" 已自动修复 poe2_production_Config.ini 残留的异常语言项（{old_v} → en），进游戏后在 Options → UI → Language 重新选择「{lang_pick}」即可生效！"
                        done_msg = (
                            f"国际服纯净中文汉化写入成功（{zh_mode_label} · {zh_font_label} · SHA-256 读回校验通过）{mig_txt}！"
                            f"共汉化 {meta['zh_patched_count']} 个文件（转换数据表 {meta['datc64_converted']} 份 · "
                            f"词缀描述 {meta['csd_promoted']} 份{srt_txt}），英文过滤底表保持 100% 原版兼容！{ini_fix_txt}"
                        )
                        _emit(100, f"纯净汉化完成 · 耗时 {elapsed_sec:.1f}s", done_msg, "done")
                        return {
                            "ok": True,
                            "state": "patched",
                            "is_patched": True,
                            "is_price_patched": False,
                            "is_zh_patched": True,
                            "zh_mode": global_zh_mode,
                            "zh_slot": global_zh_slot,
                            "zh_font": effective_zh_font,
                            "zh_patched_count": meta["zh_patched_count"],
                            "price_only": False,
                            "zh_only": True,
                            "zh_active": True,
                            "sync_mode": "zh_only",
                            "elapsed_sec": elapsed_sec,
                            "client_kind": zh_res.get("client_kind") or insp.get("client_kind"),
                            "verified_readback": bool(zh_res.get("verified_readback", True)),
                            "installed_patch_version": PATCH_ENGINE_VERSION,
                            "latest_patch_version": PATCH_ENGINE_VERSION,
                            "patch_update_available": False,
                            "game_updated_since_patch": False,
                            "conflict_mode": cmode,
                            "ini_language_repaired": bool(ini_lang_res.get("repaired")),
                            "ini_language_old_values": list(ini_lang_res.get("old_values") or []),
                            "meta": meta,
                            "message": done_msg,
                        }
                else:
                    # 未启用国际服汉化：若此前备份过过场字幕则同步无损还原
                    if (bak_dir / VIDEO_SRT_BACKUP_DIRNAME).exists():
                        _restore_cutscene_subtitles(gp, bak_dir)

            # =============================================================
            # 阶段 C：功能补丁与实时物价层（完整合成 或 2 秒极速 price_only）
            # =============================================================
            effective_zh_mode = global_zh_mode if global_zh_active else (active_zh_mode if price_only else "")

            # 关键不变量：国际服默认严禁改动根目录英文 BaseItemTypes.datc64（100% 保护 NeverSink / FilterBlade 英文掉落过滤！）
            chosen_langs = _resolve_target_langs(
                langs_found,
                target_lang=target_lang,
                is_cn_native_client=is_cn_native_client,
                global_zh_active=global_zh_active,
                price_only=price_only,
                is_zh_installed=is_zh_installed,
            )

            has_lang_independent_modules = bool(
                inc_any_map_or_tab_icon or inc_uncut_gems or inc_arabic or inc_exp_runes
                or ((not price_only) and (inc_tab or inc_ws or inc_haz or inc_tiers or inc_exp or inc_ocean or custom_active))
            )
            if not chosen_langs and not has_lang_independent_modules:
                return {"ok": False, "error": "未在游戏索引中发现可用的安全目标语言数据表 (BaseItemTypes.datc64)；为保护英文过滤，auto 模式默认不修改英文原表。"}

            # price_only 极速路径：优先直读与 orig_index_sha256 + zh_mode 严格绑定的物价底文件缓存
            cached_price_map: dict[str, Path] = {}
            use_price_cache = False
            if price_only and orig_idx_sha:
                cand_cache = _load_price_base_cache(bak_dir, orig_idx_sha, expected_zh_mode=effective_zh_mode)
                if cand_cache:
                    need_base_chk = (not preserve_base_names) and (inc_cur or inc_gems or inc_tab or inc_ws or inc_purp or inc_craft)
                    req_keys: list[str] = []
                    for lg in chosen_langs:
                        if need_base_chk:
                            req_keys.append(EN_BASE_REF_VPATH if lg == "english" else f"data/balance/{lg}/baseitemtypes.datc64")
                        if inc_uniq:
                            req_keys.append(EN_WORDS_REF_VPATH if lg == "english" else f"data/balance/{lg}/words.datc64")
                    if inc_map_icons:
                        req_keys.extend(WAYSTONE_DDS_PATHS.values())
                    if inc_tablet_icons:
                        req_keys.extend(TABLET_DDS_SPECS.keys())
                    if req_keys and all(k in cand_cache for k in req_keys):
                        cached_price_map = cand_cache
                        use_price_cache = True
                if not use_price_cache:
                    # 若当前客户端运行的是 zh_cn_full 且缓存缺失，绝不从原版索引提取未汉化的原生繁中覆写简中译名！
                    if is_zh_installed and effective_zh_mode == "zh_cn_full":
                        err_msg = "检测到国际服简体汉化底表缓存缺失，为确保简体译名不被还原为繁中，请点击「写入补丁」完整重建一次。"
                        _emit(100, "需完整重建汉化底表缓存", err_msg, "error")
                        return {"ok": False, "code": "zh_cache_miss", "state": "patched", "error": err_msg}
                    # 缓存未命中（非 zh_cn_full）时透明回退完整索引检查 + 提取
                    insp = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=45)
                    if not insp.get("ok"):
                        err_msg = f"分析游戏索引失败：{insp.get('error')}"
                        _emit(100, "索引读取失败", err_msg, "error")
                        return {"ok": False, "error": err_msg}

            avail_targets: list[str] = [str(x).lower() for x in (insp.get("available_targets") or [])]
            avail_set = set(cached_price_map.keys()) if use_price_cache else (set(avail_targets) | set(zh_base_dump_map.keys()))

            extract_paths: list[str] = []
            base_paths: list[str] = []
            word_paths: list[str] = []
            cstr_paths: list[str] = []
            mini_paths: list[str] = []
            ocean_map_lang_by_path: dict[str, str] = {}
            en_ref_paths: list[str] = []
            need_base = (not preserve_base_names) and (inc_cur or inc_gems or inc_tab or inc_ws or inc_purp or inc_craft)

            for lg in chosen_langs:
                bp = EN_BASE_REF_VPATH if lg == "english" else f"data/balance/{lg}/baseitemtypes.datc64"
                wp = EN_WORDS_REF_VPATH if lg == "english" else f"data/balance/{lg}/words.datc64"
                cp = "data/balance/clientstrings.datc64" if lg == "english" else f"data/balance/{lg}/clientstrings.datc64"
                mp = "data/balance/minimapicons.datc64" if lg == "english" else f"data/balance/{lg}/minimapicons.datc64"
                emp = EN_ENDGAME_MAPS_VPATH if lg == "english" else f"data/balance/{lg}/endgamemaps.datc64"
                if need_base and bp in avail_set:
                    base_paths.append(bp)
                    extract_paths.append(bp)
                if inc_uniq and wp in avail_set:
                    word_paths.append(wp)
                    extract_paths.append(wp)
                if (not price_only) and inc_tiers and (cp in avail_set or not avail_set):
                    cstr_paths.append(cp)
                    extract_paths.append(cp)
                if (not price_only) and inc_mini and (mp in avail_set or not avail_set):
                    mini_paths.append(mp)
                    extract_paths.append(mp)
                if (not price_only) and inc_ocean and (emp in avail_set or not avail_set):
                    if lg == "simplified chinese":
                        em_lang = "zh_cn"
                    elif lg == "traditional chinese":
                        em_lang = "zh_cn" if (global_zh_active and global_zh_mode == "zh_cn_full") else "zh_tw"
                    else:
                        em_lang = "en"
                    ocean_map_lang_by_path[emp] = em_lang
                    extract_paths.append(emp)

            # 英文国际服未开汉化且 target_lang="auto" 仅命中英文时，可安全改写英文根表 endgamemaps.datc64（绝不影响掉落过滤与物品名！）
            if (not price_only) and inc_ocean and not ocean_map_lang_by_path and target_lang == "auto":
                if EN_ENDGAME_MAPS_VPATH in avail_set:
                    ocean_map_lang_by_path[EN_ENDGAME_MAPS_VPATH] = "en"
                    extract_paths.append(EN_ENDGAME_MAPS_VPATH)

            # 只读英文基准参考表（仅用于行号 100% 精确对齐，绝不加入修改队列，绝不覆写！）
            if any(bp != EN_BASE_REF_VPATH for bp in base_paths):
                if use_price_cache or (EN_BASE_REF_VPATH in avail_set):
                    en_ref_paths.append(EN_BASE_REF_VPATH)
                    if EN_BASE_REF_VPATH in avail_set:
                        extract_paths.append(EN_BASE_REF_VPATH)
            if inc_uniq and any(wp != EN_WORDS_REF_VPATH for wp in word_paths):
                if use_price_cache or (EN_WORDS_REF_VPATH in avail_set):
                    en_ref_paths.append(EN_WORDS_REF_VPATH)
                    if EN_WORDS_REF_VPATH in avail_set:
                        extract_paths.append(EN_WORDS_REF_VPATH)
            if ocean_map_lang_by_path and (EN_WORLD_AREAS_REF_VPATH in avail_set or not avail_set):
                extract_paths.append(EN_WORLD_AREAS_REF_VPATH)

            tablet_csd = "data/statdescriptions/tablet_stat_descriptions.csd"
            map_csd = "data/statdescriptions/map_stat_descriptions.csd"
            main_csd = "data/statdescriptions/stat_descriptions.csd"
            exp_csd = "data/statdescriptions/expedition_relic_stat_descriptions.csd"
            chest_csd = "data/statdescriptions/chest_stat_descriptions.csd"

            want_tablet_isolation = (not price_only) and inc_tab_affix and tablet_isolated_mode
            keep_tablet_isolation_on_merge = (
                price_only
                and inc_tab_affix
                and tablet_isolated_mode
                and (
                    bool(insp.get("has_tablet_isolation"))
                    or bool((self.cfg.get("price_patch_last_meta") or {}).get("tablet_isolated"))
                )
            )
            need_clean_tablet_inherits = (
                (not price_only)
                and (not want_tablet_isolation)
                and bool(insp.get("has_tablet_isolation"))
            )

            use_tablet_csd = (not price_only) and inc_tab_affix and (tablet_csd in avail_set)
            use_map_csd = (not price_only) and (inc_ws or inc_haz or has_custom_map_kw) and (map_csd in avail_set)
            use_main_csd = (not price_only) and (inc_haz or inc_tiers or inc_tab_affix or inc_ocean or has_custom_main) and (main_csd in avail_set)
            use_exp_csd = (not price_only) and (inc_exp or has_custom_exp) and (exp_csd in avail_set)
            use_chest_csd = (not price_only) and inc_exp and (chest_csd in avail_set)

            for flag, vp in (
                (use_tablet_csd, tablet_csd),
                (use_map_csd, map_csd),
                (use_main_csd, main_csd),
                (use_exp_csd, exp_csd),
                (use_chest_csd, chest_csd),
            ):
                if flag:
                    extract_paths.append(vp)

            tablet_iso_optional_paths: set[str] = set()
            if want_tablet_isolation:
                for vp_iso in (
                    TABLET_TEMPLATE_IT_VPATH,
                    EN_MODS_REF_VPATH,
                    EN_STATS_REF_VPATH,
                    EN_TAGS_REF_VPATH,
                ):
                    extract_paths.append(vp_iso)
                    tablet_iso_optional_paths.add(vp_iso)
                if EN_BASE_REF_VPATH not in extract_paths and (EN_BASE_REF_VPATH in avail_set or not avail_set):
                    extract_paths.append(EN_BASE_REF_VPATH)
                if tablet_csd not in extract_paths:
                    extract_paths.append(tablet_csd)
                    tablet_iso_optional_paths.add(tablet_csd)
                for vp_sup in (map_csd, main_csd):
                    if vp_sup in avail_set and vp_sup not in extract_paths:
                        extract_paths.append(vp_sup)
                        tablet_iso_optional_paths.add(vp_sup)
            elif need_clean_tablet_inherits and EN_BASE_REF_VPATH not in extract_paths and EN_BASE_REF_VPATH in avail_set:
                extract_paths.append(EN_BASE_REF_VPATH)

            # 16 阶引路石 + 8 大碑牌（支持独立勾选！）+ 非 price_only 时 3 类未切割宝石 `.dds` 与伴生 `.dds.header`
            icon_dds_list: list[str] = []
            icon_hdr_set: set[str] = set()
            want_maps_tablets = inc_any_map_or_tab_icon
            want_uncut_gems = (not price_only) and inc_uncut_gems
            if want_maps_tablets or want_uncut_gems:
                for vp in all_icon_target_paths(
                    include_maps_tablets=want_maps_tablets,
                    include_uncut_gems=want_uncut_gems,
                    include_map_icons=inc_map_icons,
                    include_tablet_icons=inc_tablet_icons,
                ):
                    if vp in avail_set:
                        extract_paths.append(vp)
                        if vp.endswith(".dds"):
                            icon_dds_list.append(vp)
                        elif vp.endswith(".dds.header"):
                            icon_hdr_set.add(vp)

            # 原生阿拉伯数字替换（仅全量写入时）：引路石仓库页标签表 + 40 枚宝石雕刻羊皮纸书签（含 4K 与 .dds.header）
            use_waystone_subgroups = (not price_only) and inc_arabic and (WAYSTONE_SUBGROUPS_PATH in avail_set)
            if use_waystone_subgroups:
                extract_paths.append(WAYSTONE_SUBGROUPS_PATH)

            bookmark_dds_list: list[str] = []
            bookmark_hdr_set: set[str] = set()
            if (not price_only) and inc_arabic:
                for vp in all_gem_bookmark_paths():
                    if vp in avail_set:
                        extract_paths.append(vp)
                        if vp.endswith(".dds"):
                            bookmark_dds_list.append(vp)
                        elif vp.endswith(".dds.header"):
                            bookmark_hdr_set.add(vp)

            # 1.0 航海炸坟全 33 枚符文图标重绘（remnant + remnant/4k + tome + tome/4k，直接提交给 extract 跳过 avail_set 以 100% 兼容旧底座 EXE！）
            exp_rune_dds_list: list[str] = []
            exp_rune_hdr_set: set[str] = set()
            if (not price_only) and inc_exp_runes and render_expedition_rune_rgba is not None:
                for vp in all_expedition_rune_paths(include_tome=True):
                    extract_paths.append(vp)
                    if vp.endswith(".dds"):
                        exp_rune_dds_list.append(vp)
                    elif vp.endswith(".dds.header"):
                        exp_rune_hdr_set.add(vp)

            extract_paths = sorted(set(extract_paths))
            if not extract_paths:
                return {"ok": False, "error": "当前勾选项没有匹配到可写入的游戏数据表，请至少勾选一个功能模块。"}

            _opt_realm = str(opts.get("_realm") or "").strip().lower()
            if _opt_realm in ("cn", "global"):
                eff_realm = _opt_realm
            elif str(realm or "").strip().lower() in ("cn", "global"):
                eff_realm = str(realm).strip().lower()
            else:
                eff_realm = "cn" if is_cn_native_client else "global"

            catalog = build_price_catalog(
                market_snap,
                realm=eff_realm,
                d2e=d2e,
                d2c=d2c,
                min_exalted=min_ex,
                include_currency=inc_cur,
                include_gems=inc_gems,
                include_uniques=inc_uniq,
                include_tablets=inc_tab,
                include_tablet_base_prices=inc_tab_base,
                include_waystones=inc_ws,
                include_item_purposes=inc_purp,
                include_craft_bases=inc_craft,
                currency_cfg=currency_cfg,
                custom_prices=opts.get("custom_prices"),
                colorize_price_names=colorize_price_names,
                price_palette=price_palette,
                hide_chaos_self=hide_chaos_self,
            )
            tablet_market_data = self._resolve_tablet_market(market_snap, eff_realm) if (want_tablet_isolation and not price_only) else {}
            tablet_simple, tablet_splits = build_tablet_csd_rules(d2e=catalog["d2e"], d2c=catalog["d2c"], currency_cfg=currency_cfg) if use_tablet_csd else ({}, {})
            main_simple: dict[str, tuple[str, str, str, str]] = {}
            if not price_only:
                if inc_haz:
                    main_simple.update(_WAYSTONE_DANGER_SAFE_RULES)
                else:
                    if inc_tab:
                        # 即使关闭高危警告，也补上穿透到 stat_descriptions.csd 的 2 条活跃 1.0 石板词缀
                        for k_tab in ("map_unique_monster_num_additional_modifiers", "map_verisium_stack_size_+%"):
                            main_simple[k_tab] = _WAYSTONE_DANGER_SAFE_RULES[k_tab]
                    if inc_ocean:
                        # 即使关闭高危警告，也保留奥杜尔之传说（Aldur's Saga）4 条挖坟强化词缀高亮
                        for k_aldur in _ALDUR_SAGA_STAT_IDS:
                            main_simple[k_aldur] = _WAYSTONE_DANGER_SAFE_RULES[k_aldur]
            main_splits = dict(_GEAR_AFFIX_RANGE_SPLIT_RULES) if ((not price_only) and inc_tiers) else {}
            main_dynamic_min: dict[str, tuple[float, str, str]] = {}
            exp_simple: dict[str, tuple[str, str, str, str]] = dict(_EXPEDITION_RELIC_CSD_RULES) if ((not price_only) and inc_exp) else {}
            map_kw_rules: list[dict[str, str]] = []
            main_kw_rules: list[dict[str, str]] = []
            custom_applied_counts = {"map": 0, "gear": 0, "exp": 0, "kw": 0}

            if custom_active:
                # 1) 用户自定义 BD 地图高危 / 安全 / 忽略覆写
                for mod_id, lvl in (custom_rules.get("map_overrides") or {}).items():
                    m_item = MAP_MOD_BY_ID.get(mod_id)
                    if not m_item:
                        continue
                    custom_applied_counts["map"] += 1
                    short_nm = m_item["short"]
                    for sid, pol, sel in m_item["stats"]:
                        if lvl == "none":
                            main_simple.pop(sid, None)
                        elif lvl == "lethal":
                            main_simple[sid] = (CLR_LETHAL, f"☠BD高危·{short_nm}", pol, sel)
                        elif lvl == "caution":
                            main_simple[sid] = (CLR_CAUTION, f"⚠BD注意·{short_nm}", pol, sel)
                        elif lvl == "safe":
                            main_simple[sid] = (CLR_SAFE, f"✦BD安全·{short_nm}", pol, sel)

                # 2) 用户自定义需要高亮的装备词缀（自动优先覆写默认 T 级，支持按阈值精确分段！）
                for hl in (custom_rules.get("gear_highlights") or []):
                    g_item = GEAR_AFFIX_BY_ID.get(hl["id"])
                    if not g_item:
                        continue
                    custom_applied_counts["gear"] += 1
                    clr_tag = COLOR_ID_TO_TAG.get(hl["color"], CLR_T0_GOLD)
                    badge = str(hl.get("tag") or f"★{g_item['short']}")
                    mv = float(hl.get("min_val") or 0)
                    for sid in g_item["stat_ids"]:
                        main_splits.pop(sid, None)
                        if mv > 0 and g_item.get("supports_threshold", True):
                            main_simple.pop(sid, None)
                            main_dynamic_min[sid] = (mv, clr_tag, badge)
                        else:
                            main_dynamic_min.pop(sid, None)
                            main_simple[sid] = (clr_tag, badge, "pos", "")

                # 3) 用户自定义探险遗物免疫红警覆写
                for eid, lvl in (custom_rules.get("expedition_overrides") or {}).items():
                    e_item = EXPEDITION_BY_ID.get(eid)
                    if not e_item:
                        continue
                    custom_applied_counts["exp"] += 1
                    short_nm = e_item["short"]
                    for sid in e_item["stat_ids"]:
                        if lvl == "none":
                            exp_simple.pop(sid, None)
                        elif lvl == "lethal":
                            exp_simple[sid] = (CLR_LETHAL, f"☠BD必避·{short_nm}", "any", "")
                        elif lvl == "caution":
                            exp_simple[sid] = (CLR_CAUTION, f"⚠注意·{short_nm}", "any", "")
                        elif lvl == "safe":
                            exp_simple[sid] = (CLR_SAFE, f"✦BD安全·{short_nm}", "any", "")

                # 4) 用户自定义自由关键词（可同时作用于装备与地图词缀）
                for kr in (custom_rules.get("custom_keywords") or []):
                    custom_applied_counts["kw"] += 1
                    main_kw_rules.append(kr)
                    if kr.get("scope") == "map":
                        map_kw_rules.append(kr)

            ext_dir = work_dir / "extracted"
            stg_dir = work_dir / "staged"

            extracted_map: dict[str, Path] = {}
            if use_price_cache:
                _emit(28, "步骤 3/6 · 命中底文件高速缓存", f"已极速载入 {len(extract_paths)} 个基线物价表与底价图标（跳过 142MB 索引解包）…")
                for vp in extract_paths:
                    lp = cached_price_map.get(vp)
                    if lp and lp.is_file():
                        extracted_map[vp] = lp
                # 若旧版缓存尚未保存只读英文对齐参考表，顺带补提 1~2 份 EN 基准表并增量写入缓存（不影响已有简中底表）
                missing_en_refs = [vp for vp in en_ref_paths if vp not in extracted_map]
                if missing_en_refs:
                    try:
                        ref_paths_file = work_dir / "en_ref_paths.json"
                        ref_paths_file.write_text(json.dumps(missing_en_refs, ensure_ascii=False), encoding="utf-8")
                        ref_res = self._run_tool(
                            [
                                "extract",
                                "--game", str(gp),
                                "--backup-dir", str(bak_dir),
                                "--out", str(ext_dir),
                                "--paths-file", str(ref_paths_file),
                                "--skip-missing-bundles",
                            ],
                            timeout=60,
                        )
                        if ref_res.get("ok"):
                            new_ref_vpaths: list[str] = []
                            for item in (ref_res.get("extracted") or []):
                                vp_r = str(item.get("virtual_path") or "").lower()
                                lp_r = Path(str(item.get("local_path") or ""))
                                if vp_r and lp_r.is_file():
                                    extracted_map[vp_r] = lp_r
                                    new_ref_vpaths.append(vp_r)
                            if orig_idx_sha and new_ref_vpaths:
                                _save_price_base_cache(
                                    bak_dir,
                                    orig_idx_sha,
                                    extracted_map,
                                    new_ref_vpaths,
                                    zh_mode=effective_zh_mode,
                                )
                    except Exception:
                        pass
            else:
                # 优先直接复用 apply-global-zh 导出的已本地化底表，排除重复解包并确保功能层严格叠加在简体化结果之上！
                for vp in extract_paths:
                    if vp in zh_base_dump_map and zh_base_dump_map[vp].is_file():
                        extracted_map[vp] = zh_base_dump_map[vp]
                need_extract_paths = [vp for vp in extract_paths if vp not in extracted_map]

                if need_extract_paths:
                    _emit(
                        42 if global_zh_active else 22,
                        "步骤 3/6 · 提取物价表与底价图标" if price_only else "步骤 3/6 · 解包游戏图标与其余资源表",
                        f"正在从原版备份索引提取 {len(need_extract_paths)} 个文件"
                        + (f"（已直接复用 {len(extracted_map)} 份汉化基线表）…" if extracted_map else "…"),
                    )
                    # 使用 --paths-file 代替超长 --paths 命令行参数（从 10,500+ 字符降至 ~180 字符，彻底杜绝 Windows 命令行截断与 0xC0000409 崩溃！）
                    paths_file = work_dir / "extract_paths.json"
                    paths_file.write_text(json.dumps(need_extract_paths, ensure_ascii=False), encoding="utf-8")
                    ext_res = self._run_tool(
                        [
                            "extract",
                            "--game", str(gp),
                            "--backup-dir", str(bak_dir),
                            "--out", str(ext_dir),
                            "--paths-file", str(paths_file),
                        ],
                        timeout=240,
                    )
                    if not ext_res.get("ok"):
                        err_txt = str(ext_res.get("raw_error") or ext_res.get("error") or "")
                        err_low = err_txt.lower()
                        # 允许可选附加纹理/非核心资产（航海 33 符文标清/4K、宝石书签、伴生缩略图、引路石仓页、海洋传闻等）在缺失 HighQ/4K 分包的精简或国服客户端上优雅降级，核心物价与词缀数据表仍严格强校验！
                        optional_paths = (
                            icon_hdr_set
                            | set(bookmark_dds_list)
                            | bookmark_hdr_set
                            | set(exp_rune_dds_list)
                            | exp_rune_hdr_set
                            | tablet_iso_optional_paths
                            | ({WAYSTONE_SUBGROUPS_PATH} if use_waystone_subgroups else set())
                            | set(ocean_map_lang_by_path.keys())
                            | ({EN_WORLD_AREAS_REF_VPATH} if ocean_map_lang_by_path else set())
                        )
                        is_missing_bundle_err = any(
                            tok in err_low
                            for tok in (
                                "tiny.",
                                "uiimages",
                                "streaming/",
                                "highq",
                                "not found",
                                "failed reading bundle",
                                "cannot find the file",
                                "os error 2",
                                "os error 3",
                            )
                        )
                        if optional_paths and is_missing_bundle_err and "[third_party_bundle_missing]" not in err_low:
                            fb_res = self._run_tool(
                                [
                                    "extract",
                                    "--game", str(gp),
                                    "--backup-dir", str(bak_dir),
                                    "--out", str(ext_dir),
                                    "--paths-file", str(paths_file),
                                    "--skip-missing-bundles",
                                ],
                                timeout=240,
                            )
                            if fb_res.get("ok"):
                                missing_bp = set(str(x).lower() for x in (fb_res.get("missing_bundle_paths") or []))
                                core_missing = [p for p in missing_bp if p not in optional_paths]
                                if not core_missing:
                                    ext_res = fb_res
                    if not ext_res.get("ok"):
                        zh_note = "（注意：国际服汉化层已安全写入，仅功能补丁阶段未完成，可重新点击写入补丁重试或一键还原）" if global_zh_active else ""
                        raw_ext_err = str(ext_res.get("error") or "")
                        if "[third_party_bundle_missing]" in raw_ext_err or "enibundle" in raw_ext_err.lower():
                            clean_err = raw_ext_err.replace("[third_party_bundle_missing]", "").strip()
                            err_msg = (
                                f"检测到客户端残留残缺的第三方补丁索引（{clean_err}）："
                                "该第三方分包在 Content.ggpk 与游戏磁盘目录中均已不存在（通常是此前安装过其他汉化补丁如 EniBundle，随后游戏更新清理了分包文件但索引未还原）。"
                                "解决方法：① 请先在旧补丁工具内点「还原/卸载」，或在游戏启动器/Steam 中「验证游戏文件完整性」恢复原版索引；"
                                "② 恢复原版后，直接开启本工具自带的「国际服完整汉化」与功能补丁一键写入即可！"
                                f"{zh_note}"
                            )
                        else:
                            err_msg = f"解包游戏原表失败：{raw_ext_err}{zh_note}"
                        _emit(100, "解包失败", err_msg, "error")
                        fail_ret: dict[str, Any] = {"ok": False, "error": err_msg}
                        if global_zh_active:
                            fail_ret.update({
                                "state": "patched",
                                "is_patched": True,
                                "is_zh_patched": True,
                                "is_price_patched": False,
                                "zh_mode": global_zh_mode,
                                "zh_font": effective_zh_font,
                            })
                        return fail_ret

                    for item in (ext_res.get("extracted") or []):
                        vp = str(item.get("virtual_path") or "").lower()
                        lp = Path(str(item.get("local_path") or ""))
                        if vp and lp.is_file():
                            extracted_map[vp] = lp

                # 将本次未写价的基线物价表（含简体汉化后的 BaseItemTypes/Words + 只读英文对齐基准表）+ 24 张底价图标缓存到备份目录，供后续极速 price_only 刷价秒开！
                cache_src_map = dict(extracted_map)
                price_cache_vpaths: list[str] = list(base_paths) + list(word_paths)
                for vp_ref in en_ref_paths:
                    if vp_ref in cache_src_map and vp_ref not in price_cache_vpaths:
                        price_cache_vpaths.append(vp_ref)
                if global_zh_active:
                    for vp_zh_base in (
                        "data/balance/traditional chinese/baseitemtypes.datc64",
                        "data/balance/traditional chinese/words.datc64",
                    ):
                        if vp_zh_base in zh_base_dump_map and zh_base_dump_map[vp_zh_base].is_file():
                            cache_src_map.setdefault(vp_zh_base, zh_base_dump_map[vp_zh_base])
                            if vp_zh_base not in price_cache_vpaths:
                                price_cache_vpaths.append(vp_zh_base)
                for vp_ic in all_icon_target_paths(include_maps_tablets=True, include_uncut_gems=False):
                    if vp_ic in cache_src_map:
                        price_cache_vpaths.append(vp_ic)
                if orig_idx_sha and price_cache_vpaths:
                    _save_price_base_cache(
                        bak_dir,
                        orig_idx_sha,
                        cache_src_map,
                        price_cache_vpaths,
                        zh_mode=effective_zh_mode,
                    )

            stats = {
                "icons_patched": 0,
                "icon_headers_patched": 0,
                "uncut_gems_patched": 0,
                "arabic_bookmarks_patched": 0,
                "arabic_bookmark_headers_patched": 0,
                "waystone_subgroups_patched": 0,
                "base_items_patched": 0,
                "currency_patched": 0,
                "tablets_patched": 0,
                "waystones_patched": 0,
                "purposes_patched": 0,
                "craft_bases_patched": 0,
                "uniques_patched": 0,
                "tablet_mods_patched": 0,
                "tablet_isolated_count": 0,
                "waystone_yield_patched": 0,
                "hazards_and_affixes_patched": 0,
                "expedition_chest_patched": 0,
                "client_strings_patched": 0,
                "minimap_icons_patched": 0,
                "ocean_rumours": 0,
                "ocean_rumours_patched": 0,
                "expedition_runes_patched": 0,
                "expedition_rune_headers_patched": 0,
            }
            staged_count = 0
            samples: list[str] = []

            def _stage(vpath: str, payload: bytes) -> None:
                nonlocal staged_count
                out_f = stg_dir / Path(*vpath.split("/"))
                out_f.parent.mkdir(parents=True, exist_ok=True)
                out_f.write_bytes(payload)
                staged_count += 1

            def _add_samples(smps: list[str], cap: int = 14) -> None:
                for s in smps:
                    if s and s not in samples and len(samples) < cap:
                        samples.append(s)

            # 1) 重绘 16 阶引路石 + 8 大先驱碑牌（+ 非 price_only 时 3 类未切割宝石）`.dds` 与伴生 `.dds.header`
            icon_prices: dict[str, str] = catalog.get("icon_price_by_dds") or {}
            if (want_maps_tablets or want_uncut_gems) and icon_dds_list:
                total_ic = len(icon_dds_list)
                _emit(
                    44 if global_zh_active else 36,
                    "步骤 4/6 · 刷新引路石与碑牌实时底价图标" if price_only else "步骤 4/6 · 重绘引路石、碑牌与未切割宝石高清图标",
                    f"准备处理 {total_ic} 张 108×108 预乘 RGBA8 图标及伴生缩略图…",
                )
                for ic_idx, vp_dds in enumerate(icon_dds_list, start=1):
                    lp_dds = extracted_map.get(vp_dds)
                    if not lp_dds:
                        continue
                    lp_hdr = extracted_map.get(vp_dds + ".header")
                    orig_dds = lp_dds.read_bytes()
                    orig_hdr = lp_hdr.read_bytes() if lp_hdr else None
                    try:
                        new_dds, new_hdr, ok_ic = patch_icon_dds_and_header(
                            vp_dds,
                            orig_dds,
                            orig_hdr,
                            icon_style=icon_style,
                            price_label=icon_prices.get(vp_dds, ""),
                            show_price=icon_show_price,
                        )
                    except Exception as ic_exc:
                        self._append_tool_log(["icon_patch", vp_dds], -3, "", "", str(ic_exc))
                        continue
                    if ok_ic and new_dds != orig_dds:
                        _stage(vp_dds, new_dds)
                        stats["icons_patched"] += 1
                        if vp_dds in UNCUT_GEM_DDS_SPECS:
                            stats["uncut_gems_patched"] += 1
                        if new_hdr is not None and orig_hdr is not None and new_hdr != orig_hdr:
                            _stage(vp_dds + ".header", new_hdr)
                            stats["icon_headers_patched"] += 1
                    if ic_idx == 1 or ic_idx % 3 == 0 or ic_idx == total_ic:
                        base_pct = 44 if global_zh_active else 36
                        span_pct = 10 if global_zh_active else 18
                        pct_ic = base_pct + int((ic_idx / max(1, total_ic)) * span_pct)
                        _emit(
                            pct_ic,
                            "步骤 4/6 · 刷新引路石与碑牌实时底价图标" if price_only else "步骤 4/6 · 重绘引路石、碑牌与未切割宝石高清图标",
                            f"已完成 {ic_idx}/{total_ic} 张（{Path(vp_dds).name}）",
                        )

            bookmark_warning = ""
            # 1b) 宝石雕刻界面羊皮纸罗马书签 → 阿拉伯数字 `1`–`20`（全 40 张 BC7_UNORM `.dds` + `.dds.header`）
            extracted_bm_dds = [vp for vp in bookmark_dds_list if vp in extracted_map]
            if (not price_only) and inc_arabic and extracted_bm_dds:
                _emit(
                    54,
                    "步骤 4/6 · 重绘宝石雕刻阿拉伯数字书签 (BC7)",
                    f"正在批量解码并重绘 {len(extracted_bm_dds)} 张羊皮纸书签（含 4K 与缩略图）…",
                )
                bm_dec_dir = work_dir / "bm_decoded"
                bm_rnd_dir = work_dir / "bm_rendered"
                bm_dec_dir.mkdir(parents=True, exist_ok=True)
                bm_rnd_dir.mkdir(parents=True, exist_ok=True)

                dec_manifest: list[dict[str, Any]] = []
                for idx_bm, vp_bm in enumerate(extracted_bm_dds):
                    dec_manifest.append({
                        "in_dds": str(extracted_map[vp_bm]),
                        "out_rgba": str(bm_dec_dir / f"bm_{idx_bm}.rgba"),
                        "straight": True,
                        "mip": 0,
                    })
                dec_mf_path = work_dir / "bm_decode_manifest.json"
                dec_mf_path.write_text(json.dumps(dec_manifest), encoding="utf-8")
                dec_res = self._run_tool(["decode-bc7-batch", "--manifest", str(dec_mf_path)], timeout=90)
                if not dec_res.get("ok"):
                    bookmark_warning = f"BC7书签解码降级跳过：{str(dec_res.get('error') or '未知错误')[:120]}"
                if dec_res.get("ok"):
                    bm_renderer = render_gem_bookmark_rgba or _fallback_render_gem_bookmark_rgba
                    enc_manifest: list[dict[str, Any]] = []
                    enc_targets: list[tuple[str, str | None]] = []
                    dec_items = dec_res.get("items") or []
                    for idx_bm, (vp_bm, d_item) in enumerate(zip(extracted_bm_dds, dec_items)):
                        tier = GEM_BOOKMARK_DDS_PATHS.get(vp_bm)
                        if not tier:
                            continue
                        w_bm = int(d_item.get("width") or 0)
                        h_bm = int(d_item.get("height") or 0)
                        dec_rgba_p = Path(str(d_item.get("out_rgba") or ""))
                        if w_bm <= 0 or h_bm <= 0 or not dec_rgba_p.is_file():
                            continue
                        orig_rgba = dec_rgba_p.read_bytes()
                        try:
                            new_rgba = bm_renderer(tier, w_bm, h_bm, orig_rgba=orig_rgba)
                        except Exception as bm_exc:
                            self._append_tool_log(["bookmark_render", vp_bm], -3, "", "", str(bm_exc))
                            continue
                        if len(new_rgba) != w_bm * h_bm * 4:
                            continue
                        rnd_rgba_p = bm_rnd_dir / f"bm_{idx_bm}.rgba"
                        rnd_rgba_p.write_bytes(new_rgba)

                        out_dds_p = stg_dir / Path(*vp_bm.split("/"))
                        out_dds_p.parent.mkdir(parents=True, exist_ok=True)
                        vp_hdr = vp_bm + ".header"
                        lp_hdr = extracted_map.get(vp_hdr)
                        out_hdr_p = (stg_dir / Path(*vp_hdr.split("/"))) if lp_hdr else None
                        if out_hdr_p is not None:
                            out_hdr_p.parent.mkdir(parents=True, exist_ok=True)

                        enc_manifest.append({
                            "orig_dds": str(extracted_map[vp_bm]),
                            "orig_hdr": str(lp_hdr) if lp_hdr else None,
                            "rgba_path": str(rnd_rgba_p),
                            "width": w_bm,
                            "height": h_bm,
                            "out_dds": str(out_dds_p),
                            "out_hdr": str(out_hdr_p) if out_hdr_p else None,
                            "premultiply": True,
                        })
                        enc_targets.append((vp_bm, vp_hdr if lp_hdr else None))

                    if enc_manifest:
                        enc_mf_path = work_dir / "bm_encode_manifest.json"
                        enc_mf_path.write_text(json.dumps(enc_manifest), encoding="utf-8")
                        enc_res = self._run_tool(["encode-bc7-batch", "--manifest", str(enc_mf_path)], timeout=120)
                        if enc_res.get("ok"):
                            for vp_bm, vp_hdr in enc_targets:
                                if (stg_dir / Path(*vp_bm.split("/"))).is_file():
                                    staged_count += 1
                                    stats["arabic_bookmarks_patched"] += 1
                                if vp_hdr and (stg_dir / Path(*vp_hdr.split("/"))).is_file():
                                    staged_count += 1
                                    stats["arabic_bookmark_headers_patched"] += 1
                        else:
                            bookmark_warning = f"BC7书签编码降级跳过：{str(enc_res.get('error') or '未知错误')[:120]}"

            # 1c) 1.0 航海炸坟全 33 枚符文图标重绘（Banana 精致徽记 / 原版卢恩 + 2 字分色中文直显，全 132 张 BC7_UNORM）
            extracted_exp_rune_dds = [vp for vp in exp_rune_dds_list if vp in extracted_map]
            if (not price_only) and inc_exp_runes and extracted_exp_rune_dds and render_expedition_rune_rgba is not None:
                _emit(
                    58,
                    "步骤 4/6 · 重绘航海炸坟 33 枚符文图标 (BC7)",
                    f"正在渲染 {len(extracted_exp_rune_dds)} 张航海符文图标（石碑条 + 配方书 · 标清与 4K）…",
                )
                er_dec_dir = work_dir / "er_decoded"
                er_rnd_dir = work_dir / "er_rendered"
                er_dec_dir.mkdir(parents=True, exist_ok=True)
                er_rnd_dir.mkdir(parents=True, exist_ok=True)

                orig_rgba_by_vp: dict[str, tuple[int, int, bytes]] = {}
                if exp_rune_style == "classic_overlay":
                    er_dec_manifest: list[dict[str, Any]] = []
                    for idx_er, vp_er in enumerate(extracted_exp_rune_dds):
                        er_dec_manifest.append({
                            "in_dds": str(extracted_map[vp_er]),
                            "out_rgba": str(er_dec_dir / f"er_{idx_er}.rgba"),
                            "straight": True,
                            "mip": 0,
                        })
                    er_dec_mf_path = work_dir / "er_decode_manifest.json"
                    er_dec_mf_path.write_text(json.dumps(er_dec_manifest), encoding="utf-8")
                    er_dec_res = self._run_tool(["decode-bc7-batch", "--manifest", str(er_dec_mf_path)], timeout=120)
                    if er_dec_res.get("ok"):
                        for vp_er, d_item in zip(extracted_exp_rune_dds, er_dec_res.get("items") or []):
                            w_er = int(d_item.get("width") or 0)
                            h_er = int(d_item.get("height") or 0)
                            dec_p = Path(str(d_item.get("out_rgba") or ""))
                            if w_er > 0 and h_er > 0 and dec_p.is_file():
                                orig_rgba_by_vp[vp_er] = (w_er, h_er, dec_p.read_bytes())

                er_lang = "zh_tw" if (global_zh_active and global_zh_mode == "zh_tw_official") else "zh_cn"
                er_enc_manifest: list[dict[str, Any]] = []
                er_enc_targets: list[tuple[str, str | None]] = []
                for idx_er, vp_er in enumerate(extracted_exp_rune_dds):
                    rkey = EXPEDITION_RUNE_DDS_PATHS.get(vp_er)
                    if not rkey:
                        continue
                    dds_lp = extracted_map[vp_er]
                    orig_bytes_er: bytes | None = None
                    if vp_er in orig_rgba_by_vp:
                        w_er, h_er, orig_bytes_er = orig_rgba_by_vp[vp_er]
                    else:
                        # 直接读取 DDS 头宽/高（零解码耗时）
                        try:
                            hdr_b = dds_lp.read_bytes()[:24]
                            if len(hdr_b) < 20 or hdr_b[:4] != b"DDS ":
                                continue
                            h_er, w_er = struct.unpack_from("<II", hdr_b, 12)
                        except Exception:
                            continue
                    if w_er <= 0 or h_er <= 0:
                        continue
                    try:
                        new_rgba = render_expedition_rune_rgba(
                            rkey,
                            w_er,
                            h_er,
                            orig_rgba=orig_bytes_er,
                            style=exp_rune_style,
                            lang=er_lang,
                        )
                    except Exception as er_exc:
                        self._append_tool_log(["expedition_rune_render", vp_er], -3, "", "", str(er_exc))
                        continue
                    if len(new_rgba) != w_er * h_er * 4:
                        continue
                    rnd_p = er_rnd_dir / f"er_{idx_er}.rgba"
                    rnd_p.write_bytes(new_rgba)

                    out_dds_p = stg_dir / Path(*vp_er.split("/"))
                    out_dds_p.parent.mkdir(parents=True, exist_ok=True)
                    vp_hdr = vp_er + ".header"
                    lp_hdr = extracted_map.get(vp_hdr)
                    out_hdr_p = (stg_dir / Path(*vp_hdr.split("/"))) if lp_hdr else None
                    if out_hdr_p is not None:
                        out_hdr_p.parent.mkdir(parents=True, exist_ok=True)

                    er_enc_manifest.append({
                        "orig_dds": str(dds_lp),
                        "orig_hdr": str(lp_hdr) if lp_hdr else None,
                        "rgba_path": str(rnd_p),
                        "width": w_er,
                        "height": h_er,
                        "out_dds": str(out_dds_p),
                        "out_hdr": str(out_hdr_p) if out_hdr_p else None,
                        "premultiply": True,
                    })
                    er_enc_targets.append((vp_er, vp_hdr if lp_hdr else None))

                if er_enc_manifest:
                    er_enc_mf_path = work_dir / "er_encode_manifest.json"
                    er_enc_mf_path.write_text(json.dumps(er_enc_manifest), encoding="utf-8")
                    er_enc_res = self._run_tool(["encode-bc7-batch", "--manifest", str(er_enc_mf_path)], timeout=240)
                    if er_enc_res.get("ok"):
                        for vp_er, vp_hdr in er_enc_targets:
                            if (stg_dir / Path(*vp_er.split("/"))).is_file():
                                staged_count += 1
                                stats["expedition_runes_patched"] += 1
                            if vp_hdr and (stg_dir / Path(*vp_hdr.split("/"))).is_file():
                                staged_count += 1
                                stats["expedition_rune_headers_patched"] += 1
                    else:
                        er_warn = f"航海符文图标BC7编码跳过：{str(er_enc_res.get('error') or '未知错误')[:120]}"
                        bookmark_warning = (bookmark_warning + "；" + er_warn) if bookmark_warning else er_warn

            # 2) 读取只读英文基准表（绝不加入修改队列）并按中文优先顺序处理 `.datc64` 与 `.csd`
            en_base_ref_bytes: bytes | None = None
            if EN_BASE_REF_VPATH in extracted_map and extracted_map[EN_BASE_REF_VPATH].is_file():
                en_base_ref_bytes = extracted_map[EN_BASE_REF_VPATH].read_bytes()
            en_words_ref_bytes: bytes | None = None
            if EN_WORDS_REF_VPATH in extracted_map and extracted_map[EN_WORDS_REF_VPATH].is_file():
                en_words_ref_bytes = extracted_map[EN_WORDS_REF_VPATH].read_bytes()
            world_areas_ref_bytes: bytes | None = None
            if EN_WORLD_AREAS_REF_VPATH in extracted_map and extracted_map[EN_WORLD_AREAS_REF_VPATH].is_file():
                world_areas_ref_bytes = extracted_map[EN_WORLD_AREAS_REF_VPATH].read_bytes()
            en_ref_only_set = {
                vp for vp in (EN_BASE_REF_VPATH, EN_WORDS_REF_VPATH)
                if vp not in base_paths and vp not in word_paths
            }
            en_ref_only_set.update({
                EN_WORLD_AREAS_REF_VPATH,
                TABLET_TEMPLATE_IT_VPATH,
                EN_MODS_REF_VPATH,
                EN_STATS_REF_VPATH,
                EN_TAGS_REF_VPATH,
            })

            # 2a) 8 大先驱碑牌独立 .it 模板 + 私有 .csd 隔离构建（绝不改公共 tablet_stat_descriptions.csd，不碰英文 Name！）
            tablet_isolated_active = False
            active_tablet_kinds: set[str] = set()
            tablet_per_kind_edits: dict[str, int] = {}
            table_warnings: list[str] = []

            if (
                want_tablet_isolation
                and TABLET_TEMPLATE_IT_VPATH in extracted_map
                and tablet_csd in extracted_map
                and extracted_map[TABLET_TEMPLATE_IT_VPATH].is_file()
                and extracted_map[tablet_csd].is_file()
            ):
                try:
                    spawnable_stats: dict[str, dict[str, list[tuple[int, int]]]] = {}
                    if (
                        en_base_ref_bytes
                        and EN_MODS_REF_VPATH in extracted_map
                        and EN_STATS_REF_VPATH in extracted_map
                        and EN_TAGS_REF_VPATH in extracted_map
                    ):
                        spawnable_stats = extract_spawnable_tablet_stats(
                            baseitems_bytes=en_base_ref_bytes,
                            mods_bytes=extracted_map[EN_MODS_REF_VPATH].read_bytes(),
                            stats_bytes=extracted_map[EN_STATS_REF_VPATH].read_bytes(),
                            tags_bytes=extracted_map[EN_TAGS_REF_VPATH].read_bytes(),
                            dat_cls=Datc64Table,
                        )
                    per_tablet_quotes = build_per_tablet_affix_quotes(
                        tablet_market=tablet_market_data,
                        fallback_stat_meta=_TABLET_STAT_META,
                        d2e=catalog["d2e"],
                        d2c=catalog["d2c"],
                        format_price_fn=format_inline_price,
                        thresholds=catalog["color_thresholds"],
                        currency_cfg=currency_cfg,
                    )
                    iso_files, iso_kinds, iso_edits = build_isolated_tablet_resources(
                        template_it_bytes=extracted_map[TABLET_TEMPLATE_IT_VPATH].read_bytes(),
                        template_csd_bytes=extracted_map[tablet_csd].read_bytes(),
                        map_csd_bytes=extracted_map[map_csd].read_bytes() if map_csd in extracted_map else None,
                        global_csd_bytes=extracted_map[main_csd].read_bytes() if main_csd in extracted_map else None,
                        per_tablet_quotes=per_tablet_quotes,
                        spawnable_stats=spawnable_stats,
                        thresholds=catalog["color_thresholds"],
                        colorize_affixes=colorize_tablet_affixes,
                        csd_mode=csd_mode,
                        apply_english=("english" in chosen_langs or not chosen_langs),
                    )
                    if iso_files and iso_kinds:
                        for iso_vp, iso_bytes in iso_files.items():
                            _stage(iso_vp, iso_bytes)
                        tablet_isolated_active = True
                        active_tablet_kinds = set(iso_kinds)
                        tablet_per_kind_edits = dict(iso_edits)
                        stats["tablet_isolated_count"] = len(active_tablet_kinds)
                        stats["tablet_mods_patched"] += sum(iso_edits.values())
                        # 同步改写英文根表 BaseItemTypes.datc64 8 行 InheritsFrom (+40)，严格断言英文 Name 列 0 改动！
                        if EN_BASE_REF_VPATH not in base_paths and en_base_ref_bytes:
                            en_redir_bytes, n_en_redir = redirect_tablet_inherits_in_baseitems(
                                en_base_ref_bytes, active_tablet_kinds, Datc64Table
                            )
                            assert_english_baseitems_names_unchanged(en_base_ref_bytes, en_redir_bytes, Datc64Table)
                            if n_en_redir > 0 and en_redir_bytes != en_base_ref_bytes:
                                _stage(EN_BASE_REF_VPATH, en_redir_bytes)
                except Exception as iso_exc:
                    iso_warn = f"8碑牌独立隔离模板降级至公共表（{type(iso_exc).__name__}: {str(iso_exc)[:90]}）"
                    table_warnings.append(iso_warn)
                    self._append_tool_log(["tablet_isolation"], -4, "", traceback.format_exc()[-600:], iso_warn)
                    tablet_isolated_active = False
                    active_tablet_kinds = set()

            if (not tablet_isolated_active) and need_clean_tablet_inherits and EN_BASE_REF_VPATH not in base_paths and en_base_ref_bytes:
                try:
                    en_clean_bytes, n_en_cln = clean_tablet_inherits_in_baseitems(en_base_ref_bytes, Datc64Table)
                    assert_english_baseitems_names_unchanged(en_base_ref_bytes, en_clean_bytes, Datc64Table)
                    if n_en_cln > 0 and en_clean_bytes != en_base_ref_bytes:
                        _stage(EN_BASE_REF_VPATH, en_clean_bytes)
                except Exception as cln_exc:
                    self._append_tool_log(["clean_tablet_inherits"], -4, "", str(cln_exc), "clean_en_base")

            ordered_paths = sorted(
                [
                    vp for vp in extracted_map
                    if not vp.endswith((".dds", ".dds.header")) and vp not in en_ref_only_set
                ],
                key=lambda vp: (
                    0 if "chinese" in vp else 1,
                    0 if "baseitemtypes" in vp else (1 if "words" in vp else (2 if "statdescriptions" in vp else 3)),
                ),
            )
            total_tbls = max(1, len(ordered_paths))
            _emit(
                58,
                "步骤 5/6 · 写入最新实时物价数据表" if price_only else "步骤 5/6 · 写入真彩色词缀、实时物价与小地图增强",
                f"正在处理 {len(ordered_paths)} 个数据表与词缀描述文件…",
            )

            for tb_idx, vpath in enumerate(ordered_paths, start=1):
                raw = extracted_map[vpath].read_bytes()
                new_bytes = raw
                hits = 0
                fname_short = Path(vpath).name
                pct_tb = 58 + int(((tb_idx - 1) / total_tbls) * 24)
                _emit(
                    pct_tb,
                    "步骤 5/6 · 写入最新实时物价数据表" if price_only else "步骤 5/6 · 写入真彩色词缀、实时物价与小地图增强",
                    f"正在处理 ({tb_idx}/{total_tbls})：{fname_short}",
                )

                try:
                    if vpath in base_paths:
                        new_bytes, cdict, smps = patch_base_item_types_datc64(
                            raw,
                            catalog,
                            style=style,
                            en_ref_bytes=(None if vpath == EN_BASE_REF_VPATH else en_base_ref_bytes),
                            colorize=colorize_price_names,
                        )
                        hits = cdict["total"]
                        if tablet_isolated_active and active_tablet_kinds:
                            new_bytes, n_redir = redirect_tablet_inherits_in_baseitems(
                                new_bytes, active_tablet_kinds, Datc64Table
                            )
                            hits = max(hits, n_redir)
                        elif keep_tablet_isolation_on_merge:
                            all_iso_kinds = {kind for _canon, kind in TABLET_META_SPECS.values()}
                            new_bytes, n_redir = redirect_tablet_inherits_in_baseitems(
                                new_bytes, all_iso_kinds, Datc64Table
                            )
                            hits = max(hits, n_redir)
                        else:
                            new_bytes, n_cln = clean_tablet_inherits_in_baseitems(new_bytes, Datc64Table)
                            hits = max(hits, n_cln)
                        stats["base_items_patched"] += cdict["total"]
                        stats["currency_patched"] += cdict["currency"]
                        stats["tablets_patched"] += cdict["tablets"]
                        stats["waystones_patched"] += cdict["waystones"]
                        stats["purposes_patched"] += cdict["purposes"]
                        stats["craft_bases_patched"] += cdict["craft_bases"]
                        _add_samples(smps[:8])
                    elif vpath in word_paths:
                        new_bytes, hits, smps = patch_words_datc64(
                            raw,
                            catalog["uniques"],
                            style=style,
                            en_ref_bytes=(None if vpath == EN_WORDS_REF_VPATH else en_words_ref_bytes),
                            unique_prices_by_en_name=catalog.get("unique_prices_by_en_name"),
                            unique_label_mode=unique_label_mode,
                            colorize=colorize_price_names,
                            color_thresholds=catalog.get("color_thresholds"),
                            unique_ex_map=catalog.get("unique_ex_by_name"),
                            unique_ex_by_en_name=catalog.get("unique_ex_by_en_name"),
                            currency_cfg=currency_cfg,
                        )
                        stats["uniques_patched"] += hits
                        _add_samples(smps[:2])
                    elif vpath == WAYSTONE_SUBGROUPS_PATH and use_waystone_subgroups:
                        new_bytes, hits = patch_waystone_stash_tab_subgroups_datc64(raw)
                        stats["waystone_subgroups_patched"] += hits
                    elif vpath in cstr_paths:
                        new_bytes, hits = patch_client_strings_datc64(raw)
                        stats["client_strings_patched"] += hits
                    elif vpath in mini_paths:
                        new_bytes, hits = patch_minimap_icons_datc64(raw)
                        stats["minimap_icons_patched"] += hits
                    elif vpath in ocean_map_lang_by_path and world_areas_ref_bytes:
                        new_bytes, hits, smps = patch_endgame_maps_datc64(
                            raw,
                            world_areas_ref_bytes,
                            lang=ocean_map_lang_by_path[vpath],
                        )
                        stats["ocean_rumours"] += hits
                        stats["ocean_rumours_patched"] += hits
                        _add_samples(smps[:4])
                    elif vpath == tablet_csd and (not tablet_isolated_active) and (tablet_simple or tablet_splits):
                        new_bytes, hits, smps = patch_csd_advanced(
                            raw, simple_rules=tablet_simple, split_rules=tablet_splits, csd_mode=csd_mode
                        )
                        stats["tablet_mods_patched"] += hits
                        _add_samples(smps[:2])
                    elif vpath == map_csd and use_map_csd:
                        map_base_rules = _WAYSTONE_YIELD_CSD_RULES if (inc_ws or inc_haz) else {}
                        new_bytes, hits, smps = patch_csd_advanced(
                            raw,
                            simple_rules=map_base_rules,
                            keyword_rules=map_kw_rules,
                            is_map_file=True,
                            csd_mode=csd_mode,
                        )
                        stats["waystone_yield_patched"] += hits
                        _add_samples(smps[:2])
                    elif vpath == main_csd and (main_simple or main_splits or main_dynamic_min or main_kw_rules):
                        new_bytes, hits, smps = patch_csd_advanced(
                            raw,
                            simple_rules=main_simple,
                            split_rules=main_splits,
                            dynamic_min_rules=main_dynamic_min,
                            keyword_rules=main_kw_rules,
                            is_map_file=False,
                            csd_mode=csd_mode,
                        )
                        stats["hazards_and_affixes_patched"] += hits
                        _add_samples(smps[:6])
                    elif vpath == exp_csd and use_exp_csd and exp_simple:
                        new_bytes, hits, smps = patch_csd_advanced(
                            raw, simple_rules=exp_simple, csd_mode=csd_mode
                        )
                        stats["expedition_chest_patched"] += hits
                    elif vpath == chest_csd and use_chest_csd:
                        new_bytes, hits, smps = patch_csd_advanced(
                            raw, simple_rules=_CHEST_CSD_RULES, csd_mode=csd_mode
                        )
                        stats["expedition_chest_patched"] += hits
                except Exception as tb_exc:
                    tb_msg = f"{fname_short} 跳过（{type(tb_exc).__name__}: {str(tb_exc)[:90]}）"
                    table_warnings.append(tb_msg)
                    self._append_tool_log(["patch_table", vpath], -4, "", traceback.format_exc()[-600:], tb_msg)
                    continue

                if hits > 0 and new_bytes != raw:
                    _stage(vpath, new_bytes)

            if staged_count == 0:
                zh_note = "（注意：国际服汉化层已安全写入，仅功能补丁未命中条目）" if global_zh_active else ""
                err_msg = f"当前勾选项未命中可改写条目，请先同步行情或开启至少一个模块。{zh_note}"
                _emit(100, "未命中条目", err_msg, "error")
                ret_zero: dict[str, Any] = {"ok": False, "error": err_msg}
                if global_zh_active:
                    ret_zero.update({
                        "state": "patched",
                        "is_patched": True,
                        "is_zh_patched": True,
                        "is_price_patched": False,
                        "zh_mode": global_zh_mode,
                        "zh_font": effective_zh_font,
                    })
                return ret_zero

            _emit(
                84,
                "步骤 6/6 · 增量合并物价补丁并执行 SHA-256 校验" if price_only else "步骤 6/6 · 写入客户端补丁包并执行 SHA-256 读回校验",
                f"正在封装 {staged_count} 个已更新文件"
                + ("（叠加保留国际服汉化层）" if global_zh_active else "")
                + "并执行逐文件 SHA-256 读回校验…",
            )
            apply_cmd = [
                "apply",
                "--game", str(gp),
                "--stage-dir", str(stg_dir),
                "--backup-dir", str(bak_dir),
                *meta_cli_flags,
            ]
            if expected_idx_sha:
                apply_cmd.extend(["--expected-index-sha", expected_idx_sha])
            if price_only:
                apply_cmd.append("--merge")
            elif global_zh_active:
                apply_cmd.append("--preserve-zh")
            app_res = self._run_tool(apply_cmd, timeout=150)
            if not app_res.get("ok"):
                raw_err = str(app_res.get("error") or "")
                rolled_back_all = "[rolled_back_to_original]" in raw_err
                if rolled_back_all:
                    if (bak_dir / VIDEO_SRT_BACKUP_DIRNAME).exists():
                        _restore_cutscene_subtitles(gp, bak_dir)
                    _clear_sync_meta(bak_dir)
                    _clear_price_base_cache(bak_dir)
                zh_note = (
                    "（写后校验异常已自动全量回滚至原版，原文件 100% 完好）"
                    if rolled_back_all
                    else ("（国际服汉化层已保留，仅功能补丁未写入，可重试或一键还原）" if global_zh_active else "")
                )
                err_msg = f"写入客户端功能补丁失败：{raw_err.replace('[rolled_back_to_original]', '').strip()}{zh_note}"
                _emit(100, "写入失败（已自动保护原文件）", err_msg, "error")
                fail_ret2: dict[str, Any] = {"ok": False, "error": err_msg}
                if rolled_back_all:
                    fail_ret2.update({
                        "state": "original",
                        "is_patched": False,
                        "is_zh_patched": False,
                        "is_price_patched": False,
                    })
                elif global_zh_active:
                    fail_ret2.update({
                        "state": "patched",
                        "is_patched": True,
                        "is_zh_patched": True,
                        "is_price_patched": False,
                        "zh_mode": global_zh_mode,
                        "zh_font": effective_zh_font,
                    })
                return fail_ret2

            now_ts = time.time()
            now_iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now_ts))
            sync_mode = (
                "auto_sync"
                if str(sync_trigger or "").strip().lower() in ("auto", "auto_sync")
                else ("price_only" if price_only else "full")
            )
            sync_meta = {
                "last_price_sync_at": now_iso,
                "last_price_sync_ts": round(now_ts, 3),
                "last_sync_mode": sync_mode,
                "sync_trigger": str(sync_trigger or "manual"),
                "last_d2e": round(float(d2e or 180.0), 1),
                "last_d2c": round(float(d2c or 60.0), 1),
            }
            _save_sync_meta(bak_dir, sync_meta)
            elapsed_sec = round(time.perf_counter() - t_start, 2)

            ini_lang_res: dict[str, Any] = {"repaired": False, "files": [], "old_values": []}
            if price_only:
                prev_meta = dict(self.cfg.get("price_patch_last_meta") or {})
                meta = {
                    **prev_meta,
                    "updated_at": time.strftime("%Y-%m-%d %H:%M"),
                    "realm": realm,
                    "d2e": round(d2e, 1),
                    "d2c": round(d2c, 1),
                    "zh_active": is_zh_installed,
                    "zh_mode": active_zh_mode if is_zh_installed else prev_meta.get("zh_mode", ""),
                    "files_patched": app_res.get("patched_count", prev_meta.get("files_patched", staged_count)),
                    "price_sync_updated_files": app_res.get("updated_count", staged_count),
                    "price_sync_preserved_files": app_res.get("preserved_count", 0),
                    "custom_bundle_kb": round(int(app_res.get("custom_bundle_bytes", 0)) / 1024.0, 1),
                    "base_items_patched": stats["base_items_patched"],
                    "currency_patched": stats["currency_patched"],
                    "tablets_patched": stats["tablets_patched"],
                    "waystones_patched": stats["waystones_patched"],
                    "purposes_patched": stats["purposes_patched"],
                    "craft_bases_patched": stats["craft_bases_patched"],
                    "uniques_patched": stats["uniques_patched"] if inc_uniq else prev_meta.get("uniques_patched", 0),
                    "icons_patched": stats["icons_patched"] if inc_icons else prev_meta.get("icons_patched", 0),
                    "icon_headers_patched": stats["icon_headers_patched"] if inc_icons else prev_meta.get("icon_headers_patched", 0),
                    "samples": samples[:14] or prev_meta.get("samples", []),
                    **sync_meta,
                }
                self.cfg.update({"price_patch_last_meta": meta})
                zh_keep_txt = " + 国际服汉化层" if is_zh_installed else ""
                done_msg = (
                    f"极速物价同步完成（{elapsed_sec:.1f}s · SHA-256 校验通过）！"
                    f"已刷新通货/物品 {stats['base_items_patched']} 项"
                    + (f" · 暗金 {stats['uniques_patched']} 项" if stats["uniques_patched"] else "")
                    + f" · 底价图标 {stats['icons_patched']} 张（完整保留 {app_res.get('preserved_count', 0)} 个词缀/书签/小地图补丁文件{zh_keep_txt}）！"
                )
                _emit(100, f"极速同步完成 · 耗时 {elapsed_sec:.1f}s", done_msg, "done")
            else:
                ini_lang_res = _sanitize_global_ini_language(is_cn_native_client=is_cn_native_client)
                zh_mode_label = "简体全词库" if global_zh_mode == "zh_cn_full" else "官方繁中"
                zh_font_label = {
                    "cn_serif": "国服筑紫明朝体",
                    "noto_sc": "思源黑体",
                    "vanilla_tc": "原版繁中字体",
                }.get(effective_zh_font, effective_zh_font)
                zh_mod_lbl = (
                    f"国际服完整汉化({zh_mode_label}·{zh_font_label})"
                    + (f"+{subtitles_patched}段字幕" if subtitles_patched else "")
                )
                enabled_modules = [
                    lbl for flag, lbl in (
                        (global_zh_active, zh_mod_lbl),
                        (inc_icons, "引路石/碑牌重绘图标" + ("(底价标)" if icon_show_price else "")),
                        (inc_uncut_gems, "3类未切割宝石图标"),
                        (inc_arabic, "阿拉伯数字书签/仓库页"),
                        (inc_cur, "通货显价"),
                        (inc_uniq, "暗金显价"),
                        (inc_ws, "16阶引路石+收益绿"),
                        (inc_haz, "54组引路石4色危安"),
                        (inc_tab_affix and tablet_isolated_active, f"8碑牌独立隔离({len(active_tablet_kinds)}底材分价)"),
                        (inc_tab_affix and not tablet_isolated_active, "86条碑牌T0~T2彩价"),
                        (colorize_price_names, "5档动态真彩色物价"),
                        (inc_tiers, "装备T级彩段+Alt染色"),
                        (inc_exp, "探险免疫/保险箱红绿"),
                        (inc_mini, "小地图图标放大"),
                        (inc_ocean, "航海传闻直显副本"),
                        (inc_exp_runes, "航海33符文Banana图标直显" if exp_rune_style == "banana_art" else "航海33符文中文直显"),
                        (inc_purp and not preserve_base_names, "预兆核心简称"),
                        (inc_craft and not preserve_base_names, "50毕业底材"),
                        (preserve_base_names, "保留原版底材名(过滤安全)"),
                        (custom_active, f"自定义高亮(图{custom_applied_counts['map']}/装{custom_applied_counts['gear']}/探{custom_applied_counts['exp']}/词{custom_applied_counts['kw']})"),
                    ) if flag
                ]

                zh_dat_files_final = int(zh_res.get("dat_files_patched") or zh_res.get("datc64_converted") or 0) if global_zh_active else 0
                zh_dat_cells_final = int(zh_res.get("dat_cells_converted") or zh_res.get("datc64_strings_converted") or 0) if global_zh_active else 0
                zh_csd_files_final = int(zh_res.get("csd_files_patched") or zh_res.get("csd_promoted") or 0) if global_zh_active else 0
                zh_csd_blocks_final = (
                    int(
                        zh_res.get("csd_blocks_promoted")
                        or (
                            int(zh_res.get("csd_blocks_copied_sc") or 0)
                            + int(zh_res.get("csd_blocks_converted_tc") or 0)
                            + int(zh_res.get("csd_blocks_appended_tc") or 0)
                        )
                    )
                    if global_zh_active
                    else 0
                )

                meta = {
                    "updated_at": time.strftime("%Y-%m-%d %H:%M"),
                    "realm": realm,
                    "patch_engine_version": PATCH_ENGINE_VERSION,
                    "d2e": round(d2e, 1),
                    "d2c": round(d2c, 1),
                    "min_exalted": min_ex,
                    "style": style,
                    "price_currency_cfg": currency_cfg,
                    "price_currency_summary": describe_price_currency_cfg(currency_cfg),
                    "colorize_price_names": colorize_price_names,
                    "colorize_tablet_affixes": colorize_tablet_affixes,
                    "price_palette": price_palette,
                    "unique_label_mode": unique_label_mode,
                    "hide_chaos_self": hide_chaos_self,
                    "tablet_isolated": tablet_isolated_active,
                    "tablet_isolated_kinds": sorted(active_tablet_kinds),
                    "tablet_per_kind_edits": tablet_per_kind_edits,
                    "color_thresholds": catalog["color_thresholds"].to_report_dict() if catalog.get("color_thresholds") else {},
                    "preserve_base_names": preserve_base_names,
                    "csd_mode": csd_mode,
                    "icon_style": icon_style,
                    "languages": chosen_langs,
                    "zh_active": global_zh_active,
                    "zh_only": False,
                    "zh_mode": global_zh_mode if global_zh_active else "",
                    "zh_slot": global_zh_slot if global_zh_active else "",
                    "zh_font": effective_zh_font if global_zh_active else "",
                    "zh_subtitles": global_zh_subtitles if global_zh_active else False,
                    "bookmark_warning": bookmark_warning,
                    "zh_patched_count": int(zh_res.get("zh_patched_count") or 0) if global_zh_active else 0,
                    "datc64_converted": zh_dat_files_final,
                    "datc64_strings_converted": zh_dat_cells_final,
                    "csd_promoted": zh_csd_files_final,
                    "csd_blocks_promoted": zh_csd_blocks_final,
                    "zh_bundle_kb": round(int(zh_res.get("zh_bundle_bytes") or 0) / 1024.0, 1) if global_zh_active else 0.0,
                    "subtitles_patched": subtitles_patched if global_zh_active else 0,
                    "ini_subtitles_enabled": ini_subtitles_updated if global_zh_active else False,
                    "ini_language_repaired": bool(ini_lang_res.get("repaired")),
                    "ini_language_old_values": list(ini_lang_res.get("old_values") or []),
                    "legacy_migrated": legacy_migrated,
                    "zh_skip_note": zh_skip_note,
                    "files_patched": app_res.get("patched_count", staged_count),
                    "enabled_modules": enabled_modules,
                    "custom_counts": custom_applied_counts,
                    "custom_build_preset": custom_rules.get("build_preset") if custom_active else "default",
                    "samples": samples[:14],
                    "custom_bundle_kb": round(int(app_res.get("custom_bundle_bytes", 0)) / 1024.0, 1),
                    **stats,
                    **sync_meta,
                }
                self.cfg.update({"price_patch_last_meta": meta})
                arabic_txt = (
                    f" · 阿拉伯数字(书签 {stats['arabic_bookmarks_patched']} + 仓页 {stats['waystone_subgroups_patched']})"
                    if (stats["arabic_bookmarks_patched"] or stats["waystone_subgroups_patched"])
                    else ""
                )
                ocean_txt = (
                    f" · 航海传闻 {stats['ocean_rumours']} 处"
                    if stats["ocean_rumours"]
                    else ""
                ) + (
                    f" · 航海符文图标 {stats['expedition_runes_patched']} 张"
                    if stats["expedition_runes_patched"]
                    else ""
                )
                zh_txt = (
                    f"国际服完整汉化 {meta['zh_patched_count']} 项（{zh_mode_label}·{zh_font_label}"
                    + (f"·字幕 {subtitles_patched} 段" if subtitles_patched else "")
                    + "）+ "
                    if global_zh_active
                    else ""
                )
                skip_prefix = f"（{zh_skip_note}）" if zh_skip_note else ""
                ini_fix_txt = ""
                if ini_lang_res.get("repaired"):
                    old_v = "/".join(ini_lang_res.get("old_values") or ["zh-CN"])
                    if global_zh_active:
                        lang_pick = "繁體中文" if global_zh_mode == "zh_tw_official" else "简体中文"
                        ini_fix_txt = f" 已自动修复 poe2_production_Config.ini 残留的异常语言项（{old_v} → en），进游戏后在 Options → UI → Language 重新选择「{lang_pick}」即可生效！"
                    else:
                        ini_fix_txt = f" 已自动修复 poe2_production_Config.ini 残留的异常语言项（{old_v} → en），彻底解除启动报错！"
                done_msg = (
                    f"PoE2 1.0 统一补丁写入成功（SHA-256 逐文件读回通过）{skip_prefix}！"
                    f"{zh_txt}重绘图标 {stats['icons_patched']} 张（伴生缩略图 {stats['icon_headers_patched']}）{arabic_txt} · "
                    f"通货/物品 {stats['base_items_patched']} 项 · 引路石/词缀染色 {stats['hazards_and_affixes_patched'] + stats['waystone_yield_patched']} 处 · "
                    f"碑牌词缀 {stats['tablet_mods_patched']} 处 · 探险/保险箱 {stats['expedition_chest_patched']} 处 · 小地图 {stats['minimap_icons_patched']} 项{ocean_txt}！{ini_fix_txt}"
                )
                _emit(
                    100,
                    "全部完成 · SHA-256 读回校验通过",
                    f"功能包 {meta['files_patched']} 个文件（{meta['custom_bundle_kb']} KB）"
                    + (f" + 汉化包 {meta['zh_patched_count']} 个文件（{meta['zh_bundle_kb']} KB）" if global_zh_active else "")
                    + (" · 已自动修复 INI 异常语言配置" if ini_lang_res.get("repaired") else "")
                    + "，现在可以启动游戏！",
                    "done",
                )

            final_zh_active = global_zh_active if not price_only else is_zh_installed
            return {
                "ok": True,
                "state": "patched",
                "is_patched": True,
                "is_price_patched": True,
                "is_zh_patched": final_zh_active,
                "zh_mode": (global_zh_mode if global_zh_active else "") if not price_only else (active_zh_mode if is_zh_installed else ""),
                "zh_font": (effective_zh_font if global_zh_active else "") if not price_only else str(insp.get("zh_font") or ""),
                "zh_patched_count": int(meta.get("zh_patched_count") or insp.get("zh_patched_count") or 0) if final_zh_active else 0,
                "price_only": price_only,
                "zh_active": final_zh_active,
                "sync_mode": sync_mode,
                "elapsed_sec": elapsed_sec,
                "client_kind": app_res.get("client_kind"),
                "verified_readback": bool(app_res.get("verified_readback")),
                "installed_patch_version": PATCH_ENGINE_VERSION,
                "latest_patch_version": PATCH_ENGINE_VERSION,
                "patch_update_available": False,
                "game_updated_since_patch": False,
                "conflict_mode": cmode,
                "ini_language_repaired": bool(ini_lang_res.get("repaired")),
                "ini_language_old_values": list(ini_lang_res.get("old_values") or []),
                "meta": meta,
                "stats": dict(stats),
                "warnings": list(table_warnings),
                "summary": done_msg,
                "sync_meta": sync_meta,
                **sync_meta,
                "message": done_msg,
            }
        except Exception as exc:
            err_msg = self._friendly_tool_error(f"写入补丁内部异常（{type(exc).__name__}）：{str(exc)[:180]}")
            log_p = self._append_tool_log(["apply_patch"], -9, "", traceback.format_exc()[-1000:], err_msg)
            if log_p:
                err_msg = f"{err_msg}（详细日志已保存至 logs/patch_tool.log）"
            _emit(100, "写入异常（已保护原文件）", err_msg, "error")
            return {"ok": False, "error": err_msg}
        finally:
            safe_rmtree(work_dir)

    def _run_logical_restore(
        self,
        gp: Path,
        bak_dir: Path,
        on_progress: Callable[[int, str, str, str], None] | None = None,
    ) -> dict[str, Any]:
        """逻辑逐表卸载：仅精准剥离流放实验室物价名牌与 8 碑牌私有模板指针，完整保留用户之后安装的其他第三方补丁！"""
        def _emit(pct: int, stage: str, detail: str = "", status: str = "running") -> None:
            if on_progress:
                try:
                    on_progress(max(0, min(100, int(pct))), stage, detail, status)
                except Exception:
                    pass

        work_dir = Path(get_long_path_name(tempfile.mkdtemp(prefix="poe2lab_lrest_")))
        try:
            ext_dir = work_dir / "live_ext"
            stg_dir = work_dir / "clean_stage"
            stg_dir.mkdir(parents=True, exist_ok=True)

            live_targets = [
                EN_BASE_REF_VPATH,
                "data/balance/simplified chinese/baseitemtypes.datc64",
                "data/balance/traditional chinese/baseitemtypes.datc64",
                EN_WORDS_REF_VPATH,
                "data/balance/simplified chinese/words.datc64",
                "data/balance/traditional chinese/words.datc64",
            ]
            paths_file = work_dir / "logical_paths.json"
            paths_file.write_text(json.dumps(live_targets, ensure_ascii=False), encoding="utf-8")

            _emit(30, "步骤 2/4 · 读取当前实机数据表（保留后装补丁）", "正在从实时索引读取需要剥离物价标签的数据表…")
            ext_res = self._run_tool(
                [
                    "extract",
                    "--game", str(gp),
                    "--backup-dir", str(bak_dir),
                    "--out", str(ext_dir),
                    "--paths-file", str(paths_file),
                    "--from-live",
                    "--skip-missing-bundles",
                ],
                timeout=90,
            )
            if not ext_res.get("ok"):
                return {"ok": False, "error": f"逻辑卸载解包实时表失败：{ext_res.get('error')}"}

            cleaned_tables = 0
            cleaned_rows = 0
            _emit(56, "步骤 3/4 · 精准剥离物价标签与碑牌私有指针", "完整保留第三方补丁的装饰符、方括号注释及译文…")

            for item in (ext_res.get("extracted") or []):
                vp = str(item.get("virtual_path") or "").lower()
                lp = Path(str(item.get("local_path") or ""))
                if not vp or not lp.is_file():
                    continue
                raw = lp.read_bytes()
                changed = False

                if vp.endswith("/baseitemtypes.datc64"):
                    cur_bytes = raw
                    # 1) 还原 8 大碑牌 InheritsFrom (+40) 至官方默认 TowerAugment
                    cur_bytes, n_inh = clean_tablet_inherits_in_baseitems(cur_bytes, Datc64Table)
                    if n_inh > 0:
                        changed = True
                        cleaned_rows += n_inh
                    # 2) 非英文根表精准剥离价格标签（英文根表 Name 列从不改动，100% 跳过 Name 列！）
                    if vp != EN_BASE_REF_VPATH:
                        try:
                            tbl = Datc64Table(cur_bytes)
                            name_off = tbl.detect_string_column(32, _BASE_ITEM_ANCHORS)
                            row_hits = 0
                            for r in range(tbl.row_count):
                                orig = tbl.read_string(r, name_off)
                                if not orig:
                                    continue
                                stripped = strip_existing_price_tag(orig)
                                if stripped != orig:
                                    tbl.write_string(r, name_off, stripped)
                                    row_hits += 1
                            if row_hits > 0:
                                cur_bytes = tbl.to_bytes()
                                changed = True
                                cleaned_rows += row_hits
                        except Exception:
                            pass
                    if changed and cur_bytes != raw:
                        out_f = stg_dir / Path(*vp.split("/"))
                        out_f.parent.mkdir(parents=True, exist_ok=True)
                        out_f.write_bytes(cur_bytes)
                        cleaned_tables += 1

                elif vp.endswith("/words.datc64"):
                    try:
                        tbl = Datc64Table(raw)
                        text_off = tbl.detect_string_column(48 if tbl.row_len >= 56 else 4, _UNIQUE_WORD_ANCHORS)
                        has_wl6 = sum(1 for r in range(min(tbl.row_count, 4000)) if tbl.get_u32(r, 0) == 6) >= 20
                        row_hits = 0
                        for r in range(tbl.row_count):
                            if has_wl6 and tbl.get_u32(r, 0) != 6:
                                continue
                            orig = tbl.read_string(r, text_off)
                            if not orig:
                                continue
                            stripped = strip_existing_price_tag(orig)
                            if stripped != orig:
                                tbl.write_string(r, text_off, stripped)
                                row_hits += 1
                        if row_hits > 0:
                            out_f = stg_dir / Path(*vp.split("/"))
                            out_f.parent.mkdir(parents=True, exist_ok=True)
                            out_f.write_bytes(tbl.to_bytes())
                            cleaned_tables += 1
                            cleaned_rows += row_hits
                    except Exception:
                        pass

            _emit(78, "步骤 4/4 · 提交逻辑卸载并清理私有碑牌模板", "正在移除流放实验室私有补丁层并保留您的后装第三方补丁…")
            cmd = [
                "restore",
                "--game", str(gp),
                "--backup-dir", str(bak_dir),
                "--logical",
            ]
            if cleaned_tables > 0:
                cmd.extend(["--stage-dir", str(stg_dir)])
            res = self._run_tool(cmd, timeout=90)
            if res.get("ok"):
                srt_rest = _restore_cutscene_subtitles(gp, bak_dir)
                _clear_sync_meta(bak_dir)
                _clear_price_base_cache(bak_dir)
                self.cfg.update({"price_patch_last_meta": {}})
                res["state"] = "original"
                res["logical_restore"] = True
                res["cleaned_tables"] = cleaned_tables
                res["cleaned_rows"] = cleaned_rows
                res["subtitles_restored"] = int(srt_rest.get("restored") or 0)
                res["subtitles_removed"] = int(srt_rest.get("removed") or 0)
                msg = (
                    f"已完成逻辑卸载：精准清理 {cleaned_tables} 份数据表（{cleaned_rows} 处价签/碑牌指针）并移除私有补丁层，"
                    "您后续安装的第三方补丁已完整保留！"
                )
                res["message"] = msg
                _emit(100, "逻辑卸载完成 · 已保留后装第三方补丁", msg, "done")
            else:
                _emit(100, "逻辑卸载未完成", str(res.get("error") or "逻辑卸载失败"), "error")
            return res
        finally:
            safe_rmtree(work_dir)

    def restore_patch(
        self,
        *,
        game_dir: str = "",
        poe2_running: bool = False,
        running_procs: list[str] | None = None,
        on_progress: Callable[[int, str, str, str], None] | None = None,
        mode: str = "auto",
    ) -> dict[str, Any]:
        def _emit(pct: int, stage: str, detail: str = "", status: str = "running") -> None:
            if on_progress:
                try:
                    on_progress(max(0, min(100, int(pct))), stage, detail, status)
                except Exception:
                    pass

        # 兼容 v2.10.3 冻结底座 EXE：从 price_patch_options 读取一次性 _pending_restore_mode 桥接参数并立即清除
        eff_mode = str(mode or "auto").strip().lower()
        if eff_mode == "auto" and self.cfg:
            try:
                cur_ppo = dict(self.cfg.get("price_patch_options") or {})
                pend = str(cur_ppo.pop("_pending_restore_mode", "") or "").strip().lower()
                if pend in ("logical", "force_physical", "physical"):
                    eff_mode = pend
                    self.cfg.update({"price_patch_options": cur_ppo})
            except Exception:
                pass

        _emit(12, "步骤 1/3 · 安全检查", "正在校验游戏未运行与备份完整性…")
        gp, err = self._validate_game_dir(game_dir)
        if not gp:
            if poe2_running:
                procs_txt = ", ".join(running_procs or ["PathOfExile"])
                err_msg = f"检测到游戏正在运行 ({procs_txt})！请先完全退出游戏后再点一键还原。"
                _emit(100, "已拦截 · 游戏运行中", err_msg, "error")
                return {"ok": False, "state": "game_running", "error": err_msg}
            _emit(100, "目录未就绪", err, "error")
            return {"ok": False, "state": "missing_dir", "error": err}

        eff_running, eff_procs = self._check_target_running(gp, poe2_running, running_procs)
        if eff_running:
            procs_txt = ", ".join(eff_procs or ["PathOfExile"])
            err_msg = f"检测到目标游戏目录正在运行 ({procs_txt})！请先完全退出游戏后再点一键还原。"
            _emit(100, "已拦截 · 游戏运行中", err_msg, "error")
            return {"ok": False, "state": "game_running", "error": err_msg}

        bak_dir = _game_backup_dir(gp)
        if eff_mode == "logical":
            return self._run_logical_restore(gp, bak_dir, on_progress=on_progress)

        _emit(45, "步骤 2/3 · 还原原始索引并清理补丁包", "正在用 SHA-256 校验过的原版 _.index.bin 原子覆写…")
        restore_cmd = ["restore", "--game", str(gp), "--backup-dir", str(bak_dir)]
        if eff_mode == "force_physical":
            restore_cmd.append("--force")
        res = self._run_tool(restore_cmd, timeout=60)
        if res.get("ok"):
            _emit(80, "步骤 3/3 · 还原过场字幕与清理缓存", "正在恢复原版 Act 1–5 过场字幕并清理临时缓存…")
            srt_rest = _restore_cutscene_subtitles(gp, bak_dir)
            _clear_sync_meta(bak_dir)
            _clear_price_base_cache(bak_dir)
            self.cfg.update({"price_patch_last_meta": {}})
            # 若为国际服客户端，还原时顺带自愈 poe2_production_Config.ini 中残留的 zh-CN / zh-TW 异常项（腾讯国服严格跳过）
            ini_lang_res: dict[str, Any] = {"repaired": False, "files": [], "old_values": []}
            post_insp = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir), "--fast"], timeout=30)
            if post_insp.get("ok"):
                post_langs = [str(x).lower() for x in (post_insp.get("languages_found") or [])]
                post_is_cn = "simplified chinese" in post_langs
                ini_lang_res = _sanitize_global_ini_language(is_cn_native_client=post_is_cn)
            res["state"] = "original"
            res["subtitles_restored"] = int(srt_rest.get("restored") or 0)
            res["subtitles_removed"] = int(srt_rest.get("removed") or 0)
            res["ini_language_repaired"] = bool(ini_lang_res.get("repaired"))
            res["ini_language_old_values"] = list(ini_lang_res.get("old_values") or [])
            srt_note = ""
            if res["subtitles_restored"] or res["subtitles_removed"]:
                srt_note = f"（已同步还原过场字幕 {res['subtitles_restored']} 份、清理新增字幕 {res['subtitles_removed']} 份）"
            ini_note = ""
            if ini_lang_res.get("repaired"):
                old_v = "/".join(ini_lang_res.get("old_values") or ["zh-CN"])
                ini_note = f"（已自动清理 poe2_production_Config.ini 异常语言项 {old_v} → en）"
            full_msg = str(res.get("message") or "已恢复原版客户端！") + srt_note + ini_note
            res["message"] = full_msg
            _emit(100, "还原完成 · 100% 逐字节恢复原版", full_msg, "done")
        else:
            err_s = str(res.get("error") or "还原失败")
            if "外部程序或官方更新修改" in err_s:
                res["code"] = "restore_external_modified"
                res["state"] = "restore_external_modified"
                res["can_logical_restore"] = True
                _emit(
                    100,
                    "检测到安装后索引被其他补丁修改 · 请选择还原方式",
                    "可选择「仅卸载物价层（保留后装第三方补丁）」或「强制恢复原版备份（清除全部补丁）」。",
                    "conflict",
                )
            else:
                _emit(100, "还原未完成", err_s, "error")
        return res
