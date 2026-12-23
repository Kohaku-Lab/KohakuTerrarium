"""List and object arguments of calls written in a text format.

A text format (bracket, xml) carries every value as text. A value whose
schema asks for a list or an object is read as JSON here, so a tool receives
what a native call would give it. Text that is not such JSON stays as it is,
for the tool to answer.
"""

import html
import json
from typing import Any

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.tools.build import tool_parameters
from kohakuterrarium.modules.tool.identity import brings_own_schema
from kohakuterrarium.parsing import DEFAULT_CONTENT_ARG_MAP, ToolCallEvent

_CONTAINERS = {"array": list, "object": dict}
_BODY = "content"


def body_arguments(registry: Registry) -> dict[str, str]:
    """The argument that takes the body of a text call, by tool name.

    Left out are tools that share a built-in name but not that argument.
    """
    return {
        name: argument
        for name, argument in DEFAULT_CONTENT_ARG_MAP.items()
        if not brings_own_schema(registry.get_tool(name))
        or argument in (tool_parameters(registry, name).get("properties") or {})
    }


def decode_tool_call(event: ToolCallEvent, registry: Registry | None) -> ToolCallEvent:
    """``event`` under the tool's current name, its list and object arguments decoded."""
    if registry is None:
        return event
    name, args = registry.current_call(event.name, event.args)
    args = decode_text_arguments(args, tool_parameters(registry, name))
    return ToolCallEvent(name=name, args=args, raw=event.raw)


def decode_text_arguments(
    args: dict[str, Any], schema: dict[str, Any]
) -> dict[str, Any]:
    """Return ``args`` with the text of list and object parameters decoded."""
    properties = schema.get("properties") or {}
    decoded = dict(args)
    for name, spec in properties.items():
        text = decoded.get(name)
        wanted = _container_types(spec)
        if not wanted or not isinstance(text, str):
            continue
        value = _read(text, wanted)
        # JSON over several lines: the lines after the first arrive as the body.
        if value is None and _BODY not in properties and _BODY in decoded:
            value = _read(f"{text}\n{decoded[_BODY]}", wanted)
            if value is not None:
                del decoded[_BODY]
        if value is not None:
            decoded[name] = value
    return decoded


def _container_types(spec: Any) -> tuple[type, ...]:
    """The Python types a parameter takes, empty when it also takes text."""
    names = _type_names(spec)
    if "string" in names:
        return ()
    return tuple(kind for name, kind in _CONTAINERS.items() if name in names)


def _type_names(spec: Any) -> set[str]:
    if not isinstance(spec, dict):
        return set()
    own = spec.get("type") or []
    names = {own} if isinstance(own, str) else set(own)
    for branch in (*spec.get("anyOf", ()), *spec.get("oneOf", ())):
        names |= _type_names(branch)
    return names


def _read(text: str, wanted: tuple[type, ...]) -> list | dict | None:
    # An XML attribute can hold the quotes of JSON only as entities.
    for candidate in (text, html.unescape(text)):
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        return value if isinstance(value, wanted) else None
    return None
