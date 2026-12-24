"""Check the words of a ``kt`` command line against the argparse tree."""

import argparse
import contextlib
import io
import re
import shlex
from collections.abc import Callable, Iterator
from functools import lru_cache

from kohakuterrarium.cli import FORMER_NAMES
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.entry import ui

DOORS = ("ui", "cli", "tui")
FLAG = re.compile(r"(?<![\w-])--?[a-zA-Z][\w-]*")

_PLACEHOLDER = "PLACEHOLDER"
_OPTIONAL = "OPTIONAL"
_OPEN_ENDED = re.compile(rf"{_PLACEHOLDER}|{_OPTIONAL}|\.\.\.|…")


def subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    """The commands below ``parser`` by name, aliases included, hidden ones left out."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return {k: v for k, v in action.choices.items() if k[:2] != "__"}
    return {}


def refusal(parse: Callable[[list[str]], object], argv: list[str]) -> str:
    """The parser's own error for ``argv``, or ``""``. Parses only, runs nothing."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            parse(argv)
    except SystemExit as stop:
        if stop.code:
            return " ".join(err.getvalue().split())
    return ""


def door_help(door: str) -> str:
    """Help of ``kt ui`` / ``kt cli`` / ``kt tui`` with their two verbs."""
    out = io.StringIO()
    for argv in (["--help"], ["resume", "--help"], ["attach", "--help"]):
        with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
            ui.parse(argv, f"kt {door}")
    return out.getvalue()


def _words(text: str) -> list[str]:
    """Split a command or usage line; alternatives such as ``{a | b}`` stay one word."""
    text = re.sub(r"<[^<>\s][^<>]*>", _PLACEHOLDER, text)
    text = re.sub(r"\{([^{}]*)\}", lambda m: re.sub(r"\s*\|\s*", "|", m[1]), text)
    text = re.sub(r"\[[^\[\]-]*\]", f" {_OPTIONAL} ", text)
    text = re.sub(r"[\[\]]", " ", text)
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def _alternatives(word: str) -> list[str]:
    return [part for part in re.split(r"[/|]", word) if part]


def _flags(word: str) -> Iterator[tuple[str, str]]:
    parts = _alternatives(word)
    for part in parts if all(p.startswith("-") for p in parts) else [word]:
        name, _, value = part.partition("=")
        yield name, value


def _walk(parser: argparse.ArgumentParser, words: list[str]) -> str:
    """First word that ``parser`` does not know, for a line that is not a full call."""
    rest = iter(words)
    held: list[str] = []
    while (word := held.pop() if held else next(rest, None)) is not None:
        if word.startswith("-") and len(word) > 1:
            value = ""
            for name, value in _flags(word):
                option = parser._option_string_actions.get(name)
                if option is None:
                    return f"{parser.prog} has no {name}"
            if option.nargs == 0:
                continue
            value = value or next(rest, "")
            if value.startswith("-"):
                held.append(value)
            elif option.choices and value and not _OPEN_ENDED.search(value):
                for choice in _alternatives(value):
                    if choice not in option.choices:
                        return f"{parser.prog} {name} does not take {choice!r}"
            continue
        known = subcommands(parser)
        if not known:
            if any(a.nargs == argparse.REMAINDER for a in parser._actions):
                return ""  # the rest of the line is somebody else's command
            continue
        if _OPEN_ENDED.search(word):
            return ""
        names = _alternatives(word)
        for name in names:
            if name not in known:
                return f"{parser.prog} has no command {name!r}"
        if names:
            parser = known[names[0]]
            if names[0] in DOORS and parser.prog == f"kt {names[0]}":
                return _door(names[0], [*rest])
    return ""


def _door(name: str, words: list[str]) -> str:
    words = [word for word in words if word != _OPTIONAL]
    return refusal(lambda argv: ui.parse(argv, f"kt {name}"), words)


@lru_cache(maxsize=1)
def kt_parser() -> argparse.ArgumentParser:
    return build_parser()


def problem(program: str, text: str, *, complete: bool) -> str:
    """Why ``program text`` is not a command KT has, or ``""``.

    A ``complete`` line without placeholders must parse as it stands; any other
    line may leave arguments out, and only the words it does show are checked.
    """
    words = _words(text)
    if program != "kt":
        return _door(program.removeprefix("kt-"), words)
    if words:
        words[0] = FORMER_NAMES.get(words[0], words[0])
    if complete and not re.search(r"[<\[{…]|\.\.\.", text):
        door = words[0] if words and words[0] in DOORS else ""
        if door:
            return _door(door, words[1:])
        return refusal(kt_parser().parse_args, words)
    return _walk(kt_parser(), words)
