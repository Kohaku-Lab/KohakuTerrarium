"""Says on the way out which sessions could not be saved, and where the rest waits."""

from typing import TextIO

from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.deferred import deferred

_kept_aside = deferred("kohakuterrarium.session.vault.aside:kept_aside")
_lost_here = deferred("kohakuterrarium.session.vault.aside:lost_here")

_KEPT = (
    "{session} could not be saved completely. The rest is kept in {file} and goes into "
    "the session when KT opens it again."
)
_LOST = (
    "{session} could not be saved, and no other place took its latest messages. "
    "They are lost."
)


def tell_unsaved(since: float, notes: TextIO | None = None) -> bool:
    """Print a line for each session closed unsaved from ``since`` (``time.time()``) on.

    With whether there was one.
    """
    lines = [
        say(_KEPT, session=kept.session, file=kept.file) for kept in _kept_aside(since)
    ]
    lines += [say(_LOST, session=session) for session in _lost_here()]
    for line in lines:
        print(f"\n{line}", file=notes)
    return bool(lines)
