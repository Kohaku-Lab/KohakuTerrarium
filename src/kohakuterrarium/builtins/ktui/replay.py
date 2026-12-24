"""Session resume for ktui: recorded events drawn through a :class:`CreatureView`.

Only the live branch is shown (after a regenerate or an edit), text of one turn becomes one
assistant message, and tool calls wait for their results so each lands as one sealed cell.
Token usage and the context limit are restored too.
"""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.command_words.turn_error import said_error
from kohakuterrarium.builtins.ktui.file_note import file_note_line
from kohakuterrarium.builtins.ktui.format import (
    args_preview,
    delivered_line,
    model_shown,
    one_line,
    page_line,
    trigger_line,
    written_by,
)
from kohakuterrarium.builtins.ktui.spent import CHILD_KINDS, child_stats
from kohakuterrarium.builtins.ktui.tool_bodies import images_of, media_of
from kohakuterrarium.builtins.ktui.ui.tool_widgets import RENDERER
from kohakuterrarium.builtins.ktui.view_inbound import inbound_of
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.core.compact.shown import COMPACTION_ENDS, shown_summary
from kohakuterrarium.core.conversation.continuation import selected_branch_view
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.file_note import ANSWERING, CUT_OFF, notes_at_their_turn
from kohakuterrarium.session.history.replay import (
    collect_branch_metadata,
    dedupe_adjacent_duplicate_events,
    select_live_event_ids,
)

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.view import CreatureView


def shown_branches(agent: Any) -> dict[int, int]:
    """The version chosen per turn: a remote proxy's own copy, else the agent's."""
    remote = getattr(agent, "_branch_view", None)
    return dict(selected_branch_view(agent) if remote is None else remote)


def replay(
    view: "CreatureView",
    events: list[dict],
    branch_view: dict[int, int] | None = None,
    until: tuple[int, bool] | None = None,
    dividers: bool = True,
    last_turns: int | None = None,
    running: bool = False,
) -> None:
    """Draws ``events`` (as stored by the session) into ``view``: the branches of
    ``branch_view`` (the latest of every turn without one). ``until`` = (turn, keep its
    messages) stops at that turn: an edit redraws up to the message it replaces, a retry up to
    and with the message it answers again and those that joined it. ``running``: the last turn
    goes on, so its reply and its calls stay open. ``dividers`` frame what was said, if
    anything was."""
    if not events:
        return
    dividers = dividers and any(event.get("type") in SAID_KINDS for event in events)
    events = dedupe_adjacent_duplicate_events(events)
    live = select_live_event_ids(events, branch_view=branch_view)
    view.versions = _versions(events, branch_view)
    state = _Replay(view)
    if dividers:
        view.render("divider", say("resumed session"))
    events = [
        e
        for e in events
        if not (isinstance(e.get("event_id"), int) and e["event_id"] not in live)
    ]
    events = notes_at_their_turn(events, branch_view)
    if until is not None:
        events = _up_to(events, *until)
    # a long history starts with its last turns; the older ones load on demand
    starts = [i for i, e in enumerate(events) if (e.get("type") or "") in USER_KINDS]
    if last_turns is not None and len(starts) > last_turns:
        cut = starts[len(starts) - last_turns]
        for event in events[:cut]:
            if (event.get("type") or "") in ("token_usage", "session_info"):
                state.handle(event)
            elif event.get("type") in COMPACTION_ENDS:
                state.count_compaction(event)
            elif event.get("type") in CHILD_KINDS:
                view.usage.report(event)
        view.render("older", len(starts) - last_turns)
        events = events[cut:]
    for event in events:
        state.handle(event)
    if dividers and running:
        # what the creature is writing now stands under it, and grows
        view.render("divider", say("resume complete"))
    state.finish(running)
    if dividers and not running:
        view.render("divider", say("resume complete"))


USER_KINDS = ("user_input", "user_input_injected")
# what the user and others said in a turn
SPOKEN_KINDS = (
    *USER_KINDS,
    "inbound_message",
    "trigger_fired",
    "activity:wire_inbound",
    "activity:page_message",
)
SAID_KINDS = (*SPOKEN_KINDS, "text", "text_chunk")
# a resumed (or redrawn) history shows its last turns; the older ones load on demand
RESUME_TURNS = 40


def _up_to(events: list[dict], last: int, keep_messages: bool) -> list[dict]:
    """The events before turn ``last``, with what was said in it when ``keep_messages``."""
    kept = []
    for event in events:
        turn = event.get("turn_index")
        if isinstance(turn, int) and turn >= last:
            if turn > last or not keep_messages:
                break
            if event.get("type") not in SPOKEN_KINDS:
                continue
        kept.append(event)
    return kept


def _versions(
    events: list[dict], branch_view: dict[int, int] | None
) -> dict[int, tuple[int, int]]:
    """turn → (version shown, versions) for the turns with several branches."""
    out: dict[int, tuple[int, int]] = {}
    for turn, info in collect_branch_metadata(events, branch_view=branch_view).items():
        branches = sorted(info.get("branches") or [])
        if len(branches) < 2:
            continue
        shown = (branch_view or {}).get(turn, info.get("latest_branch") or branches[-1])
        index = branches.index(shown) + 1 if shown in branches else len(branches)
        out[turn] = (index, len(branches))
    return out


def _is_line(widget: dict) -> bool:
    spec = widget.get("spec")
    drawn = widget.get("renderer") == RENDERER and isinstance(spec, dict)
    return drawn and spec.get("layout") == "line"


class _Replay:
    def __init__(self, view: "CreatureView"):
        self.view = view
        self.text: list[str] = []
        # Compactions that ended while that text was written.
        self.compacted: list[tuple[int, str, str, str]] = []
        # the turn and branch of the text being collected: they key its <ui> blocks' state
        self.turn: tuple[int, int] | None = None
        self.calls: dict[str, tuple[str, str, Any]] = {}
        self.subagents: dict[str, str] = {}

    def flush_text(self, goes_on: bool = False) -> None:
        text = "".join(self.text).strip()
        self.text.clear()
        if text:
            self.view.render("reply_turn", self.turn)
            self.view.render("text", text)
            if not goes_on:
                self.view.render("assistant_end")
        compacted, self.compacted = self.compacted, []
        for ended in compacted:
            self.view.render("compact_end", *ended)

    def count_compaction(self, data: dict) -> None:
        """Count the tokens that writing a summary took."""
        if "prompt_tokens" in data:
            self.view.usage.add_beside(data)

    def handle(self, event: dict) -> None:
        event = as_shown(event)
        kind = event.get("type") or event.get("etype") or ""
        data: Any = event.get("data") if isinstance(event.get("data"), dict) else event
        view, usage = self.view, self.view.usage
        if kind in CHILD_KINDS:
            usage.report(data)
        match kind:
            case "user_input" | "user_input_injected":
                self.flush_text()
                content = content_display_text(data.get("content", ""))
                turn = event.get("turn_index")
                if content:
                    turn = turn if isinstance(turn, int) else None
                    pending_id = data.get("pending_id")
                    view.render("user_message", content, pending_id, turn)
                for url, name in images_of(data.get("content")):
                    view.render("image", url, name)
            case "text" | "text_chunk":
                self.text.append(str(data.get("content", "") or ""))
                turn, branch = data.get("turn_index"), data.get("branch_id")
                if isinstance(turn, int) and isinstance(branch, int):
                    self.turn = (turn, branch)
            case "processing_end":
                self.flush_text()
            case "widget" if _is_line(data):
                self.flush_text()
                view.render("line", data["spec"])
            case "tool_call":
                self.flush_text()
                name = str(data.get("name", ""))
                self.calls[str(data.get("call_id", ""))] = (
                    name,
                    args_preview(name, data.get("args")),
                    data.get("args"),
                )
            case "tool_result":
                call_id = str(data.get("call_id", ""))
                name, detail, args = self.calls.pop(
                    call_id, (str(data.get("name", "")), "", None)
                )
                error = data.get("error")
                exit_code = data.get("exit_code", 0)
                raw = data.get("output", "") or ""
                # a tool that returned parts (pictures, files) keeps them as a list
                parts = raw if isinstance(raw, list) else data.get("result")
                output = (
                    content_display_text(raw) if isinstance(raw, list) else str(raw)
                )
                failed = error or exit_code not in (0, None)
                message = (
                    str(error or output or say("exit {code}", code=exit_code))
                    if failed
                    else ""
                )
                view.render("tool_start", call_id, name, detail, False)
                ended = str(data.get("final_state") or "")
                view.render(
                    "tool_end", call_id, name, output, message, 0.0, args, ended
                )
                for media, url, label in media_of(parts):
                    if media == "image":
                        view.render("image", url, label)
                    else:
                        view.render("media", url, label, media)
            case "subagent_call":
                self.flush_text()
                self.subagents[str(data.get("job_id", ""))] = one_line(
                    data.get("task", ""), 70
                )
            case "subagent_result":
                job_id = str(data.get("job_id", ""))
                name = str(data.get("name", ""))
                view.render(
                    "subagent_start",
                    job_id,
                    name,
                    self.subagents.pop(job_id, ""),
                    False,
                )
                error = str(data.get("error") or "")
                view.render(
                    "subagent_end",
                    job_id,
                    name,
                    str(data.get("output", "") or ""),
                    error,
                    child_stats(data),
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
                line = trigger_line(data, str(data.get("trigger_id") or ""))
                view.render("notice", line, "attention", None)
            case "activity:page_message":
                self.flush_text()
                view.render("notice", page_line(data), "attention", None)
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
                    tone = "muted" if data.get("kind") == CUT_OFF else "attention"
                    view.render("notice", file_note_line(data), tone, None)
            case "processing_error":
                self.flush_text()
                kind = data.get("error_type") or say("Error")
                said = said_error(kind, str(data.get("error", "")), "/setup")
                view.render("error", ": ".join(said))
            case "compact_complete":
                round_num = int(data.get("round", 0) or 0)
                by = written_by(data)
                self.compacted.append((round_num, shown_summary(data), "", by))
                self.count_compaction(data)
                if not self.text:
                    self.flush_text()
            case "compact_skipped":
                self.count_compaction(data)

    def finish(self, running: bool = False) -> None:
        self.flush_text(running)
        if not running:
            self.view.render("inbound_end")
        for call_id, (name, detail, _) in self.calls.items():
            view = self.view
            view.render("tool_start", call_id, name, detail, False)
            if not running:
                view.render(
                    "tool_end", call_id, name, "", say("no result recorded"), 0.0
                )
        self.calls.clear()
