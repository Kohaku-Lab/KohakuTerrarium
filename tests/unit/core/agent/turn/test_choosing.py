"""Which of the waiting events open a turn, and which join a running one."""

import pytest

from kohakuterrarium.core.agent.turn.choosing import joining, opening
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope


def _env(
    content: str,
    *,
    stackable: bool = True,
    type: str = "user_input",
    aside: bool = False,
    **context,
) -> EventEnvelope:
    event = TriggerEvent(
        type=type, content=content, stackable=stackable, context=context
    )
    env = EventEnvelope(event)
    env.aside = aside
    return env


def _texts(envelopes) -> list[str]:
    return [env.event.content for env in envelopes]


def _queue(name: str) -> list[EventEnvelope]:
    match name:
        case "a fault has a turn of its own":
            return [
                _env("s1"),
                _env("fault", stackable=False, type="error"),
                _env("s2", type="timer"),
            ]
        case "nothing overtakes an awaited event of its sender":
            return [
                _env("run", await_turn=True),
                _env("typed after"),
                _env("alice 1", type="creature_output", source="alice"),
                _env("bob", type="creature_output", source="bob"),
                _env("alice 2", type="creature_output", source="alice"),
            ]
        case "a rerun keeps everything behind it":
            return [
                _env("before", type="timer"),
                _env("again", stackable=False, rerun=True),
                _env("behind", type="timer"),
            ]


@pytest.mark.parametrize(
    "queue, joins, opens",
    [
        ("a fault has a turn of its own", ["s1", "s2"], ["s1", "s2"]),
        (
            "nothing overtakes an awaited event of its sender",
            ["alice 1", "bob", "alice 2"],
            ["run"],
        ),
        ("a rerun keeps everything behind it", ["before"], ["again"]),
    ],
)
def test_events_join_unless_one_of_a_turn_of_its_own_holds_them(queue, joins, opens):
    waiting = _queue(queue)
    assert _texts(joining(waiting)) == joins
    assert _texts(opening(waiting)) == opens


def test_a_rerun_turn_leaves_what_its_sender_had_waiting_before_it():
    early = _env("early", type="timer")
    rerun = _env("again", stackable=False, rerun=True)
    waiting = [early, _env("late", type="timer"), _env("other", type="monitor")]
    assert _texts(joining(waiting, after=rerun.number)) == ["other"]


def test_a_moment_closes_the_queue_for_what_came_later():
    early, late = _env("early"), _env("late")
    early.queued_at, late.queued_at = 1.0, 3.0
    assert _texts(joining([early, late], queued_before=2.0)) == ["early"]


def test_what_was_set_aside_opens_nothing_and_comes_along():
    aside = _env("read me later", type="timer", aside=True)
    assert opening([aside]) == []
    assert joining([aside], aside_alone=False) == []
    assert _texts(opening([aside, _env("hello")])) == ["read me later", "hello"]
