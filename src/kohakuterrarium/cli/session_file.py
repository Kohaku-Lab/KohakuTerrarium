"""Which session file a command of ``kt`` means."""

import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.cli.asking import NobodyToAsk, asked, tell
from kohakuterrarium.cli.words import say
from kohakuterrarium.session.given import GIVEN_KEY, is_only_a_pearl
from kohakuterrarium.session.repair.words import ROWS
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.math_threads import import_numpy

if TYPE_CHECKING:
    from kohakuterrarium.studio.persistence.listed.rows import Row

FILES = "kohakuterrarium.session.files"
ROWS_OF = "kohakuterrarium.studio.persistence.listed.rows"
current_file = deferred("kohakuterrarium.session.readonly.target:current_file")
is_session_file_name = deferred(f"{FILES}:is_session_file_name")
normalize_session_stem = deferred(f"{FILES}:normalize_session_stem")
read_session_meta = deferred(
    "kohakuterrarium.session.readonly.metadata:read_session_meta"
)
by_last_use = deferred(f"{ROWS_OF}:by_last_use")
last_use = deferred(f"{ROWS_OF}:last_use")
listed = deferred(f"{ROWS_OF}:listed")
row_in = deferred(f"{ROWS_OF}:row_in")
saved_files = deferred(f"{ROWS_OF}:saved_files")
files_here = deferred(f"{ROWS_OF}:files_here")
said_open_in = deferred("kohakuterrarium.session.occupancy.open_elsewhere:said_open_in")
called_by = deferred("kohakuterrarium.studio.persistence.session_index.folding:called")
title_in_meta = deferred("kohakuterrarium.terrarium.session.joined_name:title_in_meta")
read_entry_from_disk = deferred(
    "kohakuterrarium.studio.persistence.session_index:read_entry_from_disk"
)
by_marks = deferred("kohakuterrarium.studio.persistence.listed.marked:by_marks")
project_of_saved = deferred(
    "kohakuterrarium.studio.persistence.listed.in_project:project_of_saved"
)
session_marks = deferred(
    "kohakuterrarium.studio.persistence.projects.marks:session_marks"
)
CurrentEntries = deferred(
    "kohakuterrarium.studio.persistence.session_index.current:CurrentEntries"
)
EntriesSoFar = deferred(
    "kohakuterrarium.studio.persistence.session_index.current:EntriesSoFar"
)

find_said = deferred(
    "kohakuterrarium.studio.persistence.session_index.said.finding:find_said"
)

logger = get_logger(__name__)

# So many recent sessions are listed, and so many of other projects at least.
_RECENT, _OTHERS = 10, 3
_NOBODY = (
    "Nobody is at the terminal to choose a session. Run the command again with the name "
    "of one of these."
)
# What :func:`given_title` looks at, the place a session was started from, and who gave it.
_LABEL_KEYS = (
    "name",
    "name_by",
    "split_name",
    "agents",
    "terrarium_name",
    "config_path",
    GIVEN_KEY,
)


def session_dir() -> Path:
    """The folder of saved sessions, by the shared configuration rules."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def resolve_session(
    query: str | None, last: bool = False, *, elsewhere: bool = False
) -> Path | None:
    """The session file that ``query`` means; the user picks when it means several.

    It is a path, a file name, a title, a part of either, or words that were said in it;
    None lists the recent ones, first those in the project of the working folder. Raises
    :class:`NobodyToAsk` when there is something to pick and standard input, which stays
    unread, is no terminal.
    With ``elsewhere`` also the sessions that a worker has, by the copies kept here.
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

    import_numpy()
    sessions = (saved_files if elsewhere else files_here)(session_root)

    if not sessions:
        return None

    if last:
        known = EntriesSoFar(session_root)
        mine = known.of_user(by_last_use(sessions, known.last_active))
        return next(mine, None)

    if not query:
        known = CurrentEntries(session_root)
        found = by_marks(by_last_use(sessions, known.last_active), known)
        ours, others = [], found.seen or found.away
        if project := project_of_saved(session_root):
            ours, others = project.apart(others, sessions, known)
            ours = ours[:_RECENT]
        left = max(_OTHERS, _RECENT - len(ours))
        shown = [*ours, *listed(others, sessions, left)]
        aside = len(listed(found.away, sessions)) if found.seen and found.away else 0
        query = _asked(shown, "Number or title (Enter: 1): ", aside, len(ours))
        if not query or query.isdigit():
            return _numbered(shown, query or "1") if query is not None else None

    matches = _meant(query, sessions)
    if len(matches) < 2:
        return next(iter(matches), None)
    rows = listed(by_last_use(matches), sessions, 10)
    if len(rows) < 2:
        return rows[0].path if rows else None
    tell(say("Several sessions match '{query}':", query=query))
    return _numbered(rows, _asked(rows, "Number [1-{count}]: ") or "")


def none_fits(query: str) -> bool:
    """Whether no saved session is called like ``query`` or has its words."""
    root = session_dir()
    return not (root.exists() and _meant(query, saved_files(root)))


def row_of(file: Path) -> "Row | None":
    """Where the saved session at ``file`` is; None for a file that is elsewhere."""
    root = session_dir()
    return row_in(root, file) if root.exists() else None


def called(row: "Row") -> str:
    """What a sentence calls a session: the title of its first part that has one, short,
    or its name."""
    return _title_of(row) or normalize_session_stem(row.path)


def _title_of(row: "Row") -> str:
    entries = filter(None, map(read_entry_from_disk, row.parts))
    said = called_by([entry.to_dict() for entry in entries])
    title = said["title"] or said["summary"] or said["preview"]
    title = " ".join(title.split())
    return title if len(title) <= 60 else title[:59] + "…"


def given_title(file: Path) -> str:
    """The title of a session, "" without one or when its file cannot be read."""
    return title_in_meta(_meta(file)).strip()


def shown_title(file: Path) -> str:
    """The title of a session, else what the lists show in its place; "" when new."""
    if title := given_title(file):
        return title
    entry = read_entry_from_disk(file)
    return " ".join(entry.shown.split()) if entry else ""


def _meant(query: str, sessions: list[Path]) -> list[Path]:
    """The sessions called ``query``, else those with it in their name or title, else those
    in which each of its words was said.

    One without a title is found by what the lists show in its place, and one that Studio
    began only by its name. A pearl that somebody gave has nothing to go on with and is
    never meant.
    """
    names = {file: normalize_session_stem(file) for file in sessions}
    if called := [file for file in sessions if names[file] == query]:
        return [file for file in called if not is_only_a_pearl(_meta(file))]
    wanted, entries = query.strip().casefold(), CurrentEntries(session_dir())
    sessions = list(entries.of_user(sessions))
    found = {file: entries.of(file) for file in sessions}
    titles = {
        file: (entry.title or entry.kt_name) if entry else ""
        for file, entry in found.items()
    }
    if called := [f for f in sessions if titles[f].strip().casefold() == wanted]:
        return called
    if part := [
        f for f in sessions if query in names[f] or wanted in titles[f].casefold()
    ]:
        return part
    wanted = wanted.removesuffix("…")
    shown = {
        file: " ".join(entry.shown.split()).casefold() if entry else ""
        for file, entry in found.items()
    }
    called = [file for file in sessions if shown[file] == wanted]
    called = called or [file for file in sessions if wanted in shown[file]]
    return called or _said(wanted, sessions)


def _said(query: str, sessions: list[Path]) -> list[Path]:
    """Those of ``sessions`` in which each word of ``query`` was said."""
    parts, told = {}, False
    for found in find_said(session_dir(), query):
        parts = found.parts
        if found.unread and not told:
            told = True
            line = "Reading what was said in the sessions, once. Left: {count}"
            print(say(line, count=found.unread), file=sys.stderr)
    return [file for file in sessions if file.name in parts]


def _asked(
    rows: "list[Row]", question: str, aside: int = 0, ours: int | None = None
) -> str | None:
    """What the user answers below the numbered ``rows``; None for who leaves.

    ``aside`` is how many archived ones are not among them. The first ``ours`` are those of
    this project, and the others the recent ones.
    """
    marks = session_marks(strict=False)
    for number, row in enumerate(rows, 1):
        flags = (("pinned", marks.pinned), ("archived", marks.hidden))
        on = [say(flag) for flag, names in flags if not names.isdisjoint(row.names)]
        if number == 1 and ours:
            tell(say("In this project:"))
        if ours is not None and number == ours + 1:
            tell(say("Recent sessions:"))
        tell(f"  {number}. {_described(row, on)}")
    if aside:
        tell(say("  Archived: {count}. A word of its title finds one.", count=aside))
    tell()
    if not is_terminal(sys.stdin):
        raise NobodyToAsk(say(_NOBODY))
    try:
        return asked(say(question, count=len(rows)))
    except (EOFError, KeyboardInterrupt):
        return None


def _numbered(rows: "list[Row]", answer: str) -> Path | None:
    if answer.isdecimal() and 1 <= int(answer) <= len(rows):
        return rows[int(answer) - 1].path
    return None


def _described(row: "Row", marks: list[str]) -> str:
    """Title, file, time, what the session was started with, its marks, whether it is
    damaged, and the other machines that have it."""
    file, meta = row.path, _meta(row.path)
    source = Path(meta.get("config_path") or "").name
    at = max(last_use(part) for part in row.parts)
    used = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
    title = _title_of(row)
    damage = getattr(read_entry_from_disk(file), "damage", "")
    said = say(ROWS[damage]) if damage else ""
    machine = ", ".join(row.machines)
    where = say("on {machine}", machine=machine) if machine else ""
    opened = said_open_in(row.here) if row.here is not None else ""
    names = (title, normalize_session_stem(file), used, source)
    about = (*names, *marks, said, opened, where)
    return "  ".join(str(part) for part in about if part)


def _meta(file: Path) -> dict[str, Any]:
    try:
        return read_session_meta(file, keys=_LABEL_KEYS) or {}
    except Exception as e:
        logger.warning("Failed to read session label", error=str(e), exc_info=True)
        return {}
