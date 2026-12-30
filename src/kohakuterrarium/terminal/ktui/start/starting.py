"""What can be started: ``/new`` and ctrl+k go on in a new session with an installed creature or
team. Attached to a server, the new session runs there too."""

import asyncio
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.errors import KTError
from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.format import reason_line
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.resuming import resumed
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.select.select import enumerate_runnables
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.host_api import is_loopback

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

TEAM = "terrarium"
START_SECONDS = 120
# How long a reason stays that takes a while to read.
REASON_SECONDS = 10


def runnables() -> list[Entry]:
    """The installed creatures and teams and those of this folder. Blocking."""
    try:
        groups = enumerate_runnables()
    except Exception as exc:
        logger.debug("catalog not read", error=str(exc))
        return []
    several = len(groups) > 1
    return [
        Entry(
            name=r.name,
            about=(f"{group.source} · " if several and group.source else "")
            + (r.description or r.ref),
            kind=say("team" if r.kind == TEAM else "creature"),
            action=f"{r.kind}:{r.ref}",
            icon="▦" if r.kind == TEAM else "●",
        )
        for group in groups
        for r in group.items()
    ]


class Starting:
    """``KtuiShell.starting``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def choose(self) -> None:
        """Go on in a new session with what is picked."""
        shell = self.shell
        nothing = Entry(name=say("nothing is installed yet: /setup"), tone="muted")
        picked = await shell.palette.pick(
            say("a creature or a team · this session is saved first"),
            say("reading what is installed…"),
            lambda: runnables() or [nothing],
        )
        if picked:
            await self.start(picked)

    async def start(self, picked: str) -> None:
        """Go on in a new session with ``<creature or terrarium>:<reference>``."""
        shell = self.shell
        kind, _, ref = picked.partition(":")
        if not getattr(shell.engine, "keeps_running", False):
            why = await asyncio.to_thread(_why_not, kind, ref)
            if why:
                self._not_started(why)
                return
            shell.next_creature = ref
            shell.exit()
            return
        body: dict[str, Any] = {"config_path": _for_server(ref), "watched": True}
        if is_loopback(urlsplit(shell.engine.session.base_url).hostname or ""):
            body["pwd"] = str(Path.cwd())
        await self.in_server(f"/api/sessions/active/{kind}", body)

    async def in_server(self, path: str, body: dict[str, Any]) -> None:
        """Show the session that the server answers ``path`` with; this one goes on there."""
        if session_id := await self.session_of(path, body):
            self.shell.leave_for(Next(session_id))

    async def session_of(self, path: str, body: dict[str, Any] | None = None) -> str:
        """The id of the session that the server answers ``path`` with, one to begin or,
        without ``body``, one to resume; empty, and said why, when it does not start."""
        shell = self.shell
        post = partial(shell.engine.session.post, body=body, timeout=START_SECONDS)
        try:
            if body is None:
                made = await resumed(post, path, shell.app.notify)
            else:
                shell.app.notify(say("the server starts it…"), "info")
                made = await post(path)
        except RemoteError as exc:
            self._not_started(exc.detail)
            return ""
        return made.get("session", made)["session_id"]

    def _not_started(self, why: str) -> None:
        said = say("not started: {why}", why=reason_line(why))
        self.shell.app.notify(said, "error", ttl=REASON_SECONDS)


def _why_not(kind: str, ref: str) -> str:
    """What is wrong with the files of a creature or a team; empty when they can be read.
    Blocking."""
    try:
        load_terrarium_config(ref) if kind == TEAM else load_agent_config(ref)
    except (KTError, OSError, ValueError) as exc:
        return str(exc)
    return ""


def _for_server(ref: str) -> str:
    """A server reads a package by its name, and a folder only by its whole path."""
    return ref if ref.startswith("@") else str(Path(ref).resolve())
