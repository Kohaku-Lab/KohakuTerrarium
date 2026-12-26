"""Find what an action is about, and have it carried out where that is."""

from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.change.actions import ACTIONS, Subject
from kohakuterrarium.studio.manage.change.arguments import facts_of, prepared
from kohakuterrarium.studio.manage.change.whole import of_whole
from kohakuterrarium.studio.manage.send import lend_model
from kohakuterrarium.studio.manage.targets import (
    Targets,
    saved_file,
    split_address,
)
from kohakuterrarium.studio.manage.views import (
    Member,
    SessionView,
    find_running,
)

# Bringing a saved session back only to stop it makes no sense.
RUNNING_ONLY = frozenset({"interrupt", "stop", "end"})
# Those that need no creature of it.
OF_THE_WHOLE = frozenset({"hide", "move"})
OF_A_CREATURE = frozenset(
    {"interrupt", "model", "switch", "times", "remove_creature", "wire"}
)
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
    known = (*ACTIONS, *sorted(OF_THE_WHOLE))
    if name not in known:
        raise InvalidRequestError(
            f"No action {name!r}. There are: {', '.join(known)}. A saved session runs "
            "again with kt_start or kt_send"
        )
    if not at:
        raise InvalidRequestError("'at' names the session or creature to change")
    more = args.get("args") or {}
    if not isinstance(more, dict):
        raise InvalidRequestError("'args' is an object; see info('gems:change')")
    session, _ = split_address(at)
    runs = await find_running(service, session)
    if runs is not None and caller.home and caller.home in runs.graphs:
        raise InvalidRequestError("That is your own session")
    if name in OF_THE_WHOLE or name == "end" and runs is None:
        return await of_whole(service, reach, name, session, runs, more)
    if name in RUNNING_ONLY and runs is None:
        if await saved_file(reach, session) is None:
            raise NotFoundError(f"No session is called {session!r}")
        raise ConflictError(
            f"{session} is saved and does not run, so there is nothing to {name}"
        )
    target = await targets.resolve(at)
    member, view = target.member, target.view
    if member is None:
        raise InvalidRequestError("'at' is a session or session/creature")
    if member.away and name not in KEPT:
        raise ConflictError(
            f"{member.name} is on {member.machine}, which is away now, so nothing was "
            f"changed. Try again once {member.machine} is back"
        )
    ready = await prepared(name, more, view, reach)
    if name == "model" and member.model:
        ready["was"] = member.model
    subject = Subject(view.id, view.word, member.graph_id, member.id, member.name)
    if name == "add_creature":
        ready["spare_model"] = caller.model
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
    if name == "add_creature" and caller.model:
        known = {one.id for one in view.members}
        now = await find_running(service, view.word) or view
        added = [one for one in now.members if one.id not in known]
        await lend_model(service, caller, now, added)
    if runs is None:
        stop = f"kt_change(action='stop', at={view.word!r})"
        text += (
            f" {view.word} was only saved and runs again for this; {stop} ends that."
        )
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
