"""What a creature was doing when its process ended, and what it hears of it."""

import asyncio

import pytest

import kohakuterrarium.session.run_state as rs
from kohakuterrarium.session.history.inbound import RESTARTED, as_shown
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.studio.sessions.live.after_start import crashed
from kohakuterrarium.studio.sessions.live.run_classes import (
    CONTINUE_NUDGE,
    apply_run_classes,
    read_killed_jobs,
    read_run_classes,
    read_whole_run,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.host import CutOff
from tests.helpers.waiting import wait_until


def test_a_cut_off_turn_left_to_the_user_stays_so_until_the_next_one(
    tmp_path, monkeypatch
):
    path = tmp_path / "s.kohakutr"

    def boot(name, *steps):
        monkeypatch.setattr(rs, "BOOT_ID", name)
        store = SessionStore(str(path))
        if not store.meta.get("agents"):
            store.init_meta("s", "agent", "", ".", ["a"])
        for step in steps:
            step(store)
        store.close(update_status=False)

    def turn(store):
        rs.write_run(store, "a", rs.STARTED)

    boot("one", turn)
    boot("two", lambda store: rs.leave_to_user(store, "a"))
    boot("three")
    assert read_run_classes(path) == {"a": "left_to_user"}
    boot("three", turn)
    boot("four")
    assert read_run_classes(path) == {"a": "interrupted"}
    assert read_run_classes(path, of_boot="three") == {"a": "interrupted"}
    assert read_run_classes(path, of_boot="two") == {}


def test_a_cut_off_turn_keeps_its_restart_until_the_next_one(tmp_path, monkeypatch):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("s", "agent", "", ".", ["a"])
    monkeypatch.setattr(rs, "BOOT_ID", "one")
    rs.set_lifecycle(store, live=True)
    rs.write_run(store, "a", rs.STARTED)
    monkeypatch.setattr(rs, "BOOT_ID", "two")
    rs.set_lifecycle(store, live=True)
    rs.leave_to_user(store, "a", {"id": "one", "at": 5.0})

    def found():
        return rs.cut_off_in(rs.read_run(store, "a"), rs.read_lifecycle(store.meta))

    assert found() == {"id": "one", "at": 5.0, "noted": True}
    # Not opened for two more restarts, it is still what the first one did.
    monkeypatch.setattr(rs, "BOOT_ID", "four")
    assert found()["id"] == "one"
    rs.write_run(store, "a", rs.STARTED)
    rs.write_run(store, "a", rs.IDLE)
    assert found() is None
    # One that a person opened from History was not running when KT ended.
    rs.write_run(store, "a", rs.STARTED)
    rs.leave_to_user(store, "a")
    assert found() is None
    store.close(update_status=False)


def test_the_end_of_the_node_process_alone_is_told_from_a_restart(
    tmp_path, monkeypatch
):
    path = tmp_path / "s.kohakutr"
    monkeypatch.setattr(rs, "BOOT_ID", "node")
    store = SessionStore(str(path))
    store.init_meta("s", "agent", "", ".", ["a"])
    rs.set_lifecycle(store, live=True)
    rs.write_run(store, "a", rs.STARTED)
    store.close(update_status=False)
    where = {"session_id": "s", "session_dir": str(tmp_path)}
    live_sessions().add(path, **where, boot_id="node")
    # The server asks, a process of its own.
    monkeypatch.setattr(rs, "BOOT_ID", "server")
    assert not read_whole_run(path)["crashed"]
    assert crashed(tmp_path, "other") == set()
    assert not read_whole_run(path)["crashed"]
    assert len(crashed(tmp_path, "node")) == 1
    assert read_whole_run(path)["crashed"]
    # The next process has it, and then all of KT ends: that is a restart.
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    store = SessionStore(str(path))
    rs.set_lifecycle(store, live=True)
    store.close(update_status=False)
    live_sessions().add(path, **where, boot_id="next")
    assert not read_whole_run(path)["crashed"]


def test_a_turn_that_ended_with_its_host_in_this_boot_was_cut_off(tmp_path):
    """The host of one account ends while the server goes on."""
    path = tmp_path / "s.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("s", "agent", "", ".", ["a", "b"])
    rs.set_lifecycle(store, live=True)
    rs.write_run(store, "a", rs.STARTED)
    rs.write_run(store, "b", rs.IDLE)
    assert read_run_classes(path) == {"a": "idle", "b": "idle"}
    rs.mark_shutdown(store)
    store.close(update_status=False)
    assert read_run_classes(path) == {"a": "interrupted", "b": "idle"}


async def test_a_cut_off_turn_waits_for_the_user_until_it_is_to_go_on(
    scripted, creature_dir, tmp_path
):
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        keep = await engine.add_creature(str(creature_dir), name="keep", io="none")
        # What was left to the user stays so when others are told to go on.
        for how, nudge in (("interrupted", False), ("left_to_user", True)):
            await apply_run_classes(engine, keep.graph_id, {"keep": how}, nudge=nudge)
            await asyncio.sleep(0.1)
            assert _user_messages(keep) == [] and keep.turn_status()["cut_off"]
        await apply_run_classes(
            engine, keep.graph_id, {"keep": "interrupted"}, nudge=True
        )
        # The user did not write it: clients show it as a notice.
        rows = await wait_until(lambda: _rows(keep, "trigger_fired"))
        assert [(row["trigger_id"], row["content"]) for row in rows] == [
            (RESTARTED, CONTINUE_NUDGE)
        ]
        assert not _rows(keep, "user_input")
        assert not keep.turn_status().get("cut_off") and not keep.go_on()


@pytest.mark.parametrize("found, times", [("idle", 0), ("interrupted", 1)])
async def test_who_lost_a_job_hears_of_a_cut_off_turn_only_when_it_had_one(
    scripted, creature_dir, tmp_path, found, times
):
    cut_off = "that turn was cut off"
    assert cut_off in CONTINUE_NUDGE
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        keep = await engine.add_creature(str(creature_dir), name="keep", io="none")
        lost = {"keep": [_job("bg")]}
        await apply_run_classes(
            engine, keep.graph_id, {"keep": found}, nudge=True, jobs=lost
        )
        asked, *_ = await wait_until(lambda: keep.agent.llm.call_log)
        assert (str(asked).count("job bg"), str(asked).count(cut_off)) == (1, times)


async def test_a_stopped_creature_hears_of_it_when_it_is_started(
    scripted, creature_dir, tmp_path
):
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        halt = await engine.add_creature(str(creature_dir), name="halt", io="none")
        waiting = [{"id": "p1", "content": "hello", "boot_id": "before", "ts": 1.0}]
        await apply_run_classes(
            engine,
            halt.graph_id,
            {"halt": "stopped"},
            nudge=True,
            inputs={"halt": waiting},
            jobs={"halt": [_job("lost")]},
        )
        await asyncio.sleep(0.05)
        assert not halt.is_running and _user_messages(halt) == []
        (shown,) = halt.agent.waiting_events
        assert shown["unsent"] and shown["preview"] == "hello"
        await engine.start(halt.creature_id)
        await halt.run("go on", timeout=20)
        assert str(halt.agent.llm.call_log[-1]).count("job lost") == 1


async def test_who_had_only_something_to_read_waits_since_the_first_crash(
    scripted, creature_dir, tmp_path
):
    """It waits for the user once, however often KT ends before the user has it go on."""
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    try:
        keep = await engine.add_creature(str(creature_dir), name="keep", io="none")
        mail = {"keep": [{"id": "m1", "text": "HELLO", "boot_id": "before"}]}
        sid = keep.graph_id
        await apply_run_classes(
            engine, sid, {}, nudge=False, mail=mail, restart="first"
        )
        await apply_run_classes(engine, sid, {}, nudge=False, restart="second")
        assert keep.turn_status()["restart"]["id"] == "first"
    finally:
        await engine.shutdown()


@pytest.mark.parametrize("comes_back", [True, False])
async def test_a_turn_whose_work_may_come_back_is_no_question_until_that_is_known(
    scripted, creature_dir, comes_back
):
    async with Terrarium() as engine:
        keep = await engine.add_creature(str(creature_dir), name="keep", io="none")
        known, then = asyncio.get_running_loop().create_future(), asyncio.Event()

        async def unless():
            return await known

        cut_off = CutOff("go on", restart={"id": "first", "at": 1.0})
        keep.stand_unless(cut_off, unless, then.set)
        await asyncio.sleep(0)
        assert not keep.turn_status().get("cut_off") and keep.begins_to_go_on
        known.set_result(comes_back)
        await wait_until(lambda: not keep.begins_to_go_on, what="the end of the wait")
        assert bool(keep.turn_status().get("cut_off")) is not comes_back
        assert then.is_set() is not comes_back


def _rows(creature, kind):
    events = creature.agent.session_store.get_events("keep")
    return [row for row in map(as_shown, events) if row["type"] == kind]


def _user_messages(creature):
    return [
        m["content"]
        for m in creature.agent.controller.conversation.to_messages()
        if m["role"] == "user"
    ]


def _job(job_id, name="bash", kind="tool", detail="command='sleep 9'"):
    return {"job_id": job_id, "kind": kind, "name": name, "detail": detail, "ts": 0}


def test_read_killed_jobs_scopes_to_the_dead_boot(tmp_path, monkeypatch):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("s", "terrarium", "", ".", ["a", "b", "c"])
    monkeypatch.setattr(rs, "BOOT_ID", "earlier")
    store.append_event(
        "a", "tool_call", {"name": "bash", "call_id": "ancient", "ts": 1}
    )
    lifecycle = rs.set_lifecycle(store, live=True)
    hosted = lifecycle["hosted_at"]
    store.append_event(
        "a", "tool_call", {"name": "bash", "call_id": "bg", "ts": hosted + 1}
    )
    store.append_event(
        "b", "tool_call", {"name": "make", "call_id": "torn", "ts": hosted + 2}
    )
    rs.mark_shutdown(store)
    shutdown_at = rs.read_lifecycle(store)["updated_at"]
    store.append_event(
        "b",
        "tool_result",
        {"call_id": "torn", "cancelled": True, "ts": shutdown_at + 1},
    )
    rs.thaw(store)
    store.close(update_status=False)

    def lost():
        found = read_killed_jobs(path)
        return {agent: [j["job_id"] for j in jobs] for agent, jobs in found.items()}

    # The next process may be killed before it has told anybody.
    monkeypatch.setattr(rs.time, "time", lambda: hosted + 60)
    for boot in ("next", "now"):
        monkeypatch.setattr(rs, "BOOT_ID", boot)
        assert lost() == {"a": ["bg"], "b": ["torn"]}
        store = SessionStore(str(path))
        rs.set_lifecycle(store, live=True)
        store.close(update_status=False)
    store = SessionStore(str(path))
    rs.settle_owed(store)
    store.close(update_status=False)
    assert lost() == {}


@pytest.mark.parametrize("server_before", [False, True])
def test_the_jobs_of_a_killed_terminal_are_those_since_it_began(
    tmp_path, monkeypatch, server_before
):
    path = tmp_path / "terminal.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("l", "agent", "", ".", ["a", "b"])
    if server_before:
        monkeypatch.setattr(rs.time, "time", lambda: 90.0)
        rs.set_lifecycle(store, live=True)
        rs.mark_shutdown(store)
        rs.thaw(store)
        monkeypatch.undo()
    monkeypatch.setattr(rs, "BOOT_AT", 100.0)
    rs.write_run(store, "a", rs.STARTED, now=300.0)
    for agent, job, ts in (("a", "old", 50), ("a", "first turn", 150), ("b", "x", 95)):
        store.append_event(
            agent, "tool_call", {"name": "bash", "call_id": job, "ts": ts}
        )
    stopped = {"name": "bash", "call_id": "stopped by the user", "ts": 160}
    store.append_event("a", "tool_call", stopped)
    store.append_event("a", "tool_result", {**stopped, "cancelled": True, "ts": 170})
    store.close(update_status=False)
    lost = {a: [j["job_id"] for j in js] for a, js in read_killed_jobs(path).items()}
    assert lost.pop("a") == ["first turn"]
    assert lost == ({"b": ["x"]} if server_before else {})


async def test_who_opens_a_session_has_its_lost_jobs_told_with_the_next_message(
    scripted, creature_dir, tmp_path
):
    path = tmp_path / "s.kohakutr"
    lost = {"jobs": {"keep": [_job("bg")]}, "nudge": False}
    async with Terrarium() as engine:
        keep = await engine.add_creature(str(creature_dir), name="keep", io="none")
        await engine.attach_session(keep.graph_id, path)
        await apply_run_classes(engine, keep.graph_id, {}, **lost)
        await asyncio.sleep(0.05)
        assert _user_messages(keep) == []
    assert read_killed_jobs(path) == {}

    # It was closed again before anybody wrote.
    engine = await Terrarium.resume(str(path))
    async with engine:
        (keep,) = engine.list_creatures()
        for text in ("hello", "and now?"):
            await keep.run(text, timeout=20)
        first, second = keep.agent.llm.call_log
        assert str(first[-1]["content"]).count("job bg") == 1
        assert "job bg" not in str(second[-1]["content"])
