"""Which session the user had in front of them before they wrote to a manager."""

from typing import Any

from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.look import member_line
from kohakuterrarium.studio.manage.point.pages import pages_of
from kohakuterrarium.studio.manage.views import sessions


async def looked_at(service: Any, home: str = "") -> str:
    """The session the user looked at last, in one line; empty when none of it runs.

    The one of the graph ``home``, where the manager itself lives, does not count.
    """
    seen = pages_of(as_engine(service)).sessions
    if not seen:
        return ""
    views = await sessions(service)
    for name in reversed(seen):
        view = next((one for one in views if one.is_called(name)), None)
        if view is None:
            return ""
        if home not in view.graphs:
            states = "; ".join(map(member_line, view.members))
            return (
                f'The user looked at the session "{view.title}" last, so "it" and "this '
                f'one" may mean it (in commands: {view.word}): {states}'
            )
    return ""


__all__ = ["looked_at"]
