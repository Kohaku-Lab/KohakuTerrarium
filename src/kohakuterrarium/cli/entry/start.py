"""``kt`` alone: the terminal UI, with setup in front of the first session."""

import sys

from kohakuterrarium.cli.entry.ui import main as open_ui
from kohakuterrarium.cli.run import resolve_then_run
from kohakuterrarium.cli.setup.command import guided_setup, in_terminal
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terrarium.engine.cli.ktui_support import ktui_unavailable

_NO_TERMINAL = """kt opens the terminal UI and needs a terminal for it.
Without one: kt run <creature> --task "...", kt serve start, or kt app for the window.
kt --help lists every command."""


def main() -> int:
    """ktui where kohakutui is installed, else the questions and the plain chat."""
    if not in_terminal():
        print(_NO_TERMINAL, file=sys.stderr)
        return 2
    if not ktui_unavailable():
        return open_ui([])
    if SetupFlow().needed():
        return guided_setup()
    return resolve_then_run(None, io_mode="cli")


__all__ = ["main"]
