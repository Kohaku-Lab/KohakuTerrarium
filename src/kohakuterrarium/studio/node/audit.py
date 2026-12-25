"""What a node leaves open, and closing one thing of it."""

import asyncio
from typing import Any

from kohakuterrarium.studio.audit.creatures import creature_findings, forget
from kohakuterrarium.studio.audit.machine import machine_findings
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


@node_op("audit.look")
async def look(service: LocalTerrariumService) -> list[dict[str, Any]]:
    """The findings of this node as plain data."""
    machine = await asyncio.to_thread(machine_findings)
    if service.engine.settings_of_host is not None:
        # Whether creatures here ask is a setting of the host, which says it of itself.
        machine = [one for one in machine if one.id != "approvals.off"]
    found = [*machine, *creature_findings(service.engine)]
    return [finding.as_dict() for finding in found]


@node_op("audit.forget")
async def forget_tool(
    service: LocalTerrariumService, *, creature_id: str, tool: str
) -> bool:
    """Ask about ``tool`` again in the session of ``creature_id``."""
    return forget(service.engine, creature_id, tool)


@node_op("audit.ask")
async def ask_before_changes(service: LocalTerrariumService) -> None:
    """Have the new sessions of this node ask before creatures change something."""
    await asyncio.to_thread(approvals.choose, True)


__all__ = ["ask_before_changes", "forget_tool", "look"]
