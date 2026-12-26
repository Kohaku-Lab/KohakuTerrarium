"""The index beside the sessions: found, sorted, rebuilt, and never behind."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault, TextVault

from kohakuterrarium.session import run_state
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.studio.persistence.session_index.entry import (
    SCHEMA_VERSION,
    SessionIndexEntry,
)
from kohakuterrarium.studio.persistence.session_index.store import (
    SEARCH_COLUMNS,
    SessionIndex,
)


def _entry(
    *,
    filename: str,
    name: str | None = None,
    preview: str = "",
    config_type: str = "agent",
    status: str = "paused",
    last_active: str = "2026-01-01T00:00:00",
    created_at: str = "2026-01-01T00:00:00",
    node_id: str = "",
    agents: list[str] | None = None,
    conversation_id: str | None = None,
) -> SessionIndexEntry:
    return SessionIndexEntry(
        filename=filename,
        name=name or filename.replace(".kohakutr", "").replace(".v2", ""),
        file_mtime=1.0,
        file_size=100,
        preview=preview,
        config_path="",
        agents=agents or [],
        pwd="",
        config_type=config_type,
        status=status,
        last_active=last_active,
        created_at=created_at,
        format_version=2,
        node_id=node_id,
        conversation_id=conversation_id,
    )


@pytest.fixture
def idx(tmp_path):
    """Fresh SessionIndex per test, opened on a temp file.

    ``yield`` + ``close`` so the sidecar's native SQLite handles
    are released before pytest's tmp_path cleanup.  On Windows
    a lingering handle would block rmtree.
    """
    side = tmp_path / ".kt-index.kvault"
    instance = SessionIndex(side)
    try:
        yield instance
    finally:
        instance.close()


@pytest.mark.parametrize("version", [1, SCHEMA_VERSION])
def test_an_index_with_older_columns_is_built_anew(tmp_path, version):
    """Also one that a broken upgrade marked with the version of today.

    The rows of another version stay to be shown, each as one that is still to be read.
    """
    side = tmp_path / ".kt-index.kvault"
    marks = KVault(str(side), table="meta")
    marks.put("schema_version", version)
    older = ["name", "preview", "config_path", "agents", "pwd"]
    words = TextVault(str(side), table="search", columns=older)
    for table in (marks, words):
        dispose(table)
    index = SessionIndex(side)
    try:
        entry = _entry(filename="alice.kohakutr")
        entry.terrarium_name = "research"
        index.upsert(entry)
        assert [row["name"] for row in index.list(search="research").rows] == ["alice"]
        assert not index.has_older_rows
        index.meta_put("schema_version", SCHEMA_VERSION - 1)
        index._entries.put("odd.kohakutr", {"filename": "odd.kohakutr"})
        index._entries.put("bare.kohakutr", "not a row")
    finally:
        index.close()
    index = SessionIndex(side)
    try:
        assert index.has_older_rows
        assert [row["name"] for row in index.list(search="research").rows] == ["alice"]
        assert index.list().total == 1
        assert index.fingerprint("alice.kohakutr") != (1.0, 100)
        index.upsert(entry)
        assert index.list(search="research").total == 1
        assert index.fingerprint("alice.kohakutr") == (1.0, 100)
    finally:
        index.close()


@pytest.fixture
def three(idx):
    """alice (paused), bob (a team on a worker), carol (paused, two pages later)."""
    for name, day, preview, more in [
        ("alice", 3, "hello zebra zebra zebra", {}),
        ("bob", 2, "hello zebra one off", {"config_type": "terrarium"}),
        ("carol", 1, "goodbye", {"status": "error"}),
    ]:
        more = {"node_id": "w1", **more} if name == "bob" else more
        active = f"2026-05-0{day}T00:00:00"
        file = f"{name}.kohakutr"
        idx.upsert(_entry(filename=file, preview=preview, last_active=active, **more))
    return idx


@pytest.mark.parametrize(
    "asked, names, total",
    [
        ({}, "alice bob carol", 3),
        ({"sort": "name", "order": "desc"}, "carol bob alice", 3),
        ({"sort": "no such", "order": "sideways"}, "alice bob carol", 3),
        ({"offset": 1, "limit": 1}, "bob", 3),
        ({"offset": -5, "limit": 0}, "alice", 3),
        ({"status": "paused"}, "alice bob", 2),
        ({"config_type": "terrarium"}, "bob", 1),
        ({"node_id": "w1"}, "bob", 1),
        ({"search": "hello"}, "alice bob", 2),
        ({"search": "hello", "node_id": "w1"}, "bob", 1),
        ({"search": "zebra", "sort": "relevance"}, "alice bob", 2),
        ({"search": "zebra", "sort": "relevance", "order": "asc"}, "bob alice", 2),
        ({"search": "nothing"}, "", 0),
    ],
)
def test_what_is_listed(three, asked, names, total):
    page = three.list(**asked)
    assert ([row["name"] for row in page.rows], page.total) == (names.split(), total)
    assert not any(key.startswith("_") for row in page.rows for key in row)


@pytest.mark.parametrize(
    "typed, found",
    [
        ("設定", True),
        ("哪裡", True),
        ("Tainan 設定", True),
        ("march tainan", True),
        ("tain", True),
        ('"trip to"', True),
        ("C:/plans tai", True),
        ("tainan?!", True),
        ("mira", True),
        ("?!", False),
        ('"', False),
        ("tainan AND", False),
        ("*", False),
        ("( OR )", False),
    ],
)
def test_a_session_is_found_by_part_of_a_sentence(idx, typed, found):
    entry = _entry(filename="a.kohakutr", preview="Plan the trip to Tainan in March")
    entry.last_user, entry.pwd = "設定檔要放在哪裡？", "C:/plans"
    entry.given = {"kind": "session", "by": "mira", "asked": ""}
    idx.upsert(entry)
    idx.upsert(_entry(filename="b.kohakutr", preview="定設 裡 mountain"))
    names = [row["name"] for row in idx.list(search=typed).rows]
    assert names == (["a"] if found else [])


def test_only_what_it_says_now_is_found(idx):
    idx.upsert(_entry(filename="a.kohakutr", preview="former words"))
    idx.upsert(_entry(filename="a.kohakutr", preview="others", last_active="later"))
    assert idx.get("a.kohakutr")["last_active"] == "later"
    assert idx.list(search="others").total == 1
    assert idx.list(search="former").total == 0


def test_a_row_whose_words_are_lost_can_be_written_and_deleted(idx):
    """Else each look at the folder ends there, and a deleted session stays listed."""
    for name in ("a.kohakutr", "b.kohakutr"):
        idx.upsert(_entry(filename=name, preview="former words"))
    words = TextVault(idx.path, table="search", columns=list(SEARCH_COLUMNS))
    words.clear()
    dispose(words)
    idx.upsert(_entry(filename="a.kohakutr", preview="newer words"))
    assert [row["name"] for row in idx.list(search="newer").rows] == ["a"]
    assert idx.delete("b.kohakutr") and idx.names() == {"a"}
    with closing(sqlite3.connect(idx.path)) as file:
        file.execute("DROP TABLE search")
        file.commit()
    assert idx.delete("a.kohakutr") and idx.names() == set()


def test_an_entry_is_stored_whole_or_not_at_all(idx, monkeypatch):
    """Else words would be found that belong to no session, for ever."""
    idx.upsert(_entry(filename="a.kohakutr", preview="former words"))

    def full(*args):
        raise OSError("database or disk is full")

    for name in ("a.kohakutr", "b.kohakutr"):
        with monkeypatch.context() as patch:
            patch.setattr(idx._entries, "put", full)
            with pytest.raises(OSError, match="disk is full"):
                idx.upsert(_entry(filename=name, preview="newer words"))
    assert idx._search.count() == 1
    for index in (idx, SessionIndex(Path(idx.path))):
        assert [row["preview"] for row in index.matching()] == ["former words"]
        assert index.list(search="former").total == 1
    index.close()


class TestTwoProcesses:
    def test_each_shows_what_the_other_wrote(self, idx):
        """Two that are open on one file are what two processes have."""
        idx.upsert(_entry(filename="a.kohakutr", name="First"))
        other = SessionIndex(Path(idx.path))
        try:

            def shows(index):
                return sorted(row["name"] for row in index.matching())

            assert shows(other) == ["First"]
            before = idx.shown_stamp()
            other.upsert(_entry(filename="a.kohakutr", name="Second"))
            other.upsert(_entry(filename="b.kohakutr", name="Third", node_id="w1"))
            assert idx.shown_stamp() != before
            assert shows(idx) == ["Second", "Third"]
            # Projects are counted without a look at the folder.
            assert set(idx.location_counts()) == {("", ""), ("w1", "")}
            # At the same time as something of its own.
            other.delete("b.kohakutr")
            idx.upsert(_entry(filename="c.kohakutr", name="Fourth"))
            assert shows(idx) == shows(other) == ["Fourth", "Second"]
        finally:
            other.close()

    def test_the_stamp_tells_what_a_list_shows_and_not_the_time_of_use(self, idx):
        idx.upsert(_entry(filename="a.kohakutr"))
        before = idx.shown_stamp()
        idx.upsert(_entry(filename="a.kohakutr", last_active="2026-02-02T00:00:00"))
        assert idx.shown_stamp() == before
        idx.upsert(_entry(filename="a.kohakutr", status="running"))
        assert idx.shown_stamp() != before


def _ended(live, boot_id="now", stop_reason=None, at=0.0):
    how = {"live": live, "boot_id": boot_id, "stop_reason": stop_reason}
    return {**how, "updated_at": at}


@pytest.mark.parametrize(
    "parts, shown",
    [
        ([_ended(True)], None),
        ([_ended(True, "earlier")], "crash"),
        ([_ended(True, "earlier", "shutdown")], "shutdown"),
        ([_ended(False, stop_reason="user")], "user"),
        # A team: its first part was cut off, and stopped by the user after that.
        (
            [_ended(False, stop_reason="crash", at=2), _ended(False, "", "user", 1)],
            "crash",
        ),
        (
            [_ended(False, stop_reason="crash", at=2), _ended(False, "", "user", 3)],
            "user",
        ),
        # Its first part is on a machine that is away, which alone knows.
        ([_ended(True, "earlier", at=1), _ended(False, "", "user", 2)], "away"),
    ],
)
def test_why_a_session_is_not_running(idx, monkeypatch, parts, shown):
    monkeypatch.setattr(run_state, "BOOT_ID", "now")
    team = {"a": "desk", "b": "_host"} if len(parts) > 1 else {}
    for name, lifecycle in zip("ab", parts):
        node = "desk" if team and name == "a" else ""
        entry = _entry(filename=f"{name}.kohakutr", node_id=node)
        entry.lifecycle, entry.team = lifecycle, team
        idx.upsert(entry)
    (row,) = idx.list().rows
    assert row["stop_reason"] == shown


class TestConcurrentUpdates:
    def test_parallel_upserts_keep_one_search_row_and_delete_removes_it(
        self, idx, monkeypatch
    ):
        entered = threading.Event()
        release = threading.Event()
        original_insert = idx._search.insert
        calls = []

        def gated_insert(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                entered.set()
                assert release.wait(5)
            return original_insert(*args, **kwargs)

        monkeypatch.setattr(idx._search, "insert", gated_insert)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(
                idx.upsert, _entry(filename="same.kohakutr", preview="needle")
            )
            try:
                assert entered.wait(5)
                second = pool.submit(
                    idx.upsert, _entry(filename="same.kohakutr", preview="needle")
                )
                try:
                    second.result(timeout=0.2)
                except TimeoutError:
                    pass
            finally:
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        assert idx.list(search="needle").total == 1
        assert idx.delete("same.kohakutr")
        assert idx._search.search("needle") == []


class TestQueuedUpdates:
    def test_close_drains_accepted_updates_before_disposing_tables(
        self, idx, tmp_path, monkeypatch
    ):
        entered = threading.Event()
        release = threading.Event()
        upsert = idx.upsert

        def gated_upsert(entry):
            entered.set()
            assert release.wait(5), "index writer was not released"
            upsert(entry)

        monkeypatch.setattr(idx, "upsert", gated_upsert)
        first = idx.submit_update(_entry(filename="first.kohakutr", preview="first"))
        second = idx.submit_update(_entry(filename="second.kohakutr", preview="second"))
        try:
            assert entered.wait(2)
            with ThreadPoolExecutor(max_workers=1) as caller:
                closed = caller.submit(idx.close)
                try:
                    with pytest.raises(TimeoutError):
                        closed.result(timeout=0.05)
                finally:
                    release.set()
                closed.result(timeout=2)
            first.result(timeout=2)
            second.result(timeout=2)
            with pytest.raises(RuntimeError, match="closed"):
                idx.submit_update(_entry(filename="late.kohakutr"))
            reopened = SessionIndex(tmp_path / ".kt-index.kvault")
            try:
                assert reopened.list().total == 2
                assert reopened.get("first.kohakutr")["preview"] == "first"
                assert reopened.get("second.kohakutr")["preview"] == "second"
            finally:
                reopened.close()
        finally:
            release.set()


def test_a_project_is_the_sessions_of_one_folder_on_one_machine(idx):
    for name, node, day in (("a1", "", 1), ("a2", "", 3), ("far", "w1", 1)):
        entry = _entry(filename=f"{name}.kohakutr", node_id=node)
        entry.pwd, entry.last_active = "/a", f"2026-01-0{day}"
        idx.upsert(entry)
    idx.upsert(_entry(filename="none.kohakutr", last_active="2026-01-01"))
    assert idx.location_counts() == {
        ("", "/a"): (2, "2026-01-03"),
        ("w1", "/a"): (1, "2026-01-01"),
        ("", ""): (1, "2026-01-01"),
    }
    page = idx.list(locations={("", "/a")})
    assert ([row["name"] for row in page.rows], page.total) == (["a2", "a1"], 2)
    assert idx.list(locations=set()).total == 0
    assert idx.list(locations=None).total == 4
