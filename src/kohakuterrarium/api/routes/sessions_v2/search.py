"""Search the history of a live or saved session by keywords, meaning, or both."""

import asyncio
from dataclasses import replace
from typing import Any

from fastapi import Depends, Query

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved_parts import whole_or_404
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, read_live
from kohakuterrarium.studio.persistence.teams.teams import Part, in_removed, with_keys
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

search_session_history = deferred(
    "kohakuterrarium.studio.sessions.search.search:search_session_history"
)
prepare_search = deferred(
    "kohakuterrarium.studio.sessions.search.search:prepare_search"
)

search_order = deferred("kohakuterrarium.studio.persistence.teams.left:search_order")
until_searched = deferred(
    "kohakuterrarium.studio.persistence.teams.left:until_searched"
)

logger = get_logger(__name__)

LEFT_OUT = "{n} creatures that left earlier were not searched."

# The longest a client may ask a search to wait for the index.
_LONGEST_WAIT = 30.0

router = Router()


def _merge_member_results(
    member_results: list[dict[str, Any]], k: int
) -> list[dict[str, Any]]:
    """Merge member results by descending score and retain the top ``k``.

    Full-text, vector, and reciprocal-rank fusion results expose comparable scores.
    Missing or invalid scores sort last so they cannot displace scored hits.
    """
    merged: list[dict[str, Any]] = []
    for payload in member_results:
        merged.extend(payload.get("results") or [])
    merged.sort(
        key=lambda r: (
            r.get("score", 0.0) if isinstance(r.get("score"), (int, float)) else 0.0
        ),
        reverse=True,
    )
    return merged[:k]


def _joined_reading(parts: list[dict[str, int]]) -> dict[str, int]:
    """How far the histories of all members are read; empty when they are complete."""
    behind = [part for part in parts if part]
    return {
        key: sum(part[key] for part in behind)
        for key in (("done", "total") if behind else ())
    }


async def _members(
    session_name: str, service: TerrariumService, folders: SessionFolders
) -> list[Part]:
    """The parts to search; a session without a team goes by the name it was asked by."""
    parts = await whole_or_404(session_name, service, folders)
    members = [part for part in parts if part.path is not None]
    alone = sum(not part.removed for part in members) == 1
    return [
        replace(part, name=session_name) if alone and not part.removed else part
        for part in members
    ]


async def _search_removed(
    removed: list[Part], query: dict[str, Any]
) -> list[dict[str, Any]]:
    """The results in those removed from a team, one after the other as long as there is
    time; a ``warning`` tells how many are left."""
    ordered = await asyncio.to_thread(search_order, removed, query["q"])
    found, over = [], until_searched()
    for at, part in enumerate(ordered):
        if over():
            found.append({"warning": LEFT_OUT.format(n=len(ordered) - at)})
            break
        try:
            answer = await search_session_history(part.path, **query)
        except Exception as exc:  # noqa: BLE001 - one part never hides the others
            logger.info("A part is not searched", path=str(part.path), error=str(exc))
            continue
        found.append(with_keys(answer, part))
    return found


@router.post("/{session_name}/search/prepare")
async def prepare_search_route(
    session_name: str,
    wait: float = Query(0.0, ge=0, le=_LONGEST_WAIT),
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, int]:
    """Bring a session's search index on, for somebody about to search.

    Answers after at most about ``wait`` seconds with ``{done, total}`` events, or
    empty when the whole history can be searched. A saved session comes on only
    during the call; ask again until it is complete.
    """
    members = await _members(session_name, service, folders)

    async def prepare(part: Part) -> dict[str, int]:
        name, path = part.name, part.path
        try:
            return await read_live(service, "sessions.prepare_search", name, wait=wait)
        except SessionNotLiveError:
            return await prepare_search(path, wait=wait)

    # Who was removed is read by the search itself.
    now = [part for part in members if not part.removed]
    return _joined_reading(await asyncio.gather(*map(prepare, now)))


@router.get("/{session_name}/search")
@router.get("/{session_name}/memory/search", include_in_schema=False)
async def search_session_route(
    session_name: str,
    q: str,
    mode: str = "auto",
    k: int = 10,
    agent: str | None = None,
    types: list[str] | None = Query(None, alias="type"),
    tool: str | None = None,
    wait: float | None = Query(None, ge=0, le=_LONGEST_WAIT),
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Search a session's history by keywords or meaning.

    ``type`` (repeatable) keeps only these types of event, ``tool`` only the
    calls and results of one tool. With ``wait`` a history not indexed after so many
    seconds is searched as far as it is, and ``reading`` says how far (``{done, total}``
    events); ``meaning`` says the same of the model behind the search by meaning.

    Multi-node sessions search every member's mirrored store and merge results by
    score because each worker records its own events. Standalone sessions use the
    same path with one member.
    """
    query = {"q": q, "mode": mode, "k": k, "agent": agent, "types": types, "tool": tool}
    if wait is not None:
        query["wait"] = wait
    members = await _members(session_name, service, folders)
    if (one := in_removed(agent, members)) is not None:
        part, query["agent"] = one
        return with_keys(await search_session_history(part.path, **query), part)
    removed = [part for part in members if part.removed]
    members = [part for part in members if not part.removed]

    async def search(part: Part) -> dict[str, Any]:
        try:
            return await read_live(
                service, "sessions.search_history", part.name, **query
            )
        except SessionNotLiveError:
            return await search_session_history(part.path, **query)

    if len(members) == 1 and not removed:
        return await search(members[0])
    # Each member contributes up to k candidates before the global trim.
    per_member = await asyncio.gather(*map(search, members))
    per_member += await _search_removed(removed, query)

    merged = _merge_member_results(list(per_member), k)
    behind = {
        key: _joined_reading([one.get(key) or {} for one in per_member])
        for key in ("reading", "meaning")
    }
    warned = dict.fromkeys(filter(None, (one.get("warning") for one in per_member)))
    behind["warning"] = "\n".join(warned)
    return {
        "session_name": session_name,
        "query": q,
        "mode": mode,
        "k": k,
        "count": len(merged),
        "results": merged,
        **{key: left for key, left in behind.items() if left},
    }
