"""Which running command is a server that nobody uses, and may end with its run."""

import asyncio
import sys

import pytest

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


@pytest.mark.parametrize(
    ("code", "waits"),
    [
        (IPV4 + READY, True),
        (IPV6 + READY, True),
        (BELOW.format(code=IPV4 + READY), True),
        # a training run or a test run that talks to its own server
        (IPV4 + CONNECT + READY, False),
        ("import time;" + READY, False),
    ],
)
async def test_only_a_server_without_a_connection_just_waits(code, waits):
    process = await start_process_tree(
        sys.executable, "-c", code, stdout=asyncio.subprocess.PIPE
    )
    try:
        line = await asyncio.wait_for(process.stdout.readline(), 30)
        assert line.strip() == b"ready"
        assert await asyncio.to_thread(only_waits, process) is waits
    finally:
        await terminate_process_tree(process)
    assert not only_waits(process)
