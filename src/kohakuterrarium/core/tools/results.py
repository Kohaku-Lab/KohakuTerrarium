"""How a call ended, what a model reads of it, and what plugins learn of it.

The same for a creature and for its sub-agents. A result is a ``JobResult``, a
``SubAgentResult``, the exception that ended the call, or the event that brings the
result of a background job.
"""

import asyncio
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any, NamedTuple

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.events import TriggerEvent, create_tool_complete_event
from kohakuterrarium.core.jobs.job import USER_STOPPED, failed_final_state
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import ContentPart, ImagePart, Message, TextPart
from kohakuterrarium.modules.plugin.calls import CallEnd
from kohakuterrarium.utils.text import fault_text

# One piece of feedback: words, or words with pictures.
Piece = str | list[ContentPart]


# How the result of a call that did not end well begins, by its state.
_WORDS = {
    "error": "Error",
    "not_started": "Error",
    "interrupted": "Interrupted",
    "cancelled": "Cancelled",
}


class Ended(NamedTuple):
    """How a call ended.

    ``state`` is ``ok`` or a key of ``FINAL_STATE_LABELS``. ``error`` may be empty for
    one that failed by its ``exit_code``. ``facts`` are those of a sub-agent's run.
    """

    state: str
    error: str = ""
    output: Any = ""
    exit_code: int | None = None
    metadata: Mapping[str, Any] = MappingProxyType({})
    facts: Mapping[str, Any] | None = None

    @property
    def stopped(self) -> bool:
        return self.state in ("interrupted", "cancelled")


def _state(
    error: str, failed: Any, interrupted: Any, cancelled: Any, metadata: Any
) -> str:
    if error or interrupted or cancelled:
        return failed_final_state(bool(interrupted), bool(cancelled), metadata)
    return "error" if failed else "ok"


def ended(result: Any) -> Ended:
    """Read ``result``, whatever kind it is."""
    if isinstance(result, asyncio.CancelledError):
        return Ended("interrupted", USER_STOPPED)
    if isinstance(result, BaseException):
        return Ended("error", fault_text(result))
    if result is None:
        return Ended("ok")
    if isinstance(result, TriggerEvent):
        said = result.context or {}
        output, facts = result.content or "", said.get("subagent_metadata")
        metadata = said.get("result_metadata")
        flags = said.get("interrupted"), said.get("cancelled")
    else:
        said = {name: getattr(result, name, None) for name in ("error", "exit_code")}
        output = (result.output if hasattr(result, "output") else str(result)) or ""
        run = getattr(result, "facts", None)
        facts = run() if callable(run) else None
        metadata = getattr(result, "metadata", None)
        flags = getattr(result, "interrupted", False), getattr(
            result, "cancelled", False
        )
    metadata = metadata if isinstance(metadata, Mapping) else {}
    interrupted, cancelled = flags[0] or metadata.get("interrupted"), flags[1]
    error, exit_code = str(said.get("error") or ""), said.get("exit_code")
    failed = exit_code or getattr(result, "success", True) is False
    state = _state(error, failed, interrupted, cancelled, metadata)
    if state in ("interrupted", "cancelled"):
        error = error or USER_STOPPED
    return Ended(state, error, output, exit_code, metadata, facts)


def completion_event(job_id: str, result: Any) -> TriggerEvent:
    """The event that brings the result of a background job to its creature."""
    end = ended(result)
    said: dict[str, Any] = {"result_metadata": dict(end.metadata)}
    if end.stopped:
        said |= {end.state: True, "final_state": end.state}
    if end.facts is not None:
        said["subagent_metadata"] = dict(end.facts)
    return create_tool_complete_event(
        job_id=job_id,
        content=end.output,
        exit_code=end.exit_code,
        error=end.error or None,
        **said,
    )


def _answer_native(
    conversation: Conversation,
    jobs: Iterable[str],
    results: Mapping[str, Any],
    call_ids: Mapping[str, str],
) -> list[Message]:
    messages = []
    for job_id in jobs:
        end = ended(results[job_id])
        content = end.output
        if end.error:
            words = render_content_text(end.output)
            content = f"{_WORDS[end.state]}: {end.error}"
            content += f"\n{words}" if words else ""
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
        end = ended(results[job_id])
        state = _WORDS[end.state].upper() if end.error else "OK"
        if end.exit_code and not end.error:
            state = f"exit={end.exit_code}"
        error = f"{end.error}\n" if end.error else ""
        words = f"## {job_id} - {state}\n{error}{render_content_text(end.output)}"
        pieces.append([TextPart(text=words), *_pictures(end.output)])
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
    jobs = [job_id for job_id in order if job_id in results]
    if native:
        return _answer_native(conversation, jobs, results, call_ids)
    if not (told := text_results(jobs, results)):
        return []
    feedback = {
        "origin_known": False,
        "kind": TOOL_FEEDBACK_KIND,
        "job_ids": jobs,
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
    """What plugins learn of a call; None when it was stopped, which says nothing of it."""
    end = ended(result)
    if end.stopped:
        return None
    given = {key: value for key, value in args.items() if not key.startswith("_")}
    ran = not end.metadata.get("refused")
    return CallEnd(kind, name, given, ran, end.state == "ok", end.error)


__all__ = [
    "Ended",
    "Piece",
    "call_end",
    "completion_event",
    "ended",
    "joined",
    "put_results",
    "text_results",
]
