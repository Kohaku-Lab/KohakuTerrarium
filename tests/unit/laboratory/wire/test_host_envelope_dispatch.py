"""What the host does with an envelope that is not for it, or not for anybody."""

import asyncio

import pytest

from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.laboratory._internal.app.app import build_app_envelope
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    RequestAbortedError,
)
from kohakuterrarium.laboratory._internal.control import build_register_creature
from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeKind,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.inproc import (
    InProcTransport,
)
from tests.helpers.waiting import wait_until


@pytest.fixture(autouse=True)
def _reset_inproc():
    InProcTransport._clear_registry()
    yield
    InProcTransport._clear_registry()


def _to_host(kind, payload, to=HOST_NODE_ID):
    return Envelope(
        from_node="w1", to_node=to, kind=kind, stream_id=0, seq=0, payload=payload
    )


async def _start_pair(port=1):
    cfg_h = HostConfig(
        bind_host="dx",
        bind_port=port,
        token="t",
        heartbeat_timeout_seconds=5.0,
    )
    host = HostEngine(cfg_h, InProcTransport())
    await host.start()
    cfg_c = ClientConfig(
        client_name="w1",
        host_url=f"dx:{port}",
        token="t",
        reconnect_initial_delay_seconds=0.1,
        heartbeat_interval_seconds=10.0,
    )
    client = ClientConnector(cfg_c, InProcTransport())
    await client.start()
    await wait_until(lambda: "w1" in host.alive_clients())
    return host, client


# ── Malformed CONTROL ──────────────────────────────────────


@pytest.mark.parametrize(
    "said",
    [
        _to_host(EnvelopeKind.LOG, b"a line"),
        _to_host(EnvelopeKind.APP, b""),
        _to_host(EnvelopeKind.CONTROL, b"\x81\xa1x\x01"),
        _to_host(EnvelopeKind.SEND, b"x", to="nobody"),
        build_app_envelope(
            from_node="w1",
            to_node="_host",
            namespace="api",
            type="x",
            body={},
            in_reply_to="never-asked",
        ),
    ],
    ids=["log", "damaged request", "damaged control", "to nobody", "late answer"],
)
async def test_what_the_host_cannot_use_does_not_end_the_line(said):
    host, client = await _start_pair(port=4)
    host.rights.allow("host", "ping")

    async def pong(_msg):
        return {"pong": True}

    host.register_app_extension("ping", pong)
    came = []
    client.on_envelope(lambda e: came.append(e) if e.kind is said.kind else None)
    try:
        await client.send(said)
        ask = dict(namespace="ping", type="x", timeout=5.0)
        assert await client.request(to_node="_host", **ask) == {"pong": True}
        assert [e for e in came if e.payload == said.payload] == []
    finally:
        await client.stop()
        await host.stop()


# ── CONTROL / APP addressed to a non-host node ──────────────


class TestNonHostRouting:
    async def test_control_reaches_no_other_client(self):
        host, client = await _start_pair(port=8)
        try:
            received: list[Envelope] = []
            client.on_envelope(lambda e: received.append(e))
            for target in ("w1", "cr1"):
                await client.send(
                    Envelope(
                        from_node="w1",
                        to_node=target,
                        kind=EnvelopeKind.CONTROL,
                        stream_id=0,
                        seq=0,
                        payload=b"peer-control",
                    )
                )
            await asyncio.sleep(0.1)
            assert received == []
            assert "w1" in host.alive_clients()
        finally:
            await client.stop()
            await host.stop()

    async def test_app_to_peer_goes_by_node_name(self):
        host, client = await _start_pair(port=9)
        host.rights.allow("worker", "app")
        seen = []

        async def app(msg):
            seen.append(msg.type)
            return {"by": "w1"}

        client.register_app_extension("app", app)
        try:
            ask = dict(namespace="app", timeout=5.0)
            await client.send(
                build_register_creature(from_node="w1", to_node="_host", ref="cr2")
            )
            assert await client.request(to_node="w1", type="named", **ask) == {
                "by": "w1"
            }
            with pytest.raises(RequestAbortedError):
                await client.request(to_node="cr2", type="by creature", **ask)
            assert seen == ["named"]
        finally:
            await client.stop()
            await host.stop()
