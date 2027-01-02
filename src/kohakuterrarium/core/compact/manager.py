"""When the context of a conversation is compacted, and the one compaction that runs."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.compact.aim import Aim
from kohakuterrarium.core.compact.config import CompactConfig
from kohakuterrarium.core.compact.round import CompactRound
from kohakuterrarium.core.compact.splice import select_compact_boundary
from kohakuterrarium.core.compact.window import (
    compacted_since_sent,
    counted_tokens,
    history_scale,
    mandatory_tokens,
    never_counted,
    request_again,
    request_tokens,
    sizes_beside_text,
    summary_tokens,
)
from kohakuterrarium.core.memory.compaction import notes_reserve
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.utils.async_utils import let_loop_run
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A context grows by this factor before it is compacted again.
REGROWTH = 1.5
# The longest pause after compactions that came to nothing, one after another.
FAILED_PAUSE_SECONDS = 600.0


class CompactManager:
    """Compact one conversation in the background, one compaction at a time.

    ``trigger_compact`` is the only way in; the others decide when to take it.
    """

    def __init__(self, config: CompactConfig | None = None):
        self.config = config or CompactConfig()
        self._round: CompactRound | None = None
        self._last_compact_time: float = 0
        self._compact_count: int = 0
        # The smallest prompt since the last compaction, first the one before it.
        self._smallest: int = 0
        # Compactions in a row that came to nothing, and until when none begins by itself.
        self._failures: int = 0
        self._rests_until: float = 0
        # The models that wrote no summary from their cache, or missed it.
        self.unfit: set[str] = set()
        # Hears of the tokens of a summary, for a host without a session.
        self.on_used: Callable[[dict[str, Any]], None] | None = None
        # Why ``trigger_compact`` did nothing: ``no_controller``, ``busy``, ``too_short``.
        self.skip_reason: str = ""
        # Whose conversation it is, set by that agent or sub-agent.
        self._controller: Any = None
        self._agent: Any = None
        self._llm: Any = None
        self._session_store: Any = None
        self._output_router: Any = None
        self._agent_name: str = ""
        self._plugins: Any = None

    # ── when ────────────────────────────────────────────────────────

    @property
    def is_compacting(self) -> bool:
        return self._round is not None and not self._round.task.done()

    @property
    def current(self) -> CompactRound | None:
        """The compaction that is under way."""
        return self._round if self.is_compacting else None

    def should_compact(self) -> bool:
        """Whether the next request is large enough for a compaction by itself."""
        if self._controller is None:
            return False
        counted = counted_tokens(self._controller)
        size = counted or request_tokens(self._controller)
        if counted or never_counted(self._controller):
            self._smallest = min(self._smallest, size)
        if not self.config.enabled or self.is_compacting or self._resting():
            return False
        # A clock that was set back counts as no pause at all.
        if 0 <= time.time() - self._last_compact_time < self.config.cooldown_seconds:
            return False
        return size >= self._next_start()

    def _next_start(self) -> int:
        """Where compaction starts now: never before the context has grown again.

        What no compaction removes may be larger than ``at_most`` allows.
        """
        grown = min(int(self._smallest * REGROWTH), self.config.window_share)
        return max(self.config.starts_at, grown)

    def _resting(self) -> bool:
        return time.monotonic() < self._rests_until

    def rest(self) -> None:
        """Begin none for a while, longer with every one in a row that came to nothing."""
        pause = self.config.cooldown_seconds * 2 ** min(self._failures, 10)
        self._failures += 1
        self._rests_until = time.monotonic() + min(pause, FAILED_PAUSE_SECONDS)

    def compact_if_due(self) -> None:
        """Compact in the background when the context has become large."""
        if self.should_compact():
            self.trigger_compact()

    async def ensure_fits(self) -> None:
        """Compact before a request whose context is larger than the window.

        Whatever built the history, the request sent next fits the window; one
        that compaction cannot shrink enough goes out for the provider to judge.
        """
        limit, host = self.config.max_tokens, self._controller
        if not self.config.enabled or host is None or self._resting():
            return
        if (room := room_of(getattr(host, "llm", None))).small:
            limit = min(limit, room.request)
        size = request_tokens(host)
        # Summarizing cannot help a context whose fixed part alone is too large.
        if size <= limit or mandatory_tokens(host) > limit:
            return
        await let_loop_run()
        if self.is_compacting:
            await self.wait_for_current()
            size = request_tokens(host)
            if size <= limit:
                return
        # The one waited for may have failed just now.
        if not self._resting() and self._begin(size):
            await self.wait_for_current()
        remaining = request_tokens(host)
        if remaining > limit:
            if not self._resting():
                self.rest()
            logger.warning(
                "Context is still larger than the model window after compaction",
                agent=self._agent_name,
                estimated_tokens=remaining,
                window=limit,
            )

    async def rescue_overflow(self) -> list[dict[str, Any]] | None:
        """The request to send again after the provider refused one for its length.

        None when compaction does not make it smaller.
        """
        host = self._controller
        running = self._round.task if self._round is not None else None
        # The summary itself was refused: its task cannot wait for its own end.
        if host is None or running is asyncio.current_task():
            return None
        told, renewed = getattr(getattr(host, "llm", None), "told_window", 0), False
        if 0 < told < self.config.max_tokens:
            self.config.max_tokens = told
            follow = getattr(self._agent, "renew_for_room", None)
            renewed = callable(follow) and follow()
        given = getattr(host, "given", None)
        fitted = given is not None and await given.fit(host.conversation)
        # A compaction that ended while the request was out has made it smaller.
        if not self.is_compacting and not compacted_since_sent(host):
            if not self.config.enabled or not self.trigger_compact():
                return await request_again(host) if renewed or fitted else None
        await self.wait_for_current()
        return await request_again(host)

    # ── the way in ──────────────────────────────────────────────────

    def trigger_compact(self) -> bool:
        """Start a compaction in the background; ``skip_reason`` says why it did not."""
        return self._begin()

    def compact_by_hand(self) -> bool:
        """Start the one that the user asks for: it at least halves the request, also one
        that is smaller than what compaction by itself works towards."""
        host, usual = self._controller, self.usual_aim()
        if host is None:
            return self._begin()
        size = request_tokens(host)
        return self._begin(size, replace(usual, target=min(usual.target, size // 2)))

    def compact_for(self, aim: Aim, size: int) -> bool:
        """Start one that somebody planned for a request of ``size`` tokens."""
        return self._begin(size, aim)

    def may_begin(self) -> bool:
        """Whether one that nobody asked for may start now."""
        return self.config.enabled and not self.is_compacting and not self._resting()

    def usual_aim(self) -> Aim:
        """What a compaction works towards that nobody planned."""
        config = self.config
        return Aim(config.aims_at, self.summary_tokens, config.compact_model)

    def _begin(self, size: int | None = None, aim: Aim | None = None) -> bool:
        """Start one for a request of ``size`` tokens, measured here without it."""
        self.skip_reason = self._start(size, aim or self.usual_aim())
        if self.skip_reason:
            logger.debug("Not compacted", reason=self.skip_reason)
            return False
        logger.info("Compact started", agent=self._agent_name)
        return True

    def _start(self, size: int | None, aim: Aim) -> str:
        host = self._controller
        if host is None:
            return "no_controller"
        if self.is_compacting:
            return "busy"
        size = request_tokens(host) if size is None else size
        boundary = self.cut_for(aim, size)
        if boundary <= 1:
            return "too_short"
        if self._round is not None:
            self._round.close()
        messages = host.conversation.get_messages()
        self._round = CompactRound(self, messages, boundary, size, aim)
        return ""

    def cut_for(self, aim: Aim, size: int) -> int:
        """Before which message the summary would end; 1 or less: nothing to cut."""
        host = self._controller
        room = room_of(getattr(host, "llm", None))
        messages = host.conversation.get_messages()
        return select_compact_boundary(
            messages,
            self.config.keep_recent_turns,
            target_tokens=aim.target,
            prompt_tokens=size,
            summary_tokens=self.added_by(aim),
            scale=history_scale(host, size),
            unread_limit=min(room.request, self.config.max_tokens) if room.small else 0,
            beside_text=sizes_beside_text(host, messages),
        )

    def added_by(self, aim: Aim) -> int:
        """The most tokens that the summary and what follows it will take."""
        notes = notes_reserve(self._agent, self.config.max_tokens)
        return aim.summary + 2 * aim.carried + notes

    @property
    def summary_tokens(self) -> int:
        """The most tokens of a summary."""
        return summary_tokens(self.config.max_tokens)

    # ── while one runs ──────────────────────────────────────────────

    def tell(self, kind: str, text: str, metadata: dict[str, Any]) -> None:
        """Tell the user's displays and the session about the compaction."""
        if self._output_router is not None:
            self._output_router.notify_activity(kind, text, metadata=metadata)

    def was_compacted(self, size: int) -> None:
        """Count one that took the place of its messages; ``size`` is from before it."""
        self._compact_count += 1
        self._last_compact_time = time.time()
        self._smallest = size
        self._failures, self._rests_until = 0, 0

    def round_is_over(self, ended: CompactRound) -> None:
        if self._round is ended:
            self._round = None

    def renumber(self, renumbered: Callable[[dict], dict]) -> None:
        """Let a running one name its events as the store does that is used now."""
        if self._round is not None:
            self._round.renumber(renumbered)

    def use_model(self, llm: Any, window: int = 0) -> None:
        """Write summaries with ``llm`` from now on, for a model of ``window`` tokens."""
        self._llm = llm
        if window:
            self.config.follow_window(window)

    def follow_room(self, llm: Any) -> None:
        """Work for the context that ``llm``, the model of the conversation, has now."""
        room = room_of(llm)
        if room.tokens:
            self.config.follow_window(room.tokens)
        if self._llm is not None and (told := getattr(llm, "told_window", 0)):
            self._llm.told_window = told

    async def wait_for_current(self) -> None:
        """Wait until the running compaction has ended, however it does."""
        if self._round is not None:
            await asyncio.wait({self._round.task})

    async def cancel(self) -> None:
        """Stop the running compaction and wait until it has."""
        running = self._round
        if running is None or running.task is asyncio.current_task():
            return
        running.task.cancel()
        await asyncio.wait({running.task})
        running.close()

    async def cancel_compaction(self) -> bool:
        """Stop the running one unless it is putting its summary in place.

        Returns whether none runs any more.
        """
        if self.is_compacting and self._round.splicing:
            return False
        await self.cancel()
        return True
