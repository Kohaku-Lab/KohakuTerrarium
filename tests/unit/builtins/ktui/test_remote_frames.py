"""Frames of a chat socket that concern the session, not one creature's output."""

from kohakuterrarium.builtins.ktui.remote_frames import FrameDispatch


async def test_a_message_that_waits_for_its_machine_is_noted():
    session = FrameDispatch()
    session.creatures = {}
    noted = []
    session.on_state = lambda level, text: noted.append((level, text))
    # The frame names the creature as the client called it, which may be its id.
    await session.dispatch(
        {"type": "input_waits", "source": "c_1", "event_id": "e1", "machine": "desk"}
    )
    assert noted == [
        ("warning", "not on desk yet: the message arrives there once it is back")
    ]


async def test_an_error_of_the_session_looks_again_who_is_there():
    session = FrameDispatch()
    session.creatures = {}
    noted, spawned = [], []
    session.on_state = lambda level, text: noted.append((level, text))
    session.refresh_creatures = lambda: "refresh"
    session.spawn = spawned.append
    await session.dispatch({"type": "error", "content": "'scout' not found"})
    assert noted == [("error", "'scout' not found")]
    assert spawned == ["refresh"]


async def test_a_message_that_was_not_taken_is_given_back():
    session = FrameDispatch()
    session.creatures = {}
    noted, back = [], []
    session.on_state = lambda level, text: noted.append(text)
    session.on_refused = back.append
    session.refresh_creatures = lambda: None
    session.spawn = lambda work: None
    # it names a creature that left, so no creature here can show it
    await session.dispatch(
        {"type": "error", "source": "scout", "content": "gone", "event_id": "e1"}
    )
    assert (back, noted) == (["e1"], ["gone"])
