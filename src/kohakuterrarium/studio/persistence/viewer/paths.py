"""Shared session-file path resolution for the persistence routes.

Centralizes logical-session naming and file resolution across unversioned,
versioned, legacy-short, and mirrored session files. Every helper accepts an
explicit directory and prefers the highest available format version.
"""

import os
from dataclasses import dataclass
from fnmatch import fnmatch
from functools import cached_property, partial
from glob import escape
from pathlib import Path

from kohakuterrarium.session.files import (
    is_session_file_name,
    normalize_session_stem,
    stem_of_name,
    version_in_name,
)
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.repair.check import looks_broken
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.file.names import names_in, names_starting

# Path -> size and time of a file when it was looked at, and what was found.
_judged: dict[str, tuple[tuple[int, int], bool]] = {}


@dataclass(frozen=True)
class FoundFile:
    """One session file of a folder scan.

    ``stat`` is what the scan itself tells of the file; ``in_use`` says that a
    ``-wal`` file lies beside it, so the newest data may be there.
    """

    folder: str
    name: str
    stat: os.stat_result | None
    in_use: bool

    @cached_property
    def place(self) -> str:
        return os.path.join(self.folder, self.name)

    @cached_property
    def path(self) -> Path:
        return Path(self.place)


def listing_folder(path: str | Path) -> Path:
    """The session folder that lists a file, also one of its copies of other machines."""
    folder = Path(path).parent
    return folder.parent if folder.name == MIRROR_FOLDER else folder


def scan_session_files(session_dir: Path) -> list[FoundFile]:
    """Every session file of the main and mirror directories, looked at by listing them.

    Lab-host mirrors are included so listing and history can surface worker
    sessions with their recorded node IDs. A directory that exists but cannot
    be scanned raises ``OSError`` rather than reading as empty.
    """
    if not session_dir.exists():
        return []
    scan_dirs = [session_dir]
    mirror_dir = session_dir / MIRROR_FOLDER
    if mirror_dir.is_dir():
        scan_dirs.append(mirror_dir)
    found: list[FoundFile] = []
    for d in scan_dirs:
        with os.scandir(d) as entries:
            listed = {entry.name: entry for entry in entries}
        found.extend(
            FoundFile(str(d), name, _stat(entry), f"{name}-wal" in listed)
            for name, entry in listed.items()
            if is_session_file_name(name)
        )
    return found


def _stat(entry: os.DirEntry) -> os.stat_result | None:
    try:
        return entry.stat()
    except OSError:
        return None


def all_session_files(session_dir: Path) -> list[Path]:
    """The paths of :func:`scan_session_files`."""
    return [found.path for found in scan_session_files(session_dir)]


def resolve_session_path(
    session_name: str, session_dir: Path, *, partial: bool = True
) -> Path | None:
    """Resolve a logical session name, preferring its highest version.

    Exact versioned and legacy names take precedence over unique normalized or
    fuzzy matches, which ``partial=False`` leaves out. Unversioned files remain
    available as rollback companions. A name with a folder part names no session.
    """
    if not session_dir.exists() or Path(session_name).name != session_name:
        return None

    begun = names_starting(session_dir, session_name)
    for ending in (".kohakutr", ".kt"):
        versions = [
            session_dir / name
            for name in begun
            if fnmatch(name, f"{escape(session_name)}{ending}[.-]v*")
            and version_in_name(Path(name))
        ]
        if versions:
            return max(versions, key=version_in_name)
        candidate = session_dir / f"{session_name}{ending}"
        if candidate.exists():
            return candidate

    matches = all_versions_for_session(session_name, session_dir)
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return max(matches, key=version_in_name)
    if not partial:
        return None

    fuzzy = [
        p
        for p in all_session_files(session_dir)
        if normalize_session_stem(p).startswith(session_name)
        or session_name in normalize_session_stem(p)
    ]
    if len(fuzzy) == 1:
        return fuzzy[0]
    return None


def all_versions_for_session(session_name: str, session_dir: Path) -> list[Path]:
    """Return every version and legacy file for one logical session."""
    start = session_name.casefold()
    return [
        folder / name
        for folder in (session_dir, session_dir / MIRROR_FOLDER)
        for name in once(("names", str(folder)), partial(names_in, folder))
        if name.casefold().startswith(start)
        and is_session_file_name(name)
        and normalize_session_stem(Path(name)) == session_name
    ]


def session_file_groups(session_dir: Path) -> list[list[FoundFile]]:
    """The files of each logical session, the one in use first, then by version.

    A damaged file comes after the others of its session.
    """
    groups: dict[str, list[FoundFile]] = {}
    for found in scan_session_files(session_dir):
        groups.setdefault(stem_of_name(found.name), []).append(found)
    for group in groups.values():
        if len(group) > 1:
            group.sort(key=lambda f: (_is_broken(f), -version_in_name(f.name)))
    return list(groups.values())


def canonical_files(session_dir: Path) -> list[FoundFile]:
    """The file in use of each logical session."""
    return [group[0] for group in session_file_groups(session_dir)]


def _is_broken(found: FoundFile) -> bool:
    """:func:`looks_broken`, asked once for a file as it is now."""
    if found.in_use or found.stat is None:
        return False
    key, now = found.place, (found.stat.st_size, found.stat.st_mtime_ns)
    known = _judged.get(key)
    if known is None or known[0] != now:
        known = _judged[key] = (now, looks_broken(found.path))
    return known[1]


def pick_canonical_per_session(session_dir: Path) -> list[Path]:
    """The paths of :func:`canonical_files`."""
    return [found.path for found in canonical_files(session_dir)]
