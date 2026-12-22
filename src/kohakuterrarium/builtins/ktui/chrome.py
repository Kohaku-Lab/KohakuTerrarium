"""Full-screen chrome, after the web's v2 session view.

* **Pages** (the tab strip on top): Chat · Graph · Work · Debug · Settings. Chat is the
  conversation; the others are whole pages (``pages/``).
* **Conversation rail** (left, Chat only): agents, then channels, each with a status mark and
  an unread count. Picking one shows its conversation; a channel's chat sends as ``human``.
* **Side panel** (right, Chat only): what is going on, in sections (``side.py``).

The chrome exists in every mode but only full screen draws it, so inline is unchanged.
Pane widths and collapsed state are saved in ``ktui.json``.
"""

from typing import TYPE_CHECKING, Any

from kohakutui import Event
from kohakutui.ui import Card, Node, Pane, TabStrip, Tree

import kohakuterrarium.builtins.ktui.chrome_data as data
from kohakuterrarium.builtins.ktui.channels import ChannelView
from kohakuterrarium.builtins.ktui.graph_edit import GraphEdit
from kohakuterrarium.builtins.ktui.keys.stack import CHAT, DETAIL, SIDE, Place, Stack
from kohakuterrarium.builtins.ktui.logtail import LogTail
from kohakuterrarium.builtins.ktui.pages.pages import Pages
from kohakuterrarium.builtins.ktui.pages.work.work import WORK
from kohakuterrarium.builtins.ktui.side import Side

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

PAGE_TABS = (
    ("chat", "Chat"),
    ("graph", "Graph"),
    (WORK, "Work"),
    ("debug", "Debug"),
    ("settings", "Settings"),
)
DEFAULT_WIDTH = {"rail": 22, "side": 34}
MIN_WIDTH = {"rail": 14, "side": 20}
# KohakuTUI folds panels to a strip, the right one first, before the chat gets narrower
MIN_CHAT = 30


def panel_columns(total: int, panels: dict[str, dict]) -> int:
    """The columns ``panels`` ("rail" and "side", those shown) take of ``total``, as KohakuTUI
    lays them out: a divider each, and a column of air on each side of the chat."""
    taken = {
        name: 1 if p["collapsed"] else 1 + _clamped(name, p["width"], total)
        for name, p in panels.items()
    }
    for name in ("side", "rail"):
        if name in taken and total - sum(taken.values()) - len(taken) < MIN_CHAT:
            taken[name] = 1
    return sum(taken.values()) + len(taken)


def _clamped(name: str, width: int, total: int) -> int:
    least = MIN_WIDTH[name]
    return max(least, min(width, max(total // 2, least)))


class Chrome:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.logs = LogTail()
        self.drives = data.Drives(shell)
        self.side = Side(shell, self.drives)
        self.pages = Pages(shell, self.drives, self.logs)
        self.graph = GraphEdit(shell)
        self.rail: Node | None = None
        self.tree: Node | None = None
        self.tabs: Node | None = None
        self.side_pane: Node | None = None
        self.page = "chat"
        self.stack = Stack()
        # channel conversations opened so far, and the one shown (None: a creature's)
        self.channels: dict[str, ChannelView] = {}
        self.channel: ChannelView | None = None
        self._shown: tuple = ()

    # -- building -------------------------------------------------------

    def build(self) -> None:
        app = self.shell.app
        rail = Pane(
            side="left", min=MIN_WIDTH["rail"], title="Chats", **self._saved("rail")
        )
        self.rail = app.panels.add(rail)
        self.tree = self.rail.add(Tree(items=[]))
        self.tabs = app.head.add(TabStrip(tabs=self._page_tabs(), active=0))
        side = Pane(
            side="right", min=MIN_WIDTH["side"], title="Activity", **self._saved("side")
        )
        self.side_pane = app.panels.add(side)
        self.side.build(self.side_pane)
        self.refresh()

    def _saved(self, name: str) -> dict:
        saved = self.shell.config.panes.get(name, {})
        width = saved.get("width") or DEFAULT_WIDTH[name]
        return {"width": width, "collapsed": bool(saved.get("collapsed", False))}

    def beside_chat(self, columns: int) -> int:
        """The columns of ``columns`` the panels beside the chat take."""
        shown = ["rail"] if self.side.empty else ["rail", "side"]
        return panel_columns(columns, {name: self._saved(name) for name in shown})

    def capture(self) -> None:
        """Stray prints, warnings and log records go to the Debug page (every mode)."""
        self.logs.capture()

    def release(self) -> None:
        self.logs.release()
        self.drives.close()

    # -- state ----------------------------------------------------------

    def refresh(self) -> None:
        """Brings what is drawn up to date; inline nothing is, so nothing is done."""
        shell = self.shell
        if self.tree is None or not shell.entries or shell.mode != "fullscreen":
            return
        items, tabs = self._rail_items(), self._page_tabs()
        shown = (repr(items), repr(tabs))
        if shown != self._shown:
            self._shown = shown
            self.tree.update(items=items)
            self.tabs.update(tabs=tabs)
        if self.page == "chat":
            self.side.refresh()
        else:
            self.pages.refresh()

    def _page_tabs(self) -> list[dict]:
        unread = sum(e.view.unread for e in self.shell.entries.values())
        unread += sum(c.unread for c in self.channels.values())
        warnings = self.logs.unseen
        running = sum(len(e.view.jobs) for e in self.shell.entries.values())
        badges = {
            WORK: str(running) if running and self.page != WORK else None,
            "chat": str(unread) if unread and self.page != "chat" else None,
            "debug": str(warnings) if warnings and self.page != "debug" else None,
        }
        return [
            {"label": label, "value": value, "badge": badges.get(value)}
            for value, label in PAGE_TABS
        ]

    def _status(self, entry: Any) -> tuple[str, str]:
        shell = self.shell
        if any(p.view is entry.view for p in shell.interactions.items):
            return "!", "warn"
        if shell.is_busy(entry):
            return "⚙", "info"
        return "●", "success"

    def _rail_items(self) -> list[dict]:
        shell = self.shell
        agents = []
        for cid, entry in shell.entries.items():
            icon, tone = self._status(entry)
            current = cid == shell.focus_id and self.channel is None
            agents.append(
                {
                    "label": entry.view.name + ("  ◂" if current else ""),
                    "value": f"creature:{cid}",
                    "icon": icon,
                    "tone": tone,
                    "detail": str(entry.view.unread) if entry.view.unread else None,
                }
            )
        agents.append(
            {"label": "+ add", "value": "graph:add_creature", "tone": "muted"}
        )
        items = [
            {
                "label": f"agents  {len(agents) - 1}",
                "value": "group:agents",
                "open": True,
                "children": agents,
            }
        ]
        names = self._channel_names()
        channels: list[dict] = []
        for name in names:
            tab = self.channels.get(name)
            current = tab is not None and tab is self.channel
            unread = tab.unread if tab else 0
            channels.append(
                {
                    "label": f"#{name}" + ("  ◂" if current else ""),
                    "value": f"channel:{name}",
                    "tone": "info" if current else None,
                    "detail": str(unread) if unread else None,
                }
            )
        channels.append(
            {"label": "+ add", "value": "graph:add_channel", "tone": "muted"}
        )
        items.append(
            {
                "label": f"channels  {len(channels) - 1}",
                "value": "group:channels",
                "open": True,
                "children": channels,
            }
        )
        return items

    def _channel_names(self) -> list[str]:
        entry = self.shell.entries.get(self.shell.focus_id)
        return ChannelView.names(self.shell.engine, entry) if entry else []

    def conversations(self) -> list[str]:
        """Rail order: agents, then channels."""
        values = [f"creature:{cid}" for cid in self.shell.entries]
        return values + [f"channel:{n}" for n in self._channel_names()]

    def _current(self) -> str:
        if self.channel is not None:
            return f"channel:{self.channel.name}"
        return f"creature:{self.shell.focus_id}"

    # -- events ---------------------------------------------------------

    def handle(self, ev: Event) -> bool:
        """Takes the chrome's own events: pane resizes, rail, page tabs, panel and page lists."""
        if ev.kind == "pane":
            return self._pane(ev)
        if self._strayed(ev):
            return True
        if ev.kind == "select":
            self.shell.palette.close(refocus=False)
        if self.tabs is not None and ev.id == self.tabs.id:
            if ev.kind == "select" and ev.value:
                self.show_page(str(ev.value))
            return True
        if self.tree is not None and ev.id == self.tree.id:
            if ev.kind == "select":
                self.open(str(ev.value or ""))
            return True
        if self.pages.work.frame.is_list(ev.id):
            if ev.kind == "select":
                self.pages.work.picked(str(ev.value or ""))
            return True
        if ev.id in self.side.lists() or ev.id in self.pages.trees():
            if ev.kind == "select":
                self.choose(str(ev.value or ""))
            return True
        name = self.pages.fields().get(ev.id)
        if name is not None:
            if ev.kind == "change" and ev.value is not None:
                value = str(ev.value)
                if not self.pages.field_changed(name, value):
                    self.shell.spawn(self.shell.settings.apply(name, value))
            return True
        return False

    def _strayed(self, ev: Event) -> bool:
        """KohakuTUI gives letters no control of a page takes to the hidden input box: they are
        dropped, and the page has the keys again."""
        composer = self.shell.composer
        if composer is None or ev.id != composer.id or self.page == CHAT:
            return False
        if ev.kind in ("change", "submit"):
            self.shell.composing.restore()
            self.pages.focus()
        return True

    def _pane(self, ev: Event) -> bool:
        for name, node in (("rail", self.rail), ("side", self.side_pane)):
            if node is not None and ev.id == node.id:
                self.shell.config.panes[name] = {
                    "width": int(ev.data.get("width", 0) or 0),
                    "collapsed": bool(ev.data.get("collapsed", False)),
                }
                self.shell.config.save()
                self.shell.refresh()
                return True
        return False

    def choose(self, value: str) -> None:
        """An entry picked in the side panel or on a page."""
        shell = self.shell
        kind, _, rest = value.partition(":")
        match kind:
            case "job" | "trace" | "drive" | "ask" if shell.mode == "fullscreen":
                self.go(Place(page=WORK, area=DETAIL, item=value))
            case "art":
                self.go(Place(area=SIDE, item=value))
            case "job":
                cid, _, job_id = rest.partition(":")
                shell.spawn(shell.board.job(cid, job_id))
            case "trace":
                cid, _, job_id = rest.partition(":")
                shell.spawn(shell.board.trace(cid, job_id))
            case "side":
                self.back()
            case "graph":
                shell.spawn(self.graph.act(rest))
            case "set":
                shell.spawn(self._session_setting(rest))
            case "creature" | "channel":
                self.open(value)
            case "model" | "key" | "info" | "cfg" | "login":
                shell.spawn(self._setting(value))

    async def _session_setting(self, what: str) -> None:
        await self.pages.session.act(what)
        if self.page == "settings":
            self.pages.refresh(force=True)

    async def _setting(self, value: str) -> None:
        await self.shell.settings.act(value)
        # a model or key changed in the dialog: the page shows the new value
        if self.page == "settings":
            self.pages.refresh(force=True)

    def open(self, value: str) -> None:
        """Shows a conversation: ``creature:<id>`` or ``channel:<name>``."""
        kind, _, rest = value.partition(":")
        match kind:
            case "creature":
                self.shell.focus(rest)
            case "channel":
                self.show_channel(rest)
            case "graph":
                self.shell.spawn(self.graph.act(rest))
        self.refresh()

    # -- pages ----------------------------------------------------------

    def place(self) -> Place:
        """Where the user is: a page, or the conversation with a detail beside it."""
        if self.page != CHAT:
            return self.pages.place()
        folded = self._saved("side")["collapsed"]
        if self.shell.mode != "fullscreen" or self.side.detail is None or folded:
            return Place()
        return Place(area=SIDE, item=self.side.detail.item)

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
        if place.item:
            self.side.open(place.item)
            if self._saved("side")["collapsed"]:
                self.action("toggle_side")
        else:
            self.side.close_detail()
        self._show_chat()
        self.refresh()

    def _show_page(self, place: Place) -> None:
        shell = self.shell
        values = [v for v, _ in PAGE_TABS]
        self.page = place.page
        self._panes(hidden=True)
        # a page has no chat input (as the web's tabs): the input and its row hide
        self._chat_input(False)
        self.pages.show(place)
        self.tabs.update(active=values.index(place.page))
        shell.refresh()

    def reads(self, item: str) -> bool:
        """The Work page shows ``item`` with all it says."""
        return self.page == WORK and self.pages.work.reads(item)

    def resized(self) -> None:
        self.pages.work.resized()

    def to_chat(self) -> None:
        """The current conversation, as the place esc goes no further back from."""
        self.shell.palette.close(refocus=False)
        self.stack.conversation()
        self._show_chat()

    def _show_chat(self) -> None:
        if self.page == CHAT:
            return
        self.page = CHAT
        self._panes(hidden=False)
        self._chat_input(True)
        if self.tabs is not None:
            self.tabs.update(active=0)
        doc = self.channel.doc if self.channel else self.shell.focused.view.doc
        self.shell.app.show_document(doc)
        self.pages.hide()
        self.shell.refresh()

    def restore_document(self) -> None:
        """Shows what the current page shows again (after a form drawn in its place), with the
        keys where they start."""
        shell = self.shell
        if self.page == CHAT:
            doc = self.channel.doc if self.channel else shell.focused.view.doc
            shell.app.show_document(doc)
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
        for node in (self.shell.active, self.shell.footer):
            if node is not None and self.page == CHAT:
                node.update(hidden=cleared)

    def _chat_input(self, shown: bool) -> None:
        shell = self.shell
        for node in (shell.composer, shell.active, shell.footer):
            if node is not None:
                node.update(hidden=not shown)
        if shown and shell.composer is not None:
            shell.composer.focus()

    def _panes(self, hidden: bool) -> None:
        if self.rail is not None:
            self.rail.update(hidden=hidden)
        if self.side_pane is not None:
            # an empty side panel stays hidden on the Chat page too
            self.side_pane.update(hidden=hidden or bool(self.side.empty))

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

    def channel_changed(self, tab: ChannelView) -> None:
        self.refresh()

    async def submit(self, text: str) -> bool:
        """Composer text: to the shown channel (True), else the caller sends it."""
        self.to_chat()
        if self.channel is None:
            return False
        await self.channel.send(text)
        return True

    # -- keys -----------------------------------------------------------

    def action(self, name: str) -> None:
        """``toggle_rail`` / ``toggle_side`` collapse or open a panel (saved),
        ``page_<n>`` opens the n-th page, ``next_chat`` / ``prev_chat`` step through the
        conversations in rail order."""
        match name:
            case "toggle_rail" | "toggle_side":
                pane = "rail" if name == "toggle_rail" else "side"
                node = self.rail if pane == "rail" else self.side_pane
                if node is None:
                    return
                saved = self.shell.config.panes.setdefault(pane, self._saved(pane))
                saved["collapsed"] = not saved.get("collapsed", False)
                node.update(collapsed=saved["collapsed"])
                self.shell.config.save()
                self.shell.refresh()
            case _ if name.startswith("page_"):
                index = int(name.removeprefix("page_")) - 1
                if 0 <= index < len(PAGE_TABS):
                    self.show_page(PAGE_TABS[index][0])
            case "next_chat" | "prev_chat":
                values = self.conversations()
                if not values:
                    return
                current = self._current()
                at = values.index(current) if current in values else 0
                step = 1 if name == "next_chat" else -1
                self.open(values[(at + step) % len(values)])

    async def show_logs(self) -> None:
        """``/logs``: the log tail docked at the input (inline has no Debug page)."""
        lines = self.logs.snapshot(40)
        self.logs.unseen = 0
        body = "```\n" + ("\n".join(lines) or "no log lines yet") + "\n```"
        await self.shell.panel(
            Card(title="Logs", body=body, actions=[{"id": "close", "label": "Close"}])
        )

    def close(self) -> None:
        for tab in self.channels.values():
            tab.close()
        self.channels.clear()
        self.release()
