"""Input at the server for a creature whose machine is silent or away."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.node.attach.input_ops import (
    ANSWERS,
    CONFIRMS_INPUT,
    answers_before,
)
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.terrarium.multi_node.sending import Message, sends


@dataclass
class ChatPlace:
    """The arguments an ``attach.chat`` stream was opened with."""

    session_id: str
    creature_id: str
    called: str

    def to_args(self, authority: CommandAuthority) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "creature_id": self.creature_id,
            "called": self.called,
            "authority": authority.identity(),
        }


def confirmed_as(frame: dict[str, Any], sent_as: str | None = None) -> dict[str, Any]:
    """``frame`` with the id under which its machine takes it once."""
    return {**frame, CONFIRMS_INPUT: sent_as or uuid4().hex}


def answers_alone(answers: list[dict[str, Any]], target: Any) -> dict[str, Any]:
    """An input that says nothing and carries ``answers`` to the creature ``target``."""
    frame = {"type": "input", "target": target, "content": "", ANSWERS: answers}
    return confirmed_as(frame)


def input_message(
    authority: CommandAuthority, place: ChatPlace, node: str, frame: dict[str, Any]
) -> Message:
    """An input as a message that needs no client any more.

    ``frame`` comes from :func:`confirmed_as`; ``node`` is the machine that had the
    creature last.
    """
    body = {"session_id": place.session_id, "called": place.called, "frame": frame}
    return Message("input", place.creature_id, body, node, authority)


@sends("input")
async def _send_input(worker: Any, message: Message) -> Any:
    body, creature = message.body, message.target
    place = ChatPlace(body["session_id"], creature, body["called"])
    args = {**place.to_args(message.rights), "frame": body["frame"]}
    return await worker.node_call("attach.input", args, creature=creature)


def _held(service: Any, creature_id: str | None = None) -> Iterator[Message]:
    messages = getattr(service, "messages", None)
    waiting = messages.waiting(creature_id) if messages is not None else ()
    return (message for message in waiting if message.kind == "input")


def _says_something(message: Message) -> bool:
    """Whether it is more than answers to questions, which stand at their question."""
    return bool(message.body["frame"].get("content"))


def _shown(service: Any, message: Message) -> dict[str, Any]:
    frame = message.body["frame"]
    return {
        "event_id": frame.get("event_id"),
        "creature_id": message.target,
        "content": frame.get("content"),
        "typed_at": message.typed_at,
        "machine": service.messages.home_of(message),
    }


def waiting_inputs(service: Any, creature_id: str) -> list[dict[str, Any]]:
    """The inputs that wait for a creature's machine, in the order they arrive in."""
    waiting = _held(service, creature_id)
    return [_shown(service, message) for message in waiting if _says_something(message)]


def inputs_of_session(service: Any, session_id: str) -> list[dict[str, Any]]:
    """The inputs typed in a session that wait for a machine, the first one first."""
    waiting = [
        message
        for message in _held(service)
        if message.body["session_id"] == session_id and _says_something(message)
    ]
    waiting.sort(key=lambda message: message.typed_at)
    return [_shown(service, message) for message in waiting]


def held_answers(service: Any, creature_id: str) -> list[dict[str, Any]]:
    """The answers to questions that wait for a creature's machine, alone or with an input."""
    return [
        {
            "event_id": one.get("event_id"),
            "action_id": one.get("action_id") or one.get("name") or "",
            "values": one.get("values") or one.get("data") or {},
            "machine": service.messages.home_of(message),
        }
        for message in _held(service, creature_id)
        for one in answers_before(message.body["frame"])
    ]


def answers_held(service: Any) -> set[str]:
    """The ids of all questions with an answer that waits for a machine."""
    given = (answers_before(message.body["frame"]) for message in _held(service))
    return {str(one.get("event_id")) for answers in given for one in answers}


def held_now(service: Any) -> list[Any]:
    """What tells one state of all that waits for machines from another."""
    return [
        [
            message.target,
            message.body["frame"].get("event_id"),
            message.typed_at,
            answers_before(message.body["frame"]),
        ]
        for message in _held(service)
    ]


def addressee(service: Any, session_id: str, called: str) -> tuple[str, str] | None:
    """The creature id and machine of an input that waits, by the names it was sent to.

    A server that was started again may know a creature from nothing else.
    """
    for message in _held(service):
        if message.body["session_id"] != session_id:
            continue
        if called in (message.target, message.body["called"]):
            return message.target, service.messages.home_of(message)
    return None


def saved_addressee(
    service: Any, session_id: str, called: str
) -> tuple[str, str] | None:
    """The creature id and machine in the copy of a session whose machine is away.

    Reads the file of the copy (requires blocking).
    """
    mirror = getattr(service, "mirror", None)
    node = mirror.owner_of(session_id) if mirror is not None else ""
    if not node or node == HOST_NODE or node in service.connected_nodes():
        return None
    meta = read_session_meta(mirror.path_of(session_id), keys=(MANIFEST_KEY,))
    for creature in (meta.get(MANIFEST_KEY) or {}).get("creatures") or ():
        if called in (creature["creature_id"], creature["name"]):
            return creature["creature_id"], node
    return None


def take_back(service: Any, creature_id: str, event_id: str) -> bool:
    """Withdraw a waiting input; False when it is gone or on its way."""
    for message in _held(service, creature_id):
        if message.body["frame"].get("event_id") == event_id:
            return service.messages.withdraw(message)
    return False


def take_answer_back(service: Any, creature_id: str, event_id: str) -> None:
    """Have no waiting input carry the answer to the question ``event_id`` any more."""
    for message in list(_held(service, creature_id)):
        given = answers_before(message.body["frame"])
        left = [one for one in given if one.get("event_id") != event_id]
        if len(left) == len(given):
            continue
        if not left and not _says_something(message):
            service.messages.withdraw(message, also_later=True)
            continue
        message.body["frame"] = {**message.body["frame"], ANSWERS: left}
        service.messages.keep(message)


__all__ = [
    "ChatPlace",
    "addressee",
    "answers_alone",
    "answers_held",
    "confirmed_as",
    "held_answers",
    "held_now",
    "input_message",
    "inputs_of_session",
    "saved_addressee",
    "take_answer_back",
    "take_back",
    "waiting_inputs",
]
