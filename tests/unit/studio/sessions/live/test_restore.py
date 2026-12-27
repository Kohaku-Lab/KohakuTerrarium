"""What a server that starts brings back, once, and what it leaves to others."""

import os
from contextlib import closing

import pytest

import kohakuterrarium.session.run_state as rs
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions.live import live_sessions, restore
from kohakuterrarium.studio.sessions.live.restore import (
    _held_elsewhere,
    restore_live_sessions,
    restore_row,
)
from kohakuterrarium.studio.sessions.lifecycle import start_creature
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.utils.file.lock import FileLock
from tests.helpers.sessions.session_formats import store_whole
from tests.helpers.sessions.slow_opening import being_opened


async def _saved_creature_session(tmp_path, creature_dir, name="alpha"):
    """Run one turn in a creature session, then shut the engine down; returns the session file."""
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    session = await start_creature(service, config_path=str(creature_dir), name=name)
    cid = session.creatures[0]["creature_id"]
    async for _ in service.chat(cid, "hello"):
        pass
    path = engine._session_stores[session.session_id].path
    await engine.shutdown()
    return path


async def test_a_session_that_a_list_is_just_reading_comes_back_too(
    tmp_path, scripted, creature_dir, monkeypatch
):
    path = await _saved_creature_session(tmp_path, creature_dir)
    seen = []

    def look(_session_dir, _target):
        seen.append(live_sessions().get(path)["coming"])
        return ""

    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        services = {str(tmp_path / "sessions"): LocalTerrariumService(engine)}
        # What this process opened itself is not brought back.
        assert await restore_live_sessions(services.get, look) == []
        monkeypatch.setattr(rs, "BOOT_ID", "next")
        async with being_opened(path, monkeypatch, until_refused=True):
            (told,) = await restore_live_sessions(services.get, look)
        assert seen == ["next"], "claimed, and it looks as if it were back"
        assert (told["status"], told.get("error")) == ("restored", None)
        assert [c.name for c in engine.list_creatures()] == ["alpha"]


async def test_failures_missing_files_and_unhosted_rows(tmp_path, monkeypatch):
    registry = live_sessions()
    broken = tmp_path / "broken.kohakutr"
    broken.write_bytes(b"not a session file")
    registry.add(broken, session_id="b", session_dir="d", boot_id="earlier")
    gone = tmp_path / "gone.kohakutr"
    registry.add(gone, session_id="g", session_dir="d", boot_id="earlier")
    away = tmp_path / "not connected" / "away.kohakutr"
    registry.add(away, session_id="a", session_dir="d", boot_id="earlier")
    elsewhere = tmp_path / "elsewhere.kohakutr"
    SessionStore(str(elsewhere)).close(update_status=False)
    registry.add(elsewhere, session_id="e", session_dir="other", boot_id="earlier")
    engine = Terrarium()
    service = LocalTerrariumService(engine)
    try:
        outcomes = {
            o["path"]: o
            for o in await restore_live_sessions(
                lambda d: service if d == "d" else None
            )
        }
    finally:
        await engine.shutdown()
    assert outcomes[str(broken.resolve())]["status"] == "failed"
    # Nobody made the folder, in whose place a drive will be.
    assert outcomes[str(away)]["away"] and not away.parent.exists()
    assert "drive" in registry.get(away)["failed"]
    assert outcomes[str(broken.resolve())]["error"]
    assert registry.get(broken)["failed"] == outcomes[str(broken.resolve())]["error"]
    assert outcomes[str(gone.resolve())]["status"] == "missing"
    assert registry.get(gone) is None
    assert outcomes[str(elsewhere.resolve())]["status"] == "skipped"
    assert registry.get(elsewhere)["failed"] is None


@pytest.mark.parametrize("since_divided", [False, True])
async def test_a_merged_pair_is_restored_once(
    tmp_path, scripted, creature_dir, monkeypatch, since_divided
):
    kept = await _saved_creature_session(tmp_path, creature_dir, name="kept")
    retired = tmp_path / "sessions" / "retired.kohakutr"
    store = SessionStore(str(retired))
    store.init_meta(
        session_id="retired",
        config_type="agent",
        config_path="",
        pwd=str(tmp_path),
        agents=["kept"],
    )
    kept_ro = SessionStore.open_readonly(kept)
    conversation_id = kept_ro.meta.get("conversation_id")
    kept_ro.close(update_status=False)
    store.meta[SUCCESSOR_KEY] = {
        "kind": "merge",
        "state": "ready",
        "targets": [{"path": str(kept), "conversation_id": conversation_id}],
        "agents": ["in the other half"] if since_divided else [],
    }
    store.close(update_status=False)
    registry = live_sessions()
    registry.add(
        retired,
        session_id="retired",
        session_dir=str(tmp_path / "sessions"),
        boot_id="earlier",
    )
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        outcomes = await restore_live_sessions(lambda _d: service)
        assert sorted(o["status"] for o in outcomes) == ["merged", "restored"]
        assert registry.get(retired) is None
        assert len(engine.list_graphs()) == 1
    finally:
        await engine.shutdown()


async def test_restore_row_resolves_its_own_target(tmp_path):
    registry = live_sessions()
    missing = tmp_path / "missing.kohakutr"
    row = registry.add(missing, session_id="m", session_dir="", boot_id="earlier")
    # An empty folder is one with nothing mounted: its drive may come back.
    outcome = await restore_row(object(), row)
    assert (outcome["status"], outcome["away"]) == ("failed", True)
    assert registry.get(missing) is not None
    broken = tmp_path / "broken.kohakutr"
    broken.write_bytes(b"junk")
    assert (await restore_row(object(), row))["status"] == "missing"
    assert registry.get(missing) is None
    row = registry.add(broken, session_id="b", session_dir="", boot_id="earlier")
    outcome = await restore_row(object(), row)
    assert outcome["status"] == "failed"
    assert registry.get(broken)["claimed_by"] == rs.BOOT_ID


@pytest.mark.parametrize("theirs", ["another server", "another process"])
async def test_what_others_run_is_left_to_them(
    tmp_path, scripted, creature_dir, monkeypatch, theirs
):
    other = theirs == "another server"
    monkeypatch.setattr(rs, "SERVER_KEY", "port:8849" if other else "port:8848")
    path = await _saved_creature_session(tmp_path, creature_dir)
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    monkeypatch.setattr(rs, "SERVER_KEY", "port:8848")
    holder = FileLock(f"{path}.lock")
    if not other:
        with closing(SessionStore(path)) as store:
            store.meta["lifecycle"] = {"live": True, "boot_id": "another"}
        holder.acquire()
        # The lock is taken in this process; its holder is told to be another one.
        monkeypatch.setattr(FileLock, "read_holder_pid", lambda _lock: os.getpid() + 1)
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        assert await restore_live_sessions(lambda _dir: service) == []
        assert engine.list_graphs() == []
        row = live_sessions().get(path)
        assert (row["claimed_by"], row["failed"]) == (None, None)
    if not other:
        holder.release()


async def test_one_that_is_never_let_go_is_told_and_not_opened(
    tmp_path, scripted, creature_dir, monkeypatch
):
    path = await _saved_creature_session(tmp_path, creature_dir)
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    monkeypatch.setattr(restore, "FORMER_ENDS_SECONDS", 0)
    monkeypatch.setattr(FileLock, "read_holder_pid", lambda _lock: os.getpid() + 1)
    holder = FileLock(f"{path}.lock")
    holder.acquire()
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        (told,) = await restore_live_sessions(lambda _dir: service)
        assert engine.list_graphs() == []
    holder.release()
    assert told["status"] == "failed" and str(os.getpid() + 1) in told["error"]
    assert live_sessions().get(path)["failed"] == told["error"]


async def test_lock_held_by_this_process_does_not_count_as_elsewhere(tmp_path):
    """A leaked handle from an earlier restore must not strand the row forever."""
    path = tmp_path / "s.kohakutr"
    leaked = FileLock(str(path) + ".lock")
    leaked.acquire()
    try:
        assert _held_elsewhere(str(path)) is False
    finally:
        leaked.release()


@pytest.mark.parametrize("before", ["one row", "two rows", "opened meanwhile"])
async def test_a_session_that_changes_its_file_comes_back_once_and_is_saved(
    tmp_path, scripted, creature_dir, monkeypatch, before
):
    path = await _saved_creature_session(tmp_path, creature_dir)
    store_whole(path, 2)
    registry = live_sessions()
    if before == "two rows":
        # KT ran in the new format before, and then its file was taken away.
        folder = str(tmp_path / "sessions")
        registry.add(f"{path}-v4", session_id="x", session_dir=folder, boot_id="before")
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    rows = registry.rows()
    try:
        if before == "opened meanwhile":
            await resume_session(service, path)
        outcomes = await restore_live_sessions(lambda _d: service, rows=rows)
        told = {
            "one row": ["restored"],
            "two rows": ["restored", "merged"],
            "opened meanwhile": ["merged"],
        }
        assert [o["status"] for o in outcomes] == told[before]
        ((session_id, store),) = engine._session_stores.items()
        assert [row["path"] for row in registry.rows()] == [f"{path}-v4"]
        (graph,) = engine.list_graphs()
        (creature_id,) = graph.creature_ids
        async for _ in service.chat(creature_id, "said after the restart"):
            pass
        said = [e.get("content") for e in store.get_events("alpha")]
        assert graph.graph_id == session_id and "said after the restart" in said
    finally:
        await engine.shutdown()
