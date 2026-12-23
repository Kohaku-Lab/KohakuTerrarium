"""Messages of a user to the workers: one for a worker that is silent or away waits."""

import asyncio
import contextvars
from collections.abc import Awaitable, Callable, Hashable, Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestEndedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(eq=False)
class Message:
    """One message on its way; ``attempt(worker)`` may run twice and counts once.

    ``about`` tells what it is to whoever lists what waits.
    """

    attempt: Callable[[Any], Awaitable[Any]]
    home: Callable[[], str]
    about: Mapping[str, Any] = field(default_factory=dict)
    context: contextvars.Context = field(default_factory=contextvars.copy_context)
    waited: bool = False
    answer: Any = None
    failure: Exception | None = None


class MessagesToWorkers:
    """Sends the messages of each target in order, with the rights of their senders.

    A target that is not found is waited for once its worker was silent or away: its
    session may still be resumed there.
    """

    def __init__(
        self, sender: Any, workers: Mapping[str, Any], *, retry: float | None = None
    ) -> None:
        self._sender = sender
        self._workers = workers
        self._held = HeldMessages(self._deliver, self._give_up, retry_seconds=retry)

    def put(
        self,
        target: Hashable,
        attempt: Callable[[Any], Awaitable[Any]],
        home: Callable[[], str],
        about: Mapping[str, Any] | None = None,
    ) -> tuple[Message, asyncio.Future[Delivery]]:
        """Send behind the messages before; the future says how the first try went."""
        message = Message(attempt, home, about or {})
        return message, self._held.put(target, message)

    def has_waiting(self, target: Hashable) -> bool:
        return self._held.has_waiting(target)

    def waiting(self, target: Hashable) -> list[tuple[Message, float]]:
        """The messages for a target in order, each with the seconds it may still wait."""
        return self._held.waiting(target)

    def withdraw(self, target: Hashable, message: Message) -> bool:
        """Take back a message that waits; False when it is gone or on its way."""
        return self._held.withdraw(target, message)

    def close(self) -> None:
        self._held.close()

    async def _deliver(self, _target: Hashable, message: Message) -> Delivery:
        node = message.home()
        worker = self._workers.get(node)
        if worker is None:
            return self._wait(message)
        trying = message.context.run(
            asyncio.ensure_future, _awaited(message.attempt, worker)
        )
        try:
            message.answer = await while_heard(self._sender, node, trying)
        except (RequestAbortedError, NodeLostError):
            return self._wait(message)
        except (KeyError, ServiceNotAvailableError) as exc:
            if message.waited:
                return Delivery.HELD
            message.failure = exc
        except RequestEndedError as exc:
            message.failure = exc
        except RequestTimeoutError:
            return self._wait(message)
        except Exception as exc:
            message.failure = exc
        else:
            return Delivery.ARRIVED
        return Delivery.LOST

    @staticmethod
    def _wait(message: Message) -> Delivery:
        message.waited = True
        return Delivery.HELD

    @staticmethod
    def _give_up(target: Hashable, message: Message) -> None:
        logger.warning(
            "a message that waited for its machine is given up",
            target=str(target),
            machine=message.home(),
            reason=str(message.failure or "it stayed away too long"),
        )


async def _awaited(attempt: Callable[[Any], Awaitable[Any]], worker: Any) -> Any:
    return await attempt(worker)


__all__ = ["Message", "MessagesToWorkers"]
