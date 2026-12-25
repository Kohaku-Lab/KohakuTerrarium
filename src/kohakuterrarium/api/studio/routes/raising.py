"""Raising the creatures of the open workspace, and making some from a session.

A creature has two conversations of its own: ``trial`` with itself and ``keeper``
with the creature of KT that builds it. Both are sessions like others, and the page
talks with them over the same socket.
"""

import asyncio
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.account_folder import get_account_folder
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog._deps import (
    get_workspace,
    get_workspace_optional,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.editors.utils_paths import free_name, sanitize_name
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.utils.deferred import deferred

_open_workspace = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)

router = Router()

Kind = Literal["trial", "keeper"]
NEW = "new-creature"


class WishBody(BaseModel):
    wish: str = ""


class KindBody(BaseModel):
    kind: Kind


class FolderBody(BaseModel):
    folder: str


class ValuesBody(BaseModel):
    values: dict[str, str]


class FilesBody(BaseModel):
    files: list[str]


class PairBody(BaseModel):
    left: str = ""
    right: str = ""


class MessagesBody(BaseModel):
    messages: list[str]


class TriggerBody(BaseModel):
    trigger: str


class NameBody(BaseModel):
    name: str
    description: str = ""


class TeamBody(BaseModel):
    name: str
    replace: bool = False


class CreatureBody(BaseModel):
    creature_id: str


def raised_creature(
    name: str,
    ws: Workspace = Depends(get_workspace),
    own_folder: Path | None = Depends(get_account_folder),
) -> dict[str, str]:
    """Which creature a request is about, for the ``raising.*`` operations."""
    try:
        folder = Path(ws.root) / "creatures" / sanitize_name(name)
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})
    return {
        "folder": str(folder),
        "workspace": ws.root,
        "works_in": str(own_folder or ""),
    }


def target_workspace(
    ws: Workspace | None = Depends(get_workspace_optional),
    paths: HostPaths = Depends(get_host_paths),
) -> Workspace:
    """The open workspace the caller may write to, else the project of the caller."""
    if ws is not None and not (paths.limited and paths.refuses(ws.root, "write")):
        return ws
    return _open_workspace(paths.own_project(create=True))


@router.post("/creatures", status_code=201)
async def begin(
    body: WishBody | None = None,
    ws: Workspace = Depends(get_workspace),
    own_folder: Path | None = Depends(get_account_folder),
    service: Any = Depends(get_service),
) -> dict[str, str]:
    """Make an empty creature under a name that is free, for the keeper to fill.

    The lists call it by the first line of ``wish`` until it gets a name.
    """

    def make() -> str:
        name = free_name(NEW, lambda one: (Path(ws.root) / "creatures" / one).exists())
        ws.scaffold_creature(name, None, starter="blank")
        return name

    name = await asyncio.to_thread(make)
    if body is not None and body.wish.strip():
        at = raised_creature(name, ws, own_folder)
        await ask_here(service, "raising.begun", at=at, wish=body.wish)
    return {"name": name}


@router.get("/creatures")
async def marks(
    ws: Workspace = Depends(get_workspace), service: Any = Depends(get_service)
) -> dict[str, str]:
    """Which creatures wait for the user (``asks``) or are at work (``busy``)."""
    folder = str(Path(ws.root) / "creatures")
    return await ask_here(service, "raising.marks", creatures=folder)


@router.get("/creatures/{name}")
async def look(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """Both conversations of a creature; ``moved_to`` alone when it has another name.

    A trial that does nothing takes over what changed in the files first.
    """
    if not Path(at["folder"]).is_dir():
        found = await ask_here(service, "raising.look", at=at)
        if found.get("moved_to"):
            return found
        name = Path(at["folder"]).name
        raise HTTPException(404, detail={"code": "not_found", "message": name})
    return await ask_here(service, "raising.look", at=at)


@router.post("/creatures/{name}/open")
async def open_conversation(
    body: KindBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    return await ask_here(service, "raising.open", at=at, kind=body.kind)


@router.post("/creatures/{name}/start-over")
async def start_over(
    body: KindBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    return await ask_here(service, "raising.start_over", at=at, kind=body.kind)


@router.post("/creatures/{name}/works-in")
async def work_in(
    body: FolderBody,
    at: dict[str, str] = Depends(raised_creature),
    paths: HostPaths = Depends(get_host_paths),
    service: Any = Depends(get_service),
) -> dict:
    """Have the trial work in another folder."""
    paths.check(body.folder, "write")
    return await ask_here(service, "raising.work_in", at=at, folder=body.folder)


@router.post("/creatures/{name}/wake")
async def wake(
    body: TriggerBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Send the trial now what one of its timers or schedules sends when it is due."""
    return await ask_here(service, "raising.wake", at=at, trigger=body.trigger)


@router.post("/creatures/{name}/values", dependencies=[Depends(verify_admin_token)])
async def give(
    body: ValuesBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Keep values for the ``${VAR}`` of its config in the key store of KT.

    An empty value is forgotten.
    """
    return await ask_here(service, "raising.give", at=at, values=body.values)


@router.get("/creatures/{name}/before")
async def before(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """The creature as it was when the user last asked the keeper for something."""
    return await ask_here(service, "raising.before", at=at)


@router.post("/creatures/{name}/restore")
async def restore(
    body: FilesBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Make files of the creature what they were then."""
    return await ask_here(service, "raising.restore", at=at, files=body.files)


@router.get("/creatures/{name}/generations")
async def generations(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """The generations of a creature, the newest first, and what it was tried with."""
    return await ask_here(service, "raising.generations", at=at)


@router.post("/creatures/{name}/generations/{generation}")
async def go_back(
    generation: str,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Make the creature what it was in a generation, and end the comparison."""
    return await ask_here(service, "raising.go_back", at=at, generation=generation)


@router.post("/creatures/{name}/compare")
async def compare(
    body: PairBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Load two generations beside each other; an empty one is the present state."""
    return await ask_here(
        service, "raising.compare", at=at, left=body.left, right=body.right
    )


@router.post("/creatures/{name}/compare/say")
async def say_to_both(
    body: MessagesBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Give both the same messages, one after the other."""
    return await ask_here(service, "raising.say_to_both", at=at, messages=body.messages)


@router.delete("/creatures/{name}/compare")
async def end_comparison(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """Leave the comparison; the creature stays as it is."""
    return await ask_here(service, "raising.end_comparison", at=at)


@router.post("/creatures/{name}/name")
async def rename(
    body: NameBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict[str, str]:
    """Give the creature another name; its conversations go along."""
    try:
        name = sanitize_name(body.name)
        await ask_here(
            service,
            "raising.rename",
            at=at,
            name=name,
            description=body.description,
        )
    except FileExistsError as e:
        raise HTTPException(409, detail={"code": "name_exists", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})
    return {"name": name}


@router.get("/sessions/{session_id}")
async def team_of(
    session_id: str,
    ws: Workspace = Depends(target_workspace),
    service: Any = Depends(get_service),
) -> dict:
    """The name its team would be saved under, and whether that is taken."""
    found = await ask_here(
        service, "raising.team_of", session_id=session_id, workspace=ws.root
    )
    return {**found, "root": ws.root}


@router.post("/sessions/{session_id}/team", status_code=201)
async def save_team(
    session_id: str,
    body: TeamBody,
    ws: Workspace = Depends(target_workspace),
    service: Any = Depends(get_service),
) -> dict:
    """Save the team as a recipe; 409 for a name that has one, without ``replace``."""
    saved = await ask_here(
        service,
        "raising.save_team",
        session_id=session_id,
        workspace=ws.root,
        name=body.name,
        replace=body.replace,
    )
    return {**saved, "root": ws.root}


@router.post("/sessions/{session_id}/creature", status_code=201)
async def creature_from(
    session_id: str,
    body: CreatureBody,
    ws: Workspace = Depends(target_workspace),
    service: Any = Depends(get_service),
) -> dict:
    """Make a creature of one in the session, with a file of what was said."""
    made = await ask_here(
        service,
        "raising.creature_from",
        session_id=session_id,
        creature_id=body.creature_id,
        workspace=ws.root,
    )
    return {**made, "root": ws.root}
