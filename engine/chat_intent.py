"""只在本次请求内解析玩家的提问；路由和知识检索共用同一份主题。"""
from __future__ import annotations

import re
from dataclasses import dataclass


_BACKGROUND = re.compile(r"【当前(?:已导入\s*PoB2|\s*PoB2\s*角色背景)", re.I)
_FOLLOW_UP = re.compile(
    r"^(?:那|它|这个|这一|这套|上面|刚才|再|继续|换成|如果|还有|详细|具体|第[一二三四五六七八九十\d]+[颗组套个])"
    r"|(?:呢|怎么办|换什么|便宜点|怎么换|可以吗|行吗|打boss|打首领|速刷)[？?。！!]*$", re.I,
)
_RESET = re.compile(r"换(?:个|一个)?(?:话题|问题|流派|角色|bd)|另外问|不聊|重新开始|从头来", re.I)
_NEW_TOPIC = re.compile(r"戒指|项链|腰带|头盔|手套|胸甲|鞋子|盾牌|武器|做装|洗练|词缀|天赋|升华|流派|装备|底材|构筑|bd", re.I)
_LINK = re.compile(r"辅助|连法|连线|怎么连|能接|能连|能不能插|插槽|几连|第[一二三四五六\d]+颗|validate_skill|[+＋]")
_AMBIGUOUS = {"完美", "隐藏", "闪电", "击退", "穿刺", "感电", "冻结", "触电", "腐蚀", "伏击", "过载", "狂暴", "盛怒", "招架", "奉献"}


def question_text(message: dict) -> str:
    content = message.get("content") or ""
    if isinstance(content, list):
        content = " ".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return _BACKGROUND.split(str(content), maxsplit=1)[0].strip()


def _skill_mentions(db, text: str) -> list[dict]:
    """最长名称优先，避免将「残片效能 II」另认成「效能 II」或把 I 当作 II。"""
    if not db or not text:
        return []
    q = text.lower()
    found = []
    link = _LINK.search(q)
    for skill in db.skills:
        name = skill["name"]
        if name in _AMBIGUOUS and not link:
            continue
        for key in (name, skill.get("english_name"), skill.get("slug")):
            if not key or len(key) < 2:
                continue
            key = key.lower()
            pos = q.find(key)
            if pos < 0:
                continue
            end = pos + len(key)
            if key.isascii() and pos and q[pos-1].isascii() and q[pos-1].isalnum():
                continue
            if key[-1].isascii() and end < len(q) and q[end].isascii() and q[end].isalnum():
                continue
            found.append((pos, end, skill))
            break
    matches = []
    last_end = 0
    for start, end, skill in sorted(found, key=lambda hit: (hit[0], -hit[1])):
        if start >= last_end:
            matches.append(skill)
            last_end = end
    return matches[:8]


@dataclass(frozen=True)
class ChatIntent:
    question: str
    topic: str
    skills: list[dict]
    query: str

    def skill_evidence(self) -> str:
        """只从本地记录构造提示，用户原话和历史回答不能升格为系统指令。"""
        if not self.skills:
            return ""
        lines = ["\n\n【本地技能库精确名称命中，可能为同名词；连法仍需校验，缺失属性不等于零】"]
        for skill in self.skills[:4]:
            props = "；".join(skill.get("properties") or [])
            note = "没有插槽，不可连接辅助。" if "没有插槽" in (skill.get("explicit_mods") or []) else ""
            lines.append(f"{skill['name']} ({skill['slug']}，{skill['category']})：{note}{props[:100]}。{(skill.get('description') or '')[:90]}")
        return "\n".join(lines)

    def exact_answer(self, db) -> dict | None:
        """仅处理无歧义、可由单条记录完整回答的查表题；分析或优化题仍交给模型。"""
        q = self.question.strip().rstrip("?？。")
        if not self.skills or len(q) > 90:
            return None
        main = self.skills[0]
        refs = [{k: s[k] for k in ("name", "slug", "category")} for s in self.skills]
        trace = []
        if len(refs) == 2 and re.fullmatch(
            re.escape(main["name"]) + r"\s*(?:能不能|能否|可以|能)(?:连接|连|接|插)\s*" + re.escape(refs[1]["name"]) + r"\s*吗?", q,
        ):
            if main["category"] == "辅助宝石" or refs[1]["category"] != "辅助宝石":
                return None
            if any(sum(s["name"] == ref["name"] for s in db.skills) != 1 for ref in refs):
                return None
            args = {"main_skill": main["name"], "support_gems": [refs[1]["name"]]}
            result = db.validate_skill_links(**args)
            check = result["checks"][0]
            if "没有插槽" in (main.get("explicit_mods") or []):
                reply = f"不能。{check['reason']}。"
            elif check["valid"] and refs[1]["slug"] in (main.get("supported_by") or []):
                reply = f"可以。{refs[1]['name']} {check['reason']}。这表示可以连接，不代表收益最高。"
            else:
                return None
            trace.append({"name": "validate_skill_links", "args": args, "summary": {
                "main_skill": main["name"], "valid": result["valid_count"], "invalid": result["invalid_count"],
            }})
        elif re.fullmatch(r"(?:那|" + re.escape(main["name"]) + r")?(?:的)?(?:基础)?冷却(?:时间)?(?:是)?(?:呢|多久|多少|几秒)?", q):
            lines = []
            for skill in self.skills:
                cooldown = next((v for v in skill.get("properties") or [] if v.startswith("冷却时间:")), None)
                if not cooldown or skill["category"] == "辅助宝石" or sum(s["name"] == skill["name"] for s in db.skills) != 1:
                    return None
                lines.append(f"- **{skill['name']}**：{cooldown.split(':', 1)[1].strip()}")
                trace.append({"name": "get_skill_detail", "args": {"slug": skill["slug"]}, "summary": {"name": skill["name"]}})
            reply = "基础冷却时间（未计角色修正）：\n" + "\n".join(lines)
        else:
            return None
        return {"reply": reply + "\n\n来源：本地 PoE2 技能库。", "tool_trace": trace, "tool_skills": refs,
                "route_info": {"mode": "local", "experts": [], "reason": "本地技能库直接核对"}}


def understand_chat(messages: list, db=None, tree_context: dict | None = None) -> ChatIntent:
    turns = [question_text(m) for m in messages[-8:] if m.get("role") == "user"]
    question = turns[-1] if turns else ""
    focus = question.split("```", 1)[0][:400]
    skills = _skill_mentions(db, focus)
    topic = ""
    # 只追溯最近的实质问题；用户更换技能或明确换题时，旧实体不参与检索。
    if (len(question) <= 90 and _FOLLOW_UP.search(question) and not _RESET.search(question)
            and not _NEW_TOPIC.search(question) and not skills):
        for earlier in reversed(turns[:-1]):
            earlier = earlier.split("```", 1)[0][:160]
            if not earlier:
                continue
            prior = _skill_mentions(db, earlier)
            if prior or _NEW_TOPIC.search(earlier) or _RESET.search(earlier) or not _FOLLOW_UP.search(earlier) or len(earlier) > 20:
                topic, skills = earlier, prior
                break
    if len(skills) > 1 and re.search(r"(?:怎么|如何)引爆[？?]*$", topic or focus):
        skills = [s for s in skills if s["slug"] != "Detonate"]
    if not skills and tree_context and not topic and not _RESET.search(question) and (
        _LINK.search(focus) or re.search(r"当前|我的|面板|这个技能|这套|冷却|dps", focus, re.I)
    ):
        selected = str(tree_context.get("selected_skill") or "").strip()
        skills = [s for s in _skill_mentions(db, selected[:80]) if selected in (s["name"], s.get("slug"), s.get("english_name"))]
    terms = [s["name"] for s in skills if s["name"] not in focus]
    if topic and not terms:
        terms.append(topic[:100])
    query = " ".join([focus, *terms]).strip()[:400]
    return ChatIntent(question, topic, skills, query)
