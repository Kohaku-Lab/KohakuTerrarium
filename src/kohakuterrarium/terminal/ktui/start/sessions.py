"""Session commands: ``/resume`` (the saved sessions, found by what was said in them; the
chosen one replaces this one), ``/rename <title>`` and ``/export [md|html|jsonl] [path]``.

A resume cannot happen inside the running engine: the picker records the choice and leaves
the shell, and the launcher (``terminal/launch/ktui.py``) resumes it in a new engine.
Attached to a server, the sessions are those that the server lists, and it resumes them.
"""

import asyncio
import os
import time
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terminal.ktui.remote import saved as saved_there
from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.format import (
    age,
    one_line,
    reason_line,
    said_line,
    who_is_in,
)
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.said_search import SaidSearch, SavedEntry, said_in
from kohakuterrarium.terminal.ktui.remote.servers import (
    running_everywhere,
    to_decide_here,
)
from kohakuterrarium.terminal.ktui.start.starting import REASON_SECONDS
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.files import (
    normalize_session_stem,
    same_session,
    session_key,
)
from kohakuterrarium.session.occupancy.open_elsewhere import said_open_in
from kohakuterrarium.session.resume.held import held_as_it_is
from kohakuterrarium.session.repair.words import ROWS, SENTENCES, UNREADABLE
from kohakuterrarium.studio.persistence.listed.rows import (
    Row,
    by_last_use,
    last_use,
    listed,
    row_in,
    saved_files,
)
from kohakuterrarium.studio.persistence.files.known_as import NAMING_KEYS
from kohakuterrarium.studio.persistence.listed.in_project import (
    ProjectHere,
    project_of_saved,
)
from kohakuterrarium.studio.persistence.listed.marked import by_marks
from kohakuterrarium.studio.persistence.listed.waiting import to_decide_in_files
from kohakuterrarium.studio.persistence.session_index.current import CurrentEntries
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.folding import Place, called
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.viewer.export import (
    SUPPORTED_FORMATS,
    build_export,
)
from kohakuterrarium.studio.sessions.summary.edit import set_title
from kohakuterrarium.terrarium.session.joined_name import title_in_meta
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# as many as the launcher lists
RECENT = 300


def session_dir() -> Path:
    """Where sessions are saved: the same rule as ``kt resume`` (``KT_SESSION_DIR``, else
    the config folder's ``sessions``)."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def saved_sessions(
    limit: int | None = None, waits: Mapping[str, int] | None = None
) -> list[SavedEntry]:
    """The sessions, those the user pinned and then the newest first: what each is about, who
    and how far, on which other machine, when. One that was merged into another is found under
    that one. Those put away come last and ``apart``, those of Studio not at all. ``limit`` is for
    each of the two. ``waits`` is what a server says of how much waits in them. Blocking.
    """
    with one_look():
        return _saved_sessions(limit, waits or {}, None)[0]


def _saved_sessions(
    limit: int | None, waits: Mapping[str, int], live: Iterable[Place] | None
) -> tuple[list[SavedEntry], ProjectHere | None]:
    """:func:`saved_sessions`; with ``live``, the places of what runs, first those of the
    project of the working folder, and that project."""
    root = session_dir()
    files = saved_files(root) if root.exists() else []
    if not files:
        return [], None
    now, known = time.time(), CurrentEntries(root)
    found = by_marks(by_last_use(files, known.last_active), known)
    project = None if live is None else project_of_saved(root, live)
    ours, seen = [], found.seen
    if project is not None:
        ours, seen = project.apart(seen, files, known)
    here = {row.path for row in ours}
    entries: dict[str, SavedEntry] = {}
    for rows, apart in (
        (ours[:limit], False),
        (listed(seen, files, limit, known.alone), False),
        (listed(found.away, files, limit, known.alone), True),
    ):
        for row in rows:
            if str(row.path) in entries:
                continue
            seconds = now - max(last_use(path, known.last_active) for path in row.parts)
            entry = _entry(row, seconds, known, waits)
            inside = (*row.parts[1:], *row.joined)
            more = [_words(saved) for p in inside if (saved := known.of(p))]
            entry = replace(
                entry,
                words=" ".join((entry.words, *more)),
                files=tuple(path.name for path in (*row.parts, *row.joined)),
                pinned=not found.marks.pinned.isdisjoint(row.names),
                apart=apart,
                here=row.path in here,
            )
            entries[str(row.path)] = entry.telling(entry.about)
    return list(entries.values()), project


def _words(saved: SessionIndexEntry) -> str:
    """What finds the session at once, before what was said in it is looked through."""
    said = (saved.title, saved.summary, saved.preview, saved.last_user)
    return " ".join((*said, saved.last_reply, saved.config_path, saved.pwd))


def given_title(store: Any) -> str:
    """The title of an open session, "" without one."""
    return title_in_meta({key: store.meta.get(key) for key in NAMING_KEYS})


def _called(saved: SessionIndexEntry) -> str:
    """What the list calls a session: the title as it was given, else what it is about,
    and one in which nothing was said by the name KT gave it."""
    said = one_line(saved.title, 60) or said_line(saved.shown, 60)
    return said or one_line(saved.kt_name, 60)


def _entry(
    row: Row, seconds: float, known: CurrentEntries, waits: Mapping[str, int]
) -> SavedEntry:
    path, where = row.path, ", ".join(row.machines)
    partly = row.here is not None
    on = "partly on {machine}" if partly else "on {machine}"
    where = say(on, machine=where) if where else ""
    parts = [saved for part in row.parts if (saved := known.of(part))]
    if not parts:
        name = normalize_session_stem(path)
        return SavedEntry(name=name, about=where, kind=age(seconds), action=str(path))
    rows = [part.to_dict() for part in parts]
    talk = next((one for one in parts if one.shown), parts[0])
    saved = replace(talk, **called(rows))
    about = saved.shown
    agents = [name for one in parts for name in one.creatures or one.agents]
    who = saved.terrarium_name or who_is_in(agents)
    turns = many(saved.turn_count, "{n} turn", "{n} turns")
    turns = turns if about else say("nothing said yet")
    giver = saved.given.get("by")
    given = say("from {name}", name=giver) if giver else ""
    opened = _open_in(row)
    told = [waits[name] for name in row.names if name in waits]
    if not told:
        told = [to_decide_in_files(rows, elsewhere=bool(opened))]
    said = (
        count_to_decide(sum(told)),
        said_line(saved.below, 60),
        opened,
        given,
        who,
        turns,
        where,
    )
    if saved.damage:
        said = (say(ROWS[saved.damage]), who, where)
    return SavedEntry(
        name=_called(saved) or normalize_session_stem(path),
        about=" · ".join(p for p in said if p),
        kind=age(seconds),
        action=str(path),
        words=_words(saved),
    )


def _open_in(row: Row) -> str:
    """Where the part of this computer is open; "" when nobody has it open."""
    return said_open_in(row.here) if row.here is not None else ""


def count_to_decide(count: int) -> str:
    """How much waits for the user in a session, in words; "" for nothing."""
    return (
        many(count, "{n} for you to decide", "{n} for you to decide") if count else ""
    )


def recent_sessions(
    waits: Mapping[str, int] | None = None, live: Iterable[Place] = ()
) -> tuple[list[SavedEntry], ProjectHere | None]:
    """The newest of :func:`saved_sessions`, for the launcher: first those ``here``, in the
    project that the working folder is in, and that project. ``live`` has the places of the
    sessions that run. Blocking."""
    with one_look():
        return _saved_sessions(RECENT, waits or {}, live)


def saved_name(session: str) -> str:
    """The name of the one saved session that is called ``session``: by its name, its title,
    or what the lists show in place of a title; "" when there is none. Blocking."""
    root = session_dir()
    files = saved_files(root) if root.exists() else []
    if session in map(normalize_session_stem, files):
        return session
    if not files:
        return ""
    wanted, titled, shown = _plain(session), [], []
    entries = CurrentEntries(root)

    def fits(saved: SessionIndexEntry | None) -> bool:
        said = (saved.shown, _called(saved)) if saved else ()
        return wanted in map(_plain, said)

    mine = entries.of_user(files)
    for row in listed([file for file in mine if fits(entries.of(file))], files):
        parts = [saved for part in row.parts if (saved := entries.of(part))]
        about = next((one for one in parts if one.shown), None)
        if fits(about):
            same = titled if about.title.strip() else shown
            same.append(normalize_session_stem(row.path))
    found = titled or shown
    return found[0] if len(found) == 1 else ""


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def without(current: str, entries: list[SavedEntry]) -> list[SavedEntry]:
    """``entries`` but the one of the session at ``current``, if there is one. Blocking."""
    if not current:
        return entries
    named = normalize_session_stem(session_key(current))

    def holds(one: SavedEntry) -> bool:
        first = Path(one.action)
        return any(
            os.path.normcase(normalize_session_stem(path)) == named
            and same_session(path, current)
            for path in (first, *(first.with_name(file) for file in one.files))
        )

    return [one for one in entries if not holds(one)]


def damage_in(path: str) -> str:
    """How the session file at ``path`` is damaged; "" when it can be read. Blocking."""
    saved = read_entry_from_disk(Path(path))
    return saved.damage if saved else ""


def why_not_here(path: str) -> str:
    """Why the session at ``path`` cannot go on in this terminal: somebody has it open; ""
    when it can, or when it goes on on another machine. Blocking."""
    row = row_in(session_dir(), Path(path))
    if row is not None and row.machines:
        return ""
    try:
        with held_as_it_is(Path(path)):
            return ""
    except SessionLockedError:
        return say(
            "It is open in another window: go on there, or close it there first."
        )


def damaged_line(path: str, damage: str = UNREADABLE) -> str:
    """The sentence about a damaged file, with its name."""
    return say(SENTENCES[damage], name=Path(path).name)


async def _running_as(path: Path) -> tuple[str, str, str] | None:
    """The server that runs the saved session, and its id there."""
    row = await asyncio.to_thread(row_in, session_dir(), path)
    names = {normalize_session_stem(path), *(row.names if row else ())}
    for one in await running_everywhere():
        if names & {one["saved_name"], one["session_id"]}:
            return one["url"], one["session_id"], ""
    return None


class Sessions:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # what the server listed last, by the name it knows each session by
        self.rows: dict[str, saved_there.Row] = {}

    def _store(self) -> Any:
        return getattr(self.shell.focused.agent, "session_store", None)

    @property
    def there(self) -> Any:
        """The session as its server holds it; None for one of this process."""
        engine = self.shell.engine
        return engine.session if getattr(engine, "keeps_running", False) else None

    async def choose(self, hint: str, hidden: bool = False) -> SavedEntry | None:
        """One of the saved sessions but this one, as the server lists them or this
        computer has them; with ``hidden`` those put away stand there too."""
        palette, there = self.shell.palette, self.there

        async def others() -> list[SavedEntry]:
            rows = await (self._here() if there is None else self._listed_there(there))
            return [replace(row, apart=False) for row in rows] if hidden else rows

        def changed() -> None:
            palette.relist([*search.entries, *search.last_row])

        look = said_in(session_dir())
        if there is not None:
            look = saved_there.said_at(there.base_url)
        search = SaidSearch(look, changed)
        loading = say("reading the saved sessions…")
        picked = await palette.pick(hint, loading, others, search)
        rows = (row for row in search.rows if picked and row.action == picked)
        return next(rows, None)

    async def _here(self) -> list[SavedEntry]:
        current = str(getattr(self._store(), "path", None) or "")
        waits = await to_decide_here()
        saved = await asyncio.to_thread(saved_sessions, None, waits)
        return await asyncio.to_thread(without, current, saved)

    async def _listed_there(self, there: Any) -> list[SavedEntry]:
        rows, own = await asyncio.gather(
            saved_there.rows_of(there.base_url), there.opened(), return_exceptions=True
        )
        if not isinstance(rows, list):
            nothing = say("the server does not list its sessions")
            return [SavedEntry(name=nothing, tone="muted")]
        mine = {there.session_id}
        if isinstance(own, dict):
            mine.add(own.get("saved_name"))
        others = (row for row in rows if mine.isdisjoint(saved_there.names_of(row)))
        self.rows = {str(row["name"]): row for row in others}
        return [saved_there.entry_of(row) for row in self.rows.values()]

    async def resume(self) -> None:
        shell = self.shell
        chosen = await self.choose(
            say("words from a session · this one is saved first")
        )
        if chosen is None:
            return
        picked = chosen.action
        if self.there is not None:
            await self._resume_there(self.rows[picked])
            return
        if await asyncio.to_thread(damage_in, picked) == UNREADABLE:
            shell.app.notify(damaged_line(picked), "error")
            return
        if why := await asyncio.to_thread(why_not_here, picked):
            shell.next_there = await _running_as(Path(picked))
            if shell.next_there is None:
                shell.app.notify(why, "warning", 8)
                return
            shell.exit()
            return
        shell.next_session = str(picked)
        shell.exit()

    async def _resume_there(self, row: saved_there.Row) -> None:
        """Go on with a session that the server lists, on the machine it is on."""
        shell, url = self.shell, self.there.base_url
        session, why = await saved_there.resume(url, row, shell.app.notify)
        if not session:
            said = say("not started: {why}", why=reason_line(why))
            shell.app.notify(said, "error", ttl=REASON_SECONDS)
            return
        shell.leave_for(Next(session))

    async def rename(self, title: str) -> None:
        shell = self.shell
        store = self._store()
        title = title.strip()
        if store is None:
            shell.app.notify(say("this session is not saved"), "warning")
            return
        there = self.there
        try:
            if not title:
                name = await there.title() if there else given_title(store)
                said = say(
                    "title: {name} · /rename <new title>",
                    name=name or say("(untitled)"),
                )
                shell.app.notify(said, "info")
                return
            await (there.rename(title) if there else set_title(store, title))
        except RemoteError as exc:
            why = one_line(str(exc), 90)
            shell.app.notify(say("not saved: {why}", why=why), "error")
            return
        shell.app.notify(say("session renamed: {title}", title=title), "success")

    async def export(self, args: str) -> None:
        shell = self.shell
        store = self._store()
        if store is None:
            shell.app.notify(say("this session is not saved"), "warning")
            return
        first, _, after = args.strip().partition(" ")
        fmt, rest = (first, after) if first in SUPPORTED_FORMATS else ("md", args)
        source = shell.focused.agent
        agent = source.config.name
        name = normalize_session_stem(Path(getattr(store, "path", "session")))
        try:
            if getattr(shell.engine, "keeps_running", False):
                name = source.session.session_id
                body = await source.export(fmt)
            else:
                _, body = await store.run(build_export, store, name, fmt, agent)
        except Exception as exc:
            shell.app.notify(say("export failed: {why}", why=exc), "error")
            return
        target = Path(rest.strip() or f"{name}-{agent}.{fmt}").expanduser()
        try:
            target.write_text(body, encoding="utf-8")
        except OSError as exc:
            shell.app.notify(say("export not written: {why}", why=exc), "error")
            return
        shell.app.notify(say("exported to {path}", path=target.resolve()), "success", 6)
