"""Resume a saved session for an agent that manages KT, as the page does for a user."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.api.routes.persistence.resume.absent import folders_of
from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem

# Resumes the session of a file on a machine, or its whole team where that was; in the
# folder of that name, if there is one.
Open = Callable[[Any, Path, str | None, WorkFolders, str], Awaitable[None]]
# Set by the module of the route, which imports this one.
_open: list[Open] = []


def opens_for_managers(function: Open) -> Open:
    """Register what resumes a session as its route does."""
    _open[:] = [function]
    return function


async def open_saved(
    service: Any, path: Path, node: str | None, folder: str = ""
) -> None:
    """Resume the session of a file on ``node``, or its whole team where that was.

    It works in ``folder`` from then on, if one is given.

    What stands against it is raised as an error of the framework.
    """
    try:
        work = await asyncio.to_thread(folders_of, service)
        await _open[0](service, path, node, work, folder)
    except HTTPException as exc:
        detail = exc.detail
        said = detail.get("message") if isinstance(detail, dict) else detail
        kind = NotFoundError if exc.status_code == 404 else ConflictError
        raise kind(f"{normalize_session_stem(path)} was not resumed: {said}") from exc


__all__ = ["open_saved", "opens_for_managers"]
