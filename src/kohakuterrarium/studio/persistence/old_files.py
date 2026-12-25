"""Session files of an older format that go on in a newer file beside them (blocking).

A KT that does not know the newer format opens the session in the older file, and a
damaged newer file is mended from it. Otherwise nothing needs the older one.
"""

import sqlite3
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.files import (
    lasting_path,
    normalize_session_stem,
    version_in_name,
)
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.check import is_sound, looks_broken
from kohakuterrarium.session.repair.mark import SOURCE_KEY, file_mark
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.persistence.artifact_use import (
    files_gone_on,
    remove_gone_on,
)
from kohakuterrarium.studio.persistence.known_as import NAMING_KEYS, known_as
from kohakuterrarium.studio.persistence.store import (
    files_beside,
    held_for_deletion,
    remove_files,
)
from kohakuterrarium.studio.persistence.viewer.paths import all_session_files
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Why old files stay: somebody wrote them after the session went on in the newer file,
# the newer file is damaged, or a program uses them.
Reason = Literal["changed", "damaged", "in_use"]


@dataclass
class OldFiles:
    """The older ``files`` of the session that is in ``current`` now."""

    id: str
    current: Path
    files: list[Path]
    reason: Reason | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return normalize_session_stem(self.current)

    def describe(self) -> dict[str, Any]:
        """The row of a list: which session, how much it is, when it was last used."""
        family = [file for path in self.files for file in files_beside(path)]
        for _older, pictures in self.artifacts():
            family += pictures
        return {
            "id": self.id,
            "name": self.name,
            **known_as(self.current, self.meta),
            "bytes": sum(map(_size, family)),
            "last_active": str(self.meta.get("last_active") or ""),
        }

    def artifacts(self) -> list[tuple[Path, list[Path]]]:
        """The folders only the older files have, and what of them went on."""
        newer = artifacts_folder(self.current)
        folders = {artifacts_folder(path) for path in self.files} - {newer}
        return [(older, files_gone_on(older, newer)) for older in folders]


def find_old_files(session_dirs: Collection[Path]) -> list[OldFiles]:
    """What may be deleted in these session folders and in their copies of others.

    The newer files are looked at only shortly here, and wholly before a deletion.
    """
    return [one for one in _all_in(session_dirs) if one.reason is None]


def delete_old_files(
    session_dirs: Collection[Path], ids: Collection[str]
) -> list[dict[str, str]]:
    """Delete the older files of these sessions; returns those that stay, and why."""
    kept = []
    for one in _all_in(session_dirs):
        if one.id not in ids:
            continue
        reason = one.reason or _delete(one)
        if reason is not None:
            kept.append({"id": one.id, "name": one.name, "reason": reason})
    return kept


def _all_in(session_dirs: Collection[Path]) -> list[OldFiles]:
    found = []
    for number, session_dir in enumerate(session_dirs):
        sessions: dict[str, list[Path]] = {}
        for path in all_session_files(session_dir):
            sessions.setdefault(lasting_path(path), []).append(path)
        for files in sessions.values():
            current, *older = sorted(files, key=version_in_name, reverse=True)
            if not older or version_in_name(current) > FORMAT_VERSION:
                continue
            place = "" if current.parent == session_dir else f"{MIRROR_FOLDER}/"
            name = f"{number}/{place}{lasting_path(current.name)}"
            one = OldFiles(name, current, older)
            if _look_at(one):
                found.append(one)
    return found


def _look_at(one: OldFiles) -> bool:
    """Set why the files have to stay; False when nothing is known of them."""
    try:
        one.meta = read_session_meta(
            one.current, keys=(SOURCE_KEY, "last_active", *NAMING_KEYS)
        )
    except Exception as exc:  # noqa: BLE001 - one session does not hide the others
        logger.info("session not read", path=str(one.current), error=str(exc))
        return False
    records = one.meta.get(SOURCE_KEY)
    if not isinstance(records, dict):
        return False
    one.reason = None
    if not all(_is_as_it_was(path, records.get(path.name)) for path in one.files):
        one.reason = "changed"
    elif looks_broken(one.current):
        one.reason = "damaged"
    return True


def _is_as_it_was(path: Path, record: Any) -> bool:
    """Whether nobody wrote ``path`` since what it had was taken over."""
    mark = file_mark(path)
    return mark is not None and isinstance(record, dict) and record.get("mark") == mark


def _delete(one: OldFiles) -> Reason | None:
    try:
        with held_for_deletion(one.files):
            if not _look_at(one) or one.reason:
                return one.reason or "damaged"
            if not is_sound(one.current):
                return "damaged"
            artifacts = one.artifacts()
            remove_files(one.files)
            for older, files in artifacts:
                _remove_pictures(older, files)
    except (SessionLockedError, OSError, sqlite3.Error) as exc:
        logger.warning("old session files stay", session=one.name, error=str(exc))
        return "in_use"
    return None


def _remove_pictures(older: Path, files: list[Path]) -> None:
    """Delete the older folder; what stays because it is in use counts as left over."""
    try:
        remove_gone_on(older, files)
    except OSError as exc:
        logger.warning("old artifacts stay", folder=str(older), error=str(exc))


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


__all__ = ["OldFiles", "Reason", "delete_old_files", "find_old_files"]
