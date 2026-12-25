"""What ``kt run`` does with its session file when the run ends."""

import asyncio
import sqlite3
from contextlib import closing

import pytest
import yaml

from kohakuterrarium.cli.run import run
from kohakuterrarium.cli.run import end as run_end
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.summary.edit import set_title
from kohakuterrarium.terrarium.creature.kept_inputs import KeptInput
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terminal.launch import ktui
from kohakuterrarium.terminal.launch import rich
from kohakuterrarium.terminal.launch import tui

SURFACES = {
    "ktui": (ktui, "run_engine_with_ktui"),
    "cli": (rich, "run_engine_with_rich_cli"),
    "tui": (tui, "run_engine_with_tui"),
}


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    folder = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    return folder


@pytest.fixture
def creature(tmp_path):
    folder = tmp_path / "worker"
    folder.mkdir()
    config = {
        "name": "worker",
        "system_prompt": "You are worker.",
        "llm_profile": "codex/gpt-6-astra",
        "input": {"type": "none"},
        "output": {"type": "none"},
    }
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return folder


def _run(monkeypatch, creature, act, mode="ktui", session="__auto__"):
    """A run whose surface starts the creature, does ``act`` and leaves."""

    async def surface(engine, creature_id, store, **_kwargs):
        host = engine.get_creature(creature_id)
        await engine.start(host)
        await act(engine, host, store)

    monkeypatch.setattr(*SURFACES[mode], surface)
    return run.run_agent_cli(
        str(creature), "ERROR", session=session, io_mode=mode, log_stderr="off"
    )


async def _nothing(engine, host, store):
    await asyncio.sleep(0)


async def _talk(engine, host, store):
    await host.agent.inject_input("hello")


async def _wait_in_line(engine, host, store):
    host.agent.pause()
    asyncio.ensure_future(host.agent.inject_event(create_user_input_event("later")))
    while not len(host.agent._event_inbox):
        await asyncio.sleep(0)


async def _wait_for_a_model(engine, host, store):
    kept = KeptInput(host, "p1")
    kept.entry = {"content": "hello"}
    await kept.leave_unsent()
    return kept


async def _take_it_back(engine, host, store):
    await (await _wait_for_a_model(engine, host, store)).settle()


async def _name(engine, host, store):
    await set_title(store, "My plans")


async def _write_in_a_channel(engine, host, store):
    store.save_channel_message("room", {"sender": "user", "content": "hi"})


async def _add_a_creature(engine, host, store):
    config = host.agent.config.agent_path
    await engine.add_creature(config, graph=host.graph_id, name="second", start=False)


async def _remove_it(engine, host, store):
    await engine.remove_creature(host)


async def _add_a_channel(engine, host, store):
    await engine.add_channel(host.graph_id, "room")


async def _set_a_goal(engine, host, store):
    user = ActorRef("user", "local")
    await engine.drives.manager_for(host.graph_id).create_drive(
        CreateDriveRequest(
            kind="generic",
            title="ship",
            scope_type="graph",
            scope_id=host.graph_id,
            owner=user,
            owner_scope="graph",
            created_by=user,
        ),
        actor=user,
        graph_id=host.graph_id,
        is_privileged=True,
    )


async def _come_from_another(engine, host, store):
    store.meta["parent_session_ids"] = ["graph_before"]


async def _keep_a_picture(engine, host, store):
    folder = run_end._artifacts_folder(run_end.Path(store.path))
    folder.mkdir()


@pytest.mark.parametrize("mode", SURFACES)
def test_a_run_in_which_nothing_happened_leaves_no_file(
    sessions, creature, monkeypatch, capsys, mode
):
    seen = []

    async def look(engine, host, store):
        seen.extend(sessions.glob("*.kohakutr"))

    assert _run(monkeypatch, creature, look, mode) == 0
    assert len(seen) == 1
    assert list(sessions.iterdir()) == []
    assert "Session" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "act",
    [
        _talk,
        _wait_in_line,
        _wait_for_a_model,
        _name,
        _write_in_a_channel,
        _add_a_creature,
        _remove_it,
        _add_a_channel,
        _set_a_goal,
        _come_from_another,
        _keep_a_picture,
    ],
)
def test_a_session_with_anything_of_the_user_stays_and_is_announced(
    sessions, creature, monkeypatch, capsys, act
):
    assert _run(monkeypatch, creature, act) == 0
    (kept,) = sessions.glob("*.kohakutr")
    said = capsys.readouterr().out
    assert said.count("saved. To resume:") == 1
    title = read_session_meta(kept, keys=("name",)).get("name")
    assert (title or kept.stem) in said


def test_a_file_the_user_named_stays_though_nothing_happened(
    sessions, creature, monkeypatch, capsys, tmp_path
):
    named = tmp_path / "plans.kohakutr"
    assert _run(monkeypatch, creature, _nothing, session=str(named)) == 0
    assert named.exists()
    assert "plans" in capsys.readouterr().out


def test_a_message_that_was_taken_back_does_not_keep_the_file(
    sessions, creature, monkeypatch
):
    assert _run(monkeypatch, creature, _take_it_back) == 0
    assert list(sessions.iterdir()) == []


def test_a_run_that_fails_before_anything_was_said_leaves_no_file(
    sessions, creature, monkeypatch
):
    async def fail(engine, host, store):
        raise RuntimeError("the terminal is gone")

    assert _run(monkeypatch, creature, fail) == 1
    assert list(sessions.glob("*.kohakutr")) == []


def test_a_look_that_is_cancelled_keeps_the_file(
    sessions, creature, monkeypatch, capsys
):
    async def cancelled(*_args):
        raise asyncio.CancelledError

    monkeypatch.setattr(run_end.RunEnd, "_looks_unused", cancelled)
    with pytest.raises((asyncio.CancelledError, KeyboardInterrupt)):
        _run(monkeypatch, creature, _nothing)
    assert len(list(sessions.glob("*.kohakutr"))) == 1
    assert "Session saved" in capsys.readouterr().out


def test_a_mere_start_fills_no_table_that_counts_as_use(
    sessions, creature, monkeypatch
):
    filled = set()

    async def look(engine, host, store):
        await asyncio.sleep(0)
        await store.run(store.flush)
        with closing(sqlite3.connect(store.path)) as db:
            names = [
                name
                for (name,) in db.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            ]
            filled.update(
                name
                for name in names
                if db.execute(f'SELECT EXISTS (SELECT 1 FROM "{name}")').fetchone()[0]
            )

    _run(monkeypatch, creature, look)
    assert filled <= {"kohakuvault_meta", "meta", "state", "events"}
    assert "events" in filled
    assert not list(sessions.glob("*.kohakutr*"))


class TestRemoveUnused:
    def _file(self, folder):
        path = folder / "graph_1_abcdef01.kohakutr"
        store = SessionStore(path)
        store.init_meta("graph_1", "agent", "@p/creatures/a", str(folder), ["a"])
        store.append_event("a", "plugin_hook_timing", {"hook": "on_load"})
        store.close()
        return path

    def test_a_turn_written_while_the_run_was_closing_keeps_it(self, tmp_path):
        path = self._file(tmp_path)
        store = SessionStore(path)
        store.append_event("a", "processing_start", {})
        store.close()
        assert run_end.remove_unused(path) is False
        assert path.exists()

    def test_a_conversation_without_any_event_keeps_it(self, tmp_path):
        path = self._file(tmp_path)
        store = SessionStore(path)
        store.save_conversation("a", [{"role": "user", "content": "hi"}])
        store.close()
        assert run_end.remove_unused(path) is False
        assert path.exists()

    def test_drives_that_cannot_be_read_keep_it(self, tmp_path):
        path = self._file(tmp_path)
        drives = tmp_path / f"{path.name}.drives"
        drives.write_bytes(b"not a database" * 100)
        assert run_end.remove_unused(path) is False
        assert path.exists() and drives.exists()

    def test_a_session_that_cannot_be_read_stays(self, tmp_path):
        path = tmp_path / "broken.kohakutr"
        path.write_bytes(b"not a database" * 100)
        assert run_end.remove_unused(path) is False
        assert path.exists()

    def test_only_that_session_goes(self, tmp_path):
        path = self._file(tmp_path)
        other = path.with_name("graph_1_abcdef012.kohakutr")
        other.write_bytes(path.read_bytes())
        assert run_end.remove_unused(path) is True
        assert [p.name for p in tmp_path.glob("graph_1*")] == [other.name]
