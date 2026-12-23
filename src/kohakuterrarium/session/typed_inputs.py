"""What was typed to a creature, on disk until its event log holds it.

``state["typed:<agent>"]`` = {taken: ids an input was sent under, waiting: [{id,
content, branch_view?, boot_id, ts}]}. The ``state`` table writes straight to SQLite,
so both survive a killed process: an input that waited for its turn is put back by
the next process, and one that is sent again is known. All functions read and write
the file (require blocking).
"""

import time
from collections.abc import Collection
from typing import Any

import kohakuterrarium.session.run_state as run_state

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
    only those of this process that are ``queued`` or recent stay.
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
        if one["boot_id"] == run_state.BOOT_ID
        and (one["id"] in queued or now - one["ts"] < SURELY_LOGGED)
    ]
    if entry is not None:
        entry = {**entry, "boot_id": run_state.BOOT_ID, "ts": now}
        record["waiting"].append(entry)
    _write(store, agent, record)
    return True


def settle(store: Any, agent: str, input_id: str) -> None:
    """Forget an input that ended or was taken back; not while the server closes."""
    if run_state.is_frozen(store):
        return
    record = _read(store, agent)
    left = [one for one in record["waiting"] if one["id"] != input_id]
    if len(left) != len(record["waiting"]):
        _write(store, agent, {**record, "waiting": left})


def change(store: Any, agent: str, input_id: str, content: Any) -> None:
    """Give an input that waits another content."""
    record = _read(store, agent)
    for one in record["waiting"]:
        if one["id"] == input_id:
            one["content"] = content
            _write(store, agent, record)


def left_waiting(store: Any, agent: str) -> list[dict[str, Any]]:
    """The inputs the last process that hosted ``agent`` took and gave to no turn."""
    boot_id = run_state.read_lifecycle(store).get("boot_id")
    waiting = [
        one for one in _read(store, agent)["waiting"] if one["boot_id"] == boot_id
    ]
    if not waiting:
        return []
    logged = {
        event.get("pending_id")
        for event in store.get_event_fields(agent, frozenset({"pending_id"}))
    }
    return [one for one in waiting if one["id"] not in logged]


__all__ = ["TYPED_PREFIX", "change", "left_waiting", "settle", "take"]
