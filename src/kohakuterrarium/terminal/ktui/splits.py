"""Creatures that go on in a session of their own, because a removal or a cut wire left
nothing between them and the focus creature: one notice says where they are.

In the same engine they stay reachable like before; in a server ``@name`` leaves this
session for theirs.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

NAMES = 4


@dataclass
class Moved:
    """Where a creature of an attached session went."""

    name: str
    session_id: str
    channels: list[str] = field(default_factory=list)


def listed(names: list[str]) -> str:
    """``a, b and c``; a long list ends in how many more there are."""
    if len(names) > NAMES:
        names = [*names[:NAMES], say("{n} more", n=len(names) - NAMES)]
    if len(names) < 2:
        return "".join(names)
    return say("{names} and {last}", names=", ".join(names[:-1]), last=names[-1])


class Splits:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # those in the session of the focus creature, by id
        self._team: set[str] = set()
        # those that left an attached session together, for a chat drawn anew
        self._told: list[list[str]] = []

    def follow(self) -> None:
        """Remembers who shares the focus creature's session now."""
        creatures = [entry.creature for entry in self.shell.entries.values()]
        focus = self.shell.entries.get(self.shell.focus_id)
        graph = getattr(focus.creature, "graph_id", None) if focus else None
        self._team = {c.creature_id for c in creatures if c.graph_id == graph}

    def tell(self, gone: list[str]) -> None:
        """Says who of the team is elsewhere now; ``gone`` are ids that left the shell."""
        if self.shell.focus_id not in self.shell.entries:
            return
        if not hasattr(self.shell.engine, "moved"):
            self._tell_here()
        away: dict[str, list[str]] = {}
        for cid in gone:
            if cid in self.moved:
                away.setdefault(self.moved[cid].session_id, []).append(cid)
        for ids in away.values():
            self._told.append(ids)
            self._say_moved(ids)
        self.follow()

    def tell_again(self) -> None:
        """Says it once more in a chat that was drawn anew, as long as it is so."""
        self._told = [ids for ids in self._told if self.moved.keys() >= set(ids)]
        for ids in self._told:
            self._say_moved(ids)

    def _say_moved(self, ids: list[str]) -> None:
        there = [self.moved[cid] for cid in ids]
        self._say([one.name for one in there], there[0].channels)

    def _tell_here(self) -> None:
        """The part of the team that the engine of ktui has in another graph."""
        shell, found = self.shell, {}
        here = shell.focused.creature.graph_id
        for cid in sorted(self._team & shell.entries.keys()):
            creature = shell.entries[cid].creature
            if creature.graph_id != here:
                found.setdefault(creature.graph_id, []).append(creature.name)
        for graph_id, names in found.items():
            graph = shell.engine.get_graph(graph_id)
            self._say(names, [n for n, c in graph.channels.items() if not c.direct])

    @property
    def moved(self) -> dict[str, Moved]:
        """Who left an attached session for another one of its server, by id."""
        return getattr(self.shell.engine, "moved", {})

    def _say(self, names: list[str], channels: list[str]) -> None:
        everyone = names + [f"#{name}" for name in channels]
        said = (
            say("{everyone} now lives in a session of its own · @{name} opens it")
            if len(everyone) == 1
            else say("{everyone} now live in a session of their own · @{name} opens it")
        )
        self.shell.focused.view.tell(
            say(said, everyone=listed(everyone), name=names[0])
        )

    def open(self, name: str, rest: str) -> bool:
        """Leaves for the session of ``name`` with ``rest`` in its input box; whether
        there is one."""
        name = name.lower()
        for cid, there in self.moved.items():
            if name in (there.name.lower(), cid.lower()):
                self.shell.leave_for(Next(there.session_id, cid, rest))
                return True
        return False


__all__ = ["Moved", "Splits", "listed"]
