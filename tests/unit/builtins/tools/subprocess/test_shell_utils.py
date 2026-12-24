"""Unit tests for ``builtins/tools/subprocess/shell_utils.py``."""

import asyncio
import contextlib
import os
import shutil
import signal
import socket
import subprocess
import sys

import pytest

from kohakuterrarium.builtins.tools.subprocess import shell_utils


class TestWindowsProcessKwargs:
    def test_hides_shell_window_on_windows(self, monkeypatch):
        class FakeStartupInfo:
            def __init__(self):
                self.dwFlags = 0
                self.wShowWindow = None

        monkeypatch.setattr(shell_utils.sys, "platform", "win32")
        monkeypatch.setattr(
            shell_utils.subprocess, "STARTUPINFO", FakeStartupInfo, raising=False
        )
        monkeypatch.setattr(
            shell_utils.subprocess, "STARTF_USESHOWWINDOW", 0x01, raising=False
        )
        monkeypatch.setattr(shell_utils.subprocess, "SW_HIDE", 0, raising=False)
        monkeypatch.setattr(
            shell_utils.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False
        )
        monkeypatch.setattr(
            shell_utils.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False
        )

        kwargs = shell_utils.windows_process_kwargs()

        assert (
            kwargs["startupinfo"].dwFlags & shell_utils.subprocess.STARTF_USESHOWWINDOW
        )
        assert kwargs["startupinfo"].wShowWindow == shell_utils.subprocess.SW_HIDE
        assert kwargs["creationflags"] & shell_utils.subprocess.CREATE_NEW_PROCESS_GROUP
        assert kwargs["creationflags"] & shell_utils.subprocess.CREATE_NO_WINDOW

    def test_empty_off_windows(self, monkeypatch):
        monkeypatch.setattr(shell_utils.sys, "platform", "linux")

        assert shell_utils.windows_process_kwargs() == {}

    def test_kwargs_spawn_a_working_hidden_process(self):
        # The returned options must be directly consumable by asyncio's
        # subprocess spawn on the running platform (real spawn, no stubs).
        async def scenario() -> int:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                "pass",
                **shell_utils.windows_process_kwargs(),
            )
            return await process.wait()

        assert asyncio.run(scenario()) == 0


class TestTerminateProcessTree:
    def test_kills_a_running_child(self):
        async def scenario() -> int | None:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                "import time; time.sleep(60)",
                **shell_utils.windows_process_kwargs(),
            )
            await shell_utils.terminate_process_tree(process)
            return process.returncode

        returncode = asyncio.run(scenario())
        assert returncode is not None
        assert returncode != 0

    def test_finished_child_is_left_alone(self):
        async def scenario() -> int | None:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                "pass",
            )
            await process.wait()
            before = process.returncode
            await shell_utils.terminate_process_tree(process)
            assert process.returncode == before
            return before

        assert asyncio.run(scenario()) == 0

    @pytest.mark.skipif(
        sys.platform == "win32", reason="POSIX process-group escalation path"
    )
    def test_kills_child_process_group_on_posix(self):
        async def scenario() -> int | None:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                "import time; time.sleep(60)",
                start_new_session=True,
            )
            await shell_utils.terminate_process_tree(process)
            return process.returncode

        assert asyncio.run(scenario()) is not None

    @pytest.mark.skipif(
        sys.platform == "win32", reason="POSIX process-group escalation path"
    )
    @pytest.mark.parametrize("leader_exited", [False, True])
    async def test_escalates_when_child_outlives_session_leader(
        self, tmp_path, leader_exited
    ):
        pid_file = tmp_path / "child.pid"
        loop = asyncio.get_running_loop()
        reader, writer = socket.socketpair()
        with reader, writer:
            reader.setblocking(False)
            process = await asyncio.create_subprocess_exec(
                "/bin/sh",
                "-c",
                'trap "exit 0" TERM\n'
                '/bin/sh -c \'trap "" TERM; echo "$$" > "$1"; exec sleep 60\' sh "$1" &\n'
                "wait",
                "sh",
                str(pid_file),
                pass_fds=(writer.fileno(),),
                start_new_session=True,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            writer.close()

            async def child_pid() -> int:
                while True:
                    if pid_file.exists():
                        value = pid_file.read_text(encoding="utf-8").strip()
                        if value:
                            return int(value)
                    await asyncio.sleep(0.01)

            try:
                await asyncio.wait_for(child_pid(), timeout=5)
                if leader_exited:
                    process.terminate()
                    await asyncio.wait_for(process.wait(), timeout=5)
                    assert process.returncode == 0
                with pytest.raises(BlockingIOError):
                    reader.recv(1)
                await shell_utils.terminate_process_tree(process)
                assert process.returncode == 0
                assert (
                    await asyncio.wait_for(loop.sock_recv(reader, 1), timeout=5)
                ) == b""
            finally:
                # macOS reports EPERM for a group whose only members are zombies.
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(process.pid, signal.SIGKILL)
                await asyncio.wait_for(process.wait(), timeout=5)

    def test_non_group_child_escalates_to_direct_kill(self, monkeypatch):
        class FakeProcess:
            pid = 1234
            returncode = None
            terminated = False
            killed = False

            async def wait(self):
                return self.returncode

            def terminate(self):
                self.terminated = True

            def kill(self):
                self.killed = True
                self.returncode = -9

        process = FakeProcess()
        group_signals = []
        wait_timeouts = []

        def missing_group(pid, sig):
            assert pid == process.pid
            group_signals.append(sig)
            raise ProcessLookupError

        async def controlled_wait(awaitable, timeout):
            wait_timeouts.append(timeout)
            if len(wait_timeouts) == 1:
                awaitable.close()
                raise asyncio.TimeoutError
            return await awaitable

        monkeypatch.setattr(shell_utils.sys, "platform", "linux")
        monkeypatch.setattr(shell_utils.os, "killpg", missing_group, raising=False)
        monkeypatch.setattr(shell_utils.signal, "SIGKILL", 9, raising=False)
        monkeypatch.setattr(shell_utils.asyncio, "wait_for", controlled_wait)

        asyncio.run(shell_utils.terminate_process_tree(process))

        assert group_signals == [shell_utils.signal.SIGTERM, 9]
        assert wait_timeouts == [3, 5]
        assert process.terminated is True
        assert process.killed is True
        assert process.returncode == -9


@pytest.mark.skipif(sys.platform != "win32", reason="the consoles of Windows")
async def test_the_ssh_of_windows_does_not_wait_in_a_hidden_console(tmp_path):
    """It asks for the passphrase of a key where nobody sees it, without an end."""
    ssh_keygen = shutil.which("ssh-keygen", path=r"C:\Windows\System32\OpenSSH")
    if ssh_keygen is None:
        pytest.skip("Windows has no OpenSSH here")
    key = str(tmp_path / "key")
    make = [ssh_keygen, "-q", "-t", "ed25519", "-N", "a secret", "-f", key]
    await asyncio.to_thread(subprocess.run, make, check=True)
    process = await shell_utils.start_process_tree(
        *(ssh_keygen, "-y", "-f", key),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert await asyncio.wait_for(process.wait(), 20) != 0
    finally:
        await shell_utils.terminate_process_tree(process)
