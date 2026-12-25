"""What ktui and the older front ends say in the six languages: nothing is left in English,
and a thing has one name."""

import ast
from collections import Counter
from pathlib import Path
from string import Formatter

import pytest
from rich.cells import cell_len

from kohakuterrarium.builtins import cli_rich, ktui, terminal_attention, tui
from kohakuterrarium.builtins.command_words import translations
from kohakuterrarium.builtins.inputs import cli as typed
from kohakuterrarium.builtins.ktui.asked.card import shown_message
from kohakuterrarium.builtins.ktui.keys import table
from kohakuterrarium.builtins.ktui.keys.arming import Arm, ctrl_c, escape
from kohakuterrarium.builtins.ktui.keys.line import key_line
from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.pages.settings.sections import GROUPS, SECTIONS
from kohakuterrarium.builtins.ktui.words import (
    LANGUAGES,
    TABLES,
    WORDS,
    many,
    said_by_server,
    say,
)
from kohakuterrarium.builtins.module_words import ModuleWords
from kohakuterrarium.builtins.outputs import stdout
from kohakuterrarium.builtins.plugin_catalog import list_catalog_plugins
from kohakuterrarium.builtins.subagent_catalog import list_builtin_subagents
from kohakuterrarium.builtins.tool_catalog import list_builtin_tools
from kohakuterrarium.studio.gems.words import refused
from kohakuterrarium.core.compact.shown import SKIPPED
from kohakuterrarium.laboratory.node.apart.words import STOPPED_UNTIL
from kohakuterrarium.modules.output.questions.model import Answer, answer_message
from kohakuterrarium.terrarium.engine import cli
from kohakuterrarium.utils.language import LANGUAGES as OFFERED
from kohakuterrarium.utils.language import prefer

PAGES = ("chat", "graph", "work", "debug", "settings")
SITUATIONS = (
    {},
    {"draft": True},
    {"draft": True, "working": "coder"},
    {"working": "coder", "chats": 2, "waiting": 2, "queued": 1, "active": 1},
    {"working": "coder", "outage": True},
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
# which arguments are sentences
SAID = {"say": slice(0, 1), "many": slice(1, 3)}
# keyword arguments and dictionary keys whose text a page shows through ``say``
SHOWN = {"enter"}


def _sentences(tree: ast.AST) -> set[str]:
    """The sentences that are said where they stand, both sides of a condition too."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg in SHOWN:
            found |= _texts(node.value)
        if isinstance(node, ast.Constant) and str(node.value).startswith("enter:"):
            found.add(node.value.removeprefix("enter:"))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            for said in node.args[SAID.get(node.func.id, slice(0))]:
                found |= _texts(said)
    return found


def _texts(node: ast.AST) -> set[str]:
    if isinstance(node, ast.IfExp):
        return _texts(node.body) | _texts(node.orelse)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    return set()


def _said() -> set[str]:
    files = [Path(one.__file__) for one in (stdout, terminal_attention, typed)]
    for front_end in (cli, cli_rich, ktui, tui):
        files += Path(front_end.__file__).parent.rglob("*.py")
    found = set().union(*(_sentences(ast.parse(f.read_text("utf-8"))) for f in files))
    states = [KeyState(page=page, **more) for page in PAGES for more in SITUATIONS]
    found |= {key.hint(state) for state in states for key in table.KEYS if key.hint}
    found |= {what for _, what in table.WORK_ENTER} | set(GROUPS)
    found |= {text for s in SECTIONS for text in (s.title, s.about)}
    found |= set(SKIPPED.values())
    return found - {""}


def _places(sentence: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(sentence) if name is not None}


def test_every_sentence_is_there_in_every_language():
    said = _said()
    assert len(said) > 600
    assert {s for s in said - WORDS.keys() if not translations(s)} == set()
    assert set(LANGUAGES) == set(OFFERED) - {"en"}
    for english, translated in WORDS.items():
        assert len(translated) == len(LANGUAGES), english
        for text in translated:
            assert text.strip(), english
            assert _places(text) == _places(english), text


def test_a_sentence_has_one_translation():
    """The later of two tables would take the words of the first without a sign."""
    found = Counter(english for table in TABLES for english in table.WORDS)
    assert [english for english, times in found.items() if times > 1] == []


@pytest.mark.parametrize("lang", [one for one in OFFERED if one != "en"])
def test_every_built_in_tool_and_plugin_is_described_in_the_language(lang):
    built_in = [("tool", name) for name in list_builtin_tools()]
    built_in += [("plugin", one["name"]) for one in list_catalog_plugins()]
    built_in += [("subagent", name) for name in list_builtin_subagents()]
    left = []
    for kind, name in built_in:
        module = {"type": kind, "name": name, "description": "as the code says"}
        module["origin"] = {"kind": "builtin"}
        english = ModuleWords(module, "en").about
        if ModuleWords(module, lang).about in ("as the code says", english):
            left.append(f"{kind} {name}")
    assert not left
    own = {"type": "subagent", "name": "critic", "description": "of a project"}
    assert (
        ModuleWords(own | {"origin": {"kind": "project"}}, lang).about
        == own["description"]
    )


def test_the_line_speaks_the_language_and_keeps_the_keys():
    state = KeyState(draft=True, waiting=1)
    english = key_line(state, 200)
    prefer("de")
    left, right = key_line(state, 200)
    assert left == "F2 Antwort   enter senden   shift+enter neue Zeile"
    assert right == "esc leeren"
    prefer("en")
    assert key_line(state, 200) == english


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_way_back_stays_on_a_narrow_terminal(lang):
    prefer(lang)
    for page in PAGES:
        for more in ({"opened": True}, {"editing": True}, {"draft": True}):
            left, right = key_line(KeyState(page=page, **more), 60)
            assert right.startswith("esc "), (page, more)
            assert cell_len(left) + cell_len(right) < 60


@pytest.mark.parametrize("lang", ("en", *LANGUAGES))
def test_what_enter_and_esc_do_stays_on_the_line_while_an_answer_is_due(lang):
    prefer(lang)
    can = frozenset({"read", "enter:open", "change", "model", "stop", "remove"})
    for page in PAGES:
        for more in ({}, *SITUATIONS):
            state = KeyState(page=page, can=can, **{**more, "waiting": 1})
            wide, narrow = (key_line(state, width) for width in (400, 80))
            for whole, line in zip(wide, narrow):
                kept = [
                    e for e in whole.split("   ") if e.startswith(("enter ", "esc "))
                ]
                assert all(entry in line.split("   ") for entry in kept), (page, more)


def test_a_first_press_says_in_the_language_what_the_second_does():
    prefer("de")
    arm = Arm()
    escape(KeyState(working="coder"), arm, 1.0)
    assert arm.text(1.1) == "noch einmal esc hält coder an"
    ctrl_c(KeyState(), arm, 2.0)
    assert arm.text(2.1) == "noch einmal ctrl+c beendet"


def test_a_word_nobody_translated_stays_and_a_number_chooses_its_sentence():
    prefer("de")
    assert say("somebody's own word") == "somebody's own word"
    kept = "deleted {n} day after their last line"
    for n, days in ((1, "1 Tag "), (3, "3 Tage ")):
        assert days in many(n, kept, "deleted {n} days after their last line")


@pytest.mark.parametrize(
    ("answer", "shown"),
    [
        (Answer("option", "gern", options=("Ton", "Kork")), "Ton, Kork\ngern"),
        (Answer("yes", "bald", pressed=True), "ja\nbald"),
        (Answer("no"), "nicht jetzt"),
        (Answer("text", "yesterday"), "yesterday"),
    ],
)
def test_a_pressed_answer_is_shown_in_the_language_not_as_the_creature_reads_it(
    answer, shown
):
    prefer("de")
    asked = {"title": "Welcher Topf?", "then": ["pytest -q"]}
    said = answer_message("q_0a1b2c", asked, answer)
    assert shown_message(said) == f"Welcher Topf?\n→ {shown}"


@pytest.mark.parametrize("say_refusal", [said_by_server, refused])
def test_a_stopped_process_is_told_in_the_language_of_the_user(say_refusal):
    detail = STOPPED_UNTIL.format(time="14:20")
    prefer("zh-TW")
    try:
        said = say_refusal(detail)
        assert "14:20" in said and "KohakuTerrarium" not in said
        assert say_refusal("no such session") == "no such session"
    finally:
        prefer(None)
