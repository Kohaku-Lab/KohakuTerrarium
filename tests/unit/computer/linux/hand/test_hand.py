"""The parts of the program beside a Linux screen that need no screen."""

import os
import signal
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("Xlib")

from kohakuterrarium.computer.linux.hand import keys
from kohakuterrarium.computer.linux.hand.eyes import read_lines
from kohakuterrarium.computer.linux.hand.scripts import run_script


@pytest.mark.parametrize(
    ("combo", "parts"),
    [
        ("ctrl+shift+s", ["ctrl", "shift", "s"]),
        (" ctrl + a ", ["ctrl", "a"]),
        ("+", ["+"]),
        ("ctrl++", ["ctrl", "+"]),
        ("", []),
    ],
)
def test_a_combination_falls_into_its_keys(combo, parts):
    assert keys.split(combo) == parts


@pytest.mark.parametrize(
    ("name", "same_as"),
    [("Enter", "return"), ("CTRL", "control"), ("f5", "F5"), ("PageUp", "page_up")],
)
def test_names_are_read_in_any_spelling(name, same_as):
    assert keys.keysym(name) == keys.keysym(same_as) != 0


def test_characters_have_their_own_keysyms():
    assert keys.keysym("a") == ord("a")
    assert keys.keysym("琥") == 0x01000000 | ord("琥")
    assert keys.keysym("nokey") == 0


def test_words_of_a_line_are_joined_with_the_box_around_them():
    head = "block_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    table = head + (
        "1\t1\t1\t20\t40\t40\t20\t96\tSave\n"
        '1\t1\t1\t70\t44\t30\t20\t91\t"as\n'
        "1\t1\t2\t20\t90\t40\t20\t12\tnoise\n"
        "1\t1\t0\t0\t0\t400\t400\t-1\t\n"
    )
    (line,) = read_lines(table, 100, 200)
    assert line["text"] == 'Save "as'
    # tesseract reads the picture at twice its size
    assert (line["x"], line["y"]) == (110, 220)
    assert (line["width"], line["height"]) == (40, 12)
    save, rest = line["parts"]
    assert save == {"text": "Save", "x": 110, "y": 220, "width": 20, "height": 10}
    assert (rest["text"], rest["x"], rest["y"]) == ('"as', 135, 222)


ON_LINUX = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="uses /proc")
# A program that writes to a pipe, one that is detached, and a helper of the script.
OPENS = """
cd {folder}
sh -c 'echo $$ > program; while :; do echo here; sleep 0.05; done' 2>&1 | tee said &
setsid sh -c 'echo $$ > apart; exec sleep 60' &
sh -c 'echo $$ > helper; exec sleep 60' &
wait
"""


def _lives(process: int) -> bool:
    try:
        return b") Z " not in Path(f"/proc/{process}/stat").read_bytes()
    except OSError:
        return False


@pytest.fixture
def started(tmp_path):
    """The number a program wrote into a file of its name; all of them end at last."""
    yield lambda name: int((tmp_path / name).read_text())
    for name in ("program", "apart", "helper"):
        if (tmp_path / name).exists() and _lives(int((tmp_path / name).read_text())):
            os.kill(int((tmp_path / name).read_text()), signal.SIGKILL)


@ON_LINUX
def test_a_script_without_an_end_is_ended_and_its_programs_stay(tmp_path, started):
    stop = threading.Event()
    done = run_script("python", "print(6*7)", 10, stop, set)
    assert done == {"exit": 0, "text": "42", "cut": False}

    code = OPENS.format(folder=tmp_path)
    ended = run_script("bash", code, 1, stop, lambda: {started("program")})
    assert ended["exit"] is None
    size = (tmp_path / "said").stat().st_size
    time.sleep(0.3)
    assert (tmp_path / "said").stat().st_size > size
    lives = [_lives(started(name)) for name in ("program", "apart", "helper")]
    assert lives == [True, True, False]


@ON_LINUX
@pytest.mark.parametrize("has_window", [True, False])
def test_a_script_that_is_nothing_but_a_program(tmp_path, started, has_window):
    code = f"exec sh -c 'echo $$ > {tmp_path}/program; exec sleep 60'"
    windows = lambda: {started("program")} if has_window else set()  # noqa: E731
    run_script("bash", code, 0.5, threading.Event(), windows)
    assert _lives(started("program")) == has_window
