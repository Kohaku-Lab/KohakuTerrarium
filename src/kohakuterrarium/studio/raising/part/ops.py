"""One part of a creature that is raised, on the node of the creatures.

``at`` is that of :mod:`kohakuterrarium.studio.raising.ops`.
"""

from typing import Any

from kohakuterrarium.studio.raising.part import reading, writing
from kohakuterrarium.studio.raising.sessions import Raising
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("raising.part")
async def part(
    service: Any, *, at: dict[str, str], kind: str, name: str, creature: str = ""
) -> dict[str, Any]:
    return await reading.read_part(Raising(service, **at), kind, name, creature)


@node_op("raising.write_part")
async def write_part(
    service: Any,
    *,
    at: dict[str, str],
    kind: str,
    name: str,
    change: dict[str, Any],
    creature: str = "",
) -> dict[str, Any]:
    raising = Raising(service, **at)
    return await writing.write_part(raising, kind, name, change, creature)


__all__ = ["part", "write_part"]
