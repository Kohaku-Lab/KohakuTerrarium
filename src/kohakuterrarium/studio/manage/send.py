"""``kt_send``: words to a creature, a channel, a waiting question or the user."""

from typing import Any

from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome
from kohakuterrarium.studio.manage.targets import Targets, session_name, session_path
from kohakuterrarium.studio.sessions import topology
from kohakuterrarium.terrarium.service.direct import (
    answer_question,
    find_question,
    send_direct,
)


async def send(
    service: Any, caller: Caller, book: Book, targets: Targets, args: dict[str, Any]
) -> Outcome:
    """Deliver ``text`` under the caller's own name."""
    to, text = (str(args.get(key) or "").strip() for key in ("to", "text"))
    if not to or not text:
        raise InvalidRequestError("'to' and 'text' are required")
    if to == "user":
        return book.tell(text)
    engine = as_engine(service)
    try:
        question = find_question(engine, to)
    except NotFoundError:
        question = None
    if question is not None:
        if question.is_approval:
            raise InvalidRequestError(
                "This approval is for the user to give"
                if caller.kind == "gem"
                else "This is an approval, not a question to answer in words"
            )
        answer_question(question, text, user=caller.name)
        where = question.creature.graph_id
        book.follow(session_path(service, where), always=False)
        word = session_name(service, where)
        did = {"do": "answered", "session": word, "text": text}
        return Outcome(f"{question.creature.name} has your answer.", did=did)

    target = await targets.resolve(to)
    if target.session_id == caller.home:
        raise InvalidRequestError("That is your own session. To the user: to='user'")
    book.follow(session_path(service, target.session_id), always=False)
    did = {"do": "wrote", "session": target.name, "text": text}
    if target.channel:
        await topology.send_to_channel(
            service, target.session_id, target.channel, text, sender=caller.name
        )
        return Outcome(f"Sent to #{target.channel} in {target.name}.", did=did)
    creature = target.creature
    busy = (creature.turn_status() or {}).get("state") == "running"
    await speak(engine, caller, creature, text)
    when = "reads it during its current turn" if busy else "has it"
    return Outcome(
        f"{creature.name} in {target.name} {when}. You are woken when the "
        "session ends its turn, fails or asks something.",
        did=did,
    )


async def speak(
    engine: Any,
    caller: Caller,
    creature: Any,
    text: str,
    reply: ReplyCapture | None = None,
) -> None:
    """Write to one creature, which is started if it is stopped."""
    if not creature.is_running:
        await engine.start(creature.creature_id)
    send_direct(creature, text, sender=caller.name, kind="kt_send", reply=reply)


__all__ = ["send", "speak"]
