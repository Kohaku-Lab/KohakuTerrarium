"""Unit tests for ``PythonTool``'s default subprocess execution path."""

import asyncio

import pytest

from kohakuterrarium.builtins.tools import python as python_mod
from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.modules.tool.base import ToolConfig
from tests.helpers.waiting import wait_until


def _make_tool() -> PythonTool:
    tool = PythonTool()
    tool.config = ToolConfig()
    return tool


class TestPythonToolSubprocess:
    @pytest.mark.asyncio
    async def test_runs_code_and_captures_output(self):
        tool = _make_tool()

        result = await tool._execute({"code": "print(2**16)"})

        assert result.error is None
        assert result.exit_code == 0
        assert "65536" in result.output

    @pytest.mark.asyncio
    async def test_the_option_env_reaches_the_code(self):
        tool = PythonTool(ToolConfig(env={"GREETING": "hello"}))
        code = "import os; print(os.environ['GREETING'], len(os.environ) > 1)"
        assert "hello True" in (await tool._execute({"code": code})).output

    @pytest.mark.asyncio
    async def test_cancel_kills_the_spawned_interpreter(self, monkeypatch):
        spawned: list[asyncio.subprocess.Process] = []
        real_exec = asyncio.create_subprocess_exec

        async def recording_exec(*args, **kwargs):
            process = await real_exec(*args, **kwargs)
            spawned.append(process)
            return process

        monkeypatch.setattr(
            python_mod.asyncio, "create_subprocess_exec", recording_exec
        )
        tool = _make_tool()

        task = asyncio.create_task(
            tool._execute({"code": "import time; time.sleep(60)"})
        )
        await wait_until(lambda: spawned, what="subprocess spawn")

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        # The cancel handler must reap the child before re-raising.
        assert spawned[0].returncode is not None


async def test_code_that_takes_too_long_keeps_what_it_printed():
    tool = PythonTool(ToolConfig(timeout=3))
    code = "import time; print('建好了'); time.sleep(60)"
    result = await tool.execute({"code": code})
    assert "timed out" in result.error and "建好了" in result.output
