"""Exercise candidate selection against the actual 1.0 skill and passive data."""
import json

from engine.agent import dispatch_tool
from engine.build_planner import checked_links, plan_builds
from server.meta_builds import load_meta_builds
from tests.fixtures import get_db


def test_shadow_paths_level_gates_and_adjacent_point_estimates():
    db = get_db()
    plans = plan_builds(db, class_name="暗影", goal="速刷")["plans"]
    assert {p["ascendancy"] for p in plans[:2]} == {"暗影大师", "潜伏者"}
    attack_plan = next(p for p in plans if p["point_options"])
    assert attack_plan["matched_goal"]
    neighbors = db.passive_nodes[db.passive_class_starts["暗影"]]["neighbors"]
    assert all(n["id"] in neighbors for n in attack_plan["point_options"])
    trap_plan = plan_builds(db, main_skill="Shrapnel_Trap", level=25, slots=1)["plans"][0]
    assert not trap_plan["point_options"]
    assert len(trap_plan["supports"]) == 1 and trap_plan["ready"][0]["unlock"] <= 25
    assert all(s["unlock"] > 25 for s in trap_plan["later"]) and len(trap_plan["later"]) >= 1
    result = json.loads(dispatch_tool(db, "plan_builds", {"ascendancy": "潜伏者", "level": 25, "slots": 1}))
    assert result["plans"] and all(s["unlock"] <= 25 for s in result["plans"][0]["ready"])
    assert all(s["unlock"] > 25 for s in result["plans"][0]["later"])
    assert "error" in plan_builds(db, main_skill="Blade_of_Night", level=5)
    assert "error" in plan_builds(db, class_name="暗影", ascendancy="锐眼")
    assert "error" in plan_builds(db, main_skill="震爆弹药")


def test_whole_catalog_validates_and_spirit_adjustment_is_request_local():
    db = get_db()
    refs = [b for b in load_meta_builds()["builds"] if b.get("season") == "1.0"]
    assert refs
    for ref in refs:
        slug = ref["skill_slugs"][0]
        p = plan_builds(db, main_skill=slug)["plans"][0]
        assert p["ready"][0]["slug"] == slug
        assert len(p["supports"]) <= 2
        if p["supports"]:
            assert db.validate_skill_links(slug, [g["slug"] for g in p["supports"]])["all_valid"]
    low = plan_builds(db, main_skill="Galvanic_Rounds", spirit=40)["plans"][0]
    full = plan_builds(db, main_skill="Galvanic_Rounds", spirit=60)["plans"][0]
    assert low["deferred"] == ["幻影射手"] and low["spirit_estimate"] <= 40
    assert not full["deferred"] and full["spirit_estimate"] == 60


def test_repair_keeps_valid_links_and_never_overwrites_the_original_verdict():
    db = get_db()
    result = checked_links(db, "夜刃", ["火焰陷阱", "致盲 I"])
    assert not result["all_valid"] and result["repair"]["remove"] == ["火焰陷阱"]
    revised = result["repair"]["replacement"]
    assert "致盲 I" in revised and db.validate_skill_links("夜刃", revised)["all_valid"]
    assert checked_links(db, "引爆", ["效能 I"])["repair"]["replacement"] == []
    assert "repair" not in checked_links(db, "夜刃", ["不存在的辅助"])
    assert "repair" not in checked_links(db, "躲闪时施放", ["灰烬连射"])
