"""Have the creature's own model write a summary as one more answer.

The request is the conversation as it was sent last with one message behind it, so
the provider reads all but the end of it from its cache.
"""

from collections.abc import AsyncIterator, Callable, Mapping
from typing import Any

from kohakuterrarium.core.compact.text import SUMMARY_HEADINGS
from kohakuterrarium.core.controller.beside import answer_beside
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.errors import LLMError
from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.cost import cached_in
from kohakuterrarium.llm.recovery.errors import ErrorClass, classify_openai_error

# An answer this many times as long as asked for is no summary.
_TOO_LONG = 2
# A summary without most of the headings was not written as one.
_LEAST_HEADINGS = 3
# So much less than expected from the cache means that it was missed.
_MISSED = 2
_PASSING = frozenset({ErrorClass.RATE_LIMIT, ErrorClass.SERVER, ErrorClass.TRANSIENT})


class FromCache:
    """One such request of the controller ``host``: made, sent and judged.

    ``cached`` is how many tokens it should find in the cache, ``too_late`` says
    whether they are gone, and ``pays`` whether this way is cheaper than none.
    """

    def __init__(
        self, host: Any, cached: int, too_late: Callable[[], bool], pays: bool = True
    ) -> None:
        self._host = host
        self._cached = cached
        self._too_late = too_late
        self._pays = pays
        # Whether the model did not write a summary this way, or not from its cache.
        self.unfit = False

    def sibling(self) -> Any:
        """The model of the conversation, for a request of its own to the same cache."""
        llm = fork_llm(self._host.llm, same_cache=True)
        stop = getattr(llm, "stop_retrying", None)
        if not self.shares(llm) and callable(stop):
            # A try after a pause would come when the cache is gone.
            stop()
        return llm

    def shares(self, llm: Any) -> bool:
        """Whether ``llm`` is the model of the conversation itself."""
        return llm is self._host.llm

    async def answer(self, llm: Any, asked: str, most: int) -> AsyncIterator[str]:
        """Stream the answer of ``llm``, a sibling; raises LLMError when it is no
        summary of at most about ``most`` tokens."""
        if not self._pays:
            raise LLMError("without the other model it would cost more than it saves")
        messages = await self._host.request_messages()
        if self._too_late():
            raise LLMError("the provider's cache has run out meanwhile")
        messages, said = [*messages, {"role": "user", "content": asked}], ""
        try:
            async for chunk in answer_beside(self._host, llm, messages):
                said += chunk
                yield chunk
                limit = most * _TOO_LONG
                if len(said) > limit and text_tokens(said) > limit:
                    raise LLMError("its answer is too long for a summary")
            self._check(llm, said)
        except Exception as exc:
            self.unfit = classify_openai_error(exc) not in _PASSING
            raise
        self.unfit = self._missed(getattr(llm, "last_usage", None) or {})

    def _check(self, llm: Any, said: str) -> None:
        called = getattr(llm, "last_tool_calls", None)
        if called or self._host.words_of(said).strip() != said.strip():
            raise LLMError("it called a tool instead of writing a summary")
        if getattr(llm, "answer_was_cut", False) is True:
            raise LLMError("its summary was cut off")
        if sum(heading in said for heading in SUMMARY_HEADINGS) < _LEAST_HEADINGS:
            raise LLMError("its answer is no summary")

    def _missed(self, usage: Mapping[str, Any]) -> bool:
        return bool(usage) and cached_in(usage)[0] * _MISSED < self._cached


__all__ = ["FromCache"]
