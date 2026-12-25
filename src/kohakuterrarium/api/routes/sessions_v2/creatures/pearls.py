"""List, read, make, change, restore and delete the pearls of a creature."""

import asyncio
import json
from collections.abc import Awaitable
from typing import Literal

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers
from kohakuterrarium.api.answers.file_answer import file_answer
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    machine_of,
    place_to_read,
    resolve_creature_id,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.history.branch_paths import InvalidBranchViewError
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.persistence.artifacts.kept_copy import KeptCopy, kept_copies
from kohakuterrarium.studio.persistence.artifacts.source import pearl_source
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import creature_graph_id
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

delete_pearl_of = deferred(
    "kohakuterrarium.studio.sessions.pearls.deletion:delete_pearl_of"
)

delete_pearl_there = deferred(
    "kohakuterrarium.studio.sessions.pearls.deletion:delete_pearl_there"
)

saved_as = deferred("kohakuterrarium.studio.sessions.pearls.reading:saved_as")

logger = get_logger(__name__)

router = Router()

# How long one creature may keep the pearls of the others waiting.
SESSION_READ_SECONDS = 3.0

_BASE = "/{session_id}/creatures/{creature_id}/pearls"
_VERSION = _BASE + "/{pearl_id}/versions/{version_id}"


class NewPearl(BaseModel):
    """Text to keep as a pearl, or ``artifact``, a picture of the session."""

    kind: Literal["page", "doc", "code", "image"]
    title: str = ""
    content: str | None = None
    artifact: str | None = None


class OwnVersion(BaseModel):
    """The user's change; ``based_on`` is the version id it started from."""

    based_on: str
    content: str | None = None
    title: str | None = None


class PageError(BaseModel):
    """One script error; ``line`` counts in the page's own source, 0 when unknown."""

    message: str
    line: int = 0


class PageErrors(BaseModel):
    errors: list[PageError] = Field(max_length=100)


def _branch_view(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        view = json.loads(raw)
    except ValueError:
        view = None
    if not isinstance(view, dict):
        raise InvalidRequestError("branch_view must be a JSON object")
    return view


async def _read(service: TerrariumService, session_id: str, creature_id: str, op, **kw):
    """Read pearls where the creature lives, or here while its machine is away."""
    place = await place_to_read(service, session_id, creature_id)
    return await _read_at(service, *place, op, **kw)


async def _read_at(
    service: TerrariumService, cid: str, copy: KeptCopy | None, op: str, **kw
) -> dict:
    if copy is not None:
        return await _answer(getattr(copy, op)(**kw))
    return await _answer(getattr(service, op)(cid, **kw))


async def _call(service: TerrariumService, session_id: str, creature_id: str, op, **kw):
    """Run one pearl operation where the creature lives."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    return await _answer(getattr(service, op)(cid, **kw))


async def _answer(asked: Awaitable[dict]) -> dict:
    try:
        return await asked
    except NotFoundError:
        raise
    except KeyError as exc:
        # A creature on another machine reports a missing version this way.
        raise HTTPException(404, "This version is not in the session.") from exc
    except InvalidBranchViewError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{session_id}/pearls")
async def list_session_pearls(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """The pearls of every creature of the session, by creature id.

    Those of a machine that is away are read from this server's copy. One that
    cannot be read soon, such as a creature on a silent machine, is left out; its own
    request says why.
    """
    scope = record_of(service).team_of(service, session_id)
    ids = [c.creature_id for c in await service.list_creatures() if c.graph_id in scope]
    copies = await kept_copies(service, session_id)
    if not ids and not copies:
        raise HTTPException(404, f"Session not found: {session_id}")

    async def read(creature_id: str, pearls: Awaitable[dict]) -> dict | None:
        try:
            return await asyncio.wait_for(pearls, SESSION_READ_SECONDS)
        except Exception as exc:  # noqa: BLE001 - one creature never hides the others
            logger.debug("Pearls not read", creature_id=creature_id, error=str(exc))
            return None

    asked = {cid: service.list_pearls(cid) for cid in ids}
    asked |= {copy.creature_id: copy.list_pearls() for copy in copies}
    lists = await asyncio.gather(*(read(cid, one) for cid, one in asked.items()))
    found = zip(asked, lists, strict=True)
    return {"creatures": {cid: one for cid, one in found if one}}


@router.get(_BASE)
async def list_pearls(
    session_id: str,
    creature_id: str,
    branch_view: str | None = None,
    service: TerrariumService = Depends(get_service),
):
    """The creature's pearls with their versions, on the given or selected branch."""
    view = _branch_view(branch_view)
    return await _read(
        service, session_id, creature_id, "list_pearls", branch_view=view
    )


@router.get(_BASE + "/saved-as")
async def read_saved_names(
    session_id: str,
    creature_id: str,
    service: TerrariumService = Depends(get_service),
):
    """The ``session`` and ``creature`` its pearls have in ``/api/pearls``."""
    cid, copy = await place_to_read(service, session_id, creature_id)
    node = HOST_NODE if copy else await machine_of(service, cid)
    return await saved_as(service, node, cid, copy)


@router.get(_VERSION)
async def read_pearl_version(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    version_id: str,
    service: TerrariumService = Depends(get_service),
):
    """One version; a page comes with its source, data and saved state."""
    return await _read(
        service,
        session_id,
        creature_id,
        "read_pearl_version",
        pearl_id=pearl_id,
        version_id=version_id,
    )


@router.get(_VERSION + "/content")
async def read_pearl_content(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    version_id: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
):
    """The version's content file. It never changes, so browsers may keep it.

    That of a connected machine is read from the copy here, or in pieces from there.
    """
    named = {"pearl_id": pearl_id, "version_id": version_id}
    cid, copy = await place_to_read(service, session_id, creature_id)
    source = None if copy else await _answer(pearl_source(service, cid, **named))
    if source is not None:
        answer = file_answer(source, request.headers)
    else:
        found = await _read_at(service, cid, copy, "read_pearl_content", **named)
        media_type = found["media_type"]
        headers = untrusted_content_headers(media_type)
        answer = Response(found["content"], media_type=media_type, headers=headers)
    answer.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return answer


@router.post(_VERSION + "/restore")
async def restore_pearl(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    version_id: str,
    service: TerrariumService = Depends(get_service),
):
    """Append an earlier version as the newest one; returns the updated pearls."""
    return await _call(
        service,
        session_id,
        creature_id,
        "restore_pearl",
        pearl_id=pearl_id,
        version_id=version_id,
    )


@router.post(_VERSION + "/errors")
async def report_page_errors(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    version_id: str,
    body: PageErrors,
    service: TerrariumService = Depends(get_service),
):
    """Tell the creature with its next request what failed in the page the user has open."""
    return await _call(
        service,
        session_id,
        creature_id,
        "report_page_errors",
        pearl_id=pearl_id,
        version_id=version_id,
        errors=[error.model_dump() for error in body.errors],
    )


@router.post(_BASE)
async def make_pearl(
    session_id: str,
    creature_id: str,
    body: NewPearl,
    service: TerrariumService = Depends(get_service),
):
    """Keep text or a picture as a pearl; returns the pearls and its ``pearl_id``."""
    fields = body.model_dump()
    return await _call(service, session_id, creature_id, "make_pearl", **fields)


@router.post(_BASE + "/{pearl_id}/versions")
async def save_pearl(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    body: OwnVersion,
    service: TerrariumService = Depends(get_service),
):
    """Append the user's own version; ``409`` when a newer one exists than theirs."""
    return await _call(
        service,
        session_id,
        creature_id,
        "save_pearl",
        pearl_id=pearl_id,
        **body.model_dump(),
    )


@router.delete(_BASE + "/{pearl_id}")
async def delete_pearl(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
):
    """Delete a pearl with every version; returns the pearls left.

    What the chat says of making it stays, and the creature reads of the deletion
    with its next message. With ``node_waits`` the machines in ``node`` delete it
    once they are back.
    """
    cid, copy = await place_to_read(service, session_id, creature_id)
    if copy is None:
        return await _answer(_delete_running(service, cid, pearl_id))
    path, folder = await asyncio.to_thread(folders.locate, copy.graph_id)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_id}")
    key = copy.record_key
    waiting = await _answer(delete_pearl_of(service, path, folder, key, pearl_id))
    left = await copy.list_pearls()
    return {**left, "node": ", ".join(waiting), "node_waits": bool(waiting)}


async def _delete_running(
    service: TerrariumService, creature_id: str, pearl_id: str
) -> dict:
    """Delete a pearl where its creature runs, and from the copy here."""
    node = await machine_of(service, creature_id)
    done = None
    if node != HOST_NODE:
        graph_id = await creature_graph_id(service, creature_id)
        done = await delete_pearl_there(service, node, graph_id, creature_id, pearl_id)
    if done is None:
        return await service.delete_pearl(creature_id, pearl_id=pearl_id)
    waiting, copy = done
    try:
        pearls = await service.list_pearls(creature_id)
    except (KeyError, ConnectionError, TimeoutError):
        # The machine left meanwhile.
        pearls = await copy.list_pearls()
    return {**pearls, "node": ", ".join(waiting), "node_waits": bool(waiting)}
