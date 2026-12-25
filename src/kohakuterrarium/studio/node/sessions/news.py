"""Hear when the running sessions are others than before, and of their turns."""

import asyncio
from collections.abc import Callable
from typing import Any
from weakref import WeakSet

from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_NEWS = EventFilter(
    kinds={
        EventKind.CREATURE_TURN,
        EventKind.CREATURE_ADDED,
        EventKind.CREATURE_LOOK,
        EventKind.CREATURE_STARTED,
        EventKind.CREATURE_STOPPED,
        EventKind.TOPOLOGY_CHANGED,
        EventKind.SESSION_KIND_CHANGED,
    }
)


def _what_runs(directory: OwnDirectory) -> dict[str, Any]:
    """Of each session what decides whether, how and by which names it is listed and
    drawn as running."""
    return {
        session_id: (
            {
                one.creature_id: (one.is_running, one.look, one.name)
                for one in graph.creatures.values()
            },
            sorted(graph.topology.channels),
            (graph.facts.get("listing") or {}).get("name"),
            graph.facts.get("path"),
        )
        for session_id, graph in directory.graphs.items()
    }


def _turn_of(creature: CreatureInfo) -> tuple[Any, ...]:
    """Which turn it is in or had last, how that stands, and what it asks."""
    turn = creature.turn or {}
    ask = turn.get("ask") or {}
    asked = ask.get("id"), ask.get("count")
    open_ones = [question["id"] for question in turn.get("questions") or ()]
    times = turn.get("started_at"), turn.get("ended_at")
    stopped = [(drive["drive_id"], drive["at"]) for drive in creature.stopped_drives]
    restart = (turn.get("restart") or {}).get("id")
    return turn.get("state"), *times, asked, open_ones, stopped, restart


def _turns(directory: OwnDirectory) -> dict[str, tuple[Any, ...]]:
    return {one.creature_id: _turn_of(one) for one in directory.creatures()}


class SessionNews:
    """Calls ``tell`` for other sessions and ``tell_turn`` for a turn in one of them.

    ``tell``: sessions began, ended, changed members, names or the look of one, a
    machine went or came back, or the node process has started. ``tell_turn``: a turn
    began, asks the user, goes on or ended, or what waits at the server for a machine that
    is away is another. Both on any machine: what the node process does is
    heard from its directory, where the lists read it, the rest from the engines. What
    no engine tells, whoever does it says with :func:`tell_asked`.
    """

    following: WeakSet["SessionNews"] = WeakSet()

    def __init__(self, tell: Callable[[], None], tell_turn: Callable[[], None]) -> None:
        self._tell = tell
        self._tell_turn = tell_turn
        self._service: Any = None
        self._directory: OwnDirectory | None = None
        # Where the service tells that a machine went or came, and what waits for one.
        self._machines: list[Callable[[], None]] = []
        self._held: list[Callable[[], None]] = []
        self._runs: dict[str, Any] = {}
        self._turns: dict[str, tuple[Any, ...]] = {}
        self._hearing: asyncio.Task | None = None

    def follow(self, service: Any) -> None:
        """Listen to ``service``, and to no other; again when its stream has ended."""
        if service is not self._service:
            self.stop()
            self._service = service
            self.following.add(self)
            self._machines = getattr(service, "on_machines", [])
            self._machines.append(self._tell)
            messages = getattr(service, "messages", None)
            self._held = getattr(messages, "on_change", [])
            self._held.append(self._tell_turn)
            self._directory = directory_of(service)
            if self._directory is not None:
                self._runs = _what_runs(self._directory)
                self._turns = _turns(self._directory)
                self._directory.on_change.append(self._changed)
                self._directory.on_start.append(self._tell)
        if self._hearing is None or self._hearing.done():
            self._hearing = asyncio.create_task(self._hear(service, self._directory))

    def hears(self, service: Any) -> bool:
        return self._service is service

    def asked(self) -> None:
        """Something waits for the user, or waits no more."""
        self._tell_turn()

    def stop(self) -> None:
        self.following.discard(self)
        if self._tell in self._machines:
            self._machines.remove(self._tell)
        if self._tell_turn in self._held:
            self._held.remove(self._tell_turn)
        directory, self._directory, self._service = self._directory, None, None
        if directory is not None:
            directory.on_change.remove(self._changed)
            directory.on_start.remove(self._tell)
        hearing, self._hearing = self._hearing, None
        if hearing is not None:
            hearing.cancel()

    async def _hear(self, service: Any, directory: OwnDirectory | None) -> None:
        """Tell of every creature that ``directory`` does not know."""
        try:
            async for event in service.subscribe(_NEWS):
                if directory is not None and directory.creature(event.creature_id):
                    continue
                if event.kind is EventKind.CREATURE_TURN:
                    self._tell_turn()
                else:
                    self._tell()
        except Exception as exc:
            logger.debug("Sessions are not heard", error=str(exc))

    def _changed(self, _session_ids: set[str]) -> None:
        runs, turns = _what_runs(self._directory), _turns(self._directory)
        if runs != self._runs:
            self._runs = runs
            self._tell()
        if turns != self._turns:
            self._turns = turns
            self._tell_turn()


def tell_asked(service: Any) -> None:
    """Have everyone who follows ``service`` look at what waits for the user: a question
    outside a turn was put, answered or taken back."""
    for news in tuple(SessionNews.following):
        if news.hears(service):
            news.asked()


__all__ = ["SessionNews", "tell_asked"]
