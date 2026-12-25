"""What Studio can tell of a creature it raises, and one call of a tool of it."""

from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.studio.routes.raising import has_files, raised_creature
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.utils.deferred import deferred

_trials_of = deferred("kohakuterrarium.studio.raising.facts.trials:trials_of")

router = Router()

# In an address, the creature as its files are now.
PRESENT = "now"


class ArgsBody(BaseModel):
    args: dict[str, Any] = Field(default_factory=dict)
    # Whose tool it is, in a team.
    creature: str = ""


def present_creature(at: dict[str, str] = Depends(raised_creature)) -> dict[str, str]:
    """That of :func:`raised_creature`, 404 when it has no files."""
    if not has_files(at):
        name = Path(at["folder"]).name
        raise HTTPException(404, {"code": "not_found", "message": name})
    return at


@router.get("/{of}/{name}/generations/{generation}/changes")
async def changes(
    generation: str,
    since: str | None = None,
    member: str = "",
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> dict:
    """What is different in a generation from another one, or from the one before it.

    ``now`` stands for the present state. With ``member`` it is about that one of a team.
    """
    keys = ["" if one == PRESENT else one for one in (generation, since)]
    return await ask_here(
        service,
        "raising.changed",
        at=at,
        generation=keys[0],
        since=keys[1],
        member=member,
    )


@router.get("/{of}/{name}/trials")
async def trials(
    count: int = Query(20, ge=0, le=200),
    said: int = Query(3, ge=1, le=20),
    at: dict[str, str] = Depends(present_creature),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict:
    """Every trial of a creature with its last exchanges, and what they all cost."""
    return await run_in_persistence_executor(
        _trials_of, folders.own, Path(at["folder"]), count, said
    )


@router.get("/{of}/{name}/sizes")
async def sizes(
    creature: str = "",
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Tokens of each part that the loaded trial reads with every request."""
    return await ask_here(service, "raising.sizes", at=at, creature=creature)


@router.get("/{of}/{name}/team")
async def team(
    at: dict[str, str] = Depends(present_creature), service: Any = Depends(get_service)
) -> dict:
    """What a team is for, who is in it, and its channels and wires."""
    return await ask_here(service, "raising.team", at=at)


@router.get("/{of}/{name}/skills")
async def skills(
    creature: str = "",
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> list[dict]:
    """The skills of a creature with their text."""
    return await ask_here(service, "raising.skills", at=at, creature=creature)


@router.get("/{of}/{name}/tools/{tool}")
async def tool_of(
    tool: str,
    creature: str = "",
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> dict:
    """What a tool of the creature on trial says of itself and takes, which loads the
    trial: ``{description, params, fault}``."""
    return await ask_here(service, "raising.tool", at=at, tool=tool, creature=creature)


@router.post("/{of}/{name}/tools/{tool}/try")
async def try_tool(
    tool: str,
    body: ArgsBody | None = None,
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Call a tool once as the creature on trial; ``{ok, output, error, line, seconds}``."""
    body = body or ArgsBody()
    return await ask_here(
        service,
        "raising.use_tool",
        at=at,
        tool=tool,
        args=body.args,
        creature=body.creature,
    )


__all__ = ["router"]
