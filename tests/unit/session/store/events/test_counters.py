"""The counters of a session file: next numbers, and which ids were given out."""

from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.store.events.counters import (
    EXACT_EVENT_ID_KEY,
    MAX_EVENT_ID_KEY,
    EventIdCounters,
    persist_event_counter,
    reserve_event_ids,
    restore_event_counters,
    restore_subagent_counters,
    restore_suffix_counters,
    scan_max_event_id,
)


@pytest.fixture
def events(tmp_path):
    with closing(KVault(str(tmp_path / "s.kohakutr"), table="events")) as table:
        table.enable_auto_pack()
        yield table


@pytest.fixture
def state(tmp_path):
    with closing(KVault(str(tmp_path / "s.kohakutr"), table="state")) as table:
        table.enable_auto_pack()
        yield table


# ── next numbers ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("restore", "keys", "numbers"),
    [
        (
            restore_event_counters,
            ["alpha:e000000", "alpha:e000001", "beta:e000003", "alpha:enotanumber"],
            {"alpha": 2, "beta": 4},
        ),
        (
            lambda table, found: restore_suffix_counters(table, ":m", found),
            ["mychan:m000000", "mychan:m000002", "other:m000000", "bad:mNOTNUM"],
            {"mychan": 3, "other": 1},
        ),
        (
            restore_subagent_counters,
            [
                "parent:critic:0:meta",
                "parent:critic:5:meta",
                "parent:critic:7:data",
                "parent:critic:not_an_int:meta",
                "other:plan:0:meta",
            ],
            {"parent:critic": 6, "other:plan": 1},
        ),
    ],
    ids=["events", "channels", "subagents"],
)
def test_the_next_number_follows_the_largest_key(events, restore, keys, numbers):
    for key in keys:
        events[key] = ["never read"]
    found = {}
    restore(events, found)
    assert found == numbers


# ── event ids ─────────────────────────────────────────────────────


def test_scan_takes_the_largest_number_that_is_an_id(events):
    assert scan_max_event_id(events) == 0
    ids = (100, 50, 200, None, "300")
    for n, event_id in enumerate(ids):
        events[f"alpha:e{n:06d}"] = {"event_id": event_id}
    events["alpha:e000009"] = ["not", "a", "dict"]
    assert scan_max_event_id(events) == 200


def test_reservation_only_raises_the_watermark(state):
    for upto, watermark in ((64, 64), (10, 64), (128, 128)):
        assert reserve_event_ids(state, upto)
        assert state[MAX_EVENT_ID_KEY] == watermark


def _reserve(upto):
    return lambda state: reserve_event_ids(state, upto)


def _close(max_event_id, reserved):
    return lambda state: persist_event_counter(state, max_event_id, reserved)


@pytest.mark.parametrize(
    ("steps", "exact", "floor"),
    [
        ([], None, 0),
        ([_reserve(264), _close(200, 264)], 200, 200),
        ([_close(5, 0), _reserve(70)], None, 70),
        ([_reserve(64), _close(3, 0)], None, 64),
        ([_reserve(42)], None, 42),
        ([_reserve(42), _close(42, 0)], 42, 42),
    ],
    ids=[
        "new-file",
        "clean-close",
        "crash-after-a-close",
        "another-writer-reserved",
        "only-a-watermark",
        "first-clean-close-of-an-old-file",
    ],
)
def test_the_exact_id_is_known_only_after_a_clean_close(
    events, state, steps, exact, floor
):
    for step in steps:
        assert step(state)
    assert restore_event_counters(events, {}, state=state) == EventIdCounters(
        exact, floor
    )


def test_events_committed_before_a_kill_keep_their_ids(store, open_store):
    """Events reach the file before the counters that cover them."""
    store.append_event("alpha", "user_message", {"content": "one"})
    store.append_event("beta", "user_message", {"content": "two"})
    store.close()
    with closing(KVault(store.path, table="events")) as events:
        events.enable_auto_pack()
        events["alpha:e000001"] = {"type": "user_message", "event_id": 3}
    store = open_store()
    store.append_event("beta", "user_message", {"content": "four"})
    ids = [event["event_id"] for _, event in store.get_all_events()]
    assert sorted(ids) == [1, 2, 3, 4]


def test_a_foreign_watermark_stays(state):
    reserve_event_ids(state, 64)
    persist_event_counter(state, 3, reserved=0)
    assert state.get_many([MAX_EVENT_ID_KEY, EXACT_EVENT_ID_KEY]) == [64, 3]


def test_counters_that_cannot_be_kept_or_read_are_not_trusted(events):
    class Broken:
        def fail(self, *args):
            raise OSError("disk gone")

        put_many = __setitem__ = get = fail

    assert persist_event_counter(Broken(), 3, reserved=0) is False
    assert reserve_event_ids(Broken(), 3) is False
    found = restore_event_counters(events, {}, state=Broken())
    assert found == EventIdCounters(None, 0)
