"""How a package asks its own code in the process that runs the creatures."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.node.sessions.here import ask_here


class PackageNode:
    """The ``ui.node`` module of a package, on this computer.

    Its functions take the engine first, then plain arguments, and answer plain
    data. An error they raise is raised here; so is one that no answer came.
    """

    def __init__(
        self, package: str, service: Any, everyone: Callable[[], list[Any]]
    ) -> None:
        self._package = package
        self._service = service
        self._everyone = everyone

    async def call(self, function: str, /, **args: Any) -> Any:
        """The answer of ``function(engine, **args)`` for the caller's creatures."""
        return await self._ask(self._service, function, args)

    async def call_all(self, function: str, /, **args: Any) -> list[Any]:
        """The answers for the creatures of every account; raises when one is missing.

        For routes behind ``require_admin`` that concern files all accounts share.
        """
        services = self._everyone() or [self._service]
        return await asyncio.gather(
            *(self._ask(service, function, args) for service in services)
        )

    async def _ask(self, service: Any, function: str, args: dict[str, Any]) -> Any:
        return await ask_here(
            service, "package.call", package=self._package, function=function, args=args
        )


__all__ = ["PackageNode"]
