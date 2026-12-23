"""Shared session-file path resolution for the persistence routes.

Centralizes logical-session naming and file resolution across unversioned,
versioned, legacy-short, and mirrored session files. Every helper accepts an
explicit directory and prefers the highest available format version.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.session.files import (
    is_session_file_name,
    normalize_session_stem,
    version_in_name,
)


@dataclass(frozen=True)
class FoundFile:
    """One session file of a folder scan.

    ``stat`` is what the scan itself tells of the file; ``in_use`` says that a
    ``-wal`` file lies beside it, so the newest data may be there.
    """

    path: Path
    stat: os.stat_result | None
    in_use: bool


def scan_session_files(session_dir: Path) -> list[FoundFile]:
    """Every session file of the main and mirror directories, looked at by listing them.

    Lab-host mirrors are included so listing and history can surface worker
    sessions with their recorded node IDs. A directory that exists but cannot
    be scanned raises ``OSError`` rather than reading as empty.
    """
    if not session_dir.exists():
        return []
    scan_dirs = [session_dir]
    mirror_dir = session_dir / "mirror"
    if mirror_dir.is_dir():
        scan_dirs.append(mirror_dir)
    found: list[FoundFile] = []
    for d in scan_dirs:
        with os.scandir(d) as entries:
            listed = {entry.name: entry for entry in entries}
        found.extend(
            FoundFile(Path(entry.path), _stat(entry), f"{name}-wal" in listed)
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

    versions = sorted(
        (
            (int(p.name.rsplit(".v", 1)[1]), p)
            for p in session_dir.glob(f"{session_name}.kohakutr.v*")
            if p.name.rsplit(".v", 1)[-1].isdigit()
        ),
        reverse=True,
    )
    if versions:
        return versions[0][1]

    for ext in (".kohakutr", ".kt"):
        candidate = session_dir / f"{session_name}{ext}"
        if candidate.exists():
            return candidate

    matches = [
        p
        for p in all_session_files(session_dir)
        if normalize_session_stem(p) == session_name
    ]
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
    return [
        p
        for p in all_session_files(session_dir)
        if normalize_session_stem(p) == session_name
    ]


def canonical_files(session_dir: Path) -> list[FoundFile]:
    """The highest-versioned file of each logical session."""
    by_canonical: dict[str, FoundFile] = {}
    for found in scan_session_files(session_dir):
        key = normalize_session_stem(found.path)
        existing = by_canonical.get(key)
        if existing is None or version_in_name(found.path) > version_in_name(
            existing.path
        ):
            by_canonical[key] = found
    return list(by_canonical.values())


def pick_canonical_per_session(session_dir: Path) -> list[Path]:
    """The paths of :func:`canonical_files`."""
    return [found.path for found in canonical_files(session_dir)]
