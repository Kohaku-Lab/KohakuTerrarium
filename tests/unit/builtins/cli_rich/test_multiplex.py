"""The output of one creature among several in the inline terminal."""

import asyncio

from kohakuterrarium.builtins.cli_rich.live_state import LiveRegionState
from kohakuterrarium.builtins.cli_rich.multiplex import MultiplexedRichOutput


async def test_what_comes_from_a_thread_is_drawn_in_the_loop_of_the_terminal():
    drawn = asyncio.get_running_loop().create_future()
    here = asyncio.get_running_loop()

    async def draw(creature_id, kind, payload):
        assert asyncio.get_running_loop() is here
        drawn.set_result((creature_id, kind, payload))

    output = MultiplexedRichOutput(draw, "alice")
    await output.start()
    tool = ("tool_start", "[bash] pwd", {"job_id": "job-1"})
    await asyncio.to_thread(output.on_activity_with_metadata, *tool)
    assert await asyncio.wait_for(drawn, 5) == (
        "alice",
        "activity",
        {"activity_type": tool[0], "detail": tool[1], "metadata": tool[2]},
    )


async def test_a_picture_that_fails_does_not_end_the_turn():
    async def broken(*_):
        raise RuntimeError("cannot draw")

    output = MultiplexedRichOutput(broken, "alice")
    await output.write("hi")
    await output.on_processing_end()


def test_an_answer_is_unread_once_whatever_its_pieces_are():
    state = LiveRegionState(creature_id="c1")
    for piece in (" ", "hello", " and all"):
        state.note_answer(piece)
    state.record_event("a tool it uses")
    assert state.unread_since_focus == 1
    state.end_answer()
    state.note_answer("one more")
    assert state.unread_since_focus == 2
