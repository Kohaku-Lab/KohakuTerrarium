"""Events found by their id, through an index of keys that is built when needed."""

import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from kohakuterrarium.session.store import SessionStore


def _failing(times, calls):
    def fail(keys):
        calls.append(keys)
        if len(calls) <= times:
            raise OSError("transient read failure")

    return fail


def test_batch_failure_is_recovered_by_per_key_reads(store, watch):
    _, event_id = store.append_event("a", "text", {"content": "original"})
    reads = []
    watch(store).before_read = _failing(1, reads)
    assert store.get_event_by_id("a", event_id)["content"] == "original"
    assert len(reads) == 2
    # The recovered scan was complete, so the index is published.
    assert store.get_event_by_id("a", event_id)["content"] == "original"
    assert len(reads) == 3


def test_failed_scan_is_retried_and_the_event_is_the_present_one(store, watch):
    key, event_id = store.append_event("a", "text", {"content": "original"})
    watch(store).before_read = _failing(2, [])
    assert store.get_event_by_id("a", event_id) is None
    assert store.get_event_by_id("a", event_id)["content"] == "original"
    event = {**store.events[key], "content": "updated"}
    store.events[key] = event
    assert store.get_event_by_id("a", event_id)["content"] == "updated"
    store.events[key] = {**event, "event_id": 777}
    assert store.get_event_by_id("a", event_id) is None
    assert store.get_event_by_id("a", 777)["content"] == "updated"


def test_append_during_cold_scan_does_not_publish_stale_index(store, watch):
    _, event_id = store.append_event("a", "text", {"content": "first"})
    entered, release = threading.Event(), threading.Event()

    def pause(keys):
        entered.set()
        assert release.wait(30)

    watch(store).after_read = pause
    with ThreadPoolExecutor(max_workers=1) as executor:
        reading = executor.submit(store.get_event_by_id, "a", event_id)
        try:
            assert entered.wait(30)
            _, appended = store.append_event("a", "text", {"content": "next"})
        finally:
            release.set()
        assert reading.result(timeout=30)["content"] == "first"
    assert store.get_event_by_id("a", appended)["content"] == "next"


def test_reopen_and_counter_restore_rebuild_index(store):
    store.append_event("a", "text", {"event_id": 500, "content": "first"})
    store.append_event("a", "text", {"event_id": 10, "content": "second"})
    assert store.get_event_by_id("a", 500)["content"] == "first"
    # Bulk-copy paths restore counters after writing directly to tables.
    store.events["a:e000002"] = {"event_id": 42, "content": "copied"}
    store._restore_counters()
    assert store.get_event_by_id("a", 42)["content"] == "copied"
    store.close()
    with closing(SessionStore.open_readonly(store.path)) as reopened:
        assert reopened.get_event_by_id("a", 10)["content"] == "second"
        assert reopened.get_event_by_id("a", 42)["content"] == "copied"
        assert reopened.get_event_by_id("missing", 42) is None


def test_the_first_event_of_an_id_is_found_across_sequence_width(store, open_store):
    store.events["a:e999998"] = {"event_id": 1, "content": "before"}
    store.close()
    store = open_store()
    key, _ = store.append_event("a", "text", {"event_id": 42, "content": "first"})
    assert key == "a:e999999"
    assert store.get_event_by_id("a", 42)["content"] == "first"
    store.append_event("a", "text", {"event_id": 42, "content": "second"})
    expected = next(e for e in store.get_events("a") if e["event_id"] == 42)
    assert store.get_event_by_id("a", 42) == expected
    store.close()
    assert open_store().get_event_by_id("a", 42) == expected
