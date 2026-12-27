"""How commands start without a window and end with all they started."""

import asyncio
import contextlib
import os
import shutil
import signal
import socket
import subprocess
import sys

import psutil
import pytest

from kohakuterrarium.builtins.tools.subprocess import shell_utils
from tests.helpers.waiting import wait_until_sync

SLEEP = "import time; time.sleep(60)"
# Starts a program and says its id; with "leave" it ends then, else it goes on too.
# The program has a session of its own where there are such.
COMMAND = f"""
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", {SLEEP!r}], start_new_session=True)
print(child.pid, flush=True)
time.sleep(0 if sys.argv[1] == "leave" else 60)
"""
# As KT does: one command has ended and left a program, a program that is to leave
# nothing has ended and left one, and one command runs. Then it hangs.
STARTER = f"""
import asyncio, subprocess, sys, time
from kohakuterrarium.builtins.tools.subprocess.shell_utils import start_process_tree

async def main():
    kept, options = [], {{"stdout": subprocess.PIPE}}
    for what, whole in (("leave", False), ("leave", True), ("stay", False)):
        process = await start_process_tree(sys.executable, "-c", {COMMAND!r}, what, leaves_nothing=whole, **options)
        print(int(await process.stdout.readline()), flush=True)
        kept.append(process)
        if what == "leave":
            while process.returncode is None:
                await asyncio.sleep(0.05)
    print(process.pid, flush=True)
    await asyncio.sleep(0.5)
    print("ready", flush=True)
    time.sleep(60)

asyncio.run(main())
"""


@pytest.mark.skipif(sys.platform != "win32", reason="the consoles of Windows")
def test_a_command_opens_no_window():
    flags = shell_utils.windows_process_kwargs()["creationflags"]
    assert flags & subprocess.CREATE_NO_WINDOW


def _runs(process: psutil.Process) -> bool:
    try:
        return process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def test_what_runs_when_kt_is_ended_by_force_ends_too_but_not_what_was_left():
    kt = subprocess.Popen(
        [sys.executable, "-c", STARTER], stdout=subprocess.PIPE, text=True
    )
    pids = [int(kt.stdout.readline()) for _ in range(4)]
    left, unwanted, child, command = every = [psutil.Process(pid) for pid in pids]
    try:
        assert kt.stdout.readline() == "ready\n"
        psutil.Process(kt.pid).kill()
        kt.wait(10)
        wait_until_sync(
            lambda: not any(map(_runs, (unwanted, child, command))),
            what="the command and what it started to end",
            timeout=15,
        )
        assert _runs(left)
    finally:
        kt.stdout.close()
        for one in every:
            with contextlib.suppress(psutil.NoSuchProcess):
                one.kill()


@pytest.mark.skipif(sys.platform == "win32", reason="process groups of POSIX")
class TestTerminateProcessTree:
    async def test_a_child_without_a_group_of_its_own_ends_too(self):
        process = await asyncio.create_subprocess_exec("/bin/sleep", "60")
        await shell_utils.terminate_process_tree(process)
        assert process.returncode == -signal.SIGTERM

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
