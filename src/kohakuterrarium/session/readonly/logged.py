"""Which queued messages the event log of a creature holds, read from its end.

All functions read the file (require blocking).
"""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.session.store.events.carried import is_repeated

# So many messages, or turns, are read that are older than what is looked for could be: a
# clock can be set back.
OLDER_READ = 64
_READ_AT_ONCE = 16


def begins_turn(event: dict[str, Any]) -> bool:
    """Whether a turn began with ``event``, which no other branch has recorded."""
    return event.get("type") == "processing_start" and not is_repeated(event)


def logged_among(
    store: Any, agent: str, ids: Collection[str], *, since: float | None = None
) -> set[str]:
    """Those of ``ids`` whose text the model has from the log of ``agent``.

    ``since`` is a time before which none of them was there; without it the whole log is
    read for one that is not in it. ``user_input`` only shows a message to the user; the
    ``user_message`` behind it may be missing in a copy that another machine did not send
    to its end.
    """
    missing, older = set(ids), 0
    if not missing:
        return set()
    for event in store.iter_events_reversed(agent, jobs=False):
        if event.get("type") != "user_input":
            missing.discard(event.get("pending_id"))
        if since is not None and begins_turn(event):
            older += float(event.get("ts") or 0) < since
        if not missing or older == OLDER_READ:
            break
    return set(ids) - missing


def logged_inputs(store: Any, agent: str, sent: dict[str, float]) -> set[str]:
    """Those of the inputs ``sent``, id and time, that the log of ``agent`` holds as
    messages of the user."""
    missing, oldest, older = set(sent), min(sent.values(), default=0.0), 0
    seqs = store.input_seqs(agent) if sent else []
    while seqs and missing and older < OLDER_READ:
        found = store.get_events_at_seqs(agent, seqs[-_READ_AT_ONCE:])
        del seqs[-_READ_AT_ONCE:]
        missing -= {event.get("pending_id") for event in found.values()}
        older += sum(float(one.get("ts") or 0) < oldest for one in found.values())
    return set(sent) - missing


__all__ = ["OLDER_READ", "begins_turn", "logged_among", "logged_inputs"]
