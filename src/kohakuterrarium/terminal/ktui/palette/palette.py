"""The palette at work: ctrl+k opens everything, ``/`` in an empty input the commands, and
``/resume`` the saved sessions. It is drawn where the input box is, in both modes.

With ``/`` the input box itself holds the words, so nothing typed ahead is lost; ctrl+k brings
a line of its own and leaves the draft alone. What is typed before that line is there goes into
the input box; it is taken out of it again and stands in the line.
"""

import asyncio
from collections.abc import Awaitable, Callable
from inspect import iscoroutinefunction
from typing import TYPE_CHECKING, Any, Protocol

from kohakutui import Event
from kohakutui.ui import Composer, Node, Text, Tree

from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.asks import BACK
from kohakuterrarium.terminal.ktui.keys.stack import CHAT, DETAIL, Place
from kohakuterrarium.terminal.ktui.pages.graph.graph import GRAPH, NAME
from kohakuterrarium.terminal.ktui.palette.elsewhere import guide_address
from kohakuterrarium.terminal.ktui.palette.entry import (
    COMMAND,
    MIN_NAME,
    Entry,
    row,
)
from kohakuterrarium.terminal.ktui.palette.rank import SLASH, found
from kohakuterrarium.terminal.ktui.palette.sources import entries, typed_commands
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.wording.common_start import common_start

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

ANYTHING = "a name, a command, a model, a setting"
NOTHING = "nothing found"
# drawn at most; more words narrow the rest
LISTED = 200


def list_rows(lines: int) -> int:
    """The list's height on a screen of ``lines``: KohakuTUI gives everything below the
    conversation half of what is under the tabs, and the box typed into and the key line take four.
    """
    return max(3, min(12, (lines - 1) // 2 - 4))


def added(before: str, now: str) -> str | None:
    """What was typed into ``before`` to make it ``now``; None when something went too."""
    start = common_start([before, now])
    rest = before[len(start) :]
    if len(now) < len(before) or not now.endswith(rest):
        return None
    return now[len(start) : len(now) - len(rest)]


class Search(Protocol):
    """Finds more of the ``rows`` of a list than their own words do, as words are typed."""

    rows: list[Entry]

    @property
    def entries(self) -> list[Entry]: ...

    def typed(self, query: str) -> None: ...

    def close(self) -> None: ...


class Palette:
    """``KtuiShell.palette``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.query = ""
        self.shown: list[Entry] = []
        self.at = 0
        self._entries: list[Entry] = []
        # the line typed into, unless the input box is; the list and the space below it
        self._line: Node | None = None
        self._list: Node | None = None
        self._space: Node | None = None
        # what had the keys before
        self._before: Node | None = None
        self._choose: Callable[[Entry], None] | None = None
        # answers :meth:`pick`
        self._waiting: asyncio.Future | None = None
        self._search: Search | None = None
        # what :meth:`pick` lists is still being read, and enter came for the words typed
        self._reading = self._entered = False
        # the draft when a line of its own was asked for, until that is closed, and what was
        # typed into the input box since
        self._draft: str | None = None
        self._ahead = ""

    @property
    def is_open(self) -> bool:
        return self._list is not None

    @property
    def slash(self) -> bool:
        """Open under the input box, which holds the words."""
        return self.is_open and self._line is None

    @property
    def covers(self) -> bool:
        """Open in place of the input box."""
        return self._line is not None

    @property
    def everything(self) -> bool:
        """Open by ctrl+k, with all there is to go to."""
        return self.covers and self._choose == self._act

    # -- opening --------------------------------------------------------

    def toggle(self, focus: Any = None) -> None:
        """ctrl+k. ``focus``: the id of the control that had the keys."""
        if self.covers:
            self.close()
            return
        self._await_line()
        self.shell.spawn(self._everything(focus))

    def _await_line(self) -> None:
        """From here on what is typed into the input box is meant for the line to come."""
        self._draft = self.shell.composing.draft
        self._ahead, self._entered = "", False

    def _typed_ahead(self, ev: Event) -> bool:
        """What came into the input box since the line was asked for goes to the line."""
        text = ev.value
        if isinstance(text, dict):
            text = text.get("text" if ev.kind == "submit" else "draft")
        if text is None:
            return False
        gain = added(self._draft, str(text))
        if gain is None:
            self._draft, self._ahead = str(text), ""
        if not (gain or self._ahead):
            return False
        rest = self.query.removeprefix(self._ahead)
        self._ahead = gain
        self._entered = ev.kind == "submit"
        if self.covers:
            self.shell.composing.set_text(self._draft)
            self._line.update(value=gain + rest)
            entered = self._entered
            self._typed(gain + rest)
            if entered:
                self.choose()
        return True

    async def _everything(self, focus: Any) -> None:
        shell = self.shell
        try:
            await shell.close_dialogs()
            shell.models.forget()
            self._open(entries(shell), say(ANYTHING), self._act, focus)
        finally:
            if not self.covers:
                self._draft = None
        shell.models.look(shell.focused)
        modules = shell.chrome.pages.settings.modules
        cid = shell.focused.creature.creature_id
        if cid not in modules.loaded:
            await modules.load(cid)
            self.reread()
        await asyncio.gather(
            shell.kept.load(),
            shell.asks.load(shell.focused),
            shell.draws.load(shell.focused),
        )
        self.reread()

    def reread(self) -> None:
        """More is known of what ctrl+k lists; the list stays on its entry."""
        if self.everything:
            here = self._here()
            self._entries = entries(self.shell)
            self._draw(keep=here)

    def relist(self, listed: list[Entry]) -> None:
        """Shows ``listed`` in the list of :meth:`pick`, which stays on its entry."""
        if self._waiting is not None and self._search is not None and self._search.rows:
            here = self._here()
            self._entries = listed
            self._draw(keep=here)

    async def pick(
        self,
        hint: str,
        loading: str,
        read: Callable[[], list[Entry] | Awaitable[list[Entry]]],
        search: Search | None = None,
    ) -> str | None:
        """Lists what ``read`` returns and waits: the chosen action, or None when closed.
        A plain function runs in a thread. ``search`` hears what is typed and answers by :meth:`relist`.
        Words and an enter typed before the list is there choose from it once it is.
        """
        done: asyncio.Future = asyncio.get_running_loop().create_future()
        self._await_line()
        try:
            await self.shell.close_dialogs()
            self._reading = True
            self._open([Entry(name=loading, tone="muted")], hint, done.set_result)
        finally:
            if not self.covers:
                self._draft = None
        self._waiting, self._search = done, search
        try:
            if iscoroutinefunction(read):
                rows = await read()
            else:
                rows = await asyncio.to_thread(read)
        except BaseException:
            self.close()
            raise
        if self._waiting is done:
            if search is not None:
                search.rows = rows
                rows = search.entries
            self._entries, self._reading = rows, False
            self._draw()
            if self._entered:
                self.choose()
        entry = await done
        return entry.action if entry is not None else None

    def _open(
        self,
        listed: list[Entry],
        hint: str,
        choose: Callable[[Entry], None],
        focus: Any = None,
    ) -> None:
        reading, entered = self._reading, self._entered
        draft, ahead = self._draft, self._ahead
        self.close(refocus=False)
        self._reading, self._entered = reading, entered
        self._draft, self._ahead = draft, ahead
        app = self.shell.app
        self._before = Node(app, int(focus), "") if focus else None
        self._choose = choose
        self._entries = listed
        self.query, self.at = ahead, 0
        with app.batch():
            if ahead:
                self.shell.composing.set_text(draft or "")
            self._line = app.bottom.add(
                Composer(
                    placeholder=hint, boxed=True, report_draft=True, value=ahead or None
                ),
                index=0,
            )
            self._mount(index=1)
            self.shell.chrome.cover_input(True)
            self._line.focus()
            self.shell.refresh()
        if self._entered:
            self.choose()

    def _mount(self, index: int) -> None:
        bottom = self.shell.app.bottom
        self._list = bottom.add(Tree(items=[], label_min=MIN_NAME), index=index)
        self._space = bottom.add(Text(""), index=index + 1)
        self._draw()

    def drafted(self, before: str, draft: str) -> None:
        """The input box changed: a ``/`` typed into an empty one lists the commands, and they
        follow what is typed until it is no command any more."""
        command = draft.startswith(SLASH) and "\n" not in draft
        if self.slash:
            self._typed(draft) if command else self.close()
        elif draft == SLASH and not before:
            self.close(refocus=False)
            self._choose = self._act
            self._entries = typed_commands(self.shell)
            self.query, self.at = draft, 0
            self._mount(index=1)
            self.shell.chrome.clear_below(True)
            self.shell.refresh()

    def close(self, refocus: bool = True) -> None:
        """Takes it off the screen; the keys go back where they were."""
        if not self.is_open:
            return
        covered, before = self.covers, self._before
        for node in (self._line, self._list, self._space):
            if node is not None:
                node.remove()
        self._line = self._list = self._space = self._before = None
        self._reading = self._entered = False
        self._draft, self._ahead = None, ""
        done, self._waiting = self._waiting, None
        search, self._search = self._search, None
        if search is not None:
            search.close()
        if done is not None and not done.done():
            done.set_result(None)
        if not covered:
            self.shell.chrome.clear_below(False)
            if refocus:
                self.shell.composer.focus()
        else:
            self.shell.chrome.cover_input(False)
            elsewhere = self.shell.chrome.page != CHAT or self.shell.forms.is_open
            if refocus and before is not None and elsewhere:
                before.focus()
        self.shell.refresh()

    def dismiss(self) -> None:
        """esc: also takes back a ``/`` with nothing after it."""
        bare = self.slash and self.query == SLASH
        self.close()
        if bare:
            self.shell.composing.set_text("")

    # -- drawing --------------------------------------------------------

    def _typed(self, query: str) -> None:
        self.query, self.at, self._entered = query, 0, False
        self._draw()
        if self._search is not None:
            self._search.typed(query)

    def _draw(self, keep: Entry | None = None) -> None:
        """Always the same height, so the input box above it does not move. ``keep``: the entry
        the list stays on."""
        self.shown = found(self._entries, self.query)[:LISTED]
        if keep is not None:
            actions = [e.action for e in self.shown]
            self.at = actions.index(keep.action) if keep.action in actions else 0
        self.at = max(0, min(self.at, len(self.shown) - 1))
        self._listed()

    def _listed(self) -> None:
        height = list_rows(self.shell.size[1])
        nothing = Entry(name=say(NOTHING), tone="muted")
        if self._reading:
            nothing = self._entries[0]
        items = [
            row(entry, str(i), chosen=i == self.at)
            for i, entry in enumerate(self.shown)
        ] or [row(nothing, "0")]
        empty = height - len(items)
        with self.shell.app.batch():
            self._list.update(items=items, selected=str(self.at), height=height)
            self._space.update(value="\n".join([" "] * empty), hidden=empty <= 0)

    def resized(self) -> None:
        if self.is_open:
            self._draw()

    # -- keys and clicks ------------------------------------------------

    def handle(self, ev: Event) -> bool:
        """The palette's own events; True when taken."""
        composer = self.shell.composer
        if self._draft is not None and composer is not None and ev.id == composer.id:
            return ev.kind in ("change", "submit") and self._typed_ahead(ev)
        if self._line is not None and ev.id == self._line.id:
            if ev.kind == "submit":
                self.choose()
            elif ev.kind == "change" and isinstance(ev.value, dict):
                if "draft" in ev.value:
                    self._typed(str(ev.value["draft"] or ""))
            return True
        if self._list is not None and ev.id == self._list.id:
            if ev.kind == "select":
                self.at = int(ev.value or 0)
                self.choose()
            return True
        return False

    def key(self, name: str) -> None:
        """One of the keys bound while it is open."""
        if not self.is_open:
            return
        match name:
            case "enter":
                self.choose()
            case "tab":
                self.complete()
            case _:
                self._move({"up": -1, "down": 1, "pageup": -8, "pagedown": 8}[name])

    def _move(self, by: int) -> None:
        last = len(self.shown) - 1
        self.at = max(0, min(self.at + by, last))
        self._listed()

    def _here(self) -> Entry | None:
        return self.shown[self.at] if self.at < len(self.shown) else None

    def choose(self) -> None:
        """Enter or a click."""
        entry = self._here()
        if self.slash:
            self._send(entry)
        elif entry is not None and entry.action:
            choose = self._choose
            # answered here: closing must not answer "nothing chosen"
            self._waiting = None
            self.close()
            choose(entry)
        elif self._reading:
            self._entered = bool(self.query.strip())

    def complete(self) -> None:
        """tab: a command goes into the input box, ready for what follows it."""
        entry = self._here()
        if entry is not None and entry.kind == COMMAND:
            self._fill(entry)

    def _fill(self, entry: Entry) -> None:
        rest = self.query.partition(" ")[2] if self.query.startswith(SLASH) else ""
        if self.covers:
            self.close(refocus=False)
            self.shell.chrome.to_chat()
        text = f"{entry.name} {rest}"
        self.shell.composing.replace(text)
        if self.slash:
            self._typed(text)
        self.shell.refresh()

    def _send(self, entry: Entry | None) -> None:
        """Enter under the input box: the command as typed when it names one, else the one the
        list is on. One that takes more is filled in first, and sent by the next enter.
        """
        typed, filled, rest = self.query.partition(" ")
        known = {e.name for e in self._entries}
        name = typed if typed in known or entry is None else entry.name
        chosen = next((e for e in self._entries if e.name == name), None)
        if chosen is not None and chosen.action.startswith("fill:") and not filled:
            self._fill(chosen)
            return
        self.shell.spawn(self.shell.submit_command(f"{name} {rest}".rstrip()))

    # -- what choosing does ---------------------------------------------

    def _act(self, entry: Entry) -> None:
        shell = self.shell
        shell.forms.cancel()
        what, _, which = entry.action.partition(":")
        match what:
            case "waiting":
                shell.interactions.open(shell.interactions.find(which))
            case "creature" | "channel":
                shell.chrome.open(entry.action)
            case "job" | "trace":
                shell.chrome.choose(entry.action)
            case "left":
                shell.spawn(shell.gone.read(which))
            case "session" if (before := shell.came_from) is not None:
                shell.leave_for(Next(before.session_id, before.creature))
            case "stop" if which in shell.entries:
                shell.entries[which].agent.interrupt()
            case "add" if which == "channel":
                shell.chrome.go(Place(page=GRAPH, area=NAME))
            case "add":
                edits = shell.chrome.pages.graph.edits
                edits.start(edits.add_creature())
            case "remove":
                shell.chrome.to_chat()
                edits = shell.chrome.pages.graph.edits
                edits.start(edits.choose_removed())
            case "start":
                shell.chrome.to_chat()
                shell.spawn(shell.starting.choose())
            case "fill":
                shell.chrome.to_chat()
                self._fill(entry)
            case "command":
                shell.chrome.to_chat()
                shell.remember(entry.name)
                shell.spawn(shell.command(entry.name))
            case "model":
                shell.spawn(shell.settings.use_model(shell.focused, which))
            case "asks" if which.removesuffix(f"/{BACK}") != which:
                entry = shell.entries.get(which.removesuffix(f"/{BACK}"))
                if entry is not None:
                    shell.spawn(shell.asks.choose(entry, BACK))
            case "asks" if which in shell.entries:
                shell.spawn(shell.asks.open(shell.entries[which]))
            case "draws" if which in shell.entries:
                shell.spawn(shell.draws.open(shell.entries[which]))
            case "offer":
                shell.spawn(shell.models.use(shell.focused, which))
            case "plugin":
                modules = shell.chrome.pages.settings.modules
                shell.spawn(modules.menu(shell.focused, f"plugin:{which}"))
            case "plugins":
                modules = shell.chrome.pages.settings.modules
                shell.spawn(modules.menu_of_group(shell.focused, which))
            case "settings" if shell.mode == "fullscreen":
                shell.chrome.go(Place(page=what, area=DETAIL, item=which))
            case "settings":
                group, _, at = which.partition("/")
                shell.spawn(shell.settings.open(group, at))
            case "page":
                shell.chrome.go(Place(page=which))
            case "web":
                shell.spawn(shell.kt.open_page(which))
            case "guide":
                shell.app.open_url(guide_address())
