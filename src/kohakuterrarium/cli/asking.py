"""Questions of a command to the person at the terminal.

They stand on standard error: standard output has only what the command reports, which
may go into a file or to a program.
"""

import sys

from kohakuterrarium.errors import KTError


class NobodyToAsk(KTError):
    """A command has to ask something and nobody is at a terminal; the exit code is 2."""


def tell(text: str = "") -> None:
    """Print a line that belongs to a question."""
    print(text, file=sys.stderr)


def asked(question: str) -> str:
    """What the person types after ``question``."""
    print(question, end="", file=sys.stderr, flush=True)
    return input("").strip()


__all__ = ["NobodyToAsk", "asked", "tell"]
