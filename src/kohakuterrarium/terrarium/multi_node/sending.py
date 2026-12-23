"""Messages of a user to the workers: one for a worker that is silent or away waits."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestEndedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a worker is asked for a session that it did not have.
ASK_AGAIN_SECONDS = 60.0

Send = Callable[[Any, "Message"], Awaitable[Any]]
_SENDS: dict[str, Send] = {}

# A creature id, or a session id and a channel.
Target = str | tuple[str, str]


def sends(kind: str) -> Callable[[Send], Send]:
    """Register how a worker is given a message of a kind.

    The function may run twice for one message; the worker must take it once.
    """

    def register(send: Send) -> Send:
        _SENDS[kind] = send
        return send

    return register


@dataclass(eq=False)
class Message:
    """One message of a user on its way, with the rights of who typed it.

    ``body`` is JSON data for the function of its ``kind``. ``node`` is the worker
    that had the target last.
    """

    kind: str
    target: Target
    body: dict[str, Any]
    node: str
    rights: CommandAuthority = field(default_factory=CommandAuthority)
    typed_at: float = field(default_factory=time.time)
    number: int | None = None
    waited: bool = False
    asked_at: float | None = None
    answer: Any = None
    failure: Exception | None = None

    def to_data(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "body": self.body,
            "node": self.node,
            "rights": asdict(self.rights),
            "typed_at": self.typed_at,
        }

    @classmethod
    def from_data(cls, data: Mapping[str, Any], number: int) -> "Message":
        """A message of an earlier process, which waited."""
        target = data["target"]
        return cls(
            data["kind"],
            tuple(target) if isinstance(target, list) else target,
            data["body"],
            data["node"],
            CommandAuthority.from_body(data["rights"]),
            data["typed_at"],
            number,
            waited=True,
        )


class MessagesToWorkers:
    """Sends the messages of each target in order, with the rights of their senders.

    One that cannot be delivered waits without a time limit. A target that is not
    found is waited for once its worker was silent or away: its session may still be
    resumed there. ``home(target)`` names the worker that has a target now.

    With a ``shelf`` a message is on disk until it arrived, failed or was taken back,
    and the first use after a start goes on with those of the process before.
    ``renew`` gives the rights that a sender has now, ``None`` for one who has none.
    """

    def __init__(
        self,
        sender: Any,
        workers: Mapping[str, Any],
        home: Callable[[Target], str | None],
        *,
        retry: float | None = None,
    ) -> None:
        self.shelf: MessageShelf | None = None
        self.renew: Callable[[CommandAuthority], CommandAuthority | None] | None = None
        self._sender = sender
        self._workers = workers
        self._home = home
        self._restored = False
        self._held = HeldMessages(
            self._deliver, self._give_up, hold_seconds=float("inf"), retry_seconds=retry
        )

    def restore(self) -> None:
        """Go on with the messages of the process before; call it in the loop."""
        if self._restored or self.shelf is None:
            return
        self._restored = True
        for one in self.shelf.everything():
            try:
                message = Message.from_data(one.message, one.number)
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("a waiting message is not understood", error=repr(exc))
                continue
            if message.kind not in _SENDS:
                logger.warning(
                    "a waiting message is of no known kind", kind=message.kind
                )
                continue
            self._held.put(message.target, message)

    def keep(self, message: Message) -> None:
        """Have a message on disk before it is sent, or again after a change."""
        self.restore()
        if self.shelf is None:
            return
        if message.number is None:
            message.number = self.shelf.put(message.to_data())
        else:
            self.shelf.change(message.number, message.to_data())

    def settle(self, message: Message) -> None:
        """Take a message off the disk: nothing has to be sent any more."""
        if message.number is not None and self.shelf is not None:
            self.shelf.take_off(message.number)

    def put(self, message: Message) -> asyncio.Future[Delivery]:
        """Send behind the messages before; the future says how the first try went."""
        if message.number is None:
            self.keep(message)
        return self._held.put(message.target, message)

    def has_waiting(self, target: Target) -> bool:
        self.restore()
        return self._held.has_waiting(target)

    def waiting(self, target: Target | None = None) -> list[Message]:
        """The messages for a target in order, or those for all of them."""
        self.restore()
        targets = self._held.targets() if target is None else [target]
        found = [message for one in targets for message in self._held.waiting(one)]
        return [message for message in found if not self._sent_elsewhere(message)]

    def withdraw(self, message: Message) -> bool:
        """Take back a message that waits; False when it is gone or on its way."""
        if not self._held.withdraw(message.target, message):
            return False
        self.settle(message)
        return True

    def forget(self, session_ids: set[str]) -> None:
        """Take back what waits for sessions that were deleted."""
        for message in self.waiting():
            if message.body.get("session_id") in session_ids:
                self.withdraw(message)

    def home_of(self, message: Message) -> str:
        """The worker that a message goes to, as far as is known now."""
        return self._home(message.target) or message.node

    def close(self) -> None:
        """Stop sending; what is on disk stays there."""
        self._held.close()
        if self.shelf is not None:
            self.shelf.close()

    async def _deliver(self, _target: Target, message: Message) -> Delivery:
        outcome = await self._try(message)
        if outcome in (Delivery.ARRIVED, Delivery.LOST):
            self.settle(message)
        return outcome

    async def _try(self, message: Message) -> Delivery:
        node = self.home_of(message)
        worker = self._workers.get(node)
        if worker is None or (message.waited and not self._may_ask(message)):
            return self._wait(message)
        if self._sent_elsewhere(message):
            return Delivery.WITHDRAWN
        if message.waited and not self._renew_rights(message):
            return Delivery.HELD
        with typing_as(message.rights):
            trying = asyncio.ensure_future(_SENDS[message.kind](worker, message))
        message.asked_at = time.monotonic()
        try:
            message.answer = await while_heard(self._sender, node, trying)
        except (RequestAbortedError, NodeLostError):
            return self._wait(message, ask=True)
        except (KeyError, ServiceNotAvailableError) as exc:
            if message.waited:
                return Delivery.HELD
            message.failure = exc
        except RequestEndedError as exc:
            message.failure = exc
        except RequestTimeoutError:
            return self._wait(message, ask=True)
        except Exception as exc:
            message.failure = exc
        else:
            return Delivery.ARRIVED
        return Delivery.LOST

    def _renew_rights(self, message: Message) -> bool:
        """Give a message the rights its sender has now; False when there are none."""
        if self.renew is None:
            return True
        try:
            rights = self.renew(message.rights)
        except Exception:
            logger.exception("the rights of a sender are unknown, its message waits")
            return False
        if rights is None:
            return False
        message.rights = rights
        return True

    def _may_ask(self, message: Message) -> bool:
        """Whether to try now: a worker that lacked the target is asked now and then."""
        return (
            message.asked_at is None
            or self._home(message.target) is not None
            or time.monotonic() - message.asked_at >= ASK_AGAIN_SECONDS
        )

    def _sent_elsewhere(self, message: Message) -> bool:
        return (
            message.waited
            and message.number is not None
            and self.shelf is not None
            and self.shelf.is_gone(message.number)
        )

    @staticmethod
    def _wait(message: Message, *, ask: bool = False) -> Delivery:
        """Have a message wait; with ``ask`` its worker is asked at the next chance."""
        message.waited = True
        if ask:
            message.asked_at = None
        return Delivery.HELD

    def _give_up(self, target: Target, message: Message) -> None:
        logger.warning(
            "a message that waited for its machine is given up",
            target=str(target),
            machine=self.home_of(message),
            reason=str(message.failure),
        )


__all__ = ["Message", "MessagesToWorkers", "Target", "sends"]
