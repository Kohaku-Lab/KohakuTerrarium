"""How many pieces of large files are on the way at once."""

import asyncio
import time

import pytest

from kohakuterrarium.laboratory.delivery.pace import PIECE_BYTES, Pace


def answered(pace, size, after):
    """Tell ``pace`` that a piece was answered ``after`` seconds."""
    pace.done(size, time.monotonic() - after)


async def on_the_way(pace):
    """Take all the room there is now; returns the pieces."""
    pieces = []
    while True:
        turn = asyncio.create_task(pace.take())
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        if not turn.done():
            turn.cancel()
            await asyncio.gather(turn, return_exceptions=True)
            return pieces
        pieces.append(turn.result())


async def test_a_quick_line_gets_four_whole_pieces_and_a_slow_one_little():
    pace = Pace()
    for _ in range(8):
        for size in await on_the_way(pace):
            answered(pace, size, 0.01)
    pieces = await on_the_way(pace)
    assert pieces == [PIECE_BYTES] * 4
    for size in pieces:
        answered(pace, size, 2.0)
    assert sum(await on_the_way(pace)) < PIECE_BYTES * 2


@pytest.mark.parametrize("before", [0, 12], ids=["from the start", "after a quick one"])
async def test_what_is_on_the_way_on_a_slow_line_is_through_in_less_than_a_second(
    before,
):
    """A message sent meanwhile waits behind it."""
    a_second, there_and_back = 50_000, 0.2
    pace = Pace()
    for _ in range(before):
        for size in await on_the_way(pace):
            answered(pace, size, 0.01)
    waits = []
    for _ in range(60):
        pieces = await on_the_way(pace)
        waits.append(sum(pieces) / a_second)
        ahead = 0
        for size in pieces:
            ahead += size
            answered(pace, size, there_and_back + ahead / a_second)
    assert max(waits[20:]) < 1
    assert min(waits[20:]) > there_and_back


async def test_a_line_that_became_longer_is_used_again():
    pace = Pace()
    for took in [0.01] * 12 + [0.9] * 40:
        for size in await on_the_way(pace):
            answered(pace, size, took)
    assert await on_the_way(pace) == [PIECE_BYTES] * 4


async def test_a_far_machine_is_not_taken_for_a_slow_line():
    pace = Pace()
    for _ in range(8):
        for size in await on_the_way(pace):
            answered(pace, size, 0.9)
    assert await on_the_way(pace) == [PIECE_BYTES] * 4


async def test_pieces_wait_for_room_in_turn():
    pace = Pace()
    first = await pace.take(PIECE_BYTES)
    waiting = [asyncio.create_task(pace.take(PIECE_BYTES)) for _ in range(3)]
    await asyncio.sleep(0)
    assert not any(one.done() for one in waiting)
    waiting[0].cancel()
    pace.give_back(first)
    assert await waiting[1] == PIECE_BYTES
    assert not waiting[2].done()
    pace.give_back(PIECE_BYTES)
    assert await waiting[2] == PIECE_BYTES
    with pytest.raises(asyncio.CancelledError):
        await waiting[0]
