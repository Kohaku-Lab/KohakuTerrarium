"""A task at work: its turn, what follows from it, and the account of both."""

import asyncio
import math
import time
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.token_ledger import token_snapshot
from kohakuterrarium.core.turn import FollowUpCapture, TurnCapture, TurnResult
from kohakuterrarium.llm.cost import selector_of
from kohakuterrarium.terrarium.task.news import Tell
from kohakuterrarium.terrarium.task.order import TaskOrder
from kohakuterrarium.terrarium.task.rest import (
    WAIT_NOTICE_SECONDS,
    OnlyServers,
    TeamAtRest,
)

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.terrarium.creature.host import Creature

_COUNTED = ("prompt", "completion", "cached", "total", "cost_usd", "unpriced_tokens")


class TaskWork:
    """One :class:`TaskOrder` given to ``agent``, whose ``team`` finishes its work too.

    ``tell`` gets the jobs that are waited for, and those that are not.
    """

    def __init__(
        self,
        agent: "Agent",
        team: Callable[[], "Iterable[Creature]"],
        order: TaskOrder,
        tell: Tell,
    ) -> None:
        self._agent, self._team, self._order = agent, team, order
        self._tell = tell
        self._started = time.monotonic()

    async def run(self) -> dict[str, Any]:
        """Work until all is done; the account of it, as plain data.

        ``answer`` is the last reply, ``status`` that of a :class:`TurnResult`, and
        ``error`` with ``refusal`` says why it failed.
        """
        before = token_snapshot(self._agent)["token_usage"]
        self._started = time.monotonic()
        result = await self._answered()
        if result.ok and self._order.background_wait != 0:
            result = await self._with_team(result)
        told = [one.detail for one in result.activities if one.kind == "command_result"]
        return {
            "answer": result.text or "\n".join(told),
            "status": result.status,
            "error": result.error,
            "refusal": result.error_details.get("refusal"),
            "tools": _tools(result),
            "tokens": self._used(before),
            "model": selector_of(self._agent.llm) or None,
            "seconds": self._elapsed(),
        }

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
        servers = OnlyServers(self._agent, self._tell_left)
        return await self._agent.run_until_settled(
            order.text,
            timeout=order.timeout,
            idle_timeout=None if wait is None or math.isinf(wait) else wait,
            on_wait=self._tell_wait,
            wait_notice_every=WAIT_NOTICE_SECONDS,
            enough=servers if wait is None else None,
            source="task",
            raise_on_error=False,
            commands=order.commands,
        )

    async def _with_team(self, result: TurnResult) -> TurnResult:
        """``result`` once no teammate works any more, with what the creature said since."""
        if len(list(self._team())) < 2:
            return result
        answered = TurnCapture()
        answered.ended = True
        later = FollowUpCapture(answered)
        left = None
        if self._order.timeout is not None:
            left = max(self._order.timeout - self._elapsed(), 0.0)
        failure = None
        self._agent.output_router.add_secondary(later)
        try:
            rest = TeamAtRest(self._team, self._tell_left)
            await asyncio.wait_for(rest.wait(self._tell_wait), left)
        except asyncio.TimeoutError:
            failure = f"exceeded timeout={self._order.timeout}s"
        finally:
            self._agent.output_router.remove_secondary(later)
        return replace(later.fold_into(result, failure), duration_s=self._elapsed())

    def _elapsed(self) -> float:
        return time.monotonic() - self._started

    def _tell_wait(self, jobs: list[str]) -> None:
        self._tell({"news": "waiting", "jobs": jobs, "seconds": self._elapsed()})

    def _tell_left(self, jobs: list[str]) -> None:
        self._tell({"news": "left", "jobs": jobs})

    def _used(self, before: dict[str, Any]) -> dict[str, Any]:
        """Tokens and their price in dollars, None where some of it has no known price."""
        after = token_snapshot(self._agent)["token_usage"]
        used = {name: after.get(name, 0) - before.get(name, 0) for name in _COUNTED}
        unpriced = used.pop("unpriced_tokens")
        used["cost_usd"] = None if unpriced else round(used["cost_usd"], 6)
        return used


def _tools(result: TurnResult) -> list[dict[str, Any]]:
    """The tool calls that ended, in the order in which they did."""
    names: dict[str, str] = {}
    calls = []
    for call in result.tool_calls:
        job = str(call.metadata.get("job_id") or "")
        if call.kind == "tool_start":
            names[job] = str(call.metadata.get("tool_name") or "")
            continue
        failed = call.kind == "tool_error"
        error = str(call.metadata.get("error") or call.detail) if failed else None
        calls.append({"name": names.get(job, ""), "error": error})
    return calls


__all__ = ["TaskWork"]
