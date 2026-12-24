"""Delegation admission and lifecycle with real KT runtimes and scripted models."""

import asyncio
import json

import pytest

from kohakuterrarium.mcp_server.config import MCPToolsConfig
from kohakuterrarium.mcp_server.runtime import ToolRuntime
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until


@pytest.fixture(autouse=True)
def scripted_compaction(monkeypatch):
    monkeypatch.setattr(
        "kohakuterrarium.core.agent.history.compact.create_llm_from_profile_name",
        lambda *_args, **_kwargs: ScriptedLLM(["compacted"]),
    )


class Provider(ScriptedLLM):
    """A model that waits for ``release`` when it is closed, or refuses to close."""

    def __init__(self, script=("answer",)):
        super().__init__(list(script))
        self.closing, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()
        self.fail = self.closed = False

    async def close(self):
        self.closing.set()
        await self.release.wait()
        if self.fail:
            raise RuntimeError("provider cleanup failed")
        self.closed = True


@pytest.fixture
def runtime_of(tmp_path, worker):
    """Build the runtime of a workspace whose only target is a worker of ``kind``."""

    def build(kind, llm, *, direct=(), **settings):
        config = MCPToolsConfig(
            workspace=tmp_path,
            tools=[{"name": name} for name in direct],
            delegation=worker(kind, **settings),
        )
        return ToolRuntime(config, llm_factory=llm if callable(llm) else lambda _: llm)

    return build


def _session(runtime):
    return runtime.delegation.sessions()[0]


async def test_creature_turns_busy_cancel_restore_and_close(runtime_of):
    models = []

    def provider(_target):
        script = [
            ScriptEntry("first answer", match="remember"),
            ScriptEntry("slow", match="slow", delay_per_chunk=60),
            ScriptEntry("continued answer", match="continue"),
        ]
        models.append(ScriptedLLM(script))
        return models[-1]

    async with runtime_of("creature", provider) as runtime:
        delegation = runtime.delegation
        first = await delegation.submit("worker", "remember blue")
        sid = first["session_id"]
        done = await runtime.wait(first["job_id"], 60)
        assert done["state"] == "done" and "first answer" in done["output"]
        slow = await delegation.submit("worker", "slow", session_id=sid)
        busy = await delegation.submit("worker", "must not run", session_id=sid)
        assert busy["error"] == "Session is busy" and busy["job_id"] == slow["job_id"]
        await wait_until(lambda: models[0].call_count == 2, what="slow turn")
        assert await runtime.cancel(slow["job_id"])
        assert runtime.job(slow["job_id"])["state"] == "cancelled"
        assert _session(runtime)["state"] == "stopped"
        continued = await delegation.submit("worker", "continue", session_id=sid)
        assert (await runtime.wait(continued["job_id"], 60))["state"] == "done"
        assert len(models) == 2
        assert "remember blue" in json.dumps(models[-1].call_log)
        page = delegation.history(sid, limit=2)
        assert len(page["events"]) == 2 and page["next_cursor"] > 0
        events = delegation.history(sid, limit=200)["events"]
        assert "first answer" in "".join(e.get("text", "") for e in events)
        await delegation.close_session(sid)
        assert _session(runtime)["state"] == "closed"
        with pytest.raises(ValueError, match="closed"):
            await delegation.submit("worker", "continue", session_id=sid)


async def test_a_subagent_takes_one_task_and_ends_alone(runtime_of):
    models = []

    def provider(_):
        gate = 60 if not models else 0
        models.append(ScriptedLLM([ScriptEntry("reply", delay_per_chunk=gate)]))
        return models[-1]

    async with runtime_of("subagent", provider) as runtime:
        first = await runtime.delegation.submit("worker", "first")
        await wait_until(lambda: models and models[0].call_count, what="first task")
        second = await runtime.delegation.submit("worker", "second")
        assert await runtime.delegation.send(first["job_id"], "additional instruction")
        assert (await runtime.wait(first["job_id"], 0.01))["state"] == "running"
        assert await runtime.cancel(first["job_id"])
        assert runtime.job(first["job_id"])["state"] == "cancelled"
        done = await runtime.wait(second["job_id"], 60)
        assert (done["state"], done["output"]) == ("done", "reply")
        assert done["metadata"]["kind"] == "subagent"
        assert not await runtime.delegation.send(second["job_id"], "too late")
        with pytest.raises(ValueError, match="one-shot"):
            await runtime.delegation.submit(
                "worker", "again", session_id=second["session_id"]
            )


@pytest.mark.parametrize("cancellations", [0, 1, 2])
async def test_a_subagent_job_ends_when_its_provider_is_released(
    runtime_of, cancellations
):
    model = Provider()
    model.release.clear()
    async with runtime_of("subagent", model) as runtime:
        submitted = await runtime.delegation.submit("worker", "task")
        job = submitted["job_id"]
        await asyncio.wait_for(model.closing.wait(), 5)
        status = runtime.job(job)
        assert status["state"] == "running"
        assert status["metadata"]["session_id"] == submitted["session_id"]
        cancels = [
            asyncio.create_task(runtime.cancel(job)) for _ in range(cancellations)
        ]
        await asyncio.sleep(0.05)
        assert not any(task.done() for task in cancels)
        model.release.set()
        await asyncio.gather(*cancels)
        expected = "cancelled" if cancellations else "done"
        assert (await runtime.wait(job, 60))["state"] == expected and model.closed
        events = runtime.delegation.history(submitted["session_id"])["events"]
        assert [e["state"] for e in events if e["kind"] == "job_end"] == [expected]


async def test_shutdown_before_task_starts_settles_job_and_releases_admission(
    runtime_of,
):
    async with runtime_of("creature", ScriptedLLM(["unused"])) as runtime:
        submitted = await runtime.delegation.submit("worker", "task")
    assert runtime.job(submitted["job_id"])["state"] == "cancelled"
    assert (_session(runtime)["job_id"], _session(runtime)["state"]) == (None, "closed")


@pytest.mark.parametrize(
    "kind, settings, state",
    [
        ("creature", {"tools": [{"name": "no_such_tool"}]}, "error"),
        ("subagent", {"tools": [{"name": "no_such_tool"}]}, "error"),
        (
            "subagent",
            {"plugins": [{"name": "x", "type": "custom", "module": "missing.py"}]},
            "completed",
        ),
    ],
    ids=["creature", "subagent", "subagent with a missing plugin"],
)
async def test_failed_start_is_terminal_and_releases_the_provider(
    runtime_of, kind, settings, state
):
    model = Provider()
    async with runtime_of(kind, model, **settings) as runtime:
        submitted = await runtime.delegation.submit("worker", "task")
        result = await runtime.wait(submitted["job_id"], 60)
        assert result["state"] == "error" and result["error"]
        assert (_session(runtime)["job_id"], _session(runtime)["state"]) == (
            None,
            state,
        )
    assert model.closed and model.call_count == 0


async def test_autonomous_turns_remain_enabled_and_observable(runtime_of):
    model = ScriptedLLM(
        [
            ScriptEntry("initial answer", match="hello"),
            ScriptEntry("autonomous work", delay_per_chunk=60),
        ]
    )
    timer = {"type": "timer", "interval": 0.05, "prompt": "autonomous"}
    async with runtime_of("creature", model, triggers=[timer]) as runtime:
        first = await runtime.delegation.submit("worker", "hello")
        done = await runtime.wait(first["job_id"], 20)
        assert done["state"] == "done" and "initial answer" in done["output"]

        def kinds():
            page = runtime.delegation.history(first["session_id"], limit=200)
            return {event["kind"] for event in page["events"]}

        await wait_until(
            lambda: _session(runtime)["state"] == "busy" and "trigger_fired" in kinds(),
            what="timer-triggered turn",
        )
        busy = await runtime.delegation.submit(
            "worker", "must not execute", session_id=first["session_id"]
        )
        assert busy["error"] == "Session is busy" and busy["job_id"] is None
        await runtime.delegation.close_session(first["session_id"])
        calls = model.call_count
        await asyncio.sleep(0.15)
        assert model.call_count == calls


@pytest.mark.parametrize(
    "own",
    [
        {"triggers": [{"type": "timer", "interval": 900, "immediate": True}]},
        {"startup_trigger": {"prompt": "look around"}},
    ],
    ids=["a timer that fires at once", "a startup trigger"],
)
async def test_the_first_prompt_waits_for_what_the_creature_begins_with(
    runtime_of, own
):
    model = ScriptedLLM(
        [
            ScriptEntry("the answer", match="hello"),
            ScriptEntry("own work", delay_per_chunk=0.1),
        ]
    )
    async with runtime_of("creature", model, **own) as runtime:
        submitted = await runtime.delegation.submit("worker", "hello")
        done = await runtime.wait(submitted["job_id"], 20)
        assert done["state"] == "done" and "the answer" in done["output"], done


async def test_stop_cancels_previous_turn_background_tools(tmp_path, runtime_of):
    tool = tmp_path / "background.py"
    tool.write_text(
        "import asyncio\n"
        "from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode\n"
        "class Background(BaseTool):\n"
        "    tool_name = 'background'\n"
        "    description = 'Hold a workspace resource until cancelled'\n"
        "    execution_mode = ExecutionMode.BACKGROUND\n"
        "    needs_context = True\n"
        "    async def _execute(self, args, context=None, **kwargs):\n"
        "        (context.working_dir / 'started').touch()\n"
        "        try:\n"
        "            await asyncio.Event().wait()\n"
        "        finally:\n"
        "            (context.working_dir / 'released').touch()\n"
    )
    entry = {"name": "background", "type": "custom", "class": "Background"}
    model = ScriptedLLM(
        [
            ScriptEntry("first answer [/background][background/]", match="first"),
            ScriptEntry("slow", match="slow", delay_per_chunk=60),
        ]
    )
    started, released = tmp_path / "started", tmp_path / "released"
    async with runtime_of(
        "creature",
        model,
        tool_format="kohaku",
        tools=[{**entry, "module": str(tool)}],
    ) as runtime:
        submitted = await runtime.delegation.submit("worker", "first")
        assert (await runtime.wait(submitted["job_id"], 60))["state"] == "done"
        await wait_until(started.exists, what="background tool start")
        calls = model.call_count
        second = await runtime.delegation.submit(
            "worker", "slow", session_id=submitted["session_id"]
        )
        await wait_until(lambda: model.call_count > calls, what="second turn")
        assert not released.exists()
        assert await runtime.cancel(second["job_id"])
        assert released.exists() and _session(runtime)["state"] == "stopped"


async def test_cleanup_failure_is_reported_without_leaving_running_job(runtime_of):
    model = Provider()
    model.fail = True
    async with runtime_of("subagent", model) as runtime:
        submitted = await runtime.delegation.submit("worker", "task")
        result = await runtime.wait(submitted["job_id"], 60)
        assert result["state"] == "error" and "cleanup failed" in result["error"]
        assert _session(runtime)["job_id"] is None
        try:
            with pytest.raises(RuntimeError, match="cleanup failed"):
                await runtime.delegation.close_session(submitted["session_id"])
            assert _session(runtime)["state"] != "closed" and runtime.is_busy
        finally:
            model.fail = False
        await runtime.delegation.close_session(submitted["session_id"])
        assert model.closed and _session(runtime)["state"] == "closed"


async def test_close_racing_new_turn_cannot_restart_a_closed_session(runtime_of):
    async with runtime_of("creature", ScriptedLLM(["reply"])) as runtime:
        first = await runtime.delegation.submit("worker", "first")
        await runtime.wait(first["job_id"], 60)
        sid = first["session_id"]
        close = asyncio.create_task(runtime.delegation.close_session(sid))
        await asyncio.sleep(0)
        response = await runtime.delegation.submit(
            "worker", "must not run", session_id=sid
        )
        assert response["error"] == "Session is busy"
        await close
        assert _session(runtime)["state"] == "closed"


async def test_parallel_close_keeps_session_busy_after_one_cleanup_fails(runtime_of):
    model = Provider()
    model.fail = True
    async with runtime_of("subagent", model) as runtime:
        submitted = await runtime.delegation.submit("worker", "task")
        assert (await runtime.wait(submitted["job_id"]))["state"] == "error"
        sid = submitted["session_id"]
        first_release = model.release = asyncio.Event()
        model.closing.clear()
        first = asyncio.create_task(runtime.delegation.close_session(sid))
        second = None
        try:
            await asyncio.wait_for(model.closing.wait(), 5)
            second = asyncio.create_task(runtime.delegation.close_session(sid))
            await asyncio.sleep(0)
            model.release = asyncio.Event()
            model.closing.clear()
            first_release.set()
            with pytest.raises(RuntimeError, match="cleanup failed"):
                await first
            await asyncio.wait_for(model.closing.wait(), 5)
            assert _session(runtime)["state"] == "busy"
        finally:
            model.fail = False
            first_release.set()
            model.release.set()
            await asyncio.gather(
                *(task for task in (first, second) if task), return_exceptions=True
            )
        assert _session(runtime)["state"] == "closed"


async def test_shutdown_error_does_not_skip_other_sessions_or_direct_jobs(runtime_of):
    models = []

    def provider(_):
        models.append(Provider())
        models[0].fail = True
        return models[-1]

    runtime = runtime_of("creature", provider, direct=["python"])
    try:
        with pytest.raises(RuntimeError, match="cleanup failed"):
            async with runtime:
                for prompt in ("first task", "second task"):
                    submitted = await runtime.delegation.submit("worker", prompt)
                    await runtime.wait(submitted["job_id"], 60)
                direct = await runtime.call(
                    "python",
                    {"code": "import time; time.sleep(60)", "run_in_background": True},
                )
        assert "first task" not in str(models[1].call_log)
        assert models[0].closing.is_set() and models[1].closed
        assert runtime.job(direct.job_id)["state"] == "cancelled"
    finally:
        models[0].fail = False
        await runtime.close()


@pytest.mark.parametrize("kind", ["creature", "subagent"])
@pytest.mark.parametrize("operation", ["cancel", "close", "shutdown"])
async def test_startup_cancellation_reaches_hook_and_joins_cleanup(
    runtime_of, held, kind, operation
):
    model = Provider(["must not run"])
    async with runtime_of(kind, model, plugins=[held.entry]) as runtime:
        submitted = await runtime.delegation.submit("worker", "task")
        job = submitted["job_id"]
        controls = []
        try:
            await wait_until(held.entered.exists, what="startup")
            action = {
                "cancel": lambda: runtime.cancel(job),
                "close": lambda: runtime.delegation.close_session(
                    submitted["session_id"]
                ),
                "shutdown": runtime.close,
            }[operation]
            controls.append(asyncio.create_task(action()))
            await wait_until(held.cleaning.exists, timeout=20, what="startup cleanup")
            assert held.cancelled.exists(), "startup never received cancellation"
            if operation == "cancel":
                controls.append(asyncio.create_task(runtime.cancel(job)))
                await asyncio.sleep(0.05)
            assert not any(task.done() for task in controls)
            held.release_cleanup.touch()
            await asyncio.wait_for(asyncio.gather(*controls), 5)
            assert held.unloaded.exists() and model.closed
            assert model.call_count == 0
            assert runtime.job(job)["state"] == "cancelled"
        finally:
            held.release_startup.touch()
            held.release_cleanup.touch()
            await asyncio.gather(*controls, return_exceptions=True)
