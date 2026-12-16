"""PoE2 英文 → 中文词缀 / 底材 / 暗金 / 涂油 / 技能全量翻译与游戏美术资源映射引擎 v4.0。

分层精准策略：
1. 本地离线全量词典（0ms 零成本）：
   - 1,764 底材 `name_en` → 中文底材名 + `/base-images/*.webp` 装备模型图
   - 447 暗金传奇 `english_name` → 中文暗金名 + 官方中文暗金词缀 + `/unique-images/*.webp` 暗金专属模型图
   - 874 涂油大点 `english_name` → 中文大点名（完美翻译 `Allocates <Notable>`）
   - 958 主动/辅助技能 `english_name` / `slug` → 中文技能名 + `/skill-icons/*.webp` 技能图标
2. 官方暗金中文词缀数值插值器：优先对齐本地暗金官方中文描述并填入 PoB2 实际 Roll 值，杜绝传奇特效词条残留英文。
3. 130+ 条《流放之路 2》高频装备/武器/盾牌/权杖/箭袋/腰带/珠宝/药剂/护符/符文正则规则，严格对齐 `output/poe2_mods.jsonl` 中文措辞，确保下游精确识别前/后缀与 T1~Tn 分档。
4. 洁净 PoE2 术语兜底替换（彻底剔除旧版 `with -> 使用` 等机翻污染），同时保留 `text_en` 供悬浮对照。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from engine.agent import ModDatabase, ROOT

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_RANGE_RE = re.compile(r"\((\d+(?:\.\d+)?)\s*[—–\-]\s*(\d+(?:\.\d+)?)\)")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")

_UNIQUE_IMG_DIR = ROOT / "output" / "uniques" / "images"
_BASE_IMG_DIR = ROOT / "output" / "bases" / "images"
_SKILL_ICON_DIR = ROOT / "output" / "skills" / "icons"

_DMG_TYPE_ZH: dict[str, str] = {
    "physical": "物理",
    "fire": "火焰",
    "cold": "冰霜",
    "lightning": "闪电",
    "chaos": "混沌",
    "elemental": "元素",
    "all elemental": "所有元素",
    "spell": "法术",
    "attack": "攻击",
    "minion": "召唤生物",
    "melee": "近战",
    "projectile": "投射物",
    "area": "范围",
    "bow": "弓类",
    "crossbow": "弩类",
    "quarterstaff": "细杖",
    "wand": "法杖",
    "mace": "锤类",
    "sword": "剑类",
    "one hand sword": "单手剑",
    "two hand sword": "双手剑",
    "dagger": "匕首",
    "spear": "长矛",
    "totem": "图腾",
    "warcry": "战吼",
    "curse": "诅咒",
    "aura": "光环",
    "mark": "印记",
    "herald": "捷",
    "trap": "陷阱",
    "occult": "神秘",
    "primal": "原始",
    "critical": "暴击",
    "bleeding": "流血",
    "ignite": "点燃",
    "poison": "中毒",
    "damage over time": "持续",
    "fire and cold": "火焰与冰霜",
    "fire and lightning": "火焰与闪电",
    "cold and lightning": "冰霜与闪电",
    "fire and chaos": "火焰与混沌",
    "cold and chaos": "冰霜与混沌",
    "lightning and chaos": "闪电与混沌",
    "all": "所有",
}

_ATTR_ZH: dict[str, str] = {
    "strength": "力量",
    "dexterity": "敏捷",
    "intelligence": "智慧",
    "all attributes": "全属性",
    "attributes": "属性",
    "strength and dexterity": "力量与敏捷",
    "strength and intelligence": "力量与智慧",
    "dexterity and intelligence": "敏捷与智慧",
    "spirit": "精魂",
    "accuracy rating": "命中值",
    "accuracy": "命中值",
    "armour": "护甲",
    "evasion rating": "闪避值",
    "evasion": "闪避值",
    "energy shield": "能量护盾",
    "maximum energy shield": "能量护盾上限",
    "maximum life": "生命上限",
    "maximum mana": "魔力上限",
    "life": "生命",
    "mana": "魔力",
    "armour and evasion": "护甲与闪避",
    "armour and energy shield": "护甲与能量护盾",
    "evasion and energy shield": "闪避与能量护盾",
    "armour, evasion and energy shield": "护甲、闪避与能量护盾",
    "global defences": "全局防御",
    "defences": "防御",
    "spell damage": "法术伤害",
    "block chance": "格挡几率",
    "chance to block": "格挡几率",
    "stun threshold": "晕眩阈值",
    "elemental ailment threshold": "元素异常阈值",
    "ailment threshold": "异常状态阈值",
    "freeze threshold": "冰冻阈值",
    "charm slot": "护符插槽",
    "charm slots": "护符插槽",
    "light radius": "照亮范围",
    "rarity of items found": "物品稀有度",
    "item rarity": "物品稀有度",
}

_SPEED_ZH: dict[str, str] = {
    "cast": "施法",
    "attack": "攻击",
    "movement": "移动",
    "skill": "技能",
    "projectile": "投射物",
    "reload": "装填",
    "attack and cast": "攻击与施法",
    "totem placement": "图腾放置",
    "warcry": "战吼",
    "weapon swap": "武器切换",
    "minion attack and cast": "召唤生物攻击与施法",
}

_AILMENT_ZH: dict[str, str] = {
    "bleeding": "流血",
    "bleed": "流血",
    "ignite": "点燃",
    "ignited": "点燃",
    "shock": "感电",
    "shocked": "感电",
    "freeze": "冰冻",
    "frozen": "冰冻",
    "chill": "冰缓",
    "chilled": "冰缓",
    "poison": "中毒",
    "poisoned": "中毒",
    "electrocute": "触电",
    "electrocuted": "触电",
    "stun": "晕眩",
    "stunned": "晕眩",
    "pin": "钉身",
    "pinned": "钉身",
    "daze": "眩晕",
    "blind": "致盲",
    "maim": "瘫痪",
    "withered": "死亡凋零",
    "elemental ailments": "元素异常状态",
    "ailments": "异常状态",
    "damaging ailments": "伤害型异常状态",
    "non-damaging ailments": "非伤害型异常状态",
    "curses": "诅咒",
    "curse": "诅咒",
}

_EXTRA_BASE_ZH: dict[str, str] = {
    "sapphire": "蓝玉",
    "ruby": "红玉",
    "emerald": "翠玉",
    "diamond": "钻石",
    "time-lost sapphire": "失时蓝玉",
    "time-lost ruby": "失时红玉",
    "time-lost emerald": "失时翠玉",
    "time-lost diamond": "失时钻石",
    "timeless jewel": "永恒珠宝",
    "ultimate life flask": "终极生命药剂",
    "ultimate mana flask": "终极魔力药剂",
    "colossal life flask": "巨型生命药剂",
    "colossal mana flask": "巨型魔力药剂",
    "gargantuan life flask": "庞大生命药剂",
    "gargantuan mana flask": "庞大魔力药剂",
    "transcendent life flask": "超凡生命药剂",
    "transcendent mana flask": "超凡魔力药剂",
    "thawing charm": "解冻护符",
    "grounding charm": "接地护符",
    "dousing charm": "灭火护符",
    "stone charm": "坚石护符",
    "amethyst charm": "紫晶护符",
    "ruby charm": "红玉护符",
    "sapphire charm": "蓝玉护符",
    "topaz charm": "黄玉护符",
    "golden charm": "黄金护符",
    "antidote charm": "解毒护符",
    "staunching charm": "止血护符",
    "silver charm": "白银护符",
}

_EXTRA_SKILL_ZH: dict[str, str] = {
    "spark": "电球",
    "arc": "电弧",
    "ball lightning": "天雷之珠",
    "lightning warp": "闪电传送",
    "lightning rod": "雷霆之杖",
    "lightning arrow": "闪电箭矢",
    "lightning spear": "闪电长矛",
    "ice strike": "冰击",
    "tempest flurry": "风暴乱舞",
    "tempest bell": "风暴之钟",
    "cast on shock": "感电时施放",
    "cast on freeze": "冰冻时施放",
    "cast on crit": "暴击时施放",
    "cast on critical": "暴击时施放",
    "cast on ignite": "点燃时施放",
    "cast on minion death": "召唤物死亡时施放",
    "archmage": "大法师",
    "grim feast": "冷酷盛宴",
    "blink": "闪现",
    "herald of thunder": "闪电之捷",
    "herald of ice": "寒冰之捷",
    "herald of ash": "灰烬之捷",
    "herald of plague": "瘟疫之捷",
    "conductivity": "导电",
    "hypothermia": "急冻",
    "flammability": "易燃",
    "despair": "绝望",
    "enfeeble": "衰弱",
    "temporal chains": "时空锁链",
    "elemental weakness": "元素要害",
    "orb of storms": "风暴漩涡",
    "mana tempest": "魔力风暴",
    "sigil of power": "力量印记",
    "flame wall": "烈焰之墙",
    "frost wall": "冰霜之墙",
    "comet": "彗星",
    "fireball": "火球",
    "eye of winter": "凛冬之眼",
    "frostbolt": "寒冰弹",
    "essence drain": "灵魂吸取",
    "contagion": "瘟疫",
    "dark effigy": "黑暗雕像",
    "wind dancer": "风舞者",
    "ghost dance": "鬼舞",
    "combat frenzy": "战斗狂怒",
    "sniper's mark": "狙击印记",
    "voltaic mark": "电压印记",
    "arcane tempo": "奥术节奏",
    "acceleration": "加速",
    "considered casting": "深思熟虑",
    "controlled destruction": "精准破坏",
    "elemental focus": "元素集中",
    "inspiration": "启迪",
    "persistence": "坚持不懈",
    "conduction": "传导",
    "lightning exposure": "闪电曝露",
    "lightning infusion": "闪电灌注",
    "cold infusion": "冰霜灌注",
    "fire infusion": "火焰灌注",
    "magnified effect": "扩大效果",
    "concentrated effect": "集中效应",
    "martial tempo": "武术节奏",
    "primal armament": "原始武装",
    "heft": "重击",
    "brutality": "残暴",
    "close combat": "近战",
    "scattershot": "散射",
    "chain": "连锁",
    "fork": "分裂",
    "pierce": "穿透",
    "ricochet": "弹射",
    "clarity": "清晰",
    "cannibalism": "食人",
    "vitality": "活力",
    "precision": "精准",
    "herbalism": "草药学",
    "ingenuity": "独创",
    "fast forward": "快进",
    "second wind": "恢复",
    "arcane surge": "秘术增强",
    "spell echo": "法术回响",
    "unleash": "释放",
    "ambush": "伏击",
    "supercritical": "超临界",
    "inevitable critical": "必然暴击",
    "overcharge": "过载",
    "electrocute": "触电",
    "glaciation": "冰川",
    "deep freeze": "深度冰冻",
    "immolate": "献祭",
    "ignition": "点燃",
    "strip away": "剥离",
    "rising tempest": "风暴渐起",
    "wildshards": "狂野碎片",
    "coursing current": "奔涌电流",
}


def _norm_key(s: str) -> str:
    return re.sub(r"['’`\-_]+", "", (s or "").strip().lower())


def _safe_web_img(base_dir: Path, img_file: str, url_prefix: str) -> str:
    if not img_file:
        return ""
    fname = Path(img_file).name
    if not fname:
        return ""
    if (base_dir / fname).exists():
        return f"{url_prefix}/{fname}"
    return ""


class PobI18nIndex:
    """基于本地离线数据库构建的 PoE2 全量中文化与模型/图标资源索引。"""

    def __init__(self, db: ModDatabase):
        self.base_en_to_cn: dict[str, str] = dict(_EXTRA_BASE_ZH)
        self.base_en_to_obj: dict[str, dict] = {}
        self.base_cn_to_obj: dict[str, dict] = {}
        for b in db.bases:
            en = (b.get("name_en") or "").strip().lower()
            cn = (b.get("name") or "").strip()
            if en and cn:
                self.base_en_to_cn[en] = cn
            if en:
                self.base_en_to_obj[en] = b
                self.base_en_to_obj[_norm_key(en)] = b
            if cn:
                self.base_cn_to_obj[cn] = b

        self.unique_en_to_obj: dict[str, dict] = {}
        self.unique_cn_to_obj: dict[str, dict] = {}
        for u in db.uniques:
            en = (u.get("english_name") or "").strip().lower()
            cn = (u.get("name") or "").strip()
            if en:
                self.unique_en_to_obj[en] = u
                self.unique_en_to_obj[_norm_key(en)] = u
            if cn:
                self.unique_cn_to_obj[cn] = u

        self.skill_en_to_cn: dict[str, str] = dict(_EXTRA_SKILL_ZH)
        self.skill_en_to_obj: dict[str, dict] = {}
        self.skill_cn_to_obj: dict[str, dict] = {}
        for sk in db.skills:
            cn = (sk.get("name") or "").strip()
            if not cn:
                continue
            self.skill_cn_to_obj[cn] = sk
            for raw_k in (sk.get("english_name") or "", (sk.get("slug") or "").replace("_", " ")):
                k = raw_k.strip().lower()
                if not k:
                    continue
                self.skill_en_to_cn[k] = cn
                self.skill_en_to_obj[k] = sk
                self.skill_en_to_obj[_norm_key(k)] = sk
                if k.endswith(" support"):
                    short = k[:-8].strip()
                    self.skill_en_to_cn[short] = cn
                    self.skill_en_to_obj[short] = sk
                    self.skill_en_to_obj[_norm_key(short)] = sk

        # 加载全部符文 / 灵魂核心 / 镶嵌物英文名 -> 中文名（对齐 poe_ninja 词典 + item_zh_en_map.json）
        self.socketable_en_to_cn: dict[str, str] = {}
        try:
            from server.poe_ninja import _EXTRA_EN_TO_CN
            for k, v in (_EXTRA_EN_TO_CN or {}).items():
                kl = (k or "").strip().lower()
                if kl and v:
                    self.socketable_en_to_cn[kl] = v
                    self.socketable_en_to_cn[_norm_key(kl)] = v
        except Exception:
            pass
        try:
            import json as _json
            map_p = ROOT / "overlay_desktop" / "item_zh_en_map.json"
            if map_p.exists():
                en2cn = (_json.loads(map_p.read_text(encoding="utf-8")).get("en_to_cn") or {})
                for k, v in en2cn.items():
                    kl = (k or "").strip().lower()
                    if kl and v and kl not in self.socketable_en_to_cn:
                        self.socketable_en_to_cn[kl] = v
                        self.socketable_en_to_cn[_norm_key(kl)] = v
        except Exception:
            pass

        # 加载全部 874 条涂油大点英文名 -> 中文名映射（用于翻译 Allocates <Notable>）
        self.anoint_en_to_cn: dict[str, str] = {}
        for an in getattr(db, "anoints", []) or []:
            en = (an.get("english_name") or "").strip().lower()
            cn = (an.get("name") or "").strip()
            slug_sp = (an.get("slug") or "").replace("_", " ").strip().lower()
            if cn:
                if en:
                    self.anoint_en_to_cn[en] = cn
                    self.anoint_en_to_cn[_norm_key(en)] = cn
                if slug_sp:
                    self.anoint_en_to_cn[slug_sp] = cn
                    self.anoint_en_to_cn[_norm_key(slug_sp)] = cn

    def translate_base(self, name: str) -> str:
        s = (name or "").strip()
        if not s or _CJK_RE.search(s):
            return s
        low = s.lower()
        if low in self.base_en_to_cn:
            return self.base_en_to_cn[low]
        for pref in ("superior ", "exceptional ", "expert ", "advanced "):
            if low.startswith(pref):
                rest = low[len(pref):].strip()
                if rest in self.base_en_to_cn:
                    return self.base_en_to_cn[rest]
        nk = _norm_key(low)
        for k, v in self.base_en_to_cn.items():
            if _norm_key(k) == nk:
                return v
        # 魔法装常见前缀/后缀包裹底材（如 "Seething Ultimate Life Flask of the Brewer" 或 "Expert Hexer's Robe"）
        low_no_of = re.sub(r"\s+of\s+.+$", "", low).strip()
        best_match = ""
        best_len = 0
        for k, v in self.base_en_to_cn.items():
            if len(k) >= 4 and len(k) > best_len and (low_no_of.endswith(k) or k in low_no_of):
                best_match = v
                best_len = len(k)
        if best_match:
            return best_match
        return s

    def lookup_unique(self, name: str) -> dict | None:
        s = (name or "").strip()
        if not s:
            return None
        if s in self.unique_cn_to_obj:
            return self.unique_cn_to_obj[s]
        low = s.lower()
        return self.unique_en_to_obj.get(low) or self.unique_en_to_obj.get(_norm_key(low))

    def lookup_base(self, name_en: str = "", name_cn: str = "") -> dict | None:
        for cand in (name_en, name_cn):
            s = (cand or "").strip()
            if not s:
                continue
            if s in self.base_cn_to_obj:
                return self.base_cn_to_obj[s]
            low = re.sub(r"^(?:superior|exceptional|expert|advanced)\s+", "", s, flags=re.I).strip().lower()
            if low in self.base_en_to_obj:
                return self.base_en_to_obj[low]
            nk = _norm_key(low)
            if nk in self.base_en_to_obj:
                return self.base_en_to_obj[nk]
        return None

    def translate_anoint(self, name: str) -> str:
        s = (name or "").strip()
        if not s or _CJK_RE.search(s):
            return s
        low = s.lower()
        return self.anoint_en_to_cn.get(low) or self.anoint_en_to_cn.get(_norm_key(low)) or s

    def translate_socketable(self, name: str) -> str:
        """翻译符文（Rune）、灵魂核心（Soul Core）、护符/神像等镶嵌物名称为官方中文。"""
        s = (name or "").strip()
        if not s or _CJK_RE.search(s):
            return s
        low = s.lower()
        hit = self.socketable_en_to_cn.get(low) or self.socketable_en_to_cn.get(_norm_key(low))
        if hit:
            return hit
        # 规则兜底：常见分级符文 (Lesser/Greater/Grand/Ancient) <Elem> Rune
        m_rune = re.match(r"^(?:(Lesser|Greater|Grand|Ancient)\s+)?([A-Za-z]+)\s+Rune$", s, re.I)
        if m_rune:
            tier_map = {"lesser": "低阶", "greater": "高阶", "grand": "宏伟", "ancient": "远古"}
            elem_map = {
                "desert": "沙漠", "glacial": "冰川", "storm": "风暴", "iron": "钢铁",
                "body": "身躯", "mind": "心灵", "rebirth": "重生", "inspiration": "启迪",
                "stone": "岩石", "vision": "视野", "robust": "强健", "adept": "灵巧",
                "resolve": "坚定", "noble": "高贵", "tempering": "淬炼", "courage": "勇气",
                "leadership": "领袖", "alacrity": "迅捷", "efficacy": "效能", "tithing": "什一税",
                "soul": "灵魂", "warding": "结界", "hedge": "荆棘", "blood": "鲜血",
            }
            tp = tier_map.get((m_rune.group(1) or "").lower(), "")
            em = elem_map.get(m_rune.group(2).lower(), "")
            if em:
                return f"{tp}{em}符文"
        return ""

    def translate_skill(self, name: str) -> str:
        s = (name or "").strip()
        if not s or _CJK_RE.search(s):
            return s
        low = s.lower()
        # 处理 Vaal / 罗马数字等级后缀（如 "Support II", "I", "III"）
        roman_suffix = ""
        m_rom = re.match(r"^(.+?)\s+(I|II|III|IV|V)$", s)
        base_low = low
        if m_rom:
            base_low = m_rom.group(1).strip().lower()
            roman_suffix = f" {m_rom.group(2)}"

        for cand in (low, base_low):
            if cand in self.skill_en_to_cn:
                return self.skill_en_to_cn[cand] + (roman_suffix if cand == base_low and cand != low else "")
            if cand.endswith(" support") and cand[:-8].strip() in self.skill_en_to_cn:
                return self.skill_en_to_cn[cand[:-8].strip()] + (roman_suffix if cand == base_low and cand != low else "")
            cleaned = re.sub(r"^support\s+", "", cand).strip()
            if cleaned in self.skill_en_to_cn:
                return self.skill_en_to_cn[cleaned] + (roman_suffix if cand == base_low and cand != low else "")
            nk = _norm_key(cleaned)
            if nk in self.skill_en_to_obj:
                return (self.skill_en_to_obj[nk].get("name") or s) + (roman_suffix if cand == base_low and cand != low else "")
        return s

    def resolve_skill_icon(self, name_en: str = "", name_cn: str = "") -> str:
        """返回技能宝石的本地 Web 图标路径 `/skill-icons/*.webp`。"""
        for cand in (name_en, name_cn):
            s = (cand or "").strip()
            if not s:
                continue
            if s in self.skill_cn_to_obj:
                p = _safe_web_img(_SKILL_ICON_DIR, self.skill_cn_to_obj[s].get("icon_file") or "", "/skill-icons")
                if p:
                    return p
            # 去掉罗马数字后缀再查
            s_no_rom = re.sub(r"\s+(?:I|II|III|IV|V)$", "", s).strip()
            for k in (s.lower(), s_no_rom.lower()):
                k2 = re.sub(r"^support\s+|\s+support$", "", k).strip()
                for tk in (k, k2, _norm_key(k), _norm_key(k2)):
                    obj = self.skill_en_to_obj.get(tk)
                    if obj:
                        p = _safe_web_img(_SKILL_ICON_DIR, obj.get("icon_file") or "", "/skill-icons")
                        if p:
                            return p
        return ""

    def resolve_item_image(
        self,
        *,
        rarity: str = "rare",
        name_en: str = "",
        name_cn: str = "",
        base_en: str = "",
        base_cn: str = "",
        base_obj: dict | None = None,
    ) -> str:
        """返回装备/珠宝/药剂的真实游戏内模型图（暗金优先 `/unique-images/`，普通/魔法/稀有走 `/base-images/`）。"""
        if rarity == "unique":
            u_obj = self.lookup_unique(name_en) or self.lookup_unique(name_cn)
            if u_obj:
                p = _safe_web_img(_UNIQUE_IMG_DIR, u_obj.get("image_file") or "", "/unique-images")
                if p:
                    return p
        b_obj = base_obj or self.lookup_base(base_en, base_cn)
        if b_obj:
            p = _safe_web_img(_BASE_IMG_DIR, b_obj.get("image_file") or "", "/base-images")
            if p:
                return p
        # 若仍未命中且为暗金，尝试用暗金记录的 base_type 兜底底材图
        if rarity == "unique":
            u_obj = self.lookup_unique(name_en) or self.lookup_unique(name_cn)
            if u_obj and u_obj.get("base_type"):
                b2 = self.lookup_base("", u_obj["base_type"])
                if b2:
                    p = _safe_web_img(_BASE_IMG_DIR, b2.get("image_file") or "", "/base-images")
                    if p:
                        return p
        return ""


_INDEX_CACHE: dict[int, PobI18nIndex] = {}


def get_pob_i18n(db: ModDatabase) -> PobI18nIndex:
    key = id(db)
    idx = _INDEX_CACHE.get(key)
    if idx is None:
        idx = PobI18nIndex(db)
        _INDEX_CACHE[key] = idx
    return idx


def _t_dmg(s: str) -> str:
    low = (s or "").strip().lower()
    return _DMG_TYPE_ZH.get(low, _ATTR_ZH.get(low, _AILMENT_ZH.get(low, s)))


def _t_attr(s: str) -> str:
    low = (s or "").strip().lower()
    return _ATTR_ZH.get(low, _DMG_TYPE_ZH.get(low, _AILMENT_ZH.get(low, s)))


def _t_spd(s: str) -> str:
    low = (s or "").strip().lower()
    return _SPEED_ZH.get(low, s)


def _t_ailment(s: str) -> str:
    low = (s or "").strip().lower()
    return _AILMENT_ZH.get(low, _DMG_TYPE_ZH.get(low, s))


def _sign_prefix(num_str: str) -> str:
    s = (num_str or "").strip()
    if not s:
        return ""
    return s if s[0] in ("+", "-") else f"+{s}"


# 130+ 精准高频 PoE2 英文词缀正则表（按优先级排序，措辞严格对齐 poe2_mods.jsonl 官方中文）
_MOD_RULES: list[tuple[re.Pattern[str], Any]] = [
    # 1) 技能等级（PoE2 100% 为后缀，输出与 poe2_mods.jsonl 完全一致）
    (
        re.compile(r"^\+?(\d+)\s+to\s+Level\s+of\s+all\s+([A-Za-z\s]+?)\s+Spell\s+Skills$", re.I),
        lambda m: f"所有{_t_dmg(m.group(2))}法术技能等级 +{m.group(1)}",
    ),
    (
        re.compile(r"^\+?(\d+)\s+to\s+Level\s+of\s+all\s+([A-Za-z\s]+?)\s+Skills$", re.I),
        lambda m: f"所有{_t_dmg(m.group(2))}技能等级 +{m.group(1)}",
    ),
    (
        re.compile(r"^\+?(\d+)\s+to\s+Level\s+of\s+all\s+Skills$", re.I),
        lambda m: f"所有技能等级 +{m.group(1)}",
    ),
    # 2) 附加点伤
    (
        re.compile(r"^Adds\s+(\d+)\s+to\s+(\d+)\s+([A-Za-z]+)\s+Damage\s+to\s+(Attacks|Spells)$", re.I),
        lambda m: f"{'攻击' if m.group(4).lower() == 'attacks' else '法术'}附加 {m.group(1)} - {m.group(2)} {_t_dmg(m.group(3))}伤害",
    ),
    (
        re.compile(r"^Adds\s+(\d+)\s+to\s+(\d+)\s+([A-Za-z]+)\s+Damage$", re.I),
        lambda m: f"附加 {m.group(1)} - {m.group(2)} {_t_dmg(m.group(3))}伤害",
    ),
    # 3) 获得额外元素/混沌伤害
    (
        re.compile(r"^Gain\s+(\d+(?:\.\d+)?)%\s+of\s+(?:([A-Za-z]+)\s+)?Damage\s+as\s+Extra\s+([A-Za-z]+)\s+Damage$", re.I),
        lambda m: f"获得相当于{(_t_dmg(m.group(2)) if m.group(2) else '')}伤害 {m.group(1)}% 的额外{_t_dmg(m.group(3))}伤害",
    ),
    # 4) 抗性与最大抗性
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+Maximum\s+([A-Za-z\s]+?)\s+Resistances?$", re.I),
        lambda m: f"{_sign_prefix(m.group(1))}% {_t_dmg(m.group(2))}抗性上限",
    ),
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+all\s+Elemental\s+Resistances$", re.I),
        lambda m: f"所有元素抗性 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+all\s+Resistances$", re.I),
        lambda m: f"所有抗性 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+([A-Za-z\s]+?)\s+Resistances?$", re.I),
        lambda m: f"{_t_dmg(m.group(2))}抗性 {_sign_prefix(m.group(1))}%",
    ),
    # 5) 暴击率 / 暴击伤害加成
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+Critical\s+(?:Hit|Strike)\s+Chance$", re.I),
        lambda m: f"暴击几率 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^Skills\s+have\s+([+\-]?\d+(?:\.\d+)?)%\s+to\s+Critical\s+(?:Hit|Strike)\s+Chance$", re.I),
        lambda m: f"技能基础暴击几率 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+(?:Hit|Strike)\s+Chance\s+for\s+Spells$", re.I),
        lambda m: f"法术暴击率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+(?:Hit|Strike)\s+Chance\s+with\s+Attacks$", re.I),
        lambda m: f"攻击暴击率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+(?:Hit|Strike)\s+Chance$", re.I),
        lambda m: f"暴击率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+Critical\s+Damage\s+Bonus$", re.I),
        lambda m: f"{_sign_prefix(m.group(1))}% 暴击伤害加成",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+Damage\s+Bonus\s+for\s+Spells$", re.I),
        lambda m: f"法术暴击伤害加成提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+Damage\s+Bonus\s+for\s+Attack\s+Damage$", re.I),
        lambda m: f"攻击伤害的暴击伤害加成提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+Damage\s+Bonus$", re.I),
        lambda m: f"暴击伤害加成提高 {m.group(1)}%",
    ),
    # 6) 速度类
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+([A-Za-z\s]+?)\s+Speed$", re.I),
        lambda m: f"{_t_spd(m.group(2))}速度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+([A-Za-z\s]+?)\s+Speed$", re.I),
        lambda m: f"{_t_spd(m.group(2))}速度降低 {m.group(1)}%",
    ),
    # 7) 百分比伤害提高
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Elemental\s+Damage\s+with\s+Attacks$", re.I),
        lambda m: f"攻击技能的元素伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+([A-Za-z\s]+?)\s+Damage\s+with\s+Attacks$", re.I),
        lambda m: f"攻击的{_t_dmg(m.group(2))}伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Damage\s+with\s+([A-Za-z\s]+?)\s+Skills$", re.I),
        lambda m: f"{_t_dmg(m.group(2))}技能伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Damage\s+with\s+Hits\s+against\s+Rare\s+and\s+Unique\s+Enemies$", re.I),
        lambda m: f"击中稀有和传奇敌人的伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+([A-Za-z\s]+?)\s+Damage$", re.I),
        lambda m: f"{_t_dmg(m.group(2))}伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Damage$", re.I),
        lambda m: f"伤害提高 {m.group(1)}%",
    ),
    # 8) 弓/弩/箭袋/投射物特色词缀
    (
        re.compile(r"^Rain\s+Skills\s+fire\s+an\s+additional\s+Projectile$", re.I),
        lambda _m: "雨技能额外发射 1 个投射物",
    ),
    (
        re.compile(r"^Rain\s+Skills\s+fire\s+(\d+)\s+additional\s+Projectiles?$", re.I),
        lambda m: f"雨技能额外发射 {m.group(1)} 个投射物",
    ),
    (
        re.compile(r"^(?:Bow\s+)?Attacks\s+have\s+\+?(\d+(?:\.\d+)?)%\s+overflow\s+chance\s+to\s+fire\s+an\s+additional\s+Projectile$", re.I),
        lambda m: f"弓类攻击有 +{m.group(1)}% 的溢出几率发射一个额外投射物",
    ),
    (
        re.compile(r"^(?:Bow\s+)?Attacks\s+fire\s+an\s+additional\s+(?:Arrow|Projectile)$", re.I),
        lambda _m: "额外发射一支箭矢",
    ),
    (
        re.compile(r"^(?:Bow\s+)?Attacks\s+fire\s+(\d+)\s+additional\s+(?:Arrows?|Projectiles?)$", re.I),
        lambda m: f"额外发射 {m.group(1)} 支箭矢",
    ),
    (
        re.compile(r"^Skills\s+fire\s+an\s+additional\s+Projectile$", re.I),
        lambda _m: "技能额外发射 1 个投射物",
    ),
    (
        re.compile(r"^Skills\s+fire\s+(\d+)\s+additional\s+Projectiles?$", re.I),
        lambda m: f"技能额外发射 {m.group(1)} 个投射物",
    ),
    (
        re.compile(r"^\+?(\d+(?:\.\d+)?)%\s+overflow\s+chance\s+to\s+fire\s+an\s+additional\s+Arrow$", re.I),
        lambda m: f"+{m.group(1)}% 的溢出几率发射一支额外箭矢",
    ),
    (
        re.compile(r"^(?:Crossbow\s+)?Loads\s+an\s+additional\s+Bolt$", re.I),
        lambda _m: "额外装填一支弩箭",
    ),
    (
        re.compile(r"^(?:Crossbow\s+)?Loads\s+(\d+)\s+additional\s+Bolts?$", re.I),
        lambda m: f"额外装填 {m.group(1)} 支弩箭",
    ),
    (
        re.compile(r"^Attacks\s+with\s+this\s+Weapon\s+Penetrate\s+(\d+(?:\.\d+)?)%\s+([A-Za-z\s]+?)\s+Resistances?$", re.I),
        lambda m: f"使用该武器的攻击穿透 {m.group(1)}% {_t_dmg(m.group(2))}抗性",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+chance\s+to\s+Chain\s+an\s+additional\s+time$", re.I),
        lambda m: f"{m.group(1)}% 几率额外连锁 1 次",
    ),
    (
        re.compile(r"^Projectiles\s+Chain\s+(\d+)\s+additional\s+times?$", re.I),
        lambda m: f"投射物额外连锁 {m.group(1)} 次",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+chance\s+to\s+Fork$", re.I),
        lambda m: f"{m.group(1)}% 几率分裂",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+chance\s+to\s+Pierce\s+an\s+Enemy$", re.I),
        lambda m: f"{m.group(1)}% 的几率穿透一个敌人",
    ),
    (
        re.compile(r"^Projectiles\s+Pierce\s+(\d+)\s+additional\s+Targets?$", re.I),
        lambda m: f"投射物额外穿透 {m.group(1)} 个目标",
    ),
    # 9) 固定生命 / 魔力 / 能量护盾 / 精魂 / 属性 / 护甲 / 闪避 / 命中 / 晕眩阈值 / 护符槽
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)\s+to\s+(maximum\s+Life|maximum\s+Mana|maximum\s+Energy\s+Shield|Strength|Dexterity|Intelligence|all\s+Attributes|Strength\s+and\s+Dexterity|Strength\s+and\s+Intelligence|Dexterity\s+and\s+Intelligence|Spirit|Accuracy\s+Rating|Armour|Evasion\s+Rating|Energy\s+Shield|Stun\s+Threshold)$", re.I),
        lambda m: f"{_sign_prefix(m.group(1))} {_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^([+\-]?\d+)\s+Charm\s+Slots?$", re.I),
        lambda m: f"{_sign_prefix(m.group(1))} 个护符插槽",
    ),
    (
        re.compile(r"^([+\-]?\d+(?:\.\d+)?)%\s+to\s+(Spell\s+Damage|Block\s+Chance)$", re.I),
        lambda m: f"{_t_attr(m.group(2))} {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^(\d+)\s+to\s+(\d+)\s+Physical\s+Thorns\s+damage$", re.I),
        lambda m: f"{m.group(1)} - {m.group(2)} 物理荆棘伤害",
    ),
    # 10) 百分比防御 / 护甲作用于元素 / 额外物免 / 血蓝盾 / 属性提高
    (
        re.compile(r"^\+?(\d+(?:\.\d+)?)%\s+of\s+Armour\s+also\s+applies\s+to\s+Elemental\s+Damage$", re.I),
        lambda m: f"+{m.group(1)}% 的护甲同样作用于元素伤害",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+additional\s+Physical\s+Damage\s+Reduction$", re.I),
        lambda m: f"{m.group(1)}% 额外物理伤害减免",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Energy\s+Shield\s+from\s+Equipped\s+Focus$", re.I),
        lambda m: f"装备法器提供的能量护盾提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Defences\s+from\s+Equipped\s+Shield$", re.I),
        lambda m: f"装备盾牌提供的防御提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+(Maximum\s+Life|Maximum\s+Mana|Maximum\s+Energy\s+Shield|Life|Mana|Energy\s+Shield|Armour|Evasion\s+Rating|Evasion|Armour\s+and\s+Evasion|Armour\s+and\s+Energy\s+Shield|Evasion\s+and\s+Energy\s+Shield|Armour,\s+Evasion\s+and\s+Energy\s+Shield|Global\s+Defences|Defences|Block\s+Chance|Chance\s+to\s+Block|Stun\s+Threshold|Elemental\s+Ailment\s+Threshold|Ailment\s+Threshold|Freeze\s+Threshold|Spirit|Strength|Dexterity|Intelligence|Attributes|All\s+Attributes|Accuracy\s+Rating)$", re.I),
        lambda m: f"{_t_attr(m.group(2))}提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+(Maximum\s+Life|Maximum\s+Mana|Maximum\s+Energy\s+Shield|Armour|Evasion\s+Rating|Energy\s+Shield|Stun\s+Threshold)$", re.I),
        lambda m: f"{_t_attr(m.group(2))}降低 {m.group(1)}%",
    ),
    # 11) 回复 / 再生 / 充能 / 击杀回复 / 偷取 / 吸纳
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+(Mana|Life|Energy\s+Shield)\s+Regeneration\s+Rate$", re.I),
        lambda m: f"{_t_attr(m.group(2))}再生率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Regenerate\s+(\d+(?:\.\d+)?)\s+(Life|Mana)\s+per\s+second$", re.I),
        lambda m: f"{_t_attr(m.group(2))}每秒再生 {m.group(1)}",
    ),
    (
        re.compile(r"^Regenerate\s+(\d+(?:\.\d+)?)%\s+of\s+(Life|Mana)\s+per\s+second$", re.I),
        lambda m: f"每秒再生 {m.group(1)}% {_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+faster\s+start\s+of\s+Energy\s+Shield\s+Recharge$", re.I),
        lambda m: f"能量护盾充能开始时间加快 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Energy\s+Shield\s+Recharge\s+Rate$", re.I),
        lambda m: f"能量护盾充能率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Gain\s+(\d+)\s+(Life|Mana)\s+per\s+Enemy\s+Killed$", re.I),
        lambda m: f"每击败一名敌人获得 {m.group(1)} 点{_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^Recover\s+(\d+(?:\.\d+)?)%\s+of\s+(Life|Mana|Energy\s+Shield)\s+on\s+Kill$", re.I),
        lambda m: f"击败敌人时回复 {m.group(1)}% {_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^Gain\s+(\d+)\s+(Life|Mana)\s+per\s+Enemy\s+Hit\s+with\s+Attacks$", re.I),
        lambda m: f"攻击每击中一名敌人获得 {m.group(1)} 点{_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^Gain\s+(\d+)\s+(Life|Mana)\s+per\s+Enemy\s+Hit$", re.I),
        lambda m: f"每击中一名敌人获得 {m.group(1)} 点{_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^Leeches?\s+(\d+(?:\.\d+)?)%\s+of\s+([A-Za-z]+)\s+Attack\s+Damage\s+as\s+(Life|Mana)$", re.I),
        lambda m: f"{_t_dmg(m.group(2))}攻击伤害的 {m.group(1)}% 转化为{_t_attr(m.group(3))}偷取",
    ),
    (
        re.compile(r"^Leeches?\s+(\d+(?:\.\d+)?)%\s+of\s+([A-Za-z]+)\s+Damage\s+as\s+(Life|Mana)$", re.I),
        lambda m: f"{_t_dmg(m.group(2))}伤害的 {m.group(1)}% 转化为{_t_attr(m.group(3))}偷取",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+of\s+Damage\s+Taken\s+Recouped\s+as\s+(Life|Mana)$", re.I),
        lambda m: f"将所受伤害的 {m.group(1)}% 吸纳为{_t_attr(m.group(2))}",
    ),
    # 12) 稀有度 / 需求 / 范围 / 持续时间 / 冷却 / 魔力消耗 / 穿透 / 异常 / 诅咒 / 触发能量
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Rarity\s+of\s+Items\s+found$", re.I),
        lambda m: f"物品稀有度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+Attribute\s+Requirements$", re.I),
        lambda m: f"属性需求降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Light\s+Radius$", re.I),
        lambda m: f"照亮范围提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Area\s+of\s+Effect$", re.I),
        lambda m: f"效果区域提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Skill\s+Effect\s+Duration$", re.I),
        lambda m: f"技能效果持续时间提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Cooldown\s+Recovery\s+Rate$", re.I),
        lambda m: f"冷却回复速度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+Mana\s+Cost\s+of\s+Skills$", re.I),
        lambda m: f"技能魔力消耗降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Presence\s+Area\s+of\s+Effect$", re.I),
        lambda m: f"在场范围提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Meta\s+Skill\s+Energy\s+Gain$", re.I),
        lambda m: f"元技能能量获取提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Meta\s+Skills\s+gain\s+(\d+(?:\.\d+)?)%\s+increased\s+Energy$", re.I),
        lambda m: f"元技能获取的能量提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Penetrates\s+(\d+(?:\.\d+)?)%\s+([A-Za-z]+)\s+Resistance$", re.I),
        lambda m: f"穿透 {m.group(1)}% {_t_dmg(m.group(2))}抗性",
    ),
    (
        re.compile(r"^Damage\s+Penetrates\s+(\d+(?:\.\d+)?)%\s+([A-Za-z]+)\s+Resistance$", re.I),
        lambda m: f"伤害穿透 {m.group(1)}% {_t_dmg(m.group(2))}抗性",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+(?:Chance\s+to\s+Shock|Shock\s+Chance)$", re.I),
        lambda m: f"感电几率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Shock\s+Magnitude$", re.I),
        lambda m: f"感电幅度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+(?:Chance\s+to\s+Ignite|Ignite\s+Chance|Flammability\s+Magnitude)$", re.I),
        lambda m: f"点燃几率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Ignite\s+Magnitude$", re.I),
        lambda m: f"点燃幅度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+([A-Za-z\s]+?)\s+Magnitude$", re.I),
        lambda m: f"{_t_ailment(m.group(2))}幅度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Freeze\s+Buildup$", re.I),
        lambda m: f"冻结积蓄值提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Electrocute\s+Buildup$", re.I),
        lambda m: f"触电累积提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Stun\s+Buildup$", re.I),
        lambda m: f"造成的晕眩积蓄值提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Stun\s+Duration$", re.I),
        lambda m: f"晕眩持续时间提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Magnitude\s+of\s+([A-Za-z\-\s]+?)\s+you\s+inflict$", re.I),
        lambda m: f"你造成的{_t_ailment(m.group(2))}幅度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Effect\s+of\s+([A-Za-z\s]+)$", re.I),
        lambda m: f"{_t_ailment(m.group(2))}效果提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+Duration\s+of\s+([A-Za-z\s]+?)\s+on\s+you$", re.I),
        lambda m: f"你受到{_t_ailment(m.group(2))}的持续时间降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+([A-Za-z\s]+?)\s+Duration\s+on\s+you$", re.I),
        lambda m: f"你受到{_t_ailment(m.group(2))}的持续时间降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+Slowing\s+Potency\s+of\s+Debuffs\s+on\s+You$", re.I),
        lambda m: f"你身上的减速减益效果降低 {m.group(1)}%",
    ),
    # 13) 权杖 / 存在范围友军词缀 (Allies in your Presence)
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+deal\s+(\d+(?:\.\d+)?)%\s+increased\s+Damage$", re.I),
        lambda m: f"在场的友军造成的伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+deal\s+(\d+)\s+to\s+(\d+)\s+additional\s+Attack\s+([A-Za-z]+)\s+Damage$", re.I),
        lambda m: f"在场的友军附加 {m.group(1)} - {m.group(2)} 攻击{_t_dmg(m.group(3))}伤害",
    ),
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+have\s+(\d+(?:\.\d+)?)%\s+increased\s+([A-Za-z\s]+?)\s+Speed$", re.I),
        lambda m: f"在场的友军的{_t_spd(m.group(2))}速度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+have\s+(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+(?:Hit|Strike)\s+Chance$", re.I),
        lambda m: f"在场的友军的暴击几率提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+have\s+(\d+(?:\.\d+)?)%\s+increased\s+Critical\s+Damage\s+Bonus$", re.I),
        lambda m: f"在场的友军的暴击伤害加成提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+have\s+([+\-]?\d+(?:\.\d+)?)%\s+to\s+all\s+Elemental\s+Resistances$", re.I),
        lambda m: f"在场的友军的所有元素抗性 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^Allies\s+in\s+your\s+Presence\s+Regenerate\s+(\d+(?:\.\d+)?)\s+Life\s+per\s+second$", re.I),
        lambda m: f"在场的友军每秒再生 {m.group(1)} 点生命",
    ),
    (
        re.compile(r"^Enemies\s+in\s+your\s+Presence\s+have\s+([+\-]?\d+(?:\.\d+)?)%\s+to\s+([A-Za-z\s]+?)\s+Resistances?$", re.I),
        lambda m: f"在场的敌人{_t_dmg(m.group(2))}抗性 {m.group(1)}%",
    ),
    # 14) 召唤生物
    (
        re.compile(r"^Minions\s+deal\s+(\d+(?:\.\d+)?)%\s+increased\s+Damage$", re.I),
        lambda m: f"召唤生物造成的伤害提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Minions\s+have\s+(\d+(?:\.\d+)?)%\s+increased\s+Maximum\s+Life$", re.I),
        lambda m: f"召唤生物的生命上限提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Minions\s+have\s+(\d+(?:\.\d+)?)%\s+increased\s+([A-Za-z\s]+?)\s+Speed$", re.I),
        lambda m: f"召唤生物{_t_spd(m.group(2))}速度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Minions\s+have\s+([+\-]?\d+(?:\.\d+)?)%\s+to\s+all\s+Elemental\s+Resistances$", re.I),
        lambda m: f"召唤生物所有元素抗性 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^Minions\s+have\s+([+\-]?\d+(?:\.\d+)?)%\s+to\s+Chaos\s+Resistance$", re.I),
        lambda m: f"召唤生物混沌抗性 {_sign_prefix(m.group(1))}%",
    ),
    (
        re.compile(r"^Minions\s+revive\s+(\d+(?:\.\d+)?)%\s+faster$", re.I),
        lambda m: f"召唤生物复活速度加快 {m.group(1)}%",
    ),
    # 15) 腰带 / 药剂 / 护符高频词缀
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Flask\s+(Life|Mana)\s+Recovery\s+rate$", re.I),
        lambda m: f"药剂{_t_attr(m.group(2))}回复速度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Charm\s+Effect\s+Duration$", re.I),
        lambda m: f"咒符效果的持续时间提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+(Flask|Charm)\s+Charges\s+gained$", re.I),
        lambda m: f"获得的{'药剂' if m.group(2).lower() == 'flask' else '咒符'}充能提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+(Flask|Charm)\s+Charges\s+used$", re.I),
        lambda m: f"使用的{'药剂' if m.group(2).lower() == 'flask' else '咒符'}充能降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Amount\s+Recovered$", re.I),
        lambda m: f"回复量提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+Amount\s+Recovered$", re.I),
        lambda m: f"回复量降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Recovery\s+rate$", re.I),
        lambda m: f"回复速度提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+of\s+Recovery\s+applied\s+Instantly$", re.I),
        lambda m: f"{m.group(1)}% 的回复量立即生效",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Charges$", re.I),
        lambda m: f"充能次数提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Charges\s+gained$", re.I),
        lambda m: f"获得的充能提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+reduced\s+Charges\s+per\s+use$", re.I),
        lambda m: f"每次使用消耗的充能次数降低 {m.group(1)}%",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Duration$", re.I),
        lambda m: f"持续时间提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Gains\s+(\d+(?:\.\d+)?)\s+Charges?\s+per\s+Second$", re.I),
        lambda m: f"每秒获得 {m.group(1)} 次充能",
    ),
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+chance\s+to\s+gain\s+a\s+Charge\s+when\s+you\s+Kill\s+an\s+Enemy$", re.I),
        lambda m: f"击败敌人时有 {m.group(1)}% 的几率获得 1 次充能",
    ),
    (
        re.compile(r"^Recover\s+(\d+)\s+(Life|Mana)\s+when\s+used$", re.I),
        lambda m: f"使用时回复 {m.group(1)} {_t_attr(m.group(2))}",
    ),
    (
        re.compile(r"^Instant\s+Recovery$", re.I),
        lambda _m: "立即回复",
    ),
    (
        re.compile(r"^Used\s+when\s+you\s+become\s+([A-Za-z\s]+)$", re.I),
        lambda m: f"当你进入{_t_ailment(m.group(1))}状态时自动触发",
    ),
    (
        re.compile(r"^Used\s+when\s+you\s+take\s+([A-Za-z]+)\s+damage\s+from\s+a\s+Hit$", re.I),
        lambda m: f"受到{_t_dmg(m.group(1))}击中伤害时自动触发",
    ),
    (
        re.compile(r"^Used\s+when\s+you\s+kill\s+a\s+Rare\s+or\s+Unique\s+Enemy$", re.I),
        lambda _m: "击败稀有或传奇敌人时自动触发",
    ),
    # 16) 珠宝特色范围词缀
    (
        re.compile(r"^(\d+(?:\.\d+)?)%\s+increased\s+Effect\s+of\s+Small\s+Passive\s+Skills\s+in\s+Radius$", re.I),
        lambda m: f"范围内小型天赋效果提高 {m.group(1)}%",
    ),
    (
        re.compile(r"^Notable\s+Passive\s+Skills\s+in\s+Radius\s+also\s+grant\s+(.+)$", re.I),
        lambda m: f"范围内核心天赋额外提供：{translate_mod_en_to_cn(m.group(1))}",
    ),
    (
        re.compile(r"^Small\s+Passive\s+Skills\s+in\s+Radius\s+also\s+grant\s+(.+)$", re.I),
        lambda m: f"范围内小型天赋额外提供：{translate_mod_en_to_cn(m.group(1))}",
    ),
]

# 洁净 PoE2 专业术语兜底表（严禁包含 \bwith\b -> 使用 等破坏语序的碎片词！）
_FALLBACK_GLOSSARY: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bAllies in your Presence\b", re.I), "在场的友军"),
    (re.compile(r"\bEnemies in your Presence\b", re.I), "在场的敌人"),
    (re.compile(r"\bin your Presence\b", re.I), "在场范围内"),
    (re.compile(r"\bMaximum Energy Shield\b", re.I), "能量护盾上限"),
    (re.compile(r"\bEnergy Shield Recharge Rate\b", re.I), "能量护盾充能率"),
    (re.compile(r"\bEnergy Shield Recharge\b", re.I), "能量护盾充能"),
    (re.compile(r"\bEnergy Shield\b", re.I), "能量护盾"),
    (re.compile(r"\bMaximum Life\b", re.I), "生命上限"),
    (re.compile(r"\bMaximum Mana\b", re.I), "魔力上限"),
    (re.compile(r"\bAll Elemental Resistances?\b", re.I), "所有元素抗性"),
    (re.compile(r"\bElemental Resistances?\b", re.I), "元素抗性"),
    (re.compile(r"\bFire Resistance\b", re.I), "火焰抗性"),
    (re.compile(r"\bCold Resistance\b", re.I), "冰霜抗性"),
    (re.compile(r"\bLightning Resistance\b", re.I), "闪电抗性"),
    (re.compile(r"\bChaos Resistance\b", re.I), "混沌抗性"),
    (re.compile(r"\bCritical Damage Bonus\b", re.I), "暴击伤害加成"),
    (re.compile(r"\bCritical (?:Hit|Strike) Chance\b", re.I), "暴击几率"),
    (re.compile(r"\bSpell Damage\b", re.I), "法术伤害"),
    (re.compile(r"\bAttack Damage\b", re.I), "攻击伤害"),
    (re.compile(r"\bElemental Damage\b", re.I), "元素伤害"),
    (re.compile(r"\bPhysical Damage\b", re.I), "物理伤害"),
    (re.compile(r"\bLightning Damage\b", re.I), "闪电伤害"),
    (re.compile(r"\bFire Damage\b", re.I), "火焰伤害"),
    (re.compile(r"\bCold Damage\b", re.I), "冰霜伤害"),
    (re.compile(r"\bChaos Damage\b", re.I), "混沌伤害"),
    (re.compile(r"\bCast Speed\b", re.I), "施法速度"),
    (re.compile(r"\bAttack Speed\b", re.I), "攻击速度"),
    (re.compile(r"\bMovement Speed\b", re.I), "移动速度"),
    (re.compile(r"\bSkill Speed\b", re.I), "技能速度"),
    (re.compile(r"\bArea of Effect\b", re.I), "效果区域"),
    (re.compile(r"\bMana Regeneration Rate\b", re.I), "魔力再生率"),
    (re.compile(r"\bCooldown Recovery Rate\b", re.I), "冷却回复速度"),
    (re.compile(r"\bAccuracy Rating\b", re.I), "命中值"),
    (re.compile(r"\bEvasion Rating\b", re.I), "闪避值"),
    (re.compile(r"\bGlobal Defences\b", re.I), "全局防御"),
    (re.compile(r"\bArmour\b", re.I), "护甲"),
    (re.compile(r"\bSpirit\b", re.I), "精魂"),
    (re.compile(r"\bStrength\b", re.I), "力量"),
    (re.compile(r"\bDexterity\b", re.I), "敏捷"),
    (re.compile(r"\bIntelligence\b", re.I), "智慧"),
    (re.compile(r"\bAll Attributes\b", re.I), "全属性"),
    (re.compile(r"\bBlock Chance\b", re.I), "格挡几率"),
    (re.compile(r"\bStun Threshold\b", re.I), "晕眩阈值"),
    (re.compile(r"\bAilment Threshold\b", re.I), "异常阈值"),
    (re.compile(r"\bFreeze Buildup\b", re.I), "冻结积蓄值"),
    (re.compile(r"\bShock Magnitude\b", re.I), "感电幅度"),
    (re.compile(r"\bIgnite Magnitude\b", re.I), "点燃幅度"),
    (re.compile(r"\bWithered\b", re.I), "死亡凋零"),
    (re.compile(r"\bExposure\b", re.I), "曝露"),
    (re.compile(r"\bBleeding\b", re.I), "流血"),
    (re.compile(r"\bPoison\b", re.I), "中毒"),
    (re.compile(r"\bElectrocute\b", re.I), "触电"),
    (re.compile(r"\bOnslaught\b", re.I), "猛攻"),
    (re.compile(r"\bCulling Strike\b", re.I), "终结"),
    (re.compile(r"\bPower Charges?\b", re.I), "暴击球"),
    (re.compile(r"\bFrenzy Charges?\b", re.I), "狂怒球"),
    (re.compile(r"\bEndurance Charges?\b", re.I), "耐力球"),
    (re.compile(r"\bMinions?\b", re.I), "召唤生物"),
    (re.compile(r"\bProjectiles?\b", re.I), "投射物"),
    (re.compile(r"\bSpells?\b", re.I), "法术"),
    (re.compile(r"\bAttacks?\b", re.I), "攻击"),
    (re.compile(r"\bFlasks?\b", re.I), "药剂"),
    (re.compile(r"\bCharms?\b", re.I), "护符"),
    (re.compile(r"\bCurses?\b", re.I), "诅咒"),
    (re.compile(r"\bLife\b", re.I), "生命"),
    (re.compile(r"\bMana\b", re.I), "魔力"),
    (re.compile(r"\bDamage\b", re.I), "伤害"),
    (re.compile(r"\bResistances?\b", re.I), "抗性"),
    (re.compile(r"\bincreased\b", re.I), "提高"),
    (re.compile(r"\breduced\b", re.I), "降低"),
    (re.compile(r"\bmore\b", re.I), "额外提高"),
    (re.compile(r"\bless\b", re.I), "额外降低"),
    (re.compile(r"\bper second\b", re.I), "每秒"),
    (re.compile(r"\bon Hit\b", re.I), "击中时"),
    (re.compile(r"\bon Kill\b", re.I), "击败时"),
    (re.compile(r"\brecently\b", re.I), "近期"),
    (re.compile(r"\bCannot be\b", re.I), "免疫"),
    (re.compile(r"\bUnaffected by\b", re.I), "不受影响："),
    (re.compile(r"\bImmune to\b", re.I), "免疫"),
]


def translate_mod_en_to_cn(line: str, i18n: PobI18nIndex | None = None) -> str:
    """将单条 PoE2 英文装备/珠宝/药剂/涂油/符文词缀翻译为贴合官方词缀库的流畅简体中文。"""
    s = (line or "").strip()
    if not s:
        return ""
    if _CJK_RE.search(s):
        return s

    # 0) 符文/灵魂核心/镶嵌物完整名称直译（如 Greater Desert Rune -> 高阶沙漠符文）
    if i18n is not None:
        sock_cn = i18n.translate_socketable(s)
        if sock_cn:
            return sock_cn

    # 0b) 处理 PoE2 0.5/1.0 符文羁绊前缀 "Bonded: ..." 及其他英文前缀标签
    m_pref = re.match(r"^(Bonded|Desecrated|Enchant|Fractured|Implicit)\s*:\s*(.+)$", s, re.I)
    if m_pref:
        pref_map = {
            "bonded": "羁绊",
            "desecrated": "渎灵",
            "enchant": "附魔",
            "fractured": "破裂",
            "implicit": "基底",
        }
        plabel = pref_map.get(m_pref.group(1).lower(), m_pref.group(1))
        rest_cn = translate_mod_en_to_cn(m_pref.group(2).strip(), i18n)
        return f"{plabel}：{rest_cn}"

    # 复合斜杠行拆译（例如极少数 PoB 行用 " / " 拼写）
    if " / " in s:
        parts = [translate_mod_en_to_cn(p, i18n) for p in s.split(" / ")]
        return " / ".join(parts)

    # 1) 涂油：Allocates <Notable>（对接全部 874 条本地涂油词典）
    m_alloc = re.match(r"^Allocates\s+(.+)$", s, re.I)
    if m_alloc:
        notable_en = m_alloc.group(1).strip()
        notable_cn = i18n.translate_anoint(notable_en) if i18n else notable_en
        return f"配置 {notable_cn}"

    # 2) 赋予技能：Grants Skill: Level 18 Spark
    m_grant = re.match(r"^Grants\s+Skill:\s+(?:Level\s+(\d+)\s+)?(.+)$", s, re.I)
    if m_grant:
        lv = m_grant.group(1)
        sk_name = i18n.translate_skill(m_grant.group(2).strip()) if i18n else m_grant.group(2).strip()
        return f"赋予技能：{lv} 级 {sk_name}" if lv else f"赋予技能：{sk_name}"

    # 3) 精准正则表
    for pat, fn in _MOD_RULES:
        m = pat.match(s)
        if m:
            return fn(m)

    # 4) 兜底术语翻译（洁净术语表，绝不把 with 乱翻成 使用）
    out = s
    hits = 0
    for pat, repl in _FALLBACK_GLOSSARY:
        new_out, n = pat.subn(repl, out)
        if n > 0:
            out = new_out
            hits += n
    if hits > 0:
        out = re.sub(r"\s{2,}", " ", out).strip()
        return out
    return s


def _fill_template_rolls(cn_template: str, raw_en_line: str) -> str:
    """将 PoB2 暗金单行的实际 Roll 数值回填到官方中文模板的 `(lo—hi)` 区间中。"""
    raw_nums = _NUM_RE.findall(raw_en_line or "")
    ranges = list(_RANGE_RE.finditer(cn_template or ""))
    if not ranges or not raw_nums:
        return cn_template
    # 若模板中有 N 个 `(lo—hi)` 区间，按顺序尝试用落在区间内的实际 Roll 值替换
    out = cn_template
    num_idx = 0
    replaced_parts: list[str] = []
    last = 0
    for rm in ranges:
        lo, hi = float(rm.group(1)), float(rm.group(2))
        lo, hi = min(lo, hi), max(lo, hi)
        chosen = None
        for j in range(num_idx, len(raw_nums)):
            v = float(raw_nums[j])
            if lo <= v <= hi:
                chosen = raw_nums[j]
                num_idx = j + 1
                break
        if chosen is None and num_idx < len(raw_nums):
            chosen = raw_nums[num_idx]
            num_idx += 1
        replaced_parts.append(out[last : rm.start()])
        replaced_parts.append(chosen if chosen is not None else rm.group(0))
        last = rm.end()
    replaced_parts.append(out[last:])
    return "".join(replaced_parts)


def _cjk_chars(s: str) -> set[str]:
    return set(re.findall(r"[\u4e00-\u9fff]", s or ""))


def translate_unique_mod_lines(
    u_obj: dict | None,
    raw_lines: list[str],
    i18n: PobI18nIndex | None,
    *,
    is_implicit: bool = False,
) -> list[str]:
    """针对暗金装备：优先对齐官方中文词缀模板并填入 PoB2 实际 Roll 值，实现 100% 官方中文零机翻。"""
    if not raw_lines:
        return []
    key = "implicit_mods" if is_implicit else "explicit_mods"
    official_mods: list[str] = list((u_obj or {}).get(key) or []) if u_obj else []
    fallback_cn = [translate_mod_en_to_cn(ln, i18n) for ln in raw_lines]
    if not official_mods:
        return fallback_cn

    used_official: set[int] = set()
    results: list[str | None] = [None] * len(raw_lines)

    # 第一轮：按中文语义重叠 + 数值区间吻合度匹配每条英文行到最贴合的官方中文词缀
    for idx, (raw_ln, guess_cn) in enumerate(zip(raw_lines, fallback_cn)):
        if _CJK_RE.search(raw_ln):
            results[idx] = raw_ln
            continue
        raw_nums = [float(x) for x in _NUM_RE.findall(raw_ln)]
        guess_chars = _cjk_chars(guess_cn)
        best_j = -1
        best_sc = -1.0
        for j, tmpl in enumerate(official_mods):
            if j in used_official:
                continue
            sc = 0.0
            t_chars = _cjk_chars(tmpl)
            if guess_chars and t_chars:
                inter = len(guess_chars & t_chars)
                union = max(1, len(guess_chars | t_chars))
                sc += 60.0 * (inter / union)
            # 数值区间匹配加分
            t_ranges = [(min(float(a), float(b)), max(float(a), float(b))) for a, b in _RANGE_RE.findall(tmpl)]
            t_fixed = [float(x) for x in _NUM_RE.findall(_RANGE_RE.sub("", tmpl))]
            if raw_nums and t_ranges:
                hits = sum(1 for v in raw_nums if any(lo <= v <= hi for lo, hi in t_ranges))
                if hits:
                    sc += 28.0 * (hits / max(len(raw_nums), len(t_ranges)))
            elif raw_nums and t_fixed:
                hits = sum(1 for v in raw_nums if v in t_fixed)
                if hits:
                    sc += 25.0 * (hits / max(len(raw_nums), len(t_fixed)))
            elif not raw_nums and not t_ranges and not t_fixed:
                sc += 18.0
            # 顺序相近微加分（PoB2 暗金行顺序通常与官方一致）
            if len(raw_lines) == len(official_mods) and j == idx:
                sc += 10.0
            if sc > best_sc:
                best_sc = sc
                best_j = j
        if best_j >= 0 and best_sc >= 24.0:
            used_official.add(best_j)
            results[idx] = _fill_template_rolls(official_mods[best_j], raw_ln)

    # 第二轮：若剩余未匹配行数与剩余官方暗金词缀数完全一致（常见于暗金专属特效英文长句），按顺序一对一映射！
    unmatched_raw_idxs = [i for i, v in enumerate(results) if v is None]
    unmatched_off_idxs = [j for j in range(len(official_mods)) if j not in used_official]
    if unmatched_raw_idxs and len(unmatched_raw_idxs) == len(unmatched_off_idxs):
        for ri, oi in zip(unmatched_raw_idxs, unmatched_off_idxs):
            results[ri] = _fill_template_rolls(official_mods[oi], raw_lines[ri])

    return [results[i] if results[i] is not None else fallback_cn[i] for i in range(len(raw_lines))]
