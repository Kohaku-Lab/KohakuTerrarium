"""Routing-focused unit tests for :mod:`kohakuterrarium.laboratory._internal.host`.

Exercises SEND routing (creature ref / channel listener / direct),
BROADCAST fan-out, CONTROL unsubscribe / unregister_creature, and the
custom-control-handler exception path.
"""

import asyncio

import pytest

from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    RequestAbortedError,
    RequestRefusedError,
    RequestTimeoutError,
)
from kohakuterrarium.laboratory._internal import host as host_mod
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import (
    InProcTransport,
)
from tests.helpers.waiting import wait_until


@pytest.fixture(autouse=True)
def _reset_inproc():
    InProcTransport._clear_registry()
    yield
    InProcTransport._clear_registry()


async def _start_pair(port=1, second_name=None):
    cfg_h = HostConfig(
        bind_host="rt",
        bind_port=port,
        token="t",
        heartbeat_timeout_seconds=5.0,
    )
    host = HostEngine(cfg_h, InProcTransport())
    await host.start()
    cfg_c = ClientConfig(
        client_name="w1",
        host_url=f"rt:{port}",
        token="t",
        reconnect_initial_delay_seconds=0.1,
        heartbeat_interval_seconds=10.0,
    )
    c1 = ClientConnector(cfg_c, InProcTransport())
    await c1.start()
    await wait_until(lambda: "w1" in host.alive_clients())
    if second_name:
        cfg_c2 = ClientConfig(
            client_name=second_name,
            host_url=f"rt:{port}",
            token="t",
            reconnect_initial_delay_seconds=0.1,
            heartbeat_interval_seconds=10.0,
        )
        c2 = ClientConnector(cfg_c2, InProcTransport())
        await c2.start()
        await wait_until(lambda: second_name in host.alive_clients())
        return host, c1, c2
    return host, c1


# ── disconnect_client during pending request aborts it ─────


class TestPendingRequestAbort:
    async def test_disconnect_aborts_pending(self):
        host, c1 = await _start_pair(port=30)
        try:

            async def silent(msg):
                await asyncio.Event().wait()

            c1.register_app_extension("silent", silent)
            # Start a request that will never get answered.
            req_task = asyncio.create_task(
                host.request(
                    to_node="w1",
                    namespace="silent",
                    type="ping",
                    timeout=30,
                )
            )
            # Give it a moment to enter the pending table.
            await asyncio.sleep(0.05)
            # Now disconnect.
            await c1.stop()
            # Pending request should resolve with RequestAbortedError.
            with pytest.raises(RequestAbortedError):
                await asyncio.wait_for(req_task, timeout=30)
        finally:
            await host.stop()


class TestForwardedRequests:
    """What the host answers for a request from one client to another."""

    async def _echo(self, msg):
        return {"echo": msg.type}

    async def test_a_target_that_is_not_there_is_named(self):
        host, w1, w2 = await _start_pair(port=40, second_name="w2")
        host.rights.allow("worker", "app")
        got = []
        w1.on_envelope(lambda env: _append(got, env))
        w2.register_app_extension("app", self._echo)
        try:
            ask = dict(namespace="app", type="ping", timeout=5.0)
            assert await w1.request(to_node="w2", **ask) == {"echo": "ping"}
            await w2.stop()
            await wait_until(lambda: host.alive_clients() == {"w1"})
            for node in ("w2", "never-was", "channel://nobody"):
                with pytest.raises(RequestAbortedError) as gone:
                    await asyncio.wait_for(w1.request(to_node=node, **ask), 30)
                assert str(gone.value) == f"node {node!r} is not connected (app/ping)"
            got.clear()
            await w1.notify(to_node="w2", namespace="app", type="ping")
            await asyncio.sleep(0.1)
            assert got == []
        finally:
            await w1.stop()
            await host.stop()

    async def test_a_target_that_leaves_ends_the_requests_it_had(self):
        host, w1, w2 = await _start_pair(port=41, second_name="w2")
        host.rights.allow("worker", "app")
        host.rights.allow("worker", "own")
        started = []

        async def hang(msg):
            started.append(msg.type)
            await asyncio.Event().wait()

        w2.register_app_extension("app", hang)
        w1.register_app_extension("own", hang)
        try:
            asks = [
                asyncio.create_task(
                    w1.request(to_node=node, namespace=ns, type=ns, timeout=30.0)
                )
                for node, ns in (("w2", "app"), ("w2", "app"), ("w1", "own"))
            ]
            await wait_until(lambda: len(started) == 3)
            await w2.stop()
            done, _ = await asyncio.wait(asks[:2], timeout=30)
            assert done == set(asks[:2]) and not asks[2].done()
            for ask in done:
                assert isinstance(ask.exception(), RequestAbortedError)
            assert list(host._clients["w1"].forwarded.values()) == ["w1"]
            asks[2].cancel()
        finally:
            await w1.stop()
            await host.stop()

    async def test_only_open_requests_are_remembered(self, monkeypatch):
        monkeypatch.setattr(host_mod, "MAX_FORWARDED_REQUESTS", 3)
        host, w1, w2 = await _start_pair(port=42, second_name="w2")
        host.rights.allow("worker", "app")
        host.rights.allow("worker", "mute")
        w2.register_app_extension("app", self._echo)

        async def no_reply(msg):
            return None

        w2.register_app_extension("mute", no_reply)
        forwarded = host._clients["w1"].forwarded
        try:
            for _ in range(5):
                await w1.request(to_node="w2", namespace="app", type="x", timeout=30)
            assert forwarded == {}
            for _ in range(5):
                with pytest.raises(RequestTimeoutError):
                    await w1.request(
                        to_node="w2", namespace="mute", type="x", timeout=0.05
                    )
            assert len(forwarded) == 3
        finally:
            await w1.stop()
            await w2.stop()
            await host.stop()

    async def test_a_refusal_does_not_tell_whether_the_target_exists(self):
        host, w1, w2 = await _start_pair(port=43, second_name="w2")
        seen, got = [], []

        async def runtime(msg):
            seen.append(msg)

        w2.register_app_extension("terrarium.runtime", runtime)
        w1.on_envelope(lambda env: _append(got, env))
        ask = dict(namespace="terrarium.runtime", type="list_creatures")
        try:
            for node in ("w2", "never-was"):
                with pytest.raises(RequestRefusedError) as refused:
                    await w1.request(to_node=node, timeout=5.0, **ask)
                assert str(refused.value) == (
                    f"this node may not ask node {node!r} for "
                    "terrarium.runtime/list_creatures"
                )
            assert len(got) == 2 and got[0].payload == got[1].payload
            await w1.notify(to_node="w2", **ask)
            await asyncio.sleep(0.1)
            assert len(got) == 2 and seen == []
        finally:
            await w1.stop()
            await w2.stop()
            await host.stop()


async def _append(items, item):
    items.append(item)
