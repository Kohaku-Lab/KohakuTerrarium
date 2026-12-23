"""Allow or deny what a creature asks the user for."""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.manage.caller import Caller, Outcome
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.targets import (
    find_running,
    members,
    session_name,
    split_address,
)
from kohakuterrarium.terrarium.service.direct import (
    Question,
    answer_approval,
    question_of,
)


def decide(service: Any, caller: Caller, address: str, allow: bool) -> Outcome:
    """Answer the approval that ``session`` or ``session/creature`` waits for."""
    question = _find(service, address)
    answer_approval(question, allow, user=caller.name)
    creature = question.creature
    word = session_name(service, creature.graph_id)
    done = "allowed" if allow else "denied"
    about = f"{question.tool}: {cut(question.detail)}".removesuffix(": ")
    return Outcome(
        f"{question.tool} of {word}/{creature.name} is {done}.",
        did={"do": done, "session": word, "creature": creature.name, "text": about},
    )


def _find(service: Any, address: str) -> Question:
    session, name = split_address(address)
    session_id = find_running(service, session)
    if session_id is None:
        raise NotFoundError(f"No running session {session!r}")
    waiting = [
        question
        for creature in members(service, session_id)
        if (question := question_of(creature)) is not None
        and question.is_approval
        and name in ("", creature.name, creature.creature_id)
    ]
    if not waiting:
        raise NotFoundError(f"Nobody waits for an approval in {address}")
    if len(waiting) > 1:
        word = session_name(service, session_id)
        names = ", ".join(f"{word}/{q.creature.name}" for q in waiting)
        raise InvalidRequestError(f"Say which one: {names}")
    return waiting[0]


__all__ = ["decide"]
