"""Why a tool that the config of a creature names is not in the loaded creature."""

from pathlib import Path
from traceback import walk_tb
from typing import NamedTuple

from kohakuterrarium.bootstrap.tools import create_tool
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.raising.part.entry import Part


class Mistake(NamedTuple):
    """What is wrong with the code of a tool, and at which line of it, when that is known."""

    text: str
    line: int | None


def mistake_of(tool: Part) -> Mistake | None:
    """The mistake for which the own code of ``tool`` cannot be loaded; runs its
    top-level code (requires blocking)."""
    if tool.entry is None or tool.code is None:
        return None
    try:
        create_tool(tool.entry, ModuleLoader(tool.folder), strict=True)
    except Exception as exc:  # whatever the code of the user raises
        said = exc.__cause__ if isinstance(exc, ConfigError) and exc.__cause__ else exc
        while exc.__cause__ is not None:
            exc = exc.__cause__
        return Mistake(str(said), _line(exc, tool.code.path))
    return None


def _line(fault: BaseException, file: Path) -> int | None:
    if isinstance(fault, SyntaxError):
        return fault.lineno
    lines = [
        line
        for frame, line in walk_tb(fault.__traceback__)
        if Path(frame.f_code.co_filename) == file
    ]
    return lines[-1] if lines else None


__all__ = ["Mistake", "mistake_of"]
