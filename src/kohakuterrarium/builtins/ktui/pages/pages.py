"""Full-screen pages beside Chat: Graph, Work, Debug and Settings. Each is a kohakutui
document shown where the chat is, kept up to date while shown.

* **Graph**: the focused graph as a tree (enter on a creature or channel opens its chat),
  and its edits: add a creature or a channel, connect or disconnect a channel.
* **Work** (``work/``): a list of what waits for the user, runs, is planned (goals) and is
  finished, then the creatures and totals; the entry the list is on is shown beside it.
* **Debug** (``debug/``): logs, recorded events, the system prompt, the tool trace.
* **Settings** (``settings/``): a list of every setting with its value: one creature's (model,
  plugins, tools, folder, triggers), KT's own (default model, keys, providers, look), and
  what can only be read; the rows of the one the list is on are beside it.
"""

from typing import TYPE_CHECKING

from kohakutui import Event
from kohakutui.ui import Node

import kohakuterrarium.builtins.ktui.chrome_data as data
from kohakuterrarium.builtins.ktui.graph_edit import GRAPH_ACTIONS
from kohakuterrarium.builtins.ktui.keys.stack import Place
from kohakuterrarium.builtins.ktui.logtail import LogTail
from kohakuterrarium.builtins.ktui.pages.debug.debug import DebugPage
from kohakuterrarium.builtins.ktui.pages.settings.settings import SETTINGS, SettingsPage
from kohakuterrarium.builtins.ktui.pages.sections import Section, Sections
from kohakuterrarium.builtins.ktui.pages.work.work import WORK, WorkPage

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell


class Pages:
    def __init__(self, shell: "KtuiShell", drives: data.Drives, logs: LogTail):
        self.shell = shell
        self.work = WorkPage(shell, drives)
        self.logs = logs
        self.debug = DebugPage(shell, logs)
        self.settings = SettingsPage(shell)
        # the pages made of a list and a detail
        self.lists = {WORK: self.work, SETTINGS: self.settings}
        self.docs: dict[str, Node] = {}
        self.sections: dict[str, Sections] = {}
        self.shown: str | None = None

    @property
    def _list(self) -> WorkPage | SettingsPage | None:
        """The shown page, when it is a list and a detail."""
        return self.lists.get(self.shown or "")

    def show(self, place: Place) -> None:
        """Puts the page of ``place`` where the conversation is, its first control with the
        keys."""
        app, page = self.shell.app, place.page
        for name, other in self.lists.items():
            if name != page:
                other.hide()
        if page in self.lists:
            self.shown = page
            self.lists[page].show(place)
            return
        # a page opens at its top; Debug follows its newest lines like a chat
        app.show_document(self.doc(page), top=page != "debug")
        self.focus()

    def hide(self) -> None:
        """The conversation is shown again."""
        self.shown = None
        for page in self.lists.values():
            page.hide()

    def restore(self) -> None:
        """The shown page's document again, after a form in its place."""
        if self._list is not None:
            self._list.resized()
        elif self.shown is not None:
            self.shell.app.show_document(self.doc(self.shown))
        self.focus()

    def resized(self) -> None:
        """The terminal has another size."""
        if self._list is not None:
            self._list.resized()

    def focus(self) -> None:
        if self._list is not None:
            self._list.focus()
        elif self.shown is not None:
            first = self.sections[self.shown].first()
            if first is not None:
                first.focus()

    def beside(self, columns: int) -> int:
        """The columns of ``columns`` a list beside the shown page takes."""
        return self._list.frame.beside(columns) if self._list is not None else 0

    def can(self) -> frozenset[str]:
        return self._list.can() if self._list is not None else frozenset()

    def place(self) -> Place:
        return self._list.place() if self._list is not None else Place(page=self.shown)

    def picked(self, ev: Event) -> bool:
        """Takes the events of a page's lists; False for others."""
        if self._list is None or not self._list.owns(ev.id):
            return False
        if ev.kind == "select":
            self._list.picked(ev.id, str(ev.value or ""))
        return True

    def key(self, page: str, name: str) -> None:
        """A key of ``page``, which has to be the one shown."""
        if page == self.shown:
            self.lists[page].key(name)

    def doc(self, page: str) -> Node:
        """The page's document, made and filled the first time it is asked for."""
        if page not in self.docs:
            self.docs[page] = self.shell.app.add_document()
            self.sections[page] = Sections(self.docs[page], spaced=False, celled=True)
        self.shown = page
        self.refresh(force=True)
        return self.docs[page]

    def trees(self) -> set[int]:
        return {i for s in self.sections.values() for i in s.trees()}

    def fields(self) -> dict[int, str]:
        return {i: n for s in self.sections.values() for i, n in s.fields.items()}

    def refresh(self, force: bool = False) -> None:
        """Redraws the shown page (only what changed)."""
        page = self.shown
        if self._list is not None:
            self._list.refresh()
            return
        if page is None or page not in self.sections:
            return
        if page == "debug" and not force and not self.debug.changed():
            return
        try:
            content = self._content(page)
        except Exception as exc:  # a page must never take the UI down
            content = [("error", None, "text", f"unavailable: {exc}")]
        self.sections[page].show(content)

    def field_changed(self, name: str, value: str) -> bool:
        """A page's own field (the debug view); False for others."""
        if name != "debug_view":
            return False
        self.debug.view = value
        self.refresh(force=True)
        # the page may have been laid out again: the keys stay on the field just used
        node = self.sections[self.shown].field_node(name) if self.shown else None
        if node is not None:
            node.focus()
        # another view of the page starts at its top (Debug's logs follow their end)
        self.shell.app.scroll_to(top=value != "logs")
        return True

    def _content(self, page: str) -> list[Section]:
        shell = self.shell
        match page:
            case "graph":
                tree = data.graph_tree(shell)
                hint = "enter or a click on a creature or channel opens its chat"
                return [
                    ("edit", None, "tree", GRAPH_ACTIONS),
                    ("tree", "Graph", "tree", tree),
                    ("hint", None, "text", hint),
                ]
            case "debug":
                return self.debug.sections()
        return []
