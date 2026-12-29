"""What a worker makes of a host that answers its first words wrongly."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    ProtocolMismatchError,
)
from kohakuterrarium.laboratory._internal.envelope import Envelope, EnvelopeKind
from kohakuterrarium.laboratory._internal.protocol import (
    RejectPayload,
    WelcomePayload,
    build_reject,
    build_welcome,
)
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory.config import ClientConfig


class _Line:
    """A host that gives one of ``answers`` to each try, and then says nothing."""

    is_private = True
    heard_at = 0.0

    def __init__(self, *answers):
        self.answers = list(answers)

    async def connect(self, _address):
        return self

    async def send_frame(self, _data):
        pass

    async def recv_frame(self):
        if not self.answers:
            await asyncio.Event().wait()
        answer = self.answers.pop(0)
        if answer is None:
            raise ConnectionClosed("gone")
        return answer

    async def close(self):
        pass


def _worker(line):
    config = ClientConfig("w1", "x:1", "t", reconnect_initial_delay_seconds=0.001)
    return ClientConnector(config, line)


def _said(kind, payload=b""):
    return Envelope(
        from_node="h", to_node="w1", kind=kind, stream_id=0, seq=0, payload=payload
    ).encode()


def _refused(reason, detail):
    return build_reject(RejectPayload(reason, detail), to_node="w1").encode()


async def test_an_answer_that_means_nothing_is_no_end_of_the_tries():
    welcome = WelcomePayload("1.0", "3.0", "_host", "w1-2", ())
    line = _Line(
        None,
        b"not-an-envelope",
        _said(EnvelopeKind.HEARTBEAT),
        _said(EnvelopeKind.CONTROL, b"\x00\x00"),
        _said(EnvelopeKind.WELCOME, b"\x80"),
        _refused("quota_exceeded", "too many"),
        build_welcome(welcome, to_node="w1").encode(),
    )
    worker = _worker(line)
    await asyncio.wait_for(worker.start(), 30)
    assert worker.client_id == "w1-2" and line.answers == []
    await worker.stop()


async def test_a_host_that_is_too_old_says_what_to_do():
    line = _Line(_refused("protocol_mismatch", "host needs 2.0"))
    words = r"update KohakuTerrarium on the host .*\(host needs 2.0\)"
    with pytest.raises(ProtocolMismatchError, match=words):
        await asyncio.wait_for(_worker(line).start(), 30)
