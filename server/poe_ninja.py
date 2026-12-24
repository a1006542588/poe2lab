"""poe.ninja PoE2 实时经济市价与天梯职业分布采集缓存引擎。

直接对接 poe.ninja PoE2 公开 JSON 接口：
- /poe2/api/data/index-state
- /poe2/api/economy/exchange/current/overview?league=<League>&type=<Type>
  覆盖全部 14 类核心交易品：Currency（通货）、Ritual（27+ 预兆）、Essences（普通/强效/完美精华）、
  Abyss（10+ 亵渎骨头）、SoulCores（灵魂核心）、Runes（符文）、Delirium（液化情感）、
  Breach（裂隙催化剂）、Fragments（门票碎片）、UncutGems（未雕刻宝石）、LineageSupportGems（血脉辅助）、
  Expedition（先祖探险）、Idols（雕像）、Verisium（维金/符文合金）

特性：
- 自动映射英文名 → 中文名（支持中/英文双语查询实时市价）
- 本地持久化缓存 `output/wiki/poe_ninja_economy.json`（默认 30 分钟刷新）
"""
from __future__ import annotations

import json
import math
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from engine.agent import ROOT, ModDatabase

CACHE_PATH = ROOT / "output" / "wiki" / "poe_ninja_economy.json"
CN_CACHE_PATH = ROOT / "output" / "wiki" / "cn_market_economy.json"
CACHE_TTL_SEC = 30 * 60  # 国际服每 30 分钟自动刷新一次

LEAGUE_EN_TO_CN: dict[str, str] = {
    "conquerors of wraeclast": "瓦尔克拉斯征服者",
    "runes of aldur": "奥杜尔秘符",
    "forbidden rites": "禁忌仪式",
    "fate of the vaal": "瓦尔命途",
    "rise of the abyssals": "深渊崛起",
    "dawn of the hunt": "狩猎黎明",
    "standard": "标准永恒",
    "hardcore": "专家模式",
    "hc conquerors of wraeclast": "专家·瓦尔克拉斯征服者",
    "hc runes of aldur": "专家·奥杜尔秘符",
    "hc forbidden rites": "专家·禁忌仪式",
    "hc fate of the vaal": "专家·瓦尔命途",
    "hc rise of the abyssals": "专家·深渊崛起",
    "hc dawn of the hunt": "专家·狩猎黎明",
}


def translate_league_cn(league: str) -> str:
    raw = (league or "").strip()
    if not raw:
        return "奥杜尔秘符"
    return LEAGUE_EN_TO_CN.get(raw.lower(), raw)


def _norm_en_key(s: str) -> str:
    """去除撇号、重音符与标点，统一中英映射键（兼容 Atalui's vs Ataluis、Oisín vs Oisin）。"""
    s2 = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9 ]+", "", s2.lower()).strip()

EXCHANGE_TYPES: list[tuple[str, str]] = [
    ("Currency", "通货"),
    ("Forgemarks", "熔炉/血契印记"),
    ("Ritual", "预兆/仪式"),
    ("Essences", "精华"),
    ("Abyss", "亵渎骨头"),
    ("SoulCores", "灵魂核心"),
    ("Runes", "符文"),
    ("Delirium", "液化情感"),
    ("Breach", "裂隙催化剂"),
    ("Fragments", "门票/碎片"),
    ("UncutGems", "未雕刻宝石"),
    ("LineageSupportGems", "血脉辅助"),
    ("Expedition", "先祖探险"),
    ("Idols", "雕像"),
    ("Verisium", "维金/符文合金"),
]

# poe.ninja PoE2 1.0 Stash 物品行情（先驱碑牌 + 全 7 类传奇暗金）
STASH_ITEM_TYPES: list[tuple[str, str]] = [
    ("PrecursorTablets", "先驱碑牌"),
    ("UniqueWeapons", "传奇武器"),
    ("UniqueArmours", "传奇护甲"),
    ("UniqueAccessories", "传奇饰品"),
    ("UniqueJewels", "传奇珠宝"),
    ("UniqueFlasks", "传奇药剂"),
    ("UniqueTablets", "传奇碑牌"),
    ("UniqueCharms", "传奇护符"),
]

ALL_MARKET_TYPES: list[tuple[str, str]] = EXCHANGE_TYPES + STASH_ITEM_TYPES

# 常见通货/工艺/精华/预兆/骨头全量官方中文补全词典（严格对齐 poe2db 中文与本地 poe2_mods.jsonl）
_EXTRA_EN_TO_CN: dict[str, str] = {
    # 1) 核心基础与分级通货
    "divine orb": "神圣石",
    "exalted orb": "崇高石",
    "greater exalted orb": "高级崇高石",
    "perfect exalted orb": "完美崇高石",
    "chaos orb": "混沌石",
    "greater chaos orb": "高级混沌石",
    "perfect chaos orb": "完美混沌石",
    "orb of annulment": "剥离石",
    "orb of alchemy": "点金石",
    "regal orb": "富豪石",
    "greater regal orb": "高级富豪石",
    "perfect regal orb": "完美富豪石",
    "orb of transmutation": "蜕变石",
    "greater orb of transmutation": "高级蜕变石",
    "perfect orb of transmutation": "完美蜕变石",
    "orb of augmentation": "增幅石",
    "greater orb of augmentation": "高级增幅石",
    "perfect orb of augmentation": "完美增幅石",
    "orb of chance": "机会石",
    "chance shard": "机会石碎片",
    "vaal orb": "瓦尔宝珠",
    "fracturing orb": "破裂宝珠",
    "mirror of kalandra": "卡兰德的魔镜",
    "hinekoras lock": "希内库拉的发丝",
    "hinekora's lock": "希内库拉的发丝",
    "artificer's orb": "工匠石",
    "lesser jeweller's orb": "低阶工匠石(技能孔)",
    "greater jeweller's orb": "高阶工匠石(技能孔)",
    "perfect jeweller's orb": "完美工匠石(技能孔)",
    "gemcutter's prism": "宝石匠的棱镜",
    "armourer's scrap": "护甲片",
    "blacksmith's whetstone": "磨刀石",
    "arcanist's etcher": "奥术蚀刻器",
    "glassblower's bauble": "玻璃弹珠",
    "scroll of wisdom": "知识卷轴",
    "architect's orb": "建筑师宝珠",
    "vaal cultivation orb": "瓦尔培育宝珠",
    "crystallised corruption": "结晶腐化",
    "orb of extraction": "萃取宝珠",
    "ancient infuser": "远古灌注器",
    "core destabiliser": "核心失稳器",
    "vaal armourer's infuser": "瓦尔护甲灌注器",
    "vaal arcanist's infuser": "瓦尔奥术灌注器",
    "vaal blacksmith's infuser": "瓦尔武器灌注器",
    "vaal catalysing infuser": "瓦尔催化灌注器",
    "kopec's orb of sacrifice": "科佩克的献祭宝珠",
    "yaomac's orb of sacrifice": "亚欧马克的献祭宝珠",
    "yugul's orb of sacrifice": "尤古尔的献祭宝珠",
    "cryptic key": "隐秘钥匙",
    # 2) 仪式与预兆
    "an audience with the king": "觐见之王门票",
    "head of the king": "王之首级",
    "omen of sinistral exaltation": "左旋崇高预兆",
    "omen of dextral exaltation": "右旋崇高预兆",
    "omen of greater exaltation": "强效崇高预兆",
    "omen of homogenising exaltation": "同质化崇高预兆(0.4已移除)",
    "omen of catalysing exaltation": "催化崇高预兆",
    "omen of sinistral annulment": "左旋剥离预兆",
    "omen of dextral annulment": "右旋剥离预兆",
    "omen of greater annulment": "强效剥离预兆",
    "omen of sinistral erasure": "左旋消抹预兆",
    "omen of dextral erasure": "右旋消抹预兆",
    "omen of whittling": "消减预兆",
    "omen of sinistral crystallisation": "左旋结晶预兆",
    "omen of dextral crystallisation": "右旋结晶预兆",
    "omen of sinistral necromancy": "左旋死灵预兆",
    "omen of dextral necromancy": "右旋死灵预兆",
    "omen of sinistral alchemy": "左旋炼金预兆",
    "omen of dextral alchemy": "右旋炼金预兆",
    "omen of sinistral coronation": "左旋加冕预兆",
    "omen of dextral coronation": "右旋加冕预兆",
    "omen of homogenising coronation": "同质化加冕预兆(0.4已移除)",
    "omen of light": "光明预兆",
    "omen of abyssal echoes": "深渊回响预兆",
    "omen of chance": "机遇预兆",
    "omen of the ancients": "远古预兆",
    "omen of corruption": "腐化预兆",
    "omen of sanctification": "圣化预兆",
    "omen of amelioration": "改良预兆",
    "omen of resurgence": "复苏预兆",
    "omen of refreshment": "刷新预兆",
    "omen of bartering": "易物预兆",
    "omen of gambling": "赌博预兆",
    "omen of the blessed": "祝福预兆",
    "omen of the hunt": "狩猎预兆",
    "omen of reinforcements": "增援预兆",
    "omen of secret compartments": "暗格预兆",
    "omen of chaotic quantity": "混沌数量预兆",
    "omen of chaotic rarity": "混沌稀有度预兆",
    "omen of chaotic monsters": "混沌怪物预兆",
    "omen of chaotic effectiveness": "混沌效果预兆",
    # 3) 深渊亵渎骨头与凝视
    "gnawed jawbone": "啃噬颚骨",
    "preserved jawbone": "遗存颚骨",
    "ancient jawbone": "远古颚骨",
    "gnawed rib": "啃噬肋骨",
    "preserved rib": "遗存肋骨",
    "ancient rib": "远古肋骨",
    "gnawed collarbone": "啃噬锁骨",
    "preserved collarbone": "遗存锁骨",
    "ancient collarbone": "远古锁骨",
    "altered collarbone": "异变锁骨",
    "preserved cranium": "遗存头骨",
    "amanamu's gaze": "阿曼娜姆的凝视",
    "tecrod's gaze": "泰克罗德的凝视",
    "kurgal's gaze": "古加尔的凝视",
    # 4) 全部精华系列（次级/普通/强效/完美 + 腐化/赛季精华，对齐 poe2_mods.jsonl）
    "essence of delirium": "谵妄精华",
    "essence of horror": "极恐精华",
    "essence of hysteria": "浮夸精华",
    "essence of insanity": "错乱精华",
    "essence of the abyss": "深渊精华",
    "essence of the breach": "裂隙精华",
}

_ESSENCE_BASE_ZH: dict[str, str] = {
    "the body": "身躯精华",
    "the mind": "心灵精华",
    "enhancement": "强化精华",
    "abrasion": "磨蚀精华",
    "flames": "烈焰精华",
    "ice": "冰霜精华",
    "electricity": "电光精华",
    "ruin": "摧灭精华",
    "battle": "激战精华",
    "sorcery": "魔法精华",
    "haste": "急速精华",
    "alacrity": "迅捷精华",
    "the infinite": "永恒精华",
    "insulation": "绝缘精华",
    "thawing": "熔解精华",
    "grounding": "接地精华",
    "seeking": "寻觅精华",
    "command": "命令精华",
    "opulence": "丰裕精华",
}
for _en_stem, _cn_stem in _ESSENCE_BASE_ZH.items():
    _EXTRA_EN_TO_CN[f"lesser essence of {_en_stem}"] = f"次级{_cn_stem}"
    _EXTRA_EN_TO_CN[f"essence of {_en_stem}"] = _cn_stem
    _EXTRA_EN_TO_CN[f"greater essence of {_en_stem}"] = f"强效{_cn_stem}"
    _EXTRA_EN_TO_CN[f"perfect essence of {_en_stem}"] = f"完美{_cn_stem}"
# 对齐 poe2_mods.jsonl 中个别强效变体写法
_EXTRA_EN_TO_CN["greater essence of flames"] = "强效火焰精华"
_EXTRA_EN_TO_CN["greater essence of enhancement"] = "强效增强精华"

# 5) 裂隙催化剂、门票/碎片、灵魂核心、符文全量中文词典（覆盖全部 415 条 poe.ninja 市价条目）
_EXTRA_EN_TO_CN.update({
    # 裂隙催化剂与裂片
    "breach splinter": "裂隙裂片",
    "breachstone": "裂隙石",
    "adaptive catalyst": "适应催化剂",
    "carapace catalyst": "甲壳催化剂",
    "chayula's catalyst": "夏乌拉催化剂",
    "esh's catalyst": "艾许催化剂",
    "flesh catalyst": "血肉催化剂",
    "necrotic catalyst": "死灵催化剂",
    "neural catalyst": "神经催化剂",
    "reaver catalyst": "掠夺催化剂",
    "sibilant catalyst": "嘶鸣催化剂",
    "skittering catalyst": "疾行催化剂",
    "tul's catalyst": "托沃催化剂",
    "uul-netol's catalyst": "乌尔尼多催化剂",
    "xoph's catalyst": "索伏催化剂",
    "refined adaptive catalyst": "精炼适应催化剂",
    "refined carapace catalyst": "精炼甲壳催化剂",
    "refined chayula's catalyst": "精炼夏乌拉催化剂",
    "refined esh's catalyst": "精炼艾许催化剂",
    "refined flesh catalyst": "精炼血肉催化剂",
    "refined necrotic catalyst": "精炼死灵催化剂",
    "refined neural catalyst": "精炼神经催化剂",
    "refined reaver catalyst": "精炼掠夺催化剂",
    "refined sibilant catalyst": "精炼嘶鸣催化剂",
    "refined skittering catalyst": "精炼疾行催化剂",
    "refined tul's catalyst": "精炼托沃催化剂",
    "refined uul-netol's catalyst": "精炼乌尔尼多催化剂",
    "refined xoph's catalyst": "精炼索伏催化剂",
    # 门票与碎片
    "breachlord sac": "裂隙领主之囊",
    "call of the shadows": "暗影呼唤",
    "cowardly fate": "怯懦命运",
    "deadly fate": "致命命运",
    "victorious fate": "胜利命运",
    "ancient crisis fragment": "远古危机碎片",
    "faded crisis fragment": "褪色危机碎片",
    "weathered crisis fragment": "风化危机碎片",
    "kulemak's invitation": "库勒马克的邀请",
    "origin cradle": "起源摇篮",
    "origin core": "起源核心",
    "origin spark": "起源火花",
    "raven's reflection": "渡鸦倒影",
    "simulacrum": "拟像裂隙",
    "simulacrum splinter": "拟像裂片",
    "shattered triskelion": "破碎三曲腿",
    "the triskelion reforged": "重铸三曲腿",
    "twilight reliquary key": "暮光圣物钥匙",
    "the arbiter's reliquary key": "仲裁者圣物钥匙",
    "the trialmaster's reliquary key": "试炼大师圣物钥匙",
    # 灵魂核心（36 颗）
    "soul core of atmohua": "阿特莫华灵魂核心",
    "soul core of azcapa": "阿兹卡帕灵魂核心",
    "soul core of cholotl": "乔洛特灵魂核心",
    "soul core of citaqualotl": "西塔夸洛特灵魂核心",
    "soul core of jiquani": "吉夸尼灵魂核心",
    "soul core of opiloti": "奥皮洛提灵魂核心",
    "soul core of puhuarte": "普华特灵魂核心",
    "soul core of quipolatl": "基波拉特灵魂核心",
    "soul core of tacati": "塔卡提灵魂核心",
    "soul core of ticaba": "提卡巴灵魂核心",
    "soul core of topotante": "托波坦特灵魂核心",
    "soul core of tzamoto": "查莫托灵魂核心",
    "soul core of zalatl": "萨拉特灵魂核心",
    "soul core of zantipi": "赞蒂皮灵魂核心",
    "atmohua's soul core of retreat": "阿特莫华的撤退灵魂核心",
    "atziri's soul core of alacrity": "阿兹里的迅捷灵魂核心",
    "atziri's soul core of devotion": "阿兹里的虔诚灵魂核心",
    "atziri's soul core of inoculation": "阿兹里的免疫灵魂核心",
    "atziri's soul core of vitality": "阿兹里的活力灵魂核心",
    "estazunti's soul core of convalescence": "埃斯塔尊提的康复灵魂核心",
    "guatelitzi's thesis": "瓜特利兹的论纲",
    "hayoxi's soul core of heatproofing": "哈约西的隔热灵魂核心",
    "jiquani's soul core of abundance": "吉夸尼的丰饶灵魂核心",
    "jiquani's soul core of automation": "吉夸尼的自动灵魂核心",
    "jiquani's soul core of quaking": "吉夸尼的震颤灵魂核心",
    "jiquani's soul core of squalls": "吉夸尼的狂风灵魂核心",
    "jiquani's thesis": "吉夸尼的论纲",
    "opiloti's soul core of assault": "奥皮洛提的突袭灵魂核心",
    "quipolatl's soul core of flow": "基波拉特的涌流灵魂核心",
    "raven-touched shard": "渡鸦之触碎片",
    "tacati's soul core of affliction": "塔卡提的苦痛灵魂核心",
    "topotante's soul core of dampening": "托波坦特的减震灵魂核心",
    "tzamoto's soul core of ferocity": "查莫托的狂暴灵魂核心",
    "xipocado's soul core of dominion": "西波卡多的支配灵魂核心",
    "xopec's soul core of power": "索佩克的力量灵魂核心",
    "zalatl's soul core of insulation": "萨拉特的绝缘灵魂核心",
    # 符文（常规分级符文 + 结界符文 + 0.5 奥杜尔秘符绑定符文）
    "aldur's legacy": "奥杜尔的遗产",
    "ancient rune of splinters": "远古裂片符文",
    "ancient rune of witchcraft": "远古巫术符文",
    "astrid's creativity": "阿斯特丽德的创造",
    "betrayal of aldur": "奥杜尔之背叛",
    "breath of aldur": "奥杜尔之呼吸",
    "cadigan's epiphany": "卡迪根的顿悟",
    "countess seske's rune of archery": "塞斯克伯爵夫人的箭术符文",
    "courtesan mannan's rune of cruelty": "曼南的残酷符文",
    "craiceann's rune of recovery": "克雷森的回复符文",
    "craiceann's rune of warding": "克雷森的结界符文",
    "emergent instinct": "涌现本能",
    "emergent vigour": "涌现活力",
    "farrul's rune of grace": "法瑞尔的优雅符文",
    "farrul's rune of the chase": "法瑞尔的追猎符文",
    "farrul's rune of the hunt": "法瑞尔的狩猎符文",
    "fenumus' rune of agony": "费努姆斯的苦痛符文",
    "glacial rune": "冰川符文",
    "greater adept rune": "高阶专家符文",
    "greater body rune": "高阶身躯符文",
    "greater desert rune": "高阶沙漠符文",
    "greater glacial rune": "高阶冰川符文",
    "greater iron rune": "高阶钢铁符文",
    "greater mind rune": "高阶心灵符文",
    "greater rebirth rune": "高阶重生符文",
    "greater resolve rune": "高阶决心符文",
    "greater robust rune": "高阶坚固符文",
    "greater rune of alacrity": "高阶迅捷符文",
    "greater rune of leadership": "高阶统御符文",
    "greater rune of nobility": "高阶贵族符文",
    "greater rune of tithing": "高阶什一符文",
    "greater storm rune": "高阶风暴符文",
    "greater vision rune": "高阶洞察符文",
    "greater ward rune": "高阶结界符文",
    "hedgewitch assandra's rune of wisdom": "阿珊德拉的智慧符文",
    "iron rune": "钢铁符文",
    "katla's gloom": "卡特拉的阴霾",
    "kolr's hunt": "科尔的狩猎",
    "lesser iron rune": "次级钢铁符文",
    "lesser robust rune": "次级坚固符文",
    "masterwork rune": "大师杰作符文",
    "medved's tending": "梅德维德的照拂",
    "perfect adept rune": "完美专家符文",
    "perfect body rune": "完美身躯符文",
    "perfect iron rune": "完美钢铁符文",
    "rune of acrobatics": "灵动符文",
    "rune of consistency": "恒定符文",
    "rune of culmination": "巅峰符文",
    "rune of foundations": "基石符文",
    "rune of renown": "声望符文",
    "rune of the blossom": "繁花符文",
    "rune of the hunt": "狩猎符文",
    "rune of vitality": "活力符文",
    "saqawal's rune of memory": "萨卡瓦尔的记忆符文",
    "saqawal's rune of the sky": "萨卡瓦尔的天空符文",
    "serle's triumph": "瑟尔的凯旋",
    "thane girt's rune of wildness": "格特领主的狂野符文",
    "thane grannell's rune of mastery": "格兰内尔领主的专精符文",
    "thane leld's rune of spring": "莱尔德领主的春日符文",
    "the greatwolf's rune of claws": "巨狼之爪符文",
    "thrud's might": "斯鲁德的伟力",
    "uhtred's sidereus": "乌崔德的星辉",
    "vorana's carnage": "沃拉娜的屠戮",
    "ward rune": "结界符文",
    "warding rune of annihilation": "湮灭结界符文",
    "warding rune of armature": "武装结界符文",
    "warding rune of glancing": "偏斜结界符文",
    "warding rune of heart": "核心结界符文",
    "warding rune of hollowing": "虚空结界符文",
    "warding rune of reinforcement": "强化结界符文",
    "warding rune of salvaging": "回收结界符文",
    # 6) 先祖探险（Expedition：4 阵营文物、异域铸币、符文碎片、探险日志、5 传说、溶剂）
    "broken circle artifact": "破碎之环文物",
    "black scythe artifact": "黑暗血镰文物",
    "order artifact": "秩序文物",
    "sun artifact": "艳阳文物",
    "exotic coinage": "异域铸币",
    "runic splinter": "符文碎片",
    "expedition logbook": "探险日志",
    "aldur's saga": "奥杜尔之传说",
    "medved's saga": "梅德维德之传说",
    "vorana's saga": "沃拉娜之传说",
    "uhtred's saga": "乌崔德之传说",
    "olroth's saga": "欧罗什之传说",
    "blazing flux": "炽焰溶剂",
    "chilling flux": "冰寒溶剂",
    "crackling flux": "雷霆溶剂",
    "void flux": "虚空溶剂",
    "perfect flux": "完美溶剂",
    "thaumaturgic flux": "秘术溶剂",
    # 7) 维金与符文合金（Verisium：维金、符文合金、四大首领徽记、星辉矿石）
    "verisium": "维金",
    "exceptional verisium": "卓越维金",
    "liquid verisium": "液态维金",
    "mutated verisium": "突变维金",
    "corrupted verisium": "腐化维金",
    "founders verisium": "始创维金",
    "runic alloy": "符文合金",
    "adaptive alloy": "适性合金",
    "protective alloy": "防护合金",
    "expansive alloy": "扩展合金",
    "swift alloy": "迅捷合金",
    "cyclonic alloy": "飓风合金",
    "prismatic alloy": "棱镜合金",
    "mystic alloy": "神秘合金",
    "sovereign alloy": "君王合金",
    "celestial alloy": "天界合金",
    "transcendent alloy": "超凡合金",
    "the runebinder's alloy": "符文缚者的合金",
    "the runefather's alloy": "符文之父的合金",
    "medved's crest of the circle": "梅德维德的圆环徽记",
    "vorana's crest of the scythe": "沃拉娜的镰刀徽记",
    "uhtred's crest of the chalice": "乌崔德的圣杯徽记",
    "olroth's crest of the sun": "欧罗什的太阳徽记",
    "starlit ore": "星辉矿石",
    "revered starlit ore": "尊崇星辉矿石",
    "venerable starlit ore": "庄严星辉矿石",
    "veridical starlit ore": "真实星辉矿石",
    "warding starlit ore": "守护星辉矿石",
    # 8) 雕像与雕琢魔偶（Idols）
    "carved cunning": "雕琢诡诈",
    "carved majesty": "雕琢威严",
    "carved mischief": "雕琢祸心",
    "carved tenacity": "雕琢坚韧",
    "bear idol": "巨熊雕像",
    "boar idol": "野猪雕像",
    "cat idol": "灵猫雕像",
    "fox idol": "狐狸雕像",
    "hawk idol": "翔鹰雕像",
    "owl idol": "猫头鹰雕像",
    "ox idol": "公牛雕像",
    "panther idol": "花豹雕像",
    "primate idol": "狂猿雕像",
    "rabbit idol": "狡兔雕像",
    "snake idol": "毒蛇雕像",
    "stag idol": "雄鹿雕像",
    "stoat idol": "白鼬雕像",
    "wolf idol": "恶狼雕像",
    "idol of alira": "阿莉亚之雕像",
    "idol of eeshta": "埃什塔之雕像",
    "idol of egrin": "艾格林之雕像",
    "idol of eramir": "艾米尔之雕像",
    "idol of estazunti": "埃斯塔祖提的雕像",
    "idol of greust": "古斯特之雕像",
    "idol of grold": "格罗尔德之雕像",
    "idol of kraityn": "克雷顿之雕像",
    "idol of maxarius": "玛萨留斯之雕像",
    "idol of oak": "欧克之雕像",
    "idol of ralakesh": "拉克斯之雕像",
    "idol of silk": "流丝之雕像",
    "idol of sirrius": "西里乌斯之雕像",
    "idol of thruldana": "舒尔达纳之雕像",
    "idol of yeena": "伊娜之雕像",
    "idol of the martyr": "殉道者之雕像",
    "idol of the pharisee": "法利赛之雕像",
    "idol of the sycophant": "谄媚者之雕像",
    # 1.0 瓦尔克拉斯征服者：熔炉印记 & 血契印记（全 18 项，严格对齐国服 BaseItemTypes.datc64）
    "crimson iron": "赤红之铁",
    "sanguine iron": "血色之铁",
    "sovereign iron": "君王之铁",
    "sanguar resin": "血兽树脂",
    "crimson copper": "血兽树脂",
    "scarlet hide": "猩红之皮",
    "incurable hide": "无愈之皮",
    "undying hide": "不朽之皮",
    "sanguar thread": "血兽丝线",
    "crimson leather": "血兽丝线",
    "vermilion gold": "赤红之金",
    "auric gold": "纯黄之金",
    "eternal gold": "永恒之金",
    "sanguar oil": "血兽油脂",
    "crimson silver": "血兽油脂",
    "raw bloodstone": "原生血石",
    "bloodvial of komaki": "科马基血瓶",
    "bloodvial of eldra": "艾德拉血瓶",
    "bloodvial of rithva": "里斯瓦血瓶",
    "bloodvial of sevira": "塞维拉血瓶",
    "bloodstone of sevira": "塞维拉血石",
    # 1.0 全 8 种先驱碑牌（石板）
    "delirium tablet": "惊悸迷雾石板",
    "abyss tablet": "深渊石板",
    "ritual tablet": "驱灵仪式石板",
    "irradiated tablet": "能量辐照石板",
    "breach tablet": "裂隙石板",
    "overseer tablet": "霸主石板",
    "temple tablet": "神庙石板",
    "expedition tablet": "先祖秘藏石板",
})

_UNCUT_GEM_RE = re.compile(r"^uncut\s+(skill|spirit|support)\s+gem(?:\s*\(level\s*(\d+)\))?$", re.IGNORECASE)
_UNCUT_KIND_ZH = {"skill": "技能", "spirit": "精魂", "support": "辅助"}
_THAUM_FLUX_RE = re.compile(r"^thaumaturgic\s+flux(?:\s*\(level\s*(\d+)\))?$", re.IGNORECASE)


def translate_market_item_cn(name_en: str, en_to_cn: dict[str, str]) -> str:
    raw = (name_en or "").strip()
    if not raw:
        return ""
    low = raw.lower()
    if low in en_to_cn:
        return en_to_cn[low]
    nk = _norm_en_key(raw)
    if nk in en_to_cn:
        return en_to_cn[nk]
    m = _UNCUT_GEM_RE.match(raw)
    if m:
        kind = _UNCUT_KIND_ZH.get(m.group(1).lower(), "技能")
        lv = m.group(2)
        return f"未雕刻{kind}宝石（等级 {lv}）" if lv else f"未雕刻{kind}宝石"
    mf = _THAUM_FLUX_RE.match(raw)
    if mf:
        lv = mf.group(1)
        return f"秘术溶剂（等级 {lv}）" if lv else "秘术溶剂"
    return raw

_MEM_CACHE: dict[str, Any] | None = None
_CN_MEM_CACHE: dict[str, Any] | None = None


def load_cn_market_cache() -> dict[str, Any]:
    """读取腾讯国服（流放之路：降临）实盘行情缓存（由桌面助手或国服采集器推送）。"""
    global _CN_MEM_CACHE
    if _CN_MEM_CACHE is None and CN_CACHE_PATH.exists():
        try:
            _CN_MEM_CACHE = json.loads(CN_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            _CN_MEM_CACHE = None
    if not isinstance(_CN_MEM_CACHE, dict) or not _CN_MEM_CACHE.get("items"):
        return {
            "available": False,
            "source": "poe.game.qq.com",
            "league": "",
            "updated_at": 0,
            "updated_at_iso": "",
            "rates": {},
            "item_count": 0,
            "items": [],
        }
    return {"available": True, **_CN_MEM_CACHE}


def save_cn_market_cache(payload: dict[str, Any]) -> dict[str, Any]:
    """写入并持久化腾讯国服实盘行情快照。"""
    global _CN_MEM_CACHE
    raw_items = payload.get("items") or []
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("items 不能为空")
    rates_in = payload.get("rates") or {}
    d2e = float(rates_in.get("divine_to_exalted") or 0)
    d2c = float(rates_in.get("divine_to_chaos") or 0)
    c2e = float(rates_in.get("chaos_to_exalted") or (d2e / d2c if d2e > 0 and d2c > 0 else 0))

    cleaned: list[dict[str, Any]] = []
    for it in raw_items[:2500]:
        if not isinstance(it, dict):
            continue
        name_cn = str(it.get("name_cn") or "").strip()
        name_en = str(it.get("name_en") or "").strip()
        if not (name_cn or name_en):
            continue
        div_val = max(0.0, _finite(it.get("divine")))
        ex_val = max(0.0, _finite(it.get("exalted")))
        ch_val = max(0.0, _finite(it.get("chaos")))
        if not div_val:
            if ex_val and d2e > 0:
                div_val = ex_val / d2e
            elif ch_val and d2c > 0:
                div_val = ch_val / d2c
        if not ex_val and d2e > 0:
            ex_val = div_val * d2e
        if not ch_val and d2c > 0:
            ch_val = div_val * d2c
        entry: dict[str, Any] = {
            "name_cn": name_cn or name_en,
            "name_en": name_en,
            "category": str(it.get("category") or "通货").strip(),
            "divine": round(div_val, 4),
            "chaos": round(ch_val, 2),
            "exalted": round(ex_val, 2),
            "listings": int(it.get("listings") or 0),
        }
        if it.get("buy1") is not None:
            entry["buy1"] = round(float(it.get("buy1") or 0.0), 4)
        if it.get("sell1") is not None:
            entry["sell1"] = round(float(it.get("sell1") or 0.0), 4)
        if it.get("sell_avg_12h") is not None:
            entry["sell_avg_12h"] = round(float(it.get("sell_avg_12h") or 0.0), 4)
        if it.get("buy_avg_12h") is not None:
            entry["buy_avg_12h"] = round(float(it.get("buy_avg_12h") or 0.0), 4)
        if it.get("price_basis"):
            entry["price_basis"] = str(it.get("price_basis")).strip()
        if it.get("change_pct") is not None:
            try:
                entry["change_pct"] = round(float(it.get("change_pct")), 2)
            except Exception:
                pass
        if it.get("currency_unit"):
            entry["currency_unit"] = str(it.get("currency_unit")).strip().lower()
        if it.get("latest_datetime"):
            entry["latest_datetime"] = str(it.get("latest_datetime")).strip()
        if isinstance(it.get("aliases"), (list, tuple)):
            clean_aliases = [str(a).strip() for a in it["aliases"] if str(a or "").strip()]
            if clean_aliases:
                entry["aliases"] = clean_aliases
        cleaned.append(entry)
    if not cleaned:
        raise ValueError("没有有效的国服价格条目")

    now = int(time.time())
    snap: dict[str, Any] = {
        "provider": str(payload.get("provider") or "qq_trade").strip(),
        "source_host": "poecurrency.top" if payload.get("source_host") == "poecurrency.top" else "",
        "source_mode": payload.get("source_mode") if payload.get("source_mode") in ("public", "validated") else "",
        "source": str(payload.get("source") or "poe.game.qq.com (国服实盘同步)").strip(),
        "league": str(payload.get("league") or "瓦尔克拉斯征服者").strip(),
        "updated_at": now,
        "updated_at_iso": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "rates": {
            "divine_to_exalted": round(d2e, 2),
            "divine_to_chaos": round(d2c, 2),
            "chaos_to_exalted": round(c2e, 2),
        },
        "item_count": len(cleaned),
        "items": cleaned,
    }
    if payload.get("quarantined_count") is not None:
        try:
            snap["quarantined_count"] = max(0, int(payload.get("quarantined_count") or 0))
        except Exception:
            snap["quarantined_count"] = 0
    if payload.get("repaired_count") is not None:
        try:
            snap["repaired_count"] = max(0, int(payload.get("repaired_count") or 0))
        except Exception:
            snap["repaired_count"] = 0
    CN_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CN_CACHE_PATH.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    _CN_MEM_CACHE = snap
    return {"available": True, **snap}


def _http_get_json(url: str, timeout: float = 18.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


_TRADE2_ITEMS_CN_CACHE: dict[str, str] | None = None


def _load_trade2_items_en_to_cn() -> dict[str, str]:
    """加载内置 4,381 项 1.0 官盘中英词典（覆盖全部 846 件传奇暗金与底材中文译名）。"""
    global _TRADE2_ITEMS_CN_CACHE
    if _TRADE2_ITEMS_CN_CACHE is not None:
        return _TRADE2_ITEMS_CN_CACHE
    out: dict[str, str] = {}
    for cand in (
        ROOT / "overlay_desktop" / "assets" / "trade2_items_map.json",
        ROOT / "data" / "trade2_items_map.json",
    ):
        if not cand.exists():
            continue
        try:
            rows = json.loads(cand.read_text(encoding="utf-8"))
            if isinstance(rows, list):
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    en_u = str(row.get("n") or "").strip()
                    cn_u = str(row.get("nc") or "").strip()
                    if en_u and cn_u:
                        out.setdefault(en_u.lower(), cn_u)
                        out.setdefault(_norm_en_key(en_u), cn_u)
                    elif not en_u:
                        en_t = str(row.get("t") or "").strip()
                        cn_t = str(row.get("cn") or "").strip()
                        if en_t and cn_t:
                            out.setdefault(en_t.lower(), cn_t)
                            out.setdefault(_norm_en_key(en_t), cn_t)
            break
        except Exception:
            pass
    _TRADE2_ITEMS_CN_CACHE = out
    return out


def _build_en_to_cn_map(db: ModDatabase | None) -> dict[str, str]:
    m: dict[str, str] = {}
    for k, v in _load_trade2_items_en_to_cn().items():
        m[k] = v
    if db is not None:
        for u in getattr(db, "uniques", []) or []:
            en = (u.get("name_en") or u.get("english_name") or "").strip().lower()
            cn = (u.get("name") or "").strip()
            if en and cn:
                m.setdefault(en, cn)
                m.setdefault(_norm_en_key(en), cn)
        for c in db.crafting:
            en = (c.get("name_en") or "").strip().lower()
            cn = (c.get("name") or "").strip()
            if en and cn:
                m[en] = cn
                m[_norm_en_key(en)] = cn
        for emo in getattr(db, "emotions", []) or []:
            en = (emo.get("english_name") or emo.get("name_en") or "").strip().lower()
            cn = (emo.get("name") or "").strip()
            if en and cn:
                m[en] = cn
                m[_norm_en_key(en)] = cn
        for sk in db.skills:
            en = (sk.get("english_name") or "").strip().lower()
            cn = (sk.get("name") or "").strip()
            if en and cn:
                m[en] = cn
                m[_norm_en_key(en)] = cn
    # 人工校准词典优先级最高（确保 1.0 熔炉印记/碑牌/通货准确对齐国服官方译名）
    for k, v in _EXTRA_EN_TO_CN.items():
        m[k] = v
        m[_norm_en_key(k)] = v
    return m


def _pick_default_league(idx_state: dict[str, Any]) -> tuple[str, list[str]]:
    """选择最合适的活跃非专家赛区（优先有交易数据的最新赛季，兜底 Standard）。"""
    candidates: list[str] = []
    for lg in (idx_state.get("economyLeagues") or []):
        if not lg.get("hardcore") and not lg.get("isPrivate") and lg.get("name"):
            candidates.append(str(lg["name"]))
    for lg in (idx_state.get("oldEconomyLeagues") or []):
        if not lg.get("hardcore") and not lg.get("isPrivate") and lg.get("name"):
            if str(lg["name"]) not in candidates:
                candidates.append(str(lg["name"]))
    # 若存在最新挑战赛区（非 Standard），把 Standard 与挑战赛区都列出；默认优先选第一个有高活跃数据的
    preferred = "Standard"
    for lg in (idx_state.get("economyLeagues") or []):
        nm = str(lg.get("name") or "")
        if nm and nm.lower() != "standard" and not lg.get("hardcore") and not lg.get("isPrivate"):
            preferred = nm
            break
    # Historical leagues are selectable explicitly, never the default for a new refresh.
    return preferred, candidates


def _finite(value: Any) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else 0.0
    except (ValueError, TypeError, OverflowError):
        return 0.0


def _quote_units(data: dict, known_rates: dict[str, float] | None = None) -> dict[str, float]:
    """上游在开服初期以崇高为基准，后续可能改用神圣。返回每单位基准可换的货币量。"""
    core = data.get('core') or {}
    units = {k: n for k, v in (core.get('rates') or {}).items() if (n := _finite(v)) > 0}
    primary = core.get('primary') or 'divine'
    units[primary] = 1.0
    for item in data.get('lines') or []:
        if not isinstance(item, dict):
            continue
        value = _finite(item.get('primaryValue'))
        if item.get('id') in ('divine', 'exalted', 'chaos') and value > 0:
            # A displayed primaryValue may be rounded; retain full-precision core rates.
            units.setdefault(item['id'], _finite(1 / value))
    # A non-currency category can omit the D rate while still specifying
    # E or C as its primary. Only reuse a rate from this same refresh.
    if "divine" not in units and known_rates and known_rates.get(primary, 0) > 0:
        units["divine"] = 1 / known_rates[primary]
    return units


def _pick_stash_representative(api_type: str, group: list[dict[str, Any]]) -> dict[str, Any]:
    """从 poe.ninja stash/current/item 同名多变体中挑选最真实代表价。

    - PrecursorTablets：优先未腐化 Normal 白板底材（次选 Magic / 最高挂单量）。
    - Unique*：自动过滤 Runemastered / Runeforged 稀缺工艺变体，优先未腐化且挂单量最高的主流底材，
      杜绝 1 件 10D 符文师匠变体污染 460 件 1E 常规暗金估价。
    """
    cands = [x for x in group if _finite(x.get("primaryValue")) > 0]
    if not cands:
        return group[0]
    if api_type == "PrecursorTablets":
        uncorr = [x for x in cands if not x.get("corrupted")] or cands
        normals = [
            x for x in uncorr
            if str(x.get("variant") or "").lower() == "normal"
            or str(x.get("itemId") or "").lower().endswith(" normal")
        ]
        if normals:
            return max(normals, key=lambda x: int(x.get("listingCount") or 0))
        magics = [
            x for x in uncorr
            if str(x.get("variant") or "").lower() == "magic"
            or str(x.get("itemId") or "").lower().endswith(" magic")
        ]
        if magics:
            return max(magics, key=lambda x: int(x.get("listingCount") or 0))
        return max(uncorr, key=lambda x: int(x.get("listingCount") or 0))

    std_base = [
        x for x in cands
        if not str(x.get("baseType") or "").startswith(("Runemastered ", "Runeforged "))
    ]
    pool = std_base or cands
    uncorr = [x for x in pool if not x.get("corrupted")] or pool
    active = [x for x in uncorr if int(x.get("listingCount") or 0) >= 3]
    target = active or uncorr
    return max(
        target,
        key=lambda x: (int(x.get("listingCount") or 0), -float(x.get("primaryValue") or 0.0)),
    )


_POE2SCOUT_BASE = "https://api.poe2scout.com"
_POE2SCOUT_DEFAULT_CURRENCY_CATS: tuple[str, ...] = (
    "currency", "fragments", "runes", "essences", "ultimatum", "expedition",
    "ritual", "breach", "abyss", "uncutgems", "lineagesupportgems",
    "delirium", "idol", "verisium",
)
_POE2SCOUT_DEFAULT_UNIQUE_CATS: tuple[str, ...] = (
    "accessory", "armour", "flask", "jewel", "map", "weapon", "sanctum",
)
_POE2SCOUT_CAT_ZH: dict[str, tuple[str, str]] = {
    "currency": ("Currency", "通货"),
    "fragments": ("Fragments", "门票/碎片"),
    "runes": ("Runes", "符文"),
    "essences": ("Essences", "精华"),
    "ultimatum": ("SoulCores", "灵魂核心"),
    "expedition": ("Expedition", "先祖探险"),
    "ritual": ("Ritual", "预兆/仪式"),
    "breach": ("Breach", "裂隙催化剂"),
    "abyss": ("Abyss", "亵渎骨头"),
    "uncutgems": ("UncutGems", "未雕刻宝石"),
    "lineagesupportgems": ("LineageSupportGems", "血脉辅助"),
    "delirium": ("Delirium", "液化情感"),
    "idol": ("Idols", "雕像"),
    "verisium": ("Verisium", "维金/符文合金"),
    "accessory": ("UniqueAccessories", "传奇饰品"),
    "armour": ("UniqueArmours", "传奇护甲"),
    "flask": ("UniqueFlasks", "传奇药剂"),
    "jewel": ("UniqueJewels", "传奇珠宝"),
    "map": ("UniqueTablets", "传奇碑牌"),
    "weapon": ("UniqueWeapons", "传奇武器"),
    "sanctum": ("UniqueCharms", "传奇护符"),
}


def _extract_poe2scout_cat_ids(raw: Any, defaults: tuple[str, ...]) -> list[str]:
    cats: list[str] = []
    seq = raw if isinstance(raw, list) else (
        raw.get("categories") or raw.get("items") or []
        if isinstance(raw, dict)
        else []
    )
    if isinstance(seq, list):
        for entry in seq:
            if isinstance(entry, str) and entry.strip():
                cid = entry.strip()
            elif isinstance(entry, dict):
                cid = str(entry.get("apiId") or entry.get("id") or entry.get("name") or "").strip()
            else:
                cid = ""
            if cid and cid not in cats:
                cats.append(cid)
    return cats or list(defaults)


def _fetch_poe2scout_fallback_items(
    target_league: str,
    rates: dict[str, float],
    en_to_cn: dict[str, str],
    existing_en_lower: set[str],
    timeout: float = 10.0,
) -> list[dict[str, Any]]:
    """同赛季按需从 poe2scout 补缺 poe.ninja 尚未收录的物品（总耗时严格上限 12s，绝不混赛季、绝不覆盖 poe.ninja）。"""
    target_norm = (target_league or "").strip().lower()
    if not target_norm:
        return []

    max_wall_sec = 12.0
    t_start = time.monotonic()
    deadline = t_start + max_wall_sec
    req_timeout = max(1.5, min(float(timeout or 10.0), max_wall_sec))

    def _remaining() -> float:
        return deadline - time.monotonic()

    def _scout_get(path: str) -> Any:
        rem = _remaining()
        if rem <= 0.3:
            raise TimeoutError("poe2scout wall-time budget exhausted")
        return _http_get_json(f"{_POE2SCOUT_BASE}{path}", timeout=min(req_timeout, rem))

    # 1) 严格校验同赛季精确匹配（大小写不敏感，绝不跨赛季混价！）
    try:
        leagues_raw = _scout_get("/api/leagues")
    except Exception:
        return []

    leagues_list = leagues_raw if isinstance(leagues_raw, list) else (
        leagues_raw.get("leagues") or leagues_raw.get("data") or []
        if isinstance(leagues_raw, dict)
        else []
    )
    matched_league = ""
    scout_div_ex = 0.0
    if isinstance(leagues_list, list):
        for lg in leagues_list:
            if isinstance(lg, str):
                cand = lg.strip()
                div_p = 0.0
            elif isinstance(lg, dict):
                cand = str(lg.get("value") or lg.get("name") or lg.get("id") or "").strip()
                try:
                    div_p = float(lg.get("divinePrice") or 0.0)
                except Exception:
                    div_p = 0.0
            else:
                continue
            if cand and cand.lower() == target_norm:
                matched_league = cand
                scout_div_ex = div_p
                break

    if not matched_league:
        return []

    d2e = float(rates.get("exalted") or rates.get("divine_to_exalted") or scout_div_ex or 0.0)
    d2c = float(rates.get("chaos") or rates.get("divine_to_chaos") or 0.0)
    if d2e <= 0:
        return []

    # 2) 拉取货币/传奇分类列表（单接口失败时平滑回退到已知核心分类）
    try:
        cur_cats_raw = _scout_get("/api/items/currency/categories")
        cur_cats = _extract_poe2scout_cat_ids(cur_cats_raw, _POE2SCOUT_DEFAULT_CURRENCY_CATS)
    except Exception:
        cur_cats = list(_POE2SCOUT_DEFAULT_CURRENCY_CATS)

    try:
        uniq_cats_raw = _scout_get("/api/items/unique/categories")
        uniq_cats = _extract_poe2scout_cat_ids(uniq_cats_raw, _POE2SCOUT_DEFAULT_UNIQUE_CATS)
    except Exception:
        uniq_cats = list(_POE2SCOUT_DEFAULT_UNIQUE_CATS)

    seen_lower = {s.strip().lower() for s in (existing_en_lower or set()) if s}
    filled: list[dict[str, Any]] = []
    lg_q = urllib.parse.quote(matched_league)

    fetch_plan: list[tuple[str, str]] = (
        [("currency", c) for c in cur_cats]
        + [("unique", c) for c in uniq_cats]
    )

    for group_kind, cat_slug in fetch_plan:
        if _remaining() <= 0.4:
            break
        cat_q = urllib.parse.quote(cat_slug)
        url_path = f"/api/items/{group_kind}/{cat_q}?league={lg_q}&page=1&perPage=250"
        try:
            payload = _scout_get(url_path)
        except TimeoutError:
            break
        except Exception:
            continue

        rows = payload if isinstance(payload, list) else (
            payload.get("items") or payload.get("lines") or payload.get("data") or []
            if isinstance(payload, dict)
            else []
        )
        if not isinstance(rows, list):
            continue

        api_type, cat_zh = _POE2SCOUT_CAT_ZH.get(
            cat_slug.lower(),
            ("UniqueItems" if group_kind == "unique" else "Currency", "传奇装备" if group_kind == "unique" else "通货"),
        )

        for row in rows:
            if not isinstance(row, dict):
                continue
            name_en = str(row.get("text") or row.get("name") or row.get("itemName") or "").strip()
            if not name_en:
                continue
            low = name_en.lower()
            if low in seen_lower:
                continue

            div_val = 0.0
            for dk in ("divinePrice", "divineValue", "divine"):
                try:
                    dv = float(row.get(dk) or 0.0)
                    if dv > 0:
                        div_val = dv
                        break
                except Exception:
                    pass
            if div_val <= 0:
                ex_raw = 0.0
                for ek in ("currentPrice", "exaltedValue", "exalted", "price"):
                    try:
                        ev = float(row.get(ek) or 0.0)
                        if ev > 0:
                            ex_raw = ev
                            break
                    except Exception:
                        pass
                if ex_raw <= 0 and isinstance(row.get("priceLogs"), list):
                    for pl in row["priceLogs"]:
                        if isinstance(pl, dict):
                            try:
                                pv = float(pl.get("price") or 0.0)
                                if pv > 0:
                                    ex_raw = pv
                                    break
                            except Exception:
                                pass
                if ex_raw > 0:
                    div_val = ex_raw / d2e

            if div_val <= 0:
                continue

            seen_lower.add(low)
            ex_val = round(div_val * d2e, 2)
            ch_val = round(div_val * d2c, 2) if d2c > 0 else 0.0
            name_cn = translate_market_item_cn(name_en, en_to_cn)
            entry: dict[str, Any] = {
                "id": str(row.get("apiId") or row.get("itemId") or row.get("id") or low),
                "name_en": name_en,
                "name_cn": name_cn or name_en,
                "category": cat_zh,
                "api_type": api_type,
                "divine": round(div_val, 4),
                "chaos": ch_val,
                "exalted": ex_val,
                "change_7d_pct": 0.0,
                "volume_div": 0.0,
                "price_source": "poe2scout",
            }
            bt = str(row.get("baseType") or row.get("type") or "").strip()
            if bt:
                entry["base_type"] = bt
            filled.append(entry)

    return filled


def refresh_poe_ninja_cache(db: ModDatabase | None = None, league: str = "") -> dict[str, Any]:
    """从 poe.ninja 拉取最新 PoE2 经济与天梯职业分布，并持久化到 output/wiki/poe_ninja_economy.json。"""
    global _MEM_CACHE
    en_to_cn = _build_en_to_cn_map(db)
    idx_state = _http_get_json("https://poe.ninja/poe2/api/data/index-state")
    if not league.strip() and not idx_state.get("economyLeagues"):
        raise ValueError("poe.ninja 未返回当前赛季，已保留原缓存")
    default_league, available_leagues = _pick_default_league(idx_state)
    target_league = league.strip() or default_league
    previous = load_poe_ninja_cache(db, auto_refresh=False)
    had_complete_snapshot = len(previous.get("items") or []) >= 20
    if (previous.get("league") != target_league
            or previous.get("source") not in ("poe.ninja", "poe.ninja/poe2")):
        previous = {}

    rates: dict[str, float] = {"divine": 1.0, "exalted": 0.0, "chaos": 0.0}
    all_items: list[dict[str, Any]] = []
    seen_ids: set[tuple[str, str]] = set()

    for api_type, cat_zh in EXCHANGE_TYPES:
        url = (
            "https://poe.ninja/poe2/api/economy/exchange/current/overview"
            f"?league={urllib.parse.quote(target_league)}&type={urllib.parse.quote(api_type)}"
        )
        try:
            data = _http_get_json(url, timeout=18.0)
        except Exception:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
            continue
        core = data.get("core") or {}
        units = _quote_units(data, rates)
        if units.get('divine', 0) <= 0:
            continue
        for key in ('exalted', 'chaos'):
            if not rates[key] and units.get(key):
                rates[key] = units[key] / units['divine']

        item_meta = {str(it.get("id") or ""): it for it in (data.get("items") or []) if isinstance(it, dict)}
        for core_it in (core.get("items") or []):
            if not isinstance(core_it, dict):
                continue
            cid = str(core_it.get("id") or "")
            if cid and cid not in item_meta:
                item_meta[cid] = core_it

        for ln in (data.get("lines") or []):
            if not isinstance(ln, dict):
                continue
            div_val = _finite(_finite(ln.get("primaryValue")) * units["divine"])
            if div_val <= 0:
                continue
            iid = str(ln.get("id") or "")
            meta = item_meta.get(iid) or {}
            name_en = str(meta.get("name") or ln.get("name") or iid).strip()
            if iid in ("divine", "exalted", "chaos"):
                name_en = f"{iid.title()} Orb"
            if not name_en:
                continue
            key = (api_type, name_en.lower())
            if key in seen_ids:
                continue
            seen_ids.add(key)

            sp = ln.get("sparkline") or ln.get("sparkLine") or {}
            change_7d = _finite(sp.get("totalChange")) if isinstance(sp, dict) else 0.0
            vol_div = _finite(ln.get("volumePrimaryValue")) * units['divine']
            name_cn = translate_market_item_cn(name_en, en_to_cn)

            all_items.append({
                "id": iid,
                "name_en": name_en,
                "name_cn": name_cn or name_en,
                "category": cat_zh,
                "api_type": api_type,
                "divine": div_val,
                "change_7d_pct": round(change_7d, 1),
                "volume_div": round(vol_div, 1),
            })

    # 拉取 Stash 物品行情（先驱碑牌 + 全 7 类传奇暗金），按同名变体智能去重
    for api_type, cat_zh in STASH_ITEM_TYPES:
        url = (
            "https://poe.ninja/poe2/api/economy/stash/current/item/overview"
            f"?league={urllib.parse.quote(target_league)}&type={urllib.parse.quote(api_type)}"
        )
        try:
            data = _http_get_json(url, timeout=18.0)
        except Exception:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
            continue
        units = _quote_units(data, rates)
        div_unit = float(units.get("divine") or 0.0)
        if div_unit <= 0:
            continue
        for key in ("exalted", "chaos"):
            if not rates[key] and units.get(key):
                rates[key] = units[key] / div_unit

        grouped: dict[str, list[dict[str, Any]]] = {}
        for ln in (data.get("lines") or []):
            if not isinstance(ln, dict) or _finite(ln.get("primaryValue")) <= 0:
                continue
            ln = {**ln, "listingCount": max(0, int(_finite(ln.get("listingCount"))))}
            name_en = str(ln.get("name") or "").strip()
            if not name_en:
                continue
            grouped.setdefault(name_en.lower(), []).append(ln)

        for name_low, grp in grouped.items():
            best = _pick_stash_representative(api_type, grp)
            name_en = str(best.get("name") or "").strip()
            key = (api_type, name_low)
            if not name_en or key in seen_ids:
                continue
            seen_ids.add(key)

            div_val = _finite(_finite(best.get("primaryValue")) * div_unit)
            if div_val <= 0:
                continue
            sp = best.get("sparkLine") or best.get("sparkline") or {}
            change_7d = _finite(sp.get("totalChange")) if isinstance(sp, dict) else 0.0
            listings = int(best.get("listingCount") or 0)
            name_cn = translate_market_item_cn(name_en, en_to_cn)

            all_items.append({
                "id": str(best.get("detailsId") or best.get("id") or name_low),
                "name_en": name_en,
                "name_cn": name_cn or name_en,
                "base_type": str(best.get("baseType") or "").strip(),
                "category": cat_zh,
                "api_type": api_type,
                "divine": div_val,
                "change_7d_pct": round(change_7d, 1),
                "volume_div": 0.0,
                "listings": listings,
            })

    # A failed refresh must not overwrite a healthy cache or advance its quote time.
    old_items = previous.get("items") or []
    if (not all_items or not rates["exalted"] or not rates["chaos"]
            or (len(all_items) < 20 and had_complete_snapshot)):
        if old_items:
            _MEM_CACHE = {**previous, "stale": True, "cached_item_count": len(old_items)}
            return _MEM_CACHE
        raise ValueError("poe.ninja 未返回有效行情或完整汇率")

    # Some categories omit one currency. Convert once all responses have supplied
    # the rates, before rounding Divine values (cheap items can cost < 0.0001D).
    for item in all_items:
        div_val = item["divine"]
        if item["id"] in rates:
            div_val = 1.0 / rates[item["id"]]
        item["exalted"] = round(div_val * rates["exalted"], 2)
        item["chaos"] = round(div_val * rates["chaos"], 2)
        item["divine"] = round(div_val, 8)

    # 补充 Divine Orb 基准行
    if not any(it["name_en"].lower() == "divine orb" for it in all_items):
        all_items.insert(0, {
            "id": "divine",
            "name_en": "Divine Orb",
            "name_cn": "神圣石",
            "category": "通货",
            "api_type": "Currency",
            "divine": 1.0,
            "chaos": round(rates["chaos"], 2),
            "exalted": round(rates["exalted"], 2),
            "change_7d_pct": 0.0,
            "volume_div": 0.0,
        })

    # Only carry forward same-league poe.ninja quotes. Preserve each missing
    # item's own original timestamp even through multiple partial refreshes.
    fresh_count = len(all_items)
    present = {(it["api_type"], it["name_en"].lower()) for it in all_items}
    for item in old_items:
        key = (item.get("api_type"), str(item.get("name_en") or "").lower())
        if key in present or item.get("price_source", "poe.ninja") not in ("poe.ninja", "poe.ninja/poe2"):
            continue
        if not any(_finite(item.get(k)) > 0 for k in ("divine", "exalted", "chaos")):
            continue
        all_items.append({
            **item, "stale": True, "price_source": "poe.ninja",
            "updated_at": item.get("updated_at", previous.get("updated_at_iso", "")),
        })
        present.add(key)

    # 行情自动同步只使用经济数据。职业占比沿用注明日期的快照。
    from server.meta_builds import load_meta_builds
    ranking = load_meta_builds().get("ranking")
    meta_builds_summary = [ranking] if ranking else []

    now = int(time.time())
    snapshot = {
        "source": "poe.ninja/poe2",
        "league": target_league,
        "league_cn": translate_league_cn(target_league),
        "available_leagues": available_leagues,
        "available_leagues_cn": {lg: translate_league_cn(lg) for lg in available_leagues},
        "updated_at": now,
        "updated_at_iso": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "rates": {
            "divine_to_exalted": round(rates["exalted"], 2),
            "divine_to_chaos": round(rates["chaos"], 2),
            "chaos_to_exalted": round(rates["exalted"] / rates["chaos"], 4),
        },
        "item_count": len(all_items),
        "cached_item_count": len(all_items) - fresh_count,
        "items": all_items,
        "meta_builds": meta_builds_summary,
    }
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    _MEM_CACHE = snapshot
    return snapshot


def _localize_cached_items(snap: dict[str, Any], db: ModDatabase | None = None) -> dict[str, Any]:
    """用最新全量中英文词典即时补齐缓存条目的中文名（涵盖 415 条通货/预兆/精华/骨头/灵魂核心/符文/催化剂/未雕刻宝石/血脉辅助）。"""
    # Legacy versions could persist mixed-provider data under a poe.ninja header.
    snap["items"] = [
        it for it in snap.get("items") or []
        if isinstance(it, dict) and it.get("price_source", "poe.ninja") in ("poe.ninja", "poe.ninja/poe2")
    ]
    snap["item_count"] = len(snap["items"])
    snap.pop("poe2scout_filled", None)
    # 旧缓存把崇高基准写入 divine 列；只在两条基准行同时证实时修复一次。
    by_id = {v['id']: v for v in snap.get('items', []) if v.get('id') in ('divine', 'exalted')}
    divine = by_id.get('divine', {})
    factor = divine.get('divine') or 0
    if factor > 1 and by_id.get('exalted', {}).get('divine') == 1 and not (snap.get('rates') or {}).get('divine_to_exalted'):
        snap['rates'] = {'divine_to_exalted': factor, 'divine_to_chaos': divine.get('chaos') or 0}
        for item in snap['items']:
            item['divine'] = round(item['divine'] / factor, 4)
            item['volume_div'] = round((item.get('volume_div') or 0) / factor, 1)
    rates = snap.get("rates") or {}
    d2e = _finite(rates.get("divine_to_exalted"))
    d2c = _finite(rates.get("divine_to_chaos"))
    if d2e > 0 and d2c > 0:
        rates.setdefault("chaos_to_exalted", round(d2e / d2c, 4))
    en_to_cn = _build_en_to_cn_map(db)
    for it in (snap.get("items") or []):
        if _finite(it.get("divine")) <= 0 and d2e > 0 and _finite(it.get("exalted")) > 0:
            it["divine"] = round(_finite(it["exalted"]) / d2e, 8)
        en = str(it.get("name_en") or "").strip()
        if en:
            it["name_cn"] = translate_market_item_cn(en, en_to_cn)
    snap["league_cn"] = translate_league_cn(snap.get("league") or "")
    snap["available_leagues_cn"] = {
        lg: translate_league_cn(lg) for lg in (snap.get("available_leagues") or [])
    }
    return snap


def load_poe_ninja_cache(db: ModDatabase | None = None, *, auto_refresh: bool = False) -> dict[str, Any]:
    """读取本地 poe.ninja 市价缓存；若过期且允许自动刷新则后台更新。"""
    global _MEM_CACHE
    if _MEM_CACHE is None and CACHE_PATH.exists():
        try:
            _MEM_CACHE = _localize_cached_items(json.loads(CACHE_PATH.read_text(encoding="utf-8")), db)
        except Exception:
            _MEM_CACHE = None

    if _MEM_CACHE is None:
        if auto_refresh:
            try:
                return refresh_poe_ninja_cache(db)
            except Exception:
                pass
        return {"league": "Standard", "updated_at_iso": "未同步", "rates": {}, "items": [], "meta_builds": []}

    if auto_refresh and (time.time() - float(_MEM_CACHE.get("updated_at") or 0)) > CACHE_TTL_SEC:
        try:
            return refresh_poe_ninja_cache(db)
        except Exception:
            return _MEM_CACHE
    return _MEM_CACHE


def query_market_prices(
    query: str = "",
    *,
    category: str = "",
    limit: int = 20,
    db: ModDatabase | None = None,
) -> dict[str, Any]:
    """按中/英文关键词或分类检索 poe.ninja 实时市价（供 AI 工具 `get_market_prices` 和前端市价页调用）。"""
    snap = load_poe_ninja_cache(db, auto_refresh=False)
    items = snap.get("items") or []
    cat = (category or "").strip()
    kws = [k.strip().lower() for k in (query or "").split() if k.strip()]

    matched = []
    for it in items:
        if cat and cat not in (it.get("category") or "") and cat.lower() != (it.get("api_type") or "").lower():
            continue
        if kws:
            blob = f"{it.get('name_cn','')} {it.get('name_en','')} {it.get('category','')}".lower()
            if not all(k in blob for k in kws):
                continue
        matched.append(it)

    matched.sort(key=lambda x: (-float(x.get("volume_div") or 0), -float(x.get("divine") or 0)))
    lg = snap.get("league", "Standard")
    return {
        "source": snap.get("source", "poe.ninja/poe2"),
        "league": lg,
        "league_cn": translate_league_cn(lg),
        "updated_at": snap.get("updated_at_iso", ""),
        "updated_at_ts": int(snap.get("updated_at") or 0),
        "stale": bool(snap.get("stale")) or time.time() - _finite(snap.get("updated_at")) > CACHE_TTL_SEC,
        "cached_item_count": int(snap.get("cached_item_count") or 0),
        "rates": snap.get("rates") or {},
        "total_matched": len(matched),
        "items": matched[: max(1, min(limit, 3000))],
    }


def _fmt_price_short(it: dict[str, Any]) -> str:
    div = float(it.get("divine") or 0)
    ex = float(it.get("exalted") or 0)
    if div >= 0.5:
        return f"{div:.2f}D({int(round(ex))}E)"
    if ex >= 1.0:
        return f"{ex:.1f}E"
    if ex > 0:
        return f"{ex:.2f}E"
    return f"{div:.4f}D"


def get_item_price_map(db: ModDatabase | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    """返回 (by_en_lower, by_cn, snapshot) 供做装蓝图全量精准挂价。"""
    snap = load_poe_ninja_cache(db, auto_refresh=False)
    by_en: dict[str, dict[str, Any]] = {}
    by_cn: dict[str, dict[str, Any]] = {}
    for it in (snap.get("items") or []):
        en = str(it.get("name_en") or "").strip().lower()
        cn = str(it.get("name_cn") or "").strip()
        if en and en not in by_en:
            by_en[en] = it
        if cn and cn not in by_cn:
            by_cn[cn] = it
    return by_en, by_cn, snap


def format_market_brief_for_crafting(
    db: ModDatabase | None = None,
    *,
    essence_names: list[str] | None = None,
) -> str:
    """生成全覆盖实盘做装通货/预兆/骨头/当前部位精华价格速查表，彻底消灭「报价未给」。"""
    by_en, by_cn, snap = get_item_price_map(db)
    if not by_en:
        return ""
    rates = snap.get("rates") or {}
    d2e = rates.get("divine_to_exalted") or 0
    d2c = rates.get("divine_to_chaos") or 0

    groups: list[tuple[str, list[str]]] = [
        ("起手与升阶通货", [
            "Orb of Transmutation", "Greater Orb of Transmutation", "Perfect Orb of Transmutation",
            "Orb of Augmentation", "Greater Orb of Augmentation", "Perfect Orb of Augmentation",
            "Orb of Alchemy", "Regal Orb", "Greater Regal Orb", "Perfect Regal Orb", "Orb of Chance",
        ]),
        ("核心强化/洗词/锁定通货", [
            "Exalted Orb", "Greater Exalted Orb", "Perfect Exalted Orb",
            "Chaos Orb", "Greater Chaos Orb", "Perfect Chaos Orb",
            "Orb of Annulment", "Fracturing Orb", "Divine Orb", "Vaal Orb", "Artificer's Orb",
        ]),
        ("核心工艺预兆（左旋=前缀，右旋=后缀）", [
            "Omen of Sinistral Exaltation", "Omen of Dextral Exaltation", "Omen of Greater Exaltation",
            "Omen of Catalysing Exaltation", "Omen of Sanctification",
            "Omen of Whittling", "Omen of Sinistral Erasure", "Omen of Dextral Erasure",
            "Omen of Sinistral Annulment", "Omen of Dextral Annulment",
            "Omen of Sinistral Crystallisation", "Omen of Dextral Crystallisation",
            "Omen of Sinistral Necromancy", "Omen of Dextral Necromancy",
            "Omen of Abyssal Echoes", "Omen of Light", "Omen of Chance", "Omen of the Ancients",
        ]),
        ("深渊亵渎骨头", [
            "Gnawed Jawbone", "Preserved Jawbone", "Ancient Jawbone",
            "Gnawed Rib", "Preserved Rib", "Ancient Rib",
            "Preserved Collarbone", "Ancient Collarbone", "Altered Collarbone", "Preserved Cranium",
        ]),
    ]

    lines = [
        f"\n### poe.ninja 实时市价参考（赛区：{snap.get('league')} ｜ 更新：{snap.get('updated_at_iso')}）",
        f"- 基准汇率：1 神圣石(D) ≈ {d2e} 崇高石(E) ≈ {d2c} 混沌石(C)",
    ]
    for g_label, en_list in groups:
        bits: list[str] = []
        for en in en_list:
            it = by_en.get(en.lower())
            if not it:
                continue
            bits.append(f"{it.get('name_cn') or en}≈{_fmt_price_short(it)}")
        if bits:
            lines.append(f"- {g_label}：" + "；".join(bits))

    # 补充当前部位可用精华（普通/强效/完美）的真实市价
    if essence_names:
        ess_bits: list[str] = []
        seen_e: set[str] = set()
        for nm in essence_names:
            if nm in seen_e:
                continue
            seen_e.add(nm)
            it = by_cn.get(nm)
            if it:
                ess_bits.append(f"{nm}≈{_fmt_price_short(it)}")
        if ess_bits:
            lines.append("- 本部位核心精华实价：" + "；".join(ess_bits[:14]))

    lines.append(
        "- 【重要声明】同质化崇高/加冕预兆已于 0.4.0 移除，严禁在常规做装中使用；"
        "上述已给出全部起手/进阶通货、预兆、骨头与精华实价，请直接核算每步与总成本（D/E），绝不要说「报价未给」或编造「炼金石」等错误名称！"
    )
    return "\n".join(lines)
