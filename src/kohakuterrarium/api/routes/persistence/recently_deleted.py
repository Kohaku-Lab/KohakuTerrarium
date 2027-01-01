"""Deleted conversations that can still come back: ``/api/sessions/deleted``.

Mounted before the routes with a session name in the URL.
"""

from collections.abc import Collection
from pathlib import Path
from typing import Any

from fastapi import Depends
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.put_aside.files import Entry
from kohakuterrarium.session.reasons import said_in_all
from kohakuterrarium.studio.persistence.recently_deleted.days import (
    days_kept,
    keep_for,
)
from kohakuterrarium.studio.persistence.recently_deleted.guests import guests_of
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    deleted_in,
    row_of,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

_DELETED = "kohakuterrarium.studio.sessions.deletion.recently_deleted"
bring_back = deferred(f"{_DELETED}:bring_back")
end_for_good = deferred(f"{_DELETED}:end_for_good")

logger = get_logger(__name__)

router = Router()

# The rows of one answer: unless it is asked otherwise, and at most.
PAGE = 100
MOST = 10_000


class DeletedRequest(BaseModel):
    """The deletions that are meant, by the ``id`` of their rows; without, all of them."""

    ids: list[str] | None = None


class DaysRequest(BaseModel):
    """For how many days a deleted conversation can come back, 0 for not at all."""

    days: int


def _found(
    folders: SessionFolders, ids: Collection[str] | None = None
) -> list[tuple[Path, Entry]]:
    """The caller's deletions, each with its folder, the last one first (blocking)."""
    found = [
        (folder, entry)
        for folder, owner in folders.listed()
        for entry in deleted_in(folder)
        if (ids is None or entry.id in ids)
        and (owner is None or owner in (entry.about.get("owners") or ()))
    ]
    return sorted(found, key=lambda one: one[1].about["at"], reverse=True)


def _listed(
    folders: SessionFolders, limit: int = PAGE, offset: int = 0
) -> dict[str, Any]:
    days = days_kept()
    rows = [row_of(entry, days) for _folder, entry in _found(folders)]
    limit, offset = min(max(limit, 1), MOST), max(offset, 0)
    return {
        "items": rows[offset : offset + limit],
        "total": len(rows),
        "bytes": sum(row["bytes"] for row in rows),
        "days": days,
    }


@router.get("/deleted")
async def list_deleted(
    limit: int = PAGE,
    offset: int = 0,
    folders: SessionFolders = Depends(get_session_folders),
):
    """The deleted conversations that can still come back, the last one first.

    Each row has its ``id``, when it was ``deleted_at``, ``until`` when it stays, and what
    it was called; ``total`` counts all, ``bytes`` is what they take on the disk and
    ``days`` the setting.
    """
    return await run_in_persistence_executor(_listed, folders, limit, offset)


@router.post("/deleted/restore")
async def restore_deleted(
    req: DeletedRequest,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
):
    """Bring deleted conversations back to where they were.

    ``restored`` has the ``id`` and the ``name`` of each, which is another one than it
    ``was`` when somebody has the old name by now; ``failed`` those whose files are in
    use, with why. Agents outside KT that were in them need a new invitation.
    """
    restored, failed = [], []
    for _folder, entry in await _asked(folders, req.ids):
        guests = await run_in_persistence_executor(guests_of, entry.session_files())
        try:
            names = await bring_back(service, entry, run=run_in_persistence_executor)
        except NotFoundError:
            continue
        except OSError as error:
            logger.warning(
                "Not brought back", folder=str(entry.folder), error=str(error)
            )
            failed.append(_refused(entry, str(error)))
            continue
        if guests:
            await run_in_persistence_executor(LinkKeys().forget, *guests)
        row = row_of(entry, 0)
        name = names.get(row["name"], row["name"])
        told = {"id": entry.id, "name": name, "was": row["name"], "title": row["title"]}
        restored.append(told)
    return {"restored": restored, "failed": failed}


@router.post("/deleted/delete")
async def delete_deleted(
    req: DeletedRequest,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
):
    """Delete them for good; answers with the list that is left, and ``failed``."""
    by_folder: dict[Path, list[Entry]] = {}
    for folder, entry in await _asked(folders, req.ids):
        by_folder.setdefault(folder, []).append(entry)
    held: list[str] = []
    for folder, entries in by_folder.items():
        done = await end_for_good(
            service, entries, folder, run=run_in_persistence_executor
        )
        held += done.held
        if done.guests:
            await run_in_persistence_executor(LinkKeys().forget, *done.guests)
    left = await run_in_persistence_executor(_listed, folders)
    return left | {"failed": held}


@router.put("/deleted/days", dependencies=[Depends(verify_admin_token)])
async def set_days(
    req: DaysRequest, folders: SessionFolders = Depends(get_session_folders)
):
    """Set the days, also for what is deleted already; answers with the list."""
    await run_in_persistence_executor(keep_for, req.days)
    return await run_in_persistence_executor(_listed, folders)


async def _asked(
    folders: SessionFolders, ids: list[str] | None
) -> list[tuple[Path, Entry]]:
    found = await run_in_persistence_executor(_found, folders, ids)
    if ids and not found:
        raise NotFoundError("This conversation is not among the deleted ones")
    return found


def _refused(entry: Entry, why: str) -> dict[str, Any]:
    row = row_of(entry, 0)
    refused = {"id": entry.id, "title": row["title"] or row["name"], "error": why}
    if said := said_in_all(why):
        refused["said"] = said
    return refused
