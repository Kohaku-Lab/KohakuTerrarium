"""Decide whether a path lies in a set of folders, however it is spelled."""

import os
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Literal

from kohakuterrarium.utils.file.path import coerce_fs_path

Access = Literal["read", "write", "whole"]
Refusal = Literal["", "private", "outside"]


def _identity(path: Path) -> tuple[int, int] | None:
    """The device and file number, the same under every spelling of a path."""
    try:
        stat = path.stat()
    except (OSError, ValueError):
        return None
    return (stat.st_dev, stat.st_ino) if stat.st_ino else None


def _resolved(paths: Iterable[str | Path]) -> list[Path]:
    found = []
    for path in paths:
        try:
            found.append(coerce_fs_path(path).resolve())
        except (OSError, RuntimeError, ValueError):
            continue
    return found


def _marks(resolved: Iterable[Path]) -> set[object]:
    """What :func:`_is_marked` recognises the paths by: identity and spelling."""
    found: set[object] = set()
    for path in resolved:
        found.add(os.path.normcase(path))
        found.add(_identity(path))
    return found - {None}


def _is_marked(path: Path, marks: set[object]) -> bool:
    return os.path.normcase(path) in marks or _identity(path) in marks


def share_of(path: str | Path) -> str:
    """The network folder that holds ``path`` on Windows, empty for one of this disk."""
    drive = os.path.normcase(os.path.splitdrive(path)[0])
    for prefix in ("\\\\?\\", "\\\\.\\"):
        if drive.startswith(prefix):
            rest = drive.removeprefix(prefix)
            if rest.startswith("unc\\"):
                return "\\\\" + rest.removeprefix("unc\\")
            return "" if rest.endswith(":") else drive
    return drive if drive.startswith("\\\\") else ""


def places(path: Path) -> Iterator[Path]:
    """Where ``path`` leads: ``..`` followed on disk, and ``..`` taken out of the text."""
    for spelled in {path, Path(os.path.normpath(path))}:
        try:
            yield spelled.resolve()
        except (OSError, RuntimeError, ValueError):
            continue


class FolderScope:
    """The folders open to someone, and what stays closed inside them.

    ``own`` folders lie inside ``private`` ones and are open all the same;
    ``readable`` ones are open for reading. A ``named`` folder that belongs to the
    private part is left out. ``whole`` access moves or deletes a path with
    everything below it, which no open folder itself and nothing that holds a private
    path allows. With ``everywhere`` all that is not private is open too, an open
    folder itself included.
    """

    def __init__(
        self,
        named: Iterable[str | Path] = (),
        *,
        own: Iterable[str | Path] = (),
        readable: Iterable[str | Path] = (),
        private: Iterable[str | Path] = (),
        everywhere: bool = False,
    ) -> None:
        named, own, readable, private = map(tuple, (named, own, readable, private))
        #: The arguments as plain data, from which another process makes the same scope.
        self.given = {
            "named": [str(path) for path in named],
            "own": [str(path) for path in own],
            "readable": [str(path) for path in readable],
            "private": [str(path) for path in private],
            "everywhere": everywhere,
        }
        self.everywhere = everywhere
        self._outside: Refusal = "" if everywhere else "outside"
        closed = _resolved(private)
        self._private = _marks(closed)
        self._above = _marks({parent for path in closed for parent in path.parents})
        given = [*named, *own, *readable]
        self._shares = {
            share_of(path) for path in (*_resolved(given), *map(Path, given))
        }
        self._readable = _marks(_resolved(readable))
        self._open = _marks(_resolved(own))
        self.named = [
            path for path in _resolved(named) if self.refusal(path) != "private"
        ]
        self._open |= _marks(self.named)

    def refusal(
        self, value: str | Path, access: Access = "read", *, base: Path | None = None
    ) -> Refusal:
        """Why ``value`` may not be used, empty when it may; ``base`` starts relative paths."""
        try:
            path = coerce_fs_path(value)
        except (OSError, RuntimeError, ValueError):
            return self._outside
        full = base / path if base else path
        # Windows signs in to a network folder as soon as anything in it is looked at.
        share = "" if self.everywhere else share_of(full)
        if share and share not in self._shares:
            return self._outside
        found = [self.refusal_at(place, access) for place in places(full)]
        if not found or "private" in found:
            return "private" if found else self._outside
        return max(found)

    def refusal_at(self, path: Path, access: Access = "read") -> Refusal:
        """:meth:`refusal` of a path whose links are already followed."""
        if access == "whole" and _is_marked(path, self._above):
            return "private"
        for node in (path, *path.parents):
            if _is_marked(node, self._open):
                return self._outside if access == "whole" and node == path else ""
            if _is_marked(node, self._readable):
                return "" if access == "read" else "private"
            if _is_marked(node, self._private):
                return "private"
        return self._outside


__all__ = ["Access", "FolderScope", "Refusal", "places", "share_of"]
