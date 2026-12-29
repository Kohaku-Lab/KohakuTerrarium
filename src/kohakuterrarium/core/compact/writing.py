"""Have a model write the summary of a compaction, and count what that took."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.base import BaseLLMProvider
from kohakuterrarium.llm.create import create_llm_from_profile_name
from kohakuterrarium.core.compact.carry import carry_over
from kohakuterrarium.core.compact.from_cache import FromCache
from kohakuterrarium.core.compact.text import (
    EARLIER_SUMMARY_PREFIX,
    pieces_for_summary,
    split_for_summary,
    summary_input_tokens,
    summary_prompt,
)
from kohakuterrarium.core.conversation.slips import without_slip_text
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.metrics_hook import observe_usage
from kohakuterrarium.errors import LLMError
from kohakuterrarium.llm.cost import add_cost, call_cost, identity, selector_of
from kohakuterrarium.llm.profiles.compaction.model import compact_model_for
from kohakuterrarium.llm.recovery.errors import ErrorClass, classify_openai_error
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.llm.stream.closing import closed_after
from kohakuterrarium.llm.usage import take_lost_usage
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")

demo = deferred_module("kohakuterrarium.llm.demo.provider")

logger = get_logger(__name__)

# Halvings allowed when the model refuses a summarization input for length.
MAX_SUMMARY_SPLITS = 4
# Times the size of a summary that an answer may take, with the reasoning before it.
ANSWER_ROOM = 4
COUNTS = ("prompt_tokens", "completion_tokens", "cached_tokens")


@dataclass(frozen=True)
class Writer:
    """A model that can write the summary, and how much it takes at once."""

    llm: Any
    name: str
    # The most tokens of a summary.
    answer: int
    # The most tokens of text in one request; 0 tries the whole.
    room: int = 0
    # Tokens of context it has; 0 when unknown.
    window: int = 0
    # Whether a summary that breaks off is refused.
    whole: bool = False

    def most_tokens(self, sent: int) -> int:
        """The most tokens an answer to ``sent`` tokens may take, reasoning included."""
        limit = _count(getattr(self.llm, "config", None), "max_tokens") or self.answer
        if self.window:
            limit = min(limit, self.window - sent - self.window // 20)
        return max(self.answer, min(limit, self.answer * ANSWER_ROOM))


def own_writer(llm: Any, answer: int, window: int) -> Writer:
    """The creature's own model, for a context of ``window`` tokens."""
    # One that refuses nothing would silently leave out what is too long.
    room = summary_input_tokens(window, answer) if room_of(llm).small else 0
    return Writer(llm, selector_of(llm), answer, room, window)


async def chosen_writer(name: str, answer: int, window: int, own: Any) -> Writer:
    """The model ``name``, for a creature with ``window`` tokens of context.

    A summary it breaks off is refused unless ``own``, the creature's model, is the same.

    Raises what building the model raises.
    """
    llm = create_llm_from_profile_name(name)
    whole = identity(llm) != identity(own)
    if isinstance(llm, BaseLLMProvider):
        await llm.learn_room()
    own_window = room_of(llm).tokens
    limit = _count(getattr(llm, "config", None), "max_tokens")
    answer = min(answer, limit) if limit else answer
    if not own_window or own_window >= window:
        return Writer(llm, name, answer, window=own_window, whole=whole)
    answer = min(answer, max(512, own_window // 8))
    room = summary_input_tokens(own_window, answer)
    return Writer(llm, name, answer, room, own_window, whole)


async def chosen_model(configured: str | None, own: Any) -> str:
    """The model that writes for a creature with the model ``own``, empty for that one.

    ``configured`` is the ``compact_model`` of the creature.
    """
    chosen = await compact_model_for(configured)
    same = chosen.partition("@")[0] == selector_of(own).partition("@")[0]
    return "" if same else chosen


def _count(holder: Any, name: str) -> int:
    value = getattr(holder, name, None)
    return value if type(value) is int and value > 0 else 0


class SummaryWriting:
    """The writing of one summary: by the chosen model, else by the creature's own."""

    def __init__(
        self,
        own: Any,
        answer: int,
        window: int,
        find_behind: Callable[[], Awaitable[FromCache | None]] | None = None,
    ) -> None:
        self._own = own
        self._answer = answer
        self._window = window
        # Finds the request behind what the creature's own model has read, if that is
        # the way for it to write.
        self._find_behind = find_behind
        # Who wrote it, as a selector and as the API calls it.
        self.name = ""
        self.model = ""
        # Tokens and cost of all its requests, each at the price of its model.
        self.used: dict[str, Any] = {}
        # The chosen model that could not do it, and why.
        self.failed: dict[str, str] = {}
        # The chosen one, once it is built, with its provider and API model.
        self._chosen: Any = None
        self._tried = ("", "")

    async def write(self, text: str, configured: str | None) -> str:
        """The summary of ``text``; ``configured`` is the creature's ``compact_model``.

        Raises when the creature's own model fails.
        """
        chosen = ""
        if not isinstance(self._own, demo.DemoProvider):
            chosen = await chosen_model(configured, self._own)
        if chosen:
            try:
                return await self._by_chosen(chosen, text)
            except Exception as exc:
                if self._tried[1] and self._tried == identity(self._own):
                    raise
                refusal = refusal_of(exc, self._chosen) if self._chosen else None
                why = refusal.plain() if refusal else _in_short(exc)
                self.failed = {"model": chosen, "error": why}
                logger.warning(
                    "The model for compactions failed; the creature's own writes",
                    model=chosen,
                    error=str(exc),
                )
        behind = None
        try:
            if self._find_behind is not None:
                behind = await self._find_behind()
            if behind is not None:
                return await self._from_cache(behind)
        except Exception as exc:
            if behind is not None and behind.alone:
                raise
            logger.info(
                "No summary from the cache; it is written from the text",
                model=selector_of(self._own),
                error=str(exc),
                exc_info=behind is None,
            )
        own = own_writer(self._own, self._answer, self._window)
        return await self._by(own, text)

    async def _from_cache(self, behind: FromCache) -> str:
        try:
            return await self._once_from_cache(behind)
        except Exception as exc:
            if not await behind.may_ask_again(exc):
                raise
            logger.info("A summary is asked for once more", error=str(exc))
        return await self._once_from_cache(behind)

    async def _once_from_cache(self, behind: FromCache) -> str:
        llm, result = behind.sibling(), ""
        before = getattr(llm, "last_usage", None)
        try:
            async with closed_after(behind.answer(llm, self._answer)) as answer:
                async for chunk in answer:
                    result += chunk
        finally:
            self._count_request(llm, before)
            if not behind.shares(llm):
                await _close(llm)
        self.name, self.model = selector_of(llm), identity(llm)[1]
        return without_slip_text(result).strip()

    async def _by_chosen(self, name: str, text: str) -> str:
        writer = await chosen_writer(name, self._answer, self._window, self._own)
        self._chosen, self._tried = writer.llm, identity(writer.llm)
        try:
            summary = await self._by(writer, text)
        finally:
            await _close(writer.llm)
        if not summary:
            raise ValueError("it answered with nothing")
        return summary

    async def _by(self, writer: Writer, text: str) -> str:
        pieces = [text]
        if writer.room:
            pieces = await asyncio.to_thread(pieces_for_summary, text, writer.room)
        summary = await self._fold(writer, pieces, MAX_SUMMARY_SPLITS)
        self.name, self.model = writer.name, identity(writer.llm)[1]
        return summary

    async def _fold(self, writer: Writer, pieces: list[str], splits: int) -> str:
        """Summarize one piece after another, each with the summary of those before."""
        summary = await self._fitting(writer, pieces[0], splits)
        for piece in pieces[1:]:
            before = summary
            joined = f"{EARLIER_SUMMARY_PREFIX}{before}\n" + piece.lstrip("\n")
            summary = await self._fitting(writer, joined, splits)
            if summary:
                summary = await asyncio.to_thread(
                    carry_over, before, summary, writer.answer // 4
                )
        return summary

    async def _fitting(self, writer: Writer, text: str, splits: int) -> str:
        """Summarize ``text``, in two parts when the model refuses it for length."""
        try:
            return await self._once(writer, text)
        except Exception as exc:
            head, tail = split_for_summary(text)
            if (
                splits <= 0
                or not tail
                or classify_openai_error(exc) is not ErrorClass.OVERFLOW
            ):
                raise
        logger.info(
            "Summarization input exceeds the model window; summarizing in parts",
            model=writer.name,
            chars=len(text),
        )
        return await self._fold(writer, [head, tail], splits - 1)

    async def _once(self, writer: Writer, text: str) -> str:
        """One summarization request over ``text``."""
        messages = [
            {"role": "system", "content": summary_prompt(writer.answer)},
            {"role": "user", "content": f"Summarize this conversation:\n\n{text}"},
        ]
        sent = sum(
            await asyncio.gather(
                *(asyncio.to_thread(text_tokens, m["content"]) for m in messages)
            )
        )
        most = writer.most_tokens(sent)
        result = ""
        before = getattr(writer.llm, "last_usage", None)
        try:
            answer = writer.llm.chat(messages, stream=True, max_tokens=most)
            async with closed_after(answer):
                async for chunk in answer:
                    result += chunk
        finally:
            self._count_request(writer.llm, before)
        if getattr(writer.llm, "answer_was_cut", False) is True:
            if writer.whole:
                raise LLMError(f"its summary was cut off at {most} tokens")
            logger.warning("The summary was cut off", model=writer.name, tokens=most)
        return without_slip_text(result).strip()

    def _count_request(self, llm: Any, before: Any) -> None:
        """Count what the provider reported since ``before``, its usage until then."""
        usage = getattr(llm, "last_usage", None)
        if usage is not before and isinstance(usage, Mapping) and usage:
            self._count(llm, usage)
        for lost in take_lost_usage(llm):
            self._count(llm, lost)

    def _count(self, llm: Any, usage: Mapping[str, Any]) -> None:
        observe_usage(llm, usage)
        for name in COUNTS:
            self.used[name] = self.used.get(name, 0) + int(usage.get(name) or 0)
        self.used["total_tokens"] = (
            self.used["prompt_tokens"] + self.used["completion_tokens"]
        )
        add_cost(self.used, call_cost(llm, usage))

    def told(self) -> dict[str, Any]:
        """What the end of the compaction says about its writing."""
        said: dict[str, Any] = dict(self.used)
        if self.name or self.model:
            said |= {"llm_name": self.name, "model": self.model}
        if self.failed:
            said["failed_model"] = self.failed
        return said


def _in_short(exc: Exception) -> str:
    """The first line of an error, short enough for one line of the chat."""
    text = next(iter(str(exc).strip().splitlines()), "") or type(exc).__name__
    return text if len(text) <= 200 else f"{text[:197]}..."


async def _close(llm: Any) -> None:
    close = getattr(llm, "close", None)
    if not callable(close):
        return
    try:
        await close()
    except Exception as exc:
        logger.debug("summary model not closed", error=str(exc))


__all__ = [
    "COUNTS",
    "MAX_SUMMARY_SPLITS",
    "SummaryWriting",
    "Writer",
    "chosen_model",
]
