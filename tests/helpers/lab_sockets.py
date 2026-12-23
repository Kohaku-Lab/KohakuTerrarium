"""A laboratory host and workers on this machine, connected by real WebSockets."""

import asyncio
from contextlib import asynccontextmanager

from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig

TOKEN = "lab-token"


def address_of(host: HostEngine) -> str:
    """The URL a worker on this machine reaches ``host`` at."""
    return f"ws://127.0.0.1:{host._server.local_addr[1]}/"


async def join(host: HostEngine, name: str, token: str = TOKEN) -> ClientConnector:
    """Connect a worker called ``name``; raises when the host refuses it."""
    config = ClientConfig(client_name=name, host_url=address_of(host), token=token)
    client = ClientConnector(config, WebSocketTransport())
    await client.start()
    return client


@asynccontextmanager
async def laboratory(*names: str, bind_host: str = "127.0.0.1", token: str = TOKEN):
    """A running host, then one connected worker per name."""
    config = HostConfig(bind_host=bind_host, bind_port=0, token=token)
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


class Heard:
    """An extension that keeps the messages it gets and answers each."""

    def __init__(self, node, namespace: str, answer=None) -> None:
        self.messages = []
        self._answer = answer if answer is not None else {"served": True}
        node.register_app_extension(namespace, self._handle)

    async def _handle(self, message):
        self.messages.append(message)
        return self._answer
