"""Unit tests for :mod:`kohakuterrarium.terrarium.session.observers`."""

from kohakuterrarium.terrarium.session.observers import (
    ObservingSessionStores,
)


def test_listeners_hear_new_and_replaced_stores_but_not_reassignments():
    seen = []
    stores = ObservingSessionStores({"g0": "old"})
    stores._listeners.append(lambda gid, store: seen.append((gid, store)))
    first, second = object(), object()
    stores["g1"] = first
    stores["g1"] = first
    stores["g1"] = second
    stores["g0"] = "old"
    assert seen == [("g1", first), ("g1", second)]
    assert stores == {"g0": "old", "g1": second}


def test_a_failing_listener_does_not_stop_the_others_or_the_write():
    seen = []
    stores = ObservingSessionStores()

    def boom(gid, store):
        raise RuntimeError("listener broke")

    stores._listeners.extend([boom, lambda gid, store: seen.append(gid)])
    stores["g"] = object()
    assert seen == ["g"] and "g" in stores
