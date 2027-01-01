"""Event digest: folding, selection, stand-ins, persistence and repair."""

import os
import random
from contextlib import closing, contextmanager

import pytest
from kohakuvault import KVault, Pickle

import kohakuterrarium.session.store.events.digest as digest_mod
import kohakuterrarium.session.store.events.digests.store as digest_store
from kohakuterrarium.core.compact.branch import compute_replaced_range
from kohakuterrarium.session.conversation.message_history import (
    indexed_live_path,
)
from kohakuterrarium.session.history.replay import (
    index_parent_paths,
    resolve_live_path,
    resolve_selected_branches,
    select_live_event_ids,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.digest import STUB_FLAG, EventDigest
from kohakuterrarium.session.store.events.digests.store import digest_key


def _turn(store, turn, branch, path, *, user=True, extra=2):
    at = {
        "turn_index": turn,
        "branch_id": branch,
        "parent_branch_path": list(path),
    }
    if user:
        store.append_event("a", "user_message", {"content": f"q{turn}.{branch}"}, **at)
    for n in range(extra):
        store.append_event(
            "a", "text_chunk", {"content": f"t{turn}.{branch}.{n}"}, **at
        )


def _branched(store, rng, turns=14):
    """Record a tree: each turn may be regenerated, later turns follow one branch."""
    lineage: list[tuple[int, int]] = []
    for _ in range(turns):
        if lineage and rng.random() < 0.3:
            lineage = lineage[: rng.randrange(len(lineage))]
        turn = len(lineage) + 1
        branch = store.max_branch_id("a", turn) + 1
        _turn(store, turn, branch, lineage, user=rng.random() < 0.9)
        lineage.append((turn, branch))


@pytest.fixture(params=range(8))
def rng(request):
    return random.Random(request.param)


def test_select_matches_replay_selection_on_branched_logs(store, rng):
    _branched(store, rng)
    events = store.get_events("a")
    paths = index_parent_paths(events)
    digest = store.event_digest("a")
    assert digest.regular
    views = [None, {}]
    pairs = sorted(digest.pairs)
    for _ in range(6):
        views.append(dict(rng.sample(pairs, k=min(len(pairs), rng.randint(1, 3)))))
    for view in views:
        assert digest.select(view) == resolve_selected_branches(events, paths, view)
        live = select_live_event_ids(events, branch_view=view)
        assert digest.live_user_turns(view) == sorted(
            e["turn_index"]
            for e in events
            if e["type"] == "user_message" and e["event_id"] in live
        )


def _outcome(resolve, *args):
    try:
        return resolve(*args)
    except ValueError as exc:
        return str(exc)


def test_a_requested_path_resolves_as_the_whole_log_does(store, rng):
    _branched(store, rng)
    events = store.get_events("a")
    pairs = sorted(store.event_digest("a").pairs)
    live = resolve_live_path(events, None)
    views = [live, {1: 99}, *({t: b} for t, b in pairs)]
    for pool in [sorted(live.items()), pairs] * 12:
        size = min(len(pool), rng.randint(1, 4))
        views.append(dict(rng.sample(pool, k=size)))
    found = [_outcome(indexed_live_path, store, "a", view) for view in views]
    assert found == [_outcome(resolve_live_path, events, view) for view in views]
    assert found[0] == live
    assert any(isinstance(path, dict) and path != live for path in found)
    assert "does not exist" in found[1]


def test_stand_ins_resolve_to_the_same_selection_and_live_tail(store, rng):
    _branched(store, rng)
    events = store.get_events("a")
    digest = store.event_digest("a")
    selected = digest.select(None)
    live = select_live_event_ids(events, branch_view=selected)
    for floor in (len(events) // 3, len(events) // 2, len(events) - 2):
        stubs = [stub for _, stub in digest.stubs(floor, selected)]
        assert all(stub[STUB_FLAG] and "content" not in stub for stub in stubs)
        windowed = [*stubs, *store.get_events_from_seq("a", floor)]
        paths = index_parent_paths(windowed)
        assert resolve_selected_branches(windowed, paths, selected) == selected
        tail_ids = {e["event_id"] for e in events[floor:]}
        found = select_live_event_ids(
            windowed, branch_view=selected, parent_paths=paths
        )
        assert found & tail_ids == live & tail_ids


def test_legacy_events_without_lineage_inherit_the_latest_branches(store):
    for turn, branch in ((1, 1), (2, 1), (1, 2), (2, 2), (3, 1)):
        store.append_event(
            "a", "user_message", {"content": "q"}, turn_index=turn, branch_id=branch
        )
    events = store.get_events("a")
    digest = store.event_digest("a")
    for view in (None, {1: 1}, {2: 1}):
        assert digest.select(view) == resolve_selected_branches(
            events, index_parent_paths(events), view
        )
        live = select_live_event_ids(events, branch_view=view)
        assert digest.live_user_turns(view) == sorted(
            e["turn_index"] for e in events if e["event_id"] in live
        )


def test_selection_events_carry_the_recorded_lineage(store):
    _branched(store, random.Random(3))
    recorded = {
        e["event_id"]: [list(pair) for pair in e.get("parent_branch_path") or []]
        for e in store.get_events("a")
        if e["type"] == "user_message"
    }
    outline = store.event_digest("a").selection_events()
    carried = {
        e["event_id"]: e["parent_branch_path"]
        for e in outline
        if e["type"] == "user_message"
    }
    assert carried == recorded
    assert any(len(path) > 3 for path in carried.values())


def test_seq_floor_never_passes_an_event_above_the_id(monkeypatch, store):
    monkeypatch.setattr(digest_mod, "MARK_EVERY", 4)
    for n in range(30):
        store.append_event("a", "text", {"content": str(n)})
    digest = store.event_digest("a")
    events = store.get_events("a")
    assert digest.seq_floor(0) == 0
    for event_id in (1, 3, 4, 5, 17, 30, 999):
        floor = digest.seq_floor(event_id)
        assert floor % 4 == 0
        assert all(e["event_id"] <= event_id for e in events[:floor])
        # The floor is the last mark that qualifies, not merely a safe one.
        assert floor + 4 > min(event_id, 30)


def test_irregular_ids_are_reported(store):
    store.append_event("a", "text", {"content": "x", "event_id": 50})
    store.append_event("a", "text", {"content": "mirrored late", "event_id": 7})
    assert store.event_digest("a").regular is False
    store.append_event("b", "text", {"content": "x"})
    store.append_event("b", "text", {"content": "y"})
    assert store.event_digest("b").regular is True


def test_job_index_finds_unreplaced_events_and_their_calls(monkeypatch, store):
    monkeypatch.setattr(digest_mod, "MARK_EVERY", 2)

    def job(kind, job_id, turn=None, branch=None):
        store.append_event(
            "a", kind, {"call_id": job_id}, turn_index=turn, branch_id=branch
        )

    job("tool_call", "kept", 1, 1)  # seq 0
    job("tool_result", "kept", 1, 1)  # seq 1
    job("tool_call", "late", 1, 1)  # seq 2
    job("tool_call", "side", 2, 1)  # seq 3
    job("tool_result", "side", 2, 1)  # seq 4
    job("subagent_call", "loose")  # seq 5
    job("tool_result", "late", 2, 2)  # seq 6: lands on another branch
    store.append_event("a", "compact_complete", {}, turn_index=2, branch_id=2)
    digest = store.event_digest("a")
    seqs, results = digest.unreplaced_jobs(7, {(1, 1), (2, 2)})
    assert seqs == [3, 4, 5]
    assert results == {"side"}
    assert digest.unreplaced_jobs(7, None) == ([5], set())
    assert digest.unreplaced_jobs(7, set())[0] == [0, 1, 2, 3, 4, 5, 6]
    assert digest.unreplaced_jobs(4, set())[0] == [0, 1, 2, 3]
    assert digest.calls_below(6, {"late", "side", "unknown"}) == [2, 3]
    assert digest.calls_below(2, {"late"}) == []
    assert digest.summaries_below() == [7]
    assert digest.summaries_below(7) == []


def _fill(store, turns=40):
    lineage = []
    for turn in range(1, turns + 1):
        _turn(store, turn, 1, lineage, extra=3)
        store.append_event(
            "a", "tool_call", {"call_id": f"j{turn}"}, turn_index=turn, branch_id=1
        )
        lineage.append((turn, 1))
    for kind in CHILD_KINDS:
        store.append_event("a", kind, {"job_id": "s1"}, turn_index=turns, branch_id=1)
    for kind, data in PEARL_EVENTS:
        store.append_event("a", kind, dict(data), turn_index=turns, branch_id=1)


CHILD_KINDS = ["subagent_call", "subagent_token_usage", "subagent_result"]
APP = {"widget_id": "w1", "renderer": "kt.app"}
PEARL_EVENTS = [
    ("widget", APP),
    ("widget", {"widget_id": "w2", "renderer": "kt.ui"}),
    ("widget_update", {"widget_id": "w1", "patch": {}}),
    ("widget_update", {"widget_id": "w2", "patch": {}}),
    ("widget_state", {"widget_id": "w1", "state": {"n": 1}}),
    ("widget_state", {"widget_id": "w1", "state": {"n": 2}}),
    ("widget_state", {"widget_id": "w2", "state": {}}),
    ("tool_result", {"call_id": "p1", "canvas_preview": {"kind": "image"}}),
    ("pearl_version", {"pearl_id": "w1", "version_id": "v1"}),
]


def test_pearl_events_are_found_without_reading_the_log(store):
    _fill(store, turns=3)
    found = store.get_events_at_seqs("a", store.event_digest("a").pearl_seqs())
    kinds = [(e["type"], e.get("state")) for _, e in sorted(found.items())]
    assert kinds == [
        ("widget", None),
        ("widget_update", None),
        ("widget_state", {"n": 2}),
        ("tool_result", None),
        ("pearl_version", None),
    ]
    assert [event["type"] for event in store.subagent_events("a")] == CHILD_KINDS


def _state(digest: EventDigest) -> tuple:
    return (
        digest.header(),
        digest.marks,
        digest.nodes,
        digest.pair_rows(),
        digest.users,
        digest.jobs,
        digest.compacts,
        digest.pearls,
        digest.children,
        digest.loose,
        digest.joined,
        digest.rewinds,
        digest.questions,
        digest.apps,
        digest.calls,
        digest.maxima,
        digest.tally.rows(),
        digest.tally.usage,
    )


def _folded_anew(store):
    """The digest of every event as it is read now."""
    digest = EventDigest()
    for seq, event in enumerate(store.get_events("a")):
        digest.fold(seq, event)
    return _state(digest)


@pytest.fixture
def saved_soon(monkeypatch):
    """Digests are stored for short logs too, in small pieces."""
    monkeypatch.setattr(digest_store, "PERSIST_MIN_EVENTS", 10)
    for module in (digest_mod, digest_store):
        monkeypatch.setattr(module, "CHUNK_ROWS", 4)
    monkeypatch.setattr(digest_mod, "MARK_EVERY", 8)


@pytest.fixture
def folded(monkeypatch):
    """The sequence numbers that are folded from now on."""
    seqs = []
    fold = EventDigest.fold

    def noted(self, seq, event):
        seqs.append(seq)
        return fold(self, seq, event)

    monkeypatch.setattr(EventDigest, "fold", noted)
    return seqs


def test_persisted_digest_reloads_and_folds_only_the_new_tail(
    store, open_store, saved_soon, folded
):
    _fill(store)
    before = _state(store.event_digest("a"))
    end = store.event_sequence("a")
    store.close()

    store = open_store()
    assert store.state.get(digest_key("a"))["seq"] == end
    folded.clear()
    assert _state(store.event_digest("a")) == before
    assert folded == []
    _turn(store, 41, 1, [(t, 1) for t in range(1, 41)])
    assert folded == [end, end + 1, end + 2]
    store.close()

    store = open_store()
    assert _state(store.event_digest("a")) == _folded_anew(store)


def test_open_questions_survive_the_stored_digest(
    store, open_store, saved_soon, folded
):
    _fill(store, turns=10)
    for name, renderer in (
        ("open", "kt.confirm"),
        ("answered", "kt.card"),
        ("page", "kt.ui"),
    ):
        row = {"widget_id": name, "renderer": renderer, "interactive": True}
        store.append_event("a", "widget", row)
    store.append_event("a", "widget_close", {"widget_id": "answered"})
    assert store.open_questions("a") == ["open"]
    store.close()

    store = open_store()
    folded.clear()
    assert store.open_questions("a") == ["open"]
    assert folded == []
    store.append_event("a", "widget_close", {"widget_id": "open"})
    assert store.open_questions("a") == []


@contextmanager
def _raw(store, table):
    """A table of a closed file, as another program writes it."""
    with closing(KVault(store.path, table=table)) as rows:
        rows.enable_auto_pack()
        yield rows


def test_events_appended_without_the_digest_are_folded_on_load(
    store, open_store, saved_soon
):
    """An older KT appends rows and never touches the digest."""
    _fill(store, turns=10)
    last, end = store.get_events("a")[-1], store.event_sequence("a")
    store.close()
    # One belongs to the first turn, another is the row before it stored twice.
    rows = [
        {**last, "event_id": 10_000},
        {"type": "tool_error", "event_id": 10_001, "turn_index": 1, "branch_id": 1},
        *(
            {"type": "text", "event_id": 10_002 + n, "turn_index": 11, "branch_id": 1}
            for n in range(3)
        ),
    ]
    with _raw(store, "events") as events:
        events.put_many([(f"a:e{end + n:06d}", row) for n, row in enumerate(rows)])
    store = open_store()
    digest = store.event_digest("a")
    assert digest.seq == end + 5
    assert (11, 1) in digest.pairs
    assert digest.max_id == 10_004
    store.close()

    # What was caught up is saved whole, also where it changed old rows.
    store = open_store()
    assert _state(store.event_digest("a")) == _folded_anew(store)


@pytest.mark.parametrize("damage", ["truncate", "rewrite", "drop_chunk", "version"])
def test_a_digest_that_no_longer_matches_the_log_is_rebuilt(
    store, open_store, saved_soon, damage
):
    _fill(store, turns=10)
    last_key = f"a:e{store.event_sequence('a') - 1:06d}"
    store.close()
    with _raw(store, "events") as events, _raw(store, "state") as state:
        header = state[digest_key("a")]
        match damage:
            case "truncate":
                events.delete(last_key)
            case "rewrite":
                events[last_key] = {"type": "text", "event_id": 424242}
            case "drop_chunk":
                state.delete(f"a{digest_store.DIGEST_SUFFIX}:pairs:000000")
            case "version":
                state[digest_key("a")] = {**header, "version": 0, "max_id": 7}
    store = open_store()
    found = _state(store.event_digest("a"))
    assert found == _folded_anew(store)
    assert (found[0] == header) is (damage in ("drop_chunk", "version"))


@pytest.mark.parametrize("place", ["middle", "end"])
def test_a_row_that_cannot_be_read_does_not_have_the_log_read_each_time(
    store, open_store, saved_soon, folded, place
):
    _fill(store, turns=10)
    end = store.event_sequence("a")
    store.close()
    seq = end - 1 if place == "end" else 20
    key = f"a:e{seq:06d}"
    with _raw(store, "events") as events, _raw(store, "state") as state:
        row = events[key]
        events[key] = Pickle({**row, "content": print})
        state.delete(digest_key("a"))
    with closing(open_store()) as store:
        digest = store.event_digest("a")
        assert (digest.complete, digest.count) == (False, end - 1)
        before = _state(digest)

    store = open_store()
    folded.clear()
    assert _state(store.event_digest("a")) == before
    assert folded == []
    _turn(store, 11, 1, [(t, 1) for t in range(1, 11)])
    assert folded == [end, end + 1, end + 2]
    store.close()

    with _raw(store, "events") as events:
        events[key] = row
    store = open_store()
    assert store.event_digest("a").complete
    assert _state(store.event_digest("a")) == _folded_anew(store)


def test_short_namespaces_are_not_persisted_and_readonly_never_writes(store):
    _fill(store, turns=5)
    store.persist_digest("a")
    assert store.state.get(digest_key("a")) is None
    store.close()
    with closing(SessionStore.open_readonly(store.path)) as reader:
        assert reader.event_digest("a").count == 25 + len(CHILD_KINDS + PEARL_EVENTS)
        reader.persist_digests()
        assert reader.state.get(digest_key("a")) is None


def test_readers_of_a_file_see_what_was_written_between_them(monkeypatch, tmp_path):
    """They share a digest, which must not outlive the file it was made from."""
    monkeypatch.setattr(digest_store, "PERSIST_MIN_EVENTS", 1)
    path = tmp_path / "s.kohakutr"
    for turn in (1, 2):
        writer = SessionStore(path)
        _turn(writer, turn, 1, [(1, 1)][: turn - 1])
        writer.close()
        for _ in range(2):
            reader = SessionStore.open_readonly(path)
            assert reader.digest_branch_maxima("a") == dict.fromkeys(
                range(1, turn + 1), 1
            )
            reader.close()


def test_a_reader_sees_an_event_that_left_size_and_time_of_the_file_alone(
    monkeypatch, tmp_path
):
    """Windows sets the time late, and a small event fits into the pages there are."""
    monkeypatch.setattr(digest_store, "PERSIST_MIN_EVENTS", 1)
    path = tmp_path / "s.kohakutr"
    counts, stamps = [], []
    with closing(SessionStore(path)) as writer:
        for _ in range(2):
            writer.append_event("a", "user_message", {"content": "hi"})
            writer.checkpoint()
            files = [path, tmp_path / "s.kohakutr-wal"]
            for file in files:
                os.utime(file, (1_000, 1_000))
            stamps.append([(f.stat().st_size, f.stat().st_mtime) for f in files])
            with closing(SessionStore.open_readonly(path)) as reader:
                counts.append(reader.event_digest("a").count)
    assert stamps[0] == stamps[1]
    assert counts == [1, 2]


def test_fork_does_not_carry_the_parents_digest(store, tmp_path, saved_soon):
    _fill(store, turns=10)
    store.persist_digest("a")
    cut = store.get_events("a")[20]["event_id"]
    with closing(store.fork(str(tmp_path / "f.kohakutr"), at_event_id=cut)) as child:
        assert child.event_digest("a").count == len(child.get_events("a")) == 21


def test_replaced_range_matches_the_whole_log_computation(store):
    rng = random.Random(7)
    _branched(store, rng, turns=18)
    events = store.get_events("a")
    digest = store.event_digest("a")
    selected = digest.select(None)
    path = {(t, b) for t, b in selected.items() if t > 0 and b > 0}
    checked = 0
    for keep in range(0, 8):
        for cut in (path, set(list(sorted(path))[:5]), set()):
            expected = compute_replaced_range(events, keep, cut)
            assert digest.replaced_range(cut, keep) == expected
            checked += expected is not None
    assert checked >= 4
    assert EventDigest().replaced_range({(1, 1)}, 0) is None


def test_job_seqs_and_previous_events_follow_the_recorded_order(store):
    store.append_event("a", "tool_call", {"call_id": "j1"}, turn_index=1, branch_id=1)
    store.append_event("a", "text", {"content": "between"})
    _, first = store.append_event("a", "tool_result", {"call_id": "j1", "output": "x"})
    store.append_event("a", "tool_call", {"call_id": "j2"}, turn_index=1, branch_id=1)
    _, other = store.append_event("a", "tool_result", {"call_id": "j2", "output": "y"})
    digest = store.event_digest("a")
    assert digest.job_seqs({"j1"}, set()) == ([0], [2])
    assert digest.job_seqs({"j1"}, {other}) == ([0], [2, 4])
    assert digest.job_seqs(set(), set()) == ([], [])
    pairs = store.get_events_with_previous("a", [4, 2, 0, 99])
    assert [(e["event_id"], b and b["type"]) for e, b in pairs] == [
        (1, None),
        (first, "text"),
        (other, "tool_call"),
    ]
    assert store.get_events_with_previous("a", []) == []
    assert store.agent_max_event_id("a") == other
    assert store.agent_max_event_id("nobody") == 0


def test_previous_event_skips_a_gap_in_the_sequence(store, open_store):
    for n in range(3):
        store.append_event("a", "text", {"content": f"c{n}"})
    store.close()
    with _raw(store, "events") as events:
        events.delete("a:e000001")
    pairs = open_store().get_events_with_previous("a", [2])
    assert [(e["content"], b["content"]) for e, b in pairs] == [("c2", "c0")]
