"""Session resume for ktui: recorded events drawn through a :class:`CreatureView`.

Only the live branch is shown (after a regenerate or an edit), text of one turn becomes one
assistant message, and tool calls wait for their results so each lands as one sealed cell.
Token usage and the context limit are restored too.
"""

import asyncio
import time
from collections.abc import Collection
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.command_words.turn_error import (
    said_error,
    said_reason,
    said_subagent_error,
)
from kohakuterrarium.builtins.outputs.file_note import file_note_line, note_tone
from kohakuterrarium.terminal.ktui.asked.card import is_asked, said as said_answer
from kohakuterrarium.terminal.ktui.format import (
    args_preview,
    cleared_line,
    compacted_how,
    delivered_line,
    drive_line,
    headed,
    model_shown,
    one_line,
    page_line,
    stop_line,
    trigger_line,
    whole_of,
)
from kohakuterrarium.terminal.ktui.history.beside import (
    side_goes_on,
    tell_ended,
    tell_started,
)
from kohakuterrarium.terminal.ktui.history.spent import CHILD_KINDS, child_stats
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    files_of,
    images_of,
    media_of,
)
from kohakuterrarium.terminal.ktui.history.turns import (
    SAID_KINDS,
    SPOKEN_KINDS,
    Part,
    part_of,
)
from kohakuterrarium.terminal.ktui.ui.tool_widgets import RENDERER
from kohakuterrarium.terminal.ktui.view.inbound import inbound_of
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.compact.shown import COMPACTION_ENDS, shown_summary
from kohakuterrarium.core.jobs.ending import ending_of
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.modules.output.questions.model import NO
from kohakuterrarium.session.command_answers import in_order_given
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.store.events.digest import (
    CALL_TYPES,
    RESULT_TYPES,
    job_of,
)
from kohakuterrarium.core.conversation.file_note import (
    ANSWERING,
    CUT_OFF,
    NEEDS_CONVERTER,
)
from kohakuterrarium.utils.wording.answered import split_answered

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.view.view import CreatureView


def replay(
    view: "CreatureView",
    events: list[dict],
    branch_view: dict[int, int] | None = None,
    until: tuple[int, bool] | None = None,
    dividers: bool = True,
    last_turns: int | None = None,
    running: bool = False,
    background: Collection[str] = (),
) -> None:
    """Draws ``events`` (as stored by the session) into ``view``: see ``part_of`` for the
    part of them, :func:`draw` for the rest."""
    if events:
        part = part_of(events, branch_view, until=until, turns=last_turns)
        draw(view, part, dividers, running, background)


def draw(
    view: "CreatureView",
    part: Part,
    dividers: bool = False,
    running: bool = False,
    background: Collection[str] = (),
) -> None:
    """Draws a part of a history at the end of ``view``. ``running``: the last turn goes on,
    so its reply and its calls stay open, those of a turn that was cut off do not.
    ``background``: the calls that run on beside the turns. ``dividers`` frame what was said
    before, if anything was: a turn that goes on stands below, and above it the mark of
    older turns stands instead."""
    events = in_order_given(part.events)
    goes_on = _begin_of_last_turn(events) if running else len(events)
    before, now = events[:goes_on], events[goes_on:]
    said = part.is_cut or any(e.get("type") in SAID_KINDS for e in before)
    dividers = dividers and bool(said)
    view.versions, view.begins = part.versions, part.begins
    view.goes_back = part.unread
    state = _Replay(view, part.since, _without_end(before, events) - set(background))
    unread = view.unread
    if dividers and not part.is_cut:
        view.render("divider", say("resumed session"))
    for event in part.counted:
        state.count(event)
    if part.is_cut:
        view.render("older", part.older)
    for event in before:
        state.handle(event)
    if dividers and running:
        state.flush()
        view.render("divider", say("resume complete"))
    for event in now:
        state.handle(event)
    state.finish(running, background=background)
    if dividers and not running:
        view.render("divider", say("resume complete"))
    # what was said before is not new
    view.unread = unread


def _without_end(calls: list[dict], events: list[dict]) -> set[str]:
    """The jobs that ``calls`` began and of which ``events`` have no result."""
    begun = {job_of(e) for e in calls if e.get("type") in CALL_TYPES}
    return begun - {job_of(e) for e in events if e.get("type") in RESULT_TYPES}


def _begin_of_last_turn(events: list[dict]) -> int:
    """Where the events of the newest turn begin."""
    last = max((e.get("turn_index") or 0 for e in events), default=0)
    of_it = (i for i, e in enumerate(events) if (e.get("turn_index") or 0) == last)
    return next(of_it, 0)


async def draw_above(
    view: "CreatureView", part: Part, background: Collection[str] = ()
) -> None:
    """Draws the turns before those shown above them, a little at a time, so that typing
    and a running reply go on."""
    above = view.above()
    if above is None:
        return
    above.view.versions = part.versions
    given = in_order_given(part.events)
    lost = _without_end(given, given) - {*background, *part.later}
    state = _Replay(above.view, part.since, lost)
    events = iter(given)
    while True:
        until = time.monotonic() + _DRAW_SECONDS
        with view.app.batch():
            for event in events:
                state.handle(event)
                if time.monotonic() >= until:
                    break
            else:
                state.finish(later=part.later, background=background)
                above.done(part.older, part.unread)
                break
        await asyncio.sleep(0)
        if not above.goes_on():
            return
    view.begins = part.begins


# What shows that the conversation goes on; its time is that of the event.
_GOES_ON = {
    *SAID_KINDS,
    "processing_end",
    "tool_call",
    "tool_result",
    "subagent_call",
    "subagent_result",
}
# What may stand between a stop and the end of the calls it stopped.
_WHILE_STOPPING = {
    "cache_stats",
    "job_told",
    "plugin_hook_timing",
    "processing_end",
    "subagent_result",
    "token_usage",
    "tool_result",
    "turn_token_usage",
    "widget_close",
    *CHILD_KINDS,
}
# What comes after the turn before it is over.
_BEGINS = {*SPOKEN_KINDS, "processing_start"}
# How long drawing keeps the event loop at a time.
_DRAW_SECONDS = 0.02


def _between(began: float | None, ended: float | None) -> float:
    """The seconds a call of the history took; 0 where its times are not recorded."""
    return max(0.0, ended - began) if began and ended else 0.0


def _user_of(event: dict) -> list[str]:
    """The name of the person who was the user of ``event``, if that is not the reader."""
    return [name] if (name := event.get(WRITTEN_BY)) else []


def _is_line(widget: dict) -> bool:
    spec = widget.get("spec")
    drawn = widget.get("renderer") == RENDERER and isinstance(spec, dict)
    return drawn and spec.get("layout") == "line"


class _Replay:
    def __init__(
        self,
        view: "CreatureView",
        since: float | None = None,
        lost: Collection[str] = (),
    ):
        self.view = view
        # calls that nothing works on any more; they stand in the turn that made them
        self.lost = lost
        # when something was last said or done, and when the turn began
        self.last = since
        self.began: float | None = None
        self.text: list[str] = []
        # a part of the reply being read is drawn and the rest may follow
        self.reply_open = False
        # Compactions that ended while that text was written.
        self.compacted: list[tuple[int, str, str, str]] = []
        # the turn and branch of the text being collected: they key its <ui> blocks' state
        self.turn: tuple[int, int] | None = None
        self.calls: dict[str, tuple[str, str, Any]] = {}
        self.subagents: dict[str, tuple[str, str]] = {}
        # when each call was made
        self.called: dict[str, float | None] = {}
        # the titles of questions that their creature goes on without
        self.asked: dict[str, str] = {}
        # who stopped the turn; it stands below the calls that ended with it
        self.stopped = ""

    def flush(self) -> None:
        """Draws what waits for its end or its place."""
        self.flush_text()
        self._tell_stop()

    def _tell_stop(self) -> None:
        stopped, self.stopped = self.stopped, ""
        if stopped:
            self.view.render("notice", stopped, "attention", None)

    def flush_text(self, goes_on: bool = False) -> None:
        """Draws the text read so far. ``goes_on``: more of the same reply may follow."""
        text = "".join(self.text)
        self.text.clear()
        text = text if self.reply_open else text.lstrip()
        text = text if goes_on else text.rstrip()
        if text and not self.reply_open:
            self.view.render("reply_turn", self.turn)
        if text:
            self.view.render("text", text)
        is_open = self.reply_open or bool(text)
        self.reply_open = is_open and goes_on
        if is_open and not goes_on:
            self.view.render("assistant_end")
        compacted, self.compacted = self.compacted, []
        for ended in compacted:
            self.view.render("compact_end", *ended)

    def count(self, event: dict) -> None:
        """Take over the figures of an event that is not drawn."""
        kind = event.get("type")
        if kind in ("token_usage", "session_info"):
            self.handle(event)
        elif kind == "widget":
            self.remember_question(event)
        elif kind in COMPACTION_ENDS:
            self.count_compaction(event)
        elif kind in CHILD_KINDS:
            self.view.usage.report(event)

    def remember_question(self, widget: dict) -> None:
        spec = widget.get("spec")
        if isinstance(spec, dict) and is_asked(spec) and not spec.get("wait"):
            self.asked[str(widget.get("widget_id"))] = one_line(spec.get("title"), 70)

    def count_compaction(self, data: dict) -> None:
        """Count the tokens that writing a summary took."""
        if "prompt_tokens" in data:
            self.view.usage.add_beside(data)

    def handle(self, event: dict) -> None:
        event = as_shown(event)
        kind = event.get("type") or event.get("etype") or ""
        cut_off = kind == "file_note" and event.get("kind") == CUT_OFF
        if cut_off or kind in _BEGINS:
            self._end_lost()
        if kind not in _WHILE_STOPPING:
            self._tell_stop()
        self._time(kind, event)
        data: Any = event.get("data") if isinstance(event.get("data"), dict) else event
        view, usage = self.view, self.view.usage
        if kind in CHILD_KINDS:
            usage.report(data)
        match kind:
            case "user_input" | "user_input_injected":
                self.flush_text()
                quote, said = split_answered(data.get("content", ""))
                content = content_display_text(said)
                turn = event.get("turn_index")
                if content:
                    turn = turn if isinstance(turn, int) else None
                    pending_id = data.get("pending_id")
                    by = data.get(WRITTEN_BY) or None
                    view.render("user_message", content, pending_id, turn, by, quote)
                for url, name in images_of(data.get("content")):
                    view.render("image", url, name)
                for url, name in files_of(data.get("content")):
                    view.render("given", url, name)
            case "text" | "text_chunk":
                view.went_on()
                self.text.append(str(data.get("content", "") or ""))
                turn, branch = data.get("turn_index"), data.get("branch_id")
                if isinstance(turn, int) and isinstance(branch, int):
                    self.turn = (turn, branch)
            case "processing_end":
                self.flush_text()
                if self.began is not None and self.last is not None:
                    view.render("turn_took", self.last - self.began)
                self.began = None
            case "widget" if _is_line(data):
                self.flush_text()
                view.render("line", data["spec"])
            case "widget":
                self.remember_question(data)
            case "widget_close" if data.get("action_id") == NO:
                if title := self.asked.pop(str(data.get("widget_id")), ""):
                    self.flush_text()
                    answer = said_answer({}, NO, dict(data.get("values") or {}))
                    view.render("notice", f"{title} · {answer}", "muted", None)
            case "tool_call":
                self.flush_text()
                view.went_on()
                name = str(data.get("name", ""))
                call_id = str(data.get("call_id", ""))
                args = data.get("args")
                self.calls[call_id] = (name, args_preview(name, args), args)
                self.called[call_id] = event.get("ts")
            case "tool_result":
                call_id = str(data.get("call_id", ""))
                name, detail, args = self.calls.pop(
                    call_id, (str(data.get("name", "")), "", None)
                )
                ending = ending_of(call_id, data)
                raw = data.get("output", "") or ""
                # a tool that returned parts (pictures, files) keeps them as a list
                parts = raw if isinstance(raw, list) else data.get("result")
                output = (
                    content_display_text(raw) if isinstance(raw, list) else str(raw)
                )
                view.render("tool_start", call_id, name, detail, False)
                took = _between(self.called.pop(call_id, None), event.get("ts"))
                ended = (name, output, ending.error, took, args, ending.state)
                view.render("tool_end", call_id, *ended, *_user_of(data))
                for media, url, label in media_of(parts):
                    if media == "image":
                        view.render("image", url, label)
                    else:
                        view.render("media", url, label, media)
            case "subagent_call":
                self.flush_text()
                job_id = str(data.get("job_id", ""))
                task = one_line(data.get("task", ""), 70)
                self.subagents[job_id] = (str(data.get("name", "")), task)
                self.called[job_id] = event.get("ts")
            case "subagent_result":
                job_id = str(data.get("job_id", ""))
                name = str(data.get("name", ""))
                view.render(
                    "subagent_start",
                    job_id,
                    name,
                    self.subagents.pop(job_id, ("", ""))[1],
                    False,
                )
                error = said_subagent_error(ending_of(job_id, data).error)
                view.render(
                    "subagent_end",
                    job_id,
                    name,
                    str(data.get("output", "") or ""),
                    error,
                    child_stats(data),
                    *_user_of(data),
                )
            case "token_usage":
                usage.add(data)
            case "session_info":
                usage.take_sizes(data)
                usage.model = model_shown(data) or usage.model
            case "trigger_fired" if data.get("channel"):
                self.flush_text()
                view.render("inbound", inbound_of(data))
            case "trigger_fired":
                self.flush_text()
                view.render(
                    "notice", trigger_line(data), "attention", None, whole_of(data)
                )
            case "activity:interrupt" if data.get("stopped_by"):
                self.flush_text()
                self.stopped = stop_line(data)
            case "activity:drive_turn":
                self.flush_text()
                view.render(
                    "notice", drive_line(data), "attention", None, whole_of(data)
                )
            case "activity:page_message":
                self.flush_text()
                view.render(
                    "notice", page_line(data), "attention", None, whole_of(data)
                )
            case "activity:wire_inbound":
                self.flush_text()
                view.render("inbound", inbound_of(data))
            case "background_result":
                self.flush_text()
                view.render("notice", delivered_line(data), "accent", None)
            case "file_note":
                self.flush_text()
                if data.get("kind") == ANSWERING:
                    view.render("open_question", file_note_line(data))
                else:
                    line, tone = file_note_line(data), note_tone(data)
                    lacks = data.get("kind") == NEEDS_CONVERTER
                    view.usage.lacks_converter |= lacks
                    view.render("notice", line, tone, None)
            case "processing_error":
                self.flush_text()
                kind = data.get("error_type") or say("Error")
                said = said_error(
                    kind,
                    str(data.get("error", "")),
                    "/setup",
                    data.get("returns_at"),
                    data.get("refusal"),
                    stop_parts=data.get("stop_parts"),
                    onward="alt+m",
                )
                view.more = bool((data.get("stop_parts") or {}).get("more"))
                view.render("error", headed(*said))
            case "compact_complete":
                round_num = int(data.get("round", 0) or 0)
                by = compacted_how(data)
                self.compacted.append((round_num, shown_summary(data), "", by))
                self.count_compaction(data)
                if not self.text and not self.reply_open:
                    self.flush_text()
            case "compact_skipped":
                self.count_compaction(data)
            case "activity:command_result" if data.get("detail"):
                self.flush_text(goes_on=True)
                said = str(data["detail"])
                view.aside("markdown_notice", str(data.get("command")), said, False)
            case "activity:btw_started":
                if asked := str(data.get("detail") or ""):
                    self.flush_text(goes_on=True)
                    tell_started(view, asked, data)
                else:
                    side_goes_on(view, data)
            case "activity:btw_result":
                self.flush_text(goes_on=True)
                tell_ended(view, str(data.get("detail") or ""), data)
            case "activity:command_error":
                self.flush_text(goes_on=True)
                said = said_reason(str(data.get("detail") or ""))
                view.aside("error", f"{data.get('command')}: {said}")
            case "context_cleared":
                self.flush_text()
                view.render("notice", cleared_line(data), "accent", None)
                usage.last_prompt = 0

    def _time(self, kind: str, event: dict) -> None:
        """Take over when it happened."""
        at = event.get("ts")
        if not isinstance(at, (int, float)) or event.get("_synthetic_resume"):
            return
        if kind in SPOKEN_KINDS:
            self.view.render("at", self.last, at)
        if kind in _GOES_ON:
            self.last = max(at, self.last or at)
        elif kind == "processing_start":
            self.began = at

    def _is_of_this_turn(self, call_id: str) -> bool:
        """Whether the call was made since the last turn began."""
        at = self.called.get(call_id)
        return at is None or self.began is None or at >= self.began

    def _end_lost(self) -> None:
        """Draw the calls of the turn before that have no end."""
        tools = [call_id for call_id in self.calls if call_id in self.lost]
        runs = [job_id for job_id in self.subagents if job_id in self.lost]
        if tools or runs:
            self.flush_text()
        for call_id in tools:
            self._end_tool(call_id)
        for job_id in runs:
            self._end_subagent(job_id)

    def _end_tool(self, call_id: str) -> None:
        name, detail, _args = self.calls.pop(call_id)
        self.view.render("tool_start", call_id, name, detail, False)
        why = say("no result recorded")
        self.view.render("tool_end", call_id, name, "", why, 0.0)

    def _end_subagent(self, job_id: str) -> None:
        name, task = self.subagents.pop(job_id)
        self.view.render("subagent_start", job_id, name, task, False)
        why = say("no result recorded")
        self.view.render("subagent_end", job_id, name, "", why, "")

    def finish(
        self,
        running: bool = False,
        later: Collection[str] = (),
        background: Collection[str] = (),
    ) -> None:
        """Close what is open; the calls in ``later`` stand where they ended."""
        view = self.view
        self.flush_text(running)
        if not running:
            view.render("inbound_end")
        for call_id, (name, detail, args) in list(self.calls.items()):
            if call_id in later:
                continue
            beside = call_id in background
            if beside or (running and self._is_of_this_turn(call_id)):
                began = self.called.get(call_id)
                view.render("tool_runs", call_id, name, detail, beside, began, args)
                continue
            self._end_tool(call_id)
        for job_id, (name, task) in list(self.subagents.items()):
            if job_id in later:
                continue
            beside = job_id in background
            if beside or (running and self._is_of_this_turn(job_id)):
                began = self.called.get(job_id)
                view.render("subagent_runs", job_id, name, task, beside, began)
                continue
            self._end_subagent(job_id)
        self.calls.clear()
        self.subagents.clear()
        self._tell_stop()
        self.view.render("at", self.last, None)
        self.view.render("turn_since", self.began if running else None)
