"""Tell the model of its jobs, and record the message that did."""

from collections.abc import Iterable
from typing import Any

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


__all__ = ["record_told"]
