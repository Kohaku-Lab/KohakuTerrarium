"""The shell's keys at work: binds the table, draws the last line, runs esc and ctrl+c."""

import asyncio
import time
from typing import TYPE_CHECKING

from kohakutui import Event
from kohakutui.ui import Footer, Node, Picker, Text

from kohakuterrarium.terminal.ktui.frame.data import works_in
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.keys.arming import SECONDS, Arm, ctrl_c, escape
from kohakuterrarium.terminal.ktui.keys.line import key_line
from kohakuterrarium.terminal.ktui.keys.stack import BASE, CHAT
from kohakuterrarium.terminal.ktui.keys.state import KeyState
from kohakuterrarium.terminal.ktui.keys.table import (
    PICKING,
    bindings,
    grouped,
    page_bindings,
)
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# events that come from a key or a click other than esc and ctrl+c
PRESSES = ("submit", "change", "select", "close", "action", "keys")


class Keys:
    """``KtuiShell.keys``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.arm = Arm()
        self.line: Node | None = None
        # what a second press would do, in place of the line
        self.warning: Node | None = None
        self._shown: tuple[str, str, str] | None = None
        # chords bound for what is open now
        self._passing: dict[str, str] = {}

    def build(self) -> None:
        app = self.shell.app
        for chord, action in bindings().items():
            app.bind(chord, action)
        self.line = app.bottom.add(Footer(background=FRAME))
        self.warning = app.bottom.add(Text("", tone="attention", bold=True))
        self.warning.update(hidden=True)

    # -- the last line --------------------------------------------------

    def state(self) -> KeyState:
        shell = self.shell
        chrome, entry = shell.chrome, shell.focused
        on_channel = chrome.channel is not None
        working = not on_channel and shell.is_busy(entry)
        team_works = on_channel and works_in(shell, chrome.channel.name)
        command = None if on_channel else shell.last_command(entry)
        return KeyState(
            fullscreen=shell.mode == "fullscreen",
            page=chrome.page,
            dialog=shell.dialogs > 0,
            form=shell.forms.is_open,
            writing=chrome.pages.writing,
            block=shell.ui_host.inside,
            picking=shell.palette.is_open,
            covered=shell.palette.covers,
            completing=shell.composing.completing,
            opened=chrome.place() != BASE,
            draft=shell.composing.has_draft,
            editing=shell.messages.editing is not None,
            answering=on_channel and chrome.channel.answering is not None,
            working=entry.view.name if working else "",
            team=chrome.channel.name if on_channel and team_works else "",
            command=command.title if command else "",
            outage=not on_channel and bool(entry.view.outage),
            more=not on_channel and entry.view.may_allow_more,
            node=shell.node_row.stands,
            converter=not on_channel and shell.converter.is_wanted(entry),
            chats=len(chrome.conversations()),
            waiting=shell.interactions.count,
            stopped=shell.elsewhere.here,
            elsewhere=shell.elsewhere.count,
            queued=entry.view.cancellable,
            active=len(shell.board.segments()) if shell.mode == "inline" else 0,
            can=chrome.pages.can(),
        )

    def refresh(self) -> None:
        if self.line is None or not self.shell.app.running:
            return
        state = self.state()
        self._bind_passing(state)
        warning = self.arm.text(time.monotonic())
        shown = (*key_line(state, self.width()), warning)
        if shown == self._shown:
            return
        left, right, _ = self._shown = shown
        with self.shell.app.batch():
            self.line.update(left=left, right=right, hidden=bool(warning))
            self.warning.update(value=warning, hidden=not warning)

    def _bind_passing(self, state: KeyState) -> None:
        """The palette's keys while it is open, a page's own while it has the keys. On a page,
        a form or the palette also esc, so it goes back whichever control has the keys
        (KohakuTUI would first only take them away from the control)."""
        wanted = dict(PICKING) if state.picking and not state.dialog else {}
        taken = state.paging or state.form or state.picking or state.writing
        if not state.dialog and taken:
            wanted["esc"] = "escape"
        if state.paging:
            wanted.update(page_bindings(state.page))
        # with a draft the input box sends that one itself
        if state.empty and state.queued and state.working:
            wanted["ctrl+s"] = "send_queued"
        app = self.shell.app
        bound = self._passing
        for chord in [c for c, action in bound.items() if wanted.get(c) != action]:
            app.unbind(chord)
        for chord in [c for c, action in wanted.items() if bound.get(c) != action]:
            app.bind(chord, wanted[chord])
        self._passing = wanted

    def width(self) -> int:
        """The cells of the last line: the column of the chat or of a page's detail."""
        shell = self.shell
        columns = shell.size[0]
        chrome = shell.chrome
        if shell.mode == "fullscreen" and chrome.page != CHAT:
            return columns - chrome.pages.beside(columns)
        return shell.chat_columns()

    async def help(self) -> None:
        """The whole table in a list; choosing a key bound to one thing does that thing."""
        shell = self.shell
        groups = grouped(shell.mode == "fullscreen")
        items = [
            {
                "label": say(k.show),
                "detail": say(k.does),
                "words": say(k.does),
                "value": k.does,
                "group": say(group),
            }
            for group, keys in groups
            for k in keys
        ]
        # two rows stay free for the text of the chosen key, which may need them
        rows = max(6, shell.size[1] // 2 - 4)
        chosen = await shell.panel(
            Picker(items=items, title=say("Keys"), max_visible=rows)
        )
        for key in (k for _, keys in groups for k in keys):
            if key.does == chosen and len(key.binds) == 1:
                shell.act(key.binds[0][1])

    def to_input(self) -> None:
        """Gives the keys to the input box, or to what has them first on a page."""
        shell = self.shell
        if shell.chrome.page != CHAT:
            shell.chrome.pages.restore()
        elif shell.composer is not None:
            shell.composer.focus()

    # -- esc and ctrl+c -------------------------------------------------

    def pressed(self, ev: Event) -> None:
        """Every event passes here first: another key ends the wait for a second press."""
        if ev.kind in PRESSES and ev.kind != "keys":
            self.shell.interactions.pressed()
        if ev.kind not in PRESSES or ev.data.get("name") == "escape":
            return
        if self.arm.clear():
            self.refresh()

    def _act(self, action: str) -> None:
        shell = self.shell
        match action:
            case "close":
                shell.palette.dismiss()
            case "unanswered":
                shell.close_dialog()
            case "out":
                self.to_input()
            case "back":
                shell.chrome.back()
            case "cancel_edit":
                shell.messages.cancel_edit()
            case "drop_answer":
                shell.chrome.channel.drop_answer()
            case "clear":
                shell.composing.clear()
            case "stop" if (channel := shell.chrome.channel) is not None:
                shell.spawn(shell.chrome.rooms.stop(channel.name))
            case "stop":
                if command := shell.last_command(shell.focused):
                    command.stop()
                else:
                    shell.focused.agent.interrupt()
            case "leave":
                shell.exit()
            case "rest" if shell.mode == "inline":
                # the live <ui> blocks go to scrollback (D26)
                shell.focused.view.freeze_blocks()
        shell.refresh()

    def escape(self) -> None:
        self._do(escape(self.state(), self.arm, time.monotonic()))

    def ctrl_c(self, count: int) -> None:
        self._do(ctrl_c(self.state(), self.arm, time.monotonic(), count))

    def _do(self, action: str) -> None:
        if action == "arm":
            self.refresh()
            asyncio.get_running_loop().call_later(SECONDS, self.refresh)
            return
        self._act(action)
