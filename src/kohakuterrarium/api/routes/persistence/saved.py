"""Persistence saved — list / delete saved sessions.

Listings use the SessionIndex sidecar at
``<session_dir>/.kt-index.kvault``. The persistent SQLite index keeps listing
cost to one file open and one table scan instead of opening every
``.kohakutr`` file.

Queries use FTS5 BM25 ranking. Exact-match facets such as ``status``,
``config_type``, ``node_id``, and ``project`` filter the FTS hit set without
changing its relevance scores. Every row carries ``project`` (``{"id",
"name"}`` or ``None``) and ``kept_by`` (``{"kind", "id"}`` of the Gem whose own
session it is, or ``None``). ``studio`` names the creature that Studio raised in it
(``raised_in`` of ``lists/kept.py``); such rows come only with ``studio=true``.
The listing covers the folders the caller may
open sessions of (``SessionFolders``): an L4 user sees their own sessions, operators
also the shared ones, and a user of a lab host those shared ones they started.

``refresh=true`` incrementally reconciles only files whose ``(mtime, size)``
fingerprint changed. ``full_rescan=true`` rereads every file and is intended
for changes made outside the application. Concurrent refreshes are
single-flighted: bursts queue behind the running scan and at most one
trailing scan runs for the whole burst (see ``reconcile_guarded``), while
every refresh still reflects the changes that made the client ask.

The router mounts under both ``/api/persistence/saved`` and ``/api/sessions``
to preserve the session API URLs.
"""

import asyncio
import os
from collections.abc import Awaitable, Callable, Collection, Iterable, Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.nodes.scopes import (
    user_data_dir,
    user_id_for_session_dir,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.gems.coming import say_gems_coming
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.api.routes.persistence.lists.coming_rows import say_coming
from kohakuterrarium.api.routes.persistence.lists.kept import (
    call_starters,
    kept_names,
    raised_in,
    raised_now,
)
from kohakuterrarium.api.routes.persistence.lists.open_sessions import running_names
from kohakuterrarium.api.routes.persistence.projects.call import user_id_of
from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routes.persistence.saved_parts import member_files_or_404
from kohakuterrarium.api.routes.persistence.lists.open_rows import say_open_elsewhere
from kohakuterrarium.api.routes.persistence.lists.worker_rows import judge_worker_rows
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store.records.guests import GUESTS, guests_in
from kohakuterrarium.studio.node.sessions.letting_go import let_go
from kohakuterrarium.studio.persistence.deletion import Deletion, joined_into
from kohakuterrarium.studio.persistence.files.leftovers import (
    delete_leftovers,
    find_leftovers,
)
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.files.old import (
    delete_old_files,
    find_old_files,
)
from kohakuterrarium.studio.persistence.given_names import show_given
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_end
from kohakuterrarium.studio.persistence.projects import (
    annotate_rows,
    forget_marks,
    out_of_sight,
    marks_now,
    session_scope,
)
from kohakuterrarium.studio.persistence.session_index import (
    aggregate_stats,
    get_session_index_default,
    index_reading,
)
from kohakuterrarium.studio.persistence.session_index.folding import is_old_row
from kohakuterrarium.studio.persistence.session_index.joined import (
    JoinedIndex,
    as_one_index,
)
from kohakuterrarium.studio.persistence.session_index.only import (
    EVERYTHING,
    Only,
    choices,
)
from kohakuterrarium.studio.persistence.session_index.late_talk import look
from kohakuterrarium.studio.persistence.session_index.said.collect import (
    collect_said,
)
from kohakuterrarium.studio.persistence.session_index.store import page_of
from kohakuterrarium.studio.persistence.store import (
    all_versions_for_session,
    disk_usage_of,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.raising.record import Records
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions.deleting import delete_team, describe_team
from kohakuterrarium.studio.sessions.lifecycle import end_session
from kohakuterrarium.studio.sessions.registry import release_stale_store
from kohakuterrarium.terrarium.budding.copies import PLACE
from kohakuterrarium.terrarium.multi_node.record import awaited_graphs
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.disk_room import tells_full
from kohakuterrarium.utils.moment import moment

_BUD_COPIES = "kohakuterrarium.studio.persistence.files.bud_copies"
delete_bud_copies = deferred(f"{_BUD_COPIES}:delete_bud_copies")
list_bud_copies = deferred(f"{_BUD_COPIES}:list_bud_copies")

logger = get_logger(__name__)

router = Router()

MAX_LIST_LIMIT = 500
# How long one request reads what was said in sessions that a search has not seen yet.
READ_SECONDS = 1.0
# How often a deletion asks this computer to let go of files that are in use, and
# how long it waits in between.
TRIES = 4
RETRY_SECONDS = 0.25


class LeftFilesRequest(BaseModel):
    """Which rows of ``GET /left-files`` or ``GET /old-files`` to delete."""

    ids: list[str]


@router.get("/disk-usage")
async def get_disk_usage(folders: SessionFolders = Depends(get_session_folders)):
    """What the caller's saved sessions take on the disk: files in use, old files, search, media.

    The filesystem-only directory walk runs on the dedicated persistence
    executor so it cannot occupy the default thread pool shared by unrelated
    event-loop work.
    """
    return await run_in_persistence_executor(disk_usage_of, folders.whole())


@router.get("/left-files")
async def list_left_files(folders: SessionFolders = Depends(get_session_folders)):
    """The files that sessions left behind and no saved session shows any more.

    ``items`` has a row for each deleted session (``kind`` ``deleted_session``) and for
    each upgraded one whose older file is gone (``before_upgrade``: files that are in
    its newer folder too, or were deleted there).
    ``maybe_shown``: another saved session may still show some of them.
    """
    return await run_in_persistence_executor(_left_files, folders)


@router.post("/left-files/delete")
async def delete_left_files(
    req: LeftFilesRequest, folders: SessionFolders = Depends(get_session_folders)
):
    """Delete the left files of these ``ids``; returns the list, and ``kept`` ids."""

    def delete() -> dict:
        kept = delete_leftovers(_own_folders(folders), req.ids)
        return {**_left_files(folders), "kept": kept}

    return await run_in_persistence_executor(delete)


def _own_folders(folders: SessionFolders) -> list[Path]:
    """The folders whose files are all the caller's to delete."""
    return [folder for folder, owner in folders.listed() if owner is None]


def _left_files(folders: SessionFolders) -> dict:
    items = [one.describe() for one in find_leftovers(_own_folders(folders))]
    items.sort(key=lambda item: item["bytes"], reverse=True)
    return {
        "items": items,
        "files": sum(item["files"] for item in items),
        "bytes": sum(item["bytes"] for item in items),
    }


@router.get("/old-files")
async def list_old_files(folders: SessionFolders = Depends(get_session_folders)):
    """The files of an older format whose sessions go on in a newer file beside them.

    Only of sessions whose older files nobody wrote since. An older KT needs them to
    open these sessions, and KT to mend a damaged newer file.
    """
    return await run_in_persistence_executor(_old_files, folders)


@router.post("/old-files/delete")
async def delete_old_session_files(
    req: LeftFilesRequest, folders: SessionFolders = Depends(get_session_folders)
):
    """Delete the old files of these ``ids``; returns the list, and what is ``kept``."""

    def delete() -> dict:
        kept = delete_old_files(_own_folders(folders), req.ids)
        return {**_old_files(folders), "kept": kept}

    return await run_in_persistence_executor(delete)


def _old_files(folders: SessionFolders) -> dict:
    items = [one.describe() for one in find_old_files(_own_folders(folders))]
    items.sort(key=lambda item: item["bytes"], reverse=True)
    return {"items": items, "bytes": sum(item["bytes"] for item in items)}


@router.get("/bud-copies")
async def get_bud_copies(folders: SessionFolders = Depends(get_session_folders)):
    """The copies of Git projects that buds work in, on this computer.

    ``count`` and ``bytes`` are of all of them, ``items`` those in which no creature of
    an open session works. With ``session`` a saved session goes on in it.
    """
    return await run_in_persistence_executor(list_bud_copies, _bud_places(folders))


@router.post("/bud-copies/delete")
async def delete_copies_of_buds(
    req: LeftFilesRequest, folders: SessionFolders = Depends(get_session_folders)
):
    """Delete those of the copies ``ids`` in which nothing is lost, with their branches.

    Returns the list, and the ids of those that stay as ``kept``: they have work that
    is not merged, or a program uses them.
    """

    def delete() -> dict:
        places = _bud_places(folders)
        kept = delete_bud_copies(places, req.ids)
        return {**list_bud_copies(places), "kept": kept}

    return await run_in_persistence_executor(delete)


def _bud_places(folders: SessionFolders) -> list[tuple[Path, Path]]:
    """The folders of the caller's buds, each with the folder of their sessions."""
    found = []
    for session_dir in _own_folders(folders):
        _is_known, user_id = user_id_for_session_dir(session_dir)
        found.append(((user_data_dir(user_id) or config_dir()) / PLACE, session_dir))
    return found


@router.get("/stats")
async def get_session_stats(
    folders: SessionFolders = Depends(get_session_folders),
    service: Any = Depends(get_service),
):
    """Return aggregations over the sessions of the caller's list.

    ``by_status`` counts as running what the server runs, on every machine. No session
    store is opened. The synchronous KVault scan runs on the persistence executor to
    keep it off the event loop.
    """
    running = await _running_names(service)
    return await run_in_persistence_executor(
        lambda: aggregate_stats(folders.index(), running)
    )


@router.get("/reading")
async def get_index_reading(folders: SessionFolders = Depends(get_session_folders)):
    """How far the first look at the session files after a start is.

    ``reading`` is ``null``, or ``{"done", "total", "after_update"}`` while lists wait
    for it; ``after_update`` says that a new version of KT is the reason.
    """
    now = (index_reading(folder) for folder, _owner in folders.listed())
    found = next((one for one in now if one is not None), None)
    return {"reading": None if found is None else asdict(found)}


def _list_via_index(
    *,
    search: str = "",
    sort: str = "last_active",
    order: str = "desc",
    status: str | None = None,
    config_type: str | None = None,
    node_id: str | None = None,
    limit: int = 20,
    offset: int = 0,
    refresh: bool = False,
    full_rescan: bool = False,
    project: str | None = None,
    listed: Sequence[tuple[Path, str | None]],
    user_id: int | None = None,
    only: Only = EVERYTHING,
    of_gems: bool = True,
    read_seconds: float = 0.0,
    pinned_first: bool = False,
    running: Collection[str] | None = None,
) -> dict:
    """List indexed sessions through one synchronous executor entrypoint.

    ``listed`` is ``SessionFolders.listed()``. ``project`` and ``user_id`` select
    project membership from that user's saved projects. For a search, what was said in
    the sessions is read on for ``read_seconds``; ``unread`` counts those left over.
    With the names of the ``running`` sessions those that the user put away are left out.
    ``hidden`` counts what fits and is left out, the conversations of Studio with it.
    """
    limit = max(1, min(limit, MAX_LIST_LIMIT))
    offset = max(0, offset)
    parts = []
    kept: dict[str, dict[str, str]] = {}
    raised: dict[str, str] = {}
    for session_dir, owner in reversed(listed):
        index = get_session_index_default(session_dir)
        if refresh or full_rescan:
            look(session_dir, index, full_rescan=full_rescan)
        parts.insert(0, (index, owner))
        # A name means the first folder that has it.
        taken = index.names() if kept else set()
        kept = {name: by for name, by in kept.items() if name not in taken}
        kept |= kept_names(session_dir)
        raised = {name: at for name, at in raised.items() if name not in taken}
        raised |= raised_now(session_dir)
    index = as_one_index(*parts)
    search = search.strip()
    unread = collect_said(JoinedIndex(*parts), seconds=read_seconds) if search else None
    if not of_gems:
        only = replace(only, without=frozenset(kept))
    view, locations = session_scope(index, project, user_id=user_id)
    query = {
        "search": search,
        "status": status,
        "config_type": config_type,
        "node_id": node_id,
        "locations": locations,
    }
    marks = marks_now(index, user_id)
    reach = limit + offset
    fits = index.matching(only=replace(only, studio=True), reach=reach, **query)
    if running is not None and marks.hidden:
        away = out_of_sight(marks.hidden, fits, running)
        only = replace(only, without=only.without | away)
    rows = [row for row in fits if only.takes(row)]
    page = page_of(
        rows,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
        search=search,
        first=marks.pinned if pinned_first else (),
    )
    result = {**page.to_dict(), "hidden": len(fits) - len(rows)}
    if unread is not None:
        result["unread"] = unread
    annotate_rows(view, result.get("sessions", []))
    call_starters(result.get("sessions", []), *(folder for folder, _ in listed))
    records = [Records.at(session_dir) for session_dir, _owner in listed]
    # Only local working directories can be checked from this host. Remote
    # workers report their own ``pwd_exists`` value when resuming.
    for row in result.get("sessions", []):
        row.pop("owners", None)
        row["kept_by"] = kept.get(row["name"])
        row["converts"] = is_old_row(row)
        now = raised.get(row["name"])
        row["studio"] = raised_in(row.get("studio"), now, records)
        if row.get("node_id") or row.get("place"):
            continue
        pwd = row.get("pwd") or ""
        row["pwd_exists"] = (not pwd) or os.path.isdir(pwd)
    return result


@router.get("")
async def list_sessions(
    request: Request,
    limit: int = 20,
    offset: int = 0,
    search: str = "",
    refresh: bool = False,
    full_rescan: bool = False,
    sort: str = "last_active",
    order: str = "desc",
    status: str | None = None,
    config_type: str | None = None,
    node_id: str | None = None,
    project: str | None = None,
    after: str | None = None,
    before: str | None = None,
    creature: str = "",
    gems: bool = True,
    read: bool = False,
    hidden: bool = True,
    studio: bool = False,
    pinned_first: bool = False,
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
    service: Any = Depends(get_service),
):
    """List indexed sessions with search, sorting, facets, and pagination.

    ``search`` covers name, title, summary, config path, agents, working directory, who
    gave the session and what the user and the creatures said, as far as that is read;
    with ``read`` about a second is spent on more of it, and ``unread`` counts the
    sessions left over.
    ``sort=relevance`` uses BM25 order; other sort fields reorder the matching
    set. ``refresh`` reconciles changed fingerprints before listing, while
    ``full_rescan`` rereads every session file to account for external edits.
    ``project`` is a project id, or ``none`` for sessions without a folder.
    ``after`` and ``before`` are times of the last activity, ``creature`` a name in the
    session, and without ``gems`` the sessions that Gems live in are left out.
    Without ``hidden`` the sessions the user put away are, unless they run or ask, and
    without ``studio`` the conversations of Studio; ``hidden`` of the answer counts
    both. With ``pinned_first`` the pinned ones stand before the rest.
    """
    return await saved_rows(
        request.app,
        service,
        folders,
        user_id_of(user),
        search=search,
        sort=sort,
        order=order,
        status=status,
        config_type=config_type,
        node_id=node_id,
        limit=limit,
        offset=offset,
        refresh=refresh,
        full_rescan=full_rescan,
        project=project,
        only=Only(_moment(after), _moment(before), creature, studio=studio),
        of_gems=gems,
        read_seconds=READ_SECONDS if read else 0.0,
        pinned_first=pinned_first,
        running=None if hidden else await _running_names(service),
    )


async def saved_rows(
    app: Any,
    service: Any,
    folders: SessionFolders,
    user_id: int | None,
    **query: Any,
) -> dict:
    """One page of the caller's saved sessions, see :func:`_list_via_index`."""
    found = await run_in_persistence_executor(
        _list_via_index, listed=folders.listed(), user_id=user_id, **query
    )
    rows = found.get("sessions", [])
    judge_worker_rows(rows, service, getattr(service, "mirror", None))
    show_given(rows, "name")
    await run_in_persistence_executor(say_coming, app, folders, rows)
    await run_in_persistence_executor(say_gems_coming, app, folders, rows)
    await run_in_persistence_executor(say_open_elsewhere, folders, rows)
    return found


async def _running_names(service: Any) -> set[str]:
    """The saved names of the sessions that run, on every machine."""
    return await run_in_persistence_executor(
        running_names, service, await live_facts(service)
    )


def _moment(value: str | None) -> float | None:
    if not value:
        return None
    at = moment(value)
    if at is None:
        raise HTTPException(400, f"Not a time: {value}")
    return at


@router.get("/choices")
async def list_choices(folders: SessionFolders = Depends(get_session_folders)):
    """What the list can be narrowed to: ``oldest``, a time, and ``creatures`` by name."""
    return await run_in_persistence_executor(
        lambda: choices(folders.index().matching())
    )


async def session_names(
    session_name: str,
    team: bool,
    session_dir: Path,
    service: Any,
    folders: SessionFolders,
) -> list[str]:
    """The sessions of ``session_dir`` a request means: the one it names, or its team."""
    if not team:
        return [session_name]
    members = await member_files_or_404(session_name, service, folders)
    near = (session_dir.resolve(), (session_dir / MIRROR_FOLDER).resolve())
    names = [name for name, path in members if path.parent.resolve() in near]
    return names if len(names) > 1 else [session_name]


async def _free(files: list[Path], service: Any) -> None:
    """Have nobody start, resume or run a session of these files any more.

    A running session keeps its writer lock; deleting underneath it would fail
    with a lock error naming this same process. Ending the session first
    releases the store, the lock and the live-registry row.
    """
    try:
        running = await let_go(service, files)
    except NodeStoppedError:
        # Nothing runs then, and what ended the node may be this very session.
        running = []
    for session_id in running:
        await _end(service, session_id)
    for path in files:
        row = _live.live_sessions().get(path)
        if session_id := (row or {}).get("session_id"):
            await _end(service, session_id)
        # A store left open by a failed resume survives the stop above; closing
        # it here is what actually frees the writer lock.
        release_stale_store(service, path)
        _release_copy(service, normalize_session_stem(path))


async def _end(service: Any, session_id: str) -> None:
    try:
        await end_session(service, session_id)
    except Exception:
        logger.warning(
            "delete: stopping live session failed",
            session_id=session_id,
            exc_info=True,
        )


def _release_copy(service: Any, session_id: str) -> None:
    """Close the copy of a worker's session, unless a worker runs it."""
    mirror = getattr(service, "mirror", None)
    if mirror is not None and session_id not in graph_homes(service):
        mirror.release(session_id)


@router.get("/{session_name}/deletion")
async def describe_deletion(
    session_name: str,
    team: bool = False,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
):
    """What deleting a session concerns: its other files, its pearls, its machine.

    ``joined`` has the titles of the sessions that were joined into it. With ``team``
    that of its parts on all machines together.
    """
    session_dir = await run_in_persistence_executor(folders.folder_of, session_name)
    names = await session_names(session_name, team, session_dir, service, folders)
    found = await describe_team(
        service, names, session_dir, run=run_in_persistence_executor
    )
    if found is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    return found


@router.delete("/{session_name}")
@detachable
async def delete_session(
    session_name: str,
    artifacts: bool = False,
    team: bool = False,
    for_good: bool = False,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """Delete every file belonging to one logical saved session.

    For the days that are set it can come back whole: ``aside`` is the ``id`` that
    ``POST /deleted/restore`` takes, and the copies on other machines stay; ``frees`` is
    the room that its end would give, when the disk is short. With 0 days or ``for_good`` it goes for good at once: with ``artifacts`` its pictures, videos and other files
    too, unless another session may show them, and its desktops; the copies on the
    machines that ran it go now, or when the machine is back.

    Versioned and rollback files go together. The name is the exact one. A session that
    is still running is stopped first so its writer lock is released before the file
    family is detached. The sessions that were joined into it are deleted too, and with
    ``team`` those that are one with it on other machines, which the list shows as one
    row. A start or a resume that still goes on is ended.
    """
    session_dir = await run_in_persistence_executor(folders.folder_of, session_name)
    names = await session_names(session_name, team, session_dir, service, folders)
    joined = await run_in_persistence_executor(joined_into, names, session_dir)
    return await delete_named(
        session_name,
        [*names, *joined],
        session_dir,
        service,
        artifacts,
        joined=joined,
        user_id=user_id_of(user),
        for_good=for_good,
    )


def _files_of(names: list[str], session_dir: Path) -> list[Path]:
    return [p for name in names for p in all_versions_for_session(name, session_dir)]


async def delete_named(
    session_name: str,
    names: list[str],
    session_dir: Path,
    service: Any,
    artifacts: bool,
    shared: bool | None = None,
    *,
    joined: Iterable[str] = (),
    user_id: int | None = None,
    for_good: bool = False,
) -> dict[str, Any]:
    """Delete the sessions ``names``, listed as ``session_name``, after their resumes.

    ``shared`` says that another session may show their files, when that is known. The
    marks that the user has on them go too when they are gone for good. The answer names
    those of them that were ``joined`` into the others.
    """
    files = await run_in_persistence_executor(_files_of, names, session_dir)
    async with one_end(*files, how="deleted"):
        done = await _delete(
            session_name,
            names,
            session_dir,
            files,
            service,
            artifacts,
            shared,
            joined=list(joined),
            for_good=for_good,
        )
    if not done["aside"]:
        await run_in_persistence_executor(forget_marks, names, user_id=user_id)
    return done | {"joined": list(joined)}


async def _once_free(
    delete: Callable[[], Awaitable[tuple[Deletion, list[str]]]],
) -> tuple[Deletion, list[str]]:
    """The result of ``delete``, tried again while somebody has a file open."""
    for _ in range(TRIES - 1):
        try:
            return await delete()
        except (SessionLockedError, PermissionError) as exc:
            logger.info("a session to delete is in use", error=str(exc))
        await asyncio.sleep(RETRY_SECONDS)
    return await delete()


def _guests_of(files: list[Path]) -> set[str]:
    """The agents outside KT whose place goes with these files (requires blocking)."""
    guests: set[str] = set()
    for path in filter(Path.exists, files):
        try:
            meta = read_session_meta(path, keys=(GUESTS, SUCCESSOR_KEY))
        except Exception as error:  # noqa: BLE001 - a damaged file is deleted too
            logger.warning("Its guests are not known", path=str(path), error=str(error))
            continue
        # Those of a file that a merge replaced sit in the merged session.
        if not meta.get(SUCCESSOR_KEY):
            guests |= {*guests_in(meta)}
    return guests


async def _delete(
    session_name: str,
    names: list[str],
    session_dir: Path,
    files: list[Path],
    service: Any,
    artifacts: bool,
    shared: bool | None,
    *,
    joined: Collection[str],
    for_good: bool,
) -> dict[str, Any]:
    """Delete the sessions ``names`` with their ``files``, which nobody resumes meanwhile."""
    guests: set[str] = set()

    async def delete() -> tuple[Deletion, list[str]]:
        # A resume may have made a newer file of it meanwhile.
        now = await run_in_persistence_executor(_files_of, names, session_dir)
        await _free(list(dict.fromkeys([*files, *now])), service)
        guests.update(await run_in_persistence_executor(_guests_of, now))
        return await delete_team(
            service,
            names,
            session_dir,
            artifacts=artifacts,
            shared=shared,
            joined=joined,
            for_good=for_good,
            run=run_in_persistence_executor,
        )

    try:
        done, waiting = await _once_free(delete)
    except (HTTPException, NodeLostError, NodeStoppedError, RequestTimeoutError):
        raise
    except SessionLockedError as e:
        # The page says it in the language of the user.
        raise HTTPException(status_code=409, detail=str(e)) from e
    except OSError as e:
        if tells_full(e):
            raise
        # An open SQLite or WAL handle makes deletion a transient resource
        # conflict rather than an internal server failure.
        raise HTTPException(
            status_code=409,
            detail=f"Session file is in use and cannot be deleted yet: {e}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {e}")

    # What a start or an earlier try took away counts as well.
    gone = [path for path in files if not path.exists()]
    deleted_paths = list(dict.fromkeys([*done.files, *gone]))
    if not deleted_paths:
        raise HTTPException(
            status_code=404, detail=f"Session not found: {session_name}"
        )
    if guests and not done.aside:
        await run_in_persistence_executor(LinkKeys().forget, *guests)
    # A deleted session must not keep a live row: the history list reads those
    # rows and would otherwise show it as running — and un-deletable — until the
    # next boot prunes them.
    registry = _live.live_sessions()
    for path in deleted_paths:
        registry.remove(path)
    messages = getattr(service, "messages", None)
    if messages is not None:
        names = {normalize_session_stem(Path(path)) for path in deleted_paths}
        messages.forget(names | {session_name})
        forget_graphs(service, names & awaited_graphs(service))
    # File deletion also removes the corresponding session-index entries.
    return {
        "status": "deleted",
        "name": session_name,
        "files": [p.name for p in deleted_paths],
        "artifacts": done.artifacts,
        "desks_left": done.desks_left,
        "aside": done.aside,
        "frees": done.frees,
        "node": ", ".join(waiting or dict.fromkeys(copy.node for copy in done.workers)),
        "node_waits": bool(waiting),
    }
