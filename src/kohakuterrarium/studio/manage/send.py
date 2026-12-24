"""``kt_send``: words to a creature, a channel, a question, a chat place or the user."""

import json
from pathlib import Path
from typing import Any

from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Post, Reach
from kohakuterrarium.studio.manage.targets import (
    Target,
    Targets,
    running,
    session_name,
    session_path,
)
from kohakuterrarium.studio.sessions import topology
from kohakuterrarium.terrarium.service.direct import (
    answer_question,
    find_question,
    question_of,
    send_direct,
)

WOKEN = "You are woken when the session ends its turn, fails or asks something."


async def send(
    service: Any,
    reach: Reach,
    caller: Caller,
    book: Book,
    targets: Targets,
    args: dict[str, Any],
) -> Outcome:
    """Deliver ``text`` under the caller's own name."""
    to = str(args.get("to") or "").strip()
    if not to and caller.kind == "gem":
        to = "user"
    text = str(args.get("text") or "").strip()
    files = _files(reach, args.get("files"))
    post = Post(
        text=text,
        files=files,
        react=str(args.get("react") or "").strip(),
        reply_to=str(args.get("reply_to") or "").strip(),
        act=_actions(args.get("act")),
    )
    if not to or not (text or files or post.react or post.act):
        raise InvalidRequestError("'to' and 'text' are required")
    if to == "user" and not post.only_chat:
        if not text:
            raise InvalidRequestError("Say in 'text' what the files are")
        return book.tell(text, files)
    posted = await book.post(to, post)
    if posted is not None:
        return posted
    if not text or post.react or post.act:
        raise InvalidRequestError(
            f"{to} takes 'text'; 'react', 'act' and files alone go to a chat place"
        )
    answers = post.reply_to.removeprefix("#")
    if answers and "/#" not in to:
        raise InvalidRequestError("Only a message of a channel is answered by its id")
    if files:
        raise InvalidRequestError(
            "Files go to the user or a chat app. To a creature, write their paths"
        )
    engine = as_engine(service)
    try:
        # The id alone says which question it is; an address may stand before it.
        question = find_question(engine, to.rpartition("/")[2])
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
        title = running(service).get(where, "")
        did = {"do": "answered", "session": word, "title": title, "text": text}
        return Outcome(f"{question.creature.name} has your answer.", did=did)

    target = await targets.resolve(to)
    if target.session_id == caller.home:
        raise InvalidRequestError("That is your own session. To the user: to='user'")
    hears = book.follow(session_path(service, target.session_id), always=False)
    title = running(service).get(target.session_id, "")
    did = {"do": "wrote", "session": target.name, "title": title, "text": text}
    if target.channel:
        sent = await topology.send_to_channel(
            service,
            target.session_id,
            target.channel,
            text,
            sender=caller.name,
            reply_to=answers or None,
        )
        said = f"Sent to #{target.channel} in {target.name}."
        if answers and not await _quotes(service, target, sent.message_id):
            said += f" It quotes nothing: there is no message #{answers}."
        return Outcome(said, did=did)
    creature = target.creature
    asks = question_of(creature)
    busy = (creature.turn_status() or {}).get("state") == "running"
    await speak(engine, caller, creature, text)
    if asks is not None and not asks.is_approval:
        return Outcome(
            f"{creature.name} in {target.name} reads it later: it still waits for the "
            f"answer to {asks.id}: {asks.text} To answer, send to {asks.id}.",
            did=did,
        )
    when = "reads it during its current turn" if busy else "has it"
    answer = f"{creature.name} in {target.name} {when}."
    return Outcome(f"{answer} {WOKEN}" if hears else answer, did=did)


async def _quotes(service: Any, target: Target, message_id: str) -> bool:
    """Whether the message just sent found the one it answers."""
    rows = await service.channel_history(target.session_id, target.channel, limit=20)
    return any(r["message_id"] == message_id and r.get("quote") for r in rows)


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


def _actions(given: Any) -> dict[str, dict[str, Any]]:
    """The actions a call names, each with its arguments; also when written as JSON."""
    if isinstance(given, str) and given.strip():
        try:
            given = json.loads(given)
        except ValueError:
            given = {given.strip(): {}}
    if not given:
        return {}
    if not isinstance(given, dict) or not all(
        isinstance(arguments, dict) for arguments in given.values()
    ):
        raise InvalidRequestError("'act' is {name: {argument: value}}")
    return given


def _files(reach: Reach, named: Any) -> list[str]:
    """The files a call names, as full paths of files that exist."""
    if not named:
        return []
    if not isinstance(named, list) or not all(isinstance(name, str) for name in named):
        raise InvalidRequestError("'files' is a list of full paths")
    for name in named:
        path = Path(name)
        if reach.refuses(name) or not (path.is_absolute() and path.is_file()):
            raise InvalidRequestError(f"There is no file {name!r}; give the full path")
    return named


__all__ = ["send", "speak"]
