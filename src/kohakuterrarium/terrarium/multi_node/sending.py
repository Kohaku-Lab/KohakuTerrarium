"""Messages of a user to the workers: one for a worker that is silent or away waits."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict, dataclass, field
from itertools import count
from typing import Any

from kohakuterrarium.laboratory._internal.app.heard import NodeSilentError, while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestEndedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.delivery.shelf import ShelfLine
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a worker is asked for a session that it did not have.
ASK_AGAIN_SECONDS = 60.0

Send = Callable[[Any, "Message"], Awaitable[Any]]
_SENDS: dict[str, Send] = {}

_made = count()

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
    # Its worker was there and did not take it: later messages go past it.
    passed: bool = False
    # How often it was written down, and how many of those outlast a power cut.
    written: int = 0
    secured: int = 0
    asked_at: float | None = None
    answer: Any = None
    failure: Exception | None = None
    # Which of two that were typed within one tick of the clock came first.
    made: int = field(default_factory=lambda: next(_made))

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

    What waited for one worker arrives in the order it was typed, whatever its target.

    One that cannot be delivered waits without a time limit. A target that is not
    found is waited for once its worker was silent or away: its session may still be
    resumed there. So is one that ``is_missed``: its worker is back without it.
    ``home(target)`` names the worker that has a target now.

    After :meth:`keep_on` a message is on disk until it arrived, failed or was taken
    back, and the first use after a start goes on with those of the process before.
    ``renew`` gives the rights that a sender has now, ``None`` for one who has none.
    """

    def __init__(
        self,
        sender: Any,
        workers: Mapping[str, Any],
        home: Callable[[Target], str | None],
        *,
        is_missed: Callable[[Target], bool] = lambda _target: False,
        retry: float | None = None,
    ) -> None:
        # Called when a message begins to wait, is another one or waits no more.
        self.on_change: list[Callable[[], None]] = []
        self.on_arrived: list[Callable[[Message], None]] = []
        self.renew: Callable[[CommandAuthority], CommandAuthority | None] | None = None
        self._line: ShelfLine | None = None
        self._sender = sender
        self._workers = workers
        self._home = home
        self._is_missed = is_missed
        self._restored = False
        self._held = HeldMessages(
            self._deliver,
            self._give_up,
            pack=lambda _target, message: message.to_data(),
            unpack=_unpacked,
            retry_seconds=retry,
            on_change=self._tell,
        )

    def _tell(self) -> None:
        for tell in tuple(self.on_change):
            tell()

    def keep_on(self, line: ShelfLine) -> None:
        """Keep messages on ``line``; those there go on at the first use."""
        self._line = line

    def restore(self) -> None:
        """Go on with the messages of the process before; call it in the loop."""
        if self._restored or self._line is None:
            return
        self._restored = True
        self._held.keep_on(self._line)

    def try_now(self) -> None:
        """Try again at once what waits: a creature is somewhere else now."""
        self._held.try_now()

    def keep(self, message: Message) -> None:
        """Have a message on disk before it is sent, or again after a change."""
        self.restore()
        if message.waited:
            self._tell()
        if self._line is None:
            return
        message.written += 1
        if message.number is None:
            message.number = self._line.put(message.to_data())
        else:
            self._line.change(message.number, message.to_data())

    async def secure(self, message: Message) -> None:
        """Return once a message that was kept outlasts a power cut.

        Whoever is told that it waits, or was sent, is told after this.
        """
        written = message.written
        if self._line is None or message.secured >= written:
            return
        await asyncio.to_thread(self._line.secure)
        message.secured = max(message.secured, written)

    def settle(self, message: Message) -> None:
        """Take a message that was only kept off the disk: it need not be sent."""
        if message.number is not None and self._line is not None:
            self._line.take_off(message.number)

    def put(self, message: Message) -> asyncio.Future[Delivery]:
        """Send behind the messages before; the future says how the first try went.

        A message is told to wait once it outlasts a power cut.
        """
        if message.number is None:
            self.keep(message)
        first = self._held.put(message.target, message, message.number)
        return asyncio.ensure_future(self._answer(message, first))

    async def _answer(
        self, message: Message, first: asyncio.Future[Delivery]
    ) -> Delivery:
        how = await first
        if how is Delivery.HELD:
            await self.secure(message)
        return how

    def has_waiting(self, target: Target) -> bool:
        self.restore()
        return self._held.has_waiting(target)

    def waiting(self, target: Target | None = None) -> list[Message]:
        """The messages for a target in order, or those for all of them."""
        self.restore()
        if target is None:
            found = [message for _target, message in self._held.everything()]
        else:
            found = self._held.waiting(target)
        return [message for message in found if not self._sent_elsewhere(message)]

    def withdraw(self, message: Message, *, also_later: bool = False) -> bool:
        """Take back a message that waits; False when it is gone or on its way.

        With ``also_later``, one on its way that does not arrive is taken back then.
        """
        return self._held.withdraw(message.target, message, also_later=also_later)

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

    async def _deliver(self, _target: Target, message: Message) -> Delivery:
        node = self.home_of(message)
        worker = self._workers.get(node)
        if worker is None:
            message.passed = False
            return self._wait(message)
        if message.waited and not self._may_ask(message):
            return self._wait(message)
        if self._is_behind(message, node):
            return self._wait(message)
        waited = message.waited
        outcome = await self._try(message, node, worker)
        if waited and outcome is not Delivery.HELD:
            # The next one typed for this worker, which may be for another target.
            self._held.try_now()
        return outcome

    def _is_behind(self, message: Message, node: str) -> bool:
        """Whether something typed before it still waits for the same worker."""
        return any(
            other.waited
            and not other.passed
            and (other.typed_at, other.made) < (message.typed_at, message.made)
            and self.home_of(other) == node
            for _target, other in self._held.everything()
        )

    async def _try(self, message: Message, node: str, worker: Any) -> Delivery:
        if message.waited and not self._renew_rights(message):
            message.passed = True
            return Delivery.HELD
        # Asked before, since a resume may end while the answer is on its way.
        missed = self._is_missed(message.target)
        with typing_as(message.rights):
            trying = asyncio.ensure_future(_SENDS[message.kind](worker, message))
        message.asked_at = time.monotonic()
        try:
            message.answer = await while_heard(self._sender, node, trying)
        except (RequestAbortedError, NodeLostError, NodeSilentError):
            message.passed = False
            return self._wait(message, ask=True)
        except (KeyError, NodeOperationError, ServiceNotAvailableError) as exc:
            if message.waited or missed or self._is_missed(message.target):
                message.passed = True
                return self._wait(message)
            message.failure = exc
        except RequestEndedError as exc:
            message.failure = exc
        except RequestTimeoutError:
            message.passed = True
            return self._wait(message, ask=True)
        except Exception as exc:
            message.failure = exc
        else:
            for tell in tuple(self.on_arrived):
                tell(message)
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
            and self._line is not None
            and self._line.is_gone(message.number)
        )

    @staticmethod
    def _wait(message: Message, *, ask: bool = False) -> Delivery:
        """Have a message wait; with ``ask`` its worker is asked at the next chance."""
        message.waited = True
        if ask:
            message.asked_at = None
        return Delivery.HELD

    async def _give_up(self, target: Target, message: Message) -> bool:
        logger.warning(
            "a message that waited for its machine is given up",
            target=str(target),
            machine=self.home_of(message),
            reason=str(message.failure),
        )
        return True


def _unpacked(data: Mapping[str, Any], number: int) -> tuple[Target, Message]:
    message = Message.from_data(data, number)
    if message.kind not in _SENDS:
        raise ValueError(f"no known kind: {message.kind!r}")
    return message.target, message


__all__ = ["Message", "MessagesToWorkers", "Target", "sends"]
