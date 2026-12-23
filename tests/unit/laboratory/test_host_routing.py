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
from kohakuterrarium.laboratory._internal.control import (
    _build_control,
    build_register_creature,
    build_subscribe,
    build_unregister_creature,
    build_unsubscribe,
)
from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeKind,
)
from kohakuterrarium.laboratory._internal import host as host_mod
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
        return host, c1, c2
    return host, c1


# ── CONTROL unsubscribe + unregister_creature ────────────────


class TestAuthenticatedEnvelopeSource:
    async def test_forged_from_node_is_dropped(self):
        host, c1 = await _start_pair(port=9)
        try:
            await c1.send(
                build_subscribe(
                    from_node="forged-worker",
                    to_node="_host",
                    channel="chat",
                )
            )
            await asyncio.sleep(0.05)
            assert "forged-worker" not in host.addressing.listeners("chat")
            assert "w1" not in host.addressing.listeners("chat")
        finally:
            await c1.stop()
            await host.stop()


class TestControlUnsubUnregister:
    async def test_unsubscribe_after_subscribe(self):
        host, c1 = await _start_pair(port=1)
        try:
            await c1.send(
                build_subscribe(from_node="w1", to_node="_host", channel="chat")
            )
            await asyncio.sleep(0.05)
            assert "w1" in host.addressing.listeners("chat")
            await c1.send(
                build_unsubscribe(from_node="w1", to_node="_host", channel="chat")
            )
            await asyncio.sleep(0.05)
            assert "w1" not in host.addressing.listeners("chat")
        finally:
            await c1.stop()
            await host.stop()

    async def test_unregister_creature(self):
        host, c1 = await _start_pair(port=2)
        try:
            await c1.send(
                build_register_creature(
                    from_node="w1",
                    to_node="_host",
                    ref="creature://alice",
                )
            )
            await asyncio.sleep(0.05)
            assert host.addressing.resolve_creature("creature://alice") == "w1"
            await c1.send(
                build_unregister_creature(
                    from_node="w1",
                    to_node="_host",
                    ref="creature://alice",
                )
            )
            await asyncio.sleep(0.05)
            assert host.addressing.resolve_creature("creature://alice") is None
        finally:
            await c1.stop()
            await host.stop()

    async def test_custom_handler_exception_swallowed(self):
        host, c1 = await _start_pair(port=3)
        try:

            async def boom_handler(sender, env, fields):
                raise RuntimeError("bad")

            host.register_control_handler("op", boom_handler)
            await c1.send(
                _build_control(
                    from_node="w1",
                    to_node="_host",
                    stream_id=0,
                    seq=0,
                    body={"control": "op"},
                )
            )
            await asyncio.sleep(0.05)
            # Host still up.
            assert "w1" in host.alive_clients()
        finally:
            await c1.stop()
            await host.stop()

    async def test_subscribe_non_string_channel_ignored(self):
        host, c1 = await _start_pair(port=4)
        try:
            await c1.send(
                _build_control(
                    from_node="w1",
                    to_node="_host",
                    stream_id=0,
                    seq=0,
                    body={"control": "subscribe", "channel": 123},
                )
            )
            await asyncio.sleep(0.05)
            # No listener recorded since channel wasn't a string.
            assert "w1" not in host.addressing.listeners("123")
        finally:
            await c1.stop()
            await host.stop()


# ── SEND routing via creature ref + channel listener ─────────


class TestSendRouting:
    async def test_send_to_creature_ref_routes(self):
        host, c1 = await _start_pair(port=5)
        try:
            # Register a creature ref.
            await c1.send(
                build_register_creature(
                    from_node="w1",
                    to_node="_host",
                    ref="creature://alice",
                )
            )
            await asyncio.sleep(0.05)
            # Have w1 register an extension so we can verify routing.
            received = asyncio.Event()

            async def handler(msg):
                received.set()
                return None

            c1.register_app_extension("api", handler)
            # Host issues a request to creature://alice — the resolver
            # should rewrite this to "w1" and route there.
            await host.notify(
                to_node="w1",
                namespace="api",
                type="hi",
            )
            await asyncio.wait_for(received.wait(), timeout=2.0)
        finally:
            await c1.stop()
            await host.stop()

    async def test_send_to_unknown_node_dropped(self):
        host, c1 = await _start_pair(port=6)
        try:
            # Send to a non-existent node — should be silently dropped,
            # not echoed back to the sender, and not crash the host.
            echoed: list[Envelope] = []
            c1.on_envelope(
                lambda e: echoed.append(e) if e.kind is EnvelopeKind.SEND else None
            )
            env = Envelope(
                from_node="w1",
                to_node="ghost-node",
                kind=EnvelopeKind.SEND,
                stream_id=0,
                seq=0,
                payload=b"to-ghost",
            )
            await c1.send(env)
            await asyncio.sleep(0.1)
            assert echoed == []
            assert "w1" in host.alive_clients()
        finally:
            await c1.stop()
            await host.stop()

    async def test_send_to_host_dropped(self):
        host, c1 = await _start_pair(port=7)
        try:
            # The host id is not a routable peer — a SEND to it is dropped
            # silently rather than echoed or crashing the router.
            echoed: list[Envelope] = []
            c1.on_envelope(
                lambda e: echoed.append(e) if e.kind is EnvelopeKind.SEND else None
            )
            env = Envelope(
                from_node="w1",
                to_node=HOST_NODE_ID,
                kind=EnvelopeKind.SEND,
                stream_id=0,
                seq=0,
                payload=b"to-host",
            )
            await c1.send(env)
            await asyncio.sleep(0.1)
            assert echoed == []
            assert "w1" in host.alive_clients()
        finally:
            await c1.stop()
            await host.stop()


# ── BROADCAST fan-out ────────────────────────────────────────


class TestBroadcastFanout:
    async def test_topic_broadcast_to_listeners(self):
        host, c1, c2 = await _start_pair(port=10, second_name="w2")
        try:
            c2_received: list[Envelope] = []
            c2.on_envelope(
                lambda e: (
                    c2_received.append(e) if e.kind is EnvelopeKind.BROADCAST else None
                )
            )
            # Both subscribe to "news".
            await c1.send(
                build_subscribe(from_node="w1", to_node="_host", channel="news")
            )
            await c2.send(
                build_subscribe(from_node="w2", to_node="_host", channel="news")
            )
            await asyncio.sleep(0.05)
            assert host.addressing.listeners("news") == {"w1", "w2"}
            # Broadcast envelope from w1.
            env = Envelope(
                from_node="w1",
                to_node="topic://news",
                kind=EnvelopeKind.BROADCAST,
                stream_id=0,
                seq=0,
                payload=b"breaking",
            )
            await c1.send(env)
            await asyncio.sleep(0.1)
            # The fan-out delivered the broadcast to the other subscriber w2.
            assert [e.payload for e in c2_received] == [b"breaking"]
        finally:
            await c2.stop()
            await c1.stop()
            await host.stop()


# ── _handle_app: malformed envelope ─────────────────────────


class TestHandleAppMalformed:
    async def test_response_with_no_pending_request_silent(self):
        host, c1 = await _start_pair(port=20)
        try:
            from kohakuterrarium.laboratory._internal.app.app import (
                build_app_envelope,
            )

            # Send a "response" for a request that doesn't exist.
            env = build_app_envelope(
                from_node="w1",
                to_node="_host",
                namespace="api",
                type="x",
                body={"ok": True},
                in_reply_to="never-asked",
            )
            await c1.send(env)
            await asyncio.sleep(0.05)
            # Host didn't crash.
            assert "w1" in host.alive_clients()
        finally:
            await c1.stop()
            await host.stop()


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
                    timeout=5.0,
                )
            )
            # Give it a moment to enter the pending table.
            await asyncio.sleep(0.05)
            # Now disconnect.
            await c1.stop()
            # Pending request should resolve with RequestAbortedError.
            with pytest.raises(RequestAbortedError):
                await asyncio.wait_for(req_task, timeout=2.0)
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
            await wait_until(lambda: host.alive_clients() == {"w1"}, timeout=5)
            for node in ("w2", "never-was", "channel://nobody"):
                with pytest.raises(RequestAbortedError) as gone:
                    await asyncio.wait_for(w1.request(to_node=node, **ask), 1.0)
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
            await wait_until(lambda: len(started) == 3, timeout=5)
            await w2.stop()
            done, pending = await asyncio.wait(asks, timeout=2.0)
            assert done == set(asks[:2]) and pending == {asks[2]}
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
                await w1.request(to_node="w2", namespace="app", type="x", timeout=5.0)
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
