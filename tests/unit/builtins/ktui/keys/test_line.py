"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.keys.line`."""

import inspect
import re
from pathlib import Path

import pytest
from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.keys import table
from kohakuterrarium.builtins.ktui.keys.line import key_line
from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.ui import controls


def _line(width=200, **state):
    return "|".join(key_line(KeyState(**state), width))


def test_an_empty_input_offers_what_can_start_there():
    line = _line(chats=3)
    ends = "ctrl+k go to…   F1 keys"
    assert line == f"alt+↑↓ switch chat   / commands   @ files|{ends}"
    assert "switch chat" not in _line(chats=1)


def test_a_draft_offers_sending_and_clearing():
    assert _line(draft=True, chats=3) == ("enter send   shift+enter new line|esc clear")
    working = _line(draft=True, working="coder")
    assert "enter queue   ctrl+s send now" in working
    assert "stop" not in working, "esc clears the draft first"
    assert "ctrl+s send now" in _line(working="coder", queued=1)
    assert "send now" not in _line(working="coder") + _line(queued=1)


def test_stopping_is_offered_only_where_it_works():
    assert "esc esc stop" in _line(working="coder")
    for elsewhere in (
        {"page": "graph", "opened": True},
        {"opened": True},
        {"dialog": True},
        {"editing": True},
        {},
    ):
        working = "" if elsewhere == {} else "coder"
        assert "stop" not in _line(working=working, **elsewhere), elsewhere


@pytest.mark.parametrize("kind", table.BLOCK)
def test_a_block_with_the_keys_names_them(kind):
    line = _line(block=kind, chats=3, working="coder", draft=True)
    assert line.startswith("tab next   ↑↓ ")
    assert line.endswith("|esc leave   ctrl+k go to…   F1 keys")
    for word in table.BLOCK[kind].values():
        assert f" {word}   " in line.replace("|", "   ")
    for elsewhere in ("stop", "clear", "send", "switch chat", "commands"):
        assert elsewhere not in line, elsewhere
    assert _line(block=kind, waiting=1).startswith("F2 answer")
    # what is open over it names its own
    assert _line(block=kind, dialog=True) == "|esc close"


def test_every_control_a_block_draws_has_words():
    used = set(controls.CONTROLS.values()) - {"date"}
    for file in Path(controls.__file__).parent.glob("*.py"):
        used |= set(re.findall(r'[, ]"(\w+)"\)$', file.read_text("utf-8"), re.M))
    assert table.BLOCK.keys() - used <= {"button", "quiz", "quiz_row"}
    assert set(controls.CONTROLS.values()) - {"date"} <= table.BLOCK.keys()


def test_a_page_and_a_dialog_name_their_own_keys():
    page = _line(page="graph", opened=True, chats=3, waiting=1)
    assert page.startswith("F2 answer   ↑↓ pick   enter open")
    assert page.endswith("|esc back   ctrl+k go to…   F1 keys")
    assert "/ commands" not in page and "switch chat" not in page
    # a dialog lists its own keys; the page under it has none then
    assert _line(page="graph", opened=True, dialog=True, waiting=2) == "|esc close"
    assert _line(form=True, waiting=2) == "tab next field   ←→ change|esc cancel"


def test_the_work_page_names_what_its_entry_can():
    work = {"page": "work", "opened": True}
    job = _line(can=frozenset({"stop", "background", "scroll", "chat"}), **work)
    assert job.startswith("↑↓ pick   s stop   b to background   o its chat")
    goal = _line(can=frozenset({"menu", "pause", "edit"}), **work)
    assert goal.startswith("↑↓ pick   enter actions   p pause   e edit")
    assert "enter read" in _line(can=frozenset({"read"}), **work)
    assert "stop" not in _line(can=frozenset({"stop"}), dialog=True, **work)
    graph = {"page": "graph", "opened": True}
    assert _line(can=frozenset({"stop"}), **graph).startswith("t stop   ↑↓ pick")
    assert _line(can=frozenset({"start"}), **graph).startswith("t start   ↑↓ pick")


@pytest.mark.parametrize("page", ["graph", "work", "debug", "settings"])
def test_a_page_names_no_key_of_another_page_and_none_twice(page):
    every = frozenset(re.findall(r'_can\("(\w+)"', inspect.getsource(table)))
    assert len(every) > 10
    left = key_line(KeyState(page=page, opened=True, can=every), 1000)[0].split("   ")
    letters = [entry.split()[0] for entry in left if len(entry.split()[0]) == 1]
    assert len(letters) == len(set(letters)) and letters
    assert set(letters) <= table.page_bindings(page).keys()


def test_the_palette_names_its_keys_and_hides_the_others():
    covered = _line(picking=True, covered=True, chats=3, waiting=1, working="coder")
    assert covered == "↑↓ pick   enter open|esc close"
    under = _line(picking=True, draft=True, chats=3, working="coder")
    assert under == "tab fill in   ↑↓ pick   enter run|esc close"
    over_page = _line(page="settings", opened=True, picking=True, covered=True)
    assert over_page == "↑↓ pick   enter open|esc close"


def test_it_shows_whole_entries_and_keeps_the_way_back():
    state = KeyState(page="settings", opened=True, waiting=2)
    for width in range(30, 140):
        left, right = key_line(state, width)
        assert right.startswith("esc back")
        assert cell_len(left) + cell_len(right) < width
        assert cell_len(right) <= width // 2
        whole, _ = key_line(state, 500)
        assert whole.startswith(left)
        assert whole[len(left) :][:3] in ("", "   "), "no entry is cut"
