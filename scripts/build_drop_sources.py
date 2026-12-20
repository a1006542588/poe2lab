"""Build the unified PoE2 1.0 Drop Sources & Minimum Monster Drop-Level database.

Data sources (100% PoE 2 — never PoE 1):
  1. poe2wiki.net Cargo `items` table (Uniques, StackableCurrency, Omen, Augment, Tablet, Relic, Base Equipment drop_level)
  2. Local PoE2DB CN dictionaries (output/uniques/poe2_uniques.jsonl, output/crafting/poe2_crafting.jsonl, overlay_desktop/assets/trade2_items_map.json)
  3. Verified Pinnacle Boss sample drop rates from poe2wiki.net boss pages
  4. Live economy snapshot (output/wiki/poe_ninja_economy.json) for initial reference prices

Outputs:
  - server/drop_sources.json
  - output/rag_docs/12_poe2wiki_complete_drop_levels_and_boss_pools.md
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
API_BASE = "https://www.poe2wiki.net/w/api.php"
HEADERS = {"User-Agent": "PoE2Lab-DropSources/1.0 (https://poe2lab.cc; polite community tool)"}

# Community-verified Pinnacle Boss % drop rates from poe2wiki.net
KNOWN_DROP_RATES: dict[str, tuple[str, str]] = {
    # Sevira, Sovereign of Silas (1.0 Conquerors Pinnacle)
    "Reins of the Lord": ("sevira", "25% (必出池)"),
    "Belmund's Bandolier": ("sevira", "25% (必出池)"),
    "Cradle of Blood": ("sevira", "14% (必出池)"),
    "Pale Sovereign's Demand": ("sevira", "14% (必出池)"),
    "Sable Edge": ("sevira", "14% (必出池)"),
    "Penance": ("sevira", "4% (必出池)"),
    "Belmund's Bane": ("sevira", "4% (必出池)"),
    "Greatwolf's Bane": ("sevira", "8% (额外)"),
    "Sevira's Devotion": ("sevira", "8% (额外)"),
    "Sevira's Malice": ("sevira", "6% (额外)"),
    "Silas' Hunger": ("sevira", "2% (额外)"),
    "Bloodvial of Sevira": ("sevira", "100% (赛薇拉圣物室)"),
    # The Arbiter of Divinity (Uber 1000 sample)
    "Decree of Loyalty": ("arbiter_divinity", "30% (必出池)"),
    "Decree of Acuity": ("arbiter_divinity", "26.4% (必出池)"),
    "Decree of Flight": ("arbiter_divinity", "17.3% (必出池)"),
    "Opportunity": ("arbiter_divinity", "17.3% (必出池)"),
    "The Ordained": ("arbiter_divinity", "6% (必出池)"),
    "Immaculate Adherence": ("arbiter_divinity", "3% (必出池)"),
    "Arbiter's Reach": ("arbiter_divinity", "3% (额外)"),
    "Prototype Seventeen": ("arbiter_divinity", "3% (额外)"),
    "Seraph's Heart": ("arbiter_divinity", "1.2% (额外)"),
    "Her Declaration": ("arbiter_divinity", "1.2% (额外)"),
    # The Aberration (Expedition / Runes of Aldur)
    "Eyes of the Runefather": ("aberration", "37% (星光矿)"),
    "Duality": ("aberration", "37% (星光矿)"),
    "Eventide Petals": ("aberration", "15% (星光矿)"),
    "The Unleashed": ("aberration", "8% (星光矿)"),
    "Twisted Empyrean": ("aberration", "3% (必出池)"),
    "Olroth's Conviction": ("aberration", "5% (额外)"),
    "Olroth's Hubris": ("aberration", "5% (额外)"),
    # The Raven Trickster (Delirium)
    "Veilpiercer": ("raven_trickster", "35% (必出池)"),
    "Sadist's Mercy": ("raven_trickster", "30% (必出池)"),
    "The Auspex": ("raven_trickster", "17% (必出池)"),
    "Horror's Flight": ("raven_trickster", "10% (必出池)"),
    "The Raven's Flock": ("raven_trickster", "5% (必出池)"),
    "Split Personality": ("raven_trickster", "~3% (必出池)"),
    "Trickster's Shard": ("raven_trickster", "~4.3% (额外)"),
    "Tangmazu's Thurible": ("raven_trickster", "~3.5% (额外)"),
    "Raven-Touched Shard": ("raven_trickster", "~2.5% (额外)"),
    # Zarokh
    "Against the Darkness": ("zarokh", "100% (放 Desperate Alliance 圣物)"),
}

BOSS_META: list[dict[str, str]] = [
    {"id": "sevira", "name": "赛薇拉 (1.0 征服者巅峰)", "en": "Sevira, Sovereign of Silas", "entry": "3 枚 Signet Keys → The Sanguar Sanctuary"},
    {"id": "conqueror_castles", "name": "1.0 征服者城堡与三大军阀", "en": "Conquerors of Wraeclast Castles", "entry": "Laukoto / Eldra / Rithva 要塞宝库 (Lv 75+)"},
    {"id": "arbiter_divinity", "name": "神圣仲裁者 (起源高塔)", "en": "The Arbiter of Divinity", "entry": "Origin Core → The Origin Tower"},
    {"id": "arbiter_ash", "name": "灰烬仲裁者 (燃烧独石)", "en": "The Arbiter of Ash", "entry": "3 块 Crisis Fragments → The Burning Monolith"},
    {"id": "atziri", "name": "红皇后·阿兹里 (瓦尔神庙)", "en": "Atziri, the Red Queen", "entry": "瓦尔神庙 Royal Access → Atziri's Chamber"},
    {"id": "zarokh", "name": "时间之主·扎罗克 (丝克玛试炼)", "en": "Zarokh, the Temporal / Sekhemas", "entry": "4 层巨灵之币 (Lv 75+)"},
    {"id": "trialmaster", "name": "试炼大师 (混沌试炼)", "en": "The Trialmaster / Trial of Chaos", "entry": "10 房混沌试炼 + 3 块命运碎片"},
    {"id": "xesht", "name": "裂隙之主·泽什特 (裂隙)", "en": "Xesht, We That Are One / Breach", "entry": "裂隙石 → Twisted Domain / 起源之树"},
    {"id": "raven_trickster", "name": "渡鸦诡诈者 / 迷雾幻象", "en": "The Raven Trickster / Simulacrum", "entry": "Raven's Reflection / 迷雾幻象 Simulacrum"},
    {"id": "aberration", "name": "畸变体 / 奥罗什 (探险维金)", "en": "The Aberration / Olroth / Verisium", "entry": "The Triskelion Reforged / 维金残片 / 探险日志"},
    {"id": "bodach", "name": "博达赫 / 仪式祭坛", "en": "The Bodach / Ritual", "entry": "5× Call of the Shadows → Caer Tarth / 仪式祭坛"},
    {"id": "kulemak", "name": "库勒马克容器 / 深渊净化", "en": "Vessel of Kulemak / Abyss / Cleansed", "entry": "Kulemak's Invitation / 深渊深处 / 净化图"},
    {"id": "other_restricted", "name": "其他机制 / 专属地图限定", "en": "Other Mechanic / Map Exclusive", "entry": "特定传奇地图、先祖神殿或特殊机制"},
]


def cargo_all(fields: str, where: str = "", max_rows: int = 4500) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while len(rows) < max_rows:
        q: dict[str, Any] = {
            "action": "cargoquery",
            "format": "json",
            "tables": "items",
            "fields": fields,
            "limit": min(500, max_rows - len(rows)),
            "offset": offset,
        }
        if where:
            q["where"] = where
        url = API_BASE + "?" + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        batch = [x.get("title") or {} for x in data.get("cargoquery", [])]
        if not batch:
            break
        rows.extend(batch)
        if len(batch) < 500:
            break
        offset += len(batch)
        time.sleep(0.22)
    return rows


def cg(r: dict[str, Any], k: str) -> str:
    v = r.get(k)
    if v is None:
        v = r.get(k.replace("_", " "))
    return "" if v is None else html.unescape(str(v)).strip()


from html.parser import HTMLParser


class _WikiTextStripper(HTMLParser):
    """Strip HTML while completely dropping PoE2Wiki hoverbox tooltip popups."""
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_depth > 0:
            if tag not in ("br", "img", "hr", "input"):
                self._skip_depth += 1
            return
        cls = dict(attrs).get("class") or ""
        if "hoverbox__display" in cls or "item-box" in cls or "c-item-hoverbox__display" in cls:
            self._skip_depth = 1

    def handle_endtag(self, tag: str) -> None:
        if self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def clean_wiki_text(raw: str) -> str:
    if not raw:
        return ""
    s = html.unescape(raw)
    if "<" in s and ">" in s:
        p = _WikiTextStripper()
        p.feed(s)
        s = p.text()
    s = re.sub(r"\[\[File:[^\]]+\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


# Clean bilingual translation map for common drop sources & mechanics (longest phrases first!)
_PHRASE_CN = [
    ("Can be obtained by completing a Verisium Remnant with a specific runeshape combination or as a bonus reward", "完成维金残片特定符文石组合或额外奖励获取"),
    ("Can be obtained by completing a Verisium Remnant with a specific runeshape combination", "完成维金残片特定符文石组合获取"),
    ("Exclusively obtained through specific runewords from a Verisium Remnant", "维金残片特定符文之语专属获取"),
    ("Cannot be obtained due to runeshape level restrictions", "当前版本因符文石等级限制暂不可常规掉落"),
    ("Drop from monsters frozen in essences", "击杀异界精华冰封怪物掉落"),
    ("Can appear as a reward in The Queen's Ritual while Mysterious Rites is allocated", "点出异界天赋 Mysterious Rites 后，于女王仪式祭坛奖励中出现"),
    ("Can appear as a reward in Trial of Chaos", "混沌试炼房间奖励池产出"),
    ("Can appear as a reward in Ritual", "仪式祭坛奖励池产出"),
    ("Obtainable from Trial of Chaos as a reward due to a bug", "混沌试炼奖励产出"),
    ("Acquired by birthing a Lavish Wombgift at the Genesis Tree", "裂隙起源之树培育丰饶胎礼获取"),
    ("Can be obtained from the Genesis Tree using a Lavish Wombgift while Enhanced Creation or Jewel Catalyst Chance is allocated", "点出强化创造/珠宝催化剂天赋后，于裂隙起源之树使用丰饶胎礼获取"),
    ("Drops from Delirium encounters while I know your childhood fears... is allocated", "点出迷雾异界天赋后于迷雾遭遇掉落"),
    ("Drops from Delirium monsters", "迷雾怪物掉落"),
    ("Can drop from monsters empowered by Verisium Remnants and Expedition bosses", "维金残片强化怪物及先祖探险首领掉落"),
    ("Can drop from rare Abyssal monsters with the \"Amanamu's Void\", \"Kurgal's Final Gasp\", or \"Ulaman's Legion\" Lichborn modifiers", "带深渊巫妖词缀的稀有深渊怪物掉落"),
    ("Can sometimes be obtained by modifying a soul core with a Core Destabiliser", "使用核心失稳器改造灵核概率获得"),
    ("Exclusively obtained as a reward in The Ezomyte Megaliths", "艾兹麦巨石阵专属奖励"),
    ("Can randomly be obtained by corrupting a Perfect Essence", "瓦尔腐化完美精华随机产出"),
    ("Can drop from Royal Trove in Atziri's Temple after defeating Atziri, the Red Queen", "击败红皇后阿兹里后，于瓦尔神庙皇家宝库掉落"),
    ("Drops from Royal Trove in Atziri's Temple after defeating Atziri, the Red Queen", "击败红皇后阿兹里后，于瓦尔神庙皇家宝库掉落"),
    ("Can be taken instead of using the crafting bench in a Tier 3+ Smithy (Golden Forge) in Atziri's Temple. Can also drop from", "瓦尔神庙 3 阶以上黄金锻造房直接取走，亦可掉落自"),
    ("Can drop exclusively from Omen Altars found in Viridian Wildwood encounters", "翠绿荒林预兆祭坛专属掉落"),
    ("Drops from The King in the Mists at the Crux of Nothingness", "迷雾之王 (虚无交界) 限定掉落"),
    ("Can drop from The King in the Mists at the Crux of Nothingness", "迷雾之王 (虚无交界) 限定掉落"),
    ("Drops from any Azmeri spirit-possessed monsters", "任意阿兹莫里精魂附身怪物掉落"),
    ("Drops from monsters possessed by an Azmeri spirit. The types of spirit(s) possessing the monster do not affect the variant", "阿兹莫里精魂附身怪物掉落（精魂种类不影响变体）"),
    ("Drops from Azmeri spirit-possessed monsters that are Hunted by the", "阿兹莫里精魂附身怪物掉落 · 狩猎精魂："),
    ("Drops from monsters affected by a Bloodbound Feeder in maps affected by the \"Bloodbound Feeder\" Hunting Grounds map modifier", "含「血缚饲主」猎场词缀地图中的强化怪物掉落"),
    ("Can be found in the Trial of the Sekhemas from monsters or purchased for Sacred Water", "丝克玛试炼怪物掉落或使用神圣水向商人购买"),
    ("Obtained after completing certain rooms in the Trial of the Sekhemas, by converting Sacred Water, or infrequently from monsters", "丝克玛试炼特定房间奖励、神圣水转换或怪物稀有掉落"),
    ("Can be obtained from a \"Gold Spectrum Cache\" chest in the Trial of the Sekhemas", "丝克玛试炼专属「大光谱宝箱」产出"),
    ("Drops from Zarokh, the Temporal when completing a Level 80+ Trial of the Sekhemas run using The Last Flame", "携带暗金圣物 The Last Flame 通关 80+ 级丝克玛试炼击败扎罗克保底掉落"),
    ("Drops from Zarokh, the Temporal when completing a Trial of the Sekhemas run using", "丝克玛试炼 4 层击败时间之主·扎罗克（须携带指定暗金圣物）："),
    ("Drops from Zarokh, the Temporal when completing a run using", "丝克玛试炼 4 层击败时间之主·扎罗克（须携带指定暗金圣物）："),
    ("Can be obtained from Abyss encounters", "深渊遭遇产出"),
    ("Obtained from Abyss encounters", "深渊遭遇产出"),
    ("Drops from Lichborn exiles in Abyss encounters", "深渊遭遇中的巫妖流放者掉落"),
    ("Drops from Vessel of Kulemak at full power", "满强度库勒马克容器 (深渊巅峰) 限定掉落"),
    ("Drops from The Pale Angel at a Corrupted Nexus", "腐化枢纽 · 苍白天使限定掉落"),
    ("Drops from The Skittermind at a Corrupted Nexus", "腐化枢纽 · 潜行心魔限定掉落"),
    ("Drops from The Eater of Flesh at a Corrupted Nexus", "腐化枢纽 · 噬肉者限定掉落"),
    ("Drops from It That Was Tul and It That Was Esh", "托尔与艾许合体首领 (裂隙) 限定掉落"),
    ("Drops from Uhtred, the Stardrinker", "星饮者·乌特雷德限定掉落"),
    ("Drops from Sevira, Sovereign of Silas", "1.0 巅峰首领「赛薇拉」限定掉落"),
    ("Sevira, Sovereign of Silas", "巅峰首领「赛薇拉」"),
    ("Sevira's Reliquary", "赛薇拉圣物室"),
    ("Obtained in the vault of Rathmire Castle after defeating Eldra, Warlord of Rathmire", "击败艾德拉 (Eldra) 后于 Rathmire 城堡宝库获取"),
    ("Obtained in the vault of Morukoa Castle after defeating Laukoto, Warlord of Morukoa", "击败拉科托 (Laukoto) 后于 Morukoa 城堡宝库获取"),
    ("Obtained in the vault of Lazarin Castle after defeating Rithva, Warlord of Lazarin", "击败里斯瓦 (Rithva) 后于 Lazarin 城堡宝库获取"),
    ("Obtained from Castle treasury rooms in Conquerors of Wraeclast", "1.0《瓦尔克拉斯征服者》城堡宝库房间产出"),
    ("Obtained from Conquerors of Wraeclast encounters", "1.0《瓦尔克拉斯征服者》赛季遭遇产出"),
    ("Drops from Conquerors of Wraeclast encounters", "1.0《瓦尔克拉斯征服者》赛季遭遇产出"),
    ("Conquerors of Wraeclast", "1.0 瓦尔克拉斯征服者"),
    ("The Arbiter of Divinity", "神圣仲裁者 (起源高塔)"),
    ("The Arbiter of Ash", "灰烬仲裁者 (燃烧独石)"),
    ("Atziri's Vault in Atziri's Temple after defeating Atziri, the Red Queen", "击败红皇后阿兹里后于瓦尔神庙宝库掉落"),
    ("Atziri, the Red Queen", "红皇后·阿兹里"),
    ("Atziri's Temple", "瓦尔神庙"),
    ("The Trialmaster", "试炼大师 (混沌试炼)"),
    ("Trial of Chaos", "混沌试炼"),
    ("Trial of the Sekhemas", "丝克玛试炼"),
    ("Zarokh, the Temporal", "时间之主·扎罗克 (丝克玛4层)"),
    ("Zarokh, the Eternal", "时间之主·扎罗克 (丝克玛4层)"),
    ("The Desperate Alliance", "Desperate Alliance 暗金圣物"),
    ("Xesht, We That Are One", "裂隙之主·泽什特"),
    ("Twisted Domain", "扭曲领域 (裂隙)"),
    ("Genesis Tree", "裂隙起源之树"),
    ("The Raven Trickster", "渡鸦诡诈者 (迷雾)"),
    ("Simulacrum", "迷雾幻象"),
    ("The Aberration", "畸变体 (探险/维金巅峰)"),
    ("Olroth, Origin of the Fall", "奥罗什 (探险首领)"),
    ("Verisium Remnant", "维金残片"),
    ("The Bodach", "博达赫 (仪式巅峰)"),
    ("Ritual altar", "仪式祭坛"),
    ("Ritual", "仪式"),
    ("Vessel of Kulemak", "库勒马克容器 (深渊巅峰)"),
    ("Abyssal Depths", "深渊深处"),
    ("Abyss", "深渊"),
    ("Cleansed monsters after Hidden Scars is allocated", "点出 Hidden Scars 后击杀净化图怪物"),
    ("Cleansed monsters", "净化图怪物"),
    ("Cleansed map", "净化地图"),
    ("Expedition", "先祖探险"),
    ("Delirium", "迷雾"),
    ("Breach", "裂隙"),
    ("Obtained by Runeforging a", "维金铁砧符文锻造星光矿获得："),
    ("Obtained by upgrading a", "使用大师符文 (Masterwork Rune) 升级获得："),
    ("with a Masterwork Rune", "（配合大师符文升级）"),
    ("Obtained by socketing an Aldur's Legacy into", "将「奥杜尔的遗产」镶嵌至暗金装备转化获得："),
    ("Was obtained by socketing an Aldur's Legacy into", "将「奥杜尔的遗产」镶嵌至暗金装备转化获得："),
    ("Obtained by sacrificing a", "献祭指定暗金获得："),
    ("Obtained by sacrificing", "献祭指定暗金获得："),
    ("Rarely obtained by corrupting", "瓦尔腐化稀有产出："),
    ("Can only be obtained as an exclusive race reward for top placements in certain events", "官方竞速赛事排名专属奖励（非常规掉落）"),
    ("This item has special drop conditions which are currently unknown", "特殊限定掉落条件（待社区验证）"),
    ("Obtained by turning in 60 unique rings to Dannig after giving him the Journey to the East", "向丹尼格提交 60 枚暗金戒指兑换获得"),
    ("Drops from", "掉落自"),
    ("Can drop from", "掉落自"),
    ("Drops in the", "产出地："),
    ("Can be obtained by completing a", "完成以下机制获取："),
    ("Can be obtained from", "获取途径："),
    ("Obtained as a reward in an", "奖励产出："),
    ("Obtained from", "获取途径："),
    ("Can be found in the", "产出地："),
    ("when completing a run using", "通关时携带"),
    ("Area Level", "区域等级"),
    ("75+ required", "75+ 以上"),
    (" required", " 需求"),
    (". Exclusive to Runes of Aldur league", ""),
    ("Exclusive to Runes of Aldur league", "符文赛季限定"),
]


def translate_drop_text_cn(raw_en: str, boss_id: str, rate: str, drop_lvl: int, drop_max: int, restricted: bool) -> str:
    txt = clean_wiki_text(raw_en)
    if txt:
        cn = txt
        for a, b in _PHRASE_CN:
            cn = re.sub(re.escape(a), b, cn, flags=re.I)
        cn = re.sub(r"\s{2,}", " ", cn).strip(" .;")
        if rate and rate.split()[0] not in cn:
            cn = f"{cn}（掉率 {rate}）"
        return cn[:180]
    if boss_id != "world":
        bm = next((b for b in BOSS_META if b["id"] == boss_id), None)
        if bm:
            return f"{bm['name']} 限定掉落" + (f"（{rate}）" if rate else "")
    if restricted:
        return "特定机制/副本限定掉落"
    if drop_lvl > 0 and drop_max > 0:
        return f"世界掉落（怪物/区域等级 Lv {drop_lvl}–{drop_max}）"
    if drop_lvl > 0:
        return f"世界掉落（怪物/区域等级 Lv {drop_lvl}+）"
    return "世界掉落"


def classify_boss(name: str, raw_source: str, restricted: bool) -> str:
    if name in KNOWN_DROP_RATES:
        return KNOWN_DROP_RATES[name][0]
    low = raw_source.lower()
    if "sevira" in low or "sanguar sanctuary" in low:
        return "sevira"
    if any(k in low for k in ("conquerors of wraeclast", "rathmire", "morukoa", "lazarin", "eldra", "laukoto", "rithva", "castle treasury")):
        return "conqueror_castles"
    if "arbiter of divinity" in low or "origin tower" in low:
        return "arbiter_divinity"
    if "arbiter of ash" in low or "burning monolith" in low:
        return "arbiter_ash"
    if "atziri" in low or "xipocado" in low or "temple of atziri" in low or "fate of the vaal" in low:
        return "atziri"
    if any(k in low for k in ("zarokh", "sekhema", "desperate alliance", "sanctum")):
        return "zarokh"
    if any(k in low for k in ("trialmaster", "trial of chaos", "ultimatum")):
        return "trialmaster"
    if any(k in low for k in ("xesht", "breach", "twisted domain", "genesis tree")):
        return "xesht"
    if any(k in low for k in ("raven trickster", "tangmazu", "simulacrum", "delirium", "withered hollow")):
        return "raven_trickster"
    if any(k in low for k in ("aberration", "olroth", "verisium", "expedition", "kingsmarch", "logbook", "runes of aldur")):
        return "aberration"
    if any(k in low for k in ("bodach", "ritual", "caer tarth", "king in the mists")):
        return "bodach"
    if any(k in low for k in ("kulemak", "abyss", "cleansed", "hidden scars", "corrupted nexus")):
        return "kulemak"
    if restricted or low.strip():
        return "other_restricted"
    return "world"


def load_cn_maps() -> tuple[dict[str, str], dict[str, dict[str, float]]]:
    en_to_cn: dict[str, str] = {}
    # 1) trade2_items_map.json (4,381 official 1.0 items)
    t2_p = ROOT / "overlay_desktop/assets/trade2_items_map.json"
    if t2_p.is_file():
        for it in json.loads(t2_p.read_text(encoding="utf-8")):
            en_n = str(it.get("n") or "").strip()
            en_t = str(it.get("t") or "").strip()
            nc = str(it.get("nc") or "").strip()
            tc = str(it.get("tc") or "").strip()
            cn = str(it.get("cn") or "").strip()
            if en_n and (nc or cn):
                en_to_cn[en_n.lower()] = nc or cn.split(" · ")[0]
            if en_t and (tc or cn):
                en_to_cn.setdefault(en_t.lower(), tc or cn.split(" · ")[0])
    # 2) poe2_uniques.jsonl (456 PoE2DB CN uniques)
    u_p = ROOT / "output/uniques/poe2_uniques.jsonl"
    if u_p.is_file():
        for ln in u_p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            en = str(r.get("english_name") or "").strip()
            cn = str(r.get("name") or "").strip()
            if en and cn:
                en_to_cn[en.lower()] = cn
    # 3) poe2_crafting.jsonl
    c_p = ROOT / "output/crafting/poe2_crafting.jsonl"
    if c_p.is_file():
        for ln in c_p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            en = str(r.get("name_en") or "").strip()
            cn = str(r.get("name") or "").strip()
            if en and cn:
                en_to_cn[en.lower()] = cn
    # 4) Manual 1.0 Forgemarks & key CN alignments
    manual = {
        "Pale Sovereign's Demand": "苍白王谕",
        "Undying Hide": "不朽之皮",
        "Sovereign Iron": "君王之铁",
        "Eternal Gold": "永恒之金",
        "Incurable Hide": "不治之皮",
        "Sanguine Iron": "血色之铁",
        "Auric Gold": "纯黄之金",
        "Scarlet Hide": "猩红之皮",
        "Crimson Iron": "赤红之铁",
        "Vermilion Gold": "朱砂之金",
        "Raw Bloodstone": "原始血石",
        "Sanguar Resin": "血族树脂",
        "Sanguar Thread": "血族丝线",
        "Sanguar Oil": "血族油膏",
        "Bloodvial of Sevira": "赛薇拉血瓶",
        "Bloodvial of Eldra": "艾德拉血瓶",
        "Bloodvial of Komaki": "科马基血瓶",
        "Bloodvial of Rithva": "里斯瓦血瓶",
        "Greater Exalted Orb": "高阶崇高石",
        "Perfect Exalted Orb": "完美崇高石",
        "Greater Chaos Orb": "高阶混沌石",
        "Perfect Chaos Orb": "完美混沌石",
        "Greater Regal Orb": "高阶富豪石",
        "Perfect Regal Orb": "完美富豪石",
        "Greater Orb of Transmutation": "高阶蜕变石",
        "Perfect Orb of Transmutation": "完美蜕变石",
        "Greater Orb of Augmentation": "高阶增幅石",
        "Perfect Orb of Augmentation": "完美增幅石",
        "Lesser Jeweller's Orb": "低阶工匠石",
        "Greater Jeweller's Orb": "高阶工匠石",
        "Perfect Jeweller's Orb": "完美工匠石",
        "Fracturing Orb": "破裂宝珠",
        "Hinekora's Lock": "希内库拉的发丝",
        "Mirror of Kalandra": "卡兰德的魔镜",
        "Divine Orb": "神圣石",
        "Exalted Orb": "崇高石",
        "Chaos Orb": "混沌石",
        "Orb of Annulment": "剥离石",
        "Orb of Chance": "机会石",
        "Orb of Alchemy": "点金石",
        "Vaal Orb": "瓦尔宝珠",
        "Regal Orb": "富豪石",
        "Omen of Whittling": "消减预兆",
        "Omen of Light": "光明预兆",
        "Omen of Sanctification": "圣化预兆",
        "Omen of Dextral Crystallisation": "右旋结晶预兆",
        "Omen of Sinistral Crystallisation": "左旋结晶预兆",
        "Omen of Dextral Erasure": "右旋抹除预兆",
        "Omen of Sinistral Erasure": "左旋抹除预兆",
        "Omen of Dextral Annulment": "右旋剥离预兆",
        "Omen of Sinistral Annulment": "左旋剥离预兆",
        "Omen of Dextral Exaltation": "右旋崇高预兆",
        "Omen of Sinistral Exaltation": "左旋崇高预兆",
        "Against the Darkness": "对抗黑暗",
        "Split Personality": "人格分裂",
        "Megalomaniac": "妄想症",
        "Controlled Metamorphosis": "可控蜕变",
        "From Nothing": "无中生有",
        "Prism of Belief": "信念棱镜",
        "The Adorned": "华饰",
        "Heroic Tragedy": "英雄悲剧",
        "Undying Hate": "不朽仇恨",
        "Headhunter": "猎首",
        "Ingenuity": "独创",
        "Astramentis": "百属链",
        "Temporalis": "时序之甲",
        "Hand of Wisdom and Action": "智行之手",
    }
    for k, v in manual.items():
        en_to_cn[k.lower()] = v

    # 5) Live economy prices (poe_ninja_economy.json)
    prices: dict[str, dict[str, float]] = {}
    econ_p = ROOT / "output/wiki/poe_ninja_economy.json"
    if econ_p.is_file():
        econ = json.loads(econ_p.read_text(encoding="utf-8"))
        for it in (econ.get("items") or []):
            en = str(it.get("name_en") or it.get("name") or "").strip().lower()
            cn = str(it.get("name_cn") or "").strip()
            if en:
                if cn and en not in en_to_cn:
                    en_to_cn[en] = cn
                d_val = round(float(it.get("divine") or it.get("divine_value") or 0), 3)
                e_val = round(float(it.get("exalted") or it.get("exalted_value") or 0), 1)
                prev = prices.get(en)
                if not prev or d_val > prev["d"] or (d_val == prev["d"] and e_val > prev["e"]):
                    prices[en] = {"d": d_val, "e": e_val}
    return en_to_cn, prices


def main() -> None:
    print("[1/4] Loading CN glossaries & economy snapshot...")
    en_to_cn, prices = load_cn_maps()

    print("[2/4] Fetching base equipment drop levels from poe2wiki.net Cargo...")
    bases = cargo_all("name,drop_level", where='rarity="Normal" AND drop_level > 0', max_rows=2000)
    base_drop_lvl: dict[str, int] = {}
    for b in bases:
        nm = cg(b, "name").lower()
        dl = int(float(cg(b, "drop_level") or 0))
        if nm and dl > 0:
            base_drop_lvl[nm] = dl
    print(f"  Indexed {len(base_drop_lvl)} base equipment drop levels.")

    print("[3/4] Fetching ALL Uniques, Currencies, Omens, Augments, Tablets & Relics from poe2wiki.net Cargo...")
    fields = "name,class,class_id,rarity,base_item,drop_level,drop_level_maximum,drop_monsters,drop_areas,drop_text,is_drop_restricted"
    raw_groups = [
        ("unique", cargo_all(fields, where='rarity="Unique"', max_rows=1000)),
        ("currency", cargo_all(fields, where='class_id="StackableCurrency"', max_rows=800)),
        ("omen", cargo_all(fields, where='class="Omen"', max_rows=200)),
        ("augment", cargo_all(fields, where='class="Augment"', max_rows=600)),
        ("tablet", cargo_all(fields, where='class="Tablet"', max_rows=100)),
        ("relic", cargo_all(fields, where='class="Relic"', max_rows=100)),
    ]

    # Deduplicate by (category, en_lower), preferring richer drop_text / drop_level
    dedup: dict[tuple[str, str], dict[str, Any]] = {}
    for cat, rows in raw_groups:
        for r in rows:
            en = cg(r, "name")
            if not en or "[DNT]" in en.upper() or en.startswith("DNT"):
                continue
            base_en = cg(r, "base_item")
            dl = int(float(cg(r, "drop_level") or 0))
            dl_max = int(float(cg(r, "drop_level_maximum") or 0))
            if dl == 0 and base_en:
                dl = base_drop_lvl.get(base_en.lower(), 0)
            # Known Upgrading Forgemark / Regular Forgemark caps & Uncut Lv20
            dm = cg(r, "drop_monsters")
            da = cg(r, "drop_areas")
            dt_raw = cg(r, "drop_text")
            raw_source = " ".join(x for x in (dm, da, dt_raw) if x)
            restricted = (cg(r, "is_drop_restricted") == "1") or (en in KNOWN_DROP_RATES) or bool(dm or da or dt_raw)
            boss_id = classify_boss(en, raw_source, restricted)
            if boss_id != "world":
                restricted = True
            rate = KNOWN_DROP_RATES[en][1] if en in KNOWN_DROP_RATES else ""
            # Infer Fracture Orb Lv 79 from text if drop_level==1
            if en == "Fracturing Orb" and dl <= 1:
                dl = 79
            source_cn = translate_drop_text_cn(dt_raw or raw_source, boss_id, rate, dl, dl_max, restricted)
            cn = en_to_cn.get(en.lower(), en)
            base_cn = en_to_cn.get(base_en.lower(), base_en) if base_en else ""
            pr = prices.get(en.lower(), {})

            rec = {
                "en": en,
                "cn": cn,
                "cat": cat,
                "base_en": base_en,
                "base_cn": base_cn,
                "drop_level": dl,
                "drop_level_max": dl_max,
                "restricted": restricted,
                "boss_id": boss_id,
                "rate": rate,
                "source_cn": source_cn,
                "d": pr.get("d", 0.0),
                "e": pr.get("e", 0.0),
            }
            key = (cat, en.lower())
            prev = dedup.get(key)
            if prev is None or (len(rec["source_cn"]) > len(prev["source_cn"])) or (rec["drop_level"] > prev["drop_level"]):
                dedup[key] = rec

    # Ensure key high-level gem milestones are included too!
    extra_entries = [
        {
            "en": "Uncut Skill Gem (Level 20)",
            "cn": "20 级未切割技能宝石",
            "cat": "currency",
            "base_en": "Uncut Skill Gem",
            "base_cn": "未切割技能宝石",
            "drop_level": 80,
            "drop_level_max": 0,
            "restricted": False,
            "boss_id": "world",
            "rate": "",
            "source_cn": "高阶异界地图怪物/首领掉落（怪物等级 Lv 80+，T16/Lv81–82 产出率更高）",
            "d": prices.get("uncut skill gem (level 20)", {}).get("d", 0.0),
            "e": prices.get("uncut skill gem (level 20)", {}).get("e", 0.0),
        },
        {
            "en": "Uncut Spirit Gem (Level 20)",
            "cn": "20 级未切割精魂宝石",
            "cat": "currency",
            "base_en": "Uncut Spirit Gem",
            "base_cn": "未切割精魂宝石",
            "drop_level": 80,
            "drop_level_max": 0,
            "restricted": False,
            "boss_id": "world",
            "rate": "",
            "source_cn": "高阶异界地图怪物/首领掉落（怪物等级 Lv 80+，T16/Lv81–82 产出率更高）",
            "d": prices.get("uncut spirit gem (level 20)", {}).get("d", 0.0),
            "e": prices.get("uncut spirit gem (level 20)", {}).get("e", 0.0),
        },
    ]
    for ex in extra_entries:
        dedup[("currency", ex["en"].lower())] = ex

    items = sorted(dedup.values(), key=lambda x: (-float(x["d"]), -float(x["e"]), x["cat"], x["en"]))
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    payload = {
        "source": "poe2wiki.net Cargo items + PoE2DB CN + poe.ninja 1.0",
        "updated_at": now_str,
        "count": len(items),
        "bosses": BOSS_META,
        "items": items,
    }
    srv_out = ROOT / "server/drop_sources.json"
    srv_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[4/4] Saved {srv_out} ({len(items)} items, {srv_out.stat().st_size // 1024} KB)")

    # Write RAG Doc 12: Complete Drop Levels & Boss Drop Pools!
    _write_rag_doc_12(payload)
    # Generate compact JS module for both Desktop (ui/drop_lookup.js) and Web (web/static/app/drop_atlas.js)!
    _write_shared_js(payload)


def _write_rag_doc_12(payload: dict[str, Any]) -> None:
    items = payload["items"]
    bosses = payload["bosses"]
    updated = payload["updated_at"]

    lines = [
        "---",
        "title: PoE2 1.0 全物品最低掉落怪物等级 & Boss 限定掉落池权威速查大全 (poe2wiki.net Cargo 全量同步)",
        "tags: [drop-level, boss-drops, currency-drop-level, unique-drops, poe2wiki, 掉落等级, Boss掉落, 暗金出处, 通货掉落等级]",
        f"updated: {updated}",
        "---",
        "",
        "# PoE2 1.0 全暗金 Boss 掉落池 & 通货/预兆/符文最低掉落怪物等级权威大全",
        "",
        f"> 数据来源：`poe2wiki.net` Cargo `items` 全量同步（共 **{len(items)}** 件物品，覆盖暗金、通货、预兆、熔炉印记、血瓶、符文/灵魂核心、石板与圣物）。",
        "",
        "## 一、核心通货 / 印记 / 预兆 / 宝石「最低掉落怪物等级」里程碑总表",
        "",
        "| 最低怪物/区域等级 | 对应进度 / 异界阶位 | 新解锁核心高价值通货、预兆、印记与宝石 |",
        "| :---: | :--- | :--- |",
        "| **Lv 5+** | Act 1 | 崇高石 (`Exalted Orb`) |",
        "| **Lv 12+** | Act 1 后期 | 混沌石 (`Chaos Orb`)、机会石 (`Orb of Chance`)、瓦尔宝珠 |",
        "| **Lv 25+** | Act 2 | 低阶工匠石 (`Lesser Jeweller's Orb`) |",
        "| **Lv 35+** | Act 3 起 | **神圣石 (`Divine Orb`)、卡兰德的魔镜 (`Mirror of Kalandra`)、剥离石 (`Orb of Annulment`)**（升级印记 Sanguar Resin/Thread/Oil 仅限物等 ≤35） |",
        "| **Lv 45–46+** | Act 3–4 | 高阶工匠石 (`Greater Jeweller's Orb`, Lv45)、**希内库拉的发丝 (`Hinekora's Lock`, Lv46)** |",
        "| **Lv 65+** | **异界 T1 起** | **完美工匠石 (`Perfect Jeweller's Orb`)**、各类先驱石板、高阶深渊凝视符文 (`Amanamu's/Kurgal's/Tecrod's Gaze`) |",
        "| **Lv 72+** | **异界 T8 起** | **高阶崇高石 (`Greater Exalted Orb`)**、高阶混沌/富豪分级通货 |",
        "| **Lv 75+** | **异界 T11 起** | **完美熔炉印记 (`Undying Hide` 不朽之皮 / `Sovereign Iron` 君王之铁 / `Eternal Gold` 永恒之金)** 与 **领主血瓶 (`Bloodvial of Sevira/Eldra/Komaki/Rithva`)**（征服者城堡宝库/赛薇拉）、4 层丝克玛 |",
        "| **Lv 78+** | **异界 T14 起** | **航海传说预兆 (`Aldur's / Olroth's / Medved's Saga`)**（维金残片产出）、高阶圣物 |",
        "| **Lv 79+** | **异界 T15 起** | **完美崇高石 (`Perfect Exalted Orb`)、完美混沌石 (`Perfect Chaos Orb`)、破裂宝珠 (`Fracturing Orb`, 净化图 + Hidden Scars)** |",
        "| **Lv 80–82+** | **异界 T16 / 辐照腐化图** | **20 级未切割技能/精魂宝石**、全装备 T1 终局高物等底材（ilvl 81–82） |",
        "",
        "## 二、按 Boss / 机制分类的全部限定掉落清单（含掉率与出处）",
        "",
    ]

    for bm in bosses:
        bid = bm["id"]
        grp = [x for x in items if x["boss_id"] == bid]
        if not grp:
            continue
        lines.append(f"### {bm['name']} (`{bm['en']}` · {len(grp)} 项)")
        lines.append(f"- **入场/触发条件**：{bm['entry']}")
        for x in grp[:80]:
            lvl_tag = f"Lv{x['drop_level']}+" if x["drop_level"] > 0 else "限定"
            rate_tag = f" · 掉率 {x['rate']}" if x["rate"] else ""
            cn_disp = f"{x['cn']} ({x['en']})" if x["cn"] != x["en"] else x["en"]
            lines.append(f"- **{cn_disp}** [{x['cat']} · {lvl_tag}{rate_tag}] — {x['source_cn']}")
        lines.append("")

    # Full Currency + Omen + High-level Augment exact drop_level lookup table
    lines.append("## 三、全量通货、预兆、熔炉印记与增幅器精确最低掉落等级表 (`drop_level`)")
    lines.append("")
    for cat_code, cat_title in (("currency", "通货 / 精华 / 熔炉印记 / 血瓶"), ("omen", "预兆 (Omens)"), ("augment", "符文 / 灵魂核心 / 魔符 (Augments)")):
        grp = [x for x in items if x["cat"] == cat_code and x["drop_level"] > 0]
        grp.sort(key=lambda x: (-x["drop_level"], x["en"]))
        lines.append(f"### {cat_title}（共 {len(grp)} 项含精确掉落等级）")
        for x in grp:
            cn_disp = f"{x['cn']} ({x['en']})" if x["cn"] != x["en"] else x["en"]
            rng = f"Lv {x['drop_level']}–{x['drop_level_max']}" if x["drop_level_max"] > 0 else f"Lv {x['drop_level']}+"
            lines.append(f"- **{cn_disp}**：最低掉落等级 **{rng}**｜{x['source_cn']}")
        lines.append("")

    # World-drop uniques with base drop_level
    world_u = [x for x in items if x["cat"] == "unique" and x["boss_id"] == "world"]
    world_u.sort(key=lambda x: (-x["drop_level"], x["en"]))
    lines.append(f"## 四、世界掉落暗金装备最低掉落等级速查（共 {len(world_u)} 件，按底材 `drop_level` 计算）")
    lines.append("")
    for x in world_u:
        cn_disp = f"{x['cn']} ({x['en']})" if x["cn"] != x["en"] else x["en"]
        b_disp = f"底材：{x['base_cn'] or x['base_en']}" if (x["base_cn"] or x["base_en"]) else ""
        lvl_s = f"Lv {x['drop_level']}+" if x["drop_level"] > 0 else "全等级世界掉落"
        lines.append(f"- **{cn_disp}**（{b_disp}）— **{lvl_s}**")
    lines.append("")

    out_md = ROOT / "output/rag_docs/12_poe2wiki_complete_drop_levels_and_boss_pools.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"  Wrote {out_md.name} ({out_md.stat().st_size // 1024} KB)")


def _write_shared_js(payload: dict[str, Any]) -> None:
    """Generate compact self-contained JS module for Desktop (ui/drop_lookup.js) & Web (web/static/app/drop_atlas.js)."""
    # Compact tuples: [en, cn, cat, base_cn, drop_level, drop_level_max, restricted(0/1), boss_id, rate, source_cn, d, e]
    compact_items = [
        [
            x["en"], x["cn"], x["cat"], x["base_cn"] or x["base_en"],
            x["drop_level"], x["drop_level_max"], 1 if x["restricted"] else 0,
            x["boss_id"], x["rate"], x["source_cn"], x["d"], x["e"],
        ]
        for x in payload["items"]
    ]
    bosses_json = json.dumps(payload["bosses"], ensure_ascii=False, separators=(",", ":"))
    items_json = json.dumps(compact_items, ensure_ascii=False, separators=(",", ":"))

    js = r"""/* 流放实验室 · PoE2 1.0 全物品掉落出处（Boss 限定池）& 最低掉落怪物等级百科组件 */
(function (global) {
  "use strict";
  if (global.PoE2DropAtlas) return;

  const BOSSES = __BOSSES_JSON__;
  const BOSS_MAP = new Map(BOSSES.map((b) => [b.id, b]));
  // Tuple: [en, cn, cat, base, drop_level, drop_level_max, restricted, boss_id, rate, source_cn, d, e]
  const RAW = __ITEMS_JSON__;

  const ITEMS = RAW.map((r) => ({
    en: r[0], cn: r[1], cat: r[2], base: r[3],
    drop_level: r[4], drop_level_max: r[5], restricted: Boolean(r[6]),
    boss_id: r[7], rate: r[8], source_cn: r[9], d: r[10], e: r[11],
    _hay: (r[0] + " " + r[1] + " " + r[3] + " " + r[9]).toLowerCase(),
  }));

  const BY_EN = new Map();
  const BY_CN = new Map();
  for (const it of ITEMS) {
    const kEn = it.en.toLowerCase();
    if (!BY_EN.has(kEn) || it.restricted) BY_EN.set(kEn, it);
    const kCn = it.cn.toLowerCase();
    if (kCn && (!BY_CN.has(kCn) || it.restricted)) BY_CN.set(kCn, it);
  }

  function esc(s) {
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function lookup(nameEn, nameCn) {
    if (nameEn) {
      const k = String(nameEn).trim().toLowerCase();
      if (BY_EN.has(k)) return BY_EN.get(k);
    }
    if (nameCn) {
      const raw = String(nameCn).trim();
      const k = raw.toLowerCase();
      if (BY_CN.has(k)) return BY_CN.get(k);
      // Strip " · 底材" suffix
      if (raw.includes(" · ")) {
        const k2 = raw.split(" · ")[0].trim().toLowerCase();
        if (BY_CN.has(k2)) return BY_CN.get(k2);
      }
    }
    return null;
  }

  function shortSourceLabel(it) {
    const src = String(it.source_cn || "");
    if (src.includes("净化图")) return it.drop_level > 0 ? `净化图 Lv${it.drop_level}+` : "净化图";
    if (it.boss_id === "kulemak" && !src.includes("库勒马克")) return src.includes("腐化枢纽") ? "腐化枢纽" : "深渊机制";
    if (it.boss_id === "aberration" && !src.includes("畸变体")) return src.includes("维金残片") ? "维金残片" : "先祖探险";
    if (it.boss_id === "trialmaster" && !src.includes("试炼大师")) return "混沌试炼";
    if (it.boss_id === "bodach" && !src.includes("博达赫")) return src.includes("迷雾之王") ? "迷雾之王" : "仪式祭坛";
    if (it.boss_id === "xesht" && !src.includes("泽什特")) return src.includes("起源之树") ? "裂隙起源树" : "裂隙机制";
    if (it.boss_id === "zarokh" && !src.includes("扎罗克")) return "丝克玛试炼";
    if (it.boss_id === "raven_trickster" && !src.includes("渡鸦")) return src.includes("幻象") ? "迷雾幻象" : "迷雾机制";
    if (it.boss_id === "conqueror_castles") return "征服者城堡";
    const bm = BOSS_MAP.get(it.boss_id);
    return bm ? bm.name.split(" ")[0] : "限定掉落";
  }

  function renderBadgeHtml(itemOrEn, nameCn) {
    const it = (itemOrEn && typeof itemOrEn === "object") ? itemOrEn : lookup(itemOrEn, nameCn);
    if (!it) return "";
    if (it.boss_id && it.boss_id !== "world") {
      const shortBoss = shortSourceLabel(it);
      const rateBit = it.rate ? ` ${it.rate.split(" ")[0]}` : "";
      return `<span class="drop-badge is-boss" data-da-item="${esc(it.en)}" title="${esc(it.source_cn)}">🎯 ${esc(shortBoss)}${esc(rateBit)}</span>`;
    }
    if (it.drop_level >= 35) {
      const lvlStr = it.drop_level_max > 0 ? `Lv${it.drop_level}-${it.drop_level_max}` : `Lv${it.drop_level}+`;
      return `<span class="drop-badge is-lvl" data-da-item="${esc(it.en)}" title="${esc(it.source_cn)}">📍 怪物 ${esc(lvlStr)}</span>`;
    }
    return "";
  }

  function fmtPrice(it) {
    if (it.d >= 0.8) return `${it.d >= 10 ? Math.round(it.d) : it.d.toFixed(1)} D`;
    if (it.e >= 1) return `${Math.round(it.e)} E`;
    return "";
  }

  function catLabel(c) {
    return ({ unique: "暗金", currency: "通货/印记", omen: "预兆", augment: "符文/核心", tablet: "碑牌", relic: "圣物" })[c] || c;
  }

  function ensureStyles() {
    if (document.getElementById("poe2-drop-atlas-styles")) return;
    const st = document.createElement("style");
    st.id = "poe2-drop-atlas-styles";
    st.textContent = `
      .drop-badge {
        display: inline-flex; align-items: center; gap: 3px;
        padding: 1px 7px; border-radius: 999px; font-size: 11px; font-weight: 700;
        white-space: nowrap; cursor: help; vertical-align: middle;
      }
      .drop-badge.is-boss {
        color: #FFD7A8; background: rgba(232, 118, 56, 0.16);
        border: 1px solid rgba(232, 118, 56, 0.52);
      }
      .drop-badge.is-lvl {
        color: #9BF4EC; background: rgba(92, 199, 191, 0.14);
        border: 1px solid rgba(92, 199, 191, 0.44);
      }
      .da-backdrop {
        position: fixed; inset: 0; z-index: 2147483641;
        background: rgba(6, 8, 12, 0.8); backdrop-filter: blur(4px);
        display: flex; align-items: center; justify-content: center; padding: 16px;
      }
      .da-backdrop[hidden] { display: none !important; }
      .da-modal {
        width: min(1000px, calc(100vw - 28px));
        height: min(720px, calc(100vh - 32px));
        display: flex; flex-direction: column; overflow: hidden;
        background: #12151C; border: 1px solid rgba(216, 168, 90, 0.58);
        border-radius: 14px; box-shadow: 0 26px 76px rgba(0, 0, 0, 0.88);
        color: #EFE8D8; font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
      }
      .da-top {
        display: flex; align-items: center; justify-content: space-between; gap: 12px;
        padding: 13px 18px; background: linear-gradient(180deg, #1B202A, #141922);
        border-bottom: 1px solid rgba(216, 168, 90, 0.3);
      }
      .da-title { font-size: 16px; font-weight: 800; color: #F5D48E; }
      .da-sub { font-size: 11.5px; color: #9FB1B9; margin-top: 2px; }
      .da-close {
        width: 30px; height: 30px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.14);
        background: rgba(255,255,255,0.05); color: #DCD6C8; cursor: pointer; font-size: 15px;
      }
      .da-close:hover { background: rgba(214,69,80,0.3); color: #fff; }
      .da-tabs {
        display: flex; gap: 8px; padding: 10px 18px 0; background: #141921;
        border-bottom: 1px solid rgba(255,255,255,0.07);
      }
      .da-tab {
        padding: 8px 15px; border: none; border-bottom: 2px solid transparent;
        background: transparent; color: #B4BEB8; font-size: 13px; font-weight: 700; cursor: pointer;
      }
      .da-tab:hover { color: #F4D28E; }
      .da-tab.active { color: #FFE3A0; border-bottom-color: #E2B665; }
      .da-bar {
        padding: 11px 18px; background: #151A23;
        border-bottom: 1px solid rgba(255,255,255,0.06);
        display: flex; flex-direction: column; gap: 9px;
      }
      .da-chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
      .da-chip {
        padding: 4px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 700;
        border: 1px solid rgba(255,255,255,0.13); background: rgba(255,255,255,0.04);
        color: #D2CCC0; cursor: pointer;
      }
      .da-chip:hover { border-color: rgba(216,168,90,0.55); color: #FFE4A6; }
      .da-chip.active { background: rgba(216,168,90,0.22); border-color: #E2B665; color: #FFE7AC; }
      .da-chip.cyan.active { background: rgba(92,199,191,0.2); border-color: #5CC7BF; color: #9CF6EE; }
      .da-info-banner {
        padding: 7px 12px; border-radius: 8px; font-size: 12px; color: #D8D0C0;
        background: rgba(216,168,90,0.09); border: 1px solid rgba(216,168,90,0.3);
      }
      .da-search-row { display: flex; gap: 8px; align-items: center; }
      .da-input {
        flex: 1; padding: 8px 12px; border-radius: 8px; font-size: 13px;
        border: 1px solid rgba(216,168,90,0.42); background: #0D1117; color: #FFF4DC; outline: none;
      }
      .da-input:focus { border-color: #F2CE84; }
      .da-body {
        flex: 1; min-height: 0; overflow-y: auto; padding: 14px 18px 18px;
        display: grid; grid-template-columns: repeat(auto-fill, minmax(min(390px, 100%), 1fr));
        grid-auto-rows: max-content; align-items: start; gap: 10px;
      }
      .da-card {
        padding: 11px 13px; border-radius: 10px;
        background: linear-gradient(180deg, #181E27, #131820);
        border: 1px solid rgba(255,255,255,0.09);
        display: flex; flex-direction: column; gap: 6px;
      }
      .da-card.is-new-unlock { border-color: rgba(92, 199, 191, 0.55); box-shadow: 0 0 0 1px rgba(92,199,191,0.16) inset; }
      .da-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
      .da-cn { font-size: 14px; font-weight: 800; color: #F5D590; line-height: 1.3; }
      .da-cn.is-u { color: #E28743; }
      .da-en { font-size: 11.5px; color: #95A6AF; font-family: Georgia, serif; }
      .da-right { display: flex; align-items: center; gap: 5px; flex: none; }
      .da-price {
        padding: 2px 7px; border-radius: 5px; font-size: 11.5px; font-weight: 800;
        background: rgba(216,168,90,0.18); color: #FFE39E; border: 1px solid rgba(216,168,90,0.45);
        font-family: Consolas, monospace;
      }
      .da-cat {
        padding: 1px 6px; border-radius: 4px; font-size: 10.5px; font-weight: 700;
        background: rgba(255,255,255,0.06); color: #B9C4CA;
      }
      .da-src { font-size: 12px; color: #DFD8C9; line-height: 1.48; }
      .da-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 2px; }
      .da-lvl-pill {
        font-size: 11px; font-weight: 700; color: #92E5DC;
        background: rgba(92,199,191,0.13); border: 1px solid rgba(92,199,191,0.38);
        padding: 1px 7px; border-radius: 4px;
      }
      .da-mkt-btn {
        padding: 3px 10px; border-radius: 6px; font-size: 11px; font-weight: 700; cursor: pointer;
        border: 1px solid rgba(216,168,90,0.52); background: rgba(216,168,90,0.14); color: #FFE4A6;
      }
      .da-mkt-btn:hover { background: rgba(216,168,90,0.3); color: #fff; }
      .da-lvl-slider-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
      .da-lvl-val { font-size: 15px; font-weight: 900; color: #8CECE4; font-family: Consolas, monospace; min-width: 96px; }
    `;
    document.head.appendChild(st);
  }

  let _modal = null;
  let _tab = "boss";
  let _bossId = "sevira";
  let _monsterLvl = 79;
  let _lvlOnlyNew = false;
  let _searchCat = "all";
  let _onMarketSearch = null;

  const LVL_PRESETS = [
    [35, "Lv35 (Act3·神圣/魔镜)"],
    [45, "Lv45 (高阶工匠/发丝)"],
    [65, "Lv65 (T1·完美工匠)"],
    [72, "Lv72 (T8·高阶崇高)"],
    [75, "Lv75 (T11·完美印记/血瓶)"],
    [78, "Lv78 (T14·航海预兆)"],
    [79, "Lv79 (T15·完美崇高/破裂)"],
    [80, "Lv80+ (T16·20级宝石)"],
  ];

  function renderCard(it, highlightNew) {
    const pStr = fmtPrice(it);
    const lvlTxt = it.drop_level > 0
      ? (it.drop_level_max > 0 ? `怪物 Lv ${it.drop_level}–${it.drop_level_max}` : `最低怪物 Lv ${it.drop_level}+`)
      : (it.restricted ? "限定产出" : "全等级掉落");
    const ratePill = it.rate ? `<span class="drop-badge is-boss">${esc(it.rate)}</span>` : "";
    const newPill = highlightNew ? `<span class="drop-badge is-lvl">★ 本档新解锁</span>` : "";
    const mktBtn = _onMarketSearch
      ? `<button type="button" class="da-mkt-btn" data-da-search="${esc(it.en)}">⚖ 市集搜此物品</button>`
      : "";
    return `
      <div class="da-card${highlightNew ? " is-new-unlock" : ""}">
        <div class="da-card-head">
          <div>
            <div class="da-cn${it.cat === "unique" ? " is-u" : ""}">${esc(it.cn)}${it.base && it.cat === "unique" ? ` <span style="font-size:11.5px;font-weight:500;color:#B5AC9C">· ${esc(it.base)}</span>` : ""}</div>
            ${it.cn !== it.en ? `<div class="da-en">${esc(it.en)}</div>` : ""}
          </div>
          <div class="da-right">
            ${pStr ? `<span class="da-price">${esc(pStr)}</span>` : ""}
            <span class="da-cat">${esc(catLabel(it.cat))}</span>
          </div>
        </div>
        <div class="da-src">${esc(it.source_cn)}</div>
        <div class="da-foot">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <span class="da-lvl-pill">${esc(lvlTxt)}</span>
            ${ratePill}${newPill}
          </div>
          ${mktBtn}
        </div>
      </div>`;
  }

  function renderModalContent() {
    if (!_modal) return;
    _modal.querySelectorAll(".da-tab").forEach((b) => b.classList.toggle("active", b.getAttribute("data-da-tab") === _tab));
    const bar = _modal.querySelector(".da-bar");
    const body = _modal.querySelector(".da-body");
    if (_tab === "boss") {
      const bm = BOSS_MAP.get(_bossId) || BOSSES[0];
      const list = ITEMS.filter((x) => x.boss_id === _bossId);
      bar.innerHTML = `
        <div class="da-chips">
          ${BOSSES.map((b) => {
            const cnt = ITEMS.filter((x) => x.boss_id === b.id).length;
            if (!cnt) return "";
            return `<button type="button" class="da-chip${b.id === _bossId ? " active" : ""}" data-boss="${esc(b.id)}">${esc(b.name)} (${cnt})</button>`;
          }).join("")}
        </div>
        <div class="da-info-banner"><strong>${esc(bm.name)}</strong>（${esc(bm.en)}）｜入场与产出条件：<strong>${esc(bm.entry)}</strong> ｜共 <strong>${list.length}</strong> 件限定物品（按当前参考市价排序）</div>`;
      body.innerHTML = list.length
        ? list.map((it) => renderCard(it, false)).join("")
        : `<div style="grid-column:1/-1;text-align:center;padding:40px;color:#9FB1B9">暂无记录</div>`;
    } else if (_tab === "level") {
      const lv = _monsterLvl;
      const list = ITEMS.filter((x) => {
        if (x.cat === "unique") return false;
        if (x.drop_level <= 0) return false;
        if (x.drop_level > lv) return false;
        if (x.drop_level_max > 0 && lv > x.drop_level_max) return false;
        if (_lvlOnlyNew) return x.drop_level >= Math.max(1, lv - 4);
        return true;
      }).sort((a, b) => (b.drop_level - a.drop_level) || (b.d - a.d) || (b.e - a.e));
      const newCount = list.filter((x) => x.drop_level >= Math.max(1, lv - 3)).length;
      bar.innerHTML = `
        <div class="da-lvl-slider-row">
          <span class="da-lvl-val">怪物 Lv ${lv}</span>
          <input type="range" min="1" max="82" value="${lv}" id="da-lvl-range" style="flex:1;min-width:180px;accent-color:#5CC7BF" />
          <label style="font-size:12px;color:#D6D0C2;display:inline-flex;align-items:center;gap:5px;cursor:pointer">
            <input type="checkbox" id="da-only-new" ${_lvlOnlyNew ? "checked" : ""} /> 只看本等级段新解锁 (Lv ${Math.max(1, lv - 4)}–${lv})
          </label>
        </div>
        <div class="da-chips">
          ${LVL_PRESETS.map(([p, lbl]) => `<button type="button" class="da-chip cyan${lv === p ? " active" : ""}" data-lvl-preset="${p}">${esc(lbl)}</button>`).join("")}
        </div>
        <div class="da-info-banner">当前区域/怪物等级 <strong>Lv ${lv}</strong> 共可掉落 <strong>${list.length}</strong> 种通货/预兆/印记/符文（其中近 4 级新解锁高阶项 <strong>${newCount}</strong> 种，按掉落门槛从高到低排列）</div>`;
      body.innerHTML = list.slice(0, 120).map((it) => renderCard(it, it.drop_level >= Math.max(1, lv - 3))).join("");
      bar.querySelector("#da-lvl-range")?.addEventListener("input", (ev) => {
        _monsterLvl = Number(ev.target.value || 79);
        renderModalContent();
      });
      bar.querySelector("#da-only-new")?.addEventListener("change", (ev) => {
        _lvlOnlyNew = Boolean(ev.target.checked);
        renderModalContent();
      });
    } else {
      const prevQ = (_modal.querySelector("#da-search-inp")?.value || "").trim();
      bar.innerHTML = `
        <div class="da-search-row">
          <input type="search" id="da-search-inp" class="da-input" value="${esc(prevQ)}" placeholder="输入中英文物品名、Boss 或机制名：如 苍白王谕、完美崇高、神圣石、破裂宝珠、赛薇拉、阿兹里…" />
          <span id="da-search-cnt" style="font-size:12px;color:#9FB1B9;white-space:nowrap"></span>
        </div>
        <div class="da-chips">
          ${[["all", "全部"], ["unique", "暗金"], ["currency", "通货/印记/血瓶"], ["omen", "预兆"], ["augment", "符文/灵魂核心"], ["tablet", "碑牌"]].map(([c, lbl]) =>
            `<button type="button" class="da-chip${_searchCat === c ? " active" : ""}" data-scat="${c}">${lbl}</button>`
          ).join("")}
        </div>`;
      const runFilter = () => {
        const q = (_modal.querySelector("#da-search-inp")?.value || "").trim().toLowerCase();
        const words = q ? q.split(/\s+/).filter(Boolean) : [];
        const hits = ITEMS.filter((x) => {
          if (_searchCat !== "all" && x.cat !== _searchCat) return false;
          if (words.length && !words.every((w) => x._hay.includes(w))) return false;
          return true;
        });
        const cntEl = _modal.querySelector("#da-search-cnt");
        if (cntEl) cntEl.textContent = `命中 ${hits.length} / ${ITEMS.length} 项`;
        body.innerHTML = hits.length
          ? hits.slice(0, 100).map((it) => renderCard(it, false)).join("")
          : `<div style="grid-column:1/-1;text-align:center;padding:40px;color:#9FB1B9">未找到匹配物品，请换个关键词</div>`;
      };
      bar.querySelector("#da-search-inp")?.addEventListener("input", runFilter);
      runFilter();
      setTimeout(() => bar.querySelector("#da-search-inp")?.focus(), 30);
    }
  }

  function closeModal() {
    if (_modal) _modal.hidden = true;
  }

  function openModal(opts = {}) {
    ensureStyles();
    if (opts.tab) _tab = opts.tab;
    if (opts.bossId) _bossId = opts.bossId;
    if (opts.monsterLevel) _monsterLvl = Number(opts.monsterLevel);
    _onMarketSearch = typeof opts.onSearchMarket === "function" ? opts.onSearchMarket : null;
    if (!_modal) {
      _modal = document.createElement("div");
      _modal.id = "poe2-drop-atlas-modal";
      _modal.className = "da-backdrop";
      _modal.hidden = true;
      _modal.innerHTML = `
        <div class="da-modal" role="dialog" aria-modal="true" aria-label="PoE2 1.0 掉落百科">
          <div class="da-top">
            <div>
              <div class="da-title">🎯 PoE2 1.0 暗金 Boss 掉落池 &amp; 通货最低掉落等级百科</div>
              <div class="da-sub">同步自 poe2wiki.net 官方 Cargo 数据库 · 共 ${ITEMS.length} 件物品（Boss 限定掉落 + 精确怪物等级门槛 + 实时市价）</div>
            </div>
            <button type="button" class="da-close" aria-label="关闭">✕</button>
          </div>
          <div class="da-tabs">
            <button type="button" class="da-tab active" data-da-tab="boss">👑 按 Boss / 机制查限定掉落</button>
            <button type="button" class="da-tab" data-da-tab="level">📍 按怪物等级查通货/印记解锁</button>
            <button type="button" class="da-tab" data-da-tab="search">🔍 全物品掉落出处反查 (${ITEMS.length})</button>
          </div>
          <div class="da-bar"></div>
          <div class="da-body"></div>
        </div>`;
      document.body.appendChild(_modal);
      _modal.addEventListener("click", (ev) => {
        if (ev.target === _modal || ev.target.closest(".da-close")) { closeModal(); return; }
        const tBtn = ev.target.closest("[data-da-tab]");
        if (tBtn) { _tab = tBtn.getAttribute("data-da-tab"); renderModalContent(); return; }
        const bBtn = ev.target.closest("[data-boss]");
        if (bBtn) { _bossId = bBtn.getAttribute("data-boss"); renderModalContent(); return; }
        const pBtn = ev.target.closest("[data-lvl-preset]");
        if (pBtn) { _monsterLvl = Number(pBtn.getAttribute("data-lvl-preset")); renderModalContent(); return; }
        const cBtn = ev.target.closest("[data-scat]");
        if (cBtn) { _searchCat = cBtn.getAttribute("data-scat"); renderModalContent(); return; }
        const sBtn = ev.target.closest("[data-da-search]");
        if (sBtn && _onMarketSearch) {
          const hit = lookup(sBtn.getAttribute("data-da-search"));
          if (hit) { closeModal(); _onMarketSearch(hit); }
        }
      });
      document.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && _modal && !_modal.hidden) {
          ev.stopPropagation();
          closeModal();
        }
      });
    }
    _modal.hidden = false;
    _hydrateWebPricesOnce();
    if (opts.query) {
      _tab = "search";
      renderModalContent();
      const inp = _modal.querySelector("#da-search-inp");
      if (inp) { inp.value = opts.query; inp.dispatchEvent(new Event("input")); }
    } else {
      renderModalContent();
    }
  }

  let _webHydrated = false;
  function _hydrateWebPricesOnce() {
    if (_webHydrated) return;
    if (typeof location === "undefined" || !/^https?:$/i.test(location.protocol)) return;
    _webHydrated = true;
    fetch("/api/workshop/drop_sources?prices_only=1")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data && data.prices) {
          refreshPricesFromMap(data.prices);
          if (_modal && !_modal.hidden) renderModalContent();
        }
      })
      .catch(() => {});
  }

  // Optional live price hydration on web (fetches latest prices from /api/workshop/drop_sources when hosted on http)
  function refreshPricesFromMap(priceMap) {
    if (!priceMap || typeof priceMap !== "object") return;
    for (const it of ITEMS) {
      const p = priceMap[it.en.toLowerCase()];
      if (p) { it.d = Number(p.d || 0); it.e = Number(p.e || 0); }
    }
    ITEMS.sort((a, b) => (b.d - a.d) || (b.e - a.e) || a.en.localeCompare(b.en));
  }

  ensureStyles();
  document.addEventListener("click", (ev) => {
    const badge = ev.target && ev.target.closest ? ev.target.closest(".drop-badge[data-da-item]") : null;
    if (!badge || badge.closest("#poe2-drop-atlas-modal")) return;
    const key = badge.getAttribute("data-da-item");
    if (!key) return;
    ev.stopPropagation();
    const it = lookup(key);
    if (it && it.boss_id && it.boss_id !== "world") {
      openModal({ tab: "search", query: it.cn || it.en });
    } else if (it) {
      openModal({ tab: "search", query: it.cn || it.en });
    }
  });
  global.PoE2DropAtlas = {
    BOSSES,
    ITEMS,
    lookup,
    renderBadgeHtml,
    openModal,
    closeModal,
    refreshPricesFromMap,
  };
})(window);
""".replace("__BOSSES_JSON__", bosses_json).replace("__ITEMS_JSON__", items_json)

    for target in (ROOT / "overlay_desktop/ui/drop_lookup.js", ROOT / "web/static/app/drop_atlas.js"):
        target.write_text(js, encoding="utf-8")
        print(f"  Wrote {target.relative_to(ROOT)} ({target.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
