"""A job runs whether or not its record can be committed."""

from pathlib import Path

from kohakuterrarium.core.jobs.durable import commit_records
from kohakuterrarium.session.store import SessionStore


async def test_commit_covers_records_still_queued(tmp_path: Path):
    store = SessionStore(
        tmp_path / "s.kohakutr", flush_every_n_events=0, flush_every_n_seconds=0
    )
    try:
        store.submit(store.append_event, "scribe", "tool_call", {"name": "work"})
        await commit_records(store)
        assert store._unflushed_event_count == 0
        assert [e["name"] for e in store.get_events("scribe")] == ["work"]
    finally:
        store.close()


async def test_a_missing_or_closed_store_does_not_stop_the_job(tmp_path: Path):
    await commit_records(None)
    store = SessionStore(tmp_path / "s.kohakutr")
    store.close()
    await commit_records(store)
