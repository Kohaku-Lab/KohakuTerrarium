"""Unit tests for :mod:`kohakuterrarium.terrarium.session.coord`."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig


from kohakuterrarium.session.history.replay import (
    normalize_resumable_events,
    replay_conversation,
)
from kohakuterrarium.session.resume.resume import prepare_saved_snapshot
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session import coord as sc
from kohakuterrarium.terrarium.session.autosession import close_attached_stores
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.terrarium.graph.topology import TopologyDelta
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.session.precopy import PreparedCopies
from kohakuterrarium.terrarium.session.session_copy import SessionCopy
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.event_copy import copy_events_into

# ── copy_events_into ──────────────────────────────────────────


class TestCopyEventsInto:
    def test_basic_copy(self, tmp_path):
        src = SessionStore(str(tmp_path / "src.kohakutr"))
        dst = SessionStore(str(tmp_path / "dst.kohakutr"))
        try:
            src.init_meta("s1", "agent", "/p", "/w", ["alice"])
            src.append_event("alice", "user_input", {"content": "hi", "ts": 10})
            src.append_event("alice", "user_input", {"content": "bye", "ts": 20})
            dst.append_event("other", "text_chunk", {"content": "unrelated"})
            src.flush()

            n = copy_events_into(src, dst)
            assert n == 2
            events = dst.get_events("alice")
            assert len(events) == 2
            assert events[0]["event_id"] != src.get_events("alice")[0]["event_id"]
            dst.append_event("alice", "user_input", {"content": "new", "ts": 30})
            retained = dst.get_events("alice")
            assert copy_events_into(src, dst) == 0
            assert dst.get_events("alice") == retained
            src.append_event("alice", "user_input", {"content": "new", "ts": 30})
            src.append_event("alice", "user_input", {"content": "bye", "ts": 40})
            assert copy_events_into(src, dst) == 1
            combined = dst.get_events("alice")
            assert combined[:3] == retained
            assert [event["content"] for event in combined] == [
                "hi",
                "bye",
                "new",
                "bye",
            ]
            assert copy_events_into(src, dst) == 0
        finally:
            src.close()
            dst.close()

    @pytest.mark.parametrize("shared", [0, 2, 4])
    def test_copy_remaps_canonical_anchors_including_shared_prefix(
        self, tmp_path, shared
    ):
        src = SessionStore(tmp_path / "canonical.kohakutr")
        dst = SessionStore(tmp_path / "destination.kohakutr")
        try:
            stamp = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
            src.append_event("alice", "user_message", {"content": "question"}, **stamp)
            _, anchor = src.append_event("alice", "assistant_round_start", {}, **stamp)
            src.append_event(
                "alice", "text_chunk", {"content": "stale display"}, **stamp
            )
            message = {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "post-hook"},
                    {
                        "type": "file",
                        "file": {"name": "report.txt", "content": "canonical-only"},
                        "extension": {"nested": ["keep"]},
                    },
                ],
                "provider_state": {"signature": "keep"},
            }
            src.append_event(
                "alice",
                "assistant_message",
                {"round_start_event_id": anchor, "message": message},
                **stamp,
            )
            dst.append_event("other", "text_chunk", {"content": "offset"})
            originals = src.get_events("alice")
            for raw in originals[:shared]:
                data = {
                    key: value
                    for key, value in raw.items()
                    if key not in {"event_id", "type"}
                }
                if raw["type"] == "assistant_message":
                    data["round_start_event_id"] = dst.get_events("alice")[1][
                        "event_id"
                    ]
                dst.append_event("alice", raw["type"], data)
            assert copy_events_into(src, dst) == len(originals) - shared
            copied = dst.get_events("alice")
            assert copied[3]["round_start_event_id"] == copied[1]["event_id"]
            assert copied[1]["event_id"] != anchor
            assert replay_conversation(copied, branch_view={1: 1}) == [
                {"role": "user", "content": "question"},
                message,
            ]
            assert copy_events_into(src, dst) == 0
            assert dst.get_events("alice") == copied
            assert src.get_events("alice") == originals
        finally:
            src.close()
            dst.close()

    def test_unresolved_round_anchor_cannot_bind_a_destination_id_collision(
        self, tmp_path
    ):
        src = SessionStore(tmp_path / "malformed.kohakutr")
        dst = SessionStore(tmp_path / "destination.kohakutr")
        try:
            src.append_event("alice", "user_message", {"content": "question"})
            src.append_event("alice", "assistant_round_start", {})
            src.append_event("alice", "text_chunk", {"content": "legacy fallback"})
            src.append_event(
                "alice",
                "assistant_message",
                {
                    "round_start_event_id": 4,
                    "message": {
                        "role": "assistant",
                        "content": "must not replace fallback",
                    },
                },
            )
            for _ in range(2):
                dst.append_event("other", "activity:thinking", {})
            assert copy_events_into(src, dst) == 4
            copied = dst.get_events("alice")
            assert copied[1]["event_id"] == 4
            assert copied[-1]["round_start_event_id"] is None
            assert replay_conversation(copied) == [
                {"role": "user", "content": "question"},
                {"role": "assistant", "content": "legacy fallback"},
            ]
            assert copy_events_into(src, dst) == 0
            assert dst.get_events("alice") == copied
            assert src.get_events("alice")[-1]["round_start_event_id"] == 4
        finally:
            src.close()
            dst.close()

    def test_copy_preserves_branch_fields(self, tmp_path):
        src = SessionStore(str(tmp_path / "src.kohakutr"))
        dst = SessionStore(str(tmp_path / "dst.kohakutr"))
        try:
            src.init_meta("s1", "agent", "/p", "/w", ["alice"])
            dst.append_event(
                "alice",
                "user_input",
                {"content": "hi", "ts": 10},
                turn_index=2,
                branch_id=1,
            )
            src.append_event(
                "alice",
                "user_input",
                {"content": "hi", "ts": 10},
                turn_index=2,
                branch_id=2,
            )
            src.flush()
            n = copy_events_into(src, dst)
            assert n == 1
            assert [event["branch_id"] for event in dst.get_events("alice")] == [1, 2]
        finally:
            src.close()
            dst.close()

    def test_merge_back_of_split_copy_does_not_reappend_legacy_events(self, tmp_path):
        original = SessionStore(str(tmp_path / "original.kohakutr"))
        split = SessionStore(str(tmp_path / "split.kohakutr"))
        try:
            original.init_meta("s1", "agent", "/p", "/w", ["alice"])
            original.append_event("alice", "user_input", {"content": "a", "ts": 1})
            key, _ = original.append_event(
                "alice", "tool_call", {"content": "b", "ts": 2}, turn_index=1
            )
            legacy = dict(original.events[key])
            del legacy["spawned_in_turn"]
            original.events[key] = legacy
            original.append_event("alice", "tool_result", {"content": "c", "ts": 3})
            original.flush()

            assert copy_events_into(original, split) == 3
            assert split.get_events("alice")[1]["spawned_in_turn"] == 1
            original.append_event("alice", "user_input", {"content": "d", "ts": 4})
            split.flush()

            assert copy_events_into(split, original) == 0
            assert [e["content"] for e in original.get_events("alice")] == [
                "a",
                "b",
                "c",
                "d",
            ]
        finally:
            original.close()
            split.close()


# ── merge_session_stores ──────────────────────────────────────


class TestMergeSessionStores:
    def test_merge_two(self, tmp_path):
        s1 = SessionStore(str(tmp_path / "a.kohakutr"))
        s2 = SessionStore(str(tmp_path / "b.kohakutr"))
        try:
            s1.init_meta("sid-a", "agent", "/p", "/w", ["alice"])
            s2.init_meta("sid-b", "agent", "/p", "/w", ["bob"])
            s1.append_event("alice", "x", {"v": 1})
            s2.append_event("bob", "y", {"v": 2})
            s1.flush()
            s2.flush()

            merged = sc.merge_session_stores(
                [s1, s2], str(tmp_path / "merged.kohakutr")
            )
            try:
                parents = merged.meta["parent_session_ids"]
                assert "sid-a" in parents
                assert "sid-b" in parents
                assert merged.get_events("alice")
                assert merged.get_events("bob")
                assert bool(merged.meta["conversation_open"]) is True
                assert merged.meta["conversation_id"] == s1.meta["conversation_id"]
            finally:
                merged.close()
        finally:
            s1.close()
            s2.close()


# ── split_session_store ───────────────────────────────────────


class TestSplitSessionStore:
    def test_split_two(self, tmp_path):
        src = SessionStore(str(tmp_path / "parent.kohakutr"))
        try:
            src.init_meta("parent-sid", "agent", "/p", "/w", ["alice"])
            src.append_event("alice", "x", {"v": 1})
            src.flush()
            new_paths = [
                str(tmp_path / "c1.kohakutr"),
                str(tmp_path / "c2.kohakutr"),
            ]
            new_stores = sc.split_session_store(src, new_paths)
            try:
                assert len(new_stores) == 2
                child_conversation_ids = set()
                for s in new_stores:
                    assert "parent-sid" in s.meta["parent_session_ids"]
                    assert s.get_events("alice")
                    assert bool(s.meta["conversation_open"]) is True
                    child_conversation_ids.add(s.meta["conversation_id"])
                assert len(child_conversation_ids) == 2
                assert src.meta["conversation_id"] not in child_conversation_ids
            finally:
                for s in new_stores:
                    s.close()
        finally:
            src.close()


# ── what a copy has to keep ───────────────────────────────────


def _record_session(path, name, *, turns=3):
    """A session whose first two turns were compacted and then checkpointed."""
    store = SessionStore(str(path))
    store.init_meta(name, "agent", "/p", "/w", [name])
    # Events of another namespace leave gaps in this agent's ids.
    store.append_event("terrarium", "graph_note", {"content": "opened"})
    for turn in range(1, turns + 1):
        stamp = {"turn_index": turn, "branch_id": 1}
        stamp["parent_branch_path"] = [(t, 1) for t in range(1, turn)]
        store.append_event(name, "user_message", {"content": f"q{turn}"}, **stamp)
        store.append_event(name, "text_chunk", {"content": f"a{turn}"}, **stamp)
        store.append_event(name, "processing_end", {}, **stamp)
    ids = [e["event_id"] for e in store.get_events(name)]
    store.append_event(
        name,
        "compact_complete",
        {
            "round": 1,
            "summary": "past",
            # The upper bound is the event before turn three, whoever owns it.
            "replaced_from_event_id": ids[0],
            "replaced_to_event_id": ids[6] - 1,
            "compact_path": [[t, 1] for t in range(1, turns + 1)],
        },
        turn_index=turns,
        branch_id=1,
        parent_branch_path=[(t, 1) for t in range(1, turns)],
    )
    store.save_branch_snapshot(
        name,
        [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "past", "metadata": {"compacted": True}},
            {"role": "user", "content": f"q{turns}"},
            {"role": "assistant", "content": f"a{turns}"},
        ],
        branch={
            "turn_index": turns,
            "branch_id": 1,
            "parent_branch_path": [(t, 1) for t in range(1, turns)],
        },
        watermark=store.max_event_id(name),
        compact_state={"compact_count": 1, "last_compact_time": 5.0},
    )
    store.state[f"{name}:snapshot_event_id"] = store.max_event_id(name)
    return store


def _raw_contents(store, name):
    events = normalize_resumable_events(store.get_events(name))
    return [m["content"] for m in replay_conversation(events)]


@pytest.mark.parametrize("shape", ["merge", "merge in place", "split"])
def test_copied_history_stays_compacted_and_checkpointed(tmp_path, shape):
    alice = _record_session(tmp_path / "alice.kohakutr", "alice", turns=5)
    bob = _record_session(tmp_path / "bob.kohakutr", "bob")
    opened = [alice, bob]
    live = {alice: ["alice"], bob: ["bob"]}
    try:
        expected = {n: _raw_contents(s, n) for n, s in (("alice", alice), ("bob", bob))}
        assert not any("q1" in str(text) for text in expected["bob"])
        checkpoints = {
            "alice": prepare_saved_snapshot(alice, "alice", alice.get_events("alice")),
            "bob": prepare_saved_snapshot(bob, "bob", bob.get_events("bob")),
        }
        assert None not in checkpoints.values()
        if shape == "merge in place":
            sc._merge_into_existing_store(alice, [bob], live, {}, PreparedCopies(), {})
            copies = [alice]
        else:
            merged = sc.merge_session_stores(
                [alice, bob], tmp_path / "merged.kohakutr", live
            )
            opened.append(merged)
            copies = [merged]
        if shape == "split":
            # Splitting keeps every event but renumbers those of each agent.
            copies = sc.split_session_store(
                merged,
                [tmp_path / "left.kohakutr", tmp_path / "right.kohakutr"],
                [["alice"], ["bob"]],
            )
            opened.extend(copies)
        for store in copies:
            for name in ("alice", "bob"):
                events = store.get_events(name)
                assert _raw_contents(store, name) == expected[name]
                assert store.state[
                    f"{name}:snapshot_event_id"
                ] == store.agent_max_event_id(name)
                # The checkpoint still ends at the log's end, so nothing replays.
                assert prepare_saved_snapshot(store, name, events) == checkpoints[name]
            assert [e["content"] for e in store.get_events("terrarium")]
    finally:
        for store in opened:
            store.close(update_status=False)


def test_ranges_damaged_by_an_earlier_copy_do_not_fork_the_history(tmp_path):
    source = _record_session(tmp_path / "source.kohakutr", "alice")
    [copy] = sc.split_session_store(source, [tmp_path / "copy.kohakutr"])
    try:
        for key in copy.events.keys(prefix="alice:e"):
            event = copy.events[key]
            if event["type"] == "compact_complete":
                copy.events[key] = {**event, "replaced_to_event_id": 999}
        copy.append_event("alice", "user_message", {"content": "later"})
        assert copy_events_into(copy, source) == 1
    finally:
        source.close(update_status=False)
        copy.close(update_status=False)


# ── store_path_for ───────────────────────────────────────────


class TestStorePathFor:
    def test_no_session_dir(self):
        engine = SimpleNamespace()
        assert sc.store_path_for(engine, "g1") is None

    def test_with_session_dir(self, tmp_path):
        engine = SimpleNamespace(_session_dir=str(tmp_path))
        out = sc.store_path_for(engine, "g1")
        assert out == tmp_path / "g1.kohakutr"


# ── apply_merge ───────────────────────────────────────────────


class _FakeAgent:
    def __init__(self):
        self.session_store = None
        self.config = SimpleNamespace(name="alice")
        self.attached = []

    def attach_session_store(self, store):
        self.attached.append(store)
        self.session_store = store


class _FakeCreature:
    def __init__(self, name="alice"):
        self.name = name
        self.agent = _FakeAgent()
        self.agent.config.name = name


def _make_engine(tmp_path, *, session_dir=True):
    creatures = {"c1": _FakeCreature()}
    graphs = {"g1": SimpleNamespace(graph_id="g1", creature_ids={"c1"})}
    eng = SimpleNamespace(
        _session_stores={},
        _topology=SimpleNamespace(graphs=graphs),
        _creatures=creatures,
        _owned_sessions=set(),
        _topology_lock=asyncio.Lock(),
        _retired_stores=[],
    )
    if session_dir:
        eng._session_dir = str(tmp_path)
    return eng


class TestApplyMerge:
    def test_wrong_kind_noop(self):
        eng = SimpleNamespace()
        # Should not raise.
        sc.apply_merge(eng, TopologyDelta(kind="nothing"))

    def test_no_stores_noop(self, tmp_path):
        eng = _make_engine(tmp_path)
        sc.apply_merge(
            eng,
            TopologyDelta(
                kind="merge", old_graph_ids=["g1", "g2"], new_graph_ids=["g1"]
            ),
        )
        # _session_stores remains empty.
        assert eng._session_stores == {}

    def test_merge_with_persistence(self, tmp_path):
        eng = _make_engine(tmp_path)
        s1 = SessionStore(str(tmp_path / "s1.kohakutr"))
        s1.init_meta("s1", "agent", "/p", "/w", ["alice"])
        s1.append_event("alice", "x", {"v": 1})
        s1.flush()
        eng._session_stores["g1"] = s1
        try:
            sc.apply_merge(
                eng,
                TopologyDelta(
                    kind="merge",
                    old_graph_ids=["g1"],
                    new_graph_ids=["g1"],
                ),
            )
            # New store is at the merged path.
            assert "g1" in eng._session_stores
        finally:
            for s in list(eng._session_stores.values()):
                s.close()
            s1.close()

    def test_merge_without_persistence_preserves_all_histories(self, tmp_path):
        eng = _make_engine(tmp_path, session_dir=False)
        s1 = SessionStore(str(tmp_path / "a.kohakutr"))
        s2 = SessionStore(str(tmp_path / "b.kohakutr"))
        s1.init_meta("a", "agent", "/stale/a", "/w", ["alice"])
        s2.init_meta("b", "agent", "/stale/b", "/w", ["bob"])
        s1.meta["config_snapshot"] = {"name": "stale"}
        s1.meta["owners"], s2.meta["owners"] = ["1"], ["2"]
        s1.append_event("alice", "user_message", {"content": "left"})
        s2.append_event("bob", "user_message", {"content": "right"})
        eng._session_stores.update({"g1": s1, "g2": s2})
        heard = []
        observe_session_stores(
            eng, lambda gid, store: heard.append((gid, store.load_meta()["owners"]))
        )
        try:
            sc.apply_merge(
                eng,
                TopologyDelta(
                    kind="merge",
                    old_graph_ids=["g1", "g2"],
                    new_graph_ids=["g1"],
                ),
            )
            assert eng._session_stores["g1"] is s1
            # The graph keeps its store; listeners hear of the new metadata.
            assert heard == [("g1", ["1", "2"])]
            assert "g2" not in eng._session_stores
            assert len(list(s1.events.keys())) == 2
            assert s1.get_events("alice")[0]["content"] == "left"
            assert s1.get_events("bob")[0]["content"] == "right"
            assert set(s1.meta["parent_session_ids"]) == {"a", "b"}
            assert s1.meta["config_path"] is None
            assert not s1.meta.exists("config_snapshot")
        finally:
            s1.close()
            s2.close()

    def test_merge_transfers_ownership_and_closes_dropped(self, tmp_path):
        # Two owned graphs merge. The survivor (kept graph's own file)
        # stays open; the dropped graph's owned store is CLOSED, and
        # ``_owned_sessions`` follows the merge to the surviving id so
        # shutdown can still find + close the survivor.
        eng = _make_engine(tmp_path)
        eng._topology.graphs["g2"] = SimpleNamespace(graph_id="g2", creature_ids=set())
        # ``g1`` file lives at the merge target path → the reuse branch,
        # so ``s1`` is the survivor and ``s2`` is superseded.
        s1 = SessionStore(str(tmp_path / "g1.kohakutr"))
        s1.init_meta("s1", "agent", "/p", "/w", ["alice"])
        s1.append_event("alice", "x", {"v": 1})
        s1.flush()
        s2 = SessionStore(str(tmp_path / "g2.kohakutr"))
        s2.init_meta("s2", "agent", "/p", "/w", ["bob"])
        s2.append_event("bob", "y", {"v": 2})
        s2.flush()
        eng._session_stores["g1"] = s1
        eng._session_stores["g2"] = s2
        eng._owned_sessions.update({"g1", "g2"})
        try:
            sc.apply_merge(
                eng,
                TopologyDelta(
                    kind="merge",
                    old_graph_ids=["g1", "g2"],
                    new_graph_ids=["g1"],
                ),
            )
            # Dropped store closed; survivor open + still mapped.
            assert getattr(s2, "_closed", False) is True
            assert getattr(s1, "_closed", False) is False
            reopened_s2 = SessionStore.open_readonly(tmp_path / "g2.kohakutr")
            try:
                assert bool(reopened_s2.meta["conversation_open"]) is False
                assert reopened_s2.meta["status"] == "completed"
            finally:
                reopened_s2.close(update_status=False)
            assert eng._session_stores == {"g1": s1}
            # Dropped graph's events landed on the survivor.
            assert s1.get_events("bob")
            # Ownership followed the merge to the surviving id only.
            assert eng._owned_sessions == {"g1"}
            # Shutdown-time closure can now find + close the survivor.
            asyncio.run(close_attached_stores(eng))
            assert getattr(s1, "_closed", False) is True
        finally:
            s1.close()
            s2.close()

    def test_shutdown_closes_stores_the_engine_did_not_mint(self, tmp_path):
        eng = _make_engine(tmp_path)
        minted = SessionStore(tmp_path / "minted.kohakutr")
        attached = SessionStore(tmp_path / "attached.kohakutr")
        eng._session_stores.update({"minted": minted, "attached": attached})
        eng._owned_sessions.add("minted")
        try:
            asyncio.run(close_attached_stores(eng))

            assert getattr(minted, "_closed", False) is True
            assert getattr(attached, "_closed", False) is True
            assert eng._session_stores == {}
            assert eng._owned_sessions == set()
        finally:
            minted.close()
            attached.close()

    def test_merge_carries_replay_leftovers_to_survivor(self, tmp_path):
        # An unresolved replay remnant keyed under the dropped graph
        # must follow the merge — the post-merge snapshot for the
        # survivor otherwise erases the unresolved edge permanently.
        import kohakuterrarium.terrarium.graph.snapshot as topo_snap

        eng = _make_engine(tmp_path)
        eng._topology.graphs["g2"] = SimpleNamespace(graph_id="g2", creature_ids=set())
        s1 = SessionStore(str(tmp_path / "g1.kohakutr"))
        s1.init_meta("s1", "agent", "/p", "/w", ["alice"])
        s2 = SessionStore(str(tmp_path / "g2.kohakutr"))
        s2.init_meta("s2", "agent", "/p", "/w", ["bob"])
        eng._session_stores["g1"] = s1
        eng._session_stores["g2"] = s2
        eng._owned_sessions.update({"g1", "g2"})
        eng._topology_replay_leftovers = {
            "g2": {
                "channels": [],
                "listen_edges": {"missing": ["runtime_b"]},
                "send_edges": {},
            }
        }
        # Live graph g1 with empty topology (the merged graph).
        eng._topology.graphs["g1"] = SimpleNamespace(
            graph_id="g1",
            creature_ids=set(),
            channels={},
            listen_edges={},
            send_edges={},
        )
        try:
            sc.apply_merge(
                eng,
                TopologyDelta(
                    kind="merge",
                    old_graph_ids=["g1", "g2"],
                    new_graph_ids=["g1"],
                ),
            )
            assert "g2" not in eng._topology_replay_leftovers
            assert eng._topology_replay_leftovers["g1"]["listen_edges"] == {
                "missing": ["runtime_b"]
            }
            # The post-merge snapshot for the survivor keeps the edge.
            topo_snap.snapshot(eng, "g1")
            saved = s1.meta[topo_snap.META_KEY]
            assert saved["listen_edges"].get("missing") == ["runtime_b"]
        finally:
            s1.close()
            s2.close()


# ── apply_split ───────────────────────────────────────────────


class TestApplySplit:
    def test_wrong_kind_noop(self):
        sc.apply_split(SimpleNamespace(), TopologyDelta(kind="nothing"))

    def test_no_parent_store_noop(self, tmp_path):
        eng = _make_engine(tmp_path)
        sc.apply_split(
            eng,
            TopologyDelta(
                kind="split",
                old_graph_ids=["g1"],
                new_graph_ids=["a", "b"],
            ),
        )
        assert "a" not in eng._session_stores

    def test_split_with_persistence(self, tmp_path):
        eng = _make_engine(tmp_path)
        # Add additional graphs in topology for new ids.
        eng._topology.graphs["a"] = SimpleNamespace(graph_id="a", creature_ids={"c1"})
        eng._topology.graphs["b"] = SimpleNamespace(graph_id="b", creature_ids=set())
        parent = SessionStore(str(tmp_path / "p.kohakutr"))
        parent.init_meta("p", "agent", "/p", "/w", ["alice"])
        parent.append_event("alice", "x", {"v": 1})
        parent.flush()
        eng._session_stores["g1"] = parent
        try:
            sc.apply_split(
                eng,
                TopologyDelta(
                    kind="split",
                    old_graph_ids=["g1"],
                    new_graph_ids=["a", "b"],
                ),
            )
            assert "a" in eng._session_stores
            assert "b" in eng._session_stores
        finally:
            for s in list(eng._session_stores.values()):
                s.close()
            parent.close()

    def test_split_without_persistence_keeps_parent_on_first(self, tmp_path):
        eng = _make_engine(tmp_path, session_dir=False)
        eng._topology.graphs["a"] = SimpleNamespace(graph_id="a", creature_ids={"c1"})
        parent = SessionStore(str(tmp_path / "p.kohakutr"))
        parent.init_meta("p", "agent", "/p", "/w", ["alice"])
        eng._session_stores["g1"] = parent
        try:
            sc.apply_split(
                eng,
                TopologyDelta(
                    kind="split",
                    old_graph_ids=["g1"],
                    new_graph_ids=["a", "b"],
                ),
            )
            assert eng._session_stores["a"] is parent
            assert "g1" not in eng._session_stores
        finally:
            parent.close()

    def test_split_closes_owned_parent_and_owns_children(self, tmp_path):
        # An owned parent splits into two children with fresh duplicated
        # stores. The parent store is superseded → CLOSED; both children
        # become owned so shutdown closes the stores that now hold the
        # history (else they leak with the parent id stuck in the set).
        eng = _make_engine(tmp_path)
        eng._topology.graphs["a"] = SimpleNamespace(graph_id="a", creature_ids={"c1"})
        eng._topology.graphs["b"] = SimpleNamespace(graph_id="b", creature_ids=set())
        parent = SessionStore(str(tmp_path / "g1.kohakutr"))
        parent.init_meta("p", "agent", "/p", "/w", ["alice"])
        parent.append_event("alice", "x", {"v": 1})
        parent.flush()
        eng._session_stores["g1"] = parent
        eng._owned_sessions.add("g1")
        try:
            sc.apply_split(
                eng,
                TopologyDelta(
                    kind="split",
                    old_graph_ids=["g1"],
                    new_graph_ids=["a", "b"],
                ),
            )
            # Parent superseded + closed + unmapped.
            assert getattr(parent, "_closed", False) is True
            assert "g1" not in eng._session_stores
            # Children own fresh, still-open stores.
            assert eng._owned_sessions == {"a", "b"}
            sa = eng._session_stores["a"]
            sb = eng._session_stores["b"]
            assert getattr(sa, "_closed", False) is False
            assert getattr(sb, "_closed", False) is False
            # Shutdown-time closure reaches the children (not the parent).
            asyncio.run(close_attached_stores(eng))
            assert getattr(sa, "_closed", False) is True
            assert getattr(sb, "_closed", False) is True
        finally:
            parent.close()
            for s in list(eng._session_stores.values()):
                s.close()


# ── _refresh_meta_for_split_graph + _attach_store_to_graph ───


class TestRefreshAndAttach:
    def test_refresh_unknown_graph_noop(self, tmp_path):
        eng = _make_engine(tmp_path)
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            sc._refresh_meta_for_split_graph(eng, "ghost", store)
        finally:
            store.close()

    def test_refresh_writes_meta_and_clears_stale_reconstruction(self, tmp_path):
        eng = _make_engine(tmp_path)
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            store.meta["config_path"] = "/stale/recipe.yaml"
            store.meta["config_snapshot"] = {"name": "wrong-agent"}
            sc._refresh_meta_for_split_graph(eng, "g1", store)
            assert store.meta["agents"] == ["alice"]
            assert store.meta["config_type"] == "agent"
            assert store.meta["config_path"] is None
            assert not store.meta.exists("config_snapshot")
        finally:
            store.close()

    def test_attach_unknown_graph_noop(self, tmp_path):
        eng = _make_engine(tmp_path)
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            sc._attach_store_to_graph(eng, "ghost", store)
        finally:
            store.close()

    def test_attach_uses_agent_helper(self, tmp_path):
        eng = _make_engine(tmp_path)
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            sc._attach_store_to_graph(eng, "g1", store)
            agent = eng._creatures["c1"].agent
            assert agent.attached == [store]
        finally:
            store.close()


@pytest.mark.parametrize("queued_on", ["source", "destination"])
async def test_copy_includes_accepted_writes_before_appending(tmp_path, queued_on):
    src = SessionStore(str(tmp_path / "source.kohakutr"))
    dst = SessionStore(str(tmp_path / "destination.kohakutr"))
    release = threading.Event()
    entered = threading.Event()
    selected = src if queued_on == "source" else dst

    def blocked():
        entered.set()
        assert release.wait(5)

    selected.submit(blocked)
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        accepted = selected.submit(
            selected.append_event, "alice", "text_chunk", {"content": "accepted"}
        )
        if queued_on == "destination":
            src.append_event("alice", "text_chunk", {"content": "copied"})
        copying = asyncio.create_task(
            asyncio.to_thread(SessionCopy(src, dst).finish, ["alice"])
        )
        try:
            await asyncio.wait_for(asyncio.shield(copying), timeout=0.2)
        except asyncio.TimeoutError:
            pass
        release.set()
        await copying
        await asyncio.wrap_future(accepted)
        expected = ["accepted"] if queued_on == "source" else ["accepted", "copied"]
        assert [e["content"] for e in dst.get_events("alice")] == expected
    finally:
        release.set()
        await asyncio.to_thread(src.close)
        await asyncio.to_thread(dst.close)


@pytest.mark.parametrize("operation", ["merge", "split"])
async def test_topology_rebinding_preserves_open_text(tmp_path, operation):
    async with Terrarium(
        pwd=str(tmp_path),
        session_dir=str(tmp_path / "sessions"),
        drive_config=DriveRuntimeConfig(enabled=False),
    ) as engine:
        alice, bob = [
            await engine.add_creature(
                AgentConfig(name=name, system_prompt="test", tools=[]),
                llm=ScriptedLLM(["unused"]),
                io="headless",
                creature_id=name,
            )
            for name in ("alice", "bob")
        ]
        if operation == "split":
            await engine.connect(alice, bob, channel="bridge")
        for creature in (alice, bob):
            await creature.agent._session_output.write_stream(f"tail-{creature.name}")
        if operation == "merge":
            await engine.connect(alice, bob, channel="bridge")
        else:
            await engine.disconnect(alice, bob, channel="bridge")
        for store in set(engine._session_stores.values()):
            for name in ("alice", "bob"):
                events = await store.run(store.get_events, name)
                assert [e["content"] for e in events if e["type"] == "text_chunk"] == [
                    f"tail-{name}"
                ]


async def test_split_without_session_dir_detaches_other_child(tmp_path):
    async with Terrarium(
        pwd=tmp_path, drive_config=DriveRuntimeConfig(enabled=False)
    ) as engine:
        members = [
            await engine.add_creature(
                AgentConfig(name=name, system_prompt="test", tools=[]),
                llm=ScriptedLLM(["reply"] * 4),
                io="headless",
                start=True,
                session=False,
            )
            for name in ("alice", "bob")
        ]
        await engine.connect(*members, channel="bridge")
        await engine.attach_session(members[0].graph_id, tmp_path / "parent.kohakutr")
        parent = members[0].agent.session_store
        for member in members:
            await member.run("before split", timeout=5)
        await engine.disconnect(*members, channel="bridge")
        kept = next(m for m in members if m.graph_id in engine._session_stores)
        detached = next(m for m in members if m is not kept)
        agent = detached.agent
        assert kept.agent.session_store is parent
        assert agent.session_store is None
        assert agent.controller.session_store is None
        assert agent._session_output is None
        assert agent.subagent_manager._session_store is None
        assert agent.trigger_manager._session_store is None
        assert agent.compact_manager._session_store is None
        before = parent.get_events(detached.name)
        assert (await detached.run("unpersisted turn", timeout=5)).ok
        assert parent.get_events(detached.name) == before
        assert (await kept.run("persisted turn", timeout=5)).ok
        assert any(
            e.get("content") == "persisted turn" for e in parent.get_events(kept.name)
        )
        await engine.attach_session(detached.graph_id, tmp_path / "child.kohakutr")
        child = detached.agent.session_store
        assert child is not parent
        assert (await detached.run("reattached turn", timeout=5)).ok
        assert any(
            e.get("content") == "reattached turn"
            for e in child.get_events(detached.name)
        )
        assert parent.get_events(detached.name) == before


async def test_observers_see_the_members_of_a_new_graph_store(tmp_path):
    """The Lab worker mirrors a store's metadata once, when a graph gets it."""
    async with Terrarium(
        pwd=str(tmp_path),
        session_dir=str(tmp_path / "sessions"),
        drive_config=DriveRuntimeConfig(enabled=False),
    ) as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(
                AgentConfig(name=name, system_prompt="test", tools=[]),
                llm=ScriptedLLM(["unused"]),
                io="headless",
                creature_id=name,
            )
        seen = []

        def observe(graph_id, store):
            members = engine.get_graph(graph_id).creature_ids
            meta = store.meta
            seen.append((sorted(members), sorted(meta["agents"]), meta["config_type"]))

        observe_session_stores(engine, observe)
        await engine.connect("alice", "bob", channel="bridge")
        assert seen == [(["alice", "bob"], ["alice", "bob"], "terrarium")]
        seen.clear()
        await engine.disconnect("alice", "bob")
        [(members, agents, kind)] = seen
        assert members == agents and len(members) == 1 and kind == "agent"
