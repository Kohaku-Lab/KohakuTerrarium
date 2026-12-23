"""What a client typed, until the machine of its creature has it."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.studio.node.attach.input_ops import CONFIRMS_INPUT, INPUT_TAKEN
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a machine that holds an unconfirmed input is looked at.
_LOOK_SECONDS = 1.0

SayToClient = Callable[[dict[str, Any]], Awaitable[None]]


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


@dataclass
class _Open:
    stream: NodeStream
    place: ChatPlace
    frame: dict[str, Any]
    told: bool = False


class TypedInputs:
    """Sends the frames of one client and keeps each input until it is confirmed.

    The client hears when an input waits for a silent machine. An input that is not
    confirmed when the client or the machine leaves is sent on without the client;
    the machine takes it once.
    """

    def __init__(
        self, service: Any, authority: CommandAuthority, say: SayToClient
    ) -> None:
        self._service = service
        self._authority = authority
        self._say = say
        self._messages = getattr(service, "messages", None)
        self._open: dict[str, _Open] = {}
        self._watching: asyncio.Task | None = None

    async def send(
        self, stream: NodeStream, place: ChatPlace, frame: dict[str, Any]
    ) -> None:
        """Pass on a frame of the client to the machine of ``stream``."""
        if self._messages is None or not stream.setup.get(CONFIRMS_INPUT):
            await stream.send(frame)
            return
        kind = frame.get("type")
        if kind == "input":
            sent_as = uuid4().hex
            frame = {**frame, CONFIRMS_INPUT: sent_as}
            one = _Open(stream, place, frame)
            if self._messages.has_waiting(place.creature_id):
                self._send_on(one)
                return
            self._open[sent_as] = one
            if self._watching is None or self._watching.done():
                self._watching = asyncio.create_task(self._watch())
        elif kind in ("input_cancel", "input_edit") and frame.get("event_id"):
            self._change(kind, frame)
        await stream.send(frame)

    def _change(self, kind: str, change: dict[str, Any]) -> None:
        """Apply the edit or cancellation of an input that is not confirmed."""
        for sent_as, one in list(self._open.items()):
            if one.frame.get("event_id") != change.get("event_id"):
                continue
            if kind == "input_cancel":
                del self._open[sent_as]
            else:
                one.frame = {**one.frame, "content": change.get("content")}

    def came(self, frame: dict[str, Any]) -> bool:
        """Look at a frame of a machine; True when it is not for the client."""
        if frame.get("type") != INPUT_TAKEN:
            return False
        self._open.pop(frame.get("id"), None)
        return True

    async def _watch(self) -> None:
        while self._open:
            for one in list(self._open.values()):
                if one.told or one.stream.patience() > 0:
                    continue
                one.told = True
                try:
                    await self._say(_waits(one))
                except Exception as exc:
                    logger.debug("the client left", error=str(exc))
                    return
            await asyncio.sleep(_LOOK_SECONDS)

    def close(self) -> None:
        """Send on what is not confirmed; call it once the streams are closed."""
        if self._watching is not None:
            self._watching.cancel()
        for one in self._open.values():
            self._send_on(one)
        self._open.clear()

    def _send_on(self, one: _Open) -> None:
        node = one.stream.node
        creature = one.place.creature_id
        args = {**one.place.to_args(self._authority), "frame": one.frame}
        with typing_as(self._authority):
            message, sending = self._messages.put(
                creature,
                lambda worker: worker.node_call(
                    "attach.input", args, creature=creature
                ),
                lambda: self._service.home_of(creature) or node,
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


def _waits(one: _Open) -> dict[str, Any]:
    return {
        "type": "input_waits",
        "source": one.frame.get("target") or one.place.called,
        "event_id": one.frame.get("event_id"),
        "machine": one.stream.node,
        "ts": time.time(),
    }


__all__ = ["ChatPlace", "TypedInputs"]
