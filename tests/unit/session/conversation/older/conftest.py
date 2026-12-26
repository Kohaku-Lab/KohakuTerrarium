"""A store for conversations as KT saved them earlier."""

import pytest

from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close(update_status=False)
