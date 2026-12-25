"""The conversations: creatures, then channels, each with its unread count, and what runs. A
column beside the chat; in a narrow terminal a row of tabs above the input.
"""

from typing import TYPE_CHECKING

from kohakutui.ui import Node, Pane, TabStrip, Tree

from kohakuterrarium.terminal.ktui.channels import ChannelView
from kohakuterrarium.terminal.ktui.frame.look import FRAME, colourless
from kohakuterrarium.terminal.ktui.frame.widths import MIN_WIDTH, RAIL, clamped
from kohakuterrarium.terminal.ktui.pages.graph.picture import state
from kohakuterrarium.terminal.ktui.pages.work.items import running
from kohakuterrarium.terminal.ktui.palette.entry import Entry, row
from kohakuterrarium.terminal.ktui.remote.absence import MARK as AWAY, machine_of
from kohakuterrarium.terminal.ktui.view.signs import ASKS, IDLE
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

HEAD = "head:"
# a name keeps this many cells before what follows it gets any
LEAST = 10


class Rail:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.pane: Node | None = None
        self.tree: Node | None = None
        self.strip: Node | None = None
        self._drawn: tuple = ()
        self._at = ""

    def build(self) -> None:
        app = self.shell.app
        spec = Pane(side="left", min=MIN_WIDTH[RAIL], title=say("Chats"), hidden=True)
        spec.background = FRAME
        self.pane = app.panels.add(spec)
        self.tree = self.pane.add(Tree(items=[]))
        strip = TabStrip(tabs=[], look="page", background=FRAME)
        self.strip = app.bottom.add(strip, index=0)
        self.strip.update(hidden=True)

    def lay_out(self, column: dict | None, tabs: bool) -> None:
        """``column``: the panel's width and whether it is folded, none while it is not shown;
        ``tabs``: the row above the input."""
        if column is not None:
            self.pane.update(hidden=False, **column)
        else:
            self.pane.update(hidden=True)
        self.strip.update(hidden=not tabs)

    def relabel(self) -> None:
        """The language of the user changed."""
        self.pane.update(title=say("Chats"))

    def owns(self, node_id: int) -> bool:
        return any(n is not None and n.id == node_id for n in (self.tree, self.strip))

    # -- what is listed -------------------------------------------------

    def current(self) -> str:
        channel = self.shell.chrome.channel
        if channel is not None:
            return f"channel:{channel.name}"
        return f"creature:{self.shell.focus_id}"

    def creatures(self) -> list[Entry]:
        shell = self.shell
        out = []
        for cid, entry in shell.entries.items():
            icon, tone, _ = state(shell, entry)
            unread = str(entry.view.unread or "")
            action = f"creature:{cid}"
            machine = machine_of(entry.creature)
            out.append(Entry(entry.view.name, machine, unread, action, icon, tone))
        return out

    def channels(self) -> list[Entry]:
        shell = self.shell
        entry = shell.entries.get(shell.focus_id)
        names = ChannelView.names(shell.engine, entry) if entry else []
        out = []
        for name in names:
            unread = str(shell.chrome.rooms.unread(name) or "")
            out.append(Entry(name, "", unread, f"channel:{name}", "#"))
        return out

    def conversations(self) -> list[str]:
        """Creatures, then channels, in the order they are listed."""
        return [e.action for e in (*self.creatures(), *self.channels())]

    # -- drawing --------------------------------------------------------

    def refresh(self, columns: int, width: int, beside: bool) -> None:
        """Draws what changed. ``width``: the panel's, of a terminal of ``columns``;
        ``beside``: the right column lists all that runs, and here stands only what the
        creature on screen does now."""
        creatures, channels = self.creatures(), self.channels()
        at = self.current()
        cells = clamped(RAIL, width, columns) - 2
        shell = self.shell
        work = running(shell, shell.focus_id)[-1:] if beside else running(shell)
        items: list[dict] = []
        for title, entries in (
            ("creatures", creatures),
            ("channels", channels),
            ("running", work),
        ):
            if entries:
                items.append(
                    {"label": say(title), "value": HEAD + title, "tone": "faint"}
                )
            for e in entries:
                item = row(e, e.action, cells, e.action == at, LEAST)
                if title == "creatures":
                    # the mark says how it is; its name is a name
                    item["icon_tone"] = item.pop("tone")
                    if e.icon == AWAY:
                        item["tone"] = "faint"
                items.append(item)
        tabs = [_tab(e) for e in creatures] + [_tab(e, "#") for e in channels]
        drawn = (items, tabs, at)
        if drawn == self._drawn:
            return
        self._drawn = drawn
        self.tree.update(items=items)
        if at != self._at:
            # the list's own cursor is left where it is while the conversation stays
            self._at = at
            self.tree.update(selected=at)
        values = [tab["value"] for tab in tabs]
        active = values.index(at) if at in values else 0
        self.strip.update(tabs=tabs, active=active)


def _tab(entry: Entry, before: str = "") -> dict:
    marked = entry.icon in (ASKS, IDLE)
    mark = f"{entry.icon} " if marked else before
    if colourless() and not before:
        # a dot tells how the creature is only by its colour
        return {
            "label": f"{entry.icon} {entry.name}",
            "value": entry.action,
            "badge": entry.kind or None,
        }
    return {
        "label": f"{mark}{entry.name}",
        "value": entry.action,
        "dot": None if before or entry.icon == IDLE else entry.tone,
        "badge": entry.kind or None,
    }
