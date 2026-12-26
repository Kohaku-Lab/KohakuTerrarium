"""What a client typed, until the machine of its creature has it."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.studio.attach.held_inputs import (
    ChatPlace,
    answers_alone,
    confirmed_as,
    input_message,
)
from kohakuterrarium.studio.node.attach.input_ops import (
    ANSWERS,
    CONFIRMS_INPUT,
    INPUT_TAKEN,
    answers_before,
)
from kohakuterrarium.studio.node.attach.widget_frames import CONFIRMS
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.sending import Message
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a machine that holds an unconfirmed input is looked at.
_LOOK_SECONDS = 1.0

SayToClient = Callable[[dict[str, Any]], Awaitable[None]]


@dataclass
class _Open:
    stream: NodeStream
    message: Message
    told: bool = False

    @property
    def frame(self) -> dict[str, Any]:
        return self.message.body["frame"]


@dataclass
class _Answer:
    """An answer to a question, and where the creature that asked is."""

    place: ChatPlace
    node: str
    frame: dict[str, Any]


class TypedInputs:
    """Sends the frames of one client and keeps each input until it is confirmed.

    The client hears when an input waits for a silent machine. An input that is not
    confirmed when the client or the machine leaves is sent on without the client,
    by the next server process if need be; the machine takes it once. It carries the
    answers to questions that were given before it and are not confirmed either, so
    that they still count. Answers with no input after them are sent on by themselves.

    A client that puts ``confirm`` in an input gets the frame ``input_taken`` with
    that id once it need not keep the input itself.
    """

    def __init__(
        self, service: Any, authority: CommandAuthority, say: SayToClient
    ) -> None:
        self._service = service
        self._authority = authority
        self._say = say
        self._messages = getattr(service, "messages", None)
        self._open: dict[str, _Open] = {}
        # The answers that the machine did not acknowledge, by their question.
        self._answers: dict[str, _Answer] = {}
        # The ids that the machine confirms and the client waits for.
        self._asked: set[str] = set()
        self._watching: asyncio.Task | None = None

    async def send(
        self, stream: NodeStream, place: ChatPlace, frame: dict[str, Any]
    ) -> None:
        """Pass on a frame of the client to the machine of ``stream``."""
        kind = frame.get("type")
        if settings := getattr(self._service, "host_settings", None):
            settings.heed(stream.node, frame)
        asked = frame.get(CONFIRMS_INPUT) if kind == "input" else None
        if self._messages is None or not stream.setup.get(CONFIRMS_INPUT):
            if asked:
                self._asked.add(asked)
            await stream.send(frame)
            return
        kept: Message | None = None
        if kind == "input":
            # Under the client's own id one that is sent again is known everywhere.
            frame = confirmed_as(self._after_answers(frame), _id_of_client(frame))
            sent_as = frame[CONFIRMS_INPUT]
            message = input_message(self._authority, place, stream.node, frame)
            if self._messages.has_waiting(place.creature_id):
                self._send_on(message)
                await self._confirm(asked, message)
                return
            self._messages.keep(message)
            kept = message
            one = _Open(stream, message)
            self._open[sent_as] = one
            if self._watching is None or self._watching.done():
                self._watching = asyncio.create_task(self._watch())
        elif kind in ("input_cancel", "input_edit") and frame.get("event_id"):
            self._change(kind, frame)
        elif kind == "ui_reply" or (kind == "widget_msg" and frame.get(CONFIRMS)):
            answer = _Answer(place, stream.node, frame)
            self._answers[str(frame.get("event_id"))] = answer
        await stream.send(frame)
        await self._confirm(asked, kept)

    async def hold(self, node: str, place: ChatPlace, frame: dict[str, Any]) -> bool:
        """Send an input to a machine whose stream is not open yet; the client hears
        that it waits. False for what only a stream can carry."""
        if self._messages is None or frame.get("type") != "input":
            return False
        if settings := getattr(self._service, "host_settings", None):
            settings.heed(node, frame)
        asked = frame.get(CONFIRMS_INPUT)
        frame = confirmed_as(self._after_answers(frame), _id_of_client(frame))
        message = input_message(self._authority, place, node, frame)
        self._send_on(message)
        await self._confirm(asked, message)
        await self._say(_waits(frame, node, place.called))
        return True

    def _after_answers(self, frame: dict[str, Any]) -> dict[str, Any]:
        """An input with the open answers to the same creature, unless it has its own."""
        target = frame.get("target")
        open_ones = [one.frame for one in self._answers.values()]
        given = [one for one in open_ones if one.get("target") == target]
        return {ANSWERS: given, **frame} if given else frame

    async def _confirm(self, asked: str | None, message: Message | None) -> None:
        if asked and message is not None:
            await self._messages.secure(message)
            await self._say({"type": INPUT_TAKEN, "id": asked})

    def _change(self, kind: str, change: dict[str, Any]) -> None:
        """Apply the edit or cancellation of an input that is not confirmed."""
        for sent_as, one in list(self._open.items()):
            if one.frame.get("event_id") != change.get("event_id"):
                continue
            if kind == "input_cancel":
                del self._open[sent_as]
                self._messages.settle(one.message)
            else:
                one.frame["content"] = change.get("content")
                self._messages.keep(one.message)

    def came(self, frame: dict[str, Any]) -> bool:
        """Look at a frame of a machine; True when it is not for the client."""
        if frame.get("type") in ("ui_reply_ack", "widget_ack"):
            self._answers.pop(str(frame.get("event_id")), None)
        if frame.get("type") != INPUT_TAKEN:
            return False
        taken = frame.get("id")
        one = self._open.pop(taken, None)
        if one is not None:
            self._messages.settle(one.message)
        if taken in self._asked:
            self._asked.remove(taken)
            return False
        return True

    async def _watch(self) -> None:
        while self._open:
            for one in list(self._open.values()):
                if one.told or one.stream.patience() > 0:
                    continue
                one.told = True
                await self._messages.secure(one.message)
                try:
                    called = one.message.body["called"]
                    await self._say(_waits(one.frame, one.stream.node, called))
                except Exception as exc:
                    logger.debug("the client left", error=str(exc))
                    return
            await asyncio.sleep(_LOOK_SECONDS)

    def close(self) -> None:
        """Send on what is not confirmed; call it once the streams are closed."""
        if self._watching is not None:
            self._watching.cancel()
        for one in self._open.values():
            self._send_on(one.message)
            for answer in answers_before(one.frame):
                self._answers.pop(str(answer.get("event_id")), None)
        self._open.clear()
        for answer in self._answers.values():
            frame = answers_alone([answer.frame], answer.frame.get("target"))
            self._send_on(
                input_message(self._authority, answer.place, answer.node, frame)
            )
        self._answers.clear()

    def _send_on(self, message: Message) -> None:
        self._messages.put(message).add_done_callback(partial(_note, message))


def _id_of_client(frame: dict[str, Any]) -> str | None:
    given = frame.get("event_id")
    return given if isinstance(given, str) else None


def _note(message: Message, sending: asyncio.Future[Delivery]) -> None:
    if not sending.cancelled() and sending.result() is Delivery.LOST:
        logger.warning(
            "input not delivered",
            creature_id=message.target,
            machine=message.node,
            reason=str(message.failure),
        )


def _waits(frame: dict[str, Any], node: str, called: str) -> dict[str, Any]:
    return {
        "type": "input_waits",
        "source": frame.get("target") or called,
        "event_id": frame.get("event_id"),
        "machine": node,
        "ts": time.time(),
    }


__all__ = ["TypedInputs"]
