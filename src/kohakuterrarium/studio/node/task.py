"""The ``sessions.task`` stream: a creature that already runs works on one task."""

from typing import Any

from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
)
from kohakuterrarium.terrarium.service.limited import rights_here
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.task.news import News
from kohakuterrarium.terrarium.task.order import TaskOrder
from kohakuterrarium.terrarium.task.work import TaskWork


@node_stream("sessions.task")
async def work_on_task(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    creature_id: str,
    order: dict[str, Any],
    authority: dict[str, Any],
    language: str,
) -> None:
    """Give ``creature_id`` the ``order`` (a ``TaskOrder``) after what it does now.

    Frames are the news of it and its team, and last ``{"done": account}``. A caller that
    leaves takes the task back.
    """
    engine, task = service.engine, TaskOrder(**order)
    await engine.until_restored(creature_id)
    creature = engine.get_creature(creature_id)
    port.ready(takes_input=False)
    await engine.wake(creature)
    if creature.paused:
        creature.resume()
    agent = creature.agent
    if task.commands and is_typed_command(agent, task.text):
        said = await run_typed_command(
            agent,
            task.text,
            creature_id=creature_id,
            authority=rights_here(**authority),
            service=service,
            engine=engine,
            language=language,
        )
        await port.send({"done": _of_command(said)})
        return

    def team() -> list[Any]:
        return graph_members(engine, creature.graph_id)

    news = [
        News(one.agent, port.put_nowait, failures=one is not creature) for one in team()
    ]
    try:
        account = await TaskWork(agent, team, task, port.put_nowait).run()
    finally:
        for one in news:
            one.leave()
    await port.send({"done": account})


def _of_command(said: dict[str, Any]) -> dict[str, Any]:
    """The account of a command that needed no turn."""
    failed = said["activity_type"] == "command_error"
    return {
        "answer": "" if failed else str(said["detail"] or ""),
        "status": "error" if failed else "ok",
        "error": str(said["detail"]) if failed else None,
        "refusal": None,
        "tools": [],
        "tokens": {},
        "model": None,
        "seconds": 0.0,
    }


__all__ = ["work_on_task"]
