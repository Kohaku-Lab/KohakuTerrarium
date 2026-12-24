"""Linux: a program at a display is known by its connection, with no library for X."""

import contextlib
import socket
import subprocess
import sys

import pytest

from kohakuterrarium.builtins.tools.subprocess.with_window import with_window

AT = """
import socket, sys
display = socket.socket(socket.AF_UNIX)
display.connect(sys.argv[1])
print("there", flush=True)
sys.stdin.read()
"""


@pytest.mark.skipif(sys.platform != "linux", reason="reads the connections of Linux")
def test_who_is_connected_to_a_display_has_a_window(tmp_path):
    names = ("X7", "wayland-3", "bus")
    with contextlib.ExitStack() as after:
        numbers = []
        for name in names:
            server = after.enter_context(socket.socket(socket.AF_UNIX))
            server.bind(str(tmp_path / name))
            server.listen()
            child = subprocess.Popen(
                [sys.executable, "-c", AT, str(tmp_path / name)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
            after.callback(child.communicate)
            after.enter_context(server.accept()[0])
            assert child.stdout.readline() == b"there\n"
            numbers.append(child.pid)
        assert with_window(numbers) == set(numbers[:2])
