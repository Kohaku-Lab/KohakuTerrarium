"""The text editor of the user: which one it is, and a file opened in it."""

import os
import shlex
import shutil
import subprocess
from pathlib import Path

NO_EDITOR = "No text editor found: set $EDITOR."


def chosen_editor() -> list[str]:
    """The command in ``$EDITOR``, else in ``$VISUAL``, as words; empty without one."""
    for name in ("EDITOR", "VISUAL"):
        if line := os.environ.get(name, "").strip():
            return _words(line)
    return []


def usual_editor() -> list[str]:
    """The editor that this system comes with; empty when it is not there."""
    name = "notepad" if os.name == "nt" else "nano"
    return [name] if shutil.which(name) else []


def open_file(path: Path, command: list[str]) -> int:
    """Open ``path`` with ``command``, wait until it is closed, and give its exit code.

    Raises:
        OSError: the editor cannot be started.
    """
    program = shutil.which(command[0]) or command[0]
    return subprocess.call([program, *command[1:], str(path)])


def edit_file(path: Path) -> int:
    """Open ``path`` for a command in a terminal; says why when that is not possible."""
    command = chosen_editor() or usual_editor()
    if not command:
        print(f"{NO_EDITOR}\n{path}")
        return 1
    try:
        return open_file(path, command)
    except OSError as exc:
        print(f"Cannot start the editor {command[0]}: {exc}\n{path}")
        return 1


def _words(line: str) -> list[str]:
    """``line`` as program and arguments; a program's bare path may hold spaces."""
    if Path(line).is_file():
        return [line]
    try:
        words = shlex.split(line, posix=os.name != "nt")
    except ValueError:
        return [line]
    if os.name == "nt":
        words = [word.strip("\"'") for word in words]
    return words


__all__ = ["NO_EDITOR", "chosen_editor", "edit_file", "open_file", "usual_editor"]
