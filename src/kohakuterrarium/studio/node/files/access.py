"""Judge a path of this machine for whoever asked the node."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.terrarium.service.open_folders import (
    CallerPlaces,
    closed_message,
    without_private,
)
from kohakuterrarium.utils.file.scope import Access, Refusal
from kohakuterrarium.utils.limits import current_limits

Judge = Callable[[str | Path, Access], Refusal]


def _nothing_refused(_path: str | Path, _access: Access = "read") -> Refusal:
    return ""


def judge_for(private_closed: bool, here: CallerPlaces | None = None) -> Judge:
    """The rule of the caller: its folders, or all but the own files of this node."""
    limits = current_limits()
    if limits is not None:
        return limits.refusal
    return without_private(here).refusal if private_closed else _nothing_refused


def _check(
    path: str | Path,
    access: Access,
    private_closed: bool,
    here: CallerPlaces | None = None,
) -> None:
    match judge_for(private_closed, here)(path, access):
        case "private":
            raise WorkspaceFileError(
                "denied", "This path belongs to KohakuTerrarium's own data"
            )
        case "outside":
            limits = current_limits()
            named = map(str, limits.scope.named) if limits is not None else ()
            raise WorkspaceFileError(
                "denied", closed_message(list(named), "this machine")
            )


async def check(
    path: str | Path, access: Access = "read", *, private_closed: bool
) -> None:
    """Raise :class:`WorkspaceFileError` when the caller may not use ``path``."""
    await asyncio.to_thread(_check, path, access, private_closed)


def checker(
    private_closed: bool, access: Access = "read", here: CallerPlaces | None = None
) -> Callable[[Path], None]:
    """:func:`check` for ``access``, to be called on a worker thread."""
    return lambda path: _check(path, access, private_closed, here)


def prune(node: dict[str, Any], judge: Judge) -> dict[str, Any]:
    """Drop the entries of a file tree or folder listing that ``judge`` refuses."""
    for key in ("children", "directories"):
        if node.get(key):
            node[key] = [
                prune(entry, judge)
                for entry in node[key]
                if not judge(entry["path"], "read")
            ]
    return node


__all__ = ["check", "checker", "judge_for", "prune"]
