"""Unit tests for :mod:`kohakuterrarium.core.session` (Session + registry)."""

import pytest

import kohakuterrarium.core.session as session_mod
from kohakuterrarium.core.session import (
    Session,
    get_session,
    list_sessions,
    remove_session,
    set_session,
)


@pytest.fixture(autouse=True)
def _isolated_registry(monkeypatch):
    """The session registry is a module global; snapshot per-test."""
    monkeypatch.setattr(session_mod, "_sessions", {})
    yield


class TestGetSession:

    def test_returns_same_instance_on_repeat(self):
        a = get_session("alice")
        b = get_session("alice")
        assert a is b

    def test_none_key_uses_default(self):
        a = get_session(None)
        b = get_session()
        assert a is b
        # Default key is the internal sentinel.
        assert a.key == "__default__"


class TestSetSession:
    def test_inject_replaces_existing(self):
        get_session("alice")
        custom = Session(key="alice")
        custom.extra["marker"] = "custom"
        set_session(custom, key="alice")
        again = get_session("alice")
        assert again is custom
        assert again.extra["marker"] == "custom"

    def test_inject_with_none_key_targets_default(self):
        custom = Session(key="__default__")
        set_session(custom)
        assert get_session() is custom


class TestRemoveSession:
    def test_removes_existing(self):
        get_session("alice")
        remove_session("alice")
        assert "alice" not in list_sessions()

    def test_none_key_removes_default(self):
        get_session()  # creates default
        remove_session(None)
        assert "__default__" not in list_sessions()
