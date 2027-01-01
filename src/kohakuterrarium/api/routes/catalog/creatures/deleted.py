"""Deleting a creature, a team or a part of the open workspace, and its way back.

What is deleted can come back for as many days as a conversation; each caller sees only
what they deleted.
"""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.routes.catalog._deps import get_workspace, not_written
from kohakuterrarium.api.routes.gems.gems import get_gems
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.reasons import said_in_all
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger

_open_workspace = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)
_parts_in_file = deferred(
    "kohakuterrarium.studio.editors.workspace.manifest:parts_in_file"
)
_shelf = deferred_module("kohakuterrarium.studio.editors.deleted.shelf")
_base_folder = deferred("kohakuterrarium.studio.editors.deleted.uses:base_folder")
_used_by = deferred("kohakuterrarium.studio.editors.deleted.uses:used_by")

logger = get_logger(__name__)

router = Router()


class DeletedBody(BaseModel):
    """The deletions that are meant, by their ``id``; without, all of them."""

    ids: list[str] | None = None


@router.delete("/creatures/{name}")
async def delete_creature(
    name: str,
    for_good: bool = False,
    ws: Workspace = Depends(get_workspace),
    paths: HostPaths = Depends(get_host_paths),
    folders: SessionFolders = Depends(get_session_folders),
    service: Callable[[], Any] = Depends(get_service_factory),
    gems: AccountManagers = Depends(get_gems),
) -> dict[str, Any]:
    """Delete a creature with all that is in its folder; its conversations go on.

    ``aside`` is what brings it back, "" when it is gone for good. ``users`` are the
    ``creatures``, ``teams`` and ``gems`` that are built on it.
    """
    rows = await gems.ask("list") if await asyncio.to_thread(gems.has_saved) else []
    done = await _deleted("creatures", name, for_good, ws, paths, folders, service)
    place = Path(done["place"])
    made = [row["name"] for row in rows if _is_made_of(row.get("creature"), place)]
    return {**done, "users": {**done["users"], "gems": made}}


@router.delete("/teams/{name}")
async def delete_team(
    name: str,
    for_good: bool = False,
    ws: Workspace = Depends(get_workspace),
    paths: HostPaths = Depends(get_host_paths),
    folders: SessionFolders = Depends(get_session_folders),
    service: Callable[[], Any] = Depends(get_service_factory),
) -> dict[str, Any]:
    """Delete a team, by the name of its folder. The creatures in it stay."""
    return await _deleted("teams", name, for_good, ws, paths, folders, service)


@router.delete("/modules/{kind}/{name}")
async def delete_part(
    kind: str,
    name: str,
    for_good: bool = False,
    ws: Workspace = Depends(get_workspace),
    paths: HostPaths = Depends(get_host_paths),
    folders: SessionFolders = Depends(get_session_folders),
    service: Callable[[], Any] = Depends(get_service_factory),
) -> dict[str, Any]:
    """Delete a part with the files beside it; ``users`` are who names it.

    ``together`` are the other parts that were in the same file.
    """
    return await _deleted(kind, name, for_good, ws, paths, folders, service)


@router.get("/deleted")
async def list_deleted(
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """What can still come back, the last one first: ``{items, bytes, days}``."""
    return await asyncio.to_thread(_listed, folders)


@router.post("/deleted/restore")
async def restore_deleted(
    body: DeletedBody,
    paths: HostPaths = Depends(get_host_paths),
    folders: SessionFolders = Depends(get_session_folders),
    service: Callable[[], Any] = Depends(get_service_factory),
) -> dict[str, Any]:
    """Bring them back to where they were.

    ``restored`` has the ``kind`` of each, the ``name`` it is opened by now, and the one
    it ``was`` called before, which somebody else may have by now.
    """
    restored, failed = [], []
    for entry in await asyncio.to_thread(_shelf.find, folders.own, body.ids):
        paths.check(entry.root, "write")
        row = _shelf.row_of(entry, 0)
        try:
            place = await asyncio.to_thread(_shelf.take_back, entry)
        except NotFoundError:
            continue
        except OSError as error:
            logger.warning(
                "Not brought back", folder=str(entry.folder), error=str(error)
            )
            failed.append(_refused(row, str(error)))
            continue
        kind, known = row["kind"], entry.about.get("record")
        if known:
            await _raising(service, "remember", str(entry.root), place, known=known)
        name = place.name if kind in _shelf.FOLDERS else place.stem
        told = {"id": entry.id, "kind": kind, "name": name, "was": row["name"]}
        restored.append({**told, "title": row["title"], "root": row["root"]})
    return {"restored": restored, "failed": failed}


@router.post("/deleted/delete")
async def end_deleted(
    body: DeletedBody, folders: SessionFolders = Depends(get_session_folders)
) -> dict[str, Any]:
    """Delete them for good; the list that is left, and ``failed``."""

    def end() -> dict[str, Any]:
        held = _shelf.end(_shelf.find(folders.own, body.ids))
        return {**_listed(folders), "failed": held}

    return await asyncio.to_thread(end)


def _is_made_of(ref: str | None, place: Path) -> bool:
    return bool(ref) and _base_folder(ref, place.parent) == place


def _listed(folders: SessionFolders) -> dict[str, Any]:
    days = days_kept()
    rows = [_shelf.row_of(one, days) for one in _shelf.deleted_in(folders.own)[::-1]]
    return {"items": rows, "bytes": sum(row["bytes"] for row in rows), "days": days}


async def _deleted(
    kind: str,
    name: str,
    for_good: bool,
    ws: Any,
    paths: HostPaths,
    folders: SessionFolders,
    service: Callable[[], Any],
) -> dict[str, Any]:
    def found() -> tuple[Path, dict[str, Any], int]:
        package = ws.package()
        if package is not None and not package["linked"]:
            message = f"{name} is part of the package {package['name']}"
            detail = {"code": "of_package", "message": message, **package}
            raise HTTPException(409, detail=detail)
        place = _shelf.place_of(ws, kind, name)
        spaces, own = [ws], Path(paths.own_project())
        if own.is_dir() and own.resolve() != Path(ws.root):
            spaces.append(_open_workspace(own))
        told = {"users": _used_by(spaces, kind, name, place), "together": []}
        if kind not in _shelf.FOLDERS:
            same = _parts_in_file(Path(ws.root), place)
            told["together"] = [part[1] for part in same if part != (kind, name)]
        return place, told, days_kept()

    try:
        place, others, days = await asyncio.to_thread(found)
    except FileNotFoundError as error:
        raise HTTPException(
            404, detail={"code": "not_found", "message": f"{error} not found"}
        )
    except ValueError as error:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(error)})
    known = None
    if kind in _shelf.FOLDERS:
        known = await _raising(service, "forget", ws.root, place)
    try:
        entry = await asyncio.to_thread(
            _shelf.put_aside, ws, kind, name, folders.own, known
        )
    except OSError as error:
        if known:
            await _raising(service, "remember", ws.root, place, known=known)
        raise not_written(error)
    row = _shelf.row_of(entry, days)
    gone = for_good or not days
    if gone:
        await asyncio.to_thread(_shelf.end, [entry])
    told = {"ok": True, "name": row["title"], "place": row["place"], "days": days}
    return {**told, "aside": "" if gone else entry.id, **others}


async def _raising(
    service: Callable[[], Any], name: str, root: str, folder: Path, **more: Any
) -> Any:
    """What Studio knows of a creature or team, where its conversations run."""
    at = {"folder": str(folder), "workspace": root}
    # A server without an engine here has loaded nothing of it.
    with suppress(KeyError):
        return await ask_here(service(), f"raising.{name}", at=at, **more)
    return None


def _refused(row: dict[str, Any], why: str) -> dict[str, Any]:
    refused = {"id": row["id"], "title": row["title"], "error": why}
    if said := said_in_all(why):
        refused["said"] = said
    return refused
