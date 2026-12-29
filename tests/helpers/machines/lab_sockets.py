"""A laboratory host and workers on this machine, connected by real WebSockets."""

import asyncio
import ssl
from contextlib import asynccontextmanager

from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.terrarium.service.node.link import pack_error
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from tests.helpers.waiting import wait_until

TOKEN = "lab-token"


def address_of(host: HostEngine | Door) -> str:
    """The URL a worker on this machine reaches ``host`` at."""
    return f"ws://127.0.0.1:{host._server.local_addr[1]}/"


def connector(
    host: HostEngine | Door,
    name: str,
    token: str = TOKEN,
    *,
    over: "Wire | None" = None,
    kt_version: str = "",
    machine: str = "",
) -> ClientConnector:
    """A worker called ``name`` that is not connected yet; beats as often as a host expects."""
    settings = getattr(host, "_config", None) or HostConfig()
    config = ClientConfig(
        client_name=name,
        host_url=over.address if over is not None else address_of(host),
        token=token,
        heartbeat_interval_seconds=settings.heartbeat_interval_seconds,
        reconnect_initial_delay_seconds=0.1,
        machine=machine,
    )
    return ClientConnector(config, WebSocketTransport(), framework_version=kt_version)


async def join(
    host: HostEngine | Door, name: str, token: str = TOKEN, **settings
) -> ClientConnector:
    """Connect the worker that :func:`connector` makes; raises when the host refuses it.

    The worker is welcome a moment before the host lists it; this waits for both."""
    client = connector(host, name, token, **settings)
    await client.start()
    if isinstance(host, HostEngine):
        await wait_until(
            lambda: name in host.alive_clients(), what=f"{name} at the host"
        )
    return client


def make_older(worker: ClientConnector, *unknown: str) -> None:
    """Have a worker know no request type or node operation of these names."""

    def knowing_less(handler):
        async def answer(message):
            if message.type in unknown:
                return {"error": {"kind": "unknown_type", "message": message.type}}
            if message.type == "call" and message.body["name"] in unknown:
                error = NodeOperationError("this node has no such operation")
                return {"failure": pack_error(error)}
            return await handler(message)

        return answer

    services = worker._app_extensions
    services.update({name: knowing_less(one) for name, one in services.items()})


@asynccontextmanager
async def laboratory(
    *names: str,
    bind_host: str = "127.0.0.1",
    token: str = TOKEN,
    beat: float = 5.0,
    lost_after: float = 15.0,
):
    """A running host, then one connected worker per name."""
    config = HostConfig(
        bind_host=bind_host,
        bind_port=0,
        token=token,
        heartbeat_interval_seconds=beat,
        heartbeat_timeout_seconds=lost_after,
    )
    host = HostEngine(config, WebSocketTransport())
    await host.start()
    workers = []
    try:
        for name in names:
            workers.append(await join(host, name, token))
        yield (host, *workers)
    finally:
        await asyncio.gather(*(one.stop() for one in workers))
        await host.stop()


class Wire:
    """A line between one worker and the host that can go dead."""

    def __init__(self, host: HostEngine, tls: ssl.SSLContext | None = None) -> None:
        self._tls = tls
        self._port = host._server.local_addr[1]
        self._through = asyncio.Event()
        self._through.set()
        # Unset while what is sent waits.
        self.moving = asyncio.Event()
        self.moving.set()
        self._mute = False
        # Bytes that pass at once, and the seconds between.
        self.pace = (65536, 0.0)
        # Bytes that both ends together have sent.
        self.carried = 0
        self._lines: list[tuple] = []
        # Lines on which one end never learns that the other is gone.
        self._dead: list[tuple] = []
        self._tasks: list[asyncio.Task] = []

    async def __aenter__(self) -> "Wire":
        self._server = await asyncio.start_server(
            self._accept, "127.0.0.1", 0, ssl=self._tls
        )
        scheme = "wss" if self._tls else "ws"
        self.address = (
            f"{scheme}://127.0.0.1:{self._server.sockets[0].getsockname()[1]}/"
        )
        return self

    async def __aexit__(self, *_exc) -> None:
        self._server.close()
        for task in self._tasks:
            task.cancel()
        for near, far in self._lines:
            near.close()
            far.close()

    async def _accept(self, reader, writer) -> None:
        await self._through.wait()
        host_reader, host_writer = await asyncio.open_connection(
            "127.0.0.1", self._port
        )
        line = (writer, host_writer)
        self._lines.append(line)
        for source, target in ((reader, host_writer), (host_reader, writer)):
            self._tasks.append(asyncio.create_task(self._carry(line, source, target)))

    async def _carry(self, line, source, target) -> None:
        while data := await source.read(self.pace[0]):
            await asyncio.sleep(self.pace[1])
            await self.moving.wait()
            self.carried += len(data)
            if self._carries(line, target):
                target.write(data)
        if self._carries(line, target):
            target.close()

    def _carries(self, line, target) -> bool:
        """Whether ``target`` gets what the other end of a line does."""
        lost = self._mute and target is line[1]
        current = line in self._lines[-1:] and line not in self._dead
        return self._through.is_set() and current and not lost

    def mute_worker(self) -> None:
        """Swallow what the worker sends; it still gets what the host sends."""
        self._mute = True

    def go_dead(self) -> None:
        """Swallow what is sent, without either end noticing."""
        self._through.clear()

    def cut_at_worker(self) -> None:
        """End the connection for the worker; the host still takes it for alive."""
        self.go_dead()
        self._dead.append(self._lines[-1])
        self._lines[-1][0].close()

    def cut(self) -> None:
        """End the connection for both."""
        self.cut_at_worker()
        self._lines[-1][1].close()

    def repair(self) -> None:
        """Let new connections through; what was swallowed stays lost."""
        self._mute = False
        self._through.set()


class Heard:
    """An extension that keeps the messages it gets and answers each."""

    def __init__(self, node, namespace: str, answer=None) -> None:
        self.messages = []
        self._answer = answer if answer is not None else {"served": True}
        node.register_app_extension(namespace, self._handle)

    async def _handle(self, message):
        self.messages.append(message)
        return self._answer
