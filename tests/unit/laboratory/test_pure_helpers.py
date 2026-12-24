"""Unit tests for the small pure-helper modules in Laboratory _internal/.

Covers:
- addressing.AddressDirectory
- auth.TokenAuth
- app.{AppMessage, build_app_envelope, parse_app_envelope, new_request_id}
- backpressure.BoundedSendBuffer
- membership.{Membership, MembershipEvent, NodeInfo}
"""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.addressing import AddressDirectory
from kohakuterrarium.laboratory._internal.auth import TokenAuth
from kohakuterrarium.laboratory._internal.backpressure import (
    BackpressureError,
    BoundedSendBuffer,
)
from kohakuterrarium.laboratory._internal.envelope import Envelope, EnvelopeKind
from kohakuterrarium.laboratory._internal.membership import (
    Membership,
    MembershipEvent,
)

# ── AddressDirectory ─────────────────────────────────────────────


class TestAddressDirectory:

    def test_pick_listener_round_robin(self):
        d = AddressDirectory()
        d.register_listener("ch", "n1")
        d.register_listener("ch", "n2")
        # Sorted alphabetically; round-robin index increments.
        first = d.pick_listener("ch")
        second = d.pick_listener("ch")
        third = d.pick_listener("ch")
        # Pick rotates through n1, n2, n1.
        assert first == "n1"
        assert second == "n2"
        assert third == "n1"

    def test_evict_node(self):
        d = AddressDirectory()
        d.register_creature("c1", "n1")
        d.register_creature("c2", "n2")
        d.register_listener("ch1", "n1")
        d.register_listener("ch1", "n2")
        d.register_listener("ch2", "n1")
        c_removed, l_removed = d.evict_node("n1")
        assert c_removed == 1
        assert l_removed == 2
        # n2 still on ch1; ch2 removed entirely.
        assert d.listeners("ch1") == {"n2"}
        assert "ch2" not in d.known_channels()


# ── TokenAuth ─────────────────────────────────────────────────────


class TestTokenAuth:

    def test_validate_non_str(self):
        a = TokenAuth("secret")
        assert a.validate(None) is False  # type: ignore

    def test_empty_token_disables_auth(self):
        a = TokenAuth("")
        assert a.is_disabled
        # Any input accepted.
        assert a.validate("anything") is True
        assert a.validate(None) is True  # type: ignore

    def test_non_str_expected_token_raises(self):
        with pytest.raises(TypeError):
            TokenAuth(123)  # type: ignore


# ── BoundedSendBuffer ────────────────────────────────────────────


def _env() -> Envelope:
    return Envelope(
        from_node="a", to_node="b", kind=EnvelopeKind.SEND, stream_id=0, seq=0
    )


class TestBoundedSendBuffer:

    def test_invalid_maxsize_raises(self):
        with pytest.raises(ValueError):
            BoundedSendBuffer(0)
        with pytest.raises(ValueError):
            BoundedSendBuffer(-1)

    async def test_put_nowait_full_raises(self):
        b = BoundedSendBuffer(1)
        await b.put(_env())
        with pytest.raises(BackpressureError):
            await b.put(_env(), wait=False)
        assert b.overflow_count == 1


# ── Membership ───────────────────────────────────────────────────


class TestMembership:

    def test_join_existing_refreshes(self):
        m = Membership()
        m.join("n1", capabilities=("a",), now=0.0)
        assert m.join("n1", capabilities=("b",), now=5.0) is False
        assert m.capabilities("n1") == ("b",)

    def test_check_lost(self):
        m = Membership(heartbeat_timeout_seconds=10.0)
        m.join("alive", capabilities=(), now=0.0)
        m.join("dead", capabilities=(), now=0.0)
        # Advance time past the alive's heartbeat.
        m.heartbeat("alive", now=20.0)
        lost = m.check_lost(now=20.0)
        assert lost == ["dead"]
        assert "dead" not in m.alive()
        assert "alive" in m.alive()

    async def test_subscribe_yields_events(self):
        m = Membership()
        events: list[tuple[MembershipEvent, str]] = []

        async def consume():
            async for evt in m.subscribe():
                events.append(evt)

        task = asyncio.create_task(consume())
        # Give consumer time to register.
        await asyncio.sleep(0)
        m.join("n1", capabilities=(), now=0.0)
        m.leave("n1")
        await asyncio.sleep(0.05)
        m.close_subscribers()
        await asyncio.wait_for(task, timeout=1.0)
        kinds = [e[0] for e in events]
        assert MembershipEvent.JOINED in kinds
        assert MembershipEvent.LEFT in kinds
