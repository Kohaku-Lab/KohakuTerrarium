"""Whether sessions a person watches ask before they change something.

The choice is stored as the ``permgate`` entry of the new-session defaults, so
Settings shows it and can change it. It is marked for watched sessions: a script
or a scheduled run has nobody who could answer.
"""

from typing import Any

from kohakuterrarium.studio.identity.module_defaults import (
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.studio.setup import state
from kohakuterrarium.utils.saved_sessions import any_saved_session

GATE = "permgate"
# Tools that only read, talk to the user or the group, or keep notes.
UNASKED = (
    "adjust_view",
    "ask_user",
    "glob",
    "grep",
    "group_send",
    "group_status",
    "info",
    "mcp_list",
    "notebook_read",
    "notes",
    "read",
    "scratchpad",
    "search_memory",
    "send_channel",
    "send_message",
    "show_app",
    "show_card",
    "skill",
    "stop_task",
    "tree",
    "web_fetch",
    "web_search",
)


def decide() -> bool:
    """Whether watched sessions ask; settled once, on the first call.

    A new install asks. One that has saved sessions or its own setting for the
    gate keeps what it has.
    """
    if not state.load().approvals:
        if _configured():
            state.update(approvals="own")
        else:
            choose(True)
    return asks()


def asks() -> bool:
    """What :func:`decide` answers, without settling it."""
    if state.load().approvals or _configured():
        return bool(_entry().get("enabled"))
    return True


def choose(ask: bool) -> None:
    """Turn asking on or off for the sessions that start from now on."""
    options: dict[str, Any] = {}
    if ask and not _entry().get("options"):
        options = {"gated_tools": [], "allowlist": list(UNASKED)}
    patch_defaults("plugin", GATE, options, enabled=ask, watched_only=ask)
    state.update(approvals="ask" if ask else "free")


def gate_defaults() -> dict[str, Any]:
    """The new-session defaults with nothing but the gate, for a watched session."""
    decide()
    entry = _entry()
    return {"plugin": {GATE: entry}} if entry else {}


def _configured() -> bool:
    return bool(_entry()) or any_saved_session()


def _entry() -> dict[str, Any]:
    return load_defaults(watched=True).get("plugin", {}).get(GATE, {})


__all__ = ["GATE", "UNASKED", "asks", "choose", "decide", "gate_defaults"]
