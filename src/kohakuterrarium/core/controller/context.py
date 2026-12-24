"""Formatting of trigger events into provider-facing user context."""

import re
from typing import Any

from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import (
    ContentPart,
    FilePart,
    ImagePart,
    TextPart,
    normalize_content_parts,
)

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_ERROR_SUMMARY_LIMIT = 512


def _summarize_tool_error(error: str) -> str:
    """Return a bounded diagnostic without provider-irrelevant traceback frames."""
    cleaned = _ANSI_ESCAPE_RE.sub("", error).strip()
    if "Traceback (most recent call last):" in cleaned:
        lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        cleaned = lines[-1] if lines else ""
    else:
        cleaned = " ".join(cleaned.split())
    if len(cleaned) <= _ERROR_SUMMARY_LIMIT:
        return cleaned
    return cleaned[: _ERROR_SUMMARY_LIMIT - 1] + "…"


def _tool_completion_prefix(event: TriggerEvent) -> str:
    """Describe the actionable completion state of one tool event."""
    context = event.context or {}
    final_state = str(context.get("final_state", "")).lower()
    cancelled = (
        bool(context.get("cancelled"))
        or bool(context.get("interrupted"))
        or final_state in {"cancelled", "interrupted"}
    )
    if cancelled:
        return f"[Tool {event.job_id} cancelled]"

    exit_code = context.get("exit_code")
    error = context.get("error")
    if error or (exit_code is not None and exit_code != 0):
        exit_detail = f", exit {exit_code}" if exit_code not in (None, 0) else ""
        prefix = f"[Tool {event.job_id} failed{exit_detail}]"
        if error:
            summary = _summarize_tool_error(str(error))
            if summary:
                prefix = f"{prefix}\nError: {summary}"
        return prefix

    return f"[Tool {event.job_id} completed]"


def split_results(
    events: list[TriggerEvent],
) -> tuple[list[TriggerEvent], list[TriggerEvent]]:
    """The results of finished jobs among ``events``, and everything else."""
    results = [
        event
        for event in events
        if event.type in (EventType.TOOL_COMPLETE, EventType.SUBAGENT_OUTPUT)
        and (event.job_id or event.get_text_content())
    ]
    taken = {id(event) for event in results}
    return results, [event for event in events if id(event) not in taken]


def tool_feedback_metadata(events: list[TriggerEvent]) -> dict:
    """Identify the completed jobs represented by a pure tool-feedback message."""
    return {
        "kind": TOOL_FEEDBACK_KIND,
        "job_ids": [event.job_id for event in events if event.job_id],
        "tool_result_phase": "final",
    }


def message_origin_metadata(controller: Any) -> dict:
    """Consume the branch provenance declared for one pushed batch.

    The controller has no branch state of its own, so the agent declares the
    ``(turn, branch)`` a user message is written on before pushing a batch.
    The value is taken once: an undeclared origin stays absent, never
    guessed, and a later message in the same push gets none.
    """
    origin = getattr(controller, "_message_origin", None)
    controller._message_origin = None
    return dict(origin) if isinstance(origin, dict) else {}


def declare_message_origin(controller: Any, origin: dict[str, Any] | None) -> None:
    """Record the branch the next user message will be written on."""
    controller._message_origin = dict(origin) if origin else None


def event_slips(events: list[TriggerEvent], starts: list[int]) -> list[list[Any]]:
    """The slips of ``events`` for the message where each begins at its start."""
    return [
        [start, f"{event.slip.text}\n\n", event.slip.info()]
        for event, start in zip(events, starts)
        if event.slip is not None
    ]


def message_slips(events: list[TriggerEvent], content: Any) -> list[list[Any]]:
    """The slips of ``events`` for ``content``, which ends with the formatted events."""
    if all(event.slip is None for event in events):
        return []
    formatted, starts = _formatted_events(events)
    lead = len(content) - len(formatted)
    return event_slips(events, [lead + start for start in starts])


def format_events_for_context(
    events: list[TriggerEvent],
) -> "str | list[ContentPart]":
    """Format events as text or multimodal user message content."""
    return _formatted_events(events)[0]


def _formatted_events(
    events: list[TriggerEvent],
) -> "tuple[str | list[ContentPart], list[int]]":
    """The content of ``events`` as one message, and where each of them begins."""
    parts: list[ContentPart] = []
    firsts: list[int] = []

    def append_multimodal(prefix: str, content: list[ContentPart]) -> None:
        content = normalize_content_parts(content)
        # A file brings its own name, place and content.
        words = [part for part in content if not isinstance(part, FilePart)]
        part_text = render_content_text(words)
        parts.append(TextPart(text=f"{prefix}\n{part_text}" if part_text else prefix))
        parts.extend(
            part for part in content if isinstance(part, (ImagePart, FilePart))
        )

    for event in events:
        firsts.append(len(parts))
        if event.type == "user_input":
            if isinstance(event.content, list):
                parts.extend(normalize_content_parts(event.content))
            elif isinstance(event.content, str):
                parts.append(TextPart(text=event.content))
        elif event.type == "tool_complete":
            if not event.job_id and not event.get_text_content():
                # Internal wakes only resume processing; their results already
                # exist in conversation and must not become fabricated tool output.
                continue
            prefix = _tool_completion_prefix(event)
            if isinstance(event.content, list):
                append_multimodal(prefix, event.content)
            else:
                content_text = event.get_text_content()
                parts.append(
                    TextPart(
                        text=f"{prefix}\n{content_text}" if content_text else prefix
                    )
                )
        elif event.type == "subagent_output":
            content_text = event.get_text_content()
            parts.append(
                TextPart(text=f"[Sub-agent {event.job_id} output]\n{content_text}")
            )
        elif event.prompt_override:
            if isinstance(event.content, list):
                append_multimodal(event.prompt_override, event.content)
            else:
                parts.append(TextPart(text=event.prompt_override))
        elif isinstance(event.content, list) and any(
            isinstance(part, (ImagePart, FilePart)) for part in event.content
        ):
            parts.append(TextPart(text=f"[{event.type}]"))
            parts.extend(normalize_content_parts(event.content))
        else:
            content_text = event.get_text_content()
            parts.append(TextPart(text=f"[{event.type}] {content_text}"))

    if any(
        isinstance(event.content, list) and event.type == "user_input"
        for event in events
    ) or any(isinstance(part, (ImagePart, FilePart)) for part in parts):
        return parts, firsts
    offsets = [0]
    for part in parts:
        offsets.append(offsets[-1] + len(part.text) + 2)
    return "\n\n".join(part.text for part in parts), [offsets[i] for i in firsts]
