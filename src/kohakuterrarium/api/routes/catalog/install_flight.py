"""Per-package coordination for concurrent install requests."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import InvalidSpecError
from kohakuterrarium.utils.secrets import hide_logins

T = TypeVar("T")


class InstallConflictError(RuntimeError):
    """A different install is already running for the same package."""


def install_identity(spec: str, name: str | None = None) -> str:
    """Return the package identity concurrent install requests are grouped by."""
    spec = spec.strip()
    if spec.startswith("@"):
        try:
            return marketplace.parse_spec(spec)[1]
        except InvalidSpecError:
            return spec
    if name:
        return name
    trimmed = spec.rstrip("/")
    if trimmed.endswith(".git"):
        trimmed = trimmed[:-4]
    return trimmed or spec


class InstallFlight:
    """Share one in-flight install per package and reject conflicting requests."""

    def __init__(self) -> None:
        self._in_flight: dict[
            tuple[asyncio.AbstractEventLoop, str], tuple[str, asyncio.Task[Any]]
        ] = {}

    async def run(
        self, identity: str, intent: str, install: Callable[[], Awaitable[T]]
    ) -> T:
        """Run ``install``, or join the matching in-flight one; a different intent conflicts."""
        loop = asyncio.get_running_loop()
        key = (loop, identity)
        current = self._in_flight.get(key)
        if current is not None and current[1].done():
            self._in_flight.pop(key, None)
            current = None
        if current is not None and current[0] != intent:
            raise InstallConflictError(
                f"a different install for {hide_logins(identity)!r} is already in progress"
            )
        task = current[1] if current is not None else None
        if task is None:
            task = loop.create_task(install())
            self._in_flight[key] = (intent, task)
            task.add_done_callback(
                lambda done, flight_key=key: self._discard(flight_key, done)
            )
        return await asyncio.shield(task)

    def _discard(
        self, key: tuple[asyncio.AbstractEventLoop, str], task: asyncio.Task[Any]
    ) -> None:
        current = self._in_flight.get(key)
        if current is not None and current[1] is task:
            self._in_flight.pop(key, None)
        if not task.cancelled():
            task.exception()


install_flight = InstallFlight()
