"""Pearls of all saved sessions: what the creatures made, whether they run or not.

Mounted at ``/api/pearls``, with each pearl by itself below it. The list covers the
sessions the caller's session list shows and opens a session file only to read it,
once per change of that file.
"""

import asyncio
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel

from kohakuterrarium.api.answers.file_answer import file_answer
from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.dependencies import get_current_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.given.receiver import (
    GiveAnswer,
    GiveLook,
    GiveRequest,
    answer,
    folders_of,
    reach_of,
    receiver_of,
    tell,
)
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.saved import delete_named
from kohakuterrarium.api.routes.sessions_v2.creatures.pearls import OwnVersion
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import NotFoundError, SessionLockedError
from kohakuterrarium.session.given import GIVEN_KEY, is_only_a_pearl
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

delete_pearl_of = deferred(
    "kohakuterrarium.studio.sessions.pearls.deletion:delete_pearl_of"
)
change_pearl_of = deferred(
    "kohakuterrarium.studio.sessions.pearls.changing:change_pearl_of"
)
mark_of_pearls = deferred(
    "kohakuterrarium.studio.persistence.session_index.pearls.mark:mark_of_pearls"
)
give_pearl = deferred("kohakuterrarium.studio.sessions.pearls.giving:give_pearl")
outside_of_pearl = deferred(
    "kohakuterrarium.studio.sessions.pearls.giving:outside_of_pearl"
)
pearl_file_of = deferred("kohakuterrarium.studio.sessions.pearls.reading:pearl_file_of")
pearl_of = deferred("kohakuterrarium.studio.sessions.pearls.reading:pearl_of")
pearl_text_of = deferred("kohakuterrarium.studio.sessions.pearls.reading:pearl_text_of")
search_pearls = deferred(
    "kohakuterrarium.studio.persistence.session_index.pearls.search:search_pearls"
)
session_row = deferred(
    "kohakuterrarium.studio.persistence.session_index.pearls.search:session_row"
)

router = Router()

_PEARL = "/{session_name}/{creature}/{pearl_id}"
_VERSION = _PEARL + "/versions/{version_id}"

# How long one request reads files before it answers with what it has.
READ_SECONDS = 1.5


class PageState(BaseModel):
    """What a page sets of the state it keeps."""

    state: dict[str, Any]


class PageMessage(BaseModel):
    """What a page tells its creature; ``app`` marks what the page's own code says."""

    name: str
    data: dict[str, Any] = {}
    origin: Literal["app", "renderer"] = "app"


def _list_pearls(
    listed: Sequence[tuple[Path, str | None]], *, refresh: bool, **asked: Any
) -> dict[str, Any]:
    parts = []
    for session_dir, owner in listed:
        index = get_session_index_default(session_dir)
        if refresh:
            reconcile_guarded(session_dir, index, full_rescan=False)
        parts.append((index, owner))
    return search_pearls(JoinedIndex(*parts), seconds=READ_SECONDS, **asked)


def _files_of_workers(service: TerrariumService) -> set[str]:
    """The names of the copies here of what runs on other machines."""
    if (mirror := getattr(service, "mirror", None)) is None:
        return set()
    homes = graph_homes(service)
    return {mirror.path_of(one).name for one in homes if homes[one] != HOST_NODE}


async def pearls_mark(folders: SessionFolders, service: TerrariumService) -> Any:
    """Another value once a pearl in the caller's folders, or what its session is
    called, is another."""

    def read() -> list[int]:
        written = _files_of_workers(service)
        return [
            mark_of_pearls(get_session_index_default(folder), written, READ_SECONDS)
            for folder, _owner in folders.listed()
        ]

    return await run_in_persistence_executor(read)


@router.get("")
async def list_all_pearls(
    search: str = "",
    title_only: bool = False,
    kind: str | None = None,
    project: str | None = None,
    limit: int = 60,
    offset: int = 0,
    refresh: bool = False,
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """The newest version of each pearl, those changed last first.

    ``search`` covers the title, the creature, the session, its project and the text of
    pages, documents and code, with ``title_only`` just the title; ``cut`` counts the
    pearls not found whose text was not searched to its end. ``kind`` is ``page``,
    ``doc``, ``code`` or ``image``; ``project`` an id, or ``none``. ``unread`` counts the
    sessions not read yet: asking again goes on with them. ``refresh`` looks for new files
    first.
    """
    return await run_in_persistence_executor(
        _list_pearls,
        folders.listed(),
        search=search,
        title_only=title_only,
        kind=kind or None,
        project=project or None,
        limit=limit,
        offset=offset,
        refresh=refresh,
        user_id=user.id if user is not None else None,
    )


async def _find(folders: SessionFolders, name: str) -> tuple[Path, Path]:
    """The file of the session with exactly this name, and its folder."""
    path, folder = await asyncio.to_thread(folders.locate, name, exact=True)
    if path is None:
        raise HTTPException(404, f"Session not found: {name}")
    return path, folder


@router.get(_PEARL)
async def read_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """One pearl with its versions, by the names of its row; nothing is started for it.

    ``running`` names the session and creature it can be used with now, or is null.
    ``machine`` is the one that goes on with the session, with ``away`` while that is
    not connected; what this computer has of it is shown then. ``session`` is its row
    as in the list.
    """
    path, folder = await _find(folders, session_name)
    found = await pearl_of(service, path, creature, pearl_id)
    row = await run_in_persistence_executor(
        lambda: session_row(get_session_index_default(folder), path)
    )
    return {**found, "session": row}


@router.get(_VERSION)
async def read_pearl_version(
    session_name: str,
    creature: str,
    pearl_id: str,
    version_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """One version; a page comes with its source, data and saved state."""
    path, _ = await _find(folders, session_name)
    return await pearl_text_of(service, path, creature, pearl_id, version_id)


@router.get(_VERSION + "/content")
async def read_pearl_content(
    session_name: str,
    creature: str,
    pearl_id: str,
    version_id: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> Response:
    """The version's content file. It never changes, so browsers may keep it."""
    path, _ = await _find(folders, session_name)
    source = await pearl_file_of(service, path, creature, pearl_id, version_id)
    answer = file_answer(source, request.headers)
    answer.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return answer


@contextmanager
def _told_apart() -> Iterator[None]:
    """Answer 423 for a session another program has open, 404 for a missing pearl."""
    try:
        yield
    except SessionLockedError as exc:
        raise HTTPException(423, str(exc)) from exc
    except NotFoundError:
        raise
    except KeyError as exc:
        # A pearl missing on another machine is reported this way.
        raise HTTPException(404, "This pearl is not in the session.") from exc


async def _change(
    service: TerrariumService,
    folders: SessionFolders,
    pearl: tuple[str, str, str],
    do: str,
    **what: Any,
) -> dict[str, Any]:
    path, folder = await _find(folders, pearl[0])
    with _told_apart():
        return await change_pearl_of(service, path, folder, *pearl[1:], do, **what)


@router.post(_PEARL + "/versions")
async def save_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    body: OwnVersion,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Append the user's own version, whether the session runs or not.

    ``409`` when a newer one exists than theirs, ``503`` while the machine of the
    session is away and ``423`` while another program has the session open.
    """
    what = body.model_dump()
    pearl = session_name, creature, pearl_id
    return await _change(service, folders, pearl, "save", **what)


@router.post(_VERSION + "/restore")
async def restore_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    version_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Append an earlier version as the newest one; returns the updated pearls."""
    pearl = session_name, creature, pearl_id
    return await _change(service, folders, pearl, "restore", version_id=version_id)


@router.post(_PEARL + "/state")
async def set_pearl_state(
    session_name: str,
    creature: str,
    pearl_id: str,
    body: PageState,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Merge ``state`` into what a page keeps, whether the session runs or not."""
    pearl = session_name, creature, pearl_id
    await _change(service, folders, pearl, "state", state=body.state)
    return {"kept": True}


@router.post(_PEARL + "/messages")
async def send_pearl_message(
    session_name: str,
    creature: str,
    pearl_id: str,
    body: PageMessage,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Send a page's message to its creature, which has to run; returns the ``status``."""
    what = body.model_dump()
    pearl = session_name, creature, pearl_id
    return await _change(service, folders, pearl, "message", **what)


@router.get(_PEARL + "/give", dependencies=[Depends(get_current_user)])
async def look_before_giving_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    paths: HostPaths = Depends(get_host_paths),
) -> GiveLook:
    """What a copy of the pearl would bring from ``outside`` its creature's folder."""
    path, _ = await _find(folders, session_name)
    pearl = path, creature, pearl_id
    return GiveLook(outside=await outside_of_pearl(service, *pearl, reach_of(paths)))


@router.post(_PEARL + "/give", status_code=201)
async def give_pearl_copy(
    session_name: str,
    creature: str,
    pearl_id: str,
    body: GiveRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    paths: HostPaths = Depends(get_host_paths),
) -> GiveAnswer:
    """Copy the newest version, with what a page keeps, to the pearls of the person ``to``.

    They are told of it. The copy is theirs alone, without the conversation and the
    earlier versions, and has the pictures that it shows; ``pictures`` names those it
    goes without, and ``away`` the machine that has more and is not connected. 404 when
    nobody is called ``to``.
    """
    path, _ = await _find(folders, session_name)
    person = await receiver_of(body.to)
    into = await asyncio.to_thread(folders_of, person, user)
    pearl = path, creature, pearl_id
    made = await give_pearl(
        service, *pearl, into.sessions, user.username, reach_of(paths)
    )
    await asyncio.to_thread(tell, person, made, user.username)
    request.app.state.push.wake(person.id)
    return answer(person, made)


@router.delete(_PEARL)
async def delete_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Delete a pearl with every version, by the names its row in the list has.

    With ``node_waits``, the machines in ``node`` delete it from their copies of the
    session once they are back. Of a pearl that somebody gave its whole file goes.
    """
    path, folder = await _find(folders, session_name)
    meta = await asyncio.to_thread(read_session_meta, path, keys=(GIVEN_KEY,))
    if is_only_a_pearl(meta):
        await delete_named(session_name, [session_name], folder, service, True)
        return {"node": "", "node_waits": False}
    with _told_apart():
        waiting = await delete_pearl_of(service, path, folder, creature, pearl_id)
    return {"node": ", ".join(waiting), "node_waits": bool(waiting)}
