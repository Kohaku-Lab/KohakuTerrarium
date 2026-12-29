"""``kt_send``: words to a creature, a channel, a question, a chat place or the user."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.modules.output.questions.model import is_question_id
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Post, Reach
from kohakuterrarium.studio.manage.change.subject import Subject
from kohakuterrarium.studio.manage.point.point import beside_a_link
from kohakuterrarium.studio.manage.rooms import manager_id
from kohakuterrarium.studio.manage.targets import Target, Targets
from kohakuterrarium.studio.manage.views import Member, SessionView, sessions
from kohakuterrarium.studio.sessions import topology
from kohakuterrarium.terrarium.attention.named import EVERYBODY, names_in
from kohakuterrarium.terrarium.service.direct import (
    Question,
    answer_question,
    question_of,
    send_direct,
    waits_with,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.page_links import page_address

logger = get_logger(__name__)

WOKEN = "You are woken when the session ends its turn, fails or asks something."
READ_LATER = (
    "The creatures there read it with their next turn; @name has one read it now."
)
WAITING = page_address("waiting")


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
        told = book.tell(text, files)
        hint = beside_a_link(service, text)
        return replace(told, text=f"{told.text} {hint}") if hint else told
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
    if written := _to_manager(service, caller, to, text):
        return written
    views = await sessions(service)
    # The id alone says which question it is; an address may stand before it.
    session, _, named = to.rpartition("/")
    asked = _asked(views, named)
    if asked is None and session and is_question_id(named):
        asked = _asked([await targets.bring_back(session)], named)
        if asked is None:
            raise NotFoundError(f"{named} has been answered or closed already")
    if asked is not None:
        return await _answer(service, caller, book, *asked, text)

    target = await targets.resolve(to, views)
    view = target.view
    if caller.home and caller.home in view.graphs:
        raise InvalidRequestError(
            "That is your own session. To the user: to='user'; to another creature or a "
            "channel in it, if there is one: its name or '#name' alone"
        )
    if target.member is not None:
        lives = letters.manager_of(as_engine(service), target.member.id)
        if written := _to_manager(service, caller, lives, text):
            return written
    did = {"do": "wrote", "session": view.word, "title": view.title, "text": text}
    if target.channel:
        said, held_for = await _say(service, caller, target, text, answers)
        if reads := _named_in(view, text):
            hears = book.follow(view, always=False)
            if not held_for:
                said += f" It is read now by {', '.join(reads)}."
                said += f" {WOKEN}" * hears
        elif not held_for:
            said += f" {READ_LATER}"
        room = {"room": f"{view.word}/#{target.channel}", "held_for": held_for}
        return Outcome(said, did=did, room=room)
    hears = book.follow(view, always=False)
    member = target.member
    said = await speak(service, caller, view, member, text)
    who = f"{member.name} in {view.word}"
    if said.asks:
        answer = f"{who} reads it later: it still waits for "
        if said.asks.get("for_user"):
            answer += f"the user to decide {said.asks['id']}: {said.asks['text']}"
        else:
            answer += (
                f"the answer to {said.asks['id']}: {said.asks['text']} To answer, "
                f"send to {said.asks['id']}."
            )
        return Outcome(answer, did=did)
    if said.held_for:
        answer = f"{who} {waits_for(said.held_for)}"
    else:
        answer = (
            f"{who} {'reads it during its current turn' if said.busy else 'has it'}."
        )
    return Outcome(f"{answer} {WOKEN}" if hears else answer, did=did)


def _named_in(view: SessionView, text: str) -> list[str]:
    """The creatures of a session that a message to one of its channels names."""
    called, _others = names_in(text, [one.name for one in view.members])
    if EVERYBODY in called:
        return [one.name for one in view.members]
    return sorted(called)


def _to_manager(service: Any, caller: Caller, name: str, text: str) -> Outcome | None:
    """Leave a letter for another manager, ``None`` when nobody is called so."""
    if not letters.write(as_engine(service), name, caller.name, text):
        return None
    return Outcome(
        f"{name} has it and reads it when it wakes next. It writes back if your words "
        "ask for something; do not wait for it.",
        did={
            "do": "wrote",
            "session": name,
            "title": name,
            "text": text,
            "letter_to": name,
        },
    )


def waits_for(machine: str) -> str:
    """What became of words to a creature whose machine is away."""
    return (
        f"is on {machine}, which is away now. The message waits and is delivered "
        f"once {machine} is back."
    )


def _asked(
    views: Sequence[SessionView], question_id: str
) -> tuple[SessionView, Question] | None:
    """The open question of that id, and the session it is of."""
    for view in views:
        for member in view.members:
            for question in member.questions:
                if question.is_called(question_id):
                    return view, question
    return None


async def _answer(
    service: Any,
    caller: Caller,
    book: Book,
    view: SessionView,
    question: Question,
    text: str,
) -> Outcome:
    if question.is_approval:
        raise InvalidRequestError(
            "This approval is for the user to give"
            if caller.kind == "gem"
            else "This is an approval, not a question to answer in words"
        )
    if isinstance(question.creature, Member):
        await answer_there(service, caller.name, question, text=text)
    else:
        answer_question(question, text, user=caller.name)
    book.follow(view, always=False)
    did = "wrote" if question.for_user else "answered"
    did = {"do": did, "session": view.word, "title": view.title, "text": text}
    who = question.creature.name
    if not question.for_user:
        return Outcome(f"{who} has your answer.", did=did)
    kept = (
        f"Your words are on the card of {question.id}, under your name, for the user to "
        f"read. The user decides this one; it is open under [For you to decide]({WAITING}). "
        f"{who} has not read them: to tell it something, send to {view.word}/{who}."
    )
    return Outcome(kept, did=did)


async def answer_there(
    service: Any, user: str, question: Question, **answer: Any
) -> None:
    """Answer what a creature of another machine asks, or close it."""
    member = question.creature
    if member.away:
        raise ConflictError(
            f"{member.name} is on {member.machine}, which is away now, so it cannot be "
            f"answered. Try again once {member.machine} is back"
        )
    await link.ask(
        as_engine(service),
        "answer",
        machine=member.machine,
        creature_id=member.id,
        question_id=question.id,
        user=user,
        **answer,
    )


async def _say(
    service: Any, caller: Caller, target: Target, text: str, answers: str
) -> tuple[str, list[str]]:
    """Send to a channel; what the caller is told, and the machines that get it later."""
    view, channel = target.view, target.channel
    sender_id = manager_id(caller.kind, caller.id)
    if view.far:
        engine = as_engine(service)
        sent = await link.ask(
            engine,
            "say",
            session_id=view.id,
            channel=channel,
            text=text,
            sender=caller.name,
            sender_id=sender_id,
            reply_to=answers or None,
        )
        message_id, held_for = sent["message_id"], sent["held_for"]
    else:
        sent = await topology.send_to_channel(
            service,
            view.id,
            channel,
            text,
            sender=caller.name,
            sender_id=sender_id,
            reply_to=answers or None,
        )
        message_id, held_for = sent.message_id, sent.held_for
    said = f"Sent to #{channel} in {view.word}."
    if held_for:
        machines = " and ".join(held_for)
        said += f" {machines} is away now and gets it once it is back."
        return said, list(held_for)
    if answers and not await _quotes(service, target, message_id):
        said += f" It quotes nothing: there is no message #{answers}."
    return said, []


async def _quotes(service: Any, target: Target, message_id: str) -> bool:
    """Whether the message just sent found the one it answers."""
    view, channel = target.view, target.channel
    if view.far:
        engine = as_engine(service)
        rows = await link.ask(
            engine, "channel", session_id=view.id, channel=channel, last=20
        )
    else:
        rows = await service.channel_history(view.id, channel, limit=20)
    return any(r["message_id"] == message_id and r.get("quote") for r in rows)


@dataclass(frozen=True)
class Spoken:
    """How words to a creature fared: what it does, or the machine they wait for."""

    busy: bool = False
    # The question that it waits with, see :func:`waits_with`.
    asks: dict[str, Any] | None = None
    held_for: str = ""


async def speak(
    service: Any,
    caller: Caller,
    view: SessionView,
    member: Member,
    text: str,
    *,
    kind: str = "kt_send",
    reply: ReplyCapture | None = None,
) -> Spoken:
    """Write to one creature, which is started if it is stopped.

    ``reply`` collects the answer of one on this computer. For a machine that is away
    the message waits.
    """
    if (view.started_by.get("kind"), view.started_by.get("id")) == (
        caller.kind,
        caller.id,
    ):
        await lend_model(service, caller, view, view.members)
    engine, creature = as_engine(service), member.creature
    if creature is None:
        said = await link.ask(
            engine,
            "write",
            machine=member.machine,
            session_id=member.graph_id,
            creature_id=member.id,
            text=text,
            sender=caller.name,
            kind=kind,
        )
        return Spoken(**said)
    question = question_of(creature)
    asks = question is not None and not question.is_approval
    busy = (creature.turn_status() or {}).get("state") == "running"
    if not creature.is_running:
        await engine.start(creature.creature_id)
    send_direct(creature, text, sender=caller.name, kind=kind, reply=reply)
    await until_kept(creature.agent)
    return Spoken(busy, waits_with(question) if asks else None)


async def lend_model(
    service: Any, caller: Caller, view: SessionView, creatures: Sequence[Member]
) -> None:
    """Give the caller's model to those of its ``creatures`` that have none.

    They have none when neither their config nor a default names one.
    """
    for one in creatures if caller.model else ():
        if one.model or one.guest or one.away:
            continue
        try:
            if view.far:
                about = Subject(view.id, view.word, one.graph_id, one.id, one.name)
                wanted = {"subject": vars(about), "args": {"model": caller.model}}
                await link.ask(as_engine(service), "change", action="model", **wanted)
            else:
                await service.switch_model(one.id, caller.model)
            one.model = caller.model
        except Exception as exc:  # noqa: BLE001 - its turn then says what is missing
            logger.warning(
                "A creature without a model could not take the one of its manager",
                creature=one.name,
                error=str(exc),
            )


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


__all__ = ["WOKEN", "Spoken", "answer_there", "send", "speak", "waits_for"]
