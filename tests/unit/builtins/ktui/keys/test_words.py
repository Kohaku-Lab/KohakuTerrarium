"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.keys.words`."""

import inspect
import re
from pathlib import Path

import pytest
from rich.cells import cell_len

from kohakuterrarium.builtins.ktui import interactions
from kohakuterrarium.builtins.ktui.keys import arming, table
from kohakuterrarium.builtins.ktui.keys.arming import Arm, ctrl_c, escape
from kohakuterrarium.builtins.ktui.keys.line import key_line
from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.keys.words import LANGUAGES, WORDS, word
from kohakuterrarium.studio.setup import texts

PAGES = ("chat", "graph", "work", "debug", "settings")
SITUATIONS = (
    {},
    {"draft": True},
    {"draft": True, "working": "coder"},
    {"working": "coder", "chats": 2, "waiting": 2, "queued": 1, "active": 1},
    {"fullscreen": False},
    {"editing": True},
    {"opened": True},
    {"writing": True},
    {"dialog": True},
    {"form": True},
    {"picking": True},
    {"picking": True, "covered": True},
    *({"block": kind} for kind in table.BLOCK),
)


def _said() -> set[str]:
    """Every word the key line can show, and the others asked for by name."""
    source = inspect.getsource(table)
    can = set(re.findall(r'_can\(\s*"(\w+)"', source))
    can |= {what for what, _ in table.WORK_ENTER} | {"pause", "resume", "restart"}
    can.add("change")
    states = [KeyState(page=page, **more) for page in PAGES for more in SITUATIONS]
    states += [KeyState(page=page, can=frozenset({c})) for page in PAGES for c in can]
    said = {key.hint(state) for state in states for key in table.KEYS if key.hint}
    pages = Path(table.__file__).parents[1] / "pages"
    for file in pages.rglob("*.py"):
        written = file.read_text("utf-8")
        said |= set(re.findall(r'\benter="([^"]+)"', written))
        said |= set(re.findall(r'"enter:([^"{]+)"', written))
    for module in (arming, interactions):
        said |= set(re.findall(r'word\(\s*"([^"]+)"', inspect.getsource(module)))
    return said - {""}


def test_every_hint_has_its_word_in_every_language():
    said = _said()
    assert len(said) > 60
    assert said - WORDS.keys() == set()
    assert set(LANGUAGES) == texts.LANGUAGES.keys() - {"en"}
    for english, translations in WORDS.items():
        assert len(translations) == len(LANGUAGES), english
        places = re.findall(r"\{\w+\}", english)
        for translated in translations:
            assert translated.strip() == translated != "", english
            assert re.findall(r"\{\w+\}", translated) == places, translated


def test_the_line_speaks_the_language_and_keeps_the_keys():
    state = KeyState(draft=True, waiting=1)
    left, right = key_line(state, 200, "de")
    assert left == "F2 Antwort   enter senden   shift+enter neue Zeile"
    assert right == "esc leeren"
    assert key_line(state, 200, "fr") == key_line(state, 200)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_way_back_stays_on_a_narrow_terminal(lang):
    for page in PAGES:
        for more in ({"opened": True}, {"editing": True}, {"draft": True}):
            left, right = key_line(KeyState(page=page, **more), 60, lang)
            assert right.startswith("esc "), (page, more)
            assert cell_len(left) + cell_len(right) < 60


def test_a_first_press_says_in_the_language_what_the_second_does():
    arm = Arm()
    escape(KeyState(working="coder"), arm, 1.0)
    assert arm.text(1.1, "de") == "noch einmal esc stoppt coder"
    ctrl_c(KeyState(), arm, 2.0)
    assert arm.text(2.1, "de") == "noch einmal ctrl+c beendet"


def test_a_word_without_a_translation_stays_as_it_is():
    assert word("somebody's own word", "de") == "somebody's own word"
