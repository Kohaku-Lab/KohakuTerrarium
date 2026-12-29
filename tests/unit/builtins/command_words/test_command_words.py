"""The commands say each sentence in every language, and English without one."""

import ast
import re
from pathlib import Path
from string import Formatter
from types import SimpleNamespace

import pytest

import kohakuterrarium
from kohakuterrarium.builtins.command_words import WORDS, Say, translations
from kohakuterrarium.builtins.plugins.computer.command import ComputerCommand
from kohakuterrarium.builtins.plugins.persistent.command import PersistentCommand
from kohakuterrarium.builtins.user_commands import (
    get_builtin_user_command,
    list_builtin_user_commands,
)
from kohakuterrarium.builtins.user_commands import help as help_command, memory
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.terrarium.commands import drives
from kohakuterrarium.terrarium.drive import status_change
from kohakuterrarium.terrarium.drive.goal_plugin import plugin as goal
from kohakuterrarium.terrarium.drive.goal_plugin.plugin import GoalCommand
from kohakuterrarium.terrarium.drive.words import last_change
from kohakuterrarium.utils.wording.language import LANGUAGES

ROOT = Path(kohakuterrarium.__file__).parent
SOURCES = [
    *(ROOT / "builtins/user_commands").rglob("*.py"),
    *(ROOT / "builtins/plugins").rglob("*.py"),
    *(ROOT / "terrarium/commands").glob("*.py"),
    *(ROOT / "terrarium/drive/goal_plugin").rglob("*.py"),
    ROOT / "builtins/command_words/__init__.py",
    ROOT / "modules/subagent/side.py",
    ROOT / "terrarium/drive/words.py",
    ROOT / "builtins/command_words/away.py",
    ROOT / "builtins/command_words/origins.py",
    ROOT / "builtins/command_words/outage.py",
    ROOT / "builtins/command_words/refused.py",
    ROOT / "builtins/command_words/refused_tools.py",
    ROOT / "builtins/command_words/silence.py",
    ROOT / "builtins/command_words/trigger.py",
    ROOT / "builtins/command_words/turn_error.py",
    ROOT / "terminal/launch/ktui_support.py",
    ROOT / "terrarium/creature/ops.py",
    ROOT / "terrarium/drive/standing.py",
    ROOT / "terrarium/drive/status_change.py",
    ROOT / "terminal/launch/ktui_support.py",
    ROOT / "utils/refusal.py",
    ROOT / "utils/outside/words.py",
    ROOT / "launcher/outside/told.py",
    ROOT / "core/memory/render.py",
    ROOT / "core/memory/model.py",
    ROOT / "core/compact/round.py",
]
# Its one caller that speaks a language is ktui, with the words of ktui.
SOURCES.remove(ROOT / "builtins/plugins/permgate/arguments.py")
# Where a call names its sentences: the arguments that hold one.
CALLS = {"say": slice(0, 1), "many": slice(1, 3), "_panel": slice(1, 2)}


def _strings(node: ast.AST) -> list[str]:
    match node:
        case ast.Constant(value=str(text)):
            return [text]
        case ast.IfExp(body=body, orelse=orelse):
            return [*_strings(body), *_strings(orelse)]
    return []


def _said_and_written() -> tuple[set[str], set[str]]:
    """The sentences that commands say, and every text of their source."""
    said, written = set(), set()
    for path in SOURCES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            written.update(_strings(node))
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            for argument in node.args[CALLS.get(name, slice(0, 0))]:
                said.update(_strings(argument))
    return said, written


def _fields(sentence: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(sentence) if name}


def test_the_languages_are_those_of_the_page_without_english():
    assert set(WORDS) == set(LANGUAGES) - {"en"}


@pytest.mark.parametrize("language", WORDS)
def test_every_sentence_of_the_source_is_translated(language):
    said, written = _said_and_written()
    assert len(said) > 200
    words = WORDS[language]
    assert said - set(words) == set()
    # The sentences chosen from a table; the words of a Drive change get " by {who}".
    chosen = {key.removesuffix(" by {who}") for key in words}
    assert chosen - written == set()


@pytest.mark.parametrize("language", WORDS)
def test_a_translation_has_the_places_of_its_sentence(language):
    differ = {
        sentence
        for sentence, text in WORDS[language].items()
        if _fields(sentence) != _fields(text) or not text.strip()
    }
    assert differ == set()


def test_every_sentence_of_a_table_is_translated():
    chosen = [
        *(row[1] for keys in help_command.EVERY_KEY for row in keys if row),
        *(text for texts in memory._DONE.values() for text in texts),
        *(text for _, text in memory._MOVES.values()),
        *(text for _, one, more in memory._STAY for text in (one, more)),
        *drives._DONE.values(),
        *goal._TRANSITION_TITLES.values(),
        goal._USAGE_NOTE,
        *(f"{word} by {{who}}" for word in status_change._WORDS.values()),
    ]
    assert [text for text in chosen if set(translations(text)) != set(WORDS)] == []


def test_every_language_has_the_same_sentences():
    first, *others = (set(words) for words in WORDS.values())
    assert all(words == first for words in others)


def test_every_command_is_described_in_every_language():
    commands = [get_builtin_user_command(name) for name in list_builtin_user_commands()]
    commands += [GoalCommand, ComputerCommand, PersistentCommand]
    for command in commands:
        assert set(translations(command.description)) == set(WORDS), command.name


def test_a_sentence_without_a_translation_is_said_in_english():
    say = Say("de")
    assert say("Something {what}", what="new") == "Something new"
    assert say("a {brace} of a third party") == "a {brace} of a third party"
    assert translations("Something of a third party") == {}


@pytest.mark.parametrize("language", ["en", "", None, "fr", "pt-BR"])
def test_a_language_without_words_is_english(language):
    assert Say(language)("The memory is empty") == "The memory is empty"


def test_the_language_is_that_of_the_context():
    assert UserCommandContext().language == "en"
    context = UserCommandContext(language="ja")
    assert Say.to(context)("The memory is empty") == "メモリは空です"
    assert Say.to(SimpleNamespace())("The memory is empty") == "The memory is empty"


def test_one_and_more_are_told_apart():
    say = Say("de")
    assert (say.messages(1), say.messages(2)) == ("1 Nachricht", "2 Nachrichten")


@pytest.mark.parametrize(
    "language, on, off",
    [("en", " enabled", "disabled"), ("ko", "   사용 중", "사용 안 함")],
)
def test_enabled_and_disabled_fill_one_column(language, on, off):
    say = Say(language)
    assert (say.enabled(True), say.enabled(False)) == (on, off)


def test_a_change_of_a_drive_names_who_did_it():
    change = {"what": "paused", "by": "user:local", "at": "2026-12-23T10:00:00+00:00"}
    by_creature = {**change, "by": "creature:scout"}
    assert last_change(Say(), change) == "Paused by the user, 2026-12-23 10:00 UTC"
    assert last_change(Say("zh-TW"), change).startswith("由使用者暫停, ")
    assert last_change(Say("de"), by_creature).startswith("Pausiert von scout, ")
    assert last_change(Say("de"), None) == "-"


def _texts_of(path: Path) -> list[str]:
    """What a person or a creature can read of a file: all of a page, the strings of code."""
    text = path.read_text(encoding="utf-8")
    if "Gem" not in text and "kt gem" not in text:
        return []
    if path.suffix != ".py":
        return [text]
    tree = ast.parse(text)
    notes = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        )
        and node.body
        and isinstance(node.body[0], ast.Expr)
    }
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in notes
        # the name of the class, in an annotation or ``__all__``
        and node.value != "Gem"
    ]


def test_gems_have_the_name_of_the_product_also_when_one_is_meant():
    files = [
        path
        for path in (*ROOT.rglob("*.py"), *ROOT.rglob("*.md"), *ROOT.rglob("*.json"))
        if not {"web_dist", "bundled_docs"} & set(path.parts)
    ]
    files += (Path(__file__).parents[4] / "docs").rglob("*.md")
    single = re.compile(r"(?<![A-Za-z])Gem(?![A-Za-z])|kt gem(?![A-Za-z])")
    # the one sentence of the command reference on the name the command had before
    former = re.compile(r"(?:former name|旧名|舊名) `kt gem`")
    texts = {path: [former.sub("", t) for t in _texts_of(path)] for path in files}
    assert sum(map(bool, texts.values())) > 50
    wrong = {
        f"{path}: {text[max(0, found.start() - 30) : found.end() + 30]}"
        for path, read in texts.items()
        for text in read
        for found in single.finditer(text)
    }
    assert wrong == set()
