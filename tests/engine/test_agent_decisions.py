"""在实际技能库上回放玩家问题；模型调用用可重复的脚本代替。"""
import json

import pytest

from engine import multi_agent as multi
from engine.chat_intent import understand_chat
from server import chat_service as chat
from server.scope_guard import check_poe2_scope
from tests.fixtures import get_db


def questions(*texts):
    return [{"role": "user", "content": t} for t in texts]


@pytest.mark.parametrize("query, expected", [
    ("这套BD只看戒指怎么做", "gear"),
    ("夜刃怎么连？【当前已导入 PoB2 角色】BD 天赋 装备", "skill"),
    ("请使用 `validate_skill_links` 校验成熟 PoB2 角色技能连法，含升华和暗金", "skill"),
    ("这套BD天赋怎么点？", "passive"),
    ("中毒的机制是什么？", "mechanism"),
    ("潜伏者剧毒陷阱和火焰陷阱怎么引爆？", "skill"),
])
def test_specialist_selection(query, expected):
    msgs = questions(query)
    plan = multi.local_route_query(msgs, intent=understand_chat(msgs, get_db()))
    assert plan["expert"] == expected


def test_followup_retrieves_previous_skill_but_switches_on_new_topic():
    db = get_db()
    msgs = questions("暗影大师夜刃怎么连辅助？") + [{"role": "assistant", "content": "错误的火球建议"}]
    for follow in ["那打Boss呢？", "第三颗换什么？"]:
        msgs += questions(follow)
        intent = understand_chat(msgs, db)
        assert check_poe2_scope(msgs)[0]
        assert "夜刃" in intent.query and "火球" not in intent.query
        assert multi.local_route_query(msgs, intent=intent)["expert"] == "skill"
    for new in ["那火焰陷阱呢？", "换个话题，升华怎么点？", "那戒指怎么做？"]:
        assert "夜刃" not in understand_chat(msgs + questions(new), db).query
    assert "夜刃" not in understand_chat(msgs + questions("那戒指怎么做？", "那冷却呢？"), db).query
    assert not check_poe2_scope(questions("第三颗换什么？"))[0]
    assert not check_poe2_scope(msgs + questions("那帮我写个 Python 爬虫脚本"))[0]


def test_skill_evidence_uses_database_and_never_injects_user_text():
    db = get_db()
    intent = understand_chat(questions("残片效能 II 这颗宝石如何？【当前 PoB2 角色背景】夜刃"), db)
    assert [s["name"] for s in intent.skills] == ["残片效能 II"]
    intent = understand_chat(questions("当前技能的冷却？"), db, {"selected_skill": "Fire_Trap"})
    assert "火焰陷阱" in intent.query and "6.00 秒" in intent.skill_evidence()
    assert "当前技能" not in intent.skill_evidence()
    assert understand_chat(questions("火焰陷阱冷却怎么缩短？"), db).exact_answer(db) is None
    answer = understand_chat(questions("夜刃能连野性残暴 I 吗？"), db).exact_answer(db)
    assert "可以" in answer["reply"]


def test_invalid_inputs_never_become_valid_groups_or_meta_carriers():
    db = get_db()
    assert not db.validate_skill_links("夜刃", ["火焰陷阱"])["all_valid"]
    assert not db.validate_skill_links("野性残暴 I", ["致盲 I"])["all_valid"]
    assert not db.validate_skill_links("夜刃", ["野性残暴 I", "Brutality_I"])["all_valid"]
    assert not db.get_skill_detail("Detonate")["supported_by_items"]
    assert "没有插槽" in db.validate_skill_links("引爆", ["效能 I"])["checks"][0]["reason"]
    assert not db.validate_skill_groups([])["all_groups_valid"]
    assert not db.validate_skill_groups([{"main_skill": "不存在的技能"}, {"main_skill": "夜刃"}])["all_groups_valid"]
    assert db.validate_skill_groups([{"main_skill": "引爆"}])["all_groups_valid"]
    assert db.validate_skill_links("躲闪时施放", ["灰烬连射"])["all_valid"]
    assert not db.validate_skill_links("躲闪时施放", ["火焰陷阱"])["all_valid"]
    assert not db.validate_skill_links("诅咒光环", ["夜刃"])["all_valid"]


def test_cross_domain_work_includes_all_reports_and_user_constraints(monkeypatch):
    tasks = {}
    def expert(db, key, msgs, *args, **kwargs):
        tasks[key] = msgs[-1]["content"].split("本轮分工：")[1]
        trace = []
        if key == "skill":
            trace = [{"name": "validate_skill_links", "args": {}, "summary": {"invalid": 1}}]
        return {"expert": key, "label": key, "reply": f"报告-{key}" + "长" * 20000,
                "tool_trace": trace, "tool_skills": {}}

    def synth(base, key, model, msgs, **kw):
        assert "预算30崇高" in msgs[1]["content"] and "预算30崇高" not in msgs[0]["content"]
        assert all("报告-" + k in msgs[-1]["content"] for k in multi.EXPERT_META)
        assert '"invalid":1' in msgs[-1]["content"]
        return {"choices": [{"message": {"content": "已汇总"}}]}

    monkeypatch.setattr(multi, "run_expert", expert)
    monkeypatch.setattr(multi, "call_chat_api", synth)
    res = multi.run_multi_agent(get_db(), questions("预算30崇高", "做两套暗影BD，一种升华一个"), "", "", "test")
    assert res["reply"] == "已汇总" and len(set(tasks.values())) == 4


def test_special_prompt_tool_recovery_and_repeated_call_limit(monkeypatch):
    stages = []
    def fake_model(base, key, model, msgs, tools, **kw):
        stages.append(kw["stage"])
        assert msgs[0]["content"] == "专用提示"
        if tools is None:
            replies = [json.loads(m["content"]) for m in msgs if m.get("role") == "tool"]
            assert len(replies) == 6 and sum("error" in r for r in replies) == 5
            return {"choices": [{"message": {"content": "结束"}}]}
        def tc(name, args):
            return {"id": f"{name}-{len(stages)}", "function": {"name": name, "arguments": args}}
        calls = ([tc("list_metadata", "{}"), tc("get_skill_detail", "bad"), tc("get_skill_detail", '{"slug":[]}')]
                 if len(stages) == 1 else [tc("get_skill_detail", '{"slug":"Detonate"}')])
        return {"choices": [{"message": {"role": "assistant", "tool_calls": calls}}]}

    monkeypatch.setattr(chat, "call_chat_api", fake_model)
    rs = dict(chat.DEFAULT_RUNTIME_SETTINGS, single_max_steps=10)
    res, _, _ = chat.execute_agent_chat(user_id=5, request_id="test", user_messages=questions("夜刃"),
        base_url="", api_key="", model_name="test", fast_model_name="", mode="auto", concise=True,
        runtime_settings=rs, custom_logic=None, unique_tags={}, allowed_tools=["get_skill_detail"],
        custom_system_prompt="专用提示")
    assert res["reply"] == "结束" and len(res["tool_trace"]) == 1 and len(stages) == 5
