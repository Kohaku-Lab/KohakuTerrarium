"""The index beside the sessions: found, sorted, rebuilt, and never behind."""

import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path

import pytest
from kohakuvault import KVault, TextVault

import kohakuterrarium.studio.persistence.session_index.store as store_mod
from kohakuterrarium.session import run_state
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.pages import PAGE_SIZE, page_size
from kohakuterrarium.studio.persistence.session_index.entry import (
    SCHEMA_VERSION,
    SessionIndexEntry,
)
from kohakuterrarium.studio.persistence.session_index.store import (
    SessionIndex,
    _strip_internal,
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
    idx.upsert(entry)
    idx.upsert(_entry(filename="b.kohakutr", preview="定設 裡 mountain"))
    names = [row["name"] for row in idx.list(search=typed).rows]
    assert names == (["a"] if found else [])


def test_a_session_is_found_by_who_gave_it(idx):
    given = _entry(filename="a.kohakutr", preview="Plan the trip")
    given.given = {"kind": "session", "by": "mira", "asked": ""}
    idx.upsert(given)
    idx.upsert(_entry(filename="b.kohakutr", preview="Plan the trip"))
    assert [row["name"] for row in idx.list(search="mira").rows] == ["a"]


class TestMutations:

    def test_the_same_text_is_not_indexed_again(self, idx, monkeypatch):
        idx.upsert(_entry(filename="a.kohakutr", preview="same"))
        updates = []
        original = idx._search.update

        def update(*args, **kwargs):
            updates.append(args)
            return original(*args, **kwargs)

        monkeypatch.setattr(idx._search, "update", update)
        idx.upsert(_entry(filename="a.kohakutr", preview="same", last_active="later"))
        assert updates == []
        assert idx.get("a.kohakutr")["last_active"] == "later"
        idx.upsert(_entry(filename="a.kohakutr", preview="another"))
        assert len(updates) == 1
        assert idx.list(search="another").total == 1
        assert idx.list(search="same").total == 0

    def test_an_index_with_large_pages_keeps_its_rows(self, tmp_path, monkeypatch):
        side = tmp_path / ".kt-index.kvault"
        with monkeypatch.context() as earlier:
            earlier.setattr(store_mod, "PAGE_SIZE", 32768)
            index = SessionIndex(side)
            index.upsert(_entry(filename="a.kohakutr", preview="kept words"))
            index.close()
        assert page_size(side) == 32768
        index = SessionIndex(side)
        try:
            assert page_size(side) == PAGE_SIZE
            assert index.list(search="kept").total == 1
        finally:
            index.close()

    def test_upsert_recovers_when_fts_row_missing(self, idx):
        # If the FTS row is gone (sidecar corruption / manual edit)
        # but the entries row still references its rowid, upsert
        # transparently re-inserts the FTS row.
        e = _entry(filename="a.kohakutr")
        idx.upsert(e)
        orig_rowid = e._search_rowid
        # Drop the FTS row out from under us.
        idx._search.delete(orig_rowid)
        # Now upsert again with the entries row still claiming the
        # stale rowid.
        e2 = _entry(filename="a.kohakutr", preview="recovered")
        idx.upsert(e2)
        assert e2._search_rowid > 0
        # Search still finds it.
        assert idx.list(search="recovered").total == 1

    def test_an_entry_is_stored_whole_or_not_at_all(self, idx, monkeypatch):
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

    def test_delete_handles_missing_fts_row(self, idx, monkeypatch):
        idx.upsert(_entry(filename="a.kohakutr"))

        # Force ``_search.delete`` to raise (sidecar corruption /
        # external mutation race).  ``delete`` swallows the error
        # and still removes the entries row.
        def boom(_rowid):
            raise RuntimeError("simulated FTS row gone")

        monkeypatch.setattr(idx._search, "delete", boom)
        assert idx.delete("a.kohakutr") is True
        assert idx.get("a.kohakutr") is None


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
            other.upsert(_entry(filename="b.kohakutr", name="Third"))
            assert idx.shown_stamp() != before
            assert shows(idx) == ["Second", "Third"]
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


class TestHelpers:

    def test_strip_internal_judges_stop_reason_against_this_boot(self, monkeypatch):
        monkeypatch.setattr(run_state, "BOOT_ID", "now")
        live_here = {"live": True, "boot_id": "now", "stop_reason": None}
        live_before = {"live": True, "boot_id": "earlier", "stop_reason": None}
        drained = {"live": True, "boot_id": "earlier", "stop_reason": "shutdown"}
        stopped = {"live": False, "boot_id": "now", "stop_reason": "user"}
        reasons = [
            _strip_internal({"lifecycle": lc})["stop_reason"]
            for lc in (live_here, live_before, drained, stopped)
        ]
        assert reasons == [None, "crash", "shutdown", "user"]

    @pytest.mark.parametrize("stopped_at, shown", [(1.0, "crash"), (3.0, "user")])
    def test_a_team_stopped_after_its_first_part_was_cut_off(self, stopped_at, shown):
        """Fault: a team its user stopped was listed as cut off."""
        cut = {"live": False, "stop_reason": "crash", "updated_at": 2.0}
        rest = {"live": False, "stop_reason": "user", "updated_at": stopped_at}
        parts = [{"lifecycle": cut, "node_id": "desk"}, {"lifecycle": rest}]
        row = _strip_internal({"lifecycle": rest, "parts": parts})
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


class TestLocations:
    """``location_counts`` groups by folder; ``list(locations=)`` filters by it."""

    @staticmethod
    def _put(idx, filename, *, pwd, node_id="", last_active="2026-01-01"):
        entry = _entry(filename=filename, node_id=node_id, last_active=last_active)
        entry.pwd = pwd
        idx.upsert(entry)

    def test_counts_and_latest_activity_per_node_and_folder(self, idx):
        self._put(idx, "a1.kohakutr", pwd="/a", last_active="2026-01-01")
        self._put(idx, "a2.kohakutr", pwd="/a", last_active="2026-03-01")
        self._put(idx, "a3.kohakutr", pwd="/a", node_id="w1")
        self._put(idx, "none.kohakutr", pwd="")
        assert idx.location_counts() == {
            ("", "/a"): (2, "2026-03-01"),
            ("w1", "/a"): (1, "2026-01-01"),
            ("", ""): (1, "2026-01-01"),
        }

    def test_list_keeps_only_selected_locations(self, idx):
        self._put(idx, "a.kohakutr", pwd="/a", last_active="2026-01-02")
        self._put(idx, "b.kohakutr", pwd="/b")
        self._put(idx, "remote.kohakutr", pwd="/a", node_id="w1")
        page = idx.list(locations={("", "/a")})
        assert [row["filename"] for row in page.rows] == ["a.kohakutr"]
        assert page.total == 1
        assert idx.list(locations=set()).total == 0
        assert idx.list(locations=None).total == 3


def test_what_another_process_writes_is_in_the_next_list(tmp_path):
    """The node beside the server writes rows; projects are counted without a scan."""
    server = SessionIndex(tmp_path / "index.kvault")
    node = SessionIndex(tmp_path / "index.kvault")
    try:
        server.upsert(_entry(filename="one.kohakutr", node_id="a"))
        assert [set(ix.location_counts()) for ix in (server, node)] == [{("a", "")}] * 2
        node.upsert(_entry(filename="one.kohakutr", node_id="b"))
        node.upsert(_entry(filename="two.kohakutr", node_id="b"))
        assert server.location_counts()[("b", "")][0] == 2
        assert server.list().total == 2
        server.delete("two.kohakutr")
        assert node.names() == {"one"}
        node.clear()
        assert server.location_counts() == {}
    finally:
        server.close()
        node.close()
