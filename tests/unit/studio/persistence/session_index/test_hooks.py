"""The row of a running session follows it, and holds nobody up."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path

import pytest

from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.hooks import (
    SessionIndexHook,
    push_index_update,
)
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from tests.helpers.sessions.event_keys import no_key_list


@pytest.fixture
def idx(tmp_path):
    side = tmp_path / ".kt-index.kvault"
    i = SessionIndex(side)
    try:
        yield i
    finally:
        i.close()


def _make_store(tmp_path: Path, name: str, agent: str = "alice") -> SessionStore:
    s = SessionStore(str(tmp_path / f"{name}.kohakutr"))
    s.init_meta(f"sid-{name}", "agent", "", "", [agent])
    s.flush()
    return s


# ── push_index_update ────────────────────────────────────────────


class TestPushIndexUpdate:

    def test_a_refresh_lists_no_event_keys_and_reads_the_conversation_once(
        self, idx, tmp_path, monkeypatch
    ):
        s = _make_store(tmp_path, "alice")
        s.append_event("hot-plugged", "user_input", {"content": "hi"})
        s.save_conversation(
            "alice",
            [
                {"role": "user", "content": "latest request"},
                {"role": "assistant", "content": "latest reply"},
            ],
        )
        reads = []
        load = s.load_conversation
        monkeypatch.setattr(
            s, "load_conversation", lambda name: reads.append(name) or load(name)
        )
        no_key_list(monkeypatch)
        try:
            entry = push_index_update(s, idx)
            from_disk = read_entry_from_disk(Path(s.path))
        finally:
            s.close()
        assert reads == ["alice"]
        for row in (entry, from_disk):
            assert row.agents == ["alice", "hot-plugged"]
            assert (row.preview, row.last_reply) == ("latest request", "latest reply")


# ── SessionIndexHook ─────────────────────────────────────────────


class TestSessionIndexHook:

    def test_busy_index_does_not_block_store_writes_and_final_flush_is_current(
        self, idx, tmp_path, monkeypatch
    ):
        entered = threading.Event()
        release = threading.Event()
        original_upsert = idx.upsert
        writes = []

        def gated_upsert(entry):
            entered.set()
            assert release.wait(60), "test did not release the index writer"
            original_upsert(entry)
            writes.append(entry)

        monkeypatch.setattr(idx, "upsert", gated_upsert)
        store = _make_store(tmp_path, "busy")
        hook = SessionIndexHook(
            store, idx, push_on_attach=False, flush_every_n_events=1
        )
        try:
            first = store.submit(
                store.append_event, "alice", "user_input", {"content": "first"}
            )
            assert entered.wait(30), "index refresh did not start"
            first.result(timeout=30)
            for _ in range(25):
                store.submit(
                    store.append_event, "alice", "text", {"content": "progress"}
                ).result(timeout=30)
            store.submit(store.update_status, "paused").result(timeout=30)
            release.set()
            hook.flush()
            hook.detach()
            row = idx.get("busy.kohakutr")
            assert row["preview"] == "first"
            assert row["status"] == "paused"
            assert len(writes) <= 3, "events during a pending refresh must coalesce"
        finally:
            release.set()
            hook.detach()
            store.close()

    def test_the_end_of_a_short_turn_is_written_though_nothing_follows(
        self, idx, tmp_path, monkeypatch
    ):
        written = threading.Event()
        upsert = idx.upsert

        def watched_upsert(entry):
            upsert(entry)
            if entry.preview == "hello":
                written.set()

        monkeypatch.setattr(idx, "upsert", watched_upsert)
        store = _make_store(tmp_path, "short")
        hook = SessionIndexHook(
            store, idx, flush_every_n_events=999, flush_every_seconds=0.05
        )
        try:
            store.append_event("alice", "user_input", {"content": "hello"})
            assert written.wait(30), "the row still shows the state before the turn"
        finally:
            hook.detach()
            store.close(update_status=False)


class TestSharedIndexWriter:
    def test_blocked_snapshot_does_not_delay_other_sessions(self, idx, tmp_path):
        slow = _make_store(tmp_path, "slow")
        ready = _make_store(tmp_path, "ready")
        hooks = [
            SessionIndexHook(store, idx, push_on_attach=False, flush_every_n_events=1)
            for store in (slow, ready)
        ]
        release = threading.Event()
        blocked = slow.submit(release.wait, 5)
        try:
            # Schedule a snapshot behind slow's blocked affinity work.
            slow.append_event("alice", "user_input", {"content": "slow snapshot"})
            ready.submit(
                ready.append_event, "alice", "user_input", {"content": "ready snapshot"}
            ).result(timeout=30)
            with ThreadPoolExecutor(max_workers=1) as caller:
                try:
                    caller.submit(hooks[1].flush).result(timeout=30)
                    assert idx.get("ready.kohakutr")["preview"] == "ready snapshot"
                    assert not blocked.done()
                finally:
                    release.set()
            hooks[0].flush()
            assert idx.get("slow.kohakutr")["preview"] == "slow snapshot"
        finally:
            release.set()
            for hook in hooks:
                hook.detach()
            slow.close(update_status=False)
            ready.close(update_status=False)


def test_the_row_of_a_very_long_conversation_follows_now_and_then(
    idx, tmp_path, monkeypatch
):
    s, other = _make_store(tmp_path, "alice"), _make_store(tmp_path, "bob")
    # Each snapshot takes ten seconds of the processor.
    monkeypatch.setattr(time, "thread_time", count(0, 10).__next__)
    hook = SessionIndexHook(s, idx, flush_every_n_events=1)

    def title() -> str:
        """That of the row, once all that was begun is written."""
        s.submit(lambda: None).result()
        idx.submit_update(read_entry_from_disk(Path(other.path))).result()
        return idx.get(Path(s.path).name)["title"]

    for name in ("Moss", "Fern"):
        s.meta["name"] = name
        s.append_event("alice", "text", {"content": "more"})
        assert title() == ""
    hook.flush()
    assert title() == "Fern"
    for one in (s, other):
        one.close()


@pytest.mark.parametrize("stage", ["snapshot", "write"])
def test_failed_shared_refresh_finishes_and_can_retry(
    idx, tmp_path, monkeypatch, stage
):
    store = _make_store(tmp_path, "retry")
    hook = SessionIndexHook(store, idx, push_on_attach=False)
    owner, method = (store, "load_meta") if stage == "snapshot" else (idx, "upsert")
    original = getattr(owner, method)

    def failed(*args, **kwargs):
        raise OSError("injected storage failure")

    try:
        monkeypatch.setattr(owner, method, failed)
        hook.flush()
        assert idx.list().total == 0
        monkeypatch.setattr(owner, method, original)
        store.append_event("alice", "user_input", {"content": "retry succeeded"})
        hook.flush()
        assert idx.get("retry.kohakutr")["preview"] == "retry succeeded"
    finally:
        hook.detach()
        store.close(update_status=False)


def test_index_closed_before_snapshot_finishes_does_not_block_detach(idx, tmp_path):
    store = _make_store(tmp_path, "late")
    hook = SessionIndexHook(store, idx, push_on_attach=False, flush_every_n_events=1)
    release = threading.Event()
    store.submit(release.wait, 5)
    try:
        store.append_event("alice", "user_input", {"content": "retained event"})
        idx.close()
        release.set()
        hook.detach()
        assert push_index_update(store, idx) is None, "a new name is kept without it"
        assert store.get_events("alice")[0]["content"] == "retained event"
    finally:
        release.set()
        hook.detach()
        store.close(update_status=False)


class _Agent:
    controller = session = None
    _turn_index = _branch_id = 1
    _parent_branch_path: list = []


async def test_a_last_turn_that_failed_is_listed_until_the_next_one(idx, tmp_path):
    store = _make_store(tmp_path, "alice")
    store.append_event("alice", "user_input", {"content": "hello"})
    out = SessionOutput("alice", store, _Agent())

    async def turn(**error) -> tuple[bool, bool]:
        await out.on_processing_start()
        if error:
            out.on_activity_with_metadata("processing_error", "", error)
        await out.on_processing_end()
        await out.drain()
        pushed, read = push_index_update(store, idx), read_entry_from_disk(
            Path(store.path)
        )
        return pushed.last_turn_failed, read.last_turn_failed

    try:
        assert await turn(error_type="APIError") == (True, True)
        assert idx.list().rows[0]["last_turn_failed"]
        assert await turn(error_type="Stopped", stopped=True) == (False, False)
        assert await turn(error_type="CompactError") == (False, False)
        assert await turn(error_type="APIError") == (True, True)
        assert await turn() == (False, False)
    finally:
        await out.stop()
        store.close()
