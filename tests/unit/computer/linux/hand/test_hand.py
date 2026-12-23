"""The parts of the program beside a Linux screen that need no screen."""

import sys
import threading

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


@pytest.mark.skipif(sys.platform == "win32", reason="the desktop is a Linux one")
def test_a_script_is_ended_when_its_time_is_over():
    stop = threading.Event()
    assert run_script("python", "print(6*7)", 10, stop) == {
        "exit": 0,
        "text": "42",
        "cut": False,
    }
    assert run_script("bash", "echo a; sleep 30", 0.5, stop)["exit"] is None
