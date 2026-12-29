"""How a creature anywhere in KT writes to a manager: a Gem, or an agent outside KT."""

from collections.abc import Sequence
from typing import Any, Protocol
from weakref import WeakKeyDictionary

from kohakuterrarium.studio.manage.targets import members, running, session_name
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.terrarium.tools.hooks import register_outside

LETTER_CHARS = 20000


class Reader(Protocol):
    """A manager that can be written to by its name."""

    @property
    def name(self) -> str: ...

    @property
    def creature_id(self) -> str:
        """The creature of KT that it is; empty for an agent from outside."""

    @property
    def id(self) -> str: ...

    @property
    def look(self) -> str:
        """The id of its picture; empty for one that has none."""

    def hear(self, entry: dict[str, Any]) -> None:
        """Take in one piece of news."""

    def calls(self) -> list[dict[str, Any]]:
        """What became of the messages that called it into a room: ``message``,
        ``channel``, the ``path`` of the session, and as ``state``: ``waits`` (it comes
        at once), ``works``, ``model`` (that does not answer; asked again ``at``),
        ``failed`` (``trouble``; it tries again ``at``), ``later`` (it reads it ``at``),
        ``away`` (it is not connected), ``silent``, ``stopped``, or ``held`` (its answer
        waits for ``machines``)."""


class House(Protocol):
    """Where managers of one kind and one engine live."""

    kind: str
    service: Any

    def living(self) -> Sequence[Reader]:
        """Those who can be written to now."""


_houses: "WeakKeyDictionary[Any, list[House]]" = WeakKeyDictionary()


def register(engine: Any, house: House) -> None:
    """The managers of ``house`` can be written to by the creatures of ``engine``."""
    houses = _houses.setdefault(engine, [])
    if house not in houses:
        houses.append(house)
    register_outside(names, deliver)


def unregister(engine: Any, house: House) -> None:
    houses = _houses.get(engine, [])
    if house in houses:
        houses.remove(house)


def house(engine: Any, kind: str) -> Any:
    """Where the managers of ``kind`` live in ``engine``, or None."""
    return next((h for h in _houses.get(engine, ()) if h.kind == kind), None)


def _readers(engine: Any) -> list[tuple[House, Reader]]:
    return [(h, reader) for h in _houses.get(engine, ()) for reader in h.living()]


def names(engine: Any) -> list[str]:
    """Who can be written to from any graph of ``engine``."""
    return [reader.name for _house, reader in _readers(engine)]


def manager_of(engine: Any, creature_id: str) -> str:
    """The name of the manager whose creature this is; empty for every other one."""
    for _house, reader in _readers(engine):
        if creature_id and reader.creature_id == creature_id:
            return reader.name
    return ""


def deliver(engine: Any, sender: Any, name: str, message: Any) -> bool:
    """Hand a message to the manager ``name``, which wakes it; whether there is one.

    A name that somebody in the group of ``sender`` has is never meant for a manager.
    """
    wanted = name.casefold()
    found = [e for e in _readers(engine) if e[1].name.casefold() == wanted]
    if not found:
        return False
    house, _reader = found[0]
    if any(
        name in creature_name_aliases(creature)
        for creature in members(house.service, sender.graph_id)
    ):
        return False
    store = engine._session_stores.get(sender.graph_id)
    entry = {
        "session": session_name(house.service, sender.graph_id),
        "title": running(house.service).get(sender.graph_id, ""),
        "path": str(store.path) if store is not None else "",
        "creature": sender.name,
        "text": str(message),
    }
    return hand_over(engine, name, entry)


def hand_over(engine: Any, name: str, entry: dict[str, Any]) -> bool:
    """Hand a letter with its sender to the manager ``name``; whether there is one."""
    for _house, reader in _readers(engine):
        if reader.name.casefold() == name.casefold():
            text = entry["text"][:LETTER_CHARS]
            reader.hear({"kind": "message", "wake": True, **entry, "text": text})
            return True
    return False


def write(engine: Any, name: str, sender: str, text: str) -> bool:
    """Hand the words of the manager ``sender`` to another one; whether there is one."""
    if name.casefold() == sender.casefold():
        return False
    entry = {"session": "", "title": "", "path": "", "creature": sender, "text": text}
    return hand_over(engine, name, {**entry, "manager": True})


__all__ = [
    "House",
    "Reader",
    "deliver",
    "hand_over",
    "manager_of",
    "names",
    "register",
    "unregister",
    "write",
]
