"""Unit tests for :mod:`kohakuterrarium.studio.sessions.summary.edit`."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.summary import edit
from kohakuterrarium.studio.sessions.summary.record import read_summary


@pytest.fixture
def store(tmp_path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    s.init_meta("s", "agent", "", str(tmp_path), ["main"])
    s.save_conversation("main", [{"role": "user", "content": "Tune the cache sizes"}])
    yield s
    s.close(update_status=False)


async def test_user_text_is_stored_cleaned_and_empty_text_clears_it(store):
    written = await edit.set_user_summary(store, '  "Cache   tuning"  ')
    assert (written["text"], written["source"]) == ("Cache tuning", "user")
    assert read_summary(store) == written
    assert await edit.set_user_summary(store, "   ") == {}
    assert read_summary(store) == {}
