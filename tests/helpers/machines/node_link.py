"""One engine asked in every way: directly, over a link, and as a member of a cluster."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.laboratory.streams import StreamDemux
from kohakuterrarium.machines.answers import (
    TerrariumEventsAdapter,
    TerrariumNodeAdapter,
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.waiting import wait_until

operations.load()

WAYS = ("local", "linked")
WORKER = "w1"


@dataclass
class NodeUnderTest:
    """``service`` reaches ``engine``; ``client`` is the worker's end of the link."""

    service: Any
    engine: Terrarium
    node: str
    client: ClientConnector | None = None
    adapter: TerrariumNodeAdapter | None = None
    host: HostEngine | None = None

    async def cut(self) -> None:
        """End the connection between the two; the worker connects again later."""
        await self.host._clients[self.node].connection.close()


@asynccontextmanager
async def node_under_test(engine: Terrarium, way: str) -> AsyncIterator[NodeUnderTest]:
    """``engine`` behind a service of the given way; the engine is shut down after.

    ``linked`` is the service of one worker, ``cluster`` the one the API of a host
    with that worker has, whose own engine is empty; ``socket`` is ``linked`` over a real connection.
    """
    if way == "local":
        try:
            yield NodeUnderTest(LocalTerrariumService(engine), engine, "_host")
        finally:
            await engine.shutdown()
        return
    InProcTransport._clear_registry()
    real = way == "socket"
    transport = WebSocketTransport if real else InProcTransport
    host = HostEngine(
        HostConfig(
            bind_host="127.0.0.1" if real else "link",
            bind_port=0 if real else 1,
            token="t",
        ),
        transport(),
    )
    await host.start()
    port = host._server.local_addr[1] if real else 1
    client = ClientConnector(
        ClientConfig(
            client_name=WORKER,
            host_url=f"ws://127.0.0.1:{port}" if real else "link:1",
            token="t",
            reconnect_initial_delay_seconds=0.1,
        ),
        transport(),
    )
    adapter = TerrariumNodeAdapter(engine, client)
    TerrariumRuntimeAdapter(engine, client)
    TerrariumEventsAdapter(engine, client)
    await client.start()
    await wait_until(lambda: client.client_id in host.alive_clients())
    cluster = way == "cluster"
    demux = None if cluster else StreamDemux(host)
    own = Terrarium() if cluster else None
    if cluster:
        service = MultiNodeTerrariumService(host=host, engine=own)
        service.add_remote(WORKER)
    else:
        service = RemoteTerrariumService(host, WORKER, demux=demux)
    try:
        yield NodeUnderTest(service, engine, WORKER, client, adapter, host)
    finally:
        await adapter.adetach()
        if demux is not None:
            demux.detach()
        await client.stop()
        await host.stop()
        await engine.shutdown()
        if own is not None:
            await own.shutdown()
        InProcTransport._clear_registry()


def remote_service(request: Any = None) -> MultiNodeTerrariumService:
    """A host's service; ``request`` answers what it sends to the machine ``worker-1``."""
    host = HostEngine(HostConfig(), InProcTransport())
    if request is not None:
        host.request = request
    service = MultiNodeTerrariumService(host=host, engine=Terrarium())
    service.connected_nodes = lambda: ("worker-1",)
    return service


__all__ = ["NodeUnderTest", "WAYS", "WORKER", "node_under_test", "remote_service"]
