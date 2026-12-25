"""Session commands: ``/resume`` (the saved sessions, found by what was said in them; the
chosen one replaces this one), ``/rename <title>`` and ``/export [md|html|jsonl] [path]``.

A resume cannot happen inside the running engine: the picker records the choice and leaves
the shell, and the launcher (``terrarium/engine/cli/ktui.py``) resumes it in a new engine.
"""

import asyncio
import os
import time
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from kohakuterrarium.builtins.ktui.format import age, one_line
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.said_search import SaidSearch, SavedEntry
from kohakuterrarium.builtins.ktui.servers import running_everywhere
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.resume.held import held_as_it_is
from kohakuterrarium.session.repair.words import ROWS, SENTENCES, UNREADABLE
from kohakuterrarium.studio.persistence.listed.reach import away_words, out_of_reach
from kohakuterrarium.studio.persistence.listed.rows import (
    Row,
    listed,
    row_in,
    saved_files,
)
from kohakuterrarium.studio.persistence.session_index.current import CurrentEntries
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.viewer.export import (
    SUPPORTED_FORMATS,
    build_export,
)
from kohakuterrarium.studio.sessions.summary.edit import set_title
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

# as many as the launcher lists
RECENT = 300


def session_dir() -> Path:
    """Where sessions are saved: the same rule as ``kt resume`` (``KT_SESSION_DIR``, else
    the config folder's ``sessions``)."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def saved_sessions(limit: int | None = None) -> list[SavedEntry]:
    """The sessions, the newest first: what each is about, who and how far, on which other
    machine, when. One that was merged into another is found under that one. Blocking.
    """
    root = session_dir()
    files = saved_files(root) if root.exists() else []
    if not files:
        return []
    now, known = time.time(), CurrentEntries(root)
    entries = []
    for row in listed(files, files, limit, known.alone):
        seconds = now - max(path.stat().st_mtime for path in row.parts)
        entry = _entry(row, seconds, known)
        inside = (*row.parts[1:], *row.joined)
        more = [_words(saved) for p in inside if (saved := known.of(p))]
        words = " ".join((entry.words, *more))
        files = tuple(path.name for path in (*row.parts, *row.joined))
        entries.append(replace(entry, words=words, files=files))
    return entries


def _words(saved: SessionIndexEntry) -> str:
    """What finds the session at once, before what was said in it is looked through."""
    said = (saved.title, saved.summary, saved.preview, saved.last_user)
    return " ".join((*said, saved.last_reply, saved.config_path, saved.pwd))


def _entry(row: Row, seconds: float, known: CurrentEntries) -> SavedEntry:
    path, where = row.path, ", ".join(row.machines)
    where = say("on {machine}", machine=where) if where else ""
    parts = [saved for part in row.parts if (saved := known.of(part))]
    if not parts:
        name = normalize_session_stem(path)
        return SavedEntry(name=name, about=where, kind=age(seconds), action=str(path))
    saved = next((one for one in parts if one.shown), parts[0])
    about = saved.shown
    agents = [name for one in parts for name in one.creatures or one.agents]
    who = saved.terrarium_name or ", ".join(agents[:3])
    turns = many(saved.turn_count, "{n} turn", "{n} turns")
    said = (to_decide(parts), who, turns if about else say("nothing said yet"), where)
    if saved.damage:
        said = (say(ROWS[saved.damage]), who, where)
    return SavedEntry(
        name=one_line(about, 60) or normalize_session_stem(path),
        about=" · ".join(p for p in said if p),
        kind=age(seconds),
        action=str(path),
        words=_words(saved),
    )


def to_decide(sessions: Iterable[SessionIndexEntry]) -> str:
    """How many questions of ``sessions``, a team, wait for the user, in words; "" for none."""
    return count_to_decide(sum(len(one.questions) for one in sessions))


def count_to_decide(count: int) -> str:
    return (
        many(count, "{n} for you to decide", "{n} for you to decide") if count else ""
    )


def recent_sessions() -> list[SavedEntry]:
    """The newest of :func:`saved_sessions`, for the launcher. Blocking."""
    return saved_sessions(RECENT)


def _called(row: Row) -> str:
    parts = (saved for part in row.parts if (saved := read_entry_from_disk(part)))
    shown = next(filter(None, (saved.shown for saved in parts)), "")
    return one_line(shown, 60) or normalize_session_stem(row.path)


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
        said = (saved.shown, one_line(saved.shown, 60)) if saved else ()
        return wanted in map(_plain, said)

    for row in listed([file for file in files if fits(entries.of(file))], files):
        parts = [saved for part in row.parts if (saved := entries.of(part))]
        about = next((one for one in parts if one.shown), None)
        if fits(about):
            same = titled if about.title.strip() else shown
            same.append(normalize_session_stem(row.path))
    found = titled or shown
    return found[0] if len(found) == 1 else ""


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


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

    def _store(self) -> Any:
        return getattr(self.shell.focused.agent, "session_store", None)

    def _there(self) -> Any:
        """The session as its server holds it; None for one of this process."""
        engine = self.shell.engine
        return engine.session if getattr(engine, "keeps_running", False) else None

    async def others(self) -> list[SavedEntry]:
        """The saved sessions but this one."""
        mine, rows = await self._mine(), await asyncio.to_thread(saved_sessions)
        return [
            row
            for row in rows
            if not mine
            or not any(normalize_session_stem(Path(one)) == mine for one in row.files)
        ]

    async def _mine(self) -> str:
        """The name this session is saved under; "" when that is not known."""
        if (there := self._there()) is None:
            path = getattr(self._store(), "path", None)
            return normalize_session_stem(Path(path)) if path else ""
        for one in await running_everywhere():
            if one["session_id"] == there.session_id:
                return one["saved_name"]
        return ""

    async def resume(self) -> None:
        shell = self.shell

        def changed() -> None:
            shell.palette.relist([*search.entries, *search.last_row])

        search = SaidSearch(session_dir(), changed)
        hint = say("words from a session · this one is saved first")
        picked = await shell.palette.pick(
            hint, say("reading the saved sessions…"), self.others, search
        )
        if not picked:
            return
        if await asyncio.to_thread(damage_in, picked) == UNREADABLE:
            shell.app.notify(damaged_line(picked), "error")
            return
        if getattr(shell.engine, "keeps_running", False):
            await self._resume_there(Path(picked))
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

    async def _resume_there(self, path: Path) -> None:
        """Has the server resume a session where it lives, and shows it."""
        shell, body = self.shell, None
        row = await asyncio.to_thread(row_in, session_dir(), path)
        if row is not None and row.machines:
            try:
                status = await shell.engine.session.get("/api/lab/status")
            except RemoteError as exc:
                said = say("not started: {why}", why=one_line(str(exc), 90))
                shell.app.notify(said, "error")
                return
            if away := out_of_reach(row, status or {}):
                name = await asyncio.to_thread(_called, row)
                shell.app.notify(away_words(say, name, away), "warning", 8)
                return
            if len(row.parts) == 1:
                body = {"on_node": row.machines[0]}
        name = quote(normalize_session_stem(path), safe="")
        await shell.starting.in_server(f"/api/sessions/{name}/resume", body)

    async def rename(self, title: str) -> None:
        shell = self.shell
        store = self._store()
        title = title.strip()
        if store is None:
            shell.app.notify(say("this session is not saved"), "warning")
            return
        there = self._there()
        try:
            if not title:
                name = await there.title() if there else store.meta.get("name")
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
        parts = args.split(None, 1)
        fmt = parts[0] if parts and parts[0] in SUPPORTED_FORMATS else "md"
        rest = parts[1] if parts and parts[0] in SUPPORTED_FORMATS else args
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
