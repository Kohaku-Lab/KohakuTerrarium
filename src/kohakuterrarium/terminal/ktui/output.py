"""KT output module that feeds one creature's events to ktui.

Each creature attached to the shell gets one :class:`KtuiOutput` as its default output. Chat
events become :class:`CreatureView` calls; interactive events (``confirm``, ``ask_text``,
``selection``, replyable ``card``) go to the shell's shared :class:`Interactions` queue with the
router that waits for their reply. Assistant text goes through ``ui.reply``, which draws
``<ui>`` blocks; the class reports the ``kt.ui`` renderer so the model is taught them.
"""

import time
from collections.abc import Collection
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.command_words.turn_error import (
    said_error,
    said_subagent_error,
)
from kohakuterrarium.terminal.ktui.remote.absence import absence_of
from kohakuterrarium.terminal.ktui.asked.card import REPLACED
from kohakuterrarium.terminal.ktui.view.calls.call_ends import plain_end
from kohakuterrarium.terminal.ktui.view.drawn import JOB_ENDS, Call, Recorded
from kohakuterrarium.builtins.outputs.file_note import file_note_line, note_tone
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
    parse_detail,
    skipped_line,
    stop_line,
    trigger_line,
    whole_of,
)
from kohakuterrarium.terminal.ktui.history.replay import draw, replay
from kohakuterrarium.terminal.ktui.history.beside import tell_ended, tell_started
from kohakuterrarium.terminal.ktui.history.spent import CHILD_KINDS, Usage, child_stats
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    files_of,
    images_of,
    media_of,
)
from kohakuterrarium.terminal.ktui.history.turns import (
    RESUME_TURNS,
    Part,
    in_background,
    is_open,
    part_of,
    shown_branches,
)
from kohakuterrarium.terminal.ktui.view.view import CreatureView
from kohakuterrarium.terminal.ktui.view.inbound import inbound_of
from kohakuterrarium.terminal.ktui.view.state import Job
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.compact.shown import shown_summary
from kohakuterrarium.core.given.carried import carried
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.token_ledger import token_snapshot
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.widgets.legacy import (
    LEGACY_KINDS,
    render_widget_as_legacy,
)
from kohakuterrarium.session.pearls.record import PAGE_RENDERER
from kohakuterrarium.core.conversation.file_note import NEEDS_CONVERTER
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.steps.typed import line_without_typed
from kohakuterrarium.utils.wording.answered import split_answered

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# How a call ended, by its final state; other states go by whether there is an error.
ENDED = {
    "interrupted": "interrupted",
    "cancelled": "interrupted",
    "not_started": "not_started",
}
INTERACTIVE = {"confirm", "ask_text", "selection"}
LEVEL_TONE = {"error": "error", "warning": "warning", "success": "success"}
# why a question left the screen without an answer given here
CLOSE_WORDS = {
    "timeout": "timed out",
    "cancelled": "cancelled",
    "replaced": REPLACED,
    "settled": "answered in the conversation",
}


class KtuiOutput(BaseOutputModule):
    """The default output of one creature while ktui runs."""

    # A person at this output can answer questions.
    supports_interactive: bool = True

    def __init__(self, shell: "KtuiShell", view: CreatureView, agent: Any = None):
        super().__init__()
        self.shell = shell
        self.view = view
        self.agent = agent
        self._router: Any = None
        # messages that wait for a turn in a server, by their id, and the ids of those shown
        self._held: dict[str, Any] = {}
        self._shown: set[str] = set()
        # what it passed on by wire and another machine had not got at last
        self._outputs_waiting: list[dict] = []
        # whether it said something in this turn
        self._wrote = False

    # -- base contract --------------------------------------------------

    def ui_renderers(self) -> dict[str, int]:
        """``kt.ui`` (inline ``<ui>`` blocks, drawn by ``ui``); no ``kt.app``: ktui runs
        no HTML apps, so the model is not offered pages or ``html`` blocks."""
        return {"kt.ui": 1}

    async def write(self, content: str) -> None:
        if content:
            self.view.render("text", content)

    async def write_stream(self, chunk: str) -> None:
        if chunk:
            self._wrote = True
            self.view.went_on()
            self.view.render("text", chunk)

    async def catch_up(self, text: str) -> None:
        """The reply being written, from its beginning, as a server sends it on connecting."""
        await self.write_stream(self.view.drawn.beyond(text))

    async def on_rerun(self, turn: int) -> None:
        """Another client has ``turn``, which is drawn here, answered again."""
        entries = self.shell.entries.values()
        entry = next((e for e in entries if e.output is self), None)
        if entry is not None:
            await self.shell.messages.rerun_elsewhere(entry, turn)

    async def on_processing_start(self) -> None:
        on_the_way = getattr(self.agent, "on_the_way", frozenset())
        self._take_held(self._held.keys() - self.view.waiting_ids - on_the_way)
        self.view.processing, self._wrote = True, False
        self.view.turn_began = time.monotonic()
        self.view.turn_starts()
        self.view.render("status_on")
        self.shell.refresh()

    async def on_processing_end(self) -> None:
        self.view.processing = False
        self.view.render("status_off")
        # direct calls finish inside the turn, so a cell still open now never will
        self.view.render("close_open", say("no result"))
        self.view.turn_ends()
        self.shell.refresh()
        self.shell.turn_finished(self.view, self._wrote)

    def on_away(self) -> None:
        """The machine of the creature left: its turn is neither shown running nor ended."""
        self.view.processing = False
        self.view.render("status_off")

    async def on_widget(self, event: OutputEvent) -> None:
        """kt.ui widgets a tool opened are drawn by ``tool_widgets``; the legacy kinds (cards,
        questions, selections) come back through ``emit`` as their original events."""
        if self.shell.tool_widgets.handles(event):
            self.shell.tool_widgets.handle(event, self._router, self.view.ui, self)
            self.shell.refresh()
            return
        if event.payload.get("renderer") == PAGE_RENDERER:
            # the call that made it says where it is
            return
        if event.type == "widget" and event.update_target:
            if event.payload.get("left_open"):
                self.shell.interactions.goes_on(event.update_target)
                return
        said = (event.payload.get("state") or {}).get("said")
        if event.type == "widget_state" and said:
            self.shell.interactions.remarked(str(event.update_target), said)
            return
        await render_widget_as_legacy(self, event)

    def on_widget_close(self, event: OutputEvent) -> None:
        """A legacy widget closed with no legacy event; the payload says why."""
        question, close = event.update_target or event.id, event.payload
        own = False
        if said_as := str(close.get("input_id") or ""):
            own = self.view.is_queued(said_as)
            self._held.pop(said_as, None)
            self._shown.add(said_as)
            self.view.unqueue(said_as)
        if close.get("reason") == "replied" and close.get("action_id"):
            self.shell.interactions.answered(
                question,
                str(close["action_id"]),
                dict(close.get("values") or {}),
                own=own,
            )
            return
        self.shell.interactions.supersede(
            question,
            CLOSE_WORDS.get(str(close.get("reason")), say("answered elsewhere")),
        )

    def on_supersede(self, event_id: str | None) -> None:
        """A question another client settled."""
        self.shell.interactions.supersede(event_id)

    def hold(self, pending_id: str, content: Any) -> None:
        """A message for a creature at work: it stands in the queue until a turn takes it."""
        if pending_id in self._shown:
            return
        self._held[pending_id] = content
        beside = carried(content)
        text = beside.get("text", content_display_text(content))
        files, quote = len(beside.get("files", ())), beside.get("quote")
        self.view.queue(pending_id, text, files, quote)
        self.shell.refresh()

    def _waits(self, waiting: list[dict]) -> None:
        """What waits in the creature's queue now: of the held ones, those that stood there
        and do no more were taken."""
        before, now = self.view.waiting_ids, {str(w.get("id", "")) for w in waiting}
        self._take_held(before - now)
        self.view.wait_for(waiting)
        self.shell.refresh()

    def _take_held(self, taken: Collection[str]) -> None:
        for pending_id in [one for one in self._held if one in taken]:
            content = self._held.pop(pending_id)
            # else it was taken back
            if self.view.is_queued(pending_id):
                self._user_said(content, pending_id)

    def _user_said(
        self, content: Any, pending_id: str | None = None, turn: int | None = None
    ) -> None:
        """Draws a message once, whichever event tells of it first."""
        if pending_id:
            self._held.pop(pending_id, None)
            if pending_id in self._shown:
                return
            self._shown.add(pending_id)
        quote, said = split_answered(content)
        text = content_display_text(said)
        self.view.render("user_message", text, pending_id, turn, None, quote)
        for url, name in images_of(content):
            self.view.render("image", url, name)
        for url, name in files_of(content):
            self.view.render("given", url, name)

    async def on_user_input(self, text: str) -> None:
        self.view.render("user_message", text, None)

    async def on_resume(self, events: list[dict]) -> None:
        with self.shell.app.batch():
            replay(
                self.view,
                events,
                branch_view=shown_branches(self.agent),
                last_turns=RESUME_TURNS,
                running=is_open(self.agent),
                background=in_background(self.agent, self.view.jobs),
            )
        self.follow_machine()
        self._count_unshown()
        self.shell.refresh()

    def show_open(self) -> None:
        """What the creature asked the user before this ktui looked."""
        held = getattr(self.agent, "session_store", None)
        if (questions := getattr(held, "questions", None)) is None:
            questions = self.agent.output_router.widgets.questions.open_events()
        read_at = getattr(held, "questions_at", None)
        answered = getattr(held, "answered", ())
        questions = [one for one in questions if one.id not in answered]
        self.shell.interactions.answered_already(self.view, answered)
        self.shell.interactions.hold(self.view, self._router, questions, read_at)

    def on_saved(self, part: Part) -> None:
        """Draws the last turns of a session that was resumed."""
        beside = in_background(self.agent, self.view.jobs)
        with self.shell.app.batch():
            draw(self.view, part, True, is_open(self.agent), beside)
        self.follow_machine()
        self._count_unshown()
        self.shell.refresh()

    def _count_unshown(self) -> None:
        """The agent's own totals, which hold the versions of a turn that are not shown too."""
        totals = token_snapshot(self.agent)["token_usage"]
        if totals["total"]:
            self.view.usage.start_from(totals)

    def _keep_children(self, before: Usage) -> None:
        """What running sub-agents used so far, which no history has yet."""
        for child in before.children.values():
            self.view.usage.report(child)

    async def on_rejoin(self, events: list[dict]) -> bool:
        """The history read again after the link was gone: draws what is new. True when
        all of it was drawn, since the transcript showed something else."""
        view, running = self.view, is_open(self.agent)
        before = view.usage
        known = {
            "model": before.model,
            "max_context": before.max_context,
            "context_limit": before.context_limit,
            "last_prompt": before.last_prompt,
            "given": before.given,
            "lacks_converter": before.lacks_converter,
        }
        recorded = Recorded(Usage(**known))
        store = getattr(self.agent, "session_store", None)
        how = {
            "branches": shown_branches(self.agent),
            "unread": getattr(store, "unread", False),
        }
        beside = in_background(self.agent, view.jobs)
        draw(recorded, part_of(events, **how), running=running, background=beside)
        if not view.drawn.said or view.shows_other_versions(recorded):
            new = None
        else:
            new = view.drawn.missing(recorded.calls, running)
        for method, args in recorded.calls:
            if method == "user_message" and args[1]:
                self._held.pop(args[1], None)
                self._shown.add(args[1])
        if new is None:
            view.usage = Usage(**known)
            with self.shell.app.batch():
                view.reset(self.shell.chrome.chatting)
                view.jobs = {i: job for i, job in view.jobs.items() if job.by_user}
                self.on_saved(part_of(events, turns=RESUME_TURNS, **how))
            self._keep_children(before)
            self._questions(events)
            self.show_open()
            return True
        view.versions = recorded.versions
        for method, args in new:
            view.render(method, *args)
        view.usage = recorded.usage
        if recorded.more or view.more is True:
            view.more = recorded.more
        self._count_unshown()
        self._keep_children(before)
        self._ended_meanwhile(recorded.calls)
        for job_id in beside & view.jobs.keys():
            self._to_background(job_id)
        self.follow_machine()
        self._questions(events)
        self.show_open()
        self.shell.refresh()
        return False

    def follow_machine(self) -> None:
        """The creature's calls stand still while its machine is away."""
        view, away = self.view, absence_of(self.agent)
        machine, since = (away.machine, away.since) if away else ("", 0.0)
        for job in view.jobs.values():
            if job.away != machine:
                job.leaves(machine, since)
                view.tell_wait(job)

    def _outputs_wait(self, outputs: list[dict]) -> None:
        """Says once of each output for another machine that it has not arrived."""
        before, self._outputs_waiting = self._outputs_waiting, outputs
        machines = dict.fromkeys(one["machine"] for one in outputs if one not in before)
        if where := ", ".join(filter(None, machines)):
            line = say(
                "not on {where} yet: the message arrives there once it is back",
                where=where,
            )
            self.view.render("notice", line, "muted", None)
        if "" in machines:
            line = say("the team is just coming back: the message arrives with it")
            self.view.render("notice", line, "muted", None)

    def _ended_meanwhile(self, calls: list[Call]) -> None:
        """Ends the jobs that the recorded ``calls`` have an end of, and what waited for
        them goes on."""
        view = self.view
        ended = {args[0]: args[3] for method, args in calls if method in JOB_ENDS}
        for job_id in ended.keys() & view.jobs.keys():
            view.end_job(job_id, "error" if ended[job_id] else "ok")
        for job in view.jobs.values():
            if job.holder in ended:
                job.now(waiting_for="", holder="")
                view.tell_wait(job)

    def _questions(self, events: list[dict]) -> None:
        """What was asked while the link was away is asked here, and what was answered or
        given up meanwhile no more."""
        asked: dict[str, dict] = {}
        for event in events:
            data = event.get("data") if isinstance(event.get("data"), dict) else event
            question = str(data.get("widget_id"))
            if event.get("type") == "widget_close":
                asked.pop(question, None)
                close = OutputEvent(
                    type="widget_close", update_target=question, payload=data
                )
                self.on_widget_close(close)
            elif event.get("type") == "widget" and data.get("interactive"):
                asked[question] = {**data, "asked_at": event.get("ts")}
        held = getattr(self.agent, "session_store", None)
        answered = getattr(held, "answered", ())
        for question, data in asked.items():
            kind = LEGACY_KINDS.get(str(data.get("renderer")))
            given = question in answered or self.shell.interactions.sent(question)
            if kind is not None and not given:
                ask = OutputEvent(
                    type=kind,
                    id=question,
                    interactive=True,
                    payload={
                        "asked_at": data["asked_at"],
                        **(data.get("spec") or {}),
                    },
                )
                self.shell.spawn(self.emit(ask))

    def on_assistant_image(self, url: str, **meta: Any) -> None:
        name = str(meta.get("source_name") or meta.get("name") or "")
        self.view.render("image", url, name)
        self.shell.refresh()

    async def emit(self, event: OutputEvent) -> None:
        payload = event.payload or {}
        match event.type:
            case "user_input":
                turn = payload.get("turn_index")
                turn = turn if isinstance(turn, int) else None
                self._user_said(event.content, payload.get("pending_id"), turn)
                self.shell.refresh()
            case kind if kind in INTERACTIVE:
                self.shell.interactions.add(event, self._router, self.view)
            case "card" if event.interactive and _replyable(payload):
                self.shell.interactions.add(event, self._router, self.view)
            case "card":
                self.view.render("card", payload.get("title", ""), _card_body(payload))
            case "progress":
                self._progress(event, payload)
            case "notification":
                level = payload.get("level", "info")
                self.shell.app.notify(
                    one_line(payload.get("text", ""), 120),
                    LEVEL_TONE.get(level, "info"),
                )
            case "tool_args_progress":
                # a long tool call being written: the status line says which and how far
                self.view.render(
                    "args_progress",
                    str(payload.get("name", "") or "tool"),
                    int(payload.get("chars", 0) or 0),
                )
            case "ui_supersede":
                self.shell.interactions.supersede(payload.get("event_id") or event.id)
            case _:
                await super().emit(event)

    def on_activity(self, activity_type: str, detail: str) -> None:
        self.on_activity_with_metadata(activity_type, detail, {})

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        try:
            self._activity(activity_type, detail or "", metadata or {})
        except Exception as exc:  # a rendering bug must never break the agent
            logger.warning(
                "ktui activity render failed",
                activity=activity_type,
                error=str(exc),
                exc_info=True,
            )

    # -- activity -------------------------------------------------------

    def _activity(self, kind: str, detail: str, md: dict) -> None:
        view = self.view
        name, rest = parse_detail(detail)
        if kind.startswith("subagent"):
            # KT labels a sub-agent's job "agent_<its name>"
            name = name.removeprefix("agent_")
        job_id = str(md.get("job_id", "") or name)
        if kind in CHILD_KINDS:
            view.usage.report(md)
        match kind:
            case "tool_start":
                self._job_start(
                    job_id,
                    name,
                    "tool",
                    args_preview(name, md.get("args"), view.room(name)),
                    md,
                )
            case "tool_done" | "tool_error":
                error = str(md.get("error") or rest) if kind == "tool_error" else ""
                printed = md.get("output", md.get("output_preview"))
                output = str(rest if printed is None and not error else printed or "")
                failed = "interrupted" if plain_end(error) else "error"
                status = ENDED.get(md.get("final_state"), failed if error else "ok")
                job = view.end_job(job_id, status, output)
                args = job.args if job is not None else None
                ended = (name, output, error, _took(job), args, status)
                view.render("tool_end", job_id, *ended)
                for media, url, label in media_of(md.get("result")):
                    if media == "image":
                        view.render("image", url, label)
                    else:
                        view.render("media", url, label, media)
            case "subagent_start":
                self._job_start(job_id, name, "subagent", str(md.get("task", rest)), md)
            case "subagent_done" | "subagent_error":
                error = ""
                if kind == "subagent_error":
                    error = said_subagent_error(str(md.get("error") or rest))
                view.end_job(job_id, "error" if error else "ok")
                result = str(md.get("result", rest) or "")
                view.traces.end(job_id, result, error, child_stats(md))
                view.render(
                    "subagent_end", job_id, name, result, error, child_stats(md)
                )
            case s if s.startswith("subagent_tool_"):
                activity = s.removeprefix("subagent_tool_")
                tool = str(md.get("tool", ""))
                room = view.room(f"  {tool}")
                told = md.get("detail", rest)
                if activity == "start":
                    told = line_without_typed(tool, told)
                sub_detail = args_preview(tool, md.get("args"), room) or one_line(
                    told, room
                )
                step = (job_id, activity, tool, sub_detail, str(md.get("call") or ""))
                view.traces.tool(*step)
                view.render("subagent_tool", *step)
            case "job_cancelled":
                # KT follows up with tool_error / subagent_error; the view drops those
                job = view.end_job(job_id, "interrupted")
                label = md.get("job_name") or (job.name if job else job_id)
                kind = job.kind if job else "tool"
                view.traces.cancelled(job_id)
                view.render("cancelled", job_id, str(label), kind, _took(job))
            case "task_promoted":
                if job_id in view.jobs:
                    self._to_background(job_id)
                else:
                    view.render("promote", job_id, name or job_id)
            case "tool_waiting":
                job = view.jobs.get(job_id)
                if job is not None:
                    holder = str(md.get("waiting_for") or "")
                    job.now(waiting_for=_waited_for(md), holder=holder)
                    view.tell_wait(job)
            case "background_result":
                delivered = md.get("jobs") or [{"job_id": job_id}]
                for entry in delivered:
                    view.end_job(str(entry.get("job_id", "")), "ok")
                view.render("notice", delivered_line(md), "accent", None)
            case "token_usage":
                self._usage(md)
            case "event_queue":
                self._waits(md.get("waiting") or [])
            case "session_info":
                if "waiting" in md:
                    self._waits(md["waiting"] or [])
                if "outage" in md:
                    view.render("outage", md["outage"])
                if "silence" in md:
                    view.render("silence", md["silence"])
                self._outputs_wait(md.get("output_waits") or [])
                view.usage.model = model_shown(md) or view.usage.model
                view.usage.take_sizes(md)
            case "service_outage":
                view.render("outage", md["outage"])
            case "service_silence":
                view.render("silence", md["silence"])
            case "output_waits":
                self._outputs_wait(md["outputs"])
            case "compact_start":
                view.render("compact_start", int(md.get("round", 0) or 0))
            case "compact_complete" | "compact_skipped":
                skipped = ""
                if kind == "compact_skipped":
                    skipped = skipped_line(md, detail)
                view.render(
                    "compact_end",
                    int(md.get("round", 0) or 0),
                    shown_summary(md),
                    skipped,
                    compacted_how(md),
                )
                if "prompt_tokens" in md:
                    view.usage.add_beside(md)
            case "context_cleared":
                view.render("notice", cleared_line(md), "accent", None)
                view.usage.last_prompt = 0
            case "wire_inbound":
                view.render("inbound", inbound_of(md))
            case "trigger_fired" if md.get("channel"):
                view.render("inbound", inbound_of(md))
            case "trigger_fired":
                view.render(
                    "notice", trigger_line(md, name), "attention", None, whole_of(md)
                )
            case "page_message":
                view.render("notice", page_line(md), "attention", None, whole_of(md))
            case "drive_turn":
                view.render("notice", drive_line(md), "attention", None, whole_of(md))
            case "file_note":
                note = md.get("note") or {}
                line = file_note_line(note) if note else detail
                view.usage.lacks_converter |= note.get("kind") == NEEDS_CONVERTER
                view.render("notice", line, note_tone(note), None)
            case "session_saved":
                view.render(
                    "notice", say("This session is saved again."), "muted", None
                )
            case "processing_error":
                kind = md.get("error_type") or say("Error")
                said = said_error(
                    kind,
                    str(md.get("error", rest)),
                    "/setup",
                    md.get("returns_at"),
                    md.get("refusal"),
                    stop_parts=md.get("stop_parts"),
                    onward="alt+m",
                )
                view.more = bool((md.get("stop_parts") or {}).get("more"))
                view.render("error", headed(*said))
            case "interrupt":
                view.traces.interrupted()
                by_user = md.get("stopped_by")
                why = say("Stopped by you.") if by_user else say("interrupted")
                view.render("close_open", why)
                view.render("notice", stop_line(md), "attention", None)
            case "command_result" | "command_error" if not view.takes_answer(
                md.get("answer_id")
            ):
                pass
            case "command_result":
                said = str(md.get("answer") or detail)
                view.aside("markdown_notice", f"/{_command(md)}", said, False)
            case "command_error":
                said = str(md.get("answer") or detail)
                view.aside("error", f"/{_command(md)}: {said}")
            case "btw_started":
                tell_started(view, detail, md)
            case "btw_result":
                tell_ended(view, detail, md)
            case "widget":
                view.render("notice", one_line(detail, 160), "muted", None)
            case "user_input_injected":
                self._user_said(md.get("content", ""), md.get("pending_id"))
            case "model_recovery":
                view.render(
                    "notice",
                    say("model recovered · {detail}", detail=one_line(detail, 90)),
                    "attention",
                    None,
                )
            case _:
                logger.debug("ktui ignores activity", activity=kind)
        self.shell.refresh()

    def _job_start(
        self, job_id: str, name: str, kind: str, detail: str, md: dict
    ) -> None:
        background = bool(md.get("background", False))
        self.view.jobs[job_id] = Job(
            job_id, name, kind, detail, background, args=md.get("args")
        )
        if kind == "subagent":
            self.view.traces.start(job_id, name, detail, background)
        method = "tool_start" if kind == "tool" else "subagent_start"
        self.view.went_on()
        self.view.render(method, job_id, name, detail, background)

    def _to_background(self, job_id: str) -> None:
        """A listed job outlives the turn from now on."""
        job = self.view.jobs[job_id]
        if not job.background:
            job.background = True
            self.view.traces.promoted(job_id)
            self.view.render("promote", job_id, job.name)

    def _usage(self, md: dict) -> None:
        self.view.usage.add(md)

    def _progress(self, event: OutputEvent, payload: dict) -> None:
        key = str(event.update_target or event.id or payload.get("label", "progress"))
        done = bool(payload.get("complete", False))
        value = None if payload.get("indeterminate") else payload.get("value")
        label = str(payload.get("label", "progress"))
        self.view.render("progress_update", key, label, value, payload.get("max"), done)


def _replyable(payload: dict) -> bool:
    return any(a.get("style") != "link" for a in payload.get("actions") or [])


def _card_body(payload: dict) -> str:
    body = str(payload.get("body") or payload.get("text") or "")
    links = [a for a in payload.get("actions") or [] if a.get("url")]
    for link in links:
        body += f"\n\n[{link.get('label', link['url'])}]({link['url']})"
    return body


def _waited_for(md: dict) -> str:
    """``bash npm run build``: the job another one waits for, or a machine."""
    job_id = str(md.get("waiting_for") or "")
    if not job_id:
        return ""
    is_machine = job_id.startswith("machine:")
    label = md["waiting_for_tool"] if is_machine else make_job_label(job_id)[0]
    return one_line(f"{label} {md.get('waiting_for_about') or ''}".strip(), 70)


def _took(job: Job | None) -> float:
    return job.took() if job is not None else 0.0


def _command(md: dict) -> str:
    raw = str(md.get("command", "") or "").strip().lstrip("/")
    return raw.split(None, 1)[0] if raw else "command"
