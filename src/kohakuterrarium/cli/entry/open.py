"""Opens a creature in the best terminal screen this install has."""

from kohakuterrarium.cli.entry.ui import main as open_ui
from kohakuterrarium.cli.run import resolve_then_run
from kohakuterrarium.terrarium.engine.cli.ktui_support import ktui_unavailable


def open_creature(ref: str) -> int:
    """ktui, or the plain chat of ``kt run --mode cli`` where kohakutui is missing."""
    if ktui_unavailable():
        return resolve_then_run(ref, io_mode="cli")
    return open_ui([ref])


__all__ = ["open_creature"]
