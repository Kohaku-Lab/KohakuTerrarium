"""What full screen draws around the conversation.

* **Pages** (the tab strip on top): Chat · Graph · Work · Debug · Settings. Chat is the
  conversation; the others are whole pages (``pages/``).
* **Rail** (``rail.py``): creatures, channels and what runs, left of the chat; in a narrow
  terminal a row above the input. A channel's chat sends as ``human``.
* **Third column** (``side.py``): the running work beside the chat of a wide terminal.
* **Live row** (``live_row.py``): what happens now, above the input.

The terminal's width alone decides which of them are there (``areas.py``), so the chat keeps its
width whatever runs; its height decides what gives way to the conversation (``around.py``). All
exist in every mode but only full screen draws them, so inline is unchanged. What the user makes
of the columns' widths is saved in ``ktui.json``.
"""

import asyncio
from typing import TYPE_CHECKING

from kohakutui import Event
from kohakutui.ui import Card, Node, TabStrip

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.terminal.ktui.channels import ChannelView
from kohakuterrarium.terminal.ktui.frame import areas
from kohakuterrarium.terminal.ktui.frame.areas import (
    RAIL,
    READ,
    SIDE,
    is_narrow,
    is_wide,
)
from kohakuterrarium.terminal.ktui.frame.around import Around, around
from kohakuterrarium.terminal.ktui.frame.live_row import LiveRow
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.frame.rail import Rail
from kohakuterrarium.terminal.ktui.frame.side import Side
from kohakuterrarium.terminal.ktui.keys.stack import CHAT, DETAIL, Place, Stack
from kohakuterrarium.terminal.ktui.logs.logtail import LogTail
from kohakuterrarium.terminal.ktui.pages.debug.debug import DEBUG
from kohakuterrarium.terminal.ktui.pages.graph.graph import GRAPH
from kohakuterrarium.terminal.ktui.pages.pages import Pages
from kohakuterrarium.terminal.ktui.pages.settings.settings import SETTINGS
from kohakuterrarium.terminal.ktui.pages.work.work import WORK
from kohakuterrarium.terminal.ktui.room.rooms import Rooms
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# the room of a badge that is not there: a call or a turn that starts moves no tab
NO_BADGE = " "
PAGE_TABS = (
    (CHAT, "Chat"),
    (GRAPH, "Graph"),
    (WORK, "Work"),
    (DEBUG, "Debug"),
    (SETTINGS, "Settings"),
)


class Chrome:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.logs = LogTail()
        self.drives = data.Drives(shell)
        self.rail = Rail(shell)
        self.side = Side(shell)
        self.live = LiveRow(shell.app, shell.chat_columns)
        self.rooms = Rooms(shell)
        self._following: asyncio.Task | None = None
        self.pages = Pages(shell, self.drives, self.logs)
        self.tabs: Node | None = None
        self.page = CHAT
        self.stack = Stack()
        # channel conversations opened so far, and the one shown (None: a creature's)
        self.channels: dict[str, ChannelView] = {}
        self.channel: ChannelView | None = None
        self._shown: list[dict] = []
        self._laid: tuple | None = None
        # how wide what is read was on each page, by the columns of the terminal
        self._columns: dict[tuple[str, int], int] = {}
        # the input box is on screen
        self._typing = True

    # -- building -------------------------------------------------------

    def build(self) -> None:
        self.rail.build()
        self.side.build()
        strip = TabStrip(
            tabs=self._page_tabs(), active=0, look="page", background=FRAME
        )
        self.tabs = self.shell.app.head.add(strip)
        self.lay_out()
        self.refresh()
        self._following = self.shell.spawn(self.rooms.follow())

    # -- columns --------------------------------------------------------

    def columns(self, page: str = "") -> int:
        """How wide what is read is drawn on ``page`` (the shown one): the conversation, or
        what a page shows beside its list."""
        columns = self.shell.size[0]
        now = self.shell.app.area(READ).columns
        return self._columns.get((page or self.page, columns)) or now or columns

    def _folded(self, name: str) -> bool:
        return bool(self.shell.config.panes.get(name, {}).get("collapsed"))

    @property
    def _has_chat_tabs(self) -> bool:
        """The other conversations are a row above the input."""
        return (
            self.shell.mode == "fullscreen"
            and is_narrow(self.shell.size[0])
            and not self._folded(RAIL)
            and len(self.rail.conversations()) > 1
        )

    @property
    def around(self) -> Around:
        """What the height of the terminal leaves around the conversation."""
        return around(self.shell.size[1], self._has_chat_tabs)

    def lay_out(self) -> None:
        """Shows what the terminal has room for around the chat; a page takes all of it."""
        shell = self.shell
        here = self.page == CHAT
        there = self.around
        tabs = here and self._typing and self._has_chat_tabs and there.chat_tabs
        pages = there.page_tabs or not here
        kept = {name: dict(own) for name, own in shell.config.panes.items()}
        inside = self.pages.inside
        laid = (self.page, inside, kept, tabs, pages, say("Chats"))
        if laid == self._laid:
            return
        self._laid = laid
        match self.page:
            case "chat":
                layout = areas.chat(kept)
            case "graph":
                layout = areas.picture()
            case "debug":
                layout = areas.records(DEBUG, inside)
            case page:
                layout = areas.listed(page, inside)
        with shell.app.batch():
            shell.app.layout = layout
            self.rail.show_tabs(tabs)
            self.tabs.update(hidden=not pages)
            self.live.show(here)

    def capture(self) -> None:
        """Stray prints, warnings and log records go to the Debug page (every mode)."""
        self.logs.capture()

    def release(self) -> None:
        self.logs.give_back()
        if self._following is not None:
            self._following.cancel()
        self.drives.close()

    # -- state ----------------------------------------------------------

    def relabel(self) -> None:
        """The language of the user changed."""
        self.lay_out()
        self.side.relabel()
        self.pages.debug.relabel()
        self.pages.settings.reload()

    def refresh(self) -> None:
        """Brings what is drawn up to date (inline: nothing is)."""
        shell = self.shell
        full = shell.mode == "fullscreen"
        if self.tabs is None or not shell.entries:
            return
        chatting = full and self.page == CHAT
        beside = chatting and is_wide(shell.size[0]) and not self._folded(SIDE)
        if self.channel is not None:
            self.channel.refresh()
            others = data.at_work_in(shell, self.channel.name)
        else:
            others = data.at_work(shell, full and not beside)
        self.live.keep(full or (self.channel is not None and bool(others)), others)
        self.lay_out()
        if not full:
            return
        tabs = self._page_tabs()
        if tabs != self._shown:
            self._shown = tabs
            self.tabs.update(tabs=tabs)
        if self.page != CHAT:
            self.pages.refresh()
            return
        self.rail.refresh(beside)
        self.side.refresh()

    def _page_tabs(self) -> list[dict]:
        shell, entries = self.shell, self.shell.entries
        unread = sum(e.view.unread for e in entries.values())
        unread += self.rooms.all_unread()
        # what the hidden live row would say
        working = "⚙" if entries and shell.is_busy(shell.focused) else None
        warnings = self.logs.unseen
        running = sum(len(e.view.jobs) for e in entries.values())
        badges = {
            WORK: str(running) if running and self.page != WORK else NO_BADGE,
            CHAT: (
                (str(unread) if unread else working or NO_BADGE)
                if self.page != CHAT
                else NO_BADGE
            ),
            DEBUG: str(warnings) if warnings and self.page != DEBUG else NO_BADGE,
        }
        return [
            {"label": say(label), "value": value, "badge": badges.get(value)}
            for value, label in PAGE_TABS
        ]

    def conversations(self) -> list[str]:
        return self.rail.conversations()

    # -- events ---------------------------------------------------------

    def handle(self, ev: Event) -> bool:
        """Takes the chrome's own events: sizes, rail, page tabs, panel and page lists."""
        if ev.kind == "area":
            self._sized(ev)
            return True
        if ev.kind == "select":
            self.shell.palette.close(refocus=False)
        if self.tabs is not None and ev.id == self.tabs.id:
            if ev.kind == "select" and ev.value:
                self.show_page(str(ev.value))
            return True
        if self.rail.owns(ev.id) or self.side.owns(ev.id):
            if ev.kind == "select":
                self.choose(str(ev.value or ""))
            return True
        return self.pages.picked(ev)

    def _sized(self, ev: Event) -> None:
        """An area has another size: what the user makes of the columns beside the chat stays."""
        name, folded = ev.data["name"], ev.data["folded"]
        if name in (RAIL, SIDE) and ev.data["by_user"]:
            kept = self.shell.config.panes.setdefault(name, {})
            kept["collapsed"] = folded
            if not folded:
                kept["width"] = ev.data["width"]
            self.shell.config.save()
            self.shell.refresh()
        elif name == READ and ev.data["shown"]:
            place, columns = (self.page, self.shell.size[0]), ev.data["columns"]
            if self._columns.get(place) != columns:
                self._columns[place] = columns
                self.shell.interactions.redraw()
            self.shell.refresh()

    def choose(self, value: str) -> None:
        """An entry picked beside the chat or on a page."""
        shell = self.shell
        kind, _, rest = value.partition(":")
        match kind:
            case "job" | "trace" | "program" | "drive" | "ask" | "art" if (
                shell.mode == "fullscreen"
            ):
                self.go(Place(page=WORK, area=DETAIL, item=value))
            case "job":
                cid, _, job_id = rest.partition(":")
                shell.spawn(shell.board.job(cid, job_id))
            case "trace":
                cid, _, job_id = rest.partition(":")
                shell.spawn(shell.board.trace(cid, job_id))
            case "program":
                shell.spawn(shell.board.program(rest))
            case "creature" | "channel":
                self.open(value)
            case "cfg":
                shell.spawn(shell.settings.act(value))

    def open(self, value: str) -> None:
        """Shows a conversation: ``creature:<id>`` or ``channel:<name>``."""
        kind, _, rest = value.partition(":")
        match kind:
            case "creature":
                self.shell.focus(rest)
            case "channel":
                self.show_channel(rest)
        self.refresh()

    # -- pages ----------------------------------------------------------

    @property
    def chatting(self) -> bool:
        """A conversation is what is shown, not a page or a form in its place."""
        return self.page == CHAT and not self.shell.forms.is_open

    def place(self) -> Place:
        """Where the user is: a page, or the conversation."""
        return self.pages.place() if self.page != CHAT else Place()

    def show_page(self, page: str) -> None:
        """A page key or tab. Pages are full screen only (inline they would go to
        scrollback)."""
        known = any(page == value for value, _ in PAGE_TABS)
        if self.shell.mode == "fullscreen" and known and page != self.page:
            self._go(self.stack.page(self.place(), page))

    def back(self) -> bool:
        """One step back towards the conversation; False when it is what is shown."""
        place = self.stack.back(self.place())
        if place is not None:
            self._go(place)
        return place is not None

    def go(self, place: Place) -> None:
        """A jump esc returns from."""
        self._go(self.stack.go(self.place(), place))

    def _go(self, place: Place) -> None:
        """Shows ``place`` over the current conversation."""
        if place.page != CHAT:
            self._show_page(place)
            return
        self._show_chat()
        self.refresh()

    def _show_page(self, place: Place) -> None:
        shell = self.shell
        values = [v for v, _ in PAGE_TABS]
        self.page = place.page
        # a page has no chat input (as the web's tabs): the input and its row hide
        self._chat_input(False)
        self.pages.show(place)
        self.tabs.update(active=values.index(place.page))
        shell.refresh()

    def reads(self, item: str) -> bool:
        """The Work page shows ``item`` with all it says."""
        return self.page == WORK and self.pages.work.reads(item)

    def told(self, item: str) -> Node | None:
        """What says on the Work page what ``item`` is about, while it :meth:`reads` it."""
        return self.pages.work.told(item) if self.page == WORK else None

    def resized(self) -> None:
        self.lay_out()
        self.pages.resized()

    def to_chat(self) -> None:
        """The current conversation, as the place esc goes no further back from."""
        self.shell.palette.close(refocus=False)
        self.stack.conversation()
        self._show_chat()

    def _show_chat(self) -> None:
        if self.page == CHAT:
            return
        self.page = CHAT
        self._chat_input(True)
        if self.tabs is not None:
            self.tabs.update(active=0)
        self._show_conversation()
        self.pages.hide()
        self.shell.refresh()

    def _show_conversation(self) -> None:
        view = self.shell.focused.view
        if self.channel:
            self.shell.app.show_document(self.channel.doc)
        else:
            self.shell.app.show_document(view.doc, view.heading())

    def restore_document(self) -> None:
        """Shows what the current page shows again (after a form drawn in its place), with the
        keys where they start."""
        shell = self.shell
        if self.page == CHAT:
            self._show_conversation()
            if shell.composer is not None:
                shell.composer.focus()
        else:
            self.pages.restore()

    def cover_input(self, covered: bool) -> None:
        """The palette takes the input box's place, and gives it back."""
        if self.page == CHAT:
            self._chat_input(not covered)

    def clear_below(self, cleared: bool) -> None:
        """The rows under the input box make room for the palette, and come back."""
        active = self.shell.active
        if active is not None and self.page == CHAT:
            active.update(hidden=cleared)

    def _chat_input(self, shown: bool) -> None:
        shell = self.shell
        self._typing = shown
        self.lay_out()
        for node in (shell.composer, shell.active):
            if node is not None:
                node.update(hidden=not shown)
        if shown and shell.composer is not None:
            shell.composer.focus()

    # -- channels -------------------------------------------------------

    def show_channel(self, name: str) -> None:
        shell = self.shell
        self.to_chat()
        tab = self.channels.get(name)
        if tab is None:
            tab = ChannelView(shell, name)
            self.channels[name] = tab
        if tab is self.channel:
            return
        if self.channel is not None:
            self.channel.shown(False)
        else:
            # the creature keeps working unseen: its unread count and notices run
            shell.focused.view.set_focused(False)
        self.channel = tab
        tab.shown(True)
        shell.refresh()

    def leave_channel(self) -> bool:
        """Stops showing the channel (the caller shows a creature); False when none was."""
        if self.channel is None:
            return False
        self.channel.shown(False)
        self.channel = None
        return True

    async def submit(self, text: str) -> bool:
        """Composer text: to the shown channel (True), else the caller sends it."""
        self.to_chat()
        if self.channel is None:
            return False
        self.shell.spawn(self.channel.send(text))
        return True

    # -- keys -----------------------------------------------------------

    def action(self, name: str) -> None:
        """``toggle_rail`` / ``toggle_side`` fold or open a column (saved); without room for the
        third one the Work page has what it shows. ``page_<n>`` opens the n-th page,
        ``next_chat`` / ``prev_chat`` step through the conversations in rail order."""
        match name:
            case "toggle_side" if not is_wide(self.shell.size[0]):
                self.show_page(WORK)
            case "toggle_rail" | "toggle_side":
                pane = RAIL if name == "toggle_rail" else SIDE
                folded = not self._folded(pane)
                self.shell.config.panes.setdefault(pane, {})["collapsed"] = folded
                self.shell.config.save()
                self.lay_out()
                self.shell.app.area(pane).fold(folded)
                self.shell.refresh()
            case _ if name.startswith("page_"):
                index = int(name.removeprefix("page_")) - 1
                if 0 <= index < len(PAGE_TABS):
                    self.show_page(PAGE_TABS[index][0])
            case "next_chat" | "prev_chat":
                values = self.conversations()
                if not values:
                    return
                current = self.rail.current()
                at = values.index(current) if current in values else 0
                step = 1 if name == "next_chat" else -1
                self.open(values[(at + step) % len(values)])

    async def show_logs(self) -> None:
        """``/logs``: the Debug page's logs; inline, which has none, docked at the input."""
        if self.shell.mode == "fullscreen":
            self.go(Place(page=DEBUG, item="logs"))
            return
        lines = self.logs.snapshot(40)
        self.logs.unseen = 0
        body = "```\n" + ("\n".join(lines) or say("no log lines yet")) + "\n```"
        await self.shell.panel(
            Card(
                title=say("Logs"),
                body=body,
                actions=[{"id": "close", "label": say("Close")}],
            )
        )

    def close(self) -> None:
        for tab in self.channels.values():
            tab.close()
        self.channels.clear()
        self.release()
