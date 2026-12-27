"""A job runs whether or not its record can be committed."""

from pathlib import Path

from kohakuterrarium.core.jobs.durable import commit_records
from kohakuterrarium.session.store import SessionStore


async def test_a_missing_or_closed_store_does_not_stop_the_job(tmp_path: Path):
    await commit_records(None)
    store = SessionStore(tmp_path / "s.kohakutr")
    store.close()
    await commit_records(store)
