"""The ``creatures.task`` stream: a task that a command gives to a running creature.

Its frames are the ``terrarium.task.news`` of the creature and its team while they work;
the last one, ``done``, has the facts of an ``Account``.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.turn import Activity, TurnResult
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.studio.node.creature.runtime import require_input
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
)
from kohakuterrarium.terrarium.service.limited import rights_here
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.task.account import Account
from kohakuterrarium.terrarium.task.news import News
from kohakuterrarium.terrarium.task.order import Order
from kohakuterrarium.terrarium.task.work import Work

# A turn whose time ran out ends within this. After that a question still waits in it,
# for which its clock stands still.
_LATE_SECONDS = 15.0


@node_stream("creatures.task")
async def work_on_task(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    creature_id: str,
    order: dict[str, Any],
    authority: dict[str, Any],
    language: str,
) -> None:
    """Have a creature, started when it is stopped or paused, work on ``order``.

    A command in it runs with ``authority`` and answers in ``language``. The work stops
    with the stream.
    """
    engine, asked = service.engine, Order(**order)
    await engine.until_restored(creature_id)
    await require_input(service, creature_id=creature_id)
    creature = engine.get_creature(creature_id)
    await engine.wake(creature)
    if creature.paused:
        creature.resume()
    port.ready(takes_input=False)

    def team() -> list[Any]:
        members = graph_members(engine, creature.graph_id)
        return [one for one in members if not is_guest(one)]

    agent = creature.agent
    account = Account(agent)
    news = [
        News(one.agent, port.put_nowait, failures=one is not creature) for one in team()
    ]
    try:
        if asked.commands and is_typed_command(agent, asked.text):
            answer = await run_typed_command(
                agent,
                asked.text,
                creature_id=creature_id,
                authority=rights_here(**authority),
                service=service,
                engine=engine,
                language=language,
            )
            result = _of_command(answer)
        else:
            work = Work(creature, team, asked, port.put_nowait)
            result = await _in_time(work, asked.timeout)
    finally:
        for one in news:
            one.leave()
    port.put_nowait({"done": account.of(result)})


async def _in_time(work: Work, timeout: float | None) -> TurnResult:
    """The result of ``work``, also when it waits for somebody beyond ``timeout``."""
    try:
        limit = None if timeout is None else timeout + _LATE_SECONDS
        return await asyncio.wait_for(work.done(), limit)
    except asyncio.TimeoutError:
        return TurnResult("timeout", duration_s=work.elapsed())


def _of_command(answer: dict[str, Any]) -> TurnResult:
    if answer["activity_type"] == "command_error":
        return TurnResult("error", error=answer["detail"])
    said = Activity("command_result", str(answer["detail"] or ""))
    return TurnResult("ok", activities=[said])


__all__ = ["work_on_task"]
