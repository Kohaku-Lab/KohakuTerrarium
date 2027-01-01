"""The Settings page: every section with its current value on the left, the rows of the one it
is on beside it. The keys are on either; what they do follows the row.
"""

import asyncio
import os
from collections.abc import Coroutine
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Node, Picker, Text, Tree

from kohakuterrarium.packages.in_use import old_code
from kohakuterrarium.packages.installed.newer import look_for_user, newer_packages
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.catalog.packages.scan import scan_catalog
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, MAIN, Place
from kohakuterrarium.terminal.ktui.models.items import model_id
from kohakuterrarium.terminal.ktui.pages.frame import HEAD, ListDetail
from kohakuterrarium.terminal.ktui.pages.settings.facts import installed_rows
from kohakuterrarium.terminal.ktui.pages.settings.modules import Modules
from kohakuterrarium.terminal.ktui.pages.settings.servers import SERVER, Servers
from kohakuterrarium.terminal.ktui.pages.settings.rows import (
    Row,
    item,
    label_cells,
    option_name,
    whole,
)
from kohakuterrarium.terminal.ktui.pages.settings.sections import (
    BEFORE,
    BY_ID,
    GROUPS,
    MODEL,
    MORE,
    PACKAGES,
    SECTIONS,
    Reading,
    Source,
    with_variation,
)
from kohakuterrarium.terminal.ktui.pages.settings.times import open_time
from kohakuterrarium.terminal.ktui.palette.entry import Entry as ListEntry
from kohakuterrarium.terminal.ktui.shell.attach import shown_folder
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

logger = get_logger(__name__)

SETTINGS = "settings"
STEPS = {"up": -1, "down": 1, "pageup": -10, "pagedown": 10}
# rows around the list of the detail: the tab strip and the key line, the title, what it is
# about, a blank line below each, and room for what a row leaves out
AROUND_ROWS = 8
# cells at the right edge of the detail that rows leave free
MARGIN = 4
# the name of a section is whole, its value is what is cut
NAMES = 48


def _installed() -> list[Row]:
    packages = [one for one in list_packages() if not one["local"]]
    return installed_rows(packages, newer_packages(packages), old_code()["packages"])


class SettingsPage:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.frame = ListDetail(shell, SETTINGS, least=NAMES)
        self.modules = Modules(shell)
        self.servers = Servers(self.modules)
        self.source = Source(shell, self.modules)
        # the section the list is on, and the row each section was left on
        self.at = SECTIONS[0].id
        self._rows_at: dict[str, str] = {}
        # whose settings are shown (a creature that left: the one of the conversation)
        self.target = ""
        self._readings: dict[str, Reading] = {}
        self._seen: dict[str, Any] = {}
        # whether the packages still have to be asked about since the page was opened
        self._asks_newer = False
        self._doc: Node | None = None
        self._title: Node | None = None
        self._about: Node | None = None
        self._tree: Node | None = None
        self._drawn: tuple = ()

    # -- showing --------------------------------------------------------

    def show(self, place: Place) -> None:
        """On the section of ``place``, else where it was left; its rows have the keys when
        the place is one inside a section."""
        if not self.frame.shown:
            self.target = self.shell.focus_id
            self._asks_newer = True
            self._forget()
            self.shell.spawn(self._load())
        section, _, row = place.item.partition("/")
        if section in BY_ID:
            self.at = section
        if row:
            self._rows_at[self.at] = row
        self._lay_out(inside=place.area == DETAIL)

    def hide(self) -> None:
        if self.frame.shown:
            self._doc = None
            self.frame.hide()

    def place(self) -> Place:
        area = DETAIL if self.frame.inside else MAIN
        return Place(page=SETTINGS, area=area, item=self.at)

    def focus(self) -> None:
        if self.frame.inside and self._tree is not None:
            self._tree.focus()
        else:
            self.frame.focus()

    @property
    def _covered(self) -> bool:
        """A form is drawn in the detail's place."""
        return self.shell.forms.is_open

    def resized(self) -> None:
        if self.frame.shown and not self._covered:
            self._lay_out(self.frame.inside)

    def refresh(self) -> None:
        """Follows what changes without the page: the model, triggers, the cost."""
        if not self.frame.shown:
            return
        if self._covered:
            self.frame.facts("")
            return
        entry = self.entry()
        for section in SECTIONS:
            if self._seen_of(section, entry) != self._seen.get(section.id):
                self._readings.pop(section.id, None)
        self._draw()

    def reload(self) -> None:
        """Reads every section again, after something was set."""
        self._forget()
        if self.frame.shown and not self._covered:
            self._draw()

    def models_changed(self) -> None:
        """More of the models was read."""
        self._reread(MODEL)

    def _reread(self, *sections: str) -> None:
        for section in sections:
            self._readings.pop(section, None)
        if self.frame.shown and not self._covered:
            self._draw()

    def entry(self) -> "Entry":
        return self.shell.entries.get(self.target) or self.shell.focused

    async def _load(self) -> None:
        """Reads what takes a while: what a server keeps, the modules (they may have been
        switched elsewhere) and the installed packages."""
        await self.shell.kept.load()
        self.reload()
        await self.shell.asks.load(self.entry())
        self._reread(BEFORE)
        await self.modules.load(self.entry().creature.creature_id)
        if self.source.packages is None:
            try:
                self.source.installed = await asyncio.to_thread(_installed)
                self.source.packages = list(await asyncio.to_thread(scan_catalog))
            except Exception as exc:
                logger.debug("packages not listed", error=str(exc))
                self.source.packages = []
            self._reread(PACKAGES)

    async def _look_for_newer(self) -> None:
        """Asks what is newer than the installed packages, and shows it."""
        try:
            if not await look_for_user():
                return
            self.source.installed = await asyncio.to_thread(_installed)
        except Exception as exc:
            logger.debug("nobody told what is newer", error=str(exc))
            return
        self._reread(PACKAGES)

    # -- reading --------------------------------------------------------

    def _forget(self) -> None:
        self._readings.clear()
        self.source.forget()

    def _seen_of(self, section: Any, entry: "Entry") -> Any:
        try:
            return section.seen(self.source, entry)
        except Exception:
            return None

    def read(self, section_id: str) -> Reading:
        if section_id not in self._readings:
            section, entry = BY_ID[section_id], self.entry()
            self._seen[section_id] = self._seen_of(section, entry)
            try:
                reading = section.read(self.source, entry)
            except Exception as exc:
                logger.warning("settings not read", section=section_id, error=str(exc))
                reading = Reading(
                    "?",
                    [Row(say("unavailable: {why}", why=one_line(reason_of(exc), 300)))],
                )
            if not reading.rows:
                reading = replace(reading, rows=[Row(say("nothing here"), faint=True)])
            self._readings[section_id] = reading
        return self._readings[section_id]

    def _rows(self) -> list[Row]:
        return self.read(self.at).rows

    def row(self) -> Row | None:
        """The row the detail is on: where it was left, else the one in use, else the
        first."""
        rows = [r for r in self._rows() if not r.head]
        at = self._rows_at.get(self.at)
        found = next((r for r in rows if r.key == at), None)
        if found is None:
            found = next((r for r in rows if r.current), rows[0] if rows else None)
        return found

    # -- drawing --------------------------------------------------------

    def _lay_out(self, inside: bool) -> None:
        with self.shell.app.batch():
            self._doc = self._tree = None
            self._drawn = ()
            self.frame.show(inside)
            self._draw()
            self.focus()

    def _draw(self) -> None:
        self.frame.rows(self._groups(), self.at)
        if self.at == MODEL and self.frame.reading:
            self.shell.models.look(self.entry())
        if self.at == PACKAGES and self._asks_newer and self.frame.reading:
            self._asks_newer = False
            self.shell.spawn(self._look_for_newer())
        if not self.frame.reading:
            self._doc = self._tree = None
            self.frame.detail(None)
            self.frame.facts("")
            return
        if self._doc is None:
            self._make()
        section, entry = BY_ID[self.at], self.entry()
        width = self.shell.chrome.columns(SETTINGS) - MARGIN
        rows, chosen = self._rows(), self.row()
        label = label_cells(rows, width)
        title, about = say(section.title), say(section.about)
        if section.here and self.shell.kept.elsewhere:
            about = say(
                "Settings of this computer. The session runs in the KT of another one."
            )
        if section.whose:
            title = say("{setting} for {name}", setting=title, name=entry.view.name)
        items = [item(r, label, width, r is chosen) for r in rows]
        at = chosen.key if chosen is not None else None
        height = max(3, self.shell.size[1] - AROUND_ROWS)
        drawn = (title, about, items, at, height)
        if drawn != self._drawn:
            self._drawn = drawn
            with self.shell.app.batch():
                self._title.update(value=title)
                self._about.update(value=about)
                self._tree.update(items=items, selected=at, height=height)
        self.frame.facts(whole(chosen, label, width) if chosen is not None else "")

    def _groups(self) -> list[tuple[str, list[ListEntry]]]:
        out = []
        for group in GROUPS:
            sections = [s for s in SECTIONS if s.group == group]
            out.append(
                (
                    group,
                    [
                        ListEntry(say(s.title), kind=self.read(s.id).value, action=s.id)
                        for s in sections
                    ],
                )
            )
        return out

    def _make(self) -> None:
        doc = self._doc = self.shell.app.add_document()
        self._title = doc.add(Text("", bold=True))
        self._about = doc.add(Text("", tone="muted"))
        self._tree = doc.add(Cell(role="output")).add(Tree(items=[]))
        self._drawn = ()
        self.frame.detail(doc)

    # -- keys -----------------------------------------------------------

    def can(self) -> frozenset[str]:
        """What the keys do where they are: ``enter:<word>`` ``switch`` ``change`` ``whose``
        ``find``."""
        can = {"find"}
        if self.shell.multi and BY_ID[self.at].whose:
            can.add("whose")
        if not self.frame.inside:
            can.add("enter:open")
            return frozenset(can)
        row = self.row()
        if row is not None:
            if row.enter:
                can.add(f"enter:{row.enter}")
            if row.on is not None:
                can.add("switch")
            if row.choice is not None:
                can.add("change")
        return frozenset(can)

    def owns(self, node_id: int) -> bool:
        return self.frame.is_list(node_id) or (
            self._tree is not None and self._tree.id == node_id
        )

    def picked(self, node_id: int, value: str) -> None:
        """Enter, or a click on a row: one that has the keys acts, another one is gone to."""
        if self.frame.is_list(node_id):
            if value == self.at and not self.frame.inside:
                self._inside()
            elif value.startswith(HEAD):
                self._outside()
            else:
                self.at = value
                self._outside()
                if self.frame.narrow:
                    self._inside()
            return
        row = self.row()
        if row is not None and value == row.key and self.frame.inside:
            self._enter(row)
            return
        if not value.startswith(HEAD):
            self._rows_at[self.at] = value
        if not self.frame.inside:
            self._inside()
        self._drawn = ()
        self._draw()
        self.shell.refresh()

    def key(self, name: str) -> None:
        can, row = self.can(), self.row()
        match name:
            case "up" | "down" | "pageup" | "pagedown":
                self._step(STEPS[name])
            case "tab":
                self._outside() if self.frame.inside else self._inside()
            case "find":
                self._start(self._find())
            case "whose" if "whose" in can:
                cids = list(self.shell.entries)
                at = cids.index(self.entry().creature.creature_id)
                self.target = cids[(at + 1) % len(cids)]
                self.reload()
                self.shell.refresh()
            case "switch" if "switch" in can:
                self._switch(row)
            case "left" | "right" if "change" in can:
                option = row.choice.step(1 if name == "right" else -1)
                self._start(self._choose(row.choice.name, option))

    def _step(self, by: int) -> None:
        if self.frame.inside:
            keys = [r.key for r in self._rows() if not r.head]
            row = self.row()
            if row is None:
                return
            self._rows_at[self.at] = _moved(keys, row.key, by)
        else:
            self.at = _moved([s.id for s in SECTIONS], self.at, by)
        self._draw()
        self.shell.refresh()

    def _inside(self) -> None:
        self.shell.chrome.go(Place(page=SETTINGS, area=DETAIL, item=self.at))

    def _outside(self) -> None:
        self._lay_out(inside=False)
        self.shell.refresh()

    # -- acting ---------------------------------------------------------

    def _switch(self, row: Row) -> None:
        kind, _, what = row.action.partition(":")
        if kind == "module":
            self._start(self.modules.toggle(self.entry(), what))
        else:
            self._start(self.shell.settings.act(row.action))

    def _enter(self, row: Row) -> None:
        what, _, which = row.action.partition(":")
        entry, settings = self.entry(), self.shell.settings
        match what:
            case "module" if row.enter and which.startswith(f"{SERVER}:"):
                self._start(self.servers.menu(entry, which.partition(":")[2]))
            case "module" if row.enter:
                self._start(self.modules.options(entry, which))
            case "server":
                self._start(self.servers.add(entry))
            case "folder":
                self._start(self._folder(entry))
            case "time":
                self._start(open_time(self.shell, entry, which))
            case "asks":
                self._start(self.shell.asks.choose(entry, which))
            case "draws":
                self._start(self.shell.draws.open(entry))
            case "use":
                self._start(settings.use_model(entry, which))
            case "offer":
                self._start(self.shell.models.use(entry, which))
            case "more":
                self._unfold(which)
            case "again":
                self.shell.models.look(entry, again=which)
            case "pick":
                self._start(self._pick(which))
            case "section":
                self.shell.chrome.go(Place(page=SETTINGS, area=DETAIL, item=which))
            case "module" | "":
                pass
            case _:
                self._start(settings.act(row.action))

    def _unfold(self, provider: str, row: str = "") -> None:
        """Shows every model of ``provider`` and goes to ``row``, else to the first of them."""
        rest = self.read(self.at).folded.get(provider)
        if rest:
            self._rows_at[self.at] = row or rest[0].key
        self.source.unfolded.add(provider)
        self._reread(MODEL)

    def _start(self, coro: Coroutine) -> None:
        self.shell.spawn(self._tried(coro))

    async def _tried(self, coro: Coroutine) -> None:
        """Runs an action; what goes wrong is said, and the sections are read again."""
        try:
            await coro
        except Exception as exc:
            logger.warning("Settings action failed", error=str(exc))
            self.shell.app.notify(one_line(reason_of(exc), 300), "error")
        self.reload()
        self.shell.refresh()

    async def _choose(self, name: str, option: str) -> None:
        entry, settings = self.entry(), self.shell.settings
        if self.at == MODEL:
            now = model_id(entry.agent)
            listed = self.shell.models.listed(entry)
            wanted = with_variation(listed, now, name, option)
            await settings.use_model(entry, wanted)
        else:
            await settings.apply(name, option)

    async def _pick(self, name: str) -> None:
        """A display setting chosen from a list."""
        settings = self.shell.settings
        found = (i for i in settings.items_of("display") if name in i["chosen"])
        item = next(found)
        now, about = item["chosen"][name], item.get("detail") or None
        options = [
            {"label": option_name(name, o), "value": o, "current": o == now}
            for o in item["choices"][0][1]
        ]
        title = f"{item['label']} · {about}" if about else item["label"]
        option = await self.shell.panel(Picker(items=options, title=title))
        if option:
            await settings.apply(name, str(option))

    async def _folder(self, entry: "Entry") -> None:
        now = str(shown_folder(entry.agent))

        async def save(values: dict[str, str]) -> dict[str, str]:
            path = values["path"].strip()
            why = "" if path == now else await self._set_folder(entry, path)
            return {"path": why} if why else {}

        field = {"name": "path", "label": say("Folder"), "value": now}
        await self.shell.forms.ask(
            say("Folder for {name}", name=entry.view.name), [field], save
        )

    async def _set_folder(self, entry: "Entry", path: str) -> str:
        """Moves the creature there; why not, when it cannot."""
        if not path:
            return say("needs a folder")
        if self.shell.is_busy(entry):
            return say("wait until the creature is idle")
        ws = getattr(entry.agent, "workspace", None)
        if ws is None:
            return say("this creature has no folder to switch")
        # a session in a server: the folder is on that machine
        switch = getattr(ws, "switch", None)
        try:
            if switch is not None:
                applied = await switch(path)
            else:
                applied = ws.set(os.path.expanduser(path))
        except Exception as exc:
            return one_line(reason_of(exc), 300)
        self.shell.app.notify(
            say("{name} works in {applied}", name=entry.view.name, applied=applied),
            "success",
        )
        return ""

    async def _find(self) -> None:
        """Every row of every section in one list to type in; the chosen one is gone to."""
        items, folded = [], {}
        for section in SECTIONS:
            reading = self.read(section.id)
            rows = [(row, None) for row in reading.rows if not row.head]
            rows += [(r, name) for name, rest in reading.folded.items() for r in rest]
            for row, group in rows:
                value = f"{section.id}/{row.key}"
                if group is not None:
                    folded[value] = group
                elif row.action.startswith(f"{MORE}:"):
                    continue
                items.append(
                    {
                        "label": row.label,
                        "detail": one_line(row.text, 80) or None,
                        "value": value,
                        "group": say(section.title),
                    }
                )
        # two rows stay free for the text of the chosen setting, which may need them
        rows = max(6, self.shell.size[1] // 2 - 4)
        spec = Picker(items=items, title=say("Find a setting"), max_visible=rows)
        found = await self.shell.panel(spec)
        if found:
            if found in folded:
                self.source.unfolded.add(folded[found])
                self._reread(MODEL)
            self.shell.chrome.go(
                Place(page=SETTINGS, area=DETAIL, item=str(found)),
            )


def _moved(keys: list[str], at: str, by: int) -> str:
    index = keys.index(at) if at in keys else 0
    return keys[max(0, min(index + by, len(keys) - 1))]
