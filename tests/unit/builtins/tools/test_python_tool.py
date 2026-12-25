"""On Android ``python`` runs in KT's own process, which cannot start another."""

import asyncio
import os
import sys

import pytest

from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.modules.tool.base import ToolConfig, ToolContext


@pytest.fixture
def run(tmp_path, monkeypatch):
    async def no_program(*_args, **_kwargs):
        raise AssertionError("a program was started")

    monkeypatch.setenv("KT_PROFILE", "mobile")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", no_program)
    context = ToolContext(agent_name="a", session=None, working_dir=tmp_path)
    return lambda code: PythonTool().execute({"code": code}, context=context)


@pytest.mark.parametrize(
    ("code", "exit_code", "output"),
    [
        ("print('out'); import sys; print('err', file=sys.stderr)", 0, "out\nerr\n"),
        ("import sys; sys.exit(0)", 0, ""),
        ("import sys; sys.exit(3)", 3, ""),
        ("raise RuntimeError('boom')", 1, "RuntimeError: boom\n"),
        ("input()", 1, "EOFError: EOF when reading a line\n"),
    ],
)
async def test_what_the_code_says_and_how_it_ends(run, code, exit_code, output):
    before = sys.stdin
    result = await run(code)
    assert result.exit_code == exit_code and result.output.endswith(output)
    assert sys.stdin is before


async def test_one_call_leaves_nothing_to_the_next_or_to_kt(run, tmp_path):
    before = os.getcwd()
    first = await run("import os; x = 1; print(os.getcwd())")
    assert first.output.strip() == str(tmp_path) and os.getcwd() == before
    assert (await run("print('x' in dir())")).output == "False\n"
    assert (await run("")).error


async def test_the_option_env_reaches_the_code_beside_the_environment():
    tool = PythonTool(ToolConfig(env={"GREETING": "hello"}))
    code = "import os; print(os.environ['GREETING'], len(os.environ) > 1)"
    assert "hello True" in (await tool.execute({"code": code})).output


async def test_code_that_takes_too_long_keeps_what_it_printed():
    tool = PythonTool(ToolConfig(timeout=3))
    code = "import time; print('建好了'); time.sleep(60)"
    result = await tool.execute({"code": code})
    assert "timed out" in result.error and "建好了" in result.output
