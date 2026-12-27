"""What a resume by the user does beside opening the file."""

import asyncio
import threading
from contextlib import closing
from pathlib import Path

import pytest

import kohakuterrarium.session.run_state as rs
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
    reconcile,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.sessions import index_hooks, lifecycle
from kohakuterrarium.studio.sessions.registry import stores_for
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
async def engine(tmp_path):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        yield engine
    for hook in list(index_hooks.registry().values()):
        await asyncio.to_thread(hook.detach)
    index_hooks.registry().clear()


@pytest.fixture
def saved(tmp_path):
    """Make a saved session of one creature, ``worker``, and return its open store."""
    config = tmp_path / "worker.yaml"
    config.write_text(
        "name: worker\ninput: {type: none}\noutput: {type: none}\n", encoding="utf-8"
    )

    def save(name: str) -> SessionStore:
        store = SessionStore(tmp_path / f"{name}.kohakutr")
        store.init_meta(name, "agent", str(config), str(tmp_path), ["worker"])
        return store

    return save


async def test_the_list_is_brought_up_to_it_beside_the_loop(
    engine, saved, tmp_path, monkeypatch
):
    """And no other session is read for it."""
    for name, said in (("saved", "resume preview"), ("unrelated", "searchable input")):
        with closing(saved(name)) as store:
            store.append_event("worker", "user_input", {"content": said})
    reads, writers = [], set()
    read, upsert = reconcile.read_entry_from_disk, SessionIndex.upsert

    def watched_read(path, known=None):
        reads.append(path.name)
        return read(path, known)

    def watched_upsert(index, entry):
        writers.add(threading.get_ident())
        return upsert(index, entry)

    monkeypatch.setattr(reconcile, "read_entry_from_disk", watched_read)
    monkeypatch.setattr(SessionIndex, "upsert", watched_upsert)
    path = tmp_path / "saved.kohakutr"
    await resume_session(
        LocalTerrariumService(engine), path, llm=ScriptedLLM(["ready"])
    )
    assert "unrelated.kohakutr" not in reads
    index = await asyncio.to_thread(get_session_index_default, tmp_path)
    assert index.get(path.name)["preview"] == "resume preview"
    assert index.names() == {"saved", "unrelated"}
    assert writers and threading.get_ident() not in writers


async def test_a_lost_job_is_told_with_the_next_words_of_the_user(
    engine, saved, tmp_path, monkeypatch
):
    with closing(saved("cutoff")) as store:
        monkeypatch.setattr(rs, "BOOT_ID", "earlier")
        rs.write_run(store, "worker", rs.ACTIVE)
        store.append_event("worker", "tool_call", {"name": "bash", "call_id": "b1"})
    monkeypatch.setattr(rs, "BOOT_ID", "now")
    llm = ScriptedLLM(["x"])
    await resume_session(
        LocalTerrariumService(engine), tmp_path / "cutoff.kohakutr", llm=llm
    )
    (creature,) = engine.list_creatures()
    assert creature.is_running
    await asyncio.sleep(0.05)
    assert not llm.call_log, "nobody has said anything yet"
    await creature.run("hello", timeout=20)
    assert "job b1" in str(llm.call_log[-1])


async def test_the_root_of_a_recipe_is_one_after_a_resume_too(engine, tmp_path):
    recipe = tmp_path / "rooted" / "terrarium.yaml"
    recipe.parent.mkdir()
    recipe.write_text(
        "terrarium:\n  name: rooted\n  root: {system_prompt: r}\n"
        "  creatures:\n    - {name: gamma, system_prompt: g}\n",
        encoding="utf-8",
    )
    service = LocalTerrariumService(engine)
    started = await lifecycle.start_terrarium(
        service, config_path=str(recipe.parent), pwd=str(tmp_path)
    )
    path = Path(stores_for(service)[started.session_id].path)
    await lifecycle.stop_session(service, started.session_id)
    resumed = await resume_session(service, path)
    assert started.has_root and resumed.has_root
