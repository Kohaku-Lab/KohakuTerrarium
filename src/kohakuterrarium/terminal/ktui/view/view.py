"""One creature's view: its own kohakutui document (a transcript of its own) and its live rows.

Rendering goes through :meth:`CreatureView.render` and always draws into the creature's
document, focused or not, so open tool cells and live ``<ui>`` blocks keep updating while another
creature is shown. Only the shown document is drawn (and, inline, reaches scrollback); switching
shows the other document, whose lines not yet in scrollback are written then. The live region
(spinner, progress, queued messages) is shared: only the focused creature puts rows there.
State that is not drawing (usage, jobs, traces, processing) is updated directly by the output
module.

Consecutive tool calls are batched like the web's tool batch (see ``runs.py``); a sub-agent's own
calls are batched inside its cell the same way.
"""

import time
from collections import deque
from collections.abc import Callable
from typing import Any

from kohakutui import App
from kohakutui.ui import (
    Cell,
    Component,
    Node,
    Stack,
    Text,
)
from rich.cells import cell_len

from kohakuterrarium.builtins.kt_ui.spec import SpecError, validate_spec
from kohakuterrarium.builtins.command_words.outage import outage_line
from kohakuterrarium.builtins.command_words.silence import (
    silence_line,
    silence_of,
    silence_said,
    silent_for,
)
from kohakuterrarium.terminal.ktui.asked.card import shown_message
from kohakuterrarium.builtins.command_words.turn_error import said_service_error
from kohakuterrarium.terminal.ktui.view.older import Above, PlaceAbove
from kohakuterrarium.terminal.ktui.view.calls.call_ends import (
    exit_line,
    last_line,
    plain_end,
)
from kohakuterrarium.terminal.ktui.view.drawn import Drawn, Recorded
from kohakuterrarium.terminal.ktui.format import (
    args_listed,
    args_preview,
    duration,
    one_line,
    with_files,
    tokens,
)
from kohakuterrarium.terminal.ktui.frame.live_row import LiveRow
from kohakuterrarium.terminal.ktui.long_message import message_body
from kohakuterrarium.terminal.ktui.ui.reply import ReplyStream
from kohakuterrarium.terminal.ktui.ui.block import BlockView, UiContext
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.view.commands import CommandCells
from kohakuterrarium.terminal.ktui.view.inbound import InboundCells, answered_line
from kohakuterrarium.terminal.ktui.view.notices import NoticeCells
from kohakuterrarium.terminal.ktui.view.subagents import SubagentCells
from kohakuterrarium.terminal.ktui.view.state import (
    REPLY_ACTIONS,
    USER_ACTIONS,
    VERSION_ACTIONS,
    AtLimit,
    Job,
    Message,
    named,
)
from kohakuterrarium.terminal.ktui.view.times import TimeLines
from kohakuterrarium.terminal.ktui.view.calls.runs import (
    BATCH_SIZE,
    ToolRuns,
    output_box,
)
from kohakuterrarium.terminal.ktui.view.calls.trace import Traces
from kohakuterrarium.terminal.ktui.view.transcript import Transcript
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    MediaPlace,
    tool_body,
    tool_summary,
)
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.answered import answered_words

logger = get_logger(__name__)

# finished tool calls kept for the Work page: those that ran in the background or this long
KEEP_FINISHED = 40
WORTH_LISTING = 1.0
# the marks before and after the text of a call's line, and the least that is left for it
LINE_MARKS = 7
LINE_MIN = 40
# rows in the shared live region: only the focused creature shows them
LIVE_ONLY = {"status_on", "compact_start", "args_progress"}
# a new transcript entry (or turn) freezes the live <ui> blocks above it, inline (D26)
FREEZE_ON = {
    "divider", "user_message", "text", "notice", "markdown_notice", "error", "card",
    "status_on", "compact_start", "tool_start", "subagent_start", "inbound",
    "command_start", "tool_runs", "subagent_runs",
}  # fmt: skip


class CreatureView(
    SubagentCells, NoticeCells, InboundCells, CommandCells, TimeLines, AtLimit
):
    """Draws one creature into its own document and, while focused, the live region."""

    def __init__(
        self,
        app: App,
        creature_id: str,
        name: str,
        on_change: Callable[[], None] = lambda: None,
        collapse_tools: bool = True,
        batch_size: int = BATCH_SIZE,
        ui: UiContext | None = None,
        focused: bool = True,
        row: LiveRow | None = None,
        doc: "Transcript | PlaceAbove | None" = None,
        columns: Callable[[], int] = lambda: 80,
    ):
        self.app = app
        self.creature_id = creature_id
        self.name = name
        self.on_change = on_change
        self.collapse_tools = collapse_tools
        self.batch_size = batch_size
        # how wide the conversation is drawn now
        self.columns = columns
        self.usage = Usage()
        self.jobs: dict[str, Job] = {}
        # tool calls that took a while, newest last
        self.finished: deque[Job] = deque(maxlen=KEEP_FINISHED)
        self.traces = Traces()
        self.processing = False
        # when its turn began
        self.turn_began = 0.0
        self.focused = focused
        self.unread = 0

        self.ui = ui
        # inline its name still is to be written before it: another session stands above
        self.headed = False
        # its history can be read again (it has a session): old cells may leave the document
        self.saved = False
        # this creature's transcript; shown while it has the focus
        self.doc = Transcript.create(app) if doc is None else doc
        if focused:
            app.show_document(self.doc)
            self.doc.set_printing(self._inline())
        self._assistant: Node | None = None
        self._reply: ReplyStream | None = None
        # replies whose <ui> blocks still take input: their cells stay open until they freeze
        self._lingering: list[tuple[ReplyStream, Node]] = []
        # widgets in the ``line`` layout that can still be opened
        self._lines: list[tuple[BlockView, Node]] = []
        self._next_turn: tuple[int, int] | None = None  # a replayed reply's own turn
        self._cells: dict[str, Node] = {}
        self._children: dict[str, list[tuple[str, Node]]] = {}
        # calls already closed (cancelled, interrupted): their late end events are dropped
        self._closed: set[str] = set()
        # answers of commands that stand there, by their ids
        self._answers: set[str] = set()
        # what it does now is said there while it is on screen
        self._row = row or LiveRow(app)
        # the wait for its model's service, as the creature's ``outage`` tells it
        self.outage: dict[str, Any] | None = None
        # the requests a service has not begun to answer, as ``SilenceDesk`` tells them
        self.silence: list[dict[str, Any]] = []
        # a sentence that stands below the conversation, and its row while it is shown
        self._standing: tuple[str, Any] = ("", None)
        self._compacting: Node | None = None
        self._progress: dict[str, Node] = {}
        self._question: Node | None = None
        self._queued: dict[str, tuple[str, Node | None]] = {}
        # how many files each queued message carries, for those that do
        self._carries: dict[str, tuple[int, dict | None]] = {}
        # those of them that the server is not known to have
        self._unsent: set[str] = set()
        self._init_inbound()
        self._init_commands()
        self._init_times()
        # cells that finished while a reply was being written: they follow it
        self._after_reply: list[Any] = []
        self._runs = ToolRuns(self.doc, batch_size)
        self._held = ""
        self._sub_batch: dict[str, Node] = {}
        # node id → message, for the message actions; the turn of the newest user message
        self.messages: dict[int, Message] = {}
        # pictures, videos and sounds of the conversation (listed on the Work page)
        self.artifacts: list[tuple[str, str, str]] = []
        # where its media files are (set by the shell for the creature's session)
        self.media: MediaPlace | None = None
        self._turn: int | None = None
        # turn → (version shown, versions) when a turn has several (edits, retries)
        self.versions: dict[int, tuple[int, int]] = {}
        # the event its history begins with here, when older turns are not shown
        self.begins: int | None = None
        # whether that history has turns which are not even counted
        self.goes_back = False
        # what stands in the document, to be compared with the history
        self.drawn = Drawn()

    # -- jobs -----------------------------------------------------------

    def takes_answer(self, answer_id: str | None) -> bool:
        """Whether an answer of a command is new here; from then on it is not.

        Who typed the command gets it twice, as the reply and as everybody who watches.
        """
        if not answer_id:
            return True
        new = answer_id not in self._answers
        self._answers.add(answer_id)
        return new

    @property
    def may_allow_more(self) -> bool:
        """Whether a limit is what the creature or a side conversation last stopped at."""
        return bool(self.more) and (self.more is not True or not self.processing)

    def job(self, job_id: str) -> Job | None:
        """Running or finished."""
        found = self.jobs.get(job_id)
        return found or next((j for j in self.finished if j.job_id == job_id), None)

    def job_name(self, job_id: str) -> str:
        """``bash``, also for a job this view does not list."""
        job = self.job(job_id)
        return job.name if job is not None else make_job_label(job_id)[0]

    def end_job(self, job_id: str, status: str, output: str = "") -> Job | None:
        """A job is over; None when it was not running."""
        job = self.jobs.pop(job_id, None)
        if job is not None:
            job.ended, job.status, job.output = time.monotonic(), status, output
            if job.kind == "tool" and (job.background or job.took() >= WORTH_LISTING):
                self.finished.append(job)
        return job

    def _known_job(self, job: Job, began: float | None) -> None:
        """A job that the history tells of, running since ``began``."""
        if began is not None:
            job.started -= max(0.0, time.time() - began)
        self.jobs.setdefault(job.job_id, job)

    # -- dispatch -------------------------------------------------------

    def render(self, method: str, *args: Any) -> None:
        """Draws into this creature's document, shown or not."""
        if not self.focused:
            if method in LIVE_ONLY:
                return
            if method == "inbound":
                self._new_message()
        if method in FREEZE_ON and self._lingering and self._inline():
            self.freeze_blocks()
        if method in FREEZE_ON and self._inline():
            self._commands_to_background()
        if method in FREEZE_ON:
            self._question_passed(method, args, self._inline())
        self._tell_time(method, args)
        self.drawn.note(method, args)
        getattr(self, "_" + method)(*args)

    def aside(self, method: str, *args: Any) -> None:
        """Draws what is no part of a running reply: it stands above the block being
        written, which goes on below it."""
        with self.app.batch():
            rest = self._cut_reply()
            self.render(method, *args)
            if rest:
                self._text(rest)

    def _cut_reply(self) -> str:
        if self._assistant is None or self.doc.printed(self._assistant):
            return ""
        rest = self._reply.cut()
        if rest and not self._reply.text.strip():
            self.doc.discard(self._assistant)
            self._assistant = self._reply = None
        return rest

    def _new_message(self) -> None:
        """An answer or a message to the creature begins: unread while it is not shown."""
        if not self.focused:
            self.unread += 1
            self.on_change()

    def set_focused(self, focused: bool, note: str | None = None) -> None:
        """Shows this creature's document (``note``: inline, the divider written before it) or
        takes its rows out of the shared live region."""
        if focused == self.focused:
            return
        if not focused:
            self._leave()
            self.focused = False
            self.stand(self._standing[0])
            self.doc.set_printing(False)
            return

        self.focused = True
        self.headed = False
        self.unread = 0
        if self._inline():
            self.catch_up()
        self.app.show_document(self.doc, note)
        self.doc.set_printing(self._inline())
        for pending_id, (text, _) in list(self._queued.items()):
            self._queue_add(pending_id, text)
        self._waiting_draw()
        if self.processing:
            self._status_on()
        self._draw_silence()
        self._draw_outage()
        self.stand(self._standing[0])

    def _reply_turn(self, turn: tuple[int, int] | None) -> None:
        self._next_turn = turn

    def _inline(self) -> bool:
        return self.ui is None or self.ui.inline()

    def mode_changed(self, inline: bool) -> None:
        """Inline: the live <ui> blocks freeze (scrollback again); full screen: new hints."""
        self.doc.set_printing(inline and self.focused)
        if inline:
            self.freeze_blocks()
            self._commands_to_background()
        last = len(self._lingering) - 1
        for i, (reply, _) in enumerate(self._lingering):
            reply.refresh_hints(quiet=i < last)

    def catch_up(self) -> None:
        """Before the document is shown inline: of what scrollback lacks only the last part
        stays, under a mark that loads the rest."""
        if not self.saved:
            return
        self.freeze_blocks()
        unfinished = {node.id for node in self._cells.values()} | self._runs.open_ids()
        if self._assistant is not None:
            unfinished.add(self._assistant.id)
        if self._taken is not None:
            unfinished.add(self._taken.cell.id)
        for gone in self.doc.trim(unfinished, self.mark_older):
            self.messages.pop(gone, None)

    def freeze_blocks(self) -> None:
        """Freezes the live <ui> blocks and lines and closes their cells (they go to
        scrollback)."""
        for shown, cell in (*self._lingering, *self._lines):
            shown.freeze()
            cell.seal()
        self._lingering.clear()
        self._lines.clear()

    def keep_line(self, block: BlockView, cell: Node) -> None:
        """A widget in the ``line`` layout that is in the document now: full screen can open
        it, inline it goes to scrollback."""
        self._inbound_end()
        if self._inline():
            block.freeze()
            cell.seal()
        else:
            self._lines.append((block, cell))

    def _line(self, spec: Any) -> None:
        """A line of an earlier run, from its recorded spec."""
        try:
            validated = validate_spec(spec)
        except SpecError as error:
            logger.debug("recorded line not drawable", error=str(error))
            return
        cell = self.doc.add(Stack())
        block = BlockView(cell, self.ui, None)
        block.show(validated, {})
        self.keep_line(block, cell)

    def reset(self, on_screen: bool = True) -> None:
        """A fresh, empty document in place of this one (a branch redrawn from history).
        ``on_screen``: False while a page or a form is where the conversation would be.
        """
        old = self.doc
        self.doc = Transcript.create(self.app)
        if self.focused:
            if on_screen:
                self.app.show_document(self.doc, self.heading())
            self.doc.set_printing(self._inline())
        old.remove()
        self._assistant = self._reply = self._taken = self._question = None
        self._lingering.clear()
        self._lines.clear()
        self._cells.clear()
        self._commands.clear()
        self._children.clear()
        self._closed.clear()
        self._sub_batch.clear()
        self._held = ""
        self._after_reply.clear()
        self._runs = ToolRuns(self.doc, self.batch_size)
        self.messages.clear()
        self.artifacts.clear()
        self.drawn = Drawn()
        self._at(None, None)
        self.begins = None
        self._turn = None

    def show_calls(self, collapse_tools: bool, batch_size: int) -> None:
        """How the tool calls that are still to come are drawn."""
        self.collapse_tools, self.batch_size = collapse_tools, batch_size
        self._runs.size = batch_size

    def heading(self) -> str | None:
        """The line with its name if it is still to be written, for ``show_document``: it
        belongs to the terminal, so it outlives a document taken away before a frame."""
        headed, self.headed = self.headed, False
        return f"── {self.name} ──" if headed and self._inline() else None

    def above(self) -> Above | None:
        """Where older turns are drawn before those shown. None while the document is shown
        inline or was: what scrollback has cannot be preceded."""
        mark = next((i for i, m in self.messages.items() if m.kind == "older"), None)
        index = None if mark is None else self.doc.place_of(mark)
        if index is None:
            return None
        place = PlaceAbove(self.doc, mark, index)
        view = CreatureView(
            self.app,
            self.creature_id,
            self.name,
            collapse_tools=self.collapse_tools,
            batch_size=self.batch_size,
            ui=self.ui,
            focused=False,
            row=self._row,
            doc=place,
            columns=self.columns,
        )
        view.media = self.media
        return Above(self, view, place)

    def room(self, beside: str = "") -> int:
        """The cells one line of a call has for its text, with ``beside`` in the same line."""
        return max(LINE_MIN, self.columns() - LINE_MARKS - cell_len(beside))

    def take_open(self, other: "CreatureView") -> None:
        """Take over the ``<ui>`` blocks and lines of ``other`` that can still be used."""
        self._lingering = other._lingering + self._lingering
        self._lines = other._lines + self._lines

    @property
    def turns_shown(self) -> int:
        """How many messages of the user the document holds."""
        return sum(m.kind == "user" for m in self.messages.values())

    def _leave(self) -> None:
        # the document keeps everything, open cells included; only the live rows go
        self._row.stop()
        for node in (self._compacting, *self._progress.values()):
            if node is not None:
                node.remove()
        self._compacting = None
        self._progress.clear()
        for pending_id, (text, node) in list(self._queued.items()):
            if node is not None:
                node.remove()
            self._queued[pending_id] = (text, None)
        self._waiting_clear()

    # -- messages -------------------------------------------------------

    def _seal(self, spec: Any) -> None:
        self.doc.add(spec).seal()

    def _divider(self, label: str) -> None:
        # closes an open run first, so later calls never join a batch above the divider
        self._assistant_end()
        self._seal(
            Cell(role="system", icon="─", children=[Text(f"{label} ─", tone="muted")])
        )

    def _user_message(
        self,
        text: str,
        pending_id: str | None = None,
        turn: int | None = None,
        by: str | None = None,
        quote: dict[str, Any] | None = None,
    ) -> None:
        self._assistant_end()
        if pending_id:
            self._queue_remove(pending_id)
        if turn is not None:
            self._turn = turn
        node = self.doc.add(self._user_cell(text, turn, by, quote))
        node.seal()
        self.messages[node.id] = Message("user", text, turn, node, by, quote)

    def mark_versions(self, versions: dict[int, tuple[int, int]]) -> None:
        """Full screen: the messages in place say which version of their turn is shown."""
        self.versions = versions
        for message in list(self.messages.values()):
            if message.kind == "user" and versions.get(message.turn, (0, 0))[1] > 1:
                self._redraw_message(message)

    def shows_other_versions(self, recorded: Recorded) -> bool:
        """Full screen: whether a message in place has other versions than a recorded
        history says."""
        if self._inline():
            return False
        turns = {m.turn for m in self.messages.values() if m.kind == "user"}
        return any(self.versions.get(t) != recorded.versions.get(t) for t in turns)

    def _redraw_message(self, message: Message) -> None:
        """A message of the user again in its place, with what its turn has now."""
        before = message.node
        said = (message.text, message.turn, message.by, message.quote)
        cell = self._user_cell(*said)
        node = self.doc.replace(before, cell)
        if node is None:
            return
        node.seal()
        message.node = node
        self.messages = {
            node.id if i == before.id else i: m for i, m in self.messages.items()
        }

    def _user_cell(
        self, text: str, turn: int | None, by: str | None, quote: dict | None
    ) -> Cell:
        """A message of the user, its keys, and which version of its turn it is.

        ``by`` names somebody else who was the user then, ``quote`` tells of the message
        that this one answers.
        """
        actions = list(USER_ACTIONS) if turn is not None else USER_ACTIONS[:2]
        trailer = None
        shown, count = self.versions.get(turn, (0, 0)) if turn is not None else (0, 0)
        if count > 1:
            actions += VERSION_ACTIONS
            trailer = say(
                "version {shown}/{count} · [ ] switch", shown=shown, count=count
            )
        return Cell(
            role="user",
            title=by,
            children=[*self._quoted(quote), *message_body(shown_message(text))],
            actions=named(actions),
            trailer=trailer,
        )

    def _quoted(self, quote: dict | None) -> list[Text]:
        """The line above an answer that tells what it answers."""
        if not quote:
            return []
        mine = quote.get("name") or say("you")
        whose = self.name if quote.get("by") == "creature" else mine
        return [Text(answered_line(whose, answered_words(quote)), tone="muted")]

    def adopt_turn(self, turn: int) -> None:
        """The turn of the last message, learnt after it was drawn (a session in a server
        names the turn with the frames that follow the message)."""
        if self._turn == turn:
            return
        last = next(
            (m for m in reversed(self.messages.values()) if m.kind == "user"), None
        )
        if last is None or last.turn is not None:
            return
        last.turn = turn
        self._redraw_message(last)
        self._turn = turn

    def _text(self, chunk: str) -> None:
        if self._assistant is None:
            # whitespace between tool calls is not text: it neither opens a cell nor ends a run
            self._held += chunk
            if not self._held.strip():
                return
            chunk, self._held = self._held.lstrip("\n"), ""
            self._inbound_end()
            self._runs.end()
            self._assistant = self.doc.add(Cell(role="assistant", stream_flush=True))
            self._new_message()
            self._reply = ReplyStream(
                self.app, self._assistant, self.ui, self._next_turn, self._next_cell
            )
            self._next_turn = None
        self._reply.feed(chunk)

    def _next_cell(self) -> Node | None:
        """The cell a reply goes on in when scrollback may have a part of its present one."""
        if not self.doc.printed(self._assistant):
            return None
        self._reply.freeze()
        self._assistant.seal()
        self._assistant = self.doc.add(
            Cell(role="assistant", icon="", stream_flush=True)
        )
        return self._assistant

    def _assistant_end(self, end_run: bool = True) -> None:
        self._held = ""
        self._inbound_end()
        if self._assistant is not None:
            self._reply.close()
            if self._reply.text.strip():
                self._assistant.update(
                    actions=named(
                        REPLY_ACTIONS if self._turn is not None else REPLY_ACTIONS[:2]
                    )
                )
                self.messages[self._assistant.id] = Message(
                    "assistant", self._reply.text.strip(), self._turn, self._assistant
                )
            if self._reply.interactive:
                for older, _ in self._lingering:
                    older.refresh_hints(quiet=True)
                self._lingering.append((self._reply, self._assistant))
            else:
                self._assistant.seal()
        self._assistant = self._reply = None
        if end_run:
            self._runs.end()
        after, self._after_reply = self._after_reply, []
        for spec in after:
            self._seal(spec)

    def _seal_late(self, spec: Any) -> None:
        """Adds the cell of background work that ended, never inside a running reply."""
        if self._assistant is not None:
            self._after_reply.append(spec)
            return
        self._assistant_end()
        self._seal(spec)

    # -- turn status ----------------------------------------------------

    def _status_on(self) -> None:
        if self.focused:
            self._row.start()

    def _outage(self, told: dict[str, Any] | None) -> None:
        self.outage = told
        self._draw_outage()

    def _draw_outage(self) -> None:
        """What is waited for stands in the live row, also between two turns."""
        if not self.focused:
            return
        told = self.outage
        self._row.instead(outage_line(told, say, time_first=True) if told else "")
        if self.outage:
            self._row.start()
        elif not self.processing:
            self._row.stop()

    def _silence(self, told: list[dict[str, Any]]) -> None:
        was = bool(silence_of(self.silence))
        self.silence = told
        if self.focused and was and not silence_of(told):
            self._row.say()
        self._draw_silence()
        self._tell_silent_jobs()

    def _draw_silence(self) -> None:
        if self.focused and (one := silence_of(self.silence)):
            said = silence_said(one, say)
            if not self._row.says_time(said, silent_for(one)):
                said = silence_line(one, say, time_first=True)
            self._row.say(said)

    def time_passes(self) -> None:
        """Move the times of the requests that a service has not begun to answer."""
        if self.silence:
            self._draw_silence()
            self._tell_silent_jobs()

    def _tell_silent_jobs(self) -> None:
        for job in self.jobs.values():
            was, job.silence = job.silence, silence_of(self.silence, job.job_id)
            if was or job.silence:
                self._tool_waits(job.job_id, job.told)

    def stand(self, words: str) -> None:
        """Shows ``words`` below the conversation until others or none are given."""
        said, node = self._standing
        if said == words and (node is not None) == bool(words and self.focused):
            return
        if node is not None:
            node.remove()
        shown = words and self.focused
        row = self.app.live.add(Text(words, tone="attention")) if shown else None
        self._standing = (words, row)

    def _args_progress(self, name: str, chars: int) -> None:
        self._row.say(
            say("writing {name} · {chars} chars", name=name, chars=tokens(chars))
        )

    def _status_label(self) -> None:
        if self.focused:
            self._row.say()

    def _status_off(self) -> None:
        self._assistant_end()
        if self.focused and not self.outage:
            self._row.stop()

    # -- queued input ---------------------------------------------------

    def queue(
        self, pending_id: str, text: str, files: int = 0, quote: dict | None = None
    ) -> None:
        """Shows a message with so many ``files`` and the ``quote`` it answers as waiting;
        one that stands there keeps its place."""
        self._carries[pending_id] = (files, quote)
        if pending_id in self._queued:
            self._queued[pending_id] = (text, self._queued[pending_id][1])
            self.mark_sent(pending_id)
            return
        self._queued[pending_id] = (text, None)
        if self.focused:
            self._queue_add(pending_id, text)

    def mark_sent(self, pending_id: str, sent: bool = True) -> None:
        """Whether the server has a message that stands in the queue."""
        if pending_id not in self._queued:
            return
        (self._unsent.discard if sent else self._unsent.add)(pending_id)
        text, node = self._queued[pending_id]
        if node is not None:
            node.update(value=self._queue_line(pending_id, text))

    def _queue_line(self, pending_id: str, text: str) -> str:
        beside = self._carries.get(pending_id, (0, None))
        said = (
            "  not sent yet · {text}  (ctrl+x cancels the last)"
            if pending_id in self._unsent
            else "  queued · {text}  (ctrl+x cancels the last)"
        )
        return say(said, text=with_files(shown_message(text), *beside))

    def _queue_add(self, pending_id: str, text: str) -> None:
        row = Text(self._queue_line(pending_id, text), tone="faint")
        node = self.app.live.add(row) if self.focused else None
        self._queued[pending_id] = (text, node)

    def _queue_remove(self, pending_id: str) -> None:
        self._unsent.discard(pending_id)
        self._carries.pop(pending_id, None)
        _, node = self._queued.pop(pending_id, ("", None))
        if node is not None:
            node.remove()

    def is_queued(self, pending_id: str) -> bool:
        return pending_id in self._queued

    def unqueue(self, pending_id: str) -> None:
        """Forgets a queued message that is sent again or was taken back."""
        self._queue_remove(pending_id)

    def unqueue_text(self, text: str) -> bool:
        """Forgets the first queued message that says ``text``; False when there is none."""
        said = (one for one, (shown, _) in self._queued.items() if shown == text)
        pending_id = next(said, None) if text else None
        if pending_id is not None:
            self._queue_remove(pending_id)
        return pending_id is not None

    def unqueue_last(self) -> str | None:
        """Forgets the newest queued message and returns its id (the caller cancels it in KT)."""
        if not self._queued:
            return None
        pending_id = next(reversed(self._queued))
        self._queue_remove(pending_id)
        return pending_id

    @property
    def last_queued(self) -> str:
        """The id of the newest message that waits for the creature, or ""."""
        sent = [one for one in self._queued if one not in self._unsent]
        return sent[-1] if sent else ""

    @property
    def cancellable(self) -> int:
        """Queued messages of one's own, which can still be taken back."""
        return len(self._queued) + len(self.unsent)

    @property
    def queued_count(self) -> int:
        """Messages and events that wait for the creature's next turn; not those of a
        channel which it reads later."""
        elsewhere = [one for one in self.waiting_elsewhere() if not one.get("later")]
        return len(self._queued) + len(elsewhere)

    # -- tools and sub-agents ---------------------------------------------

    def _tool_start(
        self, job_id: str, name: str, detail: str, background: bool
    ) -> None:
        self._assistant_end(end_run=False)
        self._status_label()
        if background:
            self._notice(
                say(
                    "⏵ {name}  {detail} · in the background (ctrl+b)",
                    name=name,
                    detail=detail,
                ),
                tone="running",
            )
            return
        spec = Cell(
            role="tool",
            title=name,
            detail=detail or None,
            status="running",
            tone="tool",
            collapsed=self.collapse_tools or None,
        )
        self._cells[job_id] = self._runs.parent(job_id).add(spec)

    def _tool_runs(
        self,
        job_id: str,
        name: str,
        detail: str,
        background: bool,
        began: float | None,
        args: Any,
    ) -> None:
        """A call of the history that has not ended."""
        self._known_job(Job(job_id, name, "tool", detail, background, args=args), began)
        self._tool_start(job_id, name, detail, False)
        if background:
            self._promote(job_id, name)

    def tell_wait(self, job: Job) -> None:
        """Says at the call of ``job`` what it waits for, or nothing when it goes on."""
        self.render("tool_waits", job.job_id, job.told)

    def _tool_waits(self, job_id: str, said: str) -> None:
        cell = self._cells.get(job_id)
        if cell is not None:
            cell.update(summary=said or None)

    def _tool_end(
        self,
        job_id: str,
        name: str,
        output: str,
        error: str,
        took: float,
        args: Any = None,
        ended: str = "",
        user: str = "",
    ) -> None:
        if job_id in self._closed:
            self._closed.discard(job_id)
            return
        cell = self._cells.pop(job_id, None)
        plain, code = plain_end(error, user), exit_line(error)
        error = plain or code or said_service_error(error, name)
        status = "error" if error else "ok"
        if plain:
            status = "interrupted"
        if ended == "not_started":
            status = "interrupted"
            self._runs.not_started(job_id)
        room = self.room(name if cell is None else "")
        if code:
            why = " · ".join(filter(None, (code, last_line(output))))
            summary = one_line(why, room)
        elif error:
            summary = one_line(error, room)
        else:
            summary = tool_summary(name, args, output, self.media, room)
        body = None if error else tool_body(name, args, output, self.media)
        inside: list[Component] = []
        if body is None and (given := args_listed(name, args, room)):
            inside.append(Text(given, tone="muted"))
        if error:
            tone = "muted" if plain or ended == "not_started" else "danger"
            inside.append(Text(error, tone=tone))
        if body is not None:
            inside.append(body)
        elif output.strip() and not error.strip().endswith(output.strip()):
            inside.append(output_box(output))
        how = {"status": status, "summary": summary, "trailer": duration(took)}
        if cell is None:
            # backgrounded: the call's cell was never opened, or closed when it moved
            self._runs.done(job_id)
            spec = Cell(
                role="tool",
                title=name,
                detail=args_preview(name, args, room) or None,
                tone="tool",
                collapsed=self.collapse_tools or None,
                children=inside,
                **how,
            )
            self._seal_late(spec)
            return
        for part in inside:
            cell.add(part)
        cell.update(**how)
        cell.seal()
        if status == "ok":
            self._runs.succeeded(job_id, name, args)
        self._runs.done(job_id)

    def _promote(self, job_id: str, name: str) -> None:
        """A running foreground call moved to the background: close its cell now."""
        cell = self._cells.pop(job_id, None)
        self._children.pop(job_id, None)
        self._sub_batch.pop(job_id, None)
        if cell is not None:
            cell.update(
                status=say("background"),
                summary=say("moved to the background (ctrl+b)"),
            )
            cell.seal()
            self._runs.done(job_id)
        else:
            self._notice(
                say("⏵ {name} moved to the background", name=name), tone="running"
            )

    def _close_open(self, reason: str) -> None:
        """Seals every still-open call cell (children seal with their parent)."""
        self._assistant_end()
        for job_id, cell in self._cells.items():
            cell.add(Text(reason, tone="muted"))
            cell.update(status="interrupted", summary=reason)
            cell.seal()
            self._closed.add(job_id)
        self._cells.clear()
        self._children.clear()
        self._runs.seal_all()
        self._sub_batch.clear()

    def _cancelled(self, job_id: str, name: str, kind: str, took: float) -> None:
        cell = self._cells.pop(job_id, None)
        self._children.pop(job_id, None)
        self._sub_batch.pop(job_id, None)
        self._closed.add(job_id)
        if cell is not None:
            cell.update(
                status="interrupted",
                summary=say("cancelled by user"),
                trailer=duration(took),
            )
            cell.seal()
            self._runs.done(job_id)
            return
        icon = "◆" if kind == "subagent" else "◯"
        self._notice(
            say("{icon} {name} cancelled by user", icon=icon, name=name),
            tone="attention",
        )
