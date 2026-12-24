"""Which session file a command of ``kt`` means."""

import os
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.words import say
from kohakuterrarium.session.repair.words import ROWS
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

read_entry_from_disk = deferred(
    "kohakuterrarium.studio.persistence.session_index:read_entry_from_disk"
)

logger = get_logger(__name__)


def session_dir() -> Path:
    """The folder of saved sessions, by the shared configuration rules."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def resolve_session(query: str | None, last: bool = False) -> Path | None:
    """The session file that ``query`` means; the user picks when it means several.

    It is a path, a file name, a title, or a part of either; None lists the recent ones.
    """
    if query and (Path(query).is_file() or is_session_file_name(query)):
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
        shown = list(listed_files(sessions, sessions, 10))
        print(say("Recent sessions:"))
        query = _asked(shown, "Number [1-{count}], or a title: ")
        if not query or query.isdigit():
            return _numbered(shown, query)

    matches = _meant(query, sessions)
    if len(matches) > 1:
        matches = list(listed_files(matches, sessions, 10))
    if len(matches) < 2:
        return next(iter(matches), None)
    print(say("Several sessions fit '{query}':", query=query))
    return _numbered(matches, _asked(matches, "Number [1-{count}]: "))


def none_fits(query: str) -> bool:
    """Whether no saved session is called like ``query``, in its name or its title."""
    root = session_dir()
    return not (root.exists() and _meant(query, newest_sessions(root)))


def shown_title(file: Path) -> str:
    """The title of a session, else what the lists show in its place; "" when new."""
    if title := str(_meta(file).get("name") or "").strip():
        return title
    entry = read_entry_from_disk(file)
    return " ".join(entry.shown.split()) if entry else ""


def _meant(query: str, sessions: list[Path]) -> list[Path]:
    """The sessions called ``query``, else those with it in their name or title.

    One without a title is found by what the lists show in its place.
    """
    names = {file: normalize_session_stem(file) for file in sessions}
    if called := [file for file in sessions if names[file] == query]:
        return called
    wanted = query.strip().casefold()
    titles = {file: str(_meta(file).get("name") or "") for file in sessions}
    if called := [f for f in sessions if titles[f].strip().casefold() == wanted]:
        return called
    if found := [
        f for f in sessions if query in names[f] or wanted in titles[f].casefold()
    ]:
        return found
    wanted = wanted.removesuffix("…")
    shown = {file: shown_title(file).casefold() for file in sessions}
    called = [file for file in sessions if shown[file] == wanted]
    return called or [file for file in sessions if wanted in shown[file]]


def _asked(files: list[Path], question: str) -> str:
    """What the user answers below the numbered ``files``; "" without an answer."""
    for number, file in enumerate(files, 1):
        print(f"  {number}. {_described(file)}")
    print()
    try:
        return input(say(question, count=len(files))).strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def _numbered(files: list[Path], answer: str) -> Path | None:
    if answer.isdecimal() and 1 <= int(answer) <= len(files):
        return files[int(answer) - 1]
    return None


def _described(file: Path) -> str:
    """Title, file, time, what the session was started with, and whether it is damaged."""
    meta = _meta(file)
    source = Path(meta.get("config_path") or "").name
    used = time.strftime("%Y-%m-%d %H:%M", time.localtime(file.stat().st_mtime))
    title = shown_title(file)
    title = title if len(title) <= 60 else title[:59] + "…"
    damage = getattr(read_entry_from_disk(file), "damage", "")
    said = say(ROWS[damage]) if damage else ""
    about = (title, normalize_session_stem(file), used, source, said)
    return "  ".join(str(part) for part in about if part)


def _meta(file: Path) -> dict[str, Any]:
    try:
        return read_session_meta(file, keys=("name", "config_path")) or {}
    except Exception as e:
        logger.warning("Failed to read session label", error=str(e), exc_info=True)
        return {}
