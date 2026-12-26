"""Shorten the arguments of old native tool calls after a compact splice.

Each tool decides through :meth:`BaseTool.compact_arguments`; a tool that
returns ``None`` (the default) keeps its arguments. Calls in the latest
tool-feedback round are left alone, like stale tool-result elision.
"""

import json
from collections.abc import Sequence
from typing import Any

from kohakuterrarium.core.conversation.elide import (
    _is_tool_feedback,
    elide_after_compact,
    may_elide,
    stale_results,
)
from kohakuterrarium.llm.message import Message, changed
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _parse_arguments(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _latest_round_call_ids(messages: list[Any]) -> set[str]:
    """Tool-call ids answered by the trailing run of tool-feedback messages."""
    ids: set[str] = set()
    tail = len(messages)
    while tail > 0 and _is_tool_feedback(messages[tail - 1]):
        call_id = getattr(messages[tail - 1], "tool_call_id", None)
        if call_id:
            ids.add(call_id)
        tail -= 1
    return ids


def shorter_calls(messages: Sequence[Message], registry: Any) -> dict[int, Message]:
    """The answers whose old calls keep less of their arguments, by their places."""
    keep = _latest_round_call_ids(messages)
    others: dict[int, Message] = {}
    for at, msg in enumerate(messages):
        calls = [
            call if call.get("id") in keep else _shorter_call(call, registry)
            for call in msg.tool_calls or ()
        ]
        if any(new is not old for new, old in zip(calls, msg.tool_calls or ())):
            others[at] = changed(msg, tool_calls=calls)
    return others


def _shorter_call(call: dict[str, Any], registry: Any) -> dict[str, Any]:
    fn = call.get("function") or {}
    raw = fn.get("arguments")
    tool, args = registry.get_tool(fn.get("name") or ""), _parse_arguments(raw)
    if tool is None or args is None:
        return call
    try:
        shorter = tool.compact_arguments(args)
    except Exception as e:
        logger.warning(
            "compact_arguments failed", tool_name=fn.get("name"), error=str(e)
        )
        return call
    if shorter is None or shorter == args:
        return call
    if not isinstance(raw, dict):
        shorter = json.dumps(shorter, ensure_ascii=False)
    return {**call, "function": {**fn, "arguments": shorter}}


def compact_tool_arguments(conversation: Any, registry: Any) -> int:
    """Replace old tool-call arguments with what each tool keeps; return in how many
    answers."""
    if conversation is None or registry is None:
        return 0
    others = shorter_calls(conversation.get_messages(), registry)
    conversation.replace(others)
    if others:
        logger.debug("Old tool-call arguments compacted", answers=len(others))
    return len(others)


def shortened(controller: Any, agent: Any, messages: list[Message]) -> list[Message]:
    """``messages`` as :func:`after_compact` leaves those that stay."""
    if may_elide(controller):
        stubs = stale_results(messages)
        messages = [stubs.get(at, one) for at, one in enumerate(messages)]
    if (registry := getattr(agent, "registry", None)) is not None:
        others = shorter_calls(messages, registry)
        messages = [others.get(at, one) for at, one in enumerate(messages)]
    return messages


def after_compact(controller: Any, agent: Any) -> None:
    """Shrink the live zone a compact splice kept: stale results, then old arguments.

    Compact summarizes the compact zone and leaves recent turns untouched, so
    this is what makes the post-compact prompt drop below the threshold.
    """
    elide_after_compact(controller)
    conversation = getattr(controller, "conversation", None)
    compact_tool_arguments(conversation, getattr(agent, "registry", None))
    renew = getattr(agent, "renew_system_prompt", None)
    if callable(renew):
        renew()
