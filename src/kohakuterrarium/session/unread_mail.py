"""What others than the user sent to a creature, on disk until its event log holds it.

``state["mail:<agent>"]`` = [{id, text, boot_id}]: the messages of creatures and
channels and the triggers that wait for a turn, as the model would read them. A channel
message that is read later has ``later``, ``channel``, ``message_id`` and ``sender`` too.
All functions read and write the file (require blocking).
"""

from collections.abc import Collection, Iterable
from contextlib import nullcontext
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.events import LATER
from kohakuterrarium.core.slips.saved import told_in_slips
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.deferred import deferred

logged_among = deferred("kohakuterrarium.session.readonly.logged:logged_among")

MAIL_PREFIX = "mail:"
# In the meta of a slip: the messages it holds.
TOLD_MAIL = "mail"


def _read(store: Any, agent: str) -> list[dict[str, Any]]:
    return list(store.state.get(f"{MAIL_PREFIX}{agent}") or ())


def with_mail(store: Any) -> set[str]:
    """Every agent for which something waited, also one that had no turn yet."""
    keys = map(key_text, scan_keys(store.state))
    return {
        key.removeprefix(MAIL_PREFIX) for key in keys if key.startswith(MAIL_PREFIX)
    }


def keep(store: Any, agent: str, waiting: list[dict[str, Any]]) -> None:
    """Hold ``waiting`` as all that waits now; not while the server closes.

    What an earlier process left stays until it waits here too or :func:`settle`.
    """
    if run_state.is_frozen(store):
        return
    held, ids = _read(store, agent), {one["id"] for one in waiting}
    earlier = [
        one
        for one in held
        if one["boot_id"] != run_state.BOOT_ID and one["id"] not in ids
    ]
    now = [{**one, "boot_id": run_state.BOOT_ID} for one in waiting]
    # The log says already what is no longer here.
    has_new = not ids <= {one["id"] for one in held}
    with store.at_once() if has_new else nullcontext():
        store.state[f"{MAIL_PREFIX}{agent}"] = [*earlier, *now]


async def until_kept(agent: Any) -> None:
    """Return once all that ``agent`` was sent so far outlasts the end of KT.

    Whoever sent it is told after this. The file is written in order, so that what was
    handed in before is there. Without a session file there is nothing to wait for.
    """
    store = getattr(agent, "session_store", None)
    if store is not None and not store.closed:
        await store.run(store.secure)


def left_unread(store: Any, agent: str, *, later: bool = False) -> list[dict[str, Any]]:
    """What waited when the last process ended and no turn has taken; with ``later``
    only what was to be read later."""
    waiting = [one for one in _read(store, agent) if one.get(LATER) or not later]
    if not waiting:
        return []
    told = told_in_slips(store, agent, TOLD_MAIL)
    waiting = [one for one in waiting if one["id"] not in told]
    since = _listed_since(store, agent, waiting)
    logged = logged_among(store, agent, {one["id"] for one in waiting}, since=since)
    return [one for one in waiting if one["id"] not in logged]


def _listed_since(
    store: Any, agent: str, waiting: list[dict[str, Any]]
) -> float | None:
    """When the process began that ran the last turn of ``agent``, if it listed all of
    ``waiting``; None when an earlier one did, of which nothing is known."""
    ran = run_state.read_run(store, agent) or {}
    listed_all = all(one["boot_id"] == ran.get("boot_id") for one in waiting)
    return ran.get("boot_at") if listed_all else None


def forget_read(store: Any, agent: str, unread: Collection[str]) -> None:
    """Forget what earlier processes listed and the creature has read: all but ``unread``."""
    listed = _read(store, agent)
    left = [
        one
        for one in listed
        if one["boot_id"] == run_state.BOOT_ID or one["id"] in unread
    ]
    if len(left) < len(listed):
        store.state[f"{MAIL_PREFIX}{agent}"] = left


def settle(store: Any, agent: str, ids: Collection[str]) -> None:
    """Forget what the creature was told of."""
    left = [one for one in _read(store, agent) if one["id"] not in ids]
    store.state[f"{MAIL_PREFIX}{agent}"] = left


def carry_later(
    source: Any, dest: Any, agent: str, behind: Iterable[dict[str, Any]]
) -> None:
    """Have the channel messages wait in the fork ``dest`` that waited to be read later at
    the cut. ``behind`` are the events of ``agent`` after it, which may have read some.
    """
    if not dest.channel_ends():
        return
    rows = {one["id"]: one for one in _read(source, agent) if one.get(LATER)}
    for event in behind:
        if event.get("type") == "inbound_message" and event.get(LATER):
            rows[event["pending_id"]] = {
                "id": event["pending_id"],
                "text": render_content_text(event.get("content")),
                LATER: event[LATER],
                "channel": event.get("channel") or "",
                "message_id": event.get("message_id") or "",
                "sender": event.get("from") or "",
            }
    kept = [
        {**row, "boot_id": ""}
        for row in rows.values()
        if dest.find_channel_message(row["channel"], row["message_id"])
    ]
    if kept:
        dest.state[f"{MAIL_PREFIX}{agent}"] = kept


__all__ = [
    "MAIL_PREFIX",
    "carry_later",
    "forget_read",
    "keep",
    "left_unread",
    "settle",
    "until_kept",
    "with_mail",
]
