"""The list is brought up to the files, whatever happens to them meanwhile."""

import errno
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from itertools import count
from pathlib import Path

import pytest
from kohakuvault import KVault

import kohakuterrarium.studio.persistence.session_index.reconcile as reconcile_mod
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.skills.registry import Skill
from kohakuterrarium.skills.user_slash import build_user_skill_turn
from kohakuterrarium.studio.persistence.session_index.first_said import first_said
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
    reconcile,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex


@pytest.fixture
def session_dir(tmp_path):
    d = tmp_path / "sessions"
    d.mkdir()
    return d


@pytest.fixture
def idx(tmp_path):
    side = tmp_path / ".kt-index.kvault"
    i = SessionIndex(side)
    try:
        yield i
    finally:
        i.close()


def _said(text: str) -> dict:
    return {"role": "user", "content": text}


FEEDBACK = {"role": "user", "content": "x", "metadata": {"kind": "tool_results"}}
SUMMED_UP = {
    "role": "assistant",
    "content": "[Previous context summary (compact round 1)]\nMoss was planted.",
    "metadata": {"compact_summary": True},
}


def _make_session(folder: Path, name: str, preview: str = "hello world") -> Path:
    path = folder / f"{name}.kohakutr"
    with closing(SessionStore(str(path))) as store:
        store.init_meta(f"sid-{name}", "agent", "/p/cfg.yaml", "/w", ["alice"])
        store.append_event("alice", "user_input", {"content": preview})
    return path


@pytest.mark.parametrize("action", ["delete", "clear", "close", "update", "older"])
def test_scan_does_not_undo_mutations_or_outlive_close(
    idx, session_dir, monkeypatch, action
):
    path = _make_session(session_dir, "alice")
    captured = threading.Event()
    release = threading.Event()
    original = reconcile_mod.read_entry_from_disk

    def paused_read(path, known=None):
        entry = original(path, known)
        captured.set()
        assert release.wait(30)
        return entry

    monkeypatch.setattr(reconcile_mod, "read_entry_from_disk", paused_read)
    with ThreadPoolExecutor(max_workers=2) as pool:
        scan = pool.submit(reconcile, idx, session_dir, full=True, workers=1)
        closing = None
        try:
            assert captured.wait(30)
            if action == "delete":
                path.unlink()
                assert not idx.delete(path.name)
            elif action == "clear":
                idx.clear()
            elif action in ("update", "older"):
                row = original(path)
                row.preview = "said meanwhile"
                if action == "older":
                    row.preview, row.file_mtime = "said before", 1.0
                idx.upsert(row)
            else:
                closing = pool.submit(idx.close)
                with pytest.raises(TimeoutError):
                    closing.result(timeout=0.1)
        finally:
            release.set()
        assert scan.result(timeout=30).read == 1
        if closing is not None:
            closing.result(timeout=30)
            with pytest.raises(RuntimeError, match="closed"):
                reconcile(idx, session_dir)
        else:
            left = {"update": ["said meanwhile"], "older": ["hello world"]}
            assert [row["preview"] for row in idx.rows()] == left.get(action, [])


# ── read_entry_from_disk ─────────────────────────────────────────


class TestReadEntryFromDisk:
    @pytest.mark.parametrize(
        "messages, first",
        [
            (None, "Plant the moss"),
            ([_said("Plant the moss"), _said("Now the ferns")], "Plant the moss"),
            ([_said("Plant the ferns"), _said("And water")], "Plant the ferns"),
            ([], ""),
            ([{"role": "assistant", "content": "done"}], ""),
            ([FEEDBACK], ""),
            ([SUMMED_UP, _said("Now the ferns")], "Plant the moss"),
        ],
        ids="not_kept whole edited cleared answer feedback compacted".split(),
    )
    def test_a_session_is_known_by_what_was_said_first(
        self, session_dir, messages, first
    ):
        path = session_dir / "talk.kohakutr"
        with closing(SessionStore(path)) as store:
            store.init_meta("sid", "agent", "", "", ["alice", "bob"])
            store.append_event("bob", "user_input", {"content": "to another one"})
            for text in ("", "Plant the moss", "Now the ferns"):
                store.append_event("alice", "user_input", {"content": text})
            if messages is not None:
                store.save_conversation("alice", messages)
            store.flush()
        entry = read_entry_from_disk(path)
        assert (entry.preview, entry.shown) == (first, first)

    def test_a_damaged_row_does_not_hide_the_session(self, session_dir):
        path = session_dir / "partial.kohakutr"
        broken = bytes([0x89, 0x4B, 1, 3, 0, 0, 0, 0, 0x56, 0x4B]) + b"not-json"
        with closing(SessionStore(path)) as store:
            store.init_meta("sid", "agent", "", "", ["alice"])
            key, _ = store.append_event("alice", "text", {"content": "damaged"})
            store.events[key] = store.meta["optional"] = broken
            store.append_event("alice", "user_input", {"content": "still readable"})
            store.flush()
            assert read_entry_from_disk(path).preview == "still readable"

    def test_a_look_writes_nothing_into_a_running_session(self, session_dir):
        path = session_dir / "live.kohakutr"
        with closing(SessionStore(path)) as store:
            store.init_meta("sid", "agent", "", "", ["alice"])
            store.append_event("alice", "user_input", {"content": "WAL-only input"})
            store.flush()
            wal = Path(f"{path}-wal")

            def state():
                return path.read_bytes(), wal.read_bytes(), wal.stat().st_mtime_ns

            before = state()
            assert read_entry_from_disk(path).preview == "WAL-only input"
            assert state() == before


# ── reconcile ────────────────────────────────────────────────────


class TestReconcile:

    def test_only_a_changed_file_is_read_again(self, idx, session_dir):
        paths = [_make_session(session_dir, name) for name in ("a", "b", "c")]
        assert reconcile(idx, session_dir).read == 3
        later = paths[1].stat().st_mtime + 100
        os.utime(paths[1], (later, later))
        report = reconcile(idx, session_dir)
        assert (report.read, report.total) == (1, 3)

    def test_a_running_session_costs_what_was_added(self, session_dir, monkeypatch):
        """However long it is; also one whose beginning a compaction took out."""
        listed = []
        every = KVault.keys

        def counted(table, *args, **kwargs):
            for key in every(table, *args, **kwargs):
                listed.append(key)
                yield key

        monkeypatch.setattr(KVault, "keys", counted)
        costs = []
        for length in (100, 2000):
            path = session_dir / f"long{length}.kohakutr"
            work = [{"type": "tool_result", "output": str(n)} for n in range(length)]
            with closing(SessionStore(str(path))) as store:
                store.init_meta("sid", "agent", "/p/cfg.yaml", "/w", ["alice"])
                store.append_events("alice", work)
                store.save_conversation("alice", [SUMMED_UP])
            first = read_entry_from_disk(path)
            with closing(SessionStore(str(path))) as store:
                store.append_event("alice", "tool_result", {"output": "new"})
                store.save_conversation("alice", [SUMMED_UP, _said("and now?")])
                store.meta["agents"] = ["alice", "bob"]
            listed.clear()
            again = read_entry_from_disk(path, first.to_dict())
            costs.append(len(listed))
            assert (again.last_user, again.agents) == ("and now?", ["alice", "bob"])
            assert again.to_dict() == read_entry_from_disk(path).to_dict()
        assert costs[0] == costs[1]

    def test_a_running_session_that_takes_long_to_read_is_read_now_and_then(
        self, idx, session_dir, monkeypatch
    ):
        # Each reading takes ten seconds of the processor.
        monkeypatch.setattr(time, "thread_time", count(0, 10).__next__)
        path = _make_session(session_dir, "alice")
        reconcile(idx, session_dir)
        with closing(SessionStore(str(path))) as store:
            for title in ("Moss", "Fern"):
                store.meta["name"] = title
                store.flush()
                assert reconcile(idx, session_dir).read == 0
            assert reconcile(idx, session_dir, full=True).read == 1
            assert idx.get(path.name)["title"] == "Fern"
            store.meta["name"] = "Reed"
        # Nobody writes it any more; its last change is a while after that reading.
        later = time.time() + 5
        os.utime(path, (later, later))
        assert reconcile(idx, session_dir).read == 1
        assert idx.get(path.name)["title"] == "Reed"

    def test_the_file_of_a_running_session_is_left_to_it(self, idx, session_dir):
        """In whichever format it is, and it counts as there."""
        old = _make_session(session_dir, "alice")
        new = Path(shutil.copy(old, f"{old}-v{FORMAT_VERSION}"))
        _make_session(session_dir, "bob")
        for running, read in (({session_key(old)}, 1), ({session_key(new)}, 0)):
            assert reconcile(idx, session_dir, running=running).read == read
            assert idx.names() == {"bob"}
        assert reconcile(idx, session_dir).read == 1
        assert {*idx.all_filenames()} == {new.name, "bob.kohakutr"}
        assert reconcile(idx, session_dir, running=running).deleted == 0

    def test_a_file_that_somebody_is_just_making_is_not_called_damaged(
        self, idx, session_dir
    ):
        path = session_dir / "new.kohakutr"
        path.touch()
        assert reconcile(idx, session_dir).in_the_making == [path]
        assert idx.names() == set()
        os.utime(path, (1_700_000_000, 1_700_000_000))
        reconcile(idx, session_dir)
        assert idx.get(path.name)["damage"] == "unreadable"

    def test_what_an_open_session_wrote_is_read_from_beside_its_file(
        self, idx, session_dir
    ):
        path = _make_session(session_dir, "alice")
        reconcile(idx, session_dir)
        store = SessionStore(str(path))
        try:
            store.meta["name"] = "Renamed"
            store.flush()
            assert reconcile(idx, session_dir).read == 1
            assert idx.get(path.name)["title"] == "Renamed"
        finally:
            store.close()

    def test_a_folder_that_cannot_be_read_is_not_an_empty_one(
        self, idx, session_dir, monkeypatch
    ):
        _make_session(session_dir, "alice")
        reconcile(idx, session_dir)
        scandir = os.scandir

        def exhausted(path=".", *args, **kwargs):
            if Path(path) == session_dir:
                raise OSError(errno.EMFILE, "Too many open files")
            return scandir(path, *args, **kwargs)

        monkeypatch.setattr(os, "scandir", exhausted)
        report = reconcile(idx, session_dir)
        assert (report.aborted, report.deleted, report.total) == (True, 0, 1)
        assert idx.names() == {"alice"}


@pytest.mark.parametrize(
    "snapshot, expected",
    [
        (None, "of the log"),
        ("not json", "of the log"),
        ({"unexpected": []}, "of the log"),
        ('{"messages": [{"role": "user", "content": "JSON prompt"}]}', "JSON prompt"),
        (
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Read this"},
                        {"type": "image_url", "image_url": {"url": "data:secret"}},
                    ],
                },
                {"role": "user", "content": "  "},
            ],
            "Read this",
        ),
        ([None, {"role": "user", "content": "x" * 250}], "x" * 200),
        ([_said("[Channel 'design' from human, id ae2b5f]: Morning.")], "Morning."),
        (
            [
                {
                    "role": "user",
                    "content": build_user_skill_turn(
                        Skill("tidy", "", "Tidy $0.\n\nThen say so."), "a.py now"
                    ),
                }
            ],
            "/tidy a.py now",
        ),
    ],
)
def test_snapshot_preview_compatibility(snapshot, expected):
    log = [{"type": "user_input", "content": "of the log"}]
    meta = {"agents": ["alice"]}
    assert first_said(meta, lambda _: snapshot, lambda *_: enumerate(log)) == expected
