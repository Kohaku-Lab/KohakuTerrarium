"""Whether the work a creature gave away still goes on.

That is the work of the creatures below it, on this machine and on others, and its own
background jobs. A creature with a goal waits for them (``drive/manager/readiness.py``).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.graph.ownership import descendants
from kohakuterrarium.terrarium.spawn.answer import (
    is_at_work,
    is_working,
    waits_for_user,
)
from kohakuterrarium.terrarium.spawn.elsewhere import team_elsewhere
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.task.rest import OnlyServers

only_servers = deferred("kohakuterrarium.terrarium.task.rest:OnlyServers")

# How often to look for an end that nobody tells of: on another machine, or of a program
# that only listens by now.
LOOK_SECONDS = 20.0


@dataclass(frozen=True)
class GivenWork:
    """The work a creature gave away, as it stands now."""

    goes_on: bool
    # When one of its creatures last ended without a word to it.
    ended_at: datetime | None = None


class GivenAway:
    """Follows the work that the creatures of an engine gave away."""

    def __init__(self, engine: Any, clock: Callable[[], datetime]) -> None:
        self._engine = engine
        self._clock = clock
        # By creature: those below it that worked when it was last looked at.
        self._working: dict[str, set[str]] = {}
        self._ended_at: dict[str, datetime] = {}
        self._servers: "dict[str, OnlyServers]" = {}
        # The creatures whose given work went on when it was last looked at.
        self._waiting: set[str] = set()
        # What each of them waited for then, as :meth:`waited_for` tells it.
        self._named: dict[str, list[dict[str, Any]]] = {}

    async def look(self, creature_id: str) -> GivenWork:
        """What ``creature_id`` waits for. Its own turn counts as going on."""
        creature = self._engine._creatures.get(creature_id)
        if creature is None:
            self._forget(creature_id)
            return GivenWork(False)
        self._waiting.add(creature_id)
        working, silent = await self._team(creature)
        before = self._working.get(creature_id, set())
        self._working[creature_id] = set(working)
        in_turn = is_working(creature)
        if in_turn:
            self._ended_at.pop(creature_id, None)
        elif silent & (before - working.keys()):
            self._ended_at[creature_id] = self._clock()
        jobs = await self._own_jobs(creature)
        goes_on = in_turn or bool(working) or bool(jobs)
        self._named[creature_id] = [*working.values(), *_told(creature.agent, jobs)]
        if not goes_on:
            self._waiting.discard(creature_id)
        return GivenWork(goes_on, self._ended_at.get(creature_id))

    def waited_for(self, creature_id: str) -> list[dict[str, Any]]:
        """What the creature waited for at the last look; nothing during a turn of its own.

        Each is ``{"kind", "name"}``: a ``creature``, a ``subagent`` or a ``tool`` with its
        name, a ``command``, or a ``machine`` that cannot be asked.
        """
        creature = self._engine._creatures.get(creature_id)
        if creature is None or is_working(creature):
            return []
        return self._named.get(creature_id, [])

    def take_waiting(self) -> set[str]:
        """Those to look at again because a creature came to rest."""
        waiting, self._waiting = self._waiting, set()
        return waiting

    async def _team(self, creature: Any) -> tuple[dict[str, dict[str, Any]], set[str]]:
        """Those below ``creature`` that work, and those that ended without a word."""
        engine = self._engine
        elsewhere = await team_elsewhere(engine, creature)
        working: dict[str, dict[str, Any]] = {}
        silent: set[str] = set()
        graph = engine._topology.graphs.get(creature.graph_id)
        below = descendants(graph, creature.creature_id) if graph is not None else ()
        for member in filter(None, map(engine._creatures.get, below)):
            if (
                is_at_work(engine, member)
                or (member.is_running and waits_for_user(member))
                or await self._own_jobs(member)
            ):
                working[member.creature_id] = _one("creature", member.name)
            elif not member.duty.word:
                silent.add(member.creature_id)
        if elsewhere is None:
            # Nobody can say; the machine is away.
            working[""] = _one("machine")
        for one in elsewhere or ():
            owes = one["status"] == "idle" and one.get("owes_answer")
            if one["status"] in ("busy", "unknown") or owes:
                working[one["creature_id"]] = _one("creature", one["name"])
            elif not one.get("gave_word", True):
                silent.add(one["creature_id"])
        return working, silent

    async def _own_jobs(self, creature: Any) -> frozenset[str]:
        """Its background jobs that report back; none when all are idle servers."""
        agent, key = creature.agent, creature.creature_id
        if not creature.is_running or not agent.awaited_background:
            self._servers.pop(key, None)
            return frozenset()
        servers = self._servers.get(key)
        if servers is None or not servers.is_of(agent):
            servers = self._servers[key] = only_servers(agent, lambda _jobs: None)
        if await servers():
            return frozenset()
        return agent.awaited_background - servers.jobs

    def _forget(self, creature_id: str) -> None:
        self._waiting.discard(creature_id)
        for known in (self._working, self._ended_at, self._servers, self._named):
            known.pop(creature_id, None)


def _one(kind: str, name: str = "") -> dict[str, Any]:
    return {"kind": kind, "name": name}


def _told(agent: Any, jobs: frozenset[str]) -> list[dict[str, Any]]:
    """The background ``jobs`` of ``agent`` as something it waits for."""
    told = []
    for job in sorted(jobs):
        kind, name = agent.running_call(job)
        if agent.executor.process_of(job) is not None:
            told.append(_one("command"))
        elif kind:
            told.append(_one(kind, name))
    return told


__all__ = ["LOOK_SECONDS", "GivenAway", "GivenWork"]
