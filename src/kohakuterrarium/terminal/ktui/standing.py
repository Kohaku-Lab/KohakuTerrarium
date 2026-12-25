"""What stands over the creatures of a session: guards that fail, parts left out."""

import time
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm

from kohakuterrarium.builtins.command_words.standing import (
    ALL,
    ELSEWHERE,
    SOME,
    beside_guards,
    guard_lines,
    guards_in,
    part_line,
    part_named,
    parts_in,
)
from kohakuterrarium.core.agent.notes.standing import standing_of
from kohakuterrarium.core.config.foreign.left_out import parts_to_allow
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.terminal.ktui.notices import KEYED, UNTIL_REPLACED, tell_about
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

COMMAND = "/parts"
_PARTS = "left out"
# How many parts the notice names.
_NAMED = 3
# How long a notice stays with an engine that cannot keep one.
_STAYS = 10.0
# How long the server may take to load a session again, in seconds.
_LOADING = 600


class Standing:
    """The notices about it, which stay until it is over, and ``/parts``."""

    def __init__(self, shell: "KtuiShell") -> None:
        self._shell = shell
        # what stands there: its text and since when
        self._shown: dict[str, tuple[str, float]] = {}

    def look(self) -> None:
        """Say what is new, and take away what is over."""
        wanted: dict[str, tuple[str, str]] = {}
        for entry in self._shell.entries.values():
            name = entry.creature.name
            for guard in guards_in(_of(entry.agent)):
                about = f"guard {name} {guard['within']} {guard['plugin']}"
                failed, helps = guard_lines(name, guard, say)
                wanted[about] = failed, "error"
                wanted[f"{about}, help"] = helps, "error"
        if left_out := self._left_out():
            wanted[_PARTS] = left_out, "warning"
        self._take_away([about for about in self._shown if about not in wanted])
        now = time.monotonic()
        for about, (text, level) in wanted.items():
            said, since = self._shown.get(about, ("", now))
            if text != said or not KEYED and now - since >= _STAYS:
                self._shown[about] = text, now
                tell_about(self._shell.app, about, text, level, UNTIL_REPLACED)

    def _take_away(self, over: list[str]) -> None:
        for about in over:
            del self._shown[about]
            if about.startswith("guard") and not about.endswith(", help"):
                text, stays = say("Calls go through again."), 3.0
            elif KEYED:
                text, stays = " ", 0.1
            else:
                continue
            tell_about(self._shell.app, about, text, "info", stays)

    def _left_out(self) -> str:
        parts = self.parts()
        named = [part_named(part, say) for part in parts[:_NAMED]]
        if more := len(parts) - _NAMED:
            named += [f"+{more}"] if more > 0 else []
        return say(SOME, parts=", ".join(named), command=COMMAND) if parts else ""

    def parts(self) -> list[dict[str, str]]:
        """What the session goes without."""
        entries = self._shell.entries.values()
        return parts_in(one for entry in entries for one in _of(entry.agent))

    async def open(self) -> None:
        """``/parts``: list it, and ask whether to use it."""
        shell, parts = self._shell, self.parts()
        if not parts:
            shell.app.notify(say("Nothing is left out of this session."), "info")
            return
        lines = [say(ELSEWHERE), *(f"  {part_line(part, say)}" for part in parts)]
        if not await shell.dialog(Confirm(question="\n".join([*lines, "", say(ALL)]))):
            return
        if getattr(shell.engine, "keeps_running", False):
            await self._use_there()
            return
        store: Any = shell.focused.agent.session_store
        for entry in shell.entries.values():
            limited = limits_of(entry.agent) is not None
            vouch(store, parts_to_allow(entry.agent), limited=limited)
        shell.next_session = str(store.path)
        shell.exit()

    async def _use_there(self) -> None:
        """Have the server load its session again with all of it."""
        session = self._shell.engine.session
        path = f"/api/sessions/active/{session.session_id}/use-all-parts"
        try:
            said = await session.post(path, timeout=_LOADING)
        except Exception as exc:
            logger.info("parts not used", error=str(exc))
            self._shell.app.notify(reason_of(exc), "error", 8)
            return
        session.session_id = str(said["session_id"])
        self._shell.app.notify(say("All of it is used now."), "success")


def _of(agent: Any) -> list[dict[str, Any]]:
    """What stands over a creature here, or as its server said last."""
    said = getattr(agent, "standing", None)
    return said if isinstance(said, list) else standing_of(agent)


def notes_to_tell(creature: Any) -> list[str]:
    """What its config says in vain, but for the guards that :class:`Standing` tells of."""
    notes = getattr(creature, "config_notes", ())
    return beside_guards(notes, guards_in(_of(creature.agent)))


def has_left_out(agent: Any) -> bool:
    """Whether a creature goes without something that its session names."""
    return bool(parts_in(_of(agent)))


__all__ = ["COMMAND", "Standing", "has_left_out", "notes_to_tell"]
