"""Which files may be written: only those whose format this KT knows for certain."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault, VectorKVault
from kohakuvault.errors import KohakuVaultError

from kohakuterrarium.session.migrations import (
    discover_versions,
    ensure_latest_version,
    migrate,
)
from kohakuterrarium.session.occupancy.gate import GATE, ResourceReleaseError
from kohakuterrarium.session.readonly import metadata as readonly_mod
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    SessionFormatError,
    detect_format_version,
)

FUTURE = FORMAT_VERSION + 1


def _meta(path, version):
    with closing(KVault(path, table="meta")) as vault:
        vault.enable_auto_pack()
        vault["format_version"] = version


@pytest.fixture
def path(tmp_path):
    return tmp_path / "session.kohakutr"


@pytest.fixture
def versioned(path):
    _meta(path, 2)
    return path


@pytest.fixture
def index_file(path):
    """The file of a search index that stands alone, without a version."""
    HistoryIndex(str(path)).close()
    return path


def _snapshot(path):
    return path.read_bytes(), path.stat().st_mtime_ns


def _refused_everywhere(path):
    """No writer opens the file, and nothing in it changes."""
    before = _snapshot(path)
    with pytest.raises(SessionFormatError):
        detect_format_version(path)
    for consumer in (SessionStore, HistoryIndex):
        with pytest.raises(SessionFormatError):
            consumer(str(path)).close()
    assert _snapshot(path) == before


# ── the version of a file ─────────────────────────────────────────


@pytest.mark.parametrize(
    ("stored", "version"), [(2, 2), ("3", 3), (True, 1), (FUTURE, FUTURE)]
)
def test_the_marker_says_the_version(path, stored, version):
    _meta(path, stored)
    assert detect_format_version(path) == version


def test_a_file_without_a_marker_is_the_first_version(path):
    KVault(path, table="meta").close()
    assert detect_format_version(path) == 1
    SessionStore(path).close(update_status=False)
    with pytest.raises(FileNotFoundError):
        detect_format_version(path.with_name("nope.kohakutr"))


@pytest.mark.parametrize("version", [2, 3, 4])
def test_a_damaged_marker_is_made_up_for_by_the_tables(open_store, damage, version):
    store = open_store()
    store.meta["format_version"] = version
    store.append_event("a", "text", {}, parent_branch_path=[(1, 1)])
    store.save_conversation("a", [{"role": "user", "content": "hi"}])
    store.close()
    damage(store.path, "meta", "format_version")
    assert detect_format_version(store.path) == version


def test_a_uri_names_the_file_it_opens_and_the_one_it_asks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    real = tmp_path / "real" / "session %20 #.kohakutr"
    with closing(SessionStore(real.as_uri())) as store:
        store.init_meta("uri-session", "agent", "", "", ["alice"])
        assert Path(store.path).resolve() == real.resolve()
    assert real.is_file()
    assert detect_format_version(real.as_uri()) == FORMAT_VERSION
    assert not (tmp_path / "file:").exists()


@pytest.mark.parametrize("version", [FUTURE, str(FUTURE), None, 2.5, 0, -1, "broken"])
@pytest.mark.parametrize("consumer", [SessionStore, HistoryIndex])
def test_unsupported_format_never_opens_writable(path, consumer, version):
    _meta(path, version)
    before = _snapshot(path)
    with pytest.raises(SessionFormatError):
        consumer(str(path)).close()
    assert _snapshot(path) == before


@pytest.mark.parametrize("consumer", [SessionStore, HistoryIndex])
def test_future_family_cannot_fall_back(tmp_path, consumer):
    path = tmp_path / "session.kohakutr.v1"
    future = tmp_path / f"session.kohakutr-v{FUTURE}"
    _meta(path, 1)
    _meta(future, FUTURE)
    before = (_snapshot(path), _snapshot(future))
    with pytest.raises(SessionFormatError):
        consumer(str(path)).close()
    assert (_snapshot(path), _snapshot(future)) == before


@pytest.mark.parametrize(
    "kind", ["malformed", "corrupt", "future_sibling", "future_in_older_name"]
)
def test_readonly_discovery_is_not_writable_admission(tmp_path, kind):
    folder = tmp_path / "sessions"
    folder.mkdir()
    path = folder / "session.kohakutr"
    if kind == "corrupt":
        path.write_bytes(b"not a database")
    else:
        _meta(path, "broken" if kind == "malformed" else 1)
    if kind == "future_sibling":
        _meta(Path(f"{path}.v{FUTURE}"), FUTURE)
    if kind == "future_in_older_name":
        _meta(Path(f"{path}.v2"), FUTURE)

    def files():
        return {
            p.name: _snapshot(p)
            for p in folder.iterdir()
            if not p.name.endswith(("-wal", "-shm"))
        }

    before = files()
    assert discover_versions(path)
    assert files() == before
    expected = ResourceReleaseError if kind == "corrupt" else SessionFormatError
    for call in (
        lambda: SessionStore(path),
        lambda: HistoryIndex(str(path)),
        lambda: ensure_latest_version(path),
        lambda: migrate(path, 2),
    ):
        with pytest.raises(expected):
            call()
    assert files() == before


def test_a_damaged_marker_beside_it_stops_no_session(open_store, tmp_path):
    open_store("s.kohakutr.v4").close()
    older = tmp_path / "s.kohakutr"
    _meta(older, "broken")
    before = _snapshot(older)
    store = open_store("s.kohakutr.v4")
    store.append_event("a", "text", {"content": "goes on"})
    assert [e["content"] for e in store.get_events("a")] == ["goes on"]
    assert _snapshot(older) == before


@pytest.mark.parametrize(
    "damaged",
    [
        lambda whole: bytes(len(whole)),
        lambda whole: whole[: len(whole) // 2],
        lambda whole: b"",
    ],
    ids=["zeros", "half", "empty"],
)
@pytest.mark.parametrize("asked", ["new", "old"])
def test_a_ruined_older_file_beside_it_stops_no_session(
    open_store, tmp_path, damaged, asked
):
    older = tmp_path / "s.kohakutr"
    store = open_store(older.name)
    store.meta["format_version"] = 3
    for n in range(50):
        store.append_event("a", "user_message", {"content": f"{n} " * 40})
    store.close()
    newer = ensure_latest_version(older)
    older.write_bytes(damaged(older.read_bytes()))

    found = ensure_latest_version(newer if asked == "new" else older)
    assert found == newer
    assert len(open_store(found).get_events("a")) == 50


def test_readonly_store_does_not_require_writable_format(path):
    _meta(path, FUTURE)
    before = _snapshot(path)
    with closing(SessionStore(path, read_only=True)) as store:
        assert store.meta["format_version"] == FUTURE
        with pytest.raises(PermissionError):
            store.append_event("alice", "text", {"content": "no"})
    assert _snapshot(path) == before


# ── reading and closing that fail ─────────────────────────────────


@pytest.fixture
def failing(monkeypatch):
    """Let the read of the version fail, or the close that follows it."""
    real_dispose = readonly_mod.dispose

    def failing(*, read=None, close=None):
        def fail_read(*args, **kwargs):
            raise read

        def fail_close(handle):
            real_dispose(handle)
            raise close

        if read is not None:
            monkeypatch.setattr(readonly_mod.KVault, "__getitem__", fail_read)
        if close is not None:
            monkeypatch.setattr(readonly_mod, "dispose", fail_close)

    return failing


@pytest.mark.parametrize("read", [None, ValueError("read failed")], ids=["ok", "bad"])
def test_a_file_that_was_not_closed_is_not_written(versioned, failing, read):
    cleanup = RuntimeError("close failed")
    failing(read=read, close=cleanup)
    with pytest.raises(ResourceReleaseError) as caught:
        detect_format_version(versioned)
    assert caught.value.__cause__ is (read or cleanup)
    assert caught.value.cleanup_errors == (cleanup,)
    assert GATE.snapshot(versioned).legacy_uncertain


_INTERRUPTS = pytest.mark.parametrize(
    "interrupt", [KeyboardInterrupt("stop"), SystemExit(), asyncio.CancelledError()]
)


@_INTERRUPTS
def test_interrupt_survives_close_failure(versioned, failing, interrupt):
    cleanup = RuntimeError("close failed")
    failing(read=interrupt, close=cleanup)
    with pytest.raises(type(interrupt)) as caught:
        detect_format_version(versioned)
    assert caught.value is interrupt
    assert caught.value.metadata_cleanup_errors == (cleanup,)
    assert GATE.snapshot(versioned).legacy_uncertain


@_INTERRUPTS
@pytest.mark.parametrize("read", [None, ValueError("read failed")], ids=["ok", "bad"])
def test_an_interrupted_close_is_told_as_it_is(versioned, failing, interrupt, read):
    failing(read=read, close=interrupt)
    with pytest.raises(type(interrupt)) as caught:
        detect_format_version(versioned)
    assert caught.value is interrupt
    assert caught.value.__cause__ is read
    state = GATE.snapshot(versioned)
    assert state.legacy_uncertain
    assert state.legacy_active == state.legacy_pending == state.new_active == 0


def test_missing_table_from_read_does_not_trigger_legacy_exception(
    versioned, failing, monkeypatch
):
    monkeypatch.setattr(readonly_mod, "copy_legacy_index_only", lambda _: True)
    failing(read=KohakuVaultError("SQLite error: no such table: meta"))
    with pytest.raises(SessionFormatError) as caught:
        detect_format_version(versioned)
    assert type(caught.value.__cause__) is KohakuVaultError


def test_general_reader_keeps_missing_and_close_policy(tmp_path, versioned, failing):
    missing = tmp_path / "missing-meta.kohakutr"
    with closing(sqlite3.connect(missing)) as db:
        db.execute("CREATE TABLE other (data TEXT)")
    assert readonly_mod.read_session_meta(missing) == {}
    failing(close=RuntimeError("close failed"))
    assert readonly_mod.read_session_meta(versioned)["format_version"] == 2
    assert GATE.snapshot(versioned).legacy_uncertain


# ── files that are no sessions ────────────────────────────────────


def _run(path, *statements):
    with closing(sqlite3.connect(path)) as db, db:
        for statement in statements:
            db.execute(statement)


def test_unrelated_database_is_not_unversioned_session(path):
    _run(path, "CREATE TABLE other (data TEXT)")
    _refused_everywhere(path)


@pytest.mark.parametrize("vectors", [False, True], ids=["words", "vectors"])
def test_a_search_index_alone_is_supported(index_file, vectors):
    if vectors:
        VectorKVault(str(index_file), table="memory_vec_4d", dimensions=4).close()
    assert detect_format_version(index_file) == 1
    HistoryIndex(str(index_file)).close()


@pytest.mark.parametrize(
    "statements",
    [
        ["CREATE TABLE mystery (data TEXT)"],
        [
            "DROP TABLE history_blocks",
            "CREATE TABLE history_blocks "
            "(content DEFAULT 'USING fts5(', facets, value_ref)",
        ],
        ["CREATE TABLE memory_fts (content DEFAULT 'USING fts5(', value_ref)"],
        [
            "CREATE TABLE memory_vec_3d "
            "(data TEXT DEFAULT 'USING vec0(vector float[3])')"
        ],
        [
            "CREATE TRIGGER rogue AFTER INSERT ON memory_state "
            "BEGIN DELETE FROM memory_state; END"
        ],
        ["CREATE VIEW rogue AS SELECT * FROM memory_state"],
    ],
    ids=["table", "words", "former-words", "vectors", "trigger", "view"],
)
def test_what_only_looks_like_a_search_index_is_refused(index_file, statements):
    _run(index_file, *statements)
    _refused_everywhere(index_file)


def test_vectors_of_another_size_than_named_are_refused(index_file):
    VectorKVault(str(index_file), table="memory_vec_3d", dimensions=4).close()
    _refused_everywhere(index_file)
