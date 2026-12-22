"""Happy-path tests for studio.persistence.fork.fork_session_handler."""

import asyncio
import threading
import weakref

import pytest
from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    SessionError,
)

from kohakuterrarium.studio.persistence import fork as fork_mod
from kohakuterrarium.session.errors import ForkNotStableError
from kohakuterrarium.session.store import SessionStore


def _build_store_with_event(tmp_path):
    """Build a real store + return the path and an event_id."""
    path = tmp_path / "parent.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("p", "agent", "/p", "/w", ["alice"])
    store.append_event("alice", "user_message", {"content": "hi"})
    store.flush()
    # Find the event_id we just appended.
    events = list(store.get_all_events())
    eid = events[0][1]["event_id"]
    store.close()
    return path, eid


class TestForkSessionHandlerHappyPaths:
    async def test_success_no_mutation(self, monkeypatch, tmp_path):
        path, eid = _build_store_with_event(tmp_path)

        # Stub SessionStore.fork to avoid integrity preconditions.
        class _FakeChildStore:
            def __init__(self):
                self.session_id = "child-sid"
                self.path = str(tmp_path / "parent-fork1.kohakutr")

            def close(self, update_status=False):
                pass

        def _fake_fork(self, target, *, at_event_id, mutate, name):
            return _FakeChildStore()

        monkeypatch.setattr(SessionStore, "fork", _fake_fork)
        out = await fork_mod.fork_session_handler(
            path,
            at_event_id=eid,
            mutate_kind=None,
            mutate_args=None,
            name=None,
        )
        assert out["session_id"] == "child-sid"
        assert out["fork_point"] == eid

    @pytest.mark.parametrize("name", ["/../../b/x", "\\..\\x", "x:stream"])
    async def test_a_name_with_a_folder_part_is_refused(self, tmp_path, name):
        path, eid = _build_store_with_event(tmp_path)
        before = sorted(tmp_path.rglob("*"))
        with pytest.raises(InvalidRequestError, match="Invalid fork name"):
            await fork_mod.fork_session_handler(
                path, at_event_id=eid, mutate_kind=None, mutate_args=None, name=name
            )
        assert {x for x in tmp_path.rglob("*") if x.suffix == ".kohakutr"} <= set(
            before
        )

    async def test_success_with_mutation(self, monkeypatch, tmp_path):
        path, eid = _build_store_with_event(tmp_path)

        class _FakeChildStore:
            def __init__(self):
                self.session_id = "child-sid"
                self.path = str(tmp_path / "parent-edit.kohakutr")

            def close(self, update_status=False):
                pass

        def _fake_fork(self, target, *, at_event_id, mutate, name):
            return _FakeChildStore()

        monkeypatch.setattr(SessionStore, "fork", _fake_fork)
        out = await fork_mod.fork_session_handler(
            path,
            at_event_id=eid,
            mutate_kind="edit_user_message",
            mutate_args={"content": "new"},
            name="edit",
        )
        assert out["session_id"] == "child-sid"

    async def test_target_already_exists(self, monkeypatch, tmp_path):
        path, eid = _build_store_with_event(tmp_path)
        # Pre-create the target path so fork_target_path's result hits.
        existing = fork_mod.fork_target_path(path, "existing")
        existing.write_text("x")
        with pytest.raises(ConflictError):
            await fork_mod.fork_session_handler(
                path,
                at_event_id=eid,
                mutate_kind=None,
                mutate_args=None,
                name="existing",
            )

    async def test_fork_not_stable_409(self, monkeypatch, tmp_path):
        path, eid = _build_store_with_event(tmp_path)

        def _fake_fork(self, target, **kw):
            raise ForkNotStableError("not stable")

        monkeypatch.setattr(SessionStore, "fork", _fake_fork)
        with pytest.raises(ConflictError):
            await fork_mod.fork_session_handler(
                path,
                at_event_id=eid,
                mutate_kind=None,
                mutate_args=None,
                name=None,
            )

    async def test_fork_value_error_400(self, monkeypatch, tmp_path):
        path, eid = _build_store_with_event(tmp_path)

        def _fake_fork(self, target, **kw):
            raise ValueError("bad fork")

        monkeypatch.setattr(SessionStore, "fork", _fake_fork)
        with pytest.raises(InvalidRequestError):
            await fork_mod.fork_session_handler(
                path,
                at_event_id=eid,
                mutate_kind=None,
                mutate_args=None,
                name=None,
            )

    async def test_fork_unknown_exception_500(self, monkeypatch, tmp_path):
        path, eid = _build_store_with_event(tmp_path)

        def _fake_fork(self, target, **kw):
            raise RuntimeError("unexpected")

        monkeypatch.setattr(SessionStore, "fork", _fake_fork)
        with pytest.raises(SessionError):
            await fork_mod.fork_session_handler(
                path,
                at_event_id=eid,
                mutate_kind=None,
                mutate_args=None,
                name=None,
            )


async def test_cancelled_fork_open_closes_unclaimed_store(tmp_path, monkeypatch):
    path, eid = _build_store_with_event(tmp_path)
    entered = threading.Event()
    release = threading.Event()
    returned = threading.Event()
    vaults = []
    pipelines = []

    def gated_open(*args, **kwargs):
        store = SessionStore(*args, **kwargs)
        vaults.append(weakref.ref(store.events))
        pipelines.append(store._flush)
        entered.set()
        assert release.wait(5)
        returned.set()
        return store

    monkeypatch.setattr(fork_mod, "SessionStore", gated_open)
    task = asyncio.create_task(
        fork_mod.fork_session_handler(
            path, at_event_id=eid, mutate_kind=None, mutate_args=None, name="cancelled"
        )
    )
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        task.cancel()
        await asyncio.sleep(0)
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert await asyncio.to_thread(returned.wait, 3)
        await asyncio.sleep(0)
        assert all(ref() is None or ref()._closed for ref in vaults)
        assert all(pipeline._closed for pipeline in pipelines)
        assert all(pipeline._timer is None for pipeline in pipelines)
        assert not fork_mod.fork_target_path(path, "cancelled").exists()
    finally:
        release.set()
        for ref in vaults:
            vault = ref()
            if vault is not None:
                await asyncio.to_thread(vault.close)
