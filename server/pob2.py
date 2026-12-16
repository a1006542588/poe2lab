"""Path of Building 2 (PoB2) 分享码与 pobb.in 全角色双向导入/导出解析器 v3.1。

支持完整解析 PoB2 XML（MIT 开源协议，兼容 PathOfBuilding-PoE2）：
- 天赋树 `<Tree><Spec nodes="..." classId="..." ascendClassId="...">`（直接对齐本地 GGG 数字节点 ID）
- 穿戴装备 `<Items><Item>` & `<Slot>`（自动识别稀有度/基底/物等/品质/插槽/腐化/基底词缀/显性词缀/破裂/符文）
- 天赋盘镶嵌珠宝 `<Tree><Spec><Sockets><Socket nodeId="..." itemId="..."/>` 与 `<Slot name="Jewel ...">`
- 药剂与护符（Flasks / Charms）
- 技能连法 `<Skills><SkillSet><Skill><Gem>`（区分主动/辅助、等级、品质、槽位）
- 角色面板统计 `<Build><PlayerStat>`（DPS/生命/护盾/抗性/精魂）与构筑笔记 `<Notes>`
"""
from __future__ import annotations

import base64
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from typing import Any

from engine.agent import ModDatabase
from server.mod_intel import get_mod_intel, resolve_base_and_category
from server.pob_i18n import (
    PobI18nIndex,
    get_pob_i18n,
    translate_mod_en_to_cn,
    translate_unique_mod_lines,
)

_POB_CLASS_MAP: dict[str, str] = {
    "0": "战士",
    "1": "女巫",
    "2": "游侠",
    "3": "决斗者",
    "4": "暗影",
    "5": "德鲁伊",
    "6": "战士",
    "7": "魔巫",
    "8": "女猎手",
    "9": "佣兵",
    "10": "行者",
    "11": "德鲁伊",
    "ranger": "游侠",
    "witch": "女巫",
    "sorceress": "魔巫",
    "warrior": "战士",
    "marauder": "战士",
    "mercenary": "佣兵",
    "monk": "行者",
    "武僧": "行者",
    "野蛮人": "战士",
    "圣堂武僧": "德鲁伊",
    "huntress": "女猎手",
    "druid": "德鲁伊",
    "templar": "德鲁伊",
    "duelist": "决斗者",
    "shadow": "暗影",
}

_CN_TO_POB_CLASS: dict[str, str] = {
    "魔巫": "Sorceress",
    "女巫": "Witch",
    "游侠": "Ranger",
    "女猎手": "Huntress",
    "佣兵": "Mercenary",
    "决斗者": "Duelist",
    "战士": "Warrior",
    "野蛮人": "Warrior",
    "行者": "Monk",
    "武僧": "Monk",
    "暗影": "Shadow",
    "德鲁伊": "Druid",
    "圣堂武僧": "Druid",
}

_POB_ASC_MAP: dict[str, str] = {
    "stormweaver": "风暴编织者",
    "chronomancer": "塑时术师",
    "disciple of varashta": "瓦拉煞的门徒",
    "infernalist": "驱炎使",
    "blood mage": "命源法师",
    "lich": "巫妖",
    "abyssal lich": "深渊巫妖",
    "deadeye": "锐眼",
    "pathfinder": "追猎者",
    "invoker": "祈求者",
    "acolyte of chayula": "夏乌拉追随者",
    "martial artist": "武圣",
    "titan": "泰坦",
    "warbringer": "战争使者",
    "smith of kitava": "奇塔弗匠师",
    "witchhunter": "猎巫人",
    "gemling legionnaire": "古灵使徒斗士",
    "tactician": "战术家",
    "amazon": "亚马逊",
    "ritualist": "仪祭师",
    "spirit walker": "灵魂行者",
    "oracle": "神谕者",
    "shaman": "萨满",
    # 1.0.0 新增职业：决斗者 & 暗影
    "master at arms": "万兵之主",
    "knight": "断罪骁骑",
    "assassin": "暗影大师",
    "infiltrator": "潜伏者",
}

_CN_TO_POB_ASC: dict[str, str] = {
    "风暴编织者": "Stormweaver",
    "塑时术师": "Chronomancer",
    "瓦拉煞的门徒": "Disciple of Varashta",
    "驱炎使": "Infernalist",
    "命源法师": "Blood Mage",
    "巫妖": "Lich",
    "深渊巫妖": "Abyssal Lich",
    "锐眼": "Deadeye",
    "追猎者": "Pathfinder",
    "祈求者": "Invoker",
    "夏乌拉追随者": "Acolyte of Chayula",
    "武圣": "Martial Artist",
    "泰坦": "Titan",
    "战争使者": "Warbringer",
    "奇塔弗匠师": "Smith of Kitava",
    "猎巫人": "Witchhunter",
    "古灵使徒斗士": "Gemling Legionnaire",
    "战术家": "Tactician",
    "亚马逊": "Amazon",
    "仪祭师": "Ritualist",
    "灵魂行者": "Spirit Walker",
    "神谕者": "Oracle",
    "萨满": "Shaman",
    "万兵之主": "Master at Arms",
    "断罪骁骑": "Knight",
    "暗影大师": "Assassin",
    "潜伏者": "Infiltrator",
}

_SLOT_ZH_MAP: dict[str, str] = {
    "Weapon 1": "主手武器",
    "Weapon 2": "副手武器/盾",
    "Weapon 1 Swap": "武器组 II 主手",
    "Weapon 2 Swap": "武器组 II 副手",
    "Weapon 1 Swap 2": "武器组 III 主手",
    "Weapon 2 Swap 2": "武器组 III 副手",
    "Weapon 1 Set 3": "武器组 III 主手",
    "Weapon 2 Set 3": "武器组 III 副手",
    "Helmet": "头盔",
    "Body Armour": "胸甲",
    "Gloves": "手套",
    "Boots": "鞋子",
    "Amulet": "项链",
    "Ring 1": "左戒",
    "Ring 2": "右戒",
    "Belt": "腰带",
    "Flask 1": "生命药剂",
    "Flask 2": "魔力药剂",
    "Charm 1": "护符 1",
    "Charm 2": "护符 2",
    "Charm 3": "护符 3",
    "Charm 4": "护符 4",
    "Charm 5": "护符 5",
    "Charm 6": "护符 6",
}

_POB_TAG_RE = re.compile(r"\{[^}]+\}")
_VARIANT_TAG_RE = re.compile(r"\{variant:([0-9,\s]+)\}", re.I)
_ALLOWED_POB_HOSTS = {
    "pobb.in", "www.pobb.in",
    "pob.codes", "www.pob.codes", "api.pob.codes",
    "maxroll.gg", "www.maxroll.gg",
    "pastebin.com", "raw.githubusercontent.com",
}


def _fetch_pob_code_from_url(url: str) -> str:
    """安全拉取 pobb.in / pob.codes / maxroll.gg 等受信任托管站的原始 PoB 分享码（严格主机白名单，杜绝 SSRF）。"""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("仅支持 http/https 链接")
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_POB_HOSTS:
        raise ValueError(f"出于安全限制，仅支持直接粘贴 PoB2 代码或来自 pobb.in / pob.codes / maxroll.gg 的链接（不支持 {host}）")

    raw_url = url.strip()
    if host in ("pobb.in", "www.pobb.in"):
        path_part = parsed.path.strip("/")
        if not path_part:
            raise ValueError("无效的 pobb.in 链接")
        slug = path_part.split("/")[0]
        raw_url = f"https://pobb.in/{slug}/raw"
    elif host in ("pob.codes", "www.pob.codes"):
        # PoB2 v0.25.0 PR #2641: https://pob.codes/b/<id> -> https://api.pob.codes/<id>/raw
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        slug = parts[1] if (len(parts) >= 2 and parts[0].lower() == "b") else (parts[0] if parts else "")
        if not slug:
            raise ValueError("无效的 pob.codes 链接")
        raw_url = f"https://api.pob.codes/{slug}/raw"
    elif host in ("maxroll.gg", "www.maxroll.gg") and "/poe2/pob/" in parsed.path:
        slug = parsed.path.split("/poe2/pob/", 1)[1].strip("/").split("/")[0]
        if not slug:
            raise ValueError("无效的 maxroll.gg PoB 链接")
        raw_url = f"https://maxroll.gg/poe2/api/pob/{slug}"
    elif host == "pastebin.com" and "/raw/" not in parsed.path:
        slug = parsed.path.strip("/").split("/")[-1]
        raw_url = f"https://pastebin.com/raw/{slug}"

    req = urllib.request.Request(raw_url, headers={"User-Agent": "PoE2Lab/5.4"}, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = resp.read(2_000_000)
    return data.decode("utf-8", errors="replace").strip()


def decode_pob_code(raw_input: str) -> str:
    """将 PoB2 分享码或 pobb.in 链接解码为原始 XML 字符串。"""
    text = (raw_input or "").strip()
    if not text:
        raise ValueError("请输入 PoB2 分享码或 pobb.in 链接")
    if text.startswith("http://") or text.startswith("https://"):
        text = _fetch_pob_code_from_url(text)
    if text.lstrip().startswith("<"):
        return text

    cleaned = re.sub(r"\s+", "", text)
    cleaned = cleaned.replace("-", "+").replace("_", "/")
    pad = (-len(cleaned)) % 4
    cleaned += "=" * pad
    try:
        compressed = base64.b64decode(cleaned)
    except Exception as e:
        raise ValueError(f"PoB2 分享码 Base64 解码失败：{e}") from e

    try:
        xml_bytes = zlib.decompress(compressed)
    except zlib.error:
        try:
            xml_bytes = zlib.decompress(compressed, -zlib.MAX_WBITS)
        except Exception as e:
            raise ValueError(f"PoB2 分享码 zlib 解压失败，请确认复制了完整代码：{e}") from e
    return xml_bytes.decode("utf-8", errors="replace")


def _parse_pob_item_block(item_id: str, raw_text: str, i18n: PobI18nIndex | None = None) -> dict[str, Any]:
    """结构化解析并中文化 PoB2 `<Item>` 内部文本（稀有度/名称/底材/物等/品质/插槽/基底词缀/显性词缀/破裂/符文/腐化）。"""
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    rarity = "rare"
    name = f"Item {item_id}"
    base = ""
    item_level = 82
    quality = 0
    sockets = 0
    corrupted = False
    implicits_count = 0
    implicits: list[str] = []
    runes: list[str] = []
    explicits: list[dict[str, Any]] = []

    idx = 0
    if lines and lines[0].lower().startswith("rarity:"):
        r_val = lines[0].split(":", 1)[1].strip().lower()
        if "unique" in r_val or "relic" in r_val:
            rarity = "unique"
        elif "magic" in r_val:
            rarity = "magic"
        elif "normal" in r_val:
            rarity = "normal"
        else:
            rarity = "rare"
        idx = 1

    # 读取名称与底材行
    meta_prefixes = (
        "unique id:", "item level:", "quality:", "sockets:", "levelreq:",
        "implicits:", "corrupted", "armour:", "evasion:", "energy shield:",
        "physical dps:", "elemental dps:", "attacks per second:", "critical strike chance:",
        "crafted:", "prefix:", "suffix:", "radius:", "limited to:", "armourbasepercentile:",
        "evasionbasepercentile:", "energyshieldbasepercentile:", "rune:", "variant:",
        "selected variant:", "league:", "shaper item", "elder item", "mirrored", "split",
    )
    header_lines: list[str] = []
    while idx < len(lines) and len(header_lines) < 2:
        low = lines[idx].lower()
        if any(low.startswith(p) for p in meta_prefixes):
            break
        header_lines.append(lines[idx])
        idx += 1

    if len(header_lines) == 2:
        name, base = header_lines[0], header_lines[1]
    elif len(header_lines) == 1:
        name = header_lines[0]
        base = header_lines[0]

    # 扫描元数据区与 Implicits 分界点（同时捕获 Selected Variant / Prefix / Suffix 元数据）
    selected_variant: int | None = None
    has_variants = False
    pob_prefix_ids: list[str] = []
    pob_suffix_ids: list[str] = []
    mod_start = len(lines)
    found_implicits_marker = False
    for i in range(idx, len(lines)):
        ln = lines[i]
        low = ln.lower()
        if low.startswith("selected variant:"):
            m = re.search(r"(\d+)", ln)
            if m:
                selected_variant = int(m.group(1))
        elif low.startswith("variant:"):
            has_variants = True
        elif low.startswith("prefix:"):
            pid = _POB_TAG_RE.sub("", ln.split(":", 1)[1]).strip()
            if pid and pid.lower() != "none":
                pob_prefix_ids.append(pid)
        elif low.startswith("suffix:"):
            sid = _POB_TAG_RE.sub("", ln.split(":", 1)[1]).strip()
            if sid and sid.lower() != "none":
                pob_suffix_ids.append(sid)
        elif low.startswith("item level:"):
            m = re.search(r"(\d+)", ln)
            if m:
                item_level = int(m.group(1))
        elif low.startswith("quality:"):
            m = re.search(r"(\d+)", ln)
            if m:
                quality = int(m.group(1))
        elif low.startswith("sockets:"):
            sock_val = ln.split(":", 1)[1].strip()
            sockets = len([ch for ch in sock_val if ch.isalpha()])
        elif low.startswith("rune:"):
            r_txt = ln.split(":", 1)[1].strip()
            if r_txt:
                runes.append(r_txt)
        elif low.startswith("implicits:"):
            m = re.search(r"(\d+)", ln)
            implicits_count = int(m.group(1)) if m else 0
            found_implicits_marker = True
            mod_start = i + 1
            break
        elif low == "corrupted":
            corrupted = True
        elif not any(low.startswith(p) for p in meta_prefixes):
            # 没有 Implicits: 行时，第一条非元数据即词缀开始
            mod_start = i
            break

    if has_variants and selected_variant is None:
        selected_variant = 1

    # 收集基底与显性词缀（过滤非当前 Selected Variant 的词缀行！）
    mod_lines = lines[mod_start:] if mod_start < len(lines) else []
    imp_left = implicits_count if found_implicits_marker else 0
    for ln in mod_lines:
        low = ln.lower()
        if low == "corrupted":
            corrupted = True
            continue
        if low in ("mirrored", "split", "unidentified"):
            continue
        if low.startswith(("note:", "radius:", "limited to:")):
            continue
        # 检查 {variant:1,2} 是否匹配当前所选变体
        if selected_variant is not None:
            vm = _VARIANT_TAG_RE.search(ln)
            if vm:
                allowed_vars = {int(x.strip()) for x in vm.group(1).split(",") if x.strip().isdigit()}
                if allowed_vars and selected_variant not in allowed_vars:
                    if imp_left > 0:
                        imp_left -= 1
                    continue
        is_fractured = "{fractured}" in low
        is_desecrated = "{desecrated}" in low or "{abyss}" in low
        is_rune_mod = "{rune}" in low
        clean = _POB_TAG_RE.sub("", ln).strip()
        if not clean:
            continue
        if is_rune_mod:
            runes.append(clean)
            # PoB2 / poe.ninja XML 中 `Implicits: N` 同时计入了 {rune} 与 {enchant} 行，必须同步扣减 imp_left，
            # 否则剩余的 imp_left 会把真正的显性前缀误吞进基底词缀区！
            if imp_left > 0:
                imp_left -= 1
            continue
        if imp_left > 0:
            implicits.append(clean)
            imp_left -= 1
        else:
            explicits.append({
                "text": clean,
                "fractured": is_fractured,
                "desecrated": is_desecrated,
            })

    # 英文 → 中文自动翻译（暗金优先走官方中文词缀模板 + 实际 Roll 回填；稀有/魔法精准对齐 poe2_mods.jsonl）
    name_en = name
    base_en = base or name
    base_cn = i18n.translate_base(base_en) if i18n else base_en
    u_obj: dict | None = None

    if i18n:
        if rarity == "unique":
            u_obj = i18n.lookup_unique(name_en)
            if u_obj:
                name = u_obj.get("name") or name
                if u_obj.get("base_type"):
                    base_cn = u_obj["base_type"]
        elif rarity in ("normal", "magic"):
            t_name = i18n.translate_base(name_en)
            if t_name != name_en:
                name = t_name
        elif rarity == "rare":
            # 稀有装随机英文名（如 Morbid Core）直接以官方中文底材名作为主标题展示（保留 name_en 备查）
            if not re.search(r"[\u4e00-\u9fff]", name) and re.search(r"[\u4e00-\u9fff]", base_cn):
                name = base_cn

    if rarity == "unique" and u_obj:
        implicits_cn = translate_unique_mod_lines(u_obj, implicits, i18n, is_implicit=True)
        raw_exp_lines = [ex["text"] for ex in explicits]
        exp_cn_lines = translate_unique_mod_lines(u_obj, raw_exp_lines, i18n, is_implicit=False)
    else:
        implicits_cn = [translate_mod_en_to_cn(x, i18n) for x in implicits]
        exp_cn_lines = [translate_mod_en_to_cn(ex["text"], i18n) for ex in explicits]

    runes_cn = [translate_mod_en_to_cn(x, i18n) for x in runes]
    explicits_cn: list[dict[str, Any]] = []
    for ex, cn_line in zip(explicits, exp_cn_lines):
        raw_line = ex["text"]
        explicits_cn.append({
            "text": cn_line,
            "text_en": raw_line,
            "affix_type": "传奇" if rarity == "unique" else "",
            "tier": 0,
            "tier_total": 0,
            "level": item_level,
            "weight": 0,
            "mod_family": [],
            "matched": False,
            "fractured": ex["fractured"],
            "desecrated": ex["desecrated"],
        })

    # 生成标准化中文游戏剪贴板格式文本（可直接喂给 /api/craft/import 与 AI 分析）
    rar_zh = {"normal": "普通", "magic": "魔法", "rare": "稀有", "unique": "传奇"}.get(rarity, "稀有")
    export_lines = [
        f"稀 有 度: {rar_zh}",
        name,
    ]
    if base_cn and base_cn != name:
        export_lines.append(base_cn)
    export_lines.append("--------")
    export_lines.append(f"物品等级: {item_level}")
    if quality > 0:
        export_lines.append(f"品质: +{quality}%")
    export_lines.append("--------")
    if implicits_cn:
        export_lines.extend(implicits_cn)
        export_lines.append("--------")
    for ex in explicits_cn:
        prefix = "(fractured) " if ex["fractured"] else ("(desecrated) " if ex["desecrated"] else "")
        export_lines.append(prefix + ex["text"])
    if corrupted:
        export_lines.extend(["--------", "已腐化"])

    return {
        "id": item_id,
        "rarity": rarity,
        "name": name,
        "name_en": name_en,
        "base": base_cn,
        "base_en": base_en,
        "category": "",
        "image_web_path": "",
        "item_level": item_level,
        "quality": quality,
        "sockets": sockets,
        "corrupted": corrupted,
        "implicits": implicits_cn,
        "implicits_en": implicits,
        "runes": runes_cn,
        "explicits": explicits_cn,
        "prefixes": [],
        "suffixes": [],
        "pob_prefix_count": len(pob_prefix_ids),
        "pob_suffix_count": len(pob_suffix_ids),
        "raw": "\n".join(export_lines),
        "pob_raw": raw_text,
    }


def _enrich_pob_item(db: ModDatabase, obj: dict[str, Any], i18n: PobI18nIndex, mod_intel: Any) -> dict[str, Any]:
    """在绑定装备槽位后，补全精确分类、装备模型图，以及稀有/魔法装每条词缀的真实前/后缀与 T1~Tn 分档。"""
    cat, base_obj = resolve_base_and_category(
        db,
        obj.get("base_en") or obj.get("base") or obj.get("name_en") or "",
        slot_hint=obj.get("slot_raw") or obj.get("slot") or "",
        kind_hint=obj.get("kind") or "",
    )
    obj["category"] = cat
    if base_obj and base_obj.get("name"):
        if not re.search(r"[\u4e00-\u9fff]", obj.get("base") or ""):
            obj["base"] = base_obj["name"]
        if obj.get("rarity") in ("normal", "magic", "rare") and not re.search(r"[\u4e00-\u9fff]", obj.get("name") or ""):
            obj["name"] = base_obj["name"]
        # 若基底词缀仍含英文残词，用本地底材库的官方中文基底词缀做精准对齐替换！
        base_imps = list(base_obj.get("implicits") or [])
        cur_imps = list(obj.get("implicits") or [])
        en_imps = list(obj.get("implicits_en") or [])
        if base_imps and cur_imps and any(re.search(r"[A-Za-z]{3,}", x or "") for x in cur_imps):
            obj["implicits"] = translate_unique_mod_lines(
                {"implicit_mods": base_imps},
                en_imps or cur_imps,
                i18n,
                is_implicit=True,
            )
    obj["image_web_path"] = i18n.resolve_item_image(
        rarity=obj.get("rarity") or "rare",
        name_en=obj.get("name_en") or "",
        name_cn=obj.get("name") or "",
        base_en=obj.get("base_en") or "",
        base_cn=obj.get("base") or "",
        base_obj=base_obj,
    )

    if obj.get("rarity") == "unique":
        obj["prefixes"] = []
        obj["suffixes"] = []
        return obj

    prefixes: list[dict[str, Any]] = []
    suffixes: list[dict[str, Any]] = []
    ilvl = int(obj.get("item_level") or 82)
    enriched_exps: list[dict[str, Any]] = []
    for ex in obj.get("explicits") or []:
        e = dict(ex)
        cls = mod_intel.classify_mod_line(cat, e.get("text") or "", ilvl_hint=ilvl)
        e["affix_type"] = cls["affix_type"]
        e["tier"] = cls["tier"]
        e["tier_total"] = cls["tier_total"]
        e["level"] = cls["level"]
        e["weight"] = cls["weight"]
        e["mod_family"] = cls["mod_family"]
        e["matched"] = cls["matched"]
        enriched_exps.append(e)
        if e["affix_type"] == "后缀":
            suffixes.append(e)
        else:
            prefixes.append(e)

    obj["explicits"] = enriched_exps
    obj["prefixes"] = prefixes
    obj["suffixes"] = suffixes
    # 用最终中文化后的名称/基底/词缀刷新 obj["raw"]，确保「送去做装台」也是 100% 洁净中文
    rar_zh = {"normal": "普通", "magic": "魔法", "rare": "稀有", "unique": "传奇"}.get(obj.get("rarity") or "rare", "稀有")
    exp_lines = [f"稀 有 度: {rar_zh}", obj.get("name") or obj.get("base") or ""]
    if obj.get("base") and obj.get("base") != obj.get("name"):
        exp_lines.append(obj["base"])
    exp_lines.append("--------")
    exp_lines.append(f"物品等级: {ilvl}")
    if int(obj.get("quality") or 0) > 0:
        exp_lines.append(f"品质: +{int(obj['quality'])}%")
    exp_lines.append("--------")
    if obj.get("implicits"):
        exp_lines.extend(obj["implicits"])
        exp_lines.append("--------")
    for ex in enriched_exps:
        pfx = "(fractured) " if ex.get("fractured") else ("(desecrated) " if ex.get("desecrated") else "")
        exp_lines.append(pfx + (ex.get("text") or ""))
    if obj.get("corrupted"):
        exp_lines.extend(["--------", "已腐化"])
    obj["raw"] = "\n".join(exp_lines)
    return obj


def parse_pob2_build(db: ModDatabase, raw_input: str) -> dict[str, Any]:
    """完整解析 PoB2 分享码：天赋树 + 装备 + 珠宝 + 药剂/护符 + 技能连法 + 面板属性 + 笔记。"""
    xml_text = decode_pob_code(raw_input)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ValueError(f"PoB2 XML 解析失败：{e}") from e

    build_el = root.find("Build")
    level = int(build_el.attrib.get("level", "90") or 90) if build_el is not None else 90
    class_raw = (build_el.attrib.get("className") or "") if build_el is not None else ""
    asc_raw = (build_el.attrib.get("ascendClassName") or "") if build_el is not None else ""

    # 角色面板核心统计（若 PoB 导出携带）
    player_stats: dict[str, str] = {}
    if build_el is not None:
        wanted_stats = {
            "CombinedDPS", "FullDPS", "TotalDPS", "Life", "EnergyShield", "Mana",
            "Spirit", "TotalEHP", "FireResist", "ColdResist", "LightningResist", "ChaosResist",
        }
        for ps in build_el.findall("PlayerStat"):
            sname = ps.attrib.get("stat") or ""
            sval = ps.attrib.get("value") or ""
            if sname in wanted_stats and sval:
                player_stats[sname] = sval

    # 解析天赋树 Spec + 树上珠宝插槽
    tree_el = root.find("Tree")
    specs = tree_el.findall("Spec") if tree_el is not None else []
    active_spec = None
    if specs:
        try:
            idx = int((tree_el.attrib.get("activeSpec") or "1")) - 1
            active_spec = specs[idx] if 0 <= idx < len(specs) else specs[0]
        except Exception:
            active_spec = specs[0]

    raw_nodes: list[str] = []
    class_id_str = ""
    tree_jewel_sockets: list[tuple[str, str]] = []  # (nodeId, itemId)
    if active_spec is not None:
        nodes_attr = active_spec.attrib.get("nodes") or ""
        raw_nodes = [n.strip() for n in re.split(r"[,\s]+", nodes_attr) if n.strip()]
        class_id_str = active_spec.attrib.get("classId") or ""
        sockets_el = active_spec.find("Sockets")
        if sockets_el is not None:
            for sk in sockets_el.findall("Socket"):
                nid = (sk.attrib.get("nodeId") or "").strip()
                iid = (sk.attrib.get("itemId") or "").strip()
                if iid and iid != "0":
                    tree_jewel_sockets.append((nid, iid))

    matched_passives: list[str] = []
    matched_asc: list[str] = []
    unmatched_count = 0
    detected_asc_name = ""
    for nid in raw_nodes:
        node = db.passive_nodes.get(nid)
        if not node:
            unmatched_count += 1
            continue
        if node.get("ascendancy"):
            matched_asc.append(nid)
            if not detected_asc_name:
                detected_asc_name = str(node.get("ascendancy") or "")
        else:
            matched_passives.append(nid)

    # 推断职业起点 ID
    start_id = ""
    class_name_zh = ""
    start_ids_set = set(db.passive_class_starts.values())
    for nid in matched_passives:
        if nid in start_ids_set:
            start_id = nid
            break
    if not start_id and matched_passives:
        p_set = set(matched_passives)
        for cname, sid in db.passive_class_starts.items():
            snode = db.passive_nodes.get(sid)
            if snode and any(nb in p_set for nb in (snode.get("neighbors") or [])):
                start_id = sid
                class_name_zh = cname
                break
    if not start_id:
        hint = _POB_CLASS_MAP.get(class_raw.lower()) or _POB_CLASS_MAP.get(class_id_str) or class_raw
        if hint and hint in db.passive_class_starts:
            start_id = db.passive_class_starts[hint]
            class_name_zh = hint
    if not class_name_zh and start_id:
        for cname, sid in db.passive_class_starts.items():
            if sid == start_id:
                class_name_zh = cname
                break

    # 解析技能组（完整区分主动/辅助、等级、品质、槽位，自动中文化并绑定本地技能图标）
    i18n = get_pob_i18n(db)
    mod_intel = get_mod_intel(db)
    skills_out: list[dict] = []
    skills_el = root.find("Skills")
    if skills_el is not None:
        skill_sets = skills_el.findall("SkillSet")
        active_set_idx = 0
        try:
            active_set_idx = max(0, int(skills_el.attrib.get("activeSkillSet") or "1") - 1)
        except Exception:
            active_set_idx = 0
        containers = [skill_sets[active_set_idx]] if (skill_sets and active_set_idx < len(skill_sets)) else (skill_sets[:1] if skill_sets else [skills_el])
        for container in containers:
            for sk in container.findall("Skill"):
                if sk.attrib.get("enabled", "true").lower() == "false":
                    continue
                gems = []
                for g in sk.findall("Gem"):
                    if g.attrib.get("enabled", "true").lower() == "false":
                        continue
                    gname_raw = (g.attrib.get("nameSpec") or g.attrib.get("skillId") or "").strip()
                    if gname_raw:
                        gname_cn = i18n.translate_skill(gname_raw)
                        gems.append({
                            "name": gname_cn,
                            "name_en": gname_raw,
                            "icon_web_path": i18n.resolve_skill_icon(gname_raw, gname_cn),
                            "level": g.attrib.get("level") or "20",
                            "quality": g.attrib.get("quality") or "0",
                            "is_support": "support" in (g.attrib.get("gemId") or "").lower() or "support" in (g.attrib.get("skillId") or "").lower(),
                        })
                if gems:
                    raw_slot = sk.attrib.get("slot") or ""
                    raw_label = sk.attrib.get("label") or ""
                    label_cn = i18n.translate_skill(raw_label) if raw_label else gems[0]["name"]
                    skills_out.append({
                        "label": label_cn,
                        "slot": _SLOT_ZH_MAP.get(raw_slot, raw_slot),
                        "slot_raw": raw_slot,
                        "source": sk.attrib.get("source") or "",
                        "gems": gems,
                    })

        # 去重合并 PoB2 自动生成的单宝石物品/升华授予占位组（如 [主手武器] 群星召唤 与已插辅助的 [群星召唤] 组重复）
        if len(skills_out) > 1:
            rich_by_first: dict[str, list[dict]] = {}
            for sg in skills_out:
                if len(sg["gems"]) >= 2:
                    rich_by_first.setdefault(sg["gems"][0]["name"], []).append(sg)
            deduped_skills: list[dict] = []
            seen_solo: set[str] = set()
            for sg in skills_out:
                if len(sg["gems"]) == 1:
                    first_nm = sg["gems"][0]["name"]
                    rich_list = rich_by_first.get(first_nm)
                    if rich_list:
                        # 将装备槽位来源信息合并回第一条对应的多连组，不再保留重复空壳
                        if sg.get("slot") and not rich_list[0].get("slot"):
                            rich_list[0]["slot"] = sg["slot"]
                            rich_list[0]["slot_raw"] = sg.get("slot_raw") or ""
                        elif sg.get("slot") and sg["slot"] not in (rich_list[0].get("slot") or ""):
                            rich_list[0]["granted_slot"] = sg["slot"]
                        continue
                    if first_nm in seen_solo:
                        continue
                    seen_solo.add(first_nm)
                deduped_skills.append(sg)
            skills_out = deduped_skills

    # 解析全部物品，并分类为：穿戴装备 (equipment) / 天赋珠宝 (jewels) / 药剂与护符 (flasks)
    equipment_out: list[dict] = []
    jewels_out: list[dict] = []
    flasks_out: list[dict] = []
    all_items_out: list[dict] = []

    items_el = root.find("Items")
    if items_el is not None:
        item_map: dict[str, dict] = {}
        for it in items_el.findall("Item"):
            iid = (it.attrib.get("id") or "").strip()
            if not iid:
                continue
            item_map[iid] = _parse_pob_item_block(iid, it.text or "", i18n=i18n)

        used_ids: set[str] = set()
        # 1) 读取 activeItemSet 或顶层 Slot
        item_sets = items_el.findall("ItemSet")
        active_iset = None
        if item_sets:
            want_id = items_el.attrib.get("activeItemSet") or "1"
            active_iset = next((s for s in item_sets if s.attrib.get("id") == want_id), item_sets[0])
        slot_holders = [active_iset] if active_iset is not None else [items_el]

        for holder in slot_holders:
            for sl in holder.findall("Slot"):
                iid = (sl.attrib.get("itemId") or "").strip()
                sname = (sl.attrib.get("name") or "").strip()
                if not iid or iid == "0" or iid not in item_map:
                    continue
                if "Abyssal" in sname and iid in used_ids:
                    continue
                obj = dict(item_map[iid])
                obj["slot_raw"] = sname
                obj["slot"] = _SLOT_ZH_MAP.get(sname, sname)
                used_ids.add(iid)
                low_s = sname.lower()
                if "jewel" in low_s:
                    obj["kind"] = "jewel"
                    jewels_out.append(obj)
                elif "flask" in low_s or "charm" in low_s:
                    obj["kind"] = "flask"
                    flasks_out.append(obj)
                else:
                    obj["kind"] = "equipment"
                    equipment_out.append(obj)

        # 2) 天赋盘珠宝槽 `<Tree><Spec><Sockets><Socket nodeId="..." itemId="..."/>`
        for nid, iid in tree_jewel_sockets:
            if iid not in item_map:
                continue
            if any(j["id"] == iid for j in jewels_out):
                continue
            obj = dict(item_map[iid])
            node_name = (db.passive_nodes.get(nid) or {}).get("name") or f"节点 {nid}"
            obj["slot_raw"] = f"TreeSocket:{nid}"
            obj["slot"] = f"天赋珠宝槽 ({node_name})"
            obj["node_id"] = nid
            obj["kind"] = "jewel"
            used_ids.add(iid)
            jewels_out.append(obj)

        # 3) 若 XML 未写 Slot，自动按底材名归类剩余 Item
        if not equipment_out and not jewels_out and not flasks_out and item_map:
            for iid, obj0 in item_map.items():
                obj = dict(obj0)
                b_low = f"{obj['name']} {obj['base']}".lower()
                if any(k in b_low for k in ("jewel", "ruby", "emerald", "sapphire", "diamond", "珠宝", "红玉", "翠玉", "蓝玉", "钻石")):
                    obj["slot"] = "珠宝"
                    obj["kind"] = "jewel"
                    jewels_out.append(obj)
                elif any(k in b_low for k in ("flask", "charm", "药剂", "护符")):
                    obj["slot"] = "药剂/护符"
                    obj["kind"] = "flask"
                    flasks_out.append(obj)
                else:
                    obj["slot"] = "装备"
                    obj["kind"] = "equipment"
                    equipment_out.append(obj)

        # 4) 统一为每件装备/珠宝/药剂补全精确分类、装备模型图、前后缀拆分与 T1~Tn 分档
        equipment_out = [_enrich_pob_item(db, it, i18n, mod_intel) for it in equipment_out]
        jewels_out = [_enrich_pob_item(db, it, i18n, mod_intel) for it in jewels_out]
        flasks_out = [_enrich_pob_item(db, it, i18n, mod_intel) for it in flasks_out]
        all_items_out = equipment_out + jewels_out + flasks_out

    notes_el = root.find("Notes")
    notes_text = (notes_el.text or "").strip()[:3000] if notes_el is not None else ""

    keystones = [
        db.passive_nodes[nid].get("name", "")
        for nid in matched_passives
        if db.passive_nodes[nid].get("is_keystone") and db.passive_nodes[nid].get("name")
    ]
    notables = [
        db.passive_nodes[nid].get("name", "")
        for nid in matched_passives
        if db.passive_nodes[nid].get("is_notable") and db.passive_nodes[nid].get("name")
    ]

    # 共用起点不可仅凭第一个相邻节点猜职业，优先使用导出的明确职业和升华。
    declared = _POB_CLASS_MAP.get(class_raw.lower(), class_raw)
    requested_asc = _POB_ASC_MAP.get(asc_raw.strip().lower(), asc_raw)
    asc_zh = requested_asc if requested_asc in db.passive_ascendancy_starts else detected_asc_name
    parent = next((g['names'][0] for g in db.passive_class_groups
                   if any(a['name'] == asc_zh for a in g['ascendancies'])), None)
    if parent or declared in db.passive_class_starts:
        class_name_zh = parent or declared
        start_id = db.passive_class_starts[class_name_zh]

    # 生成全角色 AI 体检提示词（覆盖天赋 + 装备 + 珠宝 + 技能 + 面板）
    prompt_lines = [
        "我从 Path of Building 2（PoB2）导入了一套完整角色 BD，请帮我做**深度 BD 体检与优化建议**（排查机制冲突、精魂/魔力瓶颈、辅助连线是否合法、天赋是否有可省点路径、装备与珠宝短板以及性价比最高的 3 处提升）：",
        f"- 角色等级：Lv.{level} ｜ 职业：{class_name_zh or class_raw or '未知'} ｜ 升华：{asc_zh or '未选'}",
        f"- 天赋点亮数：主树 {len(matched_passives)} 点 / 升华 {len(matched_asc)} 点",
    ]
    if player_stats:
        stat_str = " ｜ ".join(f"{k}:{v}" for k, v in list(player_stats.items())[:8])
        prompt_lines.append(f"- PoB 面板快照：{stat_str}")
    if keystones:
        prompt_lines.append(f"- 已点基石天赋：{', '.join(keystones)}")
    if notables:
        prompt_lines.append(f"- 核心大点（部分）：{', '.join(notables[:24])}")
    if skills_out:
        prompt_lines.append(f"- 技能连线（{len(skills_out)} 组）：")
        for sg in skills_out[:10]:
            glist = " + ".join(f"{g['name']}(Lv{g['level']})" for g in sg["gems"])
            prompt_lines.append(f"  * [{sg['slot'] or sg['label']}] {glist}")
    if equipment_out:
        prompt_lines.append(f"- 穿戴装备（{len(equipment_out)} 件，已精确标注前缀/后缀与 T 级）：")
        for it in equipment_out[:14]:
            if it.get("rarity") == "unique":
                ex_preview = " / ".join(e["text"] for e in (it.get("explicits") or [])[:5])
                prompt_lines.append(f"  * [{it.get('slot')}] [传奇] {it['name']} ({it.get('base','')}) — {ex_preview}")
            else:
                p_txt = "；".join(
                    f"[T{e['tier']}] {e['text']}" if e.get("tier") else e["text"]
                    for e in (it.get("prefixes") or [])
                ) or "无"
                s_txt = "；".join(
                    f"[T{e['tier']}] {e['text']}" if e.get("tier") else e["text"]
                    for e in (it.get("suffixes") or [])
                ) or "无"
                prompt_lines.append(
                    f"  * [{it.get('slot')}] {it['name']} ({it.get('base','')}, iLvl {it.get('item_level')}, 部位:{it.get('category','')}) "
                    f"| 前缀({len(it.get('prefixes') or [])}/3): {p_txt} | 后缀({len(it.get('suffixes') or [])}/3): {s_txt}"
                )
    if jewels_out:
        prompt_lines.append(f"- 镶嵌珠宝（{len(jewels_out)} 颗）：")
        for jw in jewels_out[:8]:
            ex_preview = " / ".join(e["text"] for e in (jw.get("explicits") or [])[:4])
            prompt_lines.append(f"  * [{jw.get('slot')}] {jw['name']} ({jw.get('base','')}) — {ex_preview}")
    if flasks_out:
        prompt_lines.append("- 药剂与护符：" + "；".join(f"{f['name']}({f['base']})" for f in flasks_out[:6]))

    return {
        "ok": True,
        "level": level,
        "class_raw": class_raw,
        "class_name": class_name_zh or class_raw,
        "ascendancy_name": asc_zh,
        "start_id": start_id,
        "passives": matched_passives,
        "asc_passives": matched_asc,
        "matched_count": len(matched_passives) + len(matched_asc),
        "unmatched_count": unmatched_count,
        "keystones": keystones,
        "notables": notables,
        "skills": skills_out,
        "equipment": equipment_out,
        "jewels": jewels_out,
        "flasks": flasks_out,
        "items": all_items_out,
        "stats": player_stats,
        "notes": notes_text,
        "ai_review_prompt": "\n".join(prompt_lines),
    }


def export_pob2_code(
    *,
    class_name: str = "",
    ascendancy_name: str = "",
    passives: list[str] | None = None,
    asc_passives: list[str] | None = None,
    level: int = 90,
    items: list[dict[str, Any]] | None = None,
    skills: list[dict[str, Any]] | None = None,
    notes_text: str = "",
) -> str:
    """将网页天赋规划器或完整四阶段构筑（含装备/技能/天赋）导出为标准 PoB2 分享码（zlib + URL-safe Base64 XML）。"""
    all_nodes = []
    seen = set()
    for nid in list(passives or []) + list(asc_passives or []):
        s = str(nid).strip()
        if s and s.isdigit() and s not in seen:
            seen.add(s)
            all_nodes.append(s)

    root = ET.Element("PathOfBuilding")
    pob_class_en = _CN_TO_POB_CLASS.get((class_name or "").strip(), (class_name or "").strip() or "Sorceress")
    pob_asc_en = _CN_TO_POB_ASC.get((ascendancy_name or "").strip(), (ascendancy_name or "").strip() or "None")
    ET.SubElement(
        root,
        "Build",
        {
            "level": str(max(1, min(100, int(level)))),
            "targetVersion": "0_1",
            "className": pob_class_en,
            "ascendClassName": pob_asc_en,
        },
    )
    tree = ET.SubElement(root, "Tree", {"activeSpec": "1"})
    ET.SubElement(
        tree,
        "Spec",
        {
            "title": "PoE2 Lab 1.0 Verified Export",
            "treeVersion": "0_1",
            "nodes": ",".join(all_nodes),
        },
    )

    skills_el = ET.SubElement(root, "Skills", {"activeSkillSet": "1"})
    if skills:
        sset = ET.SubElement(skills_el, "SkillSet", {"id": "1"})
        for sg in skills:
            sk_el = ET.SubElement(
                sset,
                "Skill",
                {
                    "enabled": "true" if sg.get("enabled", True) else "false",
                    "label": str(sg.get("label") or ""),
                    "slot": str(sg.get("slot") or ""),
                },
            )
            for g in sg.get("gems") or []:
                g_en = str(g.get("name_en") or g.get("name") or "").strip()
                if not g_en:
                    continue
                is_sup = bool(g.get("is_support"))
                ET.SubElement(
                    sk_el,
                    "Gem",
                    {
                        "nameSpec": g_en,
                        "skillId": ("Support" + g_en.replace(" ", "")) if is_sup else g_en.replace(" ", ""),
                        "gemId": ("Support" if is_sup else "Active"),
                        "level": str(g.get("level") or 20),
                        "quality": str(g.get("quality") or 0),
                        "enabled": "true" if g.get("enabled", True) else "false",
                    },
                )

    items_el = ET.SubElement(root, "Items", {"activeItemSet": "1"})
    if items:
        iset = ET.SubElement(items_el, "ItemSet", {"id": "1"})
        for idx, it in enumerate(items, start=1):
            iid = str(idx)
            rarity = str(it.get("rarity") or "RARE").upper()
            name = str(it.get("name") or it.get("base") or "Item").strip()
            base = str(it.get("base") or name).strip()
            ilvl = int(it.get("item_level") or 82)
            qual = int(it.get("quality") or 0)
            imps = [str(x).strip() for x in (it.get("implicits") or []) if str(x).strip()]
            exps = [str(x).strip() for x in (it.get("explicits") or []) if str(x).strip()]
            lines = [f"Rarity: {rarity}", name]
            if base and base != name:
                lines.append(base)
            lines.append(f"Item Level: {ilvl}")
            if qual > 0:
                lines.append(f"Quality: {qual}")
            lines.append(f"Implicits: {len(imps)}")
            lines.extend(imps)
            lines.extend(exps)
            it_el = ET.SubElement(items_el, "Item", {"id": iid})
            it_el.text = "\n" + "\n".join(lines) + "\n"
            slot_raw = str(it.get("slot_raw") or it.get("slot") or "").strip()
            if slot_raw:
                ET.SubElement(iset, "Slot", {"name": slot_raw, "itemId": iid})

    notes = ET.SubElement(root, "Notes")
    notes.text = notes_text or "Exported from PoE2 Lab (poe2lab.cc)"

    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    compressed = zlib.compress(xml_bytes, level=9)
    return base64.urlsafe_b64encode(compressed).decode("ascii")
