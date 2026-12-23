"""Plain questions that work in every terminal and over a pipe."""

import getpass
import shutil
import sys
from collections.abc import Sequence

from kohakuterrarium.cli.setup.lines import fold
from kohakuterrarium.studio.setup.texts import text


def in_terminal() -> bool:
    """Whether somebody can read the questions and answer them."""
    # a program without a console has no streams at all
    return all(stream and stream.isatty() for stream in (sys.stdin, sys.stdout))


class Left(Exception):
    """The user ended the questions."""


class Prompts:
    """Asks in one language; end of input or ctrl+c raises :class:`Left`."""

    def __init__(self, lang: str) -> None:
        self._lang = lang

    def say(self, said: str = "") -> None:
        """Print it, folded to the width of the terminal; a pipe gets it as it is."""
        if in_terminal():
            width = shutil.get_terminal_size().columns - 1
            rows = [row for line in said.split("\n") for row in fold(line, width)]
            said = "\n".join(rows)
        print(said, flush=True)

    def text(self, key: str, **values: object) -> str:
        return text(key, self._lang, **values)

    def line(self, question: str) -> str:
        """One typed line."""
        try:
            return input(question).strip()
        except (EOFError, KeyboardInterrupt):
            self.say()
            raise Left from None

    def secret(self, question: str) -> str:
        """One line that is not shown while it is typed."""
        try:
            return getpass.getpass(question).strip()
        except (EOFError, KeyboardInterrupt):
            self.say()
            raise Left from None

    def yes(self, question: str, *, default: bool = False) -> bool:
        """A yes or no; Enter alone gives ``default``."""
        hint = self.text("cli.no_yes" if default else "cli.yes_no")
        answer = self.line(f"{question.rstrip()} {hint}").lower()
        return answer in ("y", "yes") if answer else default

    def choose(self, options: Sequence[str], *, first: int = 1) -> int:
        """The index of the picked option; the options are numbered from ``first``."""
        while True:
            typed = self.line(self.text("cli.choose"))
            if not typed:
                return 0
            if typed.isdecimal() and 0 <= int(typed) - first < len(options):
                return int(typed) - first
            self.say(self.text("cli.invalid"))

    def pick(self, title: str, options: Sequence[str]) -> int:
        """Show numbered ``options`` below ``title`` and return the picked index."""
        self.say(title)
        for number, option in enumerate(options, start=1):
            self.say(f"  {number}. {option}")
        return self.choose(options)


__all__ = ["Left", "Prompts"]
