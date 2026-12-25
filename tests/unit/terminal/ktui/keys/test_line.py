"""The key line: what it offers where, and that it fits."""

import re
from pathlib import Path

import pytest
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.keys import table
from kohakuterrarium.terminal.ktui.keys.state import KeyState
from kohakuterrarium.terminal.ktui.ui import controls

from tests.unit.terminal.ktui.keys.screen import Screen

ENDS = "ctrl+k go to…   F1 keys"
WORK = {"page": "work", "opened": True}
GRAPH = {"page": "graph", "opened": True}


@pytest.fixture(scope="module")
def line():
    with Screen() as screen:

        def says(width=200, **state) -> str:
            if "can" in state:
                state["can"] = frozenset(state["can"].split())
            return "|".join(screen.line(KeyState(**state), width))

        yield says


@pytest.mark.parametrize(
    "state, whole",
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
def test_the_whole_line(line, state, whole):
    assert line(**state) == whole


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
def test_what_the_line_begins_with(line, state, starts):
    assert line(**state).startswith(starts)


def test_stopping_is_offered_only_where_it_works(line):
    assert "esc esc stop" in line(working="coder")
    assert "ctrl+s send now" in line(working="coder", queued=1)
    assert "send now" not in line(working="coder") + line(queued=1)
    assert "enter queue   ctrl+s send now" in line(draft=True, working="coder")
    for elsewhere in (GRAPH, {"opened": True}, {"dialog": True}, {"editing": True}):
        assert "stop" not in line(working="coder", **elsewhere), elsewhere
    assert "stop" not in line(draft=True, working="coder") + line()
    assert "stop" not in line(can="stop", dialog=True, **WORK)


@pytest.mark.parametrize("kind", table.BLOCK)
def test_a_block_with_the_keys_names_them(line, kind):
    said = line(block=kind, chats=3, working="coder", draft=True)
    assert said.startswith("tab next   ↑↓ ") and said.endswith(f"|esc leave   {ENDS}")
    for word in table.BLOCK[kind].values():
        assert f" {word}   " in said.replace("|", "   ")
    for elsewhere in ("stop", "clear", "send", "switch chat", "commands"):
        assert elsewhere not in said, elsewhere


def test_every_control_a_block_draws_has_words():
    drawn = set(controls.CONTROLS.values()) - {"date"}
    assert drawn <= table.BLOCK.keys()
    for file in Path(controls.__file__).parent.glob("*.py"):
        drawn |= set(re.findall(r'[, ]"(\w+)"\)$', file.read_text("utf-8"), re.M))
    assert table.BLOCK.keys() - drawn <= {"button", "quiz", "quiz_row"}


@pytest.mark.parametrize("page", ["graph", "work", "debug", "settings"])
def test_a_page_names_no_key_of_another_page_and_none_twice(line, page):
    every = {n.removeprefix("can_") for n in table.NAMES if n.startswith("can_")}
    assert len(every) > 10
    said = line(400, page=page, opened=True, can=" ".join(every)).partition("|")[0]
    entries = [entry.split()[0] for entry in said.split("   ")]
    letters = [key for key in entries if len(key) == 1]
    assert len(letters) == len(set(letters)) and letters
    own = {c for key in table.KEYS if key.page == page for c, _ in key.binds}
    assert set(letters) <= own


def test_it_shows_whole_entries_and_keeps_the_way_back(line):
    state = {"page": "settings", "opened": True, "waiting": 2}
    whole = line(400, **state).partition("|")[0].split("   ")
    for width in range(40, 140, 7):
        left, _, right = line(width, **state).partition("|")
        assert right.startswith("esc back") and cell_len(right) <= width // 2
        assert [e for e in left.split("   ") if e not in whole] == [], "one is cut"


def test_inline_names_what_full_screen_shows_beside_the_chat():
    with Screen(inline=True) as screen:
        left, right = screen.line(KeyState(fullscreen=False, active=1), 200)
    assert "full screen" in left and "what is running" in left and right == ENDS
