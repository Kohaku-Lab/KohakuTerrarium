"""Allow or deny what a creature asks the user for."""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.manage.caller import Caller, Outcome
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.send import answer_there
from kohakuterrarium.studio.manage.targets import split_address
from kohakuterrarium.studio.manage.views import Member, SessionView, meant, sessions
from kohakuterrarium.terrarium.service.direct import answer_approval


async def decide(service: Any, caller: Caller, address: str, allow: bool) -> Outcome:
    """Answer the approval that ``session`` or ``session/creature`` waits for."""
    view, creature = await _find(service, address)
    question, word = creature.question, view.word
    if creature.creature is None:
        await answer_there(service, caller.name, question, allow=allow)
    else:
        answer_approval(question, allow, user=caller.name)
    done = "allowed" if allow else "denied"
    about = f"{question.tool}: {cut(question.detail)}".removesuffix(": ")
    return Outcome(
        f"{question.tool} of {word}/{creature.name} is {done}.",
        did={"do": done, "session": word, "creature": creature.name, "text": about},
    )


async def _find(service: Any, address: str) -> tuple[SessionView, Member]:
    session, name = split_address(address)
    view = meant(await sessions(service), session)
    if view is None:
        raise NotFoundError(f"No running session {session!r}")
    waiting = [
        member
        for member in view.members
        if member.question is not None
        and member.question.is_approval
        and name in ("", member.name, member.id)
    ]
    if not waiting:
        raise NotFoundError(f"Nobody waits for an approval in {address}")
    if len(waiting) > 1:
        names = ", ".join(f"{view.word}/{member.name}" for member in waiting)
        raise InvalidRequestError(f"Say which one: {names}")
    return view, waiting[0]


__all__ = ["decide"]
