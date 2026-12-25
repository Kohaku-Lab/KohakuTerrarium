"""Find what an action is about, and have it carried out where that is."""

from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.change.actions import ACTIONS, Subject
from kohakuterrarium.studio.manage.change.arguments import facts_of, prepared
from kohakuterrarium.studio.manage.targets import Targets, split_address
from kohakuterrarium.studio.manage.views import (
    Member,
    SessionView,
    find_running,
)

# Bringing a saved session back only to stop it makes no sense.
RUNNING_ONLY = frozenset({"interrupt", "stop", "end"})
OF_A_CREATURE = frozenset({"interrupt", "model", "switch", "remove_creature", "wire"})
# What the host keeps for a machine that is away and does once it is back.
KEPT = frozenset({"stop", "end", "remove_creature"})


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
    if name not in ACTIONS:
        raise InvalidRequestError(
            f"No action {name!r}. There are: {', '.join(ACTIONS)}"
        )
    if not at:
        raise InvalidRequestError("'at' names the session or creature to change")
    more = args.get("args") or {}
    if not isinstance(more, dict):
        raise InvalidRequestError("'args' is an object; see info('gems:change')")
    if name in RUNNING_ONLY:
        session, _ = split_address(at)
        if await find_running(service, session) is None:
            raise NotFoundError(f"{session!r} is not running")
    target = await targets.resolve(at)
    member, view = target.member, target.view
    if member is None:
        raise InvalidRequestError("'at' is a session or session/creature")
    if caller.home and caller.home in view.graphs:
        raise InvalidRequestError("That is your own session")
    if member.away and name not in KEPT:
        raise ConflictError(
            f"{member.name} is on {member.machine}, which is away now, so nothing was "
            f"changed. Try again once {member.machine} is back"
        )
    ready = await prepared(name, more, view, reach)
    if name == "model" and member.model:
        ready["was"] = member.model
    subject = Subject(view.id, view.word, member.graph_id, member.id, member.name)
    if name in RUNNING_ONLY:
        book.unfollow(view, ends=name != "interrupt")
    if view.far:
        text = await link.ask(
            as_engine(service),
            "change",
            action=name,
            subject=vars(subject),
            args=ready,
        )
    else:
        text = await ACTIONS[name](service, subject, ready)
    did = {"do": name, "session": view.word, "title": view.title, "at": at}
    if name in OF_A_CREATURE:
        did["creature"] = member.name
    did |= facts_of(name, ready)
    return Outcome(text, did=did)


async def interrupt(
    service: Any, member: Member, view: SessionView | None = None
) -> None:
    """Stop the turn that a creature is in, if it is in one, wherever it runs."""
    if member.away or member.turn.get("state") not in ("running", "waiting"):
        return
    if member.creature is not None:
        await service.interrupt(member.id, by_user=False)
        return
    subject = Subject(view.id, view.word, member.graph_id, member.id, member.name)
    how = {"action": "interrupt", "subject": vars(subject), "args": {}}
    await link.ask(as_engine(service), "change", **how)


__all__ = ["change", "interrupt"]
