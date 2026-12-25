"""The facts about a creature that is raised, on the node of the creatures.

``at`` is that of :mod:`kohakuterrarium.studio.raising.ops`.
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.raising.facts import trial
from kohakuterrarium.studio.raising.facts.skills import skills_of
from kohakuterrarium.studio.raising.facts.team import team_facts
from kohakuterrarium.studio.raising.sessions import Raising
from kohakuterrarium.studio.raising.team.generations import generations_of
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("raising.changed")
async def changed(
    service: Any,
    *,
    at: dict[str, str],
    generation: str,
    since: str | None = None,
    member: str = "",
) -> dict[str, Any]:
    def read() -> dict[str, Any]:
        generations = generations_of(Path(at["folder"]))
        if member:
            generations = generations.of_member(member)
        return generations.changed(generation, since)

    return await asyncio.to_thread(read)


@node_op("raising.team")
async def team(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    files = Raising(service, **at).files
    if not files.team:
        raise InvalidRequestError("It is one creature and no team")
    return await asyncio.to_thread(team_facts, files)


@node_op("raising.sizes")
async def sizes(
    service: Any, *, at: dict[str, str], creature: str = ""
) -> dict[str, Any]:
    return await trial.sizes(Raising(service, **at), creature)


@node_op("raising.skills")
async def skills(
    service: Any, *, at: dict[str, str], creature: str = ""
) -> list[dict[str, Any]]:
    raising = Raising(service, **at)
    works_in = (await raising.look())["trial"]["works_in"]

    def read() -> list[dict[str, Any]]:
        config = raising.files.config_of(creature)
        folder = raising.files.folder_of(creature) or raising.folder
        return skills_of(config, folder, Path(works_in))

    return await asyncio.to_thread(read)


@node_op("raising.tool")
async def tool(
    service: Any, *, at: dict[str, str], tool: str, creature: str = ""
) -> dict[str, Any]:
    return await trial.tool(Raising(service, **at), tool, creature)


@node_op("raising.use_tool")
async def use_tool(
    service: Any,
    *,
    at: dict[str, str],
    tool: str,
    args: dict[str, Any],
    creature: str = "",
) -> dict[str, Any]:
    return await trial.use_tool(Raising(service, **at), tool, args, creature)


__all__ = ["changed", "sizes", "skills", "team", "tool", "use_tool"]
