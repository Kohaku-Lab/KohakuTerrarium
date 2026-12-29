"""Work of a store on its one thread: order, and what closing does to it."""

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.session.attach.service import _emit_lineage
from kohakuterrarium.session.occupancy.gate import GATE
from kohakuterrarium.session.store.lifecycle import affinity as store_affinity_mod
from tests.helpers.loop_witness import LoopWitness, loop_ran_meanwhile


async def test_run_does_not_block_event_loop(store):
    witness = LoopWitness(asyncio.get_running_loop())

    def block():
        witness.observe()
        return threading.get_ident()

    assert await store.run(block) != threading.get_ident()
    assert witness.never_blocked, "store.run blocked the event loop"


async def test_loop_witness_fails_a_call_made_on_the_loop_thread():
    witness = LoopWitness(asyncio.get_running_loop())
    assert not witness.never_blocked
    witness.results.append(loop_ran_meanwhile(witness.loop, timeout=0.01))
    assert witness.never_blocked is False


def test_all_work_is_done_by_one_thread_however_many_ask_first(store, monkeypatch):
    made = []

    def slow_executor(*args, **kwargs):
        # Widens the moment in which the others ask as well.
        time.sleep(0.01)
        made.append(ThreadPoolExecutor(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(store_affinity_mod, "ThreadPoolExecutor", slow_executor)
    together = threading.Barrier(8)

    def ask(_):
        together.wait(30)
        return store.submit(threading.get_ident).result(30)

    with ThreadPoolExecutor(max_workers=8) as pool:
        workers = list(pool.map(ask, range(8)))
    assert len(set(workers)) == len(made) == 1


async def test_a_closed_store_takes_no_work(store):
    store.close()
    with pytest.raises(RuntimeError, match="closed"):
        await store.run(lambda: None)
    with pytest.raises(RuntimeError, match="closed"):
        store.submit(lambda: None)


@pytest.mark.parametrize("dispatch", ["run", "submit"])
@pytest.mark.parametrize("warm", [False, True], ids=["cold", "warm"])
def test_work_asked_for_while_closing_is_done_or_refused(
    store, monkeypatch, dispatch, warm
):
    store.state["sentinel"] = "kept"
    if warm:
        store.submit(lambda: None).result(timeout=30)
    entered, release = threading.Event(), threading.Event()
    original = store._ensure_affinity

    def gated_ensure():
        entered.set()
        assert release.wait(30)
        return original()

    def request():
        if dispatch == "run":
            return asyncio.run(store.run(store.state.get, "sentinel"))
        return store.submit(store.state.get, "sentinel").result(30)

    monkeypatch.setattr(store, "_ensure_affinity", gated_ensure)
    with ThreadPoolExecutor(max_workers=2) as pool:
        asked = pool.submit(request)
        try:
            assert entered.wait(30)
            closing = pool.submit(store.close, update_status=False)
            # A close that does not wait for the request is done by then.
            with pytest.raises(TimeoutError):
                closing.result(timeout=0.02)
        finally:
            release.set()
        closing.result(30)
        try:
            assert asked.result(30) == "kept"
        except RuntimeError as refused:
            assert "closed" in str(refused)


def test_close_from_worker_is_rejected_without_disposing_store(store):
    with pytest.raises(RuntimeError, match="affinity worker"):
        store.submit(store.close).result(timeout=30)
    assert GATE.snapshot(store.path).legacy_active == 1
    store.submit(store.state.put, "still-open", "value").result(timeout=30)
    assert store.submit(store.state.get, "still-open").result(timeout=30) == "value"


@pytest.mark.parametrize("cancel_when", ["queued", "running"])
async def test_cancelled_run_keeps_accepted_write_in_fifo(
    store, open_store, cancel_when
):
    store.append_event("alice", "user_message", {"content": "before"})
    release = threading.Event()
    started = asyncio.Event()
    loop = asyncio.get_running_loop()
    task = None

    def write():
        if cancel_when == "running":
            loop.call_soon_threadsafe(started.set)
            assert release.wait(30), "running write was not released"
        return store.append_event(
            "alice", "user_message", {"content": "accepted"}, turn_index=2, branch_id=1
        )

    try:
        if cancel_when == "queued":
            store.submit(release.wait, 5)
        task = asyncio.create_task(store.run(write))
        # ``run`` submits before its first await, so the next turn finds it accepted.
        await asyncio.sleep(0)
        if cancel_when == "running":
            await asyncio.wait_for(started.wait(), timeout=10)
        later = store.submit(
            store.append_event, "alice", "user_message", {"content": "after"}
        )
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=30)
        assert not release.is_set()
        assert not later.done(), "cancellation must return while work is still blocked"
    finally:
        release.set()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)
        await asyncio.to_thread(store.close, update_status=False)
    events = open_store().get_events("alice")
    assert [e["content"] for e in events] == ["before", "accepted", "after"]
    assert (events[1]["turn_index"], events[1]["branch_id"]) == (2, 1)


def test_cancelled_run_survives_waiter_event_loop_shutdown(store, open_store):
    release = threading.Event()
    store.submit(release.wait, 5)

    async def queue_and_cancel():
        task = asyncio.create_task(
            store.run(store.append_event, "alice", "user_message", {"content": "saved"})
        )
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    try:
        asyncio.run(queue_and_cancel())
    finally:
        # The caller's loop is gone; closing still writes what was accepted.
        release.set()
        store.close(update_status=False)
    assert [e["content"] for e in open_store().get_events("alice")] == ["saved"]


def _emit_live_event(store, producer):
    if producer == "schedule_drift":
        manager = TriggerManager(lambda event: None)
        manager._session_store = store
        manager._agent_name = "root"
        manager._maybe_emit_schedule_drift(
            "timer-1",
            TimerTrigger(interval=60),
            TriggerEvent(type="timer", context={"scheduled_at": time.time() - 5}),
        )
    else:
        _emit_lineage(
            store,
            "root",
            event_type=producer,
            agent_name="helper",
            role="reviewer",
            attach_seq=0,
            attached_by="root",
            session_id="s",
        )


_PRODUCERS = pytest.mark.parametrize(
    "producer", ["schedule_drift", "agent_attached", "agent_detached"]
)


@_PRODUCERS
def test_what_happens_beside_a_turn_is_written_after_its_queued_output(store, producer):
    release = threading.Event()
    store.submit(release.wait, 5)
    store.submit(store.append_event, "root", "text_chunk", {"content": "queued"})
    _emit_live_event(store, producer)
    release.set()
    store.submit(store.flush).result(30)
    output, event = store.get_events("root")
    assert (output["type"], output["event_id"]) == ("text_chunk", 1)
    assert (event["type"], event["event_id"]) == (producer, 2)
    if producer == "schedule_drift":
        assert event["trigger_id"] == "timer-1"
    else:
        assert event["agent_name"] == "helper"


@_PRODUCERS
def test_what_happens_after_the_store_closed_harms_nobody(store, caplog, producer):
    store.close()
    _emit_live_event(store, producer)
    assert "SessionStore is closed" in caplog.text
