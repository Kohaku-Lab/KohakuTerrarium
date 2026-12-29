"""The line between a host and a worker: damaged frames, heartbeats, the end."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal import host as host_module
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    RequestAbortedError,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport import inproc
from kohakuterrarium.laboratory._internal.transport.inproc import (
    InProcTransport,
)
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from tests.helpers.waiting import wait_until


@pytest.fixture(autouse=True)
def _reset_inproc():
    InProcTransport._clear_registry()
    yield
    InProcTransport._clear_registry()


async def _start_pair(port=1, heartbeat_interval=10.0, heartbeat_timeout=5.0, caps=()):
    host = HostEngine(
        HostConfig(
            bind_host="lp",
            bind_port=port,
            token="t",
            heartbeat_timeout_seconds=heartbeat_timeout,
        ),
        InProcTransport(),
    )
    await host.start()
    client = ClientConnector(
        ClientConfig(
            client_name="w1",
            host_url=f"lp:{port}",
            token="t",
            reconnect_initial_delay_seconds=0.1,
            heartbeat_interval_seconds=heartbeat_interval,
            capabilities=caps,
        ),
        InProcTransport(),
    )
    await client.start()
    await wait_until(lambda: "w1" in host.alive_clients())
    return host, client


# ── malformed mid-stream frames ─────────────────────────────────


class TestMalformedMidStream:
    @pytest.mark.parametrize("reader", ["host", "client"])
    async def test_a_frame_that_cannot_be_read_does_not_end_the_line(self, reader):
        host, client = await _start_pair(port=22)
        far = host._clients["w1"].connection
        try:
            await (client._connection if reader == "host" else far).send_frame(
                b"garbage"
            )

            async def pong(_msg):
                return {"pong": True}

            client.register_app_extension("ping", pong)
            ask = dict(namespace="ping", type="x", timeout=5.0)
            assert await host.request(to_node="w1", **ask) == {"pong": True}
            assert client.is_connected
        finally:
            await client.stop()
            await host.stop()


class TestHeartbeatLoop:

    async def test_client_heartbeat_keeps_membership_alive(self, monkeypatch):
        """The clock goes on by three times what a silent client is given."""
        now = [1000.0]
        for module in (host_module, inproc):
            monkeypatch.setattr(module, "awake", lambda: now[0])
        host, client = await _start_pair(
            port=24, heartbeat_interval=0.02, heartbeat_timeout=0.4
        )
        try:
            just_heard = host.patience_with("w1")
            for _ in range(4):
                now[0] += 0.3
                await wait_until(
                    lambda: host.patience_with("w1") == just_heard, what="a heartbeat"
                )
            assert "w1" in host.alive_clients()
            assert client.is_connected
        finally:
            await client.stop()
            await host.stop()


class TestPendingRequestAbortOnStop:

    async def test_host_stop_aborts_in_flight_request(self, _reset_inproc):
        host, client = await _start_pair(port=25)

        # Worker registers a handler that never returns, so the host's
        # request stays pending.
        async def _never(msg):
            await asyncio.Event().wait()

        client.register_app_extension("slow.ns", _never)
        await asyncio.sleep(0.05)
        try:
            req = asyncio.create_task(
                host.request(
                    to_node="w1",
                    namespace="slow.ns",
                    type="hang",
                    body={},
                    timeout=30.0,
                )
            )
            await asyncio.sleep(0.1)
            # Stopping the host must fail the in-flight request fast
            # rather than leaving the caller hung until the timeout.
            await host.stop()
            with pytest.raises(RequestAbortedError):
                await asyncio.wait_for(req, timeout=30)
        finally:
            client.unregister_app_extension("slow.ns")
            await client.stop()
