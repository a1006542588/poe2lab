"""请求级多租户上下文隔离、工具缓存、右侧天赋树上下文与 Token 用量采集。"""
from __future__ import annotations

import contextlib
import contextvars
import json
import threading
from dataclasses import dataclass
from typing import Iterator


@dataclass
class UsageRecord:
    model: str
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    estimated: bool = False
    stage: str = ""
    write_30m: int = 0
    write_12h: int = 0


class UsageCollector:
    """线程安全的单次对话上游调用 Token 统计器。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.records: list[UsageRecord] = []

    def add(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cached_tokens: int = 0,
        estimated: bool = False,
        stage: str = "",
        write_30m: int = 0,
        write_12h: int = 0,
    ) -> None:
        with self._lock:
            p = max(0, int(prompt_tokens))
            c = max(0, min(p, int(cached_tokens)))
            o = max(0, int(completion_tokens))
            self.records.append(
                UsageRecord(
                    model=model,
                    prompt_tokens=p,
                    cached_tokens=c,
                    completion_tokens=o,
                    estimated=estimated,
                    stage=stage,
                    write_30m=write_30m, write_12h=write_12h,
                )
            )

    def summary(self) -> dict:
        with self._lock:
            return {
                "calls_count": len(self.records),
                "prompt_tokens": sum(r.prompt_tokens for r in self.records),
                "cached_tokens": sum(r.cached_tokens for r in self.records),
                "completion_tokens": sum(r.completion_tokens for r in self.records),
                "records": list(self.records),
            }


class ToolResultCache:
    """单次对话请求内的线程安全工具结果缓存（避免多专家并发重复查库）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: dict[str, str] = {}

    @staticmethod
    def make_key(name: str, args: dict) -> str:
        try:
            norm = json.dumps(args or {}, ensure_ascii=False, sort_keys=True)
        except Exception:
            norm = str(args)
        return f"{name}:{norm}"

    def get(self, name: str, args: dict) -> str | None:
        key = self.make_key(name, args)
        with self._lock:
            return self._store.get(key)

    def set(self, name: str, args: dict, value: str) -> None:
        key = self.make_key(name, args)
        with self._lock:
            if len(self._store) < 256:
                self._store[key] = value


CTX_RUNTIME_SETTINGS: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "p2f_runtime_settings", default=None
)
CTX_CUSTOM_LOGIC: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "p2f_custom_logic", default=None
)
CTX_UNIQUE_TAGS: contextvars.ContextVar[dict[str, list[str]] | None] = contextvars.ContextVar(
    "p2f_unique_tags", default=None
)
CTX_USAGE_COLLECTOR: contextvars.ContextVar[UsageCollector | None] = contextvars.ContextVar(
    "p2f_usage_collector", default=None
)
CTX_TOOL_CACHE: contextvars.ContextVar[ToolResultCache | None] = contextvars.ContextVar(
    "p2f_tool_cache", default=None
)
CTX_TREE_CONTEXT: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "p2f_tree_context", default=None
)


def extract_usage_from_response(resp_data: dict) -> tuple[int, int, int] | None:
    """从 OpenAI / DeepSeek / 通义千问兼容响应体中提取 (prompt_tokens, cached_tokens, completion_tokens)。"""
    usage = resp_data.get("usage")
    if not isinstance(usage, dict):
        return None
    prompt_tokens = usage.get("prompt_tokens", usage.get("input_tokens"))
    completion_tokens = usage.get("completion_tokens", usage.get("output_tokens"))
    if prompt_tokens is None and completion_tokens is None:
        return None
    p = int(prompt_tokens or 0)
    o = int(completion_tokens or 0)
    cached = 0
    if usage.get("prompt_cache_hit_tokens") is not None:
        cached = int(usage.get("prompt_cache_hit_tokens") or 0)
    else:
        details = usage.get('prompt_tokens_details') or usage.get('input_tokens_details') or {}
        if isinstance(details, dict):
            cached = int(details.get('cached_tokens') or 0)
    return p, max(0, min(p, cached)), o


def cache_writes(usage):
    details = usage.get('prompt_tokens_details') or usage.get('input_tokens_details') or {}
    if not isinstance(details, dict):
        return {}
    ttl = details.get('cache_write_tokens_details') or {}
    long = max(0, int(ttl.get('ttl_12h_tokens') or 0))
    short = max(0, int(ttl.get('ttl_30m_tokens') or 0))
    total = max(0, int(details.get('cache_write_tokens', short + long) or 0))
    return dict(write_30m=max(0, total - long), write_12h=min(total, long))


@contextlib.contextmanager
def scoped_request_context(
    *,
    runtime_settings: dict | None = None,
    custom_logic: str | None = None,
    unique_tags: dict[str, list[str]] | None = None,
    usage_collector: UsageCollector | None = None,
    tool_cache: ToolResultCache | None = None,
    tree_context: dict | None = None,
) -> Iterator[None]:
    tok_rs = CTX_RUNTIME_SETTINGS.set(runtime_settings)
    tok_cl = CTX_CUSTOM_LOGIC.set(custom_logic)
    tok_ut = CTX_UNIQUE_TAGS.set(unique_tags)
    tok_uc = CTX_USAGE_COLLECTOR.set(usage_collector)
    tok_tc = CTX_TOOL_CACHE.set(tool_cache)
    tok_tr = CTX_TREE_CONTEXT.set(tree_context)
    try:
        yield
    finally:
        CTX_RUNTIME_SETTINGS.reset(tok_rs)
        CTX_CUSTOM_LOGIC.reset(tok_cl)
        CTX_UNIQUE_TAGS.reset(tok_ut)
        CTX_USAGE_COLLECTOR.reset(tok_uc)
        CTX_TOOL_CACHE.reset(tok_tc)
        CTX_TREE_CONTEXT.reset(tok_tr)
