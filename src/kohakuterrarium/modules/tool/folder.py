"""The folder in which the commands of a tool run."""

import os
from pathlib import Path
from typing import Any


def tool_folder(tool: Any, creature_folder: Path) -> Path | None:
    """What the ``working_dir`` option of ``tool`` names, or ``None`` without one.

    A relative one is a folder inside ``creature_folder``.
    """
    named = getattr(getattr(tool, "config", None), "working_dir", None)
    if not named:
        return None
    return Path(creature_folder, Path(os.path.expandvars(str(named))).expanduser())


def folder_problem(tool: Any, creature_folder: Path) -> str:
    """One sentence when the ``working_dir`` of ``tool`` is not a folder, else empty."""
    folder = tool_folder(tool, creature_folder)
    if folder is None or folder.is_dir():
        return ""
    return f"The working_dir of the tool {tool.tool_name!r} is not a folder: {folder}"


def command_place(tool: Any, context: Any) -> tuple[str, dict[str, Any]]:
    """The folder of a command, and what a ``subprocess_runner`` is told about it.

    The runner gets ``workspace``, the creature's own folder, when the command runs
    in another one.
    """
    own = Path(getattr(context, "working_dir", None) or Path.cwd())
    folder = tool_folder(tool, own)
    if folder is None:
        return str(own), {}
    return str(folder), {"workspace": str(own)}


__all__ = ["command_place", "folder_problem", "tool_folder"]
