"""A start whose process ended before it was over: ``live.starting`` and ``live.unfinished``."""

import asyncio
from pathlib import Path

import pytest

import kohakuterrarium.session.run_state as rs
import kohakuterrarium.terrarium.session.autosession as autosession
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    write_artifact_bytes,
)
from kohakuterrarium.studio.sessions.lifecycle import start_creature, start_terrarium
from kohakuterrarium.studio.sessions.live import live_sessions, path_key
from kohakuterrarium.studio.sessions.live.after_start import at_work
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions
from kohakuterrarium.studio.sessions.live.starting import START_KEY
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY

CUT = {"boot": "earlier", "comes_back": True}


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "sessions").mkdir()
    return tmp_path / "sessions"


@pytest.fixture
async def service(folder):
    engine = Terrarium(session_dir=str(folder))
    yield LocalTerrariumService(engine)
    await engine.shutdown()


def _cut_off(folder, *, write=None, recorded=False, **start):
    """The file and the row of a start that a process of before did not end."""
    path = folder / "cut.kohakutr"
    store = SessionStore(str(path))
    store.init_meta(
        session_id="cut", config_type="agent", config_path="", pwd="", agents=["a"]
    )
    store.state["a:plugin_options"] = {"permgate": {}}
    store.state["a:scratchpad"] = {}
    store.append_event("a", "session_info", {"model": "m"})
    if recorded:
        store.meta[MANIFEST_KEY] = {"creatures": ["a"]}
    if write is not None:
        write(store)
    store.close(update_status=False)
    live_sessions().add(
        path,
        session_id="cut",
        session_dir=str(folder),
        boot_id="earlier",
        starting={**CUT, **start},
    )
    return path


def _picture(store):
    folder = artifacts_folder(Path(store.path))
    write_artifact_bytes(folder, "a.png", b"png")


def _goals_of_unknown_kind(store):
    Path(f"{store.path}.drives").write_bytes(b"not to be read")


async def _restore(service):
    (outcome,) = await restore_live_sessions(lambda _folder: service)
    return outcome


async def test_a_file_in_which_nothing_was_said_or_made_goes(service, folder):
    path = _cut_off(folder)
    assert (await _restore(service))["status"] == "never_started"
    assert not path.exists() and live_sessions().get(path) is None


@pytest.mark.parametrize(
    "write",
    [
        lambda s: s.append_event("a", "user_input", {"content": "hi"}),
        lambda s: s.append_event("a", "something_new", {}),
        lambda s: s.save_state("a", scratchpad={"note": "remember"}),
        lambda s: s.save_conversation("a", [{"role": "user", "content": "hi"}]),
        lambda s: s.save_channel_message("c", {"sender": "a", "content": "hi"}),
        _picture,
        _goals_of_unknown_kind,
    ],
)
@pytest.mark.parametrize("comes_back", [True, False])
async def test_whatever_was_said_or_made_in_it_stays(
    service, folder, write, comes_back
):
    path = _cut_off(folder, write=write, comes_back=comes_back)
    before = path.read_bytes()
    await _restore(service)
    assert path.exists() and path.read_bytes() == before


async def test_an_unreadable_file_stays(service, folder):
    path = _cut_off(folder)
    path.write_bytes(b"SQLite format 3\0" + b"x" * 5000)
    assert (await _restore(service))["status"] == "failed"
    assert path.stat().st_size == 5016


async def test_a_file_that_somebody_writes_stays(service, folder):
    path = _cut_off(folder)
    holder = SessionStore(str(path), writer_lock=True)
    try:
        await restore_live_sessions(lambda _folder: service)
        assert path.exists() and live_sessions().get(path) is not None
    finally:
        holder.close(update_status=False)


async def test_a_recorded_one_goes_only_when_it_is_started_anew_by_itself(
    service, folder
):
    path = _cut_off(folder, recorded=True)
    # This one is opened, which fails here: the record of its creature is no real one.
    assert (await _restore(service))["status"] == "failed"
    assert path.exists() and live_sessions().remove(path)
    path = _cut_off(folder, recorded=True, comes_back=False)
    assert (await _restore(service))["status"] == "never_started"
    assert not path.exists()


@pytest.mark.parametrize("team", [False, True])
async def test_a_session_is_listed_before_its_file_is_there(
    service, folder, scripted, creature_dir, monkeypatch, team
):
    seen = []
    real = SessionStore.__init__

    def opening(self, path, **options):
        rows = live_sessions().rows()
        seen.append((path_key(path), [path_key(r["path"]) for r in rows], rows))
        real(self, path, **options)

    monkeypatch.setattr(SessionStore, "__init__", opening)
    if team:
        recipe = creature_dir.parent / "team.yaml"
        recipe.write_text(
            "terrarium: {name: duo, creatures: [{name: x, base_config: ./probe}]}",
            encoding="utf-8",
        )
        await start_terrarium(service, config_path=str(recipe), name="Mine")
    else:
        await start_creature(service, config_path=str(creature_dir), name="Mine")
    path, listed, (row,) = seen[0]
    assert listed == [path]
    assert row["starting"] == {"boot": rs.BOOT_ID, "comes_back": True}
    assert row["session_dir"] == str(folder)
    # Once it is over nothing of that is left.
    (row,) = live_sessions().rows()
    assert row["starting"] is None
    (store,) = service.engine._session_stores.values()
    assert START_KEY not in store.meta and store.meta["name"] == "Mine"


async def test_a_failed_start_is_not_listed(
    service, scripted, creature_dir, monkeypatch
):
    async def fails(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(autosession, "open_owned_store", fails)
    with pytest.raises(OSError):
        await start_creature(service, config_path=str(creature_dir))
    assert live_sessions().rows() == []


async def test_a_session_whose_start_was_cut_asks_as_it_would_have(
    folder, scripted, creature_dir, monkeypatch
):
    """The file is as it is between the record of the creature and its settings."""
    approvals.choose(True)
    engine = Terrarium(session_dir=str(folder))
    service = LocalTerrariumService(engine)
    session = await start_creature(service, config_path=str(creature_dir))
    (store,) = engine._session_stores.values()
    assert "permgate" not in await _gates(service, session)
    store.meta[START_KEY] = {"watched": True}
    await engine.shutdown()

    monkeypatch.setattr(rs, "BOOT_ID", "next")
    engine = Terrarium(session_dir=str(folder))
    service = LocalTerrariumService(engine)
    try:
        assert (await _restore(service))["status"] == "restored"
        (graph,) = engine.list_graphs()
        (cid,) = graph.creature_ids
        modules = await service.list_modules(cid)
        assert _is_on(modules)
        assert START_KEY not in engine._session_stores[graph.graph_id].meta
    finally:
        await engine.shutdown()


async def _gates(service, session):
    modules = await service.list_modules(session.creatures[0]["creature_id"])
    return ["permgate"] if _is_on(modules) else []


def _is_on(modules):
    (gate,) = [m for m in modules if m["name"] == "permgate"]
    return bool(gate["enabled"])


async def test_what_ended_the_process_three_times_is_left_closed(folder):
    """A session that was being started or brought back counts as one at work."""
    path = _cut_off(folder)
    assert await asyncio.to_thread(at_work, folder, "earlier") == {path_key(path)}
    assert await asyncio.to_thread(at_work, folder, "other") == set()
    live_sessions().update(path, starting=None, coming="other")
    assert await asyncio.to_thread(at_work, folder, "other") == {path_key(path)}
