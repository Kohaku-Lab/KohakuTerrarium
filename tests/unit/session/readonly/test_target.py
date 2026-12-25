"""Resume successors never change explicit historical reads."""

import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import (
    active_resume_graph,
    current_file,
    resolve_resume_path,
)
from kohakuterrarium.session.resume.open import open_store_with_migration
from kohakuterrarium.session.store import SessionStore

from tests.helpers.sessions.old_sessions import OLD_FORMAT


def saved(path, agents=("alice",)):
    store = SessionStore(path)
    store.init_meta(path.stem, "agent", "/cfg", str(path.parent), list(agents))
    return store


def successor(source, target, **overrides):
    source.meta["resume_successor"] = {
        "kind": "merge",
        "state": "ready",
        "agents": ["alice"],
        "targets": [
            {
                "path": str(target.path),
                "conversation_id": target.meta["conversation_id"],
            }
        ],
        **overrides,
    }
    source.checkpoint()


def test_a_noted_path_finds_the_file_in_use(tmp_path):
    old, new = tmp_path / "a.kohakutr", tmp_path / "a.kohakutr-v4"
    assert current_file(old) == old, "nothing is there"
    store = saved(old)
    store.meta["format_version"] = OLD_FORMAT
    store.close(update_status=False)
    assert current_file(old) == current_file(tmp_path / "a.kohakutr.v3") == old
    saved(new).close(update_status=False)
    (tmp_path / "a.kohakutr-v99").touch()
    (tmp_path / "a-fork.kohakutr-v4").touch()
    assert current_file(str(old)) == current_file(new) == new
    old.unlink()
    assert current_file(old) == new


def test_chain_resolves_current_file_but_history_stays_original(tmp_path):
    stores = [saved(tmp_path / f"{name}.kohakutr") for name in ("a", "b", "c")]
    try:
        a, b, c = stores
        successor(a, b)
        successor(b, c)
        assert resolve_resume_path(a.path, session_dir=tmp_path) == Path(c.path)
        assert read_session_meta(a.path)["session_id"] == "a"
        historical = open_store_with_migration(a.path)
        historical.close(update_status=False)
        with pytest.raises(SessionNotResumableError, match="superseded"):
            open_store_with_migration(a.path, writer_lock=True)
    finally:
        for store in stores:
            store.close(update_status=False)


@pytest.mark.parametrize(
    "failure",
    ["pending", "split", "cycle", "identity", "missing", "bounds", "membership"],
)
def test_invalid_successor_never_reopens_stale_source(tmp_path, failure):
    root = tmp_path / "sessions"
    root.mkdir()
    a = saved(root / "a.kohakutr")
    away = root / "a drive not connected"
    away.mkdir()
    folder = {"bounds": tmp_path, "missing": away}.get(failure, root)
    b = saved(folder / "b.kohakutr")
    try:
        successor(a, b)
        if failure in ("pending", "split"):
            successor(
                a,
                b,
                **({"state": "pending"} if failure == "pending" else {"kind": "split"}),
            )
        elif failure == "cycle":
            successor(b, a)
        elif failure == "identity":
            b.meta["conversation_id"] = "replaced"
        elif failure == "membership":
            b.meta["agents"] = ["bob"]
        b.checkpoint()
        if failure == "missing":
            b.close(update_status=False)
            shutil.rmtree(away)
        with pytest.raises((SessionNotResumableError, FileNotFoundError)):
            resolve_resume_path(a.path, session_dir=root)
        with pytest.raises(SessionNotResumableError, match="superseded"):
            open_store_with_migration(a.path, writer_lock=True)
        assert read_session_meta(a.path)["session_id"] == "a"
    finally:
        a.close(update_status=False)
        b.close(update_status=False)


@pytest.mark.parametrize("state", ["ready", "pending"])
def test_the_last_one_left_is_its_own_again_once_its_successor_was_deleted(
    tmp_path, state
):
    a, b, c = (saved(tmp_path / f"{name}.kohakutr") for name in ("a", "b", "c"))
    successor(a, b)
    successor(b, c, state=state)
    for store in (a, b, c):
        store.close(update_status=False)
    Path(c.path).unlink()
    assert resolve_resume_path(a.path, session_dir=tmp_path) == Path(b.path)
    open_store_with_migration(b.path, writer_lock=True).close(update_status=False)
    # A session that later has the deleted one's name is no successor of it.
    saved(tmp_path / "c.kohakutr").close(update_status=False)
    assert resolve_resume_path(a.path, session_dir=tmp_path) == Path(b.path)


def test_version_companions_prefer_latest_supported_explicit_file(tmp_path):
    base = tmp_path / "saved.kohakutr"
    stores = [
        saved(base),
        saved(tmp_path / "saved.kohakutr.v2"),
        saved(tmp_path / "saved.kohakutr-v99"),
    ]
    try:
        stores[0].meta["format_version"] = 1
        stores[2].meta["format_version"] = 99
        for store in stores:
            store.checkpoint()
        assert resolve_resume_path(base) == tmp_path / "saved.kohakutr.v2"
        assert resolve_resume_path(stores[2].path) == tmp_path / "saved.kohakutr.v2"
    finally:
        for store in stores:
            store.close(update_status=False)


def test_bare_file_wins_a_version_tie_with_its_retired_companion(tmp_path):
    bare = saved(tmp_path / "graph.kohakutr", agents=("alice", "bob"))
    retired = saved(tmp_path / "graph.kohakutr.v2")
    try:
        bare.checkpoint()
        successor(retired, bare)
        assert resolve_resume_path(bare.path, session_dir=tmp_path) == Path(bare.path)
        assert resolve_resume_path(retired.path, session_dir=tmp_path) == Path(
            bare.path
        )
    finally:
        bare.close(update_status=False)
        retired.close(update_status=False)


def test_explicit_historical_fork_does_not_follow_parent_successor(tmp_path):
    source = saved(tmp_path / "old.kohakutr")
    target = saved(tmp_path / "current.kohakutr")
    child_path = tmp_path / "fork.kohakutr"
    try:
        source.append_event(
            "alice", "user_message", {"content": "historical"}, turn_index=1
        )
        successor(source, target)
        child = source.fork(child_path, at_event_id=1)
        child.close(update_status=False)
        assert resolve_resume_path(child_path) == child_path
    finally:
        source.close(update_status=False)
        target.close(update_status=False)


def test_already_running_target_must_have_same_conversation_identity(tmp_path):
    target = saved(tmp_path / "current.kohakutr")
    try:
        target.checkpoint()
        runtime_store = SimpleNamespace(
            path=target.path, meta={"conversation_id": "another-conversation"}
        )
        engine = SimpleNamespace(
            _session_stores={"graph": runtime_store},
            _topology=SimpleNamespace(graphs={"graph": object()}),
        )
        with pytest.raises(SessionNotResumableError, match="identity changed"):
            active_resume_graph(engine, Path(target.path))
        runtime_store.meta["conversation_id"] = target.meta["conversation_id"]
        assert active_resume_graph(engine, Path(target.path)) == "graph"
    finally:
        target.close(update_status=False)


@pytest.mark.parametrize("kind", ["merge", "split"])
@pytest.mark.parametrize("saved_there", [True, False])
def test_a_merge_that_was_stopped_leaves_the_session_in_one_place(
    tmp_path, kind, saved_there
):
    """KT was killed before the mark was ready, before or after the graph was saved."""
    a, b = (saved(tmp_path / f"{name}.kohakutr") for name in ("a", "b"))
    others = [{"name": "bob"}]
    if kind == "merge":
        b.meta["live_graph_manifest"] = {"creatures": others}
    successor(a, b, state="pending", kind=kind)
    with pytest.raises(SessionNotResumableError, match="pending"):
        resolve_resume_path(a.path)
    if saved_there:
        b.meta["live_graph_manifest"] = {"creatures": [{"name": "alice"}, *others]}
    for store in (a, b):
        store.close(update_status=False)

    if not saved_there:
        assert resolve_resume_path(a.path) == Path(a.path)
        open_store_with_migration(a.path, writer_lock=True).close(update_status=False)
        assert "resume_successor" not in read_session_meta(a.path)
        return
    if kind == "merge":
        assert resolve_resume_path(a.path) == Path(b.path)
    else:
        with pytest.raises(SessionNotResumableError, match="divided"):
            resolve_resume_path(a.path)
    # The list of sessions knows it from now on too.
    assert read_session_meta(a.path)["resume_successor"]["state"] == "ready"
    with pytest.raises(SessionNotResumableError, match="superseded"):
        open_store_with_migration(a.path, writer_lock=True)
