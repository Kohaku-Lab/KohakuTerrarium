"""Search the history of a live or saved session by keywords, meaning, or both."""

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved_parts import member_files_or_404
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, ask_live
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

search_session_history = deferred(
    "kohakuterrarium.studio.sessions.search.search:search_session_history"
)

router = APIRouter()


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
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Search a session's history by keywords or meaning.

    ``type`` (repeatable) keeps only these types of event, ``tool`` only the
    calls and results of one tool.

    Multi-node sessions search every member's mirrored store and merge results by
    score because each worker records its own events. Standalone sessions use the
    same path with one member.
    """
    query = {"q": q, "mode": mode, "k": k, "agent": agent, "types": types, "tool": tool}
    members = await member_files_or_404(session_name, service, folders)

    async def search(name: str, path: Path) -> dict[str, Any]:
        try:
            return await ask_live(service, "sessions.search_history", name, **query)
        except SessionNotLiveError:
            return await search_session_history(path, **query)

    if len(members) == 1:
        return await search(session_name, members[0][1])
    # Each member contributes up to k candidates before the global trim.
    per_member = await asyncio.gather(*(search(*member) for member in members))

    merged = _merge_member_results(list(per_member), k)
    return {
        "session_name": session_name,
        "query": q,
        "mode": mode,
        "k": k,
        "count": len(merged),
        "results": merged,
    }
