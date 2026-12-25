"""What can be started: ``/new`` and ctrl+k go on in a new session with an installed creature or
team. Attached to a server, the new session runs there too."""

from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from kohakuterrarium.builtins.ktui.asked.elsewhere import Next
from kohakuterrarium.builtins.ktui.format import reason_line
from kohakuterrarium.builtins.ktui.palette.entry import Entry
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.cli.select.select import enumerate_runnables
from kohakuterrarium.utils.host_api import is_loopback
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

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
        if not picked:
            return
        kind, _, ref = picked.partition(":")
        if not getattr(shell.engine, "keeps_running", False):
            shell.next_creature = ref
            shell.exit()
            return
        body: dict[str, Any] = {"config_path": _for_server(ref), "watched": True}
        if is_loopback(urlsplit(shell.engine.session.base_url).hostname or ""):
            body["pwd"] = str(Path.cwd())
        await self.in_server(f"/api/sessions/active/{kind}", body)

    async def in_server(
        self,
        path: str,
        body: dict[str, Any] | None = None,
        creature: str = "",
        question: str = "",
    ) -> None:
        """Show the session that the server answers ``path`` with, ``creature`` in it and its
        ``question``; this one goes on there."""
        if session_id := await self.opened(path, body):
            self.shell.leave_for(Next(session_id, creature, "", question))

    async def opened(self, path: str, body: dict[str, Any] | None = None) -> str:
        """The session that the server answers ``path`` with; "" once the user was told why
        there is none."""
        shell = self.shell
        shell.app.notify(say("the server starts it…"), "info")
        try:
            made = await shell.engine.session.post(path, body, timeout=START_SECONDS)
        except RemoteError as exc:
            said = say("not started: {why}", why=reason_line(exc.detail))
            shell.app.notify(said, "error", ttl=REASON_SECONDS)
            return ""
        return made.get("session", made)["session_id"]


def _for_server(ref: str) -> str:
    """A server reads a package by its name, and a folder only by its whole path."""
    return ref if ref.startswith("@") else str(Path(ref).resolve())
