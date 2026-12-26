"""Unit tests for :mod:`kohakuterrarium.core.session` (Session + registry)."""

import pytest

import kohakuterrarium.core.session as session_mod
from kohakuterrarium.core.session import (
    Session,
    get_session,
    remove_session,
    set_session,
)


@pytest.mark.parametrize("key", ["alice", None])
def test_everybody_who_asks_for_a_key_gets_the_same_session(monkeypatch, key):
    monkeypatch.setattr(session_mod, "_sessions", {})
    first = get_session(key)
    assert get_session(key) is first
    given = Session(key="given")
    set_session(given, key)
    assert get_session(key) is given
    remove_session(key)
    assert get_session(key) not in (first, given)
