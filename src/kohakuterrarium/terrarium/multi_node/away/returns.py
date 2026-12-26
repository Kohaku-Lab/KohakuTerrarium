"""The sessions of workers that are to come back by themselves, and those that failed to."""

import asyncio
import time
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from kohakuterrarium.session.reasons import said_in_all

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

# A worker and a graph on it.
Place = tuple[str, str]

# Seconds before each further try of a return that may work a little later.
WAITS = (5.0, 15.0, 60.0, 180.0, 600.0)


@dataclass(frozen=True)
class FailedReturn:
    """Why a session did not come back to its worker.

    ``again_at`` is when it is tried next, in seconds since the epoch, None when that
    waits for the user. ``creatures`` are those it was saved with, ``path`` its file here.
    """

    error: str
    at: float
    path: str
    creatures: tuple["CreatureInfo", ...] = ()
    again_at: float | None = None
    tries: int = 1

    def told(self) -> dict[str, object]:
        """What a page shows of it."""
        return {
            "error": self.error,
            "said": said_in_all(self.error),
            "again_at": self.again_at,
            "path": self.path,
        }


@dataclass(frozen=True)
class GraphReturn:
    """What is known of the return of one graph, to put it back."""

    cut_off: frozenset[Place] = frozenset()
    asking: frozenset[Place] = frozenset()
    given_up: frozenset[Place] = frozenset()
    failed: Mapping[Place, FailedReturn] = field(default_factory=dict)
    had: Mapping[Place, tuple["CreatureInfo", ...]] = field(default_factory=dict)


class Returns:
    """The returns of one service."""

    def __init__(self) -> None:
        # Graphs that ended with their worker's process, until they run again or are
        # gone.
        self.cut_off: set[Place] = set()
        # Those of them whose worker alone was started again: what a creature was at
        # goes on when the user says so.
        self.asking: set[Place] = set()
        # Those of them that are being brought back now.
        self.coming: set[Place] = set()
        # Workers started again of which it is not settled yet what comes back.
        self.settling: set[str] = set()
        # Members of running teams that are being brought back now.
        self.rejoining: set[Place] = set()
        # Those of them whose machine came while their team was being resumed.
        self.wanted: set[Place] = set()
        self.failed: dict[Place, FailedReturn] = {}
        # Those the user does not want to have tried any more.
        self.given_up: set[Place] = set()
        # What graphs that ended with their worker's process had, as it listed them last.
        self.had: dict[Place, tuple["CreatureInfo", ...]] = {}
        # When each worker that was started again had left, in seconds since the epoch.
        self.left: dict[str, float] = {}
        self._news: dict[str, asyncio.Event] = {}

    def fail(
        self,
        place: Place,
        error: str,
        path: str,
        creatures: Collection["CreatureInfo"],
        *,
        may_pass: bool,
        again: bool = False,
    ) -> FailedReturn | None:
        """Note why a graph did not come back, but for one that was dismissed.

        With ``may_pass`` it is tried later, ``again`` when this was such a try already:
        each wait is longer, and after the last one nothing is tried any more.
        """
        if place in self.given_up:
            return None
        before = self.failed.get(place)
        tries = before.tries + 1 if again and before is not None else 1
        now = time.time()
        waits = may_pass and tries <= len(WAITS)
        note = self.failed[place] = FailedReturn(
            error=error,
            at=now,
            path=path,
            creatures=tuple(creatures),
            again_at=now + WAITS[tries - 1] if waits else None,
            tries=tries,
        )
        self._tell(place[0])
        return note

    def want(self, place: Place, creatures: Collection["CreatureInfo"]) -> None:
        """Have a graph with these creatures brought back now to its team, which runs."""
        self.had[place] = tuple(creatures)
        self.rejoining.add(place)
        self.wanted.add(place)
        self._tell(place[0])

    def dismiss(self, place: Place) -> bool:
        """Leave a failed graph to the user; whether there was one."""
        if self.failed.pop(place, None) is None:
            return False
        self.given_up.add(place)
        self._tell(place[0])
        return True

    def is_missed(self, target: str | tuple[str, str]) -> bool:
        """Whether a creature, or a graph and its channel, is of a failed return."""
        if isinstance(target, tuple):
            return any(graph_id == target[0] for _node, graph_id in self.failed)
        return any(
            info.creature_id == target
            for why in self.failed.values()
            for info in why.creatures
        )

    def graph_of(self, creature_id: str) -> str:
        """The graph that is to bring a creature back, empty when none is."""
        had = {**self.had, **{one: why.creatures for one, why in self.failed.items()}}
        for (_node, graph_id), creatures in had.items():
            if any(info.creature_id == creature_id for info in creatures):
                return graph_id
        return ""

    def still_coming(self, node: str) -> set[str]:
        """The graphs of a worker that come back by themselves and did not fail to."""
        due = set(self.coming)
        if node in self.settling:
            due |= self.cut_off - self.given_up
        return {graph_id for at, graph_id in due - self.failed.keys() if at == node}

    def settle(self, places: Iterable[Place]) -> None:
        """Forget all of graphs that run again."""
        for place in set(places) & self._places():
            self._drop(place)

    def settle_graphs(self, graph_ids: Collection[str]) -> None:
        """Forget all of these graphs, whichever worker had them."""
        for place in [one for one in self._places() if one[1] in graph_ids]:
            self._drop(place)

    def begin(self, place: Place) -> None:
        """A graph starts again at ``place``: only what it had is known until it runs."""
        had = self.had.get(place)
        self.settle_graphs({place[1]})
        if had is not None:
            self.had[place] = had

    def of(self, graph_id: str) -> GraphReturn:
        """What is known of one graph now."""
        return GraphReturn(
            frozenset(one for one in self.cut_off if one[1] == graph_id),
            frozenset(one for one in self.asking if one[1] == graph_id),
            frozenset(one for one in self.given_up if one[1] == graph_id),
            {one: why for one, why in self.failed.items() if one[1] == graph_id},
            {one: had for one, had in self.had.items() if one[1] == graph_id},
        )

    def put_back(self, held: GraphReturn) -> None:
        """Know again what :meth:`of` gave."""
        self.cut_off |= held.cut_off
        self.asking |= held.asking
        self.given_up |= held.given_up
        self.had = {**held.had, **self.had}
        failed = {**held.failed, **self.failed}
        self.failed = {o: why for o, why in failed.items() if o not in self.given_up}

    async def due(self, node: str) -> list[Place]:
        """Wait until graphs of a worker are wanted or to be tried again; gives them."""
        news = self._news.setdefault(node, asyncio.Event())
        while True:
            news.clear()
            if wanted := {place for place in self.wanted if place[0] == node}:
                self.wanted -= wanted
                return sorted(wanted)
            waiting = {
                place: why.again_at
                for place, why in self.failed.items()
                if place[0] == node and why.again_at is not None
            }
            now = time.time()
            if ready := sorted(one for one, at in waiting.items() if at <= now):
                return ready
            left = min(waiting.values()) - now if waiting else None
            try:
                await asyncio.wait_for(news.wait(), left)
            except asyncio.TimeoutError:
                continue

    def _places(self) -> set[Place]:
        return self.cut_off | self.given_up | self.failed.keys() | self.had.keys()

    def _drop(self, place: Place) -> None:
        self.cut_off.discard(place)
        self.asking.discard(place)
        self.given_up.discard(place)
        self.failed.pop(place, None)
        self.had.pop(place, None)
        self._tell(place[0])

    def _tell(self, node: str) -> None:
        if (news := self._news.get(node)) is not None:
            news.set()


__all__ = ["WAITS", "FailedReturn", "GraphReturn", "Returns"]
