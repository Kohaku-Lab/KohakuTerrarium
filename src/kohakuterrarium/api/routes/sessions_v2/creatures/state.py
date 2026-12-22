"""Expose per-creature scratchpad, trigger, environment, and runtime settings.

Service routing reaches each creature's home worker, while identifier resolution
accepts both canonical identifiers and session-scoped display names.
"""

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.errors import KTError, WorkspaceMoveError
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.modules.plugin.base import PluginLockedError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


class ScratchpadPatch(BaseModel):
    updates: dict[str, str | None]


class WorkingDirRequest(BaseModel):
    path: str


class NativeToolOptionsRequest(BaseModel):
    tool: str
    values: dict[str, Any] = {}


@router.get("/{session_id}/creatures/{creature_id}/scratchpad")
async def get_scratchpad(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await service.get_scratchpad(cid)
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


@router.get("/{session_id}/creatures/{creature_id}/env")
async def get_env(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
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
):
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        applied = await service.set_working_dir(cid, req.path)
    except WorkspaceMoveError:
        raise
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except (RuntimeError, PluginLockedError) as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"status": "saved", "pwd": applied}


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


@router.get("/{session_id}/creatures/{creature_id}/changes")
async def get_changes(
    session_id: str,
    creature_id: str,
    root: str | None = None,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
):
    """List the files that differ from the last commit where the creature works.

    ``root`` selects another repository from the answer's ``repos``.
    """
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        answer = await service.workspace_changes(cid, root)
        return await asyncio.to_thread(_allowed_changes, answer, paths)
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
):
    """Return one changed file's hunks; ``path`` is relative to the repository."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        answer = await service.workspace_diff(
            cid, path, old_path=old_path, root=root, context=context
        )
        if answer.get("root"):
            for name in (path, old_path):
                if name:
                    await asyncio.to_thread(paths.check, Path(answer["root"]) / name)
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
