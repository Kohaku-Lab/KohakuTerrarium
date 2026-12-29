"""Compact the conversation of an idle creature once, before its provider forgets it.

A provider keeps the conversation in its cache for a while after each request. While
it does, a summary costs little; afterwards the next request pays for all of it anew.
"""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.compact.aim import IDLE, Aim
from kohakuterrarium.core.compact.arguments import shortened
from kohakuterrarium.core.compact.from_cache import (
    LATEST_S,
    FromCache,
    cache_lasts,
    cached_now,
    seconds_left,
)
from kohakuterrarium.core.compact.idle.moment import lead
from kohakuterrarium.core.compact.text import (
    summary_input,
    summary_prompt,
    summary_request,
)
from kohakuterrarium.core.compact.window import (
    counted_tokens,
    history_scale,
    history_tokens,
    measured_prompt,
)
from kohakuterrarium.core.compact.worth import (
    Sizes,
    chosen_cost,
    own_cost,
    pays,
    whole_cost,
)
from kohakuterrarium.core.compact.writing import chosen_model
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.llm.cost import selector_of
from kohakuterrarium.llm.profiles.compaction.idle import idle_tokens_for
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The summary of an idle conversation takes at most this part of its size.
_SUMMARY_SHARE = 16
_LEAST_SUMMARY = 512


class IdleCompaction:
    """Waits beside one creature. It begins at most one compaction between two turns."""

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        self._changed = asyncio.Event()
        # Whether this idle time had its chance.
        self._looked = False
        # By who wakes the creature: when that is next, None when nobody knows.
        self.wakes: dict[str, Callable[[], float | None]] = {}

    @property
    def _clock(self) -> Any:
        return self._agent.outage.clock

    def turn_ended(self) -> None:
        """The creature may be idle from now on."""
        self._looked = False
        self._changed.set()

    async def run(self) -> None:
        """Wait for the moment after each turn, until this is cancelled."""
        while True:
            self._changed.clear()
            left = None if self._looked else seconds_left(self._agent.controller)
            if left is None:
                await self._changed.wait()
                continue
            await self._clock.wait(left - self._lead(), self._changed)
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

    def _lead(self) -> float:
        """How long before the cache runs out it begins."""
        host = self._agent.controller
        measured = measured_prompt(host)
        size = measured.prompt_tokens if measured is not None else 0
        return lead(cache_lasts(host) or 0.0, size, self._agent.silence.waited)

    async def _pause(self, seconds: float) -> None:
        await self._clock.wait(seconds, asyncio.Event())

    def _too_late(self) -> bool:
        left = seconds_left(self._agent.controller)
        return left is None or left < LATEST_S

    def _is_idle(self) -> bool:
        """Whether nothing happens here, and nothing will before the cache runs out."""
        agent = self._agent
        if self._changed.is_set() or self._too_late():
            return False
        if not agent.is_running or not agent.only_waits():
            return False
        now = self._clock.now()
        until = now + (seconds_left(agent.controller) or 0)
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

    async def _plan(self, manager: Any, least: int) -> tuple[Aim, int] | None:
        """What to do and for how large a request; None when it is not worth it."""
        host = self._agent.controller
        size = counted_tokens(host)
        if not size or size < least:
            return None
        summary = min(manager.summary_tokens, size // _SUMMARY_SHARE)
        summary = max(_LEAST_SUMMARY, summary)
        model = await chosen_model(manager.config.compact_model, host.llm) or "inherit"
        messages = host.conversation.get_messages()
        history, scale = history_tokens(host, messages[1:]), history_scale(host, size)
        aim = Aim(least // 2, summary, model, IDLE)
        # What stays in any case, the summary and some of the latest messages.
        smallest = size - int(history * scale) + manager.added_by(aim) + least // 4
        target = min(manager.config.aims_at, max(aim.target, smallest))
        aim = replace(aim, target=target)
        cut = manager.cut_for(aim, size)
        if cut <= 1:
            return None
        covered, staying = messages[1:cut], messages[cut:]
        asked = summary_request(covered, staying, summary)
        cached = await cached_now(host)
        kept = history_tokens(host, shortened(host, self._agent, staying))
        left = size - int((history - kept) * scale)
        sizes = Sizes(
            whole=size,
            cached=cached,
            asking=text_tokens(asked),
            answer=summary,
            left=max(0, left) + manager.added_by(aim),
        )
        whole = whole_cost(host.llm, sizes)
        own_pays = (
            cached > 0
            and selector_of(host.llm) not in manager.unfit
            and pays(own_cost(host.llm, sizes), whole)
        )
        worth = own_pays
        if model != "inherit":
            text = await asyncio.to_thread(summary_input, covered)
            read = text_tokens(summary_prompt(summary)) + text_tokens(text)
            sizes = Sizes(sizes.whole, 0, 0, summary, sizes.left, read)
            worth = pays(chosen_cost(host.llm, model, sizes), whole)
        if not worth:
            return None
        behind = FromCache(
            host,
            asked,
            cached,
            self._too_late,
            manager.unfit,
            pays=own_pays,
            alone=True,
            pause=self._pause,
        )
        return replace(aim, behind=behind), size


__all__ = ["IdleCompaction"]
