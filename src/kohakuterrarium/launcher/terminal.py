"""The launcher in a terminal: the wrappers ``kt shims`` writes and the one-line installers
start it with ``KT_LAUNCHER_TERMINAL=1``.

There, installs and updates report progress as text lines on stderr (no splash window), and
the launcher's own log keeps to warnings on stderr (everything still goes to its log file).
"""

import os
import sys

TERMINAL_ENV = "KT_LAUNCHER_TERMINAL"
# Tells the release that the command which was typed is one of an older version.
OLD_COMMAND_ENV = "KT_COMMAND_IS_OLD"


def in_terminal() -> bool:
    """Started from a terminal wrapper or installer."""
    return os.environ.get(TERMINAL_ENV) == "1"


def by_old_command() -> bool:
    """Started by a ``kt`` command that an older version wrote: it leaves the folder where
    it was typed among the places for modules."""
    return in_terminal() and not getattr(sys.flags, "safe_path", False)


class TerminalProgress:
    """A ``ProgressCallback`` printing one line per phase, and the percent as it grows
    (at most every 10%) so a pipe or log stays short. The end is for whoever started the
    work to tell: only that one knows whether anything was installed.

    For what KT does ``unasked`` it says nothing until there is something to install.
    """

    def __init__(self, stream=None, *, unasked: bool = False) -> None:
        self.stream = stream or sys.stderr
        self.unasked = unasked
        self.phase = ""
        self.shown = -10.0

    def __call__(self, phase: str, percent: float, message: str) -> None:
        if phase == "done" or (self.unasked and phase == "resolve"):
            return
        if phase != self.phase:
            self.phase, self.shown = phase, -10.0
        if percent - self.shown < 10 and percent < 100:
            return
        self.shown = percent
        text = f"  {percent:5.1f}%  {message or phase}"
        self.stream.write(text + "\n")
        self.stream.flush()


__all__ = [
    "OLD_COMMAND_ENV",
    "TERMINAL_ENV",
    "TerminalProgress",
    "by_old_command",
    "in_terminal",
]
