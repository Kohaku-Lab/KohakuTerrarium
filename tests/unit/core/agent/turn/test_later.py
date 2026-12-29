"""When messages that are read later open a turn; the clock is moved by hand."""

import math
from types import SimpleNamespace

import pytest

import kohakuterrarium.core.agent.turn.later as later
from kohakuterrarium.core.agent.turn.choosing import joining, opening
from kohakuterrarium.core.agent.turn.later import Pace, ReadsLater
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.events import LATER, WITH_NEXT, TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope, EventInbox
from tests.helpers.creatures.quiet_loop import held_loop


class _Desk:
    def __init__(self, clock, paces):
        self.clock, self.inbox = clock, EventInbox()
        self.inbox.use(held_loop(Conversation()))
        self.desk = ReadsLater(self.inbox, lambda: True)
        self.desk.pace_of = lambda channel: paces[channel]
        self.inbox.on_change = self.desk.look

    def come(self, text, channel="shop", later=True):
        event = TriggerEvent(type="channel_message", content=text)
        event.context = {LATER: later, "channel": channel}
        env = EventEnvelope(event)
        env.queued_at = self.clock.now
        self.desk.hold(env)

    def opened(self, now):
        """What opens a turn at ``now``, and is taken by it."""
        self.clock.now = now
        self.desk.look()
        if not self.inbox:
            return []
        self.desk.turn_began()
        run = opening(self.inbox.envelopes())
        self.inbox.take_out(run)
        return [env.event.content for env in run]


@pytest.fixture
def clock(monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(later, "time", SimpleNamespace(monotonic=lambda: clock.now))
    return clock


async def test_a_channel_is_read_when_quiet_or_full_with_a_pause_between(clock):
    one = _Desk(clock, {"shop": Pace(60, 3, 180), "yard": Pace(60, 3, 180)})
    one.come("a")
    clock.now = 1050
    one.come("b")
    assert one.opened(1109) == []
    assert one.opened(1110) == ["a", "b"]
    # Enough of them, but too soon after that reading; two channels are read together.
    for text in "cde":
        one.come(text)
    one.come("f", "yard")
    assert one.opened(1200) == []
    assert one.opened(1290) == ["c", "d", "e", "f"]
    # Long after the pause, the third is enough at once.
    clock.now = 2000
    for text in "gh":
        one.come(text)
    assert one.opened(2001) == []
    one.come("i")
    assert one.opened(2001) == ["g", "h", "i"]


async def test_who_is_waited_for_reads_at_once_but_not_twice_in_a_row(clock):
    """Faults: a creator waited out the quiet time; two creatures that both are waited
    for answered each other for ever."""
    one = _Desk(clock, {"shop": Pace(60, 9, 180), "yard": Pace(math.inf, math.inf)})
    one.desk.is_awaited = lambda: True
    one.come("a", "yard")
    assert one.opened(1001) == []
    one.come("b")
    assert one.opened(1001) == ["a", "b"]
    one.come("c")
    assert one.opened(1002) == [] and one.opened(1061) == ["c"]
    one.inbox.put(EventEnvelope(TriggerEvent(type="user_input", content="hello")))
    assert one.opened(1062) == ["hello"]
    one.come("d")
    assert one.opened(1063) == ["d"]


async def test_what_waits_for_a_name_opens_no_turn_but_joins_one(clock):
    one = _Desk(clock, {"shop": Pace(math.inf, math.inf)})
    for text in "abc":
        one.come(text)
    assert one.opened(9999) == [] and not one.desk.will_read
    # A turn that would end takes nothing for it alone.
    assert joining(one.inbox.envelopes(), aside_alone=False) == []
    one.inbox.put(EventEnvelope(TriggerEvent(type="user_input", content="hello")))
    assert one.opened(9999) == ["a", "b", "c", "hello"]


async def test_what_is_for_somebody_outside_the_team_waits_for_another_turn(clock):
    one = _Desk(clock, {"shop": Pace(60, 2, 0)})
    for text in "abc":
        one.come(text, later=WITH_NEXT)
    assert one.opened(9000) == [] and not one.desk.will_read
    # It counts not towards the messages that are enough, and is read with them.
    one.come("d")
    assert one.opened(9000) == [] and one.opened(9060) == ["a", "b", "c", "d"]


async def test_after_a_restart_nothing_opens_a_turn_until_something_new_comes(clock):
    one = _Desk(clock, {"shop": Pace(60, 2, 0)})
    with one.desk.rest():
        for text in "abc":
            one.come(text)
    assert one.opened(5000) == [] and not one.desk.will_read
    one.come("d")
    assert one.opened(5000) == ["a", "b", "c", "d"]


async def test_active_is_who_wrote_within_the_last_turns(clock):
    one = _Desk(clock, {})
    one.desk.turn_began()
    one.desk.wrote_in("shop")
    states = []
    for _ in range(4):
        states.append(one.desk.is_active("shop", 3))
        one.desk.turn_began()
    assert states == [True, True, True, False]
    # The next process goes on with it, and a channel with a new name keeps it.
    after = _Desk(clock, {}).desk
    after.recall(one.desk.activity())
    after.renamed("shop", "yard")
    assert after.is_active("yard", 5) and not after.is_active("shop", 5)
