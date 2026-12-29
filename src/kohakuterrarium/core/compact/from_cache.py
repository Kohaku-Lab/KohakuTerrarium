"""Have the creature's own model write a summary as one more answer.

The request is the conversation as it was sent last with one message behind it, so
the provider reads all but the end of it from its cache.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from typing import Any

from kohakuterrarium.core.compact.text import (
    SUMMARY_HEADINGS,
    summary_prompt,
    summary_request,
)
from kohakuterrarium.core.compact.window import counted_tokens, measured_prompt
from kohakuterrarium.core.compact.worth import Sizes, cheaper_behind
from kohakuterrarium.core.controller.beside import answer_beside, still_sent
from kohakuterrarium.core.conversation.text_size import closer_tokens, text_tokens
from kohakuterrarium.errors import LLMError
from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.cache_lifetime import MINUTE
from kohakuterrarium.llm.cost import cached_in, selector_of
from kohakuterrarium.llm.recovery.errors import (
    ErrorClass,
    classify_openai_error,
    retry_after,
)
from kohakuterrarium.llm.room import room_of

# An answer this many times as long as asked for is no summary.
_TOO_LONG = 2
# A summary without most of the headings was not written as one.
_LEAST_HEADINGS = 3
# So much less than expected from the cache means that it was missed.
_MISSED = 2
_PASSING = frozenset({ErrorClass.RATE_LIMIT, ErrorClass.SERVER, ErrorClass.TRANSIENT})
# With less time than this left the request may come when the cache is gone.
LATEST_S = 15.0
# The pause before the one repeated try, where the service names none.
AGAIN_S = 15.0
# How long a cache counts as there whose provider names no time.
_UNPROMISED_S = 5 * MINUTE


def cache_lasts(host: Any, unpromised: float = 0.0) -> float | None:
    """How long the provider of the controller ``host`` keeps a request in its cache.

    None when nobody knows; ``unpromised`` is the time to count where the provider
    names none.
    """
    llm = getattr(host, "llm", None)
    promise = getattr(llm, "cache_promise", None)
    lasts = promise() if callable(promise) else None
    if lasts is None and callable(longest := getattr(llm, "cache_lifetime", None)):
        lasts = min(unpromised, longest())
    return lasts or None


def seconds_left(host: Any, unpromised: float = 0.0) -> float | None:
    """For how long the conversation of ``host`` is still cached, as ``cache_lasts``."""
    lasts = cache_lasts(host, unpromised)
    sent_at = getattr(host, "sent_at", None)
    if lasts is None or sent_at is None or host.llm is not host.sent_to:
        return None
    return sent_at + lasts - host.elapsed()


async def cached_now(host: Any) -> int:
    """How many tokens of the next request of ``host`` the provider has in its cache."""
    measured, sent = measured_prompt(host), len(host.sent_marks)
    if measured is None:
        return 0
    same = await still_sent(host)
    # What stood beside the newest message only is not there any more.
    if same < sent - 1:
        return 0
    return measured.read + (measured.written if same == sent else 0)


class _NoSummary(LLMError):
    """The model answered, but not with a summary."""


def _passes(exc: Exception) -> bool:
    """Whether the same request may succeed a little later."""
    is_summary_at_fault = isinstance(exc, _NoSummary)
    return not is_summary_at_fault and classify_openai_error(exc) in _PASSING


class FromCache:
    """One such request of the controller ``host``: made, sent and judged.

    ``asked`` is the message behind the conversation, ``cached`` how many tokens it
    should find in the cache and ``too_late`` says whether they are gone. ``pays`` is
    whether it is cheaper than none. ``unfit`` gets the model when it wrote no summary
    this way or not from its cache. With ``alone`` nothing takes its place then.
    ``pause`` waits before a repeated try; without it there is none.
    """

    def __init__(
        self,
        host: Any,
        asked: str,
        cached: int,
        too_late: Callable[[], bool],
        unfit: set[str],
        *,
        pays: bool = True,
        alone: bool = False,
        pause: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self.alone = alone
        self._host = host
        self._asked = asked
        self._cached = cached
        self._too_late = too_late
        self._unfit = unfit
        self._pays = pays
        self._pause = pause

    def sibling(self) -> Any:
        """The model of the conversation, for a request of its own to the same cache."""
        llm = fork_llm(self._host.llm, same_cache=True)
        stop = getattr(llm, "stop_retrying", None)
        if not self.shares(llm) and callable(stop):
            # A repeated try is asked for here, which knows when the cache is gone.
            stop()
        return llm

    def shares(self, llm: Any) -> bool:
        """Whether ``llm`` is the model of the conversation itself."""
        return llm is self._host.llm

    async def may_ask_again(self, exc: Exception) -> bool:
        """Whether another try after ``exc`` still finds the cache; waits until it is due."""
        left = seconds_left(self._host)
        if self._pause is None or not self._pays or left is None or not _passes(exc):
            return False
        pause = retry_after(exc) or AGAIN_S
        if left - pause < LATEST_S:
            return False
        await self._pause(pause)
        return not self._too_late()

    async def answer(self, llm: Any, most: int) -> AsyncIterator[str]:
        """Stream the answer of ``llm``, a sibling; raises LLMError when it is no
        summary of at most about ``most`` tokens."""
        if not self._pays:
            raise LLMError("without the other model it would cost more than it saves")
        messages = await self._host.request_messages()
        if self._too_late():
            raise LLMError("the provider's cache has run out meanwhile")
        messages, said = [*messages, {"role": "user", "content": self._asked}], ""
        try:
            async for chunk in answer_beside(self._host, llm, messages):
                said += chunk
                yield chunk
                limit = most * _TOO_LONG
                if len(said) > limit and text_tokens(said) > limit:
                    raise _NoSummary("its answer is too long for a summary")
            self._check(llm, said)
        except Exception as exc:
            if not _passes(exc):
                self._unfit.add(selector_of(llm))
            raise
        if self._missed(getattr(llm, "last_usage", None) or {}):
            self._unfit.add(selector_of(llm))

    def _check(self, llm: Any, said: str) -> None:
        called = getattr(llm, "last_tool_calls", None)
        if called or self._host.words_of(said).strip() != said.strip():
            raise _NoSummary("it called a tool instead of writing a summary")
        if getattr(llm, "answer_was_cut", False) is True:
            raise _NoSummary("its summary was cut off")
        if sum(heading in said for heading in SUMMARY_HEADINGS) < _LEAST_HEADINGS:
            raise _NoSummary("its answer is no summary")

    def _missed(self, usage: Mapping[str, Any]) -> bool:
        return bool(usage) and cached_in(usage)[0] * _MISSED < self._cached


async def cheaper_from_cache(
    host: Any,
    covered: list,
    staying: list,
    text: str,
    answer: int,
    window: int,
    unfit: set[str],
) -> FromCache | None:
    """The request for a summary of ``covered``, None when ``text`` sent anew costs less.

    The summary has ``answer`` tokens, and ``window`` is the context of the model.
    """

    def too_late() -> bool:
        left = seconds_left(host, _UNPROMISED_S)
        return left is None or left < LATEST_S

    size = counted_tokens(host)
    if not size or too_late() or selector_of(host.llm) in unfit:
        return None
    asked = summary_request(covered, staying, answer)
    asking = text_tokens(asked)
    if size + asking + answer > (room_of(host.llm).tokens or window):
        return None
    cached = await cached_now(host)
    if not cached:
        return None
    anew = f"{summary_prompt(answer)}{text}"
    sizes = Sizes(
        whole=size,
        cached=cached,
        asking=asking,
        answer=answer,
        text=int(await asyncio.to_thread(closer_tokens, anew)),
    )
    if not cheaper_behind(host.llm, sizes):
        return None
    return FromCache(host, asked, cached, too_late, unfit)


__all__ = [
    "AGAIN_S",
    "FromCache",
    "LATEST_S",
    "cache_lasts",
    "cached_now",
    "cheaper_from_cache",
    "seconds_left",
]
