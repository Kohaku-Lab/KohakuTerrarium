"""The facts about a creature that is raised, on the node of the creatures.

``at`` is that of :mod:`kohakuterrarium.studio.raising.ops`.
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.raising.facts import trial
from kohakuterrarium.studio.raising.facts.skills import skills_of
from kohakuterrarium.studio.raising.generations import Generations
from kohakuterrarium.studio.raising.sessions import Raising
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("raising.changed")
async def changed(
    service: Any, *, at: dict[str, str], generation: str, since: str | None = None
) -> dict[str, Any]:
    generations = Generations(Path(at["folder"]))
    return await asyncio.to_thread(generations.changed, generation, since)


@node_op("raising.sizes")
async def sizes(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    return await trial.sizes(Raising(service, **at))


@node_op("raising.skills")
async def skills(service: Any, *, at: dict[str, str]) -> list[dict[str, Any]]:
    works_in = (await Raising(service, **at).look())["trial"]["works_in"]
    return await asyncio.to_thread(skills_of, Path(at["folder"]), Path(works_in))


@node_op("raising.use_tool")
async def use_tool(
    service: Any, *, at: dict[str, str], tool: str, args: dict[str, Any]
) -> dict[str, Any]:
    return await trial.use_tool(Raising(service, **at), tool, args)


__all__ = ["changed", "sizes", "skills", "use_tool"]
