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
from kohakuterrarium.api.studio.routes.raising import raised_creature
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.utils.deferred import deferred

_trials_of = deferred("kohakuterrarium.studio.raising.facts.trials:trials_of")

router = Router()

# In an address, the creature as its files are now.
PRESENT = "now"


class ArgsBody(BaseModel):
    args: dict[str, Any] = Field(default_factory=dict)


def present_creature(at: dict[str, str] = Depends(raised_creature)) -> dict[str, str]:
    """That of :func:`raised_creature`, 404 when it has no files."""
    folder = Path(at["folder"])
    if not folder.is_dir():
        raise HTTPException(404, {"code": "not_found", "message": folder.name})
    return at


@router.get("/creatures/{name}/generations/{generation}/changes")
async def changes(
    generation: str,
    since: str | None = None,
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> dict:
    """What is different in a generation from another one, or from the one before it.

    ``now`` stands for the present state.
    """
    keys = ["" if one == PRESENT else one for one in (generation, since)]
    return await ask_here(
        service, "raising.changed", at=at, generation=keys[0], since=keys[1]
    )


@router.get("/creatures/{name}/trials")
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


@router.get("/creatures/{name}/sizes")
async def sizes(
    at: dict[str, str] = Depends(present_creature), service: Any = Depends(get_service)
) -> dict:
    """Tokens of each part that the loaded trial reads with every request."""
    return await ask_here(service, "raising.sizes", at=at)


@router.get("/creatures/{name}/skills")
async def skills(
    at: dict[str, str] = Depends(present_creature), service: Any = Depends(get_service)
) -> list[dict]:
    """The skills of a creature with their text."""
    return await ask_here(service, "raising.skills", at=at)


@router.post("/creatures/{name}/tools/{tool}/try")
async def try_tool(
    tool: str,
    body: ArgsBody | None = None,
    at: dict[str, str] = Depends(present_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Call a tool once as the creature on trial; ``{ok, output, error, line, seconds}``."""
    args = body.args if body is not None else {}
    return await ask_here(service, "raising.use_tool", at=at, tool=tool, args=args)


__all__ = ["router"]
