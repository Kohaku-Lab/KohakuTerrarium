"""The whole audit: this machine, and every machine connected to it."""

import asyncio
from functools import partial
from typing import Any

from kohakuterrarium.terrarium.multi_node.late import NotYetError
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.soon import ask_soon
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def report(service: TerrariumService) -> dict[str, Any]:
    """``findings``, each with its ``node``, and the machines that gave no answer.

    ``node`` is empty for this machine. ``coming`` are the machines whose answer is
    still on its way.
    """
    nodes = getattr(service, "connected_nodes", tuple)()
    ask = partial(service.node_call, "audit.look")
    own, answers = await asyncio.gather(
        service.node_call("audit.look", node=service.node_id),
        ask_soon(service, [(node, "audit", partial(ask, node=node)) for node in nodes]),
    )
    findings = _placed(own)
    silent, coming = [], []
    for node, answer in answers:
        if isinstance(answer, NotYetError):
            coming.append(node)
        elif isinstance(answer, BaseException):
            logger.info("A machine gave no audit", node=node, error=str(answer))
            silent.append(node)
        else:
            findings += _placed(answer, node)
    return {"findings": findings, "silent": silent, "coming": coming}


async def on_node(
    service: TerrariumService,
    node: str,
    name: str,
    args: dict[str, Any] | None = None,
) -> Any:
    """Run the audit operation ``name`` on ``node``; this machine when it is empty."""
    done = await service.node_call(name, args, node=node or service.node_id)
    record_of(service).late.outdate(node, "audit")
    return done


def _placed(findings: list[dict[str, Any]], node: str = "") -> list[dict[str, Any]]:
    return [{**finding, "node": node} for finding in findings]


__all__ = ["on_node", "report"]
