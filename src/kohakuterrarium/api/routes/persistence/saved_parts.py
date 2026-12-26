"""The parts of a session that its page shows: one, or one of each machine of its team."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.repair.damage import damage_told
from kohakuterrarium.studio.persistence.live import (
    SessionNotLiveError,
    read_live,
    running_file,
)
from kohakuterrarium.studio.persistence.teams.teams import Part, parts_of
from kohakuterrarium.terrarium.service.service import TerrariumService


async def parts_or_404(
    name: str, service: TerrariumService, folders: SessionFolders
) -> list[Part]:
    """Every part of session ``name``, the leading one first and those gone last."""
    names = None
    try:
        live = await read_live(service, "sessions.team", name)
        path, names = Path(live["path"]), live["team"]
    except SessionNotLiveError:
        path = running_file(service, name)
        path = path or await asyncio.to_thread(folders.find, name)
    if path is None:
        raise HTTPException(404, f"Session not found: {name}")
    return await asyncio.to_thread(parts_of, path, folders.exact, names)


async def member_files_or_404(
    name: str, service: TerrariumService, folders: SessionFolders
) -> list[tuple[str, Path]]:
    """Name and file of every part that is there."""
    parts = await parts_or_404(name, service, folders)
    return [(part.name, part.path) for part in parts if part.path is not None]


async def read_part(
    service: TerrariumService,
    name: str,
    operation: str,
    args: dict[str, Any],
    path: Path | None,
    read: Callable[[], Any],
) -> Any:
    """What the node that writes a part says of it, else what ``read`` finds at ``path``."""
    try:
        return await read_live(service, operation, name, **args)
    except SessionNotLiveError:
        return await asyncio.to_thread(read_whole, [path] if path else [], read)


def read_whole(paths: Sequence[Path], read: Callable[[], Any]) -> Any:
    """What ``read`` finds in the files ``paths``; a damaged one is told by its name."""
    with damage_told(*paths):
        return read()


async def first_that_has(asked: list[Callable[[], Awaitable[Any]]]) -> Any:
    """The first answer; a part that has not what was asked for, or cannot be read, is
    passed over.

    When none has it, a refusal for another reason than that is raised first.
    """
    refused: list[Exception] = []
    for ask in asked:
        try:
            return await ask()
        except Exception as exc:  # noqa: BLE001 - raised when no part answers
            refused.append(exc)
    raise next(
        (one for one in refused if not isinstance(one, NotFoundError)), refused[0]
    )


__all__ = [
    "first_that_has",
    "member_files_or_404",
    "parts_or_404",
    "read_part",
    "read_whole",
]
