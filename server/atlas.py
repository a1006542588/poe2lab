"""全量离线 PoE2 知识库只读单例与天赋星图缓存。"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from engine.agent import DATA_PATH, ROOT, UNIQUES_PATH, ModDatabase

UNIQUE_IMG_DIR = ROOT / "output" / "uniques" / "images"
SKILL_ICON_DIR = ROOT / "output" / "skills" / "icons"
ASC_IMG_DIR = ROOT / "output" / "ascendancies" / "images"
EMO_IMG_DIR = ROOT / "output" / "liquid_emotions" / "images"
PASSIVE_ATLAS_PATH = ROOT / "output" / "passive_tree" / "poe2_passive_atlas.json"
PASSIVE_ASSET_DIR = ROOT / "output" / "passive_tree" / "assets"
BASE_IMG_DIR = ROOT / "output" / "bases" / "images"
CRAFTING_IMG_DIR = ROOT / "output" / "crafting" / "images"
ASSETS_DIR = ROOT / "assets"

PASSIVE_SKIP_TYPES = {"专精"}

_DB_LOCK = threading.Lock()
_DB_INSTANCE: ModDatabase | None = None
_PASSIVE_PAYLOAD: dict | None = None
_PASSIVE_ATLAS: dict | None = None


def get_atlas_db() -> ModDatabase:
    global _DB_INSTANCE
    if _DB_INSTANCE is not None:
        return _DB_INSTANCE
    with _DB_LOCK:
        if _DB_INSTANCE is None:
            _DB_INSTANCE = ModDatabase(DATA_PATH, UNIQUES_PATH)
            from server.mod_intel import get_mod_intel
            get_mod_intel(_DB_INSTANCE)
        return _DB_INSTANCE


def reload_atlas_db() -> ModDatabase:
    """供管理员在刷新爬虫数据后热重载只读内存库。"""
    global _DB_INSTANCE, _PASSIVE_PAYLOAD, _PASSIVE_ATLAS
    with _DB_LOCK:
        _DB_INSTANCE = ModDatabase(DATA_PATH, UNIQUES_PATH)
        from server.mod_intel import get_mod_intel
        get_mod_intel(_DB_INSTANCE)
        _PASSIVE_PAYLOAD = None
        _PASSIVE_ATLAS = None
        return _DB_INSTANCE


def get_passive_atlas() -> dict:
    global _PASSIVE_ATLAS
    if _PASSIVE_ATLAS is not None:
        return _PASSIVE_ATLAS
    with _DB_LOCK:
        if _PASSIVE_ATLAS is None:
            try:
                _PASSIVE_ATLAS = json.loads(PASSIVE_ATLAS_PATH.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _PASSIVE_ATLAS = {"version": "", "images": {}, "icons": [], "index": {}, "frames": {}}
        return _PASSIVE_ATLAS


def get_passive_payload() -> dict:
    global _PASSIVE_PAYLOAD
    if _PASSIVE_PAYLOAD is not None:
        return _PASSIVE_PAYLOAD
    db = get_atlas_db()
    atlas = get_passive_atlas()
    with _DB_LOCK:
        if _PASSIVE_PAYLOAD is not None:
            return _PASSIVE_PAYLOAD
        nodes_out: dict[str, dict] = {}
        for nid, n in db.passive_nodes.items():
            if n.get("is_dnt") or n.get("node_type") in PASSIVE_SKIP_TYPES:
                continue
            if n.get('ascendancy') and n['ascendancy'] not in db.passive_ascendancy_starts:
                continue  # 没有名称或可选入口的占位升华
            if n.get("x") == 0.0 and n.get("y") == 0.0 and not n.get("neighbors"):
                continue
            item = {
                "id": nid,
                "n": n.get("name", ""),
                "t": n.get("node_type", "小天赋"),
                "s": n.get("stats") or [],
                "x": n.get("x", 0.0),
                "y": n.get("y", 0.0),
                "i": n.get("icon_index", -1),
                "g": n.get("group", ""),
                "o": n.get("orbit", 0),
                "oi": n.get("orbit_index", 0),
            }
            asc = n.get("ascendancy") or ""
            if asc:
                item["asc"] = asc
            if n.get("is_notable"):
                item["nb"] = 1
            if n.get("is_keystone"):
                item["kb"] = 1
            if n.get("is_jewel_socket"):
                item["jb"] = 1
            if n.get("is_blighted"):
                item["bl"] = 1
            if n.get("is_free"):
                item["free"] = 1
            if n.get("granted_passive_points"):
                item["gp"] = int(n["granted_passive_points"])
            if n.get("is_multiple_choice"):
                item["mc"] = 1
            if n.get("is_multiple_choice_option"):
                item["mco"] = 1
            if n.get("mc_parent"):
                item["mcp"] = str(n["mc_parent"])
            if n.get("is_multiple_choice_variant"):
                item["mcv"] = 1
            if n.get("variants"):
                item["vr"] = n["variants"]
            if n.get("unlock_asc"):
                item["ua"] = n["unlock_asc"]
            if n.get("unlock_nodes"):
                item["un"] = n["unlock_nodes"]
            if n.get("variant_parent"):
                item["vp"] = str(n["variant_parent"])
            if n.get("variant_effect"):
                item["ve"] = str(n["variant_effect"])
            if n.get("variant_label"):
                item["vl"] = str(n["variant_label"])
            if n.get("variant_placeholder_of"):
                item["vph"] = str(n["variant_placeholder_of"])
            flavour = n.get("flavour_text") or []
            if flavour:
                item["f"] = flavour
            anoint = db.anoints_by_name.get(n.get("name", ""))
            if anoint:
                item["a"] = anoint["recipe_str"]
            nodes_out[nid] = item

        edges_out = []
        seen_edges = set()
        for nid in nodes_out:
            a_asc = nodes_out[nid].get("asc") or ""
            for nb in (db.passive_nodes[nid].get("neighbors") or []):
                if nb in nodes_out:
                    # 严禁在主树与升华孤岛之间（或不同升华之间）画跨树连线，消除横穿整张图的错乱斜线
                    b_asc = nodes_out[nb].get("asc") or ""
                    if a_asc != b_asc:
                        continue
                    pair = (nid, nb) if nid < nb else (nb, nid)
                    if pair not in seen_edges:
                        seen_edges.add(pair)
                        edges_out.append([pair[0], pair[1]])

        degree = {nid: 0 for nid in nodes_out}
        for a, b in edges_out:
            degree[a] += 1
            degree[b] += 1
        for nid, deg in list(degree.items()):
            if deg != 0:
                continue
            if nodes_out[nid].get("bl"):
                nodes_out[nid]["sp"] = 1
            else:
                nodes_out.pop(nid, None)

        _PASSIVE_PAYLOAD = {
            "nodes": nodes_out,
            "edges": edges_out,
            "meta": db.passive_meta,
            "class_starts": db.passive_class_starts,
            "class_groups": db.passive_class_groups,
            "ascendancy_starts": db.passive_ascendancy_starts,
            "points": db.passive_points,
            "constants": db.passive_constants,
            "group_centers": db.passive_group_centers,
            "atlas": {
                "version": atlas.get("version", ""),
                "images": atlas.get("images", {}),
                "icon_count": len(atlas.get("icons") or []),
            },
        }
        return _PASSIVE_PAYLOAD
