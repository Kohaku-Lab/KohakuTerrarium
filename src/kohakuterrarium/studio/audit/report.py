"""The whole audit: this machine, and every machine connected to it."""

import asyncio
from typing import Any

from kohakuterrarium.studio.audit.machine import machine_findings
from kohakuterrarium.terrarium.service.node.registry import operation
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ANSWER_SECONDS = 10.0


async def report(service: TerrariumService) -> dict[str, Any]:
    """``findings``, each with its ``node``, and the machines that gave no answer.

    ``node`` is empty for this machine.
    """
    if not hasattr(service, "connected_nodes"):
        return {
            "findings": _placed(await service.node_call("audit.look")),
            "silent": [],
        }
    nodes = service.connected_nodes()
    own, *answers = await asyncio.gather(
        asyncio.to_thread(machine_findings), *(_ask(service, node) for node in nodes)
    )
    findings = _placed([finding.as_dict() for finding in own])
    silent = []
    for node, answer in zip(nodes, answers):
        if answer is None:
            silent.append(node)
        else:
            findings += _placed(answer, node)
    return {"findings": findings, "silent": silent}


async def on_node(
    service: TerrariumService,
    node: str,
    name: str,
    args: dict[str, Any] | None = None,
) -> Any:
    """Run the audit operation ``name`` on ``node``; this machine when it is empty."""
    if not node and hasattr(service, "connected_nodes"):
        return await operation(name).run(service, **(args or {}))
    return await service.node_call(name, args, node=node or None)


async def _ask(service: TerrariumService, node: str) -> list[dict[str, Any]] | None:
    try:
        return await service.node_call("audit.look", node=node, timeout=ANSWER_SECONDS)
    except Exception as exc:
        logger.info("A machine gave no audit", node=node, error=str(exc))
        return None


def _placed(findings: list[dict[str, Any]], node: str = "") -> list[dict[str, Any]]:
    return [{**finding, "node": node} for finding in findings]


__all__ = ["on_node", "report"]
