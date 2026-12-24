"""Regression coverage for passive creature state and the open-session fold."""

import asyncio
from dataclasses import replace
from datetime import timezone
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.routes.persistence.open_sessions import (
    _attach_turns,
    _fold_turn,
    list_open_sessions,
)
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.api.session_folders import SessionFolders
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.dto import creature_to_info
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.service.wire import (
    pack_creature_info,
    unpack_creature_info,
)
from kohakuterrarium.testing.llm import ScriptedLLM


def _creature(name):
    agent = Agent(
        AgentConfig(name=name),
        llm=ScriptedLLM([]),
        input_module=NoneInput(),
        output_module=NoneOutput(),
    )
    return Creature(name, name, agent)


@pytest.fixture
async def engine():
    async with Terrarium() as runtime:
        yield runtime


@pytest.mark.asyncio
async def test_observer_attaches_once_on_start(engine):
    creature = _creature("one")
    router = creature.agent.output_router
    assert router._secondary_outputs == []
    assert creature.turn_status() is None

    await engine.add_creature(creature, session=False)
    outputs = list(router._secondary_outputs)
    assert outputs.count(creature._turn_observer) == 1
    await creature.stop()
    await creature.start()
    assert router._secondary_outputs == outputs
    assert creature.turn_status()["state"] == "idle"


@pytest.mark.asyncio
async def test_turn_failures_do_not_break_roster_or_open_rows(
    engine, tmp_path, monkeypatch, caplog
):
    creature = await engine.add_creature(_creature("one"), session=False)
    agent = creature.agent
    service = LocalTerrariumService(engine)
    await agent.output_router.emit(OutputEvent(type="processing_start"))
    with monkeypatch.context() as patch:
        patch.delattr(agent.executor, "job_store")
        roster = await service.list_creatures()
        assert [(entry.creature_id, entry.turn) for entry in roster] == [("one", None)]
        assert creature.get_status()["turn"] is None

    try:
        rows = await list_open_sessions(SessionFolders(tmp_path), service, None)
        assert rows[0]["turn"]["state"] == "running"

        (info,) = await service.list_creatures()
        snapshot = {"state": "future-state", "started_at": None, "ended_at": None}

        async def worker_roster():
            return (replace(info, turn=snapshot),)

        monkeypatch.setattr(service, "list_creatures", worker_roster)
        expected = [{**rows[0], "turn": None}]
        assert (
            await list_open_sessions(SessionFolders(tmp_path), service, None)
            == expected
        )

        snapshot["state"] = "running"
        del snapshot["started_at"]
        assert (
            await list_open_sessions(SessionFolders(tmp_path), service, None)
            == expected
        )
        assert "Failed to attach open session turns" in caplog.text
    finally:
        close_session_index()


@pytest.mark.asyncio
async def test_observer_reads_lifecycle_and_pending_work(engine):
    creature = await engine.add_creature(_creature("one"), session=False)
    agent = creature.agent
    router = agent.output_router
    jobs = agent.executor.job_store

    def state():
        return creature.get_status()["turn"]["state"]

    assert state() == "idle"
    await router.emit(OutputEvent(type="processing_start"))
    assert state() == "running"
    reply = asyncio.get_running_loop().create_future()
    router.widgets.pending_replies["question"] = reply
    assert state() == "waiting"
    reply.cancel()
    assert state() == "running"
    router.notify_activity(
        "processing_error", "recoverable", {"error_type": "CompactError"}
    )
    jobs.register(JobStatus("job", JobType.TOOL, "example", JobState.RUNNING))
    await router.emit(OutputEvent(type="processing_end"))
    assert state() == "running"
    job = jobs.update_status("job", JobState.DONE)
    agent._event_inbox.put(
        EventEnvelope(TriggerEvent(type="tool_complete", content=""))
    )
    assert state() == "running"
    agent._event_inbox.drain_all()
    completed = creature.get_status()["turn"]
    assert completed["state"] == "completed"
    assert completed["ended_at"] == job.end_time.astimezone(timezone.utc).isoformat()

    failed = ("processing_error", {})
    stopped = ("processing_error", {"error_type": "Stopped", "stopped": True})
    interrupted = ("interrupt", {})
    for signals, expected in (
        ([failed], "failed"),
        ([interrupted], "interrupted"),
        ([stopped], "stopped"),
        ([stopped, interrupted], "stopped"),
        ([interrupted, stopped], "stopped"),
        ([stopped, failed], "failed"),
        ([failed, stopped], "failed"),
    ):
        await router.emit(OutputEvent(type="processing_start"))
        for signal, metadata in signals:
            router.notify_activity(signal, "example", metadata)
        await router.emit(OutputEvent(type="processing_end"))
        assert state() == expected

    async def broken_input():
        raise RuntimeError("input unavailable")

    task = asyncio.create_task(broken_input())
    with pytest.raises(RuntimeError):
        await task
    fresh = await engine.add_creature(_creature("fresh"), session=False)
    for host in (fresh, creature):
        host._on_input_task_done(task)
        failed = host.get_status()["turn"]
        assert failed["state"] == "failed"
        assert failed["started_at"] is None
        assert failed["ended_at"] > completed["ended_at"]
        assert host.get_status()["turn"] == failed

    wire = pack_creature_info(creature_to_info(creature))
    assert unpack_creature_info(wire).turn == creature.get_status()["turn"]
    del wire["turn"]
    assert unpack_creature_info(wire).turn is None


def test_fold_prefers_active_then_latest_with_terminal_ties():
    def turn(state, start=None, end=None):
        return {"state": state, "started_at": start, "ended_at": end}

    idle = turn("idle")
    waiting = turn("waiting", "1")
    running = turn("running", "2")
    newer_running = turn("running", "3")
    failed = turn("failed", end="3")
    interrupted = turn("interrupted", end="3")
    stopped = turn("stopped", end="3")
    completed = turn("completed", end="3")
    assert _fold_turn([idle]) == idle
    assert _fold_turn([waiting, newer_running, running, failed]) == running
    assert _fold_turn([waiting, failed]) == waiting
    assert _fold_turn([completed, interrupted, failed]) == failed
    assert _fold_turn([completed, interrupted]) == interrupted
    assert _fold_turn([completed, interrupted, stopped]) == stopped
    assert _fold_turn([stopped, failed]) == failed
    assert _fold_turn([failed, turn("completed", end="4")])["state"] == "completed"
    assert _fold_turn([None]) is None
    assert _fold_turn([completed, None]) is None


@pytest.mark.asyncio
async def test_timed_out_worker_leaves_live_turn_unknown():
    cancelled = asyncio.Event()

    async def list_creatures():
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    worker = SimpleNamespace(list_creatures=list_creatures)
    service = SimpleNamespace(
        connected_nodes=("slow",), _cluster_links=set(), service_for=lambda node: worker
    )
    row = {
        "is_live": True,
        "runtime_id": "one",
        "node_id": "slow",
        "last_active": "saved",
    }
    await asyncio.wait_for(_attach_turns(service, [row]), 2.0)
    assert cancelled.is_set()
    assert row["turn"] is None
    assert row["last_active"] == "saved"

    async def local_roster():
        idle = {"state": "idle", "started_at": None, "ended_at": None}
        return (SimpleNamespace(graph_id="one", name="one", turn=idle),)

    local = SimpleNamespace(list_creatures=local_roster)
    second = {**row, "runtime_id": "two"}
    rows = [second, row]
    await _attach_turns(local, rows)
    assert [entry["runtime_id"] for entry in rows] == ["two", "one"]
    assert second["turn"] is None
    assert row["turn"]["state"] == "idle"
    assert row["turn"]["now"]
    assert row["last_active"] == "saved"


@pytest.mark.asyncio
async def test_a_row_names_who_waits_while_another_creature_works(engine, tmp_path):
    asks = await engine.add_creature(_creature("asks"), session=False)
    works = await engine.add_creature(
        _creature("works"), graph=asks.graph_id, session=False
    )
    for creature in (asks, works):
        await creature.agent.output_router.emit(OutputEvent(type="processing_start"))
    args = [{"name": "command", "value": "\nrm -rf build\necho done"}]
    question = OutputEvent(
        type="confirm",
        id="question",
        interactive=True,
        payload={"prompt": "Allow?", "tool": "bash", "subagent": "", "args": args},
    )
    waits = asyncio.create_task(asks.agent.output_router.emit_and_wait(question))
    await asyncio.sleep(0)
    jobs = works.agent.executor.job_store
    jobs.register(JobStatus("old", JobType.TOOL, "grep", JobState.DONE))
    jobs.register(JobStatus("now", JobType.TOOL, "bash", JobState.RUNNING))

    try:
        service = LocalTerrariumService(engine)
        (row,) = await list_open_sessions(SessionFolders(tmp_path), service, None)
        assert row["waiting"] == ["asks"]
        asked = {"id": "question", "tool": "bash", "subagent": "", "count": 1}
        assert row["asks"] == [{"creature": "asks", **asked, "text": "rm -rf build"}]
        turn = row["turn"]
        assert "ask" not in turn
        assert (turn["state"], turn["creature"], turn["job"]) == (
            "running",
            "works",
            "bash",
        )

        asks.agent.output_router.submit_reply(UIReply("question", "deny", {}))
        assert (await waits).action_id == "deny"
        jobs.update_status("now", JobState.DONE)
        (row,) = await list_open_sessions(SessionFolders(tmp_path), service, None)
        assert (row["waiting"], row["asks"]) == ([], [])
        assert row["turn"]["job"] is None
    finally:
        close_session_index()
