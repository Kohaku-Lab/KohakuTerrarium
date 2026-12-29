"""Unit tests for :mod:`kohakuterrarium.core.trigger_manager`."""

import asyncio
import gc
import time
import weakref
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.trigger_manager import (
    SCHEDULE_DRIFT_THRESHOLD_S,
    TriggerManager,
)
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.session.history.speaker import said_in
from tests.helpers.waiting import wait_until

# ── stub triggers ─────────────────────────────────────────────────


class _StubTrigger(BaseTrigger):
    """Emits events from an asyncio.Queue."""

    def __init__(self):
        super().__init__()
        self.queue: asyncio.Queue[TriggerEvent | None] = asyncio.Queue()
        self.context_updates: list[dict] = []
        self.start_count = 0
        self.stop_count = 0

    async def _on_start(self) -> None:
        self.start_count += 1

    async def _on_stop(self) -> None:
        self.stop_count += 1

    async def wait_for_trigger(self) -> TriggerEvent | None:
        if not self._running:
            return None
        return await self.queue.get()

    def _on_context_update(self, context):
        self.context_updates.append(dict(context))


class _RaisingContextTrigger(_StubTrigger):
    def _on_context_update(self, context):
        raise RuntimeError("ctx update boom")


class _ResumableTrigger(_StubTrigger):
    resumable = True

    def to_resume_dict(self):
        return {"saved": True}


class _DrainTrigger(_StubTrigger):
    """Reports a backlog via drain_ready — the ChannelTrigger contract."""

    def __init__(self, backlog):
        super().__init__()
        self._backlog = list(backlog)

    def drain_ready(self):
        out, self._backlog = self._backlog, []
        return out


class _StubStore:
    def __init__(self):
        self.state_calls: list[dict] = []
        self.events: list[tuple] = []

    def save_state(self, agent_name, **kwargs):
        self.state_calls.append({"agent": agent_name, **kwargs})

    def append_event(self, agent_name, event_type, payload):
        self.events.append((agent_name, event_type, payload))


@pytest.fixture
def mgr():
    events: list[TriggerEvent] = []

    async def process(event):
        events.append(event)

    m = TriggerManager(process)
    m._collected = events  # accessible to tests
    yield m


# ── firings reach the agent's queue at once ───────────────────────


class _Queue:
    """Collects posted events and hands out the future of their turn."""

    def __init__(self):
        self.posted: list = []
        self.turn_end = asyncio.get_running_loop().create_future()

    def post(self, event):
        self.posted.append(event.content)
        return self.turn_end


async def _refuse(event):
    raise AssertionError("an event with a queue is not processed directly")


def _tick(text):
    return TriggerEvent(type="tick", content=text)


class TestPosting:

    async def test_a_prompt_that_fired_is_not_taken_for_the_user(self):
        fired = []
        m = TriggerManager(_refuse, post_event=fired.append)
        await m.add(TimerTrigger(0.01, prompt="Look at the build"), trigger_id="t1")
        await wait_until(lambda: len(fired) >= 2)
        await m.stop_all()
        for event in fired[:2]:
            said = said_in(event.prompt_override)
            assert "t1" in event.prompt_override
            assert not said.by_user and said.text == "Look at the build"

    async def test_a_time_that_comes_in_a_turn_is_left_out_when_it_says_so(self):
        queue, turns = _Queue(), []
        m = TriggerManager(
            _refuse,
            post_event=queue.post,
            running_turn=lambda: turns[-1] if turns else None,
        )
        trigger = _StubTrigger()
        trigger.skip_busy = True
        await m.add(trigger, trigger_id="t")
        turns.append(asyncio.get_running_loop().create_future())
        trigger.queue.put_nowait(_tick("in the turn"))
        await wait_until(trigger.queue.empty)
        await asyncio.sleep(0)
        turns.clear()
        trigger.queue.put_nowait(_tick("after it"))
        await wait_until(lambda: queue.posted)
        assert queue.posted == ["after it"]
        await m.stop_all()

    async def test_the_backlog_is_queued_and_announced_with_the_firing(self):
        queue, fired = _Queue(), []
        m = TriggerManager(_refuse, post_event=queue.post)
        m.on_trigger_fired = lambda tid, event: fired.append((tid, event.content))
        trigger = _DrainTrigger([_tick("b"), _tick("c")])
        trigger.waits_for_turn = True
        await m.add(trigger, trigger_id="t")
        trigger.queue.put_nowait(_tick("a"))
        await wait_until(lambda: len(fired) == 3)
        assert queue.posted == ["a", "b", "c"]
        assert fired == [("t", "a"), ("t", "b"), ("t", "c")]
        await m.stop_all()


class TestSuspendResumeGate:

    async def test_suspended_loop_stops_consuming_until_resumed(self):
        collected: list = []

        async def process(e):
            collected.append(e)

        m = TriggerManager(process)
        t = _StubTrigger()
        m.suspend_all()
        tid = await m.add(t)
        # Even with an event ready, the suspended loop does not consume it.
        await t.queue.put(TriggerEvent(type="tick", content="x"))
        await asyncio.sleep(0.05)
        assert collected == []
        # Resuming releases the loop; the event flows.
        m.resume_all()
        await wait_until(lambda: collected)
        assert [e.content for e in collected] == ["x"]
        await m.remove(tid)


# ── event loop wiring ─────────────────────────────────────────────


class TestEventLoop:

    async def test_callback_exception_is_swallowed(self, mgr):
        def explode(_tid, _evt):
            raise RuntimeError("nope")

        mgr.on_trigger_fired = explode
        t = _StubTrigger()
        tid = await mgr.add(t)
        await t.queue.put(TriggerEvent(type="timer"))
        # Event still reaches process_event despite callback raising.
        await wait_until(lambda: mgr._collected)
        await mgr.remove(tid)

    @pytest.mark.parametrize("first", [None, RuntimeError("trigger boom")])
    async def test_a_source_that_gave_nothing_or_failed_once_is_asked_again(
        self, mgr, first
    ):
        class _Stumbles(_StubTrigger):
            async def wait_for_trigger(self):
                got = await super().wait_for_trigger()
                if isinstance(got, Exception):
                    raise got
                return got

        t = _Stumbles()
        tid = await mgr.add(t)
        await t.queue.put(first)
        await t.queue.put(TriggerEvent(type="timer", content="real"))
        await wait_until(lambda: mgr._collected)
        assert [event.content for event in mgr._collected] == ["real"]
        await mgr.remove(tid)


# ── start_all / stop_all ──────────────────────────────────────────


class TestStartStopAll:

    async def test_start_all_skips_already_started(self, mgr):
        t = _StubTrigger()
        await mgr.add(t)  # already started
        await mgr.start_all()
        # Still only started once.
        assert t.start_count == 1
        await mgr.stop_all()


class _HostAgent:
    def __init__(self, name):
        self.config = SimpleNamespace(name=name)


class _ProtocolTrigger:
    """A protocol-only trigger (not a BaseTrigger) with its own bind_host."""

    def __init__(self):
        self.bound: list[tuple[str, str]] = []

    def bind_host(self, creature_id, agent_name, agent):
        self.bound.append((creature_id, agent_name))

    async def start(self):
        pass

    async def stop(self):
        pass

    async def wait_for_trigger(self):
        await asyncio.Event().wait()

    def set_context(self, context):
        pass


class TestHostBinding:
    async def test_every_trigger_knows_the_creature_it_belongs_to(self, mgr):
        agent = _HostAgent("bot")
        mgr.set_host_agent(agent)
        of_config, early, late = _StubTrigger(), _StubTrigger(), _StubTrigger()
        await mgr.add(early)
        # Outside of an engine the name of the agent stands for its id.
        assert (early.host_creature_id, early.host_agent_name) == ("bot", "bot")
        assert early.host_agent is agent
        mgr.set_host_creature_id("bot_1a2b")
        assert early.host_creature_id == "bot_1a2b"
        await mgr.add(late)
        mgr.configure("cfg", of_config)
        await mgr.start_all()
        assert of_config.host_creature_id == late.host_creature_id == "bot_1a2b"
        await mgr.stop_all()

    async def test_protocol_trigger_bind_host_is_called(self, mgr):
        agent = _HostAgent("bot")
        mgr.set_host_agent(agent)
        mgr.set_host_creature_id("bot_7")
        t = _ProtocolTrigger()
        await mgr.add(t, autostart=False)
        assert t.bound[-1] == ("bot_7", "bot")

    async def test_trigger_does_not_keep_its_agent_alive(self, mgr):
        agent = _HostAgent("gone")
        mgr.set_host_agent(agent)
        t = _StubTrigger()
        await mgr.add(t, autostart=False)
        assert t.host_agent is agent
        probe = weakref.ref(agent)
        del agent
        gc.collect()
        assert probe() is None
        assert t.host_agent is None
        assert t.host_creature_id == "gone"


# ── set_context_all ───────────────────────────────────────────────


class TestSetContextAll:

    async def test_swallow_per_trigger_failures(self, mgr):
        bad = _RaisingContextTrigger()
        good = _StubTrigger()
        await mgr.add(bad)
        await mgr.add(good)
        # Should not raise — bad trigger's exception is swallowed,
        # good trigger still receives the update.
        mgr.set_context_all({"k": "v"})
        assert good.context_updates == [{"k": "v"}]
        await mgr.stop_all()


# ── resumable persistence ─────────────────────────────────────────


class TestResumablePersistence:

    async def test_only_what_can_come_back_is_saved(self, mgr):
        store = _StubStore()
        mgr._session_store = store
        await mgr.add(_StubTrigger(), trigger_id="here_only")
        await mgr.add(_ResumableTrigger(), trigger_id="r1")
        [saved] = store.state_calls[-1]["triggers"]
        assert saved["trigger_id"] == "r1" and saved["data"] == {"saved": True}
        await mgr.stop_all()

    async def test_remove_survives_failing_stop_hook(self, mgr):
        """A trigger whose stop hook raises must still be forgotten from
        memory AND vanish from the persisted snapshot — removal was
        already decided, so a half-stopped trigger must not come back
        to life on resume."""
        store = _StubStore()
        mgr._session_store = store
        mgr._agent_name = "a1"

        class _BrokenStop(_ResumableTrigger):
            async def _on_stop(self):
                raise RuntimeError("stop boom")

        tid = await mgr.add(_BrokenStop(), trigger_id="bad")
        removed = await mgr.remove(tid)
        assert removed is True
        assert mgr.get(tid) is None
        last = store.state_calls[-1]
        assert last["triggers"] == []

    async def test_remove_converges_snapshot_when_cancelled_mid_teardown(self, mgr):
        """External cancellation between the memory pop and the snapshot
        write must not leave the deleted trigger on disk — removal was
        decided, so persistence may not depend on teardown completing."""

        class _SlowStop(_StubTrigger):
            resumable = True

            def __init__(self):
                super().__init__()
                self.release = asyncio.Event()
                self.stop_entered = False

            async def _on_stop(self):
                self.stop_entered = True
                await self.release.wait()

            def to_resume_dict(self):
                return {"saved": True}

        store = _StubStore()
        mgr._session_store = store
        mgr._agent_name = "a1"
        slow = _SlowStop()
        tid = await mgr.add(slow, trigger_id="slow")
        remover = asyncio.create_task(mgr.remove(tid))
        for _ in range(200):
            if slow.stop_entered:
                break
            await asyncio.sleep(0)
        assert slow.stop_entered
        remover.cancel()
        with pytest.raises(asyncio.CancelledError):
            await remover
        # Deletion was decided -> disk must reflect it even though
        # teardown never completed.
        assert mgr.get(tid) is None
        last = store.state_calls[-1]
        assert last["triggers"] == []


# ── schedule_drift observability ──────────────────────────────────


class TestScheduleDrift:
    async def test_only_a_late_firing_is_recorded(self, mgr):
        store = _StubStore()
        mgr._session_store = store
        mgr._agent_name = "a1"
        t = _StubTrigger()
        tid = await mgr.add(t)
        for late in (0.0, SCHEDULE_DRIFT_THRESHOLD_S + 5.0):
            evt = TriggerEvent(type="timer")
            object.__setattr__(evt, "scheduled_at", time.time() - late)
            await t.queue.put(evt)
        await wait_until(lambda: store.events)
        [(agent, etype, payload)] = store.events
        assert (agent, etype, payload["trigger_id"]) == ("a1", "schedule_drift", tid)
        assert payload["drift_ms"] >= SCHEDULE_DRIFT_THRESHOLD_S * 1000
        await mgr.remove(tid)


async def test_a_store_that_cannot_write_stops_no_change_of_the_triggers(mgr):
    class _FullDisk(_StubStore):
        def save_state(self, agent_name, **kwargs):
            raise RuntimeError("disk")

    mgr._session_store = _FullDisk()
    await mgr.add(_ResumableTrigger(), trigger_id="r1")
    assert mgr.get("r1").running
    assert await mgr.remove("r1") is True
    assert mgr.get("r1") is None
