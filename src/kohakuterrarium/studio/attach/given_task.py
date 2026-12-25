"""A task given to a creature of any machine, followed until it is done."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.laboratory._internal.client import ServiceNotAvailableError
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.kept_inputs import run_detached
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, goes_on_here
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.terrarium.multi_node.sending import Message, sends
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.jobs import MAX_WAIT_SECONDS, job_result
from kohakuterrarium.terrarium.service.node.unanswered import (
    LOST,
    kind_of,
    not_answered,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a machine that is away is asked again.
_ASK_AGAIN_SECONDS = 1.0
# The machine ends the work itself within this after its time was over.
_LATE_SECONDS = 30.0


@sends("task_stop")
async def _stop(worker: Any, message: Message) -> None:
    # A machine that was started again does not know the work any more.
    with suppress(NotFoundError):
        await worker.cancel_job(message.body["job_id"])


class GivenTask:
    """The ``creatures.task`` of one creature, also while its machine is away.

    ``timeout`` is that of the order; a machine that is away longer is not waited for.
    """

    def __init__(
        self,
        service: Any,
        session_id: str,
        authority: CommandAuthority,
        started: dict[str, Any],
        timeout: float | None,
    ) -> None:
        self._service, self._state = service, started
        self._session_id, self._authority = session_id, authority
        self._job_id = started["job_id"]
        self._machine = self._job_id.rpartition(".")[0]
        self._until = None if timeout is None else time.monotonic() + timeout
        self._away = False

    @classmethod
    async def give(
        cls,
        service: Any,
        session_id: str,
        creature_id: str,
        order: dict[str, Any],
        authority: CommandAuthority,
        language: str,
    ) -> "GivenTask":
        """Give ``order`` to a creature; raises when it cannot take it."""
        args = {
            "creature_id": creature_id,
            "order": order,
            "authority": authority.identity(),
            "language": language,
        }
        with typing_as(authority):
            started = await service.start_job(
                "creatures.task", args, creature=creature_id
            )
        given = cls(service, session_id, authority, started, order.get("timeout"))
        try:
            while not (given._state["progress"] or given._has_ended or given._away):
                await given._look()
        except BaseException:
            given.take_back()
            raise
        if given._state["state"] == "failed":
            job_result(given._state)
        return given

    @property
    def _has_ended(self) -> bool:
        return self._state["state"] != "running"

    async def frames(self) -> AsyncIterator[dict[str, Any]]:
        """The news of the work and of the way to its machine, last ``done``."""
        told, was_away = 0, False
        while True:
            if self._away != was_away and self._machine != HOST_NODE:
                was_away = self._away
                way = "away" if was_away else "back"
                yield {"news": way, "machine": self._machine}
            news = self._state["progress"].get("news", ())
            for one in news[told:]:
                yield goes_on_here(one, clock_ahead(self._service, self._machine))
            told = len(news)
            if self._has_ended:
                yield {"done": job_result(self._state)}
                return
            if self._away:
                await asyncio.sleep(_ASK_AGAIN_SECONDS)
            await self._look()

    async def _look(self) -> None:
        """Wait for a newer state of the work, or learn that its machine is away."""
        try:
            self._state = await self._service.read_job(
                self._job_id, seen=self._state["version"], wait=MAX_WAIT_SECONDS
            )
        except Exception as exc:
            if not self._is_unanswered(exc):
                if isinstance(exc, NotFoundError):
                    raise not_answered(LOST, self._machine) from exc
                raise
            if not self._away:
                logger.info("a task waits for its machine", machine=self._machine)
            self._away = True
            if self._until and time.monotonic() > self._until + _LATE_SECONDS:
                raise not_answered(LOST, self._machine) from exc
        else:
            self._away = False

    def _is_unanswered(self, exc: Exception) -> bool:
        if isinstance(exc, NotFoundError) and self._machine != HOST_NODE:
            nodes = getattr(self._service, "connected_nodes", tuple)
            return self._machine not in nodes()
        return bool(kind_of(exc)) or isinstance(exc, ServiceNotAvailableError)

    def take_back(self) -> None:
        """Stop the work unless it has ended; a machine that is away does so when it
        is back."""
        if self._has_ended:
            return
        messages = getattr(self._service, "messages", None)
        if messages is None or self._machine == HOST_NODE:
            run_detached(self._cancel())
            return
        body = {"session_id": self._session_id, "job_id": self._job_id}
        messages.put(
            Message("task_stop", self._job_id, body, self._machine, self._authority)
        )

    async def _cancel(self) -> None:
        try:
            await self._service.cancel_job(self._job_id)
        except Exception as exc:  # noqa: BLE001 - its process ended with the work
            logger.debug("a task was not stopped", error=str(exc))


__all__ = ["GivenTask"]
