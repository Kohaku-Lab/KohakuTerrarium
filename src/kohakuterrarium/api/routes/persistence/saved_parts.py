"""The parts of a session that its page shows: one, or one of each machine of its team, and
those that were removed from it on other machines."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.machines.holder import HOST_NODE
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


async def whole_or_404(
    name: str, service: TerrariumService, folders: SessionFolders
) -> list[Part]:
    """:func:`parts_or_404`, then those removed from the team, the oldest first."""
    parts = await parts_or_404(name, service, folders)
    return parts + await asyncio.to_thread(_removed_from, parts, folders)


def _removed_from(parts: list[Part], folders: SessionFolders) -> list[Part]:
    names = {part.name for part in parts}
    return [
        Part(
            row["name"],
            str(row.get("node_id") or HOST_NODE),
            path,
            removed=True,
            creatures=_called(row),
        )
        for path, row in folders.index(ready=False).removed_under(names)
    ]


def _called(row: dict[str, Any]) -> dict[str, str]:
    """The creatures of a row by what each recorded under. One that was alone had the name
    that the row says."""
    agents, shown = row.get("agents") or [], row.get("creatures") or []
    return dict(zip(agents, shown if len(agents) == len(shown) == 1 else agents))


async def member_files_or_404(
    name: str, service: TerrariumService, folders: SessionFolders
) -> list[tuple[str, Path]]:
    """Name and file of every part that is there and was not removed."""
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
    "whole_or_404",
]
