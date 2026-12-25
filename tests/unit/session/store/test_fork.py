"""Unit tests for :mod:`kohakuterrarium.session.store.fork`."""

import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session import run_state
from kohakuterrarium.session.errors import ForkNotStableError
from kohakuterrarium.session.history.replay import (
    replay_conversation,
    resolve_branch_view_strict,
)
from kohakuterrarium.session.output.text_buffer import cut_off_texts
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.fork import (
    _build_lineage,
    new_child_id,
    _collect_copy_range,
    _copy_table,
    _decode_key,
    _record_child_in_parent,
    check_fork_stability,
    perform_fork,
)
from kohakuterrarium.session.store.records.plugin_state import NOT_IN_FORKS
from kohakuterrarium.session.store.team.steps import BEFORE_KEY, note_step

# ── helpers ───────────────────────────────────────────────────────


def _store(tmp_path, name="src.kohakutr") -> SessionStore:
    return SessionStore(str(tmp_path / name))


# ── small helpers ─────────────────────────────────────────────────


class TestDecodeKey:
    def test_bytes(self):
        assert _decode_key(b"x") == "x"

    def test_str(self):
        assert _decode_key("x") == "x"


class TestChildSessionId:
    def test_format(self):
        cid = new_child_id("parent-1")
        assert cid.startswith("parent-1-fork-")
        assert len(cid.split("-fork-")[-1]) == 8


# ── check_fork_stability ──────────────────────────────────────────


class TestCheckForkStability:
    def test_empty_range_is_stable(self):
        check_fork_stability([], at_event_id=1)

    def test_closed_span_is_stable(self):
        events = [
            ("k1", {"type": "tool_call", "call_id": "c1"}),
            ("k2", {"type": "tool_result", "call_id": "c1"}),
        ]
        # No pending: stable.
        check_fork_stability(events, at_event_id=2)

    def test_open_span_not_in_pending_is_stable(self):
        # Tool started, no result in range — but pending set doesn't
        # contain it (so it finished after the cut).
        events = [("k1", {"type": "tool_call", "call_id": "c1"})]
        check_fork_stability(events, at_event_id=1, pending_job_ids=set())

    def test_open_span_in_pending_raises(self):
        events = [("k1", {"type": "tool_call", "call_id": "c1"})]
        with pytest.raises(ForkNotStableError, match="c1"):
            check_fork_stability(events, at_event_id=1, pending_job_ids={"c1"})

    def test_open_subagent_span_in_pending_raises(self):
        events = [("k1", {"type": "subagent_call", "job_id": "j1"})]
        with pytest.raises(ForkNotStableError, match="j1"):
            check_fork_stability(events, at_event_id=1, pending_job_ids={"j1"})

    def test_calls_without_id_skipped(self):
        events = [("k1", {"type": "tool_call"})]
        # No ID → cannot match, treated as fine.
        check_fork_stability(events, at_event_id=1, pending_job_ids={"x"})


# ── _build_lineage ───────────────────────────────────────────────


class TestBuildLineage:
    def test_basic(self):
        out = _build_lineage(
            parent_meta={"format_version": 2},
            parent_session_id="parent",
            at_event_id=5,
            mutate=None,
            created_at="2025-01-01T00:00:00",
        )
        assert "fork" in out
        assert out["fork"]["parent_session_id"] == "parent"
        assert out["fork"]["fork_point"] == 5
        assert out["fork"]["parent_format_version"] == 2
        # No mutation → label is None.
        assert out["fork"]["fork_mutation"] is None

    def test_named_mutate(self):
        def renamer(e):
            return e

        out = _build_lineage(
            parent_meta={},
            parent_session_id="p",
            at_event_id=1,
            mutate=renamer,
            created_at="now",
        )
        assert out["fork"]["fork_mutation"] == "renamer"

    def test_preserves_prior_lineage(self):
        out = _build_lineage(
            parent_meta={"lineage": {"migration": "v1_to_v2"}},
            parent_session_id="p",
            at_event_id=1,
            mutate=None,
            created_at="now",
        )
        assert out["migration"] == "v1_to_v2"
        assert "fork" in out


# ── _record_child_in_parent ──────────────────────────────────────


class TestRecordChildInParent:
    def test_appends_first_child(self, tmp_path):
        s = _store(tmp_path)
        try:
            _record_child_in_parent(
                s.meta,
                child_session_id="c1",
                child_path="/some/path",
                at_event_id=5,
                created_at="t",
            )
            children = s.meta["forked_children"]
            assert len(children) == 1
            assert children[0]["session_id"] == "c1"
        finally:
            s.close()

    def test_appends_to_existing_list(self, tmp_path):
        s = _store(tmp_path)
        try:
            _record_child_in_parent(s.meta, "c1", "/p1", 5, "t")
            _record_child_in_parent(s.meta, "c2", "/p2", 6, "t2")
            assert len(s.meta["forked_children"]) == 2
        finally:
            s.close()

    def test_corrupt_existing_value_replaced_with_fresh_list(self, tmp_path):
        # If ``forked_children`` is somehow not a list (corrupt meta),
        # the recorder discards it and starts a fresh single-item list.
        s = _store(tmp_path)
        try:
            s.meta["forked_children"] = "not-a-list"
            _record_child_in_parent(s.meta, "c1", "/p1", 5, "t")
            children = s.meta["forked_children"]
            assert isinstance(children, list)
            assert len(children) == 1
            assert children[0]["session_id"] == "c1"
        finally:
            s.close()


# ── perform_fork: bad inputs ──────────────────────────────────────


class TestPerformForkBadInputs:
    def test_invalid_event_id(self, tmp_path):
        s = _store(tmp_path)
        try:
            with pytest.raises(ValueError, match=">= 1"):
                perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=0)
        finally:
            s.close()

    def test_no_events_in_range(self, tmp_path):
        s = _store(tmp_path)
        try:
            # Empty store — no events.
            with pytest.raises(ValueError, match="No events"):
                perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=5)
        finally:
            s.close()

    def test_target_already_exists(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "user_message", {"content": "hi"})
            s.flush()
            target = tmp_path / "child.kohakutr"
            target.write_bytes(b"")
            with pytest.raises(FileExistsError):
                perform_fork(s, str(target), at_event_id=1)
        finally:
            s.close()

    def test_unstable_fork_raises(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "tool_call", {"call_id": "c1", "name": "bash"})
            s.flush()
            with pytest.raises(ForkNotStableError):
                perform_fork(
                    s,
                    str(tmp_path / "child.kohakutr"),
                    at_event_id=1,
                    pending_job_ids={"c1"},
                )
        finally:
            s.close()


# ── perform_fork: happy paths ─────────────────────────────────────


class TestPerformForkHappy:
    def test_a_fork_is_not_of_the_team_on_other_machines(self, tmp_path):
        helper = {"creature_id": "helper", "parent_elsewhere": "lead", "generation": 1}
        plan = {"name": "plan", "creator_elsewhere": "lead"}
        s = _store(tmp_path)
        try:
            s.append_event("helper", "user_message", {"content": "hi"})
            s.meta["live_graph_manifest"] = {"creatures": [helper], "channels": [plan]}
            s.flush()
            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=1)
            try:
                assert child.meta["live_graph_manifest"] == {
                    "creatures": [{"creature_id": "helper", "generation": 1}],
                    "channels": [{"name": "plan"}],
                }
            finally:
                child.close()
            assert s.meta["live_graph_manifest"]["creatures"] == [helper]
        finally:
            s.close()

    def test_basic_fork(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.init_meta("parent", "agent", "/p", "/w", ["alice"])
            s.append_event("alice", "user_message", {"content": "hi"})
            s.append_event("alice", "text_chunk", {"content": "ok"})
            s.flush()
            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=2)
            try:
                # Child has 2 events.
                evts = child.get_events("alice")
                assert len(evts) == 2
                # Lineage stamped.
                meta = child.load_meta()
                assert meta["lineage"]["fork"]["parent_session_id"] == "parent"
                assert meta["status"] == "paused"
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_child_counter_reflects_its_own_events(self, tmp_path):
        path = tmp_path / "src.kohakutr"
        s = SessionStore(str(path))
        s.init_meta("parent", "agent", "/p", "/w", ["alice"])
        for i in range(6):
            s.append_event("alice", "user_message", {"content": f"m{i}"})
        s.close()
        # A cleanly closed parent carries an exact counter for ITS log.
        s = SessionStore(str(path))
        try:
            child_path = tmp_path / "child.kohakutr"
            child = perform_fork(s, str(child_path), at_event_id=2)
            try:
                assert child.global_max_event_id == 2
                _, eid = child.append_event("alice", "user_message", {"content": "c"})
                assert eid == 3
            finally:
                child.close(update_status=False)
            reopened = SessionStore(str(child_path))
            try:
                assert reopened.global_max_event_id == 3
            finally:
                reopened.close(update_status=False)
        finally:
            s.close()

    @pytest.mark.parametrize(
        ("fork_point", "drop_last", "expected"),
        [
            ("original", False, ["original"]),
            ("sibling", False, ["original"]),
            ("continuation", False, ["original", "continuation"]),
            ("continuation", True, ["original"]),
        ],
    )
    def test_events_beyond_fork_excluded(
        self, tmp_path, fork_point, drop_last, expected
    ):
        s = _store(tmp_path)
        try:
            points = {}
            for content, turn, branch, parent in (
                ("original", 1, 1, []),
                ("sibling", 1, 2, []),
                ("continuation", 2, 1, [[1, 1]]),
            ):
                _, points[content] = s.append_event(
                    "alice",
                    "user_message",
                    {"content": content},
                    turn_index=turn,
                    branch_id=branch,
                    parent_branch_path=parent,
                )
            s.state["alice:branch_view"] = {"1": 1, "2": 1}
            s.flush()
            child = perform_fork(
                s,
                str(tmp_path / "child.kohakutr"),
                at_event_id=points[fork_point],
                mutate=(lambda event: None) if drop_last else None,
            )
            try:
                evts = child.get_events("alice")
                assert all(e["event_id"] <= points[fork_point] for e in evts)
                view = load_persisted_branch_view(child, "alice")
                resolve_branch_view_strict(evts, view)
                assert [
                    message["content"]
                    for message in replay_conversation(evts, branch_view=view)
                    if message["role"] == "user"
                ] == expected
                assert s.get_events("alice")[-1]["content"] == "continuation"
            finally:
                child.close(update_status=False)
        finally:
            s.close()


class TestForkDriveTables:
    def test_forked_file_carries_no_drive_tables(self, tmp_path):
        import sqlite3

        s = _store(tmp_path)
        try:
            s.init_meta("parent", "agent", "/p", "/w", ["alice"])
            s.append_event("alice", "user_message", {"content": "hi"})
            s.flush()
            # A Drive sidecar table present in the parent must NOT ride along
            # into the fork (§6.8): two branches mutating one Drive is the bug.
            conn = sqlite3.connect(s.path)
            conn.execute("CREATE TABLE IF NOT EXISTS drives(drive_id TEXT)")
            conn.execute("INSERT INTO drives VALUES('d1')")
            conn.commit()
            conn.close()

            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=1)
            try:
                conn = sqlite3.connect(child.path)
                drive_tables = {
                    r[0]
                    for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' "
                        "AND name LIKE 'drive%'"
                    )
                }
                conn.close()
                assert drive_tables == set()
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_fork_skips_malformed_events_in_scan(self, tmp_path):
        """Contract: the fork range-scan tolerates a corrupt events
        table — an event value that isn't a dict, and a dict event with
        a non-int ``event_id``, are both skipped, while the well-formed
        events still fork. Drives the malformed-event guard branches in
        ``_collect_copy_range`` (a corrupt ``.kohakutr`` must not crash
        a fork)."""
        s = _store(tmp_path)
        try:
            s.append_event("alice", "user_message", {"content": "good"})
            s.flush()
            # Inject corruption directly into the events table: a
            # non-dict value, and a dict with no usable event_id.
            s.events["alice:not-a-dict"] = ["junk"]
            s.events["alice:no-event-id"] = {"type": "x", "event_id": "oops"}
            s.events.flush_cache()

            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=1)
            try:
                evts = child.get_events("alice")
                # Only the one well-formed event survived the fork.
                assert len(evts) == 1
                assert evts[0]["content"] == "good"
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_mutate_rewrites_fork_event(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "user_message", {"content": "old"})
            s.flush()

            def rewrite(evt):
                evt["content"] = "new"
                return evt

            child = perform_fork(
                s,
                str(tmp_path / "child.kohakutr"),
                at_event_id=1,
                mutate=rewrite,
            )
            try:
                evts = child.get_events("alice")
                assert evts[0]["content"] == "new"
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_mutate_returning_none_drops_event(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "user_message", {"content": "first"})
            s.append_event("alice", "user_message", {"content": "second"})
            s.flush()

            child = perform_fork(
                s,
                str(tmp_path / "child.kohakutr"),
                at_event_id=2,
                mutate=lambda evt: None,
            )
            try:
                # The fork-point event (eid=2) was dropped.
                evts = child.get_events("alice")
                assert len(evts) == 1
                assert evts[0]["content"] == "first"
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_mutate_bad_return_type_raises(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "user_message", {"content": "x"})
            s.flush()
            with pytest.raises(TypeError):
                perform_fork(
                    s,
                    str(tmp_path / "child.kohakutr"),
                    at_event_id=1,
                    mutate=lambda evt: "not-a-dict",
                )
        finally:
            s.close()

    def test_mutate_raises_wrapped(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "user_message", {"content": "x"})
            s.flush()

            def boom(evt):
                raise ValueError("inner")

            with pytest.raises(RuntimeError, match="mutate callable"):
                perform_fork(
                    s,
                    str(tmp_path / "child.kohakutr"),
                    at_event_id=1,
                    mutate=boom,
                )
        finally:
            s.close()

    def test_records_in_parent_forked_children(self, tmp_path):
        s = _store(tmp_path)
        try:
            for turn in (1, 2):
                s.append_event("alice", "x", {}, turn_index=turn)
                s.append_event("alice", "y", {}, turn_index=turn)
            s.flush()
            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=3)
            lineage = child.meta["lineage"]["fork"]
            child.close(update_status=False)
            [recorded] = s.meta["forked_children"]
            assert (recorded["fork_point"], recorded["fork_turn"]) == (3, 2)
            assert (lineage["fork_point"], lineage["fork_turn"]) == (3, 2)
        finally:
            s.close()

    def test_state_and_other_tables_copied(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "x", {})
            s.save_state("alice", scratchpad={"k": "v"}, turn_count=3)
            s.save_channel_message("ch", {"content": "hello world"})
            s.flush()
            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=1)
            try:
                assert child.load_scratchpad("alice") == {"k": "v"}
                assert child.load_turn_count("alice") == 3
                assert child.get_channel_messages("ch")[0]["content"] == ("hello world")
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_a_plugin_keeps_what_exists_once_out_of_the_child(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.append_event("alice", "x", {})
            agent = SimpleNamespace(session_store=s)
            plugin = PluginContext("alice", _host_agent=agent, _plugin_name="p")
            for key in ("note", f"{NOT_IN_FORKS}desk"):
                plugin.set_state(key, "mine")
            child = perform_fork(s, str(tmp_path / "child.kohakutr"), at_event_id=1)
            agent.session_store = child
            try:
                assert plugin.get_state("note") == "mine"
                assert plugin.get_state(f"{NOT_IN_FORKS}desk") is None
            finally:
                child.close(update_status=False)
        finally:
            s.close()

    def test_parent_forked_children_not_inherited_by_child(self, tmp_path):
        # ``forked_children`` is parent-local bookkeeping — when the
        # parent already has one (from a prior fork), a *new* fork's
        # child must NOT inherit the parent's forked_children list.
        s = _store(tmp_path)
        try:
            s.init_meta("parent", "agent", "/p", "/w", ["alice"])
            s.append_event("alice", "x", {})
            s.flush()
            # First fork stamps forked_children onto the parent.
            child1 = perform_fork(s, str(tmp_path / "child1.kohakutr"), at_event_id=1)
            child1.close(update_status=False)
            assert "forked_children" in s.meta
            # Second fork: the new child's meta must omit the parent's
            # forked_children entirely.
            child2 = perform_fork(s, str(tmp_path / "child2.kohakutr"), at_event_id=1)
            try:
                child2_meta = child2.load_meta()
                assert "forked_children" not in child2_meta
            finally:
                child2.close(update_status=False)
        finally:
            s.close()


# ── _copy_table defensive row handling ───────────────────────────


class TestCopyTable:
    def test_missing_key_is_skipped(self, tmp_path):
        # When an explicit key list names a key absent from the source,
        # _copy_table skips it (KeyError) and copies the rest.
        src = _store(tmp_path, "src.kohakutr")
        dst = _store(tmp_path, "dst.kohakutr")
        try:
            src.state["alice:real"] = {"v": 1}
            src.flush()
            written = _copy_table(
                src.state, dst.state, keys=["alice:real", "alice:ghost"]
            )
            # Only the existing key copied.
            assert written == 1
            assert dst.state["alice:real"] == {"v": 1}
        finally:
            src.close()
            dst.close()

    def test_read_failure_is_skipped(self, tmp_path):
        # A row whose read raises (non-KeyError) is logged + skipped;
        # _copy_table still returns the count of good rows.
        src = _store(tmp_path, "src.kohakutr")
        dst = _store(tmp_path, "dst.kohakutr")
        try:
            src.state["alice:good"] = {"v": 1}
            src.flush()

            class _FlakySrc:
                def __init__(self, inner):
                    self._inner = inner

                def keys(self, **kw):
                    return self._inner.keys(**kw)

                def __getitem__(self, key):
                    k = key.decode() if isinstance(key, bytes) else key
                    if k == "alice:bad":
                        raise RuntimeError("read exploded")
                    return self._inner[key]

            written = _copy_table(
                _FlakySrc(src.state),
                dst.state,
                keys=["alice:good", "alice:bad"],
            )
            assert written == 1
            assert dst.state["alice:good"] == {"v": 1}
        finally:
            src.close()
            dst.close()


# ── _collect_copy_range defensive scan ───────────────────────────


class TestCollectCopyRange:
    def test_unreadable_event_skipped_during_scan(self, tmp_path):
        # An event row that raises on read is skipped — the surrounding
        # good events still land in the copy range.
        s = _store(tmp_path)
        try:
            _, e1 = s.append_event("alice", "x", {"n": 1})
            _, e2 = s.append_event("alice", "x", {"n": 2})
            s.flush()
            # The first event's storage key (whatever its padded form).
            all_keys = [
                k.decode() if isinstance(k, bytes) else k
                for k in s.events.keys(limit=2**31 - 1)
            ]
            bad_key = sorted(all_keys)[0]

            class _FlakyEvents:
                def __init__(self, inner):
                    self._inner = inner

                def flush_cache(self):
                    return self._inner.flush_cache()

                def keys(self, **kw):
                    return self._inner.keys(**kw)

                def __getitem__(self, key):
                    k = key.decode() if isinstance(key, bytes) else key
                    if k == bad_key:
                        raise RuntimeError("event read exploded")
                    return self._inner[key]

            s.events = _FlakyEvents(s.events)
            in_range, fork_point = _collect_copy_range(s, at_event_id=e2)
            # The first (unreadable) event is dropped; the second survives.
            ids = [evt.get("event_id") for _, evt in in_range]
            assert e1 not in ids
            assert e2 in ids
        finally:
            s._closed = True


def test_a_fork_neither_runs_nor_goes_on_with_the_answer_of_its_parent(tmp_path):
    source = _store(tmp_path)
    try:
        source.meta["agents"] = ["alice"]
        event_id = source.append_event("alice", "user_input", {"content": "hi"})[1]
        run_state.set_lifecycle(source, live=True)
        run_state.write_run(source, "alice", run_state.STARTED)
        source.state["alice:open_text"] = {"pieces": 1, "tail": "an answer"}
        source.state["alice:open_text:0"] = "half of "
        assert cut_off_texts(source) == ["alice"]
        child = perform_fork(
            source, str(tmp_path / "child.kohakutr"), at_event_id=event_id
        )
        try:
            assert run_state.read_lifecycle(child) == {}
            assert run_state.read_run(child, "alice") is None
            assert cut_off_texts(child) == []
            assert child.state.get("alice:open_text:0") is None
            assert run_state.read_lifecycle(source)["live"] is True
        finally:
            child.close()
    finally:
        source.close()


def test_a_fork_has_the_numbers_and_the_channel_only_up_to_its_cut(tmp_path):
    """With those of the parent it would be compacted at once, and know what came later."""
    source = _store(tmp_path)

    def used(agent, turn, prompt):
        usage = {"prompt_tokens": prompt, "completion_tokens": 1, "cost_usd": 0.5}
        source.append_event(agent, "token_usage", usage, turn_index=turn)
        source.save_turn_rollup(agent, turn, {"tokens_in": prompt})

    try:
        source.meta["agents"] = ["alice", "bob"]
        used("bob", 1, 70)
        used("alice", 1, 9000)
        source.append_event("alice", "compact_complete", {}, turn_index=1)
        cut = source.append_event("alice", "text", {"content": "a"}, turn_index=1)[1]
        source.save_channel_message("team", {"content": "early", "ts": 1.0})
        used("alice", 2, 4000)
        source.save_channel_message("team", {"content": "late"})
        whole = {"total_input_tokens": 13000, "last_prompt_tokens": 4000}
        source.save_state("alice", token_usage=whole)
        source.save_state("bob", token_usage={"last_prompt_tokens": 70, "of": "bob"})
        child = perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=cut)
        try:
            usage = child.load_token_usage("alice")
            assert usage["last_prompt_tokens"] == 0
            assert (usage["total_input_tokens"], usage["cost_usd"]) == (9000, 0.5)
            # Nothing of bob stays behind.
            assert child.load_token_usage("bob")["of"] == "bob"
            turns = [row["turn_index"] for row in child.list_turn_rollups("alice")]
            assert turns == [1]
            assert len(child.list_turn_rollups("bob")) == 1
            told = [row["content"] for row in child.get_channel_messages("team")]
            assert told == ["early"]
        finally:
            child.close()
    finally:
        source.close()


def test_a_fork_has_no_creature_that_joined_after_its_cut(tmp_path):
    """It would sit there without a past, and the outputs of the others lead to it."""
    source = _store(tmp_path)

    def creature(name, parent=None, wired=()):
        config = {"name": name, "output_wiring": [{"to": to} for to in wired]}
        about = {"creature_id": f"{name}_1", "name": name, "config_snapshot": config}
        return {**about, "parent_creature_id": parent}

    try:
        source.meta["agents"] = ["lead", "quiet", "late"]
        source.meta["live_graph_manifest"] = {
            "creatures": [
                creature("lead", wired=("late_1", "late", "quiet")),
                creature("quiet", parent="late_1"),
                creature("late", parent="lead_1"),
            ],
            "channels": [
                {"name": "all", "creator": "lead_1"},
                {"name": "plans", "creator": "late_1"},
                {"name": "late", "direct": True},
            ],
            "listen": [["lead_1", "all"], ["late_1", "all"], ["lead_1", "plans"]],
            "send": [["lead_1", "late"]],
        }
        source.append_event("lead", "activity:session_info", {})
        cut = source.append_event("lead", "text", {"content": "a"}, turn_index=1)[1]
        source.append_event("late", "activity:session_info", {})
        source.state["late:llm_profile"] = "m"
        # It was there before it said anything.
        source.append_event("quiet", "user_input", {"content": "b"}, turn_index=1)
        child = perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=cut)
        try:
            graph = child.meta["live_graph_manifest"]
            lead, quiet = graph["creatures"]
            assert [lead["name"], quiet["name"]] == ["lead", "quiet"]
            assert lead["config_snapshot"]["output_wiring"] == [{"to": "quiet"}]
            assert quiet["parent_creature_id"] == "lead_1"
            assert [one["name"] for one in graph["channels"]] == ["all"]
            assert (graph["listen"], graph["send"]) == ([["lead_1", "all"]], [])
            assert child.load_meta()["agents"] == ["lead", "quiet"]
            assert child.state.get("late:llm_profile") is None
        finally:
            child.close()
    finally:
        source.close()


def _member(name, parent=None, wired=()):
    config = {"name": name, "output_wiring": [{"to": to} for to in wired]}
    about = {"creature_id": f"{name}_1", "name": name, "config_snapshot": config}
    return {**about, "parent_creature_id": parent, "is_privileged": False}


def _graph(*creatures, graph_id="g", channels=(), listen=()):
    parts = {"creatures": list(creatures), "channels": list(channels)}
    return {"graph_id": graph_id, **parts, "listen": list(listen), "send": []}


def _become(store, graph):
    """The team of ``store`` changes to ``graph``."""
    note_step(store, graph["graph_id"], graph, store.meta.get("live_graph_manifest"))
    store.meta["live_graph_manifest"] = graph
    store.meta["agents"] = [one["name"] for one in graph["creatures"]]


def test_a_fork_has_the_team_of_its_moment(tmp_path):
    """Who, and which channel, was taken out after the cut would be lost for good."""
    source = _store(tmp_path)
    news = {
        "name": "news",
        "creator": "gone_1",
        "attendance": [["lead_1", "lead", 0, True]],
    }
    lead = _member("lead", wired=("gone_1",))
    try:
        _become(
            source,
            _graph(
                lead,
                _member("gone", parent="lead_1"),
                _member("below", parent="gone_1"),
                channels=[news],
                listen=[["lead_1", "news"], ["gone_1", "news"]],
            ),
        )
        cut = source.append_event("lead", "text", {"content": "a"}, turn_index=1)[1]
        source.append_event("gone", "text", {"content": "later"}, turn_index=1)
        renamed = {**_member("lead"), "display_name": "boss"}
        _become(source, _graph(renamed, _member("below", parent="lead_1")))
        child = perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=cut)
        now = perform_fork(
            source,
            str(tmp_path / "now.kohakutr"),
            at_event_id=source.global_max_event_id,
            moment=float("inf"),
        )
        try:
            then = child.meta["live_graph_manifest"]
            first, gone, below = then["creatures"]
            assert [first["name"], gone["name"]] == ["lead", "gone"]
            assert "display_name" not in first
            assert first["config_snapshot"]["output_wiring"] == [{"to": "gone_1"}]
            assert gone["config_snapshot"]["name"] == "gone"
            assert below["parent_creature_id"] == "gone_1"
            assert [(c["name"], c["creator"]) for c in then["channels"]] == [
                ("news", "gone_1")
            ]
            assert then["listen"] == [["lead_1", "news"], ["gone_1", "news"]]
            assert child.meta["agents"] == ["lead", "gone", "below"]
            assert "missing" not in child.meta["lineage"]["fork"]
            present = source.meta["live_graph_manifest"]
            assert now.meta["live_graph_manifest"] == present
        finally:
            child.close()
            now.close()
    finally:
        source.close()


def test_a_fork_says_who_an_older_session_does_not_know(tmp_path):
    """A team that is silently smaller than it was looks whole."""
    source = _store(tmp_path)
    try:
        for name in ("lead", "worked", "quiet"):
            source.append_event(name, "text", {"content": "a"}, turn_index=1)
        cut = source.global_max_event_id
        source.append_event("worked", "text", {"content": "b"}, turn_index=2)
        source.meta["live_graph_manifest"] = _graph(_member("lead"))
        source.meta["agents"] = ["lead"]
        child = perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=cut)
        try:
            note = child.get_events("lead")[-1]
            told = note["kind"], note["were"], note["maybe"]
            assert told == ("not_in_branch", ["worked"], ["quiet"])
            assert child.meta["lineage"]["fork"]["missing"] == ["worked", "quiet"]
        finally:
            child.close()
    finally:
        source.close()


def test_a_fork_of_a_merged_session_is_apart_again(tmp_path):
    """The creatures of the other session would sit in a team they were not in then."""
    source = _store(tmp_path)
    one, two = _graph(_member("ann"), graph_id="a"), _graph(
        _member("bob"), graph_id="b"
    )
    try:
        cut = source.append_event("ann", "text", {"content": "a"}, turn_index=1)[1]
        source.append_event("bob", "text", {"content": "b"}, turn_index=1)
        source.meta["merged_at"] = time.time()
        source.state[BEFORE_KEY] = {"graphs": [two, one], "since": 0.0}
        _become(source, _graph(_member("ann"), _member("bob"), graph_id="a"))
        child = perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=cut)
        try:
            graph = child.meta["live_graph_manifest"]
            assert [one["name"] for one in graph["creatures"]] == ["ann"]
            assert child.get_events("bob") == []
        finally:
            child.close()
    finally:
        source.close()
