"""Validate model-generated calls against the actual tools offered in this turn."""
from __future__ import annotations

import json


def _valid_value(value, schema: dict) -> bool:
    kind = schema.get("type")
    if kind == "array":
        return isinstance(value, list) and all(_valid_value(item, schema.get("items", {})) for item in value)
    if kind == "object":
        if not isinstance(value, dict) or any(k not in value for k in schema.get("required", [])):
            return False
        props = schema.get("properties")
        return props is None or all(k in props and _valid_value(v, props[k]) for k, v in value.items())
    types = {"string": (str,), "boolean": (bool,), "integer": (int,), "number": (int, float)}
    return kind not in types or type(value) in types[kind]


class ToolCalls:
    def __init__(self, tools: list, scope: str = ""):
        self.schemas = {t["function"]["name"]: t["function"]["parameters"] for t in tools}
        self.scope = scope
        self.seen = set()

    def accept(self, call: dict, messages: list) -> tuple[str, dict] | None:
        """即使调用被拒，也补齐工具回复，允许模型更正参数后重试。"""
        def reject(reason: str):
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps({"error": reason}, ensure_ascii=False)})

        fn = call.get("function") or {}
        name = fn.get("name")
        if not isinstance(name, str) or name not in self.schemas:
            return reject("本轮未开放此工具，请使用提供的工具列表。")
        try:
            args = json.loads(fn.get("arguments", "{}"))
        except (ValueError, TypeError):
            args = None
        if not isinstance(args, dict):
            return reject("参数必须为 JSON 对象，请修正后重试。")
        if name == "search_mechanism" and self.scope:
            args["scope"] = self.scope
        schema = self.schemas[name]
        missing = [k for k in schema.get("required", []) if k not in args]
        if missing:
            return reject("缺少必要参数：" + "、".join(missing))
        if not _valid_value(args, schema):
            return reject("字段名或参数类型不符合工具定义，请核对后重试。")
        sig = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if sig in self.seen:
            return reject("相同查询已执行，请使用已有结果或更换检索条件。")
        self.seen.add(sig)
        return name, args


FINAL_INSTRUCTION = (
    "请停止调用工具，基于已取得的证据作答。区分实查数据与条件推算；零命中、报错或缺少角色数据时，"
    "明确哪些结论无法确认，给出最需要补充的信息，不编造数值。若指定 JSON 等格式，请严格遵守。"
)
