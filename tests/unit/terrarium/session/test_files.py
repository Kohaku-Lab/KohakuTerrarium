"""Unit tests for :mod:`kohakuterrarium.terrarium.session.files`."""

import os
import threading
import time
from pathlib import Path

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.session.files import (
    delete_store_files,
    partial_path,
    sweep_partials,
)
from kohakuterrarium.testing.llm import ScriptedLLM


def _leave(path, *, age=3600.0):
    """A session file with sidecars and artifacts, last written ``age`` s ago."""
    names = [path, *(path.with_name(path.name + e) for e in ("-wal", "-shm", ".lock"))]
    for item in names:
        item.write_bytes(b"x")
        os.utime(item, (time.time() - age,) * 2)
    folder = artifacts_folder(path)
    folder.mkdir()
    (folder / "image.png").write_bytes(b"png")
    return {*names, folder}


def _present(directory):
    settings = Path(os.environ["KT_CONFIG_DIR"])
    return set(directory.iterdir()) - {settings}


def test_only_unfinished_copies_are_removed(tmp_path):
    copy = _leave(partial_path(tmp_path / "graph_1.kohakutr"))
    kept = set()
    for name in (
        "graph_1.kohakutr",
        "graph_1.kohakutr.v2",
        "download.copy.partial",
        "note.partial",
    ):
        kept |= _leave(tmp_path / name)
    sweep_partials(tmp_path)
    assert _present(tmp_path) == kept
    assert not copy & kept


def test_a_file_that_another_process_just_reads_is_removed(tmp_path):
    """Else a team stopped while it starts stays in the history, empty."""
    path = tmp_path / "graph_1.kohakutr"
    _leave(path)
    readers = [open(tmp_path / name, "rb") for name in (path.name, f"{path.name}-wal")]
    done = [threading.Timer(0.1, one.close) for one in readers]
    for one in done:
        one.start()
    delete_store_files(path)
    for one in done:
        one.join()
    assert _present(tmp_path) == set()


@pytest.mark.parametrize("ending", ["-wal", "-shm", ".lock"])
def test_a_sidecar_without_its_copy_is_removed(tmp_path, ending):
    partial = partial_path(tmp_path / "graph_1.kohakutr")
    orphan = partial.with_name(partial.name + ending)
    orphan.write_bytes(b"x")
    os.utime(orphan, (time.time() - 3600,) * 2)
    sweep_partials(tmp_path)
    assert _present(tmp_path) == set()


def test_a_copy_that_is_being_written_or_renamed_stays(tmp_path):
    writing = partial_path(tmp_path / "graph_1.kohakutr")
    store = SessionStore(writing, writer_lock=True)
    try:
        store.append_event("alice", "text_chunk", {"content": "kept"})
        store.checkpoint()
        for item in tmp_path.iterdir():
            os.utime(item, (time.time() - 3600,) * 2)
        renaming = _leave(partial_path(tmp_path / "graph_2.kohakutr"), age=0)
        before = _present(tmp_path)
        sweep_partials(tmp_path)
        assert _present(tmp_path) == before >= renaming
        assert [e["content"] for e in store.get_events("alice")] == ["kept"]
    finally:
        store.close(update_status=False)


def test_a_copy_that_cannot_be_removed_does_not_stop_the_sweep(tmp_path):
    blocked = partial_path(tmp_path / "graph_1.kohakutr")
    blocked.mkdir()
    os.utime(blocked, (time.time() - 3600,) * 2)
    _leave(partial_path(tmp_path / "graph_2.kohakutr"))
    sweep_partials(tmp_path)
    assert blocked.is_dir()
    assert not list(tmp_path.glob("graph_2*"))


async def test_an_engine_clears_its_session_dir_with_the_first_session(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    stale = partial_path(sessions / "graph_1.kohakutr")
    _leave(stale)
    async with Terrarium(session_dir=str(sessions)) as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(
                AgentConfig(name=name), llm=ScriptedLLM(["unused"]), io="headless"
            )
            assert not stale.exists()
            if name == "alice":
                assert not list(sessions.glob("graph_1*"))
                later = _leave(partial_path(sessions / "graph_2.kohakutr"))
        # One look per engine: later copies are its own business.
        assert later <= _present(sessions)


async def test_a_resume_clears_the_session_dir_too(tmp_path):
    async with Terrarium(session_dir=str(tmp_path / "home")) as engine:
        creature = await engine.add_creature(
            AgentConfig(name="scout"), llm=ScriptedLLM(["ok"]), io="headless"
        )
        saved = creature.agent.session_store.path
    leftover = _leave(partial_path(tmp_path / "home" / "graph_1.kohakutr"))
    async with Terrarium(session_dir=str(tmp_path / "home")) as engine:
        await engine.adopt_session(saved, llm=ScriptedLLM(["ok"]))
        assert not leftover & _present(tmp_path / "home")
