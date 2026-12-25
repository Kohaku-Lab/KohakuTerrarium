"""The line of the plain terminal on which a person types."""

import sys
from typing import TextIO


class PromptLine:
    """Keeps the prompt of the input and the text of the output on lines of their own."""

    def __init__(self) -> None:
        self._standing = ""
        self._pushed = ""
        self._screen: TextIO | None = None

    def show(self, prompt: str) -> None:
        """Ask for a line with ``prompt``."""
        self.leave()
        sys.stdout.write(prompt)
        sys.stdout.flush()
        self._standing, self._pushed = prompt, ""
        self._screen = sys.stdout

    @property
    def prompt(self) -> str:
        """The prompt that waits for a line; "" for none."""
        return self._standing or self._pushed

    def was_read(self) -> None:
        """The person ended the line."""
        self._standing = self._pushed = ""

    def leave(self) -> None:
        """Begin a new line for output while the prompt waits for a line."""
        if not self._standing or sys.stdout is not self._screen:
            return
        sys.stdout.write("\n")
        sys.stdout.flush()
        self._standing, self._pushed = "", self._standing

    def end(self) -> None:
        """Nobody is asked for a line any more."""
        self.leave()
        self._standing = self._pushed = ""

    def again(self) -> None:
        """Show the prompt that output has pushed up."""
        if self._pushed and sys.stdout is self._screen:
            self.show(self._pushed)


# A process has one terminal.
prompt_line = PromptLine()
