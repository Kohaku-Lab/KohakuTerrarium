"""Frames of a chat socket that concern the session, not one creature's output."""

from types import SimpleNamespace

from kohakuterrarium.terminal.ktui.remote.frames import FrameDispatch
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature
from kohakuterrarium.testing.output import OutputRecorder


class _Screen(OutputRecorder):
    def on_activity_with_metadata(self, activity_type, detail, metadata):
        self.on_activity(activity_type, detail)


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


async def test_what_the_history_has_drawn_is_not_drawn_again():
    session = FrameDispatch()
    out = _Screen()
    agent = SimpleNamespace(
        output_router=SimpleNamespace(default_output=out),
        processing=True,
        shown_up_to=20,
    )
    creature = SimpleNamespace(name="alice", former_names=(), agent=agent, home="_host")
    session.creatures = {"c_1": creature}
    kinds = ["tool_done", "interrupt", "token_usage"]
    # Told between the opening of the line and the answer that has them already.
    for position, detail in ((18, "drawn"), (21, "new")):
        for kind in kinds:
            frame = {"type": "activity", "activity_type": kind, "detail": detail}
            place = {"source": "alice", "log_position": position}
            await session.dispatch({**frame, **place})
    # A call that waits is in no history.
    waits = {"type": "activity", "activity_type": "tool_waiting", "detail": "waits"}
    await session.dispatch({**waits, "source": "alice", "log_position": 18})
    told = [(one.activity_type, one.detail) for one in out.activities]
    assert told == [*((kind, "new") for kind in kinds), ("tool_waiting", "waits")]


def test_a_turn_that_came_in_a_gap_and_is_answered_again_begins_anew():
    row = {"creature_id": "c_1", "name": "alice", "graph_id": "g_1"}
    agent = RemoteCreature(FrameDispatch(), row).agent
    assert not agent.begins(6, 1)
    said = {"type": "user_message", "content": "hi", "turn_index": 7}
    agent.session_store.events = [{**said, "branch_id": 1, "event_id": 1}]
    assert agent.begins(7, 2)
    assert not agent.begins(8, 1)


async def test_a_creature_with_only_a_job_is_in_no_turn():
    session = FrameDispatch()
    row = {"creature_id": "c_1", "name": "alice", "graph_id": "g_1"}
    only_a_job = {"turn": {"state": "running"}, "is_processing": False}
    creature = RemoteCreature(session, {**row, **only_a_job})
    assert not creature.agent.processing

    # A turn was opened, and what opened it was taken back.
    out = _Screen()
    creature.agent.output_router = SimpleNamespace(default_output=out)
    creature.agent.processing = True
    session.creatures = {"c_1": creature}
    for processing, ends in ((True, 0), (False, 1)):
        told = {"type": "work", "source": "alice", "processing": processing}
        await session.dispatch({**told, "work_at": 7})
        assert (creature.agent.processing, out.processing_ends) == (processing, ends)
