"""Compact the conversation of an idle creature once, before its provider forgets it.

A provider keeps the conversation in its cache for a while after each request. While
it does, a summary costs little; afterwards the next request pays for all of it anew.
"""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.compact.aim import IDLE, Aim
from kohakuterrarium.core.compact.idle.from_cache import FromCache
from kohakuterrarium.core.compact.idle.worth import (
    Sizes,
    chosen_cost,
    own_cost,
    pays,
    whole_cost,
)
from kohakuterrarium.core.compact.splice import detached_copies
from kohakuterrarium.core.compact.text import (
    summary_input,
    summary_prompt,
    summary_request,
)
from kohakuterrarium.core.compact.window import counted_tokens, measured_prompt
from kohakuterrarium.core.controller.beside import still_sent
from kohakuterrarium.core.conversation.elide import estimate_messages_tokens
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.llm.cost import selector_of
from kohakuterrarium.llm.profiles.compact_idle import idle_tokens_for
from kohakuterrarium.llm.profiles.compact_model import CREATURES_OWN, compact_model_for
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long before the cache runs out it begins, and later than this not any more.
LEAD_S = 60.0
LATEST_S = 15.0
# The summary of an idle conversation takes at most this part of its size.
_SUMMARY_SHARE = 16
_LEAST_SUMMARY = 512


class IdleCompaction:
    """Waits beside one creature. It begins at most one compaction between two turns."""

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        self._changed = asyncio.Event()
        # When the newest request went out, on a clock that nobody sets.
        self._sent_at: float | None = None
        # The model it went to: another one has another cache.
        self._sent_to: Any = None
        # Whether this idle time had its chance.
        self._looked = False
        # The models that did not write a summary from their cache.
        self._unfit: set[str] = set()
        # By who wakes the creature: when that is next, None when nobody knows.
        self.wakes: dict[str, Callable[[], float | None]] = {}

    @property
    def _clock(self) -> Any:
        return self._agent.outage.clock

    def request_goes_out(self) -> None:
        """Count the life of the cache from now on."""
        self._sent_at, self._sent_to = self._clock.elapsed(), self._agent.llm

    def turn_ended(self) -> None:
        """The creature may be idle from now on."""
        self._looked = False
        self._changed.set()

    async def run(self) -> None:
        """Wait for the moment after each turn, until this is cancelled."""
        while True:
            self._changed.clear()
            left = None if self._looked else self._left()
            if left is None:
                await self._changed.wait()
                continue
            await self._clock.wait(left - LEAD_S, self._changed)
            if self._changed.is_set():
                continue
            self._looked = True
            try:
                await self._compact_if_worth()
            except Exception as exc:
                logger.warning(
                    "An idle conversation was not compacted",
                    agent=self._agent.config.name,
                    error=str(exc),
                    exc_info=True,
                )

    def _left(self) -> float | None:
        """The seconds for which the conversation is still cached, None when unknown."""
        llm = self._agent.llm
        promise = getattr(llm, "cache_promise", None)
        lasts = promise() if callable(promise) else None
        if not lasts or self._sent_at is None or llm is not self._sent_to:
            return None
        return self._sent_at + lasts - self._clock.elapsed()

    def _too_late(self) -> bool:
        left = self._left()
        return left is None or left < LATEST_S

    def _is_idle(self) -> bool:
        """Whether nothing happens here, and nothing will before the cache runs out."""
        agent = self._agent
        if self._changed.is_set() or self._too_late():
            return False
        if not agent.is_running or not agent.only_waits():
            return False
        now = self._clock.now()
        until = now + (self._left() or 0)
        triggers = agent.trigger_manager
        known = [triggers.next_at(one) for one in triggers.sources()]
        known += [wakes() for wakes in self.wakes.values()]
        return not any(at is not None and at <= until for at in known)

    async def _compact_if_worth(self) -> None:
        manager = self._agent.compact_manager
        if manager is None or not manager.may_begin() or not self._is_idle():
            return
        least = await idle_tokens_for(manager.config.when_idle)
        if not least:
            return
        plan = await self._plan(manager, least)
        if plan is None:
            return
        aim, size = plan
        # Reading and counting took a while, in which somebody may have come back.
        if not manager.may_begin() or not self._is_idle():
            return
        if counted_tokens(self._agent.controller) != size:
            return
        if manager.compact_for(aim, size):
            await manager.wait_for_current()
            if aim.behind.unfit:
                self._unfit.add(selector_of(self._sent_to))

    async def _plan(self, manager: Any, least: int) -> tuple[Aim, int] | None:
        """What to do and for how large a request; None when it is not worth it."""
        host = self._agent.controller
        measured, size = measured_prompt(host), counted_tokens(host)
        if measured is None or size < least:
            return None
        summary = min(manager.summary_tokens, size // _SUMMARY_SHARE)
        summary = max(_LEAST_SUMMARY, summary)
        model = await self._chosen(manager)
        aim = Aim(min(manager.config.aims_at, least // 2), summary, model, IDLE)
        cut = manager.cut_for(aim, size)
        if cut <= 1:
            return None
        messages = host.conversation.get_messages()
        covered, staying = messages[1:cut], messages[cut:]
        asked = summary_request(covered, staying, summary)
        same = await still_sent(host)
        # Of a request that changed in between, what the last one read is still there.
        cached = measured.read
        if same == len(host.sent_marks):
            cached += measured.written
        sizes = Sizes(
            whole=size,
            cached=cached,
            asking=text_tokens(asked),
            answer=summary,
            left=size - _part(covered, messages, size) + manager.added_by(aim),
        )
        whole = whole_cost(host.llm, sizes)
        own_pays = (
            cached > 0
            and selector_of(host.llm) not in self._unfit
            and pays(own_cost(host.llm, sizes), whole)
        )
        worth = own_pays
        if model not in CREATURES_OWN:
            copies = await detached_copies(covered)
            text = await asyncio.to_thread(summary_input, copies)
            read = text_tokens(summary_prompt(summary)) + text_tokens(text)
            sizes = Sizes(sizes.whole, 0, 0, summary, sizes.left, read)
            worth = pays(chosen_cost(host.llm, model, sizes), whole)
        if not worth:
            return None
        behind = FromCache(host, cached, self._too_late, own_pays)
        return Aim(aim.target, summary, model, IDLE, behind), size

    async def _chosen(self, manager: Any) -> str:
        """The model that writes the summary, ``inherit`` for the creature's own.

        The own one, chosen by its name, also reads from its cache.
        """
        chosen = await compact_model_for(manager.config.compact_model)
        own = selector_of(self._agent.llm).partition("@")[0]
        return "inherit" if chosen.partition("@")[0] in ("", own) else chosen


def _part(some: list, messages: list, size: int) -> int:
    """The tokens of ``some`` of the ``messages`` of a request of ``size`` tokens."""
    counted = estimate_messages_tokens(some)
    return int(counted * min(1.0, size / estimate_messages_tokens(messages)))


__all__ = ["IdleCompaction", "LATEST_S", "LEAD_S"]
