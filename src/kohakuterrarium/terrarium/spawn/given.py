"""Whether the work a creature gave away still goes on.

That is the work of the creatures below it, on this machine and on others, and its own
background jobs. A creature with a goal waits for them (``drive/manager/readiness.py``).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kohakuterrarium.terrarium.graph.ownership import descendants
from kohakuterrarium.terrarium.spawn.answer import (
    is_at_work,
    is_working,
    waits_for_user,
)
from kohakuterrarium.terrarium.spawn.elsewhere import team_elsewhere
from kohakuterrarium.terrarium.task.rest import OnlyServers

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
        self._servers: dict[str, OnlyServers] = {}
        # The creatures whose given work went on when it was last looked at.
        self._waiting: set[str] = set()

    async def look(self, creature_id: str) -> GivenWork:
        """What ``creature_id`` waits for. Its own turn counts as going on."""
        creature = self._engine._creatures.get(creature_id)
        if creature is None:
            self._forget(creature_id)
            return GivenWork(False)
        self._waiting.add(creature_id)
        working, silent = await self._team(creature)
        before = self._working.get(creature_id, set())
        self._working[creature_id] = working
        in_turn = is_working(creature)
        if in_turn:
            self._ended_at.pop(creature_id, None)
        elif silent & (before - working):
            self._ended_at[creature_id] = self._clock()
        goes_on = in_turn or bool(working) or await self._jobs_run(creature)
        if not goes_on:
            self._waiting.discard(creature_id)
        return GivenWork(goes_on, self._ended_at.get(creature_id))

    def take_waiting(self) -> set[str]:
        """Those to look at again because a creature came to rest."""
        waiting, self._waiting = self._waiting, set()
        return waiting

    async def _team(self, creature: Any) -> tuple[set[str], set[str]]:
        """Those below ``creature`` that work, and those that ended without a word."""
        engine = self._engine
        elsewhere = await team_elsewhere(engine, creature)
        working, silent = set(), set()
        if elsewhere is None:
            # Nobody can say; the machine is away.
            working.add("")
        for one in elsewhere or ():
            if one["status"] in ("busy", "unknown"):
                working.add(one["creature_id"])
            elif one["status"] == "idle" and one.get("owes_answer"):
                working.add(one["creature_id"])
            elif not one.get("gave_word", True):
                silent.add(one["creature_id"])
        graph = engine._topology.graphs.get(creature.graph_id)
        below = descendants(graph, creature.creature_id) if graph is not None else ()
        for member in filter(None, map(engine._creatures.get, below)):
            if (
                is_at_work(engine, member)
                or (member.is_running and waits_for_user(member))
                or await self._jobs_run(member)
            ):
                working.add(member.creature_id)
            elif not member.duty.word:
                silent.add(member.creature_id)
        return working, silent

    async def _jobs_run(self, creature: Any) -> bool:
        """Whether it has background jobs that report back, but for idle servers."""
        agent, key = creature.agent, creature.creature_id
        if not creature.is_running or not agent.awaited_background:
            self._servers.pop(key, None)
            return False
        servers = self._servers.get(key)
        if servers is None or not servers.is_of(agent):
            servers = self._servers[key] = OnlyServers(agent, lambda _jobs: None)
        return not await servers()

    def _forget(self, creature_id: str) -> None:
        self._waiting.discard(creature_id)
        for known in (self._working, self._ended_at, self._servers):
            known.pop(creature_id, None)


__all__ = ["LOOK_SECONDS", "GivenAway", "GivenWork"]
