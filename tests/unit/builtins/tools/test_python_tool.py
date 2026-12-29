"""The tool ``python``: a process of its own for each call, also in the app on a phone."""

import asyncio
import os
import sys

import pytest

from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.modules.tool.base import ToolConfig, ToolContext
from kohakuterrarium.utils.process.in_app import outside
from tests.helpers.system.phone_app import PhoneApp
from tests.helpers.waiting import wait_until

on_a_phone = pytest.mark.skipif(os.name == "nt", reason="hands files to a process")


@pytest.fixture
def app(monkeypatch):
    app = PhoneApp()
    monkeypatch.setenv("KT_PROFILE", "mobile")
    monkeypatch.setitem(sys.modules, "java", app)
    monkeypatch.setattr(outside, "pool", outside.Pool())
    yield app
    outside.pool.cool_down()
    app.end()


@pytest.fixture
def run(app, tmp_path):
    context = ToolContext(agent_name="a", session=None, working_dir=tmp_path)
    return lambda code, **args: PythonTool().execute(
        {"code": code, **args}, context=context
    )


@on_a_phone
@pytest.mark.parametrize(
    ("code", "exit_code", "output"),
    [
        ("print('out'); import sys; print('err', file=sys.stderr)", 0, "out\nerr\n"),
        ("import sys; sys.exit(0)", 0, ""),
        ("import sys; sys.exit(3)", 3, ""),
        ("import sys; sys.exit('no')", 1, "no\n"),
        ("raise RuntimeError('boom')", 1, "RuntimeError: boom\n"),
        ("print(1", 1, "SyntaxError: '(' was never closed\n"),
        ("input()", 1, "EOFError: EOF when reading a line\n"),
        ("import os; os.write(1, b'raw')", 0, "raw"),
        ("import os; os._exit(4)", 4, ""),
        ("import os; os.kill(os.getpid(), 9)", -9, ""),
        ("import atexit; atexit.register(print, 'last')", 0, "last\n"),
        (
            "import threading, time\n"
            "threading.Thread(target=lambda: (time.sleep(.2), print('late'))).start()",
            0,
            "late\n",
        ),
        ("import __main__; x = 1; print(__main__.x, __name__)", 0, "1 __main__\n"),
        (
            "import sys; print(sys.argv, 'kohakuterrarium.core' in sys.modules)",
            0,
            "['-c'] False\n",
        ),
    ],
)
async def test_it_ends_on_a_phone_as_a_program_does(run, code, exit_code, output):
    result = await run(code)
    assert result.exit_code == exit_code, result.output
    assert result.output.endswith(output)
    assert not exit_code or str(exit_code) in result.error


@on_a_phone
async def test_calls_on_a_phone_share_nothing_with_each_other_or_with_kt(run, tmp_path):
    before = os.getcwd(), dict(os.environ), sys.stdout
    leave = (
        "import os, sys, time; os.environ['LEFT'] = '1'; sys.path.append('left')\n"
        "os.chdir('/'); time.sleep(.3); print(NAME)"
    )
    two = await asyncio.gather(
        *(run(leave.replace("NAME", repr(name))) for name in ("one", "two"))
    )
    assert [result.output for result in two] == ["one\n", "two\n"]
    assert (os.getcwd(), dict(os.environ), sys.stdout) == before
    after = await run(
        "import os, sys; print(os.getcwd(), 'LEFT' in os.environ, 'left' in sys.path)"
    )
    assert after.output == f"{tmp_path} False False\n"


@on_a_phone
async def test_more_calls_than_processes_wait_for_one(app, run):
    results = await asyncio.gather(*(run(f"print({n})") for n in range(7)))
    assert [result.output for result in results] == [f"{n}\n" for n in range(7)]
    await wait_until(lambda: len(app.running()) == 1)


@on_a_phone
async def test_a_process_that_android_took_while_it_waited_is_replaced(app, run):
    await run("pass")
    await wait_until(lambda: len(app.started) == 2 and len(app.running()) == 1)
    app.started[-1].kill()
    app.started[-1].wait(10)
    assert (await run("print('there')")).output == "there\n"


@on_a_phone
async def test_without_a_process_nothing_is_run_and_the_result_says_so(
    app, run, tmp_path
):
    app.refuses = True
    result = await run("open('made', 'w')")
    assert "not run" in result.error and not (tmp_path / "made").exists()


@on_a_phone
async def test_an_endless_loop_on_a_phone_ends_with_its_time(app, run):
    result = await run("print('begun')\nwhile True: pass", timeout=30)
    assert "timed out" in result.error and result.output == "begun\n"
    await wait_until(lambda: app.started[0].poll() is not None)


async def test_the_option_env_reaches_the_code_beside_the_environment():
    tool = PythonTool(ToolConfig(env={"GREETING": "hello"}))
    code = "import os; print(os.environ['GREETING'], len(os.environ) > 1)"
    assert "hello True" in (await tool.execute({"code": code})).output


async def test_code_that_takes_too_long_keeps_what_it_printed():
    tool = PythonTool(ToolConfig(timeout=3))
    code = "import time; print('建好了'); time.sleep(60)"
    result = await tool.execute({"code": code})
    assert "timed out" in result.error and "建好了" in result.output
