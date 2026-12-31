"""A call on the copy of a given file works in the session that makes the call.

A fork, or a session joined from others, tells its model the places it told before, which
are in the other session. The copy such a call opens is the one beside the own session.
"""

import os
import re
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.files import COPIES, FOLDERS
from kohakuterrarium.llm.media.stored import DELETED_SUFFIX
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.limits import runs_code

_SLASH = r"[\\/]+"


def _places(sessions: Path) -> re.Pattern[str]:
    """The folder of one copy in any session of ``sessions``, as a path or a command
    writes it: with either slash, and with the drive as a shell names it."""
    drive, parts = sessions.drive, sessions.parts[1:]
    start = re.escape(drive)
    if len(drive) == 2:
        letter = drive[0]
        start = rf"(?:{letter}:|/mnt/{letter}|/cygdrive/{letter}|/{letter})"
    folder = "".join(_SLASH + re.escape(part) for part in parts)
    return re.compile(
        rf"(?P<before>{start}{folder}{_SLASH})(?P<session>[^\\/\"'<>|\r\n]+\.artifacts)"
        rf"(?P<after>{_SLASH}{COPIES}{_SLASH}(?P<digest>[0-9a-f]{{16}}))(?![0-9a-f])",
        re.IGNORECASE if os.name == "nt" else 0,
    )


class _Calls:
    """The copies of one session, and the calls that name those of another."""

    def __init__(self, store: Any, guard: Any) -> None:
        self._store, self._guard = store, guard
        self._artifacts = Path(os.path.abspath(store.artifacts_dir))
        self._pattern = _places(self._artifacts.parent)

    def settle(self, value: Any, inside: bool) -> Any:
        """``value`` with the own places; ``inside`` also where text goes on around them."""
        match value:
            case dict():
                return {key: self.settle(one, inside) for key, one in value.items()}
            case list():
                return [self.settle(one, inside) for one in value]
            case str() if COPIES in value:
                if inside:
                    return self._pattern.sub(self._own, value)
                found = self._pattern.match(value)
                return self._own(found) + value[found.end() :] if found else value
        return value

    def _own(self, found: re.Match[str]) -> str:
        name, digest = found["session"], found["digest"].lower()
        same = os.path.normcase(name) == os.path.normcase(self._artifacts.name)
        if same or not self._have(digest, self._artifacts.with_name(name)):
            return found[0]
        return f"{found['before']}{self._artifacts.name}{found['after']}"

    def _have(self, digest: str, other: Path) -> bool:
        """Whether the session has a copy of its own, made from ``other`` when the file
        was given to it as well."""
        folder = self._artifacts / COPIES / digest
        if not folder.is_dir():
            given = (self._artifacts / shelf for shelf in FOLDERS)
            if not any(any(shelf.glob(f"{digest}*")) for shelf in given):
                return False
            for file in _files(other / COPIES / digest):
                name = f"{COPIES}/{digest}/{file.name}"
                self._store.write_artifact(name, read_all(file))
        files = _files(folder)
        for file in files if self._guard is not None else ():
            self._guard.allow_session_path(file)
        return bool(files)


def _files(folder: Path) -> list[Path]:
    found = folder.iterdir() if folder.is_dir() else ()
    return [
        one for one in found if one.is_file() and not one.name.endswith(DELETED_SUFFIX)
    ]


def names_a_copy(value: Any) -> bool:
    """Whether the arguments of a call name the copy of a given file."""
    match value:
        case dict():
            return any(map(names_a_copy, value.values()))
        case list():
            return any(map(names_a_copy, value))
    return isinstance(value, str) and COPIES in value


def on_own_copies(
    args: dict[str, Any], tool: Any, store: Any, guard: Any
) -> dict[str, Any]:
    """``args`` with the session's own copies in the place of another's (blocking).

    A tool that runs code has them anywhere in its text, any other as a whole path.
    """
    return _Calls(store, guard).settle(args, runs_code(tool))


__all__ = ["names_a_copy", "on_own_copies"]
