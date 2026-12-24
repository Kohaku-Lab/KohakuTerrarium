"""``kt-link ask user``: the same questions, from an agent that runs outside KT."""

import base64
import binascii
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from kohakuterrarium.builtins.tools.ask.shown import SentFile, Shelf
from kohakuterrarium.builtins.tools.ask.spec import question_event, title_of
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.desk import OpenQuestion

#: How it says that words of the user were the answer.
CLOSES_WITH = 'run: kt-link ask user --id {id} --close "what was said"'
#: What such an agent may say of its question. It has no calls that KT could run.
_SAYS = ("title", "text", "yes", "undo", "until", "options", "ran")


class Desk(Protocol):
    """Where its questions are kept."""

    async def last(self, any_id: str) -> OpenQuestion | None: ...

    def settle(self, question: OpenQuestion, said: str) -> None: ...

    def replaced(self, question: OpenQuestion) -> None: ...


async def ask_from_outside(
    body: dict[str, Any],
    desk: Desk,
    shelf: Shelf,
    put: Callable[[OutputEvent], Awaitable[None]],
) -> dict[str, Any]:
    """Put a question with ``put``, its next version, or close one; returns its id.

    The answer comes as a message that names this id in ``reply_to``.
    """
    former = None
    if asked := str(body.get("id") or "").strip():
        former = await desk.last(asked)
        if former is None:
            raise NotFoundError(f"You asked no question {asked}.")
    if close := str(body.get("close") or "").strip():
        if former is None:
            raise InvalidRequestError("Say which question is answered, by its id.")
        desk.settle(former, close)
        return {"id": former.question_id, "closed": True}
    if former is None and not title_of(body):
        raise InvalidRequestError("The question is missing.")
    args = {name: body[name] for name in _SAYS if body.get(name)}
    args["show"] = [_shown(one) for one in body.get("show") or ()]
    try:
        event = await question_event(args, former, shelf)
    except ValueError as error:
        raise InvalidRequestError(str(error)) from error
    if former is not None:
        desk.replaced(former)
    await put(event)
    return {"id": event.payload["question_id"], "version": event.payload["number"]}


def _shown(one: Any) -> Any:
    """An entry of ``show``; a file came along as ``{name, size, data}``, in base64."""
    if not isinstance(one, dict):
        return one
    data = one.get("data")
    try:
        return SentFile(
            name=str(one.get("name") or "file"),
            size=int(one.get("size") or 0),
            data=None if data is None else base64.b64decode(data, validate=True),
        )
    except (TypeError, ValueError, binascii.Error) as error:
        raise InvalidRequestError("A shown file did not arrive whole.") from error


__all__ = ["CLOSES_WITH", "Desk", "ask_from_outside"]
