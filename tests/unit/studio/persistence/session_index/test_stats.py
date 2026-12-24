"""The numbers of all sessions, counted from the index alone."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.session import run_state
from kohakuterrarium.studio.persistence.session_index import stats
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex

DAY = 86400
NOW = datetime(2026, 5, 1, tzinfo=timezone.utc).timestamp()


def _iso(age: float) -> str:
    return datetime.fromtimestamp(NOW - age, tz=timezone.utc).isoformat()


def test_the_numbers_of_all_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(run_state, "BOOT_ID", "now")
    monkeypatch.setattr(stats.time, "time", lambda: NOW)
    index = SessionIndex(tmp_path / ".kt-index.kvault")
    try:
        assert stats.aggregate_stats(index)["count"] == 0
        for number, row in enumerate(
            [
                {"last_active": _iso(3600), "agents": ["alice", "bob"]},
                {
                    "last_active": _iso(3 * DAY).replace("+00:00", "Z"),
                    "agents": ["bob"],
                },
                {"created_at": _iso(10 * DAY), "config_type": "terrarium"},
                {"last_active": _iso(90 * DAY), "lifecycle": {"boot_id": "earlier"}},
                # Neither of these has an age.
                {"last_active": _iso(-DAY), "status": "", "config_type": ""},
                {"last_active": "not a date", "status": "paused", "agents": [""]},
            ]
        ):
            life = {"live": True, "boot_id": "now", **row.pop("lifecycle", {})}
            given = {"config_type": "agent", "status": "running", "agents": []}
            given |= {"last_active": "", "created_at": "", **row}
            index.upsert(
                SessionIndexEntry(
                    filename=f"{number}.kohakutr",
                    name=str(number),
                    file_mtime=1.0,
                    file_size=1,
                    preview="",
                    config_path="",
                    pwd="",
                    format_version=1 + number % 2,
                    node_id="",
                    lifecycle=life,
                    **given,
                )
            )
        told = stats.aggregate_stats(index)
    finally:
        index.close()
    average = told.pop("average_age_seconds")
    assert average == pytest.approx((3600 + 3 * DAY + 10 * DAY + 90 * DAY) / 4)
    assert told == {
        "count": 6,
        "by_config_type": {"agent": 4, "terrarium": 1, "unknown": 1},
        "by_status": {"running": 3, "crashed": 1, "unknown": 1, "paused": 1},
        "by_recency": {"1d": 1, "7d": 1, "30d": 1, "older": 1},
        "by_format_version": {"1": 3, "2": 3},
        "agents_top": [["bob", 2], ["alice", 1]],
    }
