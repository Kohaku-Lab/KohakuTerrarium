"""Tell the model of its jobs, and record the message that did."""

import asyncio
from collections.abc import Iterable, Mapping
from typing import Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.tools.results import put_results
from kohakuterrarium.llm.message import Message
from kohakuterrarium.session.history.told import told_row


def record_told(
    agent: Any,
    message: Message,
    *,
    jobs: Iterable[str] = (),
    running: Iterable[str] = (),
    ahead: bool = False,
) -> None:
    """Write ``message`` into the session of ``agent``, when it has one.

    ``jobs`` are those whose end it tells, ``running`` those that go on. ``ahead``
    says that it stands before the messages that opened the turn.
    """
    output = getattr(agent, "_session_output", None)
    if output is not None:
        output.record_told(told_row(message, jobs=jobs, running=running, ahead=ahead))


def _is_told_plainly(result: Any) -> bool:
    """Whether the model hears of a tool's ``result`` what its event in the log says."""
    metadata = getattr(result, "metadata", None) or {}
    if (
        isinstance(result, asyncio.CancelledError)
        or getattr(result, "interrupted", False)
        or metadata.get("interrupted")
    ):
        return False
    if isinstance(result, Exception) or getattr(result, "error", None):
        return not getattr(result, "cancelled", False)
    return result is None or not hasattr(result, "success") or result.success


def put_told(
    agent: Any,
    conversation: Conversation,
    order: Iterable[str],
    results: Mapping[str, Any],
    call_ids: Mapping[str, str],
    *,
    native: bool,
) -> None:
    """:func:`put_results`, with a record of what the log would not say by itself."""
    for message in put_results(conversation, order, results, call_ids, native=native):
        if not native:
            record_told(agent, message, jobs=message.metadata["job_ids"])
            continue
        job_id = message.metadata["job_id"]
        if job_id.startswith("agent_") or not _is_told_plainly(results[job_id]):
            record_told(agent, message, jobs=[job_id])


__all__ = ["put_told", "record_told"]
