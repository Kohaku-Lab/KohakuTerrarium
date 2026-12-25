"""Ask every machine for its part of a graph that runs on several."""

from collections.abc import Awaitable, Collection, Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.terrarium.graph.part import part_from_infos
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.group.node import PART
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.multi_node.soon import list_until
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

PART_SECONDS = 4.0


async def part_of(
    service: "MultiNodeTerrariumService", node: str, **which: str
) -> dict[str, Any] | None:
    """One machine's part of the graph named by ``graph_id`` or ``creature_id``."""
    call = service.node_call(PART, which, node=node, timeout=PART_SECONDS)
    part = await while_heard(service._host, node, call)
    return None if part is None else {**part, "machine": node}


async def gather_parts(
    service: "MultiNodeTerrariumService",
    graph_ids: Iterable[str],
    *,
    needed: Collection[str] | None = None,
) -> list[dict[str, Any]]:
    """The parts with these graph ids; one that no machine has is left out.

    Each names its ``machine``. One that is away says since when and one that does
    not answer is ``silent``; both hold what is known from before. So does one that is
    late, unless its machine is ``needed``, as all are without it. A graph that is not
    on record is on one of these.
    """
    wanted, record = sorted(set(graph_ids)), service._record
    homes = graph_homes(service)
    away = {g: node for g in wanted if (node := _absent_worker(service, g))}
    if any(g not in homes and g not in away for g in wanted):
        await list_until(
            service, lambda _: graph_homes(service).keys() >= set(wanted), needed
        )
        homes = graph_homes(service)
    asked = {g: homes[g] for g in wanted if g in homes}

    def part(node: str, graph_id: str) -> Awaitable[Any]:
        request = part_of(service, node, graph_id=graph_id)
        if needed is None or node in needed:
            return request
        return record.late.ask(node, request)

    answers = await ask_each((g, part(node, g)) for g, node in asked.items())
    parts = []
    for graph_id, answer in answers:
        if isinstance(answer, BaseException):
            logger.debug("no part", graph_id=graph_id, error=str(answer))
            known = last_known(service, asked[graph_id], graph_id)
            parts.append({**known, "silent": True})
        elif answer is not None:
            parts.append(answer)
    for graph_id in wanted:
        node = None if graph_id in asked else away.get(graph_id)
        if node is not None:
            since = record.left.get(node, 0.0)
            known = last_known(service, node, graph_id)
            parts.append({**known, "away_since": since})
    return parts


def _absent_worker(service: "MultiNodeTerrariumService", graph_id: str) -> str | None:
    """The worker of a graph while it is not connected."""
    node = service._record.worker_of(graph_id)
    return None if node in service._remotes else node


def is_there(part: dict[str, Any]) -> bool:
    """Whether the machine of a part answered for it."""
    return "away_since" not in part and not part.get("silent")


def last_known(
    service: "MultiNodeTerrariumService", node: str, graph_id: str
) -> dict[str, Any]:
    """The part of a machine as it listed its creatures last."""
    known = service._record.creatures.get(node, ())
    part = part_from_infos(graph_id, [c for c in known if c.graph_id == graph_id])
    held = service._record.removed_creatures.held_back(graph_id)
    for one in part["creatures"]:
        match held.get(one["creature_id"]):
            case "pause":
                one["paused"] = True
            case "stop" | "kill" | "stop_session" | "end_session" as action:
                one |= {"status": "stopped", "killed": action == "kill"}
    return {**part, "machine": node}


__all__ = ["gather_parts", "is_there", "last_known", "part_of"]
