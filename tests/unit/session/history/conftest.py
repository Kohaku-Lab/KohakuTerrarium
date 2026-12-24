"""An empty session file to record into."""

import pytest

from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close(update_status=False)
