"""The ktui shell: one kohakutui app driving every creature of a running engine.

The shell owns the app, the composer and the active-items row, and consumes the
app's events on KT's own asyncio loop, so outputs, input and dialogs never need locks. Every
creature gets a :class:`KtuiOutput` and a :class:`CreatureView`; one creature holds the inline
view at a time (the others buffer, see ``view.py``). Messages typed while the agent works are
queued with a ``pending_id`` (ctrl+enter or ctrl+s interrupts first); ``@name`` sends one message to
another creature; slash commands run through the agent's registry with the engine's trusted
context for ``needs_engine`` commands.
"""

import asyncio
import shutil
from collections.abc import AsyncIterator, Callable, Coroutine
from functools import partial
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from kohakutui import App, Event
from kohakutui.ui import Button, Card, Component, Composer, Node, Stack
from rich.cells import cell_len

from kohakuterrarium.builtins.command_words.turn_error import said_reason
from kohakuterrarium.terminal.ktui.remote.absence import (
    absence_of,
    machine_of,
    place_of,
)
from kohakuterrarium.terminal.ktui.around.gems.gems import Gems
from kohakuterrarium.terminal.ktui.around.kt import Kt
from kohakuterrarium.terminal.ktui.around.looks import Pictures
from kohakuterrarium.terminal.ktui.around.made import Made
from kohakuterrarium.terminal.ktui.around.pearls import Pearls
from kohakuterrarium.terminal.ktui.asks import Asks
from kohakuterrarium.terminal.ktui.shell.attach import ComposerHelper
from kohakuterrarium.terminal.ktui.board import Board
import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.terminal.ktui.frame.areas import is_narrow
from kohakuterrarium.terminal.ktui.frame.chrome import Chrome
from kohakuterrarium.terminal.ktui.channels import follow_names
from kohakuterrarium.terminal.ktui.shell.commands import run_command
from kohakuterrarium.terminal.ktui.shell.dialogs import answer_of
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.settings.edit import ConfigEdit
from kohakuterrarium.terminal.ktui.settings.converter import ConverterOffer
from kohakuterrarium.terminal.ktui.settings.everywhere import Everywhere
from kohakuterrarium.terminal.ktui.settings.forms import Forms
from kohakuterrarium.terminal.ktui.frame.left import LeftRunning
from kohakuterrarium.terminal.ktui.frame.look import paint
from kohakuterrarium.terminal.ktui.format import QUOTE_WAITS, one_line
from kohakuterrarium.terminal.ktui.guests import Guests, guest_of, unheard_words
from kohakuterrarium.terminal.ktui.asked.interactions import Interactions
from kohakuterrarium.terminal.ktui.settings.kept import Kept
from kohakuterrarium.terminal.ktui.keys.driver import Keys
from kohakuterrarium.terminal.ktui.keys.stack import CHAT
from kohakuterrarium.terminal.ktui.models.book import ModelBook
from kohakuterrarium.terminal.ktui.models.items import model_id
from kohakuterrarium.terminal.ktui.models.pictures import Draws
from kohakuterrarium.terminal.ktui.output import KtuiOutput
from kohakuterrarium.terminal.ktui.palette.palette import Palette
from kohakuterrarium.terminal.ktui.shell.node_row import NodeRow
from kohakuterrarium.terminal.ktui.shell.prompt_history import PromptHistory
from kohakuterrarium.terminal.ktui.pages.teaching import Teaching
from kohakuterrarium.terminal.ktui.updates import notice as update_notice
from kohakuterrarium.terminal.ktui.updates import watch_own, watch_packages
from kohakuterrarium.terminal.ktui.room.lines import called
from kohakuterrarium.terminal.ktui.start.sessions import Sessions
from kohakuterrarium.terminal.ktui.setup.setup import Setup
from kohakuterrarium.terminal.ktui.splits import Splits
from kohakuterrarium.terminal.ktui.standing import Standing
from kohakuterrarium.terminal.ktui.start.starting import Starting
from kohakuterrarium.terminal.ktui.settings.sign_in import SignIn
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import MediaPlace
from kohakuterrarium.terminal.ktui.settings.settings import Settings
from kohakuterrarium.terminal.ktui.shell.input import ShellInput
from kohakuterrarium.terminal.ktui.asked.elsewhere import CameFrom, Elsewhere, Next
from kohakuterrarium.terminal.ktui.shell.attention import Attention
from kohakuterrarium.terminal.ktui.history.gone import Gone
from kohakuterrarium.terminal.ktui.messages import MessageActions
from kohakuterrarium.terminal.ktui.history.turns import Part
from kohakuterrarium.terminal.ktui.ui.block import UiContext, UiHost
from kohakuterrarium.terminal.ktui.ui.tool_widgets import ToolWidgets
from kohakuterrarium.terminal.ktui.view.view import CreatureView
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.terminal.ktui.words_of_the_engine import tell
from kohakuterrarium.core.token_ledger import context_figures
from kohakuterrarium.packages.installed.newer import updates_for
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.page_links import page_address
from kohakuterrarium.utils.wording.answered import answered_line

logger = get_logger(__name__)

# what the box of the input draws besides its title and the model
_BORDER = 9
# a paste longer than this many lines shows as one "[Pasted text …]" token in the input
FOLD_PASTE_LINES = 12


@dataclass
class Entry:
    """One attached creature."""

    creature: Any
    view: CreatureView
    output: KtuiOutput
    previous_output: Any

    @property
    def agent(self) -> Any:
        return self.creature.agent


def _modes() -> list[dict]:
    """What a first character makes of the input."""
    return [{"prefix": "!", "label": say("shell command")}]


# An answer is there before the next event, and with whoever asked after so many steps of
# the loop at most.
ANSWER_STEPS = 5


class KtuiShell(ShellInput):
    """Runs until ``/exit``, a second ctrl+c with nothing to stop, or the app stopping."""

    def __init__(
        self,
        engine: Any,
        focus_id: str,
        config: KtuiConfig,
        app: App | None = None,
        full_screen: bool = False,
    ):
        self.engine = engine
        self.config = config
        config.on_unsaved = self._tell_unsaved
        full_screen = full_screen or config.renderer == "fullscreen"
        mode = "fullscreen" if full_screen else "inline"
        self.app = app or App(
            mode=mode, interrupt="event", links=config.links, report_keys=True
        )
        self.mode = mode
        self.entries: dict[str, Entry] = {}
        self.focus_id = focus_id
        self.interactions = Interactions(self)
        # the creatures whose machine was away at the last refresh
        self._away: set[str] = set()
        self.ui_host = UiHost()
        self.tool_widgets = ToolWidgets(self.app)
        # what commands of the session left running
        self.left_running = LeftRunning(self)
        self.board = Board(self)
        self.chrome = Chrome(self)
        self.kept = Kept(self)
        self.asks = Asks(self)
        self.draws = Draws(self)
        self.gone = Gone(self)
        self.converter = ConverterOffer(self)
        self.node_row = NodeRow(self)
        self.settings = Settings(self)
        self.messages = MessageActions(self)
        self.composing = ComposerHelper(self)
        self.sessions = Sessions(self)
        self.starting = Starting(self)
        self.forms = Forms(self)
        self.config_edit = ConfigEdit(self)
        self.sign_in = SignIn(self)
        self.kt = Kt(self)
        self.guests = Guests(self)
        self.splits = Splits(self)
        self.gems = Gems(self)
        self.pearls = Pearls(self)
        self.pictures = Pictures(self)
        self.made = Made(self)
        self.standing = Standing(self)
        # the session /resume chose: the launcher resumes it after this one ends
        self.next_session: str | None = None
        # this session, when it goes on in the KT server after this
        self.next_in_server: tuple[str, str] | None = None
        # a session of the KT server to show after this one: address, id, creature
        self.next_there: tuple[str, str, str] | None = None
        # said once the screen is there
        self.opening_note = ""
        # the session of the same server to attach to after this one
        self.next_attach: Next | None = None
        # the session of that server shown before this one
        self.came_from: CameFrom | None = None
        # what waits in the other sessions of that server
        self.elsewhere = Elsewhere(self)
        # the creature or team setup or /new chose: the launcher starts it after this session
        self.next_creature: str | None = None
        # where that creature works; empty: where ktui was started
        self.next_folder = ""
        # what setup types into the input box at the start, or leaves for that creature
        self.draft = ""
        # another session of this run stands above in the scrollback
        self.follows_another = False
        self.setup = Setup(self)
        self.attention = Attention(self)
        # what was typed in earlier runs, by the creature ktui starts on
        self.history: PromptHistory | None = None
        self.composer: Node | None = None
        self.active: Node | None = None
        self._under_input: Node | None = None
        self._shown: tuple = ()
        self._active: list[str] = []
        self._tasks: set[asyncio.Task] = set()
        # turns started from here run to completion or interrupt, never get cancelled by us
        self._turns: set[asyncio.Task] = set()
        self._sending: dict[str, int] = {}
        # the last messages as they were typed, and what they answer, by their id in the queue
        self._typed: dict[str, tuple[str, dict | None]] = {}
        self._picker_open = False
        # the dialogs open now
        self._dialogs: list[asyncio.Task] = []
        self.keys = Keys(self)
        self.palette = Palette(self)
        self.teaching = Teaching(self)
        self.models = ModelBook(self, self._models_read)
        # columns and rows, as the app last reported them
        self.size: tuple[int, int] = tuple(shutil.get_terminal_size((100, 30)))
        # on screen: a conversation can be drawn
        self.mounted = asyncio.Event()
        self._done = asyncio.Event()
        # what became of a session in a server that was stopped from here
        self.stopped = ""

    def _tell_unsaved(self, error: Exception) -> None:
        why = reason_of(error)
        self.app.notify(say("The settings could not be saved: {why}", why=why), "error")

    def _models_read(self) -> None:
        self.chrome.pages.settings.models_changed()
        self.palette.reread()

    # -- creatures ------------------------------------------------------

    def attach(self, creature: Any) -> Entry:
        """Makes ktui the creature's default output (the previous one is restored on exit)."""
        cid = creature.creature_id
        view = CreatureView(
            self.app,
            cid,
            creature.name,
            self.refresh,
            **self.config.calls,
            ui=self._ui_context(creature),
            focused=cid == self.focus_id,
            row=self.chrome.live,
            columns=self.chat_columns,
        )
        view.headed = self.follows_another and view.focused
        view.usage.model = model_id(creature.agent)
        if not getattr(self.engine, "keeps_running", False):
            # what the agent told of itself when it started, before ktui was its output
            view.usage.take_sizes(context_figures(creature.agent))
        store = getattr(creature.agent, "session_store", None)
        view.saved = store is not None
        if getattr(self.engine, "keeps_running", False):
            view.media = creature.media_place()
        else:
            path, at = getattr(store, "path", None), partial(place_of, creature.agent)
            view.media = MediaPlace(session_path=path, works_at=at)
        router = creature.agent.output_router
        output = KtuiOutput(self, view, creature.agent)
        entry = Entry(creature, view, output, router.default_output)
        router.default_output = entry.output
        self.entries[cid] = entry
        return entry

    def chat_columns(self) -> int:
        """How wide the conversation is drawn."""
        full = self.mode == "fullscreen"
        return self.chrome.columns(CHAT) if full else self.size[0]

    def _ui_context(self, creature: Any) -> UiContext:
        cid, agent = creature.creature_id, creature.agent

        def turn() -> tuple[int, int] | None:
            index, branch = getattr(agent, "_turn_index", None), getattr(
                agent, "_branch_id", None
            )
            return (
                (index, branch)
                if isinstance(index, int) and isinstance(branch, int)
                else None
            )

        return UiContext(
            host=self.ui_host,
            send=lambda text: self.send(self.entries[cid], text),
            inline=lambda: self.mode == "inline",
            turn=turn,
            states=getattr(agent.output_router, "inline_ui", None),
            copy=self.app.copy,
            open=self.app.open_url,
            web=self._web_page,
            leave=self.keys.to_input,
        )

    def _web_page(self) -> str | None:
        """This session in the browser, when it runs in a KT server."""
        if not getattr(self.engine, "keeps_running", False):
            return None
        session = self.engine.session
        return session.base_url + page_address(f"session/{named(session.session_id)}")

    def sync_creatures(self) -> None:
        """Follows the focus creature's graph: creatures that joined it are attached, creatures
        no longer in the engine are let go (the focus moves on when it was one of them).
        """
        try:
            alive = {c.creature_id: c for c in self.engine.list_creatures()}
        except Exception:
            return
        focus = alive.get(self.focus_id)
        for cid, entry in self.entries.items():
            if cid in alive:
                entry.view.name = alive[cid].name
                self.messages.begin_as_recorded(entry)
        if focus is not None:
            follow_names(self.chrome.channels, self.engine.get_graph(focus.graph_id))
        for cid, creature in alive.items():
            joined = focus is not None and creature.graph_id == focus.graph_id
            if joined and cid not in self.entries:
                self.attach(creature)
                self.app.notify(
                    say("{name} joined · @{name} or alt+↓", name=creature.name), "info"
                )
        if self.focus_id in self.entries and self.focus_id not in alive:
            # the focus is leaving: back to its chat first (a shown channel or page gives
            # way) while it is still there to show
            self.chrome.to_chat()
            self.chrome.leave_channel()
        gone = [c for c in self.entries if c not in alive]
        left = []
        for cid in gone:
            entry = self.entries.pop(cid)
            left.append(entry.view)
            self.gone.left(entry.view, entry.agent.config.name)
            # its rows leave the shared live region with it
            entry.view.set_focused(False)
            entry.view.doc.remove()
            if cid not in self.splits.moved:
                self.app.notify(say("{name} left", name=entry.creature.name), "info")
        if self.focus_id not in self.entries and self.entries:
            # the next creature's chat
            self.focus_id = next(iter(self.entries))
            view = self.focused.view
            view.focused = False
            view.set_focused(True, f"── {view.name} ──")
        for view in left:
            self.interactions.left(view)
        self.splits.tell(gone)
        self.refresh()

    async def _tick(self) -> None:
        """Once a second: what stands over the creatures and the times on screen; in full
        screen the chrome's clocks and log tail too."""
        while True:
            self.standing.look()
            await asyncio.sleep(1.0)
            self.teaching.second_passed()
            for entry in self.entries.values():
                entry.view.time_passes()
            if self.mode == "fullscreen":
                self.refresh()

    async def _watch_engine(self) -> None:
        """Re-syncs the creatures on every structural change of the engine."""
        subscribe = getattr(self.engine, "subscribe", None)
        if not callable(subscribe):
            return
        self.splits.follow()
        kinds = {"creature_added", "creature_stopped", "topology_changed"}
        async for ev in subscribe():
            if str(getattr(ev.kind, "value", ev.kind)) in kinds:
                self.sync_creatures()

    def detach_all(self) -> None:
        for entry in self.entries.values():
            router = entry.agent.output_router
            if router.default_output is entry.output:
                router.default_output = entry.previous_output

    @property
    def focused(self) -> Entry:
        return self.entries[self.focus_id]

    @property
    def multi(self) -> bool:
        return len(self.entries) > 1

    def focus(self, cid: str) -> None:
        """Shows creature ``cid`` (``""``: the focused one, also back from a channel) on the
        Chat page."""
        cid = cid or self.focus_id
        if cid not in self.entries:
            return
        self.chrome.to_chat()
        if self.chrome.leave_channel() and cid == self.focus_id:
            view = self.focused.view
            view.set_focused(True, f"── {view.name} ──")
            self.refresh()
            return
        if cid == self.focus_id:
            return
        self.focused.view.set_focused(False)
        self.focus_id = cid
        self.splits.follow()
        view = self.focused.view
        view.set_focused(True, f"── {view.name} ──")
        self.refresh()

    def turn_finished(self, view: CreatureView, wrote: bool = True) -> None:
        entry = self.entries.get(view.creature_id)
        outside = entry is not None and guest_of(entry.creature) is not None
        if outside and not wrote:
            # Something reached it. What it does with that is not known here.
            return
        self.attention.turn_done(view.name)
        if entry is not None:
            self.setup.turn_finished(entry.agent)
        channel = self.chrome.channel
        if channel is not None and channel.on_screen:
            if view.creature_id in data.members(self, channel.name):
                # the row above the input says who works there
                return
        if not view.focused:
            where = "alt+↑↓" if self.mode == "fullscreen" else "↓"
            told = "{name} finished · {where} to switch to it"
            if outside:
                told = "{name} writes to you · {where} to switch to it"
            self.app.notify(say(told, name=view.name, where=where), "info")
        elif self.chrome.page != CHAT:
            self.app.notify(say("{name} finished", name=view.name), "info")

    # -- lifecycle ------------------------------------------------------

    def leave_for(self, there: Next) -> None:
        """Go on in another session of the server; this one goes on there."""
        creature = self.focused.view.name
        called = self.elsewhere.called or creature
        here = CameFrom(self.engine.session.session_id, called, creature)
        self.next_attach = there._replace(came_from=here)
        self.exit()

    async def run(
        self, resume_events: list[dict] | None = None, saved: Part | None = None
    ) -> None:
        """Takes the terminal, replays ``resume_events`` or draws the ``saved`` turns into
        the focus view, serves events."""
        self.app.start()
        tell(self.app)
        paint(self.app, self.config.theme)
        try:
            # nothing may print over the UI from here on: it goes to the Logs tab
            self.chrome.capture()
            # the first thing seen is the whole screen, not its parts one by one
            with self.app.batch():
                self._mount()
            self.mounted.set()
            if self.opening_note:
                self.app.notify(self.opening_note, "error", ttl=10)
            if resume_events:
                await self.focused.output.on_resume(resume_events)
            if saved is not None:
                self.focused.output.on_saved(saved)
            if not getattr(self.engine, "keeps_running", False):
                for entry in self.entries.values():
                    entry.output.show_open()
                    self.tell_config_notes(entry)
            self.spawn(update_notice(self.app))
            self.spawn(self.gone.recall())
            self.spawn(watch_packages(self.app))
            self.spawn(watch_own(self.app))
            self.spawn(self.setup.first_run())
            self.spawn(self.teaching.load())
            consumer = asyncio.create_task(self._consume())
            watcher = asyncio.create_task(self._watch_engine())
            ticker = asyncio.create_task(self._tick())
            follower = asyncio.create_task(Everywhere(self).follow())
            await self._done.wait()
            consumer.cancel()
            watcher.cancel()
            ticker.cancel()
            follower.cancel()
        finally:
            # a session in a server keeps running when ktui leaves it
            if not getattr(self.engine, "keeps_running", False):
                for entry in self.entries.values():
                    if self.is_busy(entry):
                        entry.agent.interrupt()
            for task in list(self._tasks - self._turns):
                task.cancel()
            self.interactions.close()
            self.tool_widgets.close_all()
            self.detach_all()
            self.attention.close()
            if self.mode == "fullscreen":
                # stopping writes what the shown document holds: an empty one, so nothing
                self.app.show_document(self.app.transcript)
            self.app.stop()
            # last: until the terminal is given back, stray output still goes to the Logs tab
            self.chrome.close()

    def tell_config_notes(self, entry: Entry) -> None:
        """What its config says in vain, below what its transcript shows."""
        notes = list(getattr(entry.creature, "config_notes", ()))
        for note in notes:
            entry.view.render("notice", f"! {said_reason(note)}", "attention", None)
        for name, new in updates_for(notes).items():
            there = say(new.sentence, version=new.version, command=new.command)
            entry.view.render("notice", f"! {name}: {there}", "attention", None)

    def exit(self) -> None:
        self._done.set()

    def set_mode(self, mode: str) -> None:
        """Full screen or inline; going inline writes the recent part of the conversation."""
        with self.app.batch():
            if mode == "inline" and self.mode == "fullscreen":
                self.chrome.to_chat()
                (self.chrome.channel or self.focused.view).catch_up()
            self.app.set_mode(mode)

    def _mount(self) -> None:
        app = self.app
        self.history = PromptHistory(self.focused.creature.name)
        self.node_row.build()
        self.composer = app.bottom.add(
            Composer(
                placeholder=self.placeholder(),
                boxed=True,
                rich_submit=True,
                triggers=["@"],
                fold_paste=FOLD_PASTE_LINES,
                report_draft=True,
                report_enter=True,
                history=self.history.load(),
                modes=_modes(),
            )
        )
        self._under_input = app.bottom.add(Stack())
        self.keys.build()
        self.chrome.build()
        self.refresh()
        self.composer.focus()

    def spawn(self, coro: Coroutine) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    async def _allow_more(self, agent: Any) -> None:
        """Have ``agent`` go on beyond its limit, or say why it does not."""
        try:
            if not await agent.allow_more():
                nothing = "The money limit is not reached, so nothing was changed."
                self.app.notify(say(nothing), "info")
        except Exception as exc:
            logger.warning("more not allowed", error=str(exc))
            self.app.notify(one_line(reason_of(exc), 300), "error")

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            exc = task.exception()
            logger.warning("ktui task failed", error=str(exc), exc_info=exc)
            self.focused.view.aside("error", f"{type(exc).__name__}: {exc}")

    async def _consume(self) -> None:
        async for ev in self.app.aevents():
            await self._answers_heard()
            try:
                await self._handle(ev)
            except Exception as exc:
                logger.warning(
                    "ktui event failed", kind=ev.kind, error=str(exc), exc_info=True
                )
        self.exit()

    async def _answers_heard(self) -> None:
        """Lets whoever asked go on with an answer that came before the event handled next:
        a dialog the user has closed is open for no key after it."""
        count = len(self._dialogs)
        for _ in range(ANSWER_STEPS):
            if len(self._dialogs) < count or not count:
                return
            await asyncio.sleep(0)

    async def _handle(self, ev: Event) -> None:
        # what one key changes lands in one frame
        with self.app.batch():
            self.keys.pressed(ev)
            taken = (
                self.palette.handle(ev)
                or self.forms.handle(ev)
                or self.ui_host.handle(ev)
                or self.chrome.handle(ev)
            )
            if not taken:
                self._handle_own(ev)
        if not taken and ev.kind == "submit" and self.composer is not None:
            if ev.id == self.composer.id:
                await self._submit(ev.value)

    def _handle_own(self, ev: Event) -> None:
        match ev.kind:
            case "change" if self.composer is not None and ev.id == self.composer.id:
                self.composing.handle_change(ev.value)
            case "select" if self.active is not None and ev.id == self.active.id:
                self.spawn(self.board.open(section=str(ev.value or "") or None))
            case "action":
                name = str(ev.data.get("name", ""))
                if not self.messages.handle(name, ev.data.get("focus")):
                    self.act(name, ev.data.get("focus"))
            case "interrupt":
                self.keys.ctrl_c(int(ev.data.get("count", 1) or 1))
            case "ready" | "resize":
                self.size = (int(ev.data["cols"]), int(ev.data["rows"]))
                self.palette.resized()
                self.chrome.resized()
                self.interactions.redraw()
                self.refresh()
            case "terminal":
                paint(self.app, self.config.theme)
                self.refresh()
            case "mode_changed":
                self.mode = ev.data.get("mode", self.mode)
                if self.mode == "inline":
                    # pages are full screen only: inline is always the conversation
                    self.chrome.to_chat()
                if self.chrome.channel is not None:
                    self.chrome.channel.doc.set_printing(self.mode == "inline")
                for entry in self.entries.values():
                    entry.view.mode_changed(self.mode == "inline")
                self.interactions.redraw()
                # the chrome is kept up to date only while drawn
                self.refresh()
            case "keys":
                self.ui_host.keys_at(ev.data.get("key"))
                self.refresh()
            case "focus":
                self.attention.focus(bool(ev.data.get("gained", True)))
                self.chrome.rooms.again()
            case "error":
                logger.debug("ktui engine error", error=ev.data.get("message"))

    def act(self, name: str, focus: Any = None) -> None:
        """What a bound key does (the actions of the key table), and esc. ``focus``: the id of
        the control that had the keys."""
        self.teaching.pressed(name)
        if name == "end_lesson":
            return
        if name.startswith("pick_"):
            self.palette.key(name.removeprefix("pick_"))
            return
        page, _, key = name.partition("_")
        if page in self.chrome.pages.all:
            self.chrome.pages.key(page, key)
            return
        if name not in ("escape", "palette", "leave"):
            self.palette.close()
        match name:
            case "palette":
                self.palette.toggle(focus)
            case "escape":
                self.keys.escape()
            case "leave" if self.keys.state().empty:
                self.exit()
            case "jobs":
                running = any(e.view.jobs for e in self.entries.values())
                self.spawn(self.board.open("jobs" if running else None))
            case "answer":
                # an open choice, such as one of setup, is what waits
                if self.interactions.current or not self.dialogs:
                    self.interactions.open_current(focus)
            case "next_approval":
                self.interactions.next()
            case "restart_node":
                self.node_row.start_again()
            case "outage_now":
                self.focused.agent.outage.try_now()
            case "outage_stop":
                self.focused.agent.outage.stop_trying()
            case "allow_more":
                view = self.focused.view
                if view.more is True:
                    self.spawn(self._allow_more(self.focused.agent))
                elif view.more:
                    self.spawn(self.command(f"/btw --more {view.more}"))
            case "get_converter":
                self.spawn(self.converter.for_shown())
            case "unqueue":
                self._unqueue()
            case "send_queued":
                self._send_queued()
            case "paste_image":
                self.composing.paste_image()
            case "help":
                self.spawn(self.show_help())
            case "toggle_mode":
                self.set_mode("inline" if self.mode == "fullscreen" else "fullscreen")
            case _ if name.startswith("channel:") and self.chrome.channel is not None:
                self.chrome.channel.act(name.removeprefix("channel:"), focus)
            case "toggle_rail" | "toggle_side" | "next_chat" | "prev_chat":
                self.chrome.action(name)
            case _ if name.startswith("page_"):
                self.chrome.action(name)

    # -- commands -------------------------------------------------------

    def placeholder(self) -> str:
        channel = self.chrome.channel
        if channel is not None:
            return say("say something on #{name}", name=channel.name)
        name = self.focused.view.name
        if (away := absence_of(self.focused.creature)) is not None:
            return away.input_hint(name)
        return say("message {name}", name=name)

    async def command(self, text: str) -> None:
        """Runs a slash command for the focused creature and shows its result."""
        await run_command(self, text)

    async def panel(
        self, spec: Component, on_open: Callable[[Node], Any] | None = None
    ) -> Any:
        """A list or picker drawn where the input box is (both modes); one at a time.
        ``on_open`` gets the dialog's node, for dialogs that keep changing (a live trace).
        """
        if self._picker_open:
            return None
        spec.dock = "input"
        self._picker_open = True
        try:
            return await self.dialog(spec, on_open)
        finally:
            self._picker_open = False

    @asynccontextmanager
    async def keys_held(self, title: str) -> AsyncIterator[None]:
        """Keeps what is typed between two panels of one way out of the message below."""
        held = self.app.overlays.add(Card(title=title, dock="input"))
        try:
            yield
        finally:
            held.remove()

    async def dialog(
        self,
        spec: Component,
        on_open: Callable[[Node], Any] | None = None,
        unseen: float = 0.0,
        following: Callable[[Any], Component | None] = lambda _: None,
    ) -> Any:
        """Opens a dialog and waits for its answer; the key line knows what is open. It
        takes no key before it was on screen for ``unseen`` seconds. A dialog that
        ``following`` returns for the answer takes its place at once: no key goes past it.
        """
        self.palette.close(refocus=False)
        opened = answer_of(self.app, spec, on_open, unseen, following)
        task = asyncio.create_task(opened)
        self._dialogs.append(task)
        self.refresh()
        try:
            return await task
        except asyncio.CancelledError:
            if task in self._dialogs:
                raise
            return None
        finally:
            if task in self._dialogs:
                self._dialogs.remove(task)
            self.refresh()

    @property
    def dialogs(self) -> int:
        """How many are open."""
        return len(self._dialogs)

    def close_dialog(self) -> None:
        """Closes the topmost dialog as esc would."""
        if self._dialogs:
            self._dialogs.pop().cancel()

    async def close_dialogs(self) -> None:
        """Closes what is open as esc would; one that opens another in answer is closed too."""
        for _ in range(8):
            if not self._dialogs:
                return
            closing, self._dialogs = self._dialogs, []
            for task in closing:
                task.cancel()
            await asyncio.wait(closing)
            # the callers go on from here
            await asyncio.sleep(0)

    # -- the input's border and the active row --------------------------

    def _border(self) -> tuple[str, str]:
        """Whose conversation the input is in, and what answers there."""
        view, channel = self.focused.view, self.chrome.channel
        name = f"#{channel.name}" if channel is not None else view.name
        if self.mode == "fullscreen" and is_narrow(self.size[0]):
            # the tabs above the input name it
            name = ""
        if channel is None and (quote := self.messages.answered):
            line = one_line(answered_line(quote), QUOTE_WAITS)
            name = f"{name} {line}".strip()
        if channel is None and (machine := machine_of(self.focused.creature)):
            name = f"{name} · {machine}" if name else machine
        if channel is not None:
            if channel.answering is not None:
                name = f"{name} ↳ {called(channel.answering)}".strip()
            return name, say("you send as human")
        if guest_of(self.focused.creature) is not None:
            return name, say("outside KT")
        pct = view.usage.context_pct()
        fill = say("ctx {pct}%", pct=pct) if pct is not None else ""
        room = self.chat_columns() - _BORDER - cell_len(name)
        return name, self.models.called_in(room, view.usage.model, fill)

    def _framed(self) -> bool:
        """Whether the input has its frame, which also says what is being answered."""
        channel = self.chrome.channel
        answers = self.messages.answered if channel is None else channel.answering
        return self.chrome.around.frame or bool(answers)

    def reworded(self) -> None:
        """The language of the user changed: what stands on the screen all the time is said
        anew. The conversation stays as it was said."""
        tell(self.app)
        with self.app.batch():
            self.composer.update(modes=_modes())
            if self.active is not None:
                self.active.remove()
                self.active, self._active = None, []
            self.chrome.relabel()
            self.refresh()

    def refresh(self) -> None:
        """Redraws the input's border, the active-items row and the full-screen chrome when
        changed."""
        if self.composer is None or not self.entries:
            return
        self.composing.follow_conversation()
        away = {
            cid
            for cid, entry in self.entries.items()
            if absence_of(entry.creature) is not None
        }
        if away != self._away:
            self._away = away
            self.interactions.redraw()
            for entry in self.entries.values():
                entry.output.follow_machine()
        for entry in self.entries.values():
            entry.view.stand(unheard_words(entry.creature))
        self.chrome.refresh()
        self.node_row.refresh()
        self.keys.refresh()
        self.teaching.look()
        self.attention.update()
        shown = (*self._border(), self.placeholder(), self._framed())
        if shown != self._shown:
            self._shown = shown
            title, right, hint, framed = shown
            self.composer.update(
                title=title or None,
                title_right=right or None,
                placeholder=hint,
                boxed=framed,
            )
        # full screen has the rail and the Work page for these
        segments = self.board.segments() if self.mode == "inline" else []
        active = [seg["label"] for seg in segments]
        if active == self._active:
            return
        self._active = active
        hint = say("  ←→ choose · enter opens · ↑ back to the input")
        if segments and self.active is None:
            self.active = self._under_input.add(
                Button(segments=segments, focused_hint=hint)
            )
            hidden = self.chrome.page != "chat" or self.palette.is_open
            self.active.update(hidden=hidden)
        elif segments and self.active is not None:
            self.active.update(segments=segments)
        elif self.active is not None:
            self.active.remove()
            self.active = None
