"""What the user says to the work of a bud, told to its original."""

from typing import Any

from kohakuterrarium.modules.output.questions.desk import OpenQuestion
from kohakuterrarium.modules.output.questions.model import NO, YES, is_proposal
from kohakuterrarium.terrarium.budding.descent import graph_original
from kohakuterrarium.terrarium.budding.words import SOURCE, decided


def tell_original(creature: Any, question: OpenQuestion, action_id: str | None) -> None:
    """Note for the original of the bud ``creature`` how its proposal was answered.

    It wakes nobody. Without ``action_id`` the user took the answer back, and so is the
    note if it was not read yet.
    """
    original = graph_original(creature)
    if original is None or not is_proposal(question.spec):
        return
    key = f"decided:{question.question_id}"
    if action_id is None:
        if (waiting := original.agent.waiting_slip(SOURCE, key)) is not None:
            original.agent.withdraw_slip(waiting.id)
        return
    if action_id not in (YES, NO):
        return
    title = str(question.spec.get("title") or "")
    original.agent.add_slip(
        decided(creature.name, title, creature.descent.own, taken=action_id == YES),
        source=SOURCE,
        key=key,
        in_summary=True,
        lasting=True,
        any_branch=True,
    )


__all__ = ["tell_original"]
