"""Speak to a creature of this engine under one's own name, and answer what it asks."""

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.event import ACTION_TIMEOUT, UIReply
from kohakuterrarium.modules.output.questions.model import (
    NO,
    is_proposal,
    split_version_id,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct

_YES_NO = ({"id": "confirm", "label": "Yes"}, {"id": "cancel", "label": "No"})


@dataclass(frozen=True)
class Question:
    """What a creature waits with; an approval has the ``tool`` it is about."""

    id: str
    creature: Any
    text: str
    tool: str = ""
    # What the tool would be called with, for an approval.
    detail: str = ""
    # Ids and labels to choose from; empty when any words are an answer.
    choices: tuple[dict[str, Any], ...] = field(default=())
    # Whether words of one's own are an answer beside the choices.
    own_words: bool = False
    # Whether its creature stands still for the answer.
    waits: bool = True
    # Whether only the user decides it; words of others are kept as remarks on it.
    for_user: bool = False

    def is_called(self, name: str) -> bool:
        """Whether ``name`` is its id, or the id all versions of it share."""
        return name in (self.id, *(split_version_id(self.id) or ())[:1])

    @property
    def is_approval(self) -> bool:
        return bool(self.tool)


def waits_with(question: Question) -> dict[str, Any]:
    """What a sender is told of the question that keeps their words waiting."""
    row = {"id": question.id, "text": question.text}
    return {**row, "for_user": True} if question.for_user else row


def send_direct(
    creature: Any,
    message: str,
    *,
    sender: str,
    kind: str,
    reply: ReplyCapture | None = None,
    ways: list[dict[str, Any]] | None = None,
    hint: str = "",
) -> None:
    """Put ``message`` on the queue of ``creature`` as words of ``sender``.

    ``kind`` is stored with the message and names the way it came; ``reply``
    collects the written answer, and ``ways`` says how it came (:mod:`core.ways`).
    ``hint`` is read by the creature after the message, and by nobody else.
    """
    source = SimpleNamespace(name=sender)
    deliver_direct(source, creature, message, kind, reply=reply, ways=ways, hint=hint)


def question_of(creature: Any) -> Question | None:
    """The oldest question ``creature`` waits with."""
    ask = (creature.turn_status() or {}).get("ask")
    if not ask:
        return None
    record = creature.agent.output_router.widgets.registry.get(ask["id"])
    spec = record.spec if record is not None and isinstance(record.spec, dict) else {}
    kind = record.legacy if record is not None else None
    choices = spec.get("actions" if kind == "card" else "options") or ()
    if kind == "confirm" and not choices:
        choices = _YES_NO
    return Question(
        id=ask["id"],
        creature=creature,
        text=str(spec.get("prompt") or spec.get("title") or ask.get("text") or ""),
        tool=ask.get("tool") or "",
        detail=str(spec.get("detail") or "") if ask.get("tool") else "",
        choices=tuple(c for c in choices if isinstance(c, dict)),
        own_words=split_version_id(ask["id"]) is not None,
        for_user=is_proposal(spec),
    )


def open_questions_of(creature: Any) -> list[Question]:
    """What ``creature`` waits with, then what it asked and goes on without."""
    waiting = question_of(creature)
    desk = creature.agent.output_router.widgets.questions
    return ([waiting] if waiting else []) + [
        Question(
            id=one.id,
            creature=creature,
            text=str(one.spec.get("prompt") or one.spec.get("title") or ""),
            choices=tuple(one.spec.get("options") or ()),
            own_words=True,
            waits=False,
            for_user=is_proposal(one.spec),
        )
        for one in desk.own()
        if waiting is None or one.id != waiting.id
    ]


def answer_question(question: Question, text: str, *, user: str) -> None:
    """Answer in words; where only choices are an answer, by the id or label of one.

    What is for the user to decide stays open and keeps the words as a remark.
    """
    if question.for_user:
        desk = question.creature.agent.output_router.widgets.questions
        if not desk.remark(question.id, text, user):
            raise NotFoundError("The user has decided this already")
        return
    action, values = "submit", {"text": text}
    if question.choices and not question.own_words:
        chosen = _choice(question, text)
        record = _record(question)
        if record is not None and record.legacy == "selection":
            many = isinstance(record.spec, dict) and record.spec.get("multi")
            values = {"selected": [chosen] if many else chosen}
        else:
            action, values = chosen, {}
    if not _submit(question, action, values, user):
        raise NotFoundError("The question has been answered or closed already")


def answer_approval(question: Question, allow: bool, *, user: str) -> None:
    """Let the call that waits run this once, or refuse it."""
    if not _submit(question, "allow_once" if allow else "deny", {}, user):
        raise NotFoundError("The approval has been given or closed already")


def decline_question(question: Question) -> None:
    """The user's "no, or not now", which begins no turn of a creature that goes on."""
    if not _submit(question, NO, {}, None):
        raise NotFoundError("The question has been answered or closed already")


async def close_question(question: Question, *, user: str) -> bool:
    """End a question as if its time had run out; whether it was still open."""
    if _submit(question, ACTION_TIMEOUT, {}, user):
        return True
    widgets = question.creature.agent.output_router.widgets
    record = widgets.registry.get(question.id)
    if record is None or record.closed:
        return False
    await widgets.close(question.id)
    return True


def _record(question: Question) -> Any:
    return question.creature.agent.output_router.widgets.registry.get(question.id)


def _choice(question: Question, text: str) -> str:
    wanted = text.strip().casefold()
    for choice in question.choices:
        name = str(choice.get("id", ""))
        if wanted in (name.casefold(), str(choice.get("label", "")).casefold()):
            return name
    names = ", ".join(str(c.get("label") or c.get("id")) for c in question.choices)
    raise InvalidRequestError(f"Answer with one of: {names}")


def _submit(question: Question, action: str, values: dict, user: str | None) -> bool:
    reply = UIReply(event_id=question.id, action_id=action, values=values, user=user)
    accepted, _status = question.creature.agent.output_router.submit_reply_with_status(
        reply
    )
    return accepted


__all__ = [
    "Question",
    "answer_approval",
    "answer_question",
    "close_question",
    "decline_question",
    "open_questions_of",
    "question_of",
    "send_direct",
]
