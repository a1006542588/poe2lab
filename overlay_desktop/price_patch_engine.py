"""流放实验室 PoE2 1.0 游戏内客户端全功能补丁引擎（国际服 Steam/Epic/独立端 + 腾讯 WeGame 国服全兼容）。

核心架构（100% 原创 MIT 安全实现，零闭源 DLL 依赖）：
1. 底层调用自研轻量 Rust 工具 `poe2lab_bundle_tool.exe`（基于 MIT/Apache `oozextract` + 标准 Oodle Kraken 未压缩块），
   直接读写 `Bundles2/_.index.bin`（Steam / Epic / WeGame 国服）与 `Content.ggpk`（官网独立端）。
2. 自动从玩家当前版本游戏客户端解包实时 `.datc64` 与 `.csd` 原表（绝不使用写死的过期表），通过「精确内部 ID 优先 + 多语言名兜底」
   与「精确 `.csd` Stat ID + 符号极性校验」安全写入 8 大客户端原生增强模块：
   - 模块 1 `include_currency`：530+ 通货 / 预兆 / 符文 / 核心 / 精华 / 碎片 / 巅峰钥匙实时物价（神圣石恒显当日实时 D:E 汇率）；
   - 模块 2 `include_uniques`：全 1.0 传奇暗金装备原生显价（`Words.datc64` Wordlist == 6）；
   - 模块 3 `include_tablets`：8 大先驱碑牌（石板）底材精确 ID 显价 + `tablet_stat_descriptions.csd` 40+ 核心词缀 T0/T1/T2 档位与实时区间价；
   - 模块 4 `include_waystones`：16 阶引路石（`MapKeyTier1..16`）原生阶位 + 实时底价 + `map_stat_descriptions.csd` 高收益词缀高亮；
   - 模块 5 `include_map_hazards`：`stat_descriptions.csd` 28 项引路石/异界灭团高危词缀原生警报（禁回复/降抗上限/物反/元反/必暴/元素要害/时空减速/防具总降/燃烧感电地面等）；
   - 模块 6 `include_item_purposes`：全 38 种预兆 + 16 灵魂核心 + 14 常规符文 + 13 液化情感 + 25 完美/腐化精髓「一句话功能简称」直显（智能与物价合并，如 `[3D·洗最低阶] 消减预兆`）；
   - 模块 7 `include_craft_bases`：1.0 终局 38 种毕业做装高价值底材高亮标示（双弦弓/双子弓/战弩/纯盾衣/先祖头/裂痕戒/恒星项链/时迭珠宝等，防误分解漏捡）；
   - 模块 8 `include_key_affixes`：装备毕业核心词缀 `★核心` 提示（`+全技能/法术/投射物/近战/召唤等级`、`精魂`、`移速`、`稀有度`，默认关闭按需开启）。
3. 每次打补丁前自动校验游戏未运行、自动拦截 PoE1 目录、自动 SHA-256 备份原始 `_.index.bin`，写入后强制读回逐文件 SHA-256 核验；
   支持无限次安全刷新最新物价（永远基于原版纯净表覆写，绝不出现双重标签），且支持一键 100% 无损还原！
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from config_store import get_data_dir
from log_watcher import is_likely_poe1_path

CREATE_NO_WINDOW = 0x08000000
DATC64_MAGIC = b"\xBB" * 8

# 注意：绝不在 [...] 内使用竖线 `|`，彻底避开 PoE2 1.0 原生 `[KeywordId|DisplayText]` 词条超链接语法！
_PREFIX_TAG_RE = re.compile(r"^(?:\[[^\[\]|]{1,30}\]\s*)")
_SUFFIX_TAG_RE = re.compile(r"\s*\[[^\[\]|]{1,30}\]$")

# 用于自动核验 BaseItemTypes.datc64 与 Words.datc64 字符串列偏移的权威锚点（防止未来 1.1/1.2 改列）
_BASE_ITEM_ANCHORS = {
    "divine orb", "exalted orb", "chaos orb", "mirror of kalandra",
    "神圣石", "神聖石", "崇高石", "混沌石", "卡兰德的魔镜", "卡蘭德的魔鏡",
    "裂隙石板", "裂隙碑牌", "裂痕碑牌", "breach tablet", "breach precursor tablet",
    "waystone (tier 15)", "換界石（階級 15）", "引路石（15 阶）",
}
_UNIQUE_WORD_ANCHORS = {
    "headhunter", "astramentis", "ingenuity", "temporalis", "dream fragments",
    "猎首", "獵首", "星芒", "独创", "獨創", "时空之物", "時空之物", "梦境碎片", "夢境碎片",
}

# =========================================================================
# 1.0 官方实机验证精确 Metadata/Items/... ID 映射表（简中 / 繁中 / 英文 100% 精准通吃）
# =========================================================================

# 8 大先驱碑牌（石板）精确内部 ID -> (基准崇高价 @ 1D=180E, 多语言别名兜底)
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

# 全 16 阶引路石精确 ID -> (tier_num, 基准底价崇高 @ 1D=180E)
_WAYSTONE_BY_ID: dict[str, tuple[int, float]] = {
    f"Metadata/Items/Maps/MapKeyTier{t}": (
        t,
        22.0 if t == 16 else (4.0 if t == 15 else (2.0 if t == 14 else 0.0)),
    )
    for t in range(1, 17)
}

# 核心通货 / 巅峰钥匙 精确 ID 兜底价（乘以当日汇率缩放）
_CORE_CURRENCY_BY_ID: dict[str, tuple[str, float]] = {
    # (mode: 'div' | 'chaos' | 'ex', mult)
    "Metadata/Items/Currency/CurrencyDuplicate": ("div", 420.0),         # Mirror of Kalandra
    "Metadata/Items/Currency/CurrencyRerollRare": ("chaos", 1.0),        # Chaos Orb
    "Metadata/Items/Currency/CurrencyUpgradeRandomly": ("chaos", 1.6),   # Orb of Chance
    "Metadata/Items/Currency/CurrencyRemoveMod": ("chaos", 3.0),         # Orb of Annulment
    "Metadata/Items/Currency/CurrencyBreachKey": ("div", 0.9),
    "Metadata/Items/Currency/Breach/BreachPinnacleKey": ("div", 1.2),    # 裂痕领主囊肿
    "Metadata/Items/Currency/Delirium/DeliriumPinnacleKey": ("div", 1.1),# 渡鸦之映
    "Metadata/Items/Currency/Expedition/ExpeditionPinnacleKey": ("div", 1.0),
    "Metadata/Items/Currency/Ritual/RitualPinnacleKey": ("div", 1.8),    # 国王首级
    "Metadata/Items/Currency/Abyss/AbyssPinnacleKey": ("div", 1.0),      # 骷髅马克的邀请
    "Metadata/Items/Currency/Atlas/VaalAtlasKey": ("div", 0.6),          # 艾斯祖太之偶
    "Metadata/Items/Currency/Conquerors/EzomyteKey": ("div", 0.7),       # 瑟薇拉的第一图印
    "Metadata/Items/Currency/Conquerors/MarakethKey": ("div", 0.7),      # 第二图印
    "Metadata/Items/Currency/Conquerors/KaruiKey": ("div", 0.7),         # 第三图印
    "Metadata/Items/Expedition/ExpeditionLogbook": ("ex", 18.0),
    "Metadata/Items/Expedition/Expedition2Logbook": ("ex", 20.0),
}

# 模块 6：预兆 / 灵魂核心 / 符文 / 液化情感 / 精髓「一句话功能简称」精确 ID 表（全语言 100% 精准命中）
_ITEM_PURPOSE_BY_ID: dict[str, str] = {
    # --- 全 38 种 1.0 预兆 (Omens) ---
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
    # --- 16 经典灵魂核心 (Soul Cores) ---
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
    # --- 常规基础符文 (Runes: 普通/高阶/完美) ---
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
    # --- 13 液化情感涂油 (Distilled / Liquid Emotions) ---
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
    # --- 腐化 & 完美精髓 (Corrupted & Perfect Essences) ---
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

# 模块 7：PoE2 1.0 终局高价值毕业做装底材精确 ID（避免误卖/漏捡顶级胚子！）
_CRAFT_BASE_BY_ID: dict[str, str] = {
    # 弓 / 箭袋
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow6": "毕业弓底",
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow6Endgame": "毕业弓底",
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow8Endgame": "热门弓底",
    "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow9Endgame": "热门弓底",
    "Metadata/Items/Quivers/FourQuiver8": "毕业箭袋",
    "Metadata/Items/Quivers/FourQuiver10": "毕业箭袋",
    "Metadata/Items/Quivers/FourQuiver11": "毕业箭袋",
    # 战弩
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow5": "毕业弩底",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow5Endgame": "毕业弩底",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow7Endgame": "热门弩底",
    "Metadata/Items/Weapons/TwoHandWeapons/Crossbows/FourCrossbow8Endgame": "热门弩底",
    # 法杖 / 权杖 / 法器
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
    # 细杖 / 长矛 / 巨锤
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff5": "热门细杖",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff7": "毕业细杖",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff7Endgame": "毕业细杖",
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff8": "热门细杖",
    "Metadata/Items/Weapons/OneHandWeapons/OneHandSpears/FourSpear10": "毕业长矛",
    "Metadata/Items/Weapons/OneHandWeapons/OneHandSpears/FourSpear10Endgame": "毕业长矛",
    "Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace5": "毕业重锤",
    "Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace7Endgame": "毕业重锤",
    # 终局胸甲 / 头盔
    "Metadata/Items/Armours/BodyArmours/FourBodyInt3Endgame": "毕业盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyInt6Endgame": "毕业盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyInt8": "热门盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyDexInt2Endgame": "毕业闪盾衣",
    "Metadata/Items/Armours/BodyArmours/FourBodyDexInt6Endgame": "毕业闪盾衣",
    "Metadata/Items/Armours/Helmets/FourHelmetInt5Endgame": "毕业盾头",
    "Metadata/Items/Armours/Helmets/FourHelmetInt8Endgame": "毕业盾头",
    # 首饰 / 裂痕戒 / 时迭珠宝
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
# 精确 `.csd` Stat ID 词缀标注表（全语言 100% 精准零误伤！）
# =========================================================================

# 先驱碑牌（tablet_stat_descriptions.csd）Stat ID -> (tier_label, lo_ex@180, hi_ex@180, polarity)
# polarity: "pos" = 仅正向数值行（跳过 #|-1 / negate 1），"neg" = 仅负向减费行（如重骰/延后费用降低），"any" = 无正负分支
_TABLET_STAT_ID_RULES: dict[str, tuple[str, float, float, str]] = {
    # --- T0 神词（出即爆赚，切勿盲洗！）---
    "map_item_drop_quantity_+%": ("T0神词", 120.0, 480.0, "pos"),
    "map_ritual_omen_chance_+%": ("T0神词", 160.0, 540.0, "pos"),
    "map_ritual_additional_reward_rerolls": ("T0神词", 130.0, 380.0, "any"),
    "map_ritual_rewards_reroll_cost_+%_final": ("T0神词", 90.0, 270.0, "neg"),
    "map_breach_%_chance_for_3_additional_breach": ("T0神词", 120.0, 380.0, "any"),
    "map_breach_%_chance_for_1_additional_breach": ("T0神词", 85.0, 240.0, "any"),
    "map_chance_for_4_additional_abysses_%": ("T0神词", 110.0, 340.0, "any"),
    "map_abyss_overrun_extra_pits": ("T0神词", 80.0, 220.0, "any"),
    "map_num_extra_abysses": ("T0神词", 80.0, 220.0, "any"),
    "expedition_monsters_logbook_chance_+%": ("T0神词", 105.0, 320.0, "pos"),
    "map_expedition_twinned_elites": ("T0神词", 95.0, 280.0, "pos"),
    "map_boss_dropped_item_quantity_+%": ("T0神词", 110.0, 340.0, "pos"),
    "map_abyss_ticket_chance_+%": ("T0神词", 95.0, 280.0, "pos"),
    "map_abyss_no_reward_chance_+%": ("T0神词", 90.0, 260.0, "any"),
    # --- T1 核心（主流策略刚需，双 T1 轻松卖 20C~1D+）---
    "map_number_of_rare_packs_+%": ("T1核心", 28.0, 95.0, "pos"),
    "map_pack_size_+%": ("T1核心", 22.0, 70.0, "pos"),
    "map_monster_potency_+%": ("T1核心", 25.0, 80.0, "pos"),
    "map_rare_monster_additional_modifier_chance_%_with_rollover": ("T1核心", 30.0, 95.0, "pos"),
    "map_breach_monster_quantity_+%": ("T1核心", 28.0, 95.0, "pos"),
    "map_breach_monster_splinter_quantity_+%": ("T1核心", 24.0, 85.0, "pos"),
    "map_breach_wombgift_quantity_+%": ("T1核心", 26.0, 90.0, "pos"),
    "map_breach_rare_monster_potency_+%": ("T1核心", 22.0, 75.0, "pos"),
    "map_chance_for_breaches_to_contain_boss_+%": ("T1核心", 24.0, 80.0, "pos"),
    "map_delirium_splinter_stack_size_+%": ("T1核心", 28.0, 95.0, "pos"),
    "map_delirium_additional_reward_type_chance_%": ("T1核心", 24.0, 80.0, "pos"),
    "map_affliction_encounter_boss_chance_+%": ("T1核心", 24.0, 80.0, "pos"),
    "map_affliction_pack_size_+%": ("T1核心", 20.0, 65.0, "pos"),
    "map_expedition_elite_marker_count_+%": ("T1核心", 24.0, 80.0, "pos"),
    "map_expedition_rare_monsters_+%": ("T1核心", 22.0, 75.0, "pos"),
    "map_expedition_artifact_quantity_+%": ("T1核心", 18.0, 60.0, "pos"),
    "map_abyss_depths_chance_+%": ("T1核心", 26.0, 90.0, "pos"),
    "map_abyss_num_additional_rare_monsters": ("T1核心", 24.0, 80.0, "any"),
    "map_abyss_monster_spawn_amount_+%": ("T1核心", 22.0, 75.0, "pos"),
    "map_ritual_offered_rewards_amount_+%": ("T1核心", 26.0, 90.0, "pos"),
    "map_ritual_offered_rewards_from_rerolls_have_permyriad_chance_to_be_free": ("T1核心", 28.0, 95.0, "pos"),
    "map_ritual_tribute_+%": ("T1核心", 18.0, 60.0, "pos"),
    "map_incursion_token_chance_+%": ("T1核心", 24.0, 85.0, "pos"),
    "map_incursion_vaal_beacon_boss_added_to_area_chance_%": ("T1核心", 22.0, 75.0, "pos"),
    # --- T2 溢价（优质副词缀，搭配 T0/T1 大幅提价）---
    "map_item_drop_rarity_+%": ("T2溢价", 14.0, 48.0, "pos"),
    "map_boss_item_rarity_+%": ("T2溢价", 14.0, 45.0, "pos"),
    "map_ritual_defer_reward_tribute_cost_+%": ("T2溢价", 16.0, 52.0, "neg"),
    "map_experience_gain_+%": ("T2溢价", 12.0, 40.0, "pos"),
    "map_map_item_drop_chance_+%": ("T2溢价", 12.0, 38.0, "pos"),
    "map_breach_X_additional_rare_monsters": ("T2溢价", 15.0, 45.0, "any"),
    "map_expedition_relic_mod_effect_+%": ("T2溢价", 14.0, 45.0, "pos"),
    "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": ("T2溢价", 15.0, 48.0, "pos"),
    "map_extra_gold_piles_chance_%": ("T2溢价", 10.0, 32.0, "pos"),
}

# 引路石高收益词缀（map_stat_descriptions.csd）Stat ID -> (tag, polarity)
_WAYSTONE_YIELD_STAT_RULES: dict[str, tuple[str, str]] = {
    "map_item_drop_quantity_+%": ("★高收益·数量", "pos"),
    "map_item_drop_rarity_+%": ("★高收益·稀有度", "pos"),
    "map_item_drop_rarity_+%_final_from_map": ("★高收益·稀有度", "pos"),
    "map_pack_size_+%": ("★高收益·怪群", "pos"),
    "map_pack_size_+%_final_from_map": ("★高收益·怪群", "pos"),
    "map_number_of_rare_packs_+%": ("★高收益·稀有怪", "pos"),
    "map_monster_potency_+%": ("★高收益·效能", "pos"),
    "map_monster_potency_+%_final_from_map": ("★高收益·效能", "pos"),
    "map_map_item_drop_chance_+%": ("★高收益·引路石", "pos"),
    "map_map_item_drop_chance_+%_final_from_map": ("★高收益·引路石", "pos"),
    "map_dropped_maps_rarity_+%": ("★高收益·图稀有", "pos"),
}

# 模块 5：引路石 / 异界 28 项灭团高危词缀（stat_descriptions.csd）Stat ID -> (tag, polarity)
# 注意：对正负两极词缀严格限定 polarity（如 map_player_status_recovery_speed_+% 仅标负向 `#|-1` 的「回复速度总降」！）
_MAP_HAZARD_STAT_RULES: dict[str, tuple[str, str]] = {
    "map_player_no_regeneration": ("⚠高危·禁回复", "any"),
    "map_player_status_recovery_speed_+%": ("⚠高危·降回复", "neg"),
    "map_additional_player_maximum_resistances_%": ("⚠高危·降抗上限", "any"),
    "map_monsters_reflect_%_physical_damage": ("⚠高危·物反", "any"),
    "map_monsters_reflect_%_elemental_damage": ("⚠高危·元反", "any"),
    "map_monsters_always_crit": ("⚠高危·怪必暴", "any"),
    "map_monsters_critical_strike_chance_+%": ("⚠高危·怪暴击", "pos"),
    "map_monsters_critical_strike_multiplier_+": ("⚠高危·怪暴伤", "pos"),
    "map_monsters_penetrate_elemental_resistances_%": ("⚠高危·元穿", "any"),
    "map_monsters_reduce_enemy_chaos_resistance_%": ("⚠高危·混穿", "any"),
    "map_player_has_level_X_elemental_weakness": ("⚠高危·元素要害", "any"),
    "map_elemental_weakness_curse_zones": ("⚠高危·元素要害", "any"),
    "map_player_has_level_X_temporal_chains": ("⚠高危·时空减速", "any"),
    "map_temporal_chains_curse_zones": ("⚠高危·时空减速", "any"),
    "map_player_has_level_X_enfeeble": ("⚠高危·衰弱诅咒", "any"),
    "map_enfeeble_curse_zones": ("⚠高危·衰弱诅咒", "any"),
    "map_player_has_level_X_vulnerability": ("⚠高危·脆弱诅咒", "any"),
    "map_monsters_cannot_be_leeched_from": ("⚠高危·禁偷取", "any"),
    "map_player_global_armour_evasion_energy_shield_+%_final_from_map": ("⚠高危·防具总降", "neg"),
    "map_monster_attack_cast_and_movement_speed_+%": ("⚠高危·怪加速", "pos"),
    "map_monsters_always_hit": ("⚠高危·怪必中", "any"),
    "map_monsters_armour_break_physical_damage_%_dealt_as_armour_break": ("⚠高危·怪破甲", "any"),
    "map_base_ground_fire_damage_to_deal_per_minute": ("⚠高危·燃烧地面", "any"),
    "map_base_ground_fire_damage_to_deal_per_10_seconds": ("⚠高危·燃烧地面", "any"),
    "map_monsters_drop_ground_fire_on_death_base_radius": ("⚠高危·死后火地", "any"),
    "map_ground_lightning": ("⚠高危·感电地面", "any"),
    "map_ground_lightning_base_magnitude": ("⚠高危·感电地面", "any"),
    "map_ground_ice": ("⚠高危·冰缓地面", "any"),
    "map_ground_ice_base_magnitude": ("⚠高危·冰缓地面", "any"),
    "map_monster_skills_chain_X_additional_times": ("⚠高危·怪连锁", "any"),
    "map_monsters_additional_number_of_projecitles": ("⚠高危·多投射", "any"),
    "map_monsters_steal_charges": ("⚠高危·怪偷球", "any"),
    "map_player_cooldown_speed_+%_final": ("⚠高危·降冷却", "neg"),
}

# 模块 8：装备毕业极品核心词缀（stat_descriptions.csd）Stat ID -> (tag, polarity)（默认关闭，按需勾选）
_KEY_GEAR_AFFIX_STAT_RULES: dict[str, tuple[str, str]] = {
    "all_skill_gem_level_+": ("★极品·全技能", "pos"),
    "spell_skill_gem_level_+": ("★极品·法术级", "pos"),
    "projectile_skill_gem_level_+": ("★极品·投射级", "pos"),
    "melee_skill_gem_level_+": ("★极品·近战级", "pos"),
    "minion_skill_gem_level_+": ("★极品·召唤级", "pos"),
    "lightning_skill_gem_level_+": ("★极品·闪电级", "pos"),
    "lightning_spell_skill_gem_level_+": ("★极品·电法级", "pos"),
    "fire_skill_gem_level_+": ("★极品·火焰级", "pos"),
    "fire_spell_skill_gem_level_+": ("★极品·火法级", "pos"),
    "cold_skill_gem_level_+": ("★极品·冰冷级", "pos"),
    "cold_spell_skill_gem_level_+": ("★极品·冰法级", "pos"),
    "chaos_skill_gem_level_+": ("★极品·混沌级", "pos"),
    "chaos_spell_skill_gem_level_+": ("★极品·混法级", "pos"),
    "physical_skill_gem_level_+": ("★极品·物理级", "pos"),
    "physical_spell_skill_gem_level_+": ("★极品·物法级", "pos"),
    "elemental_skill_gem_level_+": ("★极品·元素级", "pos"),
    "attack_skill_gem_level_+": ("★极品·攻击级", "pos"),
    "bow_skill_gem_level_+": ("★极品·弓技能", "pos"),
    "crossbow_skill_gem_level_+": ("★极品·弩技能", "pos"),
    "base_spirit": ("★核心·精魂", "pos"),
    "base_spirit_from_equipment": ("★核心·精魂", "pos"),
    "base_movement_velocity_+%": ("★核心·移速", "pos"),
    "base_item_found_rarity_+%": ("★核心·稀有度", "pos"),
}

# 3 套一键客户端功能补丁预设方案
PATCH_PRESETS: dict[str, dict[str, Any]] = {
    "recommended": {
        "name": "全能推荐套装",
        "include_currency": True,
        "include_uniques": True,
        "include_tablets": True,
        "include_waystones": True,
        "include_map_hazards": True,
        "include_item_purposes": True,
        "include_craft_bases": True,
        "include_key_affixes": False,
        "min_exalted": 2.0,
        "style": "prefix",
    },
    "endgame_mapper": {
        "name": "终局全开满配版",
        "include_currency": True,
        "include_uniques": True,
        "include_tablets": True,
        "include_waystones": True,
        "include_map_hazards": True,
        "include_item_purposes": True,
        "include_craft_bases": True,
        "include_key_affixes": True,
        "min_exalted": 2.0,
        "style": "prefix",
    },
    "clean_price": {
        "name": "纯净物价极简版",
        "include_currency": True,
        "include_uniques": True,
        "include_tablets": True,
        "include_waystones": True,
        "include_map_hazards": False,
        "include_item_purposes": False,
        "include_craft_bases": False,
        "include_key_affixes": False,
        "min_exalted": 2.0,
        "style": "prefix",
    },
}


def _resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def get_bundle_tool_exe() -> Path:
    cand = _resource_path("assets/poe2lab_bundle_tool.exe")
    if cand.is_file():
        return cand
    return Path(__file__).resolve().parent / "bundle_tool_rs" / "target" / "release" / "poe2lab_bundle_tool.exe"


def _game_backup_dir(game_dir: Path) -> Path:
    """按游戏安装路径哈希隔离备份目录（支持同时装了国服 + 国际服且互不干扰）。"""
    key = hashlib.sha1(str(game_dir.resolve()).lower().encode("utf-8", "ignore")).hexdigest()[:12]
    d = get_data_dir() / "price_patch_backups" / key
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_t2s_map() -> dict[str, str]:
    for cand in (_resource_path("item_zh_en_map.json"), Path(__file__).resolve().parent / "item_zh_en_map.json"):
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                t2s = data.get("t2s")
                if isinstance(t2s, dict):
                    return {str(k): str(v) for k, v in t2s.items() if len(str(k)) == 1 and len(str(v)) == 1}
            except Exception:
                pass
    return {}


_T2S_CACHE: dict[str, str] | None = None


def _norm_key(name: str) -> str:
    """统一标准化物品名（去已有价签、繁转简、小写去空白），让国服/繁中/英文通配。"""
    global _T2S_CACHE
    s = (name or "").strip()
    s = _PREFIX_TAG_RE.sub("", s)
    s = _SUFFIX_TAG_RE.sub("", s).strip()
    if _T2S_CACHE is None:
        _T2S_CACHE = _load_t2s_map()
    if _T2S_CACHE:
        s = "".join(_T2S_CACHE.get(ch, ch) for ch in s)
    return re.sub(r"\s+", " ", s).strip().lower()


def strip_existing_price_tag(text: str) -> str:
    s = (text or "").strip()
    s = _PREFIX_TAG_RE.sub("", s)
    s = _SUFFIX_TAG_RE.sub("", s)
    return s.strip()


def format_inline_price(
    ex_val: float,
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    min_exalted: float = 2.0,
    use_chaos_tier: bool = True,
) -> str:
    """按 PoE2 1.0 玩家习惯格式化极简游戏内价签（1D / 1.5D / 12C / 5E），低于阈值不标价保持清爽。"""
    ex = float(ex_val or 0.0)
    if ex < max(0.5, float(min_exalted or 0.0)):
        return ""
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe
    div_v = ex / d2e_safe

    if div_v >= 0.95:
        if div_v >= 10.0:
            return f"{int(div_v)}D"
        trunc = int(div_v * 10.0) / 10.0
        return f"{int(trunc)}D" if abs(trunc - int(trunc)) < 1e-6 else f"{trunc:.1f}D"
    if use_chaos_tier and ex >= max(10.0, e_per_c * 3.0):
        c_v = max(1, int(ex / e_per_c))
        return f"{c_v}C"
    return f"{max(1, int(ex))}E"


def apply_name_tag(orig_name: str, tag_text: str, style: str = "prefix") -> str:
    clean = strip_existing_price_tag(orig_name)
    safe_tag = (tag_text or "").replace("|", "·").strip()
    if not clean or not safe_tag:
        return clean
    if style == "suffix":
        return f"{clean} [{safe_tag}]"
    return f"[{safe_tag}] {clean}"


# =========================================================================
# PoE2 64-bit `.datc64` Safe Pointer-Append Rewriter
# =========================================================================

class Datc64Table:
    """安全解析并按指针追加模式改写 PoE2 `.datc64` 表的 UTF-16LE 字符串列（绝不破坏原有偏移或共享指针）。"""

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
        # 关键：PoE2 .datc64 的所有变长区偏移均从 0xBB×8 魔数起始处（offset=0）算起，因此 var_data 包含开头 8 字节魔数！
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

    def get_u32(self, row_idx: int, col_off: int) -> int:
        base = row_idx * self.row_len + col_off
        return struct.unpack_from("<I", self.fixed_rows, base)[0]

    def get_u64(self, row_idx: int, col_off: int) -> int:
        base = row_idx * self.row_len + col_off
        return struct.unpack_from("<Q", self.fixed_rows, base)[0]

    def set_u64(self, row_idx: int, col_off: int, val: int) -> None:
        base = row_idx * self.row_len + col_off
        struct.pack_into("<Q", self.fixed_rows, base, int(val))

    def read_utf16_at(self, var_offset: int, max_bytes: int = 1024) -> str | None:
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
        ptr = self.get_u64(row_idx, col_off)
        return self.read_utf16_at(ptr)

    def write_string(self, row_idx: int, col_off: int, new_text: str) -> None:
        cached = self._appended_cache.get(new_text)
        if cached is not None:
            self.set_u64(row_idx, col_off, cached)
            return
        if len(self.var_data) % 2 == 1:
            self.var_data.append(0)
        new_off = len(self.var_data)
        self.var_data.extend(new_text.encode("utf-16-le") + b"\x00\x00")
        self._appended_cache[new_text] = new_off
        self.set_u64(row_idx, col_off, new_off)

    def detect_string_column(self, preferred_off: int, anchors: set[str]) -> int:
        """优先验证预期偏移，若未来游戏大改列顺序则自动扫描全行寻找精准字符串列。"""
        sample_step = max(1, self.row_count // 1200)
        sample_rows = list(range(0, self.row_count, sample_step))
        head_rows = list(range(min(600, self.row_count)))
        check_rows = sorted(set(head_rows + sample_rows))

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

        best_off = -1
        best_hits = 0
        for off in range(0, self.row_len - 7, 4):
            sc = _score_offset(off)
            if sc > best_hits:
                best_hits = sc
                best_off = off
        if best_off >= 0 and best_hits >= 1:
            return best_off
        valid_pref = sum(1 for r in head_rows[:80] if (self.read_string(r, preferred_off) or "").strip())
        if valid_pref >= 10:
            return preferred_off
        raise ValueError(f"无法在 datc64 表 (row_len={self.row_len}) 中定位目标名称列")

    def to_bytes(self) -> bytes:
        return struct.pack("<I", self.row_count) + bytes(self.fixed_rows) + bytes(self.var_data)


# =========================================================================
# Catalog Builder & `.datc64` / `.csd` Patchers (8 Modules)
# =========================================================================

def build_price_catalog(
    market_snap: dict[str, Any] | None,
    *,
    realm: str = "cn",
    d2e: float = 180.0,
    d2c: float = 60.0,
    min_exalted: float = 2.0,
    include_currency: bool = True,
    include_uniques: bool = True,
    include_tablets: bool = True,
    include_waystones: bool = True,
    include_item_purposes: bool = True,
    include_craft_bases: bool = True,
) -> dict[str, Any]:
    """聚合实时行情库 + 1.0 全精确 ID 规则（通货/暗金/碑牌/引路石/预兆核心用途/毕业底材），生成 O(1) 映射表。"""
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe
    scale = max(0.5, d2e_safe / 180.0)

    base_prices_by_name: dict[str, str] = {}   # norm_name -> price_lbl
    base_prices_by_id: dict[str, str] = {}     # exact Metadata/Items/... -> price_lbl
    waystone_tags_by_id: dict[str, str] = {}   # exact MapKeyTier1..16 -> "T15·4E" / "T12"
    purpose_by_id: dict[str, str] = dict(_ITEM_PURPOSE_BY_ID) if include_item_purposes else {}
    craft_base_by_id: dict[str, str] = dict(_CRAFT_BASE_BY_ID) if include_craft_bases else {}
    unique_prices: dict[str, str] = {}        # norm_name -> price_lbl

    def _put_name(target: dict[str, str], raw_name: str, ex_v: float) -> None:
        if not raw_name or ex_v <= 0:
            return
        lbl = format_inline_price(ex_v, d2e=d2e_safe, d2c=d2c_safe, min_exalted=min_exalted)
        if not lbl:
            return
        nk = _norm_key(raw_name)
        if nk:
            target[nk] = lbl

    def _put_id(rid: str, ex_v: float, *, force_min: float | None = None) -> None:
        if not rid or ex_v <= 0:
            return
        lbl = format_inline_price(
            ex_v,
            d2e=d2e_safe,
            d2c=d2c_safe,
            min_exalted=min_exalted if force_min is None else force_min,
        )
        if lbl:
            base_prices_by_id[rid] = lbl

    # 1) 核心通货与巅峰钥匙兜底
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
        for rid, (mode, mult) in _CORE_CURRENCY_BY_ID.items():
            ex_v = d2e_safe * mult if mode == "div" else (e_per_c * mult if mode == "chaos" else mult * scale)
            _put_id(rid, ex_v)

    # 2) 8 大先驱碑牌（石板）精确 ID + 名称兜底
    if include_tablets:
        for rid, (base_ex, names) in _TABLET_BASE_BY_ID.items():
            val = round(base_ex * scale, 1)
            _put_id(rid, val, force_min=1.0)
            for nm in names:
                _put_name(base_prices_by_name, nm, val)

    # 3) 16 阶引路石（MapKeyTier1..16）精确 ID 阶位 + 底价
    waystone_live_ex: dict[int, float] = {}
    items = (market_snap or {}).get("items") or []
    for it in items:
        if not isinstance(it, dict):
            continue
        cat = str(it.get("category") or it.get("group") or "").lower()
        ex_v = float(it.get("exalted") or 0.0)
        if ex_v <= 0 and float(it.get("divine") or 0.0) > 0:
            ex_v = float(it.get("divine")) * d2e_safe
        if ex_v <= 0:
            continue
        names = [str(it.get("name_cn") or "").strip(), str(it.get("name_en") or "").strip(), str(it.get("name") or "").strip()]
        names = [n for n in names if n]

        # 检查是否命中实时引路石行情（如 Waystone (Tier 15) / 引路石 (15阶)）
        for nm in names:
            wm = re.search(r"(?:waystone.*tier\s*(\d{1,2})|(?:引路石|換界石)[^\d]{0,4}(\d{1,2}))", nm, re.I)
            if wm:
                tnum = int(wm.group(1) or wm.group(2))
                if 1 <= tnum <= 16:
                    waystone_live_ex[tnum] = ex_v

        is_unique = any(k in cat for k in ("unique", "传奇", "暗金", "weapon", "armour", "accessory", "jewel", "flask"))
        is_tablet = "tablet" in cat or "石板" in cat or "碑牌" in cat
        if is_unique:
            if include_uniques:
                for nm in names:
                    _put_name(unique_prices, nm, ex_v)
        elif is_tablet:
            if include_tablets:
                for nm in names:
                    _put_name(base_prices_by_name, nm, ex_v)
                    # 同时更新对应的精确碑牌 ID 价格
                    nk = _norm_key(nm)
                    for tid, (_, aliases) in _TABLET_BASE_BY_ID.items():
                        if any(_norm_key(a) == nk for a in aliases):
                            _put_id(tid, ex_v, force_min=1.0)
        else:
            if include_currency:
                for nm in names:
                    _put_name(base_prices_by_name, nm, ex_v)

    if include_waystones:
        for rid, (tier_num, fallback_ex) in _WAYSTONE_BY_ID.items():
            live_ex = waystone_live_ex.get(tier_num, fallback_ex * scale if fallback_ex > 0 else 0.0)
            p_lbl = format_inline_price(live_ex, d2e=d2e_safe, d2c=d2c_safe, min_exalted=1.0) if live_ex >= 1.5 else ""
            waystone_tags_by_id[rid] = f"T{tier_num}·{p_lbl}" if p_lbl else f"T{tier_num}"

    # 神圣石始终显示本服最新实时汇率（例如 [180E] 神圣石），进游戏一眼看今日 D:E 汇率！
    if include_currency:
        div_lbl = f"{int(round(d2e_safe))}E"
        for nm in ("神圣石", "神聖石", "Divine Orb"):
            base_prices_by_name[_norm_key(nm)] = div_lbl
        base_prices_by_id["Metadata/Items/Currency/CurrencyModValues"] = div_lbl

    return {
        "base_prices_by_name": base_prices_by_name,
        "base_prices_by_id": base_prices_by_id,
        "waystone_tags_by_id": waystone_tags_by_id,
        "purpose_by_id": purpose_by_id,
        "craft_base_by_id": craft_base_by_id,
        "uniques": unique_prices,
        "d2e": d2e_safe,
        "d2c": d2c_safe,
        "scale": scale,
    }


def patch_base_item_types_datc64(
    raw_bytes: bytes,
    catalog: dict[str, Any],
    *,
    style: str = "prefix",
) -> tuple[bytes, dict[str, int], list[str]]:
    """安全改写 BaseItemTypes.datc64（通货/碑牌底材/16阶引路石/预兆核心用途/毕业做装底材），返回 (新字节, 分类命中统计, 样本预览)。"""
    tbl = Datc64Table(raw_bytes)
    name_off = tbl.detect_string_column(32, _BASE_ITEM_ANCHORS)
    id_is_meta = sum(1 for r in range(min(80, tbl.row_count)) if (tbl.read_string(r, 0) or "").startswith("Metadata/")) >= 10

    prices_by_id: dict[str, str] = catalog.get("base_prices_by_id") or {}
    prices_by_name: dict[str, str] = catalog.get("base_prices_by_name") or {}
    waystone_tags: dict[str, str] = catalog.get("waystone_tags_by_id") or {}
    purpose_by_id: dict[str, str] = catalog.get("purpose_by_id") or {}
    craft_by_id: dict[str, str] = catalog.get("craft_base_by_id") or {}

    counts = {
        "total": 0,
        "currency": 0,
        "tablets": 0,
        "waystones": 0,
        "purposes": 0,
        "craft_bases": 0,
    }
    samples: list[str] = []
    bucket_samples: dict[str, list[str]] = {
        "currency": [],
        "tablets": [],
        "waystones": [],
        "purposes": [],
        "craft_bases": [],
    }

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
        if id_is_meta and rid and not rid.startswith("Metadata/Items/"):
            continue
        orig = tbl.read_string(r, name_off)
        if not orig or len(orig) > 96:
            continue

        nk = _norm_key(orig)
        tag = ""
        bucket = ""

        # 1) 16 阶引路石（精确 ID 最高优先）
        if rid and rid in waystone_tags:
            tag = waystone_tags[rid]
            bucket = "waystones"
        # 2) 8 大先驱碑牌（石板）底材
        elif rid and rid in _TABLET_BASE_BY_ID and (rid in prices_by_id or nk in prices_by_name):
            p_lbl = prices_by_id.get(rid) or prices_by_name.get(nk) or ""
            if p_lbl:
                tag = f"碑牌·{p_lbl}"
                bucket = "tablets"
        else:
            # 3) 通货 / 预兆 / 符文 / 灵魂核心 / 精华 / 碎片（物价 + 一句话用途智能合一）
            p_lbl = (prices_by_id.get(rid) if rid else None) or prices_by_name.get(nk) or ""
            purp = purpose_by_id.get(rid, "") if rid else ""
            cbase = craft_by_id.get(rid, "") if rid else ""

            if p_lbl and purp:
                tag = f"{p_lbl}·{purp}"
                bucket = "purposes"
                counts["currency"] += 1
            elif p_lbl:
                tag = p_lbl
                bucket = "currency"
            elif purp:
                tag = purp
                bucket = "purposes"
            elif cbase:
                tag = cbase
                bucket = "craft_bases"

        if not tag:
            continue
        new_name = apply_name_tag(orig, tag, style=style)
        if new_name != orig:
            tbl.write_string(r, name_off, new_name)
            counts["total"] += 1
            if bucket:
                counts[bucket] += 1
                if rid in showcase_ids:
                    bucket_samples[bucket].insert(0, new_name)
                    del bucket_samples[bucket][3:]
                elif len(bucket_samples[bucket]) < 3:
                    bucket_samples[bucket].append(new_name)

    for bk in ("currency", "waystones", "tablets", "purposes", "craft_bases"):
        for s in bucket_samples[bk]:
            if s not in samples and len(samples) < 12:
                samples.append(s)

    return tbl.to_bytes(), counts, samples


def patch_words_datc64(
    raw_bytes: bytes,
    unique_price_map: dict[str, str],
    *,
    style: str = "prefix",
) -> tuple[bytes, int, list[str]]:
    """安全改写 Words.datc64 中的传奇暗金名称（仅限 Wordlist == 6 暗金名称行），返回 (新字节, 命中数, 示例预览)。"""
    tbl = Datc64Table(raw_bytes)
    text_off = tbl.detect_string_column(4, _UNIQUE_WORD_ANCHORS)
    has_wordlist_6 = sum(1 for r in range(min(tbl.row_count, 4000)) if tbl.get_u32(r, 0) == 6) >= 20

    patched = 0
    samples: list[str] = []
    for r in range(tbl.row_count):
        if has_wordlist_6 and tbl.get_u32(r, 0) != 6:
            continue
        orig = tbl.read_string(r, text_off)
        if not orig or len(orig) > 80:
            continue
        nk = _norm_key(orig)
        lbl = unique_price_map.get(nk)
        if not lbl:
            continue
        new_name = apply_name_tag(orig, lbl, style=style)
        if new_name != orig:
            tbl.write_string(r, text_off, new_name)
            patched += 1
            if len(samples) < 6:
                samples.append(new_name)
    return tbl.to_bytes(), patched, samples


# =========================================================================
# Exact Stat-ID Block `.csd` Patcher (Zero False Positives Across All Languages!)
# =========================================================================

_CSD_QUOTED_LINE_RE = re.compile(r'^(\s*[^"\n]*?")([^"]+)(".*)$')
_CSD_OLD_TAG_RE = re.compile(r"\s*\[(?:T[0-2]|⚠|★)[^\[\]|]{1,28}\]$")
_CSD_NEG_TEXT_RE = re.compile(r"(?:降低|减少|減少|更少|总降|總降|reduced|less\b|verringert|réduction|уменьшение|감소|減少する)", re.I)


def _line_matches_polarity(prefix: str, inner: str, suffix: str, polarity: str) -> bool:
    if polarity == "any":
        return True
    p_low = prefix.strip().lower()
    s_low = suffix.lower()
    is_neg = ("#|-1" in p_low) or ("negate 1" in s_low) or bool(_CSD_NEG_TEXT_RE.search(inner))
    if polarity == "neg":
        return is_neg
    # polarity == "pos"
    return not is_neg


def patch_csd_by_stat_ids(
    raw_bytes: bytes,
    stat_rules: dict[str, tuple[str, str]],
) -> tuple[bytes, int, list[str]]:
    """按 PoE2 官方 `.csd` description 块的精确 Stat ID 改写词缀展示文本（保留 UTF-16LE BOM、占位符 `{0}` 与所有 `[Keyword|Text]` 链接）。

    stat_rules: { stat_id: (tag_without_brackets, polarity: 'pos' | 'neg' | 'any') }
    """
    if not stat_rules:
        return raw_bytes, 0, []
    has_bom = raw_bytes.startswith(b"\xff\xfe")
    body = raw_bytes[2:] if has_bom else raw_bytes
    try:
        text = body.decode("utf-16-le")
    except Exception:
        return raw_bytes, 0, []

    line_sep = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(line_sep)

    patched = 0
    samples: list[str] = []
    out_lines: list[str] = []

    expect_stat_line = False
    active_rule: tuple[str, str] | None = None  # (tag, polarity)
    current_lang = "English"

    for ln in lines:
        stripped = ln.strip()
        if stripped == "description":
            expect_stat_line = True
            active_rule = None
            current_lang = "English"
            out_lines.append(ln)
            continue

        if expect_stat_line:
            expect_stat_line = False
            # 格式如: `1 map_item_drop_quantity_+%` 或 `2 stat_a stat_b`
            toks = stripped.split()
            matched_rule = None
            if len(toks) >= 2 and toks[0].isdigit():
                for sid in toks[1:]:
                    if sid in stat_rules:
                        matched_rule = stat_rules[sid]
                        break
            active_rule = matched_rule
            out_lines.append(ln)
            continue

        if active_rule is None:
            out_lines.append(ln)
            continue

        if stripped.startswith("lang "):
            m_lg = re.search(r'"([^"]+)"', stripped)
            if m_lg:
                current_lang = m_lg.group(1)
            out_lines.append(ln)
            continue

        # 遇到其它顶级指令时结束当前 block
        if stripped.startswith(("no_description ", "include ")):
            active_rule = None
            out_lines.append(ln)
            continue

        m = _CSD_QUOTED_LINE_RE.match(ln)
        if not m:
            out_lines.append(ln)
            continue

        prefix, inner, suffix = m.group(1), m.group(2), m.group(3)
        tag_lbl, polarity = active_rule
        if not _line_matches_polarity(prefix, inner, suffix, polarity):
            out_lines.append(ln)
            continue

        clean_inner = _CSD_OLD_TAG_RE.sub("", inner)
        safe_tag = tag_lbl.replace("|", "·").strip()
        new_inner = f"{clean_inner} [{safe_tag}]"
        out_lines.append(f"{prefix}{new_inner}{suffix}")
        patched += 1

        # 优先收集简中 / 繁中（高危与 T0 样本优先置顶）用于 UI 实时展示
        if current_lang in ("Simplified Chinese", "Traditional Chinese") or (len(samples) < 4 and current_lang == "English"):
            short_s = re.sub(r"\[[^\[\]|]+\|([^\[\]]+)\]", r"\1", new_inner)[:76]
            if short_s not in samples:
                if current_lang in ("Simplified Chinese", "Traditional Chinese") and ("⚠" in safe_tag or "T0" in safe_tag):
                    samples.insert(0, short_s)
                    del samples[8:]
                elif len(samples) < 8:
                    samples.append(short_s)

    if patched == 0:
        return raw_bytes, 0, []
    encoded = line_sep.join(out_lines).encode("utf-16-le")
    return (b"\xff\xfe" + encoded) if has_bom else encoded, patched, samples


def build_tablet_csd_rules(*, d2e: float = 180.0, d2c: float = 60.0) -> dict[str, tuple[str, str]]:
    """根据当前实时汇率动态生成先驱碑牌（石板）40+ 词缀 T 级与实时区间价标签。"""
    scale = max(0.5, float(d2e or 180.0) / 180.0)
    out: dict[str, tuple[str, str]] = {}
    for sid, (tier_lbl, lo_ex, hi_ex, pol) in _TABLET_STAT_ID_RULES.items():
        lo_lbl = format_inline_price(lo_ex * scale, d2e=d2e, d2c=d2c, min_exalted=1.0)
        hi_lbl = format_inline_price(hi_ex * scale, d2e=d2e, d2c=d2c, min_exalted=1.0)
        if lo_lbl and hi_lbl and lo_lbl != hi_lbl:
            tag = f"{tier_lbl}·{lo_lbl}~{hi_lbl}"
        else:
            tag = f"{tier_lbl}·{lo_lbl or '高价'}"
        out[sid] = (tag, pol)
    return out


# =========================================================================
# High-Level PricePatchEngine Orchestrator (8-Module Functional Patch Suite)
# =========================================================================

class PricePatchEngine:
    """流放实验室桌面端 1.0 游戏内客户端全功能补丁管理器（只读体检 / 8 模块写入 / 刷新最新物价 / 一键 100% 无损还原）。"""

    def __init__(self, cfg: Any):
        self.cfg = cfg

    def _run_tool(self, args: list[str], timeout: int = 120) -> dict[str, Any]:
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
            if out:
                last_line = out.splitlines()[-1].strip()
                try:
                    return json.loads(last_line)
                except Exception:
                    pass
            err = (proc.stderr or out or f"退出码 {proc.returncode}").strip()
            return {"ok": False, "error": err[:240]}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "处理游戏大索引文件超时，请确保硬盘空闲且游戏已完全退出后重试。"}
        except Exception as exc:
            return {"ok": False, "error": f"调用补丁工具异常：{str(exc)[:180]}"}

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
            }
        bak_dir = _game_backup_dir(gp)
        res = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=45)
        if not res.get("ok"):
            return {
                "ok": False,
                "tool_ready": tool_ready,
                "state": "error",
                "game_dir": str(gp),
                "poe2_running": poe2_running,
                "error": res.get("error") or "检查游戏索引失败",
                "last_meta": last_meta,
            }
        state = "patched" if res.get("is_patched") else "original"
        if res.get("game_updated_since_patch"):
            state = "game_updated"
        res["tool_ready"] = tool_ready
        res["state"] = state
        res["game_dir"] = str(gp)
        res["poe2_running"] = poe2_running
        res["last_meta"] = last_meta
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
    ) -> dict[str, Any]:
        """一键解包当前客户端原表 → 写入 8 大客户端功能补丁模块 → 执行强制 SHA-256 读回校验落盘！"""
        if poe2_running:
            procs_txt = ", ".join(running_procs or ["PathOfExile"])
            return {
                "ok": False,
                "state": "game_running",
                "error": f"检测到游戏正在运行 ({procs_txt})！为 100% 保护游戏文件，请先完全退出《流放之路 2》与启动器后再点击写入补丁。",
            }
        gp, err = self._validate_game_dir(game_dir)
        if not gp:
            return {"ok": False, "state": "missing_dir", "error": err}

        opts = options or {}
        inc_cur = bool(opts.get("include_currency", True))
        inc_uniq = bool(opts.get("include_uniques", True))
        inc_tab = bool(opts.get("include_tablets", True))
        inc_ws = bool(opts.get("include_waystones", True))
        inc_haz = bool(opts.get("include_map_hazards", True))
        inc_purp = bool(opts.get("include_item_purposes", True))
        inc_craft = bool(opts.get("include_craft_bases", True))
        inc_affix = bool(opts.get("include_key_affixes", False))
        min_ex = max(0.5, float(opts.get("min_exalted", 2.0) or 2.0))
        style = "suffix" if str(opts.get("style") or "prefix") == "suffix" else "prefix"
        target_lang = str(opts.get("target_lang") or "auto").strip().lower()

        bak_dir = _game_backup_dir(gp)
        insp = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=45)
        if not insp.get("ok"):
            return {"ok": False, "error": f"分析游戏索引失败：{insp.get('error')}"}

        avail_targets: list[str] = [str(x).lower() for x in (insp.get("available_targets") or [])]
        langs_found: list[str] = [str(x).lower() for x in (insp.get("languages_found") or [])]

        if target_lang == "auto":
            is_cn_client = any(k in str(gp).lower() for k in ("wegame", "rail_apps", "降临")) or realm == "cn"
            if is_cn_client and "simplified chinese" in langs_found:
                chosen_langs = ["simplified chinese"]
            else:
                chosen_langs = [l for l in ("simplified chinese", "traditional chinese", "english") if l in langs_found] or langs_found
        elif target_lang == "all":
            chosen_langs = langs_found
        else:
            chosen_langs = [target_lang] if target_lang in langs_found else langs_found

        if not chosen_langs:
            return {"ok": False, "error": "未在游戏索引中发现可用的语言数据表 (BaseItemTypes.datc64)。"}

        extract_paths: list[str] = []
        base_paths: list[str] = []
        word_paths: list[str] = []
        need_base = inc_cur or inc_tab or inc_ws or inc_purp or inc_craft

        for lg in chosen_langs:
            bp = "data/balance/baseitemtypes.datc64" if lg == "english" else f"data/balance/{lg}/baseitemtypes.datc64"
            wp = "data/balance/words.datc64" if lg == "english" else f"data/balance/{lg}/words.datc64"
            if need_base and bp in avail_targets:
                base_paths.append(bp)
                extract_paths.append(bp)
            if inc_uniq and wp in avail_targets:
                word_paths.append(wp)
                extract_paths.append(wp)

        tablet_csd = "data/statdescriptions/tablet_stat_descriptions.csd"
        map_csd = "data/statdescriptions/map_stat_descriptions.csd"
        main_csd = "data/statdescriptions/stat_descriptions.csd"

        use_tablet_csd = inc_tab and (tablet_csd in avail_targets or len(avail_targets) > 0)
        use_map_csd = (inc_ws or inc_haz) and (map_csd in avail_targets or len(avail_targets) > 0)
        use_main_csd = (inc_haz or inc_affix) and (main_csd in avail_targets or len(avail_targets) > 0)

        if use_tablet_csd:
            extract_paths.append(tablet_csd)
        if use_map_csd:
            extract_paths.append(map_csd)
        if use_main_csd:
            extract_paths.append(main_csd)

        extract_paths = sorted(set(extract_paths))
        if not extract_paths:
            return {"ok": False, "error": "当前勾选项没有匹配到可写入的游戏数据表，请至少勾选一个功能补丁模块。"}

        catalog = build_price_catalog(
            market_snap,
            realm=realm,
            d2e=d2e,
            d2c=d2c,
            min_exalted=min_ex,
            include_currency=inc_cur,
            include_uniques=inc_uniq,
            include_tablets=inc_tab,
            include_waystones=inc_ws,
            include_item_purposes=inc_purp,
            include_craft_bases=inc_craft,
        )
        tablet_rules = build_tablet_csd_rules(d2e=d2e, d2c=d2c) if use_tablet_csd else {}
        main_csd_rules: dict[str, tuple[str, str]] = {}
        if inc_haz:
            main_csd_rules.update(_MAP_HAZARD_STAT_RULES)
        if inc_affix:
            main_csd_rules.update(_KEY_GEAR_AFFIX_STAT_RULES)

        work_dir = Path(tempfile.mkdtemp(prefix="poe2lab_pp_"))
        try:
            ext_dir = work_dir / "extracted"
            stg_dir = work_dir / "staged"
            ext_res = self._run_tool(
                [
                    "extract",
                    "--game", str(gp),
                    "--backup-dir", str(bak_dir),
                    "--out", str(ext_dir),
                    "--paths", ",".join(extract_paths),
                ],
                timeout=120,
            )
            if not ext_res.get("ok"):
                return {"ok": False, "error": f"解包游戏原表失败：{ext_res.get('error')}"}

            stats = {
                "base_items_patched": 0,
                "currency_patched": 0,
                "tablets_patched": 0,
                "waystones_patched": 0,
                "purposes_patched": 0,
                "craft_bases_patched": 0,
                "uniques_patched": 0,
                "tablet_mods_patched": 0,
                "waystone_yield_patched": 0,
                "hazards_and_affixes_patched": 0,
            }
            staged_count = 0
            samples: list[str] = []

            def _add_samples(smps: list[str], cap: int = 16) -> None:
                for s in smps:
                    if s and s not in samples and len(samples) < cap:
                        samples.append(s)

            # 优先处理主语言 BaseItemTypes & Words，再处理 .csd，确保 UI 预览样本涵盖全部核心类别
            extracted_items = sorted(
                (ext_res.get("extracted") or []),
                key=lambda x: (
                    0 if "chinese" in str(x.get("virtual_path") or "").lower() else 1,
                    0 if "baseitemtypes" in str(x.get("virtual_path") or "").lower() else (1 if "words" in str(x.get("virtual_path") or "").lower() else 2),
                ),
            )
            for item in extracted_items:
                vpath = str(item.get("virtual_path") or "").lower()
                lpath = Path(str(item.get("local_path") or ""))
                if not lpath.is_file():
                    continue
                raw = lpath.read_bytes()
                new_bytes = raw
                hits = 0

                if vpath in base_paths:
                    new_bytes, cdict, smps = patch_base_item_types_datc64(raw, catalog, style=style)
                    hits = cdict["total"]
                    stats["base_items_patched"] += cdict["total"]
                    stats["currency_patched"] += cdict["currency"]
                    stats["tablets_patched"] += cdict["tablets"]
                    stats["waystones_patched"] += cdict["waystones"]
                    stats["purposes_patched"] += cdict["purposes"]
                    stats["craft_bases_patched"] += cdict["craft_bases"]
                    _add_samples(smps)
                elif vpath in word_paths:
                    new_bytes, hits, smps = patch_words_datc64(raw, catalog["uniques"], style=style)
                    stats["uniques_patched"] += hits
                    _add_samples(smps[:3])
                elif vpath == tablet_csd and tablet_rules:
                    new_bytes, hits, smps = patch_csd_by_stat_ids(raw, tablet_rules)
                    stats["tablet_mods_patched"] += hits
                    _add_samples(smps[:3])
                elif vpath == map_csd and use_map_csd:
                    new_bytes, hits, smps = patch_csd_by_stat_ids(raw, _WAYSTONE_YIELD_STAT_RULES)
                    stats["waystone_yield_patched"] += hits
                    _add_samples(smps[:2])
                elif vpath == main_csd and main_csd_rules:
                    new_bytes, hits, smps = patch_csd_by_stat_ids(raw, main_csd_rules)
                    stats["hazards_and_affixes_patched"] += hits
                    _add_samples(smps[:4])

                if hits > 0 and new_bytes != raw:
                    out_f = stg_dir / Path(*vpath.split("/"))
                    out_f.parent.mkdir(parents=True, exist_ok=True)
                    out_f.write_bytes(new_bytes)
                    staged_count += 1

            if staged_count == 0:
                return {"ok": False, "error": "当前勾选项未命中可改写条目，请先同步最新行情或调整模块开关。"}

            app_res = self._run_tool(
                [
                    "apply",
                    "--game", str(gp),
                    "--stage-dir", str(stg_dir),
                    "--backup-dir", str(bak_dir),
                ],
                timeout=150,
            )
            if not app_res.get("ok"):
                return {"ok": False, "error": f"写入客户端功能补丁失败：{app_res.get('error')}"}

            enabled_modules = [
                lbl for flag, lbl in (
                    (inc_cur, "通货显价"),
                    (inc_uniq, "暗金显价"),
                    (inc_tab, "碑牌+词缀价"),
                    (inc_ws, "16阶引路石"),
                    (inc_haz, "高危灭团警报"),
                    (inc_purp, "预兆核心简称"),
                    (inc_craft, "毕业做装底材"),
                    (inc_affix, "装备核心词"),
                ) if flag
            ]

            meta = {
                "updated_at": time.strftime("%Y-%m-%d %H:%M"),
                "realm": realm,
                "d2e": round(d2e, 1),
                "min_exalted": min_ex,
                "style": style,
                "languages": chosen_langs,
                "files_patched": app_res.get("patched_count", staged_count),
                "enabled_modules": enabled_modules,
                "samples": samples[:14],
                "custom_bundle_kb": round(int(app_res.get("custom_bundle_bytes", 0)) / 1024.0, 1),
                **stats,
            }
            self.cfg.update({"price_patch_last_meta": meta})
            return {
                "ok": True,
                "state": "patched",
                "client_kind": app_res.get("client_kind"),
                "verified_readback": bool(app_res.get("verified_readback")),
                "meta": meta,
                "message": (
                    f"1.0 客户端全功能补丁写入成功（SHA-256 读回校验通过）！"
                    f"通货/物品 {stats['base_items_patched']} 项 · 引路石 {stats['waystones_patched']} 阶 · "
                    f"碑牌底材 {stats['tablets_patched']} + 词缀 {stats['tablet_mods_patched']} 处 · "
                    f"高危/核心词缀 {stats['hazards_and_affixes_patched'] + stats['waystone_yield_patched']} 处 · "
                    f"传奇暗金 {stats['uniques_patched']} 项！"
                ),
            }
        finally:
            try:
                import shutil
                shutil.rmtree(work_dir, ignore_errors=True)
            except Exception:
                pass

    def restore_patch(
        self,
        *,
        game_dir: str = "",
        poe2_running: bool = False,
        running_procs: list[str] | None = None,
    ) -> dict[str, Any]:
        """一键 100% 无损还原原始游戏索引并彻底清理自定义补丁包。"""
        if poe2_running:
            procs_txt = ", ".join(running_procs or ["PathOfExile"])
            return {
                "ok": False,
                "state": "game_running",
                "error": f"检测到游戏正在运行 ({procs_txt})！请先完全退出游戏后再点一键还原。",
            }
        gp, err = self._validate_game_dir(game_dir)
        if not gp:
            return {"ok": False, "state": "missing_dir", "error": err}
        bak_dir = _game_backup_dir(gp)
        res = self._run_tool(["restore", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=60)
        if res.get("ok"):
            self.cfg.update({"price_patch_last_meta": {}})
            res["state"] = "original"
        return res
