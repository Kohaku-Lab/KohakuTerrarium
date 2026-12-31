"""What is kept of a command that writes more than anyone reads."""

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from kohakuterrarium.builtins.tools.subprocess import newest_output
from kohakuterrarium.builtins.tools.subprocess.newest_output import (
    FILE_BYTES,
    KEPT_BYTES,
    NewestOutput,
)
from kohakuterrarium.utils.process import command_output

if sys.platform == "win32":
    import msvcrt

# Writes two rounds of numbered lines, the second once it is told to.
ROUNDS = """
import sys
sys.stdout.reconfigure(newline="\\n")
for name in ("early", "late"):
    sys.stdout.writelines(f"{name} ä {n}\\n" for n in range(400_000))
    sys.stdout.flush()
    sys.stdin.readline()
"""

# Writes short lines without a pause, each by itself.
WITHOUT_PAUSE = """
import os
for n in range(300_000):
    os.write(1, b"%d\\n" % n)
"""


def _on_disk(number: int) -> int:
    """How much space an open file takes."""
    os.fsync(number)
    if sys.platform != "win32":
        return os.fstat(number).st_blocks * 512
    about = (ctypes.c_int64 * 3)()
    ctypes.WinDLL("kernel32").GetFileInformationByHandleEx(
        *(ctypes.c_void_p(msvcrt.get_osfhandle(number)), 1),
        *(ctypes.byref(about), ctypes.sizeof(about)),
    )
    return about[0]


def test_only_the_newest_part_stays_in_the_file_and_in_memory():
    output = NewestOutput()
    size = os.dup(output.writer)
    child = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-c", ROUNDS],
        stdin=subprocess.PIPE,
        stdout=output.writer,
    )
    output.started()
    try:
        for last in ("early ä 399999\n", "late ä 399999\n"):
            while not output.since(None)[1].endswith(last):
                output.read()
            assert _on_disk(size) < FILE_BYTES + 200_000
            start, text = output.since(0)
            assert start > 0 and len(text) <= KEPT_BYTES
            numbers = [int(line.split()[-1]) for line in text.splitlines()]
            assert numbers == list(range(400_000 - len(numbers), 400_000))
            child.stdin.write(b"\n")
            child.stdin.flush()
    finally:
        os.close(size)
        child.kill()
        child.communicate()
        output.close()
    assert output.since(None)[1].endswith("late ä 399999\n"), "it can still be read"


def test_what_is_written_while_space_is_given_back_is_kept(monkeypatch):
    """Fault: elsewhere than on Windows the lines of that moment were lost."""
    monkeypatch.setattr(newest_output, "FILE_BYTES", 100_000)
    output = NewestOutput()
    child = subprocess.Popen(
        [sys.executable, "-c", WITHOUT_PAUSE], stdout=output.writer
    )
    output.started()
    seen, read_to, ended = [[]], 0, False
    try:
        while not ended:
            ended = child.poll() is not None
            output.read(ended)
            start, text = output.since(read_to)
            if start > read_to:
                # It wrote more than is kept, and the reader begins anew; where it stopped
                # a line was half written.
                seen[-1] = ["".join(seen[-1]).rpartition("\n")[0]]
                seen.append([])
            read_to = start + len(text)
            seen[-1].append(text)
    finally:
        child.kill()
        child.wait()
        output.close()
    for piece in filter(None, map("".join, seen)):
        numbers = [int(line) for line in piece.splitlines()]
        assert numbers == list(range(numbers[0], numbers[0] + len(numbers)))
    assert numbers[-1] == 299_999


@pytest.mark.skipif(
    sys.platform != "win32", reason="Git brings its programs to Windows"
)
def test_the_programs_of_git_can_write_there():
    git = shutil.which("git")
    folders = Path(git).parents if git else ()
    found = [seq for one in folders if (seq := one / "usr/bin/seq.exe").exists()]
    if not found:
        pytest.skip("Git's own programs are not here")
    output = NewestOutput()
    subprocess.run([found[0], "3"], stdout=output.writer, check=True)
    output.started()
    output.read()
    assert output.since(None) == (0, "1\n2\n3\n")
    output.close()


def test_a_line_in_the_code_page_of_windows_is_read_while_it_is_written(monkeypatch):
    """A half line waits until it is known what it is written in; UTF-8 beside it stays."""
    monkeypatch.setattr(command_output, "_CONSOLE", "cp950")
    decoder = command_output.OutputDecoder()
    line, utf8 = "Ping 的回覆\n".encode("cp950"), "完成 ✓".encode()
    assert decoder.decode(line[:7]) == "Ping "
    assert decoder.decode(line[7:]) == "的回覆\n"
    assert decoder.decode(utf8[:-1]) == "完成 "
    assert decoder.decode(utf8[-1:]) == "✓"
    assert decoder.decode("\n逾時".encode("cp950")) == "\n"
    assert decoder.decode(b"", ended=True) == "逾時"
