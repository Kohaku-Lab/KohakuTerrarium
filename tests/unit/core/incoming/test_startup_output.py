"""Where output of the startup trigger is filed: never under a turn of the user's."""

import asyncio

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.event_stream import (
    StreamOutput,
    model_recovery_snapshot,
)
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.models.fed_llm import FedLLM
from tests.helpers.waiting import wait_until

_CALL_JOB = "[/job][job/]"


class _Job(BaseTool):
    """A background tool that finishes when the test opens its gate."""

    tool_name = "job"
    description = "Work in the background."
    execution_mode = ExecutionMode.BACKGROUND

    def __init__(self):
        super().__init__()
        self.gate = asyncio.Event()

    def get_parameters_schema(self):
        return {"type": "object", "properties": {}}

    async def _execute(self, args, **kwargs):
        await self.gate.wait()
        return ToolResult(output="job result")


class _Probe:
    """One agent with a session store, a live viewer and an optional startup trigger."""

    def __init__(self, agent, llm, job, startup):
        self.agent, self.llm, self.job, self.startup = agent, llm, job, startup
        self.frames: asyncio.Queue = asyncio.Queue()
        agent.output_router.add_secondary(
            StreamOutput("probe", self.frames, agent=agent)
        )

    async def boot(self):
        if self.startup:
            await asyncio.wait_for(self.agent._fire_startup_trigger(), 10)

    async def restart(self):
        await self.agent.stop()
        await self.agent.start()

    async def say(self, text):
        await asyncio.wait_for(self.agent.inject_input(text), 10)

    async def events(self):
        store = self.agent.session_store
        await asyncio.wrap_future(store.submit(lambda: None))
        return store.get_events("probe")

    def drain_frames(self):
        return [self.frames.get_nowait() for _ in range(self.frames.qsize())]

    async def texts(self):
        return [
            (e.get("turn_index"), e.get("branch_id"), e["content"])
            for e in await self.events()
            if e["type"] == "text_chunk"
        ]

    async def quiet(self):
        """Wait until every queued event has had its turn."""
        agent = self.agent
        await wait_until(
            lambda: agent._event_inbox.empty()
            and not agent._processing_lock.locked()
            and not agent.executor.get_running_jobs()
        )


@pytest.fixture
async def make_probe(tmp_path):
    probes = []

    async def make(llm=None, *, startup=True):
        name = f"session-{len(probes)}"
        llm = llm or FedLLM()
        config = AgentConfig(
            name="probe",
            agent_path=tmp_path,
            system_prompt="probe",
            include_hints_in_prompt=False,
            tool_format="bracket",
            startup_trigger={"prompt": "BOOT"},
            input=InputConfig(type="none"),
            output=OutputConfig(type="none"),
        )
        agent = await Agent.build(config, llm=llm, pwd=tmp_path, io="headless")
        job = _Job()
        agent.add_tool(job)
        agent.attach_session_store(SessionStore(tmp_path / f"{name}.kohakutr"))
        probe = _Probe(agent, llm, job, startup)
        probes.append(probe)
        await agent.start()
        await probe.boot()
        return probe

    yield make
    for probe in probes:
        await probe.agent.stop()
        probe.agent.session_store.close()


def _place(record):
    return (
        record.get("turn_index"),
        record.get("branch_id"),
        record.get("parent_branch_path"),
    )


def _output(records):
    """Everything but the hook timings, which name no job and are never shown."""
    return [
        r
        for r in records
        if "plugin_hook_timing" not in (r["type"], r.get("activity_type"))
    ]


def _last_cycle(records):
    """Type and place of every record from the latest ``processing_start`` on."""
    starts = [i for i, r in enumerate(records) if r["type"] == "processing_start"]
    return [(r["type"], _place(r)) for r in records[starts[-1] :]]


@pytest.mark.parametrize("boot_first", [True, False])
async def test_woken_startup_turn_is_filed_like_the_first_one(make_probe, boot_first):
    probe, plain = await make_probe(), await make_probe(startup=False)
    first_start = _last_cycle(await probe.events())
    first_frames = _last_cycle(probe.drain_frames())
    for each in (probe, plain):
        await each.say("ORIGINAL")
        await each.restart()
        if not boot_first:
            await each.say("NEW")
        seen = len(await each.events())
        each.drain_frames()
        await each.boot()
        if each is probe:
            woken, frames = (await each.events())[seen:], each.drain_frames()
        if boot_first:
            await each.say("NEW")
        await each.say("LAST")

    assert _last_cycle(woken) == first_start
    assert _last_cycle(frames) == first_frames
    assert {e.get("turn_index") for e in woken} == {None, 0}
    assert {e.get("branch_id") for e in woken} == {None}
    assert all(e["parent_branch_path"] == [] for e in woken)
    places = [
        [(e["type"], _place(e)) for e in await each.events() if e.get("turn_index")]
        for each in (probe, plain)
    ]
    assert places[0] == places[1]
    assert (3, 1, "<LAST>") in await probe.texts()
    origins = [
        (m.content, m.metadata["turn_index"], m.metadata["branch_id"])
        for m in probe.agent.controller.conversation.get_messages()
        if m.role == "user"
    ]
    assert sorted(origins) == [
        ("BOOT", 0, 0),
        ("BOOT", 0, 0),
        ("LAST", 3, 1),
        ("NEW", 2, 1),
        ("ORIGINAL", 1, 1),
    ]


async def test_usage_of_the_startup_turn_leaves_the_user_turn_alone(make_probe):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    await probe.boot()
    usage = [
        (e["turn_index"], e["prompt_tokens"])
        for e in await probe.events()
        if e["type"] == "turn_token_usage"
    ]
    assert usage == [(0, 1), (1, 2), (0, 3)]
    rows = probe.agent.session_store.list_turn_rollups("probe")
    assert [(r["turn_index"], r["tokens_in"]) for r in rows] == [(1, 2)]


@pytest.mark.parametrize("instant", [True, False])
async def test_result_of_a_startup_job_is_startup_output(make_probe, instant):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    seen = len(await probe.events())
    probe.drain_frames()
    probe.llm.replies["BOOT"] = _CALL_JOB
    if instant:
        probe.job.gate.set()
    await probe.boot()
    if not instant:
        assert probe.agent.executor.get_running_jobs()
        probe.job.gate.set()
    await wait_until(lambda: "job result" in str(probe.llm.call_log[-1]))
    await probe.quiet()
    woken = _output((await probe.events())[seen:])
    assert {"tool_call", "tool_result", "background_result"} <= {
        e["type"] for e in woken
    }
    assert {e.get("turn_index") for e in woken} == {None, 0}
    assert not any(f.get("turn_index") for f in _output(probe.drain_frames()))

    await probe.say("NEW")
    assert (await probe.texts())[-1] == (2, 1, "<NEW>")


async def test_model_recovery_snapshot_hides_the_startup_turn(make_probe):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    feed = probe.llm.feed("BOOT")
    boot = asyncio.create_task(probe.boot())
    await wait_until(lambda: "BOOT" in probe.llm.requests[-1])
    probe.agent.output_router.model_recovery_status = {"model": "m"}
    snapshot = model_recovery_snapshot(probe.agent)
    assert snapshot["turn_index"] is None
    assert snapshot["branch_id"] is None
    feed.put_nowait(None)
    await boot


async def test_background_subagent_dispatched_by_startup_stays_startup_output(
    make_probe,
):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    config = SubAgentConfig(
        name="explore",
        description="Survey a codebase.",
        tools=[],
        system_prompt="You are an explorer.",
        max_turns=1,
    )
    probe.agent.subagent_manager.register(config)
    probe.agent.registry.register_subagent("explore", config)
    probe.agent.subagent_manager.llm = ScriptedLLM(["explored:done"])
    seen = len(await probe.events())
    probe.drain_frames()
    probe.llm.replies["BOOT"] = "[/explore]survey it[explore/]"
    await probe.boot()
    await wait_until(lambda: "explored:done" in str(probe.llm.call_log[-1]))
    await probe.quiet()
    woken = _output((await probe.events())[seen:])
    assert {"subagent_call", "subagent_result", "text_chunk"} <= {
        e["type"] for e in woken
    }
    assert {e.get("turn_index") for e in woken} == {None, 0}
    said = [e for e in woken if e["type"] != "slip"]
    assert {e.get("branch_id") for e in said} == {None}
    turn, branch, follow_up = (await probe.texts())[-1]
    assert (turn, branch) == (None, None) and follow_up.startswith("<[Sub-agent")


async def test_startup_job_outliving_the_next_user_turn_reports_to_it(make_probe):
    woken, cold = await make_probe(), await make_probe(startup=False)
    await woken.say("ORIGINAL")
    places = []
    for probe in (woken, cold):
        probe.startup = True
        await probe.restart()
        probe.llm.replies["BOOT"] = _CALL_JOB
        await probe.boot()
        await probe.say("NEW")
        probe.job.gate.set()
        await wait_until(lambda: "job result" in str(probe.llm.call_log[-1]))
        await probe.quiet()
        result = next(e for e in await probe.events() if e["type"] == "tool_result")
        places.append((result["turn_index"], (await probe.texts())[-1][0]))
    assert places == [(2, 2), (1, 1)]


async def test_job_of_a_user_turn_keeps_its_turn_during_the_startup_turn(make_probe):
    probe = await make_probe()
    probe.llm.replies["ORIGINAL"] = _CALL_JOB
    await probe.say("ORIGINAL")
    feed = probe.llm.feed("BOOT")
    boot = asyncio.create_task(probe.boot())
    await wait_until(lambda: "BOOT" in probe.llm.requests[-1])
    probe.drain_frames()
    probe.job.gate.set()
    await wait_until(lambda: not probe.agent.executor.get_running_jobs())
    feed.put_nowait("startup text")
    feed.put_nowait(None)
    await boot
    await probe.quiet()
    result = next(e for e in await probe.events() if e["type"] == "tool_result")
    assert _place(result)[:2] == (1, 1)
    done = [f for f in probe.drain_frames() if f.get("activity_type") == "tool_done"]
    assert {(f["turn_index"], f["branch_id"]) for f in done} == {(1, 1)}
    assert (None, None, "startup text") in await probe.texts()


async def test_events_that_rewrite_history_stay_at_the_agents_position(make_probe):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    feed = probe.llm.feed("BOOT")
    boot = asyncio.create_task(probe.boot())
    await wait_until(lambda: "BOOT" in probe.llm.requests[-1])
    probe.drain_frames()
    router = probe.agent.output_router
    for kind in ("compact_start", "compact_skipped", "context_cleared", "cache_stats"):
        router.notify_activity(kind, "", metadata={"round": 1})
    feed.put_nowait(None)
    await boot
    places = {e["type"]: _place(e)[:2] for e in await probe.events()}
    frames = {
        f["activity_type"]: _place(f)[:2]
        for f in probe.drain_frames()
        if "activity_type" in f
    }
    for found in (places, frames):
        assert found["compact_start"] == (1, 1)
        assert found["compact_skipped"] == (1, 1)
        assert found["context_cleared"] == (1, 1)
        assert found["cache_stats"] == (None, None)


async def test_user_message_joining_a_startup_job_turn_takes_it_over(make_probe):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    probe.llm.replies["BOOT"] = _CALL_JOB
    await probe.boot()
    answer = probe.llm.feed("job result")
    probe.job.gate.set()
    await wait_until(lambda: "job result" in probe.llm.requests[-1])
    assert output_turn(probe.agent) == (0, 0, [])
    assert await probe.agent.inject_input("JOIN") is False
    answer.put_nowait("about the job")
    answer.put_nowait(None)
    await wait_until(lambda: "JOIN" in probe.llm.requests[-1])
    await probe.quiet()
    assert (await probe.texts())[-2:] == [
        (None, None, "about the job"),
        (1, 1, "<JOIN>"),
    ]


@pytest.mark.parametrize("operation", ["tail", "turn", "edit"])
async def test_rerun_after_a_wake_targets_the_user_turn(make_probe, operation):
    probe = await make_probe()
    await probe.say("ORIGINAL")
    await probe.restart()
    await probe.boot()
    expected = "ORIGINAL"
    if operation == "tail":
        await probe.agent.regenerate_last_response()
    elif operation == "turn":
        await probe.agent.regenerate_last_response(turn_index=1)
    else:
        expected = "EDITED"
        assert await probe.agent.edit_and_rerun(-1, "EDITED", turn_index=1)
    await probe.quiet()
    asked = [m["content"] for m in probe.llm.call_log[-1] if m["role"] == "user"]
    assert asked == ["BOOT", expected]
    assert (await probe.texts())[-1] == (1, 2, f"<{expected}>")
    await probe.say("NEXT")
    assert (await probe.texts())[-1] == (2, 1, "<NEXT>")
