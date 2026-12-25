"""Which of some processes have a window of their own, on every desktop."""

import os
import re
import socket
import struct
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

from kohakuterrarium.computer.windows.hand.programs.programs import Programs

# The Python of macOS is an application too, also without a window.
_APPLICATION = re.compile(r"/(?!Python\.app)[^/]+\.app/Contents/MacOS/")
_DISPLAY = re.compile(rb"(^|/)(X\d+|wayland-\d+)$")

# The kernel's list of connections, <linux/sock_diag.h> and <linux/unix_diag.h>.
_SOCK_DIAG = 4
_BY_FAMILY = 20
_REQUEST_ALL = 0x301
_ANY_STATE = 0xFFFFFFFF
_SHOW_NAME_AND_PEER = 0x1 | 0x4
_HEADER, _FOUND, _ATTRIBUTE = "=IHHII", "=BBBBI8x", "=HH"
_NAME, _PEER = 0, 2


def with_window(processes: Iterable[int]) -> set[int]:
    """Those of ``processes`` with a window; on Linux those at an X or Wayland display."""
    if sys.platform == "win32":
        programs = Programs()
        shown = set(programs.windows()) - {programs.own_console()}
        return {programs.process_of(window) for window in shown} & set(processes)
    if sys.platform == "darwin":
        return _applications() & set(processes)
    at_display = {f"socket:[{number}]" for number in _at_a_display()}
    return {one for one in processes if not at_display.isdisjoint(_open_files(one))}


def _applications() -> set[int]:
    listed = subprocess.run(
        ["ps", "-A", "-o", "pid=,comm="],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    ).stdout.decode(errors="replace")
    lines = (line.split(None, 1) for line in listed.splitlines())
    return {int(pid) for pid, *path in lines if path and _APPLICATION.search(path[0])}


def _open_files(process: int) -> Iterator[str]:
    try:
        for file in Path(f"/proc/{process}/fd").iterdir():
            yield os.readlink(file)
    except OSError:
        return


def _at_a_display() -> set[int]:
    """The numbers of the connections to a display; none when Linux does not tell."""
    try:
        return {
            struct.unpack("=I", about[_PEER])[0]
            for about in _connections()
            if _PEER in about and _DISPLAY.search(about.get(_NAME, b"").rstrip(b"\0"))
        }
    except (OSError, struct.error):
        return set()


def _connections() -> Iterator[dict[int, bytes]]:
    """What is known of each local connection: attributes by their number."""
    ask = struct.pack(
        "=BBHIII8x", socket.AF_UNIX, 0, 0, _ANY_STATE, 0, _SHOW_NAME_AND_PEER
    )
    head = struct.calcsize(_HEADER)
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, _SOCK_DIAG) as kernel:
        size = head + len(ask)
        kernel.send(struct.pack(_HEADER, size, _BY_FAMILY, _REQUEST_ALL, 1, 0) + ask)
        while True:
            answer = kernel.recv(1 << 16)
            while answer:
                size, kind, *_ = struct.unpack_from(_HEADER, answer)
                if kind != _BY_FAMILY:
                    return
                yield dict(_attributes(answer[head + struct.calcsize(_FOUND) : size]))
                answer = answer[_even(size) :]


def _attributes(data: bytes) -> Iterator[tuple[int, bytes]]:
    head = struct.calcsize(_ATTRIBUTE)
    while len(data) >= head:
        size, kind = struct.unpack_from(_ATTRIBUTE, data)
        yield kind, data[head:size]
        data = data[_even(size) :]


def _even(size: int) -> int:
    return size + 3 & ~3
