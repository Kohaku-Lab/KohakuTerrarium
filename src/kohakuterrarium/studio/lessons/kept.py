"""What a user has seen of the lessons, and how they began; kept with their preferences.

A lesson opens by itself once, and only for somebody who had no session when KT first
asked. A page and ktui share this, and so do all devices of the user.
"""

from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.identity.ui_prefs import keep_first, load_prefs, save_prefs
from kohakuterrarium.studio.lessons.lessons import WAYS, lessons
from kohakuterrarium.studio.setup import state
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.saved_sessions import has_saved_session

logger = get_logger(__name__)

NEW = "kt.lessons.new"
WAY = "kt.lessons.way"
SEEN = "kt.lesson."
# The lessons of ktui, which shows them by its own means.
IN_TERMINAL = ("ktui.work", "ktui.graph", "ktui.palette")


@dataclass(frozen=True)
class Kept:
    """``new``: lessons may open by themselves. ``way``: what the user wanted first, empty
    while they were not asked. ``seen``: the lessons that were begun or skipped."""

    new: bool
    way: str
    seen: tuple[str, ...]


def kept(sessions: Path, *, user_id: int | None = None, but: str = "") -> Kept:
    """What is known of the user whose sessions lie in ``sessions``.

    The first call decides whether they are new. ``but`` is a session that does not
    count: the one that is open. Where that cannot be written they are not new.
    """
    prefs = load_prefs(user_id)
    if NEW not in prefs:
        new = not has_saved_session(sessions, but) or _in_first_run(user_id)
        try:
            keep_first(NEW, new, user_id=user_id)
        except OSError as exc:
            logger.warning("Lessons do not open by themselves", error=str(exc))
        prefs = load_prefs(user_id)
    seen = [key.removeprefix(SEEN) for key in prefs if key.startswith(SEEN)]
    return Kept(prefs.get(NEW) is True, str(prefs.get(WAY) or ""), tuple(sorted(seen)))


def _in_first_run(user_id: int | None) -> bool:
    """The host was begun with setup and nothing has answered yet."""
    known = state.load()
    over = known.first_answer or known.dismissed
    return user_id is None and known.begun and not over


def begin(lesson: str, *, by_itself: bool = False, user_id: int | None = None) -> bool:
    """Remember that ``lesson`` was shown; whether it may be shown now.

    One that opens ``by_itself`` does so for a new user, and on one device only.
    """
    if lesson not in lessons() and lesson not in IN_TERMINAL:
        raise InvalidRequestError(f"There is no lesson {lesson!r}")
    if by_itself and load_prefs(user_id).get(NEW) is not True:
        return False
    return keep_first(SEEN + lesson, True, user_id=user_id) or not by_itself


def choose_way(way: str, *, user_id: int | None = None) -> None:
    """Remember what the user wanted first: ``creature`` or ``gem``; empty asks again."""
    if way and way not in WAYS:
        raise InvalidRequestError(f"Unknown way: {way}")
    save_prefs({WAY: way or None}, user_id=user_id)


__all__ = ["IN_TERMINAL", "Kept", "begin", "choose_way", "kept"]
