"""Change a pearl of a creature that does not run, in the file of its session.

The creature finds the change when it runs again, and reads of it with its next message.
"""

import asyncio
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.builtins.tools.canvas.page import page_fallback, page_spec
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.widgets.service import state_fits
from kohakuterrarium.session.pearls.book import KeptVersion, saved_version
from kohakuterrarium.session.pearls.deletion import return_saved_pearl
from kohakuterrarium.session.pearls.own import (
    OwnVersion,
    changed_version,
    restored_version,
)
from kohakuterrarium.session.pearls.read import (
    last_place,
    pearl_lists,
    shown_pearls,
)
from kohakuterrarium.session.pearls.record import EVENT_TYPE
from kohakuterrarium.session.pearls.told import USER, leave_change
from kohakuterrarium.session.pearls.written import write_out

_LOCKS: WeakKeyDictionary[Any, asyncio.Lock] = WeakKeyDictionary()


class SavedBook:
    """The pearls of a creature that left a running session, for another that changes one.

    It is used as a :class:`~kohakuterrarium.session.pearls.book.PearlBook` is.
    """

    def __init__(self, store: Any, creature: str) -> None:
        self.store = store
        self.creature = creature
        self.lock = _LOCKS.setdefault(store, asyncio.Lock())

    async def version(
        self, pearl_id: str, number: int | None = None
    ) -> KeptVersion | None:
        """The newest version of a pearl, or the one with ``number``."""
        return await self.store.run(
            saved_version, self.store, self.creature, pearl_id, number
        )

    async def add(self, version: dict[str, Any], content: bytes) -> KeptVersion:
        """Record ``version`` and return it as the pearl's newest one."""
        made = OwnVersion(version, content)
        await self.store.run(_record, self.store, self.creature, made)
        return await self.version(version["pearl_id"])

    async def leave_change(
        self, before: KeptVersion, now: KeptVersion, by: str
    ) -> None:
        """Note the change ``by`` another for the creature, should it come back."""
        await self.store.run(_leave, self.store, self.creature, before, now, by)


def change_saved_pearl(
    store: Any, agent: str, pearl_id: str, do: str, what: dict[str, Any]
) -> dict[str, Any]:
    """``save``, ``restore`` or set the ``state`` of a pearl (requires blocking).

    Returns the pearls of ``agent`` once the file has the change. ``what`` is as for a
    running creature.
    """
    match do:
        case "save":
            newest = saved_version(store, agent, pearl_id)
            made = changed_version(store, agent, newest, **what)
            if made is not None:
                _add(store, agent, newest, made)
        case "restore" if return_saved_pearl(store, agent, pearl_id, **what):
            pass
        case "restore":
            newest = saved_version(store, agent, pearl_id)
            made = restored_version(store, agent, newest, pearl_id, **what)
            _add(store, agent, newest, made)
        case "state":
            _set_state(store, agent, pearl_id, **what)
        case _:
            raise InvalidRequestError(f"This needs a running session: {do}")
    write_out(store)
    return pearl_lists(store, agent)


def _add(store: Any, agent: str, newest: KeptVersion | None, made: OwnVersion) -> None:
    pearl_id = made.record["pearl_id"]
    _record(store, agent, made)
    write_out(store)
    now = saved_version(store, agent, pearl_id)
    if newest is not None and now is not None:
        _leave(store, agent, newest, now)


def _leave(
    store: Any, agent: str, before: KeptVersion, now: KeptVersion, by: str = USER
) -> None:
    place = last_place(store, agent)
    pair = (place["turn_index"], place["branch_id"]) if place else None
    leave_change(store, agent, before, now, pair, by)


def _record(store: Any, agent: str, made: OwnVersion) -> None:
    record, place = made.record, last_place(store, agent)
    pearl_id = record["pearl_id"]
    store.append_event(agent, EVENT_TYPE, record, **place)
    if record["kind"] == "page":
        hosts = tuple(record["allowed_hosts"])
        html = made.content.decode("utf-8")
        patch = {
            "spec": page_spec(html, store, record["artifact"], record["data"], hosts),
            "title": record["title"],
            "fallback": page_fallback(record["title"]),
        }
        shown = {"widget_id": pearl_id, "patch": patch}
        store.append_event(agent, "widget_update", shown, **place)


def _set_state(store: Any, agent: str, pearl_id: str, state: dict[str, Any]) -> None:
    """Merge ``state`` into what a page keeps, on every branch."""
    pearls = {pearl["pearl_id"]: pearl for pearl in shown_pearls(store, agent)}
    page = pearls.get(pearl_id)
    if page is None or page["kind"] != "page":
        raise NotFoundError("This page is not in the session.")
    merged = {**page["state"], **state}
    if not state_fits(merged):
        raise InvalidRequestError("A page cannot keep that much.")
    if merged != page["state"]:
        kept = {"widget_id": pearl_id, "state": merged}
        store.append_event(agent, "widget_state", kept)


__all__ = ["SavedBook", "change_saved_pearl"]
