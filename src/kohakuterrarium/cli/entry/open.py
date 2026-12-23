"""Opens a creature in the best terminal screen this install has."""

from kohakuterrarium.cli.entry.follow import run_and_follow
from kohakuterrarium.cli.entry.ui import main as open_ui
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    ktui_unavailable,
    request_creature,
)
from kohakuterrarium.utils.deferred import deferred

resolve_then_run = deferred("kohakuterrarium.cli.run:resolve_then_run")


def open_lessons(creature: str, folder: str) -> int:
    """The tutorial in ktui, then what the user chose there; the plain chat without it."""
    request_creature(creature, folder=folder)
    mode = "cli" if ktui_unavailable() else "ktui"
    return run_and_follow(lambda: 0, io_mode=mode)


def open_creature(ref: str) -> int:
    """ktui, or the plain chat of ``kt run --mode cli`` where kohakutui is missing."""
    if ktui_unavailable():
        return resolve_then_run(ref, io_mode="cli")
    return open_ui([ref])


__all__ = ["open_creature", "open_lessons"]
