"""What a task or message says about its files to somebody who did not see them."""

import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.core.known_files.reading import (
    STOPS,
    looks_like_file,
    paths_in,
    spellings,
    words_of,
)
from kohakuterrarium.core.known_files.record import KnownFiles, folded_name
from kohakuterrarium.utils.file.listing import FOLD, shown_path

_MAX_NAMES = 8
_MAX_FILES = 3
_STOP = re.compile(f"[{STOPS}]")
_NAME_GOES_ON = re.compile(r"[A-Za-z0-9_\-/\\]|\.[A-Za-z0-9]")
_ANOTHER_NAME = re.compile(r"[A-Za-z0-9_.\-]")
_FROM_HERE = re.compile(r"^(?:\.{0,3}/)+")


class Named(NamedTuple):
    """A name in a text that leads to no file, and the known files it fits."""

    written: str
    files: list[str]


def unclear_names(text: str, known: KnownFiles) -> list[Named]:
    """The names in ``text`` that are no file from the working folder but fit known ones."""
    folder = known.folder
    if folder is None:
        return []
    flat = folded_name(text).replace("\\", "/")
    found: dict[str, Named] = {}
    taken: list[tuple[int, int]] = []
    for name in sorted(known.names(), key=len, reverse=True):
        for start in _places(flat, name):
            end = start + len(name)
            if any(first <= start < last for first, last in taken):
                continue
            taken.append((start, end))
            begin = _begin(flat, start)
            if "." not in name and begin == start and not looks_like_file(name):
                continue
            if named := _fitting(text[begin:end], flat[:end], known, folder):
                found.setdefault(named.written, named)
    return sorted(found.values(), key=lambda one: text.find(one.written))


def _places(flat: str, name: str) -> Iterator[int]:
    """Where ``name`` stands in ``flat`` as a whole name."""
    at = flat.find(name) if name else -1
    while at >= 0:
        before = flat[at - 1] if at else " "
        if not _ANOTHER_NAME.match(before) and not _NAME_GOES_ON.match(
            flat, at + len(name)
        ):
            yield at
        at = flat.find(name, at + 1)


def _begin(flat: str, at: int) -> int:
    """Where the path begins whose last name starts at ``at``."""
    if at == 0 or flat[at - 1] != "/":
        return at
    while at and not _STOP.match(flat[at - 1]):
        at -= 1
    drive = at >= 2 and flat[at - 1] == ":" and flat[at - 2].isalpha()
    return at - 2 if drive and (at == 2 or _STOP.match(flat[at - 3])) else at


def _fitting(written: str, until: str, known: KnownFiles, folder: Path) -> Named | None:
    """The known files ``written`` may mean; None when it is a file or fits none."""
    forms = spellings(written)
    if forms[0].startswith(("//", "\\\\")) or any(_exists(folder, f) for f in forms):
        return None
    for form in reversed(forms):
        if os.path.splitdrive(form)[0] or form.startswith("~"):
            continue
        end = "/" + _FROM_HERE.sub("", folded_name(form).replace("\\", "/"))
        files = []
        for path in known.with_name(form):
            whole = folded_name(path).replace("\\", "/")
            shown = folded_name(shown_path(path, folder))
            if _stands_whole(until, whole) or (
                "/" in shown and _stands_whole(until, shown)
            ):
                return None
            if whole.endswith(end):
                files.append(path)
        if files:
            return Named(form, files)
    return None


def _stands_whole(until: str, path: str) -> bool:
    """Whether ``until`` ends with ``path``, spaces in it included, and no longer one."""
    at = len(until) - len(path)
    return until.endswith(path) and (at == 0 or bool(_STOP.match(until[at - 1])))


def _exists(folder: Path, written: str) -> bool:
    # A name of a folded list, or a server on the network.
    if written.startswith((FOLD, "//", "\\\\")):
        return False
    try:
        return (folder / os.path.expanduser(written)).exists()
    except (OSError, ValueError):
        return False


def names_said(named: list[Named], folder: Path | None) -> str:
    """``bar.py = src/deep/bar.py`` for each name; whole paths without a ``folder``."""
    said = []
    for one in named[:_MAX_NAMES]:
        files = [shown_path(path, folder) for path in one.files[:_MAX_FILES]]
        more = len(one.files) - len(files)
        text = " or ".join([*files, *([f"{more} more"] if more > 0 else [])])
        said.append(text if text == one.written else f"{one.written} = {text}")
    return "; ".join(said)


def task_note(task: Any, known: KnownFiles | None) -> str:
    """The line for a task whose reader works in the same folder; often empty."""
    if known is None or not isinstance(task, str):
        return ""
    named = unclear_names(task, known)
    if not named:
        return ""
    return f"[Known files with these names: {names_said(named, known.folder)}]"


def message_note(
    source: Any, message: Any, folder: Any = None, machine: str = ""
) -> str:
    """The line for another creature about the files ``message`` of ``source`` names.

    ``folder`` is where the reader works: a name that is a file there is left alone.
    ``machine`` is the source's own when the reader works on another one.
    """
    known = getattr(getattr(source, "agent", None), "known_files", None)
    if not isinstance(known, KnownFiles) or not isinstance(message, str):
        return ""
    own = known.folder
    if own is None:
        return ""
    if not machine and (folder is None or _same(own, Path(folder))):
        return task_note(message, known)
    named = [
        one
        for one in [*unclear_names(message, known), *_files_of(message, own)]
        if machine
        or not (Path(one.written).is_absolute() or _exists(Path(folder), one.written))
    ]
    if not named:
        return ""
    files = names_said(named, None)
    if machine:
        return f"[{source.name} is on another machine, {machine}. Files there: {files}]"
    return f"[Files in the folder of {source.name}: {files}]"


def place_note(name: str, message: Any, place: str) -> str:
    """The line for a creature that works elsewhere than the writer ``name``, whose files
    are at ``place``; empty when ``message`` names none."""
    if not isinstance(message, str):
        return ""
    words = (form for word in words_of(message) for form in spellings(word))
    if not any(paths_in(message)) and not any(map(looks_like_file, words)):
        return ""
    return f"[{name} works on another computer, {place}: files it names are there.]"


def _same(one: Path, other: Path) -> bool:
    return os.path.normcase(one.resolve()) == os.path.normcase(other.resolve())


def _files_of(text: str, folder: Path) -> list[Named]:
    """What ``text`` names that is a file or folder, seen from ``folder``."""
    bare = (form for word in words_of(text) for form in spellings(word))
    words = [*paths_in(text), *(word for word in bare if looks_like_file(word))]
    return [
        Named(word, [os.path.normpath(folder / os.path.expanduser(word))])
        for word in dict.fromkeys(words)
        if _exists(folder, word)
    ]


def with_note(text: Any, note: str) -> Any:
    """``text`` with the line ``note`` below it."""
    return f"{text.rstrip()}\n\n{note}" if note else text


__all__ = ["message_note", "place_note", "task_note", "unclear_names", "with_note"]
