"""Additional coverage for :mod:`kohakuterrarium.laboratory._internal.client`.

Drives reconnect, protocol-mismatch, and on-the-wire inbound APP
handling via the InProcTransport.
"""

import asyncio

import pytest

from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    NameConflictError,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import (
    InProcTransport,
)
from kohakuterrarium.laboratory._internal.client import (
    RequestFailedError,
    ServiceNotAvailableError,
)


@pytest.fixture(autouse=True)
def _reset_inproc():
    InProcTransport._clear_registry()
    yield
    InProcTransport._clear_registry()


async def _start_host(port=1, token="t"):
    cfg = HostConfig(
        bind_host="testh",
        bind_port=port,
        token=token,
        heartbeat_timeout_seconds=5.0,
    )
    host = HostEngine(cfg, InProcTransport())
    await host.start()
    return host


async def _start_client(name="worker", port=1, token="t"):
    cfg = ClientConfig(
        client_name=name,
        host_url=f"testh:{port}",
        token=token,
        reconnect_initial_delay_seconds=0.1,
        heartbeat_interval_seconds=10.0,
    )
    client = ClientConnector(cfg, InProcTransport())
    await client.start()
    return client


# ── name conflict on first attempt is fatal ─────────────────


class TestNameConflict:
    async def test_first_connect_with_existing_name_raises(self):
        host = await _start_host(port=1)
        client1 = await _start_client(name="dup", port=1)
        try:
            with pytest.raises(NameConflictError):
                await _start_client(name="dup", port=1)
        finally:
            await client1.stop()
            await host.stop()


class TestClientAppHandler:

    async def test_unknown_namespace_is_refused(self):
        host = await _start_host(port=3)
        client = await _start_client(name="w-x", port=3)
        try:
            with pytest.raises(ServiceNotAvailableError):
                await host.request(
                    to_node="w-x",
                    namespace="ghost-ns",
                    type="x",
                    timeout=0.3,
                )
        finally:
            await client.stop()
            await host.stop()

    async def test_handler_exception_reaches_the_caller(self):
        host = await _start_host(port=4)
        client = await _start_client(name="w-bad", port=4)
        try:

            async def handler(msg):
                raise RuntimeError("boom")

            client.register_app_extension("api", handler)
            await asyncio.sleep(0.05)
            with pytest.raises(RequestFailedError):
                await host.request(
                    to_node="w-bad",
                    namespace="api",
                    type="x",
                    timeout=0.3,
                )
        finally:
            await client.stop()
            await host.stop()


# ── client read_loop handles malformed envelopes ─────────────


class TestClientReadLoopResilience:
    async def test_malformed_inbound_not_fatal(self):
        host = await _start_host(port=6)
        client = await _start_client(name="w-mal", port=6)
        try:
            # Inject a malformed frame directly into the client's read
            # path via the host's connection.
            connected_clients = list(host._clients.values())
            assert connected_clients
            cc = connected_clients[0]
            # Send a malformed frame to the client.
            await cc.send_buffer.put(
                type(
                    "_Bad",
                    (),
                    {"encode": staticmethod(lambda: b"not-an-envelope")},
                )()
            )
            await asyncio.sleep(0.1)
            # Client is still connected.
            assert client.is_connected
        finally:
            await client.stop()
            await host.stop()
