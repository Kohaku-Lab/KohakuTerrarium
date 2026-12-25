"""Aggregations over the session-index sidecar.

Both HTTP and programmatic statistics are derived solely from cached index
entries; no session database is opened. The returned keys and recency buckets
form a stable frontend contract.
"""

import time
from collections import Counter
from collections.abc import Collection
from datetime import datetime
from typing import Any

from kohakuterrarium.session import run_state
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex

_RECENCY_BUCKETS = ("1d", "7d", "30d", "older")
RUNNING = "running"
STOPPED = "stopped"
# What became of a session that was running when its process ended.
_LEFT_RUNNING = {
    run_state.STOP_CRASH: "crashed",
    run_state.STOP_SHUTDOWN: "shutdown",
    run_state.STOP_AWAY: "away",
}


def _empty() -> dict[str, Any]:
    return {
        "count": 0,
        "by_config_type": {},
        "by_status": {},
        "by_recency": {b: 0 for b in _RECENCY_BUCKETS},
        "by_format_version": {},
        "agents_top": [],
    }


def _to_ts(s: str) -> float | None:
    """Parse ISO-8601 text to epoch seconds, accepting ``Z`` on Python 3.10."""
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _status(entry: dict[str, Any], running: Collection[str] | None) -> str:
    """Where a session stands now, as the History list says it.

    ``running`` are the names of those that run; without it the saved record says so.
    """
    if running is not None and entry["name"] in running:
        return RUNNING
    reason = run_state.saved_stop_reason(entry)
    if reason in _LEFT_RUNNING:
        return _LEFT_RUNNING[reason]
    live = running is None and (entry.get("lifecycle") or {}).get("live")
    return RUNNING if live and not reason else STOPPED


def aggregate_stats(
    index: SessionIndex | JoinedIndex, running: Collection[str] | None = None
) -> dict[str, Any]:
    """Count the sessions of an index in one scan; ``running`` names those that run now."""
    by_config_type: Counter = Counter()
    by_status: Counter = Counter()
    by_format: Counter = Counter()
    agents_counter: Counter = Counter()
    by_recency = {b: 0 for b in _RECENCY_BUCKETS}

    now = time.time()
    count = 0

    for entry in index.matching():
        count += 1
        by_config_type[entry.get("config_type") or "unknown"] += 1
        by_status[_status(entry, running)] += 1
        by_format[str(entry.get("format_version", 1))] += 1
        for agent in entry.get("agents") or []:
            if agent:
                agents_counter[agent] += 1
        ts = _to_ts(entry.get("last_active") or entry.get("created_at") or "")
        if ts is not None:
            age = now - ts
            if age >= 0:
                if age < 86400:
                    by_recency["1d"] += 1
                elif age < 86400 * 7:
                    by_recency["7d"] += 1
                elif age < 86400 * 30:
                    by_recency["30d"] += 1
                else:
                    by_recency["older"] += 1

    if count == 0:
        return _empty()

    return {
        "count": count,
        "by_config_type": dict(by_config_type),
        "by_status": dict(by_status),
        "by_recency": by_recency,
        "by_format_version": dict(by_format),
        "agents_top": [list(p) for p in agents_counter.most_common(5)],
    }
