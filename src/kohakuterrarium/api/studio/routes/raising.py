"""Raising the creatures and teams of the open workspace, and making some from a session.

A creature has two conversations of its own: ``trial`` with itself and ``keeper``
with the creature of KT that builds it. Both are sessions like others, and the page
talks with them over the same socket. A team has the same, with all its creatures in
the trial; ``of`` says which of the two a request is about.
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
Of = Literal["creatures", "teams"]
# The folder of the workspace for each.
FOLDERS: dict[Of, str] = {"creatures": "creatures", "teams": "terrariums"}
NEW = "new-creature"


class WishBody(BaseModel):
    wish: str = ""


class KindBody(BaseModel):
    kind: Kind


class OpenBody(KindBody):
    # Whether the page shows teams, so that the keeper may make one.
    grows: bool = False


class FolderBody(BaseModel):
    folder: str


class ShownBody(BaseModel):
    what: str = ""


class ValuesBody(BaseModel):
    values: dict[str, str]


class FilesBody(BaseModel):
    files: list[str] = []
    # Of a team, the one whose files they are.
    member: str = ""
    # Whether the members of a team shall also talk with each other as they did then.
    talk: bool = False


class PairBody(BaseModel):
    left: str = ""
    right: str = ""
    # A plugin that the left one goes without.
    without: str = ""


class MessagesBody(BaseModel):
    messages: list[str]


class TriggerBody(BaseModel):
    trigger: str
    # Whose it is, in a team.
    creature: str = ""


class NameBody(BaseModel):
    name: str
    description: str = ""


class MemberBody(NameBody):
    # A creature of the workspace or a reference; without it an empty one is made.
    uses: str = ""
    channels: list[str] = []


class AloneBody(BaseModel):
    # Whether the creature is what it was before it became a team.
    as_before: bool = True


class TeamBody(BaseModel):
    name: str
    replace: bool = False


class CreatureBody(BaseModel):
    creature_id: str


def raised_creature(
    of: Of,
    name: str,
    ws: Workspace = Depends(get_workspace),
    own_folder: Path | None = Depends(get_account_folder),
) -> dict[str, str]:
    """Which creature or team a request is about, for the ``raising.*`` operations."""
    try:
        folder = Path(ws.root) / FOLDERS[of] / sanitize_name(name)
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})
    return {
        "folder": str(folder),
        "workspace": ws.root,
        "works_in": str(own_folder or ""),
    }


def has_files(at: dict[str, str]) -> bool:
    """Whether there is a creature or a team in that folder."""
    folder = Path(at["folder"])
    if folder.parent.name == FOLDERS["teams"]:
        return any((folder / f"terrarium.{end}").is_file() for end in ("yaml", "yml"))
    return folder.is_dir()


def _raised(found: dict[str, Any]) -> dict[str, Any]:
    """The answer of what may have made a team of a creature, or the other way round:
    ``of`` and ``name`` say what it is now."""
    folder = Path(found.pop("folder"))
    of = next(of for of, name in FOLDERS.items() if name == folder.parent.name)
    return {**found, "of": of, "name": folder.name}


def target_workspace(
    ws: Workspace | None = Depends(get_workspace_optional),
    paths: HostPaths = Depends(get_host_paths),
) -> Workspace:
    """The open workspace the caller may write to, else the project of the caller."""
    if ws is not None and not (paths.limited and paths.refuses(ws.root, "write")):
        return ws
    return _open_workspace(paths.own_project(create=True))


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
        at = raised_creature("creatures", name, ws, own_folder)
        await ask_here(service, "raising.begun", at=at, wish=body.wish)
    return {"name": name}


@router.get("/faces")
async def faces(
    ws: Workspace = Depends(get_workspace), service: Any = Depends(get_service)
) -> dict[str, str]:
    """The id of the picture of every creature of the workspace, by their folders."""
    folder = str(Path(ws.root) / FOLDERS["creatures"])
    return await ask_here(service, "raising.looks", creatures=folder)


@router.get("/{of}")
async def marks(
    of: Of, ws: Workspace = Depends(get_workspace), service: Any = Depends(get_service)
) -> dict[str, str]:
    """Which creatures wait for the user (``asks``) or are at work (``busy``)."""
    folder = str(Path(ws.root) / FOLDERS[of])
    return await ask_here(service, "raising.marks", creatures=folder)


@router.get("/{of}/{name}")
async def look(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """Both conversations of a creature; ``moved_to`` alone when it has another name,
    and ``became`` alone for a team that is that one creature again.

    A trial that does nothing takes over what changed in the files first.
    """
    if not has_files(at):
        found = await ask_here(service, "raising.look", at=at)
        if found.get("moved_to") or found.get("became"):
            return found
        name = Path(at["folder"]).name
        raise HTTPException(404, detail={"code": "not_found", "message": name})
    return await ask_here(service, "raising.look", at=at)


@router.post("/{of}/{name}/open")
async def open_conversation(
    body: OpenBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    return await ask_here(
        service, "raising.open", at=at, kind=body.kind, grows=body.grows
    )


@router.post("/{of}/{name}/start-over")
async def start_over(
    body: KindBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    return await ask_here(service, "raising.start_over", at=at, kind=body.kind)


@router.post("/{of}/{name}/works-in")
async def work_in(
    body: FolderBody,
    at: dict[str, str] = Depends(raised_creature),
    paths: HostPaths = Depends(get_host_paths),
    service: Any = Depends(get_service),
) -> dict:
    """Have the trial work in another folder."""
    paths.check(body.folder, "write")
    return await ask_here(service, "raising.work_in", at=at, folder=body.folder)


@router.post("/{of}/{name}/shown")
async def shown(
    body: ShownBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """The page has ``what`` of the creature open; the keeper hears it with the next
    message of the user."""
    await ask_here(service, "raising.show", at=at, what=body.what)
    return {}


@router.post("/{of}/{name}/wake")
async def wake(
    body: TriggerBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Send the trial now what one of its timers or schedules sends when it is due."""
    return await ask_here(
        service, "raising.wake", at=at, trigger=body.trigger, creature=body.creature
    )


@router.post("/{of}/{name}/values", dependencies=[Depends(verify_admin_token)])
async def give(
    body: ValuesBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Keep values for the ``${VAR}`` of its config in the key store of KT.

    An empty value is forgotten.
    """
    return await ask_here(service, "raising.give", at=at, values=body.values)


@router.get("/{of}/{name}/before")
async def before(
    member: str = "",
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """The creature as it was when the user last asked the keeper for something; with
    ``member`` that one of a team, and without it also which ``members`` changed."""
    return await ask_here(service, "raising.before", at=at, member=member)


@router.post("/{of}/{name}/restore")
async def restore(
    body: FilesBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Make files of the creature what they were then."""
    return await ask_here(
        service,
        "raising.restore",
        at=at,
        files=body.files,
        member=body.member,
        talk=body.talk,
    )


@router.get("/{of}/{name}/generations")
async def generations(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """The generations of a creature, the newest first, and what it was tried with."""
    return await ask_here(service, "raising.generations", at=at)


@router.post("/{of}/{name}/generations/{generation}")
async def go_back(
    generation: str,
    member: str = "",
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Make the creature what it was in a generation, and end the comparison.

    A team is all that it was then, or only one ``member`` of it.
    """
    return await ask_here(
        service, "raising.go_back", at=at, generation=generation, member=member
    )


@router.post("/{of}/{name}/compare")
async def compare(
    body: PairBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Load two generations beside each other; an empty one is the present state. With
    ``without`` the left one lacks that plugin."""
    return await ask_here(
        service,
        "raising.compare",
        at=at,
        left=body.left,
        right=body.right,
        without=body.without,
    )


@router.post("/{of}/{name}/compare/say")
async def say_to_both(
    body: MessagesBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Give both the same messages, one after the other."""
    return await ask_here(service, "raising.say_to_both", at=at, messages=body.messages)


@router.delete("/{of}/{name}/compare")
async def end_comparison(
    at: dict[str, str] = Depends(raised_creature), service: Any = Depends(get_service)
) -> dict:
    """Leave the comparison; the creature stays as it is."""
    return await ask_here(service, "raising.end_comparison", at=at)


@router.post("/{of}/{name}/name")
async def rename(
    body: NameBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict[str, str]:
    """Give the creature another name; its conversations go along."""
    return await _rename(service, at, body)


async def _rename(
    service: Any, at: dict[str, str], body: NameBody, member: str = ""
) -> dict[str, str]:
    try:
        name = sanitize_name(body.name)
        await ask_here(
            service,
            "raising.rename",
            at=at,
            name=name,
            description=body.description,
            member=member,
        )
    except FileExistsError as e:
        raise HTTPException(409, detail={"code": "name_exists", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})
    return {"name": name}


@router.post("/{of}/{name}/members", status_code=201)
async def add_creature(
    body: MemberBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Raise one creature more; a single one becomes a team with it, and its trial goes
    on there. ``of`` and ``name`` in the answer say what is raised then."""
    return _raised(
        await ask_here(
            service,
            "raising.add_creature",
            at=at,
            name=body.name,
            description=body.description,
            uses=body.uses,
            channels=body.channels,
        )
    )


@router.delete("/{of}/{name}/members/{member}")
async def remove_creature(
    member: str,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Take a creature out of the team; its files stay. The answer is as for adding."""
    return _raised(
        await ask_here(service, "raising.remove_creature", at=at, name=member)
    )


@router.post("/{of}/{name}/members/{member}/name")
async def rename_member(
    member: str,
    body: NameBody,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict[str, str]:
    """Give a creature of the team another name, and its folder in the workspace too."""
    return await _rename(service, at, body, member)


@router.post("/{of}/{name}/back-to-one")
async def back_to_one(
    body: AloneBody | None = None,
    at: dict[str, str] = Depends(raised_creature),
    service: Any = Depends(get_service),
) -> dict:
    """Raise only the creature again that the team grew from; its trial goes on, and the
    files of the others stay in the workspace."""
    as_before = body.as_before if body is not None else True
    return _raised(
        await ask_here(service, "raising.back_to_one", at=at, as_before=as_before)
    )
