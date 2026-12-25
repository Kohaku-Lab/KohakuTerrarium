"""The work on one task: its turn, what its background jobs bring, and the team."""

import asyncio
import math
import time
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import TYPE_CHECKING

from kohakuterrarium.core.turn import FollowUpCapture, TurnCapture, TurnResult
from kohakuterrarium.terrarium.task.news import Tell
from kohakuterrarium.terrarium.task.order import Order
from kohakuterrarium.terrarium.task.rest import (
    WAIT_NOTICE_SECONDS,
    OnlyServers,
    TeamAtRest,
)

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature


class Work:
    """The work of ``focus`` on ``order``, and that of its team ``members``.

    ``tell`` hears of the background jobs that are waited for (``waiting``), and of those
    that are left running because they only wait for requests (``left``).
    """

    def __init__(
        self,
        focus: "Creature",
        members: "Callable[[], Iterable[Creature]]",
        order: Order,
        tell: Tell,
    ) -> None:
        self._agent, self._members, self._order = focus.agent, members, order
        self._tell = tell
        # What each creature had running before the task, by its id.
        self._earlier: dict[str, frozenset[str]] = {}
        self._started = time.monotonic()

    def elapsed(self) -> float:
        """Seconds since the work began."""
        return time.monotonic() - self._started

    async def done(self) -> TurnResult:
        """What the creature said last, once nobody has anything left to do."""
        self._started = time.monotonic()
        self._earlier = {
            member.creature_id: member.agent.awaited_background
            for member in self._members()
        }
        result = await self._answered()
        if result.ok and self._order.background_wait != 0:
            result = await self._with_team(result)
        return result

    async def _answered(self) -> TurnResult:
        """The turn of the task, and those its background jobs bring."""
        order, wait = self._order, self._order.background_wait
        if wait == 0:
            return await self._agent.run(
                order.text,
                timeout=order.timeout,
                source="task",
                raise_on_error=False,
                commands=order.commands,
            )
        earlier = self._agent.awaited_background
        servers = OnlyServers(self._agent, self._tell_left, earlier)
        return await self._agent.run_until_settled(
            order.text,
            timeout=order.timeout,
            idle_timeout=None if wait is None or math.isinf(wait) else wait,
            on_wait=self._tell_wait,
            wait_notice_every=WAIT_NOTICE_SECONDS,
            enough=servers if wait is None else servers.only_earlier,
            source="task",
            raise_on_error=False,
            commands=order.commands,
        )

    async def _with_team(self, result: TurnResult) -> TurnResult:
        """``result`` once no teammate works any more, with what the creature said since."""
        if len(list(self._members())) < 2:
            return result
        answered = TurnCapture()
        answered.ended = True
        later = FollowUpCapture(answered, self._agent.answers_user_only)
        left = None
        if self._order.timeout is not None:
            left = max(self._order.timeout - self.elapsed(), 0.0)
        failure = None
        self._agent.output_router.add_secondary(later)
        try:
            rest = TeamAtRest(self._members, self._tell_left, self._earlier)
            await asyncio.wait_for(rest.wait(self._tell_wait), left)
        except asyncio.TimeoutError:
            failure = f"exceeded timeout={self._order.timeout}s"
        finally:
            self._agent.output_router.remove_secondary(later)
        return replace(later.fold_into(result, failure), duration_s=self.elapsed())

    def _tell_wait(self, jobs: list[str]) -> None:
        self._tell({"news": "waiting", "jobs": jobs, "seconds": self.elapsed()})

    def _tell_left(self, jobs: list[str]) -> None:
        self._tell({"news": "left", "jobs": jobs})


__all__ = ["Work"]
