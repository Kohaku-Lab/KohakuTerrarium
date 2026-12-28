"""Merging sessions whose creatures were recorded under one record key."""

import asyncio
import threading
from concurrent.futures import wait
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.files import newest_sessions
from kohakuterrarium.session.run_state import read_run
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.plugin_state import plugin_state_prefix
from kohakuterrarium.terrarium.creature.naming import record_key, rename_creature
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.session.event_copy import EventCopy
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.session.store.joined.conftest import add_turn, manifest, said

ROWS = 600


async def _add(engine, creature_id, name, **where):
    return await engine.add_creature(
        AgentConfig(name=name, system_prompt="test", tools=[]),
        llm=ScriptedLLM(["ack"] * 5),
        io="headless",
        creature_id=creature_id,
        **where,
    )


def _store(engine, creature_id):
    return engine.get_creature(creature_id).agent.session_store


def _notes(store, key):
    return [e["n"] for e in store.get_events(key) if e["type"] == "note"]


def _record(store, key, owner):
    """Records of every kind that a session keeps for one creature."""
    store.append_events(
        key, [{"type": "note", "n": f"{owner}-{i}"} for i in range(ROWS)]
    )
    for turn in (1, 2, 3):
        add_turn(store, key, turn, f"{owner} {turn}")
    events = store.get_events(key)
    asked = [e["event_id"] for e in events if e["type"] == "user_message"]
    store.append_event(
        key,
        "compact_complete",
        {
            "round": 1,
            "summary": f"{owner} past",
            "replaced_from_event_id": asked[0],
            "replaced_to_event_id": asked[2] - 1,
        },
        turn_index=3,
        branch_id=1,
    )
    store.state[f"{key}:scratchpad"] = {"owner": owner}
    store.state[f"{key}:triggers"] = [
        {
            "trigger_id": f"channel_{key}_news",
            "data": {"subscriber_id": f"{key}_news"},
        }
    ]
    store.state[plugin_state_prefix(key) + '"todo","items"]'] = [owner]
    run = store.next_subagent_run(key, "explore")
    store.save_subagent(key, "explore", run, {"job_id": f"{owner}-job"}, [])
    store.save_turn_rollup(key, 1, {"tokens": len(owner)})


def _assert_records(store, key, owner, notes):
    assert _notes(store, key) == notes
    events = store.get_events(key)
    assert said(store, key) == [f"{owner} {turn}" for turn in (1, 2, 3)]
    asked = [e["event_id"] for e in events if e["type"] == "user_message"]
    [compact] = [e for e in events if e["type"] == "compact_complete"]
    assert compact["summary"] == f"{owner} past"
    assert compact["replaced_from_event_id"] == asked[0]
    assert asked[1] < compact["replaced_to_event_id"] < asked[2]
    kept = [m["content"] for m in store.load_conversation(key) if m["role"] == "user"]
    assert f"{owner} past" in kept
    assert store.state[f"{key}:scratchpad"] == {"owner": owner}
    [trigger] = store.state[f"{key}:triggers"]
    assert trigger["trigger_id"] == f"channel_{key}_news"
    assert trigger["data"]["subscriber_id"] == f"{key}_news"
    assert store.state[plugin_state_prefix(key) + '"todo","items"]'] == [owner]
    [run] = store.list_subagent_runs(parent=key)
    assert run["meta"]["job_id"] == f"{owner}-job"
    rollup = store.get_turn_rollup(key, 1)
    assert (rollup["agent"], rollup["tokens"]) == (key, len(owner))


@asynccontextmanager
async def _engine(tmp_path):
    engine = Terrarium(
        pwd=str(tmp_path),
        session_dir=str(tmp_path / "sessions"),
        drive_config=DriveRuntimeConfig(enabled=False),
    )
    async with engine:
        # Both are recorded as "alice"; only the first is shown under another name.
        first = await _add(engine, "first", "alice")
        rename_creature(engine, first, "lead")
        yield engine


@pytest.mark.parametrize("in_place", [False, True])
async def test_both_histories_survive_with_everything_recorded_meanwhile(
    tmp_path, in_place
):
    async with _engine(tmp_path) as engine:
        if in_place:
            # The kept graph's store is then already the file a merge writes to.
            await _add(engine, "helper", "helper")
            await engine.connect("first", "helper", channel="tmp")
            await engine.disconnect("first", "helper")
        await _add(engine, "second", "alice")
        notes = {}
        for creature_id in ("first", "second"):
            creature = engine.get_creature(creature_id)
            assert record_key(creature) == "alice"
            _record(_store(engine, creature_id), "alice", creature_id)
            creature = engine.get_creature(creature_id)
            creature.agent.controller.conversation.append("user", f"{creature_id} past")
            notes[creature_id] = [f"{creature_id}-{i}" for i in range(ROWS)]
        kept = _store(engine, "first")

        merge = asyncio.create_task(engine.connect("first", "second", channel="team"))
        while not merge.done():
            for creature_id, written in notes.items():
                creature = engine.get_creature(creature_id)
                written.append(f"{creature_id}-live-{len(written)}")
                _store(engine, creature_id).append_event(
                    record_key(creature), "note", {"n": written[-1]}
                )
            await asyncio.sleep(0.002)
        await merge
        assert (_store(engine, "first") is kept) is in_place
        assert _store(engine, "first") is _store(engine, "second")
        keys = {cid: record_key(engine.get_creature(cid)) for cid in notes}
        assert keys == {"first": "alice", "second": "second"}
        for creature_id, written in notes.items():
            assert len(written) > ROWS + 3
            store = _store(engine, creature_id)
            _assert_records(store, keys[creature_id], creature_id, written)

        # What each does next is recorded under its own key.
        for creature_id, key in keys.items():
            turn = await engine.get_creature(creature_id).run(f"{creature_id} 4")
            assert turn.ok
            store = _store(engine, creature_id)
            assert said(store, key)[-1] == f"{creature_id} 4"
            assert read_run(store, key)["state"] == "idle"
        for creature_id, other in (("first", "second"), ("second", "first")):
            events = store.get_events(keys[creature_id])
            assert f"{other} 4" not in [e.get("content") for e in events]


@pytest.fixture
def written_at_once(monkeypatch):
    """The thread of a store writes each thing before the loop goes on."""
    submit = SessionStore.submit

    def at_once(store, *args, **kwargs):
        done = submit(store, *args, **kwargs)
        if threading.current_thread() is threading.main_thread():
            wait([done], 20)
        return done

    monkeypatch.setattr(SessionStore, "submit", at_once)


async def test_an_id_that_is_a_record_key_on_the_other_side_is_not_reused(
    tmp_path, written_at_once
):
    """Two teams of one recipe: the id of one is the record key of the other.

    Fault: a row of the merge went into the file that was left, and the conversation
    that went on in the new one could not be read any more.
    """
    async with _engine(tmp_path) as engine:
        await _add(engine, "bob", "bob")
        await _add(engine, "alice", "alice")
        for creature_id in ("first", "alice"):
            _record(_store(engine, creature_id), "alice", creature_id)
            creature = engine.get_creature(creature_id)
            creature.agent.controller.conversation.append("user", f"{creature_id} past")
        await engine.connect("first", "alice", channel="team")
        first, second = (engine.get_creature(c) for c in ("first", "alice"))
        assert (record_key(first), record_key(second)) == ("alice", "alice_2")
        store = _store(engine, "first")
        for key, owner in (("alice", "first"), ("alice_2", "alice")):
            _assert_records(store, key, owner, [f"{owner}-{i}" for i in range(ROWS)])
        triggers = second.agent.trigger_manager._triggers
        assert "channel_alice_2_team" in triggers
        assert "channel_alice_team" not in triggers

        for creature, key in ((first, "alice"), (second, "alice_2")):
            past = f"{creature.creature_id} past"
            assert (await creature.run("Go on")).ok
            kept = store.load_conversation(key) or []
            typed = [one["content"] for one in kept if one["role"] == "user"]
            assert typed == [past, "Go on"]


class _Hold:
    """Hold the first off-loop copy step until released."""

    def __init__(self, monkeypatch):
        self.reached = threading.Event()
        self.release = threading.Event()
        write = EventCopy._copy

        def held(copy, *args):
            if threading.current_thread() is not threading.main_thread():
                self.reached.set()
                assert self.release.wait(20)
            return write(copy, *args)

        monkeypatch.setattr(EventCopy, "_copy", held)

    async def wait(self):
        assert await asyncio.to_thread(self.reached.wait, 20)


async def test_a_newcomer_during_the_copy_gets_a_key_free_in_both_graphs(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path) as engine:
        bob = await _add(engine, "bob", "bob")
        for creature_id, key in (("first", "alice"), ("bob", "bob")):
            _record(_store(engine, creature_id), key, creature_id)
        hold = _Hold(monkeypatch)
        merge = asyncio.create_task(engine.connect("first", "bob", channel="team"))
        await hold.wait()
        late = await _add(
            engine, "late", "alice", graph=bob.graph_id, parent_creature_id="bob"
        )
        assert (late.name, record_key(late)) == ("alice", "late")
        _store(engine, "late").append_event("late", "note", {"n": "late"})
        hold.release.set()
        await merge
        store = _store(engine, "late")
        assert _notes(store, "late") == ["late"]
        assert _notes(store, "alice") == [f"first-{i}" for i in range(ROWS)]


async def test_a_creature_removed_during_the_copy_leaves_its_history_apart(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path) as engine:
        bob = await _add(engine, "bob", "bob")
        await _add(
            engine, "second", "alice", graph=bob.graph_id, parent_creature_id="bob"
        )
        for creature_id in ("first", "second"):
            _record(_store(engine, creature_id), "alice", creature_id)
            creature = engine.get_creature(creature_id)
            creature.agent.controller.conversation.append("user", f"{creature_id} past")
        hold = _Hold(monkeypatch)
        merge = asyncio.create_task(engine.connect("first", "bob", channel="team"))
        await hold.wait()
        await engine.remove_creature("second")
        hold.release.set()
        await merge
        store = _store(engine, "bob")
        assert _notes(store, "alice") == [f"first-{i}" for i in range(ROWS)]
        assert _notes(store, "second") == [f"second-{i}" for i in range(ROWS)]


@pytest.mark.parametrize("sender", ["ben", "second", "first"])
async def test_rows_of_a_departed_creature_mix_with_no_other_history(tmp_path, sender):
    async with _engine(tmp_path) as engine:
        await _add(engine, "ben", "ben")
        _store(engine, "first").append_event("alice", "note", {"n": "first"})
        await engine.connect("first", "ben", channel="tmp")
        await engine.disconnect("first", "ben")
        # Ben's session still holds what the first creature did there.
        assert _notes(_store(engine, "ben"), "alice") == ["first"]
        await _add(engine, "second", "alice")
        _store(engine, "second").append_event("alice", "note", {"n": "second"})
        _store(engine, "first").append_event("alice", "note", {"n": "alone"})
        dropped = engine.get_creature("ben").graph_id

        receiver = "second" if sender == "ben" else "ben"
        await engine.connect(sender, receiver, channel="team")
        store = _store(engine, "ben")
        histories = {
            name: _notes(store, name) for name in store.event_ends() if name != "ben"
        }
        assert (
            histories
            == {
                # The key of the kept graph's rows stays; the other's changes.
                "ben": {"alice": ["first"], "second": ["second"]},
                "second": {"alice": ["second"], f"alice_{dropped}": ["first"]},
                # The same creature's own rows continue as one history.
                "first": {"alice": ["first", "alone"]},
            }[sender]
        )
        if sender != "first":
            key = record_key(engine.get_creature("second"))
            assert histories[key] == ["second"]


@pytest.fixture
def joined_file(tmp_path):
    """A file whose creature was recorded as ``alpha``, then as ``gamma``."""
    path = tmp_path / "sessions" / "joined.kohakutr"
    path.parent.mkdir()
    store = SessionStore(path)
    store.init_meta("s", "agent", "", ".", ["alpha"])
    add_turn(store, "alpha", 1, "one")
    add_turn(store, "gamma", 2, "two")
    store.meta["live_graph_manifest"] = manifest(("first", "gamma", "alpha"))
    store.save_subagent("alpha", "explore", 0, {"job_id": "a"})
    store.save_subagent("gamma", "explore", 0, {"job_id": "g"})
    store.state["gamma:scratchpad"] = {"k": "new"}
    store.save_conversation("gamma", [{"role": "user", "content": "two"}])
    store.close(update_status=False)
    return path


@pytest.mark.parametrize("into_the_joined_file", [False, True])
async def test_a_history_joined_from_two_names_moves_as_one(
    tmp_path, joined_file, into_the_joined_file
):
    async with Terrarium(
        pwd=str(tmp_path),
        # Without a session dir a merge writes into the first graph's store.
        session_dir=None if into_the_joined_file else str(tmp_path / "sessions"),
        drive_config=DriveRuntimeConfig(enabled=False),
    ) as engine:
        await _add(engine, "first", "alpha", session=str(joined_file))
        assert _store(engine, "first").joined
        # The second is named like the later part of the first one's history.
        await _add(
            engine, "second", "gamma", session=str(tmp_path / "sessions/g.kohakutr")
        )
        add_turn(_store(engine, "second"), "gamma", 1, "other")
        await engine.connect("first", "second", channel="team")
        store = _store(engine, "first")
        assert store is _store(engine, "second")
        assert bool(store.joined) is into_the_joined_file
        key = record_key(engine.get_creature("second"))
        assert key == "second"
        assert (said(store, "alpha"), said(store, key)) == (["one", "two"], ["other"])
        assert store.state["alpha:scratchpad"] == {"k": "new"}
        runs = store.list_subagent_runs(parent="alpha")
        assert [run["meta"]["job_id"] for run in runs] == ["a", "g"]
        if not into_the_joined_file:
            assert store.state.get("gamma:scratchpad") is None
            assert "gamma" not in store.conversation
        path = store.path
    saved = SessionStore(path, read_only=True)
    try:
        assert (said(saved, "alpha"), said(saved, key)) == (["one", "two"], ["other"])
    finally:
        saved.close()


async def test_a_new_creature_has_nothing_of_a_removed_one_with_its_name(tmp_path):
    persistent = [{"name": "persistent"}]

    def worker():
        return AgentConfig(name="worker", system_prompt="test", plugins=persistent)

    def state_of(creature):
        messages = creature.agent.controller.conversation.to_messages()
        return (
            [one["content"] for one in messages if one["role"] == "user"],
            creature.agent.plugins.get_plugin("persistent").state.on,
            "Speak French." in creature.agent.get_system_prompt(),
        )

    async with Terrarium(session_dir=str(tmp_path), pwd=str(tmp_path)) as engine:
        lead = await _add(engine, "lead", "lead")
        llm = ScriptedLLM(["ack"] * 5)
        old = await engine.add_creature(worker(), graph=lead.graph_id, llm=llm)
        await old.run("the old task")
        old.agent.update_system_prompt("Speak French.")
        old.agent.plugins.get_plugin("persistent").set_mode(True)
        assert state_of(old) == (["the old task"], True, True)
        await engine.remove_creature(old)
        await engine.add_creature(worker(), graph=lead.graph_id, llm=llm)

    [path] = newest_sessions(tmp_path)
    async with await Terrarium.resume(path, llm=ScriptedLLM(["ack"])) as engine:
        [new] = [one for one in engine.list_creatures() if one.name == "worker"]
        assert state_of(new) == ([], False, False)
        # What the old one said is still in the session.
        store = new.agent.session_store
        assert "the old task" in str(store.get_events("worker"))
