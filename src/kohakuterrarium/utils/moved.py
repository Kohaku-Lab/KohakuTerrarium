"""Where a saved path is now, after KT's folder went to another computer or place.

``places.json`` in the config folder lists the places this KT was at, oldest first,
each with its config folder, the home folder of the user and the session folder, and
the folders of which the user told that they were moved. A path of one place is read
as the one of the present place, also when the other one was on Windows and this is
not. Every function here is blocking.
"""

import json
import ntpath
import os
import re
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Any, NamedTuple

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FILE = "places.json"
_WINDOWS = re.compile(r"[A-Za-z]:[\\/]|\\\\")
_file = ParsedFile(json.loads)


class Place(NamedTuple):
    """The folders KT had at one place; an unknown one is empty."""

    home: str
    user: str = ""
    sessions: str = ""


class _Move(NamedTuple):
    old: str
    new: str
    # Told by the user, KT's own folder, or a folder around it.
    kind: str


def here() -> Place:
    """The present place of this KT."""
    home = config_path()
    named = os.environ.get("KT_SESSION_DIR")
    sessions = coerce_fs_path(named) if named else home / "sessions"
    return Place(
        str(home), os.path.expanduser("~"), str(Path(os.path.abspath(sessions)))
    )


def _read() -> dict[str, Any]:
    try:
        found = _file.read(config_path() / FILE)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def places() -> list[Place]:
    """Every place this KT was at, the first one first."""
    found = []
    for row in _read().get("places") or []:
        if isinstance(row, dict) and row.get("home"):
            found.append(Place(*(str(row.get(name) or "") for name in Place._fields)))
    return found


def told() -> dict[str, str]:
    """The folders the user moved: where each was, and where it is."""
    found = _read().get("moved")
    return dict(found) if isinstance(found, dict) else {}


def note_place(*before: Place) -> None:
    """Remember the present place, and ``before`` as places it was at earlier.

    A KT that has no folder yet, or whose folder cannot be written, notes nothing.
    """
    if not config_path().is_dir():
        return
    known = places()
    seen = {_spelled(one) for one in known}
    new = [one for one in (*before, here()) if _spelled(one) not in seen]
    if not new:
        return
    # What was found out later was there earlier.
    first = [one for one in new if one in before]
    _write([*first, *known, *(one for one in new if one not in before)], told())


def tell_moved(old: str, new: str) -> None:
    """Remember that the folder ``old`` is at ``new`` now; the same twice forgets it.

    What was moved into ``old`` earlier is in ``new`` with it.
    """
    moved = {}
    for was, now in told().items():
        rest = _below(now, old)
        moved[was] = now if rest is None else os.path.join(new, *rest)
    moved = {was: now for was, now in moved.items() if not _same(was, old)}
    if not _same(old, new):
        moved[old] = new
    _write(places() or [here()], moved)


def _write(known: list[Place], moved: dict[str, str]) -> None:
    value = {"places": [one._asdict() for one in known], "moved": moved}
    try:
        write_json(config_path() / FILE, value)
    except OSError as exc:
        logger.warning("The place of KT cannot be noted", error=str(exc))


def _moves() -> list[_Move]:
    return once("moves of KT", _find_moves)


def _find_moves() -> list[_Move]:
    known = places()
    if not known:
        return []
    now = here()
    others = [place for place in known if place != now]
    said = [
        _Move(form, new, "told")
        for old, new in told().items()
        for form in _forms(old, [now, *others])
    ]
    found = sorted(said, key=lambda move: len(move.old), reverse=True)
    for name, kind in (("home", "own"), ("sessions", "around"), ("user", "around")):
        for place in reversed(others):
            old, new = getattr(place, name), getattr(now, name)
            if old and new and not _same(old, new):
                found.append(_Move(old, new, kind))
    return found


def _forms(path: str, known: list[Place]) -> list[str]:
    """``path``, and what it was called at the other places of this KT."""
    forms = {path: None}
    for name in Place._fields:
        folders = [folder for place in known if (folder := getattr(place, name))]
        for folder in folders:
            if (rest := _below(path, folder)) is not None:
                forms.update({str(pure_path(f).joinpath(*rest)): None for f in folders})
    return list(forms)


def has_moved() -> bool:
    """Whether any saved path may be somewhere else now."""
    return bool(_moves())


def now_at(path: str) -> str:
    """Where the absolute ``path`` that was saved is now; itself when nothing is known.

    What lies in KT's own folder is always in the present one, so that a copy never
    works in the folder it was made from. Anything else stays while it is there; what
    lay in an earlier home folder and is in neither has its place in the present one.
    """
    return once(("now", path), lambda: _now_at(path, _moves()))


def _now_at(path: str, moves: list[_Move]) -> str:
    if not moves or not is_absolute(path):
        return path
    is_there, place = _is_there(path), path
    for kind in ("told", "own", "around"):
        if kind == "own" and _below(path, here().home) is not None:
            return path
        if kind != "own" and is_there:
            continue
        for move in moves:
            rest = _below(path, move.old) if move.kind == kind else None
            if rest is None:
                continue
            now = os.path.join(move.new, *rest)
            if kind == "own" or os.path.exists(now):
                return now
            if kind == "around" and place == path:
                place = now
    return place


def found_at(path: Path) -> Path:
    """``path`` while it is there, else where :func:`now_at` finds it."""
    if not _moves() or path.exists():
        return path
    return Path(now_at(str(path)))


def follow(value: Any) -> Any:
    """``value`` with every path in it, also a key, as :func:`now_at` gives it."""
    moves = _moves()
    return _follow(value, moves) if moves else value


def _follow(value: Any, moves: list[_Move]) -> Any:
    match value:
        case str():
            return _now_at(value, moves)
        case list() | tuple():
            return type(value)(_follow(one, moves) for one in value)
        case dict():
            return {
                _follow(key, moves): _follow(one, moves) for key, one in value.items()
            }
    return value


def first_at(path: str) -> PurePath:
    """Where ``path`` was at the first place of this KT, for names made from paths.

    What lies in the home folder of the user stays apart from what lies in the one of
    the first place while both are there.
    """
    found: PurePath = Path(path)
    known = places()
    if not known:
        return found
    # The folder that was moved itself says more than one around its new place.
    for old, new in sorted(told().items(), key=lambda move: len(move[1])):
        rest = _below(path, new)
        if rest is not None and not _is_there(old):
            found = pure_path(old).joinpath(*rest)
    first, later = known[0], [here(), *known[1:]]
    for name in ("home", "user"):
        old = getattr(first, name)
        if not old or _below(str(found), old) is not None:
            continue
        if name == "user" and _is_there(old):
            continue
        for place in later:
            new = getattr(place, name)
            rest = _below(str(found), new) if new else None
            if rest is not None:
                return pure_path(old).joinpath(*rest)
    return found


def spelled(path: PurePath) -> str:
    """The text of ``path`` that is the same for each way to write it on its system."""
    text = str(path)
    return ntpath.normcase(text) if isinstance(path, PureWindowsPath) else text


def pure_path(path: str) -> PurePath:
    """``path`` as the system it was written on reads it."""
    return PureWindowsPath(path) if _WINDOWS.match(path) else PurePosixPath(path)


def is_absolute(path: str) -> bool:
    """Whether ``path`` is a whole one, on this system or on another."""
    return path.startswith("/") or _WINDOWS.match(path) is not None


def _is_there(path: str) -> bool:
    """Whether ``path`` exists; one of another system never does."""
    return os.path.isabs(path) and os.path.exists(path)


def _below(path: str, folder: str) -> tuple[str, ...] | None:
    """The parts of ``path`` below ``folder``; None when it is not in there."""
    whole, root = pure_path(path), pure_path(folder)
    if type(whole) is not type(root) or not whole.is_relative_to(root):
        return None
    parts = whole.relative_to(root).parts
    return None if ".." in parts else parts


def _spelled(place: Place) -> tuple[str, ...]:
    return tuple(spelled(pure_path(folder)) if folder else "" for folder in place)


def _same(one: str, other: str) -> bool:
    return spelled(pure_path(one)) == spelled(pure_path(other))


__all__ = [
    "FILE",
    "Place",
    "first_at",
    "follow",
    "found_at",
    "has_moved",
    "here",
    "is_absolute",
    "note_place",
    "now_at",
    "places",
    "pure_path",
    "spelled",
    "tell_moved",
    "told",
]
