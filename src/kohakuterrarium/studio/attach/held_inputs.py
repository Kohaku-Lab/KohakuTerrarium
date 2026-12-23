"""Input at the server for a creature whose machine is silent or away."""

import asyncio
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.studio.node.attach.input_ops import CONFIRMS_INPUT
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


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


def hand_over(
    service: Any,
    authority: CommandAuthority,
    place: ChatPlace,
    node: str,
    frame: dict[str, Any],
) -> tuple[Any, asyncio.Future[Delivery]]:
    """Send an input without its client, now or when a machine has the creature again.

    ``frame`` comes from :func:`confirmed_as`; ``node`` is the machine that had the
    creature last.
    """
    creature = place.creature_id
    args = {**place.to_args(authority), "frame": frame}
    with typing_as(authority):
        message, sending = service.messages.put(
            creature,
            lambda worker: worker.node_call("attach.input", args, creature=creature),
            lambda: service.home_of(creature) or node,
            {"input": frame, "typed_at": time.time()},
        )

    def note(done: asyncio.Future) -> None:
        if not done.cancelled() and done.result() is Delivery.LOST:
            logger.warning(
                "input not delivered",
                creature_id=creature,
                machine=node,
                reason=str(message.failure),
            )

    sending.add_done_callback(note)
    return message, sending


def _held(service: Any, creature_id: str) -> Iterator[tuple[Any, float]]:
    messages = getattr(service, "messages", None)
    if messages is None:
        return
    for message, seconds in messages.waiting(creature_id):
        if "input" in message.about:
            yield message, seconds


def waiting_inputs(service: Any, creature_id: str) -> list[dict[str, Any]]:
    """The inputs that wait for a creature's machine, in the order they arrive in."""
    return [
        {
            "event_id": message.about["input"].get("event_id"),
            "content": message.about["input"].get("content"),
            "typed_at": message.about["typed_at"],
            "machine": message.home(),
            "seconds_left": seconds,
        }
        for message, seconds in _held(service, creature_id)
    ]


def take_back(service: Any, creature_id: str, event_id: str) -> bool:
    """Withdraw a waiting input; False when it is gone or on its way."""
    for message, _seconds in _held(service, creature_id):
        if message.about["input"].get("event_id") == event_id:
            return service.messages.withdraw(creature_id, message)
    return False


__all__ = [
    "ChatPlace",
    "confirmed_as",
    "hand_over",
    "take_back",
    "waiting_inputs",
]
