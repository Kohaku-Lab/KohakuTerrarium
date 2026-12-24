"""The models each creature can use, as last read, for the Settings page and ctrl+k."""

from collections.abc import Callable
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.builtins.ktui.models.lists import (
    ProviderList,
    read_lists,
    reason,
)
from kohakuterrarium.builtins.ktui.models.items import model_name
from kohakuterrarium.builtins.ktui.models.offers import SAVED_AS
from kohakuterrarium.builtins.ktui.models.sources import (
    CHANGED,
    LocalModels,
    ModelSource,
    PresetsChanged,
    source_for,
    take,
)
from kohakuterrarium.builtins.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell


@dataclass
class Listed:
    """``presets`` and ``lists`` stay while they are read again. ``why`` and ``no_names`` say
    why the presets, and the names of the providers, could not be read."""

    source: ModelSource
    presets: list[dict[str, Any]] = field(default_factory=list)
    lists: dict[str, ProviderList] = field(default_factory=dict)
    why: str = ""
    no_names: str = ""
    # read since the last ModelBook.forget
    known: bool = False
    looked: bool = False
    # counts the readings of the lists: a later one ends an earlier one
    turn: int = 0


class ModelBook:
    """``KtuiShell.models``. An entry of None stands for the default model of this machine.
    ``changed`` is called when more was read."""

    def __init__(self, shell: "KtuiShell", changed: Callable[[], None]):
        self.shell = shell
        self._changed = changed
        self._listed: dict[str, Listed] = {}

    def listed(self, entry: "Entry | None") -> Listed:
        """What is known now; a server's presets come later."""
        agent = entry.agent if entry is not None else None
        key = entry.creature.creature_id if entry is not None else ""
        listed = self._listed.get(key)
        if listed is None or listed.source.agent is not agent:
            source = source_for(agent) if entry is not None else LocalModels()
            listed = self._listed[key] = Listed(source)
        if not listed.known:
            now = listed.source.presets_now()
            listed.known = True
            if now is None:
                self.shell.spawn(self._read_presets(listed))
            else:
                listed.presets = now
        return listed

    def called(self, selector: str) -> str:
        """The name of a model among those of the creature on the screen."""
        if not selector:
            return ""
        return model_name(selector, self.listed(self.shell.focused).presets)

    def look(self, entry: "Entry | None", again: str = "") -> None:
        """The providers' lists are looked at: reads them, once until :meth:`forget`.
        ``again`` names a provider that is asked for a new list."""
        listed = self.listed(entry)
        if listed.looked and not again:
            return
        listed.looked = True
        listed.turn += 1
        self.shell.spawn(self._read_lists(listed, again, listed.turn))

    def forget(self) -> None:
        """Presets may have changed: everything is read again when it is next asked for."""
        for listed in self._listed.values():
            listed.known = listed.looked = False

    async def _read_presets(self, listed: Listed) -> None:
        try:
            listed.presets, listed.why = await listed.source.presets(), ""
        except Exception as exc:
            listed.why = reason(exc)
        self._changed()

    async def _read_lists(self, listed: Listed, again: str, turn: int) -> None:
        try:
            names = [str(b["name"]) for b in await listed.source.providers()]
        except Exception as exc:
            listed.no_names = reason(exc)
            self._changed()
            return
        if listed.turn != turn:
            return
        listed.no_names = ""
        before = {k: v for k, v in listed.lists.items() if k != again}
        listed.lists = {n: before.get(n) or ProviderList(n) for n in names}
        self._changed()
        async with aclosing(read_lists(listed.source, names, again)) as reading:
            async for got in reading:
                if listed.turn != turn:
                    return
                listed.lists[got.name] = got
                self._changed()

    async def use(
        self,
        entry: "Entry | None",
        key: str,
        keep: Callable[[str], None] | None = None,
    ) -> None:
        """Uses a model by its ``provider/id`` in the provider's list: saves what it needs,
        then switches the creature, or without one gives its id to ``keep``."""
        listed, settings = self.listed(entry), self.shell.settings
        provider, _, model = key.partition("/")
        rows = listed.lists[provider].rows or []
        row = next(r for r in rows if r["id"] == model)
        answer = None
        if row.get("preset_choices"):
            names = [{"label": n, "value": n} for n in row["preset_choices"]]
            title = say("{model} is saved more than once", model=model)
            name = await self.shell.panel(Picker(items=names, title=title))
            if not name:
                return
            answer = {"choices": {SAVED_AS: name}}
        try:
            selector = await take(listed.source, provider, row, answer)
        except PresetsChanged:
            self.shell.app.notify(say(CHANGED), "warning")
            self.forget()
            self.look(entry)
            return
        except Exception as exc:
            self.shell.app.notify(
                say("model not saved: {why}", why=reason(exc)), "error"
            )
            return
        if entry is not None:
            await settings.use_model(entry, selector)
        elif keep is not None:
            keep(selector)
        self.forget()
