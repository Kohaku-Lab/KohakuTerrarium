"""Unit tests for :mod:`kohakuterrarium.laboratory._internal.streams`."""

from kohakuterrarium.laboratory._internal.envelope import Envelope, EnvelopeKind
from kohakuterrarium.laboratory._internal.streams import (
    StreamReceiver,
    StreamSender,
)


def _env(seq: int = 0, *, ack_required=False) -> Envelope:
    return Envelope(
        from_node="a",
        to_node="b",
        kind=EnvelopeKind.SEND,
        stream_id=1,
        seq=seq,
        payload=b"",
        flags={"ack_required": True} if ack_required else {},
    )


# ── StreamSender ────────────────────────────────────────────────


def test_a_sender_asks_again_for_what_was_not_confirmed():
    sender = StreamSender()
    assert [sender.assign_seq() for _ in range(3)] == [0, 1, 2]
    for seq in range(3):
        sender.remember(_env(seq=seq), now=0.0)
    assert sender.ack(0) is True
    assert [one.seq for one in sender.due_for_retry(now=20.0, timeout=5.0)] == [1, 2]
    sender.mark_retried(1, now=100.0)
    assert [one.seq for one in sender.due_for_retry(now=101.0, timeout=5.0)] == [2]


# ── StreamReceiver ──────────────────────────────────────────────


def test_a_receiver_gives_each_once_and_in_order():
    receiver = StreamReceiver(max_reorder_buffer=2)

    def accept(seq):
        return [one.seq for one in receiver.accept(_env(seq=seq))]

    # The fourth finds no room to wait in.
    assert [accept(seq) for seq in (1, 2, 3, 0, 0, 3)] == [
        [],
        [],
        [],
        [0, 1, 2],
        [],
        [3],
    ]
