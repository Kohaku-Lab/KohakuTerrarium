"""Shared helpers for the group_* tool modules.

Shared helpers provide caller resolution, JSON-shaped results, and channel-history
serialization for the group tools.
"""

import json
from typing import Any

from kohakuterrarium.modules.tool.base import ToolContext, ToolResult
from kohakuterrarium.terrarium.graph.identity import TargetNotFoundError
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    GroupToolError,
    machine_links,
    resolve_group_context,
    resolve_group_target,
)

HOST_SILENT = "The host does not answer now, so other machines cannot be reached."


def err(message: str) -> ToolResult:
    return ToolResult(error=message)


def ok(payload: dict[str, Any]) -> ToolResult:
    """The result of a call that worked, without the fields that say nothing."""
    said = {key: value for key, value in payload.items() if value not in ("", None)}
    return ToolResult(
        output=json.dumps(said, default=str, ensure_ascii=False), exit_code=0
    )


def missing_channel_error(
    graph: Any, channel: str, *, target_name: str | None = None
) -> ToolResult:
    """Refuse an undeclared channel and name the two ways to reach a member."""
    to = repr(target_name) if target_name else "'<creature name>'"
    then_wire = f" then wire {target_name!r} to it" if target_name else ""
    return err(
        f"channel {channel!r} does not exist in your graph; no channel was created. "
        f"available: {sorted(graph.channels)}. Either create it first with "
        f"group_channel(action='create', channel={channel!r}){then_wire}, or "
        f"message the creature directly by name with group_send(to={to}, message=...)."
    )


def resolve_or_error(
    ctx: ToolContext | None,
    *,
    require_privileged: bool = False,
) -> tuple[GroupContext | None, ToolResult | None]:
    """Resolve the caller's :class:`GroupContext` or return an error
    :class:`ToolResult`. ``require_privileged`` refuses any other caller."""
    try:
        return (
            resolve_group_context(ctx, require_privileged=require_privileged),
            None,
        )
    except GroupToolError as exc:
        return None, err(str(exc))


def resolve_target_or_error(
    gctx: GroupContext, identifier: str
) -> tuple[Any | None, ToolResult | None]:
    """Resolve one caller-graph target while preserving safe resolver errors."""
    try:
        return resolve_group_target(gctx, identifier), None
    except GroupToolError as exc:
        elsewhere = (
            f" {HOST_SILENT}"
            if isinstance(exc.__cause__, TargetNotFoundError)
            and machine_links(gctx.engine, gctx.graph.graph_id)
            else ""
        )
        return None, err(f"{exc}{'.' if elsewhere else ''}{elsewhere}")


def serialize_channel_history(channel: Any, limit: int) -> list[dict[str, Any]]:
    history = list(getattr(channel, "history", []) or [])[-limit:]
    out: list[dict[str, Any]] = []
    for msg in history:
        out.append(
            {
                "message_id": getattr(msg, "message_id", ""),
                "sender": getattr(msg, "sender", ""),
                "content": getattr(msg, "content", ""),
                "reply_to": getattr(msg, "reply_to", None),
            }
        )
    return out
