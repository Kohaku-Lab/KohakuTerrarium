"""A session that somebody else looks after is not one that KT brings back."""

from pathlib import Path

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.live import live_sessions, mark_live
from kohakuterrarium.studio.sessions.live.tracking import (
    keep,
    kept_by,
    kept_files,
    release,
)


def test_a_session_kept_by_somebody_else_is_not_recorded(tmp_path):
    store = SessionStore(str(tmp_path / "kept.kohakutr"))
    try:
        mark_live(None, "g", store)
        keep(str(store.path), {"kind": "gem", "id": "ruby"})
        assert live_sessions().rows() == []
        assert mark_live(None, "g", store) is None
        # One that was joined with a session of the user says no longer who started it.
        own = {"kind": "gem", "id": "ruby", "call": ""}
        assert kept_by(store.path, own) == {"kind": "gem", "id": "ruby"}
        assert kept_by(store.path, None) is None
        assert kept_by(tmp_path / "other.kohakutr", own) is None
        assert (Path(store.path), {"kind": "gem", "id": "ruby"}) in kept_files()
        release(str(store.path))
        assert kept_by(store.path, own) is None
        assert mark_live(None, "g", store) is not None
    finally:
        store.close(update_status=False)
