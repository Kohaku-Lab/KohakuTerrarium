"""What a provider and the one that starts the calls of its answer tell each other.

The controller marks an answer once one of its calls has begun. A provider asks for that
before it sends a request again by itself, for the new answer could write the call once
more. The turn asks then, and tells the model what has happened.
"""

import asyncio
from contextvars import ContextVar

from kohakuterrarium.utils.async_utils import Setting

_answer: ContextVar[tuple | None] = ContextVar("answer_calls", default=None)


class AnswerCalls:
    """The calls of one answer, while it is written."""

    def __init__(self) -> None:
        self.begun = False
        # Whether the provider would have asked for the answer again by itself.
        self.repeat_is_due = False


def calls_observer(calls: AnswerCalls) -> Setting:
    """The setting under which the present task fills ``calls``."""
    return _answer, (asyncio.current_task(), calls)


def calls_begun(*, repeats: bool = False) -> bool:
    """Whether a call of the answer under way has begun, so that its request may not be
    repeated without the model being told.

    ``repeats``: the provider would do that now; the turn does it in its place.
    """
    calls = _calls_here()
    if calls is None or not calls.begun:
        return False
    calls.repeat_is_due = repeats
    return True


def has_begun_calls() -> bool:
    """Whether a call of the answer under way has begun; decides nothing."""
    calls = _calls_here()
    return calls is not None and calls.begun


def _calls_here() -> AnswerCalls | None:
    task, calls = _answer.get() or (None, None)
    return calls if task is asyncio.current_task() else None


__all__ = ["AnswerCalls", "calls_begun", "calls_observer", "has_begun_calls"]
