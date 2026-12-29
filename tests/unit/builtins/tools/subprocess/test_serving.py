"""Which running command is a server that nobody uses, and may end with its run."""

import asyncio
import os
import shlex
import shutil
import sys

import pytest

from kohakuterrarium.builtins.tools.bash.windows import windows_git_bash_candidates
from kohakuterrarium.builtins.tools.subprocess.serving import only_waits
from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    start_process_tree,
    terminate_process_tree,
)

LISTEN = (
    "import socket, time; s = socket.create_server(('{host}', 0), family={family});"
)
CONNECT = "c = socket.create_connection(s.getsockname()); a = s.accept();"
READY = "print('ready', flush=True); time.sleep(60)"
IPV4 = LISTEN.format(host="127.0.0.1", family="socket.AF_INET")
IPV6 = LISTEN.format(host="::1", family="socket.AF_INET6")
# The server is a child of the command, as below ``npm run dev``.
BELOW = "import subprocess, sys; subprocess.run([sys.executable, '-c', {code!r}])"

# A test run: it has a server and a program that works, here one that takes its time.
_SLEEP = "[sys.executable, '-c', 'import time; time.sleep(60)']"
BESIDE = (
    "import subprocess, sys;"
    f"subprocess.Popen({_SLEEP}, start_new_session={{own}});"
    "subprocess.run([sys.executable, '-c', {code!r}])"
)
# A server with a helper, as a bundler has one.
HELPED = (
    f"import subprocess, sys; subprocess.Popen({_SLEEP}, start_new_session={{own}});"
)
# What the server writes goes through another program.
PIPED = (
    "import subprocess, sys;"
    "s = subprocess.Popen([sys.executable, '-c', {code!r}], stdout=subprocess.PIPE);"
    "subprocess.run(['tee'], stdin=s.stdout)"
)
# A shell that is not above the server: what started that one has ended.
_PYTHON = sys.executable.replace(os.sep, "/")
SHELL = f'("{_PYTHON}" -c {shlex.quote(IPV4 + READY)} &); {{then}}; true'
BASH = shutil.which("bash")
if sys.platform == "win32":
    BASH = next(filter(os.path.isfile, windows_git_bash_candidates()), None)
posix = pytest.mark.skipif(sys.platform == "win32", reason="sessions and tee")
shell = pytest.mark.skipif(BASH is None, reason="no bash")


@pytest.mark.parametrize(
    ("code", "waits"),
    [
        (IPV4 + READY, True),
        (IPV6 + READY, True),
        (BELOW.format(code=IPV4 + READY), True),
        # a training run or a test run that talks to its own server
        (IPV4 + CONNECT + READY, False),
        ("import time;" + READY, False),
        (BESIDE.format(code=IPV4 + READY, own=False), False),
        (BESIDE.format(code=IPV4 + READY, own=True), False),
        (HELPED.format(own=False) + IPV4 + READY, True),
        pytest.param(HELPED.format(own=True) + IPV4 + READY, False, marks=posix),
        pytest.param(PIPED.format(code=IPV4 + READY), True, marks=posix),
        pytest.param((SHELL.format(then="tail -f /dev/null"),), True, marks=shell),
        pytest.param((SHELL.format(then="sleep 60"),), False, marks=shell),
    ],
)
async def test_only_a_server_without_a_connection_or_other_work_just_waits(code, waits):
    program, line = (BASH, *code) if isinstance(code, tuple) else (sys.executable, code)
    process = await start_process_tree(
        program, "-c", line, stdout=asyncio.subprocess.PIPE
    )
    try:
        line = await asyncio.wait_for(process.stdout.readline(), 30)
        assert line.strip() == b"ready"
        # The program beside the server may still be on its way when that one is ready.
        async with asyncio.timeout(20):
            while await asyncio.to_thread(only_waits, process) is not waits:
                await asyncio.sleep(0.05)
    finally:
        await terminate_process_tree(process)
    assert not only_waits(process)
