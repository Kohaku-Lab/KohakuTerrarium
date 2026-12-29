"""``cli/words``: what the commands say, in each language of the web page."""

import argparse
from collections.abc import Iterator
from string import Formatter

import pytest

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.studio.gems.words import WORDS as GEM_WORDS
from kohakuterrarium.cli.words import HELP, LANGUAGES, WORDS, packages, say, told
from kohakuterrarium.cli.words.layout import cells, wrapped
from kohakuterrarium.cli.worker.standing import MOVE, NEW_ADDRESS
from kohakuterrarium.cli.identity import keys
from kohakuterrarium.cli.doctor.open_things import open_things_lines
from kohakuterrarium.llm.profiles.api_keys import get_api_key, save_api_key
from kohakuterrarium.studio.audit.texts import TEXTS
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.utils.install.words import WORDS as INSTALL_WORDS
from kohakuterrarium.utils.wording.language import prefer

# The commands somebody meets who has just installed KT, with all below them.
FIRST = """run resume attach setup doctor login list info install uninstall update gem
serve web app""".split()


def _helps(parser: argparse.ArgumentParser, whole: bool) -> Iterator[str]:
    """What ``--help`` of ``parser`` says; of the commands below it too when ``whole``."""
    yield parser.description or ""
    for action in parser._actions:
        if action.help != argparse.SUPPRESS:
            yield action.help or ""
        if isinstance(action, argparse._SubParsersAction):
            yield from (choice.help or "" for choice in action._choices_actions)
            for name, below in action.choices.items():
                if whole or name in FIRST:
                    yield from _helps(below, True)


def test_the_help_a_new_user_reads_is_in_every_language():
    said = {text for text in _helps(build_parser(), False) if text}
    assert len(said) > 120
    assert said - set(HELP) == set()


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_every_sentence_has_its_values_in_every_language():
    for text, others in (WORDS | GEM_WORDS | INSTALL_WORDS).items():
        assert len(others) == len(LANGUAGES), text
        if text in HELP:
            continue
        for other in others:
            assert _fields(other) <= _fields(text), (text, other)


@pytest.fixture
def speaks():
    """Chooses the language of the user."""
    yield prefer
    prefer(None)


@pytest.mark.parametrize("language", ["en", *LANGUAGES])
def test_a_command_to_copy_stays_in_one_line_at_any_width(speaks, language):
    """Else half of it is copied."""
    speaks(language)
    for host in ("studio", "a-computer-with-a-long-name", "書房電腦"):
        told = say(NEW_ADDRESS, host=host, command=MOVE)
        for width in range(8, 90):
            lines = wrapped(told, width, whole=MOVE)
            assert sum(MOVE in line for line in lines) == 1, (width, lines)
            assert "".join("".join(lines).split()) == "".join(told.split())
            assert width < 30 or max(map(cells, lines)) <= width, lines


@pytest.fixture
def zh():
    prefer("zh-TW")
    yield
    prefer(None)


@pytest.mark.parametrize(
    ("reason", "words"),
    [
        (
            "`show_card` no longer exists and is left out; add `ask` if the creature "
            "should ask the user",
            ("已經不存在", "`ask`"),
        ),
        ("No marketplace entry named 'x'", ("「x」", "kt marketplace search")),
        (
            "No marketplace entry named 'a/b' — '@a/b' looks like a "
            "package path reference (used in configs / kt run), not an install spec. "
            "To install the package, run: kt install @a",
            ("@a/b 是套件裡", "kt install @a"),
        ),
        (
            "C:/x/config.yaml: `tools` must be a list, but it is the number 5",
            ("C:/x/config.yaml: `tools` 應該是清單", "數字 5"),
        ),
        ("Something else went wrong", ("Something else went wrong",)),
    ],
)
def test_a_known_reason_is_said_in_the_language_of_the_user(zh, reason, words):
    said = told(reason, packages.WORDS, say)
    assert all(word in said for word in words), said


def test_doctor_tells_what_is_open_in_the_language_of_the_user(zh):
    assert {text for finding in TEXTS.values() for text in finding} - set(
        WORDS
    ) == set()
    approvals.choose(False)
    count, title, *_ = open_things_lines()
    assert count == "安全上要注意的：1 項"
    assert "不會先問" in title


def test_a_key_is_deleted_after_a_question_in_the_language_of_the_user(
    zh, monkeypatch, capsys
):
    save_api_key("openai", "sk-stored")
    asked = []
    monkeypatch.setattr("builtins.input", lambda text: asked.append(text) or "y")
    assert keys.delete_cli("openai") == 0
    assert asked == ["要刪除 openai 已儲存的金鑰嗎？ [y/N]: "]
    assert "已刪除" in capsys.readouterr().out
    assert get_api_key("openai") == ""
