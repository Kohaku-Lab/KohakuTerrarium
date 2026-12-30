"""The saved sessions that are being converted to the present format, for every page."""

import asyncio
from typing import Any

from fastapi import Depends

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.session.files import same_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import conversions
from kohakuterrarium.studio.persistence.session_index import open_session_index
from kohakuterrarium.studio.persistence.session_index.folding import called
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem

router = Router()


def converting_rows(folders: SessionFolders) -> list[dict[str, Any]]:
    """The conversions of the caller's sessions, each with what the lists call the
    session (requires blocking)."""
    rows = []
    for path, standing in conversions():
        name = normalize_session_stem(path)
        found, folder = folders.locate(name, exact=True)
        if found is None or not same_session(found, path):
            continue
        known = open_session_index(folder).get(path.name) or {}
        rows.append({"name": name, **called([known]), **standing.told()})
    return rows


@router.get("/converting")
async def list_converting(
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """List the saved sessions that are being converted to the present format.

    ``done`` of ``total`` is the share of the whole conversion, and ``seconds`` how long
    it has taken so far. It goes on when no page looks, and begins anew when KT ends.
    """
    return {"converting": await asyncio.to_thread(converting_rows, folders)}


__all__ = ["converting_rows", "router"]
