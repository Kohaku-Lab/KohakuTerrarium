"""Unit tests for :mod:`kohakuterrarium.core.jobs.executor`."""

import asyncio
import base64
import types
from pathlib import Path
from typing import Any

import pytest

from kohakuterrarium.core.tools.execution_context import ExecutionBinding
from kohakuterrarium.core.jobs import call_order
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.job import JobState, JobStore
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.session import Session
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.llm.message import FilePart, ImagePart
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.utils.timing.work_clock import waiting_for_person
from tests.helpers.waiting import wait_until

# ── tool fixtures ────────────────────────────────────────────────


class _EchoTool(BaseTool):
    """Returns ``args["msg"]`` as output. Direct-mode."""

    def __init__(self, *, mode=ExecutionMode.DIRECT, max_output=0):
        super().__init__(ToolConfig(max_output=max_output))
        self._mode = mode

    @property
    def tool_name(self):
        return "echo"

    @property
    def description(self):
        return "echo"

    @property
    def execution_mode(self):
        return self._mode

    async def _execute(self, args, **kwargs):
        return ToolResult(output=str(args.get("msg", "")))


class _FailTool(BaseTool):
    @property
    def tool_name(self):
        return "fail"

    @property
    def description(self):
        return "fail"

    async def _execute(self, args, **kwargs):
        raise RuntimeError("boom")


class _ManualReadTool(BaseTool):
    require_manual_read = True

    @property
    def tool_name(self):
        return "manual"

    @property
    def description(self):
        return "manual"

    async def _execute(self, args, **kwargs):
        return ToolResult(output="never reached")


class _UnsafeTool(BaseTool):
    is_concurrency_safe = False

    def __init__(self, hold_seconds=0.05, *, timeout=60.0, name="unsafe", gate=None):
        super().__init__(ToolConfig(timeout=timeout))
        self.hold = hold_seconds
        self.name = name
        self.gate = gate
        self.starts: list[float] = []
        self.calls: list[dict] = []
        self.active = 0
        self.max_active = 0

    @property
    def tool_name(self):
        return self.name

    @property
    def description(self):
        return "unsafe"

    async def _execute(self, args, **kwargs):
        self.starts.append(asyncio.get_event_loop().time())
        self.calls.append(dict(args))
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            if self.gate is not None:
                await self.gate.wait()
            else:
                await asyncio.sleep(self.hold)
        finally:
            self.active -= 1
        return ToolResult(output="ok")


class _SlowTool(BaseTool):
    @property
    def tool_name(self):
        return "slow"

    @property
    def description(self):
        return "slow"

    async def _execute(self, args, **kwargs):
        await asyncio.sleep(args.get("seconds", 0.1))
        return ToolResult(output="done")


class _CancellationTool(_SlowTool):
    def __init__(self, *, suppress=False):
        super().__init__()
        self.suppress = suppress
        self.started = asyncio.Event()
        self.cancelling = asyncio.Event()
        self.release = asyncio.Event()

    async def _execute(self, args, **kwargs):
        self.started.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelling.set()
            await self.release.wait()
            if not self.suppress:
                raise
        return ToolResult(output="settled")


class _BashFileTool(BaseTool):
    """Return Bash-shaped output metadata without spawning a subprocess."""

    def __init__(self, path: Path, output: str, *, max_output: int, **result_kwargs):
        super().__init__(ToolConfig(max_output=max_output))
        self.path = path
        self.output = output
        self.result_kwargs = result_kwargs

    @property
    def tool_name(self):
        return "bash"

    @property
    def description(self):
        return "bash-shaped test tool"

    async def _execute(self, args, **kwargs):
        return ToolResult(
            output=self.output,
            metadata={"raw_output_path": str(self.path)},
            **self.result_kwargs,
        )


class _GeneratedImageTool(BaseTool):
    @property
    def tool_name(self):
        return "generated_image"

    @property
    def description(self):
        return "generated image"

    async def _execute(self, args, **kwargs):
        encoded = base64.b64encode(b"IMAGE").decode()
        return ToolResult(
            output=[ImagePart(url=f"data:image/png;base64,{encoded}")],
            metadata={
                "_image_artifact_subdir": "generated_images",
                "session_metadata": {
                    "artifacts": [
                        {
                            "kind": "file",
                            "relative_path": "existing.txt",
                            "url": "/api/sessions/session-1/artifacts/existing.txt",
                        }
                    ]
                },
            },
        )


class _ReferenceImageTool(BaseTool):
    """A tool whose images are looked at, not produced."""

    media_policy = MediaPolicy(persist=False, pinned=False)

    @property
    def tool_name(self):
        return "reference_image"

    @property
    def description(self):
        return "reference image"

    async def _execute(self, args, **kwargs):
        encoded = base64.b64encode(b"IMAGE").decode()
        metadata = {}
        if args.get("generated"):
            metadata["media_policy"] = {"persist": True}
        return ToolResult(
            output=[ImagePart(url=f"data:image/png;base64,{encoded}")],
            metadata=metadata,
        )


class _ArtifactStore:
    session_id = "session-1"

    def __init__(self, root):
        self.root = root

    def write_artifact(self, filename, data):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


# ── basic submit / wait_for ──────────────────────────────────────


class TestSubmitWaitFor:

    async def test_generated_image_subdir_and_reference_metadata(self, tmp_path):
        ex = Executor()
        ex._agent = types.SimpleNamespace(session_store=_ArtifactStore(tmp_path))
        ex.register_tool(_GeneratedImageTool())

        result = await ex.wait_for(await ex.submit("generated_image", {}))

        assert result is not None
        assert "_image_artifact_subdir" not in result.metadata
        artifacts = result.metadata["session_metadata"]["artifacts"]
        assert artifacts[0]["relative_path"] == "existing.txt"
        artifact = artifacts[1]
        assert artifact["relative_path"].startswith("generated_images/")
        assert artifact["url"].startswith(
            "/api/sessions/session-1/artifacts/generated_images/"
        )
        artifact_file = tmp_path / artifact["relative_path"]
        assert artifact_file.parent.parent == tmp_path / "generated_images"
        assert artifact_file.suffix == ".png"
        assert artifact_file.read_bytes() == b"IMAGE"

    async def test_tool_media_policy_skips_persistence_and_reaches_metadata(
        self, tmp_path
    ):
        ex = Executor()
        ex._agent = types.SimpleNamespace(session_store=_ArtifactStore(tmp_path))
        ex.register_tool(_ReferenceImageTool())

        result = await ex.wait_for(await ex.submit("reference_image", {}))

        assert result is not None
        assert result.output[0].url.startswith("data:image/png;base64,")
        assert not list(tmp_path.rglob("*.png"))
        assert "artifacts" not in result.metadata.get("session_metadata", {})
        assert result.metadata["session_metadata"]["media"] == {
            "persist": False,
            "pinned": False,
            "inline_fallback": False,
        }
        # The raw override key never leaks into the stored result.
        assert "media_policy" not in result.metadata

    async def test_result_metadata_overrides_the_tool_media_policy(self, tmp_path):
        ex = Executor()
        ex._agent = types.SimpleNamespace(session_store=_ArtifactStore(tmp_path))
        ex.register_tool(_ReferenceImageTool())

        result = await ex.wait_for(
            await ex.submit("reference_image", {"generated": True})
        )

        assert result.output[0].url.startswith("/api/sessions/session-1/artifacts/")
        assert list(tmp_path.rglob("*.png"))
        assert result.metadata["session_metadata"]["media"] == {
            "persist": True,
            "pinned": False,
            "inline_fallback": False,
        }

    async def test_unknown_tool_raises(self):
        ex = Executor()
        with pytest.raises(ValueError, match="nope"):
            await ex.submit("nope", {})


# ── error paths ──────────────────────────────────────────────────


class TestErrorPaths:

    async def test_require_manual_read_blocks(self):
        ex = Executor()
        ex.register_tool(_ManualReadTool())
        jid = await ex.submit("manual", {})
        result = await ex.wait_for(jid)
        assert result.error is not None
        assert "info" in result.error.lower()
        assert result.exit_code == 1
        status = ex.get_status(jid)
        assert status.state == JobState.ERROR
        assert ex.get_result(jid) is result


def _agent(tool_doc_mode="standard", has_info=True, disabled=()):
    """Minimal agent stub exposing the fields the manual-read gate reads."""
    registry = Registry()
    if has_info:
        registry.register_tool(_PlainTool("info"))
    for name in disabled:
        registry.set_tool_enabled(name, False)
    return types.SimpleNamespace(
        config=types.SimpleNamespace(tool_doc_mode=tool_doc_mode),
        registry=registry,
    )


class _PlainTool(BaseTool):
    """An ordinary tool that declares no documentation requirement."""

    def __init__(self, name="plain"):
        super().__init__()
        self._name = name
        self.calls = 0

    @property
    def tool_name(self):
        return self._name

    @property
    def description(self):
        return "Plain"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.calls += 1
        return ToolResult(output="ran")


class TestManualReadGate:

    async def test_full_doc_mode_bypasses_gate(self):
        # Full docs already live in the prompt — the info-read gate is moot.
        ex = Executor()
        ex._agent = _agent(tool_doc_mode="full")
        ex.register_tool(_ManualReadTool())
        result = await ex.wait_for(await ex.submit("manual", {}))
        assert result.error is None
        assert result.output == "never reached"

    async def test_brief_mode_gates_a_tool_that_does_not_declare_it(self):
        # brief strips the parameter prose, so the model cannot call the tool
        # correctly without reading its docs first — the mode implies the gate.
        ex = Executor()
        ex._agent = _agent(tool_doc_mode="brief")
        ex.register_tool(_PlainTool())
        result = await ex.wait_for(await ex.submit("plain", {}))
        assert result.error is not None
        assert "info(name=plain)" in result.error

    async def test_standard_mode_does_not_gate_an_ordinary_tool(self):
        ex = Executor()
        ex._agent = _agent(tool_doc_mode="standard")
        ex.register_tool(_PlainTool())
        result = await ex.wait_for(await ex.submit("plain", {}))
        assert result.error is None

    async def test_missing_info_tool_bypasses_gate(self):
        # Without an ``info`` tool the block is unsatisfiable, so the tool
        # would be permanently undispatchable — the gate must relax.
        ex = Executor()
        ex._agent = _agent(tool_doc_mode="standard", has_info=False)
        ex.register_tool(_ManualReadTool())
        result = await ex.wait_for(await ex.submit("manual", {}))
        assert result.error is None
        assert result.output == "never reached"

    async def test_turned_off_info_tool_bypasses_gate(self):
        ex = Executor()
        ex._agent = _agent(tool_doc_mode="standard", disabled=("info",))
        ex.register_tool(_ManualReadTool())
        result = await ex.wait_for(await ex.submit("manual", {}))
        assert result.error is None
        assert result.output == "never reached"


class TestTurnedOffTool:
    async def test_turned_off_tool_is_refused_without_running(self):
        ex = Executor()
        ex._agent = _agent(disabled=("plain",))
        tool = _PlainTool()
        ex.register_tool(tool)
        jid = await ex.submit("plain", {})
        result = await ex.wait_for(jid)
        expected = (
            "The user turned 'plain' off. Use another tool, or ask the user to "
            "turn it on with /module enable plain."
        )
        assert result.error == expected
        assert result.output == expected
        assert result.exit_code == 1
        assert tool.calls == 0
        assert ex.get_status(jid).state == JobState.ERROR

    async def test_tool_turned_back_on_runs(self):
        ex = Executor()
        ex._agent = _agent(disabled=("plain",))
        ex._agent.registry.set_tool_enabled("plain", True)
        tool = _PlainTool()
        ex.register_tool(tool)
        result = await ex.wait_for(await ex.submit("plain", {}))
        assert result.error is None
        assert tool.calls == 1

    async def test_executor_without_agent_never_refuses(self):
        ex = Executor()
        tool = _PlainTool()
        ex.register_tool(tool)
        result = await ex.wait_for(await ex.submit("plain", {}))
        assert result.output == "ran"


# ── cancel ───────────────────────────────────────────────────────


class TestCancel:
    @pytest.mark.parametrize("started", [False, True])
    @pytest.mark.parametrize("direct", [False, True])
    async def test_request_keeps_job_running_until_execution_settles(
        self, started, direct
    ):
        seen = []
        ex = Executor(on_complete=seen.append)
        tool = _CancellationTool()
        ex.register_tool(tool)
        jid = await ex.submit("slow", {}, is_direct=direct)
        task = ex.get_task(jid)
        try:
            if started:
                await asyncio.wait_for(tool.started.wait(), 3)
            assert await ex.cancel(jid)
            status = ex.get_status(jid)
            assert status.state == JobState.RUNNING
            assert status.end_time is None
            assert ex.get_running_jobs() == [status]
            assert ex.get_pending_count() == 1
            assert not task.done()
            assert ex.get_result(jid) is None
            assert seen == []
            if started:
                await asyncio.wait_for(tool.cancelling.wait(), 3)
                assert status.state == JobState.RUNNING
                assert ex.get_result(jid) is None
            tool.release.set()
            result = await ex.wait_for(jid, timeout=3)
            assert status.state == JobState.CANCELLED
            assert result.cancelled is True
            assert result.success is False
            assert len(seen) == (0 if direct else 1)
            if seen:
                assert seen[0].context["cancelled"] is True
                assert seen[0].context["final_state"] == "cancelled"
            assert await ex.cancel(jid) is False
        finally:
            tool.release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_repeated_cancel_does_not_interrupt_cleanup(self):
        ex = Executor()
        tool = _CancellationTool(suppress=True)
        ex.register_tool(tool)
        jid = await ex.submit("slow", {})
        task = ex.get_task(jid)
        try:
            await asyncio.wait_for(tool.started.wait(), 3)
            assert await ex.cancel(jid)
            await asyncio.wait_for(tool.cancelling.wait(), 3)
            assert await ex.cancel(jid)
            await asyncio.sleep(0)
            assert not task.done()
            assert ex.get_status(jid).state == JobState.RUNNING
            tool.release.set()
            result = await ex.wait_for(jid, timeout=3)
            assert result.output == "settled" and not result.cancelled
        finally:
            tool.release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_repeated_cancel_after_uncancel_is_a_new_request(self):
        ex = Executor()
        tool = _CancellationTool(suppress=True)
        ex.register_tool(tool)
        jid = await ex.submit("slow", {})
        task = ex.get_task(jid)
        try:
            await asyncio.wait_for(tool.started.wait(), 3)
            assert await ex.cancel(jid)
            await asyncio.wait_for(tool.cancelling.wait(), 3)
            task.uncancel()
            assert await ex.cancel(jid)
            result = await ex.wait_for(jid, timeout=3)
            assert result.cancelled
        finally:
            tool.release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_suppressed_cancellation_keeps_the_actual_outcome(self):
        ended = []
        ex = Executor(on_complete=ended.append)
        tool = _CancellationTool(suppress=True)
        ex.register_tool(tool)
        jid = await ex.submit("slow", {})
        task = ex.get_task(jid)
        try:
            await asyncio.wait_for(tool.started.wait(), 3)
            assert await ex.cancel(jid)
            await asyncio.wait_for(tool.cancelling.wait(), 3)
            assert ex.get_status(jid).state == JobState.RUNNING
            tool.release.set()
            result = await ex.wait_for(jid, timeout=3)
            assert result.output == "settled"
            assert result.cancelled is False
            assert result.success is True
            assert ex.get_status(jid).state == JobState.DONE
            (event,) = ended
            assert event.context.get("cancelled", False) is False
        finally:
            tool.release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_cancel_supports_tasks_without_cancelling_method(self):
        class LegacyTask:
            def __init__(self):
                self.cancel_calls = 0

            def done(self):
                return False

            def cancel(self):
                self.cancel_calls += 1

        task = LegacyTask()
        ex = Executor()
        ex._tasks["legacy"] = task
        assert await ex.cancel("legacy")
        assert task.cancel_calls == 1
        assert await ex.cancel("legacy")
        assert task.cancel_calls == 1


# ── the order of one answer ───────────────────────────────


class TestExecutorException:
    async def test_unexpected_exception_path(self, monkeypatch):
        """Force an exception OUTSIDE the BaseTool wrapper (raw exception
        in ``_run_tool``) — covers the ``except Exception`` arm. We do
        this by mocking ``normalize_tool_result`` to raise."""
        ex = Executor()
        ex.register_tool(_EchoTool())
        from kohakuterrarium.core.jobs import executor as ex_mod

        def explode(*a, **k):
            raise RuntimeError("normalize boom")

        monkeypatch.setattr(ex_mod, "normalize_tool_result", explode)
        jid = await ex.submit("echo", {"msg": "hi"})
        result = await ex.wait_for(jid)
        assert result is not None
        assert "normalize boom" in (result.error or "")
        status = ex.get_status(jid)
        assert status.state == JobState.ERROR


async def _settled():
    """Let every task that can go on do so."""
    for _ in range(50):
        await asyncio.sleep(0)


class TestCallOrder:
    """Calls named a, b, c that go on until their gate opens."""

    @pytest.fixture
    def calls(self):
        ex = Executor()
        tools = {name: _UnsafeTool(name=name, gate=asyncio.Event()) for name in "abcd"}
        for tool in tools.values():
            ex.register_tool(tool)
        return ex, tools

    async def test_direct_calls_run_in_the_order_of_the_answer(self, calls):
        ex, tools = calls
        jobs = [await ex.submit(name, {}, is_direct=True) for name in "abc"]
        for at, name in enumerate("abc"):
            await _settled()
            assert [bool(tool.starts) for tool in tools.values()] == [
                other <= at for other in range(4)
            ]
            tools[name].gate.set()
        await asyncio.gather(*(ex.wait_for(job, timeout=5.0) for job in jobs))

    async def test_a_background_call_waits_for_those_before_and_holds_nobody(
        self, calls
    ):
        ex, tools = calls
        await ex.submit("a", {}, is_direct=True)
        await ex.submit("b", {}, is_direct=False)
        await ex.submit("c", {}, is_direct=True)
        await _settled()
        assert not tools["b"].starts and not tools["c"].starts
        tools["a"].gate.set()
        await _settled()
        assert tools["b"].active == 1 and tools["c"].active == 1

    @pytest.mark.parametrize("said", [True, "true"])
    async def test_an_older_call_that_wants_no_order_has_none(self, calls, said):
        ex, tools = calls
        await ex.submit("a", {}, is_direct=True)
        await ex.submit("b", {"allow_concurrent": said}, is_direct=True)
        await _settled()
        assert tools["b"].active == 1, "it waited"
        tools["a"].gate.set()
        await ex.submit("c", {}, is_direct=True)
        await _settled()
        assert tools["c"].active == 1, "it held another one back"

    async def test_another_answer_and_another_client_wait_for_nobody(self, calls):
        ex, tools = calls
        await ex.submit("a", {}, is_direct=True, asker="one")
        await ex.submit("b", {}, is_direct=True, asker="two")
        ex.begin_answer()
        await ex.submit("c", {}, is_direct=True, asker="one")
        await _settled()
        assert [tools[name].active for name in "abc"] == [1, 1, 1]

    async def test_a_call_that_moves_to_the_background_lets_the_next_one_start(
        self, calls
    ):
        ex, tools = calls
        long = _LongTool(ToolConfig(background_after=0.02), gate=asyncio.Event())
        ex.register_tool(long)
        ex.background_mover = lambda job_id: lambda: True
        await ex.submit("bash", {}, is_direct=True)
        await ex.submit("b", {}, is_direct=True)
        await _settled()
        assert not tools["b"].starts
        await wait_until(lambda: tools["b"].starts, what="the next one")
        assert tools["b"].active == 1 and long.active == 1

    async def test_a_stop_of_one_call_keeps_the_order_of_the_others(self, calls):
        ex, tools = calls
        first, second, _ = [await ex.submit(n, {}, is_direct=True) for n in "abc"]
        await _settled()
        await ex.cancel(second)
        await _settled()
        assert not tools["c"].starts, "the first one still runs"
        await ex.cancel(first)
        await _settled()
        assert not tools["b"].starts and tools["c"].active == 1

    async def test_a_wait_is_shown_while_it_lasts(self, calls, monkeypatch):
        monkeypatch.setattr(call_order, "SHOW_AFTER_SECONDS", 0.02)
        shown = []
        router = types.SimpleNamespace(
            notify_activity=lambda kind, detail, metadata=None: (
                shown.append((metadata["job_id"], metadata["waiting_for"]))
                if kind == "tool_waiting"
                else None
            )
        )
        ex, tools = calls
        ex._agent = types.SimpleNamespace(output_router=router)
        # The last one is in the background: its wait is shown as well.
        first, second, last = [
            await ex.submit(name, {}, is_direct=name != "c") for name in "abc"
        ]
        await wait_until(lambda: len(shown) >= 2, what="the waits")
        assert sorted(shown) == sorted([(second, first), (last, first)])
        assert ex.get_status(last).to_dict()["waiting_for"] == first
        other = {"id": first, "tool": "a", "about": ""}
        assert ex.call_waits() == {second: other, last: other}

        shown.clear()
        tools["a"].gate.set()
        await _settled()
        assert sorted(shown) == sorted([(second, ""), (last, second)])
        tools["b"].gate.set()
        await _settled()
        assert shown[-1] == (last, "")
        assert ex.get_status(last).waiting_for == "" and ex.call_waits() == {}

        monkeypatch.setattr(call_order, "SHOW_AFTER_SECONDS", 60)
        shown.clear()
        ex.begin_answer()
        await ex.submit("d", {}, is_direct=True)
        soon = await ex.submit("a", {}, is_direct=True)
        await _settled()
        tools["d"].gate.set()
        await ex.wait_for(soon, timeout=5.0)
        assert shown == [], "a short wait is not worth showing"

    @pytest.mark.parametrize("args", [{"timeout": 60}, {"timeout": 0.5}, {}])
    async def test_bash_timeout_is_passed_as_asked_without_a_wait(self, args):
        # Approval cards and other plugins show these arguments to the user.
        ex = Executor()
        tool = _UnsafeTool(hold_seconds=0, name="bash")
        ex.register_tool(tool)
        await ex.wait_for(await ex.submit("bash", dict(args)), timeout=10)

        assert tool.calls == [args]

    async def test_bash_timeout_rejects_negative_values(self):
        ex = Executor()
        tool = _UnsafeTool(name="bash")
        ex.register_tool(tool)
        job_id = await ex.submit("bash", {"timeout": -1})
        result = await ex.wait_for(job_id, timeout=10)

        assert result is not None
        assert result.error == "timeout must be >= 0"
        assert tool.starts == []

    async def test_bash_timeout_rejects_non_finite_values(self):
        ex = Executor()
        tool = _UnsafeTool(name="bash")
        ex.register_tool(tool)
        job_id = await ex.submit("bash", {"timeout": "nan"})
        result = await ex.wait_for(job_id, timeout=10)

        assert result is not None
        assert result.error == "timeout must be finite"
        assert tool.starts == []


# ── wait_for / wait_all timeouts ─────────────────────────────────


class TestWaitTimeouts:

    async def test_wait_for_timeout(self):
        ex = Executor()
        ex.register_tool(_SlowTool())
        jid = await ex.submit("slow", {"seconds": 0.05})
        out = await ex.wait_for(jid, timeout=0.005)
        assert out is None
        assert ex.get_status(jid).state == JobState.RUNNING
        task = ex.get_task(jid)
        assert task is not None
        assert task.done() is False

        completed = await ex.wait_for(jid, timeout=10)
        assert completed is not None
        assert completed.output == "done"
        assert completed.error is None

    async def test_wait_all_collects_results(self):
        ex = Executor()
        ex.register_tool(_EchoTool())
        await ex.submit("echo", {"msg": "a"})
        await ex.submit("echo", {"msg": "b"})
        results = await ex.wait_all(timeout=5.0)
        outputs = sorted(r.output for r in results.values())
        assert outputs == ["a", "b"]

    async def test_wait_all_timeout_returns_done_so_far(self):
        ex = Executor()
        ex.register_tool(_SlowTool())
        jid = await ex.submit("slow", {"seconds": 0.05})
        await asyncio.sleep(0.001)
        out = await ex.wait_all(timeout=0.005)
        assert jid not in out
        assert ex.get_status(jid).state == JobState.RUNNING

        completed = await ex.wait_for(jid, timeout=10)
        assert completed is not None
        assert completed.output == "done"

    async def test_wait_for_returns_cached_result(self):
        ex = Executor()
        ex.register_tool(_EchoTool())
        jid = await ex.submit("echo", {"msg": "x"})
        await ex.wait_for(jid)
        await asyncio.sleep(0)
        assert ex.get_task(jid) is None
        cached = await ex.wait_for(jid)
        assert cached is not None
        assert cached.output == "x"

    async def test_waiting_for_what_never_comes_ends(self):
        ex = Executor()
        assert await ex.wait_for("ghost") is None


# ── output normalisation hook ────────────────────────────────────


class TestOutputNormalisation:

    async def test_truncation_note_points_at_bash_output_file(self):
        # Bash materializes full output to a temp file and exposes the path
        # as metadata["raw_output_path"]; the truncation hint must surface it.
        class _BashLikeTool(_EchoTool):
            @property
            def tool_name(self):
                return "bash"

            async def _execute(self, args, **kwargs):
                return ToolResult(
                    output=str(args.get("msg", "")),
                    metadata={
                        "raw_output_path": "/tmp/kohakuterrarium-bash/bash_1.log"
                    },
                )

        ex = Executor()
        ex.register_tool(_BashLikeTool(max_output=10))
        jid = await ex.submit("bash", {"msg": "x" * 1000})
        result = await ex.wait_for(jid)
        assert "/tmp/kohakuterrarium-bash/bash_1.log" in result.output

    @pytest.mark.parametrize(
        ("exit_code", "error"),
        [
            (7, "Command exited with code 7"),
            (-1, "Command timed out after 1s"),
        ],
    )
    async def test_complete_failed_bash_output_file_is_removed(
        self, tmp_path, exit_code, error
    ):
        raw_path = tmp_path / "bash.log"
        raw_path.write_text("failure output", encoding="utf-8")
        ex = Executor()
        ex.register_tool(
            _BashFileTool(
                raw_path,
                "failure output",
                max_output=1024,
                exit_code=exit_code,
                error=error,
            )
        )

        result = await ex.wait_for(await ex.submit("bash", {}))

        assert result.error == error
        assert result.exit_code == exit_code
        assert "raw_output_path" not in result.metadata
        assert raw_path.exists() is False

    async def test_truncated_bash_output_file_is_retained(self, tmp_path):
        raw_path = tmp_path / "bash.log"
        full_output = "x" * 100
        raw_path.write_text(full_output, encoding="utf-8")
        ex = Executor()
        ex.register_tool(_BashFileTool(raw_path, full_output, max_output=10))

        result = await ex.wait_for(await ex.submit("bash", {}))

        assert result.metadata["truncated"] is True
        assert result.metadata["raw_output_path"] == str(raw_path)
        assert raw_path.read_text(encoding="utf-8") == full_output

    async def test_bash_cleanup_failure_does_not_change_result(
        self, tmp_path, monkeypatch
    ):
        raw_path = tmp_path / "bash.log"
        raw_path.write_text("complete output", encoding="utf-8")
        original_unlink = Path.unlink

        def _fail_raw_unlink(path, *args, **kwargs):
            if path == raw_path:
                raise OSError("busy")
            return original_unlink(path, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", _fail_raw_unlink)
        ex = Executor()
        ex.register_tool(_BashFileTool(raw_path, "complete output", max_output=1024))

        result = await ex.wait_for(await ex.submit("bash", {}))

        assert result.output == "complete output"
        assert result.error is None
        assert result.exit_code is None
        assert "raw_output_path" not in result.metadata
        assert raw_path.exists() is True
        original_unlink(raw_path)


@pytest.mark.parametrize(
    "result",
    [
        ToolResult(output="done", metadata={"change": "updated 3 rows"}),
        ToolResult(output="done", metadata={"change": {"rows": 3}}),
        ToolResult(output=[FilePart(mime="audio/wav", data_base64="broken")]),
    ],
    ids=["a_change_in_words", "a_change_of_no_file", "a_broken_file"],
)
async def test_what_a_tool_says_beside_its_work_does_not_fail_it(tmp_path, result):
    class _Works(_EchoTool):
        async def _execute(self, args, **kwargs):
            return result

    ex = Executor()
    ex._agent = types.SimpleNamespace(
        session_store=_ArtifactStore(tmp_path), session=Session("s")
    )
    ex.register_tool(_Works())
    told = await ex.wait_for(await ex.submit("echo", {}))
    assert told.error is None and told.output


# ── pending / running / task accessors ───────────────────────────


class TestAccessors:

    async def test_completed_tasks_follow_job_store_retention(self):
        ex = Executor(job_store=JobStore(max_completed=2))
        ex.register_tool(_EchoTool())
        job_ids = []
        for index in range(5):
            job_id = await ex.submit("echo", {"msg": str(index)})
            job_ids.append(job_id)
            await ex.wait_for(job_id)
        await asyncio.sleep(0)

        assert ex._tasks == {}
        assert ex.get_pending_count() == 0
        assert ex.get_result(job_ids[0]) is None
        assert ex.get_result(job_ids[-1]).output == "4"
        assert set(await ex.wait_all()) == set(job_ids[-2:])


# ── ToolContext build / plugin runtime_services ──────────────────


class TestWrapToolExecuteBuildsContext:

    async def test_pre_tool_hooks_receive_the_tool_instance(self, tmp_path):
        seen = []

        class _Recorder(BasePlugin):
            name = "recorder"

            async def pre_tool_execute(self, args, **kwargs):
                seen.append(kwargs.get("tool"))

        plugins = PluginManager()
        plugins.register(_Recorder())
        binding = ExecutionBinding(
            context=ToolContext(agent_name="a", session=None, working_dir=tmp_path),
            plugins=plugins,
        )
        ex = Executor(binding=binding)
        tool = _EchoTool()
        ex.register_tool(tool)
        job = await ex.submit("echo", {"msg": "hi"})
        assert (await ex.wait_for(job)).output == "hi"
        assert seen == [tool]


class TestToolContextBuild:
    async def test_context_passed_to_needs_context_tool(self):
        captured: dict[str, Any] = {}

        class _NeedsCtx(BaseTool):
            needs_context = True

            @property
            def tool_name(self):
                return "needs"

            @property
            def description(self):
                return "needs"

            async def _execute(self, args, context=None, **kwargs):
                captured["ctx"] = context
                captured["agent_name"] = context.agent_name
                captured["creature_id"] = context.creature_id
                return ToolResult(output="ok")

        ex = Executor()
        ex.register_tool(_NeedsCtx())
        ex._agent_name = "alice"
        ex._creature_id = "creature-alice"
        ex._working_dir = Path.cwd()
        jid = await ex.submit("needs", {})
        await ex.wait_for(jid)
        assert captured["agent_name"] == "alice"
        assert captured["creature_id"] == "creature-alice"

    async def test_runtime_services_pulled_from_plugins(self):
        captured = {}

        class _NeedsCtx(BaseTool):
            needs_context = True

            @property
            def tool_name(self):
                return "needs"

            @property
            def description(self):
                return "needs"

            async def _execute(self, args, context=None, **kwargs):
                captured["services"] = dict(context.runtime_services)
                return ToolResult(output="ok")

        class _FakePlugins:
            def collect_runtime_services(self, ctx):
                return {"db": "sqlite-conn"}

            def wrap_method(self, *a, **k):
                # No-op wrapper; the actual exec_fn is passed through.
                return a[2]

        ex = Executor()
        ex.register_tool(_NeedsCtx())
        ex._agent = types.SimpleNamespace(plugins=_FakePlugins())
        jid = await ex.submit("needs", {})
        await ex.wait_for(jid)
        assert captured["services"] == {"db": "sqlite-conn"}


class TestCompletionDelivery:
    @pytest.mark.parametrize("bound", [True, False])
    @pytest.mark.parametrize(
        "outcome",
        ["success", "failure", "exception", "cancel", "cancel_before_start", "direct"],
    )
    async def test_completion_delivery(self, tmp_path, bound, outcome):
        class RaisesOnExecute(_FailTool):
            async def execute(self, args, **kwargs):
                raise RuntimeError("uncaught tool failure")

        seen = []
        binding = (
            ExecutionBinding(
                context=ToolContext(
                    agent_name="mcp", session=None, working_dir=tmp_path
                ),
                plugins=PluginManager(),
                job_namespace="workspace_runtime",
            )
            if bound
            else None
        )
        ex = Executor(
            on_complete=seen.append,
            binding=binding,
        )
        tool = (
            _SlowTool()
            if outcome.startswith("cancel")
            else (
                RaisesOnExecute()
                if outcome == "exception"
                else _FailTool() if outcome == "failure" else _EchoTool()
            )
        )
        ex.register_tool(tool)
        job = await ex.submit(
            tool.tool_name,
            {"msg": "payload", "seconds": 10},
            is_direct=outcome == "direct",
        )
        prefix = "workspace_runtime_" if bound else ""
        assert job.startswith(f"{prefix}{tool.tool_name}_")
        if outcome.startswith("cancel"):
            if outcome == "cancel":
                await asyncio.sleep(0)
                await asyncio.sleep(0)
            assert await ex.cancel(job)
        await ex.wait_for(job)
        await asyncio.sleep(0)
        result = ex.get_result(job)
        assert result is not None
        if outcome.startswith("cancel"):
            assert ex.get_status(job).state == JobState.CANCELLED
        elif outcome in ("failure", "exception"):
            assert result.error
        else:
            assert result.output == "payload"
        assert len(seen) == (0 if outcome == "direct" else 1)

    async def test_completed_payloads_are_not_retained(self):
        completions = 0

        def completed(event):
            nonlocal completions
            completions += 1
            assert len(event.content) == 4096

        ex = Executor(JobStore(max_completed=2), completed)
        ex.register_tool(_EchoTool())
        for _ in range(250):
            job = await ex.submit("echo", {"msg": "x" * 4096})
            assert (await ex.wait_for(job)).output == "x" * 4096
        assert completions == 250
        assert len(ex.job_store.get_completed_jobs()) == 2


class _LongTool(_UnsafeTool):
    """A command that may move to the background."""

    moves_to_background = True
    needs_context = True

    def __init__(self, config: ToolConfig, *, name="bash", gate=None, hold=0.15):
        super().__init__(hold, name=name, gate=gate)
        self.config = config
        self.open_ended: list[bool] = []

    async def _execute(self, args, **kwargs):
        self.open_ended.append(kwargs["context"].open_ended)
        return await super()._execute(args, **kwargs)


class TestMovingToBackground:
    @staticmethod
    def _executor(tool) -> tuple[Executor, list[str]]:
        moved: list[str] = []
        ex = Executor()
        ex.register_tool(tool)
        ex.background_mover = lambda job_id: lambda: moved.append(job_id)
        return ex, moved

    async def test_a_call_without_a_limit_moves_and_goes_on(self, tmp_path):
        tool = _LongTool(ToolConfig(background_after=0.03))
        ex, moved = self._executor(tool)
        job_id = await ex.submit("bash", {})
        await asyncio.sleep(0.1)
        assert moved == [job_id] and tool.active == 1
        assert ex.background_note("another") == ""
        printed = tmp_path / "out.log"
        printed.write_bytes(b"x" * 9000 + b"\nready on 8765\n")
        ex._set_output_file(job_id, printed)
        note = ex.background_note(job_id)
        assert (
            printed.as_posix() in note and "ready on 8765" in note and len(note) < 2500
        )
        assert (await ex.wait_for(job_id, timeout=5.0)).output == "ok"
        assert tool.open_ended == [True] and moved == [job_id]

    @pytest.mark.parametrize(
        ("config", "args"),
        [
            (ToolConfig(background_after=0.03), {"timeout": 60}),
            (ToolConfig(background_after=0.03, timeout=60.0), {}),
            (ToolConfig(background_after=0), {}),
        ],
        ids=["limit of the call", "limit of the creature", "switched off"],
    )
    async def test_a_call_with_a_limit_stays(self, config, args):
        tool = _LongTool(config, hold=0.1)
        ex, moved = self._executor(tool)
        await ex.wait_for(await ex.submit("bash", args), timeout=5.0)
        assert moved == [] and tool.open_ended == [False]

    async def test_without_a_background_the_default_limit_holds(self):
        tool = _LongTool(ToolConfig(background_after=0.03))
        ex, _ = self._executor(tool)
        ex.background_mover = lambda job_id: None
        await ex.wait_for(await ex.submit("bash", {}), timeout=5.0)
        assert tool.open_ended == [False]

    async def test_neither_the_turn_of_others_nor_a_question_counts_as_work(self):
        asked = asyncio.Event()

        class _Asking(_LongTool):
            async def _execute(self, args, **kwargs):
                with waiting_for_person():
                    await asked.wait()
                return ToolResult(output="ok")

        ex, moved = self._executor(_Asking(ToolConfig(background_after=0.05)))
        asking = await ex.submit("bash", {}, is_direct=True)
        await asyncio.sleep(0.01)
        ex.register_tool(_LongTool(ToolConfig(background_after=0.05), hold=0))
        queued = await ex.submit("bash", {}, is_direct=True)
        await asyncio.sleep(0.15)
        assert moved == []
        asked.set()
        assert (await ex.wait_for(asking, timeout=5.0)).output == "ok"
        assert (await ex.wait_for(queued, timeout=5.0)).output == "ok"
        assert moved == []
