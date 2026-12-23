"""List, read and restore the pearls a creature made."""

import json

from fastapi import APIRouter, Depends, HTTPException, Response

from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.history.branch_paths import InvalidBranchViewError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()

_BASE = "/{session_id}/creatures/{creature_id}/pearls"
_VERSION = _BASE + "/{pearl_id}/versions/{version_id}"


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


async def _call(service: TerrariumService, session_id: str, creature_id: str, op, **kw):
    """Run one pearl operation where the creature lives."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    try:
        return await getattr(service, op)(cid, **kw)
    except NotFoundError:
        raise
    except KeyError as exc:
        # A creature on another machine reports a missing version this way.
        raise HTTPException(404, "This version is not in the session.") from exc
    except InvalidBranchViewError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get(_BASE)
async def list_pearls(
    session_id: str,
    creature_id: str,
    branch_view: str | None = None,
    service: TerrariumService = Depends(get_service),
):
    """The creature's pearls with their versions, on the given or selected branch."""
    view = _branch_view(branch_view)
    return await _call(
        service, session_id, creature_id, "list_pearls", branch_view=view
    )


@router.get(_VERSION)
async def read_pearl_version(
    session_id: str,
    creature_id: str,
    pearl_id: str,
    version_id: str,
    service: TerrariumService = Depends(get_service),
):
    """One version; a page comes with its source, data and saved state."""
    return await _call(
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
    service: TerrariumService = Depends(get_service),
):
    """The version's content file. It never changes, so browsers may keep it."""
    found = await _call(
        service,
        session_id,
        creature_id,
        "read_pearl_content",
        pearl_id=pearl_id,
        version_id=version_id,
    )
    media_type = found["media_type"]
    headers = untrusted_content_headers(media_type)
    headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return Response(content=found["content"], media_type=media_type, headers=headers)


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
