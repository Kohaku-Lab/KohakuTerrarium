"""The key line: what it offers where, and that it fits."""

import inspect
import re
from pathlib import Path

import pytest
from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.keys import table
from kohakuterrarium.builtins.ktui.keys.line import key_line
from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.ui import controls

ENDS = "ctrl+k go to…   F1 keys"
WORK = {"page": "work", "opened": True}
GRAPH = {"page": "graph", "opened": True}


def _line(width=200, **state):
    if "can" in state:
        state["can"] = frozenset(state["can"].split())
    return "|".join(key_line(KeyState(**state), width))


@pytest.mark.parametrize(
    "state, line",
    [
        ({"chats": 1}, f"/ commands   @ files|{ENDS}"),
        ({"chats": 3}, f"alt+↑↓ switch chat   / commands   @ files|{ENDS}"),
        ({"draft": True, "chats": 3}, "enter send   shift+enter new line|esc clear"),
        ({"dialog": True, "block": "text"}, "|esc close"),
        ({"dialog": True, "waiting": 2, **GRAPH}, "|esc close"),
        ({"form": True, "waiting": 2}, "tab next field   ←→ change|esc cancel"),
        (
            {"picking": True, "covered": True, "chats": 3, "waiting": 1},
            "↑↓ pick   enter open|esc close",
        ),
        (
            {"picking": True, "draft": True, "working": "coder"},
            "tab fill in   ↑↓ pick   enter run|esc close",
        ),
        ({"picking": True, "covered": True, **GRAPH}, "↑↓ pick   enter open|esc close"),
    ],
)
def test_the_whole_line(state, line):
    assert _line(**state) == line


@pytest.mark.parametrize(
    "state, starts",
    [
        ({"block": "slider", "waiting": 1}, "F2 answer"),
        ({"chats": 3, "waiting": 1, **GRAPH}, "F2 answer   ↑↓ pick   enter open"),
        (
            {"can": "stop background scroll chat", **WORK},
            "↑↓ pick   s stop   b to background   o its chat",
        ),
        (
            {"can": "menu pause edit", **WORK},
            "↑↓ pick   enter actions   p pause   e edit",
        ),
        ({"can": "stop", **GRAPH}, "t stop   ↑↓ pick"),
        ({"can": "start", **GRAPH}, "t start   ↑↓ pick"),
    ],
)
def test_what_the_line_begins_with(state, starts):
    assert _line(**state).startswith(starts)


def test_stopping_is_offered_only_where_it_works():
    assert "esc esc stop" in _line(working="coder")
    assert "ctrl+s send now" in _line(working="coder", queued=1)
    assert "send now" not in _line(working="coder") + _line(queued=1)
    assert "enter queue   ctrl+s send now" in _line(draft=True, working="coder")
    for elsewhere in (GRAPH, {"opened": True}, {"dialog": True}, {"editing": True}):
        assert "stop" not in _line(working="coder", **elsewhere), elsewhere
    assert "stop" not in _line(draft=True, working="coder") + _line()
    assert "stop" not in _line(can="stop", dialog=True, **WORK)


@pytest.mark.parametrize("kind", table.BLOCK)
def test_a_block_with_the_keys_names_them(kind):
    line = _line(block=kind, chats=3, working="coder", draft=True)
    assert line.startswith("tab next   ↑↓ ") and line.endswith(f"|esc leave   {ENDS}")
    for word in table.BLOCK[kind].values():
        assert f" {word}   " in line.replace("|", "   ")
    for elsewhere in ("stop", "clear", "send", "switch chat", "commands"):
        assert elsewhere not in line, elsewhere


def test_every_control_a_block_draws_has_words():
    drawn = set(controls.CONTROLS.values()) - {"date"}
    assert drawn <= table.BLOCK.keys()
    for file in Path(controls.__file__).parent.glob("*.py"):
        drawn |= set(re.findall(r'[, ]"(\w+)"\)$', file.read_text("utf-8"), re.M))
    assert table.BLOCK.keys() - drawn <= {"button", "quiz", "quiz_row"}


@pytest.mark.parametrize("page", ["graph", "work", "debug", "settings"])
def test_a_page_names_no_key_of_another_page_and_none_twice(page):
    every = frozenset(re.findall(r'_can\("(\w+)"', inspect.getsource(table)))
    assert len(every) > 10
    left = key_line(KeyState(page=page, opened=True, can=every), 1000)[0].split("   ")
    letters = [entry.split()[0] for entry in left if len(entry.split()[0]) == 1]
    assert len(letters) == len(set(letters)) and letters
    assert set(letters) <= table.page_bindings(page).keys()


def test_it_shows_whole_entries_and_keeps_the_way_back():
    state = KeyState(page="settings", opened=True, waiting=2)
    whole, _ = key_line(state, 500)
    for width in range(30, 140):
        left, right = key_line(state, width)
        assert right.startswith("esc back") and cell_len(right) <= width // 2
        assert cell_len(left) + cell_len(right) < width
        assert whole.startswith(left)
        assert whole[len(left) :][:3] in ("", "   "), "no entry is cut"
