"""Full-screen pages beside Chat: Graph, Work, Debug and Settings, shown where the chat is and
kept up to date while shown.

* **Graph** (``graph/``): creatures and channels as a picture that is edited in place, with
  the row and the column it is on in words beside it, and the session's totals below.
* **Work** (``work/``): a list of what waits for the user, runs, is planned (drives) and is
  finished; the entry the list is on is shown beside it.
* **Debug** (``debug/``): a list of log lines, recorded events, tool calls or the parts of the
  system prompt, the one the list is on in full beside it.
* **Settings** (``settings/``): a list of every setting with its value: one creature's (model,
  plugins, tools, folder, triggers), KT's own (default model, keys, providers, look), and
  what can only be read; the rows of the one the list is on are beside it.
"""

from typing import TYPE_CHECKING

from kohakutui import Event

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.terminal.ktui.keys.stack import Place
from kohakuterrarium.terminal.ktui.logs.logtail import LogTail
from kohakuterrarium.terminal.ktui.pages.debug.debug import DEBUG, DebugPage
from kohakuterrarium.terminal.ktui.pages.graph.graph import GRAPH, GraphPage
from kohakuterrarium.terminal.ktui.pages.settings.settings import SETTINGS, SettingsPage
from kohakuterrarium.terminal.ktui.pages.work.work import WORK, WorkPage

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

Page = GraphPage | WorkPage | DebugPage | SettingsPage


class Pages:
    def __init__(self, shell: "KtuiShell", drives: data.Drives, logs: LogTail):
        self.shell = shell
        self.graph = GraphPage(shell)
        self.work = WorkPage(shell, drives)
        self.debug = DebugPage(shell, logs)
        self.settings = SettingsPage(shell)
        self.all: dict[str, Page] = {
            GRAPH: self.graph,
            WORK: self.work,
            DEBUG: self.debug,
            SETTINGS: self.settings,
        }
        self.shown: str | None = None

    @property
    def _page(self) -> Page | None:
        return self.all.get(self.shown or "")

    def show(self, place: Place) -> None:
        """Puts the page of ``place`` where the conversation is, with the keys."""
        for name, page in self.all.items():
            if name != place.page:
                page.hide()
        self.shown = place.page
        self._page.show(place)

    def hide(self) -> None:
        """The conversation is shown again."""
        self.shown = None
        for page in self.all.values():
            page.hide()

    def restore(self) -> None:
        """The shown page's document again, after a form in its place."""
        self.resized()
        self.focus()

    def resized(self) -> None:
        """The terminal has another size."""
        if self._page is not None:
            self._page.resized()

    def focus(self) -> None:
        if self._page is not None:
            self._page.focus()

    def beside(self, columns: int) -> int:
        """The columns of ``columns`` that what is beside the shown document takes."""
        page = self._page
        if page is None:
            return 0
        beside = page.beside if isinstance(page, GraphPage) else page.frame.beside
        return beside(columns)

    @property
    def writing(self) -> bool:
        """The shown page has a text field open that takes the keys."""
        return self._page is self.graph and self.graph.naming

    def can(self) -> frozenset[str]:
        return self._page.can() if self._page is not None else frozenset()

    def place(self) -> Place:
        return self._page.place() if self._page is not None else Place()

    def picked(self, ev: Event) -> bool:
        """Takes the events of a page's own controls; False for others."""
        page = self._page
        if page is None or not page.owns(ev.id):
            return False
        if isinstance(page, GraphPage):
            page.handle(ev)
        elif ev.kind == "select":
            page.picked(ev.id, str(ev.value or ""))
        return True

    def key(self, page: str, name: str) -> None:
        """A key of ``page``, which has to be the one shown."""
        if page == self.shown:
            self.all[page].key(name)

    def refresh(self) -> None:
        """Redraws the shown page (only what changed)."""
        if self._page is not None:
            self._page.refresh()
