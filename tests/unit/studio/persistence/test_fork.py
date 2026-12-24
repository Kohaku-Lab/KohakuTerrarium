"""Forking a saved session at one of its events."""

import asyncio
import contextlib
import threading
import weakref

import pytest
from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
)

from kohakuterrarium.studio.persistence import fork as fork_mod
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


class TestForkSessionHandler:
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

    @pytest.mark.parametrize(
        "kind, args, kept",
        [
            (None, None, ["hi"]),
            ("drop_trailing", None, []),
            ("edit_user_message", {"content": "new"}, ["new"]),
        ],
    )
    async def test_the_fork_says_what_was_asked_of_it(self, tmp_path, kind, args, kept):
        path, eid = _build_store_with_event(tmp_path)
        await fork_mod.fork_session_handler(
            path, at_event_id=eid, mutate_kind=kind, mutate_args=args, name="f"
        )
        for file, said in (
            (fork_mod.fork_target_path(path, "f"), kept),
            (path, ["hi"]),
        ):
            with contextlib.closing(SessionStore(file)) as store:
                events = [e for _, e in store.get_all_events()]
            told = [e["content"] for e in events if e["type"] == "user_message"]
            assert told == said

    @pytest.mark.parametrize(
        "kind, args, event",
        [
            ("edit_user_message", {"content": "x"}, "assistant_tool_calls"),
            ("edit_user_message", {}, "user_message"),
            ("inject_user_message", {}, "user_message"),
            (
                "inject_tool_result",
                {"tool_call_id": "x", "output": "y"},
                "user_message",
            ),
            ("inject_tool_result", {}, "assistant_tool_calls"),
            ("ghost_op", None, "user_message"),
        ],
    )
    def test_a_change_that_does_not_fit_is_refused(self, kind, args, event):
        with pytest.raises(InvalidRequestError):
            fork_mod.mutation_from_payload(kind, args, {"type": event})

    async def test_an_event_that_is_not_there_is_refused(self, tmp_path):
        path, _ = _build_store_with_event(tmp_path)
        with pytest.raises(InvalidRequestError, match="999"):
            await fork_mod.fork_session_handler(
                path, at_event_id=999, mutate_kind=None, mutate_args=None, name=None
            )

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


async def test_cancelled_fork_open_closes_unclaimed_store(tmp_path, monkeypatch):
    path, eid = _build_store_with_event(tmp_path)
    entered = threading.Event()
    release = threading.Event()
    returned = threading.Event()
    vaults = []
    pipelines = []

    opened = SessionStore.open_to_read

    def gated_open(*args, **kwargs):
        store = opened(*args, **kwargs)
        vaults.append(weakref.ref(store.events))
        pipelines.append(store._flush)
        entered.set()
        assert release.wait(5)
        returned.set()
        return store

    monkeypatch.setattr(SessionStore, "open_to_read", gated_open)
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


@pytest.mark.parametrize(
    "asked, kept",
    [
        ({"at_turn": 1, "branch": 1}, ["one"]),
        ({"at_turn": 1, "branch": 2}, ["one", "two"]),
        ({"at_turn": 1}, ["one", "two"]),
        ({"at_turn": 2, "agent": "alice"}, ["one", "two", "three"]),
    ],
)
async def test_a_fork_behind_a_turn_ends_with_the_version_shown(tmp_path, asked, kept):
    path = tmp_path / "parent.kohakutr"
    with contextlib.closing(SessionStore(str(path))) as store:
        store.init_meta("p", "agent", "/p", "/w", ["alice"])
        for said, turn, branch in (("one", 1, 1), ("two", 1, 2), ("three", 2, 1)):
            at = {"turn_index": turn, "branch_id": branch}
            store.append_event("alice", "text", {"content": said}, **at)
    made = await fork_mod.fork_session_handler(path, **asked)
    with contextlib.closing(SessionStore(made["path"])) as store:
        events = [event for _, event in store.get_all_events()]
    assert [one["content"] for one in events if one["type"] == "text"] == kept
