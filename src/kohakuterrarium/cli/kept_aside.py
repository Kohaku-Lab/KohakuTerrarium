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
_WHOLE = (
    "The file of {session} is gone. The whole session is in {file}: a copy of that at the "
    "old place opens as before."
)
_ADDED = (
    "The file of {session} is gone and could not be read any more. {file} has only what "
    "was written since, without the beginning; it goes into the session when its file is "
    "back."
)
_LOST = (
    "{session} could not be saved, and no other place took its latest messages. "
    "They are lost."
)


def tell_unsaved(since: float, notes: TextIO | None = None) -> bool:
    """Print a line for each session closed unsaved from ``since`` (``time.time()``) on.

    With whether there was one.
    """
    lines = []
    for kept in _kept_aside(since):
        gone = _WHOLE if kept.whole else _ADDED
        words = _KEPT if kept.session.exists() else gone
        lines.append(say(words, session=kept.session, file=kept.file))
    lines += [say(_LOST, session=session) for session in _lost_here()]
    for line in lines:
        print(f"\n{line}", file=notes)
    return bool(lines)
