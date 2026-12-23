"""Formatting of trigger events into provider-facing user context."""

import re
from typing import Any

from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.model_notes import WORKING_NOTE
from kohakuterrarium.core.conversation.sanitize import _is_empty_content
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import (
    ContentPart,
    FilePart,
    ImagePart,
    TextPart,
    join_user_contents,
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


def _written_by_user(event: TriggerEvent) -> bool:
    """Whether the user sent this event; a restart sends its own ``user_input``."""
    return event.type == "user_input" and event.context.get("source") != "resume"


def folded_message_notes(entries: list[tuple[TriggerEvent, Any]]) -> list[list[Any]]:
    """Model note for the user message that folds ``entries`` into a running turn."""
    content, starts = join_user_contents(
        [normalize_content_parts(content) for _, content in entries]
    )
    first_user = next(
        (
            start
            for (event, content), start in zip(entries, starts)
            if _written_by_user(event) and not _is_empty_content(content)
        ),
        None,
    )
    if first_user is None:
        return []
    return [[first_user, WORKING_NOTE + "\n\n"]]


def format_events_for_context(
    events: list[TriggerEvent],
) -> "str | list[ContentPart]":
    """Format events as text or multimodal user message content."""
    parts: list[ContentPart] = []

    def append_multimodal(prefix: str, content: list[ContentPart]) -> None:
        part_text = render_content_text(content)
        parts.append(TextPart(text=f"{prefix}\n{part_text}" if part_text else prefix))
        parts.extend(
            part for part in content if isinstance(part, (ImagePart, FilePart))
        )

    for event in events:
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
        else:
            content_text = event.get_text_content()
            parts.append(TextPart(text=f"[{event.type}] {content_text}"))

    if any(
        isinstance(event.content, list) and event.type == "user_input"
        for event in events
    ) or any(isinstance(part, (ImagePart, FilePart)) for part in parts):
        return parts
    return "\n\n".join(part.text for part in parts if isinstance(part, TextPart))
