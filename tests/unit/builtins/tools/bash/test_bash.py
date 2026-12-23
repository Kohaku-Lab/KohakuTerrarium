"""Unit tests for Bash output-file lifecycle behavior."""

import asyncio

import pytest

from kohakuterrarium.builtins.tools.bash import bash as bash_module
from kohakuterrarium.builtins.tools.bash.bash import ShellTool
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
    async def test_complete_timeout_output_is_removed(self, tmp_path, monkeypatch):
        paths = _capture_output_files(monkeypatch, tmp_path)
        command = "printf waiting; while :; do :; done"
        spawn = asyncio.create_subprocess_exec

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

        monkeypatch.setattr(asyncio, "create_subprocess_exec", start_ready)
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
    async def test_output_is_readable_while_it_runs_and_after_a_stop(self, tmp_path):
        executor = Executor()
        executor._working_dir = tmp_path
        executor.register_tool(ShellTool(ToolConfig(timeout=60)))
        job = await executor.submit(
            "bash", {"command": "echo first; sleep 60", "type": "sh"}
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

        # Windows keeps the file while the stopped command's children end.
        await wait_until(discarded, what="the output file to be deleted")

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
        monkeypatch.setattr(
            bash_module.asyncio, "create_subprocess_exec", _create_subprocess
        )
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
        monkeypatch.setattr(
            bash_module.asyncio, "create_subprocess_exec", _create_subprocess
        )
        monkeypatch.setattr(bash_module, "_create_output_file", _create_output_file)

        result = await ShellTool()._execute({"command": "echo", "type": "sh"})

        assert result.error == expected_error
        assert output_path.exists() is False
