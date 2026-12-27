"""Expose per-creature scratchpad, trigger, environment, and runtime settings.

Service routing reaches each creature's home worker, while identifier resolution
accepts both canonical identifiers and session-scoped display names.
"""

import asyncio
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel

from kohakuterrarium.api.auth.host_paths import (
    HostPaths,
    get_host_paths,
    refusal_detail,
    require_unlimited,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.places.routes import chosen_place
from kohakuterrarium.api.routing import Router
from kohakuterrarium.core.memory.model import SESSION
from kohakuterrarium.errors import KTError, WorkspaceMoveError
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    machine_of,
    read_creature,
    resolve_creature_id,
)
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.modules.plugin.base import PluginLockedError
from kohakuterrarium.studio.persistence.artifacts.kept_copy import KeptCopy
from kohakuterrarium.studio.sessions.creature.times import drop_check, set_check
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class TimedCheck(BaseModel):
    """What a creature is told, and when: at one of the three times, or when ``what``
    happens on a device of the account."""

    prompt: str
    every_minutes: int | None = None
    hourly_at: int | None = None
    daily_at: str | None = None
    what: str | None = None
    which: str | None = None
    between: list[str] | None = None
    days: list[int | str] | None = None


class ScratchpadPatch(BaseModel):
    updates: dict[str, str | None]


class WorkingDirRequest(BaseModel):
    """``with_unused``: also the creatures beside it that nobody has written to yet."""

    path: str
    with_unused: bool = False


class NativeToolOptionsRequest(BaseModel):
    tool: str
    values: dict[str, Any] = {}


@router.get("/{session_id}/creatures/{creature_id}/scratchpad")
async def get_scratchpad(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Its entries by name; while it cannot answer, the notes its session file has."""

    async def kept(copy: KeptCopy) -> dict[str, str]:
        notes = (await copy.memory())["notes"]
        return {n["name"]: n["text"] for n in notes if n["where"] == SESSION}

    try:
        return await read_creature(
            service, session_id, creature_id, service.get_scratchpad, kept
        )
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.patch("/{session_id}/creatures/{creature_id}/scratchpad")
async def patch_scratchpad(
    session_id: str,
    creature_id: str,
    req: ScratchpadPatch,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.patch_scratchpad(cid, req.updates)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/{session_id}/creatures/{creature_id}/triggers")
async def list_triggers(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.list_triggers(cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.post("/{session_id}/creatures/{creature_id}/triggers")
async def add_check(
    session_id: str,
    creature_id: str,
    req: TimedCheck,
    service: TerrariumService = Depends(get_service),
):
    """Give a running creature a timed check of the user's own."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    return await set_check(service, cid, req.model_dump(exclude={"prompt"}), req.prompt)


@router.put("/{session_id}/creatures/{creature_id}/triggers/{trigger_id:path}")
async def change_check(
    session_id: str,
    creature_id: str,
    trigger_id: str,
    req: TimedCheck,
    service: TerrariumService = Depends(get_service),
):
    """Give one of its times another time or text; it keeps its name."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    when = req.model_dump(exclude={"prompt"})
    return await set_check(service, cid, when, req.prompt, trigger_id)


@router.delete("/{session_id}/creatures/{creature_id}/triggers/{trigger_id:path}")
async def remove_check(
    session_id: str,
    creature_id: str,
    trigger_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Take one of its times from a creature, also one it or its config set."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    return await drop_check(service, cid, trigger_id)


@router.get(
    "/{session_id}/creatures/{creature_id}/env",
    dependencies=[Depends(require_unlimited)],
)
async def get_env(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """The environment of the creature's machine; not for limited accounts."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.get_env(cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.get("/{session_id}/creatures/{creature_id}/system-prompt")
async def get_system_prompt(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.get_system_prompt(cid)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.get("/{session_id}/creatures/{creature_id}/working-dir")
async def get_working_dir(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        pwd = await service.get_working_dir(cid)
        return {"pwd": pwd}
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.put("/{session_id}/creatures/{creature_id}/working-dir")
async def set_working_dir(
    session_id: str,
    creature_id: str,
    req: WorkingDirRequest,
    service: TerrariumService = Depends(get_service),
    work: WorkFolders = Depends(get_work_folders),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    node = await machine_of(service, cid)
    info = await service.get_creature_info(cid)
    folder = req.path
    if info is None or not info.works_at:
        folder = await work.check(folder, service=service, node=node)
    try:
        applied = await _set_folder(service, node, cid, folder, req.with_unused)
    except WorkspaceMoveError:
        raise
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except (RuntimeError, PluginLockedError) as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"status": "saved", **applied}


class PlaceRequest(BaseModel):
    """Where a creature works from now on: another place, or in ``folder`` of the computer
    it lives on when ``works_at`` is empty. Only what is given changes."""

    works_at: str | None = None
    folder: str = ""
    package_tools_here: bool | None = None


@router.put("/{session_id}/creatures/{creature_id}/place")
async def set_place(
    session_id: str,
    creature_id: str,
    req: PlaceRequest,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
    work: WorkFolders = Depends(get_work_folders),
):
    """Let the tools of a creature work at another place; it is reached first, and when
    that fails nothing changes."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    asked: dict[str, Any] = {"creature_id": cid}
    if req.works_at is None:
        asked["allowed"] = bool(req.package_tools_here)
        do = "places.let_package_tools"
        return await _at_the_creature(service, creature_id, do, asked)
    if req.works_at:
        asked["works_at"] = await chosen_place(req.works_at, paths)
    else:
        node = await machine_of(service, cid)
        asked["works_at"] = ""
        asked["folder"] = await work.start_in(
            req.folder or None, service=service, node=node
        )
        asked["folder"] = asked["folder"] or ""
    asked["package_tools_here"] = req.package_tools_here
    try:
        return await _at_the_creature(service, creature_id, "places.work_at", asked)
    except (RuntimeError, PluginLockedError) as e:
        raise HTTPException(409, str(e))


@router.post("/{session_id}/creatures/{creature_id}/place/again")
async def reach_place_again(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Try the line to the place of a creature again now."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    asked = {"creature_id": cid}
    return await _at_the_creature(service, creature_id, "places.again", asked)


async def _at_the_creature(
    service: TerrariumService, name: str, do: str, asked: dict[str, Any]
) -> dict[str, Any]:
    """Ask the machine of a creature; 404 for one that is gone by now, by its ``name``."""
    try:
        return await service.node_call(do, asked, creature=asked["creature_id"])
    except KeyError:
        raise HTTPException(404, f"creature {name!r} not found")


async def _set_folder(
    service: TerrariumService, node: str, cid: str, folder: str, with_unused: bool
) -> dict[str, Any]:
    asked = {"creature_id": cid, "pwd": folder, "with_unused": with_unused}
    try:
        moved = await service.node_call("sessions.set_folder", asked, node=node)
    except NodeOperationError:
        # a worker of an earlier KT moves this creature only
        return {"pwd": await service.set_working_dir(cid, folder)}
    session = moved.pop("session_id", "")
    if session in (known := meta_for(service)):
        known[session]["pwd"] = moved["pwd"]
    return moved


def _allowed_changes(answer: dict[str, Any], paths: HostPaths) -> dict[str, Any]:
    """``answer`` without repositories and files the caller may not see."""
    if paths.everything:
        return answer
    root = answer.get("root")
    if root:
        paths.check(root)
        answer["files"] = [
            row
            for row in answer.get("files", [])
            if not paths.refuses(Path(root) / row["path"])
        ]
    answer["repos"] = [
        repo for repo in answer.get("repos") or [] if not paths.refuses(repo["root"])
    ]
    return answer


async def _open_changes(
    answer: dict[str, Any], work: WorkFolders, service: TerrariumService, node: str
) -> dict[str, Any]:
    """``answer`` without files and repositories not open to a limited account.

    A repository above an open folder stays, with the files inside that folder.
    """
    root = answer.get("root")
    if not root:
        return answer
    files, repos = answer.get("files") or [], answer.get("repos") or []
    judged = await work.judge(
        [root, *(repo["root"] for repo in repos), *(row["path"] for row in files)],
        service=service,
        node=node,
        base=root,
        access="read",
    )
    if judged.refusals[0] == "private":
        raise HTTPException(403, refusal_detail("private"))
    of_repos = judged.refusals[1 : 1 + len(repos)]
    of_files = judged.refusals[1 + len(repos) :]
    return {
        **answer,
        "files": [row for row, no in zip(files, of_files, strict=True) if not no],
        "repos": [
            repo for repo, no in zip(repos, of_repos, strict=True) if no != "private"
        ],
    }


@router.get("/{session_id}/creatures/{creature_id}/changes")
async def get_changes(
    session_id: str,
    creature_id: str,
    root: str | None = None,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
    work: WorkFolders = Depends(get_work_folders),
):
    """List the files that differ from the last commit where the creature works.

    ``root`` selects another repository from the answer's ``repos``.
    """
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        answer = await service.workspace_changes(cid, root)
        if not work.limited:
            return await asyncio.to_thread(_allowed_changes, answer, paths)
        node = await machine_of(service, cid)
        return await _open_changes(answer, work, service, node)
    except KTError:
        raise
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.get("/{session_id}/creatures/{creature_id}/diff")
async def get_diff(
    session_id: str,
    creature_id: str,
    path: str,
    old_path: str | None = None,
    root: str | None = None,
    context: int = Query(3, ge=0, le=100_000),
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
    work: WorkFolders = Depends(get_work_folders),
):
    """Return one changed file's hunks; ``path`` is relative to the repository."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        answer = await service.workspace_diff(
            cid, path, old_path=old_path, root=root, context=context
        )
        root = answer.get("root")
        for name in filter(None, (path, old_path)) if root else ():
            if work.limited:
                node = await machine_of(service, cid)
                await work.check(
                    name, service=service, node=node, base=root, access="read"
                )
            else:
                await asyncio.to_thread(paths.check, Path(root) / name)
        return answer
    except KTError:
        raise
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.get("/{session_id}/creatures/{creature_id}/native-tool-options")
async def get_native_tool_options(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        tools = await service.native_tool_inventory(cid)
        return {"tools": tools}
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


@router.put("/{session_id}/creatures/{creature_id}/native-tool-options")
async def set_native_tool_options(
    session_id: str,
    creature_id: str,
    req: NativeToolOptionsRequest,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        applied = await service.set_native_tool_options(cid, req.tool, req.values or {})
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"status": "saved", "tool": req.tool, "values": applied}
