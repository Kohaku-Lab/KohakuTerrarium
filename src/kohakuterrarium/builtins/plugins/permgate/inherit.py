"""Permgate options a spawned creature runs with: its parent's, made stricter."""

from typing import Any

from kohakuterrarium.utils.tool_names import current_tool_names


def _asks_about(options: dict[str, Any]) -> tuple[set[str] | None, set[str]]:
    """``(gated, allowed)``: tools asked about, ``None`` for all but ``allowed``."""
    gated = set(current_tool_names(options.get("gated_tools") or []))
    allowed = set(current_tool_names(options.get("allowlist") or []))
    return (None if not gated or "*" in gated else gated - allowed), allowed


def child_options(
    parent: dict[str, Any], configured: dict[str, Any] | None
) -> dict[str, Any]:
    """``parent``'s options, asking also where ``configured`` asks.

    ``configured`` is what the child's own config sets, ``None`` when it runs
    no gate. A tool passes unasked only where both let it pass, and the shorter
    ``timeout_s`` counts.
    """
    options = {
        **parent,
        "gated_tools": list(parent.get("gated_tools") or []),
        "allowlist": list(parent.get("allowlist") or []),
    }
    if configured is None:
        return options
    ours, our_allowed = _asks_about(parent)
    theirs, their_allowed = _asks_about(configured)
    gated = ["*"]
    if ours is None and theirs is None:
        allowed = our_allowed & their_allowed
    elif ours is None:
        allowed = our_allowed - theirs
    elif theirs is None:
        allowed = their_allowed - ours
    else:
        # Never empty: an empty ``gated_tools`` asks about every tool.
        listed = set(
            current_tool_names([*parent["gated_tools"], *configured["gated_tools"]])
        )
        gated, allowed = sorted(listed), listed - ours - theirs
    options["gated_tools"] = gated
    options["allowlist"] = sorted(allowed)
    limits = [
        float(value)
        for value in (parent.get("timeout_s"), configured.get("timeout_s"))
        if value is not None
    ]
    options["timeout_s"] = min(limits, default=None)
    if configured.get("surface") in ("modal", "chat"):
        options["surface"] = configured["surface"]
    return options
