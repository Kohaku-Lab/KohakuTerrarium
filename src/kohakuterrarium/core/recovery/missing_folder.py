"""Tells that the working folder a creature is given is not there."""

import asyncio
import warnings
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.file_note import FOLDER_GONE
from kohakuterrarium.core.recovery.budget import tell_note
from kohakuterrarium.utils.file.look import is_dir, resolved

_LOOK_SECONDS = 2.0


class MissingFolderWarning(UserWarning):
    """A creature starts in a working folder that does not exist."""


def missing_folder(given: str | Path) -> str:
    """What is wrong with the working folder ``given``; empty when nothing is."""
    folder = resolved(given)
    if is_dir(folder):
        return ""
    fault = "is a file, not a folder" if folder.exists() else "does not exist"
    return (
        f"The working folder {folder.as_posix()} {fault} (given as {str(given)!r}). "
        "The creature starts, but its tools can do nothing there until the folder exists."
    )


def tell_missing_folder(given: str | Path) -> None:
    """Warn when the working folder ``given`` is not there."""
    if text := missing_folder(given):
        warnings.warn(MissingFolderWarning(text), stacklevel=2)


async def tell_folder_gone(agent: Any) -> None:
    """Show a line in the session when the working folder went away since the last turn."""
    executor = getattr(agent, "executor", None)
    folder = getattr(executor, "_working_dir", None)
    if folder is None:
        return
    try:
        look = asyncio.to_thread(Path(folder).is_dir)
        gone = not await asyncio.wait_for(look, _LOOK_SECONDS)
    except asyncio.TimeoutError:
        # A network drive that does not answer holds up no turn.
        return
    told, agent._folder_gone_told = agent._folder_gone_told, gone
    if gone and not told and agent.output_router is not None:
        tell_note(agent.output_router, {"kind": FOLDER_GONE, "folder": str(folder)})


__all__ = [
    "MissingFolderWarning",
    "missing_folder",
    "tell_folder_gone",
    "tell_missing_folder",
]
