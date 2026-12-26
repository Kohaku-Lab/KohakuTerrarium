"""What waits for the turns of a creature: changed, set aside and turned away."""

from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.pending import stamp_pending_id
from tests.helpers.creatures.queued_turns import queued_turns
from tests.helpers.waiting import wait_until


def _texts(envelopes) -> list[str]:
    return [env.event.content for env in envelopes]


def _drive(content: str) -> EventEnvelope:
    return EventEnvelope(TriggerEvent(type="drive_ready", content=content))


async def test_a_waiting_message_changes_until_a_turn_has_it(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        agent = turns.agent
        inbox, message = agent._event_inbox, create_user_input_event("original")
        pending = stamp_pending_id(message)
        agent.pause()
        turns.send(message)
        await wait_until(lambda: len(inbox) == 1)
        assert inbox.edit(pending, "corrected")
        assert not inbox.edit("another", "not this one")
        agent.resume()
        await turns.settle()
        assert not inbox.edit(pending, "too late")
        assert "corrected" in str(agent.llm.last_messages)
        assert "original" not in str(agent.llm.last_messages)


async def test_what_is_turned_away_leaves_the_rest_in_its_order(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        agent = turns.agent
        inbox = agent._event_inbox
        agent.pause()
        event = create_user_input_event("twice")
        first, second = EventEnvelope(event), EventEnvelope(event)
        ready = [_drive("d1"), _drive("d2")]
        for env in (ready[0], first, ready[1], second):
            inbox.put(env)
        # The same event queued twice is two envelopes.
        inbox.drop([second], "rejected")
        inbox.drop([second], "rejected")
        assert _texts(inbox.envelopes()) == ["twice", "d1", "d2"]
        gone = inbox.remove_where(lambda ev: ev.type.startswith("drive_"))
        assert _texts(gone) == ["d1", "d2"]
        assert inbox.envelopes() == (first,)
        assert not inbox.has_event(lambda ev: ev.type == "drive_ready")
        agent.resume()
        await turns.settle()
        assert not inbox


async def test_what_is_set_aside_waits_for_another_event(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        agent = turns.agent
        inbox = agent._event_inbox
        agent.pause()
        inbox.put(EventEnvelope(TriggerEvent(type="timer", content="a tick")))
        inbox.set_aside(lambda ev: ev.type == "timer")
        assert not inbox and _texts(inbox.aside) == ["a tick"]
        agent.resume()
        await turns.settle()
        assert agent.llm.call_count == 0
        turns.send("hello")
        await turns.settle()
        assert agent.llm.call_count == 1
        assert "a tick" in str(agent.llm.last_messages) and not inbox.aside


async def test_what_is_brought_back_opens_a_turn(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        inbox = turns.agent._event_inbox
        turns.agent.pause()
        inbox.put(EventEnvelope(TriggerEvent(type="timer", content="a tick")))
        inbox.set_aside(lambda ev: ev.type == "timer")
        turns.agent.resume()
        assert inbox.bring_back(lambda ev: ev.type == "timer") == 1
        await wait_until(lambda: turns.agent.llm.call_count == 1)
        await turns.settle()
