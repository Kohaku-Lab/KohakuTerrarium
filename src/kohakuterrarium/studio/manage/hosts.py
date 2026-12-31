"""The managers of an account live beside its engine; a server asks them by operations.

Every operation takes ``account``, which is the :class:`Reach` as plain data: its
``folders`` are a :attr:`FolderScope.given`, None when every path may be named, and its
``server`` what the server knows of the settings the account sees; ``own_server`` is a
:attr:`RunningServer.given`, None for an account that does not run this KT. The
answer comes with the number of managers that are there, the ids of what they ask, and
how the calls into rooms stand.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol
from weakref import WeakKeyDictionary, WeakSet

from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.hosting.running_server import RunningServer
from kohakuterrarium.studio.manage import rooms
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.file.scope import FolderScope

# What the rooms of all sessions ask of every kind.
OF_ROOMS = {
    "callable": rooms.callable_now,
    "named": rooms.named,
    "call": rooms.call,
    "calls": rooms.calls,
}


class Host(Protocol):
    """The managers of one kind in one engine."""

    def living(self) -> Sequence[Any]:
        """Those who are there now."""

    def everyone(self) -> Sequence[Any]:
        """Those, and who is away for now."""

    def asks(self) -> Sequence[str]:
        """The ids of the questions they put to the user in no session."""

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def tend(self) -> None:
        """Bring in who was saved and is not there yet."""


Operation = Callable[..., Awaitable[Any]]


class _Place:
    """The host in one engine, and what its account may name at present."""

    def __init__(self) -> None:
        self.host: Host | None = None
        self.lock = asyncio.Lock()
        self._folders: Mapping[str, Any] | None = None
        self._scope: FolderScope | None = None
        self._server: Mapping[str, Any] = {}
        self._own_server: RunningServer | None = None

    async def reach(self, account: Mapping[str, Any]) -> Reach:
        """The reach of an account; it follows what was named last."""
        about = dict(account)
        self._server = about.pop("server", {})
        started = about.pop("own_server", None)
        self._own_server = started and RunningServer.of(started)
        folders = about.pop("folders")
        if folders != self._folders:
            self._folders = folders
            self._scope = None
            if folders is not None:
                self._scope = await asyncio.to_thread(lambda: FolderScope(**folders))
        session_dir = Path(about.pop("session_dir"))
        earlier = tuple(map(Path, about.pop("earlier_dirs", ())))
        return Reach(
            session_dir=session_dir,
            earlier_dirs=earlier,
            refuses=self._refuses,
            protects=self._protects,
            server=lambda: self._server,
            own_server=lambda: self._own_server,
            **about,
        )

    def _refuses(self, path: str) -> bool:
        return self._scope is not None and bool(self._scope.refusal(path))

    def _protects(self, path: str) -> bool:
        return self._scope is not None and bool(self._scope.refusal(path, "write"))


class Hosts:
    """The hosts of one kind, one in each engine of this process.

    ``make`` gives a host that has not started, from the service and the reach. The
    operations are ``<kind>.<name>``; every kind has ``tend``, ``stop`` and those of
    :mod:`~kohakuterrarium.studio.manage.rooms`.
    """

    _kinds: list["Hosts"] = []
    # The engines that end: no host begins there any more.
    _ending: WeakSet[Any] = WeakSet()

    def __init__(self, kind: str, make: Callable[[Any, Reach], Host]) -> None:
        self._kind = kind
        self._make = make
        self._places: WeakKeyDictionary[Any, _Place] = WeakKeyDictionary()
        self._kinds.append(self)
        node_op(f"{kind}.stop")(self._stop)
        self.op("tend")(_tend)
        for name, run in OF_ROOMS.items():
            self.op(name)(run)

    async def _host_in(self, service: Any, account: Mapping[str, Any]) -> Host:
        if service.engine in self._ending:
            raise NodeStoppedError("KohakuTerrarium is closing.")
        place = self._places.setdefault(service.engine, _Place())
        async with place.lock:
            reach = await place.reach(account)
            if place.host is None:
                host = self._make(service, reach)
                await host.start()
                place.host = host
            return place.host

    def op(self, name: str) -> Callable[[Operation], Operation]:
        """Offer ``async (host, **args)`` as an operation."""

        def register(run: Operation) -> Operation:
            async def ask(
                service: Any, *, account: Mapping[str, Any], **args: Any
            ) -> dict[str, Any]:
                host = await self._host_in(service, account)
                answer = await run(host, **args)
                calls = [
                    [call["message"], call["state"]]
                    for one in host.everyone()
                    for call in one.calls()
                ]
                return {
                    "answer": answer,
                    "living": len(host.living()),
                    "asks": list(host.asks()),
                    "calls": calls,
                }

            # The registry tells two operations of the same name apart by these.
            ask.__module__, ask.__qualname__ = run.__module__, run.__qualname__
            node_op(f"{self._kind}.{name}")(ask)
            return run

        return register

    async def _stop(self, service: Any) -> None:
        await self.stop(service.engine)

    async def stop(self, engine: Any) -> None:
        """Stop the host in ``engine``; another process may go on with its managers."""
        place = self._places.pop(engine, None)
        if place is None:
            return
        async with place.lock:
            host, place.host = place.host, None
            if host is not None:
                await host.stop()

    @classmethod
    async def stop_all(cls, engine: Any) -> None:
        """Stop the hosts of every kind in ``engine``, which ends."""
        cls._ending.add(engine)
        for hosts in cls._kinds:
            await hosts.stop(engine)


async def _tend(host: Host) -> None:
    await host.tend()


__all__ = ["OF_ROOMS", "Host", "Hosts", "Operation"]
