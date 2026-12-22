"""An opened file shows a history recorded under several names as one."""

import json

from kohakuterrarium.session.memory.index import SessionMemory
from kohakuterrarium.session.memory.rebuild import _source_agents
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import JOINED_KEY, JoinedNames
from tests.unit.session.store.joined.conftest import add_turn, said

_PLUGIN = 'plugin-state:["{}","todo","items"]'
_TURNS = [("alpha", 1, "one"), ("gamma", 2, "two"), ("gamma", 3, "three")]
_RENAMED = ("alpha_0011aabb", "gamma", "alpha")


def _state(store):
    store.state.put_many(
        [
            ("alpha:scratchpad", {"k": "old"}),
            ("gamma:scratchpad", {"k": "new"}),
            ("alpha:branch_view", {"1": 1}),
            ("gamma:branch_view", {"2": 1, "3": 1}),
            ("gamma:snapshot_event_id", 99),
            ("alpha:snapshot_event_id", 4),
            ("run:gamma", {"state": "idle"}),
            (_PLUGIN.format("gamma"), ["milk"]),
            (
                "gamma:triggers",
                [
                    {
                        "trigger_id": "channel_gamma_news",
                        "data": {"subscriber_id": "gamma_news"},
                    },
                    {"trigger_id": "timer_1", "data": {}},
                ],
            ),
        ]
    )
    for run in range(2):
        store.save_subagent("gamma", "explore", run, {"task": f"g{run}"})
    store.save_subagent("alpha", "explore", 0, {"task": "a0"})


def test_a_split_history_opens_whole_and_goes_on_under_its_first_name(saved):
    path = saved(_TURNS, _RENAMED, extra=_state)
    raw_keys = None
    for reopened in range(2):
        store = SessionStore(path)
        try:
            meta = store.load_meta()
            assert meta["agents"] == ["alpha"]
            (creature,) = meta["live_graph_manifest"]["creatures"]
            assert (creature["name"], creature["display_name"]) == ("alpha", "gamma")
            expected = ["one", "two", "three", *(["four"] if reopened else [])]
            assert said(store, "alpha") == expected
            assert store.get_events("gamma") == []
            ids = [e["event_id"] for e in store.get_events("alpha")]
            assert ids == sorted(set(ids))
            assert store.state["alpha:scratchpad"] == {"k": "new"}
            assert store.state["alpha:branch_view"] == {"1": 1, "2": 1, "3": 1}
            assert store.state["alpha:snapshot_event_id"] == 4
            assert store.state["run:alpha"] == {"state": "idle"}
            assert store.state[_PLUGIN.format("alpha")] == ["milk"]
            channel, timer = store.state["alpha:triggers"]
            assert channel["trigger_id"] == "channel_alpha_news"
            assert channel["data"]["subscriber_id"] == "alpha_news"
            assert timer["trigger_id"] == "timer_1"
            tasks = [
                store.load_subagent_meta("alpha", "explore", run)["task"]
                for run in range(3)
            ]
            assert tasks == ["a0", "g0", "g1"]
            # Nothing written under the later name was moved or removed.
            stored = {k.decode() for k in store.events.raw.keys() if b"gamma:e" in k}
            assert raw_keys in (None, stored) and len(stored) == 10
            raw_keys = stored
            assert json.loads(json.dumps(store.meta[JOINED_KEY]))["alpha"]["names"] == [
                "gamma"
            ]
            if not reopened:
                add_turn(store, "alpha", 4, "four")
        finally:
            store.close(update_status=False)


def test_later_state_is_not_overwritten_again_on_the_next_open(saved):
    path = saved(_TURNS, _RENAMED, extra=_state)
    for value in ("first", "second"):
        store = SessionStore(path)
        try:
            if value == "second":
                assert store.state["alpha:scratchpad"] == {"k": "first"}
            store.state["alpha:scratchpad"] = {"k": value}
        finally:
            store.close(update_status=False)


def test_reading_joins_without_writing(saved):
    path = saved(_TURNS, _RENAMED, extra=_state)
    for _ in range(2):
        store = SessionStore.open_readonly(path)
        try:
            assert said(store, "alpha") == ["one", "two", "three"]
            assert store.meta.get(JOINED_KEY) is None
        finally:
            store.close(update_status=False)
        view = SessionReadView(path)
        try:
            assert view.load_meta()["agents"] == ["alpha"]
        finally:
            view.close()


def test_a_name_reused_after_a_rename_back_drops_the_stale_checkpoint(saved):
    def extra(store):
        store.save_conversation("alpha", [{"role": "user", "content": "one"}])
        store.state["alpha:snapshot_event_id"] = 4

    turns = [("alpha", 1, "one"), ("beta", 2, "two"), ("alpha", 3, "three")]
    path = saved(turns, ("alpha_0011aabb", "alpha", "alpha"), extra=extra)
    store = SessionStore(path)
    try:
        assert said(store, "alpha") == ["one", "two", "three"]
        assert store.load_conversation("alpha") is None
        assert store.state.get("alpha:snapshot_event_id") is None
    finally:
        store.close(update_status=False)


def test_a_fork_of_a_joined_history_opens_whole(saved, tmp_path):
    for name, opened in (
        ("w", SessionStore),
        ("r", SessionStore.open_readonly),
    ):
        source = opened(saved(_TURNS, _RENAMED, extra=_state))
        target = tmp_path / f"child-{name}.kohakutr"
        try:
            last = source.get_events("alpha")[9]["event_id"]
            source.fork(str(target), at_event_id=last).close(update_status=False)
        finally:
            source.close(update_status=False)
        child = SessionStore(target)
        try:
            assert said(child, "alpha") == ["one", "two"]
            assert child.load_meta()["agents"] == ["alpha"]
            assert child.state["alpha:scratchpad"] == {"k": "new"}
        finally:
            child.close(update_status=False)


def test_search_finds_each_message_of_a_joined_history_once(saved):
    def indexed(store):
        memory = SessionMemory(store.path, store=store)
        try:
            for name in ("alpha", "gamma"):
                memory.index_events(name, store.get_events(name))
        finally:
            memory.close()

    store = SessionStore(saved(_TURNS, _RENAMED, extra=indexed))
    memory = SessionMemory(store.path, store=store)
    try:
        assert _source_agents(store, memory, ()) == ("alpha",)
        memory.index_events("alpha", store.get_events("alpha"))
        hits = memory.search("two", mode="fts", k=20)
        assert hits and {hit.agent for hit in hits} == {"alpha"}
    finally:
        memory.close()
        store.close(update_status=False)


def test_an_unsplit_file_is_left_as_it_is(saved):
    path = saved([("alpha", 1, "one")], ("alpha_0011aabb", "alpha", "alpha"))
    store = SessionStore(path)
    try:
        assert not store.joined
        assert store.meta.get(JOINED_KEY) is None
        assert store.joined.head("alpha") == "alpha"
        assert JoinedNames({}).manifest("not a manifest") == "not a manifest"
    finally:
        store.close(update_status=False)
