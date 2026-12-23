"""Which session file a command of ``kt`` means."""

import os
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

FILES = "kohakuterrarium.session.files"
current_file = deferred("kohakuterrarium.session.resume.target:current_file")
listed_files = deferred("kohakuterrarium.session.resume.joined:listed_files")
is_session_file_name = deferred(f"{FILES}:is_session_file_name")
newest_sessions = deferred(f"{FILES}:newest_sessions")
normalize_session_stem = deferred(f"{FILES}:normalize_session_stem")
read_session_meta = deferred(
    "kohakuterrarium.session.readonly.metadata:read_session_meta"
)

logger = get_logger(__name__)


def session_dir() -> Path:
    """The folder of saved sessions, by the shared configuration rules."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def resolve_session(query: str | None, last: bool = False) -> Path | None:
    """Resolve a session query to a file path.

    Searches the configured session directory for matching files.
    Accepts: full path, filename, name prefix, or None (list/pick).
    """
    if query and (Path(query).exists() or is_session_file_name(query)):
        file = current_file(query)
        if file.exists():
            return file

    if query and is_session_file_name(query):
        query = normalize_session_stem(Path(query))

    session_root = session_dir()
    if not session_root.exists():
        return None

    sessions = newest_sessions(session_root)

    if not sessions:
        return None

    if last:
        return sessions[0]

    if not query:
        print("Recent sessions:")
        shown = list(listed_files(sessions, sessions, 10))
        for i, s in enumerate(shown, 1):
            meta = _session_preview(s)
            print(f"  {i}. {s.name}  {meta}")
        print()
        try:
            choice = input(f"Pick [1-{len(shown)}] or name prefix: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(shown):
                return shown[idx]
            return None
        query = choice

    names = {s: normalize_session_stem(s) for s in sessions}
    matches = [s for s in sessions if names[s] == query]
    matches = matches or [s for s in sessions if query in names[s]]
    if len(matches) > 1:
        matches = list(listed_files(matches, sessions, 10))
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        print(f"Multiple matches for '{query}':")
        for i, s in enumerate(matches, 1):
            meta = _session_preview(s)
            print(f"  {i}. {s.name}  {meta}")
        print()
        try:
            choice = input(f"Pick [1-{len(matches)}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(matches):
                return matches[idx]
        return None

    p = Path(query)
    if p.exists():
        return current_file(p)
    return None


def _session_preview(path: Path) -> str:
    """What a session was started with, in a few words; reading leaves it as it is."""
    try:
        meta = read_session_meta(path, keys=("config_type", "config_path"))
    except Exception as e:
        logger.warning("Failed to read session label", error=str(e), exc_info=True)
        return ""
    name = Path(meta.get("config_path") or "").name or "?"
    return f"({meta.get('config_type', '?')}: {name})"
