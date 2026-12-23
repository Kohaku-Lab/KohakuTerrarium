"""``kt_change``: the shape and the state of running sessions."""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.change import graph, sessions
from kohakuterrarium.studio.manage.targets import (
    Targets,
    find_running,
    running,
    session_path,
    split_address,
)

ACTIONS = {**sessions.ACTIONS, **graph.ACTIONS}
# Bringing a saved session back only to stop it makes no sense.
RUNNING_ONLY = frozenset({"interrupt", "stop", "end"})


async def change(
    service: Any,
    reach: Reach,
    caller: Caller,
    book: Book,
    targets: Targets,
    args: dict[str, Any],
) -> Outcome:
    """Carry out one action on the session or creature ``at``."""
    name, at = (str(args.get(key) or "").strip() for key in ("action", "at"))
    action = ACTIONS.get(name)
    if action is None:
        raise InvalidRequestError(
            f"No action {name!r}. There are: {', '.join(ACTIONS)}"
        )
    if not at:
        raise InvalidRequestError("'at' names the session or creature to change")
    more = args.get("args") or {}
    if not isinstance(more, dict):
        raise InvalidRequestError("'args' is an object; see info('gems:change')")
    session, _ = split_address(at)
    if name in RUNNING_ONLY and find_running(service, session) is None:
        raise NotFoundError(f"{session!r} is not running")
    target = await targets.resolve(at)
    if target.creature is None:
        raise InvalidRequestError("'at' is a session or session/creature")
    if target.session_id == caller.home:
        raise InvalidRequestError("That is your own session")
    if name in RUNNING_ONLY:
        book.unfollow(session_path(service, target.session_id))
    title = running(service).get(target.session_id, "")
    text = await action(service, reach, target, more)
    did = {"do": name, "session": target.name, "title": title, "at": at}
    return Outcome(text, did=did)


__all__ = ["ACTIONS", "change"]
