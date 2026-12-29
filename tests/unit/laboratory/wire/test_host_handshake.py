"""Whom the host lets in by the first words of a connection."""

import asyncio

import pytest

from kohakuterrarium.laboratory.config import HostConfig
from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeKind,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import (
    HelloPayload,
    build_hello,
    parse_reject,
)
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory._internal.transport.inproc import (
    InProcTransport,
)


def _hello(name, token="t", version="1.0"):
    return build_hello(
        HelloPayload(
            protocol_version=version,
            framework_version="test",
            client_name=name,
            token=token,
            capabilities=(),
        )
    ).encode()


def _first(kind, payload=b""):
    return Envelope(
        from_node="x", to_node="_host", kind=kind, stream_id=0, seq=0, payload=payload
    ).encode()


async def _knocks(first):
    """What the host answers to a connection whose first frame is ``first``."""
    line = await InProcTransport().connect("hs:1")
    if first is None:
        await line.close()
        return None
    await line.send_frame(first)
    return Envelope.decode(await asyncio.wait_for(line.recv_frame(), 30))


@pytest.fixture
async def host():
    InProcTransport._clear_registry()
    config = HostConfig(bind_host="hs", bind_port=1, token="t")
    host = HostEngine(config, InProcTransport())
    await host.start()
    yield host
    await host.stop()
    InProcTransport._clear_registry()


@pytest.mark.parametrize(
    "first",
    [
        b"not-an-envelope",
        _first(EnvelopeKind.SEND),
        _first(EnvelopeKind.HELLO, b"\x81\xa7garbage\xa3yes"),
        None,
    ],
    ids=["garbage", "another kind", "damaged", "closed"],
)
async def test_who_does_not_say_hello_is_nobody_and_the_next_one_comes_in(host, first):
    try:
        answer = await _knocks(first)
        assert answer is None or answer.kind is EnvelopeKind.CONTROL
    except ConnectionClosed:
        pass
    assert (await _knocks(_hello("w1"))).kind is EnvelopeKind.WELCOME
    assert host.alive_clients() == {"w1"}


async def test_a_newer_laboratory_is_told_that_the_versions_differ(host):
    answer = await _knocks(_hello("w1", version="99.0"))
    assert parse_reject(answer).reason == "protocol_mismatch"
    assert host.alive_clients() == set()


async def test_a_new_token_counts_from_the_next_hello_on(host):
    host.set_token("fresh")
    assert parse_reject(await _knocks(_hello("old"))).reason == "auth_failed"
    answer = await _knocks(_hello("new", token="fresh"))
    assert answer.kind is EnvelopeKind.WELCOME
    assert host.alive_clients() == {"new"}


async def test_a_blocked_name_is_refused_until_it_is_let_in_again(host):
    await host.block_client("w1")
    assert (await _knocks(_hello("w1"))).kind is EnvelopeKind.CONTROL
    assert host.alive_clients() == set()
    host.unblock_client("w1")
    assert (await _knocks(_hello("w1"))).kind is EnvelopeKind.WELCOME


@pytest.mark.parametrize("name", ["a" * 129, "two\nlines", "\x1b[2J", "  ", "_host"])
async def test_a_name_no_machine_can_have_is_refused_with_the_reason(host, name):
    assert parse_reject(await _knocks(_hello(name))).reason == "invalid_name"
    assert host.alive_clients() == set()


@pytest.mark.parametrize(
    "said",
    [
        {"protocol_version": "1" * 5000},
        {"framework_version": "3\n"},
        {"token": "t" * 5000},
        {"instance": "i" * 129},
        {"machine": ["m"]},
        {"pairing": "p" * 65, "nonce": "n"},
        {"capabilities": ("c",) * 65},
        {"capabilities": ("c" * 129,)},
    ],
    ids=lambda said: next(iter(said)),
)
async def test_a_hello_is_short_and_what_is_wrong_with_it_not_repeated(
    host, said, caplog
):
    fields = {"framework_version": "3.0", "client_name": "w1", "token": "t"}
    hello = HelloPayload(**{"protocol_version": "1.0", **fields, **said})
    with pytest.raises(ConnectionClosed):
        await _knocks(build_hello(hello).encode())
    assert len(caplog.text) < 1000 and host.alive_clients() == set()
