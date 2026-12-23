"""Unit tests for :class:`kohakuterrarium.core.event_inbox.EventInbox`.

The single infinite queue behind the queue-first event system. These pin
the primitive guarantees the consumer relies on: atomic full-queue claim,
drain past events that keep their own turn, the no-lost-wakeup park, and id-targeted
edit/cancel that win only before the claim.
"""

import asyncio

import pytest

from kohakuterrarium.core.event_inbox import EventEnvelope, EventInbox, TurnOutcome
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.pending_input import stamp_pending_id


def _env(
    content: str,
    *,
    stackable: bool = True,
    future=None,
    type: str = "user_input",
    context: dict | None = None,
) -> EventEnvelope:
    return EventEnvelope(
        TriggerEvent(
            type=type, content=content, stackable=stackable, context=context or {}
        ),
        future=future,
    )


def _texts(envelopes):
    return [env.event.content for env in envelopes]


class TestDrain:
    def test_put_then_drain_all_is_atomic_and_ordered(self):
        inbox = EventInbox()
        assert inbox.empty()
        for c in "abc":
            inbox.put(_env(c))
        assert len(inbox) == 3
        claimed = inbox.drain_all()
        assert [e.event.content for e in claimed] == ["a", "b", "c"]
        # Fully drained in one claim.
        assert inbox.empty()
        assert inbox.drain_all() == []

    def test_drain_foldable_goes_past_an_event_with_a_turn_of_its_own(self):
        inbox = EventInbox()
        inbox.put(_env("s1"))
        inbox.put(_env("ns", stackable=False, type="error"))
        inbox.put(_env("s2"))
        assert _texts(inbox.drain_foldable()) == ["s1", "s2"]
        assert _texts(inbox.envelopes()) == ["ns"]

    def test_nothing_overtakes_an_awaited_event_of_its_sender(self):
        inbox = EventInbox()
        inbox.put(_env("run", context={"await_turn": True}))
        inbox.put(_env("typed after"))
        inbox.put(_env("alice 1", type="creature_output", context={"source": "alice"}))
        inbox.put(_env("bob", type="creature_output", context={"source": "bob"}))
        inbox.put(_env("alice 2", type="creature_output", context={"source": "alice"}))
        assert _texts(inbox.drain_foldable()) == ["alice 1", "bob", "alice 2"]
        assert _texts(inbox.envelopes()) == ["run", "typed after"]
        # The awaited event opens the next turn alone.
        assert _texts(inbox.claim_run()) == ["run"]
        assert _texts(inbox.claim_run()) == ["typed after"]

    async def test_a_plain_event_somebody_waits_for_joins_the_turn(self):
        inbox = EventInbox()
        future = asyncio.get_running_loop().create_future()
        inbox.put(_env("ff1"))
        inbox.put(_env("watched", future=future))
        assert _texts(inbox.drain_foldable()) == ["ff1", "watched"]

    def test_a_rerun_keeps_everything_behind_it(self):
        inbox = EventInbox()
        inbox.put(_env("before", type="timer"))
        inbox.put(_env("again", stackable=False, context={"rerun": True}))
        inbox.put(_env("behind", type="timer"))
        assert _texts(inbox.drain_foldable()) == ["before"]
        assert _texts(inbox.envelopes()) == ["again", "behind"]

    def test_a_rerun_turn_leaves_what_waited_before_it(self):
        inbox = EventInbox()
        inbox.put(_env("early", type="timer"))
        rerun = _env("again", stackable=False, context={"rerun": True})
        inbox.put(_env("late", type="timer"))
        inbox.put(_env("other", type="monitor"))
        assert _texts(inbox.drain_foldable(after=rerun.number)) == ["other"]
        assert _texts(inbox.envelopes()) == ["early", "late"]

    def test_a_moment_closes_the_queue_for_what_came_later(self):
        inbox = EventInbox()
        early, late = _env("early"), _env("late")
        early.queued_at, late.queued_at = 1.0, 3.0
        inbox.put(early)
        inbox.put(late)
        assert _texts(inbox.drain_foldable(queued_before=2.0)) == ["early"]

    def test_every_change_of_the_queue_is_reported(self):
        inbox, sizes = EventInbox(), []
        inbox.on_change = lambda: sizes.append(len(inbox))
        first, second = _env("a"), _env("b")
        inbox.put(first)
        inbox.put(second)
        inbox.withdraw(first)
        inbox.drain_foldable()
        inbox.drain_foldable()
        assert sizes == [1, 2, 1, 0]


class TestWakeup:
    async def test_wait_returns_immediately_when_non_empty(self):
        inbox = EventInbox()
        inbox.put(_env("x"))
        # Must not block — the queue already has an item.
        await asyncio.wait_for(inbox.wait_nonempty(), timeout=1.0)

    async def test_put_after_park_wakes_the_consumer(self):
        inbox = EventInbox()
        woke = asyncio.Event()

        async def consumer():
            await inbox.wait_nonempty()
            woke.set()

        task = asyncio.create_task(consumer())
        await asyncio.sleep(0)  # let it park
        assert not woke.is_set()
        inbox.put(_env("late"))  # enqueue IS the wake
        await asyncio.wait_for(woke.wait(), timeout=1.0)
        await task

    async def test_put_before_park_is_not_lost(self):
        # The classic no-lost-wakeup race: an item landing exactly when
        # the consumer is about to park must be seen, not lost.
        inbox = EventInbox()
        inbox.put(_env("early"))
        # wait_nonempty re-checks the deque before creating a latch.
        await asyncio.wait_for(inbox.wait_nonempty(), timeout=1.0)
        assert not inbox.empty()

    async def test_wait_put_observes_arrival_not_residency(self):
        # Residents queued behind the active turn must NOT satisfy it —
        # only the NEXT enqueue does (the _wait_handles arrival waiter
        # would otherwise spin on already-queued background events).
        inbox = EventInbox()
        inbox.put(_env("resident"))
        waiter = asyncio.create_task(inbox.wait_put())
        await asyncio.sleep(0)
        assert not waiter.done()
        inbox.put(_env("fresh"))
        await asyncio.wait_for(waiter, timeout=1.0)

    def test_has_event_matches_by_predicate(self):
        inbox = EventInbox()
        inbox.put(EventEnvelope(TriggerEvent(type="tool_complete", content="x")))
        assert not inbox.has_event(lambda ev: ev.type == "user_input")
        inbox.put(_env("hello"))
        assert inbox.has_event(lambda ev: ev.type == "user_input")
        inbox.drain_all()
        assert not inbox.has_event(lambda ev: ev.type == "user_input")


class TestEditCancelRemove:
    def test_edit_wins_before_claim_and_noops_after(self):
        inbox = EventInbox()
        evt = create_user_input_event("original")
        pid = stamp_pending_id(evt)
        inbox.put(EventEnvelope(evt))
        assert inbox.edit(pid, "corrected") is True
        # After the claim the envelope is gone — edit is a plain no-op.
        claimed = inbox.drain_all()
        assert claimed[0].event.content == "corrected"
        assert inbox.edit(pid, "too late") is False

    async def test_cancel_drops_and_resolves_future(self):
        inbox = EventInbox()
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        evt = create_user_input_event("cancel me")
        pid = stamp_pending_id(evt)
        inbox.put(EventEnvelope(evt, future=fut))
        assert inbox.cancel(pid) is True
        assert inbox.empty()
        # A cancelled awaiting caller must not hang — its future resolves.
        assert fut.done()
        assert isinstance(fut.result(), TurnOutcome)
        assert fut.result().status == "rejected"
        # Already gone — cancel again is a no-op.
        assert inbox.cancel(pid) is False

    def test_withdraw_uses_identity_and_keeps_other_equal_envelopes(self):
        inbox = EventInbox()
        event = create_user_input_event("same")
        first, second = EventEnvelope(event), EventEnvelope(event)
        inbox.put(first)
        inbox.put(second)
        inbox.withdraw(second)
        inbox.withdraw(second)  # Already claimed/removed is a no-op.
        remaining = inbox.drain_all()
        assert len(remaining) == 1 and remaining[0] is first

    def test_remove_where_returns_matches_and_keeps_rest(self):
        inbox = EventInbox()
        inbox.put(EventEnvelope(TriggerEvent(type="drive_ready", content="d1")))
        inbox.put(EventEnvelope(TriggerEvent(type="user_input", content="keep")))
        inbox.put(EventEnvelope(TriggerEvent(type="drive_ready", content="d2")))
        removed = inbox.remove_where(lambda ev: ev.type.startswith("drive_"))
        assert [e.event.content for e in removed] == ["d1", "d2"]
        assert [e.event.type for e in inbox.drain_all()] == ["user_input"]


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__, "-v"])
