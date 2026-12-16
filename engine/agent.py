#!/usr/bin/env python3
"""
流放之路2（PoE2）装备词缀问答 Agent Demo

特点：
- 零第三方依赖（仅使用 Python 标准库），支持任意 OpenAI 兼容接口
  （OpenAI / DeepSeek / 通义千问 / 硅基流动 / Kimi / OpenRouter / Ollama 等）。
- 直接读取 output/poe2_mods.jsonl 与 output/md/00_词缀数据说明.md，
  通过 Function Calling 做精确查询与权重概率计算（不需要向量 RAG）。

使用方式：
  1. 复制 desktop/.env.example 为项目根目录的 .env 并填入你的 API_KEY / BASE_URL / MODEL
  2. 运行交互对话：python3 -m engine.agent
  3. 无 API Key 本地测试工具：python3 -m engine.agent --test-tools
"""
from __future__ import annotations
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from pathlib import Path

try:
    from server.request_context import (
        CTX_CUSTOM_LOGIC,
        CTX_RUNTIME_SETTINGS,
        CTX_TOOL_CACHE,
        CTX_TREE_CONTEXT,
        CTX_UNIQUE_TAGS,
        CTX_USAGE_COLLECTOR,
        extract_usage_from_response,
    )
except ImportError:  # 兼容纯单机模式
    CTX_CUSTOM_LOGIC = None
    CTX_RUNTIME_SETTINGS = None
    CTX_TOOL_CACHE = None
    CTX_TREE_CONTEXT = None
    CTX_UNIQUE_TAGS = None
    CTX_USAGE_COLLECTOR = None
    extract_usage_from_response = None

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "output" / "poe2_mods.jsonl"
UNIQUES_PATH = ROOT / "output" / "uniques" / "poe2_uniques.jsonl"
UNIQUE_TAGS_PATH = ROOT / "output" / "uniques" / "unique_tags.json"
SKILLS_PATH = ROOT / "output" / "skills" / "poe2_skills.jsonl"
KEYWORDS_PATH = ROOT / "output" / "keywords" / "poe2_keywords.jsonl"
PASSIVE_GRAPH_PATH = ROOT / "output" / "passive_tree" / "poe2_passive_graph.json"
ASCENDANCIES_PATH = ROOT / "output" / "ascendancies" / "poe2_ascendancies.jsonl"
EMOTIONS_PATH = ROOT / "output" / "liquid_emotions" / "poe2_emotions.jsonl"
ANOINTS_PATH = ROOT / "output" / "liquid_emotions" / "poe2_anoints.jsonl"
BASES_PATH = ROOT / "output" / "bases" / "poe2_bases.jsonl"
VAAL_ENCHANTS_PATH = ROOT / "output" / "bases" / "poe2_vaal_enchants.jsonl"
CRAFTING_PATH = ROOT / "output" / "crafting" / "poe2_crafting.jsonl"
CUSTOM_LOGIC_PATH = ROOT / "output" / "custom_logic.md"
SETTINGS_PATH = ROOT / "output" / "runtime_settings.json"
DOC_PATH = ROOT / "output" / "md" / "00_词缀数据说明.md"

# 确定性黑话 / 外号 / 简繁同义词归一化（仅精确整词匹配的短词，避免误伤长词）
SLANG_EXACT_MAP: dict[str, str] = {
    "切": "消减预兆",
    "瓦": "腐化",
    "mom": "心灵升华",
    "eb": "异能魔力",
    "es": "能量护盾",
}

# 确定性黑话 / 外号 / 台服词映射（单次正则按长度降序匹配，避免嵌套替换）
SLANG_SUBSTR_MAP: dict[str, str] = {
    # 工艺 / 预兆
    "削切预兆": "消减预兆",
    "削切": "消减预兆",
    # 暗金外号
    "尿布头": "靛蓝之冠",
    "大血甲": "冈姆的壮志",
    "球杖": "阿多尼娅的自我",
    "银叉": "符文猎手的呼唤",
    "寡妇弓": "遗孀之雹",
    "小鸟弓": "骤雨之弦",
    "帝王杖": "暗影的重负",
    "女王杖": "阿兹里的统治",
    "狼杖": "森林灵像",
    "黑鸡爪": "幻梦者之掌",
    "鸡爪": "神圣之火",
    "大脸手": "毁面者",
    "中毒手": "毒疫之指",
    "女王手": "阿兹里的捷思",
    "智手": "智行之手",
    "偷盾手": "精华收割器",
    "雷弹项链": "暴风之语",
    "百属": "均衡之符",
    "卡戒": "卡兰德之触",
    "火花项链": "烈火繁花",
    "冰花项链": "黄昏花瓣",
    "狼头": "极地之眼",
    "狼頭": "极地之眼",
    "极地之嗥": "极地之眼",
    "極地之嗥": "极地之眼",
    "盛怒手": "死神铰链",
    "扑杀手": "恐惧之翼",
    "药水衣": "幻梦曲",
    "华服": "无生之辱",
    "女王衣": "阿兹里的威权",
    "精魂法器": "明光丝缕",
    "打宝箭袋": "卡迪罗的赌局",
    "独创": "奇思妙想",
    "分叉矛": "纠缠之舌",
    "神巅矛": "天选之人",
    "女王矛": "阿兹里的蔑视",
    # 机制 / 台服常用词
    "撲殺": "终结",
    "扑杀": "终结",
    "爆伤": "暴击伤害",
}

_SLANG_SUBSTR_LOWER: dict[str, str] = {k.lower(): v for k, v in SLANG_SUBSTR_MAP.items()}
_SLANG_SUBSTR_RE = re.compile(
    "|".join(re.escape(k) for k in sorted(SLANG_SUBSTR_MAP, key=len, reverse=True)),
    re.IGNORECASE,
)


def normalize_query_text(text: str) -> str:
    """将单个检索词或短语中的玩家黑话、外号及简繁异体归一化为库内标准词。"""
    s = (text or "").strip()
    if not s:
        return ""
    exact = SLANG_EXACT_MAP.get(s.lower())
    if exact:
        return exact
    return _SLANG_SUBSTR_RE.sub(lambda m: _SLANG_SUBSTR_LOWER[m.group(0).lower()], s)


def normalize_keywords(keywords: list[str] | None) -> list[str]:
    """对关键词列表逐项执行黑话/外号归一化。"""
    out: list[str] = []
    for kw in keywords or []:
        norm = normalize_query_text(kw)
        if norm:
            out.append(norm)
    return out


def format_slang_prompt_block() -> str:
    """生成注入 System Prompt 的黑话/外号权威映射表，防止模型凭 PoE1 记忆自行猜测。"""
    pairs = [f"{k}→{v}" for k, v in SLANG_EXACT_MAP.items()]
    pairs.extend(f"{k}→{v}" for k, v in SLANG_SUBSTR_MAP.items())
    return (
        "\n\n## PoE2 玩家外号与黑话权威映射（严禁自行脑补或联想 1 代外号！必须严格按此表并用标准名查库）\n"
        + "；".join(pairs)
        + "\n"
    )

DEFAULT_RUNTIME_SETTINGS = {
    # —— 模型 / 请求层（设置中心 → 模型与 API）——
    # context_window：模型真实能吃下的 token 数，用来裁剪历史与工具结果（不是 API 参数，只是本地预算）
    "context_window": 64000,
    # max_output_tokens：单次回复上限；0 = 不下发 max_tokens，交给服务商默认值
    "max_output_tokens": 0,
    # request_timeout_sec：单次模型请求的读超时（SSE 流式下 150s 无新字节即可判定超时，避免静默卡死 500+ 秒）
    "request_timeout_sec": 150,
    # —— Agent 循环层（设置中心 → 检索与返回上限）——
    "temperature": 0.0,
    "require_tool_first": True,
    # 控制单次工具调用轮次，兼顾多段检索准确度与单次成本可控
    "single_max_steps": 6,
    "expert_max_steps": 4,
    "limit_mods": 80,
    "limit_uniques": 40,
    "limit_bases": 35,
    "limit_skills": 30,
    "limit_passives": 30,
    "limit_anoints": 30,
    "limit_keywords": 15,
    "limit_mech_uniques": 35,
    "limit_mech_mods": 40,
    "limit_mech_skills": 40,
    "limit_rank_top_n": 20,
}


# —— 技能宝石标签条（对照 poe2db 技能宝石页的关键词筛选）——
# 只用来给同次数的标签排个稳定顺序；实际展示按出现次数降序，常见标签排在前面。
SKILL_TAG_ORDER = [
    "伙伴", "光环", "冰霜", "印记", "危害", "双足飞龙形态", "变形", "召唤生物", "可重复",
    "吟唱", "命令", "咒祈", "图腾", "增益", "层数", "巨熊形态", "引爆", "弹药", "战吼",
    "打击", "投射物", "持续性技能", "持续时间", "捷", "攻击", "效果区域", "新星", "旅行",
    "旗帜", "条件", "植物技能与蔓生", "榴弹", "残片", "永久性", "法术", "法球", "混沌",
    "清算", "火焰", "物理", "狼人形态", "猛击", "融合", "触发", "诅咒", "近战", "连锁",
    "闪电", "非凡", "风暴", "风系", "秘术", "弓", "锤", "元素", "战矛", "战弩", "节杖", "原始",
]
_SKILL_TAG_CATEGORY_RE = re.compile(r"^类别\s*[:：]\s*")
_SKILL_TAG_NOISE_RE = re.compile(r"^(等级|Level|需求|Requires)\s*[:：]")


def normalize_skill_tag(raw: str) -> str:
    """把宝石卡片的标签行清洗成筛选用标签。

    辅助宝石的 `类别: 晕眩` 只留分类名 `晕眩`（玩家真正会去筛的词）；
    `等级: (1—20)` 这类属性行根本不是标签，直接丢掉。
    """
    tag = _SKILL_TAG_CATEGORY_RE.sub("", (raw or "").strip())
    if not tag or _SKILL_TAG_NOISE_RE.match(tag):
        return ""
    return tag


def skill_tags_of(skill: dict) -> set[str]:
    return {t for t in (normalize_skill_tag(x) for x in (skill.get("tags") or "").split(",")) if t}


def sanitize_runtime_settings(updates: dict, base: dict | None = None, clamp_ranges: dict | None = None) -> dict:
    """将输入参数清洗到合法区间，供本地保存与多租户请求级隔离共用。"""
    cfg = dict(base if base is not None else DEFAULT_RUNTIME_SETTINGS)
    ranges = clamp_ranges or SETTING_RANGES
    for k, v in (updates or {}).items():
        if k not in DEFAULT_RUNTIME_SETTINGS:
            continue
        default_val = DEFAULT_RUNTIME_SETTINGS[k]
        if isinstance(default_val, bool):
            cfg[k] = _coerce_bool(v)
        elif isinstance(default_val, int):
            low, high = ranges.get(k, (1, 300))
            try:
                cfg[k] = max(low, min(high, int(v)))
            except (TypeError, ValueError):
                pass
        elif isinstance(default_val, float):
            try:
                cfg[k] = max(0.0, min(2.0, round(float(v), 2)))
            except (TypeError, ValueError):
                pass
    return cfg


def load_runtime_settings() -> dict:
    if CTX_RUNTIME_SETTINGS is not None:
        scoped = CTX_RUNTIME_SETTINGS.get()
        if scoped is not None:
            cfg = dict(DEFAULT_RUNTIME_SETTINGS)
            for k, v in scoped.items():
                if k in cfg:
                    cfg[k] = v
            return cfg
    cfg = dict(DEFAULT_RUNTIME_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for k, v in saved.items():
                    if k in cfg:
                        cfg[k] = v
        except Exception:
            pass
    return cfg


def get_custom_logic() -> str:
    """读取当前上下文（用户级）或本地默认的 custom_logic 文本。"""
    if CTX_CUSTOM_LOGIC is not None:
        scoped = CTX_CUSTOM_LOGIC.get()
        if scoped is not None:
            return scoped.strip()
    return CUSTOM_LOGIC_PATH.read_text(encoding="utf-8").strip() if CUSTOM_LOGIC_PATH.exists() else ""


def format_tree_context_prompt_block() -> str:
    """若用户勾选了「携带右侧天赋树」，将其已点盘面摘要注入 Prompt 末尾。"""
    if CTX_TREE_CONTEXT is None:
        return ""
    tc = CTX_TREE_CONTEXT.get()
    if not isinstance(tc, dict) or not tc.get("allocated_ids"):
        return ""
    cls_name = tc.get("class_name") or "未指定职业"
    asc_name = tc.get("ascendancy_name") or "未选升华"
    pts = tc.get("allocated_count") or len(tc.get("allocated_ids") or [])
    keystones = tc.get("keystones") or []
    notables = tc.get("notables") or []
    anoints = tc.get("anoints") or []
    lines = [
        "\n\n## 用户当前右侧天赋树已点盘面（已开启反向联动）",
        f"- 职业：{cls_name} ｜ 升华：{asc_name} ｜ 已点节点数：{pts}",
    ]
    if keystones:
        lines.append(f"- 已点基石天赋：{', '.join(keystones[:20])}")
    if notables:
        lines.append(f"- 已点核心大点（部分）：{', '.join(notables[:35])}")
    if anoints:
        lines.append(f"- 已标记涂油：{', '.join(anoints[:10])}")
    # 自动调用 PoB2 实时计算引擎注入当前盘面的精确攻防基线，供 AI 零误差分析与 A/B 对比
    try:
        from server.pob2_calc import calculate_pob2_build
        calc = calculate_pob2_build(
            class_name=str(tc.get("class_name") or ""),
            ascendancy_name=str(tc.get("ascendancy_name") or ""),
            level=int(tc.get("level") or 90),
            main_node_ids=[str(x) for x in (tc.get("allocated_ids") or [])],
            asc_node_ids=[str(x) for x in (tc.get("asc_allocated_ids") or [])],
            anoint_node_id=str(tc.get("anoint_id") or ""),
            selected_skill=str(tc.get("selected_skill") or ""),
        )
        if calc.get("ok"):
            off = calc.get("offense") or {}
            df = calc.get("defense") or {}
            at = calc.get("attributes") or {}
            sk = calc.get("active_skill") or {}
            lines.append(
                f"- 仅天赋与基准装备试算，未计实际装备和连线，非角色实测（{sk.get('name','')} Lv.{sk.get('effective_level',20)}）："
                f"DPS {off.get('total_dps',0):.0f}（均伤 {off.get('avg_hit',0):.0f} × {off.get('rate',0):.2f}/s，"
                f"增伤 +{off.get('total_inc_pct',0)}%，暴击 {off.get('crit_chance_pct',0)}% / {off.get('crit_mult_pct',200)}%）；"
                f"生命 {df.get('life',0)} / 护盾 {df.get('energy_shield',0)} / 魔力 {df.get('mana',0)} / 精魂 {df.get('spirit',100)}；"
                f"EHP {df.get('ehp',0)} / 物理最高承伤 {df.get('phys_max_hit',0)}；"
                f"异界抗性 火{df.get('fire_res',-60)}%/冰{df.get('cold_res',-60)}%/电{df.get('light_res',-60)}%/混{df.get('chaos_res',0)}%；"
                f"力{at.get('str',0)}/敏{at.get('dex',0)}/智{at.get('int',0)}"
            )
    except Exception:
        pass
    lines.append(
        "- 当用户问「从当前天赋再补多少点能到 XX」「如何优化当前盘面」「换装/加点提升多少」时，必须优先调用 `shortest_passive_path_from_allocated` 计算增量点数，并调用 `calculate_build_stats` 做 A/B 实算对比！"
    )
    return "\n".join(lines) + "\n"


# 整数型设置各自的合法区间；没列出来的沿用 1~300（返回条数一类参数够用了）
SETTING_RANGES = {
    "context_window": (2000, 2_000_000),
    "max_output_tokens": (0, 200_000),
    "request_timeout_sec": (10, 1800),
    "single_max_steps": (1, 60),
    "expert_max_steps": (1, 40),
}


_TRUTHY_STRINGS = {"1", "true", "yes", "on", "是", "开"}
_FALSY_STRINGS = {"0", "false", "no", "off", "否", "关", ""}


def _coerce_bool(value) -> bool:
    """字符串布尔按字面意思解析，避免 bool("false") is True 这种坑。"""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUTHY_STRINGS:
            return True
        if text in _FALSY_STRINGS:
            return False
    return bool(value)


def save_runtime_settings(updates: dict) -> dict:
    cfg = load_runtime_settings()
    for k, v in (updates or {}).items():
        if k not in DEFAULT_RUNTIME_SETTINGS:
            continue
        default_val = DEFAULT_RUNTIME_SETTINGS[k]
        if isinstance(default_val, bool):
            cfg[k] = _coerce_bool(v)
        elif isinstance(default_val, int):
            low, high = SETTING_RANGES.get(k, (1, 300))
            try:
                cfg[k] = max(low, min(high, int(v)))
            except (TypeError, ValueError):
                pass
        elif isinstance(default_val, float):
            try:
                cfg[k] = max(0.0, min(2.0, round(float(v), 2)))
            except (TypeError, ValueError):
                pass
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


# ---------------------------------------------------------------------------
# 1.5 上下文窗口预算（历史裁剪 + 工具结果裁剪）
#
# context_window 只影响「本地发什么给模型」，不是 API 参数：模型窗口只有 64K 时硬塞 200K
# 历史只会换来 400 invalid_request_error 或者被服务商静默截断（前端看到的就是答非所问）。
# 所以这里统一做两件事：
#   1) 历史超预算就丢最早的几轮（系统提示词与最新提问永远保留）；
#   2) 单条工具结果超预算就截断（一次 search_mods 能返回上万个中文字符）。
# ---------------------------------------------------------------------------
CONTEXT_FILL_RATIO = 0.85   # 只用窗口的 85%，剩下的留给回复正文与分词误差
TOOL_RESULT_SHARE = 0.15    # 单条工具结果最多占窗口的 15%
CHARS_PER_TOKEN = 2.5       # token → 字符的保守换算（中文约 1 字 1 token，ASCII 约 4 字符 1 token）


def estimate_tokens(text: str) -> int:
    """粗估 token：CJK 字符按 1 字 ≈ 1 token，其余按 3 字符 ≈ 1 token（偏保守）。"""
    if not text:
        return 0
    cjk = 0
    for ch in text:
        code = ord(ch)
        if 0x2E80 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF or 0xFF00 <= code <= 0xFFEF:
            cjk += 1
    other = len(text) - cjk
    return cjk + other // 3 + (1 if other % 3 else 0)


def estimate_messages_tokens(messages: list) -> int:
    total = 0
    for m in messages or []:
        content = m.get("content") or ""
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        total += estimate_tokens(content) + 4  # 每条消息的 role/分隔符开销
    return total


def context_budget(context_window: int | None = None, reserve_tokens: int = 0) -> int:
    """这一次请求最多能给「系统提示词 + 历史」用多少 token。"""
    if context_window is None:
        context_window = load_runtime_settings()["context_window"]
    usable = int(max(2000, context_window) * CONTEXT_FILL_RATIO) - max(0, int(reserve_tokens or 0))
    return max(1024, usable)


def trim_messages_to_context(
    history: list,
    budget: int,
) -> tuple[list, int]:
    """按预算从最旧的消息开始丢，返回 (保留的消息, 丢弃条数)。

    - 最新一条消息永远保留：否则这一轮就等于没问。
    - 裁剪后不能以 assistant 开头（它对应的提问已经被裁掉了），最多保留到只剩一条。
    - 不处理 tool / assistant(tool_calls) 配对：历史里的多步工具调用由调用方先整理成纯文本历史。
    """
    msgs = list(history or [])
    if not msgs:
        return [], 0
    kept: list = []
    used = 0
    for m in reversed(msgs):
        cost = estimate_messages_tokens([m])
        if kept and used + cost > budget:
            break
        kept.append(m)
        used += cost
    kept.reverse()
    while len(kept) > 1 and (kept[0].get("role") or "") != "user":
        kept.pop(0)
    return kept, len(msgs) - len(kept)


def prepare_messages(
    system_text: str,
    history: list,
    context_window: int | None = None,
    reserve_tokens: int = 0,
) -> tuple[list, int]:
    """组装 [system] + 裁剪后的历史；有裁剪时在系统提示词里说明，避免模型以为看全了对话。"""
    if context_window is None or reserve_tokens == 0:
        rs = load_runtime_settings()
        context_window = rs["context_window"] if context_window is None else context_window
        reserve_tokens = reserve_tokens or rs["max_output_tokens"]
    budget = context_budget(context_window, reserve_tokens) - estimate_tokens(system_text)
    kept, dropped = trim_messages_to_context(history, max(256, budget))
    if dropped:
        system_text = (
            f"{system_text}\n\n"
            f"（提示：更早的 {dropped} 条对话已因上下文窗口 context_window={context_window} 被省略，"
            "请只基于当前可见内容回答；需要旧信息时请让用户重述关键点。）"
        )
    return [{"role": "system", "content": system_text}] + kept, dropped


def clip_tool_result(
    text: str,
    context_window: int | None = None,
    label: str = "工具结果",
) -> str:
    """把单条工具结果裁到窗口的一个固定份额内，避免一次检索吃掉整轮上下文。"""
    if not text:
        return text
    if context_window is None:
        context_window = load_runtime_settings()["context_window"]
    max_chars = max(800, int(context_window * TOOL_RESULT_SHARE * CHARS_PER_TOKEN))
    if len(text) <= max_chars:
        return text
    return (
        f"{text[:max_chars]}\n"
        f"…（{label}过长已截断：原始 {len(text)} 字符，只给了前 {max_chars} 字符。"
        "把检索条件写窄一点，或在 设置中心 → 模型与 API 调大上下文窗口 context_window）"
    )


TOOL_STUB = "（较早的工具结果已因上下文窗口不足被省略；需要这些数据请重新检索一次）"


def shrink_messages_to_budget(messages: list, budget: int, keep_recent: int = 2) -> list:
    """单轮工具循环里超预算时的兜底：只把较早的 tool 结果正文换成占位符。

    绝不能像裁剪历史那样整条删消息——assistant 的 tool_calls 与 tool 结果必须成对，
    删一条就是 400。所以这里保结构、丢正文，且最近 keep_recent 条工具结果原样留着
    （模型下一步通常正在用它们）。

    如果连「只留最近几条」都还超预算，就继续收紧到 1 条、0 条：宁可让模型重新检索，
    也不要把注定 400 的请求发出去。落到 0 条时结果里只剩占位符，模型会自己再查一次。
    """
    if not messages or estimate_messages_tokens(messages) <= budget:
        return messages
    tool_indexes = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    for keep in (keep_recent, 1, 0):
        for i in (tool_indexes[:-keep] if keep else tool_indexes):
            if estimate_messages_tokens(messages) <= budget:
                return messages
            messages[i] = {**messages[i], "content": TOOL_STUB}
        if estimate_messages_tokens(messages) <= budget:
            break
    return messages


ENV_PATH = ROOT / ".env"


# ---------------------------------------------------------------------------
# 1. 配置加载
# ---------------------------------------------------------------------------
def load_dotenv(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


# ---------------------------------------------------------------------------
# 2. 词缀数据库（内存加载，1.8 万条约 0.1 秒）
# ---------------------------------------------------------------------------
class ModDatabase:
    def __init__(self, jsonl_path: Path, uniques_path: Path | None = None):
        if not jsonl_path.exists():
            raise FileNotFoundError(f"未找到词缀数据：{jsonl_path}")
        self.mods = [
            json.loads(line)
            for line in jsonl_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.categories = sorted({m["category"] for m in self.mods})
        self.groups = sorted({m["category_group"] for m in self.mods})
        self.sources = sorted({m["source"] for m in self.mods})

        u_path = uniques_path or UNIQUES_PATH
        if u_path.exists():
            self.uniques = [
                json.loads(line)
                for line in u_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        else:
            self.uniques = []
        self.unique_classes = sorted({u["item_class"] for u in self.uniques if u.get("item_class")})
        self.unique_tabs = sorted({u["tab"] for u in self.uniques if u.get("tab")})
        self.unique_tags_path = UNIQUE_TAGS_PATH
        self.unique_tags: dict[str, list[str]] = self._load_unique_tags()

        self.skills = self._load_jsonl(SKILLS_PATH)
        self.skills_by_slug = {s["slug"]: s for s in self.skills if s.get("slug")}
        # 以宝石正文的插槽限制为准；抓取的 Supported By 可能仍列出通用辅助。
        for skill in self.skills:
            if "没有插槽" in (skill.get("explicit_mods") or []):
                skill["supported_by"] = []
                skill["recommended_supports"] = []
        # 标签条词表与每颗宝石的标签集合：启动时算一次，之后每次筛选都只是集合比对
        self.skill_tag_sets, self.skill_facets = self._build_skill_tag_index()
        self.keywords = self._load_jsonl(KEYWORDS_PATH)
        self.keywords_by_alias: dict[str, dict] = {}
        for kw in self.keywords:
            for a in kw.get("aliases") or [kw.get("name", "")]:
                if a:
                    self.keywords_by_alias[a] = kw

        # 天赋树图结构
        if PASSIVE_GRAPH_PATH.exists():
            pg = json.loads(PASSIVE_GRAPH_PATH.read_text(encoding="utf-8"))
            self.passive_nodes: dict[str, dict] = pg.get("nodes", {})
            self.passive_class_starts: dict[str, str] = pg.get("class_starts", {})
            self.passive_valid_list: list[dict] = [
                n for n in self.passive_nodes.values()
                if not n.get("is_dnt") and (n.get("name") or n.get("stats"))
            ]
            # 前端规划器需要的图元信息：职业组/升华起点/点数/轨道常量/分组圆心
            self.passive_meta: dict = pg.get("meta", {})
            self.passive_class_groups: list[dict] = pg.get("class_groups", [])
            self.passive_ascendancy_starts: dict[str, str] = pg.get("ascendancy_starts", {})
            self.passive_points: dict = pg.get("points", {})
            self.passive_constants: dict = pg.get("constants", {})
            self.passive_group_centers: dict = pg.get("group_centers", {})
        else:
            self.passive_nodes = {}
            self.passive_class_starts = {}
            self.passive_valid_list = []
            self.passive_meta = {}
            self.passive_class_groups = []
            self.passive_ascendancy_starts = {}
            self.passive_points = {}
            self.passive_constants = {}
            self.passive_group_centers = {}

        self.ascendancies = self._load_jsonl(ASCENDANCIES_PATH)
        self.emotions = self._load_jsonl(EMOTIONS_PATH)
        self.anoints = self._load_jsonl(ANOINTS_PATH)
        self.anoints_by_name = {a["name"]: a for a in self.anoints if a.get("name")}
        self.bases = self._load_jsonl(BASES_PATH)
        for b in self.bases:
            b["_metrics"] = self._parse_base_metrics(b)
        self.base_groups = list(dict.fromkeys(b["group"] for b in self.bases if b.get("group")))
        self.base_categories = list(dict.fromkeys(b["category"] for b in self.bases if b.get("category")))
        self.vaal_enchants = self._load_jsonl(VAAL_ENCHANTS_PATH)
        self.vaal_categories = list(dict.fromkeys(v["category"] for v in self.vaal_enchants if v.get("category")))
        self.crafting = self._load_jsonl(CRAFTING_PATH)
        self.crafting_categories = list(dict.fromkeys(c["category"] for c in self.crafting if c.get("category")))

    @staticmethod
    def _load_jsonl(path: Path) -> list[dict]:
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def _load_unique_tags(self) -> dict[str, list[str]]:
        if not self.unique_tags_path.exists():
            return {}
        try:
            data = json.loads(self.unique_tags_path.read_text(encoding="utf-8"))
            return {k: list(v) for k, v in data.items() if isinstance(v, list)}
        except Exception:
            return {}

    def set_unique_tags(self, slug: str, tags: list[str]) -> list[str]:
        cleaned = []
        for t in tags:
            t = str(t).strip()
            if t and t not in cleaned:
                cleaned.append(t)
        if cleaned:
            self.unique_tags[slug] = cleaned
        else:
            self.unique_tags.pop(slug, None)
        self.unique_tags_path.parent.mkdir(parents=True, exist_ok=True)
        self.unique_tags_path.write_text(
            json.dumps(self.unique_tags, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return cleaned

    def _active_unique_tags(self) -> dict[str, list[str]]:
        if CTX_UNIQUE_TAGS is not None:
            scoped = CTX_UNIQUE_TAGS.get()
            if scoped is not None:
                return scoped
        return self.unique_tags

    def all_custom_unique_tags(self) -> list[str]:
        return sorted({t for tags in self._active_unique_tags().values() for t in tags})

    @staticmethod
    def _max_number(text: str) -> float:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]
        return max(nums) if nums else 0.0

    def list_metadata(self) -> dict:
        by_group = defaultdict(set)
        for m in self.mods:
            by_group[m["category_group"]].add(m["category"])
        return {
            "total_records": len(self.mods),
            "categories_by_group": {g: sorted(v) for g, v in sorted(by_group.items())},
            "sources": self.sources,
            "total_uniques": len(self.uniques),
            "unique_tabs": self.unique_tabs,
            "unique_classes": self.unique_classes,
            "unique_custom_tags": self.all_custom_unique_tags(),
            "total_skills": len(self.skills),
            "total_keywords": len(self.keywords),
            "total_passives": len(self.passive_valid_list),
            "total_ascendancies": len(self.ascendancies),
            "total_anoints": len(self.anoints),
            "total_bases": len(self.bases),
            "base_groups": self.base_groups,
            "base_categories": self.base_categories,
            "total_vaal_enchants": len(self.vaal_enchants),
            "vaal_categories": self.vaal_categories,
            "total_crafting": len(self.crafting),
            "crafting_categories": self.crafting_categories,
        }

    @staticmethod
    def _parse_base_metrics(b: dict) -> dict[str, float]:
        stats = b.get("stats") or {}
        def _num(val: str) -> float:
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(val))]
            if not nums:
                return 0.0
            return sum(nums) / len(nums) if "-" in str(val) or "—" in str(val) else nums[0]

        phys = _num(stats.get("物理伤害", ""))
        aps = _num(stats.get("每秒攻击次数", ""))
        crit = _num(stats.get("暴击率", ""))
        armour = _num(stats.get("护甲", ""))
        evasion = _num(stats.get("闪避值", ""))
        es = _num(stats.get("能量护盾", ""))
        ward = _num(stats.get("符文结界", ""))
        block = _num(stats.get("格挡几率", ""))
        spirit = _num(stats.get("精魂", ""))
        phys_dps = round(phys * aps, 1) if phys and aps else 0.0
        return {
            "phys_dps": phys_dps,
            "aps": aps,
            "crit": crit,
            "armour": armour,
            "evasion": evasion,
            "es": es,
            "ward": ward,
            "block": block,
            "spirit": spirit,
        }

    def search_bases(
        self,
        keywords: list[str] | None = None,
        group: str | None = None,
        category: str | None = None,
        min_req_level: int | None = None,
        max_req_level: int | None = None,
        has_implicit: bool = False,
        sort_by: str = "req_level",
        limit: int = 35,
    ) -> dict:
        """检索 1,764 件 PoE2 装备底材，支持按大类/部位/等级/固有词缀筛选，并按物理 DPS/护甲/闪避/护盾/暴击/攻速/需求等级排序。"""
        kws = [k.lower() for k in normalize_keywords(keywords)]
        g_filter = (group or "").strip()
        c_filter = (category or "").strip()
        matched = []
        for b in self.bases:
            if g_filter and b.get("group") != g_filter:
                continue
            if c_filter and b.get("category") != c_filter and c_filter.lower() not in (b.get("category_slug") or "").lower():
                continue
            lv = b.get("req_level")
            if min_req_level is not None and (lv is None or lv < min_req_level):
                continue
            if max_req_level is not None and (lv is not None and lv > max_req_level):
                continue
            if has_implicit and not (b.get("implicits") or b.get("granted_skills")):
                continue
            if kws:
                hay = " ".join([
                    b.get("name", ""),
                    b.get("name_en", ""),
                    b.get("group", ""),
                    b.get("category", ""),
                    b.get("requirements", ""),
                    " ".join(b.get("properties") or []),
                    " ".join(b.get("implicits") or []),
                    " ".join(b.get("explicits") or []),
                    " ".join(b.get("descriptions") or []),
                    " ".join(b.get("granted_skills") or []),
                ]).lower()
                if not all(k in hay for k in kws):
                    continue
            matched.append(b)

        sb = (sort_by or "req_level").strip().lower()
        if sb in ("phys_dps", "armour", "evasion", "es", "ward", "crit", "aps", "block", "spirit"):
            matched.sort(key=lambda x: ((x.get("_metrics") or {}).get(sb, 0.0), x.get("req_level") or 0), reverse=True)
        elif sb == "req_level_asc":
            matched.sort(key=lambda x: (x.get("req_level") if x.get("req_level") is not None else 999, x.get("name", "")))
        else:
            matched.sort(key=lambda x: (x.get("req_level") or 0, (x.get("_metrics") or {}).get("phys_dps", 0.0)), reverse=True)

        total = len(matched)
        out_items = []
        for b in matched[:limit]:
            row = {k: v for k, v in b.items() if k != "_metrics"}
            row["phys_dps"] = (b.get("_metrics") or {}).get("phys_dps", 0.0)
            out_items.append(row)
        return {
            "matched_count": total,
            "truncated": total > limit,
            "items": out_items,
        }

    def search_vaal_enchants(
        self,
        category: str | None = None,
        group: str | None = None,
        keywords: list[str] | None = None,
        limit: int = 60,
    ) -> dict:
        """检索全量 337 条瓦尔宝珠被腐化附魔（31 个装备与珠宝部位，普通/魔法/稀有/暗金通用）。"""
        kws = [k.lower() for k in normalize_keywords(keywords)]
        c_filter = (category or "").strip()
        g_filter = (group or "").strip()
        matched = []
        for v in self.vaal_enchants:
            if g_filter and v.get("group") != g_filter:
                continue
            if c_filter:
                c_low = c_filter.lower()
                if (
                    c_low != (v.get("category") or "").lower()
                    and c_low not in (v.get("category") or "").lower()
                    and c_low not in (v.get("category_slug") or "").lower()
                ):
                    continue
            if kws:
                hay = " ".join([
                    v.get("group", ""),
                    v.get("category", ""),
                    v.get("text", ""),
                    " ".join(v.get("tags") or []),
                ]).lower()
                if not all(k in hay for k in kws):
                    continue
            matched.append(v)
        total = len(matched)
        return {
            "matched_count": total,
            "truncated": total > limit,
            "note": "同部位底子无论普通/魔法/稀有/暗金品质，瓦尔宝珠腐化出附魔时均从对应部位池抽取。",
            "items": matched[:limit],
        }

    def search_crafting(
        self,
        keywords: list[str] | None = None,
        category: str | None = None,
        limit: int = 40,
    ) -> dict:
        """检索 PoE2 常规工艺物品（蜕变/点金/富豪/增幅/崇高/剥离/混沌/亵渎骨头及 27 种做装预兆）。"""
        kws = [k.lower() for k in normalize_keywords(keywords)]
        c_filter = (category or "").strip()
        matched = []
        for c in self.crafting:
            if c_filter and c.get("category") != c_filter:
                continue
            if kws:
                hay = " ".join([
                    c.get("name", ""),
                    c.get("name_en", ""),
                    c.get("category", ""),
                    c.get("restriction", ""),
                    c.get("summary_effect", ""),
                    " ".join(c.get("explicit_mods") or []),
                    c.get("description", ""),
                ]).lower()
                if not all(k in hay for k in kws):
                    continue
            matched.append(c)
        total = len(matched)
        return {
            "matched_count": total,
            "truncated": total > limit,
            "items": matched[:limit],
        }

    def search_anoints(
        self,
        keywords: list[str] | None = None,
        emotions: list[str] | None = None,
        anoint_only: bool = False,
        include_emotion_items: bool = False,
        limit: int = 30,
    ) -> dict:
        """检索液化情感涂油配方（874 条核心天赋，含 17 条涂油专属天赋），支持按天赋名/效果或按情感材料反查。"""
        kws = [k.lower() for k in normalize_keywords(keywords)]
        emos = [e.lower() for e in (emotions or []) if e]
        matched = []
        for a in self.anoints:
            if anoint_only and not a.get("anoint_only"):
                continue
            if emos:
                # 检查配方里是否包含指定的所有情感关键词（支持多瓶同名匹配计数）
                full_list = [x.lower() for x in (a.get("emotions_full") or [])]
                short_list = [x.lower() for x in (a.get("emotions_short") or [])]
                used = [False] * len(full_list)
                ok = True
                for want in emos:
                    found_idx = -1
                    for idx in range(len(full_list)):
                        if not used[idx] and (want in full_list[idx] or want in short_list[idx]):
                            found_idx = idx
                            break
                    if found_idx < 0:
                        ok = False
                        break
                    used[found_idx] = True
                if not ok:
                    continue
            blob = " ".join([
                a.get("name", ""),
                a.get("english_name", ""),
                a.get("recipe_str", ""),
                " ".join(a.get("stats") or []),
            ]).lower()
            if kws and not all(k in blob for k in kws):
                continue
            matched.append(a)
        out = {
            "matched_count": len(matched),
            "truncated": len(matched) > limit,
            "items": matched[:limit],
        }
        if include_emotion_items:
            out["emotion_items"] = self.emotions
        return out

    def get_ascendancy(self, name: str | None = None) -> dict:
        """获取指定升华（或基础职业下所有升华）的完整大小点、前置依赖链与效果；不传 name 时返回全部 23 个升华目录。"""
        if not name:
            return {
                "total": len(self.ascendancies),
                "items": [
                    {
                        "name": a["name"],
                        "slug": a["slug"],
                        "base_class": a["base_class"],
                        "english_name": a["english_name"],
                        "node_count": a["node_count"],
                    }
                    for a in self.ascendancies
                ],
            }
        q = name.strip().lower()
        hits = [
            a for a in self.ascendancies
            if q in a["name"].lower()
            or q in a["english_name"].lower()
            or q in a["base_class"].lower()
            or q == a["slug"].lower()
        ]
        if not hits:
            return {"error": f"未找到升华或职业 '{name}'", "available": [a["name"] for a in self.ascendancies]}
        return {"matched_count": len(hits), "items": hits}

    def search_passives(
        self,
        keywords: list[str] | None = None,
        node_type: str | None = None,
        ascendancy: str | None = None,
        limit: int = 30,
    ) -> dict:
        """检索天赋树节点（基石/核心/小天赋/升华/珠宝插槽），重要大点优先排前。"""
        kws = [k.lower() for k in normalize_keywords(keywords)]
        type_rank = {"基石天赋": 5, "核心天赋": 4, "升华天赋": 3, "珠宝插槽": 2, "专精": 1, "小天赋": 0}
        hits = []
        for n in self.passive_valid_list:
            if node_type and node_type != n.get("node_type"):
                continue
            if ascendancy and ascendancy not in (n.get("ascendancy") or ""):
                continue
            lines = [n.get("name", ""), n.get("ascendancy", ""), n.get("node_type", "")] + (n.get("stats") or [])
            blob = " ".join(lines).lower()
            if kws and not all(k in blob for k in kws):
                continue
            same_line = sum(1 for ln in lines if kws and all(k in ln.lower() for k in kws))
            score = (10 if same_line > 0 else 0) + type_rank.get(n.get("node_type", ""), 0)
            anoint = self.anoints_by_name.get(n["name"])
            row = {
                "id": n["id"],
                "name": n["name"],
                "node_type": n["node_type"],
                "ascendancy": n.get("ascendancy", ""),
                "stats": n.get("stats") or [],
                "x": n.get("x"),
                "y": n.get("y"),
            }
            if anoint:
                row["anoint_recipe"] = anoint["recipe_str"]
                row["anoint_only"] = anoint.get("anoint_only", False)
            hits.append((score, row))
        hits.sort(key=lambda x: (-x[0], x[1]["name"]))
        return {
            "matched_count": len(hits),
            "truncated": len(hits) > limit,
            "items": [x[1] for x in hits[:limit]],
        }

    def passive_view(self, base: str, asc: str = '') -> dict:
        """每次只替换职业差异点；不修改全站共享的基础节点。"""
        alias = {"武僧": "行者", "野蛮人": "战士", "圣堂武僧": "德鲁伊"}
        base_norm = alias.get((base or "").strip(), (base or "").strip())
        asc_norm = (asc or "").strip()
        for group in self.passive_class_groups:
            variant = next((a for a in group['ascendancies'] if a['name'] == (asc_norm or base_norm)), None)
            if not variant and base_norm not in group['names']:
                continue
            changes = {**group.get('overrides', {}), **(variant or {}).get('overrides', {})}
            changes[group['start']] = {'name': group['names'][0]}
            if variant:
                changes[variant['start']] = {'name': variant['name']}
            return {
                **self.passive_nodes,
                **{k: {**self.passive_nodes[k], **v} for k, v in changes.items() if k in self.passive_nodes},
            }
        return self.passive_nodes

    def _resolve_passive_node(self, ref: str, nodes=None) -> str | None:
        ref = (ref or "").strip()
        if not ref:
            return None
        if ref in self.passive_nodes:
            return ref
        if ref in self.passive_class_starts:
            return self.passive_class_starts[ref]
        # 精确中文名匹配（优先主树节点：576 个天赋名重名，其中 64 个名字同时出现在
        # 升华与主树。若优先升华节点，算点会因升华孤岛无法连通而直接报错）
        priority = {"基石天赋": 5, "核心天赋": 4, "职业起点": 3, "珠宝插槽": 2, "小天赋": 2, "专精": 1, "升华天赋": 0, "升华起点": 0}
        valid = self.passive_valid_list if nodes is None else [nodes[n['id']] for n in self.passive_valid_list]
        exact = [n for n in valid if n.get("name") == ref]
        if exact:
            exact.sort(key=lambda n: -priority.get(n.get("node_type", ""), 0))
            return exact[0]["id"]
        # 模糊包含匹配
        fuzzy = [n for n in valid if ref in (n.get("name") or "")]
        if fuzzy:
            fuzzy.sort(key=lambda n: (-priority.get(n.get("node_type", ""), 0), len(n.get("name", ""))))
            return fuzzy[0]["id"]
        return None

    def shortest_passive_path(self, start: str, targets: list[str]) -> dict:
        """
        使用无向图 BFS 计算从起点（职业名/升华名/任意天赋节点）经过 1 个或多个目标天赋的最短路径与所需点数。
        多目标时采用多源 BFS 贪心连通（Steiner 树近似），自动复用已点路径以节省天赋点。
        """
        if not self.passive_nodes:
            return {"error": "未加载天赋树图结构数据"}

        nodes = self.passive_view(start)
        start_id = self._resolve_passive_node(start)
        if not start_id:
            return {
                "error": f"未找到起点 '{start}'",
                "available_classes": sorted(self.passive_class_starts.keys())[:20],
            }

        target_ids = []
        unresolved = []
        for t in (targets or []):
            tid = self._resolve_passive_node(t, nodes)
            if tid:
                if tid not in target_ids:
                    target_ids.append(tid)
            else:
                unresolved.append(t)
        if unresolved:
            return {"error": f"以下目标天赋未找到：{unresolved}，请先用 search_passives 查准确名称或 ID"}
        if not target_ids:
            return {"error": "请至少提供一个目标天赋"}

        def bfs_from_set(sources: set[str], goal_set: set[str]) -> list[str] | None:
            q = deque(sources)
            parent: dict[str, str | None] = {s: None for s in sources}
            while q:
                cur = q.popleft()
                if cur in goal_set:
                    path = []
                    node = cur
                    while node is not None:
                        path.append(node)
                        node = parent[node]
                    path.reverse()
                    return path
                cur_node = nodes.get(cur)
                if not cur_node:
                    continue
                for nb in cur_node.get("neighbors") or []:
                    if nb in parent:
                        continue
                    nb_node = nodes.get(nb)
                    if not nb_node:
                        continue
                    # 寻路不穿行升华孤岛、专精节点以及其他职业的出生点
                    nt = nb_node.get("node_type", "")
                    if nb not in goal_set and nt in ("升华天赋", "升华起点", "专精", "职业起点"):
                        continue
                    parent[nb] = cur
                    q.append(nb)
            return None

        allocated: set[str] = {start_id}
        remaining: set[str] = set(target_ids) - allocated
        legs = []

        while remaining:
            path = bfs_from_set(allocated, remaining)
            if not path:
                return {
                    "error": f"无法在主天赋树上连通以下目标：{[nodes[x]['name'] for x in remaining]}（可能是升华专属节点或未连通节点）"
                }
            reached = path[-1]
            remaining.remove(reached)
            new_nodes = [nid for nid in path if nid not in allocated]
            allocated.update(new_nodes)
            legs.append({
                "from": nodes[path[0]]["name"] or path[0],
                "to": nodes[reached]["name"] or reached,
                "to_id": reached,
                "added_points": len(new_nodes),
                "path": [
                    {
                        "id": nid,
                        "name": nodes[nid].get("name", ""),
                        "node_type": nodes[nid].get("node_type", ""),
                        "stats": nodes[nid].get("stats") or [],
                    }
                    for nid in path
                ],
            })

        start_is_class = nodes[start_id].get("node_type") == "职业起点"
        total_points = len(allocated) - (1 if start_is_class else 0)
        notables_on_path = [
            {"id": nid, "name": nodes[nid]["name"], "node_type": nodes[nid]["node_type"]}
            for nid in allocated
            if nodes[nid].get("node_type") in ("基石天赋", "核心天赋", "珠宝插槽")
        ]

        return {
            "start": start,
            "start_node_id": start_id,
            "start_node_name": nodes[start_id].get("name", ""),
            "targets": [nodes[tid]["name"] for tid in target_ids],
            "total_points_required": total_points,
            "allocated_node_count": len(allocated),
            "notables_and_keystones_passed": notables_on_path,
            "legs": legs,
        }

    def shortest_passive_path_from_allocated(
        self,
        targets: list[str],
        allocated_ids: list[str] | None = None,
        start_class: str = "",
    ) -> dict:
        """多源 BFS：从用户当前已点天赋盘面（或职业起点）出发，精确计算连向目标节点所需「额外增量点数」。"""
        if not self.passive_nodes:
            return {"error": "未加载天赋树图结构数据"}

        raw_alloc = list(allocated_ids or [])
        if not raw_alloc and CTX_TREE_CONTEXT is not None:
            tc = CTX_TREE_CONTEXT.get() or {}
            raw_alloc = list(tc.get("allocated_ids") or [])
            if not start_class:
                start_class = tc.get("class_name") or ""

        nodes = self.passive_view(start_class)
        base_allocated: set[str] = {str(nid) for nid in raw_alloc if str(nid) in nodes}
        if not base_allocated and start_class:
            sid = self._resolve_passive_node(start_class)
            if sid:
                base_allocated.add(sid)
        if not base_allocated:
            return {"error": "未提供已点天赋节点，且右侧天赋树未携带节点；请改用 shortest_passive_path 并指定职业起点。"}

        target_ids = []
        unresolved = []
        for t in (targets or []):
            tid = self._resolve_passive_node(t, nodes)
            if tid:
                if tid not in target_ids:
                    target_ids.append(tid)
            else:
                unresolved.append(t)
        if unresolved:
            return {"error": f"以下目标天赋未找到：{unresolved}"}
        if not target_ids:
            return {"error": "请至少提供一个目标天赋"}

        def bfs_from_set(sources: set[str], goal_set: set[str]) -> list[str] | None:
            q = deque(sources)
            parent: dict[str, str | None] = {s: None for s in sources}
            while q:
                cur = q.popleft()
                if cur in goal_set:
                    path = []
                    node = cur
                    while node is not None:
                        path.append(node)
                        node = parent[node]
                    path.reverse()
                    return path
                cur_node = nodes.get(cur)
                if not cur_node:
                    continue
                for nb in cur_node.get("neighbors") or []:
                    if nb in parent:
                        continue
                    nb_node = nodes.get(nb)
                    if not nb_node:
                        continue
                    nt = nb_node.get("node_type", "")
                    if nb not in goal_set and nt in ("升华天赋", "升华起点", "专精", "职业起点"):
                        continue
                    parent[nb] = cur
                    q.append(nb)
            return None

        already_have = [nodes[tid]["name"] for tid in target_ids if tid in base_allocated]
        allocated = set(base_allocated)
        remaining = set(target_ids) - allocated
        legs = []
        total_added = 0

        while remaining:
            path = bfs_from_set(allocated, remaining)
            if not path:
                return {"error": f"无法从当前盘面连通：{[nodes[x]['name'] for x in remaining]}"}
            reached = path[-1]
            remaining.remove(reached)
            new_nodes = [nid for nid in path if nid not in allocated]
            allocated.update(new_nodes)
            total_added += len(new_nodes)
            legs.append({
                "from": nodes[path[0]].get("name") or path[0],
                "to": nodes[reached].get("name") or reached,
                "to_id": reached,
                "added_points": len(new_nodes),
                "path": [
                    {
                        "id": nid,
                        "name": nodes[nid].get("name", ""),
                        "node_type": nodes[nid].get("node_type", ""),
                        "stats": nodes[nid].get("stats") or [],
                    }
                    for nid in path
                ],
            })

        return {
            "mode": "incremental_from_allocated",
            "existing_allocated_count": len(base_allocated),
            "already_allocated_targets": already_have,
            "targets": [nodes[tid]["name"] for tid in target_ids],
            "additional_points_required": total_added,
            "total_points_required": total_added,
            "legs": legs,
        }

    def parse_pasted_item(self, raw_text: str) -> dict:
        """解析 PoE2 游戏内 Ctrl+C / Ctrl+Alt+C 复制的装备文本（支持中/英文与单行粘贴容错），精准拆分基底/符文/前/后缀与 T 阶。"""
        text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            return {"error": "装备文本为空，请在游戏内对准装备按 Ctrl+C 或 Ctrl+Alt+C 后粘贴"}

        # 若用户从单行输入框粘入导致换行被压扁为空格，自动按 PoE2 结构边界还原换行
        if "\n" not in text or len(text.splitlines()) <= 2:
            text = re.sub(r"\s*(-{4,})\s*", r"\n\1\n", text)
            text = re.sub(
                r"\s+(?=(?:物品类别|Item Class|稀\s*有\s*度|Rarity|物品等级|Item Level|品质|Quality|需求|Requirements|插槽|Sockets|物理伤害|元素伤害|闪电伤害|火焰伤害|冰霜伤害|冰冷伤害|混沌伤害|暴击率|每秒攻击次数|装填时间|护甲|闪避值|能量护盾|格挡几率|精魂|Physical Damage|Elemental Damage|Critical Hit Chance|Attacks per Second|Reload Time|Armour|Evasion|Energy Shield)\s*[:：])",
                "\n",
                text,
            )
            # 在每个 PoE2 Ctrl+Alt+C 高级词缀说明头 `{ ... }` 前后恢复换行
            text = re.sub(r"\s*(\{\s*(?:基底词缀|基底|附魔|破裂|破碎|亵渎|渎灵|前缀属性|后缀属性|前綴屬性|後綴屬性|Implicit|Enchant|Fractured|Desecrated|Prefix|Suffix)[^}]*\})\s*", r"\n\1\n", text, flags=re.I)

        # 拆出连续文本行内可能残留的 `{ ... }` 说明头（例如两段粘在同一行）
        norm_lines: list[str] = []
        for raw_ln in text.splitlines():
            s = raw_ln.strip()
            if not s:
                continue
            if "{" in s and "}" in s and not (s.startswith("{") and s.endswith("}")):
                parts = re.split(r"(\{[^}]+\})", s)
                for p in parts:
                    p = p.strip()
                    if p:
                        norm_lines.append(p)
            else:
                norm_lines.append(s)
        text = "\n".join(norm_lines)

        blocks = [
            [ln.strip() for ln in blk.splitlines() if ln.strip()]
            for blk in re.split(r"\n?-{4,}\n?", text)
            if blk.strip()
        ]
        header = blocks[0] if blocks else []
        item_class = ""
        rarity = ""
        name_lines: list[str] = []
        for ln in header:
            m_cls = re.match(r"^(?:物品类别|物品种类|物品種類|Item Class)\s*[:：]\s*(.+)$", ln, re.I)
            m_rar = re.match(r"^(?:稀\s*有\s*度|Rarity)\s*[:：]\s*(.+)$", ln, re.I)
            if m_cls:
                item_class = m_cls.group(1).strip()
            elif m_rar:
                r_raw = m_rar.group(1).strip()
                m_rar_split = re.match(r"^(普通|魔法|稀有|传奇|暗金|通货|宝石|Normal|Magic|Rare|Unique|Currency|Gem)\s+(.+)$", r_raw, re.I)
                if m_rar_split:
                    rarity = m_rar_split.group(1).strip()
                    tail = m_rar_split.group(2).strip()
                    tail_parts = [p for p in tail.split() if p]
                    if len(tail_parts) >= 2 and rarity in ("稀有", "传奇", "暗金", "Rare", "Unique"):
                        name_lines.append(" ".join(tail_parts[:-1]))
                        name_lines.append(tail_parts[-1])
                    else:
                        name_lines.append(tail)
                else:
                    rarity = r_raw
            else:
                name_lines.append(ln)

        item_name = name_lines[0] if name_lines else ""
        base_name = name_lines[-1] if len(name_lines) >= 2 else (name_lines[0] if name_lines else "")

        # PoE2 Ctrl+Alt+C 高级说明头解析 & 行内 roll 区间清理
        roll_range_re = re.compile(r"\s*[\(（]\s*[+-]?\d+(?:\.\d+)?\s*[-–—~至]\s*[+-]?\d+(?:\.\d+)?\s*[\)）]")
        mod_tag_re = re.compile(
            r"\s*[\(（](?:implicit|fractured|desecrated|enchant|crafted|augmented|unmet|rune|lightning|fire|cold|chaos|physical|基底|固定|破裂|破碎|亵渎|渎灵|附魔|工艺|强化|符文)[\)）]\s*",
            re.I,
        )
        tier_num_re = re.compile(r"(?:等阶|等階|阶层|階層|阶级|階級|tier)\s*[:：]?\s*(\d+)", re.I)
        prop_line_re = re.compile(
            r"^(?:"
            r"品质|品質|quality|护甲|護甲|armour|闪避值?|閃避值?|evasion(?:\s+rating)?|能量护盾|能量護盾|energy shield|"
            r"物理伤害|物理傷害|physical damage|元素伤害|元素傷害|elemental damage|"
            r"火焰伤害|火焰傷害|fire damage|冰霜伤害|冰冷伤害|冰冷傷害|cold damage|闪电伤害|閃電傷害|lightning damage|混沌伤害|混沌傷害|chaos damage|"
            r"暴击率|暴擊率|基础暴击率|critical (?:hit|strike) chance|每秒攻击次数|每秒攻擊次數|攻击速度|attacks per second|"
            r"装填时间|裝填時間|reload time|武器范围|武器範圍|weapon range|格挡几率|格擋機率|block chance|精魂|spirit|"
            r"堆叠数量|堆疊數量|stack size|引路石阶数|waystone tier|怪物等级|monster level|区域等级|area level|魔力消耗|持续时间|充能|恢复"
            r")\s*[:：]",
            re.I,
        )

        def _parse_adv_hdr(line: str) -> dict | None:
            s = (line or "").strip()
            if not (s.startswith("{") and s.endswith("}")):
                return None
            inner = s[1:-1].strip()
            low = inner.lower()
            kind = "explicit"
            af = ""
            if "基底" in inner or "implicit" in low:
                kind = "implicit"
            elif "符文" in inner or "rune" in low:
                kind = "rune"
            elif "附魔" in inner or "enchant" in low:
                kind = "enchant"
            elif "破碎" in inner or "破裂" in inner or "fractured" in low:
                kind = "fractured"
            elif "亵渎" in inner or "渎灵" in inner or "desecrated" in low:
                kind = "desecrated"
            if "前缀" in inner or "前綴" in inner or "prefix" in low:
                af = "前缀"
            elif "后缀" in inner or "後綴" in inner or "suffix" in low:
                af = "后缀"
            mt = tier_num_re.search(inner)
            tier = int(mt.group(1)) if mt else 0
            return {"kind": kind, "affix": af, "tier": tier}

        def _clean_mod_text(raw_ln: str) -> str:
            # 清理 PoE2 Ctrl+Alt+C 括号 roll 区间：如 133(123-143) - 207(187-216) -> 133 - 207，8.17(8-8.9)% -> 8.17%
            s = roll_range_re.sub("", raw_ln or "")
            s = mod_tag_re.sub(" ", s)
            s = re.sub(r"\s*%", "%", s)
            s = re.sub(r"\s{2,}", " ", s).strip()
            return s

        ilvl: int | None = None
        corrupted = False
        unidentified = False
        sockets = ""
        sockets_count = 0
        quality = ""
        quality_num = 0
        properties: list[str] = []
        requirements: list[str] = []
        rune_mods: list[str] = []
        implicit_mods: list[str] = []
        # 收集每个候选词缀块的明细条目，保留高级说明头携带的 affix / tier / fractured / desecrated
        mod_blocks: list[list[dict]] = []

        for blk in blocks[1:]:
            joined = " ".join(blk)
            if any(re.match(r"^(?:物品等级|物品等級|Item Level)\s*[:：]", x, re.I) for x in blk):
                for x in blk:
                    m = re.search(r"(\d+)", x)
                    if m and re.match(r"^(?:物品等级|物品等級|Item Level)", x, re.I):
                        ilvl = int(m.group(1))
                continue
            if all(x.lower() in ("已腐化", "已污染", "corrupted", "已镜像", "mirrored", "已分裂", "split") for x in blk):
                if any(x.lower() in ("已腐化", "已污染", "corrupted") for x in blk):
                    corrupted = True
                continue
            if any(x in ("未鉴定", "未鑑定", "Unidentified") for x in blk):
                unidentified = True
                continue
            if any(re.match(r"^(?:需求|需要|Requirements|Requires)\s*[:：]?", x, re.I) for x in blk):
                requirements.extend(blk)
                continue
            if any(re.match(r"^(?:插槽|Sockets)\s*[:：]", x, re.I) for x in blk):
                sockets = joined
                for x in blk:
                    ms = re.match(r"^(?:插槽|Sockets)\s*[:：]\s*(.+)$", x, re.I)
                    if ms:
                        sockets_count = len([ch for ch in ms.group(1) if ch.isalpha()])
                continue
            if all(x.startswith(("按住", "右键点击", "右鍵點擊", "Note:", "Place into", "Right click", "Shift click", "无法交易")) for x in blk):
                continue

            cur_hdr: dict | None = None
            blk_entries: list[dict] = []
            saw_prop = False
            for ln in blk:
                low_ln = ln.lower()
                if low_ln in ("已腐化", "已污染", "corrupted"):
                    corrupted = True
                    continue
                if ln.startswith(("按住", "右键点击", "右鍵點擊", "Note:", "Place into", "Right click", "Shift click")):
                    continue
                if re.match(r"^(?:品质|品質|Quality)\s*[:：]", ln, re.I):
                    quality = ln
                    mq = re.search(r"\+?(\d+)%", ln)
                    if mq:
                        quality_num = int(mq.group(1))
                    properties.append(ln)
                    saw_prop = True
                    continue
                if prop_line_re.match(ln) and cur_hdr is None:
                    properties.append(ln)
                    saw_prop = True
                    continue
                # 兜底跳过纯冒号装备基础属性续行（如拆行后的 `1 到 10 (lightning)`）
                if saw_prop and cur_hdr is None and re.search(r"\((?:augmented|fire|cold|lightning|chaos)\)\s*$", low_ln):
                    properties.append(ln)
                    continue
                hdr = _parse_adv_hdr(ln)
                if hdr is not None:
                    cur_hdr = hdr
                    continue

                is_rune = "(rune)" in low_ln or "（符文）" in ln or "(符文)" in ln or ((cur_hdr or {}).get("kind") == "rune")
                is_imp = "(implicit)" in low_ln or "（基底）" in ln or "(基底)" in ln or ((cur_hdr or {}).get("kind") == "implicit")
                is_enc = "(enchant)" in low_ln or "（附魔）" in ln or "(附魔)" in ln or ((cur_hdr or {}).get("kind") == "enchant")
                is_frac = "(fractured)" in low_ln or "破裂" in ln or "破碎" in ln or ((cur_hdr or {}).get("kind") == "fractured")
                is_des = "(desecrated)" in low_ln or "渎灵" in ln or "亵渎" in ln or ((cur_hdr or {}).get("kind") == "desecrated")
                af_hint = (cur_hdr or {}).get("affix") or ""
                tier_hint = int((cur_hdr or {}).get("tier") or 0)
                clean_ln = _clean_mod_text(ln)
                if not clean_ln:
                    continue
                if is_rune:
                    rune_mods.append(clean_ln)
                    continue
                if is_imp or is_enc:
                    implicit_mods.append(clean_ln)
                    continue
                blk_entries.append({
                    "text": clean_ln,
                    "affix_hint": af_hint,
                    "tier_hint": tier_hint,
                    "fractured": is_frac,
                    "desecrated": is_des,
                })

            if blk_entries:
                mod_blocks.append(blk_entries)

        explicit_entries: list[dict] = []
        if len(mod_blocks) >= 2:
            # 若显式块自带前/后缀高级说明头，全部保留为显性词缀；否则前面未带头的小块视为基底词缀
            for mb in mod_blocks[:-1]:
                if any(e.get("affix_hint") for e in mb):
                    explicit_entries.extend(mb)
                else:
                    implicit_mods.extend([e["text"] for e in mb])
            explicit_entries.extend(mod_blocks[-1])
        elif len(mod_blocks) == 1:
            explicit_entries = list(mod_blocks[0])

        # 英文词缀/符文/基底自动转为官方中文（兼容国际服英文客户端 Ctrl+C / Ctrl+Alt+C）
        try:
            from server.pob_i18n import get_pob_i18n, translate_mod_en_to_cn
            i18n = get_pob_i18n(self)
            implicit_mods = [translate_mod_en_to_cn(x, i18n) for x in implicit_mods]
            rune_mods = [translate_mod_en_to_cn(x, i18n) for x in rune_mods]
            for e in explicit_entries:
                e["text"] = translate_mod_en_to_cn(e["text"], i18n)
        except Exception:
            i18n = None

        explicit_mods = [e["text"] for e in explicit_entries]

        # 反查本地底材库与词缀分类
        matched_base = None
        for b in self.bases:
            if base_name and (b.get("name") == base_name or b.get("name_en", "").lower() == base_name.lower()):
                matched_base = b
                break
        if not matched_base and base_name:
            for b in self.bases:
                if b.get("name") and b["name"] in base_name:
                    matched_base = b
                    break

        matched_unique = None
        if rarity in ("传奇", "暗金", "Unique") or any(u.get("name") == item_name for u in self.uniques):
            for u in self.uniques:
                if u.get("name") == item_name or (u.get("english_name") and u["english_name"].lower() == item_name.lower()):
                    matched_unique = self.format_unique_item(u)
                    break

        # 推断对应词缀池分类（使用 mod_intel 精准解析护甲 str/dex/int 与底材，避免一律误落护甲(dex)）
        inferred_category = ""
        try:
            from server.mod_intel import get_mod_intel, resolve_base_and_category
            inferred_category, mb2 = resolve_base_and_category(self, base_name or item_name, slot_hint=item_class)
            if not matched_base and mb2:
                matched_base = mb2
            mod_intel = get_mod_intel(self)
        except Exception:
            mod_intel = None
            search_hints = [
                matched_base.get("category", "") if matched_base else "",
                item_class,
            ]
            for hint in search_hints:
                h = (hint or "").strip()
                if not h:
                    continue
                for cat in self.categories:
                    if h == cat or h in cat or cat in h:
                        inferred_category = cat
                        break
                if inferred_category:
                    break

        if matched_base and matched_base.get("name"):
            if not re.search(r"[\u4e00-\u9fff]", base_name or ""):
                base_name = matched_base["name"]
            if not item_name or (rarity in ("普通", "魔法", "Normal", "Magic") and not re.search(r"[\u4e00-\u9fff]", item_name)):
                item_name = matched_base["name"]

        # 反查当前显性词缀精确占用的前缀/后缀、真实 T 级与词缀族
        def _fam_key(mod_obj: dict) -> str:
            raw_f = mod_obj.get("mod_family")
            if isinstance(raw_f, list):
                return ",".join(str(x) for x in raw_f if x) or str(mod_obj.get("text") or "")
            return str(raw_f or mod_obj.get("text") or "")

        matched_mod_entries = []
        prefix_est = 0
        suffix_est = 0
        occupied_families: set[str] = set()
        if inferred_category and explicit_entries:
            ilvl_eff_cls = ilvl or 82
            for ent in explicit_entries:
                line = ent["text"]
                af_hint = ent.get("affix_hint") or ""
                tier_hint = int(ent.get("tier_hint") or 0)
                if mod_intel is not None:
                    cls = mod_intel.classify_mod_line(inferred_category, line, ilvl_hint=ilvl_eff_cls, affix_hint=af_hint)
                    af = af_hint or cls.get("affix_type") or "前缀"
                    tier_val = tier_hint if (tier_hint > 0 and not cls.get("matched")) else (cls.get("tier") or tier_hint)
                    fam = ",".join(cls.get("mod_family") or [])
                    if fam:
                        occupied_families.add(fam)
                    if af == "前缀":
                        prefix_est += 1
                    elif af == "后缀":
                        suffix_est += 1
                    matched_mod_entries.append({
                        "line": line,
                        "affix_type": af,
                        "affix_hint": af_hint,
                        "guessed_affix_type": af,
                        "tier": tier_val,
                        "tier_hint": tier_hint,
                        "tier_total": cls.get("tier_total", 0),
                        "family": fam,
                        "pool_sample_text": cls.get("template_text", line),
                        "ilvl_req": cls.get("level", ilvl_eff_cls),
                        "weight": cls.get("weight", 0),
                        "matched": cls.get("matched", False),
                        "fractured": bool(ent.get("fractured")),
                        "desecrated": bool(ent.get("desecrated")),
                    })
                else:
                    af = af_hint or "未知"
                    matched_mod_entries.append({
                        "line": line,
                        "affix_type": af,
                        "affix_hint": af_hint,
                        "guessed_affix_type": af,
                        "tier": tier_hint,
                        "tier_hint": tier_hint,
                        "fractured": bool(ent.get("fractured")),
                        "desecrated": bool(ent.get("desecrated")),
                    })

        pool_summary = {}
        if inferred_category:
            ilvl_eff = ilvl or 82
            avail_pre = [
                m for m in self.mods
                if m.get("category") == inferred_category
                and m.get("source") == "基础"
                and m.get("affix_type") == "前缀"
                and (m.get("level") or 0) <= ilvl_eff
                and _fam_key(m) not in occupied_families
            ]
            avail_suf = [
                m for m in self.mods
                if m.get("category") == inferred_category
                and m.get("source") == "基础"
                and m.get("affix_type") == "后缀"
                and (m.get("level") or 0) <= ilvl_eff
                and _fam_key(m) not in occupied_families
            ]
            pool_summary = {
                "category": inferred_category,
                "effective_ilvl": ilvl_eff,
                "estimated_prefixes_used": prefix_est,
                "estimated_suffixes_used": suffix_est,
                "open_prefix_slots_est": max(0, 3 - prefix_est),
                "open_suffix_slots_est": max(0, 3 - suffix_est),
                "remaining_prefix_mods_count": len(avail_pre),
                "remaining_suffix_mods_count": len(avail_suf),
            }

        return {
            "item_class": item_class,
            "rarity": rarity,
            "name": item_name,
            "base_name": base_name,
            "item_level": ilvl,
            "corrupted": corrupted,
            "unidentified": unidentified,
            "quality": quality,
            "quality_num": quality_num,
            "sockets": sockets,
            "sockets_count": sockets_count,
            "properties": properties,
            "requirements": requirements,
            "rune_mods": rune_mods,
            "implicit_mods": implicit_mods,
            "explicit_mods": explicit_mods,
            "matched_base": {
                "name": matched_base.get("name"),
                "category": matched_base.get("category"),
                "req_level": matched_base.get("req_level"),
                "implicits": matched_base.get("implicits") or [],
                "image_file": matched_base.get("image_file") or "",
            } if matched_base else None,
            "matched_unique": {"name": matched_unique["name"], "slug": matched_unique["slug"]} if matched_unique else None,
            "mod_slot_analysis": matched_mod_entries,
            "craft_pool_summary": pool_summary,
        }

    def _find_skill_by_name(self, name: str) -> dict | None:
        q = (name or "").strip()
        if not q:
            return None
        for s in self.skills:
            if s.get("name") == q or s.get("slug") == q or (s.get("english_name") or "").lower() == q.lower():
                return s
        q_low = normalize_query_text(q).lower()
        candidates = [
            s for s in self.skills
            if q_low == (s.get("name") or "").lower() or q_low in (s.get("name") or "").lower()
        ]
        if candidates:
            candidates.sort(key=lambda x: (0 if (x.get("name") or "").lower() == q_low else 1, len(x.get("name") or "")))
            return candidates[0]
        return None

    @staticmethod
    def _extract_spirit_numbers(skill_obj: dict) -> tuple[int, int, int]:
        """返回 (基础精魂保留, 额外精魂保留, 保留倍率百分比如 100/90/140)。"""
        props_text = " ".join(skill_obj.get("properties") or [])
        m_extra = re.search(r"额外保留[^0-9]*(\d+)\s*精魂", props_text)
        extra_sp = int(m_extra.group(1)) if m_extra else 0
        m_base = re.search(r"(?<!额外)(?:保留|Spirit)[^0-9]*(\d+)\s*(?:精魂)?", props_text)
        base_sp = int(m_base.group(1)) if (m_base and not m_extra) else 0
        m_mult = re.search(r"保留加成[^0-9]*(\d+)%", props_text)
        mult_pct = int(m_mult.group(1)) if m_mult else 100
        return base_sp, extra_sp, mult_pct

    @staticmethod
    def _color_bucket(gem_obj: dict | None) -> str:
        if not gem_obj:
            return ""
        c = (gem_obj.get("gem_color") or "") + " " + (gem_obj.get("requirements") or "")
        if "力量" in c or "红" in c:
            return "红(力量)"
        if "敏捷" in c or "绿" in c:
            return "绿(敏捷)"
        if "智慧" in c or "蓝" in c:
            return "蓝(智慧)"
        return ""

    def validate_skill_links(self, main_skill: str, support_gems: list[str]) -> dict:
        """确定性校验（PoE2 0.5–1.0 真实规则版）：
        1. 自动识别 Meta 触发器/诅咒光环组内嵌的子技能（如 躲闪时施放+灰烬连射、诅咒光环+绝望+时空锁链），联合校验全部目标；
        2. 修正 poe2db 抓取盲区：通用等级/任意技能辅助（达拉的渴望、护甲破坏者等）与子技能击中增益（群星召唤星陨、天灾等）不再误判非法；
        3. 自动校验乌崔德三件套精确槽位计数、辅助颜色统计（古灵使徒斗士嵌宝美玉/奇术灌输）、血统唯一性与精魂/生命保留转换（阿兹里的圣礼）。
        """
        q = (main_skill or "").strip()
        if not q:
            return {"error": "请提供主技能名称"}

        target = self._find_skill_by_name(q)
        if not target:
            return {"error": f"本地技能库未找到主技能 '{main_skill}'"}
        if target.get("category") == "辅助宝石":
            return {"error": f"「{target['name']}」是辅助宝石，不能作为主技能", "all_valid": False}
        if not isinstance(support_gems, list) or any(not isinstance(g, str) for g in support_gems):
            return {"error": "辅助宝石请传入名称列表", "all_valid": False}

        det = self.get_skill_detail(target["slug"]) or target
        main_at = det.get("active_types") or ""
        # 1.0 部分宝石缺少 active_types，需从「镶嵌的法术/诅咒」等文本识别承载技能。
        gem_text = (det.get("description") or "") + " ".join(det.get("explicit_mods") or [])
        is_meta = "Meta" in main_at or "镶嵌" in gem_text or det.get("name") in ("诅咒光环", "躲闪时施放")
        no_sockets = "没有插槽" in (det.get("explicit_mods") or [])
        can_multi_inst = (
            ("CanHaveMultipleOngoingSkillInstances" in main_at)
            or (det.get("name") in ("躲闪时施放", "暴击时施放", "元素异常状态时施放", "冰冻时施放", "点燃时施放", "感电时施放", "格挡时施放", "诅咒光环"))
        )

        # 拆解传入列表：区分「嵌入 Meta 组的主动/诅咒子技能」与「辅助宝石」
        socketed_subs: list[dict] = []
        raw_support_entries: list[str] = []
        rejected = []
        for raw_item in (support_gems or []):
            s_name = (raw_item or "").strip()
            if not s_name:
                continue
            obj = self._find_skill_by_name(s_name)
            if no_sockets:
                rejected.append({"input": s_name, "valid": False, "reason": f"「{det['name']}」没有插槽，不能连接宝石"})
            elif obj and obj.get("category") != "辅助宝石":
                if not is_meta or obj.get("slug") == det.get("slug"):
                    rejected.append({"input": s_name, "valid": False, "reason": f"「{obj['name']}」不是辅助，不能嵌入「{det['name']}」"})
                    continue
                if det.get("slug") == "Blasphemy" and "诅咒" not in (obj.get("tags") or ""):
                    rejected.append({"input": s_name, "valid": False, "reason": "诅咒光环只能承载诅咒技能"})
                    continue
                if "镶嵌的法术" in gem_text and obj.get("type_line") == "攻击":
                    rejected.append({"input": s_name, "valid": False, "reason": f"「{det['name']}」要求法术，不能触发攻击技能"})
                    continue
                sub_det = self.get_skill_detail(obj["slug"]) or obj
                socketed_subs.append(sub_det)
            else:
                raw_support_entries.append(s_name)

        # 构建校验目标池：{主技能} ∪ {Meta 内嵌子技能}
        targets_pool = [det] + socketed_subs
        target_valid_maps: list[tuple[dict, dict[str, dict], dict[str, dict]]] = []
        all_valid_names: set[str] = set()
        for t_obj in targets_pool:
            v_items = t_obj.get("supported_by_items") or []
            v_names = {it["name"]: it for it in v_items if it.get("name")}
            v_slugs = {it["slug"]: it for it in v_items if it.get("slug")}
            all_valid_names.update(v_names.keys())
            target_valid_maps.append((t_obj, v_names, v_slugs))

        # 判断是否存在「触发子伤害击中的增益/图腾技能」（poe2db 仅抓了父级 buff 的 supported_by 而漏抓子技能击中标签）
        def _has_subskill_hit_damage(t_obj: dict) -> bool:
            mods_txt = " ".join(t_obj.get("explicit_mods") or [])
            sb_cnt = len(t_obj.get("supported_by") or [])
            return ("造成" in mods_txt and "伤害" in mods_txt) and sb_cnt < 65

        base_spirit, _, _ = self._extract_spirit_numbers(det)
        extra_spirit_sum = 0
        spirit_mult_pct = 100
        converts_spirit_to_life = False
        color_counts = {"红(力量)": 0, "绿(敏捷)": 0, "蓝(智慧)": 0}
        lineage_used: list[str] = []

        # 统计非乌崔德的其他辅助数（用于校验乌崔德的出走 0 / 预兆 1 / 占卜 2）
        uhtred_reqs = {"乌崔德的出走": (0, "+3 等级"), "乌崔德的预兆": (1, "+2 等级"), "乌崔德的占卜": (2, "+2 等级")}

        results = list(rejected)
        seen: set[str] = set()
        valid_count = 0
        invalid_count = len(rejected)

        for sub in socketed_subs:
            results.append({
                "input": sub.get("name"),
                "matched_name": sub.get("name"),
                "role": "内嵌子技能(Meta触发/光环承载)",
                "valid": True,
                "reason": f"作为子技能镶嵌在「{det.get('name')}」内，组内辅助可分别作用于触发器或该子技能",
            })

        for sup in raw_support_entries:
            sup_obj = self._find_skill_by_name(sup)
            sup_nm = sup_obj.get("name") if sup_obj else sup
            dup = sup_nm in seen
            seen.add(sup_nm)
            sup_is_lineage = bool(sup_obj and "血统" in (sup_obj.get("tags") or ""))

            # 记录颜色与精魂修正
            if sup_obj and not dup:
                cb = self._color_bucket(sup_obj)
                if cb:
                    color_counts[cb] += 1
                if sup_is_lineage:
                    lineage_used.append(sup_nm)
                _, sp_ex, sp_m = self._extract_spirit_numbers(sup_obj)
                extra_spirit_sum += sp_ex
                if sp_m != 100:
                    spirit_mult_pct = round(spirit_mult_pct * sp_m / 100)
                if sup_nm == "阿兹里的圣礼":
                    converts_spirit_to_life = True

            if dup:
                invalid_count += 1
                results.append({"input": sup, "matched_name": sup_nm, "valid": False, "reason": "同组内重复辅助宝石"})
                continue

            # 1) 优先按 poe2db Supported By 联合匹配主技能 & Meta 内嵌子技能
            matched_targets: list[str] = []
            matched_display_name = ""
            sup_norm = normalize_query_text(sup).lower()
            for t_obj, v_names, v_slugs in target_valid_maps:
                m_obj = v_names.get(sup) or v_slugs.get(sup) or (v_names.get(sup_nm) if sup_obj else None)
                if not m_obj and not sup_obj:
                    # 仅在用户输入未精确命中库内宝石名时，才允许子串模糊匹配，防止把「效能 II」误匹配成「残片效能 II」
                    for vn, vo in v_names.items():
                        if sup_norm == vn.lower() or (len(sup_norm) >= 2 and sup_norm in vn.lower()):
                            m_obj = vo
                            break
                if m_obj:
                    matched_targets.append(t_obj.get("name") or "")
                    matched_display_name = m_obj["name"]

            if matched_targets:
                valid_count += 1
                reason_parts = [f"可辅助「{'、'.join(matched_targets)}」"]
                # 检查乌崔德精准槽位条件
                if matched_display_name in uhtred_reqs:
                    want_cnt, bonus_txt = uhtred_reqs[matched_display_name]
                    other_cnt = len(raw_support_entries) - 1
                    if other_cnt == want_cnt:
                        reason_parts.append(f"✓ 精准满足 {want_cnt} 颗其他辅助条件（{bonus_txt}）")
                    else:
                        reason_parts.append(f"⚠ 需恰好 {want_cnt} 颗其他辅助，当前同组有 {other_cnt} 颗")
                if matched_display_name == "仪祭诅咒" and det.get("name") == "诅咒光环":
                    reason_parts.append("且诅咒光环无视延迟惩罚，白嫖 +50% 范围")
                if matched_display_name == "从容不迫" and (is_meta or _has_subskill_hit_damage(det)):
                    reason_parts.append("触发/自动技能基本免疫移动速度惩罚，净吃 +20% 总增伤害")
                results.append({
                    "input": sup,
                    "matched_name": matched_display_name,
                    "color": self._color_bucket(sup_obj),
                    "valid": True,
                    "reason": "；".join(reason_parts),
                })
                continue

            # 2) poe2db 抓取盲区兜底 A：通用辅助（supported_gems 为空的特殊辅助，或明确写明「辅助任意技能」如护甲破坏者 I/II）
            if sup_obj and sup_obj.get("category") == "辅助宝石":
                desc = sup_obj.get("description") or ""
                if (not (sup_obj.get("supported_gems") or [])) and ("有等级的技能" in desc or sup_nm == "达拉的渴望"):
                    has_levels = any(
                        ("等级:" in " ".join(t_obj.get("properties") or [])) or bool(t_obj.get("level_effect"))
                        for t_obj in targets_pool
                    )
                    if has_levels:
                        valid_count += 1
                        results.append({
                            "input": sup,
                            "matched_name": sup_nm,
                            "color": self._color_bucket(sup_obj),
                            "valid": True,
                            "reason": "合法可连（通用等级类辅助，poe2db 未枚举完整列表；提供 +1 等级、+5% 品质并降低 10% 消耗/保留）",
                        })
                        continue
                if "任意技能" in desc and "无法辅助" not in desc and "不能辅助" not in desc:
                    valid_count += 1
                    deals_dmg = any(
                        ("伤害" in (t_obj.get("active_types") or "")) or ("造成" in " ".join(t_obj.get("explicit_mods") or ""))
                        for t_obj in targets_pool
                    )
                    if deals_dmg:
                        note = "合法可连（『辅助任意技能』，增强目标技能护甲破损）"
                    else:
                        note = (
                            "可插入且不增加精魂保留倍率（『辅助任意技能』）。虽不直接强化该增益本体，"
                            "但在古灵使徒斗士（嵌宝美玉/奇术灌输/美德壁垒）等构筑中常被故意插入空槽凑红/绿/蓝辅助颜色数量，请结合角色升华判断切勿盲目劝拆"
                        )
                    results.append({
                        "input": sup,
                        "matched_name": sup_nm,
                        "color": self._color_bucket(sup_obj),
                        "valid": True,
                        "reason": note,
                    })
                    continue
                if "任意击中敌人的技能" in desc and not (sup_obj.get("supported_gems") or []):
                    deals_hit = any(
                        ("伤害" in (t_obj.get("active_types") or ""))
                        or ("伤害" in " ".join(t_obj.get("explicit_mods") or []))
                        or ("伤害" in (t_obj.get("description") or ""))
                        for t_obj in targets_pool
                    )
                    if deals_hit:
                        valid_count += 1
                        results.append({
                            "input": sup,
                            "matched_name": sup_nm,
                            "color": self._color_bucket(sup_obj),
                            "valid": True,
                            "reason": "合法可连（『辅助任意击中敌人的技能』，可辅助当前击中伤害技能）",
                        })
                        continue

            # 3) poe2db 抓取盲区兜底 B：子技能击中类增益/图腾（如 群星召唤 The Stars Answer 触发物理+冰霜星陨击中）
            if sup_obj and sup_obj.get("category") == "辅助宝石" and any(_has_subskill_hit_damage(t) for t in targets_pool):
                sup_desc = (sup_obj.get("description") or "") + " " + " ".join(sup_obj.get("explicit_mods") or [])
                sup_tags = sup_obj.get("tags") or ""
                # 排除严格限定攻击/近战/召唤物/战吼/图腾/诅咒的辅助
                strictly_excluded = any(
                    k in sup_desc for k in ("辅助攻击技能", "辅助近战攻击", "辅助投射物攻击", "辅助战吼", "辅助召唤生物", "辅助诅咒技能")
                )
                is_general_hit_or_dmg = (
                    len(sup_obj.get("supported_gems") or []) >= 80
                    and not strictly_excluded
                    and any(k in sup_desc + sup_tags for k in ("击中", "伤害", "击败", "致盲", "闪电", "冰霜", "火焰", "混沌", "范围", "暴击", "穿透", "效果"))
                )
                if is_general_hit_or_dmg:
                    valid_count += 1
                    results.append({
                        "input": sup,
                        "matched_name": sup_nm,
                        "color": self._color_bucket(sup_obj),
                        "valid": True,
                        "reason": (
                            f"合法可连（作用于「{det.get('name')}」触发的子技能/星陨击中伤害；"
                            "poe2db 仅抓取了父级增益列表而未包含子击中标签，实装生效）"
                        ),
                    })
                    continue

            # 4) 真正不兼容或不存在的宝石
            invalid_count += 1
            if sup_obj:
                reason = f"库中存在「{sup_nm}」，但与「{'、'.join(t.get('name', '') for t in targets_pool)}」的技能标签/机制不兼容"
            else:
                reason = "本地技能库未收录该辅助宝石名称"
            results.append({"input": sup, "matched_name": sup_nm if sup_obj else "", "valid": False, "reason": reason})

        # 计算该组近似精魂/生命保留说明
        est_spirit = round(base_spirit * spirit_mult_pct / 100) + extra_spirit_sum if (base_spirit or extra_spirit_sum) else 0
        # 诅咒光环每嵌一颗诅咒基础 60 精魂（若未直接在 props 标注则按内嵌诅咒数估算）
        effective_base_for_life = base_spirit
        if det.get("name") == "诅咒光环" and socketed_subs:
            effective_base_for_life = max(base_spirit, 60 * len(socketed_subs))
            if not converts_spirit_to_life and not est_spirit:
                est_spirit = round(effective_base_for_life * spirit_mult_pct / 100) + extra_spirit_sum
        life_res_pct = round(effective_base_for_life * 0.66, 1) if (converts_spirit_to_life and effective_base_for_life) else 0.0
        if converts_spirit_to_life:
            low_life_tip = (
                f" → 剩余生命约 {round(100 - life_res_pct, 1)}%（<35% 低血线，100% 常驻触发「处决 III」+30% 总增与「苦痛灵曲」！）"
                if life_res_pct >= 65.0
                else ""
            )
            res_note = f"受「阿兹里的圣礼」转换为保留最大生命的约 {life_res_pct}%（基础 {effective_base_for_life} 精魂 × 66%），不占精魂上限{low_life_tip}"
        elif est_spirit:
            res_note = f"基础保留 {base_spirit} + 辅助额外保留 {extra_spirit_sum}（倍率 {spirit_mult_pct}%）≈ {est_spirit} 精魂（若由失神项链/权杖等装备授予常驻技能，本体通常为 0 精魂保留）"
        else:
            res_note = "无持续精魂保留（若为装备授予技能通常无基础保留）"

        rec_list = [g["name"] for tier in det.get("recommended_supports") or [] for g in tier.get("gems", [])
                    if g.get("name") and g.get("slug") in det.get("supported_by", [])][:12]
        return {
            "main_skill": det.get("name"),
            "slug": det.get("slug"),
            "category": det.get("category"),
            "is_meta_group": is_meta or bool(socketed_subs),
            "can_have_multiple_instances": can_multi_inst,
            "socketed_sub_skills": [s.get("name") for s in socketed_subs],
            "base_spirit_reservation": base_spirit,
            "extra_spirit_from_supports": extra_spirit_sum,
            "estimated_spirit_reservation": 0 if converts_spirit_to_life else est_spirit,
            "converts_spirit_to_life": converts_spirit_to_life,
            "reservation_note": res_note,
            "support_color_counts": color_counts,
            "lineage_supports": lineage_used,
            "total_supported_by_pool": len(all_valid_names),
            "valid_count": valid_count,
            "invalid_count": invalid_count,
            "all_valid": invalid_count == 0 and (valid_count > 0 or bool(socketed_subs)),
            "checks": results,
            "recommended_supports": rec_list,
        }

    def validate_skill_groups(self, groups: list[dict]) -> dict:
        """批量一次性校验整套 PoB2 角色的全部技能组，自动汇总全身辅助宝石红/绿/蓝颜色总数（古灵使徒斗士嵌宝美玉/奇术灌输）、
        血统辅助全角色唯一性冲突、Meta 双开合法性与总精魂/生命保留明细。"""
        group_results = []
        total_colors = {"红(力量)": 0, "绿(敏捷)": 0, "蓝(智慧)": 0}
        lineage_seen: dict[str, list[str]] = {}
        total_est_spirit = 0
        life_res_groups: list[str] = []
        multi_instance_skills: dict[str, int] = {}

        for idx, g in enumerate(groups or [], 1):
            if not isinstance(g, dict):
                continue
            main = (g.get("main_skill") or "").strip()
            sups = g.get("support_gems") or []
            slot = (g.get("slot") or "").strip()
            if not main and isinstance(g.get("gems"), list) and g["gems"]:
                main = str(g["gems"][0])
                sups = [str(x) for x in g["gems"][1:]]
            if not main:
                continue
            r = self.validate_skill_links(main, sups)
            r["group_index"] = idx
            if slot:
                r["slot"] = slot
            group_results.append(r)
            if r.get("error"):
                continue
            for ck, cv in (r.get("support_color_counts") or {}).items():
                total_colors[ck] = total_colors.get(ck, 0) + int(cv or 0)
            for ls in (r.get("lineage_supports") or []):
                lineage_seen.setdefault(ls, []).append(f"#{idx} {r['main_skill']}")
            if r.get("converts_spirit_to_life"):
                life_res_groups.append(f"#{idx} {r['main_skill']}")
            else:
                total_est_spirit += int(r.get("estimated_spirit_reservation") or 0)
            multi_instance_skills[r["main_skill"]] = multi_instance_skills.get(r["main_skill"], 0) + 1

        lineage_conflicts = {k: v for k, v in lineage_seen.items() if len(v) > 1}
        max_color_cnt = max(total_colors.values()) if total_colors else 0
        tied_max_colors = [k for k, v in total_colors.items() if v == max_color_cnt and max_color_cnt > 0]
        gemstudded_effects_map = {
            "红(力量)": "对你的击中没有暴击伤害加成（暴击免伤）",
            "蓝(智慧)": "技能消耗总降 30%",
            "绿(敏捷)": "移动中使用技能的移动速度惩罚总降 40%",
        }
        active_gemstudded = [f"{c}: {gemstudded_effects_map[c]}" for c in tied_max_colors if c in gemstudded_effects_map]
        tie_note = (
            f"★ 检测到 {len(tied_max_colors)} 色最高并列（各 {max_color_cnt} 颗：{' / '.join(tied_max_colors)}）！"
            "古灵使徒斗士「嵌宝美玉」在多色并列最多时会【同时触发全部并列颜色的效果】——增删任何辅助前务必保持颜色平衡，避免破坏平票！"
            if len(tied_max_colors) >= 2
            else f"当前最高辅助颜色为「{tied_max_colors[0] if tied_max_colors else '无'}」（{max_color_cnt} 颗）"
        )
        gemling_summary = {
            "total_support_colors": total_colors,
            "highest_colors": tied_max_colors,
            "gemstudded_active_effects": active_gemstudded,
            "gemstudded_tie_note": tie_note,
            "thaumaturgical_max_res_bonus": {
                "火焰上限": f"+{total_colors['红(力量)'] // 3}%",
                "闪电上限": f"+{total_colors['绿(敏捷)'] // 3}%",
                "冰霜上限": f"+{total_colors['蓝(智慧)'] // 3}%",
            },
        }
        return {
            "total_groups": len(group_results),
            "all_groups_valid": bool(group_results) and len(group_results) == len(groups) and not lineage_conflicts and all(
                not r.get("error") and (r.get("all_valid") or not r.get("checks")) for r in group_results
            ),
            "total_estimated_spirit_if_all_active": total_est_spirit,
            "life_reservation_groups": life_res_groups,
            "lineage_unique_conflicts": lineage_conflicts,
            "gemling_color_analysis": gemling_summary,
            "note": "总精魂为全部技能同时激活的上限估算，需结合武器组 I/II 切换、装备授予零保留光环与精魂保留效能综合判断。",
            "groups": group_results,
        }

    def format_unique_item(self, u: dict) -> dict:
        slug = u.get("slug", "")
        img_file = u.get("image_file") or ""
        img_web = f"/unique-images/{Path(img_file).name}" if img_file else ""
        granted = []
        for sk in (u.get("granted_skills") or []):
            s_icon = sk.get("icon_file") or ""
            granted.append({
                "slug": sk.get("slug", ""),
                "name": sk.get("name", ""),
                "icon_web_path": f"/skill-icons/{Path(s_icon).name}" if s_icon else "",
            })
        return {
            "slug": slug,
            "tab": u.get("tab"),
            "name": u.get("name"),
            "english_name": u.get("english_name", ""),
            "base_type": u.get("base_type"),
            "item_class": u.get("item_class"),
            "requirements": u.get("requirements"),
            "properties": u.get("properties") or [],
            "detailed_properties": u.get("detailed_properties") or [],
            "implicit_mods": u.get("implicit_mods") or [],
            "explicit_mods": u.get("explicit_mods") or [],
            "cultivated_mods": u.get("cultivated_mods") or [],
            "flavour_text": u.get("flavour_text", ""),
            "granted_skills": granted,
            "keywords_used": u.get("keywords_used") or [],
            "custom_tags": self._active_unique_tags().get(slug, []),
            "corrupted": u.get("corrupted", False),
            "url": u.get("url"),
            "image_web_path": img_web,
        }

    def get_unique_by_slug(self, slug: str) -> dict | None:
        for u in self.uniques:
            if u.get("slug") == slug:
                return self.format_unique_item(u)
        return None

    def get_skill_detail(self, slug: str) -> dict | None:
        s = self.skills_by_slug.get(slug)
        if not s:
            return None
        item = dict(s)
        icon_f = s.get("icon_file") or ""
        item["icon_web_path"] = f"/skill-icons/{Path(icon_f).name}" if icon_f else ""

        def resolve_list(slugs: list[str]) -> list[dict]:
            out = []
            for sl in slugs:
                ref = self.skills_by_slug.get(sl)
                if ref:
                    ic = ref.get("icon_file") or ""
                    out.append({
                        "slug": sl,
                        "name": ref.get("name", sl),
                        "gem_color": ref.get("gem_color", ""),
                        "category": ref.get("category", ""),
                        "description": (ref.get("description") or "").split("\n")[0][:90],
                        "icon_web_path": f"/skill-icons/{Path(ic).name}" if ic else "",
                    })
                else:
                    out.append({"slug": sl, "name": sl, "gem_color": "", "category": "", "description": "", "icon_web_path": ""})
            return out

        item["supported_by_items"] = resolve_list(s.get("supported_by") or [])
        item["supported_gems_items"] = resolve_list(s.get("supported_gems") or [])
        return item

    def search_skills(
        self,
        keywords: list[str] | None = None,
        category: str | None = None,
        gem_color: str | None = None,
        tags: list[str] | str | None = None,
        limit: int = 30,
        compact: bool = False,
    ) -> dict:
        """检索技能/宝石。

        tags：标签筛选项（AND 逻辑），对应前端 poe2db 式关键词条；
        limit<=0 表示返回全部命中（技能页一次铺完整个库）；
        compact=True 时只回列表卡片需要的字段（等级表/Supported By 交给详情接口）。
        """
        kws = [k.lower() for k in normalize_keywords(keywords)]
        if isinstance(tags, str):
            tag_list = [t for t in re.split(r"[,，\s]+", tags) if t]
        else:
            tag_list = [t for t in (tags or []) if t]
        matched = []
        for s in self.skills:
            if category and category != s.get("category"):
                continue
            if gem_color and gem_color not in (s.get("gem_color") or ""):
                continue
            if tag_list:
                have = self.skill_tag_sets.get(s.get("slug", ""), set())
                if not all(t in have for t in tag_list):
                    continue
            blob = " ".join([
                s.get("name", ""),
                s.get("english_name", ""),
                s.get("category", ""),
                s.get("gem_color", ""),
                s.get("type_line", ""),
                s.get("tags", ""),
                s.get("description", ""),
                " ".join(s.get("properties") or []),
                " ".join(s.get("explicit_mods") or []),
                " ".join(s.get("quality_mods") or []),
            ]).lower()
            if kws and not all(k in blob for k in kws):
                continue
            matched.append(self._skill_list_item(s) if compact else self._skill_full_item(s))
        items = matched[:limit] if limit and limit > 0 else matched
        return {
            "matched_count": len(matched),
            "total": len(self.skills),
            "truncated": bool(limit and limit > 0 and len(matched) > limit),
            "items": items,
        }

    def _build_skill_tag_index(self) -> tuple[dict[str, set[str]], list[dict]]:
        """预生成「slug → 标签集合」和筛选条词表（含出现次数）。

        词表按出现次数降序（常见标签先露脸），同次数用 poe2db 的展示顺序兜底。
        """
        counts: dict[str, int] = defaultdict(int)
        by_slug: dict[str, set[str]] = {}
        for s in self.skills:
            tags = skill_tags_of(s)
            if s.get("slug"):
                by_slug[s["slug"]] = tags
            for t in tags:
                counts[t] += 1
        order = {t: i for i, t in enumerate(SKILL_TAG_ORDER)}
        facets = [
            {"tag": t, "count": c}
            for t, c in sorted(counts.items(), key=lambda kv: (-kv[1], order.get(kv[0], len(SKILL_TAG_ORDER)), kv[0]))
        ]
        return by_slug, facets

    @staticmethod
    def _skill_icon_web_path(s: dict) -> str:
        icon_f = s.get("icon_file") or ""
        return f"/skill-icons/{Path(icon_f).name}" if icon_f else ""

    def _skill_full_item(self, s: dict) -> dict:
        item = dict(s)
        item["icon_web_path"] = self._skill_icon_web_path(s)
        return item

    def _skill_list_item(self, s: dict) -> dict:
        """列表卡片用的精简技能条目：去掉 1—40 级表和整份 Supported By，响应体积能小一个量级。"""
        desc = (s.get("description") or "").split("\n")[0].strip()
        if len(desc) > 96:
            desc = desc[:94] + "…"
        return {
            "slug": s.get("slug", ""),
            "name": s.get("name", ""),
            "english_name": s.get("english_name", ""),
            "category": s.get("category", ""),
            "gem_color": s.get("gem_color", ""),
            "type_line": s.get("type_line", ""),
            "tags": s.get("tags", ""),
            "description": desc,
            "explicit_mods": (s.get("explicit_mods") or [])[:3],
            "icon_web_path": self._skill_icon_web_path(s),
        }


    def rank_skills_by_level(
        self,
        level: int = 20,
        metric: str = "attack_multiplier",
        tag_filter: str | None = None,
        top_n: int = 20,
    ) -> dict:
        """
        全量扫描所有 958 个宝石的 Level Effect 等级数值表，按指定等级和指标精确排序（防止大模型靠猜漏掉高倍率/高点伤技能）。
        metric:
          - 'attack_multiplier': 按指定等级的伤害倍率(%)降序排列（攻击技能核心指标）
          - 'spell_damage': 按指定等级的基础伤害数值（如 '造成 X - Y 伤害' 的均值）降序排列（法术技能核心指标）
          - 'mana': 按指定等级的魔力消耗降序排列
        """
        lv_str = str(level)
        ranked = []
        skip_cols = {"等级", "Requires 等级", "力量", "敏捷", "智慧", "魔力"}

        for g in self.skills:
            if tag_filter:
                blob = f"{g.get('type_line', '')} {g.get('tags', '')} {g.get('active_types', '')} {g.get('category', '')}"
                if tag_filter not in blob:
                    continue
            lv = g.get("level_effect") or {}
            headers = lv.get("headers") or []
            rows = lv.get("rows") or []
            target_row = None
            for r in rows:
                if r and r[0].strip() == lv_str:
                    target_row = r
                    break
            if not target_row:
                continue

            best_score = 0.0
            best_col = ""
            best_val = ""
            all_cols = {}

            for h, val in zip(headers[1:], target_row[1:]):
                if not val:
                    continue
                all_cols[h] = val
                if metric == "mana":
                    if h == "魔力":
                        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", val)]
                        if nums:
                            best_score, best_col, best_val = max(nums), h, val
                elif metric == "attack_multiplier":
                    if h in skip_cols or "%" not in val:
                        continue
                    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", val)]
                    if nums and max(nums) > best_score:
                        best_score, best_col, best_val = max(nums), h, val
                elif metric == "spell_damage":
                    if h in skip_cols or "%" in val:
                        continue
                    # 优先匹配带「伤害」的列（如 '造成 1 - 10 闪电伤害'）
                    if "伤害" not in h and "Damage" not in h:
                        continue
                    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", val.replace(",", " "))]
                    if nums:
                        avg = sum(nums) / len(nums)
                        if avg > best_score:
                            best_score, best_col, best_val = avg, h, val

            if best_score > 0:
                ranked.append((best_score, {
                    "name": g.get("name"),
                    "slug": g.get("slug"),
                    "category": g.get("category"),
                    "type_line": g.get("type_line"),
                    "tags": g.get("tags"),
                    "level": level,
                    "metric_column": best_col,
                    "metric_value": best_val,
                    "score": round(best_score, 2),
                    "level_row": all_cols,
                }))

        ranked.sort(key=lambda x: -x[0])
        return {
            "level": level,
            "metric": metric,
            "tag_filter": tag_filter,
            "scanned_gems": len(self.skills),
            "matched_count": len(ranked),
            "top_items": [x[1] for x in ranked[:top_n]],
        }

    def search_keywords(self, query: str, limit: int = 15) -> dict:
        q = normalize_query_text(query).lower()
        exact, partial = [], []
        for kw in self.keywords:
            aliases = [a.lower() for a in (kw.get("aliases") or [kw.get("name", "")])]
            if q in aliases or q == (kw.get("name") or "").lower():
                exact.append(kw)
            elif q in " ".join(aliases) or q in (kw.get("description") or "").lower():
                partial.append(kw)
        items = (exact + partial)[:limit]
        return {
            "matched_count": len(exact) + len(partial),
            "items": items,
        }

    # 内置 PoE2 同义词映射，避免模型临场忘换近义词
    SYNONYM_MAP = {
        "生命": ["生命上限", "生命"],
        "生命值": ["生命上限", "生命"],
        "血量": ["生命上限", "生命"],
        "魔力": ["魔力上限", "魔力"],
        "蓝量": ["魔力上限", "魔力"],
        "护盾": ["能量护盾"],
        "ES": ["能量护盾"],
        "暴击": ["暴击率", "暴击几率", "暴击伤害"],
        "暴击率": ["暴击率", "暴击几率"],
        "输出": ["伤害", "暴击", "荆棘", "点燃", "流血", "中毒", "腐化之血", "异常"],
        "伤害": ["伤害", "荆棘", "点燃", "流血", "中毒", "腐化之血"],
        "吸血": ["生命偷取"],
        "反伤": ["荆棘"],
        "攻速": ["攻击速度", "技能速度"],
        "施法速度": ["施法速度", "技能速度"],
    }

    def search_mechanism(
        self,
        core_stat: str,
        goal: str = "伤害",
        scope: str = "all",
        limit_uniques: int | None = None,
        limit_mods: int | None = None,
        limit_skills: int | None = None,
    ) -> dict:
        rs = load_runtime_settings()
        limit_uniques = limit_uniques if limit_uniques is not None else rs["limit_mech_uniques"]
        limit_mods = limit_mods if limit_mods is not None else rs["limit_mech_mods"]
        limit_skills = limit_skills if limit_skills is not None else rs["limit_mech_skills"]
        stat_key = normalize_query_text(core_stat)
        goal_key = normalize_query_text(goal) if goal else ""
        stat_terms = self.SYNONYM_MAP.get(stat_key, [stat_key])
        goal_terms = self.SYNONYM_MAP.get(goal_key, [goal_key]) if goal_key else []
        mech_patterns = [
            ("缩放型", ["每"]),
            ("转化/附加型", ["相当于", "等同", "转化为", "附加", "造成"]),
            ("消耗/献祭型", ["消耗", "献祭"]),
        ]
        noise_phrases = (
            "生命偷取", "魔力偷取", "每秒再生", "每秒回复",
            "每击败", "每击中一名敌人获得", "吸纳为生命", "每秒失去",
        )

        out = {
            "core_stat": core_stat,
            "expanded_stat_terms": stat_terms,
            "goal": goal,
            "scope": scope,
        }

        # 1. 扫描暗金
        if scope in ("all", "equipment"):
            unique_hits = []
            for u in self.uniques:
                mod_lines = (
                    (u.get("implicit_mods") or [])
                    + (u.get("explicit_mods") or [])
                    + (u.get("cultivated_mods") or [])
                )
                matched_types = []
                matched_lines = []
                has_goal = False
                for ln in mod_lines:
                    if not any(st in ln for st in stat_terms):
                        continue
                    if any(np in ln for np in noise_phrases):
                        continue
                    for mtype, mwords in mech_patterns:
                        if any(mw in ln for mw in mwords):
                            if mtype not in matched_types:
                                matched_types.append(mtype)
                            if ln not in matched_lines:
                                matched_lines.append(ln)
                            if not goal_terms or any(gt in ln for gt in goal_terms):
                                has_goal = True
                if matched_lines:
                    score = (10 if has_goal else 0) + (3 if any(stat_terms[0] in l for l in matched_lines) else 0) + len(matched_lines)
                    fmt = self.format_unique_item(u)
                    unique_hits.append((score, {
                        "name": fmt["name"],
                        "base_type": fmt["base_type"],
                        "item_class": fmt["item_class"],
                        "requirements": fmt["requirements"],
                        "mechanism_types": matched_types,
                        "matched_lines": matched_lines,
                        "explicit_mods": fmt["explicit_mods"],
                        "cultivated_mods": fmt["cultivated_mods"],
                    }))
            unique_hits.sort(key=lambda x: (-x[0], x[1]["name"]))
            out["unique_matched_count"] = len(unique_hits)
            out["uniques"] = [x[1] for x in unique_hits[:limit_uniques]]

        # 2. 扫描普通/稀有/渎灵/增幅器词缀
        if scope in ("all", "equipment"):
            mod_grouped = defaultdict(list)
            for m in self.mods:
                txt = m["text"]
                if not any(st in txt for st in stat_terms):
                    continue
                if any(np in txt for np in noise_phrases):
                    continue
                hit_type = None
                for mtype, mwords in mech_patterns:
                    if any(mw in txt for mw in mwords):
                        hit_type = mtype
                        break
                if not hit_type:
                    continue
                if goal_terms and not any(gt in txt for gt in goal_terms) and hit_type != "消耗/献祭型":
                    continue
                key = (
                    hit_type,
                    m["source"],
                    m["affix_type"],
                    m["name"] or "-",
                    m["level"],
                    txt,
                    m["weight"],
                    "/".join(m["mod_family"]),
                )
                mod_grouped[key].append(m["category"])

            mod_items = []
            for (ht, src, at, name, lv, txt, w, fam), cats in sorted(mod_grouped.items()):
                mod_items.append({
                    "mechanism_type": ht,
                    "source": src,
                    "affix_type": at,
                    "name": name,
                    "level": lv,
                    "text": txt,
                    "weight": w,
                    "mod_family": fam,
                    "categories": sorted(set(cats)),
                })
            out["mod_matched_count"] = len(mod_items)
            out["mods"] = mod_items[:limit_mods]

        # 3. 扫描全量 958 个技能/精神增益/辅助宝石
        if scope in ("all", "skills"):
            skill_hits = []
            for s in self.skills:
                s_lines = (
                    ([s.get("description")] if s.get("description") else [])
                    + (s.get("explicit_mods") or [])
                    + (s.get("quality_mods") or [])
                )
                matched_types = []
                matched_lines = []
                has_goal = False
                for ln in s_lines:
                    if not any(st in ln for st in stat_terms):
                        continue
                    if any(np in ln for np in noise_phrases):
                        continue
                    for mtype, mwords in mech_patterns:
                        if any(mw in ln for mw in mwords):
                            if mtype not in matched_types:
                                matched_types.append(mtype)
                            if ln not in matched_lines:
                                matched_lines.append(ln)
                            if not goal_terms or any(gt in ln for gt in goal_terms):
                                has_goal = True
                if matched_lines:
                    # 真正的自身属性缩放/转化（含「每…附加/提高/获得/总增」或「相当于/等同」）优先于「破损/粉碎敌人护甲」
                    is_true_scaling = any(
                        ("每" in l and any(w in l for w in ("附加", "提高", "获得", "总增", "造成")))
                        or any(w in l for w in ("相当于", "等同", "转化为"))
                        for l in matched_lines
                    )
                    is_enemy_break = all(("破损" in l or "粉碎" in l) and "每" not in l for l in matched_lines)
                    score = (
                        (20 if is_true_scaling else 0)
                        + (10 if has_goal else 0)
                        + (3 if any(stat_terms[0] in l for l in matched_lines) else 0)
                        - (8 if is_enemy_break else 0)
                        + len(matched_lines)
                    )
                    skill_hits.append((score, {
                        "slug": s.get("slug"),
                        "name": s.get("name"),
                        "category": s.get("category"),
                        "type_line": s.get("type_line"),
                        "tags": s.get("tags"),
                        "mechanism_types": matched_types,
                        "matched_lines": matched_lines,
                        "explicit_mods": s.get("explicit_mods") or [],
                    }))
            skill_hits.sort(key=lambda x: (-x[0], x[1]["name"]))
            out["skill_matched_count"] = len(skill_hits)
            out["skills"] = [x[1] for x in skill_hits[:limit_skills]]

        return out

    def search_uniques(
        self,
        keywords: list[str] | None = None,
        exclude_keywords: list[str] | None = None,
        item_class: str | None = None,
        tab: str | None = None,
        custom_tag: str | None = None,
        only_cultivated: bool = False,
        same_line_only: bool = False,
        limit: int = 40,
    ) -> dict:
        """检索传奇（暗金）装备，优先把所有关键词命中在同一条词缀内的装备排在最前面。"""
        matched = []
        kws_lower = [kw.lower() for kw in normalize_keywords(keywords)]
        ex_lower = [kw.lower() for kw in (exclude_keywords or []) if kw]

        active_tags = self._active_unique_tags()
        for u in self.uniques:
            slug = u.get("slug", "")
            u_tags = active_tags.get(slug, [])
            if tab and tab != u.get("tab"):
                continue
            if item_class and item_class not in (u.get("item_class") or "") and item_class not in (u.get("base_type") or ""):
                continue
            if custom_tag and custom_tag not in u_tags:
                continue
            if only_cultivated and not u.get("cultivated_mods"):
                continue

            lines = (
                [u.get("name", ""), u.get("base_type", ""), u.get("item_class", "")]
                + u_tags
                + (u.get("properties") or [])
                + (u.get("implicit_mods") or [])
                + (u.get("explicit_mods") or [])
                + (u.get("cultivated_mods") or [])
            )
            blob = " ".join(lines).lower()
            if kws_lower and not all(kw in blob for kw in kws_lower):
                continue
            if ex_lower and any(kw in blob for kw in ex_lower):
                continue

            # 计算单行精准命中数：所有关键词同时出现在同一条词缀里，权重远高于跨行拼凑
            same_line_hits = 0
            if kws_lower:
                for ln in lines:
                    ln_l = ln.lower()
                    if all(kw in ln_l for kw in kws_lower):
                        same_line_hits += 1
            if same_line_only and kws_lower and same_line_hits == 0:
                continue

            matched.append((same_line_hits, self.format_unique_item(u)))

        # 单行命中的装备优先排在前面，防止跨行噪音把核心暗金挤出 limit
        matched.sort(key=lambda x: -x[0])
        items = [x[1] for x in matched]

        return {
            "matched_count": len(items),
            "same_line_matched_count": sum(1 for s, _ in matched if s > 0),
            "truncated": len(items) > limit,
            "items": items[:limit],
        }

    def search_mods(
        self,
        keywords: list[str] | None = None,
        exclude_keywords: list[str] | None = None,
        category: str | None = None,
        category_group: str | None = None,
        source: str | None = None,
        affix_type: str | None = None,
        tag: str | None = None,
        mod_family: str | None = None,
        max_ilvl: int | None = None,
        min_number: float | None = None,
        limit: int = 80,
    ) -> dict:
        """按条件精确检索词缀，并按「来源/前后缀/词条文本」合并装备分类，避免刷屏。"""
        norm_kws = normalize_keywords(keywords)
        results = []
        for m in self.mods:
            text = m["text"]
            searchable = f"{text} {m['name']} {' '.join(m['mod_family'])} {' '.join(m['tags'])}"
            if norm_kws and not all(kw in searchable for kw in norm_kws):
                continue
            if exclude_keywords and any(kw in text for kw in exclude_keywords):
                continue
            if category and category not in m["category"]:
                continue
            if category_group and category_group != m["category_group"]:
                continue
            if source and source not in m["source"]:
                continue
            if affix_type and affix_type != m["affix_type"]:
                continue
            if tag and tag not in m["tags"]:
                continue
            if mod_family and not any(mod_family.lower() in f.lower() for f in m["mod_family"]):
                continue
            if max_ilvl is not None and isinstance(m["level"], int) and m["level"] > max_ilvl:
                continue
            if min_number is not None and self._max_number(text) < min_number:
                continue
            results.append(m)

        # 按 (source, affix_type, name, level, text, weight, mod_family) 聚合装备分类并保留精确 T 级
        grouped = defaultdict(list)
        tier_meta: dict[tuple, tuple[int, int]] = {}
        for m in results:
            key = (
                m["source"],
                m["affix_type"],
                m["name"] or "-",
                m["level"],
                m["text"],
                m["weight"],
                "/".join(m["mod_family"]),
            )
            grouped[key].append(m["category"])
            t_cur = int(m.get("tier") or 0)
            t_tot = int(m.get("tier_total") or 0)
            if t_cur > 0 and (key not in tier_meta or t_cur < tier_meta[key][0]):
                tier_meta[key] = (t_cur, t_tot)

        items = []
        for key, cats in sorted(
            grouped.items(),
            key=lambda x: (
                0 if x[0][0] == "基础" else 1,
                x[0][0],
                0 if x[0][1] == "前缀" else (1 if x[0][1] == "后缀" else 2),
                -(x[0][3] if isinstance(x[0][3], int) else 0),
                x[0][4],
            ),
        ):
            src, at, name, lv, txt, w, fam = key
            t_num, t_tot = tier_meta.get(key, (0, 0))
            items.append({
                "source": src,
                "affix_type": at,
                "name": name,
                "level": lv,
                "tier": t_num,
                "tier_total": t_tot,
                "text": txt,
                "weight": w,
                "mod_family": fam,
                "categories": sorted(set(cats)),
            })

        return {
            "matched_raw_rows": len(results),
            "grouped_count": len(items),
            "truncated": len(items) > limit,
            "items": items[:limit],
        }

    def calc_mod_probability(
        self,
        category: str,
        item_level: int,
        affix_type: str = "前缀",
        source: str = "基础",
        target_keywords: list[str] | None = None,
        existing_families: list[str] | None = None,
    ) -> dict:
        """
        计算指定装备、物品等级、词缀池下，目标词缀的精确出现概率。
        自动处理规则：
        - 渎灵词缀与异界的合并在同一权重池
        - 排除已有词缀族（互斥）
        - 过滤物品等级 > item_level 的词缀
        """
        if category not in self.categories:
            fuzzy = [c for c in self.categories if category in c]
            return {
                "error": f"未找到精确分类 '{category}'",
                "suggestions": fuzzy[:10],
            }

        # 渎灵词缀与异界的合并计算权重
        if source in ("渎灵词缀", "异界的"):
            valid_sources = {"渎灵词缀", "异界的"}
        else:
            valid_sources = {source}

        existing = set(existing_families or [])
        pool = []
        for m in self.mods:
            if m["category"] != category:
                continue
            if m["source"] not in valid_sources:
                continue
            if m["affix_type"] != affix_type:
                continue
            if isinstance(m["level"], int) and m["level"] > item_level:
                continue
            if existing and any(f in existing for f in m["mod_family"]):
                continue
            w = m["weight"]
            if not isinstance(w, (int, float)) or w <= 0:
                continue
            pool.append(m)

        total_weight = sum(m["weight"] for m in pool)
        if total_weight == 0:
            return {
                "category": category,
                "item_level": item_level,
                "sources_used": sorted(valid_sources),
                "affix_type": affix_type,
                "total_weight": 0,
                "pool_size": 0,
                "message": "该条件下没有可随机生成的词缀（权重总和为 0）",
            }

        targets = pool
        if target_keywords:
            targets = [
                m for m in pool
                if all(kw in f"{m['text']} {m['name']} {' '.join(m['mod_family'])}" for kw in target_keywords)
            ]

        target_weight = sum(m["weight"] for m in targets)
        return {
            "category": category,
            "item_level": item_level,
            "sources_used": sorted(valid_sources),
            "affix_type": affix_type,
            "excluded_families": sorted(existing),
            "pool_mod_count": len(pool),
            "total_weight": total_weight,
            "target_mod_count": len(targets),
            "target_weight": target_weight,
            "combined_probability_pct": round(target_weight / total_weight * 100, 4),
            "targets": [
                {
                    "source": m["source"],
                    "name": m["name"] or "-",
                    "level": m["level"],
                    "text": m["text"],
                    "mod_family": m["mod_family"],
                    "weight": m["weight"],
                    "probability_pct": round(m["weight"] / total_weight * 100, 4),
                }
                for m in targets[:30]
            ],
        }


# ---------------------------------------------------------------------------
# 3. Tool Definitions（OpenAI Function Calling 标准格式）
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_metadata",
            "description": "列出数据库中所有装备分组、装备分类名称和词缀来源名称。不确定精确分类名或来源名时调用。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_mods",
            "description": "在 PoE2 装备词缀库中按关键词、部位、来源、前后缀、物品等级、最小数值等条件精确检索词缀。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "必须同时包含的关键词列表（匹配词条文本、词缀名、词缀族、标签），如 ['投射物', '等级'] 或 ['暴击率', '提高']",
                    },
                    "exclude_keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "词条文本中要排除的关键词列表，如 ['伤害']",
                    },
                    "category": {
                        "type": "string",
                        "description": "装备分类名（支持模糊包含），如 '项链'、'头盔'、'法器'、'弓类'",
                    },
                    "category_group": {
                        "type": "string",
                        "description": "装备大类，如 '单手武器'、'双手武器'、'饰品'、'头盔'、'手套'、'鞋子'、'胸甲'、'副手'、'药剂'",
                    },
                    "source": {
                        "type": "string",
                        "description": "词缀来源（支持模糊包含），如 '基础'、'渎灵'、'精华'、'被腐化'、'增幅器'、'异界的'",
                    },
                    "affix_type": {
                        "type": "string",
                        "description": "前后缀类型，如 '前缀'、'后缀'、'被腐化'、'增幅器'",
                    },
                    "tag": {"type": "string", "description": "词缀标签，如 '生命'、'暴击'、'施法'、'速度'"},
                    "mod_family": {"type": "string", "description": "词缀族名称（模糊匹配）"},
                    "max_ilvl": {"type": "integer", "description": "装备物品等级上限（只返回需求等级 <= max_ilvl 的词缀）"},
                    "min_number": {"type": "number", "description": "词条中出现的最大数值需 >= 此值，例如查 30% 暴击率时传 30"},
                    "limit": {"type": "integer", "description": "最多返回多少条聚合结果，默认 80"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calc_mod_probability",
            "description": "精确计算某件装备在指定物品等级下，某个词缀池中目标词缀的权重占比和出现概率（自动处理渎灵+异界合池与词缀族互斥）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "精确装备分类名，如 '法器'、'项链'、'头盔(str)'"},
                    "item_level": {"type": "integer", "description": "装备的物品等级，如 65、75、82"},
                    "affix_type": {"type": "string", "description": "'前缀' 或 '后缀'（腐化等填对应来源名）"},
                    "source": {"type": "string", "description": "词缀来源，默认 '基础'；查渎灵/异界会自动合并权重池"},
                    "target_keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "目标词缀关键词列表，如 ['召唤图腾'] 或 ['暴击率']",
                    },
                    "existing_families": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "装备上已经存在的词缀族列表（这些同族词缀会被排除出权重池）",
                    },
                },
                "required": ["category", "item_level", "affix_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_uniques",
            "description": "在 PoE2 传奇（暗金）装备库中检索暗金装备的名称、底子、部位、固有词缀、传奇词缀和 Cultivated 变异词缀。用户询问暗金/传奇装备、某件传奇的效果、或哪些暗金能提供某种机制/属性时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "必须同时包含的关键词列表（匹配装备名、底子、部位和所有词缀文本），如 ['法术', '技能等级'] 或 ['暴击'] 或 ['生机之记']",
                    },
                    "exclude_keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要排除的关键词列表",
                    },
                    "item_class": {
                        "type": "string",
                        "description": "装备子分类（支持模糊包含），如 '法杖'、'弓'、'头盔'、'胸甲'、'项链'、'戒指'、'护盾'、'珠宝'",
                    },
                    "tab": {
                        "type": "string",
                        "enum": ["武器传奇", "护甲传奇", "其他传奇"],
                        "description": "传奇装备大类",
                    },
                    "custom_tag": {
                        "type": "string",
                        "description": "按用户手动打的自定义标签精确筛选，如 '开荒'、'毕业'、'召唤'",
                    },
                    "only_cultivated": {
                        "type": "boolean",
                        "description": "设为 true 时仅返回拥有 Cultivated 变异词缀的传奇装备",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "最多返回多少件传奇装备，默认 40",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_skills",
            "description": "在独立全量 1.0 技能与宝石库（poe2_skills.jsonl，共 1,182 个主动技能/辅助宝石/精神增益/装备自带技能）中查询技能与辅助宝石的详细数值、消耗、暴击率、标签、辅助效果、品质额外效果等。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "技能/辅助宝石名、标签或效果关键词列表，如 ['混沌箭']、['投射物', '连锁']、['暴击']",
                    },
                    "category": {
                        "type": "string",
                        "enum": ["技能宝石", "辅助宝石", "精神/增益宝石"],
                        "description": "按宝石大类筛选",
                    },
                    "gem_color": {
                        "type": "string",
                        "description": "按颜色/属性筛选，如 '力量'、'敏捷'、'智慧'",
                    },
                    "limit": {"type": "integer", "description": "最多返回条数，默认 30"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_skill_detail",
            "description": "获取单个技能/辅助宝石的完整详情，包含 1—40 级等级数值表（Level Effect）、推荐辅助宝石、以及完整的 Supported By（可连辅助宝石）或 Supported Gem（可辅助技能）列表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "slug": {"type": "string", "description": "技能的英文 slug（可先通过 search_skills 获取），如 'Spark'、'Chaos_Bolt'、'Leap_Slam'"},
                },
                "required": ["slug"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rank_skills_by_level",
            "description": "【全量排行必用】扫描全部 1,182 个技能宝石的 Level Effect 等级表，按指定等级（如 20 级或 40 级）精确排行。用户问「什么技能 X 级伤害倍率最高」「法术基础点伤最高的是哪个技能」「蓝耗最高」时，必须调用此工具，严禁靠猜测几个技能来比较！",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {"type": "integer", "description": "要对比的技能等级，如 20 或 40"},
                    "metric": {
                        "type": "string",
                        "enum": ["attack_multiplier", "spell_damage", "mana"],
                        "description": "attack_multiplier=攻击伤害倍率(%)排行；spell_damage=法术基础点伤排行；mana=魔力消耗排行",
                    },
                    "tag_filter": {
                        "type": "string",
                        "description": "可选标签过滤，如 '攻击'、'法术'、'投射物'、'近战'、'猛击'",
                    },
                    "top_n": {"type": "integer", "description": "返回前多少名，默认 20"},
                },
                "required": ["level", "metric"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_mechanism",
            "description": "【优先使用】确定性多路机制检索工具：当用户问「堆叠某属性(如生命/魔力/护盾/力量)换取输出/防御」「有哪些装备或技能能把 A 转化/缩放成 B」时，优先调用此工具！它会在后端一次性自动覆盖缩放型(每)、转化/附加型(相当于/等同/转化为/附加/造成)、消耗/献祭型，同时扫描【稀有词缀 + 全部暗金 + 全部 958 个技能/精神增益/辅助宝石】，保证每次结果完整且稳定不漏检。",
            "parameters": {
                "type": "object",
                "properties": {
                    "core_stat": {
                        "type": "string",
                        "description": "核心堆叠属性，如 '生命'、'魔力'、'护盾'、'力量'、'敏捷'、'智慧'、'护甲'、'闪避'",
                    },
                    "goal": {
                        "type": "string",
                        "description": "目标收益方向，如 '输出'、'伤害'、'暴击'、'护盾'、'护甲'，默认 '伤害'",
                    },
                    "scope": {
                        "type": "string",
                        "enum": ["skills", "equipment", "all"],
                        "description": "检索范围：用户只问「什么技能」时必须传 'skills'；只问「什么装备」时必须传 'equipment'；未限定时传 'all'",
                    },
                },
                "required": ["core_stat"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_anoints",
            "description": "查询液化情感（Liquid Emotions）项链涂油配方（共 874 条核心天赋配方，含 17 条仅涂油可获得的专属天赋）以及 27 种液化情感本身的地图/珠宝效果。支持按天赋名/效果查配方，或按手头的情感材料反查能涂什么天赋。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "天赋名或效果关键词，如 ['暴击']、['魔力上限']、['沙漠之蔑']",
                    },
                    "emotions": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "按情感材料筛选配方，如 ['愤怒', '愤怒', '愤怒'] 或 ['孤立', '恐惧']",
                    },
                    "anoint_only": {
                        "type": "boolean",
                        "description": "设为 true 时仅返回 17 个「只能通过涂油获得」的专属核心天赋",
                    },
                    "include_emotion_items": {
                        "type": "boolean",
                        "description": "设为 true 时一并返回 27 种液化情感物品的引路石/珠宝工艺效果",
                    },
                    "limit": {"type": "integer", "description": "最多返回条数，默认 30"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ascendancy",
            "description": "获取 PoE2 1.0 升华职业的完整天赋分支树（含每个升华节点的深度、前置依赖链与完整词条，方便规划 8 点升华路线）。不传 name 时列出全部 27 个升华职业（含 1.0 决斗者：万兵之主/断罪骁骑，暗影：暗影大师/潜伏者）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "升华中文名、英文名或基础职业名，如 '风暴编织者'、'泰坦'、'女巫'、'魔巫'",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_passives",
            "description": "在 PoE2 1.0 天赋树（5,422 个有效节点）中搜索基石天赋(Keystone)、核心天赋(Notable)、升华天赋、小天赋或珠宝插槽的名称与效果。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "关键词列表，如 ['暴击']、['魔力上限']、['火之化身']、['生命偷取']",
                    },
                    "node_type": {
                        "type": "string",
                        "enum": ["基石天赋", "核心天赋", "升华天赋", "小天赋", "珠宝插槽"],
                        "description": "按天赋节点类型筛选",
                    },
                    "ascendancy": {
                        "type": "string",
                        "description": "按升华名称筛选，如 '风暴编织者'、'泰坦'、'祈求者'、'神谕者'",
                    },
                    "limit": {"type": "integer", "description": "最多返回条数，默认 30"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "shortest_passive_path",
            "description": "使用无向图 BFS 算法精确计算天赋树最短路径与所需天赋点数。支持单目标或多目标（自动复用公共过路点）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "start": {
                        "type": "string",
                        "description": "起点：可以是职业名（如 '女巫'、'魔巫'、'战士'、'决斗者'、'暗影'、'游侠'、'行者'、'佣兵'、'德鲁伊'、'女猎手'）、升华名（如 '风暴编织者'、'万兵之主'、'暗影大师'）或任意天赋节点名/ID",
                    },
                    "targets": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "1 个或多个目标天赋名称或 ID（建议先用 search_passives 确认准确名称），如 ['火之化身'] 或 ['火之化身', '异能魔力']",
                    },
                },
                "required": ["start", "targets"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_bases",
            "description": "检索 PoE2 1.0 全量 1,829 件装备底材（含单/双手剑、匕首、陷阱、武器/护甲/盾牌副手/饰品/腰带/药剂/咒符/珠宝），可查最高基础物理 DPS、最高基础护甲/闪避/能量护盾/符文结界/精魂/暴击率/攻速/格挡，以及带特定基底固有词缀或自带技能的底材。问「什么底子 X 最高/最多」时务必传入对应的 sort_by（如 ward 查符文结界、armour 查护甲、es 查能量护盾）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "关键词列表（全部匹配），如 ['投射物']、['能量护盾']、['混沌箭']、['裂隙戒指']",
                    },
                    "group": {"type": "string", "description": "大类筛选：单手武器/双手武器/副手/护甲/饰品/腰带/药剂/珠宝"},
                    "category": {"type": "string", "description": "具体部位分类，如 '弓类'、'法杖'、'盾牌'、'护甲'、'头盔'、'戒指'、'咒符'"},
                    "min_req_level": {"type": "integer", "description": "最低需求等级"},
                    "max_req_level": {"type": "integer", "description": "最高需求等级"},
                    "has_implicit": {"type": "boolean", "description": "为 true 时仅返回带有基底固有词缀或自带技能的底材"},
                    "sort_by": {
                        "type": "string",
                        "enum": ["req_level", "req_level_asc", "phys_dps", "armour", "evasion", "es", "ward", "crit", "aps", "block", "spirit"],
                        "description": "排序方式：req_level(等级降序)/phys_dps(基础物理DPS)/armour(护甲)/evasion(闪避)/es(能量护盾)/ward(符文结界)/crit(暴击率)/aps(攻速)/block(格挡)/spirit(精魂)",
                    },
                    "limit": {"type": "integer", "description": "返回条数上限"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_vaal_enchants",
            "description": "查询 PoE2 全部 31 个装备/珠宝部位的「瓦尔宝珠被腐化附魔」词条池（共 337 条）。同一部位底子无论普通、魔法、稀有还是暗金品质，用瓦尔宝珠腐化出额外附魔时均共用此池。",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "部位名称，如 '弓类'、'法杖'、'长杖'、'盾牌'、'护甲'、'头盔'、'手套'、'鞋子'、'项链'、'戒指'、'腰带'、'红玉珠宝'"},
                    "group": {"type": "string", "description": "大类筛选：单手武器/双手武器/副手/护甲/饰品/腰带/珠宝"},
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "关键词筛选，如 ['额外箭矢']、['技能等级']、['暴击']",
                    },
                    "limit": {"type": "integer", "description": "返回条数上限，默认 60"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_crafting",
            "description": "查询 PoE2 常规做装工艺物品（共 55 件：提升稀有度通货、强化/移除词缀通货、亵渎骨头以及 27 种做装预兆如左旋/右旋/同质化/消减/强效剥离预兆等），用于设计精准做装步骤。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "关键词列表，如 ['崇高']、['预兆']、['剥离']、['亵渎']、['同质化']",
                    },
                    "category": {
                        "type": "string",
                        "enum": ["提升稀有度", "强化或移除词缀", "工艺预兆", "亵渎"],
                        "description": "工艺分类筛选",
                    },
                    "limit": {"type": "integer", "description": "返回条数上限，默认 40"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_keywords",
            "description": "查询 PoE2 官方游戏机制关键词词典（如 死亡凋零、曝露、在场、被包围、致盲、能量护盾等的具体机制定义）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "机制关键词名称，如 '死亡凋零'、'曝露'、'在场'"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "parse_pasted_item",
            "description": "解析用户在 PoE2 游戏内按 Ctrl+C 复制的装备纯文本，精确提取底材、物等 iLvl、已占用前缀/后缀估算与剩余可洗词缀池，用于做装路线诊断与估价分析。",
            "parameters": {
                "type": "object",
                "properties": {
                    "raw_text": {"type": "string", "description": "从游戏内 Ctrl+C 复制的完整装备文本"},
                },
                "required": ["raw_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_skill_links",
            "description": "确定性校验单组技能连线（自动识别 Meta 触发器/诅咒光环内嵌子技能、达拉的渴望/任意技能凑色辅助、群星召唤等子技能击中增益、乌崔德精准槽位计数、辅助红绿蓝颜色与精魂/生命保留转换）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "main_skill": {"type": "string", "description": "主技能或 Meta 触发器中文名，如 '群星召唤'、'躲闪时施放'、'诅咒光环'"},
                    "support_gems": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "同组内其余宝石列表（包含 Meta 组内嵌的子法术/诅咒 + 全部辅助宝石）",
                    },
                },
                "required": ["main_skill", "support_gems"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_skill_groups",
            "description": "一次性批量校验整套 PoB2 角色的全部技能组！只需调用 1 次即可逐组核验全部连线合法性、Meta 子技能归属、乌崔德三件套槽位计数、全身红/绿/蓝辅助颜色总数（古灵使徒斗士嵌宝美玉/奇术灌输）、血统唯一性冲突与总精魂/生命保留。",
            "parameters": {
                "type": "object",
                "properties": {
                    "groups": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "slot": {"type": "string", "description": "可选槽位或标签名"},
                                "main_skill": {"type": "string", "description": "该组首颗主技能/Meta技能名"},
                                "support_gems": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "该组其余子技能与辅助宝石列表",
                                },
                            },
                            "required": ["main_skill", "support_gems"],
                        },
                        "description": "PoB2 角色的全部技能组列表",
                    },
                },
                "required": ["groups"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plan_builds",
            "description": "推演 1.0 构筑，优先用于新建或比较 BD。按角色等级、精魂和辅助槽筛选，检查连线、升华路径与主树下一点。未提供角色装备时只能比较基准变化。",
            "parameters": {
                "type": "object",
                "properties": {
                    "class_name": {"type": "string", "description": "基础职业，如暗影"},
                    "ascendancy": {"type": "string", "description": "升华，如潜伏者"},
                    "main_skill": {"type": "string", "description": "仅限明确指定的主技能，中文名或 slug"},
                    "goal": {"type": "string", "enum": ["攻坚", "速刷", "开荒"]},
                    "level": {"type": "integer", "description": "角色等级，默认按 90 级推演"},
                    "slots": {"type": "integer", "description": "可用辅助槽数 0–5，默认 2"},
                    "spirit": {"type": "integer", "description": "可分配精魂上限，未提供则省略"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "shortest_passive_path_from_allocated",
            "description": "多源 BFS 增量算点：当用户已携带右侧天赋树已点盘面（或给出已点节点 ID）时，计算从当前已点盘面连向目标大点/基石还需额外补最少多少点。",
            "parameters": {
                "type": "object",
                "properties": {
                    "targets": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "目标天赋中文名或 ID 列表",
                    },
                    "allocated_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "可选，已点节点 ID 列表；留空时自动读取用户勾选携带的右侧天赋树盘面",
                    },
                    "start_class": {"type": "string", "description": "可选，兜底职业起点名"},
                },
                "required": ["targets"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_meta_builds",
            "description": "按赛季、技能、职业、装备检索多流派参考。1.0 中 reference_type 区分公开攻略与数据库推演；class_rank 仅为职业占比名次，不能据此宣称角色实测、技能排名或造价。历史蓝图的引擎数值只作估算。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "自由关键词（中文/英文/BD编号如 BD-01），如 '躲闪时施放 嵌宝美玉'、'开荒 坦克'、'天界合金 电弧'"},
                    "season": {"type": "string", "description": "筛选赛季：1.0 瓦尔克拉斯征服者，或 0.5.5、0.5、0.4、0.3、0.2"},
                    "defense": {"type": "string", "description": "可选防御体系筛选：'纯护盾/CI'、'闪避/偏转'、'护甲/格挡'、'魔力 MoM'、'高血/符文结界'"},
                    "ascendancy": {"type": "string", "description": "可选升华筛选，如 '古灵使徒斗士'、'萨满'、'武圣'、'命源法师'、'锐眼'、'追猎者'、'灵魂行者'、'战术家'、'巫妖'、'奇塔弗匠师'"},
                    "budget": {"type": "string", "description": "可选造价档位：'开荒'、'中造价'、'终局'、'镜子'"},
                    "playstyle": {"type": "string", "description": "可选玩法筛选：'清图速刷'、'攻坚首领'、'开荒低造价'、'触发自走'、'召唤伙伴'、'持续异常'、'硬核坦克'"},
                    "skill": {"type": "string", "description": "可选核心技能筛选"},
                    "unique": {"type": "string", "description": "可选核心暗金筛选"},
                    "sort_by": {"type": "string", "description": "可选排序：'dps'（PoB2实算DPS降序）、'ehp'（有效生命降序）、'budget'（起手造价升序）"},
                    "only_round1": {"type": "boolean", "description": "是否仅返回第一轮 10 套带全槽位配装与校验连线的精编 BD"},
                    "limit": {"type": "integer", "description": "返回构筑数量上限，默认 5"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_meta_builds",
            "description": "横向对比 2–4 套真实成型 PoE2 BD（支持传 BD ID、BD-01~BD-10 编号或关键词），一次性拉出每套的造价档位、伤害与防御架构、核心技能/暗金、协同闭环、阶段路线与避坑点，便于多 BD 参考选型。",
            "parameters": {
                "type": "object",
                "properties": {
                    "targets": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "待横向对比的 2–4 套 BD 标识或关键词，如 ['BD-01', 'BD-02', 'BD-04'] 或 ['古灵双躲闪', '萨满万蓝', '血法师献祭之心']",
                    },
                },
                "required": ["targets"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_wiki",
            "description": "检索本地权威《流放之路2》LLM-Wiki 知识库（涵盖 PoE2 0.1~1.0 核心机制公式、护甲/闪避/偏折/转化规则、做装圣经与 T1 物等节点、顶尖博主 Fubgun/Ruetoo/Jungroan/CaptainLance9/Ben_/Goratha/GhazzyTV 构筑流派逻辑、伤害/防御数学模型、做装 vs 直买止损策略）。遇到任何机制判断、构筑思路、流派推荐、版本改动（如冷酷盛宴重做、同质化预兆移除）时，优先调用此工具查阅权威知识！",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "中英文检索关键词，如 '护甲 元素 公式'、'Grim Feast 冷酷盛宴'、'法杖 +5 技能等级'、'Fubgun 锐眼'、'消减预兆 止损'"},
                    "top_k": {"type": "integer", "description": "返回最相关段落数，默认 5"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_wiki_page",
            "description": "阅读《流放之路2》LLM-Wiki 指定完整章节或某一小节。可用 slug：`00_index`（铁律总览）、`01_core_mechanics_poe2`（核心机制）、`02_crafting_bible_poe2`（做装圣经与T1物等）、`03_meta_builds_and_creators`（主流BD与博主思路）、`04_damage_and_defense_math`（伤害防御数学）、`05_economy_and_craft_vs_buy`（经济与止损）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "slug": {"type": "string", "description": "Wiki 页面名或关键词，如 '01_core_mechanics_poe2'、'crafting'、'meta'、'math'"},
                    "section": {"type": "string", "description": "可选，只读取标题包含该关键词的小节，节省上下文"},
                },
                "required": ["slug"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rag_search",
            "description": "【全量三路混合 RAG 引擎】跨全库 14 类 PoE2 权威数据源（15,782+ 语义块 / 314 万字：LLM-Wiki 百科、6 部深度百科、43 套成型 BD、958 技能与等级成长、447 暗金、23 升华、1,348 天赋基石/大点、760 官方机制词典、18,137 词缀 T1-Tn 权重表、通货/29 预兆/11 骨头/27 液化情感、1,764 底材、874 涂油、337 瓦尔附魔、415 poe.ninja 市价）执行 SQLite FTS5 BM25 + Sparse TF-IDF + 256 维 Dense SVD RRF 融合检索！极适合跨多领域联合查证、语义模糊提问、冷门词缀/血统辅助/涂油配方与兜底核验。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "中英文自然语言或关键词查询，如 '低造价硬核站撸白甲开荒'、'法杖 +5 闪电法术 T1 物等权重'、'腐化装备能不能插绑定符文'"},
                    "doc_types": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "wiki", "rag_doc", "meta_build", "skill", "unique",
                                "ascendancy", "passive", "keyword", "mod_group",
                                "crafting", "base_item", "anoint", "vaal_enchant", "market"
                            ],
                        },
                        "description": "可选，限定检索的数据源类型列表；留空则在全量 14 类数据源中跨源多样性检索",
                    },
                    "top_k": {"type": "integer", "description": "返回最相关知识块数量（1-20），默认 8"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_build_stats",
            "description": "【PoB2 v0.25.0+ / PoE2 1.0.0 实时数值计算引擎】按《流放之路 2》1.0.0 真实公式（全 10 职业含决斗者/暗影、护甲 10x、PoB2 精确偏转、暴击 200%、暴击弱点最终暴率 +1%/层上限 10 层、必爆重掷 -50%、完全破甲 +25%、曝露 -30%、死亡凋零 +5%/层 DoT 易伤、法杖/长杖/法器总增法伤前缀、附加攻击时间与双持平均攻速、异界 -60% 抗性惩罚、品质独立总增、CI/MoM/EB/IR/拥抱黑夜(夜卫)/凋零衰解/重做苦痛灵曲基石）精确计算 DPS、异常 DoT、EHP、Max Hit 与抗性。",
            "parameters": {
                "type": "object",
                "properties": {
                    "class_name": {"type": "string", "description": "职业名，如 魔巫 / 女巫 / 游侠 / 战士 / 行者 / 武僧 / 佣兵 / 女猎手 / 德鲁伊 / 决斗者 / 暗影"},
                    "ascendancy_name": {"type": "string", "description": "升华职业名，可选（含 1.0 万兵之主/断罪骁骑/暗影大师/潜伏者）"},
                    "level": {"type": "integer", "description": "角色等级 1-100，默认 90"},
                    "main_node_ids": {"type": "array", "items": {"type": "string"}, "description": "已点主天赋节点 ID 列表（可选）"},
                    "asc_node_ids": {"type": "array", "items": {"type": "string"}, "description": "已点升华节点 ID 列表（可选）"},
                    "anoint_node_id": {"type": "string", "description": "项链涂油大点 ID（可选）"},
                    "selected_skill": {"type": "string", "description": "主输出技能名称（中英文均可），如 电球 / Spark / 闪电箭 / 混沌箭 / 幽寒打 / 剑挥砍 / 毒蛇打击"},
                    "extra_stat_lines": {"type": "array", "items": {"type": "string"}, "description": "额外模拟的装备/天赋词缀中文列表，如 ['所有闪电法术技能等级 +4', '法术伤害总增 23%', '+120 最大生命', '火焰抗性 +45%']"},
                    "combat_config": {"type": "object", "description": "可选 1.0 战斗状态配置：{withered_stacks: 0-10, critical_weakness_stacks: 0-10, armour_fully_broken: bool, exposure: bool, inevitable_crits: bool, low_life: bool}"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_market_prices",
            "description": "查询 poe.ninja PoE2 实时赛季市价（支持神圣石 D / 混沌石 C / 崇高石 E 标价、7日涨跌幅与交易量），覆盖通货、27+预兆、精华、亵渎骨头、灵魂核心、符文、液化情感、裂隙催化剂、门票与血脉辅助。凡涉及做装成本核算、通货汇率、买成品还是自己做、通货性价比对比时必须调用此工具！",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "中英文物品名关键词，如 '消减预兆'、'Whittling'、'破裂宝珠'、'左旋崇高'、'神圣石'、'Ancient Jawbone'"},
                    "category": {"type": "string", "description": "可选分类：通货/预兆/精华/亵渎骨头/灵魂核心/符文/液化情感/裂隙催化剂/门票/未雕刻宝石/血脉辅助"},
                    "limit": {"type": "integer", "description": "返回条数上限，默认 15"},
                },
            },
        },
    },
]


# ---------------------------------------------------------------------------
# 4. OpenAI 兼容 API 调用与 Agent 循环
# ---------------------------------------------------------------------------
import http.client

def _make_resilient_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if hasattr(ssl, "OP_IGNORE_UNEXPECTED_EOF"):
        ctx.options |= ssl.OP_IGNORE_UNEXPECTED_EOF
    return ctx


def _is_real_urlopen() -> bool:
    return getattr(urllib.request.urlopen, "__module__", "") == "urllib.request"


def _is_transient_tls_error(exc: Exception) -> bool:
    if isinstance(
        exc,
        (
            ssl.SSLError,
            ConnectionResetError,
            ConnectionAbortedError,
            BrokenPipeError,
            http.client.RemoteDisconnected,
            http.client.IncompleteRead,
            http.client.BadStatusLine,
        ),
    ):
        return True
    cls_name = type(exc).__name__
    if cls_name in (
        "ReadError",
        "RemoteProtocolError",
        "ConnectError",
        "WriteError",
        "ConnectTimeout",
        "WriteTimeout",
        "PoolTimeout",
        "CloseError",
        "NetworkError",
        "ProtocolError",
    ):
        return True
    if isinstance(exc, urllib.error.URLError):
        r = getattr(exc, "reason", None)
        if isinstance(
            r,
            (
                ssl.SSLError,
                ConnectionResetError,
                ConnectionAbortedError,
                BrokenPipeError,
                http.client.RemoteDisconnected,
                http.client.IncompleteRead,
            ),
        ):
            return True
        low = str(exc).lower()
        if any(k in low for k in ("eof", "ssl", "connection reset", "errno 104", "remote end closed", "broken pipe")):
            return True
    low_msg = str(exc).lower()
    if any(
        k in low_msg
        for k in (
            "errno 104",
            "connection reset",
            "unexpected_eof",
            "eof occurred",
            "remote end closed",
            "peer closed connection",
            "server disconnected",
            "incomplete chunked read",
            "broken pipe",
            "tls 握手被中断",
            "连接被重置",
        )
    ):
        return True
    return False


def _open_with_tls_retry(req: urllib.request.Request, timeout: float, retries: int = 3):
    """带 OpenSSL 容错与指数退避自动重试的 urllib.request.urlopen（完全兼容测试 mock）。"""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            # 注意：若测试中 mock 了 urlopen，不传多余 kwargs 以保持完全兼容；仅在真实调用遇到 SSL/Reset 时自动重试
            if attempt == 0 or not _is_real_urlopen():
                return urllib.request.urlopen(req, timeout=timeout)
            return urllib.request.urlopen(req, timeout=timeout, context=_make_resilient_ssl_context())
        except Exception as e:
            if not _is_transient_tls_error(e):
                raise
            last_exc = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    host = urllib.parse.urlparse(req.full_url).hostname or req.full_url
    raise RuntimeError(
        f"上游模型节点（{host}）连接被重置（自动重试 {retries + 1} 次仍未恢复：{last_exc}）。"
        "常见原因：上游中转站瞬时拥挤或边缘节点波动，请稍等几秒后重试。"
    ) from last_exc


def _httpx_post_json(url: str, headers: dict, payload: dict, timeout: float) -> tuple[int, str]:
    """使用独立 httpx 客户端（禁用异常环境代理、启用全新 TLS 会话）兜底请求上游 OpenAI 兼容接口。"""
    import httpx

    clean_headers = dict(headers)
    clean_headers["User-Agent"] = "OpenAI/Python 1.x"
    with httpx.Client(
        trust_env=False,
        timeout=httpx.Timeout(connect=15.0, read=float(timeout), write=30.0, pool=15.0),
    ) as cli:
        resp = cli.post(url, json=payload, headers=clean_headers)
        return resp.status_code, resp.text


def _is_read_timeout_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if type(exc).__name__ == "ReadTimeout":
        return True
    if isinstance(exc, urllib.error.URLError) and isinstance(getattr(exc, "reason", None), (TimeoutError, socket.timeout)):
        return True
    return "timed out" in str(exc).lower()


def _is_retryable_upstream_error(msg: str, status_code: int | None = None) -> bool:
    if status_code in (429, 500, 502, 503, 504, 520, 522, 524, 529):
        return True
    low = (msg or "").lower()
    return any(k in low for k in (
        "overloaded", "upstream_error", "rate_limit", "rate limit", "too many requests",
        "bad gateway", "service unavailable", "temporarily unavailable", "try again",
        "connection reset", "empty response", "server_error", "internal error",
    ))


def _estimate_api_prompt(messages, tools):
    # 图片以视觉输入预留，避免把 base64 当成数百万文本 token。
    prompt = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, list):
            prompt += sum(8192 if part.get("type") == "image_url" else estimate_tokens(str(part)) for part in content)
        else:
            prompt += estimate_tokens(json.dumps(message, ensure_ascii=False))
    return prompt + (estimate_tokens(json.dumps(tools, ensure_ascii=False)) if tools else 0)


def _budgeted_output(messages, tools, requested):
    collector = CTX_USAGE_COLLECTOR.get() if CTX_USAGE_COLLECTOR else None
    if not hasattr(collector, "limit_output"):
        return requested
    prompt = _estimate_api_prompt(messages, tools)
    return collector.limit_output(prompt * 5 // 4 + 64, requested)


_RESPONSES_API_MODELS: set[tuple[str, str]] = set()
_VALID_REASONING_EFFORTS = {"low", "medium", "high", "xhigh"}


def _is_reasoning_only_model(model: str) -> bool:
    """识别不允许关闭推理（禁止 reasoning_effort='none' / 禁止 temperature）的新一代推理模型。"""
    m = (model or "").strip().lower()
    if not m:
        return False
    if "astra" in m:
        return True
    if re.match(r"^(o1|o3|o4)([-\.]|$)", m):
        return True
    return False


def _default_reasoning_effort(model: str) -> str:
    env_val = (os.environ.get("REASONING_EFFORT") or "").strip().lower()
    if env_val in _VALID_REASONING_EFFORTS:
        return env_val
    return "low"


def _should_use_responses_api(base_url: str, model: str, tools: list | None = None) -> bool:
    """判断是否应直接走 OpenAI /v1/responses 接口（避开老 /v1/chat/completions 推理+工具互斥 400 卡死）。"""
    if not _is_real_urlopen():
        return False
    if (os.environ.get("OPENAI_USE_RESPONSES_API") or "").strip().lower() in ("1", "true", "yes", "on"):
        return True
    key = (base_url.rstrip("/").lower(), (model or "").strip().lower())
    if key in _RESPONSES_API_MODELS:
        return True
    if _is_reasoning_only_model(model):
        return True
    return False


def _is_responses_fallback_error(body: str, status_code: int | None = None) -> bool:
    """识别老接口 /v1/chat/completions 因推理模式与函数工具/温度互斥导致的 400/502 卡死报错。"""
    if status_code not in (400, 422, 502):
        return False
    low = (body or "").lower()
    return any(
        k in low
        for k in (
            "reasoning_effort",
            "reasoning effort",
            "use the responses api",
            "/v1/responses",
            "responses api",
            "does not support reasoning",
            "cannot be used with tools",
            "tools are not supported",
            "temperature is not supported",
            "unsupported parameter: 'temperature'",
            "unsupported parameter: 'max_tokens'",
        )
    )


def _chat_to_responses_payload(
    model: str,
    messages: list,
    tools: list | None = None,
    tool_choice: str = "auto",
    max_tokens: int | None = None,
    temperature: float | None = None,
    stream: bool = False,
) -> dict:
    """将内部标准 Chat Completions 消息/工具结构无损转换为 OpenAI /v1/responses 请求体。"""
    instructions_parts: list[str] = []
    input_items: list[dict] = []

    for m in messages or []:
        role = m.get("role") or "user"
        content = m.get("content")
        if role in ("system", "developer"):
            if isinstance(content, str) and content.strip():
                instructions_parts.append(content.strip())
            elif isinstance(content, list):
                txt = "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("text"))
                if txt.strip():
                    instructions_parts.append(txt.strip())
            continue

        if role == "tool":
            call_id = str(m.get("tool_call_id") or "").strip()
            out_str = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
            if call_id:
                input_items.append({
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": out_str,
                })
            continue

        if role == "assistant":
            if isinstance(content, str) and content.strip():
                input_items.append({"role": "assistant", "content": content})
            for idx_tc, tc in enumerate(m.get("tool_calls") or []):
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name") or "").strip()
                if not fn_name:
                    continue
                args_raw = fn.get("arguments")
                if not isinstance(args_raw, str):
                    args_raw = json.dumps(args_raw or {}, ensure_ascii=False)
                input_items.append({
                    "type": "function_call",
                    "call_id": str(tc.get("id") or f"call_{idx_tc}"),
                    "name": fn_name,
                    "arguments": args_raw or "{}",
                })
            continue

        # user 消息（兼容纯文本与多模态图片 OCR）
        if isinstance(content, list):
            parts = []
            for p in content:
                if not isinstance(p, dict):
                    continue
                ptype = p.get("type")
                if ptype in ("text", "input_text"):
                    parts.append({"type": "input_text", "text": str(p.get("text") or "")})
                elif ptype == "image_url":
                    img = p.get("image_url")
                    img_url = img.get("url") if isinstance(img, dict) else str(img or "")
                    if img_url:
                        parts.append({"type": "input_image", "image_url": img_url})
                elif ptype == "input_image" and p.get("image_url"):
                    parts.append({"type": "input_image", "image_url": str(p["image_url"])})
            input_items.append({"role": "user", "content": parts or [{"type": "input_text", "text": ""}]})
        else:
            input_items.append({"role": "user", "content": str(content or "")})

    payload: dict = {
        "model": model,
        "input": input_items,
        "store": False,
    }
    if instructions_parts:
        payload["instructions"] = "\n\n".join(instructions_parts)
    if stream:
        payload["stream"] = True

    if tools:
        resp_tools = []
        for t in tools:
            if t.get("type") == "function" and isinstance(t.get("function"), dict):
                fn = t["function"]
                resp_tools.append({
                    "type": "function",
                    "name": fn["name"],
                    "description": fn.get("description") or "",
                    "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
                    "strict": False,
                })
            elif t.get("type") == "function" and t.get("name"):
                resp_tools.append({**t, "strict": False})
        if resp_tools:
            payload["tools"] = resp_tools
            payload["tool_choice"] = tool_choice or "auto"

    if _is_reasoning_only_model(model):
        # 推理模型不允许关闭推理（禁止 none），也禁止传 temperature
        payload["reasoning"] = {"effort": _default_reasoning_effort(model)}
        if max_tokens:
            payload["max_output_tokens"] = max(1024, int(max_tokens))
    else:
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens:
            payload["max_output_tokens"] = int(max_tokens)

    return payload


def _normalize_responses_usage(usage_raw: dict | None) -> dict | None:
    """将 /v1/responses 的 usage（input_tokens/output_tokens）兼容映射为全站统一的 prompt_tokens/completion_tokens。"""
    if not isinstance(usage_raw, dict):
        return None
    u = dict(usage_raw)
    if "prompt_tokens" not in u and "input_tokens" in u:
        u["prompt_tokens"] = int(u.get("input_tokens") or 0)
    if "completion_tokens" not in u and "output_tokens" in u:
        u["completion_tokens"] = int(u.get("output_tokens") or 0)
    if "prompt_tokens_details" not in u and isinstance(u.get("input_tokens_details"), dict):
        u["prompt_tokens_details"] = u["input_tokens_details"]
    return u


def _responses_json_to_chat_format(resp_data: dict) -> dict:
    """将 /v1/responses 同步返回体规范化为标准 Chat Completions 格式，全链路零改动复用。"""
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tool_calls: list[dict] = []

    for idx_o, item in enumerate(resp_data.get("output") or []):
        if not isinstance(item, dict):
            continue
        itype = item.get("type")
        if itype == "message":
            for part in item.get("content") or []:
                if isinstance(part, dict) and part.get("type") in ("output_text", "text") and part.get("text"):
                    content_parts.append(str(part["text"]))
        elif itype == "reasoning":
            for s in item.get("summary") or []:
                if isinstance(s, dict) and s.get("text"):
                    reasoning_parts.append(str(s["text"]))
        elif itype == "function_call":
            tool_calls.append({
                "id": str(item.get("call_id") or item.get("id") or f"call_{idx_o}"),
                "type": "function",
                "function": {
                    "name": str(item.get("name") or ""),
                    "arguments": str(item.get("arguments") or "{}"),
                },
            })

    if not content_parts and isinstance(resp_data.get("output_text"), str) and resp_data["output_text"]:
        content_parts.append(resp_data["output_text"])

    msg: dict = {"role": "assistant", "content": "".join(content_parts)}
    if reasoning_parts:
        msg["reasoning_content"] = "".join(reasoning_parts)
    if tool_calls:
        msg["tool_calls"] = tool_calls

    out: dict = {"id": resp_data.get("id", ""), "choices": [{"message": msg}]}
    norm_u = _normalize_responses_usage(resp_data.get("usage"))
    if norm_u is not None:
        out["usage"] = norm_u
    return out


def _call_responses_api(
    base_url: str,
    api_key: str,
    model: str,
    messages: list,
    tools: list | None = None,
    tool_choice: str = "auto",
    max_tokens: int | None = None,
    temperature: float | None = None,
    timeout: float | None = None,
    stage: str = "",
) -> dict:
    """调用 OpenAI /v1/responses 同步接口（原生支持推理模式 + 函数工具并行调用，无 400 互斥卡死）。"""
    url = base_url.rstrip("/") + "/responses"
    rs = load_runtime_settings()
    temp = rs["temperature"] if temperature is None else temperature
    if max_tokens is None:
        max_tokens = rs["max_output_tokens"] or None
    max_tokens = _budgeted_output(messages, tools, max_tokens)
    if timeout is None:
        timeout = rs["request_timeout_sec"]

    payload = _chat_to_responses_payload(
        model=model,
        messages=messages,
        tools=tools,
        tool_choice=tool_choice,
        max_tokens=max_tokens,
        temperature=temp,
        stream=False,
    )

    max_retries = 3
    timeout_retries = 0
    resp_raw = None
    last_err: Exception | None = None
    use_httpx = True
    for attempt in range(max_retries + 1):
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "OpenAI/Python 1.x",
        }
        try:
            if use_httpx:
                st_code, body_txt = _httpx_post_json(url, headers, payload, timeout=timeout)
                if st_code >= 400:
                    if attempt < max_retries and _is_retryable_upstream_error(body_txt, st_code):
                        last_err = RuntimeError(f"Responses API 请求失败 HTTP {st_code}: {body_txt}")
                        use_httpx = not use_httpx
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    raise RuntimeError(f"Responses API 请求失败 HTTP {st_code}: {body_txt}")
                resp_raw = json.loads(body_txt)
            else:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with _open_with_tls_retry(req, timeout=timeout, retries=0) as resp:
                    resp_raw = json.loads(resp.read().decode("utf-8"))
            if isinstance(resp_raw, dict) and resp_raw.get("error"):
                eo = resp_raw["error"]
                err_msg = eo.get("message", str(eo)) if isinstance(eo, dict) else str(eo)
                if attempt < max_retries and _is_retryable_upstream_error(err_msg):
                    use_httpx = not use_httpx
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"上游模型服务返回错误（Responses）：{err_msg}")
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if attempt < max_retries and _is_retryable_upstream_error(body, e.code):
                last_err = RuntimeError(f"Responses API 请求失败 HTTP {e.code}: {body}")
                use_httpx = not use_httpx
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f"Responses API 请求失败 HTTP {e.code}: {body}") from e
        except Exception as e:
            if _is_read_timeout_error(e):
                if timeout_retries < 1 and attempt < max_retries:
                    timeout_retries += 1
                    last_err = e
                    use_httpx = not use_httpx
                    time.sleep(1.5)
                    continue
                raise RuntimeError(
                    f"Responses 请求超时（{int(timeout)}s 内模型未返回）：请稍后重试或改用单智能体模式"
                ) from e
            if attempt < max_retries and (_is_transient_tls_error(e) or _is_retryable_upstream_error(str(e))):
                last_err = e
                use_httpx = not use_httpx
                time.sleep(1.5 * (attempt + 1))
                continue
            raise

    if resp_raw is None:
        raise last_err or RuntimeError("上游模型未返回有效响应（Responses）")

    chat_data = _responses_json_to_chat_format(resp_raw)
    _record_usage_to_context(model, messages, tools, chat_data, stage=stage)
    return chat_data


def _call_responses_api_stream(
    base_url: str,
    api_key: str,
    model: str,
    messages: list,
    tools: list | None = None,
    tool_choice: str = "auto",
    max_tokens: int | None = None,
    temperature: float | None = None,
    timeout: float | None = None,
    stage: str = "",
    on_delta=None,
    is_cancelled=None,
    on_progress=None,
    max_stream_chars: int | None = None,
) -> dict:
    """调用 OpenAI /v1/responses SSE 流式接口（支持增量吐字 + 流式 function_call 组装 + 精确 usage）。"""
    url = base_url.rstrip("/") + "/responses"
    rs = load_runtime_settings()
    temp = rs["temperature"] if temperature is None else temperature
    if max_tokens is None:
        max_tokens = rs["max_output_tokens"] or None
    max_tokens = _budgeted_output(messages, tools, max_tokens)
    if timeout is None:
        timeout = rs["request_timeout_sec"]

    payload = _chat_to_responses_payload(
        model=model,
        messages=messages,
        tools=tools,
        tool_choice=tool_choice,
        max_tokens=max_tokens,
        temperature=temp,
        stream=True,
    )

    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    fc_by_idx: dict[int, dict] = {}
    fc_id_to_idx: dict[str, int] = {}
    usage_obj: dict | None = None
    stream_error_msg: str = ""
    completed_resp: dict | None = None

    def _reset_buffers() -> None:
        nonlocal usage_obj, stream_error_msg, completed_resp
        content_parts.clear()
        reasoning_parts.clear()
        fc_by_idx.clear()
        fc_id_to_idx.clear()
        usage_obj = None
        stream_error_msg = ""
        completed_resp = None

    def _process_sse_line(line: str) -> bool:
        nonlocal usage_obj, stream_error_msg, completed_resp
        if not line or line.startswith(":") or line.startswith("event:"):
            return True
        if not line.startswith("data:"):
            if line.startswith("{"):
                try:
                    ej = json.loads(line)
                    if isinstance(ej, dict) and ej.get("error"):
                        eo = ej["error"]
                        stream_error_msg = eo.get("message", str(eo)) if isinstance(eo, dict) else str(eo)
                        return False
                except ValueError:
                    pass
            return True
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            return False
        try:
            ev = json.loads(data_str)
        except ValueError:
            return True
        if not isinstance(ev, dict):
            return True
        et = ev.get("type") or ""

        if et in ("error", "response.failed"):
            eo = ev.get("error") or (ev.get("response") or {}).get("error") or ev
            stream_error_msg = eo.get("message", str(eo)) if isinstance(eo, dict) else str(eo)
            return False

        if et == "response.output_text.delta":
            piece = str(ev.get("delta") or "")
            if piece:
                content_parts.append(piece)
                if on_delta:
                    on_delta(piece)
                if max_stream_chars and max_stream_chars > 0:
                    total_len = sum(len(x) for x in content_parts)
                    if total_len >= max_stream_chars and ("\n" in piece or total_len >= max_stream_chars + 250):
                        return False
        elif et in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta"):
            piece = str(ev.get("delta") or "")
            if piece:
                reasoning_parts.append(piece)
        elif et == "response.output_item.added":
            item = ev.get("item") or {}
            if item.get("type") == "function_call":
                idx = int(ev.get("output_index", len(fc_by_idx)))
                slot = fc_by_idx.setdefault(
                    idx,
                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if item.get("call_id"):
                    slot["id"] = str(item["call_id"])
                elif item.get("id") and not slot["id"]:
                    slot["id"] = str(item["id"])
                if item.get("name"):
                    slot["function"]["name"] = str(item["name"])
                if item.get("arguments"):
                    slot["function"]["arguments"] = str(item["arguments"])
                if item.get("id"):
                    fc_id_to_idx[str(item["id"])] = idx
        elif et == "response.function_call_arguments.delta":
            idx = ev.get("output_index")
            if idx is None and ev.get("item_id"):
                idx = fc_id_to_idx.get(str(ev["item_id"]), 0)
            idx = int(idx or 0)
            slot = fc_by_idx.setdefault(
                idx,
                {"id": str(ev.get("item_id") or f"call_{idx}"), "type": "function", "function": {"name": "", "arguments": ""}},
            )
            slot["function"]["arguments"] += str(ev.get("delta") or "")
        elif et == "response.function_call_arguments.done":
            idx = ev.get("output_index")
            if idx is None and ev.get("item_id"):
                idx = fc_id_to_idx.get(str(ev["item_id"]), 0)
            idx = int(idx or 0)
            slot = fc_by_idx.setdefault(
                idx,
                {"id": str(ev.get("item_id") or f"call_{idx}"), "type": "function", "function": {"name": "", "arguments": ""}},
            )
            if ev.get("arguments") is not None:
                slot["function"]["arguments"] = str(ev["arguments"])
            if ev.get("name"):
                slot["function"]["name"] = str(ev["name"])
        elif et == "response.output_item.done":
            item = ev.get("item") or {}
            if item.get("type") == "function_call":
                idx = int(ev.get("output_index", fc_id_to_idx.get(str(item.get("id") or ""), len(fc_by_idx))))
                slot = fc_by_idx.setdefault(
                    idx,
                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if item.get("call_id"):
                    slot["id"] = str(item["call_id"])
                elif item.get("id") and not slot["id"]:
                    slot["id"] = str(item["id"])
                if item.get("name"):
                    slot["function"]["name"] = str(item["name"])
                if item.get("arguments") is not None:
                    slot["function"]["arguments"] = str(item["arguments"])
        elif et in ("response.completed", "response.incomplete"):
            resp_obj = ev.get("response") or {}
            completed_resp = resp_obj
            norm_u = _normalize_responses_usage(resp_obj.get("usage"))
            if norm_u is not None:
                usage_obj = norm_u
            return False
        return True

    def _consume_httpx() -> None:
        import httpx

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Accept": "text/event-stream",
            "User-Agent": "OpenAI/Python 1.x",
        }
        with httpx.Client(
            trust_env=False,
            timeout=httpx.Timeout(connect=15.0, read=float(timeout), write=30.0, pool=15.0),
        ) as cli:
            with cli.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code >= 400:
                    body = resp.read().decode("utf-8", errors="replace")
                    raise urllib.error.HTTPError(url, resp.status_code, body, hdrs=None, fp=None)
                for line in resp.iter_lines():
                    if is_cancelled and is_cancelled():
                        break
                    if not _process_sse_line((line or "").strip()):
                        break

    def _consume_urllib() -> None:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "Accept": "text/event-stream",
                "User-Agent": "OpenAI/Python 1.x",
            },
            method="POST",
        )
        with _open_with_tls_retry(req, timeout=timeout, retries=0) as resp:
            for raw_line in resp:
                if is_cancelled and is_cancelled():
                    break
                if not _process_sse_line(raw_line.decode("utf-8", errors="replace").strip()):
                    break

    max_retries = 2
    timeout_retries = 0
    use_httpx = True
    fallback_sync_resp: dict | None = None
    try:
        for attempt in range(max_retries + 1):
            if is_cancelled and is_cancelled():
                break
            _reset_buffers()
            try:
                if use_httpx:
                    _consume_httpx()
                else:
                    _consume_urllib()
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace") if getattr(e, "fp", None) else str(getattr(e, "msg", e))
                if attempt < max_retries and _is_retryable_upstream_error(body, e.code):
                    if on_progress:
                        on_progress(f"上游节点繁忙（HTTP {e.code}），正在自动切换通道重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"Responses API 流式请求失败 HTTP {e.code}: {body}") from e
            except Exception as e:
                has_partial = bool(content_parts or reasoning_parts or fc_by_idx)
                if _is_read_timeout_error(e):
                    if has_partial:
                        break
                    if timeout_retries < 1 and attempt < max_retries:
                        timeout_retries += 1
                        if on_progress:
                            on_progress(f"上游响应较慢（>{int(timeout)}s），正在重试连接…")
                        use_httpx = not use_httpx
                        time.sleep(1.5)
                        continue
                    raise RuntimeError(f"Responses 流式请求超时（{int(timeout)}s 无新数据返回）") from e
                if not has_partial and attempt < max_retries and (_is_transient_tls_error(e) or _is_retryable_upstream_error(str(e))):
                    if on_progress:
                        on_progress(f"上游连接短暂波动，正在自动重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx
                    time.sleep(1.5 * (attempt + 1))
                    continue
                if not has_partial and (_is_transient_tls_error(e) or _is_retryable_upstream_error(str(e))):
                    if on_progress:
                        on_progress("流式通道短暂波动，正在自动切换非流式 Responses 稳定通道…")
                    time.sleep(1.5)
                    fallback_sync_resp = _call_responses_api(
                        base_url, api_key, model, messages,
                        tools=tools, tool_choice=tool_choice,
                        max_tokens=max_tokens, temperature=temperature,
                        timeout=min(float(timeout), 120.0), stage=f"{stage}:responses_sync_fallback",
                    )
                    break
                if has_partial and _is_transient_tls_error(e):
                    break
                raise

            if is_cancelled and is_cancelled():
                break

            has_output = bool(content_parts or reasoning_parts or fc_by_idx)
            if not has_output and completed_resp is not None:
                # 兜底：部分上游只在 response.completed 汇总 output 而不发 delta
                converted = _responses_json_to_chat_format(completed_resp)
                cmsg = converted["choices"][0]["message"]
                if cmsg.get("content"):
                    content_parts.append(cmsg["content"])
                    if on_delta:
                        on_delta(cmsg["content"])
                if cmsg.get("reasoning_content"):
                    reasoning_parts.append(cmsg["reasoning_content"])
                if cmsg.get("tool_calls"):
                    for idx_f, tc in enumerate(cmsg["tool_calls"]):
                        fc_by_idx[idx_f] = tc
                has_output = bool(content_parts or reasoning_parts or fc_by_idx)

            if stream_error_msg:
                if not has_output and attempt < max_retries and _is_retryable_upstream_error(stream_error_msg):
                    if on_progress:
                        on_progress(f"上游节点暂时拥挤，正在自动重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx
                    time.sleep(1.8 * (attempt + 1))
                    continue
                if not has_output:
                    raise RuntimeError(f"上游模型服务返回错误（Responses 流式）：{stream_error_msg}")
                break

            if not has_output:
                if attempt < max_retries:
                    if on_progress:
                        on_progress(f"上游返回空流，正在自动重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError("上游模型流式返回空内容（已自动重试多次），请稍后重试")
            break
    except (TimeoutError, socket.timeout) as e:
        raise RuntimeError(f"Responses 流式请求超时（{timeout}s）") from e

    if fallback_sync_resp is not None:
        sync_content = ((fallback_sync_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        if on_delta and sync_content:
            on_delta(sync_content)
        return fallback_sync_resp

    msg: dict = {"role": "assistant", "content": "".join(content_parts)}
    if reasoning_parts:
        msg["reasoning_content"] = "".join(reasoning_parts)
    if fc_by_idx:
        msg["tool_calls"] = [fc_by_idx[i] for i in sorted(fc_by_idx.keys())]
    resp_data: dict = {"choices": [{"message": msg}]}
    if usage_obj is not None:
        resp_data["usage"] = usage_obj
    _record_usage_to_context(model, messages, tools, resp_data, stage=stage)
    return resp_data


def call_chat_api(
    base_url: str,
    api_key: str,
    model: str,
    messages: list,
    tools: list | None = None,
    tool_choice: str = "auto",
    max_tokens: int | None = None,
    temperature: float | None = None,
    timeout: float | None = None,
    stage: str = "",
) -> dict:
    if _should_use_responses_api(base_url, model, tools):
        try:
            return _call_responses_api(
                base_url, api_key, model, messages,
                tools=tools, tool_choice=tool_choice,
                max_tokens=max_tokens, temperature=temperature,
                timeout=timeout, stage=stage,
            )
        except Exception as exc:
            # 若某些非 OpenAI 兼容站未实现 /v1/responses（404/405），自动退回 /chat/completions
            if not any(code in str(exc) for code in ("HTTP 404", "HTTP 405")):
                raise
    url = base_url.rstrip("/") + "/chat/completions"
    rs = load_runtime_settings()
    temp = rs["temperature"] if temperature is None else temperature
    if max_tokens is None:
        max_tokens = rs["max_output_tokens"] or None
    max_tokens = _budgeted_output(messages, tools, max_tokens)
    if timeout is None:
        timeout = rs["request_timeout_sec"]
    payload: dict = {
        "model": model,
        "messages": messages,
    }
    if not _is_reasoning_only_model(model):
        payload["temperature"] = temp
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = tool_choice
    if max_tokens:
        if _is_reasoning_only_model(model):
            payload["max_completion_tokens"] = max_tokens
        else:
            payload["max_tokens"] = max_tokens

    max_retries = 4
    resp_data = None
    last_err: Exception | None = None
    use_httpx = _is_real_urlopen()
    for attempt in range(max_retries + 1):
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "OpenAI/Python 1.x" if use_httpx else "PoE2Foundry/3.2",
        }
        try:
            if use_httpx and _is_real_urlopen():
                st_code, body_txt = _httpx_post_json(url, headers, payload, timeout=timeout)
                if st_code >= 400:
                    if _is_responses_fallback_error(body_txt, st_code):
                        _RESPONSES_API_MODELS.add((base_url.rstrip("/").lower(), (model or "").strip().lower()))
                        return _call_responses_api(
                            base_url, api_key, model, messages,
                            tools=tools, tool_choice=tool_choice,
                            max_tokens=max_tokens, temperature=temperature,
                            timeout=timeout, stage=f"{stage}:responses_auto",
                        )
                    if attempt < max_retries and _is_retryable_upstream_error(body_txt, st_code):
                        last_err = RuntimeError(f"API 请求失败 HTTP {st_code}: {body_txt}")
                        use_httpx = not use_httpx
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    raise RuntimeError(f"API 请求失败 HTTP {st_code}: {body_txt}")
                resp_data = json.loads(body_txt)
            else:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with _open_with_tls_retry(req, timeout=timeout, retries=2) as resp:
                    resp_data = json.loads(resp.read().decode("utf-8"))
            if isinstance(resp_data, dict) and resp_data.get("error"):
                err_obj = resp_data["error"]
                err_msg = err_obj.get("message", str(err_obj)) if isinstance(err_obj, dict) else str(err_obj)
                if _is_real_urlopen() and _is_responses_fallback_error(err_msg, 400):
                    _RESPONSES_API_MODELS.add((base_url.rstrip("/").lower(), (model or "").strip().lower()))
                    return _call_responses_api(
                        base_url, api_key, model, messages,
                        tools=tools, tool_choice=tool_choice,
                        max_tokens=max_tokens, temperature=temperature,
                        timeout=timeout, stage=f"{stage}:responses_auto",
                    )
                if attempt < max_retries and _is_retryable_upstream_error(err_msg):
                    use_httpx = (not use_httpx) if _is_real_urlopen() else False
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"上游模型服务返回错误：{err_msg}")
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if _is_real_urlopen() and _is_responses_fallback_error(body, e.code):
                _RESPONSES_API_MODELS.add((base_url.rstrip("/").lower(), (model or "").strip().lower()))
                return _call_responses_api(
                    base_url, api_key, model, messages,
                    tools=tools, tool_choice=tool_choice,
                    max_tokens=max_tokens, temperature=temperature,
                    timeout=timeout, stage=f"{stage}:responses_auto",
                )
            if attempt < max_retries and _is_retryable_upstream_error(body, e.code):
                last_err = RuntimeError(f"API 请求失败 HTTP {e.code}: {body}")
                use_httpx = (not use_httpx) if _is_real_urlopen() else False
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f"API 请求失败 HTTP {e.code}: {body}") from e
        except (TimeoutError, socket.timeout) as e:
            if attempt < max_retries and _is_real_urlopen():
                last_err = e
                use_httpx = not use_httpx
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(
                f"请求超时（{timeout}s 内模型没有返回）：推理模型 + 长上下文常见，"
                "可在 设置中心 调大 request_timeout_sec"
            ) from e
        except Exception as e:
            if isinstance(e, urllib.error.URLError) and isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)):
                if attempt < max_retries and _is_real_urlopen():
                    last_err = e
                    use_httpx = not use_httpx
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"请求超时（{timeout}s 内模型没有返回）：推理模型 + 长上下文常见，"
                    "可在 设置中心 调大 request_timeout_sec"
                ) from e
            if attempt < max_retries and (_is_transient_tls_error(e) or _is_retryable_upstream_error(str(e))):
                last_err = e
                use_httpx = (not use_httpx) if _is_real_urlopen() else False
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    if resp_data is None:
        raise last_err or RuntimeError("上游模型未返回有效响应")

    _record_usage_to_context(model, messages, tools, resp_data, stage=stage)
    return resp_data


def _record_usage_to_context(model: str, messages: list, tools: list | None, resp_data: dict, stage: str = "") -> None:
    if CTX_USAGE_COLLECTOR is None:
        return
    collector = CTX_USAGE_COLLECTOR.get()
    if collector is None:
        return
    extracted = extract_usage_from_response(resp_data) if extract_usage_from_response else None
    if extracted is not None:
        p_tok, c_tok, o_tok = extracted
        from server.request_context import cache_writes
        collector.add(model=model, prompt_tokens=p_tok, cached_tokens=c_tok, completion_tokens=o_tok,
                      estimated=False, stage=stage, **cache_writes(resp_data['usage']))
    else:
        msg_out = ((resp_data.get("choices") or [{}])[0].get("message") or {})
        out_text = (msg_out.get("content") or "") + (msg_out.get("reasoning_content") or "")
        if msg_out.get("tool_calls"):
            out_text += json.dumps(msg_out["tool_calls"], ensure_ascii=False)
        p_est = _estimate_api_prompt(messages, tools)
        o_est = max(1, estimate_tokens(out_text))
        collector.add(model=model, prompt_tokens=p_est, cached_tokens=0, completion_tokens=o_est, estimated=True, stage=stage)


def call_chat_api_stream(
    base_url: str,
    api_key: str,
    model: str,
    messages: list,
    tools: list | None = None,
    tool_choice: str = "auto",
    max_tokens: int | None = None,
    temperature: float | None = None,
    timeout: float | None = None,
    stage: str = "",
    on_delta=None,
    is_cancelled=None,
    on_progress=None,
    max_stream_chars: int | None = None,
) -> dict:
    """支持 OpenAI SSE 流式输出（自动支持 /v1/responses 与 /v1/chat/completions 双协议，含流式 tool_calls 组装、实时 on_delta 与精确 usage）。"""
    if _should_use_responses_api(base_url, model, tools):
        try:
            return _call_responses_api_stream(
                base_url, api_key, model, messages,
                tools=tools, tool_choice=tool_choice,
                max_tokens=max_tokens, temperature=temperature,
                timeout=timeout, stage=stage,
                on_delta=on_delta, is_cancelled=is_cancelled, on_progress=on_progress,
                max_stream_chars=max_stream_chars,
            )
        except Exception as exc:
            if not any(code in str(exc) for code in ("HTTP 404", "HTTP 405")):
                raise
    url = base_url.rstrip("/") + "/chat/completions"
    rs = load_runtime_settings()
    temp = rs["temperature"] if temperature is None else temperature
    if max_tokens is None:
        max_tokens = rs["max_output_tokens"] or None
    max_tokens = _budgeted_output(messages, tools, max_tokens)
    if timeout is None:
        timeout = rs["request_timeout_sec"]

    def _build_payload(with_usage_opt: bool) -> dict:
        payload: dict = {
            "model": model,
            "messages": messages,
            "stream": True,
        }
        if not _is_reasoning_only_model(model):
            payload["temperature"] = temp
        if with_usage_opt:
            payload["stream_options"] = {"include_usage": True}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        if max_tokens:
            if _is_reasoning_only_model(model):
                payload["max_completion_tokens"] = max_tokens
            else:
                payload["max_tokens"] = max_tokens
        return payload

    def _build_req(with_usage_opt: bool) -> urllib.request.Request:
        return urllib.request.Request(
            url,
            data=json.dumps(_build_payload(with_usage_opt), ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "Accept": "text/event-stream",
                "User-Agent": "PoE2Foundry/2.0",
            },
            method="POST",
        )

    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tool_calls_by_idx: dict[int, dict] = {}
    usage_obj: dict | None = None
    stream_error_msg: str = ""

    def _reset_buffers() -> None:
        nonlocal usage_obj, stream_error_msg
        content_parts.clear()
        reasoning_parts.clear()
        tool_calls_by_idx.clear()
        usage_obj = None
        stream_error_msg = ""

    def _process_sse_line(line: str) -> bool:
        """处理单行 SSE 文本；返回 False 表示流结束或遇到错误中止。"""
        nonlocal usage_obj, stream_error_msg
        if not line or line.startswith(":"):
            return True
        if not line.startswith("data:"):
            if line.startswith("{"):
                try:
                    err_j = json.loads(line)
                    if isinstance(err_j, dict) and err_j.get("error"):
                        eo = err_j["error"]
                        stream_error_msg = eo.get("message", str(eo)) if isinstance(eo, dict) else str(eo)
                        return False
                except ValueError:
                    pass
            return True
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            return False
        try:
            chunk = json.loads(data_str)
        except ValueError:
            return True
        if isinstance(chunk, dict) and chunk.get("error"):
            eo = chunk["error"]
            stream_error_msg = eo.get("message", str(eo)) if isinstance(eo, dict) else str(eo)
            return False
        if isinstance(chunk.get("usage"), dict):
            usage_obj = chunk["usage"]
        choices = chunk.get("choices") or []
        if not choices:
            return True
        delta = choices[0].get("delta") or {}
        if delta.get("content"):
            piece = str(delta["content"])
            content_parts.append(piece)
            if on_delta:
                on_delta(piece)
        if delta.get("reasoning_content"):
            reasoning_parts.append(str(delta["reasoning_content"]))
        if delta.get("tool_calls"):
            for tc_delta in delta["tool_calls"]:
                idx = int(tc_delta.get("index", 0))
                slot = tool_calls_by_idx.setdefault(
                    idx,
                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if tc_delta.get("id"):
                    slot["id"] = tc_delta["id"]
                if tc_delta.get("type"):
                    slot["type"] = tc_delta["type"]
                fn_d = tc_delta.get("function") or {}
                if fn_d.get("name"):
                    slot["function"]["name"] += fn_d["name"]
                if fn_d.get("arguments"):
                    slot["function"]["arguments"] += fn_d["arguments"]
        return True

    def _consume(req_obj: urllib.request.Request) -> None:
        with _open_with_tls_retry(req_obj, timeout=timeout, retries=2) as resp:
            for raw_line in resp:
                if is_cancelled and is_cancelled():
                    break
                if not _process_sse_line(raw_line.decode("utf-8", errors="replace").strip()):
                    break

    def _consume_httpx(with_usage_opt: bool) -> None:
        nonlocal stream_error_msg
        import httpx

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Accept": "text/event-stream",
            "User-Agent": "OpenAI/Python 1.x",
        }
        with httpx.Client(
            trust_env=False,
            timeout=httpx.Timeout(connect=15.0, read=float(timeout), write=30.0, pool=15.0),
        ) as cli:
            with cli.stream("POST", url, json=_build_payload(with_usage_opt), headers=headers) as resp:
                if resp.status_code >= 400:
                    body = resp.read().decode("utf-8", errors="replace")
                    raise urllib.error.HTTPError(url, resp.status_code, body, hdrs=None, fp=None)
                for line in resp.iter_lines():
                    if is_cancelled and is_cancelled():
                        break
                    if not _process_sse_line((line or "").strip()):
                        break

    max_retries = 3
    use_usage_opt = True
    use_httpx = _is_real_urlopen()
    fallback_sync_resp: dict | None = None
    try:
        for attempt in range(max_retries + 1):
            if is_cancelled and is_cancelled():
                break
            _reset_buffers()
            try:
                if use_httpx and _is_real_urlopen():
                    _consume_httpx(with_usage_opt=use_usage_opt)
                else:
                    _consume(_build_req(with_usage_opt=use_usage_opt))
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace") if getattr(e, "fp", None) else str(getattr(e, "msg", e))
                if _is_real_urlopen() and _is_responses_fallback_error(body, e.code):
                    _RESPONSES_API_MODELS.add((base_url.rstrip("/").lower(), (model or "").strip().lower()))
                    if on_progress:
                        on_progress("检测到推理模型需走新版 Responses 接口，正在自动无缝切换…")
                    return _call_responses_api_stream(
                        base_url, api_key, model, messages,
                        tools=tools, tool_choice=tool_choice,
                        max_tokens=max_tokens, temperature=temperature,
                        timeout=timeout, stage=f"{stage}:responses_auto",
                        on_delta=on_delta, is_cancelled=is_cancelled, on_progress=on_progress,
                    )
                if e.code == 400 and "stream_options" in body and use_usage_opt:
                    use_usage_opt = False
                    continue
                if attempt < max_retries and _is_retryable_upstream_error(body, e.code):
                    if on_progress:
                        on_progress(f"上游节点繁忙（HTTP {e.code}），正在自动切换通道重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx if _is_real_urlopen() else False
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"API 流式请求失败 HTTP {e.code}: {body}") from e
            except Exception as e:
                has_partial = bool(content_parts or reasoning_parts or tool_calls_by_idx)
                if not has_partial and attempt < max_retries and (_is_transient_tls_error(e) or _is_retryable_upstream_error(str(e))):
                    if on_progress:
                        on_progress(f"上游连接短暂波动，正在自动切换稳定通道重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx if _is_real_urlopen() else False
                    time.sleep(1.5 * (attempt + 1))
                    continue
                if not has_partial and (_is_transient_tls_error(e) or _is_retryable_upstream_error(str(e))):
                    if on_progress:
                        on_progress("流式通道短暂波动，正在自动切换非流式稳定通道完成本次请求…")
                    time.sleep(1.8)
                    fallback_sync_resp = call_chat_api(
                        base_url, api_key, model, messages,
                        tools=tools, tool_choice=tool_choice,
                        max_tokens=max_tokens, temperature=temperature,
                        timeout=timeout, stage=f"{stage}:tls_sync_fallback",
                    )
                    break
                if has_partial and _is_transient_tls_error(e):
                    break
                raise

            if is_cancelled and is_cancelled():
                break

            has_output = bool(content_parts or reasoning_parts or tool_calls_by_idx)
            if stream_error_msg:
                if not has_output and attempt < max_retries and _is_retryable_upstream_error(stream_error_msg):
                    if on_progress:
                        on_progress(f"上游节点暂时拥挤，正在自动重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx if _is_real_urlopen() else False
                    time.sleep(1.8 * (attempt + 1))
                    continue
                if not has_output and _is_retryable_upstream_error(stream_error_msg):
                    if on_progress:
                        on_progress("流式通道拥挤，正在自动切换稳定通道重试…")
                    time.sleep(2.0)
                    fallback_sync_resp = call_chat_api(
                        base_url, api_key, model, messages,
                        tools=tools, tool_choice=tool_choice,
                        max_tokens=max_tokens, temperature=temperature,
                        timeout=timeout, stage=f"{stage}:sync_fallback",
                    )
                    break
                if not has_output:
                    raise RuntimeError(f"上游模型服务繁忙或报错（已自动重试 {attempt + 1} 次）：{stream_error_msg}")
                break

            if not has_output:
                if attempt < max_retries:
                    if on_progress:
                        on_progress(f"上游返回空流，正在自动重试 ({attempt + 2}/{max_retries + 1})…")
                    use_httpx = not use_httpx if _is_real_urlopen() else False
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError("上游模型流式返回空内容（已自动重试多次），请稍后重试")
            break
    except (TimeoutError, socket.timeout) as e:
        raise RuntimeError(f"流式请求超时（{timeout}s）") from e

    if fallback_sync_resp is not None:
        sync_content = ((fallback_sync_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        if on_delta and sync_content:
            on_delta(sync_content)
        return fallback_sync_resp

    msg: dict = {"role": "assistant", "content": "".join(content_parts)}
    if reasoning_parts:
        msg["reasoning_content"] = "".join(reasoning_parts)
    if tool_calls_by_idx:
        msg["tool_calls"] = [tool_calls_by_idx[i] for i in sorted(tool_calls_by_idx.keys())]
    resp_data: dict = {"choices": [{"message": msg}]}
    if usage_obj is not None:
        resp_data["usage"] = usage_obj
    _record_usage_to_context(model, messages, tools, resp_data, stage=stage)
    return resp_data


def build_system_prompt(concise: bool = True) -> str:
    doc = DOC_PATH.read_text(encoding="utf-8") if DOC_PATH.exists() else ""
    custom_logic = get_custom_logic()
    logic_block = (
        "\n\n## 用户自定义底层知识与思考引导（请严格按此思路拆解问题和调用工具）\n"
        f"{custom_logic}\n"
        if custom_logic
        else ""
    )
    tree_block = format_tree_context_prompt_block()
    style_rule = (
        "5. **极致精简风格（默认开启）**：直接给结论与紧凑清单（核心装备/技能名 + 1句关键数值或机制即可）。"
        "最右侧图鉴会自动展示完整装备卡片、技能 1—40 级表和天赋星图，**不要抄写整张装备卡片或写客套过渡语**，总字数尽量精炼。\n"
        if concise
        else "5. **详细模式**：给出完整分析、关键数值对比与配装建议。\n"
    )
    # 读取紧凑 PoE2 LLM-Wiki 目录 + poe.ninja 实时基准汇率，让 Agent 天生懂 PoE2 底层逻辑与当下经济
    wiki_toc_block = ""
    try:
        from server.wiki_engine import get_wiki_toc_compact
        toc = get_wiki_toc_compact()
        if toc:
            wiki_toc_block = f"\n\n## 本地权威 PoE2 LLM-Wiki 知识库目录（可随时调 `search_wiki` / `read_wiki_page` 深读）\n{toc}\n"
    except Exception:
        pass

    market_rate_line = ""
    try:
        from server.poe_ninja import load_poe_ninja_cache
        snap = load_poe_ninja_cache(auto_refresh=False)
        rt = snap.get("rates") or {}
        if rt.get("divine_to_exalted"):
            market_rate_line = (
                f"\n- **实时经济基准（poe.ninja · {snap.get('league', 'Standard')}）**："
                f"1 神圣石(D) ≈ {rt.get('divine_to_exalted')} 崇高石(E) ≈ {rt.get('divine_to_chaos')} 混沌石(C)"
                "（查具体预兆/骨头/精华/符文价格请调 `get_market_prices`）\n"
            )
    except Exception:
        pass

    poe2_iron_laws = (
        "\n【PoE2 全版本真实玩法、机制与官方术语红线（0.5.x–1.0.0 核验，严禁犯过时/低级错误）】\n"
        "1. **官方标准中文术语（严禁机翻山寨词）**：`Orb of Alchemy`=**点金石**（❌绝不叫炼金石）；`Transmutation`=**蜕变石**；`Augmentation`=**增幅石**；`Regal`=**富豪石**；`Exalted`=**崇高石**；`Chaos`=**混沌石**；`Annulment`=**剥离石**；`Fracturing Orb`=**破裂宝珠**；`Divine`=**神圣石**；`Vaal Orb`=**瓦尔宝珠**；`Chance`=**机会石**；`Omen of Whittling`=**消减预兆**；预兆方向：**左旋(Sinistral)=前缀，右旋(Dextral)=后缀**。\n"
        "2. **1.0.0 前后缀绝对准确（严防 0.5 旧规则混用！）**：**1.0.0 重大改版**：法杖（全法术最高 +3 / 单系最高 +4）、长杖（全法术最高 +4 / 单系最高 +5）与法器（全法术 +1）的 `+技能等级` 已全部由后缀**改为前缀**，且其法术伤害前缀已改为**总增 (`MORE`) 法术伤害**！项链（+3）、弓/弩/近战武器/头盔/手套/箭袋等的 `+X 技能等级` 仍以本地 1.0 词缀库实查结果为准（多数为后缀）；纯固定命中值是前缀；生命/魔力/ES/护甲/闪避/移速/精魂/物伤/附加点伤/额外元素伤是前缀；施法/攻速/暴击/抗性/属性/魔力再生/偷取/吸纳是后缀。\n"
        "3. **真实做装铁律（0.3–1.0）**：① 次级/普通/强效精华**仅可用于魔法蓝装→稀有黄装**（不可拍白装！）；② **0.5.0 单工艺词缀硬上限**：精华与 **13 种合金（Alloys）**共享 1 个工艺词缀槽，渎灵词缀独立 1 槽；③ **同质化预兆 0.4.0 移除**、**重组器 0.5.0 禁用**；④ 亵渎骨头门槛：啃噬 ≤64 / 遗存无下限(0) / 远古 ≥40（非65!）/ 异变锁骨专属异界池；⑤ 高阶蜕变/增幅下限 44（完美 70），高阶富豪/崇高/混沌 35（完美 50）；⑥ **1.0.0 破裂宝珠需 ≥4 条可破裂非渎灵词缀**（渎灵词不可破裂），裂隙精华直接赋予破裂版 `+20% 品质上限`，奥杜尔遗产符文改插槽绑定禁武圣文身；⑦ 高物等白底做毕业装严禁无脑点金。\n"
        "4. **防御与战斗真公式（PoE2 1.0.0 & PoB2 v0.25.0+ 核验！）**：① 护甲减伤 `AR / (AR + 10 * DMG)`（上限 90%，支持负护甲破甲），`护甲作用于元素伤害` 在抗性**之前**结算；② **`Acrobatics`（杂技）已在 0.3.0 移除**，基础闪避原生可闪所有非红光击中（上限 95%）；**偏转（Deflection）**在闪避后判定，减伤 40%，硬上限 95%；③ **格挡上限 0.3.0 起默认 50%**（非 75%！）；④ **混沌击中不绕过 ES 而是对 ES 造成 2 倍伤害**，仅中毒与流血绕过 ES；⑤ **符文结界（Runic Ward）**为 1 血锁死护盾（5%/s 再生，怪物带结界不可终结），1.0 新增暗影基石 **拥抱黑夜**（无精魂，夜卫 = 100 + 10×等级）；⑥ 1.0 **护符栏位上限翻倍至 6 个**（原 3 个），新增**第 3 套武器组**，**腐化之血**重做为受击额外失血减益。\n"
        "5. **1.0.0 伤害、异常、暴击与技能底层剧变**：① 伤害转化严格 2 步「记忆丧失」无二次吃满；② **死亡凋零（Withered）1.0 重做**：每层改为 **持续伤害 (DoT) 易伤 +5%**（上限 10 层 +50%，不再加成混沌直伤，除非点新基石 **凋零衰解** 转混沌击中但禁 DoT！）；③ **暴击弱点 1.0 重做**：改为 **最终暴击率 +1%/层**（不吃%暴率放大，8s，上限 10 层），**必爆重掷惩罚改为 -50% 暴伤**；④ **完全粉碎护甲 / 护甲撕裂** 1.0 物理易伤 **+25%**（15s）；**曝露**默认 **-30%**（原 -20%）；**流血 30%/s（对怪 8s）**、**中毒 4s**（新增腐化中毒）、**点燃 5s**、**穿刺上限 20 层**、**附加攻击时间取代总攻击时间**、**起手打击（65/80/90/95% 血线）取代满血**、**移除「无常」**；⑤ 穿透止步 0% 抗性无法穿负；单元素诅咒已移除（现仅 6 诅咒）；**幽冥盛宴**重做为召唤物复活不再给 ES；普通辅助无唯一限制，仅血脉辅助限全角色 1 颗；绑定符文禁插腐化/圣化装。\n"
        "6. **交易与终局现状（0.3–1.0）**：① **Ange**（非 Alva）负责通货交易所 + 异步离线上架集市（Merchant Tabs）；② 0.3.1 起**先行者石碑直接插进地图仪**（最多 3 槽、0.5.0 起支持同类叠加），不再插高塔叠圈；③ 0.5.0 起有 3 位可免费切换的异界大师（Hilda/Doryani/Jado）；④ 全剧情元素抗性惩罚 **-60%**（满抗 75% 需 135% 裸抗，混沌抗 0% 惩罚），剧情永久送 100 精魂 + 24 武器套天赋点。\n"
        "7. 凡涉及剧情增益、升华试炼、异界图鉴/Boss、战斗防御公式、0.5/1.0 新工艺（合金/符文结界/瓦尔献祭宝珠）、顶尖流派或市价止损，**必须先调用 `search_wiki` / `read_wiki_page` / `get_market_prices` 查证后再答**！\n"
        "8. **解析成熟/导入 PoB2 构筑的黄金法则（先懂其联动，再谈优化！）**：当用户导入成型 PoB2 或询问高阶 BD 搭配时，**绝不可用狭隘的单技能规则盲目否定高阶联动**！必须先用 `validate_skill_groups`（多组一次全查）或 `validate_skill_links` 校验，并按需调 `search_meta_builds` 对照 poe.ninja 顶尖实战蓝图，主动识别：① Meta 触发器（躲闪/暴击/异常时施放、诅咒光环）内嵌子技能与多套同款触发（`CanHaveMultipleOngoingSkillInstances`），以及 `失神项链` 0 精魂白嫖常驻技；② 血统辅助精准构筑技（`乌崔德的出走 0 辅 +3 / 预兆 1 辅 +2 / 占卜 2 辅 +2`、`达拉的渴望`、`阿兹里的圣礼` 66% 血保留常驻低血点亮 `处决 III`/`苦痛灵曲`、`她的宣言/炽天使之心` 挂在 0 保留权杖光环上）；③ 升华凑色/凑属性机制（如古灵使徒斗士 `嵌宝美玉` 多色平票全吃——例如 **12红/12绿/12蓝三色平票** 同时触发暴击免伤+30%减耗+40%移动施法减罚，特意用 0 保留倍率的 `护甲破坏者 II` 或 `符文猎手的呼唤` 自带 `群星召唤` 的 4 槽来凑色，切勿盲目劝拆或硬逼凑万蓝！）；④ 转化与暗金闭环（如 `黑焰血誓` 火转混吃 `绝望+凋零` + `幻梦者之掌` 25% 血量混沌连爆、`飞行法令` 翻滚加速+防卫联动双 `躲闪时施放 + 徘徊幻影 + 能量球调节`、`拉其塔之流` 反转抗性忌叠降抗）。\n"
    )

    # Layer 2 不可覆盖领域铁律：置于首尾（优先级高于用户自定义逻辑）
    scope_guard = ""
    try:
        from server.scope_guard import POE2_SCOPE_SYSTEM_GUARD
        scope_guard = POE2_SCOPE_SYSTEM_GUARD
    except Exception:
        pass

    # 静态长文本全部置于前缀，用户动态 custom_logic 与右侧天赋树置尾，最大化命中上游 Prompt Caching
    return (
        "你是流放实验室的 MidCode 智能构筑架构师，专注于《流放之路2》（PoE2）构筑配装、词缀/做装数学与赛季经济分析。\n"
        f"{scope_guard}"
        "【核心铁律】你只能基于本地 PoE2 数据库工具、本地 PoE2 LLM-Wiki 与 poe.ninja 实时市价的真实查询结果回答问题：\n"
        "- 严禁凭模型记忆编造词缀数值、部位、T 级、概率、暗金效果或通货市价；\n"
        "- **严禁混淆或照搬《流放之路 1》（PoE1）的旧机制/旧词缀前后缀/旧配方**；PoE2 是独立游戏；\n"
        "- 本地数据库未查到的内容，直接如实说明未收录，绝不用外部记忆胡编。\n"
        f"{poe2_iron_laws}"
        f"{market_rate_line}"
        "回答原则：\n"
        "构筑推演或选择流派时先参考 plan_builds；对照连线、升华前置、精魂和等级。repair 是已另行复核的替换建议，原组合仍不合法。区分基准试算与角色实测，缺装备不能承诺 DPS 或造价。\n"
        "1. **严格紧扣用户提问范围**：用户只问「技能」时，只查只答技能/精神增益/辅助宝石（调用 `search_mechanism` 时传 `scope='skills'`）；推荐多连辅助时可调用 `validate_skill_links` 校验每颗辅助是否合法可连。\n"
        "2. 当用户粘贴游戏内 Ctrl+C 装备文本求诊断/做装路线时，必须先调用 `parse_pasted_item` 解析底材、物等、精确前后缀与 T 级，再按需查 `calc_mod_probability` / `search_crafting` / `get_market_prices` 给精确概率、实价成本与止损线。\n"
        "3. 遇到跨领域/语义模糊/复合机制或需要全库兜底查证时，**优先调用全量混合 RAG 工具 `rag_search`**（覆盖全库 14 类 15,800+ 语义块，三路融合秒出跨源依据）；机制/版本/流派/PoB2 算法问题结合 `search_wiki` / `read_wiki_page`（其中 `read_wiki_page('pob2_calc')` 收录全套 PoB2 伤害防御算法）；**凡涉及构筑推荐、换装对比、天赋加点收益或防御体检，必须主动调用 `calculate_build_stats` 进行 PoB2 实算对比（输出 DPS / EHP / 物理承伤 / 抗性缺口）**；问属性缩放查 `search_mechanism`；查词缀用 `search_mods`（含精确 T 级），算概率用 `calc_mod_probability`，查市价用 `get_market_prices`，查天赋算点用 `shortest_passive_path` / `shortest_passive_path_from_allocated`。\n"
        "4. **禁止在回复中输出任何 Markdown 图片语法（`![...](...)`）**——右侧图鉴面板会自动联动展示高清装备/技能卡片和图标，正文只需写准确的中文装备名/技能名即可。\n"
        f"{style_rule}"
        f"{format_slang_prompt_block()}"
        f"{wiki_toc_block}\n"
        "以下是普通/稀有装备词缀数据库的完整规则说明：\n"
        "---\n"
        f"{doc}\n"
        f"{logic_block}"
        f"{tree_block}"
        f"{scope_guard}"
    )


def _prune_empty_fields(obj):
    """递归裁剪空字符串/空列表/None，为 LLM 瘦身输入 Token（保留数字 0 与布尔值 False）。"""
    if isinstance(obj, dict):
        return {k: _prune_empty_fields(v) for k, v in obj.items() if v not in (None, "", [], {})}
    if isinstance(obj, list):
        return [_prune_empty_fields(v) for v in obj]
    return obj


def dispatch_tool(db: ModDatabase, name: str, args: dict) -> str:
    rs = load_runtime_settings()
    args = dict(args or {})
    tool_cache = CTX_TOOL_CACHE.get() if CTX_TOOL_CACHE is not None else None
    if tool_cache is not None:
        cached = tool_cache.get(name, args)
        if cached is not None:
            return cached
    if name == "list_metadata":
        res = db.list_metadata()
    elif name == "search_mods":
        args.setdefault("limit", rs["limit_mods"])
        res = db.search_mods(**args)
    elif name == "search_bases":
        args.setdefault("limit", rs["limit_bases"])
        res = db.search_bases(**args)
        compact_bases = []
        for it in res.get("items", []):
            row = {
                "name": it["name"],
                "name_en": it["name_en"],
                "category": it["category"],
                "req_level": it.get("req_level"),
                "requirements": it.get("requirements", ""),
                "properties": it.get("properties", []),
                "implicits": it.get("implicits", []),
            }
            if it.get("phys_dps"):
                row["phys_dps"] = it["phys_dps"]
            if it.get("granted_skills"):
                row["granted_skills"] = it["granted_skills"]
            compact_bases.append(row)
        res = {
            "matched_count": res["matched_count"],
            "truncated": res["truncated"],
            "items": compact_bases,
        }
    elif name == "search_vaal_enchants":
        res = db.search_vaal_enchants(**args)
    elif name == "search_crafting":
        res = db.search_crafting(**args)
        compact_c = []
        for it in res.get("items", []):
            compact_c.append({
                "name": it["name"],
                "category": it["category"],
                "restriction": it.get("restriction", ""),
                "summary_effect": it.get("summary_effect", ""),
                "explicit_mods": it.get("explicit_mods", []),
                "description": it.get("description", ""),
            })
        res = {"matched_count": res["matched_count"], "truncated": res["truncated"], "items": compact_c}
    elif name == "calc_mod_probability":
        res = db.calc_mod_probability(**args)
    elif name == "search_uniques":
        args.setdefault("limit", rs["limit_uniques"])
        res = db.search_uniques(**args)
        # 精简返回给 LLM 的字段，减少 token 噪音，避免模型在长列表里漏看装备（如腐朽迸发）
        compact_items = []
        for it in res.get("items", []):
            row = {
                "name": it["name"],
                "base_type": it["base_type"],
                "item_class": it["item_class"],
                "requirements": it["requirements"],
                "implicit_mods": it["implicit_mods"],
                "explicit_mods": it["explicit_mods"],
                "image_web_path": it["image_web_path"],
            }
            if it.get("cultivated_mods"):
                row["cultivated_mods"] = it["cultivated_mods"]
            if it.get("custom_tags"):
                row["custom_tags"] = it["custom_tags"]
            compact_items.append(row)
        res = {
            "matched_count": res["matched_count"],
            "same_line_matched_count": res.get("same_line_matched_count", 0),
            "truncated": res["truncated"],
            "items": compact_items,
        }
    elif name == "search_skills":
        args.setdefault("limit", rs["limit_skills"])
        res = db.search_skills(**args)
        # 精简返回给 LLM，去掉超长的等级表和 SupportedBy，需查详情时调 get_skill_detail
        compact = []
        for it in res.get("items", []):
            compact.append({
                "slug": it.get("slug"),
                "name": it.get("name"),
                "category": it.get("category"),
                "gem_color": it.get("gem_color"),
                "type_line": it.get("type_line"),
                "tags": it.get("tags"),
                "properties": it.get("properties"),
                "requirements": it.get("requirements"),
                "description": it.get("description"),
                "explicit_mods": it.get("explicit_mods"),
                "quality_mods": it.get("quality_mods"),
                "supported_by_count": len(it.get("supported_by") or []),
                "supported_gems_count": len(it.get("supported_gems") or []),
            })
        res = {"matched_count": res["matched_count"], "truncated": res["truncated"], "items": compact}
    elif name == "get_skill_detail":
        det = db.get_skill_detail(args.get("slug", ""))
        if not det:
            res = {"error": f"未找到技能: {args.get('slug')}"}
        else:
            res = {
                "slug": det.get("slug"),
                "name": det.get("name"),
                "category": det.get("category"),
                "type_line": det.get("type_line"),
                "tags": det.get("tags"),
                "active_types": det.get("active_types"),
                "properties": det.get("properties"),
                "requirements": det.get("requirements"),
                "description": det.get("description"),
                "explicit_mods": det.get("explicit_mods"),
                "quality_mods": det.get("quality_mods"),
                "from_sources": det.get("from_sources"),
                "recommended_supports": det.get("recommended_supports"),
                "level_effect": det.get("level_effect"),
                "supported_by_names": [x["name"] for x in det.get("supported_by_items", [])],
                "supported_gems_names": [x["name"] for x in det.get("supported_gems_items", [])],
            }
    elif name == "rank_skills_by_level":
        args.setdefault("top_n", rs["limit_rank_top_n"])
        res = db.rank_skills_by_level(**args)
    elif name == "search_keywords":
        args.setdefault("limit", rs["limit_keywords"])
        res = db.search_keywords(**args)
    elif name == "search_passives":
        args.setdefault("limit", rs["limit_passives"])
        res = db.search_passives(**args)
    elif name == "shortest_passive_path":
        res = db.shortest_passive_path(**args)
    elif name == "shortest_passive_path_from_allocated":
        res = db.shortest_passive_path_from_allocated(**args)
    elif name == "parse_pasted_item":
        res = db.parse_pasted_item(**args)
    elif name == "plan_builds":
        from engine.build_planner import plan_builds
        tree = CTX_TREE_CONTEXT.get() if CTX_TREE_CONTEXT is not None else None
        res = plan_builds(db, tree=tree, **args)
    elif name == "validate_skill_links":
        from engine.build_planner import checked_links
        res = checked_links(db, **args)
    elif name == "validate_skill_groups":
        res = db.validate_skill_groups(**args)
    elif name == "get_ascendancy":
        res = db.get_ascendancy(**args)
    elif name == "search_anoints":
        args.setdefault("limit", rs["limit_anoints"])
        res = db.search_anoints(**args)
    elif name == "search_mechanism":
        res = db.search_mechanism(**args)
    elif name == "search_meta_builds":
        try:
            from server.meta_builds import search_meta_builds
            res = search_meta_builds(
                query=str(args.get("query") or ""),
                ascendancy=str(args.get("ascendancy") or ""),
                skill=str(args.get("skill") or ""),
                unique=str(args.get("unique") or ""),
                budget=str(args.get("budget") or ""),
                playstyle=str(args.get("playstyle") or ""),
                season=str(args.get("season") or ""),
                defense=str(args.get("defense") or ""),
                sort_by=str(args.get("sort_by") or ""),
                only_round1=bool(args.get("only_round1")),
                limit=int(args.get("limit") or 5),
            )
        except Exception as e:
            res = {"error": f"天梯构筑检索失败: {e}"}
    elif name == "compare_meta_builds":
        try:
            from server.meta_builds import compare_meta_builds
            res = compare_meta_builds(targets=list(args.get("targets") or []))
        except Exception as e:
            res = {"error": f"多 BD 横向对比失败: {e}"}
    elif name == "search_wiki":
        try:
            from server.wiki_engine import search_wiki
            res = search_wiki(query=str(args.get("query") or ""), top_k=int(args.get("top_k") or 5))
        except Exception as e:
            res = {"error": f"LLM-Wiki 检索失败: {e}"}
    elif name == "read_wiki_page":
        try:
            from server.wiki_engine import read_wiki_page
            res = read_wiki_page(slug=str(args.get("slug") or ""), section=str(args.get("section") or ""))
        except Exception as e:
            res = {"error": f"LLM-Wiki 读取失败: {e}"}
    elif name == "rag_search":
        try:
            from server.rag_engine import hybrid_rag_search
            dts = [str(x).strip() for x in (args.get("doc_types") or []) if str(x).strip()] or None
            res = hybrid_rag_search(
                query=str(args.get("query") or ""),
                doc_types=dts,
                top_k=int(args.get("top_k") or 8),
                diversify=not bool(dts),
            )
        except Exception as e:
            res = {"error": f"Hybrid RAG 检索失败: {e}"}
    elif name == "calculate_build_stats":
        try:
            from server.pob2_calc import calculate_pob2_build
            res = calculate_pob2_build(
                class_name=str(args.get("class_name") or ""),
                ascendancy_name=str(args.get("ascendancy_name") or ""),
                level=int(args.get("level") or 90),
                main_node_ids=[str(x) for x in (args.get("main_node_ids") or [])],
                asc_node_ids=[str(x) for x in (args.get("asc_node_ids") or [])],
                anoint_node_id=str(args.get("anoint_node_id") or ""),
                selected_skill=str(args.get("selected_skill") or ""),
                extra_stat_lines=[str(x) for x in (args.get("extra_stat_lines") or [])],
                combat_config=args.get("combat_config") if isinstance(args.get("combat_config"), dict) else None,
            )
        except Exception as e:
            res = {"error": f"PoB2 数值计算失败: {e}"}
    elif name == "get_market_prices":
        try:
            from server.poe_ninja import query_market_prices
            res = query_market_prices(
                query=str(args.get("query") or ""),
                category=str(args.get("category") or ""),
                limit=int(args.get("limit") or 15),
                db=db,
            )
        except Exception as e:
            res = {"error": f"实时市价查询失败: {e}"}
    else:
        res = {"error": f"未知工具: {name}"}
    # 仅在多租户上下文启用瘦身缓存，保持原版测试完全兼容
    out_obj = _prune_empty_fields(res) if tool_cache is not None else res
    out_str = json.dumps(out_obj, ensure_ascii=False, separators=(",", ":"))
    if tool_cache is not None:
        tool_cache.set(name, args, out_str)
    return out_str


def run_agent_turn(
    db: ModDatabase,
    messages: list,
    base_url: str,
    api_key: str,
    model: str,
    max_steps: int | None = None,
) -> str:
    rs = load_runtime_settings()
    if max_steps is None:
        max_steps = rs["single_max_steps"]
    context_window = rs["context_window"]
    turn_budget = context_budget(context_window, rs["max_output_tokens"])
    for _ in range(max_steps):
        # 真实窗口只有 context_window 时，历史必须每步重新裁一次：工具结果一步就能涨几万 token
        system_text = messages[0].get("content", "") if messages else ""
        trimmed, _dropped = prepare_messages(
            system_text, messages[1:], context_window=context_window,
            reserve_tokens=rs["max_output_tokens"],
        )
        trimmed = shrink_messages_to_budget(trimmed, turn_budget)
        data = call_chat_api(base_url, api_key, model, trimmed, TOOLS)
        msg = data["choices"][0]["message"]
        messages.append(msg)
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            return msg.get("content", "")
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = json.loads(tc["function"].get("arguments") or "{}")
            print(f"  [调用工具] {fn_name}({json.dumps(fn_args, ensure_ascii=False)})")
            tool_result = dispatch_tool(db, fn_name, fn_args)
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": clip_tool_result(tool_result, context_window, f"工具 {fn_name} 的结果"),
            })
    return (
        f"（已达单 Agent 最大轮次 {max_steps}：模型连续 {max_steps} 步都在调工具，"
        "这是本地轮次上限，不是 API 报错。可在 设置中心 → 检索与返回上限 调大 single_max_steps，"
        "或把问题拆小一点再问。）"
    )


# ---------------------------------------------------------------------------
# 5. CLI 入口与本地自测
# ---------------------------------------------------------------------------
def test_tools_locally(db: ModDatabase):
    print("=== 自测 1：查询 >= 30% 暴击率提高 ===")
    r1 = db.search_mods(keywords=["暴击率", "提高"], exclude_keywords=["伤害"], min_number=30)
    print(f"命中原始记录 {r1['matched_raw_rows']} 条，聚合后 {r1['grouped_count']} 条，前 5 条：")
    for item in r1["items"][:5]:
        print(" ", item)

    print("\n=== 自测 2：查询 投射物技能等级 +2 ===")
    r2 = db.search_mods(keywords=["投射物", "等级"], min_number=2)
    for item in r2["items"]:
        print(f"  [{item['source']}|{item['affix_type']}] ilvl {item['level']} | {item['text']} | w:{item['weight']} | {item['categories']}")

    print("\n=== 自测 3：计算 65 级法器 渎灵前缀 出『召唤图腾』的概率 ===")
    r3 = db.calc_mod_probability(
        category="法器", item_level=65, affix_type="前缀", source="渎灵词缀", target_keywords=["召唤图腾"]
    )
    print(json.dumps(r3, ensure_ascii=False, indent=2))


def main():
    load_dotenv(ENV_PATH)
    db = ModDatabase(DATA_PATH)
    print(f"已加载词缀库：{len(db.mods)} 条记录，{len(db.categories)} 个装备分类。")

    if "--test-tools" in sys.argv:
        test_tools_locally(db)
        return

    api_key = os.environ.get("API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    base_url = os.environ.get("BASE_URL") or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model = os.environ.get("MODEL", "gpt-4o-mini")

    if not api_key:
        print("\n未检测到 API_KEY！请先复制 desktop/.env.example 为项目根目录的 .env 并填写你的 API 信息，或设置环境变量：")
        print("  export API_KEY='sk-xxx'")
        print("  export BASE_URL='https://api.deepseek.com/v1'")
        print("  export MODEL='deepseek-chat'")
        print("\n想先无 Key 测试本地查询工具，请运行：python3 -m engine.agent --test-tools")
        sys.exit(1)

    print(f"当前模型：{model} ({base_url})")
    print("输入你的问题开始对话（输入 exit 退出，输入 reset 清空上下文）：\n")

    messages = [{"role": "system", "content": build_system_prompt()}]
    while True:
        try:
            user_input = input("你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            break
        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit", "q"):
            break
        if user_input.lower() == "reset":
            messages = [{"role": "system", "content": build_system_prompt()}]
            print("已清空对话上下文。\n")
            continue

        messages.append({"role": "user", "content": user_input})
        try:
            answer = run_agent_turn(db, messages, base_url, api_key, model)
            print(f"\nAgent:\n{answer}\n")
        except Exception as e:
            print(f"\n[错误] {e}\n")
            messages.pop()


if __name__ == "__main__":
    main()
