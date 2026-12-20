"""Reusable official PoE2 Wiki (poe2wiki.net) MediaWiki + Cargo API syncer.

STRICTLY targets https://www.poe2wiki.net/w/api.php (PoE 2 ONLY — never poewiki.net PoE 1!)
Fetches structured Cargo tables and high-value PoE2 1.0 wiki articles into:
  1. data/poe2wiki_sync_snapshot.json (local structured cache for LLM-Wiki synthesis)
  2. output/rag_docs/08_poe2wiki_*.md .. 11_poe2wiki_*.md (clean bilingual RAG reference docs)

Usage:
    python scripts/sync_poe2wiki.py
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
DATA_DIR = ROOT / "data"
RAG_DOCS_DIR = ROOT / "output" / "rag_docs"
SNAPSHOT_PATH = DATA_DIR / "poe2wiki_sync_snapshot.json"
AFFINITY_PATH = ROOT / "server" / "affinity_data.json"

API_BASE = "https://www.poe2wiki.net/w/api.php"
HEADERS = {"User-Agent": "PoE2Lab-KnowledgeSync/1.0 (https://poe2lab.cc; polite community research)"}


def api_get(params: dict[str, Any], retries: int = 3) -> dict[str, Any]:
    q = dict(params)
    q["format"] = "json"
    url = API_BASE + "?" + urllib.parse.urlencode(q)
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            last_err = e
            time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"poe2wiki API failed for {params}: {last_err}")


def fetch_category_pages(cat: str, limit: int = 200) -> list[str]:
    titles: list[str] = []
    cmcontinue = None
    while len(titles) < limit:
        params: dict[str, Any] = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": f"Category:{cat}",
            "cmtype": "page",
            "cmlimit": min(500, limit - len(titles)),
        }
        if cmcontinue:
            params["cmcontinue"] = cmcontinue
        data = api_get(params)
        for m in data.get("query", {}).get("categorymembers", []):
            t = m.get("title", "")
            if t and not t.startswith("Template:"):
                titles.append(t)
        cmcontinue = data.get("continue", {}).get("cmcontinue")
        if not cmcontinue:
            break
    return titles


def clean_wikitext(raw: str) -> str:
    """Strip heavy MediaWiki markup while keeping readable text, tables, and bullet points."""
    if not raw:
        return ""
    s = html.unescape(raw)
    # Remove HTML comments and ref tags
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S | re.I)
    s = re.sub(r"<ref[^/>]*/>", "", s, flags=re.I)
    # Convert {{il|Item Name}} / {{sl|Skill}} / {{c|mod|text}} templates nicely
    s = re.sub(r"\{\{(?:il|sl|ml|al|ql|fl|cl)\|([^|}]+)(?:\|([^}]+))?\}\}", lambda m: m.group(2) or m.group(1), s, flags=re.I)
    s = re.sub(r"\{\{c\|[^|}]+\|([^}]+)\}\}", r"\1", s, flags=re.I)
    # Remove remaining nested templates cleanly (iteratively)
    for _ in range(4):
        s2 = re.sub(r"\{\{[^{}]*\}\}", "", s)
        if s2 == s:
            break
        s = s2
    # Convert wikilinks [[Target|Label]] -> Label, [[Target]] -> Target
    s = re.sub(r"\[\[File:[^\]]+\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[Category:[^\]]+\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    # Strip bold/italic quotes & HTML tags
    s = re.sub(r"'{2,3}", "", s)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    # Clean headings
    s = re.sub(r"^={2,5}\s*(.+?)\s*={2,5}$", r"### \1", s, flags=re.M)
    # Remove gallery/table raw syntax leftovers
    s = re.sub(r"^\{\|.*$", "", s, flags=re.M)
    s = re.sub(r"^\|\}.*$", "", s, flags=re.M)
    s = re.sub(r"^\|-\s*$", "", s, flags=re.M)
    s = re.sub(r"^[!|]\s*", "", s, flags=re.M)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def fetch_pages_content(titles: list[str]) -> dict[str, dict[str, Any]]:
    """Fetch plaintext extracts + raw wikitext fallback in batches of 15 pages."""
    unique_titles = list(dict.fromkeys(t.strip() for t in titles if t and t.strip()))
    out: dict[str, dict[str, Any]] = {}
    batch_size = 12
    for i in range(0, len(unique_titles), batch_size):
        batch = unique_titles[i : i + batch_size]
        # 1) Plaintext extract + page info
        data = api_get({
            "action": "query",
            "titles": "|".join(batch),
            "redirects": 1,
            "prop": "extracts|info|revisions",
            "explaintext": 1,
            "exsectionformat": "plain",
            "rvprop": "content|timestamp",
            "rvslots": "main",
        })
        pages = data.get("query", {}).get("pages", {})
        for p in pages.values():
            if "missing" in p:
                continue
            title = str(p.get("title") or "").strip()
            extract = str(p.get("extract") or "").strip()
            revs = p.get("revisions") or []
            raw_wt = ""
            ts = ""
            if revs:
                ts = str(revs[0].get("timestamp") or "")
                raw_wt = str(((revs[0].get("slots") or {}).get("main") or {}).get("*") or "")
            cleaned_wt = clean_wikitext(raw_wt)
            # Choose richer text (extract is cleanest when populated; cleaned_wt fills infobox/table pages)
            body = extract if len(extract) >= max(240, int(len(cleaned_wt) * 0.55)) else (
                (extract + "\n\n" + cleaned_wt).strip() if extract and cleaned_wt not in extract else (cleaned_wt or extract)
            )
            # Extract infobox key=value facts from raw wikitext if present
            infobox: dict[str, str] = {}
            for m in re.finditer(r"^\|\s*([a-zA-Z0-9_]+)\s*=\s*(.+)$", raw_wt, flags=re.M):
                k, v = m.group(1).strip(), clean_wikitext(m.group(2).strip())
                if k in (
                    "name", "base_item", "class_id", "rarity", "drop_areas", "drop_monsters",
                    "drop_text", "flavour_text", "explicit_mods", "implicit_mods",
                    "stat_text", "help_text", "inventory_icon", "stack_size", "drop_level",
                    "act", "area_level", "boss_monsters", "parent_area_id", "is_town_area",
                    "is_boss_area", "release_version", "patch", "title", "description",
                ) and v:
                    infobox[k] = v[:600]
            out[title] = {
                "title": title,
                "length": int(p.get("length") or 0),
                "touched": ts or str(p.get("touched") or ""),
                "extract": extract[:14000],
                "body": body[:16000],
                "infobox": infobox,
                "url": "https://www.poe2wiki.net/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
            }
        time.sleep(0.25)
    return out


def fetch_cargo_all(table: str, fields: str, where: str = "", max_rows: int = 2000) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while len(rows) < max_rows:
        params: dict[str, Any] = {
            "action": "cargoquery",
            "tables": table,
            "fields": fields,
            "limit": min(500, max_rows - len(rows)),
            "offset": offset,
        }
        if where:
            params["where"] = where
        data = api_get(params)
        batch = [x.get("title") or {} for x in data.get("cargoquery", [])]
        if not batch:
            break
        rows.extend(batch)
        if len(batch) < 500:
            break
        offset += len(batch)
        time.sleep(0.25)
    return rows


def main() -> None:
    print("[1/5] Discovering target pages from poe2wiki.net categories...")
    cat_conq = fetch_category_pages("Conquerors of Wraeclast", limit=120)
    cat_pinnacle = fetch_category_pages("Pinnacle bosses", limit=30)
    cat_sekhema = fetch_category_pages("Trial of the Sekhemas", limit=30)
    cat_chaos = fetch_category_pages("Trial of Chaos", limit=30)
    cat_jewels = fetch_category_pages("Unique jewels", limit=30)
    cat_ailments = fetch_category_pages("Ailments", limit=30)
    cat_act5_areas = fetch_category_pages("Act 5 areas", limit=60)
    cat_act6_areas = fetch_category_pages("Act 6 areas", limit=60)
    cat_act5_quests = fetch_category_pages("Act 5 quests", limit=40)
    cat_act6_quests = fetch_category_pages("Act 6 quests", limit=40)

    core_mechanics = [
        "Action speed", "Banner", "Concentration", "Crafting", "Death Summary",
        "Deflection", "Dodge roll", "Drop-restricted item", "Dual wielding",
        "Effect consumption", "Endgame", "Forgemaster's Bench", "Ground surface",
        "Immobilisation", "Luck", "Magnitude", "Map Device", "Non-Stacking Effects",
        "Open Weakness", "Precursor tablet", "Reforging Bench", "Relic",
        "Runic Inscriptions", "Salvage Bench", "Self-damage", "Shade", "Waystone",
        "Act 5", "Act 6", "The Siege of Oriath", "List of quest rewards",
        "The Trial of Chaos", "Trial of the Sekhemas",
    ]
    all_targets = list(dict.fromkeys(
        core_mechanics + cat_conq + cat_pinnacle + cat_sekhema + cat_chaos
        + cat_jewels + cat_ailments + cat_act5_quests + cat_act6_quests
        + cat_act5_areas[:25] + cat_act6_areas[:25]
    ))
    print(f"  Total unique wiki pages to sync: {len(all_targets)}")

    print("[2/5] Fetching wiki articles in polite batches...")
    pages = fetch_pages_content(all_targets)
    print(f"  Fetched {len(pages)} populated articles.")

    print("[3/5] Fetching high-value Cargo SQL tables...")
    cargo_recipes = fetch_cargo_all(
        "acquisition_recipes",
        "_pageName=page,automatic,description,recipe_id,result_amount",
        max_rows=500,
    )
    cargo_areas = fetch_cargo_all(
        "areas",
        "id,name,act,area_level,is_town_area,is_map_area,is_unique_map_area,boss_monster_ids",
        max_rows=600,
    )
    cargo_legacy = fetch_cargo_all(
        "legacy_variants",
        "_pageName=page,removal_version,base_item,implicit_stat_text,explicit_stat_text,stat_text",
        max_rows=700,
    )
    cargo_versions = fetch_cargo_all(
        "versions",
        "version,release_date",
        max_rows=100,
    )
    # Fetch drop-restricted items from Cargo `items` table
    cargo_drops = fetch_cargo_all(
        "items",
        "name,class,rarity,drop_areas,drop_monsters,drop_text,drop_level,is_drop_restricted,acquisition_tags",
        where='is_drop_restricted="1" OR drop_text HOLDS LIKE "%"',
        max_rows=1500,
    )
    if not cargo_drops:
        cargo_drops = fetch_cargo_all(
            "items",
            "name,class,rarity,drop_areas,drop_monsters,drop_text,drop_level,is_drop_restricted",
            where='is_drop_restricted="1"',
            max_rows=1500,
        )
    print(
        f"  Cargo rows: recipes={len(cargo_recipes)}, areas={len(cargo_areas)}, "
        f"legacy={len(cargo_legacy)}, versions={len(cargo_versions)}, drops={len(cargo_drops)}"
    )

    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    snapshot = {
        "source": "https://www.poe2wiki.net/w/api.php",
        "synced_at": now_str,
        "categories": {
            "Conquerors of Wraeclast": cat_conq,
            "Pinnacle bosses": cat_pinnacle,
            "Trial of the Sekhemas": cat_sekhema,
            "Trial of Chaos": cat_chaos,
            "Unique jewels": cat_jewels,
            "Ailments": cat_ailments,
            "Act 5 areas": cat_act5_areas,
            "Act 6 areas": cat_act6_areas,
            "Act 5 quests": cat_act5_quests,
            "Act 6 quests": cat_act6_quests,
        },
        "pages": pages,
        "cargo": {
            "acquisition_recipes": cargo_recipes,
            "areas": cargo_areas,
            "legacy_variants": cargo_legacy,
            "versions": cargo_versions,
            "drop_sources": cargo_drops,
        },
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[4/5] Saved raw snapshot -> {SNAPSHOT_PATH} ({SNAPSHOT_PATH.stat().st_size // 1024} KB)")

    print("[5/5] Generating clean structured RAG reference documents in output/rag_docs/...")
    RAG_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    _write_rag_docs(snapshot)
    print("SYNC_POE2WIKI_COMPLETE!")


def _cg(row: dict[str, Any], key: str) -> str:
    """Read Cargo field handling MediaWiki's underscore -> space JSON key conversion."""
    v = row.get(key)
    if v is None:
        v = row.get(key.replace("_", " "))
    return "" if v is None else str(v)


def _snip(text: str, max_len: int = 1200) -> str:
    t = re.sub(r"\n{3,}", "\n\n", (text or "").strip())
    if len(t) <= max_len:
        return t
    return t[:max_len].rsplit("\n", 1)[0].strip() + "\n..."


def _write_rag_docs(snap: dict[str, Any]) -> None:
    pages: dict[str, dict[str, Any]] = snap["pages"]
    cats: dict[str, list[str]] = snap["categories"]
    cargo = snap["cargo"]
    synced = snap["synced_at"]

    # --- Doc 08: 1.0 Conquerors of Wraeclast, Forgemarks, Bloodvials & All 97 Pale Sovereign Affinities ---
    lines8 = [
        "---",
        "title: PoE2 1.0 瓦尔克拉斯征服者、熔炉印记与苍白王谕全 97 亲和参考大全 (poe2wiki.net 同步)",
        "tags: [poe2wiki, 1.0, conquerors-of-wraeclast, forgemark, bloodvial, reforging, pale-sovereign, affinity, 苍白王谕, 玉珀, 熔炉印记]",
        f"updated: {synced}",
        "---",
        "",
        "# PoE2 1.0《瓦尔克拉斯征服者》全机制、熔炉印记与苍白王谕 97 亲和权威参考",
        "",
        "> 数据来源：`poe2wiki.net` 官方社区 Wiki API + 腾讯国服/国际服官方 97 条亲和词典。严禁与 PoE1 机制混淆。",
        "",
        "## 一、核心 1.0 机制与新系统词条（poe2wiki.net 权威原文整理）",
        "",
    ]
    p0_titles = [
        "Conquerors of Wraeclast", "Conquerors of Wraeclast league", "Forgemark",
        "Forgemaster's Bench", "Reforging Bench", "Bloodcurrency", "Crimson Iron",
        "Raw Bloodstone", "Sanguar Resin", "Auric Gold", "Eternal Gold",
        "Bloodvial of Eldra", "Bloodvial of Komaki", "Bloodvial of Rithva", "Bloodvial of Sevira",
        "Sevira, Sovereign of Silas", "Eldra, Warlord of Rathmire",
        "Laukoto, Warlord of Morukoa", "Rithva, Warlord of Lazarin",
        "Pale Sovereign's Demand",
    ]
    for t in p0_titles:
        p = pages.get(t)
        if not p:
            continue
        lines8.append(f"### {t}")
        ib = p.get("infobox") or {}
        if ib.get("stat_text") or ib.get("explicit_mods") or ib.get("drop_text") or ib.get("drop_monsters"):
            meta_parts = []
            for k in ("class_id", "base_item", "rarity", "drop_monsters", "drop_areas", "drop_text", "explicit_mods", "stat_text", "help_text"):
                if ib.get(k):
                    meta_parts.append(f"- **{k}**: {ib[k]}")
            if meta_parts:
                lines8.extend(meta_parts)
                lines8.append("")
        body = _snip(p.get("body") or p.get("extract") or "", 1800)
        if body:
            lines8.append(body)
            lines8.append("")

    # Other Conquerors items/uniques/keys compact catalog
    other_conq = [t for t in cats.get("Conquerors of Wraeclast", []) if t not in p0_titles and t in pages]
    if other_conq:
        lines8.append("## 二、1.0《瓦尔克拉斯征服者》其余新暗金/钥匙/通货索引")
        lines8.append("")
        for t in other_conq:
            p = pages[t]
            ib = p.get("infobox") or {}
            summ = ib.get("stat_text") or ib.get("help_text") or ib.get("drop_text") or (p.get("extract") or "").replace("\n", " ")[:220]
            if summ:
                lines8.append(f"- **{t}**：{summ.strip()[:260]}")
        lines8.append("")

    # Complete 97 Pale Sovereign's Demand Affinities (from our authoritative CN/EN dataset!)
    if AFFINITY_PATH.is_file():
        aff_data = json.loads(AFFINITY_PATH.read_text(encoding="utf-8"))
        entries = aff_data.get("entries") or []
        lines8.append(f"## 三、苍白王谕（玉珀 / Pale Sovereign's Demand）全 {len(entries)} 条亲和词缀完整分档表")
        lines8.append("")
        lines8.append("说明：每条亲和词缀的档位数字（1–7）代表身上穿戴带有对应「词缀标签」的装备件数（同一件装备只计 1 次）。")
        lines8.append("")
        for tier_code, tier_cn in (("lesser", "低阶亲和 (Lesser · 19 条 · 1–3 档)"), ("moderate", "中阶亲和 (Moderate · 59 条 · 1–5 档)"), ("greater", "高阶亲和 (Greater · 19 条 · 1–7 档)")):
            group = [e for e in entries if e.get("tier") == tier_code]
            lines8.append(f"### {tier_cn}")
            lines8.append("")
            for e in group:
                steps_str = " ｜ ".join(f"{i+1}件: {s}" for i, s in enumerate(e.get("steps") or []))
                lines8.append(f"- **获得 {e['cn']}** (`Grants {e['en']}`) | 标签：**【{e['tag']}】** | {steps_str}")
            lines8.append("")

    p08 = RAG_DOCS_DIR / "08_poe2wiki_1_0_conquerors_forgemarks_affinities.md"
    p08.write_text("\n".join(lines8), encoding="utf-8")
    print(f"  Wrote {p08.name} ({p08.stat().st_size // 1024} KB)")

    # --- Doc 09: 11 Pinnacle Bosses, Trials (Sekhemas & Chaos) & Drop-Restricted Sources ---
    lines9 = [
        "---",
        "title: PoE2 1.0 十一大巅峰 Boss、丝克玛/混沌试炼与限定掉落来源全索引 (poe2wiki.net 同步)",
        "tags: [poe2wiki, pinnacle-bosses, trial-of-the-sekhemas, trial-of-chaos, drop-restricted, acquisition-recipes, 巅峰Boss, 丝克玛试炼, 混沌试炼, 限定掉落]",
        f"updated: {synced}",
        "---",
        "",
        "# PoE2 1.0 巅峰首领、升华试炼与限定掉落来源权威参考",
        "",
        "## 一、11 大巅峰首领 (Pinnacle Bosses) 详览",
        "",
    ]
    for t in cats.get("Pinnacle bosses", []):
        p = pages.get(t)
        if not p:
            continue
        lines9.append(f"### {t}")
        lines9.append(_snip(p.get("body") or p.get("extract") or "", 1500))
        lines9.append("")

    lines9.append("## 二、丝克玛试炼 (Trial of the Sekhemas) 与 混沌试炼 (The Trial of Chaos)")
    lines9.append("")
    for t in ["Trial of the Sekhemas", "Relic", "The Trial of Chaos", "Drop-restricted item"]:
        p = pages.get(t)
        if not p:
            continue
        lines9.append(f"### {t}")
        lines9.append(_snip(p.get("body") or p.get("extract") or "", 3200 if t == "Trial of the Sekhemas" else 1600))
        lines9.append("")

    # Structured Drop-Restricted Sources from Cargo items + acquisition_recipes
    lines9.append("## 三、PoE2 限定掉落来源索引（Cargo `items` 掉落池与首领限定表）")
    lines9.append("")
    seen_drop = set()
    for r in cargo.get("drop_sources", []):
        nm = html.unescape(_cg(r, "name").strip())
        if not nm or nm in seen_drop:
            continue
        seen_drop.add(nm)
        cls = html.unescape(_cg(r, "class"))
        rar = html.unescape(_cg(r, "rarity"))
        dm = clean_wikitext(_cg(r, "drop_monsters"))
        da = clean_wikitext(_cg(r, "drop_areas"))
        dt_txt = clean_wikitext(_cg(r, "drop_text"))
        parts = [p for p in [f"首领/怪物: {dm}" if dm else "", f"区域: {da}" if da else "", f"说明: {dt_txt}" if dt_txt else ""] if p]
        if parts:
            lines9.append(f"- **{nm}** ({rar} {cls}) — {' | '.join(parts)}")
    lines9.append("")

    if cargo.get("acquisition_recipes"):
        lines9.append("## 四、合成与特殊获取配方表（Cargo `acquisition_recipes`）")
        lines9.append("")
        for r in cargo["acquisition_recipes"]:
            out_nm = html.unescape(_cg(r, "page").strip())
            desc = clean_wikitext(_cg(r, "description"))
            amt = _cg(r, "result_amount").strip()
            if out_nm and desc:
                lines9.append(f"- **{out_nm}**{f' (×{amt})' if amt and amt != '1' else ''}：{desc}")
        lines9.append("")

    p09 = RAG_DOCS_DIR / "09_poe2wiki_pinnacle_bosses_trials_and_drops.md"
    p09.write_text("\n".join(lines9), encoding="utf-8")
    print(f"  Wrote {p09.name} ({p09.stat().st_size // 1024} KB)")

    # --- Doc 10: Acts 5 & 6, Areas Table, Official Core Mechanics, Ailments & 17 Unique Jewels ---
    lines10 = [
        "---",
        "title: PoE2 1.0 第5-6章剧情区域、官方核心机制、全异常状态与 17 颗暗金珠宝参考 (poe2wiki.net 同步)",
        "tags: [poe2wiki, act-5, act-6, oriath, mechanics, ailments, deflection, unique-jewels, 第五章, 第六章, 暗金珠宝]",
        f"updated: {synced}",
        "---",
        "",
        "# PoE2 1.0 第 5–6 章剧情、核心机制公式与 17 颗暗金珠宝参考",
        "",
        "## 一、1.0 新增第 5 章（奥瑞亚）与第 6 章（终章）及任务奖励",
        "",
    ]
    for t in ["Act 5", "Act 6", "The Siege of Oriath", "List of quest rewards"] + cats.get("Act 5 quests", []) + cats.get("Act 6 quests", []):
        p = pages.get(t)
        if not p:
            continue
        lines10.append(f"### {t}")
        lines10.append(_snip(p.get("body") or p.get("extract") or "", 1800))
        lines10.append("")

    # Areas by Act (especially Act 5 & Act 6 & Endgame)
    act_areas = [a for a in cargo.get("areas", []) if _cg(a, "act").strip() in ("5", "6")]
    if act_areas:
        lines10.append("### 第 5–6 章区域与区域等级清单（Cargo `areas`）")
        lines10.append("")
        for a in sorted(act_areas, key=lambda x: (int(_cg(x, "act") or 0), int(_cg(x, "area_level") or 0))):
            lvl = _cg(a, "area_level") or "?"
            lines10.append(
                f"- **Act {_cg(a, 'act')} · {html.unescape(_cg(a, 'name'))}** "
                f"(区域等级 {lvl}, ID: `{_cg(a, 'id')}`"
                f"{', 城镇' if _cg(a, 'is_town_area') == '1' else ''})"
            )
        lines10.append("")

    lines10.append("## 二、官方核心战斗与系统机制词条（poe2wiki.net）")
    lines10.append("")
    mech_list = [
        "Deflection", "Action speed", "Concentration", "Open Weakness", "Effect consumption",
        "Immobilisation", "Luck", "Magnitude", "Non-Stacking Effects", "Runic Inscriptions",
        "Self-damage", "Shade", "Banner", "Dodge roll", "Dual wielding", "Death Summary",
        "Salvage Bench", "Endgame", "Map Device", "Waystone", "Precursor tablet",
    ]
    for t in mech_list:
        p = pages.get(t)
        if not p:
            continue
        lines10.append(f"### {t}")
        lines10.append(_snip(p.get("body") or p.get("extract") or "", 1400))
        lines10.append("")

    lines10.append("## 三、全 13 类异常状态 (Ailments) 官方机制细则")
    lines10.append("")
    for t in cats.get("Ailments", []):
        p = pages.get(t)
        if not p:
            continue
        lines10.append(f"### {t}")
        lines10.append(_snip(p.get("body") or p.get("extract") or "", 1200))
        lines10.append("")

    lines10.append("## 四、全 17 颗核心暗金珠宝 (Unique Jewels) 特殊机制与半径说明")
    lines10.append("")
    for t in cats.get("Unique jewels", []):
        if t == "List of unique jewels":
            continue
        p = pages.get(t)
        if not p:
            continue
        lines10.append(f"### {t}")
        lines10.append(_snip(p.get("body") or p.get("extract") or "", 1100))
        lines10.append("")

    p10 = RAG_DOCS_DIR / "10_poe2wiki_acts56_areas_mechanics_and_jewels.md"
    p10.write_text("\n".join(lines10), encoding="utf-8")
    print(f"  Wrote {p10.name} ({p10.stat().st_size // 1024} KB)")

    # --- Doc 11: Legacy Item Variants & Version History (Anti-Outdated-Guide Defense) ---
    lines11 = [
        "---",
        "title: PoE2 历史版本时间线与 551 条遗产暗金数值改动对照表 (poe2wiki.net 同步)",
        "tags: [poe2wiki, legacy-variants, version-history, patch-notes, 遗产装备, 版本改动]",
        f"updated: {synced}",
        "---",
        "",
        "# PoE2 完整补丁历史与遗产暗金数值改动对照表（防旧攻略误导）",
        "",
        "## 一、PoE2 官方版本发布记录（Cargo `versions`）",
        "",
    ]
    for v in cargo.get("versions", []):
        ver = html.unescape(_cg(v, "version"))
        rdate = html.unescape(_cg(v, "release_date"))
        if ver:
            lines11.append(f"- **Version {ver}**（发布日期：{rdate or 'N/A'}）")
    lines11.append("")
    lines11.append("## 二、遗产暗金数值变更速查（Cargo `legacy_variants`）")
    lines11.append("")
    by_page: dict[str, list[str]] = {}
    for lv in cargo.get("legacy_variants", []):
        pg = html.unescape(_cg(lv, "page").strip())
        ver = html.unescape(_cg(lv, "removal_version").strip())
        st = clean_wikitext(_cg(lv, "explicit_stat_text") or _cg(lv, "stat_text") or _cg(lv, "implicit_stat_text"))
        if pg and st:
            st_one = " ; ".join(ln.strip() for ln in st.splitlines() if ln.strip())[:240]
            by_page.setdefault(pg, []).append(f"[改动/移除于 {ver or '历史版本'}] {st_one}")
    for pg, items in sorted(by_page.items()):
        lines11.append(f"- **{pg}**：{' ｜ '.join(items[:3])}")
    lines11.append("")

    p11 = RAG_DOCS_DIR / "11_poe2wiki_legacy_variants_and_patch_history.md"
    p11.write_text("\n".join(lines11), encoding="utf-8")
    print(f"  Wrote {p11.name} ({p11.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
