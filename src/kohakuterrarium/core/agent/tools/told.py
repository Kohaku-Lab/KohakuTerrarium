"""Tell the model of its jobs, and record the message that did."""

from collections.abc import Iterable, Mapping
from typing import Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.jobs.ending import Ending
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


def put_told(
    agent: Any,
    conversation: Conversation,
    endings: Iterable[Ending],
    call_ids: Mapping[str, str],
    *,
    native: bool,
) -> None:
    """:func:`put_results`, with a record of what the log would not say by itself."""
    endings = list(endings)
    told = put_results(
        conversation, endings, call_ids, native=native, name_of=agent._called_name
    )
    if not native:
        for message in told:
            record_told(agent, message, jobs=message.metadata["job_ids"])
        return
    for ending, message in zip(endings, told, strict=True):
        if ending.stopped or ending.job_id.startswith("agent_"):
            record_told(agent, message, jobs=[ending.job_id])


__all__ = ["put_told", "record_told"]
