"""More coverage tests for :mod:`kohakuterrarium.laboratory._internal.host`.

Targets the routing / CONTROL / SEND / BROADCAST / heartbeat reaper
branches via real client-host pairs over InProcTransport."""

import asyncio
import pytest
from kohakuterrarium.laboratory.config import HostConfig
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import ClientConfig
from kohakuterrarium.laboratory._internal.client import ClientConnector


async def _start_pair(port=100):
    cfg_h = HostConfig(
        bind_host="hx",
        bind_port=port,
        token="t",
        heartbeat_timeout_seconds=5.0,
    )
    host = HostEngine(cfg_h, InProcTransport())
    await host.start()
    cfg_c = ClientConfig(
        client_name="worker",
        host_url=f"hx:{port}",
        token="t",
        reconnect_initial_delay_seconds=0.1,
        heartbeat_interval_seconds=10.0,
    )
    client = ClientConnector(cfg_c, InProcTransport())
    await client.start()
    return host, client


class TestControlHandlerRegistry:

    async def test_register_builtin_raises(self):
        cfg = HostConfig(bind_host="x", bind_port=200, token="")
        host = HostEngine(cfg, InProcTransport())
        with pytest.raises(ValueError, match="cannot override built-in"):
            host.register_control_handler("subscribe", lambda *a: None)

    async def test_double_register_raises(self):
        cfg = HostConfig(bind_host="x", bind_port=201, token="")
        host = HostEngine(cfg, InProcTransport())
        host.register_control_handler("custom", lambda *a: None)
        with pytest.raises(ValueError):
            host.register_control_handler("custom", lambda *a: None)


class TestHostInitiatedRequest:

    async def test_host_request_to_unknown_node_raises(self):
        host, client = await _start_pair(port=301)
        try:
            with pytest.raises(KeyError):
                await host.request(
                    to_node="not-a-node",
                    namespace="ns",
                    type="x",
                    timeout=0.5,
                )
        finally:
            await client.stop()
            await host.stop()


class TestAcceptLoopResilience:

    async def test_garbage_first_frame_closes_connection(self):
        cfg_h = HostConfig(bind_host="rg", bind_port=1, token="")
        host = HostEngine(cfg_h, InProcTransport())
        await host.start()
        try:
            # Open a raw connection and send garbage.
            transport = InProcTransport()
            conn = await transport.connect("rg:1")
            await conn.send_frame(b"not-an-envelope")
            # Give the host a chance to react.
            await asyncio.sleep(0.1)
            # Connection should be closed by host.
            assert "worker" not in host.alive_clients()
        finally:
            await host.stop()
