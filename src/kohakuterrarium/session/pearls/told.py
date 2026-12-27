"""Tell a creature with its next message what others changed in its pearls."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from difflib import SequenceMatcher
from typing import Any

from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.core.slips.saved import drop_slips, leave_slip, saved_rows
from kohakuterrarium.session.pearls.book import (
    KeptVersion,
    PearlBook,
    saved_version,
)
from kohakuterrarium.session.pearls.failed import SOURCE as FAILURES
from kohakuterrarium.session.pearls.failed import forget_failure
from kohakuterrarium.session.pearls.record import PICTURES
from kohakuterrarium.session.pearls.texts import changes_between

SOURCE = "canvas"
USER = "the user"
# A longer change is only counted; the creature can read the new version.
MAX_SHOWN_CHANGE = 1500
# Whose waiting notes about a pearl its deletion replaces.
NOTED_BY = frozenset({SOURCE, FAILURES})


async def tell_change(
    agent: Any,
    book: PearlBook,
    before: KeptVersion,
    now: KeptVersion,
    by: str = USER,
) -> None:
    """Note that ``by``, the user or another creature, made ``now`` from ``before``.

    A pearl changed again while its note still waits has one note, from the version
    the creature knows; brought back to that one, it has none. Nobody is woken.
    """
    forget_failure(agent, now.pearl_id)
    waiting = agent.waiting_slip(SOURCE, now.pearl_id)
    changed_by = [by]
    if waiting is not None:
        changed_by = [*(waiting.meta.get("by") or [USER]), by]
        first = await book.version(now.pearl_id, waiting.meta.get("from"))
        before = first or before
    if is_same(before, now):
        if waiting is not None:
            agent.withdraw_slip(waiting.id)
        return
    slip = change_slip(before, now, changed_by)
    agent.add_slip(
        slip.text,
        source=slip.source,
        key=slip.key,
        in_summary=True,
        meta=slip.meta,
        lasting=True,
    )


def leave_change(
    store: Any,
    agent: str,
    before: KeptVersion,
    now: KeptVersion,
    pair: tuple[int, int] | None,
    by: str = USER,
) -> None:
    """:func:`tell_change` for a creature that does not run (requires blocking).

    ``pair`` is the turn and branch of the change.
    """
    pearl_id, changed_by = now.pearl_id, [by]
    for row in saved_rows(store, agent):
        if (row.get("source"), row.get("key")) == (SOURCE, pearl_id):
            meta = row.get("meta") or {}
            changed_by = [*(meta.get("by") or [USER]), by]
            before = saved_version(store, agent, pearl_id, meta.get("from")) or before
    if is_same(before, now):
        drop_slips(store, agent, pearl_id, NOTED_BY)
        return
    slip = replace(change_slip(before, now, changed_by), pair=pair)
    leave_slip(store, agent, slip, instead_of=NOTED_BY)


def tell_deletion(agent: Any, record: dict[str, Any]) -> None:
    """Note that the user deleted a pearl, on whichever branch the chat goes on."""
    add_note(agent, deletion_slip(record))


def add_note(agent: Any, slip: Slip) -> None:
    """Let ``slip`` about a pearl wait for a running creature, on any branch."""
    forget_failure(agent, slip.key)
    agent.add_slip(
        slip.text,
        source=slip.source,
        key=slip.key,
        in_summary=True,
        meta=slip.meta,
        lasting=True,
        any_branch=True,
    )


def deletion_slip(record: dict[str, Any]) -> Slip:
    """What the creature reads about a deleted pearl."""
    pearl_id = record["pearl_id"]
    named = f'{record["kind"]} {pearl_id} "{record["title"]}"'
    return Slip(
        text=f"[canvas] The user deleted {named}",
        source=SOURCE,
        key=pearl_id,
        in_summary=True,
        meta={"deleted": True},
        lasting=True,
    )


def tell_return(agent: Any, record: dict[str, Any]) -> None:
    """Note that a deleted pearl is back; of a deletion it never read, nothing is said."""
    waiting = agent.waiting_slip(SOURCE, record["pearl_id"])
    if waiting is not None and waiting.meta.get("deleted"):
        agent.withdraw_slip(waiting.id)
    else:
        add_note(agent, return_slip(record))


def return_slip(record: dict[str, Any]) -> Slip:
    """What the creature reads about a pearl that is back."""
    pearl_id = record["pearl_id"]
    named = f'{record["kind"]} {pearl_id} "{record["title"]}"'
    return Slip(
        text=f"[canvas] The user brought back {named}, which they had deleted",
        source=SOURCE,
        key=pearl_id,
        in_summary=True,
        lasting=True,
    )


def tells_deletion(slip: Mapping[str, Any]) -> bool:
    """Whether a kept slip, or the event of a read one, is about a deleted pearl."""
    return slip.get("source") == SOURCE and bool(
        (slip.get("meta") or {}).get("deleted")
    )


def change_slip(
    before: KeptVersion, now: KeptVersion, changed_by: Sequence[str]
) -> Slip:
    """What the creature reads of what ``changed_by`` made of ``before``."""
    by = list(dict.fromkeys(changed_by))
    return Slip(
        text=change_note(before, now, " and ".join(by)),
        source=SOURCE,
        key=now.pearl_id,
        in_summary=True,
        meta={"from": before.number, "to": now.number, "by": by},
        lasting=True,
    )


def change_note(before: KeptVersion, now: KeptVersion, by: str = USER) -> str:
    """What the creature reads about a change of one pearl ``by`` somebody else."""
    who = f"The {by[4:]}" if by.startswith(USER) else by
    said = f'[canvas] {who} changed {now.kind} {now.pearl_id} "{now.title}"'
    said += f": version {before.number} -> version {now.number}"
    if before.title != now.title:
        said += f', renamed from "{before.title}"'
    if now.kind in PICTURES or before.content == now.content:
        return said + ("" if before.data == now.data else ", with other data")
    added, removed = _line_counts(before.text, now.text)
    said += f" (+{added} -{removed} lines)"
    changes = changes_between(before.text, now.text)
    if len(changes) <= MAX_SHOWN_CHANGE:
        return f"{said}\n{changes}"
    return f"{said}; read it before you change it"


def is_same(before: KeptVersion, now: KeptVersion) -> bool:
    """Whether there is nothing to tell of the way from ``before`` to ``now``."""
    return (before.title, before.content, before.data) == (
        now.title,
        now.content,
        now.data,
    )


def _line_counts(before: str, now: str) -> tuple[int, int]:
    """How many lines were added and removed."""
    added = removed = 0
    matcher = SequenceMatcher(None, before.splitlines(), now.splitlines(), False)
    for tag, a, b, c, d in matcher.get_opcodes():
        if tag != "equal":
            removed += b - a
            added += d - c
    return added, removed


__all__ = [
    "NOTED_BY",
    "add_note",
    "change_note",
    "deletion_slip",
    "is_same",
    "leave_change",
    "return_slip",
    "tell_change",
    "tell_deletion",
    "tell_return",
    "tells_deletion",
]
