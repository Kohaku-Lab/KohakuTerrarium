"""Offline rebuild: preservation, explicit vector policy, admission and recovery."""

import hashlib
import os
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from pathlib import Path

import numpy as np
import pytest

import kohakuterrarium.session.search.rebuild as maintenance
import kohakuterrarium.session.store.events.values as event_values
import kohakuterrarium.studio.sessions.search.build as builder
from kohakuterrarium.session.occupancy.gate import resource_gate
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.cli.commands import COMMANDS, build_parser
from kohakuterrarium.cli.history import rebuild_index_cli
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.search.rebuild import (
    RebuildRefused,
    inspect_index,
    rebuild_history_index,
)
from kohakuterrarium.session.search.source_events import sourced_events
from kohakuterrarium.session.search.tables.state import IndexState
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.session.store.lifecycle.version import SessionFormatError

from tests.helpers.sessions.session_formats import store_whole

from tests.unit.session.search.former_index import write_former_index


class Embedder(BaseEmbedder):
    dimensions = 4
    # Subclasses stand for the same model.
    identity = "test"

    def encode(self, texts):
        return np.ones((len(texts), self.dimensions), dtype=np.float32)


@contextmanager
def opened_store(path, *, readonly=False):
    store = SessionStore.open_readonly(path) if readonly else SessionStore(path)
    try:
        yield store
    finally:
        store.close(update_status=False)


def seed(path, *, vectors=False):
    with opened_store(path) as store:
        store.init_meta("s", "agent", "", str(path.parent), ["alice", "bob", "empty"])
        with closing(
            HistoryIndex(store.path, Embedder() if vectors else None)
        ) as index:
            for agent in ("alice", "bob"):
                store.append_event(
                    agent,
                    "user_input",
                    {
                        "content": f"SOURCE_{agent.upper()}_MEMORY",
                        "event_id": 50 if agent == "alice" else 51,
                    },
                )
                # Old indexes have no physical source metadata.
                index.index_events(agent, store.get_events(agent))


@contextmanager
def opened_index(path, embedder=None):
    """The index beside the session, as it is, with the store it is of."""
    with opened_store(path, readonly=True) as store:
        with closing(history_beside(path, store, embedder)) as index:
            yield store, index


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def events(path):
    with opened_store(path, readonly=True) as store:
        return store.get_all_events()


def backups(path):
    return list(path.parent.glob(f"{path.name}.before-index-rebuild-*.bak"))


def test_cli_rebuilds_all_agents_preserves_history_and_preferences(tmp_path, capsys):
    path = tmp_path / "legacy.kohakutr"
    seed(path)
    preferences = {"provider": "model2vec", "model": "@base"}
    with opened_store(path) as store:
        store.state["embedding_config"] = preferences
        store.append_event(
            "alice", "text", {"content": "MIRRORED_REPLY", "event_id": 10}
        )
    original = events(path)
    args = build_parser().parse_args(["memory", "rebuild", str(path)])
    assert COMMANDS[args.command](args) == 0
    assert "across 3 creatures" in capsys.readouterr().out
    (backup,) = backups(path)
    assert events(path) == events(backup) == original
    assert inspect_index(backup).fts_rows == 2
    with opened_index(path) as (store, index):
        assert store.state["embedding_config"] == preferences
        assert not index.has_vectors
        for marker in ("SOURCE_ALICE_MEMORY", "SOURCE_BOB_MEMORY", "MIRRORED_REPLY"):
            (hit,) = index.search(marker, mode="fts")
            assert store.events[hit.source_ref]["content"] == marker
            assert hit.source_fingerprint
        assert not index.search("SOURCE_ALICE_MEMORY", mode="fts", agent="empty")


@pytest.mark.parametrize("version", [2, 3])
def test_a_session_of_an_older_format_goes_on_in_a_new_file(tmp_path, capsys, version):
    path = tmp_path / "old.kohakutr"
    seed(path)
    said = "SOURCE_ALICE_MEMORY"
    write_former_index(path, {"alice": [said]}, vectors={said: [1, 0, 0]})
    store_whole(path, version=version)
    before = digest(path)
    assert rebuild_index_cli(str(path), dry_run=True) == 0
    with pytest.raises(RebuildRefused, match="Existing vectors"):
        rebuild_history_index(path)
    # Nothing is converted before the choice.
    assert not list(tmp_path.glob("*-v*"))
    capsys.readouterr()
    assert rebuild_index_cli(str(path), vectors="drop") == 0
    new = Path(f"{path}-v{FORMAT_VERSION}")
    assert str(new) in capsys.readouterr().out
    assert digest(path) == before and not backups(path)
    with opened_index(new) as (_, index):
        assert index.search(said, mode="fts")[0].content == said
    assert not inspect_index(new).vectors_present


def test_vector_choice_dry_run_and_drop_all_dimensions(tmp_path, capsys, monkeypatch):
    path = tmp_path / "old-index.kohakutr"
    seed(path, vectors=True)
    # The former index holds a row that is not part of the history any more.
    old = "OLD_UNSELECTED_TOOL_RESULT"
    write_former_index(
        path, {"alice": ["SOURCE_ALICE_MEMORY", old]}, vectors={old: [1, 0, 0]}
    )
    original = events(path)
    before = digest(path)
    with open(os.devnull, encoding="utf-8") as nobody:
        monkeypatch.setattr(sys, "stdin", nobody)
        assert rebuild_index_cli(str(path)) == 1
    assert "--vectors rebuild" in capsys.readouterr().out
    assert rebuild_index_cli(str(path), dry_run=True) == 0
    assert digest(path) == before and not backups(path)
    with pytest.raises(RebuildRefused, match="Existing vectors"):
        rebuild_history_index(path)
    result = rebuild_history_index(path, vectors="drop")
    assert events(path) == events(result.backup) == original
    assert inspect_index(result.backup).vector_rows == ((3, 1), (4, 2))
    assert not inspect_index(path).vectors_present
    with opened_index(path) as (store, index):
        assert store.state["embedding_config"] == {"provider": "none"}
        assert not index.has_vectors
        assert not index.search("OLD_UNSELECTED_TOOL_RESULT", mode="fts")
        assert index.search("SOURCE_BOB_MEMORY", mode="fts")[0].source_ref
    assert inspect_index(result.backup).fts_rows == 4
    assert inspect_index(path).fts_rows == 2


def test_interrupted_keyword_rebuild_keeps_authority_and_recovers(
    tmp_path, monkeypatch
):
    path = tmp_path / "interrupted.kohakutr"
    seed(path)
    original = events(path)
    commit = IndexState.commit

    def interrupted(self):
        # Fail at publication, after writes, so partial rows really exist.
        if self.known_agent("bob") is not None:
            raise RuntimeError("injected index update failure")
        return commit(self)

    with monkeypatch.context() as patch:
        patch.setattr(IndexState, "commit", interrupted)
        with pytest.raises(
            RebuildRefused, match="injected index update failure"
        ) as exc:
            rebuild_history_index(path)
    (backup,) = backups(path)
    assert str(backup) in str(exc.value)
    assert "may be inconsistent" in str(exc.value)
    assert "Keep the Session offline" in str(exc.value)
    assert "backup is restored" in str(exc.value)
    assert events(path) == events(backup) == original
    assert inspect_index(backup).fts_rows == 2
    with opened_index(path) as (_, index):
        assert index.search("SOURCE_ALICE_MEMORY", mode="fts")
        assert not index.search("SOURCE_BOB_MEMORY", mode="fts")
    rebuild_history_index(path)
    assert events(path) == original
    with opened_index(path) as (_, index):
        assert index.search("SOURCE_BOB_MEMORY", mode="fts")


def test_model_load_and_encode_failures_are_retryable(tmp_path, monkeypatch, capsys):
    path = tmp_path / "vector-retry.kohakutr"
    seed(path, vectors=True)
    with opened_store(path) as store:
        store.state["embedding_config"] = {"provider": "model2vec", "model": None}
    original = events(path)
    before = digest(path)
    attempts = []

    class FailingEmbedder(Embedder):
        def encode(self, texts):
            raise RuntimeError("encoder unavailable")

    class LockedEmbedder(Embedder):
        def encode(self, texts):
            # The external model call occurs inside offline writer ownership.
            with pytest.raises(SessionLockedError):
                acquire_writer_lock(str(path))
            return super().encode(texts)

    def provision(config):
        attempts.append(config)
        assert config["provider"] == "model2vec" and config.get("model") is None
        if len(attempts) == 1:
            raise ImportError("model unavailable")
        return FailingEmbedder() if len(attempts) == 2 else LockedEmbedder()

    monkeypatch.setattr(maintenance, "create_embedder", provision)
    assert rebuild_index_cli(str(path), vectors="rebuild") == 1
    assert "model unavailable" in capsys.readouterr().out
    assert digest(path) == before
    assert rebuild_index_cli(str(path), vectors="rebuild") == 1
    output = capsys.readouterr().out
    assert "encoder unavailable" in output
    assert "may be inconsistent" in output
    assert "Keep the Session offline" in output
    assert "backup is restored" in output
    assert events(path) == original
    assert inspect_index(path).vector_rows == ((4, 0),)
    with opened_index(path, Embedder()) as (_, index):
        assert index.search("SOURCE_ALICE_MEMORY", mode="fts")
        assert not index.search("SOURCE_ALICE_MEMORY", mode="semantic")
    result = rebuild_history_index(path, vectors="rebuild")
    assert result.fts_rows == result.vector_rows == 2
    assert events(result.backup) == events(path) == original
    with opened_index(path, Embedder()) as (_, index):
        (hit,) = index.search("SOURCE_BOB_MEMORY", mode="semantic", agent="bob")
        assert hit.content == "SOURCE_BOB_MEMORY" and hit.source_ref


def test_active_native_handles_refuse_maintenance_then_allow_retry(tmp_path):
    path = tmp_path / "active.kohakutr"
    seed(path)
    original = events(path)
    before = digest(path)
    for open_handle in (
        lambda: opened_store(path),
        lambda: opened_store(path, readonly=True),
        lambda: closing(HistoryIndex(str(path))),
    ):
        with open_handle() as active:
            if isinstance(active, SessionStore):
                active.state.get("embedding_config")
            with pytest.raises(RebuildRefused):
                inspect_index(path)
            with pytest.raises(RebuildRefused):
                rebuild_history_index(path)
            assert not backups(path)
    # The read-only handles may have left SQLite sidecars. Retry without
    # requiring any particular sidecar cleanup implementation.
    assert digest(path) == before
    assert inspect_index(path).fts_rows == 2
    result = rebuild_history_index(path)
    assert result.fts_rows == 2 and events(path) == original


def test_nothing_here_replaces_a_file_while_it_is_compacted(tmp_path, monkeypatch):
    path = tmp_path / "compacted.kohakutr"
    seed(path)
    real, admitted = maintenance.run_apart, []

    def meanwhile(order, *values):
        if order == "compact":
            admitted.append(resource_gate.try_fast(path, eligible=True).lease)
        return real(order, *values)

    monkeypatch.setattr(maintenance, "run_apart", meanwhile)
    rebuild_history_index(path)
    assert admitted == [None]


def test_failed_backup_prevents_index_mutation(tmp_path, monkeypatch):
    path = tmp_path / "backup-failure.kohakutr"
    seed(path)
    before = digest(path)

    def fail(*args):
        raise RebuildRefused("Backup verification failed")

    monkeypatch.setattr(maintenance, "_backup", fail)
    with pytest.raises(RebuildRefused, match="Backup verification failed"):
        rebuild_history_index(path)
    assert digest(path) == before
    assert inspect_index(path).fts_rows == 2


@pytest.mark.parametrize("failure", ["malformed", "incomplete_read"])
def test_bad_source_cannot_publish_empty_replacement(tmp_path, monkeypatch, failure):
    path = tmp_path / "bad-source.kohakutr"
    seed(path)
    if failure == "malformed":
        with opened_store(path) as store:
            store.events["alice:e000001"] = "not an event"
    else:
        real_read = event_values.read_values

        def incomplete(*args, **kwargs):
            if kwargs.get("strict"):
                return iter(())
            return real_read(*args, **kwargs)

        monkeypatch.setattr(event_values, "read_values", incomplete)
        with opened_store(path) as store:
            assert sourced_events(store, "alice") == store.get_events("alice")
    before = digest(path)
    with pytest.raises(RebuildRefused, match="Cannot read or project"):
        rebuild_history_index(path)
    assert digest(path) == before
    assert inspect_index(path).fts_rows == 2
    assert len(backups(path)) == 1


@pytest.mark.parametrize("former", [False, True])
def test_missing_indexed_namespace_is_not_erased(tmp_path, former):
    path = tmp_path / "missing-namespace.kohakutr"
    seed(path)
    if former:
        write_former_index(path, {"carol": ["CAROL"]}, vectors={"CAROL": [1, 0]})
    else:
        with opened_store(path) as store:
            del store.events["bob:e000000"]
    before = digest(path)
    missing = "carol" if former else "bob"
    with pytest.raises(
        RebuildRefused, match=f"Indexed Agent .*{missing}.*no physical source"
    ):
        rebuild_history_index(path, vectors="drop")
    assert digest(path) == before
    assert len(backups(path)) == 1


def test_a_rebuild_gives_the_space_of_the_former_index_back(tmp_path):
    path = tmp_path / "large.kohakutr"
    texts = [f"text {n} " + "word " * 4000 for n in range(400)]
    with opened_store(path) as store:
        store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
        store.append_event("alice", "user_input", {"content": "short"})
    write_former_index(path, {"alice": texts}, vectors={t: [1.0] * 64 for t in texts})
    before = path.stat().st_size
    result = rebuild_history_index(path, vectors="drop")
    assert result.fts_rows == 1
    assert path.stat().st_size < before / 2
    assert result.backup.stat().st_size >= before / 2
    with closing(sqlite3.connect(path)) as db:
        chunks = db.execute("SELECT count(*) FROM memory_vec_64d_vector_chunks00")
        assert chunks.fetchone() == (0,)
        words = db.execute("SELECT count(*) FROM memory_fts_data").fetchone()[0]
        assert words <= 2
    # An older installation can still write its own vectors to the file.
    write_former_index(path, {"alice": ["again"]}, vectors={"again": [1.0] * 64})
    assert inspect_index(path).fts_rows == 2


def test_original_archive_format_gate_allows_retry(tmp_path):
    path = tmp_path / "session.kohakutr"
    seed(path)
    future = Path(f"{path}-v{FORMAT_VERSION + 1}")
    future.write_bytes(b"future sentinel")
    before = digest(path)
    with pytest.raises(SessionFormatError, match=f"format v{FORMAT_VERSION + 1}"):
        rebuild_history_index(path)
    assert digest(path) == before and future.read_bytes() == b"future sentinel"
    assert not backups(path)
    future.unlink()
    assert rebuild_history_index(path).fts_rows == 2


def test_symlink_archive_families_and_writer_locks(tmp_path):
    path = tmp_path / "actual.kohakutr"
    seed(path)
    alias = tmp_path / "alias.kohakutr"
    try:
        alias.symlink_to(path)
    except OSError:
        pytest.skip("file symlinks unavailable")
    original = events(path)
    for target in (alias, path):
        future = Path(f"{target}-v{FORMAT_VERSION + 1}")
        future.write_bytes(b"future sentinel")
        with pytest.raises(SessionFormatError, match=f"format v{FORMAT_VERSION + 1}"):
            rebuild_history_index(alias)
        future.unlink()
        held = acquire_writer_lock(str(target))
        try:
            with pytest.raises(SessionLockedError):
                rebuild_history_index(alias)
        finally:
            release_writer_lock(held)
    assert events(path) == original and alias.samefile(path)
    assert rebuild_history_index(alias).fts_rows == 2
    assert alias.is_symlink() and alias.samefile(path)
    assert events(path) == original


def test_committed_wal_is_preserved_in_original_and_backup(tmp_path):
    path = tmp_path / "committed-wal.kohakutr"
    seed(path)
    code = (
        "import os, sqlite3, sys; "
        "db=sqlite3.connect(sys.argv[1]); "
        "db.execute('PRAGMA journal_mode=WAL'); "
        "db.execute('PRAGMA wal_autocheckpoint=0'); "
        "db.execute('CREATE TABLE preserved_probe (value TEXT)'); "
        "db.execute(\"INSERT INTO preserved_probe VALUES ('committed')\"); "
        "db.commit(); os._exit(0)"
    )
    subprocess.run([sys.executable, "-c", code, str(path)], check=True)
    assert Path(f"{path}-wal").stat().st_size > 0
    result = rebuild_history_index(path)
    for file in (path, result.backup):
        with closing(sqlite3.connect(file)) as db:
            assert db.execute("SELECT value FROM preserved_probe").fetchone() == (
                "committed",
            )


def test_offline_embedding_builder_produces_source_bound_hits(tmp_path, monkeypatch):
    path = tmp_path / "builder.kohakutr"
    with opened_store(path) as store:
        store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
        store.append_event("alice", "user_input", {"content": "SOURCE_ALICE_MEMORY"})
    monkeypatch.setattr(builder, "create_embedder", lambda *_args: Embedder())
    builder.build_index(path, provider="model2vec")
    with opened_index(path, Embedder()) as (store, index):
        for mode in ("fts", "semantic"):
            (hit,) = index.search("SOURCE_ALICE_MEMORY", mode=mode)
            assert store.events[hit.source_ref]["content"] == hit.content
            assert hit.source_fingerprint
