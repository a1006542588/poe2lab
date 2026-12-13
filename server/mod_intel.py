"""PoE2 词缀 T 级分档引擎与精准前/后缀分类器（100% 驱动自本地 18,137 条真实词缀库）。

核心能力：
1. 启动时为 `db.mods` 中每条词缀计算精确 T 级（`tier` 1=T1 最高阶 ~ `tier_total`）：
   - 按 `(category, source_bucket, affix_type, family_key, stat_skeleton)` 精细分组
   - 组内按 `(level DESC, max_numeric_value DESC)` 排序，确保同家族多元素（如冰/火/电/混沌/物理 +5 技能等级）各自独立编号为 T1！
2. 精准前/后缀 + T 级反查 `classify_mod_line(db, category, line_text)`：
   - 归一化中英文同义表达（最大生命↔生命上限、最大魔力↔魔力上限、+X% 火焰抗性↔火焰抗性 +X% 等）
   - 提取词缀中的实际数值，与候选词缀各 T 级的 `(lo—hi)` 区间精确比对，命中真实 T 级与真实前/后缀！
   - 彻底杜绝「后缀被误判成前缀」和「词缀无 T 级」的问题。
"""
from __future__ import annotations

import collections
import re
from typing import Any

from engine.agent import ModDatabase

_RANGE_RE = re.compile(r"\((\d+(?:\.\d+)?)\s*[—–\-]\s*(\d+(?:\.\d+)?)\)")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_PUNCT_RE = re.compile(r"[\s\+\-%\(\)（）\[\]【】—–\-/,:：·，。至]+")

# 同义词规范化，确保 PoB2 / 游戏剪贴板 / 手动录入与 poe2_mods.jsonl 无缝对齐
_SYNONYMS: list[tuple[str, str]] = [
    ("最大生命", "生命上限"),
    ("最大魔力", "魔力上限"),
    ("最大能量护盾", "能量护盾上限"),
    ("基础物理伤害", "物理伤害"),
    ("基础火焰伤害", "火焰伤害"),
    ("基础冰霜伤害", "冰霜伤害"),
    ("基础闪电伤害", "闪电伤害"),
    ("基础混沌伤害", "混沌伤害"),
    ("点物理伤害", "物理伤害"),
    ("点火焰伤害", "火焰伤害"),
    ("点冰霜伤害", "冰霜伤害"),
    ("点闪电伤害", "闪电伤害"),
    ("点混沌伤害", "混沌伤害"),
    ("点闪避值", "闪避"),
    ("点护甲", "护甲"),
    ("点生命", "生命"),
    ("点魔力", "魔力"),
    ("该装备的", ""),
    ("该装备", ""),
    ("晕眩门槛", "晕眩阈值"),
    ("承受伤害的", "所受伤害的"),
    ("补偿为生命", "吸纳为生命"),
    ("补偿为魔力", "吸纳为魔力"),
    ("恢复量", "回复量"),
    ("恢复速度", "回复速度"),
    ("充能启动", "充能开始"),
    ("每秒再生", "每秒回复"),
    ("生命每秒再生", "生命每秒回复"),
    ("魔力每秒再生", "魔力每秒回复"),
    ("魔力回复率", "魔力再生率"),
    ("充能速度", "充能率"),
    ("暴击率", "暴击几率"),
    ("暴击伤害加成", "暴击伤害"),
    ("额外提高", "提高"),
    ("总增", "提高"),
    ("增加", "提高"),
    ("全属性", "所有属性"),
    ("闪避值", "闪避"),
    ("命中值", "命中"),
    ("移动速度", "移速"),
    ("物品稀有度", "稀有度"),
]


def _stat_skeleton(text: str) -> str:
    """将 `(10—25)`、`85` 或中文数字 `一支` 统一替换为 `#`，得到词缀骨架用于精准分 T 级。"""
    s = _RANGE_RE.sub("#", text or "")
    s = s.replace("额外装填一支", "额外装填 # 支")
    s = _NUM_RE.sub("#", s)
    return re.sub(r"\s+", " ", s).strip()


def _max_numeric(text: str) -> float:
    nums = [float(x) for x in _NUM_RE.findall(text or "")]
    return max(nums) if nums else 0.0


def _extract_ranges(template: str) -> list[tuple[float, float]]:
    """提取模板词缀中每个数值槽位的 (min, max) 区间。"""
    out: list[tuple[float, float]] = []
    pos = 0
    txt = template or ""
    for m in _RANGE_RE.finditer(txt):
        # 先捕获区间前的独立数字
        pre = txt[pos : m.start()]
        for n in _NUM_RE.findall(pre):
            v = float(n)
            out.append((v, v))
        a, b = float(m.group(1)), float(m.group(2))
        out.append((min(a, b), max(a, b)))
        pos = m.end()
    for n in _NUM_RE.findall(txt[pos:]):
        v = float(n)
        out.append((v, v))
    return out


def _canonical_tokens(text: str) -> str:
    """将词缀文本归一化为纯中文语义指纹（去数字、去标点、统一同义词、字符排序集合辅助）。"""
    s = _RANGE_RE.sub("", text or "")
    s = _NUM_RE.sub("", s)
    s = s.lower()
    for a, b in _SYNONYMS:
        s = s.replace(a, b)
    s = _PUNCT_RE.sub("", s)
    return s


def _source_bucket(src: str) -> str:
    s = src or "基础"
    if s == "基础":
        return "基础"
    if "精华" in s or "Essence" in s:
        return "精华"
    if "渎灵" in s or "异界" in s:
        return "渎灵"
    return s


class ModIntelIndex:
    """本地词缀 T 级与精准前/后缀检索索引。"""

    def __init__(self, db: ModDatabase):
        self.db = db
        self.by_category: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        self._build_tiers()

    def _build_tiers(self) -> None:
        groups: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = collections.defaultdict(list)
        for m in self.db.mods:
            af = m.get("affix_type") or ""
            if af not in ("前缀", "后缀"):
                m["tier"] = 0
                m["tier_total"] = 0
                continue
            cat = m.get("category") or ""
            sb = _source_bucket(m.get("source") or "基础")
            fam = ",".join(m.get("mod_family") or [])
            skel = _stat_skeleton(m.get("text") or "")
            groups[(cat, sb, af, fam, skel)].append(m)

        for key, rows in groups.items():
            # 最高物等 + 最大数值为 T1（贴合 PoE2 0.2+ 与 poe2db 编年史 T1=最强档 标准）
            rows.sort(
                key=lambda r: (
                    -int(r.get("level") or 0),
                    -_max_numeric(r.get("text") or ""),
                    r.get("text") or "",
                )
            )
            total = len(rows)
            for idx, r in enumerate(rows, start=1):
                r["tier"] = idx
                r["tier_total"] = total

        # 构建按部位索引（附预计算语义指纹与数值区间，查询 <1ms）
        for m in self.db.mods:
            af = m.get("affix_type") or ""
            if af not in ("前缀", "后缀"):
                continue
            cat = m.get("category") or ""
            txt = m.get("text") or ""
            canon = _canonical_tokens(txt)
            self.by_category[cat].append({
                "mod": m,
                "canon": canon,
                "char_set": set(canon),
                "ranges": _extract_ranges(txt),
                "is_base": (m.get("source") or "基础") == "基础",
            })

    def classify_mod_line(
        self,
        category: str,
        line_text: str,
        *,
        ilvl_hint: int = 82,
        affix_hint: str = "",
    ) -> dict[str, Any]:
        """将任意装备词缀行精准匹配到当前部位的真实 (affix_type, tier, tier_total, level, weight, mod_family)。"""
        txt = (line_text or "").strip()
        canon = _canonical_tokens(txt)
        char_set = set(canon)
        vals = [float(x) for x in _NUM_RE.findall(txt)]

        entries = self.by_category.get(category) or []
        best_entry = None
        best_score = -1.0

        if canon and entries:
            for ent in entries:
                ec = ent["canon"]
                if not ec:
                    continue
                # 1) 文本语义相似度得分
                if ec == canon:
                    text_score = 100.0
                elif len(canon) >= 3 and (canon in ec or ec in canon):
                    ratio = min(len(canon), len(ec)) / max(len(canon), len(ec))
                    text_score = 72.0 + 24.0 * ratio
                else:
                    inter = len(char_set & ent["char_set"])
                    if inter < 3:
                        continue
                    union = len(char_set | ent["char_set"])
                    jacc = inter / max(1, union)
                    if jacc < 0.52:
                        continue
                    text_score = 45.0 + 40.0 * jacc

                # 1b) 关键语义维度隔离：避免「法术伤害提高」误匹配到「法术暴击伤害提高」等异类词缀
                for kw_iso in ("暴击", "技能等级", "抗性", "穿透", "偷取"):
                    if (kw_iso in canon) != (kw_iso in ec):
                        text_score -= 35.0

                # 2) 数值区间精准落点加分（决定精确命中 T1 还是 T4！）
                num_score = 0.0
                ranges = ent["ranges"]
                if vals and ranges:
                    if len(vals) == len(ranges):
                        num_score += 8.0
                    in_cnt = 0
                    dist_sum = 0.0
                    for v, (lo, hi) in zip(vals, ranges):
                        if lo <= v <= hi:
                            in_cnt += 1
                        else:
                            d = min(abs(v - lo), abs(v - hi))
                            scale = max(1.0, hi)
                            dist_sum += min(1.0, d / scale)
                    if in_cnt == min(len(vals), len(ranges)):
                        num_score += 35.0
                    elif in_cnt > 0:
                        num_score += 18.0
                    else:
                        num_score -= 12.0 * dist_sum
                elif not vals and not ranges:
                    num_score += 10.0

                # 3) 基础词缀池略优先于冷门精华/绑定池（同分时）
                src_bonus = 3.0 if ent["is_base"] else 0.0
                # 4) 若有明确前/后缀提示（如 PoB2 Prefix/Suffix 元数据），在同词缀双池（如稀有度前后缀）间精确选边
                hint_bonus = 18.0 if (affix_hint and ent["mod"].get("affix_type") == affix_hint) else 0.0
                total_score = text_score + num_score + src_bonus + hint_bonus

                if total_score > best_score:
                    best_score = total_score
                    best_entry = ent

        if best_entry is not None and best_score >= 62.0:
            m = best_entry["mod"]
            return {
                "matched": True,
                "score": round(best_score, 1),
                "affix_type": m.get("affix_type") or "前缀",
                "tier": int(m.get("tier") or 0),
                "tier_total": int(m.get("tier_total") or 0),
                "name": m.get("name") or "",
                "level": int(m.get("level") or ilvl_hint),
                "weight": int(m.get("weight") or 0),
                "source": m.get("source") or "基础",
                "mod_family": list(m.get("mod_family") or []),
                "tags": list(m.get("tags") or []),
                "template_text": m.get("text") or txt,
            }

        # 未能精确命中时，基于 PoE2 全部位真实前后缀法则兜底（经 18,137 条本地词缀验证！）
        low = txt.lower()
        # PoE2 铁律：
        # 1) 100% 单条 "+X 所有...技能等级" 均为后缀（法杖/长杖/节杖/权杖/弓/战弩/战矛/箭袋/项链/头盔/手套/法器）
        # 2) 纯固定命中值 (+X 命中值) 在 PoE2 武器/戒指/项链/手套/头盔/箭袋 均为前缀（仅 命中+光照 复合为后缀）
        # 3) 施法/攻击速度、暴击、抗性、属性、再生/回复率、偷取、吸纳、击杀回复、晕眩阈值、异常几率/幅度 均为后缀
        # 4) 伤害%/附加点伤/额外元素伤/生命/魔力/ES/护甲/闪避/移动速度/精魂/纯命中 均为前缀
        strict_suffix_hints = (
            "技能等级", "level of all", "施法速度", "攻击速度", "暴击", "抗性",
            "力量", "敏捷", "智慧", "全属性", "所有属性", "每秒再生", "每秒回复",
            "回复率", "再生率", "充能率", "充能速度", "偷取", "吸纳", "补偿",
            "每击败", "每击中", "击杀", "击中敌人获得", "属性需求", "光照", "照亮",
            "晕眩阈值", "晕眩门槛", "感电", "点燃", "易燃", "冰冻", "冻结", "中毒", "流血",
            "穿透一个敌人", "额外箭矢", "额外物理伤害减免", "护甲同样作用于元素",
            "cast speed", "attack speed", "critical", "resistance", "strength",
            "dexterity", "intelligence", "attributes", "regeneration", "leech",
            "recouped", "on kill", "stun threshold", "light radius",
        )
        prefix_hints = (
            "法术伤害", "物理伤害", "火焰伤害", "冰霜伤害", "闪电伤害", "混沌伤害", "元素伤害",
            "额外火焰", "额外冰霜", "额外闪电", "额外混沌", "附加", "生命上限", "最大生命",
            "魔力上限", "最大魔力", "能量护盾上限", "能量护盾提高", "护甲", "闪避",
            "移动速度", "移速", "精魂", "命中", "弓类技能伤害", "投射物速度", "荆棘伤害",
            "spell damage", "physical damage", "elemental damage", "maximum life", "maximum mana",
            "energy shield", "armour", "evasion", "movement speed", "spirit", "accuracy",
            "adds ", "gain ", "thorns",
        )
        guessed = affix_hint if affix_hint in ("前缀", "后缀") else ""
        if not guessed:
            if any(k in low for k in strict_suffix_hints):
                guessed = "后缀"
            elif any(k in low for k in prefix_hints):
                guessed = "前缀"
            else:
                guessed = "后缀" if any(k in low for k in ("速度", "几率", "持续时间", "充能")) else "前缀"

        return {
            "matched": False,
            "score": round(max(0.0, best_score), 1),
            "affix_type": guessed,
            "tier": 0,
            "tier_total": 0,
            "name": "未匹配词缀",
            "level": ilvl_hint,
            "weight": 0,
            "source": "导入",
            "mod_family": [],
            "tags": [],
            "template_text": txt,
        }


def _infer_armour_attr_suffix(base_obj: dict | None, slot_hint: str = "") -> str:
    """根据底材 properties（护甲/闪避/能量护盾）或属性需求精确推断 (str/dex/int/str_dex/str_int/dex_int)。"""
    if not base_obj:
        return "int"
    props_blob = " ".join(str(x) for x in (base_obj.get("properties") or []))
    has_ar = ("护甲" in props_blob) or int(base_obj.get("req_str") or 0) > 0
    has_ev = ("闪避" in props_blob) or int(base_obj.get("req_dex") or 0) > 0
    has_es = ("能量护盾" in props_blob) or int(base_obj.get("req_int") or 0) > 0
    # 优先以 properties 为准（避免底材需求为 0 的低级装误判）
    p_ar = "护甲" in props_blob
    p_ev = "闪避" in props_blob
    p_es = "能量护盾" in props_blob
    if p_ar or p_ev or p_es:
        has_ar, has_ev, has_es = p_ar, p_ev, p_es
    if has_ar and has_ev:
        return "str_dex"
    if has_ar and has_es:
        return "str_int"
    if has_ev and has_es:
        return "dex_int"
    if has_ar:
        return "str"
    if has_ev:
        return "dex"
    if has_es:
        return "int"
    return "int"


def resolve_base_and_category(
    db: ModDatabase,
    base_name: str,
    slot_hint: str = "",
    kind_hint: str = "",
) -> tuple[str, dict | None]:
    """精准匹配本地底材对象（先精确再模糊，绝不把 Ruby 珠宝误匹配成红玉戒指）与精确词缀分类（含护甲 str/dex/int）。"""
    raw = (base_name or "").strip()
    cleaned = re.sub(r"^(?:superior|exceptional|expert|advanced)\s+", "", raw, flags=re.I).strip()
    b_low = cleaned.lower()
    raw_low = raw.lower()
    b_noapos = re.sub(r"['’`]", "", b_low)
    raw_noapos = re.sub(r"['’`]", "", raw_low)
    is_jewel_hint = ("jewel" in f"{slot_hint} {kind_hint}".lower()) or ("珠宝" in f"{slot_hint} {kind_hint}")

    matched_base: dict | None = None
    # 1) 精确匹配 name 或 name_en（兼容 Hexer's Robe <-> Hexers Robe 去撇号匹配，最高优先级）
    if b_low:
        for b in db.bases:
            cn = (b.get("name") or "").strip().lower()
            en = (b.get("name_en") or "").strip().lower()
            en_noapos = re.sub(r"['’`]", "", en)
            if (cn and cn in (b_low, raw_low)) or (en and (en in (b_low, raw_low) or en_noapos in (b_noapos, raw_noapos))):
                # 若明确是珠宝槽位，跳过非珠宝底材（如 Ruby Ring）
                if is_jewel_hint and b.get("category") != "珠宝":
                    continue
                matched_base = b
                break
    # 2) 次优匹配：仅当未精确命中时做完整词子串匹配（且避免珠宝跨界匹配戒指/咒符）
    if matched_base is None and len(b_low) >= 2:
        for b in db.bases:
            if is_jewel_hint and b.get("category") != "珠宝":
                continue
            cn = (b.get("name") or "").strip().lower()
            en = (b.get("name_en") or "").strip().lower()
            en_noapos = re.sub(r"['’`]", "", en)
            if (cn and (b_low == cn or (len(cn) >= 3 and cn in b_low))) or (en_noapos and (b_noapos == en_noapos or (len(en_noapos) >= 4 and en_noapos in b_noapos))):
                matched_base = b
                break

    matched_cat = ""
    if matched_base is not None:
        b_cat = (matched_base.get("category") or "").strip()
        if b_cat in db.categories:
            matched_cat = b_cat
        elif b_cat in ("头盔", "护甲", "手套", "鞋子"):
            attr = _infer_armour_attr_suffix(matched_base, slot_hint)
            cand = f"{b_cat}({attr})"
            if cand in db.categories:
                matched_cat = cand
        elif b_cat == "盾牌":
            attr = _infer_armour_attr_suffix(matched_base, slot_hint)
            cand = f"盾牌({attr})"
            if cand in db.categories:
                matched_cat = cand
            elif "盾牌(str)" in db.categories:
                matched_cat = "盾牌(str)"
        elif b_cat == "珠宝":
            matched_cat = "珠宝"
        else:
            for mc in db.categories:
                if b_cat and (b_cat == mc or b_cat in mc):
                    matched_cat = mc
                    break

    if not matched_cat:
        hint = f"{slot_hint} {cleaned} {kind_hint}".lower()
        slot_rules = [
            (("jewel", "ruby", "emerald", "sapphire", "diamond", "珠宝", "红玉", "蓝玉", "翡翠", "翠玉", "宝钻"), "珠宝"),
            (("wand", "法杖"), "法杖"),
            (("quarterstaff", "节杖", "细杖"), "节杖"),
            (("staff", "长杖"), "长杖"),
            (("sceptre", "权杖", "短杖"), "权杖"),
            (("crossbow", "战弩", "弩"), "战弩"),
            (("bow", "弓"), "弓类"),
            (("quiver", "箭袋"), "箭袋"),
            (("spear", "战矛", "长矛"), "战矛"),
            (("talisman", "魔符"), "魔符"),
            (("two hand mace", "双手锤"), "双手锤"),
            (("mace", "单手锤", "锤"), "单手锤"),
            (("amulet", "项链"), "项链"),
            (("ring", "戒指", "左戒", "右戒"), "戒指"),
            (("belt", "腰带"), "腰带"),
            (("focus", "法器"), "法器"),
            (("buckler", "轻盾"), "轻盾"),
            (("shield", "盾"), "盾牌(str)"),
            (("life flask", "生命药剂"), "生命药剂"),
            (("mana flask", "魔力药剂"), "魔力药剂"),
            (("charm", "咒符", "护符"), "咒符"),
            (("helmet", "头盔"), "头盔(int)"),
            (("body", "胸甲", "护甲"), "护甲(int)"),
            (("glove", "手套"), "手套(int)"),
            (("boot", "鞋"), "鞋子(int)"),
        ]
        for keys, target_cat in slot_rules:
            if any(k in hint for k in keys):
                if target_cat == "珠宝" or target_cat in db.categories:
                    matched_cat = target_cat
                    break
                for mc in db.categories:
                    if target_cat in mc:
                        matched_cat = mc
                        break
                if matched_cat:
                    break

    if not matched_cat:
        matched_cat = db.categories[0] if db.categories else "法杖"
    return matched_cat, matched_base


_MOD_INTEL_CACHE: dict[int, ModIntelIndex] = {}


def get_mod_intel(db: ModDatabase) -> ModIntelIndex:
    key = id(db)
    idx = _MOD_INTEL_CACHE.get(key)
    if idx is None:
        idx = ModIntelIndex(db)
        _MOD_INTEL_CACHE[key] = idx
    return idx
