"""Resume-history replay helpers: turn grouping and widget construction.

Extracted from ``output.py`` so the TUI output module stays focused on
event routing; these functions are pure building blocks over session
events and Textual widgets.
"""

from dataclasses import dataclass, field

from textual.widgets import Markdown

from kohakuterrarium.builtins.command_words.trigger import trigger_name
from kohakuterrarium.builtins.command_words.turn_error import (
    said_error,
    said_service_error,
    said_subagent_error,
)
from kohakuterrarium.builtins.kt_ui.inline_text import inline_ui_text
from kohakuterrarium.builtins.outputs.file_note import file_note_line
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.textual.tool_args import (
    format_args_detail,
    format_args_preview,
)
from kohakuterrarium.terminal.textual.widgets import (
    CompactSummaryBlock,
    SubAgentBlock,
    SystemNotice,
    ToolBlock,
    TriggerMessage,
    UserMessage,
)
from kohakuterrarium.core.compact.shown import signed_summary, skipped_words
from kohakuterrarium.core.jobs.ending import ending_of
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.session.command_answers import (
    COMMAND_ANSWERS,
    COMMAND_ERROR,
    in_order_given,
)
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    select_live_event_ids,
)
from kohakuterrarium.utils.steps.typed import line_without_typed


def _group_into_turns(events: list[dict]) -> list[dict]:
    """Group events into turns while preserving step order."""
    events = dedupe_adjacent_duplicate_events(events)
    live_ids = select_live_event_ids(events)
    turns: list[dict] = []
    current: dict | None = None

    for evt in map(as_shown, in_order_given(events)):
        etype = evt.get("type", "")
        eid = evt.get("event_id")
        if isinstance(eid, int) and eid not in live_ids:
            continue
        if etype == "user_input":
            if current:
                turns.append(current)
            current = {
                "input_type": "user_input",
                # Web sessions persist multimodal content-part lists; widgets
                # require display text.
                "input": content_display_text(evt.get("content", "")),
                "written_by": evt.get(WRITTEN_BY, ""),
                "steps": [],
            }
        elif etype == "trigger_fired":
            if current:
                turns.append(current)
            ch = evt.get("channel", "")
            sender = evt.get("sender", "")
            current = {
                "input_type": "trigger",
                "input": (
                    f"[{ch}] {sender}"
                    if ch
                    else trigger_name(
                        str(evt.get("trigger_id") or ""),
                        str(evt.get("event_type") or ""),
                    )
                ),
                "trigger_content": content_display_text(evt.get("content", "")),
                "steps": [],
            }
        elif etype in (
            "compact_start",
            "compact_complete",
            "compact_skipped",
            "file_note",
            *COMMAND_ANSWERS,
        ):
            # Written beside the turns: belongs to the nearest active or prior one.
            target = current if current else (turns[-1] if turns else None)
            if target:
                target["steps"].append((etype, evt))
        elif current is not None:
            if etype in ("text", "text_chunk"):
                # Replay treats streamed chunks and complete text identically.
                if current["steps"] and current["steps"][-1][0] == "text":
                    current["steps"][-1] = (
                        "text",
                        current["steps"][-1][1] + evt.get("content", ""),
                    )
                else:
                    current["steps"].append(("text", evt.get("content", "")))
            elif etype in (
                "tool_call",
                "tool_result",
                "subagent_call",
                "subagent_result",
                "subagent_tool",
                "processing_start",
                "processing_end",
                "processing_error",
                "token_usage",
            ):
                current["steps"].append((etype, evt))

    if current:
        turns.append(current)
    return turns


def _iter_all_steps(turns: list[dict]):
    """Yield each step across all turns."""
    for turn in turns:
        for step in turn.get("steps", []):
            yield step


@dataclass
class _Open:
    """The calls and sub-agents whose end the history has not told yet, by job."""

    tools: dict[str, ToolBlock] = field(default_factory=dict)
    subagents: dict[str, SubAgentBlock] = field(default_factory=dict)


def _build_resume_widgets(turns: list[dict]) -> list:
    """Build resume widgets synchronously without mounting them."""
    running = _Open()
    widgets = [one for turn in turns for one in _build_turn_widgets(turn, running)]
    # What ran when the session was last left did not go on.
    for block in running.subagents.values():
        block.mark_interrupted()
    for block in running.tools.values():
        block.mark_error(say("interrupted"))
    return widgets


def _take_tool(tools: dict[str, ToolBlock], call_id: str, name: str):
    """Take out the block of a call; in a history without ids the newest of the tool."""
    if call_id:
        return tools.pop(call_id, None)
    named = [key for key, block in tools.items() if block.tool_name == name]
    return tools.pop(named[-1]) if named else None


def _build_turn_widgets(turn: dict, running: _Open) -> list:
    """The widgets of one turn; ``running`` goes from each turn to the next."""
    widgets: list = []

    # User/trigger message
    if turn["input_type"] == "user_input":
        widgets.append(UserMessage(turn["input"], turn.get("written_by", "")))
    else:
        widgets.append(TriggerMessage(turn["input"], turn.get("trigger_content", "")))

    for step_type, data in turn.get("steps", []):
        if step_type == "text":
            text = data if isinstance(data, str) else str(data)
            if text.strip():
                # Markdown preserves selectable rendered history instead of a stream widget.
                widgets.append(Markdown(inline_ui_text(text)))

        elif step_type == "tool_call":
            raw_name = data.get("name", "tool")
            name = _clean_name(raw_name)
            call_id = data.get("call_id", "")
            args = data.get("args", {})
            block = ToolBlock(
                name,
                format_args_preview(name, args),
                call_id,
                args_detail=format_args_detail(name, args),
            )
            widgets.append(block)
            running.tools[call_id or f"#{id(block)}"] = block

        elif step_type == "tool_result":
            name = _clean_name(data.get("name", "tool"))
            ending = ending_of(data.get("call_id", ""), data)
            output = "" if ending.text.strip() == "OK" else ending.text
            block = _take_tool(running.tools, ending.job_id, name)
            if block is not None and not ending.ok:
                said = said_service_error(ending.error, block.tool_name)
                block.mark_error(said, output)
            elif block is not None:
                block.mark_done(output)

        elif step_type == "subagent_call":
            name = _clean_name(data.get("name", "subagent"))
            job_id = data.get("job_id", "")
            block = SubAgentBlock(name, sa_task=data.get("task", ""), agent_id=job_id)
            running.subagents[job_id] = block
            widgets.append(block)

        elif step_type == "subagent_result":
            block = running.subagents.pop(data.get("job_id", ""), None)
            if block is None:
                continue
            ending = ending_of(data.get("job_id", ""), data)
            if ending.stopped:
                block.mark_interrupted()
            elif not ending.ok:
                block.mark_error(said_subagent_error(ending.error))
            else:
                block.mark_done(
                    output=ending.text,
                    tools_used=data.get("tools_used"),
                    turns=data.get("turns", 0),
                    duration=data.get("duration", 0),
                )

        elif step_type == "subagent_tool":
            block = running.subagents.get(data.get("job_id", ""))
            tool_name, call = data.get("tool_name", ""), data.get("call", "")
            activity = data.get("activity", "")
            if block is None:
                continue
            if activity == "tool_start":
                line = line_without_typed(tool_name, data.get("detail"))
                block.add_tool_line(tool_name, line[:50], call)
            elif activity in ("tool_done", "tool_error"):
                block.update_tool_line(
                    tool_name, error=activity == "tool_error", call=call
                )

        elif step_type == "compact_complete":
            summary = signed_summary(data) if isinstance(data, dict) else ""
            widgets.append(CompactSummaryBlock(summary, done=True))

        elif step_type == "compact_skipped":
            reason = data.get("reason", "") if isinstance(data, dict) else ""
            widgets.append(
                CompactSummaryBlock(
                    say(
                        "compaction skipped: {skipped}",
                        skipped=say(skipped_words(reason)),
                    ),
                    done=True,
                )
            )

        elif step_type == "file_note":
            widgets.append(SystemNotice(file_note_line(data), command=say("Session")))

        elif step_type in COMMAND_ANSWERS and data.get("detail"):
            failed, line = step_type == COMMAND_ERROR, str(data.get("command"))
            widgets.append(SystemNotice(data["detail"], command=line, error=failed))

        elif step_type == "processing_error":
            kind = data.get("error_type") or "Error"
            said = said_error(
                kind,
                str(data.get("error", "")),
                returns_at=data.get("returns_at"),
                refusal=data.get("refusal"),
                stop_parts=data.get("stop_parts"),
            )
            text = ": ".join(said)
            widgets.append(SystemNotice(text, command=say("Error"), error=True))

    return widgets


def _clean_name(raw: str) -> str:
    """Remove stored job ID and sub-agent prefixes from a name."""
    if "[" in raw:
        return raw[: raw.index("[")]
    if raw.startswith("agent_"):
        return raw[6:]
    return raw
