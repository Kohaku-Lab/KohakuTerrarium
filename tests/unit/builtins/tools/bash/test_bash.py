"""What a command starts, reads and writes, and what is left of it afterwards."""

import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from kohakuterrarium.builtins.tools.bash import bash as bash_module
from kohakuterrarium.builtins.tools.bash.bash import ShellTool
from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.output import job_output
from kohakuterrarium.modules.tool.base import ToolConfig, ToolContext
from tests.helpers.waiting import wait_until

# The launcher of a virtual environment puts its program into a job that lets go.
PYTHON = Path(getattr(sys, "_base_executable", sys.executable)).as_posix()

# Starts a program and ends before it, so nothing alive says who started that.
LEAVE_ONE = """
import subprocess, sys
quiet = dict.fromkeys(("stdout", "stderr"), subprocess.DEVNULL)
wait = [sys.executable, "-c", "import time; time.sleep(60)"]
flags = getattr(subprocess, sys.argv[1], 0)
left = subprocess.Popen(wait, creationflags=flags, **quiet)
open("pid", "w").write(str(left.pid))
"""


@pytest.mark.parametrize("stopped", [True, False], ids=["stopped", "ends by itself"])
@pytest.mark.parametrize("name", ["bash", "python"])
@pytest.mark.parametrize(
    "asks",
    [
        pytest.param("nothing", id="plain"),
        pytest.param(
            "CREATE_BREAKAWAY_FROM_JOB",
            id="asks to leave the job",
            marks=pytest.mark.skipif(os.name != "nt", reason="Windows has jobs"),
        ),
    ],
)
async def test_a_stop_ends_what_the_command_started_and_only_a_stop(
    tmp_path, name, stopped, asks
):
    """A server that a finished command left running stays; a stop leaves nothing."""
    if name == "bash" and bash_module._resolve_shell_executable("sh") is None:
        pytest.skip("POSIX shell is unavailable")
    (tmp_path / "leave.py").write_text(LEAVE_ONE, encoding="utf-8")
    if name == "bash":
        command = f"'{PYTHON}' leave.py {asks} > log" + (
            "; sleep 60" if stopped else ""
        )
        args = {"command": command, "type": "sh"}
    else:
        run = "import subprocess, sys, time\n"
        start = [PYTHON, "leave.py", asks]
        run += f"subprocess.run({start!r}, stdout=open('log', 'w'))\n"
        args = {"code": run + ("time.sleep(60)" if stopped else "")}
    executor = Executor()
    executor._working_dir = tmp_path
    executor.register_tool(ShellTool(ToolConfig(timeout=60)))
    executor.register_tool(PythonTool(ToolConfig(timeout=60)))
    job = await executor.submit(name, args)
    pid = tmp_path / "pid"
    await wait_until(lambda: pid.exists() and pid.read_text(), timeout=20)
    left = psutil.Process(int(pid.read_text()))
    try:
        if stopped:
            assert await executor.cancel(job) is True
        await executor.wait_for(job)
        if stopped:
            await wait_until(lambda: not _runs(left), timeout=10)
        else:
            assert _runs(left)
    finally:
        if _runs(left):
            left.kill()


def _runs(process: psutil.Process) -> bool:
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


@pytest.fixture
def typed():
    """What stands in KT's own input, which stays open: the keys of a person."""
    read, write = os.pipe()
    kept = os.dup(0)
    os.dup2(read, 0)
    os.write(write, b"typed")
    yield lambda: os.read(read, 5)
    os.dup2(kept, 0)
    for end in (read, write, kept):
        os.close(end)


# How rg decides to search its input and not the folder.
SEARCHED = """
import os, stat, sys
kind = os.fstat(0).st_mode
print(stat.S_ISREG(kind) or stat.S_ISFIFO(kind), repr(sys.stdin.read()))
"""


@pytest.mark.parametrize("name", ["bash", "python"])
async def test_a_command_reads_nothing_and_leaves_the_input_of_kt(
    tmp_path, typed, name
):
    if name == "bash" and bash_module._resolve_shell_executable("sh") is None:
        pytest.skip("POSIX shell is unavailable")
    (tmp_path / "look.py").write_text(SEARCHED, encoding="utf-8")
    python = Path(sys.executable).as_posix()
    call = {"command": f"'{python}' look.py", "type": "sh", "code": SEARCHED}
    executor = Executor()
    executor._working_dir = tmp_path
    executor.register_tool(ShellTool(ToolConfig(timeout=20)))
    executor.register_tool(PythonTool(ToolConfig(timeout=20)))
    result = await executor.wait_for(await executor.submit(name, call))
    assert (result.error, result.output.strip()) == (None, "False ''")
    assert typed() == b"typed"


@pytest.mark.skipif(
    bash_module._resolve_shell_executable("sh") is None,
    reason="POSIX shell is unavailable",
)
@pytest.mark.parametrize(
    ("command", "told"),
    [
        ("cat", True),
        ("grep word", True),
        (f"'{PYTHON}'", True),
        ("printf 'name? '; read name", True),
        ("printf 'done\\n'; read name", False),
        ("mkdir new", False),
        ("echo pear | grep apple", False),
    ],
)
async def test_a_command_that_waits_for_input_ends_and_its_result_tells_why(
    tmp_path, typed, command, told
):
    executor = Executor()
    executor._working_dir = tmp_path
    executor.register_tool(ShellTool(ToolConfig(timeout=20)))
    job = await executor.submit("bash", {"command": command, "type": "sh"})
    result = await executor.wait_for(job)
    assert result.exit_code != -1
    assert ("no input" in result.output) is told


@pytest.fixture
def shell(tmp_path, monkeypatch):
    """Runs commands in a shell; ``files`` are those that caught their output."""
    if bash_module._resolve_shell_executable("sh") is None:
        pytest.skip("POSIX shell is unavailable")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    executor = Executor()
    executor._working_dir = tmp_path

    async def start(command, **config):
        executor.register_tool(ShellTool(ToolConfig(**{"timeout": 60, **config})))
        return await executor.submit("bash", {"command": command, "type": "sh"})

    return SimpleNamespace(
        start=start,
        executor=executor,
        files=lambda: list(tmp_path.glob("kohakuterrarium-output-*/*")),
    )


@pytest.mark.parametrize(
    ("command", "config", "output", "error"),
    [
        ("printf success", {}, "success", None),
        ("printf failure; exit 7", {}, "failure", "Command exited with code 7"),
        ("printf waiting; sleep 60", {"timeout": 1}, "waiting", "timed out after 1s"),
    ],
)
async def test_a_file_that_was_read_whole_goes(shell, command, config, output, error):
    result = await shell.executor.wait_for(await shell.start(command, **config))
    assert result.output == output and (error or "None") in str(result.error)
    assert "raw_output_path" not in result.metadata and shell.files() == []


@pytest.mark.parametrize("asleep, tells", [(0, False), (3600, True)])
def test_a_limit_met_while_the_computer_slept_says_so(asleep, tells):
    began = time.monotonic() - 20 - asleep
    assert ("slept" in bash_module.timed_out("Command", 20, began)) is tells


async def test_a_file_that_was_shown_in_part_stays(shell):
    job = await shell.start("printf 1234567890", max_output=5)
    result = await shell.executor.wait_for(job)
    (file,) = shell.files()
    assert result.metadata["truncated"] is True
    assert result.metadata["raw_output_path"] == str(file)
    assert file.read_text(encoding="utf-8") == "1234567890"


@pytest.mark.parametrize("rest", ["sleep 60", "sleep 60 & sleep 60"])
async def test_output_is_readable_while_it_runs_and_after_a_stop(shell, rest):
    executor = shell.executor
    job = await shell.start(f"echo first; {rest}")
    await wait_until(lambda: job_output(executor.job_store, job)["text"], timeout=20)
    seen = job_output(executor.job_store, job)
    assert (seen["text"], seen["live"], seen["running"]) == ("first\n", True, True)

    assert await executor.cancel(job) is True
    await executor.wait_for(job)
    stopped = job_output(executor.job_store, job)
    assert (stopped["text"], stopped["state"]) == ("first\n", "cancelled")

    def discarded() -> bool:
        executor.job_store.discard_outputs()
        return not shell.files()

    # Windows keeps the file as long as anything the command started runs.
    await wait_until(discarded, what="the output file to be deleted", timeout=10)


async def test_a_silent_command_that_is_stopped_leaves_no_file(shell, tmp_path):
    job = await shell.start(": > begun; sleep 60")
    await wait_until((tmp_path / "begun").exists, timeout=20)
    assert len(shell.files()) == 1
    assert await shell.executor.cancel(job) is True
    await shell.executor.wait_for(job)
    assert shell.files() == []


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        (FileNotFoundError, "Shell not found: "),
        (PermissionError, "Permission denied"),
    ],
)
async def test_a_shell_that_does_not_start_leaves_no_file(
    shell, monkeypatch, problem, error
):
    async def fail(*_args, **_kwargs):
        raise problem

    monkeypatch.setattr(bash_module, "start_process_tree", fail)
    result = await shell.executor.wait_for(await shell.start("echo"))
    assert error in result.error and shell.files() == []


async def test_a_sandboxed_command_names_no_file(tmp_path):
    class Runner:
        async def run_subprocess_exec(self, *_args, **_kwargs):
            return {"stdout": b"all at once", "stderr": b"", "returncode": 0}

    named = []
    context = ToolContext(
        agent_name="a",
        session=None,
        working_dir=tmp_path,
        runtime_services={"subprocess_runner": Runner()},
        report_output_file=named.append,
    )
    result = await ShellTool()._execute({"command": "x"}, context=context)
    assert result.output == "all at once" and named == []
