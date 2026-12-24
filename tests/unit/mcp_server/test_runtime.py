"""One workspace's tools: which settings count, plugins as policy, and its shutdown."""

import asyncio

import pytest

from kohakuterrarium.mcp_server.config import MCPToolsConfig
from kohakuterrarium.mcp_server.runtime import ToolRuntime
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError

IDLE = {"code": "import time; time.sleep(60)", "run_in_background": True}


@pytest.mark.parametrize(
    "tool, option",
    [
        ("python", "timeot"),
        ("python", "working_dir"),
        ("python", "env"),
        ("read", "timeout"),
        ("bash", "notify_controller_on_background_complete"),
    ],
)
def test_rejects_options_without_effect(tmp_path, tool, option):
    config = MCPToolsConfig(
        workspace=tmp_path, tools=[{"name": tool, "config": {option: 1}}]
    )
    with pytest.raises(ValueError, match="Unsupported options"):
        ToolRuntime(config)


def test_llm_plugin_is_rejected(tmp_path):
    class ModelPlugin(BasePlugin):
        name = "model_plugin"

        async def pre_llm_call(self, messages, **kwargs):
            return messages

    with pytest.raises(ValueError, match="unsupported hook pre_llm_call"):
        ToolRuntime(MCPToolsConfig(workspace=tmp_path), plugins=[ModelPlugin()])


async def test_plugin_load_failure_is_fatal_and_cleanup_runs(tmp_path):
    class BrokenGuard(BasePlugin):
        name = "broken_guard"
        unloaded = False

        async def on_load(self, context):
            raise ValueError("policy unavailable")

        async def on_unload(self):
            self.unloaded = True

    plugin = BrokenGuard()
    runtime = ToolRuntime(MCPToolsConfig(workspace=tmp_path), plugins=[plugin])
    with pytest.raises(ValueError, match="policy unavailable"):
        async with runtime:
            pytest.fail("must not serve with failed policy")
    assert plugin.unloaded
    with pytest.raises(RuntimeError, match="twice"):
        await runtime.__aenter__()


async def test_plugins_decide_and_reads_belong_to_one_runtime(tmp_path):
    folders = []

    class Guard(BasePlugin):
        name = "guard"

        async def pre_tool_dispatch(self, call, context):
            if call.args.get("path") == "forbidden.txt":
                raise PluginBlockError("dispatch denied")
            return call

        async def pre_tool_execute(self, args, **kwargs):
            folders.append(kwargs["context"].working_dir)
            if args.get("path") == "execution-denied.txt":
                raise PluginBlockError("execution denied")

    folder, other = tmp_path / "first", tmp_path / "second"
    folder.mkdir()
    other.mkdir()
    note = folder / "note.txt"
    note.write_text("before")
    first = ToolRuntime(MCPToolsConfig(workspace=folder), plugins=[Guard()])
    second = ToolRuntime(MCPToolsConfig(workspace=other))

    async def write(runtime, path, content="after"):
        return await runtime.call("write", {"path": str(path), "content": content})

    async with first, second:
        for path, reason in (
            ("forbidden.txt", "dispatch denied"),
            ("execution-denied.txt", "execution denied"),
        ):
            assert reason in (await write(first, path)).error
            assert not (folder / path).exists()
        assert (await first.call("read", {"path": "note.txt"})).success
        note.write_text("external change")
        assert not (await write(first, "note.txt")).success
        assert (await first.call("read", {"path": "note.txt"})).success
        # What ``first`` has read does not let ``second`` write it.
        assert not (await write(second, note)).success
        assert note.read_text() == "external change"
        assert (await write(first, "note.txt")).success
        assert note.read_text() == "after"
        outside = await write(first, other / "outside.txt", "allowed")
        assert outside.success and (other / "outside.txt").read_text() == "allowed"
        assert outside.output.startswith("Note: ") and "outside.txt" in outside.output
    assert folders and set(folders) == {folder}


async def test_a_waiter_that_leaves_does_not_end_or_repeat_the_job(tmp_path):
    code = (
        "import time; from pathlib import Path\n"
        "while not Path('release').exists(): time.sleep(0.01)\n"
        "Path('marker').open('a').write('once')"
    )
    async with ToolRuntime(MCPToolsConfig(workspace=tmp_path)) as runtime:
        job = await runtime.call("python", {"code": code, "run_in_background": True})
        waiter = asyncio.create_task(runtime.wait(job.job_id, 60))
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        (tmp_path / "release").touch()
        assert (await runtime.wait(job.job_id, 60))["state"] == "done"
        assert (tmp_path / "marker").read_text() == "once"
        # Nobody reads completion events here, so none may pile up.
        assert runtime.executor.get_next_event_nowait() is None


async def test_close_cancels_call_waiting_in_dispatch_and_unloads_once(tmp_path):
    entered = asyncio.Event()

    class WaitingPlugin(BasePlugin):
        name = "waiting"
        unloaded = 0

        async def pre_tool_dispatch(self, call, context):
            entered.set()
            await asyncio.Event().wait()

        async def on_unload(self):
            self.unloaded += 1

    plugin = WaitingPlugin()
    async with ToolRuntime(
        MCPToolsConfig(workspace=tmp_path), plugins=[plugin]
    ) as runtime:
        call = asyncio.create_task(
            runtime.call("write", {"path": "late.txt", "content": "bad"})
        )
        await asyncio.wait_for(entered.wait(), 5)
        assert runtime.is_busy
        await asyncio.gather(runtime.close(), runtime.close())
        assert call.cancelled() and not (tmp_path / "late.txt").exists()
    assert plugin.unloaded == 1


async def test_close_failure_releases_other_resources_and_can_retry(tmp_path):
    class Resource(BasePlugin):
        def __init__(self, name, fail=False):
            super().__init__()
            self.name, self.fail, self.released = name, fail, 0

        async def on_unload(self):
            if self.fail:
                raise OSError("resource still held")
            self.released += 1

    good, broken = Resource("good"), Resource("broken", True)
    async with ToolRuntime(
        MCPToolsConfig(workspace=tmp_path), plugins=[good, broken]
    ) as runtime:
        job = await runtime.call("python", IDLE)
        try:
            with pytest.raises(OSError, match="resource still held"):
                await runtime.close()
            assert runtime.job(job.job_id)["state"] == "cancelled"
            assert good.released == 1
            with pytest.raises(RuntimeError, match="running"):
                await runtime.call("read", {"path": "anything"})
        finally:
            broken.fail = False
        await runtime.close()
        assert good.released == broken.released == 1


async def test_cancelled_job_remains_busy_until_its_resource_cleanup_finishes(tmp_path):
    entered, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

    class HeldResource(BasePlugin):
        name = "held"

        async def pre_tool_execute(self, args, **kwargs):
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await release.wait()

    async with ToolRuntime(
        MCPToolsConfig(workspace=tmp_path), plugins=[HeldResource()]
    ) as runtime:
        job = await runtime.call("python", IDLE)
        try:
            await asyncio.wait_for(entered.wait(), 5)
            assert await runtime.cancel(job.job_id)
            await asyncio.wait_for(cleaning.wait(), 5)
            pending = runtime.job(job.job_id)
            assert (pending["state"], pending["error"]) == ("running", None)
            assert runtime.is_busy
            waiting = asyncio.create_task(runtime.wait(job.job_id, 30))
            await asyncio.sleep(0)
            assert not waiting.done()
        finally:
            release.set()
        result = await waiting
        assert result["state"] == "cancelled"
        assert result["error"] == "User manually interrupted this job."
        assert runtime.job(job.job_id) == result and not runtime.is_busy


async def test_cancelling_close_waits_for_owned_cleanup(tmp_path):
    entered, release = asyncio.Event(), asyncio.Event()

    class Cleanup(BasePlugin):
        name = "cleanup"
        released = 0

        async def on_unload(self):
            entered.set()
            await release.wait()
            self.released += 1

    plugin = Cleanup()
    runtime = ToolRuntime(MCPToolsConfig(workspace=tmp_path), plugins=[plugin])
    await runtime.__aenter__()
    closing = asyncio.create_task(runtime.close())
    try:
        await asyncio.wait_for(entered.wait(), 5)
        closing.cancel()
        await asyncio.sleep(0)
        assert not closing.done() and plugin.released == 0
    finally:
        release.set()
        await asyncio.gather(closing, return_exceptions=True)
    assert closing.cancelled() and plugin.released == 1
