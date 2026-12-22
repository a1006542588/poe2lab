"""PoE2 Foundry 商业级全量混合 RAG 引擎 (Hybrid RAG v5.0).

三路混合检索 + RRF 倒数秩融合 + 跨源多样性重排：
  1. SQLite 3.50 FTS5 BM25（自研中英混合二/三元组 + 英文词元 + PoE2 黑话/中英同义词扩展）
  2. Sparse Sublinear TF-IDF（Word + CJK Char 2-4gram 稀疏余弦相似度，锁死精确词缀/数值/专有名词）
  3. Dense 256-dim TruncatedSVD/LSA 语义向量（基于全量 PoE2 语料训练的 L2 归一化稠密向量，毫秒级捕捉语义关联）

覆盖全量 15 类 PoE2 权威数据源（~15,000+ 高密度语义块）：
  wiki(含已复盘AI错题本校正) / rag_doc(含社区广场工具分享) / meta_build(含构筑广场实测) /
  skill / unique / ascendancy / passive / keyword / mod_group(词缀完整T1..Tn分档) /
  crafting / base_item / anoint / vaal_enchant / market(国际服poe.ninja+腾讯国服实盘) / formula
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WIKI_DIR = ROOT / "output" / "wiki"
RAG_DOCS_DIR = ROOT / "output" / "rag_docs"
RAG_DB_PATH = DATA_DIR / "poe2_rag.db"
RAG_VEC_PATH = DATA_DIR / "poe2_rag_vectors.joblib"

_LOCK = threading.RLock()
_STATE: dict[str, Any] | None = None

_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_TOK_RE = re.compile(r"[+\-]?\d+(?:\.\d+)?%?(?:\*[a-z]+)?|[a-z][a-z0-9_\-']*", re.IGNORECASE)
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.DOTALL)

DOC_TYPE_LABELS: dict[str, str] = {
    "wiki": "权威机制百科",
    "rag_doc": "深度专题/自定义文档",
    "meta_build": "实战成型流派蓝图",
    "skill": "技能与辅助宝石",
    "unique": "暗金传奇装备",
    "ascendancy": "升华职业体系",
    "passive": "天赋基石与大点",
    "keyword": "官方机制词典",
    "mod_group": "词缀等阶权重表",
    "crafting": "通货/预兆/骨头/符文",
    "base_item": "装备基底图鉴",
    "anoint": "液化情感涂油",
    "vaal_enchant": "瓦尔腐化附魔",
    "market": "双服实时市价",
    "formula": "伤害乘区公式库",
}

DOC_TYPE_COLORS: dict[str, str] = {
    "wiki": "#F5C469",
    "meta_build": "#FF6B8B",
    "rag_doc": "#FFA94D",
    "skill": "#38BDF8",
    "unique": "#E879F9",
    "ascendancy": "#FACC15",
    "passive": "#4ADE80",
    "keyword": "#2DD4BF",
    "mod_group": "#60A5FA",
    "crafting": "#FB923C",
    "base_item": "#94A3B8",
    "anoint": "#A78BFA",
    "vaal_enchant": "#F43F5E",
    "market": "#34D399",
    "formula": "#FBBF24",
}

# 各数据源权威先验权重（防止海量同质 mod_group/anoint 在宽泛问题中淹没核心规则与 BD）
DOC_TYPE_AUTHORITY: dict[str, float] = {
    "wiki": 1.24,
    "meta_build": 1.22,
    "rag_doc": 1.12,
    "skill": 1.08,
    "unique": 1.08,
    "ascendancy": 1.08,
    "keyword": 1.06,
    "crafting": 1.05,
    "passive": 1.00,
    "market": 1.00,
    "mod_group": 0.94,
    "base_item": 0.90,
    "anoint": 0.88,
    "vaal_enchant": 0.88,
    "formula": 1.10,
}

# PoE2 高精度双语与黑话查询扩展表
_QUERY_EXPANSIONS: tuple[tuple[str, ...], ...] = (
    ("炼金石", "点金石", "orb of alchemy"),
    ("雕削预兆", "消减预兆", "omen of whittling"),
    ("冷酷盛宴", "幽冥盛宴", "饕餮飨宴", "grim feast"),
    ("血法", "血法师", "命源法师", "blood mage"),
    ("时空调度师", "塑时术师", "chronomancer"),
    ("古灵", "古灵使徒斗士", "gemling legionnaire", "嵌宝美玉"),
    ("躲闪", "躲闪时施放", "cast on dodge", "飞行法令"),
    ("黑焰", "黑焰血誓", "blackflame covenant"),
    ("三色平票", "嵌宝美玉", "奇术灌输", "护甲破坏者 II"),
    ("阿兹里", "阿兹里的圣礼", "低血", "处决 III"),
    ("乌崔德", "乌崔德的出走", "乌崔德的预兆", "乌崔德的占卜", "乌崔德的星图"),
    ("拉其塔", "拉其塔之流", "rakiata", "反转"),
    ("放血术", "阿图鲁伊的放血术", "献祭之心", "rathpith"),
    ("阿拉卡力", "阿拉卡力的欲望", "arakaali", "中毒"),
    ("武圣", "martial artist", "符文经脉", "虚空魅影", "旋龙"),
    ("灵魂行者", "spirit walker", "驯服野兽", "布鲁特斯之脑"),
    ("战术家", "tactician", "可靠的计划", "双生视界", "画师之侍", "三位一体"),
    ("奇塔弗", "奇塔弗匠师", "smith of kitava", "匠人的杰作", "白甲", "盾墙", "共振护盾", "BD-10"),
    ("萨满", "shaman", "众神之智", "符文猎手的呼唤"),
    ("绑定符文", "socket-bound", "腐化", "圣化", "禁插"),
    ("打完剧情", "剧情", "抗性惩罚", "-60%", "135%"),
    ("巫妖", "lich", "精华吸取", "瘟疫", "黑暗塑像", "康复", "convalescence"),
    ("锐眼", "deadeye", "闪电箭矢", "引雷针", "恐喙鸟坐骑", "裂隙领主的融合体"),
    ("追猎", "追猎者", "pathfinder", "毒爆箭", "倾压剧毒"),
    ("杂技", "移灵换影", "acrobatics", "闪避", "偏转", "deflection"),
    ("格挡", "block", "50%", "格挡上限"),
    ("护甲", "armour", "元素护甲", "抗性前"),
    ("符文结界", "runic ward", "维里西姆", "runeforged", "runemastered"),
    ("献祭宝珠", "orb of sacrifice", "科佩克", "亚欧马克", "卡玛萨", "尤古尔"),
    ("合金", "天界合金", "单工艺", "工艺词缀"),
    ("重组器", "recombinator", "同质化", "homogenising"),
    ("丝克玛", "sekhemas", "荣誉抗性", "混沌试炼", "升华试炼"),
    ("石碑", "地图仪", "先驱石碑", "异界大师", "ange", "安吉"),
    ("大法师", "archmage", "电球", "spark", "心灵升华", "异能魔力"),
    ("法血", "法师之血", "mageblood"),
    ("红衣", "满溢之甲", "loreweave"),
    ("自爆", "幻梦者之掌", "palm of the dreamer", "25%"),
    ("失神", "失神项链", "absent amulet", "0 精魂"),
    ("过滤器", "掉落过滤", "loot filter", "Pro Filter", "专业编辑器", ".filter", "WaystoneTier", "UnidentifiedItemTier", "CustomAlertSoundOptional", "中文语音包", "掉落沙盒", "Invalid BaseType", "reloaditemfilter"),
    ("正则", "regex", "引路石避坑", "250字符", "250 字符", "商人淘金"),
    ("稳帧", "掉帧", "卡顿", "poe2_production_Config.ini", "channel_count", "DirectX12", "Vulkan"),
    ("腾讯国服", "国服", "腾讯国服实盘", "国服实盘", "国服市价", "买一", "卖一", "流放之路：降临", "降临", "POESESSID", "官盘汇率", "WeGame", "HighQ", "官方AI助手"),
    ("桌面悬浮助手", "悬浮查价", "PoE2LabOverlay", "无边框窗口化", "Windowed Fullscreen", "Client.txt", "流放之路(511)", "Alt+D", "Alt+X", "Alt+B", "镂空网格", "反压价", "藏身处"),
    ("蒙特卡洛", "期望成本", "P50", "P90", "非酋保底", "止损线", "换装对比"),
    ("国际服汉化", "全简中", "官方繁中", "双包隔离", "zh_patch", "油猴", "Tampermonkey", "oo2core_9_win64.dll", "Bundles2", "Content.ggpk"),
    ("功能补丁", "补丁工坊", "游戏内显价", "碑牌图标", "未切割宝石", "阿拉伯数字", "仅刷市价", "兼容更新", "彻底覆盖", "第三方补丁", "3221226505", "0xC0000409", "无损还原"),
    ("AI识图", "视觉识图", "截图识装", "地面扫价", "仓库估价", "战报图", "鉴宝图", "云端漫游", "热更新"),
    ("许愿池", "Wishlist", "需求反馈", "加油包", "永不过期", "共创勋章", "免费额度"),
    ("瓦尔克拉斯征服者", "Conquerors of Wraeclast", "卡鲁群岛", "间章", "100 精魂", "24 点天赋"),
    ("苍白王谕", "玉珀", "pale sovereign", "亲和", "affinity", "赛薇拉", "sevira"),
    ("熔炉印记", "forgemark", "血瓶", "bloodvial", "重铸台", "锻造台", "forgemaster"),
    ("决斗者", "duelist", "万兵之主", "断罪骁骑", "暗影", "shadow", "暗影大师", "潜伏者"),
    ("社区广场", "抄作业", "构筑广场", "分享码", "P2L-"),
    ("错题本", "纠错", "防幻觉", "复盘校正"),
)

_EXP_MAP: dict[str, set[str]] = {}
for _grp in _QUERY_EXPANSIONS:
    for _t in _grp:
        _EXP_MAP.setdefault(_t.lower(), set()).update(x.lower() for x in _grp if x.lower() != _t.lower())


def _tokenize_for_fts(text: str) -> str:
    """将中英文混合文本切分为 SQLite FTS5 unicode61 高召回词元流（保留英文词/数字 + 中文 2/3-gram）。"""
    if not text:
        return ""
    tokens: list[str] = []
    for m in _ASCII_TOK_RE.finditer(text):
        tok = m.group(0).lower().strip("'")
        if tok:
            tokens.append(tok)
    for m in _CJK_RUN_RE.finditer(text):
        run = m.group(0)
        n = len(run)
        if n == 1:
            tokens.append(run)
        else:
            if n <= 8:
                tokens.append(run)
            for i in range(n - 1):
                tokens.append(run[i : i + 2])
            if n >= 3:
                for i in range(n - 2):
                    tokens.append(run[i : i + 3])
    return " ".join(tokens)


def _expand_query_terms(query: str) -> tuple[list[str], list[str]]:
    """返回 (原始核心词元, 同义词扩展词元)。"""
    q_low = (query or "").strip().lower()
    raw_terms: list[str] = []
    for m in _ASCII_TOK_RE.finditer(q_low):
        t = m.group(0).strip("'")
        if len(t) >= 2 or t.isdigit():
            raw_terms.append(t)
    for m in _CJK_RUN_RE.finditer(q_low):
        run = m.group(0)
        if len(run) >= 2:
            raw_terms.append(run)
            for i in range(len(run) - 1):
                bg = run[i : i + 2]
                if bg not in raw_terms:
                    raw_terms.append(bg)

    extra: list[str] = []
    for k, syns in _EXP_MAP.items():
        if k in q_low:
            for s in syns:
                if s not in q_low and s not in extra:
                    extra.append(s)
    return raw_terms[:32], extra[:12]


def _chunk_markdown_sections(
    text: str,
    *,
    doc_type: str,
    source_ref: str,
    default_title: str,
    tags_extra: str = "",
    max_chunk_chars: int = 1350,
    overlap_chars: int = 160,
) -> list[dict[str, Any]]:
    """按 H2/H3 结构切分长 Markdown 文档，保留章节上下文并在超长节内做滑动重叠切块。"""
    meta_title = default_title
    meta_tags = tags_extra
    body = text
    fm = _FRONTMATTER_RE.match(text)
    if fm:
        for ln in fm.group(1).splitlines():
            if ":" in ln:
                k, v = ln.split(":", 1)
                k = k.strip().lower()
                v = v.strip().strip('"').strip("'")
                if k == "title" and v:
                    meta_title = v
                elif k == "tags" and v:
                    meta_tags = f"{meta_tags} {v.strip('[]')}".strip()
        body = text[fm.end() :]

    sections: list[tuple[str, str]] = []
    cur_h2 = ""
    cur_h3 = ""
    cur_lines: list[str] = []

    def _flush():
        nonlocal cur_lines
        joined = "\n".join(cur_lines).strip()
        if joined and len(joined) >= 25:
            sec = " / ".join(x for x in (cur_h2, cur_h3) if x) or "总览"
            sections.append((sec, joined))
        cur_lines = []

    for ln in body.splitlines():
        hm = _HEADING_RE.match(ln)
        if hm:
            lvl = len(hm.group(1))
            hd = hm.group(2).strip()
            if lvl == 1:
                if not meta_title or meta_title == default_title:
                    meta_title = hd
                continue
            _flush()
            if lvl == 2:
                cur_h2 = hd
                cur_h3 = ""
            else:
                cur_h3 = hd
        else:
            cur_lines.append(ln)
    _flush()

    out: list[dict[str, Any]] = []
    for s_idx, (sec_name, sec_body) in enumerate(sections):
        if len(sec_body) <= max_chunk_chars:
            out.append({
                "doc_type": doc_type,
                "title": meta_title,
                "title_en": "",
                "section": sec_name,
                "source_ref": source_ref,
                "tags": meta_tags,
                "content": f"【{meta_title} · {sec_name}】\n{sec_body}",
            })
        else:
            # 按段落/表格行切分并保留重叠
            paras = [p.strip() for p in re.split(r"\n{2,}", sec_body) if p.strip()]
            buf = ""
            part = 1
            for para in paras:
                if len(para) > max_chunk_chars:
                    # 超长表格按行切
                    sub_lines = para.splitlines()
                    header_lines = sub_lines[:2] if (len(sub_lines) >= 2 and "|" in sub_lines[0] and "---" in sub_lines[1]) else []
                    sub_buf = "\n".join(header_lines)
                    start_i = len(header_lines)
                    for sl in sub_lines[start_i:]:
                        if len(sub_buf) + len(sl) + 1 > max_chunk_chars and len(sub_buf) > 120:
                            out.append({
                                "doc_type": doc_type,
                                "title": meta_title,
                                "title_en": "",
                                "section": f"{sec_name} (片段 {part})",
                                "source_ref": source_ref,
                                "tags": meta_tags,
                                "content": f"【{meta_title} · {sec_name}】\n{sub_buf}",
                            })
                            part += 1
                            sub_buf = ("\n".join(header_lines) + "\n" if header_lines else "") + sl
                        else:
                            sub_buf = (sub_buf + "\n" + sl).strip()
                    if sub_buf.strip():
                        out.append({
                            "doc_type": doc_type,
                            "title": meta_title,
                            "title_en": "",
                            "section": f"{sec_name} (片段 {part})",
                            "source_ref": source_ref,
                            "tags": meta_tags,
                            "content": f"【{meta_title} · {sec_name}】\n{sub_buf}",
                        })
                        part += 1
                    continue

                if len(buf) + len(para) + 2 > max_chunk_chars and buf:
                    out.append({
                        "doc_type": doc_type,
                        "title": meta_title,
                        "title_en": "",
                        "section": f"{sec_name} (片段 {part})",
                        "source_ref": source_ref,
                        "tags": meta_tags,
                        "content": f"【{meta_title} · {sec_name}】\n{buf}",
                    })
                    part += 1
                    tail = buf[-overlap_chars:] if len(buf) > overlap_chars else buf
                    buf = (tail + "\n\n" + para).strip()
                else:
                    buf = (buf + "\n\n" + para).strip() if buf else para
            if buf:
                out.append({
                    "doc_type": doc_type,
                    "title": meta_title,
                    "title_en": "",
                    "section": f"{sec_name}" if part == 1 else f"{sec_name} (片段 {part})",
                    "source_ref": source_ref,
                    "tags": meta_tags,
                    "content": f"【{meta_title} · {sec_name}】\n{buf}",
                })
    return out


def collect_all_rag_chunks(db=None) -> list[dict[str, Any]]:
    """从全量 14 类 PoE2 权威数据源收集高密度、自包含的 RAG 知识块。"""
    if db is None:
        from server.atlas import get_atlas_db
        db = get_atlas_db()

    chunks: list[dict[str, Any]] = []

    # 1. LLM-Wiki 全章节 (output/wiki/*.md) + 自定义底层逻辑 (output/custom_logic.md)
    if WIKI_DIR.exists():
        for md_path in sorted(WIKI_DIR.glob("*.md")):
            if md_path.name.startswith("_"):
                continue
            txt = md_path.read_text(encoding="utf-8", errors="replace")
            chunks.extend(
                _chunk_markdown_sections(
                    txt,
                    doc_type="wiki",
                    source_ref=f"wiki/{md_path.stem}",
                    default_title=md_path.stem,
                    tags_extra=f"wiki {md_path.stem}",
                )
            )
    custom_logic_path = ROOT / "output" / "custom_logic.md"
    if custom_logic_path.exists():
        txt = custom_logic_path.read_text(encoding="utf-8", errors="replace")
        chunks.extend(
            _chunk_markdown_sections(
                txt,
                doc_type="wiki",
                source_ref="wiki/custom_logic",
                default_title="流放之路2 配装与做装底层思考逻辑",
                tags_extra="wiki custom_logic 增伤 防御 检索策略 瓦尔附魔",
            )
        )

    # 2. 深度专题 & 用户/管理员自定义 RAG 文档 (output/rag_docs/*)
    if RAG_DOCS_DIR.exists():
        for doc_path in sorted(RAG_DOCS_DIR.iterdir()):
            if not doc_path.is_file() or doc_path.name.startswith("_"):
                continue
            ext = doc_path.suffix.lower()
            if ext in (".md", ".txt"):
                txt = doc_path.read_text(encoding="utf-8", errors="replace")
                chunks.extend(
                    _chunk_markdown_sections(
                        txt,
                        doc_type="rag_doc",
                        source_ref=f"rag_docs/{doc_path.name}",
                        default_title=doc_path.stem,
                        tags_extra=f"rag_doc {doc_path.stem}",
                    )
                )
            elif ext == ".json":
                try:
                    raw_j = json.loads(doc_path.read_text(encoding="utf-8"))
                    j_str = json.dumps(raw_j, ensure_ascii=False, indent=2)
                    chunks.extend(
                        _chunk_markdown_sections(
                            f"# {doc_path.stem}\n\n{j_str}",
                            doc_type="rag_doc",
                            source_ref=f"rag_docs/{doc_path.name}",
                            default_title=doc_path.stem,
                        )
                    )
                except Exception:
                    pass

    # 3. 全量实战成型 BD 蓝图库 (全 5 赛季 60 套，含 PoB2 实算 DPS/EHP 与第一轮 10 套多视角深度块)
    from server.meta_builds import load_meta_builds
    mb_data = load_meta_builds()
    for b in (mb_data.get("builds") or []):
        bid = b.get("id") or ""
        bcode = b.get("bd_code") or ""
        title = f"{bcode + ' · ' if bcode else ''}{b.get('title', '')}"
        asc = b.get("ascendancy") or ""
        asc_en = b.get("ascendancy_en") or ""
        season_tag = f"{b.get('season', '')} {b.get('season_name', '')} {b.get('defense_archetype', '')}".strip()
        tags = " ".join(
            [asc, asc_en, season_tag, b.get("budget_tier") or "", b.get("tier") or "", bcode]
            + (b.get("playstyle_tags") or [])
            + (b.get("core_skills") or [])[:8]
            + (b.get("key_uniques") or [])[:8]
            + (b.get("keystones") or [])
        )
        overview_lines = [
            f"【实战 BD 蓝图 · {title}】({b.get('title_en', '')})",
            f"赛季：{b.get('season_name', '')} ({b.get('season_en', '')}) ｜ 升华：{asc} ({asc_en}) ｜ 梯度：{b.get('tier', '')} ｜ 造价：{b.get('budget_tier', '')} (~{b.get('budget_min_d', 0)}D) ｜ 防御体系：{b.get('defense_archetype', '')} ｜ 标签：{' / '.join(b.get('playstyle_tags') or [])}",
            f"伤害类型：{b.get('damage_type', '')} ｜ 来源：{'、'.join(b.get('creators') or [])}",
            f"防御层：{'；'.join(b.get('defense_layers') or [])}",
        ]
        if b.get("reference_type"):
            overview_lines = [
                f"【{b['season']} {b['reference_type']} · {title}】{b.get('title_en', '')}",
                "非实测角色；职业热度不代表技能或构筑排名。",
                f"资料：{(b.get('guide_source') or {}).get('url') or '本地技能与升华数据库'}",
                f"装备取舍：{b.get('craft_vs_buy_tips', '')}",
            ]
        if b.get("calc_analysis"):
            overview_lines.append(b["calc_analysis"])
        overview_lines.extend([
            f"核心技能：{'、'.join(b.get('core_skills') or [])}",
            f"核心辅助：{'、'.join(b.get('key_supports') or [])}",
            f"核心暗金/底材：{'、'.join((b.get('key_uniques') or []) + (b.get('key_bases') or []))}",
            f"核心基石：{'、'.join(b.get('keystones') or []) or '无强制绑定'} ｜ 升华节点：{'、'.join(b.get('ascendancy_nodes') or [])}",
            "为什么这样搭配：\n- " + "\n- ".join(b.get("why_it_works") or []),
            "致命避坑红线：\n- " + "\n- ".join(b.get("common_ai_pitfalls") or []),
        ])
        chunks.append({
            "doc_type": "meta_build",
            "title": title,
            "title_en": b.get("title_en") or "",
            "section": "核心联动与避坑总览",
            "source_ref": f"meta_build/{bid}",
            "tags": tags,
            "content": "\n".join(overview_lines),
        })
        if b.get("deep_synergy"):
            ds = b["deep_synergy"]
            syn_lines = [
                f"【{title} · 第一性原理深度搭配解析（为什么这样搭）】",
                f"- 核心因果闭环：{ds.get('core_loop', '')}",
                f"- 伤害乘区数学：{ds.get('offense_math_why', '')}",
                f"- 攻防同源耦合：{ds.get('defense_coupling_why', '')}",
                f"- 核心暗金/基石不可替代性：{ds.get('item_keystone_why', '')}",
                "- 边际收益最高升级顺序：\n  1. " + "\n  2. ".join(ds.get("upgrade_priority") or []),
                "- 反向搭配红线（绝对禁犯）：\n  - " + "\n  - ".join(ds.get("anti_synergy_traps") or []),
            ]
            chunks.append({
                "doc_type": "meta_build",
                "title": title,
                "title_en": b.get("title_en") or "",
                "section": "第一性原理搭配逻辑与反向红线",
                "source_ref": f"meta_build/{bid}#synergy",
                "tags": tags + " 攻防同源 因果闭环 乘区数学 升级优先级 反向红线 为什么这样搭",
                "content": "\n".join(syn_lines),
            })
        if b.get("skill_links_blueprint"):
            sk_lines = [f"【{title} · 已核验技能连法蓝图】"]
            for sg in b["skill_links_blueprint"]:
                sups = " + ".join(sg.get("support_gems") or [])
                sk_lines.append(f"- [{sg.get('slot','')}] {sg.get('main_skill','')}" + (f" + {sups}" if sups else "") + f" ：{sg.get('role','')}")
            if b.get("ascendancy_8pt_order"):
                sk_lines.append("升华 8 点顺序：" + " → ".join(b["ascendancy_8pt_order"]))
            if b.get("weapon_set_swap_strategy"):
                sk_lines.append("武器套 I/II 策略：" + b["weapon_set_swap_strategy"])
            chunks.append({
                "doc_type": "meta_build",
                "title": title,
                "title_en": b.get("title_en") or "",
                "section": "完整技能连法与升华顺序",
                "source_ref": f"meta_build/{bid}#skills",
                "tags": tags,
                "content": "\n".join(sk_lines),
            })
        if b.get("gear_blueprint"):
            g_lines = [f"【{title} · 分部位配装与养成做装路线】"]
            for gk, gv in b["gear_blueprint"].items():
                g_lines.append(f"- {gk}：{gv}")
            for pk, pv in (b.get("progression_roadmap") or {}).items():
                g_lines.append(f"- 养成阶段 {pk}：{pv}")
            if b.get("craft_vs_buy_tips"):
                g_lines.append(f"- 做装 vs 直购：{b['craft_vs_buy_tips']}")
            chunks.append({
                "doc_type": "meta_build",
                "title": title,
                "title_en": b.get("title_en") or "",
                "section": "分部位配装与养成做装",
                "source_ref": f"meta_build/{bid}#gear",
                "tags": tags,
                "content": "\n".join(g_lines),
            })

    # 3b. 社区构筑分享广场公开实测攻略（SharedBuild：支持 guide_json 多阶段实测蓝图 + answer_md 攻略）
    try:
        from sqlalchemy import select
        from server.database import SessionLocal
        from server.models import SharedBuild

        with SessionLocal() as sess:
            pub_builds = sess.execute(
                select(SharedBuild)
                .where(SharedBuild.is_public.is_(True))
                .order_by(SharedBuild.likes.desc(), SharedBuild.views.desc(), SharedBuild.id.desc())
                .limit(60)
            ).scalars().all()
            for sb in pub_builds:
                try:
                    sb_title = (sb.title or "").strip()
                    if not sb_title:
                        continue
                    try:
                        raw_tags = json.loads(sb.tags_json or "[]") if isinstance(sb.tags_json, str) else []
                        tag_list = [str(t).strip() for t in raw_tags if str(t).strip()] if isinstance(raw_tags, list) else []
                    except Exception:
                        tag_list = []

                    guide: dict[str, Any] = {}
                    raw_g_str = (sb.guide_json or "").strip()
                    if raw_g_str:
                        try:
                            parsed_g = json.loads(raw_g_str)
                            if isinstance(parsed_g, dict):
                                if isinstance(parsed_g.get("guide"), dict):
                                    guide = parsed_g["guide"]
                                else:
                                    guide = parsed_g
                        except Exception:
                            guide = {}

                    stages = guide.get("stages") if isinstance(guide.get("stages"), list) else []
                    guide_summary = str(guide.get("summary") or "").strip()
                    verified_badge = str(guide.get("verified_badge") or "").strip()
                    guide_ver = str(guide.get("version") or "").strip()

                    budgets = [
                        str(st.get("budget") or "").split("（")[0].strip()
                        for st in stages
                        if isinstance(st, dict) and str(st.get("budget") or "").strip()
                    ]
                    budget_range = (
                        f"{budgets[0]} → {budgets[-1]}"
                        if len(budgets) >= 2 and budgets[0] != budgets[-1]
                        else (budgets[0] if budgets else "")
                    )

                    extracted_skills: list[str] = []
                    stage_lines: list[str] = []
                    for st in stages[:6]:
                        if not isinstance(st, dict):
                            continue
                        st_title = str(st.get("title") or st.get("name") or f"阶段 {st.get('stage', '')}").strip()
                        st_lv = f"Lv.{st['level']}" if st.get("level") else ""
                        st_bgt = str(st.get("budget") or "").strip()
                        st_goal = str(
                            st.get("subtitle")
                            or st.get("what_to_do")
                            or st.get("summary")
                            or st.get("goal")
                            or ""
                        ).strip()

                        # 兼容 plaza_seed_guides.py (`items` + `skill_groups`), poe2lab-guide-1 (`items` + `steps`) 及旧版 (`gear` + `skills`)
                        gears: list[str] = []
                        for g in (st.get("items") or st.get("gear") or [])[:10]:
                            if not isinstance(g, dict):
                                continue
                            g_slot = str(g.get("slot") or "").strip()
                            g_nm = str(g.get("name") or g.get("base") or "").strip()
                            g_base = str(g.get("base") or "").strip()
                            if g_nm and g_base and g_base not in g_nm:
                                g_lbl = f"{g_nm}({g_base})"
                            else:
                                g_lbl = g_nm or g_base
                            if g_lbl:
                                entry = f"{g_slot}:{g_lbl}" if g_slot else g_lbl
                                if entry not in gears:
                                    gears.append(entry)

                        sk_descs: list[str] = []
                        sg_pool = st.get("skill_groups") or st.get("skills") or []
                        if not sg_pool and isinstance(st.get("steps"), list) and st["steps"]:
                            step_idx = st.get("step", 0)
                            cur_step = (
                                st["steps"][step_idx]
                                if isinstance(step_idx, int) and 0 <= step_idx < len(st["steps"])
                                else st["steps"][0]
                            )
                            if isinstance(cur_step, dict):
                                sg_pool = cur_step.get("groups") or []
                        for sg in sg_pool[:6]:
                            if not isinstance(sg, dict):
                                continue
                            gems = sg.get("gems") if isinstance(sg.get("gems"), list) else []
                            if gems:
                                gem_names = [str(gm.get("name") or "").strip() for gm in gems if isinstance(gm, dict) and str(gm.get("name") or "").strip()]
                                if gem_names:
                                    if gem_names[0] not in extracted_skills:
                                        extracted_skills.append(gem_names[0])
                                    sk_descs.append("+".join(gem_names[:5]))
                            else:
                                main_nm = str(sg.get("label") or sg.get("name") or sg.get("main") or "").strip()
                                if main_nm:
                                    if main_nm not in extracted_skills:
                                        extracted_skills.append(main_nm)
                                    sk_descs.append(main_nm)

                        calc = st.get("calc") if isinstance(st.get("calc"), dict) else {}
                        calc_bits: list[str] = []
                        if calc.get("single_dps"):
                            calc_bits.append(f"单伤DPS≈{int(float(calc['single_dps'])):,}")
                        if calc.get("boss_burst_dps"):
                            calc_bits.append(f"Boss爆发≈{int(float(calc['boss_burst_dps'])):,}")
                        if calc.get("life") or calc.get("es"):
                            calc_bits.append(f"血+盾={int(float(calc.get('life') or 0))}+{int(float(calc.get('es') or 0))}")
                        if calc.get("deflection_chance_pct"):
                            calc_bits.append(f"偏转={calc['deflection_chance_pct']}%")
                        if calc.get("ehp"):
                            calc_bits.append(f"EHP≈{int(float(calc['ehp'])):,}")

                        hdr_bits = [x for x in (st_title, st_lv, st_bgt) if x]
                        line = f"- {' / '.join(hdr_bits)}"
                        if st_goal:
                            line += f"：{st_goal[:140]}"
                        if calc_bits:
                            line += f" ｜ 实测面板：{'，'.join(calc_bits)}"
                        if st.get("ascendancy_names"):
                            line += f" ｜ 升华：{'→'.join(str(x) for x in st['ascendancy_names'] if x)}"
                        if st.get("anoint_text"):
                            line += f" ｜ 涂油：{str(st['anoint_text'])[:60]}"
                        if gears:
                            line += f" ｜ 关键装备：{'、'.join(gears[:7])}"
                        if sk_descs:
                            line += f" ｜ 技能连法：{'；'.join(sk_descs[:5])}"
                        stage_lines.append(line)

                    parts = [
                        f"【构筑广场实测 BD · {sb_title}】",
                        (
                            f"职业/升华：{sb.class_name or '通用'} / {sb.ascendancy_name or '通用'}"
                            + (f" ｜ 版本：{guide_ver}" if guide_ver else "")
                            + (f" ｜ 预算：{budget_range}" if budget_range else "")
                            + (f" ｜ 主技能：{'、'.join(extracted_skills[:4])}" if extracted_skills else "")
                            + f" ｜ 作者：{sb.author_name or '流放者'} ｜ 赞/阅：{int(sb.likes or 0)}/{int(sb.views or 0)}"
                        ),
                    ]
                    if tag_list:
                        parts.append(f"标签：{' / '.join(tag_list)}")
                    if verified_badge:
                        parts.append(f"校验徽章：{verified_badge}")
                    if guide_summary:
                        parts.append(f"核心概要：{guide_summary}")
                    elif sb.question:
                        parts.append(f"构筑目标：{(sb.question or '').strip()[:260]}")
                    if stage_lines:
                        parts.append("全阶段实测路线：\n" + "\n".join(stage_lines))
                    pitfalls = guide.get("pitfalls") if isinstance(guide.get("pitfalls"), list) else []
                    if pitfalls:
                        pf_lines = [f"- {str(p).strip()}" for p in pitfalls[:6] if str(p).strip()]
                        if pf_lines:
                            parts.append("关键避坑与防卡点：\n" + "\n".join(pf_lines))
                    ans_md = (sb.answer_md or "").strip()
                    if ans_md:
                        if not stage_lines:
                            parts.append(f"攻略正文：\n{ans_md[:2200]}")
                        else:
                            parts.append(f"补充实测说明：\n{ans_md[:650]}")

                    sb_doc_type = "rag_doc" if (sb.class_name or "").strip() == "掉落过滤" else "meta_build"
                    sb_tags = " ".join(
                        x
                        for x in [
                            sb_title,
                            sb.class_name or "",
                            sb.ascendancy_name or "",
                            sb.author_name or "",
                            *tag_list,
                            *extracted_skills[:6],
                            "构筑广场",
                            "实测攻略",
                        ]
                        if x
                    )
                    chunks.append({
                        "doc_type": sb_doc_type,
                        "title": sb_title,
                        "title_en": "",
                        "section": "构筑广场实测全阶段蓝图" if stage_lines else "构筑广场公开分享攻略",
                        "source_ref": f"plaza/{sb.share_id}",
                        "tags": sb_tags,
                        "content": "\n".join(parts)[:3600],
                    })
                except Exception:
                    continue
    except Exception:
        pass

    # 3c. 社区共建分享广场高质公开方案（CommunityShare：BD / 引路石正则 / 伤害公式 / 掉落过滤 / 补丁配置）
    try:
        from sqlalchemy import select
        from server.database import SessionLocal
        from server.models import CommunityShare

        _cs_cat_labels = {
            "build": "BD 构筑",
            "waystone_regex": "引路石正则",
            "regex": "引路石正则",
            "damage_formula": "伤害公式",
            "formula": "伤害公式",
            "loot_filter": "掉落过滤",
            "filter": "掉落过滤",
            "patch_config": "补丁配置",
            "patch": "补丁配置",
        }
        _cs_realm_labels = {"cn": "腾讯国服", "global": "国际服", "both": "双服通用"}
        _cs_allowed_cats = tuple(_cs_cat_labels.keys())

        with SessionLocal() as sess:
            cs_rows = sess.execute(
                select(CommunityShare)
                .where(
                    CommunityShare.status == "active",
                    CommunityShare.report_count < 3,
                    CommunityShare.category.in_(_cs_allowed_cats),
                )
                .order_by(
                    CommunityShare.is_featured.desc(),
                    CommunityShare.likes_count.desc(),
                    CommunityShare.imports_count.desc(),
                    CommunityShare.id.desc(),
                )
                .limit(80)
            ).scalars().all()
            for cs in cs_rows:
                try:
                    cs_title = (cs.title or "").strip()
                    if not cs_title:
                        continue
                    cat_key = (cs.category or "").strip().lower()
                    cat_lbl = _cs_cat_labels.get(cat_key, cat_key)
                    realm_lbl = _cs_realm_labels.get((cs.realm or "").strip().lower(), cs.realm or "双服通用")
                    try:
                        raw_tags = json.loads(cs.tags_json or "[]")
                        cs_tags_list = [str(t).strip() for t in raw_tags if str(t).strip()] if isinstance(raw_tags, list) else []
                    except Exception:
                        cs_tags_list = []
                    try:
                        cs_meta = json.loads(cs.meta_json or "{}")
                        if not isinstance(cs_meta, dict):
                            cs_meta = {}
                    except Exception:
                        cs_meta = {}
                    try:
                        cs_payload = json.loads(cs.payload_json or "{}")
                        if not isinstance(cs_payload, dict):
                            cs_payload = {}
                    except Exception:
                        cs_payload = {}

                    cs_parts = [
                        f"【社区广场精选 · {cat_lbl} · {cs_title}】",
                        (
                            f"分享码：{cs.share_code} ｜ 版本：{cs.game_version or '1.0'} ｜ 区服：{realm_lbl}"
                            f" ｜ 作者：{cs.author_name or '流放者'} ｜ 点赞：{int(cs.likes_count or 0)} ｜ 导入：{int(cs.imports_count or 0)}"
                            + (" ｜ 官方精选" if cs.is_featured else "")
                        ),
                    ]
                    if cs_tags_list:
                        cs_parts.append(f"标签：{' / '.join(cs_tags_list)}")
                    if (cs.summary or "").strip():
                        cs_parts.append(f"方案简介：{cs.summary.strip()}")

                    extra_tags: list[str] = []
                    if cat_key == "build":
                        cls_nm = str(cs_meta.get("class_name") or cs_payload.get("class_name") or cs_payload.get("pob_class") or "").strip()
                        asc_nm = str(cs_meta.get("ascendancy_name") or cs_payload.get("ascendancy_name") or "").strip()
                        sk_nm = str(cs_meta.get("main_skill") or cs_payload.get("main_skill") or cs_payload.get("pob_skill") or "").strip()
                        meta_bits = [x for x in (f"职业:{cls_nm}" if cls_nm else "", f"升华:{asc_nm}" if asc_nm else "", f"主技能:{sk_nm}" if sk_nm else "") if x]
                        if meta_bits:
                            cs_parts.append("构筑要点：" + " ｜ ".join(meta_bits))
                        extra_tags.extend(x for x in (cls_nm, asc_nm, sk_nm) if x)
                        for note_k in ("notes", "guide_md", "description", "answer_md"):
                            nt = str(cs_payload.get(note_k) or "").strip()
                            if nt:
                                cs_parts.append(f"攻略说明：{nt[:1100]}")
                                break
                    elif cat_key in ("waystone_regex", "regex"):
                        rx = str(cs_payload.get("regex") or "").strip()
                        if rx:
                            cs_parts.append(f"正则串：{rx[:360]}")
                        for list_k, lbl in (("avoid_ids", "避坑词缀"), ("want_ids", "优选词缀"), ("gear_ids", "筛选词缀")):
                            vals = cs_payload.get(list_k)
                            if isinstance(vals, list) and vals:
                                cs_parts.append(f"{lbl}：{'、'.join(str(x) for x in vals[:16])}")
                        if cs_meta.get("lang"):
                            cs_parts.append(f"适用语言：{cs_meta['lang']}")
                    elif cat_key in ("damage_formula", "formula"):
                        sk_nm = str(cs_meta.get("skill_name") or cs_payload.get("skill_name") or "").strip()
                        dmg_t = str(cs_meta.get("damage_type") or cs_payload.get("damage_type") or "").strip()
                        expr = str(cs_payload.get("formula_expr") or "").strip()
                        nt = str(cs_payload.get("notes") or "").strip()
                        if sk_nm or dmg_t:
                            cs_parts.append(f"适用技能：{sk_nm or '通用'} ｜ 伤害类型：{dmg_t or '自定义'}")
                            extra_tags.extend(x for x in (sk_nm, dmg_t) if x)
                        if expr:
                            cs_parts.append(f"乘区公式：{expr[:480]}")
                        if nt:
                            cs_parts.append(f"机制说明：{nt[:800]}")
                    elif cat_key in ("loot_filter", "filter"):
                        f_bits = []
                        if cs_meta.get("strictness") is not None:
                            f_bits.append(f"严格度={cs_meta['strictness']}")
                        if cs_meta.get("theme"):
                            f_bits.append(f"配色={cs_meta['theme']}")
                        if cs_meta.get("server_lang"):
                            f_bits.append(f"语种={cs_meta['server_lang']}")
                        if cs_meta.get("custom_rule_count"):
                            f_bits.append(f"自定义规则={cs_meta['custom_rule_count']}条")
                        if f_bits:
                            cs_parts.append("过滤参数：" + " ｜ ".join(f_bits))
                    elif cat_key in ("patch_config", "patch"):
                        p_bits = []
                        if cs_meta.get("currency_preset"):
                            p_bits.append(f"显价币种={cs_meta['currency_preset']}")
                        if cs_meta.get("icon_style"):
                            p_bits.append(f"图标样式={cs_meta['icon_style']}")
                        if cs_meta.get("csd_mode"):
                            p_bits.append(f"模式={cs_meta['csd_mode']}")
                        if p_bits:
                            cs_parts.append("补丁参数：" + " ｜ ".join(p_bits))

                    cs_doc_type = "meta_build" if cat_key == "build" else "rag_doc"
                    chunks.append({
                        "doc_type": cs_doc_type,
                        "title": f"社区精选 · {cs_title}",
                        "title_en": "",
                        "section": f"社区广场 · {cat_lbl} ({realm_lbl})",
                        "source_ref": f"community/{cs.share_code}",
                        "tags": " ".join(
                            x
                            for x in [
                                "社区广场",
                                "抄作业",
                                cs.share_code,
                                cat_lbl,
                                realm_lbl,
                                cs_title,
                                cs.author_name or "",
                                *cs_tags_list,
                                *extra_tags,
                            ]
                            if x
                        ),
                        "content": "\n".join(cs_parts)[:2200],
                    })
                except Exception:
                    continue
    except Exception:
        pass

    # 4. 全量 958 技能/精神/辅助宝石
    for s in db.skills:
        nm = s.get("name") or ""
        en = s.get("english_name") or ""
        cat = s.get("category") or ""
        color = s.get("gem_color") or ""
        props = " ｜ ".join(s.get("properties") or [])
        reqs = s.get("requirements") or ""
        desc = (s.get("description") or "").replace("\n", " ")
        mods = "；".join(s.get("explicit_mods") or [])
        qmods = "；".join(s.get("quality_mods") or [])
        recs = []
        for grp in (s.get("recommended_supports") or []):
            for g in (grp.get("gems") or []):
                if g.get("name"):
                    recs.append(g["name"])
        lines = [
            f"【{cat} · {nm} ({en})】",
            f"颜色：{color} ｜ 类型：{s.get('type_line') or ''} ｜ 标签：{s.get('tags') or ''}",
        ]
        if s.get("active_types"):
            lines.append(f"Active Types：{s['active_types']}")
        if props:
            lines.append(f"基础属性：{props}")
        if reqs:
            lines.append(f"需求：{reqs}")
        if desc:
            lines.append(f"技能说明：{desc}")
        if mods:
            lines.append(f"详细词条：{mods}")
        if qmods:
            lines.append(f"品质加成：{qmods}")
        if s.get("from_sources"):
            lines.append(f"技能来源底材/装备：{'、'.join(str(x) for x in s['from_sources'][:8])}")
        if recs:
            lines.append(f"官方推荐辅助：{'、'.join(recs[:12])}")
        # 提取关键等级（Lv1 / Lv10 / Lv20 / 最高等级）的精确数值成长摘要
        lv_eff = s.get("level_effect")
        if isinstance(lv_eff, dict) and lv_eff.get("headers") and lv_eff.get("rows"):
            hdrs = lv_eff["headers"]
            rows_lv = lv_eff["rows"]
            picked = []
            by_lv = {}
            for r in rows_lv:
                if r and str(r[0]).strip():
                    by_lv[str(r[0]).strip()] = r
            for target_lv in ("1", "10", "20", "30"):
                if target_lv in by_lv:
                    picked.append(by_lv[target_lv])
            if not picked and rows_lv:
                picked = [rows_lv[0], rows_lv[-1]] if len(rows_lv) > 1 else [rows_lv[0]]
            elif rows_lv and rows_lv[-1] not in picked:
                picked.append(rows_lv[-1])
            lv_snips = []
            for r in picked[:4]:
                pairs = [f"{hdrs[i]}={r[i]}" for i in range(min(len(hdrs), len(r))) if str(r[i]).strip()]
                lv_snips.append(" | ".join(pairs[:6]))
            if lv_snips:
                lines.append("等级成长数值：" + " ； ".join(lv_snips))
        sb_cnt = len(s.get("supported_by") or [])
        sg_cnt = len(s.get("supported_gems") or [])
        if sb_cnt:
            lines.append(f"可连辅助池数量：{sb_cnt}")
        if sg_cnt:
            lines.append(f"可辅助主动技能数量：{sg_cnt}")
        chunks.append({
            "doc_type": "skill",
            "title": nm,
            "title_en": en,
            "section": f"{cat} · {color}",
            "source_ref": f"skill/{s.get('slug') or nm}",
            "tags": f"{nm} {en} {cat} {color} {s.get('tags') or ''}",
            "content": "\n".join(lines),
        })

    # 5. 全量 447 暗金传奇装备
    for u in db.uniques:
        nm = u.get("name") or ""
        en = u.get("english_name") or ""
        base = u.get("base_type") or ""
        icls = u.get("item_class") or u.get("tab") or ""
        grants = [g.get("name", "") for g in (u.get("granted_skills") or []) if g.get("name")]
        lines = [
            f"【暗金传奇 · {nm} ({en})】",
            f"部位：{icls} ｜ 底材：{base} ｜ {u.get('requirements') or ''}",
        ]
        if u.get("properties"):
            lines.append("基础属性：" + " ｜ ".join(u["properties"]))
        if grants:
            lines.append("授予技能：" + "、".join(grants))
        if u.get("implicit_mods"):
            lines.append("基底词缀：" + "；".join(u["implicit_mods"]))
        if u.get("explicit_mods"):
            lines.append("传奇词缀：" + "；".join(u["explicit_mods"]))
        if u.get("cultivated_mods"):
            lines.append("瓦尔培育词缀：" + "；".join(u["cultivated_mods"]))
        chunks.append({
            "doc_type": "unique",
            "title": nm,
            "title_en": en,
            "section": f"{icls} · {base}",
            "source_ref": f"unique/{u.get('slug') or nm}",
            "tags": f"{nm} {en} {base} {icls} {' '.join(grants)}",
            "content": "\n".join(lines),
        })

    # 6. 全量 23 升华职业
    for a in db.ascendancies:
        nm = a.get("name") or ""
        en = a.get("english_name") or ""
        cls = a.get("class_name") or a.get("base_class") or ""
        seen_n = set()
        node_lines = [f"【升华职业 · {nm} ({en}) — {cls}】"]
        for nd in (a.get("nodes") or []):
            nn = (nd.get("name") or "").strip()
            st = " / ".join(str(x).replace("\n", "；") for x in (nd.get("stats") or nd.get("mods") or []) if x)
            sig = f"{nn}:{st}"
            if not nn or sig in seen_n:
                continue
            seen_n.add(sig)
            if st:
                node_lines.append(f"- {nn}：{st}")
        chunks.append({
            "doc_type": "ascendancy",
            "title": nm,
            "title_en": en,
            "section": f"职业 {cls} 升华全节点",
            "source_ref": f"ascendancy/{nm}",
            "tags": f"{nm} {en} {cls} 升华",
            "content": "\n".join(node_lines),
        })

    # 7. 全量天赋基石(33)、核心大点(984)、升华天赋(633)与专精(368)
    seen_passive_sigs: set[str] = set()
    for nid, nd in db.passive_nodes.items():
        ntype = nd.get("node_type") or ""
        nm = (nd.get("name") or "").strip()
        stats = [str(x).replace("\n", " / ") for x in (nd.get("stats") or []) if x]
        if not nm or not stats:
            continue
        if ntype not in ("基石天赋", "核心天赋", "升华天赋", "专精") and not nd.get("ascendancy"):
            continue
        sig = f"{ntype}:{nm}:{'|'.join(stats)}"
        if sig in seen_passive_sigs:
            continue
        seen_passive_sigs.add(sig)
        asc_tag = f"（升华：{nd['ascendancy']}）" if nd.get("ascendancy") else ""
        ft_list = nd.get("flavour_text") or []
        ft_str = " ".join(str(x).replace("\n", " ").strip() for x in (ft_list if isinstance(ft_list, list) else [ft_list]) if x).strip()
        chunks.append({
            "doc_type": "passive",
            "title": nm,
            "title_en": nd.get("name_en") or "",
            "section": f"{ntype}{asc_tag}",
            "source_ref": f"passive/{nid}",
            "tags": f"{nm} {nd.get('name_en') or ''} {ntype} {nd.get('ascendancy') or ''}",
            "content": (
                f"【{ntype} · {nm}{asc_tag}】(节点ID:{nid})\n"
                f"效果：{'；'.join(stats)}"
                + (f"\n背景：{ft_str}" if ft_str and ntype == "基石天赋" else "")
            ),
        })

    # 8. 全量 760 官方机制关键词词典
    for kw in db.keywords:
        nm = kw.get("name") or ""
        aliases = kw.get("aliases") or []
        desc = (kw.get("description") or kw.get("text") or "").strip()
        if not nm or not desc:
            continue
        chunks.append({
            "doc_type": "keyword",
            "title": nm,
            "title_en": kw.get("english_name") or "",
            "section": "官方机制关键词",
            "source_ref": f"keyword/{nm}",
            "tags": f"{nm} {' '.join(aliases)} {kw.get('english_name') or ''}",
            "content": f"【PoE2 官方机制 · {nm}】" + (f"（别名：{' / '.join(aliases)}）" if aliases else "") + f"\n{desc}",
        })

    # 9. 全量 18,137 词缀按 (部位 × 前后缀 × 来源 × 词缀家族 × 规范化词缀模板) 聚合，保证火/冰/电/混各享独立完整 T1..Tn 表
    from server.mod_intel import get_mod_intel
    mi = get_mod_intel(db)
    _num_norm_re = re.compile(r"\(\s*\d+(?:\.\d+)?\s*[—–\-]\s*\d+(?:\.\d+)?\s*\)|\d+(?:\.\d+)?")
    mod_groups: dict[tuple[str, str, str, str, str], list[dict]] = defaultdict(list)
    for m in db.mods:
        cat = m.get("category") or ""
        af = m.get("affix_type") or ""
        src = m.get("source") or "基础"
        fams = m.get("mod_family") or []
        fam_key = ",".join(str(x) for x in fams) if fams else (m.get("text") or "")[:24]
        tmpl = _num_norm_re.sub("#", (m.get("text") or "").strip())
        mod_groups[(cat, af, src, fam_key, tmpl)].append(m)

    for (cat, af, src, fam_key, tmpl), rows in mod_groups.items():
        rows_sorted = sorted(rows, key=lambda x: (int(x.get("tier") or 99), -int(x.get("level") or 0)))
        sample_txt = rows_sorted[0].get("text") or fam_key
        all_tags = sorted({str(t) for r in rows_sorted for t in (r.get("tags") or []) if t})
        t_lines = [
            f"【词缀 T 级表 · {cat} · {af} · {src}】{sample_txt}",
            f"互斥词缀家族：{fam_key} ｜ 标签：{'、'.join(all_tags) if all_tags else '无'} ｜ 总档位：{len(rows_sorted)}",
        ]
        for r in rows_sorted[:16]:
            t_num = int(r.get("tier") or 0)
            t_tot = int(r.get("tier_total") or len(rows_sorted))
            t_lbl = f"T{t_num}/{t_tot}" if t_num > 0 else "单档"
            t_lines.append(
                f"- {t_lbl} | iLvl {r.get('level', '?')} | 权重 {r.get('weight', 0)} | {r.get('name', '')}：{r.get('text', '')}"
            )
        chunks.append({
            "doc_type": "mod_group",
            "title": f"{cat} {af}：{sample_txt[:46]}",
            "title_en": fam_key,
            "section": f"{cat} · {af} · {src}",
            "source_ref": f"mod/{cat}/{af}/{fam_key[:32]}/{tmpl[:24]}",
            "tags": f"{cat} {rows_sorted[0].get('category_group') or ''} {af} {src} {fam_key} {' '.join(all_tags)}",
            "content": "\n".join(t_lines),
        })

    # 10. 全量做装通货/29预兆/11亵渎骨头/精华/合金/符文
    from server.crafting_sim import CRAFT_CURRENCIES, CRAFT_OMENS
    for c in CRAFT_CURRENCIES:
        chunks.append({
            "doc_type": "crafting",
            "title": c["name"],
            "title_en": c["id"],
            "section": f"做装通货 · {c.get('group', '')}",
            "source_ref": f"crafting/currency/{c['id']}",
            "tags": f"{c['name']} {c['id']} {c.get('group', '')} 通货 做装",
            "content": (
                f"【PoE2 做装通货 · {c['name']} (`{c['id']}`)】分组：{c.get('group', '')}\n"
                f"机制说明：{c.get('desc', '')}\n"
                + (f"最低词缀等级下限：{c['min_mod_lvl']}\n" if c.get("min_mod_lvl") else "")
                + (f"物品等级硬上限：≤ {c['max_item_lvl']}\n" if c.get("max_item_lvl") else "")
            ),
        })
    for o in CRAFT_OMENS:
        chunks.append({
            "doc_type": "crafting",
            "title": o["name"],
            "title_en": o["id"],
            "section": f"工艺预兆 · {o.get('group', '')}",
            "source_ref": f"crafting/omen/{o['id']}",
            "tags": f"{o['name']} {o['id']} {o.get('group', '')} 预兆 Omen",
            "content": f"【PoE2 工艺预兆 · {o['name']} (`{o['id']}`)】分组：{o.get('group', '')}\n作用：{o.get('desc', '')}",
        })
    for cr in db.crafting:
        nm = cr.get("name") or ""
        if not nm:
            continue
        en = cr.get("name_en") or cr.get("english_name") or ""
        eff_parts = []
        if cr.get("summary_effect"):
            eff_parts.append(str(cr["summary_effect"]))
        if cr.get("explicit_mods"):
            eff_parts.extend(str(x) for x in cr["explicit_mods"] if x)
        if cr.get("description"):
            eff_parts.append(str(cr["description"]))
        restr = cr.get("restriction") or ""
        eff = "；".join(dict.fromkeys(eff_parts))
        chunks.append({
            "doc_type": "crafting",
            "title": nm,
            "title_en": en,
            "section": f"官方通货库 · {cr.get('category') or ''}",
            "source_ref": f"crafting/db/{nm}",
            "tags": f"{nm} {en} {cr.get('category') or ''} {restr} 通货",
            "content": (
                f"【PoE2 官方通货/工艺 · {nm} ({en})】分类：{cr.get('category') or ''}"
                + (f" ｜ 适用限制：{restr}" if restr else "")
                + f"\n效果：{eff}"
            ),
        })
    # 10b. 全量 27 种液化情感（异界亢奋 + 珠宝定向工艺词缀）
    emo_jsonl = ROOT / "output" / "liquid_emotions" / "poe2_emotions.jsonl"
    if emo_jsonl.exists():
        for line in emo_jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                em = json.loads(line)
            except Exception:
                continue
            nm = em.get("name") or ""
            en = em.get("english_name") or ""
            effs = "；".join(em.get("effects") or [])
            if nm:
                chunks.append({
                    "doc_type": "crafting",
                    "title": nm,
                    "title_en": en,
                    "section": "液化情感 · 地图亢奋与珠宝定向工艺",
                    "source_ref": f"crafting/emotion/{em.get('slug') or nm}",
                    "tags": f"{nm} {en} 液化情感 亢奋 珠宝 工艺 涂油",
                    "content": f"【液化情感 · {nm} ({en})】\n异界亢奋与珠宝工艺效果：{effs}",
                })

    # 11. 全量 1,764 装备底材（含自带技能/基底词缀/防御与DPS指标）
    for b in db.bases:
        nm = b.get("name") or ""
        if not nm:
            continue
        en = b.get("name_en") or b.get("english_name") or ""
        cat = b.get("category") or ""
        imps = "；".join(b.get("implicits") or [])
        exps = "；".join(b.get("explicits") or [])
        grants = "、".join(str(g) for g in (b.get("granted_skills") or []) if g)
        props = " ｜ ".join(b.get("properties") or [])
        req_lv = b.get("req_level") or 1
        chunks.append({
            "doc_type": "base_item",
            "title": nm,
            "title_en": en,
            "section": f"底材 · {cat} (Lv.{req_lv})",
            "source_ref": f"base/{cat}/{nm}",
            "tags": f"{nm} {en} {cat} {b.get('group') or ''} {grants} 底材",
            "content": (
                f"【装备基底 · {nm} ({en})】部位：{cat} ｜ 需求等级：{req_lv}\n"
                + (f"基础属性：{props}\n" if props else "")
                + (f"基底自带技能：{grants}\n" if grants else "")
                + (f"固有基底词缀：{imps}\n" if imps else "")
                + (f"显性/特殊词缀：{exps}" if exps else "")
            ).strip(),
        })

    # 12. 全量 874 液化情感涂油配方
    for an in db.anoints:
        nm = an.get("name") or ""
        if not nm:
            continue
        emos = an.get("recipe_str") or " + ".join(an.get("emotions_full") or an.get("emotions_short") or [])
        emos_short = " ".join(an.get("emotions_short") or [])
        stats = "；".join(an.get("stats") or [])
        only_tag = "【仅涂油可得专属核心天赋】" if an.get("anoint_only") else "【天赋树核心大点】"
        chunks.append({
            "doc_type": "anoint",
            "title": f"涂油：{nm}",
            "title_en": an.get("english_name") or "",
            "section": f"配方：{emos}",
            "source_ref": f"anoint/{nm}",
            "tags": f"{nm} {an.get('english_name') or ''} 涂油 液化情感 {emos_short} {emos}",
            "content": f"【项链涂油 · {nm} ({an.get('english_name') or ''})】{only_tag}\n液化情感配方：{emos}\n核心天赋效果：{stats}",
        })

    # 13. 全量瓦尔腐化附魔（按部位聚合成紧凑块）
    vaal_by_cat: dict[str, list[dict]] = defaultdict(list)
    for v in db.vaal_enchants:
        vaal_by_cat[v.get("category") or "通用"].append(v)
    for vcat, vrows in vaal_by_cat.items():
        # 每 15 条一块保持清晰可读
        for i in range(0, len(vrows), 15):
            sub = vrows[i : i + 15]
            vlines = [f"【瓦尔腐化附魔池 · {vcat}】"] + [
                f"- iLvl {x.get('level', 1)} | {x.get('text', '')}" for x in sub
            ]
            chunks.append({
                "doc_type": "vaal_enchant",
                "title": f"瓦尔附魔：{vcat}",
                "title_en": "",
                "section": f"{vcat} 腐化附魔 ({i + 1}-{i + len(sub)})",
                "source_ref": f"vaal/{vcat}/{i}",
                "tags": f"{vcat} 瓦尔 腐化 附魔 Vaal",
                "content": "\n".join(vlines),
            })

    # 14. 全量国际服 poe.ninja + 腾讯国服实盘双区服实时市价
    try:
        from server.poe_ninja import _norm_en_key, load_cn_market_cache, load_poe_ninja_cache, translate_league_cn

        snap = load_poe_ninja_cache(db, auto_refresh=False)
        cn_snap = load_cn_market_cache()
        league = snap.get("league") or "Current"
        league_cn = translate_league_cn(league)
        updated = snap.get("updated_at_iso") or ""
        intl_rates = snap.get("rates") or {}
        cn_rates = cn_snap.get("rates") or {}
        cn_items = cn_snap.get("items") or []
        cn_count = int(cn_snap.get("item_count") or len(cn_items))
        has_cn = bool(cn_snap.get("available") and cn_rates.get("divine_to_exalted"))
        is_cn_live = (str(cn_snap.get("provider") or "").strip() == "cn_live_api") or (cn_count >= 50)
        cn_realm_label = "腾讯国服实盘" if is_cn_live else "腾讯国服官盘"

        _unit_lbl_map = {"d": "D", "div": "D", "divine": "D", "e": "E", "exalted": "E", "c": "C", "chaos": "C"}

        def _cn_extra_bits(ci_row: dict[str, Any]) -> list[str]:
            bits: list[str] = []
            u_lbl = _unit_lbl_map.get(str(ci_row.get("currency_unit") or "").strip().lower(), "")
            try:
                b1 = float(ci_row.get("buy1") or 0)
            except Exception:
                b1 = 0.0
            try:
                s1 = float(ci_row.get("sell1") or 0)
            except Exception:
                s1 = 0.0
            if b1 > 0 or s1 > 0:
                b1_s = f"{b1:g}{u_lbl}" if b1 > 0 else "—"
                s1_s = f"{s1:g}{u_lbl}" if s1 > 0 else "—"
                bits.append(f"买一/卖一：{b1_s} / {s1_s}")
            if ci_row.get("change_pct") is not None:
                try:
                    chg_v = float(ci_row["change_pct"])
                    bits.append(f"涨跌：{chg_v:+.2f}%")
                except Exception:
                    pass
            if (not is_cn_live) and int(ci_row.get("listings") or 0) > 0:
                bits.append(f"参考在售：{int(ci_row['listings'])}")
            return bits

        # 14a. 双服实时汇率对照总览块（高优先级锚定国服 vs 国际服汇差）
        summary_lines = [
            f"【双区服实时汇率总览 · 1.0 {league_cn} ({league})】",
            f"- 国际服 (poe.ninja · {updated})：1 神圣石(D) ≈ {intl_rates.get('divine_to_exalted', '—')} 崇高石(E) ≈ {intl_rates.get('divine_to_chaos', '—')} 混沌石(C)",
        ]
        if has_cn:
            cn_c2e = cn_rates.get("chaos_to_exalted")
            cn_meta_tail = f"{cn_snap.get('league') or league_cn} · 覆盖 {cn_count} 项 · {cn_snap.get('updated_at_iso') or ''}"
            summary_lines.append(
                f"- {cn_realm_label} ({cn_meta_tail})："
                f"1 神圣石(D) = {cn_rates.get('divine_to_exalted', '—')} 崇高石(E) ≈ {cn_rates.get('divine_to_chaos', '—')} 混沌石(C)"
                + (f"（1 混沌石 ≈ {cn_c2e} 崇高石）" if cn_c2e else "")
            )
            summary_lines.append(
                "注：腾讯国服与国际服在崇高石/通货/预兆上存在显著汇差与独立物价，做装与市集估价时务必按玩家所在区服分别套用对应实盘报价。"
            )
        chunks.append({
            "doc_type": "market",
            "title": f"双服实时汇率总览（国际服 vs {cn_realm_label} · {league_cn}）",
            "title_en": f"Global vs CN Live Exchange Rates ({league})",
            "section": f"国际服 & {cn_realm_label}汇率总览",
            "source_ref": "market/dual_realm_rates",
            "tags": f"实时汇率 国际服 腾讯国服 {cn_realm_label} 国服实盘 降临 神圣石 崇高石 混沌石 {league} {league_cn}",
            "content": "\n".join(summary_lines),
        })

        # 14b. 腾讯国服实盘单品块（同时建立 O(1) 映射表供 14c 精准交叉对照，杜绝国际服/国服块互相矛盾）
        cn_by_en: dict[str, dict[str, Any]] = {}
        cn_by_norm: dict[str, dict[str, Any]] = {}
        cn_by_cn: dict[str, dict[str, Any]] = {}
        if has_cn:
            cn_lg = cn_snap.get("league") or league_cn
            cn_upd = cn_snap.get("updated_at_iso") or ""
            for ci in cn_items:
                if not isinstance(ci, dict):
                    continue
                cn_nm = (ci.get("name_cn") or ci.get("name_en") or "").strip()
                cn_en = (ci.get("name_en") or "").strip()
                cn_cat = (ci.get("category") or "通货").strip()
                if not cn_nm:
                    continue
                if cn_en:
                    en_low = cn_en.lower()
                    cn_by_en.setdefault(en_low, ci)
                    cn_by_norm.setdefault(_norm_en_key(en_low), ci)
                cn_by_cn.setdefault(cn_nm, ci)

                extra_bits = _cn_extra_bits(ci)
                ts_str = str(ci.get("latest_datetime") or cn_upd).strip()
                name_hdr = f"{cn_nm} ({cn_en})" if (cn_en and cn_en != cn_nm) else cn_nm
                chunks.append({
                    "doc_type": "market",
                    "title": f"{cn_realm_label}：{name_hdr}",
                    "title_en": cn_en,
                    "section": f"{cn_realm_label} {cn_lg} · {cn_cat}",
                    "source_ref": f"market/cn/{cn_en or cn_nm}",
                    "tags": f"腾讯国服 国服 {cn_realm_label} 国服实盘 降临 {cn_nm} {cn_en} {cn_cat} 市价 价格 买一 卖一",
                    "content": (
                        f"【{cn_realm_label} · {cn_lg}" + (f" · {ts_str}" if ts_str else "") + f"】{name_hdr}｜分类：{cn_cat}\n"
                        f"报价：{ci.get('divine', '暂无')} 神圣石(D) ｜ {ci.get('exalted', '暂无')} 崇高石(E) ｜ "
                        f"{ci.get('chaos', '暂无')} 混沌石(C)"
                        + (" ｜ " + " ｜ ".join(extra_bits) if extra_bits else "")
                    ),
                })

        # 14c. 全量国际服 poe.ninja 市价块（命中实盘时优先直接交叉引用真实国服实盘价，未命中时再标明汇率折算参考）
        cn_d2e = float(cn_rates.get("divine_to_exalted") or 0)
        cn_d2c = float(cn_rates.get("divine_to_chaos") or 0)
        for it in (snap.get("items") or []):
            nm = (it.get("name_cn") or it.get("name") or it.get("name_en") or "").strip()
            en = (it.get("name_en") or "").strip()
            cat = (it.get("category") or "").strip()
            div_v = float(it.get("divine") or 0)
            cn_hit = None
            if has_cn:
                if en:
                    en_low = en.lower()
                    cn_hit = cn_by_en.get(en_low) or cn_by_norm.get(_norm_en_key(en_low))
                if cn_hit is None and nm:
                    cn_hit = cn_by_cn.get(nm)

            cn_line = ""
            if cn_hit is not None:
                cn_bits = _cn_extra_bits(cn_hit)
                cn_line = (
                    f"\n{cn_realm_label}直报：{cn_hit.get('divine', '暂无')} 神圣石(D) ｜ "
                    f"{cn_hit.get('exalted', '暂无')} 崇高石(E) ｜ {cn_hit.get('chaos', '暂无')} 混沌石(C)"
                    + (f"（{' ｜ '.join(cn_bits)}）" if cn_bits else "")
                )
            elif has_cn and div_v > 0 and cn_d2e > 0:
                cn_line = (
                    f"\n腾讯国服暂无直接实盘报价，按实时汇率折算参考：≈ {div_v * cn_d2e:.1f} 崇高石(E)"
                    + (f" ｜ ≈ {div_v * cn_d2c:.1f} 混沌石(C)" if cn_d2c > 0 else "")
                )
            name_hdr = f"{nm} ({en})" if (en and en != nm) else nm
            chunks.append({
                "doc_type": "market",
                "title": name_hdr,
                "title_en": en,
                "section": f"国际服 {league_cn} · {cat}",
                "source_ref": f"market/{en or nm}",
                "tags": f"{nm} {en} {cat} 市价 价格 国际服 国服 {cn_realm_label} {league_cn} poe.ninja",
                "content": (
                    f"【国际服实时市价 · {league_cn} ({updated})】{name_hdr}｜分类：{cat}\n"
                    f"国际服报价：{it.get('divine', '暂无')} 神圣石(D) ｜ {it.get('exalted', '暂无')} 崇高石(E) ｜ "
                    f"{it.get('chaos', '暂无')} 混沌石(C) ｜ 7日涨跌：{it.get('change_7d_pct', '暂无')}%"
                    + cn_line
                ),
            })
    except Exception:
        pass

    # 15. 社区与已核验自定义伤害乘区公式库（DamageFormula：赋能 AI 记住玩家实测乘区与联动公式）
    try:
        from sqlalchemy import select
        from server.database import SessionLocal
        from server.models import DamageFormula

        mode_names = {
            "inc_pool": "加算池(1+Σ%)",
            "more_each": "独立总增∏(1+%)",
            "factor_mul": "直接倍率×",
            "crit_bucket": "暴击期望",
        }
        with SessionLocal() as sess:
            pub_formulas = sess.execute(
                select(DamageFormula)
                .where(DamageFormula.is_public.is_(True))
                .order_by(DamageFormula.upvotes.desc(), DamageFormula.updated_at.desc())
                .limit(200)
            ).scalars().all()
            for fm in pub_formulas:
                try:
                    f_title = (fm.title or "").strip()
                    if not f_title:
                        continue
                    try:
                        buckets = json.loads(fm.buckets_json or "[]")
                        if not isinstance(buckets, list):
                            buckets = []
                    except Exception:
                        buckets = []
                    bucket_lines: list[str] = []
                    for bk in buckets[:12]:
                        if not isinstance(bk, dict) or bk.get("enabled") is False:
                            continue
                        bname = str(bk.get("name") or "乘区").strip()
                        bmode = mode_names.get(str(bk.get("mode") or "inc_pool"), str(bk.get("mode") or ""))
                        terms = []
                        for tm in (bk.get("terms") or [])[:16]:
                            if not isinstance(tm, dict) or tm.get("enabled") is False:
                                continue
                            lbl = str(tm.get("label") or tm.get("stat_key") or "").strip()
                            if not lbl:
                                continue
                            if tm.get("kind") == "tree" and tm.get("stat_key"):
                                terms.append(f"{lbl}[天赋:{tm['stat_key']}]")
                            else:
                                val = tm.get("value", 0)
                                unit = tm.get("unit") or ("×" if bk.get("mode") == "factor_mul" else "%")
                                terms.append(f"{lbl}={val}{unit}")
                        if terms:
                            bucket_lines.append(f"- {bname}（{bmode}）：{' + '.join(terms)}")
                    base_val = float(fm.base_value or 0.0)
                    content_parts = [
                        f"【PoE2 伤害乘区公式 · {f_title}】",
                        f"适用技能：{fm.skill_name or '通用'} ｜ 伤害类型：{fm.damage_type or '自定义'} ｜ 基础值：{base_val:g} ｜ 社区赞：{fm.upvotes or 0} ｜ 作者：{fm.author_name or '流放者'}",
                    ]
                    if fm.formula_expr:
                        content_parts.append(f"完整乘区公式：{fm.formula_expr}")
                    if bucket_lines:
                        content_parts.append("乘区桶拆解：\n" + "\n".join(bucket_lines))
                    if fm.notes:
                        content_parts.append(f"机制与增伤说明：{fm.notes.strip()}")
                    chunks.append({
                        "doc_type": "formula",
                        "title": f_title,
                        "title_en": "",
                        "section": f"{fm.skill_name or '通用'} · {fm.damage_type or '乘区公式'}",
                        "source_ref": f"formula/{fm.id}",
                        "tags": f"伤害公式 乘区计算 {f_title} {fm.skill_name or ''} {fm.damage_type or ''} {fm.formula_expr or ''}",
                        "content": "\n".join(content_parts)[:2600],
                    })
                except Exception:
                    continue
    except Exception:
        pass

    # 16. 已复盘解决的 AI 错题本防幻觉校正规则（AiFeedback：高权威沉淀，严禁复述旧错答）
    try:
        from sqlalchemy import select
        from server.database import SessionLocal
        from server.models import AiFeedback

        _fb_scene_labels = {"chat": "通用问答", "craft": "做装规划", "diagnose": "构筑体检"}
        with SessionLocal() as sess:
            resolved_fbs = sess.execute(
                select(AiFeedback)
                .where(
                    AiFeedback.rating == "down",
                    AiFeedback.status == "resolved",
                    AiFeedback.admin_note != "",
                )
                .order_by(AiFeedback.id.desc())
                .limit(100)
            ).scalars().all()
            for fb in resolved_fbs:
                try:
                    note = (fb.admin_note or "").strip()
                    if not note:
                        continue
                    q_txt = (fb.question or "").strip()
                    u_comment = (fb.comment or "").strip()
                    cat_txt = (fb.category or "").strip()
                    scene_lbl = _fb_scene_labels.get((fb.scene or "").strip(), fb.scene or "通用问答")
                    fb_lines = [
                        f"【AI 错题本复盘校正 #{fb.id} · {scene_lbl}" + (f" · {cat_txt}" if cat_txt else "") + "】",
                    ]
                    if q_txt:
                        fb_lines.append(f"原用户问题：{q_txt[:420]}")
                    if u_comment:
                        fb_lines.append(f"玩家指正要点：{u_comment[:320]}")
                    fb_lines.append(f"权威校正结论（回答同类问题时必须严格遵守）：{note}")
                    title_suffix = f"：{q_txt[:36]}" if q_txt else ""
                    chunks.append({
                        "doc_type": "wiki",
                        "title": f"【AI 错题本复盘校正】#{fb.id}" + (f" {cat_txt}" if cat_txt else "") + title_suffix,
                        "title_en": "",
                        "section": f"AI 错题本复盘校正 · {scene_lbl}" + (f" · {cat_txt}" if cat_txt else ""),
                        "source_ref": f"feedback/{fb.id}",
                        "tags": f"AI错题本 复盘校正 防幻觉 纠错 {scene_lbl} {cat_txt} {q_txt[:100]} {note[:100]}",
                        "content": "\n".join(fb_lines)[:1800],
                    })
                except Exception:
                    continue
    except Exception:
        pass

    return chunks


def build_rag_index(db=None) -> dict[str, Any]:
    """全量构建持久化 SQLite FTS5 + Sparse TF-IDF + 256维 Dense SVD 混合 RAG 索引。"""
    global _STATE
    t0 = time.time()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    chunks = collect_all_rag_chunks(db=db)
    if not chunks:
        raise RuntimeError("No chunks collected for RAG index")

    # 1) 写入临时 SQLite DB 并原子替换（彻底避免查询中读到半截库）
    tmp_db = DATA_DIR / f"poe2_rag.tmp.{os.getpid()}.db"
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(str(tmp_db))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("""
        CREATE TABLE rag_chunks (
            chunk_id INTEGER PRIMARY KEY,
            doc_type TEXT NOT NULL,
            title TEXT NOT NULL,
            title_en TEXT NOT NULL,
            section TEXT NOT NULL,
            source_ref TEXT NOT NULL,
            tags TEXT NOT NULL,
            content TEXT NOT NULL,
            char_len INTEGER NOT NULL
        )
    """)
    conn.execute("CREATE INDEX idx_rag_doc_type ON rag_chunks(doc_type)")
    conn.execute("""
        CREATE VIRTUAL TABLE rag_fts USING fts5(
            title_tok,
            tags_tok,
            section_tok,
            content_tok,
            tokenize='unicode61 remove_diacritics 1'
        )
    """)
    conn.execute("CREATE TABLE rag_meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)")

    by_type: dict[str, int] = defaultdict(int)
    total_chars = 0
    corpus_for_vec: list[str] = []
    chunk_rows = []
    fts_rows = []

    for idx, ch in enumerate(chunks):
        dt = ch["doc_type"]
        by_type[dt] += 1
        content = ch["content"]
        total_chars += len(content)
        title = ch.get("title") or ""
        title_en = ch.get("title_en") or ""
        sec = ch.get("section") or ""
        tags = ch.get("tags") or ""
        chunk_rows.append((idx, dt, title, title_en, sec, ch.get("source_ref") or "", tags, content, len(content)))
        fts_rows.append((
            idx,
            _tokenize_for_fts(f"{title} {title_en}"),
            _tokenize_for_fts(tags),
            _tokenize_for_fts(sec),
            _tokenize_for_fts(content),
        ))
        # 向量化文本把标题与标签重复加权以提升实体区分度
        corpus_for_vec.append(f"{title} {title_en} {title} {tags} {sec}\n{content}")

    conn.executemany(
        "INSERT INTO rag_chunks(chunk_id, doc_type, title, title_en, section, source_ref, tags, content, char_len) VALUES (?,?,?,?,?,?,?,?,?)",
        chunk_rows,
    )
    conn.executemany(
        "INSERT INTO rag_fts(rowid, title_tok, tags_tok, section_tok, content_tok) VALUES (?,?,?,?,?)",
        fts_rows,
    )

    # 2) 训练双通道向量（Char 2-4gram + Word TF-IDF 稀疏矩阵 + 256维 L2 归一化 Dense SVD 语义矩阵）
    char_vec = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(2, 4),
        sublinear_tf=True,
        max_features=60000,
        min_df=2,
        dtype=np.float32,
    )
    word_vec = TfidfVectorizer(
        token_pattern=r"(?u)[+\-]?\d+(?:\.\d+)?%?|[a-zA-Z][a-zA-Z0-9_\-']+|[\u4e00-\u9fff]{2,}",
        sublinear_tf=True,
        max_features=45000,
        min_df=2,
        dtype=np.float32,
    )
    X_char = char_vec.fit_transform(corpus_for_vec)
    X_word = word_vec.fit_transform(corpus_for_vec)
    X_sparse = normalize(sparse.hstack([X_char * 0.65, X_word * 0.85], format="csr"), norm="l2", axis=1).astype(np.float32)

    n_comp = min(256, max(16, min(X_sparse.shape[0] - 1, X_sparse.shape[1] - 1)))
    svd = TruncatedSVD(n_components=n_comp, random_state=42)
    X_dense = svd.fit_transform(X_sparse).astype(np.float32)
    X_dense = normalize(X_dense, norm="l2", axis=1).astype(np.float32)

    built_at = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    elapsed = round(time.time() - t0, 2)
    meta_info = {
        "version": "hybrid-rag-v5.0",
        "built_at": built_at,
        "build_elapsed_sec": elapsed,
        "total_chunks": len(chunks),
        "total_chars": total_chars,
        "sparse_dims": int(X_sparse.shape[1]),
        "dense_dims": int(X_dense.shape[1]),
        "by_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
    }
    conn.execute("INSERT INTO rag_meta(k, v) VALUES (?, ?)", ("stats", json.dumps(meta_info, ensure_ascii=False)))
    conn.commit()
    conn.close()

    tmp_vec = DATA_DIR / f"poe2_rag_vectors.tmp.{os.getpid()}.joblib"
    joblib.dump(
        {
            "char_vec": char_vec,
            "word_vec": word_vec,
            "svd": svd,
            "X_sparse": X_sparse,
            "X_dense": X_dense,
            "doc_types": np.array([c["doc_type"] for c in chunks], dtype=object),
            "titles_low": [f"{c.get('title','')} {c.get('title_en','')}".lower() for c in chunks],
            "title_cn_low": [(c.get("title") or "").strip().lower() for c in chunks],
            "title_en_low": [(c.get("title_en") or "").strip().lower() for c in chunks],
            "meta": meta_info,
        },
        tmp_vec,
        compress=3,
    )

    with _LOCK:
        os.replace(tmp_db, RAG_DB_PATH)
        os.replace(tmp_vec, RAG_VEC_PATH)
        _STATE = None  # 触发下次查询热加载

    _ensure_loaded()
    return meta_info


def _ensure_loaded() -> dict[str, Any]:
    global _STATE
    with _LOCK:
        if _STATE is not None:
            return _STATE
        if not RAG_DB_PATH.exists() or not RAG_VEC_PATH.exists():
            build_rag_index()
            if _STATE is not None:
                return _STATE
        vec_bundle = joblib.load(RAG_VEC_PATH)
        _STATE = {
            "vec": vec_bundle,
            "db_path": str(RAG_DB_PATH),
        }
        return _STATE


def get_rag_stats() -> dict[str, Any]:
    st = _ensure_loaded()
    meta = dict(st["vec"]["meta"])
    meta["doc_type_labels"] = DOC_TYPE_LABELS
    meta["db_size_mb"] = round(RAG_DB_PATH.stat().st_size / (1024 * 1024), 2) if RAG_DB_PATH.exists() else 0.0
    meta["vec_size_mb"] = round(RAG_VEC_PATH.stat().st_size / (1024 * 1024), 2) if RAG_VEC_PATH.exists() else 0.0
    return meta


def hybrid_rag_search(
    query: str,
    *,
    doc_types: list[str] | None = None,
    top_k: int = 8,
    diversify: bool = True,
    include_3d: bool = False,
) -> dict[str, Any]:
    """执行三路混合 RAG 检索（FTS5 BM25 + Sparse TF-IDF + 256维 Dense SVD → RRF 融合 + 实体加权 + 跨源多样性重排）。"""
    t0 = time.time()
    q_clean = (query or "").strip()
    if not q_clean:
        return {"query": "", "total_chunks": 0, "elapsed_ms": 0.0, "results": []}

    st = _ensure_loaded()
    vb = st["vec"]
    top_k = max(1, min(int(top_k or 8), 25))
    allowed_types = {t.strip() for t in (doc_types or []) if t and t.strip()} or None

    raw_terms, extra_syns = _expand_query_terms(q_clean)
    expanded_query_text = q_clean + (" " + " ".join(extra_syns) if extra_syns else "")

    # --- 通道 1: SQLite FTS5 BM25 ---
    fts_terms = []
    seen_ft = set()
    for term in raw_terms + extra_syns[:6]:
        for sub in _tokenize_for_fts(term).split():
            if len(sub) >= 2 and sub not in seen_ft:
                seen_ft.add(sub)
                fts_terms.append(f'"{sub.replace(chr(34), "")}"')
    bm25_ranks: dict[int, int] = {}
    if fts_terms:
        fts_expr = " OR ".join(fts_terms[:20])
        conn = sqlite3.connect(f"file:{st['db_path']}?mode=ro", uri=True)
        try:
            if allowed_types:
                ph = ",".join("?" for _ in allowed_types)
                sql = f"""
                    SELECT rag_fts.rowid, bm25(rag_fts, 4.0, 2.5, 1.5, 1.0) AS sc
                    FROM rag_fts
                    JOIN rag_chunks ON rag_chunks.chunk_id = rag_fts.rowid
                    WHERE rag_fts MATCH ? AND rag_chunks.doc_type IN ({ph})
                    ORDER BY sc ASC
                    LIMIT 80
                """
                rows = conn.execute(sql, [fts_expr, *allowed_types]).fetchall()
            else:
                sql = """
                    SELECT rowid, bm25(rag_fts, 4.0, 2.5, 1.5, 1.0) AS sc
                    FROM rag_fts
                    WHERE rag_fts MATCH ?
                    ORDER BY sc ASC
                    LIMIT 80
                """
                rows = conn.execute(sql, [fts_expr]).fetchall()
            for rank_i, (rid, _sc) in enumerate(rows, 1):
                bm25_ranks[int(rid)] = rank_i
        except sqlite3.OperationalError:
            pass
        finally:
            conn.close()

    # --- 通道 2: Sparse Char/Word TF-IDF Cosine ---
    q_char = vb["char_vec"].transform([expanded_query_text])
    q_word = vb["word_vec"].transform([expanded_query_text])
    q_sparse = normalize(sparse.hstack([q_char * 0.65, q_word * 0.85], format="csr"), norm="l2", axis=1).astype(np.float32)
    sparse_scores = (vb["X_sparse"] @ q_sparse.T).toarray().ravel()

    # --- 通道 3: 256-dim Dense SVD Semantic Cosine ---
    q_dense = vb["svd"].transform(q_sparse).astype(np.float32)
    q_dense = normalize(q_dense, norm="l2", axis=1).astype(np.float32)
    dense_scores = (vb["X_dense"] @ q_dense.T).ravel()

    if allowed_types:
        mask = np.isin(vb["doc_types"], list(allowed_types))
        sparse_scores = np.where(mask, sparse_scores, -1.0)
        dense_scores = np.where(mask, dense_scores, -1.0)

    n_cand = min(80, len(sparse_scores))
    top_sp_idx = np.argpartition(sparse_scores, -n_cand)[-n_cand:]
    top_sp_idx = top_sp_idx[np.argsort(-sparse_scores[top_sp_idx])]
    sparse_ranks = {int(idx): r for r, idx in enumerate(top_sp_idx, 1) if sparse_scores[idx] > 0.02}

    top_dn_idx = np.argpartition(dense_scores, -n_cand)[-n_cand:]
    top_dn_idx = top_dn_idx[np.argsort(-dense_scores[top_dn_idx])]
    dense_ranks = {int(idx): r for r, idx in enumerate(top_dn_idx, 1) if dense_scores[idx] > 0.08}

    # --- 三路 RRF 融合 + 精确实体命中加权 + 数据源先验 ---
    cand_ids = set(bm25_ranks.keys()) | set(sparse_ranks.keys()) | set(dense_ranks.keys())
    k_rrf = 45.0
    q_low = q_clean.lower()
    raw_phrases = [p for p in re.findall(r"[\u4e00-\u9fff]{2,}|[a-z0-9][a-z0-9_\-']{2,}", q_low)]
    titles_low = vb["titles_low"]
    title_cn_low = vb.get("title_cn_low") or titles_low
    title_en_low = vb.get("title_en_low") or [""] * len(titles_low)
    dt_arr = vb["doc_types"]

    fused: list[tuple[float, int, str]] = []
    for cid in cand_ids:
        score = 0.0
        if cid in bm25_ranks:
            score += 1.25 / (k_rrf + bm25_ranks[cid])
        if cid in sparse_ranks:
            score += 1.15 / (k_rrf + sparse_ranks[cid])
        if cid in dense_ranks:
            score += 0.85 / (k_rrf + dense_ranks[cid])

        # 精确标题/专有名词命中加权（按查询覆盖率平滑缩放，防止 2 字通用词如"法杖/抗性"霸榜长自然语言问题）
        t_low = titles_low[cid]
        t_cn = title_cn_low[cid]
        t_en = title_en_low[cid]
        dt = str(dt_arr[cid])
        q_len = max(1, len(q_low))
        if q_low == t_cn or q_low == t_en or q_low in t_low:
            score += 0.044
        elif len(t_cn) >= 2 and t_cn in q_low:
            cov = min(1.0, len(t_cn) / max(4.0, float(q_len)))
            if dt in ("keyword", "passive") and len(t_cn) <= 4 and q_len >= 8:
                score += 0.012 * cov
            else:
                score += 0.016 + 0.028 * cov
        elif len(t_en) >= 3 and t_en in q_low:
            cov = min(1.0, len(t_en) / max(5.0, float(q_len)))
            score += 0.016 + 0.028 * cov
        else:
            phrase_hits = sum(1 for p in raw_phrases if p in t_low)
            if phrase_hits:
                score += min(0.030, 0.013 * phrase_hits)

        if not allowed_types:
            score *= DOC_TYPE_AUTHORITY.get(dt, 1.0)
        fused.append((score, cid, dt))

    fused.sort(key=lambda x: -x[0])

    # 跨源多样性重排（未指定 doc_types 时避免单一类型如 mod_group 占满全部坑位）
    selected: list[tuple[float, int]] = []
    if diversify and not allowed_types and top_k >= 4:
        type_caps = {"wiki": 3, "meta_build": 3, "rag_doc": 2, "skill": 3, "unique": 3, "mod_group": 2, "anoint": 2}
        used_by_type: dict[str, int] = defaultdict(int)
        overflow: list[tuple[float, int]] = []
        for sc, cid, dt in fused:
            cap = type_caps.get(dt, 2)
            if used_by_type[dt] < cap:
                used_by_type[dt] += 1
                selected.append((sc, cid))
                if len(selected) >= top_k:
                    break
            else:
                overflow.append((sc, cid))
        if len(selected) < top_k:
            selected.extend(overflow[: top_k - len(selected)])
    else:
        selected = [(sc, cid) for sc, cid, _ in fused[:top_k]]

    # 批量从 SQLite 拉取正文
    results: list[dict[str, Any]] = []
    if selected:
        id_list = [cid for _, cid in selected]
        ph = ",".join("?" for _ in id_list)
        conn = sqlite3.connect(f"file:{st['db_path']}?mode=ro", uri=True)
        try:
            row_map = {
                int(r[0]): r
                for r in conn.execute(
                    f"SELECT chunk_id, doc_type, title, title_en, section, source_ref, tags, content FROM rag_chunks WHERE chunk_id IN ({ph})",
                    id_list,
                ).fetchall()
            }
        finally:
            conn.close()
        for sc, cid in selected:
            r = row_map.get(cid)
            if not r:
                continue
            results.append({
                "chunk_id": cid,
                "doc_type": r[1],
                "doc_type_label": DOC_TYPE_LABELS.get(r[1], r[1]),
                "title": r[2],
                "title_en": r[3],
                "section": r[4],
                "source_ref": r[5],
                "content": r[7],
                "rrf_score": round(float(sc) * 100.0, 2),
                "channels": {
                    "bm25_rank": bm25_ranks.get(cid),
                    "tfidf_cos": round(float(sparse_scores[cid]), 3),
                    "dense_cos": round(float(dense_scores[cid]), 3),
                },
            })

    out_payload: dict[str, Any] = {
        "query": q_clean,
        "expanded_terms": extra_syns[:8],
        "total_chunks": int(vb["meta"]["total_chunks"]),
        "elapsed_ms": round((time.time() - t0) * 1000.0, 1),
        "matched_count": len(results),
        "results": results,
    }
    if include_3d:
        p3 = _ensure_3d_projection(st)
        q_sem = _project_dense_to_semantic(q_dense[0], p3)
        q_sph = _project_dense_to_sphere(q_dense[0], p3)
        # Galaxy 模式下查询星体定位于 Top-K 命中节点的 RRF 加权质心并微微向星系中心拉升，呈现清晰检索光束扇面
        if results:
            w_sum = 0.0
            gx = gy = gz = 0.0
            gal = p3["coords_galaxy"]
            for h in results:
                cid = int(h["chunk_id"])
                w = max(0.1, float(h["rrf_score"]))
                w_sum += w
                gx += float(gal[cid, 0]) * w
                gy += float(gal[cid, 1]) * w
                gz += float(gal[cid, 2]) * w
                h["pos"] = {
                    "galaxy": [round(float(gal[cid, 0]), 4), round(float(gal[cid, 1]), 4), round(float(gal[cid, 2]), 4)],
                    "semantic": [round(float(p3["coords_semantic"][cid, 0]), 4), round(float(p3["coords_semantic"][cid, 1]), 4), round(float(p3["coords_semantic"][cid, 2]), 4)],
                    "sphere": [round(float(p3["coords_sphere"][cid, 0]), 4), round(float(p3["coords_sphere"][cid, 1]), 4), round(float(p3["coords_sphere"][cid, 2]), 4)],
                }
            q_gal = [round((gx / w_sum) * 0.72, 4), round((gy / w_sum) * 0.72 + 0.14, 4), round((gz / w_sum) * 0.72, 4)]
        else:
            q_gal = q_sem
        out_payload["query_pos"] = {
            "galaxy": q_gal,
            "semantic": q_sem,
            "sphere": q_sph,
        }
    return out_payload


# ---------------------------------------------------------------------------
# 3D 语义向量星图投影引擎（Galaxy 14源星系 / Semantic 类别均衡流形 / Sphere 知识天球）
# ---------------------------------------------------------------------------
def _project_dense_to_semantic(q_vec: np.ndarray, p3: dict[str, Any]) -> list[float]:
    raw = (q_vec.astype(np.float32) - p3["bal_mean"]) @ p3["bal_W"][:, :3]
    scaled = np.tanh(raw / p3["sem_scale"]) * 0.92
    return [round(float(scaled[0]), 4), round(float(scaled[1]), 4), round(float(scaled[2]), 4)]


def _project_dense_to_sphere(q_vec: np.ndarray, p3: dict[str, Any]) -> list[float]:
    raw4 = (q_vec.astype(np.float32) - p3["bal_mean"]) @ p3["bal_W"][:, :4]
    v3 = raw4[:3] / p3["sem_scale"]
    nrm = float(np.linalg.norm(v3)) + 1e-6
    r = 0.74 + 0.18 * float(np.tanh(raw4[3] / p3["pc4_scale"]))
    out = (v3 / nrm) * r
    return [round(float(out[0]), 4), round(float(out[1]), 4), round(float(out[2]), 4)]


def _ensure_3d_projection(st: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        if "proj3d" in st and st["proj3d"] is not None:
            return st["proj3d"]

        vb = st["vec"]
        X = vb["X_dense"].astype(np.float32)  # (N, D)
        N, D = X.shape
        dts = vb["doc_types"]

        # 1) 类别均衡加权 PCA(4) —— 避免 8,027 条 mod_group 垄断主成分，保留跨源全局语义结构
        unique_types = [t for t in DOC_TYPE_LABELS.keys() if np.any(dts == t)]
        for t in sorted(set(str(x) for x in dts)):
            if t not in unique_types:
                unique_types.append(t)
        type_to_idx = {t: i for i, t in enumerate(unique_types)}
        type_idx_arr = np.array([type_to_idx[str(t)] for t in dts], dtype=np.int32)

        counts = np.bincount(type_idx_arr, minlength=len(unique_types)).astype(np.float32)
        weights = 1.0 / np.sqrt(np.maximum(counts[type_idx_arr], 1.0))
        weights /= weights.sum()

        bal_mean = (weights[:, None] * X).sum(axis=0).astype(np.float32)
        Xc = X - bal_mean[None, :]
        Xw = Xc * np.sqrt(weights)[:, None]
        cov = (Xw.T @ Xw).astype(np.float64)
        eigvals, eigvecs = np.linalg.eigh(cov)
        order = np.argsort(-eigvals)
        W4 = eigvecs[:, order[:4]].astype(np.float32)

        # Mode B: Semantic Manifold (soft tanh-balanced 3D PCA)
        raw4 = Xc @ W4
        sem_scale = np.maximum(np.percentile(np.abs(raw4[:, :3]), 82, axis=0), 1e-4).astype(np.float32)
        coords_semantic = (np.tanh(raw4[:, :3] / sem_scale[None, :]) * 0.92).astype(np.float32)

        # Mode C: Celestial Semantic Sphere
        pc4_scale = float(max(np.percentile(np.abs(raw4[:, 3]), 82), 1e-4))
        v3 = raw4[:, :3] / sem_scale[None, :]
        norms = np.linalg.norm(v3, axis=1, keepdims=True) + 1e-6
        radii = (0.74 + 0.18 * np.tanh(raw4[:, 3] / pc4_scale)).astype(np.float32)
        coords_sphere = ((v3 / norms) * radii[:, None]).astype(np.float32)

        # Mode A: 14-Source Semantic Galaxy (黄金螺旋语义星系 + 簇内真实局部 PCA-3D 星云)
        # 按语义领域顺序排布 14 个星云，使核心知识/战斗机制/装备词缀/经济各占星图独立优雅扇区
        n_types = len(unique_types)
        golden_angle = np.pi * (3.0 - np.sqrt(5.0))
        coords_galaxy = np.zeros((N, 3), dtype=np.float32)
        cluster_centers_gal: dict[str, np.ndarray] = {}

        # 计算各簇在 256 维中的真实质心并按第一主成分排序，让语义相近的数据源在星系中相邻！
        c_vecs = []
        for ti in range(n_types):
            m = (type_idx_arr == ti)
            c_vecs.append(X[m].mean(axis=0) if np.any(m) else np.zeros(D, dtype=np.float32))
        C_mat = np.stack(c_vecs, axis=0)
        c_proj = (C_mat - bal_mean[None, :]) @ W4[:, :2]
        c_angles = np.arctan2(c_proj[:, 1], c_proj[:, 0])
        ang_order = np.argsort(c_angles)

        for rank_i, ti in enumerate(ang_order):
            dt = unique_types[ti]
            # 黄金球面均匀分布，避免任何两个星云重叠，同时保持优雅的纵深层次
            y_u = 1.0 - (2.0 * (rank_i + 0.5) / n_types)
            r_ring = float(np.sqrt(max(0.0, 1.0 - y_u * y_u)))
            theta = golden_angle * rank_i
            # 大簇略靠外环，权威小簇（wiki / meta_build / ascendancy）略靠核心高光带
            base_r = 0.68 if counts[ti] >= 700 else (0.52 if counts[ti] >= 100 else 0.44)
            center = np.array([
                np.cos(theta) * r_ring * base_r,
                y_u * base_r * 0.78,
                np.sin(theta) * r_ring * base_r,
            ], dtype=np.float32)
            cluster_centers_gal[dt] = center

            m = (type_idx_arr == ti)
            sub_X = X[m]
            cnt = sub_X.shape[0]
            cloud_r = float(min(0.28, 0.085 + 0.048 * np.log10(max(cnt, 2))))
            if cnt >= 4:
                s_mean = sub_X.mean(axis=0, keepdims=True)
                s_c = sub_X - s_mean
                s_cov = (s_c.T @ s_c).astype(np.float64) / max(cnt - 1, 1)
                sv, se = np.linalg.eigh(s_cov)
                s_W = se[:, np.argsort(-sv)[:3]].astype(np.float32)
                loc = s_c @ s_W
                loc_sc = np.maximum(np.percentile(np.abs(loc), 85, axis=0), 1e-4).astype(np.float32)
                # 柔化边缘离群点，保留星云核密外疏的自然宇宙质感
                loc_norm = np.tanh(loc / (loc_sc[None, :] * 1.15)) * cloud_r
            else:
                rng = np.random.default_rng(42 + ti)
                loc_norm = rng.normal(0, cloud_r * 0.35, size=(cnt, 3)).astype(np.float32)
            coords_galaxy[m] = center[None, :] + loc_norm

        # 拉取全部精简标题与分节，支持客户端零延迟悬浮卡片
        conn = sqlite3.connect(f"file:{st['db_path']}?mode=ro", uri=True)
        try:
            meta_rows = conn.execute(
                "SELECT chunk_id, title, section FROM rag_chunks ORDER BY chunk_id ASC"
            ).fetchall()
        finally:
            conn.close()
        titles = [""] * N
        for cid, ttl, sec in meta_rows:
            if 0 <= cid < N:
                t_clean = (ttl or "").strip()
                if len(t_clean) > 46:
                    t_clean = t_clean[:45] + "…"
                titles[cid] = t_clean

        # 汇总 14 类元数据与三种视图下的质心
        types_meta = []
        for ti, dt in enumerate(unique_types):
            m = (type_idx_arr == ti)
            c_gal = coords_galaxy[m].mean(axis=0)
            c_sem = coords_semantic[m].mean(axis=0)
            c_sph = coords_sphere[m].mean(axis=0)
            types_meta.append({
                "idx": ti,
                "key": dt,
                "label": DOC_TYPE_LABELS.get(dt, dt),
                "count": int(counts[ti]),
                "color": DOC_TYPE_COLORS.get(dt, "#94A3B8"),
                "centroids": {
                    "galaxy": [round(float(c_gal[0]), 4), round(float(c_gal[1]), 4), round(float(c_gal[2]), 4)],
                    "semantic": [round(float(c_sem[0]), 4), round(float(c_sem[1]), 4), round(float(c_sem[2]), 4)],
                    "sphere": [round(float(c_sph[0]), 4), round(float(c_sph[1]), 4), round(float(c_sph[2]), 4)],
                },
            })

        # 预序列化紧凑整数数组（×1000 量化），减小传输体积 65%
        payload_cached = {
            "version": vb["meta"].get("version", "hybrid-rag-v5.0"),
            "total": N,
            "dense_dims": D,
            "sparse_dims": int(vb["meta"].get("sparse_dims") or 0),
            "types": types_meta,
            "type_idx": type_idx_arr.tolist(),
            "titles": titles,
            "scale": 1000,
            "coords": {
                "galaxy": np.rint(coords_galaxy.ravel() * 1000.0).astype(np.int32).tolist(),
                "semantic": np.rint(coords_semantic.ravel() * 1000.0).astype(np.int32).tolist(),
                "sphere": np.rint(coords_sphere.ravel() * 1000.0).astype(np.int32).tolist(),
            },
        }

        # 与本代投影共用生命周期，热重建时随 _STATE 一同失效。
        encoded = json.dumps(payload_cached, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        proj3d = {
            "bal_mean": bal_mean,
            "bal_W": W4,
            "sem_scale": sem_scale,
            "pc4_scale": pc4_scale,
            "coords_galaxy": coords_galaxy,
            "coords_semantic": coords_semantic,
            "coords_sphere": coords_sphere,
            "payload": payload_cached,
            "json_bytes": encoded,
            "etag": f'W/"{hashlib.sha256(encoded).hexdigest()}"',
        }
        st["proj3d"] = proj3d
        return proj3d


def get_rag_vector_space() -> dict[str, Any]:
    """返回全量 15,782 节点的三视图 3D 语义向量空间数据（内存缓存，<1ms 响应）。"""
    st = _ensure_loaded()
    p3 = _ensure_3d_projection(st)
    return p3["payload"]


def get_rag_vector_response() -> tuple[bytes, str]:
    projection = _ensure_3d_projection(_ensure_loaded())
    return projection["json_bytes"], projection["etag"]


def get_rag_chunk_detail(chunk_id: int, *, neighbors: int = 8) -> dict[str, Any] | None:
    """读取单个向量节点完整原文，并实时计算真实 256 维语义空间中余弦最相近的 Top-N 近邻节点。"""
    st = _ensure_loaded()
    p3 = _ensure_3d_projection(st)
    X = st["vec"]["X_dense"]
    N = X.shape[0]
    if chunk_id < 0 or chunk_id >= N:
        return None

    k = max(0, min(int(neighbors or 8), 20))
    nbr_ids: list[int] = []
    nbr_sims: dict[int, float] = {}
    if k > 0:
        sims = (X @ X[chunk_id]).ravel()
        sims[chunk_id] = -2.0
        cand = np.argpartition(sims, -k)[-k:]
        cand = cand[np.argsort(-sims[cand])]
        for nid in cand:
            ni = int(nid)
            nbr_ids.append(ni)
            nbr_sims[ni] = round(float(sims[ni]), 4)

    fetch_ids = [chunk_id] + nbr_ids
    ph = ",".join("?" for _ in fetch_ids)
    conn = sqlite3.connect(f"file:{st['db_path']}?mode=ro", uri=True)
    try:
        rows = {
            int(r[0]): r
            for r in conn.execute(
                f"SELECT chunk_id, doc_type, title, title_en, section, source_ref, tags, content FROM rag_chunks WHERE chunk_id IN ({ph})",
                fetch_ids,
            ).fetchall()
        }
    finally:
        conn.close()

    main_r = rows.get(chunk_id)
    if not main_r:
        return None

    def _pos_of(cid: int) -> dict[str, list[float]]:
        return {
            "galaxy": [round(float(p3["coords_galaxy"][cid, 0]), 4), round(float(p3["coords_galaxy"][cid, 1]), 4), round(float(p3["coords_galaxy"][cid, 2]), 4)],
            "semantic": [round(float(p3["coords_semantic"][cid, 0]), 4), round(float(p3["coords_semantic"][cid, 1]), 4), round(float(p3["coords_semantic"][cid, 2]), 4)],
            "sphere": [round(float(p3["coords_sphere"][cid, 0]), 4), round(float(p3["coords_sphere"][cid, 1]), 4), round(float(p3["coords_sphere"][cid, 2]), 4)],
        }

    nbr_list = []
    for ni in nbr_ids:
        nr = rows.get(ni)
        if not nr:
            continue
        nbr_list.append({
            "chunk_id": ni,
            "doc_type": nr[1],
            "doc_type_label": DOC_TYPE_LABELS.get(nr[1], nr[1]),
            "color": DOC_TYPE_COLORS.get(nr[1], "#94A3B8"),
            "title": nr[2],
            "section": nr[4],
            "source_ref": nr[5],
            "cosine_sim": nbr_sims[ni],
            "pos": _pos_of(ni),
        })

    return {
        "chunk_id": chunk_id,
        "doc_type": main_r[1],
        "doc_type_label": DOC_TYPE_LABELS.get(main_r[1], main_r[1]),
        "color": DOC_TYPE_COLORS.get(main_r[1], "#94A3B8"),
        "title": main_r[2],
        "title_en": main_r[3],
        "section": main_r[4],
        "source_ref": main_r[5],
        "tags": main_r[6],
        "content": main_r[7],
        "pos": _pos_of(chunk_id),
        "neighbors": nbr_list,
    }


def build_auto_rag_context(query: str, *, top_k: int = 5, max_chars: int = 2800) -> str:
    """零轮次自动 RAG 预检索注入：为每次对话自动召回最相关的跨源 PoE2 事实依据（<20ms）。"""
    q = (query or "").strip()
    if len(q) < 4 or q in ("你好", "hello", "hi", "在吗", "谢谢", "好的"):
        return ""
    try:
        res = hybrid_rag_search(q, top_k=top_k, diversify=True)
    except Exception:
        return ""
    hits = res.get("results") or []
    if not hits:
        return ""

    parts = [
        f"\n\n## 【本地 Hybrid RAG 自动预检索证据（{res['total_chunks']} 块全库 · {res['elapsed_ms']}ms · 仅供参考，复杂细节仍须调对应精准工具核验）】"
    ]
    used = len(parts[0])
    for i, h in enumerate(hits, 1):
        snippet = (h.get("content") or "").strip()
        if len(snippet) > 650:
            snippet = snippet[:650] + "…"
        block = f"\n### [{i}] ({h['doc_type_label']} · {h['source_ref']} · RRF={h['rrf_score']})\n{snippet}"
        if used + len(block) > max_chars:
            break
        parts.append(block)
        used += len(block)
    return "".join(parts)


def ingest_custom_rag_doc(title: str, content: str, *, filename: str = "", tags: list[str] | None = None) -> dict[str, Any]:
    """写入一篇新的自定义 Markdown 知识文档到 output/rag_docs/ 并立即热重建 Hybrid RAG 索引。"""
    clean_title = (title or "").strip()
    clean_body = (content or "").strip()
    if not clean_title or len(clean_body) < 20:
        raise ValueError("文档标题不能为空，且正文至少需要 20 个字符")
    RAG_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    safe_base = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", (filename or clean_title).strip()).strip("_")[:60] or f"doc_{int(time.time())}"
    if not safe_base.endswith(".md"):
        safe_base += ".md"
    out_path = RAG_DOCS_DIR / safe_base
    tag_line = ", ".join(t.strip() for t in (tags or ["custom"]) if t.strip())
    md_text = (
        f"---\n"
        f"title: {clean_title}\n"
        f"tags: [{tag_line}]\n"
        f"updated: {_dt.datetime.now().strftime('%Y-%m-%d')}\n"
        f"---\n\n"
        f"# {clean_title}\n\n"
        f"{clean_body}\n"
    )
    out_path.write_text(md_text, encoding="utf-8")
    stats = build_rag_index()
    return {"ok": True, "filename": out_path.name, "path": str(out_path), "rag_stats": stats}
