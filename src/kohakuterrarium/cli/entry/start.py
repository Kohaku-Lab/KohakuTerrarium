"""``kt`` alone: the terminal UI, with setup in front of the first session."""

from collections.abc import Callable

from kohakuterrarium.cli.entry.ui import main as open_ui
from kohakuterrarium.cli.run import resolve_then_run
from kohakuterrarium.cli.setup.command import guided_setup, in_terminal
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terrarium.engine.cli.ktui_support import ktui_unavailable


def main(print_help: Callable[[], None]) -> int:
    """ktui where kohakutui is installed, else the questions and the plain chat.

    A script or a pipe gets the help instead.
    """
    if not in_terminal():
        print_help()
        return 0
    if not ktui_unavailable():
        return open_ui([])
    if SetupFlow().needed():
        return guided_setup()
    return resolve_then_run(None, io_mode="cli")


__all__ = ["main"]
