"""What was typed to a creature, on disk until its event log holds it.

``state["typed:<agent>"]`` = {taken: ids an input was sent under, waiting: [{id,
content, branch_view?, viewing?, way?, listening?, boot_id, ts, unsent?}]}. The ``state`` table writes
straight to SQLite, so both survive a killed process: an input that waited for its turn is put back by
the next process, and one that is sent again is known. An ``unsent`` one stays until
the user sends it or takes it back. All functions read and write the file (require
blocking).
"""

import time
from collections.abc import Collection
from operator import itemgetter
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.session.given_answers import left_answers

TYPED_PREFIX = "typed:"
REMEMBERED = 256
# The event log is on disk well before this many seconds have passed.
SURELY_LOGGED = 30.0


def _read(store: Any, agent: str) -> dict[str, list]:
    value = store.state.get(f"{TYPED_PREFIX}{agent}")
    value = value if isinstance(value, dict) else {}
    return {key: list(value.get(key) or ()) for key in ("taken", "waiting")}


def _write(store: Any, agent: str, record: dict[str, list]) -> None:
    store.state[f"{TYPED_PREFIX}{agent}"] = record


def _without(waiting: list[dict[str, Any]], input_id: str) -> list[dict[str, Any]]:
    return [one for one in waiting if one["id"] != input_id]


def take(
    store: Any,
    agent: str,
    entry: dict[str, Any] | None,
    *,
    sent_as: str = "",
    queued: Collection[str] = (),
) -> bool:
    """Note an input; False when the one ``sent_as`` was taken before.

    ``entry`` is ``None`` for one that is not to be put back. Of the earlier ones
    only those of this process that are ``queued`` or recent stay, and the unsent ones.
    """
    record = _read(store, agent)
    if sent_as:
        if sent_as in record["taken"]:
            return False
        record["taken"] = [*record["taken"], sent_as][-REMEMBERED:]
    now = time.time()
    record["waiting"] = [
        one
        for one in record["waiting"]
        if one.get("unsent")
        or one["boot_id"] == run_state.BOOT_ID
        and (one["id"] in queued or now - one["ts"] < SURELY_LOGGED)
    ]
    if entry is not None:
        record["waiting"] = _without(record["waiting"], entry["id"])
        entry = {**entry, "boot_id": run_state.BOOT_ID, "ts": now}
        record["waiting"].append(entry)
    _write(store, agent, record)
    return True


def _content_of(record: dict[str, list], input_id: str) -> Any:
    return next((o["content"] for o in record["waiting"] if o["id"] == input_id), None)


def settle(store: Any, agent: str, input_id: str) -> Any:
    """Forget an input that ended or was taken back; not while the server closes.

    Returns the content it had, ``None`` when nothing was forgotten.
    """
    if run_state.is_frozen(store):
        return None
    record = _read(store, agent)
    left = _without(record["waiting"], input_id)
    if len(left) != len(record["waiting"]):
        _write(store, agent, {**record, "waiting": left})
    return _content_of(record, input_id)


def leave_unsent(store: Any, agent: str, entry: dict[str, Any]) -> None:
    """Keep an input of an earlier process until the user decides about it."""
    record = _read(store, agent)
    others = _without(record["waiting"], entry["id"])
    record["waiting"] = [*others, {**entry, "unsent": True}]
    _write(store, agent, record)


def change(store: Any, agent: str, input_id: str, content: Any) -> Any:
    """Give an input that waits another content; returns the one it had."""
    record = _read(store, agent)
    before = _content_of(record, input_id)
    for one in record["waiting"]:
        if one["id"] == input_id:
            one["content"] = content
            _write(store, agent, record)
    return before


def left_waiting(store: Any, agent: str) -> list[dict[str, Any]]:
    """What the last process that hosted ``agent`` took and gave to no turn, or left unsent.

    Answers to questions are among it, as :func:`left_answers` reads them. Only a
    server notes that it hosts a session: what came later is of a terminal.
    """
    lifecycle = run_state.read_lifecycle(store)
    owed = lifecycle.get("owed") or lifecycle
    hosted_at = owed.get("hosted_at") or lifecycle.get("updated_at") or 0.0
    waiting = [
        one
        for one in _read(store, agent)["waiting"]
        if one.get("unsent")
        or one["boot_id"] == lifecycle.get("boot_id")
        or one["ts"] > hosted_at
    ]
    logged = logged_ids(store, agent) if waiting else set()
    answers, heard = left_answers(store, agent, float(hosted_at))
    known = logged | heard | {one["id"] for one in answers}
    left = [*(one for one in waiting if one["id"] not in known), *answers]
    return sorted(left, key=itemgetter("ts"))


def logged_ids(store: Any, agent: str) -> set[Any]:
    """The ids of the queued events whose text the model has from the log of ``agent``.

    ``user_input`` only shows a message to the user; the ``user_message`` behind it may be
    missing in a copy that another machine did not send to its end.
    """
    fields = store.get_event_fields(agent, frozenset({"type", "pending_id"}))
    read = (event for event in fields if event.get("type") != "user_input")
    return {event.get("pending_id") for event in read}


__all__ = [
    "TYPED_PREFIX",
    "change",
    "leave_unsent",
    "left_waiting",
    "logged_ids",
    "settle",
    "take",
]
