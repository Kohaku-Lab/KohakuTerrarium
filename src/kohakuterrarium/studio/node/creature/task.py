"""The ``creatures.task`` stream: a task that a command gives to a running creature.

What there is to tell comes as frames while the creature and its team work; the last
one, ``done``, has the ``facts`` of the work.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.turn import Activity, TurnResult
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.widgets.legacy import legacy_fallback
from kohakuterrarium.session.file_note import FILE_NOTE
from kohakuterrarium.studio.node.creature.runtime import require_input
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
)
from kohakuterrarium.terrarium.service.limited import rights_here
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.task.account import Account
from kohakuterrarium.terrarium.task.order import Order
from kohakuterrarium.terrarium.task.work import Work

# A turn whose time ran out ends within this. After that a question still waits in it,
# for which its clock stands still.
_LATE_SECONDS = 15.0


class _Told(BaseOutputModule):
    """Sends on what a creature says beside its answer."""

    def __init__(self, port: NodePort) -> None:
        super().__init__()
        self._port = port

    async def write(self, content: str) -> None:
        pass

    async def write_stream(self, chunk: str) -> None:
        pass

    async def emit(self, event: OutputEvent) -> None:
        if event.interactive:
            question = legacy_fallback(event.type, event.payload)
            self._port.put_nowait({"type": "question", "question": question})
        await super().emit(event)

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any] | None
    ) -> None:
        more = metadata or {}
        if activity_type == FILE_NOTE:
            self._port.put_nowait({"type": "note", "text": detail})
        elif activity_type == "service_outage" and more.get("outage"):
            self._port.put_nowait({"type": "outage", "outage": more["outage"]})
        elif activity_type == "processing_error" and more.get("returns_at"):
            self._port.put_nowait({"type": "returns", "at": more["returns_at"]})


@node_stream("creatures.task")
async def work_on_task(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    creature_id: str,
    order: dict[str, Any],
    authority: dict[str, Any],
) -> None:
    """Have a creature, started when it is stopped, work on ``order``.

    A command in it runs with ``authority``. The work stops with the stream.
    """
    engine, asked = service.engine, Order(**order)
    await engine.wake(creature_id)
    creature = engine.get_creature(creature_id)
    await creature.wait_restoration_ready()
    await require_input(service, creature_id=creature_id)
    port.ready(takes_input=False)

    def team() -> list[Any]:
        return [
            one for one in engine.list_creatures() if one.graph_id == creature.graph_id
        ]

    work = Work(
        creature,
        team,
        asked,
        on_wait=lambda jobs: port.put_nowait({"type": "waits", "jobs": jobs}),
        on_servers=lambda jobs: port.put_nowait({"type": "servers", "jobs": jobs}),
    )
    account = Account(creature.agent)
    told = _Told(port)
    creature.agent.output_router.add_secondary(told)
    try:
        if asked.commands and is_typed_command(creature.agent, asked.text):
            rights = rights_here(**authority)
            answer = await run_typed_command(
                creature.agent,
                asked.text,
                creature_id=creature_id,
                authority=rights,
                service=service,
                engine=engine,
            )
            result = _of_command(answer)
        else:
            result = await _in_time(work, asked.timeout)
    finally:
        creature.agent.output_router.remove_secondary(told)
    port.put_nowait({"type": "done", "facts": account.of(result)})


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
