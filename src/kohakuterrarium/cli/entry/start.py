"""``kt`` alone: the terminal UI, with setup in front of the first session."""

import sys
from collections.abc import Callable

from kohakuterrarium.cli.entry.ui import main as open_ui
from kohakuterrarium.cli.setup.prompts import in_terminal
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    ktui_too_old,
    ktui_unavailable,
)
from kohakuterrarium.utils.deferred import deferred

guided_setup = deferred("kohakuterrarium.cli.setup.command:guided_setup")
resolve_then_run = deferred("kohakuterrarium.cli.run:resolve_then_run")


def main(print_help: Callable[[], None]) -> int:
    """ktui where kohakutui is installed, else the questions and the plain chat.

    A script or a pipe gets the help instead.
    """
    if not in_terminal():
        print_help()
        return 0
    if not ktui_unavailable():
        return open_ui([])
    if too_old := ktui_too_old():
        print(too_old, file=sys.stderr)
    if SetupFlow().needed():
        return guided_setup()
    return resolve_then_run(None, io_mode="cli")


__all__ = ["main"]
