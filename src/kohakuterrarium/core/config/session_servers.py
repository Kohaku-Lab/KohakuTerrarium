"""The MCP servers that every creature of one graph has, those that join it later too.

They are saved with each creature, as marked entries of its config: so its session file
keeps their secrets out, a stranger's file asks before one is started, and a copy or a
split session has them. The board is what the creatures of a graph agree on.
"""

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.config.creature_servers import (
    ADDED,
    GONE,
    SESSION,
    SHARED_AT,
    SHARED_ID,
    of_session,
    plain,
)
from kohakuterrarium.errors import NotFoundError

Entry = dict[str, Any]


@dataclass(frozen=True, slots=True)
class ServersHost:
    """``agents`` are the creatures of the graph here; ``changed`` is called after a
    change made here."""

    agents: Callable[[], list[Any]]
    changed: Callable[[], None]


class SessionServers:
    """The newest entry of every server of a graph, also of those that are gone."""

    def __init__(self) -> None:
        self._entries: dict[str, Entry] = {}
        self.host: ServersHost | None = None

    def rows(self) -> list[Entry]:
        """Everything another board needs to :meth:`join` this one."""
        return list(self._entries.values())

    def put(self, entry: Entry) -> None:
        """Give every creature of the graph a server; it replaces one of its name."""
        off = {"enabled": False} if entry.get("enabled") is False else {}
        self._change(str(entry["name"]), {**plain(entry), **off})

    def drop(self, name: str) -> None:
        """Take a server away from every creature of the graph."""
        if self._entries.get(name, {GONE: True}).get(GONE):
            raise NotFoundError(f"The session has no MCP server {name!r}")
        self._change(name, {"name": name, GONE: True})

    def _change(self, name: str, entry: Entry) -> None:
        before = self._entries.get(name, {})
        self._entries[name] = {
            **entry,
            ADDED: SESSION,
            SHARED_ID: before.get(SHARED_ID) or uuid4().hex,
            SHARED_AT: max(time.time(), before.get(SHARED_AT, 0.0) + 0.001),
        }
        self.tell()
        if self.host is not None:
            self.host.changed()

    def join(self, rows: Iterable[Any]) -> bool:
        """Take in the servers of another board; return whether anything changed here.

        Of two servers of one name that were added apart, the later one is that of the
        graph, and the creatures here keep theirs for themselves (see :meth:`take_in`).
        """
        lost, changed = [], False
        for other in of_session(rows):
            name = str(other.get("name") or "")
            mine = self._entries.get(name)
            if mine is not None and _age(mine) >= _age(other):
                continue
            if mine is not None and mine.get(SHARED_ID) != other.get(SHARED_ID):
                if not mine.get(GONE) and plain(mine) != plain(other):
                    lost.append(mine)
            self._entries[name], changed = other, True
        if changed:
            self.tell(lost)
        return changed

    def take_in(self, other: "SessionServers") -> None:
        """Share the servers of a graph that joins this one, both ways.

        Of two different ones of one name that of this graph stays; the creatures of the
        other keep theirs for themselves.
        """
        for theirs in other.rows():
            mine = self._entries.get(str(theirs.get("name") or ""))
            if mine is None or mine.get(SHARED_ID) == theirs.get(SHARED_ID):
                continue
            ours = not mine.get(GONE) or theirs.get(GONE)
            board, stays, goes = (self, mine, theirs) if ours else (other, theirs, mine)
            if _age(stays) <= _age(goes):
                later = {**stays, SHARED_AT: _age(goes)[0] + 0.001}
                board._entries[str(stays["name"])] = later
        other.join(self.rows())
        self.join(other.rows())
        self.tell()

    def tell(self, lost: Iterable[Entry] = ()) -> None:
        """Have every creature here know the servers, and keep those that are ``lost``."""
        if self.host is not None:
            for agent in self.host.agents():
                agent.take_session_servers(self.rows(), lost)


def _age(entry: Entry) -> tuple[float, str]:
    try:
        at = float(entry.get(SHARED_AT) or 0.0)
    except (TypeError, ValueError):
        at = 0.0
    return at, str(entry.get(SHARED_ID) or "")


__all__ = ["ServersHost", "SessionServers"]
