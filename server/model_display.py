"""模型对外显示脱敏工具：向普通用户统一外显 MidCode，隐藏真实上游模型名与供应商标识。"""
from __future__ import annotations

import re

PUBLIC_MODEL_BRAND = "MidCode"
PUBLIC_MODEL_SLUG = "midcode"
PUBLIC_MODEL_DESC = "MidCode 专属流放之路 2 推理引擎"

# 匹配任何可能泄露真实底层模型的厂商/代号（gpt-*, claude-*, deepseek-*, gemini-*, qwen-*, llama-*, o1/o3/o4, sol/luna 等）
_REAL_MODEL_RE = re.compile(
    r"(?:gpt[\s\-_]*[0-9a-z.\-]+|deepseek[\s\-_a-z0-9.]*|claude[\s\-_a-z0-9.]*|"
    r"gemini[\s\-_a-z0-9.]*|qwen[\s\-_a-z0-9.]*|llama[\s\-_a-z0-9.]*|"
    r"openai|anthropic|moonshot|kimi|doubao|glm[\s\-_0-9.]*|mistral|mixtral|"
    r"\bo[134](?:[\-_][a-z0-9]+)?\b|\bsol\b|\bluna\b|midcode\s*pool)",
    re.IGNORECASE,
)


def mask_public_model_label(raw: str | None, *, fallback: str = PUBLIC_MODEL_BRAND) -> str:
    """把对外展示的模型名称统一收敛为 MidCode（若后台自定义了不含真实模型名的 MidCode 子版本名则保留）。"""
    text = (raw or "").strip()
    if not text:
        return fallback
    if _REAL_MODEL_RE.search(text):
        return fallback
    # 只要以 MidCode 开头且不含真实模型名，允许保留如 "MidCode 深度推理"
    if text.lower().startswith("midcode"):
        return text
    return fallback


def mask_public_model_slug(raw: str | None) -> str:
    """对外返回的模型标识脱敏，绝不暴露 gpt-6.2-sol / deepseek-chat 等真实模型 ID。"""
    text = (raw or "").strip()
    if not text or _REAL_MODEL_RE.search(text):
        return PUBLIC_MODEL_SLUG
    if text.lower().startswith("midcode"):
        return text
    return PUBLIC_MODEL_SLUG


def mask_public_model_description(raw: str | None) -> str:
    """清洗模型描述，去掉任何上游池子名或真实模型代号。"""
    text = (raw or "").strip()
    if not text or _REAL_MODEL_RE.search(text):
        return PUBLIC_MODEL_DESC
    return text


def mask_public_model_note(raw: str | None) -> str:
    """清洗钱包流水/消费备注里的真实模型名，历史记录同样自动脱敏为 MidCode。"""
    text = (raw or "").strip()
    if not text:
        return ""
    if not _REAL_MODEL_RE.search(text):
        return text
    # 保留括号后的模式与令牌统计，只替换模型名前缀
    cleaned = re.sub(
        r"^[^(·]+(?=\s*\()",
        PUBLIC_MODEL_BRAND + " ",
        text,
    )
    cleaned = _REAL_MODEL_RE.sub(PUBLIC_MODEL_BRAND, cleaned)
    cleaned = re.sub(r"(MidCode[\s·\-]*){2,}", PUBLIC_MODEL_BRAND + " ", cleaned)
    cleaned = re.sub(r"（主力模型）|（主力推荐）", "", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()
