"""Responses-API tool wire fields: function tools and replay declarations."""

import re
from typing import Any

from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.modules.tool.request_replay import validate_request_replay

_GPT_RE = re.compile(r"^gpt-(\d+)(?:\.(\d+))?")


def function_tool(schema: ToolSchema) -> dict[str, Any]:
    """Build the non-strict Responses-API function tool for a framework tool schema.

    ``strict`` is sent explicitly because the API's default is true.
    """
    return {
        "type": "function",
        "name": schema.name,
        "description": schema.description,
        "parameters": schema.parameters,
        "strict": False,
    }


def added_tools_item(schemas: list[ToolSchema]) -> dict[str, Any]:
    """The input item that gives the model ``schemas`` from its place on."""
    return {
        "type": "additional_tools",
        "role": "developer",
        "tools": [function_tool(schema) for schema in schemas],
    }


def model_takes_added_tools(model: str | None) -> bool:
    """Whether an OpenAI model takes tools within its input: GPT-5.4 and later."""
    match = _GPT_RE.search((model or "").lower())
    return bool(match) and (int(match[1]), int(match[2] or 0)) >= (5, 4)


def prepare_request_tools(body: dict) -> tuple[dict, list[str]]:
    """Copy the final tool list, strip replay metadata, and identify blockers."""
    body = dict(body)
    blocked = []
    if body.get("tools") is None:
        return body, blocked
    tools = []
    for tool in body["tools"]:
        if isinstance(tool, dict):
            tool = dict(tool)
            policy = validate_request_replay(tool.pop("request_replay", "allow"))
            if policy == "forbid" and tool.get("type") != "function":
                blocked.append(str(tool.get("name") or tool.get("type") or "unknown"))
        tools.append(tool)
    body["tools"] = tools
    return body, blocked
