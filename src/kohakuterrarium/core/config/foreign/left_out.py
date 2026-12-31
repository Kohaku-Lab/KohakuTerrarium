"""The parts that a session names and that a creature goes without."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.config.settings import keep_setting
from kohakuterrarium.core.config.foreign.held_guards import ROW, HeldGuards, guard_parts
from kohakuterrarium.core.config.foreign.parts import (
    FOLDER,
    HERE,
    MCP,
    OPTIONS,
    SEARCH,
    TRIGGER,
    Part,
    folder_part,
    option_parts,
    search_part,
    trigger_parts,
)
from kohakuterrarium.core.config.foreign.sifting import (
    Knows,
    Left,
    everything,
    put_back,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of

_vouch = deferred("kohakuterrarium.session.own.parts:vouch")
_vouch_options = deferred("kohakuterrarium.session.own.parts:vouch_options")

SECTION = "left_out"
# What a creature can miss; the user hears of everything.
_FOR_THE_MODEL = {
    "tool": "tool",
    "subagent": "sub-agent",
    MCP: "MCP server",
    "plugin": "plugin",
    TRIGGER: "trigger",
    OPTIONS: "options of",
}
_TEXT = """## Left out of this session
This session comes from another computer or another person. KT starts nothing here that \
only its file names, so you go without:
{parts}
That says nothing about whether they are good. The user sees the same list with a button \
that uses all of it; you cannot bring them back yourself. When a task needs one of them, \
tell the user which and why, and go on with what you have."""


class LeftOut:
    """What of its session one creature goes without; kept for the next save."""

    def __init__(self) -> None:
        self._knows: Knows = everything
        self._config: list[Left] = []
        self._rows: dict[str, dict[str, Any]] = {}
        self._row_parts: dict[str, list[Part]] = {}
        self._triggers: list[Any] = []
        self._files: list[Part] = []
        # The folder the session names, and the one the creature works in instead.
        self._folder = self._instead = ""
        self.guards = HeldGuards()

    def take(self, knows: Knows, config: list[Left]) -> None:
        """Go by ``knows`` from now on, and without ``config``."""
        self._knows, self._config = knows, list(config)
        defaults = getattr(knows, "guard_defaults", None)
        self.guards = HeldGuards(lambda part: knows(part, None, ""), defaults)

    def may_use(self, part: Part, entry: Any) -> bool:
        """Whether the creature has ``part``, made of ``entry``, when it is saved."""
        return self._knows(part, entry, "")

    def miss(self, part: Part) -> None:
        """Go without ``part``, a file that the creature should have been read from."""
        self._files.append(part)

    def stay_out_of(self, folder: str, instead: str) -> None:
        """Work in ``instead``, and not in the ``folder`` that the session names."""
        self._folder, self._instead = folder, instead

    @property
    def fingerprints(self) -> frozenset[str]:
        """What stands for each part that is, or was, left out."""
        return frozenset(part.fingerprint for part in self.parts(self._instead))

    def parts(self, works_in: str) -> list[Part]:
        """All that is left out while the creature works in ``works_in``."""
        found = [*self._files, *(one.part for one in self._config)]
        for parts in list(self._row_parts.values()):
            found += parts
        if self._folder and works_in == self._instead:
            found.append(folder_part(self._folder))
        return found + self.guards.parts

    def folder(self, works_in: str) -> str:
        """The folder to save for a creature that works in ``works_in``."""
        return self._folder if works_in == self._instead else works_in

    def saved_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """``config`` as it is saved, with what was left out."""
        return put_back(config, self._config) if self._config else config

    def options(self, row: str, saved: Any) -> Any:
        """The options kept under ``row`` that may be used; the rest is held back."""
        if self._knows is everything or not isinstance(saved, Mapping):
            return saved
        out = [
            part
            for part in option_parts(row, saved)
            if not self._knows(part, saved[part.name], "")
        ]
        names = {part.name for part in out}
        self._row_parts[row] = out
        kind = "plugin" if row == ROW else "tool"
        # Whose part is left out finds no one to take them, and they wait with it.
        waiting = {one.part.name for one in self._config if one.part.kind == kind}
        self._rows[row] = {
            name: one for name, one in saved.items() if name in names | waiting
        }
        return {name: one for name, one in saved.items() if name not in names}

    def saved_options(self, row: str, options: dict[str, Any]) -> dict[str, Any]:
        """``options`` as they are saved, with those that were held back."""
        return {**self._rows.get(row, {}), **options}

    def triggers(self, saved: list[Any]) -> list[Any]:
        """The saved triggers that may be made again; the rest is held back."""
        if self._knows is everything:
            return saved
        out = [part for part in trigger_parts(saved) if not self._knows(part, None, "")]
        numbers = {part.place[0] for part in out}
        self._row_parts[TRIGGER] = out
        self._triggers = [one for i, one in enumerate(saved) if i in numbers]
        return [one for i, one in enumerate(saved) if i not in numbers]

    def search(self, saved: Any) -> None:
        """Look at the model that the session was searched with."""
        if self._knows is everything or not isinstance(saved, Mapping):
            return
        out = [part for part in search_part(saved) if not self._knows(part, saved, "")]
        self._row_parts[SEARCH] = out

    def held_triggers(self) -> list[Any]:
        """The saved triggers that were held back."""
        return list(self._triggers)

    def tell_model(self, agent: Any) -> None:
        """Have the system prompt of ``agent`` say what it goes without."""
        parts = [one for one in self.parts(folder_of(agent)) if one.kind != FOLDER]
        said = [
            f"- {_FOR_THE_MODEL[one.kind]} `{one.name}` ({one.runs})"
            for one in parts
            if one.kind in _FOR_THE_MODEL
        ]
        if self._folder:
            said.append(f"- the working folder {self._folder}: yours is another one")
        if said:
            text = _TEXT.format(parts="\n".join(said))
            agent.set_system_prompt_section(SECTION, text)


def folder_of(agent: Any) -> str:
    """The folder ``agent`` works in."""
    return str(getattr(getattr(agent, "executor", None), "_working_dir", None) or "")


def parts_left_out(agent: Any) -> list[Part]:
    """What ``agent`` goes without."""
    left = getattr(agent, "left_out", None)
    return left.parts(folder_of(agent)) if left is not None else []


def parts_to_allow(agent: Any) -> list[Part]:
    """What the user allows who says yes to all that ``agent`` goes without."""
    parts = parts_left_out(agent)
    return [*parts, HERE] if parts else []


def keep_options(agent: Any, store: Any, key: str, options: dict[str, Any]) -> None:
    """Keep the options that ``agent`` has now under ``key`` of its session."""
    left: LeftOut | None = getattr(agent, "left_out", None)
    limited, row = limits_of(agent) is not None, key.rpartition(":")[2]
    _vouch_options(store, key, options, limited=limited)
    if row == ROW:
        _vouch(store, guard_parts(agent, options), limited=limited)
    if left is not None:
        if row == ROW:
            options = left.guards.saved_options(options)
        options = left.saved_options(row, options)
    keep_setting(store, key, options)


__all__ = [
    "LeftOut",
    "folder_of",
    "keep_options",
    "parts_left_out",
    "parts_to_allow",
]
