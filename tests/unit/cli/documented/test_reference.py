"""``reference/cli.md`` covers every command, flag and choice of the parser."""

import argparse
import re
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from tests.unit.cli.documented.grammar import (
    DOORS,
    FLAG,
    door_help,
    kt_parser,
    subcommands,
)
from tests.unit.cli.documented.reading import ROOT

LANGUAGES = ("en", "zh-CN", "zh-TW")

# Described once, under ``kt run``; other commands refer to it.
_SHARED = {"--log-level", "--log-stderr"}

# Commands whose section refers to the flags of another command.
_AS = {
    "kt serve restart": "kt serve start",
    "kt serve at-login": "kt serve start",
}


@dataclass(frozen=True)
class Entry:
    """One command with every name it goes by."""

    names: tuple[str, ...]
    flags: frozenset[str] = frozenset()
    choices: frozenset[tuple[str, str]] = frozenset()
    group: bool = False


def _entry(names: tuple[str, ...], parser: argparse.ArgumentParser) -> Entry:
    options = [
        action
        for action in parser._actions
        if action.option_strings
        and action.help != argparse.SUPPRESS
        and not isinstance(action, argparse._HelpAction)
    ]
    flags = frozenset(flag for option in options for flag in option.option_strings)
    return Entry(
        names,
        flags,
        frozenset(
            (option.option_strings[-1], str(choice))
            for option in options
            for choice in option.choices or ()
            if option.option_strings[-1] not in _SHARED or names == ("kt run",)
        ),
        group=not flags and bool(subcommands(parser)),
    )


def _entries(
    parser: argparse.ArgumentParser, above: tuple[str, ...] = ("kt",)
) -> Iterator[Entry]:
    names_of: dict[int, list[str]] = {}
    parsers = {}
    for name, child in subcommands(parser).items():
        names_of.setdefault(id(child), []).append(name)
        parsers[id(child)] = child
    for key, names in names_of.items():
        full = tuple(f"{parent} {name}" for parent in above for name in names)
        if above == ("kt",) and names[0] in DOORS:
            flags = set(FLAG.findall(door_help(names[0]))) - {"-h", "--help"}
            yield Entry(full, frozenset(f for f in flags if f[:2] == "--"))
            continue
        yield _entry(full, parsers[key])
        yield from _entries(parsers[key], full)


def _sections(text: str) -> list[tuple[str, str]]:
    """Each heading with the text down to the next heading of its level or above."""
    heads = [*re.finditer(r"^(#{2,6}) (.*)$", text, re.MULTILINE)]
    found = []
    for index, head in enumerate(heads):
        later = (h.start() for h in heads[index + 1 :] if len(h[1]) <= len(head[1]))
        found.append((head[2], text[head.end() : next(later, len(text))]))
    return found


def _named(heading: str) -> set[str]:
    return set(re.findall(r"`(kt [^`]+)`", heading))


def _section(sections: list[tuple[str, str]], entry: Entry) -> str | None:
    """The command's own section, or that of the nearest command above it."""
    names = set(entry.names)
    while names and names != {"kt"}:
        for heading, body in sections:
            if names & _named(heading):
                return body
        names = {name.rpartition(" ")[0] for name in names}
    return None


def _introductions(text: str, name: str) -> str:
    """What the headings of the groups above ``name`` say before their first part."""
    parts = re.split(r"^#{2,6} (.*)$", text, flags=re.MULTILINE)
    above = {name.rsplit(" ", n)[0] for n in range(1, name.count(" "))}
    said = zip(parts[1::2], parts[2::2], strict=True)
    return "\n".join(body for heading, body in said if above & _named(heading))


def _missing(text: str) -> list[str]:
    sections = _sections(text)
    missing = []
    for entry in _entries(kt_parser()):
        name = entry.names[0]
        section = _section(sections, entry)
        if section is None:
            if not entry.group:
                missing.append(f"{name}: no section")
            continue
        if other := _AS.get(name):
            section += _section(sections, Entry((other,)))
        words = set(re.findall(r"[\w-]+", section))
        headed = any(set(entry.names) & _named(heading) for heading, _ in sections)
        if not headed and name.rpartition(" ")[2] not in words:
            missing.append(f"{name}: not mentioned")
        section += _introductions(text, name)
        absent = entry.flags - set(FLAG.findall(section))
        missing += [f"{name}: {flag} not mentioned" for flag in sorted(absent)]
        missing += [
            f"{name}: {flag} {choice} not mentioned"
            for flag, choice in sorted(entry.choices)
            if choice not in words
        ]
    return missing


def _unknown(text: str) -> list[str]:
    """Flags in the first column of a command's table that the command lacks."""
    entries = [*_entries(kt_parser())]
    unknown = []
    for heading, body in _sections(text):
        named = _named(heading)
        known = {
            flag
            for entry in entries
            if any(
                name == own or name.startswith(f"{own} ")
                for name in entry.names
                for own in named
            )
            for flag in entry.flags
        }
        rows = re.findall(r"^\| (`-[^|]*?) \|", body, re.MULTILINE) if named else []
        shown = {flag for row in rows for flag in FLAG.findall(row)}
        unknown += [f"{heading}: {flag}" for flag in sorted(shown - known)]
    return unknown


@pytest.fixture(params=LANGUAGES)
def reference(request) -> str:
    path = ROOT / "docs" / request.param / "reference" / "cli.md"
    return path.read_text(encoding="utf-8")


def test_reference_covers_the_parser(reference):
    assert _missing(reference) == []


def test_reference_lists_no_flag_the_parser_lacks(reference):
    assert _unknown(reference) == []


def test_every_command_gets_checked():
    names = {entry.names[0] for entry in _entries(kt_parser())}
    assert {"kt run", "kt ui", "kt mcp-serve workspace add", "kt admin users"} <= names
    assert not any("__" in name for name in names)


def test_missing_and_unknown_parts_are_reported(reference):
    assert "kt doctor: --ping not mentioned" in _missing(
        reference.replace("--ping", "--pong")
    )
    assert "kt run: --mode ktui not mentioned" in _missing(
        reference.replace("ktui", "qtui")
    )
    assert "kt doctor: no section" in _missing(
        reference.replace("`kt doctor`", "doctor")
    )
    assert "`kt attach`: --where" in _unknown(
        reference.replace("| `--creature` |", "| `--where` |")
    )
