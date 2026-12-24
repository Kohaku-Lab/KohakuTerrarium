"""Non-blocking context compaction with atomic summary splicing."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, fields
from typing import Any

from kohakuterrarium.errors import (
    ConfigError,
    ConversationSealedError,
    HistoryMutationConflictError,
)
from kohakuterrarium.core.asyncio_compat import cancellation_requested
from kohakuterrarium.core.compact.branch import (
    capture_compact_metadata,
    live_turn_window,
    newest_turn,
    persist_compacted_async,
)
from kohakuterrarium.core.compact.carry import carry_over, earlier_summary
from kohakuterrarium.core.compact.splice import (
    CompactPlan,
    detached_copies,
    latest_user_index,
    select_compact_boundary,
    splice_conversation,
)
from kohakuterrarium.core.compact.text import (
    extract_message_text,
    summary_input,
    what_follows,
)
from kohakuterrarium.core.compact.window import (
    mandatory_tokens,
    request_tokens,
    unreported_tokens,
)
from kohakuterrarium.core.compact.words import with_words, words_in
from kohakuterrarium.core.compact.writing import SummaryWriting
from kohakuterrarium.core.compact.arguments import after_compact
from kohakuterrarium.core.config.check.limits import compact_mistakes
from kohakuterrarium.core.config.check.wording import is_number
from kohakuterrarium.core.jobs.single_flight import (
    SingleFlightDispatch,
    SingleFlightLease,
)
from kohakuterrarium.core.known_files.record import keep_known_files
from kohakuterrarium.core.memory.compaction import (
    NOTES_CHARS,
    notes_reserve,
    with_notes,
)
from kohakuterrarium.core.token_ledger import count_beside, reset_context_tokens
from kohakuterrarium.utils.async_utils import let_loop_run
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)

# Defaults for auto-compaction.
# max_tokens is the model's context window size. Set this to match
# the model you are using (e.g. 1050000 for gpt-6.2-sol, 200000 for Claude Haiku 4.5).
# threshold triggers compaction when prompt_tokens reaches this fraction
# of max_tokens. If context somehow exceeds max_tokens, emergency truncation.
DEFAULT_MAX_TOKENS = 256_000
DEFAULT_THRESHOLD = 0.80  # compact when prompt_tokens >= 80% of max_tokens
DEFAULT_TARGET = 0.50  # aim for 50% of max_tokens after compact
DEFAULT_KEEP_RECENT = 8  # keep last 8 turns raw (not summarized)

# Usage from an LLM round that STARTED before a splice can land long
# after it (long rounds outlive the cooldown). Within this window after
# a splice, a trigger must be corroborated by the live conversation.
STALE_USAGE_WINDOW_SECONDS = 900.0
# The longest pause after summaries that could not be written, one after another.
FAILED_PAUSE_SECONDS = 600.0
# A context grows by this factor before it is compacted again.
REGROWTH = 1.5


@dataclass
class CompactConfig:
    """Configuration for auto-compaction."""

    max_tokens: int = DEFAULT_MAX_TOKENS
    # A number of tokens beside the share of the window; the smaller one counts.
    at_most: int | None = None
    threshold: float = DEFAULT_THRESHOLD
    target: float = DEFAULT_TARGET
    keep_recent_turns: int = DEFAULT_KEEP_RECENT
    enabled: bool = True
    cooldown_seconds: float = 30.0
    # The model that writes the summary: ``None`` follows the setting for all
    # creatures, ``"inherit"`` is the creature's own.
    compact_model: str | None = None

    @property
    def window_share(self) -> int:
        """The prompt size that the window alone allows before compaction."""
        return int(self.max_tokens * self.threshold)

    @property
    def starts_at(self) -> int:
        """The prompt size at which compaction starts."""
        return min(self.window_share, self.at_most or self.window_share)

    @property
    def aims_at(self) -> int:
        """The prompt size a compaction works towards."""
        return int(min(self.max_tokens, self.at_most or self.max_tokens) * self.target)


def compact_config(stated: Any, window: int = DEFAULT_MAX_TOKENS) -> CompactConfig:
    """The ``compact:`` block of a creature; an empty key keeps its default.

    ``window`` is the context size of the model. Raises ConfigError for a limit that
    is no number, unless compaction is off.
    """
    for mistake in compact_mistakes("compact", stated):
        raise ConfigError(mistake)
    known = {field.name for field in fields(CompactConfig)}
    given = {k: v for k, v in (stated or {}).items() if k in known and v is not None}
    if is_number(window):
        given = {"max_tokens": window, **given}
    return CompactConfig(**given)


class CompactManager:
    """Manage non-blocking context compaction after LLM calls."""

    def __init__(self, config: CompactConfig | None = None):
        self.config = config or CompactConfig()
        self._dispatch = SingleFlightDispatch()
        self._compact_task: asyncio.Task | None = None
        self._active_lease: SingleFlightLease | None = None
        # Splice phase flag: once the atomic splice begins the round can
        # no longer be cancelled — ``cancel_compaction`` refuses then.
        self._splicing = False
        self._last_compact_time: float = 0
        # Compactions in a row that ended without a summary, and until when they rest.
        self._failures: int = 0
        self._rests_until: float = 0
        # The smallest prompt since the last compaction, first the one before it.
        self._smallest: int = 0
        self._compact_count: int = 0
        # Metadata of the running compaction; names events by id.
        self._pending_metadata: dict | None = None
        self._last_summary_error: str = ""
        # Who wrote the summary of the running round, and what it took.
        self._written: dict[str, Any] = {}
        # Hears of the tokens of a summary, for a host without a session.
        self.on_used: Callable[[dict[str, Any]], None] | None = None
        # Until then a context that compaction could not fit is sent as it is.
        self._next_fit_attempt: float = 0
        # Request size the running fit works from; None reads the last usage.
        self._fit_tokens: int | None = None
        # Why ``trigger_compact`` last returned ``False``. Read by the
        # ``/compact`` slash command (``builtins/user_commands/compact.py``)
        # to surface a precise reason instead of the generic "busy"
        # message. One of: ``""`` (success or never called),
        # ``"no_controller"``, ``"too_short"``, ``"busy"``.
        self._last_skip_reason: str = ""
        # References set by agent
        self._controller: Any = None
        self._agent: Any = None
        self._llm: Any = None
        self._session_store: Any = None
        self._output_router: Any = None
        self._agent_name: str = ""
        # Plugin manager (set by agent via _init_compact_manager when
        # plugins are wired up). Used for on_compact_start veto + the
        # on_compact_end notification. ``None`` = no-op.
        self._plugins: Any = None

    @property
    def is_compacting(self) -> bool:
        return self._dispatch.is_running

    def should_compact(self, prompt_tokens: int = 0) -> bool:
        """Check if compaction should be triggered.

        Uses prompt_tokens from the last LLM call; the size is estimated only
        for a service that never tells it.
        """
        if prompt_tokens <= 0:
            prompt_tokens = unreported_tokens(self._controller)
        if prompt_tokens > 0:
            self._smallest = min(self._smallest, prompt_tokens)
        if not self.config.enabled or self.is_compacting:
            return False
        if self._last_compact_time:
            elapsed = time.time() - self._last_compact_time
            # A clock that was set back counts as no pause at all.
            if 0 <= elapsed < self.config.cooldown_seconds:
                return False

        if prompt_tokens <= 0 or time.monotonic() < self._rests_until:
            return False
        if prompt_tokens < self._next_start():
            return False
        return not self._usage_is_stale_after_splice()

    def _rest_after_failure(self) -> None:
        """Wait longer with every summary in a row that could not be written."""
        pause = self.config.cooldown_seconds * 2 ** min(self._failures, 10)
        self._failures += 1
        self._rests_until = time.monotonic() + min(pause, FAILED_PAUSE_SECONDS)

    def _next_start(self) -> int:
        """Where compaction starts now: never before the context has grown again.

        What no compaction removes may be larger than ``at_most`` allows.
        """
        grown = min(int(self._smallest * REGROWTH), self.config.window_share)
        return max(self.config.starts_at, grown)

    async def ensure_fits(self) -> None:
        """Compact before a request whose context is larger than the window.

        Whatever built the history, the request sent next fits the window; one
        that compaction cannot shrink enough goes out for the provider to judge.
        """
        limit = self.config.max_tokens
        host = self._controller
        if not self.config.enabled or host is None:
            return
        size = request_tokens(host)
        if size <= limit:
            return
        # Summarizing cannot help a context whose fixed part alone is too large.
        if mandatory_tokens(host) > limit or time.monotonic() < self._next_fit_attempt:
            return
        await let_loop_run()
        if self.is_compacting:
            await self.wait_for_current()
            size = request_tokens(host)
            if size <= limit:
                return
        # Usage of an earlier request says nothing about a history edited since.
        self._fit_tokens = size
        try:
            if self.trigger_compact():
                await self.wait_for_current()
        finally:
            self._fit_tokens = None
        remaining = request_tokens(host)
        if remaining > limit:
            self._next_fit_attempt = time.monotonic() + self.config.cooldown_seconds
            logger.warning(
                "Context is still larger than the model window after compaction",
                agent=self._agent_name,
                estimated_tokens=remaining,
                window=limit,
            )

    def _usage_is_stale_after_splice(self) -> bool:
        """True when a claimed over-threshold usage can't be justified
        by the live conversation shortly after a splice (the usage came
        from a round that started pre-splice)."""
        if not self._last_compact_time or not self._controller:
            return False
        since = time.time() - self._last_compact_time
        if not 0 <= since <= STALE_USAGE_WINDOW_SECONDS:
            return False
        try:
            messages = self._controller.conversation.get_messages()
        except Exception:
            return False
        chars = sum(len(extract_message_text(m) or "") for m in messages)
        # ``chars // 2`` deliberately over-estimates tokens so only a
        # conversation FAR below threshold vetoes the trigger.
        return chars // 2 < self.config.starts_at

    def trigger_compact(self) -> bool:
        """Start compaction as a background task.

        Returns ``True`` only when this call actually dispatches the
        single allowed compact job. If another compact is already
        running, the attempt is ignored immediately and ``False`` is
        returned.

        Emits ``compact_start`` up-front, then runs background
        summarization, then ``compact_complete`` (or ``compact_skipped``
        if the conversation is too short to benefit).

        Pre-check short-conversation case BEFORE acquiring the
        single-flight lease or emitting ``compact_start``. Otherwise the
        UI gets stuck on a "compacting..." banner because the background
        task returns via the early-out in ``_run_compact`` without
        emitting a completion event. Terrariums hit this path often —
        the root agent's conversation is typically just orchestration so
        ``/compact`` on root has "nothing to compact".
        """
        if not self._controller:
            self._last_skip_reason = "no_controller"
            return False

        # Pre-check size. The same logic is replicated inside _run_compact
        # for the early-return path; we check here too so we can emit a
        # clean ``compact_skipped`` without flipping the compacting flag
        # or misleadingly showing a "compacting..." banner.
        conversation = self._controller.conversation
        messages = conversation.get_messages()
        boundary = self._compact_boundary(messages)
        if boundary <= 1:
            if self._output_router:
                self._output_router.notify_activity(
                    "compact_skipped",
                    "Not enough context to compact — nothing to summarize",
                    metadata={
                        "reason": "too_short",
                        "round": self._compact_count + 1,
                    },
                )
                # Wave B additive ``compact_decision`` — records that
                # the manager saw the pre-check and chose to skip.
                self._output_router.notify_activity(
                    "compact_decision",
                    f"[{self._agent_name}] skipped (too_short)",
                    metadata={
                        "reason": "too_short",
                        "tokens_before": 0,
                        "tokens_after": 0,
                        "skipped": True,
                    },
                )
            logger.info(
                "Compact skipped — conversation too short",
                agent=self._agent_name,
                message_count=len(messages),
                boundary=boundary,
            )
            self._last_skip_reason = "too_short"
            return False

        lease = self._dispatch.try_acquire()
        if lease is None:
            logger.debug(
                "Compact trigger ignored — already running",
                agent=self._agent_name,
            )
            self._last_skip_reason = "busy"
            if self._output_router:
                self._output_router.notify_activity(
                    "compact_decision",
                    f"[{self._agent_name}] ignored (busy)",
                    metadata={
                        "reason": "busy",
                        "tokens_before": 0,
                        "tokens_after": 0,
                        "skipped": True,
                    },
                )
            return False

        self._active_lease = lease

        # Emit compact_start immediately (before background task)
        if self._output_router:
            self._output_router.notify_activity(
                "compact_start",
                f"Compacting context (round {self._compact_count + 1})",
                metadata={"round": self._compact_count + 1},
            )
            # Wave B ``compact_decision`` — triggered path.
            self._output_router.notify_activity(
                "compact_decision",
                f"[{self._agent_name}] triggered",
                metadata={
                    "reason": "threshold",
                    "tokens_before": 0,
                    "tokens_after": 0,
                    "skipped": False,
                },
            )

        self._last_skip_reason = ""
        self._compact_task = asyncio.create_task(
            self._run_compact(lease, CompactPlan(conversation, messages, boundary))
        )
        self._compact_task.add_done_callback(
            lambda task: self._finalize_cancelled_task(task, lease)
        )
        logger.info(
            "Auto-compact triggered",
            agent=self._agent_name,
            compact_count=self._compact_count + 1,
        )
        return True

    def _emit_compact_skipped(self, reason: str, message: str) -> None:
        """Terminal for a started round that did not complete. Every
        ``compact_start`` must be closed by exactly one terminal
        (``compact_complete`` or ``compact_skipped``) — FE / TUI / rich
        CLI all keep a "compacting…" indicator open until one lands."""
        if self._output_router:
            self._output_router.notify_activity(
                "compact_skipped",
                message,
                metadata={
                    "reason": reason,
                    "round": self._compact_count + 1,
                    **self._written,
                },
            )

    def _finalize_cancelled_task(
        self, task: asyncio.Task, lease: SingleFlightLease
    ) -> None:
        """Settle cancellation before the compaction coroutine entered."""
        if not task.cancelled() or self._active_lease is not lease:
            return
        try:
            self._emit_compact_skipped("cancelled", "Compaction cancelled")
        finally:
            self._dispatch.release(lease)
            self._active_lease = None
            if self._compact_task is task:
                self._compact_task = None

    async def _run_compact(
        self, lease: SingleFlightLease | None = None, plan: CompactPlan | None = None
    ) -> None:
        """Background compaction task."""
        if lease is None:
            lease = self._dispatch.try_acquire()
            if lease is None:
                logger.debug(
                    "Compact run ignored — already running",
                    agent=self._agent_name,
                )
                return
        self._active_lease = lease
        terminal_sent = False
        abort_reason = "aborted"
        self._splicing = False
        self._written = {}
        try:
            await let_loop_run()
            conversation = self._controller.conversation
            messages = conversation.get_messages()

            boundary = (
                plan.boundary
                if plan is not None and plan.holds(conversation, messages)
                else self._compact_boundary(messages)
            )
            preferred_boundary = select_compact_boundary(
                messages, self.config.keep_recent_turns
            )
            if boundary <= 1:
                logger.debug("Not enough messages to compact")
                self._emit_compact_skipped(
                    "nothing_to_compact",
                    "Nothing to compact",
                )
                terminal_sent = True
                return

            # Compact zone: messages[1:boundary] (skip system at index 0)
            # Live zone: messages[boundary:]
            compact_messages = messages[1:boundary]

            live_turn_count = live_turn_window(
                messages, boundary, preferred_boundary, self.config.keep_recent_turns
            )

            if not compact_messages:
                self._emit_compact_skipped(
                    "nothing_to_compact",
                    "Nothing to compact",
                )
                terminal_sent = True
                return

            # What the summary covers is fixed here, while the turn goes on.
            follows = what_follows(messages[boundary:])
            captured, metadata = await self._capture(
                compact_messages, live_turn_count, newest_turn(messages)
            )
            text = await asyncio.to_thread(summary_input, captured) + follows
            source_path = (
                {tuple(pair) for pair in metadata["compact_source_path"]}
                if metadata["compact_source_path"]
                else None
            )

            # Plugin veto: ``on_compact_start`` is a vetoable callback.
            # Any plugin returning ``False`` skips this compaction cycle
            # (e.g. a plugin that just injected critical context).
            # ``on_compact_end`` will NOT fire in this case.
            context_length = conversation.get_context_length()
            if self._plugins is not None:
                proceed = await self._plugins.should_proceed(
                    "on_compact_start",
                    context_length=context_length,
                )
                if not proceed:
                    self._emit_compact_skipped(
                        "plugin_veto",
                        "Compaction vetoed by plugin",
                    )
                    terminal_sent = True
                    logger.info(
                        "Compact vetoed by plugin(s)",
                        agent=self._agent_name,
                    )
                    # Cooldown applies to vetos too. Without this, the
                    # next ``should_compact`` call would re-trigger
                    # immediately on every turn while the conversation
                    # stays above threshold — wasting LLM/plugin calls
                    # and emitting a flood of ``compact_skipped`` events.
                    self._last_compact_time = time.time()
                    return

            # Call LLM to summarize
            summary = await self._summarize(text)

            if not summary:
                logger.warning(
                    "Compact summarization failed — aborting to preserve context"
                )
                self._rest_after_failure()
                if self._output_router:
                    self._output_router.notify_activity(
                        "processing_error",
                        "[CompactError] Summarization failed — context preserved unchanged",
                        metadata={
                            "error_type": "CompactError",
                            "error": self._last_summary_error
                            or "Summarization LLM call failed. Context was NOT modified.",
                        },
                    )
                self._emit_compact_skipped(
                    "summary_failed",
                    "Summarization failed — context preserved unchanged",
                )
                terminal_sent = True
                return

            # Exact values of the summary before that the model left out.
            summary = await asyncio.to_thread(
                carry_over, earlier_summary(captured), summary, self._carried_tokens()
            )
            keeps_user = (
                boundary > preferred_boundary
                or (latest_user_index(messages) or boundary) < boundary
            )
            summarized = list(captured)
            if keeps_user and (kept := latest_user_index(messages[:boundary])):
                del summarized[kept - 1 : kept]
            words = await asyncio.to_thread(words_in, summarized)
            summary = await asyncio.to_thread(
                with_words, summary, words, self._carried_tokens()
            )

            # The summarizer ran for a while — /clear, attach, or an
            # edit flow may have REPLACED the controller's conversation
            # object. Splicing (and persisting) the captured detached
            # object would report success without compacting anything.
            if (
                self._controller is not None
                and self._controller.conversation is not conversation
            ):
                logger.warning(
                    "Compact aborted — conversation object replaced "
                    "while summarizing",
                    agent=self._agent_name,
                )
                self._emit_compact_skipped(
                    "conversation_replaced",
                    "Conversation was replaced while summarizing",
                )
                terminal_sent = True
                self._last_compact_time = time.time()
                return

            keep_known_files(self._agent or self._controller)

            # Atomic splice: replace compact zone with summary. Once it
            # begins the round can no longer be cancelled — it either
            # completes the swap or aborts on a shape change.
            self._splicing = True
            noted = with_notes(
                self._agent, summary, source_path, self.config.max_tokens
            )
            applied = self._splice_conversation(
                conversation,
                boundary,
                noted.text,
                expected_last=compact_messages[-1],
                expected_content=captured,
                retain_latest_user=keeps_user,
                source_path=source_path,
                result_event_ids=set(metadata["compact_result_event_ids"]),
                notes_chars=noted.added,
            )
            if not applied:
                logger.warning(
                    "Compact splice aborted — conversation changed shape "
                    "while summarizing",
                    agent=self._agent_name,
                )
                self._emit_compact_skipped(
                    "conversation_changed",
                    "Conversation changed while summarizing — will retry later",
                )
                terminal_sent = True
                self._last_compact_time = time.time()
                return

            self._failures, self._rests_until = 0, 0
            self._smallest = self._prompt_tokens()
            noted.mark_seen(self._agent)
            self._compact_count += 1
            self._last_compact_time = time.time()
            # The next round's usage still measures the pre-splice
            # prompt — drop it so it can't re-trigger a compact.
            if self._controller is not None:
                self._controller._last_usage = {}
            reset_context_tokens(self._agent)

            # The live zone survives the splice: shrink its stale tool output.
            after_compact(self._controller, self._agent)

            # Notify output for TUI/frontend display. The watermark
            # persisted below must observe queued turn events and the
            # compact_complete event queued by the notify, or resume
            # tail-replays events the compacted snapshot already contains.
            run = getattr(self._session_store, "run", None)
            if self._output_router:
                metadata["summary"] = noted.text
                metadata[NOTES_CHARS] = noted.added
                metadata |= self._written
                metadata["context_tokens"] = 0
                self._output_router.notify_activity(
                    "compact_complete",
                    f"Context auto-compact done (round {self._compact_count})",
                    metadata=metadata,
                )
            terminal_sent = True
            if self._output_router and callable(run):
                await run(lambda: None)

            # Save conversation snapshot with post-compact version
            # (The compact_complete event is already recorded by SessionOutput
            # via notify_activity above — no need to append_event separately.)
            if self._session_store:
                await persist_compacted_async(
                    self._session_store,
                    self._agent_name,
                    self._agent,
                    conversation,
                    self._compact_count,
                    self._last_compact_time,
                )

            logger.info(
                "Auto-compact complete",
                agent=self._agent_name,
                messages_compacted=boundary - 1,
                compact_round=self._compact_count,
            )

            # Fire on_compact_end callback on all plugins (observation
            # only — veto applies pre-compact only).
            if self._plugins is not None:
                await self._plugins.notify(
                    "on_compact_end",
                    summary=summary,
                    messages_removed=boundary - 1,
                )

        except ConversationSealedError:
            # A shutdown sealed the conversation: abandon without splicing,
            # persisting, or notifying plugins.
            abort_reason = "sealed"
            logger.info(
                "Compact abandoned — conversation sealed by shutdown",
                agent=self._agent_name,
            )
        except asyncio.CancelledError:
            abort_reason = "cancelled"
            logger.info("Compact cancelled", agent=self._agent_name)
        except Exception as e:
            abort_reason = "error"
            self._rest_after_failure()
            logger.error("Compact failed", agent=self._agent_name, error=str(e))
        finally:
            if not terminal_sent:
                try:
                    self._emit_compact_skipped(
                        abort_reason,
                        (
                            "Compaction abandoned — conversation sealed by shutdown"
                            if abort_reason == "sealed"
                            else f"Compaction {abort_reason}"
                        ),
                    )
                except Exception:  # pragma: no cover - defensive
                    pass
            self._dispatch.release(lease)
            self._splicing = False
            self._pending_metadata = None
            self._written = {}
            if self._active_lease is lease:
                self._active_lease = None
                self._compact_task = None

    async def _capture(
        self, messages: list, live_turn_count: int, newest: int | None
    ) -> tuple[list, dict]:
        """Detached copies of ``messages`` and the event coverage of those copies.

        A store replaced meanwhile numbers the events differently, in the live
        messages too, so the capture repeats from those against the new one.
        """
        while True:
            store = self._session_store
            captured = await detached_copies(messages)
            try:
                metadata = await capture_compact_metadata(
                    store,
                    self._agent_name,
                    self._agent,
                    captured,
                    live_turn_count,
                    self._compact_count + 1,
                    newest,
                )
            except Exception:
                if store is self._session_store:
                    raise
            else:
                if store is self._session_store:
                    self._pending_metadata = metadata
                    return captured, metadata

    def _prompt_tokens(self) -> int:
        """The size of the request that the running fit or the last turn sent."""
        usage = getattr(self._controller, "_last_usage", {}) or {}
        return self._fit_tokens or int(usage.get("prompt_tokens", 0) or 0)

    def _compact_boundary(self, messages: list) -> int:
        return select_compact_boundary(
            messages,
            self.config.keep_recent_turns,
            target_tokens=self.config.aims_at,
            prompt_tokens=self._prompt_tokens(),
            summary_tokens=self._summary_max_tokens()
            + 2 * self._carried_tokens()
            + notes_reserve(self._agent, self.config.max_tokens),
        )

    def _summary_max_tokens(self) -> int:
        """Return the output cap for the summarization request.

        The cap covers the model's reasoning as well as the summary text, and
        scales with the window so the request still fits near its ceiling.
        """
        max_context = max(int(self.config.max_tokens or DEFAULT_MAX_TOKENS), 1024)
        return max(512, min(16_384, max_context // 16))

    def _carried_tokens(self) -> int:
        """The most that facts of the summary before may add behind a new one.

        The user's own messages behind it may take as much again.
        """
        return self._summary_max_tokens() // 4

    async def _summarize(self, text: str) -> str:
        """Have the summary written; empty, with the error kept, when that fails."""
        if not self._llm:
            self._last_summary_error = (
                "No LLM available for compaction. Context was NOT modified."
            )
            return ""

        self._last_summary_error = ""
        writing = SummaryWriting(
            self._llm, self._summary_max_tokens(), self.config.max_tokens
        )
        try:
            return await writing.write(text, self.config.compact_model)
        except Exception as e:
            also = ""
            if writing.failed:
                also = " ({model} before it: {error})".format(**writing.failed)
            refusal = refusal_of(e, self._llm)
            self._last_summary_error = "\n".join(
                [
                    *([refusal.plain()] if refusal else []),
                    f"Summarization LLM call failed: {e}{also}. Context was NOT modified.",
                ]
            )
            logger.error(
                "Summarization LLM call failed",
                error=str(e),
                summary_max_tokens=self._summary_max_tokens(),
            )
            return ""
        finally:
            self._written = writing.told()
            if writing.used:
                self._written |= count_beside(self._agent, writing.used)
                if self.on_used is not None:
                    self.on_used(writing.used)

    def _splice_conversation(
        self,
        conversation: Any,
        boundary: int,
        summary: str,
        expected_last: Any = None,
        expected_content: list | None = None,
        retain_latest_user: bool = False,
        source_path: set[tuple[int, int]] | None = None,
        result_event_ids: set[int] | None = None,
        notes_chars: int = 0,
    ) -> bool:
        """Atomic splice — see :func:`compact_splice.splice_conversation`."""
        return splice_conversation(
            conversation,
            boundary,
            summary,
            self._compact_count + 1,
            expected_last=expected_last,
            expected_content=expected_content,
            retain_latest_user=retain_latest_user,
            source_path=source_path,
            result_event_ids=result_event_ids,
            notes_chars=notes_chars,
        )

    async def wait_for_current(self) -> None:
        """Await the in-flight compact round, if any.

        A round cancelled by :meth:`cancel_compaction` counts as settled;
        a cancellation aimed at THIS waiter (client disconnect) re-raises."""
        task = self._compact_task
        if task is not None and not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                if task.cancelled() and not cancellation_requested(
                    asyncio.current_task()
                ):
                    return
                raise
            except Exception:
                pass

    async def cancel(self) -> None:
        """Cancel and settle the currently tracked compaction task."""
        task, lease = self._compact_task, self._active_lease
        if task is None:
            return
        if not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        if lease is not None:
            self._finalize_cancelled_task(task, lease)
        if self._compact_task is task:
            self._compact_task = None

    async def cancel_compaction(self) -> str:
        """Cancel the in-flight compaction round for a history mutation.

        Returns ``"cancelled"`` when a running round was cancelled before its
        splice, ``"idle"`` when nothing runs. Raises
        ``HistoryMutationConflictError`` (``compaction_finishing``) once the
        splice has started: the round completes and cannot be stopped."""
        if self._compact_task is None or self._compact_task.done():
            return "idle"
        if self._splicing:
            raise HistoryMutationConflictError(
                "Compaction is finishing its splice and cannot be cancelled",
                code="compaction_finishing",
            )
        await self.cancel()
        return "cancelled"
