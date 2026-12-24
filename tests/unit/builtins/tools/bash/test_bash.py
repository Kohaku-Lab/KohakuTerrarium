"""Unit tests for Bash output-file lifecycle behavior."""

import asyncio
import os
import sys
import time
from pathlib import Path

import psutil
import pytest

from kohakuterrarium.builtins.tools.bash import bash as bash_module
from kohakuterrarium.builtins.tools.bash.bash import ShellTool
from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.output import job_output
from kohakuterrarium.modules.tool.base import ToolConfig, ToolContext
from tests.helpers.waiting import wait_until


def _capture_output_files(monkeypatch, tmp_path):
    paths = []

    def _create_output_file():
        path = tmp_path / f"bash_{len(paths)}.log"
        paths.append(path)
        return path, path.open("w+b")

    monkeypatch.setattr(bash_module, "_create_output_file", _create_output_file)
    return paths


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
import time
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


class TestBashOutputFileLifecycle:
    @pytest.mark.skipif(
        bash_module._resolve_shell_executable("sh") is None,
        reason="POSIX shell is unavailable",
    )
    @pytest.mark.parametrize(
        ("command", "expected_output", "expected_error"),
        [
            ("printf success", "success", None),
            ("printf failure; exit 7", "failure", "Command exited with code 7"),
        ],
    )
    async def test_complete_outputs_are_removed_after_normalization(
        self, tmp_path, monkeypatch, command, expected_output, expected_error
    ):
        paths = _capture_output_files(monkeypatch, tmp_path)
        executor = Executor()
        executor._working_dir = tmp_path
        executor.register_tool(ShellTool(ToolConfig(timeout=1, max_output=1024)))

        result = await executor.wait_for(
            await executor.submit("bash", {"command": command, "type": "sh"})
        )

        assert result.output == expected_output
        assert result.error == expected_error
        assert "raw_output_path" not in result.metadata
        assert len(paths) == 1
        assert paths[0].exists() is False

    @pytest.mark.skipif(
        bash_module._resolve_shell_executable("sh") is None,
        reason="POSIX shell is unavailable",
    )
    @pytest.mark.parametrize("asleep, tells", [(0, False), (3600, True)])
    def test_a_limit_met_while_the_computer_slept_says_so(self, asleep, tells):
        began = time.monotonic() - 20 - asleep
        assert ("slept" in bash_module.timed_out("Command", 20, began)) is tells

    async def test_complete_timeout_output_is_removed(self, tmp_path, monkeypatch):
        paths = _capture_output_files(monkeypatch, tmp_path)
        command = "printf waiting; while :; do :; done"
        spawn = bash_module.start_process_tree

        async def marker_written(process):
            while paths[0].read_bytes() != b"waiting":
                assert process.returncode is None, "Shell exited before its marker"
                await asyncio.sleep(0.01)

        async def start_ready(*args, **kwargs):
            process = await spawn(*args, **kwargs)
            if args[-1] == command:
                try:
                    await asyncio.wait_for(marker_written(process), timeout=5)
                except BaseException:
                    await bash_module.terminate_process_tree(process)
                    raise
            return process

        monkeypatch.setattr(bash_module, "start_process_tree", start_ready)
        executor = Executor()
        executor._working_dir = tmp_path
        executor.register_tool(ShellTool(ToolConfig(timeout=0.05, max_output=1024)))

        result = await executor.wait_for(
            await executor.submit("bash", {"command": command, "type": "sh"})
        )

        assert result.output == "waiting"
        assert "timed out" in result.error
        assert "raw_output_path" not in result.metadata
        assert len(paths) == 1
        assert paths[0].exists() is False

    @pytest.mark.skipif(
        bash_module._resolve_shell_executable("sh") is None,
        reason="POSIX shell is unavailable",
    )
    async def test_truncated_output_file_is_retained(self, tmp_path, monkeypatch):
        paths = _capture_output_files(monkeypatch, tmp_path)
        executor = Executor()
        executor._working_dir = tmp_path
        executor.register_tool(ShellTool(ToolConfig(timeout=1, max_output=5)))

        result = await executor.wait_for(
            await executor.submit(
                "bash", {"command": "printf 1234567890", "type": "sh"}
            )
        )

        assert result.metadata["truncated"] is True
        assert result.metadata["raw_output_path"] == str(paths[0])
        assert paths[0].read_text(encoding="utf-8") == "1234567890"
        paths[0].unlink()

    @pytest.mark.skipif(
        bash_module._resolve_shell_executable("sh") is None,
        reason="POSIX shell is unavailable",
    )
    @pytest.mark.parametrize("rest", ["sleep 60", "sleep 60 & sleep 60"])
    async def test_output_is_readable_while_it_runs_and_after_a_stop(
        self, tmp_path, rest
    ):
        executor = Executor()
        executor._working_dir = tmp_path
        executor.register_tool(ShellTool(ToolConfig(timeout=60)))
        job = await executor.submit(
            "bash", {"command": f"echo first; {rest}", "type": "sh"}
        )

        async with asyncio.timeout(20):
            while not (seen := job_output(executor.job_store, job))["text"]:
                await asyncio.sleep(0.05)
        assert (seen["text"], seen["live"], seen["running"]) == ("first\n", True, True)

        assert await executor.cancel(job) is True
        await executor.wait_for(job)
        stopped = job_output(executor.job_store, job)
        assert (stopped["text"], stopped["state"]) == ("first\n", "cancelled")
        kept = executor.job_store.get_status(job).output_file

        def discarded() -> bool:
            executor.job_store.discard_outputs()
            return not kept.exists()

        # Windows keeps the file as long as anything the command started runs.
        await wait_until(discarded, what="the output file to be deleted", timeout=10)

    async def test_a_sandboxed_command_names_no_file(self, tmp_path):
        class _Runner:
            async def run_subprocess_exec(self, *_args, **_kwargs):
                return {"stdout": b"all at once", "stderr": b"", "returncode": 0}

        named = []
        context = ToolContext(
            agent_name="a",
            session=None,
            working_dir=tmp_path,
            runtime_services={"subprocess_runner": _Runner()},
            report_output_file=named.append,
        )
        result = await ShellTool()._execute({"command": "x"}, context=context)
        assert result.output == "all at once"
        assert named == []

    async def test_cancellation_removes_output_file(self, tmp_path, monkeypatch):
        output_path = tmp_path / "bash.log"
        process_started = asyncio.Event()
        process_terminated = asyncio.Event()

        class _FakeProcess:
            returncode = None

            async def wait(self):
                process_started.set()
                await asyncio.Event().wait()

        process = _FakeProcess()

        async def _create_subprocess(*_args, **_kwargs):
            return process

        async def _terminate(candidate):
            assert candidate is process
            process_terminated.set()

        def _create_output_file():
            return output_path, output_path.open("w+b")

        monkeypatch.setattr(
            bash_module, "_resolve_shell_executable", lambda _shell: "/fake/sh"
        )
        monkeypatch.setattr(bash_module, "start_process_tree", _create_subprocess)
        monkeypatch.setattr(bash_module, "terminate_process_tree", _terminate)
        monkeypatch.setattr(bash_module, "_create_output_file", _create_output_file)

        task = asyncio.create_task(
            ShellTool()._execute({"command": "long-running", "type": "sh"})
        )
        await asyncio.wait_for(process_started.wait(), timeout=1.0)
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
        assert process_terminated.is_set()
        assert output_path.exists() is False

    @pytest.mark.parametrize(
        ("spawn_error", "expected_error"),
        [
            (FileNotFoundError, "Shell not found: /fake/sh"),
            (PermissionError, "Permission denied"),
        ],
    )
    async def test_spawn_failure_removes_output_file(
        self, tmp_path, monkeypatch, spawn_error, expected_error
    ):
        output_path = tmp_path / "bash.log"

        async def _create_subprocess(*_args, **_kwargs):
            raise spawn_error

        def _create_output_file():
            return output_path, output_path.open("w+b")

        monkeypatch.setattr(
            bash_module, "_resolve_shell_executable", lambda _shell: "/fake/sh"
        )
        monkeypatch.setattr(bash_module, "start_process_tree", _create_subprocess)
        monkeypatch.setattr(bash_module, "_create_output_file", _create_output_file)

        result = await ShellTool()._execute({"command": "echo", "type": "sh"})

        assert result.error == expected_error
        assert output_path.exists() is False
