"""Which of the waiting events a turn takes."""

from collections.abc import Sequence

from kohakuterrarium.core.agent.turn.later import is_later, takes_later_along
from kohakuterrarium.core.incoming.inbox import EventEnvelope, keeps_own_turn


def opening(
    waiting: Sequence[EventEnvelope], *, queued_before: float | None = None
) -> list[EventEnvelope]:
    """What the next turn opens with.

    That is a rerun or a message that was sent alone, else the oldest event alone when it
    keeps its own turn, and otherwise everything that can share one. What was set aside
    comes along with either, but opens none.
    ``queued_before`` is when the creature was asked to move to another folder: what
    came later is no part of a turn that has something else.
    """
    wakes = [env for env in waiting if not env.aside]
    if not wakes:
        return []
    ahead = [env for env in wakes if env.goes_first] or [e for e in wakes if e.alone]
    first = (ahead or wakes)[0]
    if not (first.alone or keeps_own_turn(first.event)):
        return joining(waiting, queued_before=queued_before) or [first]
    if queued_before is not None or not takes_later_along(first):
        return [first]
    return [first, *(env for env in waiting if env.aside and is_later(env.event))]


def joining(
    waiting: Sequence[EventEnvelope],
    *,
    queued_before: float | None = None,
    after: float = 0,
    aside_alone: bool = True,
) -> list[EventEnvelope]:
    """What of ``waiting``, oldest first, may join a turn.

    An event that keeps its own turn stays, and so does everything its sender queued
    after it. A rerun stays with everything behind it, and ``queued_before`` leaves
    what arrived later than that moment, ``after`` what was made before the envelope of
    that number. Without ``aside_alone`` nothing is taken when all of it was set aside.
    """
    taken: list[EventEnvelope] = []
    held: set[tuple[str, str]] = set()
    for env in waiting:
        if env.goes_first:
            break
        if queued_before is not None and env.queued_at > queued_before:
            break
        if keeps_own_turn(env.event) or env.number < after:
            held.add(env.sender)
        elif env.sender not in held:
            taken.append(env)
    if not aside_alone and all(env.aside for env in taken):
        return []
    return taken


__all__ = ["joining", "opening"]
