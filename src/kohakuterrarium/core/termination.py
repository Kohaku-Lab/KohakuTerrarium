"""Built-in and plugin-defined conditions for ending agent execution."""

import time
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING, Any, Callable

from kohakuterrarium.core.config.check.wording import (
    A_MAPPING,
    A_NUMBER,
    A_TEXT,
    is_number,
    wrong_kind,
    wrong_list,
)
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.work_clock import WaitGroup, WorkClock

if TYPE_CHECKING:
    from kohakuterrarium.core.scratchpad import Scratchpad
    from kohakuterrarium.modules.plugin.manager.manager import PluginManager

logger = get_logger(__name__)


@dataclass(frozen=True)
class TerminationDecision:
    """Represent a plugin's vote to stop and its user-visible reason."""

    should_stop: bool
    reason: str = ""


@dataclass
class TerminationContext:
    """Provide plugin checkers a detached snapshot of relevant run state."""

    turn_count: int
    elapsed: float
    idle_time: float
    last_output: str
    scratchpad: "Scratchpad | None" = None
    recent_tool_results: list[Any] = field(default_factory=list)


def termination_config(limits: Any) -> "TerminationConfig":
    """The ``termination:`` block of a creature; an empty key sets no limit.

    Raises ConfigError for a limit that is no number.
    """
    if limits and not isinstance(limits, dict):
        example = "termination: {max_turns: 20}"
        raise ConfigError(wrong_kind("termination", limits, A_MAPPING, example))
    stated = {key: value for key, value in (limits or {}).items() if value is not None}
    for key in ("max_turns", "max_tokens", "max_duration", "idle_timeout"):
        if not is_number(stated.get(key, 0)):
            example = f"{key}: 20"
            wrong = wrong_kind(f"termination.{key}", stated[key], A_NUMBER, example)
            raise ConfigError(wrong)
    words = stated.get("keywords", [])
    if words and not (
        isinstance(words, (list, str, dict)) and all(isinstance(w, str) for w in words)
    ):
        example = "keywords: [DONE]"
        wanted = "a list of texts"
        raise ConfigError(
            wrong_list("termination.keywords", words, wanted, example, A_TEXT)
        )
    known = {field.name for field in fields(TerminationConfig)}
    return TerminationConfig(**{k: v for k, v in stated.items() if k in known})


@dataclass
class TerminationConfig:
    """Configure optional conditions where any match terminates the run."""

    max_turns: int = 0
    # Input and output of every model call, with sub-agents and compaction.
    max_tokens: int = 0
    max_duration: float = 0  # seconds, without waits for a person's answer
    idle_timeout: float = 0  # seconds in which the creature only waits
    keywords: list[str] = field(default_factory=list)


class TerminationChecker:
    """Track run progress and evaluate configured termination conditions."""

    def __init__(self, config: TerminationConfig):
        self.config = config
        self._turn_count: int = 0
        self._start_time: float = 0.0
        self._last_activity: float = 0.0
        self._terminated: bool = False
        self._reason: str = ""
        self._parts: dict[str, Any] = {}
        self._tokens = 0
        # Tokens reported so far by each running sub-agent.
        self._job_tokens: dict[str, int] = {}
        self._plugin_manager: "PluginManager | None" = None
        # Agent-supplied references keep checker evaluation independent of Agent.
        self._scratchpad_ref: "Scratchpad | None" = None
        self._recent_tool_results: list[Any] = []
        self._clock = WorkClock()
        self._waits: WaitGroup | None = None

    def attach_waits(self, waits: WaitGroup) -> None:
        """Leave the time ``waits`` is paused out of the elapsed time."""
        if self._waits is not None:
            self._waits.leave(self._clock)
        self._waits = waits
        waits.join(self._clock)

    def attach_plugins(self, manager: "PluginManager | None") -> None:
        """Wire a PluginManager so plugin-supplied checkers vote."""
        self._plugin_manager = manager

    def attach_scratchpad(self, scratchpad: "Scratchpad | None") -> None:
        """Supply the scratchpad reference passed to plugin checkers."""
        self._scratchpad_ref = scratchpad

    def record_tool_result(self, result: Any) -> None:
        """Record a completed tool result (kept as a short tail)."""
        self._recent_tool_results.append(result)
        if len(self._recent_tool_results) > 16:
            self._recent_tool_results = self._recent_tool_results[-16:]

    def start(self) -> None:
        """Reset counters and begin timing a new agent run."""
        self._start_time = time.monotonic()
        waits, self._waits = self._waits, None
        if waits is not None:
            waits.leave(self._clock)
        self._clock = WorkClock()
        if waits is not None:
            self.attach_waits(waits)
        self._last_activity = self._start_time
        self._turn_count = 0
        self._terminated = False
        self._reason = ""
        self._parts = {}
        self._tokens = 0
        self._job_tokens = {}
        self._recent_tool_results = []
        logger.debug("Termination checker started", config=str(self.config))

    def record_turn(self) -> None:
        """Record a controller turn."""
        self._turn_count += 1
        self._last_activity = time.monotonic()

    def record_activity(self) -> None:
        """Record any activity (resets idle timer)."""
        self._last_activity = time.monotonic()

    def count_tokens(self, used: Mapping[str, Any]) -> None:
        """Count one model call of the creature itself."""
        self._tokens += _tokens_of(used)

    def count_job_tokens(self, job_id: str, used: Mapping[str, Any]) -> None:
        """Count what the sub-agent ``job_id`` has used; ``used`` is its running total."""
        total = _tokens_of(used)
        before = self._job_tokens.get(job_id, 0)
        # A sub-agent that is continued counts from zero again.
        self._tokens += total - before if total >= before else total
        self._job_tokens[job_id] = total

    def tokens_used_up(self) -> bool:
        """Whether the model calls since the start have reached ``max_tokens``."""
        if self._terminated or not 0 < self.config.max_tokens <= self._tokens:
            return self._terminated
        limit = self.config.max_tokens
        reason = f"Max tokens reached ({self._tokens} of {limit})"
        return self._end(reason, code="max_tokens", count=self._tokens, limit=limit)

    def idle_too_long(self) -> bool:
        """Whether nothing has happened for ``idle_timeout`` seconds."""
        if self._terminated or self.config.idle_timeout <= 0:
            return self._terminated
        idle = time.monotonic() - self._last_activity
        if idle < self.config.idle_timeout:
            return False
        seconds = self.config.idle_timeout
        reason = f"Idle timeout ({idle:.1f}s)"
        return self._end(reason, code="idle_timeout", seconds=seconds)

    def _end(self, reason: str, **parts: Any) -> bool:
        self._terminated = True
        self._reason = reason
        self._parts = parts
        logger.info("Termination: %s", reason)
        return True

    def should_terminate(self, last_output: str = "") -> bool:
        """Return whether a built-in condition or plugin vote stops the run.

        Built-ins take precedence; plugins vote only when no built-in condition has
        already terminated execution.
        """
        if self._terminated:
            return True

        now = time.monotonic()

        if self.config.max_turns > 0 and self._turn_count >= self.config.max_turns:
            reason = f"Max turns reached ({self._turn_count})"
            return self._end(reason, code="max_turns", count=self._turn_count)

        if self.tokens_used_up():
            return True

        if self.config.max_duration > 0:
            elapsed = self.elapsed
            if elapsed >= self.config.max_duration:
                reason = f"Max duration reached ({elapsed:.1f}s)"
                seconds = self.config.max_duration
                return self._end(reason, code="max_duration", seconds=seconds)

        if self.idle_too_long():
            return True

        if self.config.keywords and last_output:
            for keyword in self.config.keywords:
                if keyword in last_output:
                    reason = f"Keyword detected: {keyword}"
                    return self._end(reason, code="keyword", keyword=keyword)

        if self._plugin_manager is not None:
            decision = self._run_plugin_checkers(last_output, now)
            if decision is not None and decision.should_stop:
                return self._end(decision.reason or "Plugin vetoed continuation")

        return False

    def _run_plugin_checkers(
        self, last_output: str, now: float
    ) -> TerminationDecision | None:
        """Return the first positive plugin termination vote."""
        manager = self._plugin_manager
        if manager is None:
            return None
        try:
            checkers: list[tuple[str, Callable[[Any], Any]]] = (
                manager.collect_termination_checkers()
            )
        except Exception as e:  # pragma: no cover - plugin failure cannot stop run
            logger.warning(
                "Failed to collect plugin termination checkers",
                error=str(e),
                exc_info=True,
            )
            return None
        if not checkers:
            return None

        ctx = TerminationContext(
            turn_count=self._turn_count,
            elapsed=self.elapsed,
            idle_time=now - self._last_activity if self._last_activity else 0.0,
            last_output=last_output,
            scratchpad=self._scratchpad_ref,
            recent_tool_results=list(self._recent_tool_results),
        )
        for name, fn in checkers:
            try:
                decision = fn(ctx)
            except Exception as e:
                logger.warning(
                    "Plugin termination checker raised",
                    plugin_name=name,
                    error=str(e),
                    exc_info=True,
                )
                continue
            if decision is None:
                continue
            if not isinstance(decision, TerminationDecision):
                logger.warning(
                    "Plugin termination checker returned non-TerminationDecision",
                    plugin_name=name,
                    returned_type=type(decision).__name__,
                )
                continue
            if decision.should_stop:
                return decision
        return None

    def force_terminate(self, reason: str) -> None:
        """Terminate immediately with an externally supplied reason."""
        self._end(reason)

    @property
    def reason(self) -> str:
        """Return the termination reason, or an empty string while active."""
        return self._reason

    @property
    def reason_parts(self) -> dict[str, Any]:
        """The reason as a ``code`` with its figures, for pages that translate it."""
        return dict(self._parts)

    @property
    def turn_count(self) -> int:
        """Return the number of recorded controller turns."""
        return self._turn_count

    @property
    def elapsed(self) -> float:
        """Seconds since tracking started, without waits for a person's answer."""
        if self._start_time == 0:
            return 0.0
        return self._clock.spent

    @property
    def is_active(self) -> bool:
        """Return whether any built-in or plugin condition is configured."""
        c = self.config
        if (
            c.max_turns
            or c.max_tokens
            or c.max_duration
            or c.idle_timeout
            or c.keywords
        ):
            return True
        if self._plugin_manager is not None:
            try:
                return bool(self._plugin_manager.collect_termination_checkers())
            except Exception:  # pragma: no cover - broken plugins count as inactive
                return False
        return False


def _tokens_of(used: Mapping[str, Any]) -> int:
    return sum(int(used.get(k) or 0) for k in ("prompt_tokens", "completion_tokens"))
