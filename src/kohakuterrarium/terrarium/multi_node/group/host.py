"""The host's side of the group tools: it alone sees a graph on several machines."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestEndedError,
    RequestTimeoutError,
)
from kohakuterrarium.terrarium.graph.part import part_from_infos
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.group.joined import joined_context
from kohakuterrarium.terrarium.multi_node.group.node import DELIVER, PART
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.tools.context import (
    GroupToolError,
    resolve_group_target,
)
from kohakuterrarium.terrarium.tools.permission import message_refusal
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

PART_SECONDS = 4.0
DELIVER_SECONDS = 5.0


class UnknownAskerError(PermissionError):
    """A machine asks for a creature that does not run there."""


class GroupHost:
    """Answers the machines for their creatures; ``machine`` is who really asks."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service

    async def parts(self, machine: str, creature_id: str) -> list[dict[str, Any]]:
        """Every part of the graph a creature is in, its own one first.

        Each names its ``machine``. One that is away says since when and one that
        does not answer is ``silent``; both hold what is known from before.
        """
        service = self._service
        if service.home_of(creature_id) is None:
            await service.list_creatures()
        if service.home_of(creature_id) != machine:
            raise UnknownAskerError(f"{machine!r} does not run {creature_id!r}")
        own = await self._part_of(machine, creature_id=creature_id)
        if own is None:
            raise UnknownAskerError(f"{creature_id!r} is in no graph")
        record = service._record
        others = record.team_of(service, own["graph_id"]) - {own["graph_id"]}
        homes = graph_homes(service)
        if any(g not in homes and record.holder(g) is None for g in others):
            await service.list_creatures()
            homes = graph_homes(service)
        asked = {g: homes[g] for g in sorted(others) if g in homes}
        answers = await ask_each(
            (graph_id, self._part_of(node, graph_id=graph_id))
            for graph_id, node in asked.items()
        )
        parts = [{**own, "machine": machine}]
        for graph_id, answer in answers:
            if isinstance(answer, BaseException):
                logger.debug("no part", graph_id=graph_id, error=str(answer))
                known = self._last_known(asked[graph_id], graph_id)
                answer = {**known, "silent": True}
            if answer is not None:
                parts.append({**answer, "machine": asked[graph_id]})
        for graph_id in sorted(others - set(asked)):
            node = record.holder(graph_id)
            if node is not None:
                part = self._last_known(node, graph_id)
                away = record.left.get(node, 0.0)
                parts.append({**part, "machine": node, "away_since": away})
        return parts

    async def send(
        self,
        machine: str,
        *,
        creature_id: str,
        to: str,
        message: Any,
        message_id: str,
    ) -> dict[str, Any]:
        """Bring a ``group_send`` message to a creature on another machine.

        ``to`` with an id: it arrived. ``away``: the machine it waits for.
        ``refused``: why it may not go. ``unknown``: the graph has no such creature.
        """
        try:
            parts = await self.parts(machine, creature_id)
        except RequestTimeoutError:
            return {"away": machine}
        gctx = joined_context(parts, creature_id)
        if gctx is None:
            raise UnknownAskerError(f"{creature_id!r} is in no graph")
        try:
            target = resolve_group_target(gctx, to)
        except GroupToolError as exc:
            return {"unknown": str(exc)}
        refusal = message_refusal(gctx, target)
        if refusal:
            return {"refused": refusal}
        if any("away_since" in p for p in parts if p["machine"] == target.machine):
            return {"away": target.machine}
        args = {
            "creature_id": target.creature_id,
            "sender": gctx.caller.name,
            "from_guest": gctx.caller.is_guest,
            "message": message,
            "message_id": message_id,
        }
        return await self._deliver(target.machine, target.creature_id, args)

    async def _deliver(
        self, machine: str, creature_id: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        service = self._service
        if machine not in service._remotes:
            return {"away": machine}
        call = service.node_call(DELIVER, args, node=machine, timeout=DELIVER_SECONDS)
        try:
            refusal = await while_heard(service._host, machine, call)
        except NodeOperationError:
            return {"refused": _too_old(machine)}
        except (NodeLostError, RequestAbortedError):
            return {"away": machine}
        except KeyError:
            return {"unknown": f"{creature_id!r} no longer runs on {machine!r}"}
        except RequestEndedError as exc:
            return {"refused": f"machine {machine!r} did not take the message: {exc}"}
        except RequestTimeoutError:
            return {"away": machine}
        return {"refused": refusal} if refusal else {"to": creature_id}

    async def _part_of(self, node: str, **which: str) -> dict[str, Any] | None:
        call = self._service.node_call(PART, which, node=node, timeout=PART_SECONDS)
        return await while_heard(self._service._host, node, call)

    def _last_known(self, node: str, graph_id: str) -> dict[str, Any]:
        known = self._service._record.creatures.get(node, ())
        return part_from_infos(graph_id, [c for c in known if c.graph_id == graph_id])


def _too_old(machine: str) -> str:
    return f"KohakuTerrarium on machine {machine!r} is too old to take messages"


__all__ = ["GroupHost", "UnknownAskerError"]
