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
