"""Aggregate process-wide runtime metrics for serving snapshots.

The metrics hook feeds in-memory counters, bounded sliding histograms, token
totals, and throughput buckets for one serving process; those of several processes
add up to one snapshot. Label values are kept
to controlled runtime dimensions, and histogram access is locked so percentile
snapshots remain consistent while writers continue recording samples.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.metrics_hook import metrics as _hook
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Each window defines its label, duration, and bucket width.
WINDOWS: list[tuple[str, int, int]] = [
    ("5m", 5 * 60, 5),
    ("1h", 60 * 60, 60),
]

# Bounded deques prevent high-volume series from growing without limit.
MAX_SAMPLES_PER_SERIES = 4096


# A window tells its values by this many of them, evenly taken from all in their order.
MAX_POINTS = 201


@dataclass
class _Histogram:
    """Store bounded timestamped samples for one metric-label series."""

    samples: deque[tuple[float, float]] = field(
        default_factory=lambda: deque(maxlen=MAX_SAMPLES_PER_SERIES)
    )
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def observe(self, value: float, ts: float | None = None) -> None:
        """Append a sample using the supplied or current monotonic timestamp."""
        ts = ts if ts is not None else time.monotonic()
        with self._lock:
            self.samples.append((ts, value))

    def window(self, window_seconds: int) -> dict[str, Any]:
        """The samples of the trailing window: ``n``, ``sum`` and some ``points``."""
        cutoff = time.monotonic() - window_seconds
        # Copy under the lock, then sort outside it to minimize writer blocking.
        with self._lock:
            values = [v for ts, v in self.samples if ts >= cutoff]
        values.sort()
        points = values
        if len(values) > MAX_POINTS:
            last = MAX_POINTS - 1
            points = [_percentile(values, i / last) for i in range(MAX_POINTS)]
        return {"n": len(values), "sum": sum(values), "points": points}


def _percentile(sorted_values: list[float], q: float) -> float:
    """Return an interpolated percentile from ascending values.

    ``q`` must be between zero and one. Empty input returns zero.
    """
    if not sorted_values:
        return 0.0
    wanted = q * (len(sorted_values) - 1)
    low = int(wanted)
    value, above = (
        sorted_values[low],
        sorted_values[min(low + 1, len(sorted_values) - 1)],
    )
    return float(value + (above - value) * (wanted - low))


def _weighted_percentile(points: list[tuple[float, float]], q: float) -> float:
    """The percentile of ascending values that each stand for ``weight`` samples."""
    if not points:
        return 0.0
    wanted = q * (sum(weight for _, weight in points) - 1)
    before, passed = None, 0.0
    for value, weight in points:
        at = passed + (weight - 1) / 2
        if at >= wanted:
            if before is None:
                return float(value)
            low, low_at = before
            part = (wanted - low_at) / (at - low_at) if at > low_at else 1.0
            return float(low + (value - low) * part)
        before, passed = (value, at), passed + weight
    return float(points[-1][0])


@dataclass
class _RateBucket:
    """Store bounded monotonic event counts for throughput sparklines."""

    bucket_seconds: int
    capacity: int  # Maximum number of time buckets retained.
    buckets: deque[tuple[float, int]] = field(default_factory=deque)

    def add(self, ts: float | None = None) -> None:
        """Increment the bucket containing the supplied or current timestamp."""
        ts = ts if ts is not None else time.monotonic()
        bucket_start = (int(ts) // self.bucket_seconds) * self.bucket_seconds
        if self.buckets and self.buckets[-1][0] == bucket_start:
            head = self.buckets[-1]
            self.buckets[-1] = (head[0], head[1] + 1)
        else:
            self.buckets.append((bucket_start, 1))
        while len(self.buckets) > self.capacity:
            self.buckets.popleft()

    def ages(self, window_seconds: int) -> list[list[int]]:
        """The bucket counts within the trailing window, each after how old it is."""
        now = int(time.monotonic())
        newest = now // self.bucket_seconds
        buckets = list(self.buckets)
        return [
            [newest - int(ts) // self.bucket_seconds, count]
            for ts, count in buckets
            if ts >= now - window_seconds
        ]


class ProcessMetrics:
    """Collect counters, latency distributions, and throughput rates.

    Metrics are keyed by controlled label tuples. Histograms retain bounded
    timestamped samples, while top-level event kinds use one rate series each.
    """

    def __init__(self) -> None:
        self.key = uuid4().hex
        self.started_at = time.time()
        self._counters: dict[str, dict[tuple[str, ...], float]] = defaultdict(
            lambda: defaultdict(int)
        )
        self._histograms: dict[str, dict[tuple[str, ...], _Histogram]] = defaultdict(
            dict
        )
        # Five-second buckets retain five minutes of sparkline history.
        self._rates: dict[str, _RateBucket] = {
            kind: _RateBucket(bucket_seconds=5, capacity=60)
            for kind in ("llm", "tool", "subagent", "error")
        }

    def observe_llm(
        self,
        provider: str,
        model: str,
        status: str,
        duration_ms: float,
        agent: str | None = None,
    ) -> None:
        """Record one LLM call and its response duration."""
        provider = provider or "unknown"
        model = model or "unknown"
        self._inc("llm_calls_total", (provider, model, status))
        self._observe(
            "llm_response_ms",
            (provider, model),
            duration_ms,
        )
        self._rates["llm"].add()

    def observe_tokens(
        self,
        provider: str,
        model: str,
        prompt: int = 0,
        completion: int = 0,
        cache_read: int = 0,
        cache_write: int = 0,
        agent: str | None = None,
        cost: Mapping[str, float] | None = None,
    ) -> None:
        """Add nonzero token usage and its cost by provider, model, and kind."""
        provider = provider or "unknown"
        model = model or "unknown"
        if prompt:
            self._add("tokens_total", (provider, model, "prompt"), int(prompt))
        if completion:
            self._add("tokens_total", (provider, model, "completion"), int(completion))
        if cache_read:
            self._add("tokens_total", (provider, model, "cache_read"), int(cache_read))
        if cache_write:
            self._add(
                "tokens_total", (provider, model, "cache_write"), int(cache_write)
            )
        for name, value in (cost or {}).items():
            if value:
                self._add("cost_total", (provider, model, name), value)

    def observe_tool(
        self,
        tool: str,
        status: str,
        duration_ms: float,
        agent: str | None = None,
    ) -> None:
        """Record one tool call and its execution duration."""
        tool = tool or "unknown"
        self._inc("tool_calls_total", (tool, status))
        self._observe("tool_exec_ms", (tool,), duration_ms)
        self._rates["tool"].add()

    def observe_subagent(
        self,
        name: str,
        status: str,
        duration_ms: float,
        agent: str | None = None,
    ) -> None:
        """Record one sub-agent run and its duration."""
        name = name or "unknown"
        self._inc("subagent_runs_total", (name, status))
        self._observe("subagent_duration_ms", (name,), duration_ms)
        self._rates["subagent"].add()

    def observe_error(self, source: str, agent: str | None = None) -> None:
        """Record one runtime error by source."""
        source = source or "unknown"
        self._inc("errors_total", (source,))
        self._rates["error"].add()

    def observe_plugin_hook(
        self,
        plugin: str,
        hook: str,
        duration_ms: float,
        agent: str | None = None,
    ) -> None:
        """Record a plugin hook duration by plugin and hook name."""
        plugin = plugin or "unknown"
        hook = hook or "unknown"
        self._observe("plugin_hook_ms", (plugin, hook), duration_ms)

    def snapshot(self) -> dict[str, Any]:
        """Return a current JSON-serializable snapshot of all metric series."""
        return added_up([self.told()])

    def told(self) -> dict[str, Any]:
        """What this process adds to a snapshot; ``process`` names it.

        Takes a while after many calls, so it runs in a thread beside those who record.
        """
        return {
            "process": self.key,
            "uptime_s": int(time.time() - self.started_at),
            "counters": self._snapshot_counters(),
            "windows": self._windows(),
            "rates": {kind: one.ages(5 * 60) for kind, one in self._rates.items()},
        }

    def _snapshot_counters(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for name, label_map in list(self._counters.items()):
            series = list(label_map.items())
            out[name] = {"|".join(labels): count for labels, count in series}
        return out

    def _windows(self) -> dict[str, dict[str, dict[str, Any]]]:
        out: dict[str, dict[str, dict[str, Any]]] = {}
        for name, label_map in list(self._histograms.items()):
            inner: dict[str, dict[str, Any]] = {}
            for labels, hist in list(label_map.items()):
                key = "|".join(labels)
                inner[key] = {
                    win_label: hist.window(win_seconds)
                    for win_label, win_seconds, _ in WINDOWS
                }
            out[name] = inner
        return out

    def _inc(self, name: str, labels: tuple[str, ...]) -> None:
        self._counters[name][labels] = self._counters[name].get(labels, 0) + 1

    def _add(self, name: str, labels: tuple[str, ...], value: float) -> None:
        self._counters[name][labels] = self._counters[name].get(labels, 0) + value

    def _observe(self, name: str, labels: tuple[str, ...], duration_ms: float) -> None:
        bucket = self._histograms[name].get(labels)
        if bucket is None:
            bucket = _Histogram()
            self._histograms[name][labels] = bucket
        bucket.observe(duration_ms)


def added_up(told: Collection[Mapping[str, Any]]) -> dict[str, Any]:
    """The snapshot of what processes :meth:`~ProcessMetrics.told`, each counted once.

    ``uptime_s`` is that of the one that has run longest. The rates go from the oldest
    bucket that any of them has to the newest.
    """
    parts = list({one["process"]: one for one in told}.values())
    counters: dict[str, dict[str, float]] = {}
    windows: dict[str, dict[str, dict[str, list]]] = {}
    ages: dict[str, dict[int, int]] = {}
    for part in parts:
        for name, series in part["counters"].items():
            into = counters.setdefault(name, {})
            for labels, count in series.items():
                into[labels] = into.get(labels, 0) + count
        for name, series in part["windows"].items():
            for labels, by_window in series.items():
                into = windows.setdefault(name, {}).setdefault(labels, {})
                for label, window in by_window.items():
                    into.setdefault(label, []).append(window)
        for kind, buckets in part["rates"].items():
            into = ages.setdefault(kind, {})
            for age, count in buckets:
                into[age] = into.get(age, 0) + count
    return {
        "uptime_s": max((part["uptime_s"] for part in parts), default=0),
        "counters": counters,
        "histograms": {
            name: {
                labels: {label: _summary(found) for label, found in by_window.items()}
                for labels, by_window in series.items()
            }
            for name, series in windows.items()
        },
        "rates": {
            kind: [found[age] for age in sorted(found, reverse=True)]
            for kind, found in ages.items()
        },
    }


def _summary(windows: list[Mapping[str, Any]]) -> dict[str, Any]:
    n = sum(window["n"] for window in windows)
    points = sorted(
        (value, window["n"] / len(window["points"]))
        for window in windows
        for value in window["points"]
    )
    return {
        "n": n,
        "p50_ms": round(_weighted_percentile(points, 0.50), 2),
        "p95_ms": round(_weighted_percentile(points, 0.95), 2),
        "p99_ms": round(_weighted_percentile(points, 0.99), 2),
        "avg_ms": round(sum(window["sum"] for window in windows) / n if n else 0.0, 2),
    }


_aggregator: ProcessMetrics | None = None


def get_aggregator() -> ProcessMetrics:
    """Return the process aggregator, creating and subscribing it once."""
    global _aggregator
    if _aggregator is None:
        _aggregator = ProcessMetrics()
        _hook.subscribe(_aggregator)
    return _aggregator


def reset_aggregator_for_tests() -> None:
    """Unsubscribe and clear the process aggregator for test isolation."""
    global _aggregator
    if _aggregator is not None:
        _hook.unsubscribe(_aggregator)
    _aggregator = None
