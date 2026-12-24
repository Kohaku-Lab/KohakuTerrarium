"""What the parts of a session that follow its records have in common on the worker."""

import asyncio
from abc import ABC, abstractmethod
from contextlib import suppress
from typing import Any

from kohakuterrarium.laboratory._internal.client import (
    RequestRefusedError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory.protocols import LabLink
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long the controller has to answer one message.
_ANSWER_SECONDS = 60.0
FIRST_RETRY_SECONDS = 0.5
_LAST_RETRY_SECONDS = 30.0


class NotTakenError(Exception):
    """The controller takes nothing of this session, now or at all."""


class Follower(ABC):
    """Sends what :meth:`note` names, on its own beside the records of a session.

    Everything there is gets compared at the start, after a lost connection and at the
    end.
    """

    def __init__(
        self, session_id: str, node: Any, namespace: str, target: str, *, what: str
    ) -> None:
        self._session_id = session_id
        self._node = node
        self._namespace = namespace
        self._target = target
        self._what = what
        self._loop = asyncio.get_running_loop()
        self._named: set[Any] = set()
        self._compare = True
        self._ending = False
        self._whole = False
        # Whether the controller is too old to take any.
        self.refused = False
        # Whether it wants none of this session, which it has from elsewhere now.
        self.unwanted = False
        # Set while there is nothing to send.
        self.idle = asyncio.Event()
        self._wake = asyncio.Event()
        self._wake.set()
        self._task = self._loop.create_task(self._run())
        self._task.add_done_callback(lambda _: self.idle.set())

    def note(self, name: Any) -> None:
        """Have ``name`` sent; callable from any thread."""
        with suppress(RuntimeError):  # The loop closed during shutdown.
            self._loop.call_soon_threadsafe(self._add, name)

    def _add(self, name: Any) -> None:
        self._named.add(name)
        self._begin()

    def _begin(self) -> None:
        if not self._task.done():
            self.idle.clear()
        self._wake.set()

    async def finish(self) -> bool:
        """Send what is left; whether the controller has all that it can get."""
        self._ending = self._compare = True
        self._begin()
        await self._task
        return self._whole

    def stop(self) -> None:
        """Send nothing more."""
        self._task.cancel()

    @abstractmethod
    async def _bring(self, named: set[Any] | None) -> bool:
        """Send the ``named``, or all, that the controller does not have.

        Returns whether it has them now. Raises :class:`NotTakenError` when it takes
        none.
        """

    async def _run(self) -> None:
        pause = FIRST_RETRY_SECONDS
        while True:
            if not self._wake.is_set():
                self.idle.set()
            await self._wake.wait()
            self._wake.clear()
            compare, self._compare = self._compare, False
            named, self._named = self._named, set()
            try:
                done = await self._bring(None if compare else named)
            except (RequestRefusedError, ServiceNotAvailableError):
                self._whole = self.refused = True
                return
            except Exception as exc:
                if self._ending and isinstance(exc, NotTakenError):
                    self._whole, self.unwanted = False, True
                    return
                logger.debug(
                    "part of a session waits to be sent",
                    what=self._what,
                    session_id=self._session_id,
                    error=str(exc),
                )
                self._compare = True
                self._wake.set()
                await asyncio.sleep(pause)
                pause = min(pause * 2, _LAST_RETRY_SECONDS)
                if isinstance(self._node, LabLink):
                    await self._node.linked()
                continue
            if compare or not done:
                self._whole = done
            pause = FIRST_RETRY_SECONDS
            if self._ending and not self._wake.is_set():
                return

    async def _ask(self, type_: str, **body: Any) -> dict[str, Any]:
        answer = await self._node.request(
            to_node=self._target,
            namespace=self._namespace,
            type=type_,
            body={"session_id": self._session_id, **body},
            timeout=_ANSWER_SECONDS,
        )
        error = answer.get("error")
        if error is None:
            return answer
        if error.get("kind") == "unknown_type":
            raise ServiceNotAvailableError(f"the controller keeps no {self._what}")
        raise RuntimeError(error.get("message") or "refused")


__all__ = ["FIRST_RETRY_SECONDS", "Follower", "NotTakenError"]
