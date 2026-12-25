"""The question that a machine was answering when its session went on elsewhere."""

from collections.abc import Collection
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.file_note import ANSWERING
from kohakuterrarium.session.machines.holder import is_of_worker
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.run_state import (
    LIFECYCLE_KEY,
    STOP_USER,
    read_lifecycle,
    stop_reason,
)
from kohakuterrarium.session.store.inherited.begun import BUDDED
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What comes before a bud was the question of another one.
_ENDS = frozenset({"processing_end", "processing_error", "context_cleared", BUDDED})


def cut_short(
    path: str | Path, node: str, connected: Collection[str] = ()
) -> dict[str, Any]:
    """The worker that may have been answering in a saved session ``node`` resumes now.

    Its ``machine``, and whether an answer may still come (``waits``) as it is not
    ``connected``. Empty when there is none, when the user had closed the session, or
    when the file cannot be read. Reads the file.
    """
    try:
        meta = read_session_meta(path, keys=("on_node", LIFECYCLE_KEY))
    except Exception as exc:
        logger.warning("machine of a session not read", path=str(path), error=str(exc))
        return {}
    if not is_of_worker(meta) or meta["on_node"] == node:
        return {}
    if stop_reason(read_lifecycle(meta)) == STOP_USER:
        return {}
    return {"machine": meta["on_node"], "waits": meta["on_node"] not in connected}


def note_unanswered(store: Any, *, machine: str, waits: bool) -> list[str]:
    """Note with each creature the question it was ``cut_short`` at; which ones had one."""
    agents = store.meta.get("agents") or store.discover_agents_from_events()
    noted = []
    for agent in agents:
        if (asked := _open_question(store, agent)) is None:
            continue
        turn, branch = asked
        add_file_note(
            store,
            ANSWERING,
            agent=agent,
            machine=machine,
            turn=turn,
            branch=branch,
            waits=waits,
        )
        noted.append(agent)
    return noted


def _open_question(store: Any, agent: str) -> tuple[int, int] | None:
    """Turn and branch of the user's message whose turn has no end in the log.

    None too when a note names who was answering it already.
    """
    turn = None
    for row in store.iter_events_reversed(agent):
        if row.get("type") in _ENDS or row.get("kind") == ANSWERING:
            return None
        if turn is None and type(row.get("turn_index")) is int:
            turn = row["turn_index"]
        if turn is not None and row.get("turn_index") not in (turn, None):
            return None
        if row.get("type") == "user_message" and type(row.get("branch_id")) is int:
            return turn, row["branch_id"]
    return None


__all__ = ["cut_short", "note_unanswered"]
