"""将 AI 工具输出压缩为界面进度摘要。"""
from __future__ import annotations


def _summarize_single_tool(fn_name: str, result_obj: dict, tool_skills: dict) -> dict:
    if fn_name == "search_mods":
        return {
            "matched_raw_rows": result_obj.get("matched_raw_rows", 0),
            "grouped_count": result_obj.get("grouped_count", 0),
        }
    if fn_name == "calc_mod_probability":
        return {
            "pool_mod_count": result_obj.get("pool_mod_count", 0),
            "total_weight": result_obj.get("total_weight", 0),
            "combined_probability_pct": result_obj.get("combined_probability_pct"),
        }
    if fn_name in ("search_uniques", "search_keywords"):
        return {"matched_count": result_obj.get("matched_count", 0)}
    if fn_name == "get_skill_detail":
        if result_obj.get("slug") and result_obj.get("name"):
            tool_skills[result_obj["slug"]] = {
                "slug": result_obj["slug"],
                "name": result_obj["name"],
                "category": result_obj.get("category", ""),
            }
        return {
            "name": result_obj.get("name"),
            "level_rows": len((result_obj.get("level_effect") or {}).get("rows") or []),
            "supported_by": len(result_obj.get("supported_by_names") or []),
        }
    if fn_name == "rank_skills_by_level":
        top = result_obj.get("top_items") or []
        for it in top:
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
        return {
            "scanned_gems": result_obj.get("scanned_gems", 0),
            "matched_count": result_obj.get("matched_count", 0),
            "top1": f"{top[0]['name']} ({top[0]['metric_value']})" if top else "-",
        }
    if fn_name == "search_skills":
        for it in (result_obj.get("items") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
        return {"matched_count": result_obj.get("matched_count", 0)}
    if fn_name == "search_mechanism":
        for it in (result_obj.get("skills") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
        return {
            "unique_matched_count": result_obj.get("unique_matched_count", 0),
            "mod_matched_count": result_obj.get("mod_matched_count", 0),
            "skill_matched_count": result_obj.get("skill_matched_count", 0),
        }
    if fn_name == "validate_skill_links":
        return {
            "main_skill": result_obj.get("main_skill"),
            "valid": result_obj.get("valid_count"),
            "invalid": result_obj.get("invalid_count"),
        }
    if fn_name == "validate_skill_groups":
        return {
            "total_groups": result_obj.get("total_groups"),
            "all_valid": result_obj.get("all_groups_valid"),
            "est_spirit": result_obj.get("total_estimated_spirit_if_all_active"),
        }
    if fn_name == "search_meta_builds":
        return {
            "matched_count": result_obj.get("matched_count", 0),
            "titles": [b.get("title", "")[:28] for b in (result_obj.get("builds") or [])[:3]],
        }
    if fn_name == "compare_meta_builds":
        return {
            "compared_count": result_obj.get("compared_count", 0),
            "titles": [b.get("title", "")[:24] for b in (result_obj.get("builds") or [])[:4]],
        }
    if fn_name == "rag_search":
        hits = result_obj.get("results") or []
        return {
            "matched_count": result_obj.get("matched_count", len(hits)),
            "elapsed_ms": result_obj.get("elapsed_ms"),
            "top_sources": [f"{h.get('doc_type')}:{h.get('title','')[:18]}" for h in hits[:3]],
        }
    return {"matched_count": result_obj.get("matched_count", 0)}
