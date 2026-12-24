"""What a model reads of the calls it made, and what plugins learn of them.

The same for a creature and for its sub-agents. A result is a ``JobResult``, a
``SubAgentResult`` or the exception that ended the call.
"""

import asyncio
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.jobs.job import USER_STOPPED
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import ContentPart, ImagePart, Message, TextPart
from kohakuterrarium.modules.plugin.calls import CallEnd
from kohakuterrarium.utils.text import fault_text

# One piece of feedback: words, or words with pictures.
Piece = str | list[ContentPart]


class _Ending(NamedTuple):
    """How a call ended: ``state`` is empty for one that ended by itself, well or not."""

    state: str
    error: str
    output: Any
    exit_code: int


def _ending(result: Any) -> _Ending:
    if isinstance(result, asyncio.CancelledError):
        return _Ending("Interrupted", USER_STOPPED, "", 0)
    if isinstance(result, BaseException):
        return _Ending("Error", fault_text(result), "", 0)
    if result is None:
        return _Ending("", "", "", 0)
    output = (result.output if hasattr(result, "output") else str(result)) or ""
    error = getattr(result, "error", None)
    if not error:
        return _Ending("", "", output, getattr(result, "exit_code", 0) or 0)
    metadata = getattr(result, "metadata", None) or {}
    state = "Error"
    if getattr(result, "interrupted", False) or metadata.get("interrupted"):
        state = "Interrupted"
    elif getattr(result, "cancelled", False):
        state = "Cancelled"
    return _Ending(state, error, output, 0)


def _answer_native(
    conversation: Conversation,
    jobs: Iterable[str],
    results: Mapping[str, Any],
    call_ids: Mapping[str, str],
) -> list[Message]:
    messages = []
    for job_id in jobs:
        ended = _ending(results[job_id])
        content = ended.output
        if ended.state:
            words = render_content_text(ended.output)
            content = f"{ended.state}: {ended.error}" + (f"\n{words}" if words else "")
        message = conversation.append(
            "tool",
            content,
            tool_call_id=call_ids.get(job_id, job_id),
            name=make_job_label(job_id)[0],
            metadata={"job_id": job_id, "tool_result_phase": "final"},
        )
        messages.append(message)
    return messages


def text_results(order: Iterable[str], results: Mapping[str, Any]) -> Piece:
    """The results of the jobs in ``order`` for a model that calls in its text."""
    pieces: list[Piece] = []
    for job_id in order:
        if results.get(job_id) is None:
            continue
        ended = _ending(results[job_id])
        state = ended.state.upper() or (
            f"exit={ended.exit_code}" if ended.exit_code else "OK"
        )
        error = f"{ended.error}\n" if ended.state else ""
        words = f"## {job_id} - {state}\n{error}{render_content_text(ended.output)}"
        pieces.append([TextPart(text=words), *_pictures(ended.output)])
    return joined(pieces)


def put_results(
    conversation: Conversation,
    order: Iterable[str],
    results: Mapping[str, Any],
    call_ids: Mapping[str, str],
    *,
    native: bool,
) -> list[Message]:
    """Put the results of the jobs in ``order`` into the conversation, and return them.

    Jobs without a result yet are left out. The metadata of a message names its jobs.
    """
    ended = [job_id for job_id in order if job_id in results]
    if native:
        return _answer_native(conversation, ended, results, call_ids)
    if not (told := text_results(ended, results)):
        return []
    feedback = {
        "origin_known": False,
        "kind": TOOL_FEEDBACK_KIND,
        "job_ids": ended,
        "tool_result_phase": "final",
    }
    return [conversation.append("user", told, metadata=feedback)]


def joined(pieces: Iterable[Piece]) -> Piece:
    """``pieces`` with an empty line between them; words alone stay a string."""
    parts: list[ContentPart] = []
    for piece in filter(None, pieces):
        added = [TextPart(text=piece)] if isinstance(piece, str) else list(piece)
        if parts:
            parts.append(TextPart(text="\n\n"))
        parts.extend(added)
    if all(isinstance(part, TextPart) for part in parts):
        return "".join(part.text for part in parts)
    return parts


def _pictures(output: Any) -> list[ContentPart]:
    parts = output if isinstance(output, list) else ()
    return [part for part in parts if isinstance(part, ImagePart)]


def call_end(kind: str, name: str, args: dict[str, Any], result: Any) -> CallEnd | None:
    """What plugins learn of a call; None when it was stopped, which says nothing of it.

    ``result`` is also the event that brings the result of a background job.
    """
    if isinstance(result, TriggerEvent):
        facts = result.context or {}
        metadata = facts.get("result_metadata")
        error = facts.get("error") or ""
        success = not error and facts.get("exit_code") in (None, 0)
        stopped = facts.get("cancelled") or facts.get("interrupted")
    elif isinstance(result, BaseException):
        metadata, error, success = None, fault_text(result), False
        stopped = not isinstance(result, Exception)
    else:
        metadata = getattr(result, "metadata", None)
        error = getattr(result, "error", None) or ""
        success = bool(getattr(result, "success", not error))
        stopped = getattr(result, "cancelled", False) or getattr(
            result, "interrupted", False
        )
    if stopped:
        return None
    refused = isinstance(metadata, dict) and metadata.get("refused")
    given = {key: value for key, value in args.items() if not key.startswith("_")}
    return CallEnd(kind, name, given, not refused, success, str(error))


__all__ = [
    "Piece",
    "call_end",
    "joined",
    "put_results",
    "text_results",
]
