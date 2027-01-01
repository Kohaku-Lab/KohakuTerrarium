"""The saved sessions of a folder, each with the machines that have it.

A session of a worker is found by the copy that its host keeps in ``mirror``.
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from heapq import heappop, heappush
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import (
    changed_at,
    newest_sessions,
    normalize_session_stem,
)
from kohakuterrarium.session.given import GIVEN_KEY, is_only_a_pearl
from kohakuterrarium.session.machines.holder import (
    MACHINE_KEYS,
    MIRROR_FOLDER,
    REMOVED_KEY,
    TEAM_KEY,
    is_of_worker,
    workers_of,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY, merged_into
from kohakuterrarium.session.resume.joined import home_of
from kohakuterrarium.studio.persistence.teams.teams import (
    Named,
    belongs_to,
    named_by,
    removed_from,
    team_of,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moment import moment

logger = get_logger(__name__)

_KEYS = (SUCCESSOR_KEY, TEAM_KEY, REMOVED_KEY, GIVEN_KEY, *MACHINE_KEYS)


@dataclass(frozen=True)
class Row:
    """One session of a list: the files of its team, and of those merged into it or removed
    from it on other machines."""

    # A session without a team is its only part.
    parts: tuple[Path, ...]
    joined: list[Path]
    # The workers that have a part.
    machines: tuple[str, ...]
    # The part that this computer has.
    here: Path | None

    @property
    def path(self) -> Path:
        """The file that stands for the session."""
        return self.parts[0]

    @cached_property
    def names(self) -> tuple[str, ...]:
        return tuple(map(normalize_session_stem, self.parts))


class _Files:
    """The files in use of all sessions, their metadata read once and when asked."""

    def __init__(self, files: Iterable[Path]) -> None:
        self._by_name = {normalize_session_stem(path): path for path in files}
        self._metas: dict[Path, dict[str, Any]] = {}

    def _meta(self, path: Path) -> dict[str, Any]:
        if path not in self._metas:
            self._metas[path] = _read(path)
        return self._metas[path]

    def _following(self, path: Path) -> Path | None:
        meta = self._meta(path)
        if after := merged_into(meta):
            return self._by_name.get(normalize_session_stem(after))
        name = normalize_session_stem(path)
        team = belongs_to(name, removed_from(meta), self._by_name)
        return None if team is None else self._by_name[team]

    def _team(self, name: str) -> Named | None:
        path = self._by_name.get(name)
        return None if path is None else named_by(self._meta(path))

    def is_only_a_pearl(self, path: Path) -> bool:
        return is_only_a_pearl(self._meta(path))

    def row_of(self, path: Path) -> Row:
        """The row in which a list shows the session at ``path``."""
        home = home_of(path, self._following)
        name = normalize_session_stem(home)
        self._by_name.setdefault(name, home)
        names, _gone = team_of(name, self._team)
        parts = tuple(self._by_name[one] for one in names)
        metas = [self._meta(part) for part in parts]
        away = [workers_of(meta)[0] for meta in metas if is_of_worker(meta)]
        own = (p for p, m in zip(parts, metas) if not is_of_worker(m))
        return Row(parts, [], tuple(dict.fromkeys(away)), next(own, None))


def _read(path: Path) -> dict[str, Any]:
    try:
        return read_session_meta(path, keys=_KEYS)
    except Exception as error:  # noqa: BLE001 - who opens the file says what is wrong
        logger.warning("Session not read", path=str(path), error=str(error))
        return {}


def saved_files(folder: Path) -> list[Path]:
    """The file in use of every session, the last changed one first."""
    files, copies = newest_sessions(folder), folder / MIRROR_FOLDER
    if copies.is_dir():
        own = set(map(normalize_session_stem, files))
        files += [
            file
            for file in newest_sessions(copies)
            if normalize_session_stem(file) not in own
        ]
        files.sort(key=changed_at, reverse=True)
    return files


def last_active_in(path: Path) -> float | None:
    """When the session at ``path`` was last talked to, as its file says; None when that
    does not say it."""
    try:
        return moment(read_session_meta(path, keys=("last_active",)).get("last_active"))
    except Exception as error:  # noqa: BLE001 - who opens the file says what is wrong
        logger.warning("Session not read", path=str(path), error=str(error))
        return None


def last_use(
    path: Path, active: Callable[[Path], float | None] = last_active_in
) -> float:
    """When the session at ``path`` was last talked to: what it says of itself, as
    ``active`` reads it, and else when its file was changed."""
    changed, said = changed_at(path), active(path)
    return changed if said is None else min(said, changed)


def by_last_use(
    files: Iterable[Path], active: Callable[[Path], float | None] = last_active_in
) -> Iterator[Path]:
    """``files`` with the session that was last talked to first.

    A server that ends writes to every file it has open, so the time of the file does
    not tell. Only those are read that can come before the next one.
    """
    changed = sorted(((changed_at(file), file) for file in files), reverse=True)
    waiting: list[tuple[float, int, Path]] = []
    for number, (at, file) in enumerate(changed):
        while waiting and -waiting[0][0] >= at:
            yield heappop(waiting)[2]
        heappush(waiting, (-last_use(file, active), number, file))
    while waiting:
        yield heappop(waiting)[2]


def files_here(folder: Path) -> list[Path]:
    """:func:`saved_files` without the sessions that a worker has."""
    return [
        file
        for file in saved_files(folder)
        if file.parent.name != MIRROR_FOLDER or not is_of_worker(_read(file))
    ]


def listed(
    files: Iterable[Path],
    every: Iterable[Path],
    limit: int | None = None,
    alone: Callable[[Path], bool] = lambda path: False,
) -> list[Row]:
    """``files`` as a list shows them: each team once, with those merged into it.

    The file of a pearl that somebody gave is no session and is left out.

    ``every`` has the file in use of all sessions. Files are read only until there
    are ``limit`` rows, and only those that are not known to be ``alone``, with no
    team, no worker and nothing they went into.
    """
    known, rows = _Files(every), {}
    for path in files:
        if not alone(path) and known.is_only_a_pearl(path):
            continue
        found = Row((path,), [], (), path) if alone(path) else known.row_of(path)
        if found.path not in rows and len(rows) == limit:
            break
        row = rows.setdefault(found.path, found)
        if path not in row.parts:
            row.joined.append(path)
    return list(rows.values())


def row_in(folder: Path, path: Path) -> Row | None:
    """The row of the session at ``path``; None for a file that is not in ``folder``."""
    places = (folder.resolve(), (folder / MIRROR_FOLDER).resolve())
    if path.resolve().parent not in places:
        return None
    return _Files(saved_files(folder)).row_of(path)


__all__ = [
    "Row",
    "by_last_use",
    "files_here",
    "last_active_in",
    "last_use",
    "listed",
    "row_in",
    "saved_files",
]
