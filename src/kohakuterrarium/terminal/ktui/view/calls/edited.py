"""What the file calls of a run changed, in the few words of its folded line."""

from pathlib import PurePath
from typing import Any

from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.view.calls.change import (
    change_lines,
    compared,
    counts,
)
from kohakuterrarium.terminal.ktui.words import many
from kohakuterrarium.utils.wording.signs import signs_shown

NAME_CELLS = 40


class Edited:
    """The files changed so far, with the lines that came and went in each."""

    def __init__(self) -> None:
        self._files: dict[str, tuple[int, int]] = {}

    def add(self, tool: str, args: Any) -> bool:
        """A call of ``tool`` succeeded; whether it changed a file."""
        change = _change(tool, args)
        if change is None:
            return False
        path = str(args["path"])
        came, went = self._files.get(path, (0, 0))
        self._files[path] = (came + change[0], went + change[1])
        return True

    def said(self) -> str:
        """``app.py +12 -3, 2 more files``: the file that changed most, then how many others."""
        path, change = max(self._files.items(), key=lambda file: sum(file[1]))
        signs = (f"{sign}{n}" for sign, n in zip("+-", change) if n)
        named = PurePath(path.replace("\\", "/")).name or path
        name = one_line(signs_shown(named), NAME_CELLS)
        file = " ".join((name, *signs))
        others = len(self._files) - 1
        if not others:
            return file
        return many(
            others, "{file}, {n} more file", "{file}, {n} more files", file=file
        )


def _change(tool: str, args: Any) -> tuple[int, int] | None:
    """The lines that come and go with a call; None when it changes no file."""
    if not isinstance(args, dict) or not args.get("path"):
        return None
    match tool:
        case "edit" if args.get("diff"):
            diff = {"name": "diff", "value": str(args["diff"])}
            return counts(change_lines("edit", [diff]) or [])
        case "edit" if "old" in args:
            return counts(_compared(args))
        case "multi_edit" if isinstance(args.get("edits"), list):
            edits = [edit for edit in args["edits"] if isinstance(edit, dict)]
            return counts(line for edit in edits for line in _compared(edit))
        case "write" if "content" in args:
            return counts(compared("", str(args["content"]).removesuffix("\n"), 0))
    return None


def _compared(edit: dict[str, Any]) -> list[tuple[str, str | None]]:
    return compared(str(edit.get("old", "")), str(edit.get("new", "")), 0)


__all__ = ["Edited"]
