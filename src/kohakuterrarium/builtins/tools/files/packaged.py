"""What the answer of a tool adds when it changed a file of an installed package."""

from pathlib import Path

from kohakuterrarium.utils.deferred import deferred

_note_on_change = deferred("kohakuterrarium.packages.installed.record:note_on_change")


def package_note(path: Path) -> str:
    """The note on a line of its own; empty for every other file."""
    note = _note_on_change(path)
    return f"\n{note}" if note else ""
