"""The parser of every ``kt`` command: help and mistakes in the language of the user."""

import argparse
import re
import sys
from difflib import get_close_matches
from typing import Any, NoReturn

from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import cells, wrapped
from kohakuterrarium.utils.deferred import load
from kohakuterrarium.utils.wording.template import values_of

# What argparse says of a mistake, and what KT says instead.
_MISTAKES = (
    ("unrecognized arguments: {what}", "Not understood: {what}"),
    ("the following arguments are required: {what}", "Missing: {what}"),
    ("one of the arguments {what} is required", "One of these is needed: {what}"),
    (
        "argument {name}: not allowed with argument {other}",
        "{name} and {other} do not go together.",
    ),
    ("argument {name}: expected one argument", "{name} needs a value."),
    ("argument {name}: expected at least one argument", "{name} needs a value."),
    ("argument {name}: invalid {kind} value: '{value}'", "{name} cannot be '{value}'."),
)
_CHOICE = re.compile(
    r"argument (?P<name>\S+): invalid choice: '(?P<value>.*?)'"
    r"(?:, maybe you meant '.*?'\?)? \(choose from (?P<choices>.*)\)",
    re.DOTALL,
)


class Help(argparse.HelpFormatter):
    """Lays out ``--help`` in the language of the user."""

    def add_usage(self, usage, actions, groups, prefix=None) -> None:
        super().add_usage(
            usage, actions, groups, say("usage: ") if prefix is None else prefix
        )

    def start_section(self, heading: str | None) -> None:
        super().start_section(say(heading) if heading else heading)

    def _format_text(self, text: str) -> str:
        return super()._format_text(say(text))

    def _get_help_string(self, action: argparse.Action) -> str | None:
        return say(action.help) if action.help else action.help

    def _split_lines(self, text: str, width: int) -> list[str]:
        return wrapped(text, width)

    def _fill_text(self, text: str, width: int, indent: str) -> str:
        lines = wrapped(text, width - cells(indent))
        return "\n".join(indent + line for line in lines)


class Parser(argparse.ArgumentParser):
    """An ``ArgumentParser`` that speaks the language of the user."""

    def __init__(self, *args: Any, **options: Any) -> None:
        options.setdefault("formatter_class", Help)
        super().__init__(*args, **options)

    def parse_known_args(self, args=None, namespace=None) -> tuple[Any, list[str]]:
        """What a command cannot use is its own mistake, said with its own usage."""
        if args is not None:
            args = self._with_keys_joined(list(args))
        known, left = super().parse_known_args(args, namespace)
        if left and args is not None and " " in self.prog:
            self.error("unrecognized arguments: " + " ".join(left))
        return known, left

    def _with_keys_joined(self, args: list[str]) -> list[str]:
        """``args`` with ``--token KEY`` as ``--token=KEY``: a key may begin with ``-``."""
        joined: list[str] = []
        while args:
            word = args.pop(0)
            if word == "--":
                return [*joined, word, *args]
            is_key = word.endswith("token") and word in self._option_string_actions
            if is_key and args and args[0] not in self._option_string_actions:
                word = f"{word}={args.pop(0)}"
            joined.append(word)
        return joined

    def error(self, message: str) -> NoReturn:
        choice = _CHOICE.fullmatch(message)
        if choice and choice["name"] == "COMMAND":
            self.exit(2, _no_such_command(**choice.groupdict()) + "\n")
        self.print_usage(sys.stderr)
        said = _wrong_choice(choice) if choice else self._no_command(message)
        said = said or _in_words(message) + self._what_it_is(message)
        if choice and (meant := _written_apart(self.prog, choice["value"])):
            said += "\n" + say("Perhaps you meant: {command}", command=f"kt {meant}")
        self.exit(2, f"{self.prog}: {said}\n")

    def _what_it_is(self, message: str) -> str:
        """The help of the one thing that is missing, in parentheses."""
        missing = values_of(_MISTAKES[1][0], message)
        for action in self._actions if missing else ():
            if missing["what"] in (action.dest, *action.option_strings) and action.help:
                return f" ({say(action.help)})"
        return ""

    def _no_command(self, message: str) -> str | None:
        """The commands that can follow, when none was given."""
        missing = values_of(_MISTAKES[1][0], message)
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction) and missing:
                if missing["what"] == action.dest:
                    names = ", ".join(action.choices)
                    return say("What to do is missing: {names}", names=names)
        return None


def add_home_dir(parser: argparse.ArgumentParser) -> None:
    """Let ``parser`` and every command below it take ``--home-dir``."""
    parser.add_argument(
        "--home-dir",
        # One given before a command holds for it too.
        default=argparse.SUPPRESS,
        metavar="PATH",
        help="The folder of the server, when it was started with one of its own",
    )
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            # A command with an alias is there twice.
            for command in dict.fromkeys(action.choices.values()):
                add_home_dir(command)


def help_with(action: argparse.Action, text: str, **values: Any) -> None:
    """Give an option a help text that names ``values`` as ``%(name)s``."""
    vars(action).update(values)
    action.help = text


def _no_such_command(value: str, choices: str, **_: str) -> str:
    """What to type instead of ``kt <value>``."""
    lines = [say("There is no command '{name}'.", name=value)]
    if value.startswith("@") or "/" in value or "\\" in value:
        lines.append(say("To start a creature: {command}", command=f"kt ui {value}"))
    if value in ("version", "help"):
        lines.append(say("Perhaps you meant: {command}", command=f"kt --{value}"))
        return "\n".join(lines)
    for near in get_close_matches(value, re.findall(r"[\w-]+", choices), n=1):
        lines.append(say("Perhaps you meant: {command}", command=f"kt {near}"))
    lines.append(say("All commands: {command}", command="kt --help"))
    return "\n".join(lines)


def _written_apart(prog: str, value: str) -> str | None:
    """The command that ``kt mcp serve`` means: ``mcp-serve``."""
    name = "-".join([*prog.split()[1:], value])
    return name if name in load("kohakuterrarium.cli.commands:COMMANDS") else None


def _wrong_choice(choice: re.Match) -> str:
    values = {**choice.groupdict(), "choices": choice["choices"].replace("'", "")}
    if values["name"].startswith("-"):
        return say("{name} cannot be '{value}'. It can be: {choices}", **values)
    return say("There is no '{value}' here. There are: {choices}", **values)


def _in_words(message: str) -> str:
    for theirs, ours in _MISTAKES:
        if (values := values_of(theirs, message)) is not None:
            return say(ours, **values)
    return message


__all__ = ["Help", "Parser", "add_home_dir", "help_with"]


def add_place_args(parser: argparse.ArgumentParser) -> None:
    """``--at`` and ``--package-tools``: where the tools of what starts work."""
    parser.add_argument(
        "--at",
        default=None,
        metavar="PLACE",
        help=(
            "Let its tools work on another computer while KT and your keys stay here: "
            "user@host:/folder, a name of your SSH config, container:NAME:/folder, or a "
            "place you saved"
        ),
    )
    parser.add_argument(
        "--package-tools",
        action="store_true",
        help=(
            "With --at, also use the tools of packages that do not say where they "
            "work. They run on this computer"
        ),
    )
