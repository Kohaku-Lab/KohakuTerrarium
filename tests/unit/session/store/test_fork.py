"""What a fork of a session takes along, and what stays in the original."""

import sqlite3
import time
from contextlib import closing
from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.media.stored import artifacts_dir_for
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session import run_state, unread_mail
from kohakuterrarium.session.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.errors import ForkNotStableError
from kohakuterrarium.session.history.replay import (
    replay_conversation,
    resolve_branch_view_strict,
)
from kohakuterrarium.session.output.text_buffer import cut_off_texts
from kohakuterrarium.session.store.fork import check_fork_stability, perform_fork
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.plugin_state import NOT_IN_FORKS
from kohakuterrarium.session.store.team.steps import BEFORE_KEY, note_step
from kohakuterrarium.session.typed_inputs import TYPED_PREFIX


@pytest.fixture
def source(open_store):
    """A session of alice with three messages, ids 1 to 3."""
    store = open_store("src.kohakutr")
    store.init_meta("parent", "agent", "/p", "/w", ["alice"])
    for text in ("one", "two", "three"):
        store.append_event("alice", "user_message", {"content": text})
    return store


@pytest.fixture
def fork(source, tmp_path):
    """Fork ``source`` into a file of its own, which is closed in the end."""
    children = []

    def fork(name="child", at_event_id=3, **options):
        path = str(tmp_path / f"{name}.kohakutr")
        children.append(perform_fork(source, path, at_event_id=at_event_id, **options))
        return children[-1]

    yield fork
    for child in children:
        child.close()


def _said(store):
    return [event["content"] for event in store.get_events("alice")]


# ── when a fork is refused ────────────────────────────────────────

_CALL = {"type": "tool_call", "call_id": "c1"}


@pytest.mark.parametrize(
    ("events", "pending", "refused"),
    [
        ([_CALL, {"type": "tool_result", "call_id": "c1"}], {"c1"}, None),
        ([_CALL], set(), None),
        ([_CALL], {"c1"}, "c1"),
        ([{"type": "subagent_call", "job_id": "j1"}], {"j1"}, "j1"),
        ([{"type": "tool_call"}], {"x"}, None),
    ],
    ids=["done", "done-later", "tool-runs", "subagent-runs", "call-without-id"],
)
def test_a_fork_does_not_part_a_running_call(events, pending, refused):
    rows = [(f"k{i}", event) for i, event in enumerate(events)]
    if refused is None:
        check_fork_stability(rows, at_event_id=9, pending_job_ids=pending)
        return
    with pytest.raises(ForkNotStableError, match=refused):
        check_fork_stability(rows, at_event_id=9, pending_job_ids=pending)


def _boom(event):
    raise ValueError("inner")


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"at_event_id": 0}, ValueError),
        ({"at_event_id": 4, "pending_job_ids": {"c1"}}, ForkNotStableError),
        ({"mutate": lambda event: "no event"}, TypeError),
        ({"mutate": _boom}, RuntimeError),
    ],
    ids=["no-such-id", "running-call", "no-event-given-back", "change-fails"],
)
def test_a_refused_fork_leaves_nothing(source, fork, tmp_path, options, error):
    source.append_event("alice", "tool_call", {"call_id": "c1", "name": "bash"})
    with pytest.raises(error):
        fork(**options)
    assert not (tmp_path / "child.kohakutr").exists()
    assert "forked_children" not in source.meta


def test_an_empty_session_has_nothing_to_fork(open_store, tmp_path):
    with pytest.raises(ValueError, match="No events"):
        perform_fork(open_store(), str(tmp_path / "child.kohakutr"), at_event_id=5)


def test_a_fork_overwrites_no_file(fork, tmp_path):
    target = tmp_path / "child.kohakutr"
    target.write_bytes(b"something else")
    with pytest.raises(FileExistsError):
        fork()
    assert target.read_bytes() == b"something else"


# ── events ────────────────────────────────────────────────────────


def test_a_fork_and_its_original_go_their_own_ways(source, open_store):
    # A cleanly closed original carries an exact counter for ITS log.
    source.close()
    source = open_store("src.kohakutr")
    child = perform_fork(source, source.path.replace("src", "own"), at_event_id=2)
    with closing(child):
        assert child.global_max_event_id == 2
        added = child.append_event("alice", "user_message", {"content": "mine"})
        assert added == ("alice:e000002", 3)
        assert _said(child) == ["one", "two", "mine"]
    assert _said(source) == ["one", "two", "three"]
    assert open_store("own.kohakutr").global_max_event_id == 3


@pytest.mark.parametrize(
    ("fork_point", "drop_last", "expected"),
    [
        ("original", False, ["original"]),
        ("sibling", False, ["original"]),
        ("continuation", False, ["original", "continuation"]),
        ("continuation", True, ["original"]),
    ],
)
def test_the_selected_branch_goes_as_far_as_the_fork(
    open_store, tmp_path, fork_point, drop_last, expected
):
    source = open_store()
    points = {}
    for content, turn, branch, parent in (
        ("original", 1, 1, []),
        ("sibling", 1, 2, []),
        ("continuation", 2, 1, [[1, 1]]),
    ):
        _, points[content] = source.append_event(
            "alice",
            "user_message",
            {"content": content},
            turn_index=turn,
            branch_id=branch,
            parent_branch_path=parent,
        )
    source.state["alice:branch_view"] = {"1": 1, "2": 1}
    child = perform_fork(
        source,
        str(tmp_path / "child.kohakutr"),
        at_event_id=points[fork_point],
        mutate=(lambda event: None) if drop_last else None,
    )
    with closing(child):
        events = child.get_events("alice")
        assert all(e["event_id"] <= points[fork_point] for e in events)
        view = load_persisted_branch_view(child, "alice")
        resolve_branch_view_strict(events, view)
        assert [
            message["content"]
            for message in replay_conversation(events, branch_view=view)
            if message["role"] == "user"
        ] == expected


def test_damaged_events_are_left_out(source, open_store, damage, tmp_path):
    source.events["alice:not-a-dict"] = ["junk"]
    source.events["alice:no-event-id"] = {"type": "x", "event_id": "oops"}
    source.close()
    damage(source.path, "events", "alice:e000001")
    source = open_store("src.kohakutr")
    child = perform_fork(source, str(tmp_path / "own.kohakutr"), at_event_id=3)
    with closing(child):
        assert _said(child) == ["one", "three"]


@pytest.mark.parametrize(
    ("change", "said", "name"),
    [
        (lambda event: {"content": "new"}, ["one", "two", "new"], "<lambda>"),
        (lambda event: None, ["one", "two"], "<lambda>"),
        (None, ["one", "two", "three"], None),
    ],
    ids=["other-words", "left-out", "as-it-was"],
)
def test_the_last_event_of_a_fork_may_be_changed(source, fork, change, said, name):
    child = fork(mutate=change)
    assert _said(child) == said
    last = child.get_events("alice")[-1]
    assert (last["event_id"], last["type"]) == (len(said), "user_message")
    assert child.meta["lineage"]["fork"]["fork_mutation"] == name
    assert _said(source) == ["one", "two", "three"]


# ── where it comes from ───────────────────────────────────────────


def test_original_and_forks_name_each_other(source, fork):
    source.meta["lineage"] = {"migration": "v1_to_v2"}
    source.meta["forked_children"] = "not-a-list"
    source.append_event("alice", "x", {}, turn_index=2)
    first, second = fork("first", at_event_id=4), fork("second", at_event_id=1)
    children = source.meta["forked_children"]
    assert [c["session_id"] for c in children] == [first.session_id, second.session_id]
    assert [c["path"] for c in children] == [first.path, second.path]
    for child, recorded, point, turn in (
        (first, children[0], 4, 2),
        (second, children[1], 1, None),
    ):
        meta = child.load_meta()
        lineage = meta["lineage"]
        assert lineage["migration"] == "v1_to_v2"
        assert lineage["fork"]["parent_session_id"] == "parent"
        for record in (lineage["fork"], recorded):
            assert (record["fork_point"], record["fork_turn"]) == (point, turn)
        assert meta["status"] == "paused"
        assert meta["conversation_id"] != source.meta["conversation_id"]
        assert "forked_children" not in meta


# ── what else comes along ─────────────────────────────────────────


def test_state_and_channels_come_along(source, fork):
    source.save_state("alice", scratchpad={"k": "v"}, turn_count=3)
    source.save_channel_message("ch", {"content": "hello world"})
    child = fork()
    assert child.load_scratchpad("alice") == {"k": "v"}
    assert child.load_turn_count("alice") == 3
    assert child.get_channel_messages("ch")[0]["content"] == "hello world"


def test_a_fork_has_the_notes_without_the_work_after_its_cut(source, fork):
    """Else a creature is told of steps still open for work its branch never saw."""
    end = source.append_event("alice", "text", {"content": "a"})[1]
    then = source.get_events("alice")[-1]["ts"]
    source.save_conversation("alice", [{"role": "user", "content": "one"}])
    files = [["a.py", 1, 1, then - 1.0], ["b.py", 2, 1, then + 1.0]]
    saved = {"version": 1, "code": {"k": "v"}, "recorded": True, "files": files}
    source.save_state("alice", notes=saved)
    cut = fork(at_event_id=end).load_note_entries("alice")
    assert cut == {**saved, "files": files[:1]}
    now = fork("now", at_event_id=end, moment=float("inf"))
    assert now.load_note_entries("alice") == saved


def test_a_fork_has_the_numbers_and_the_channel_only_up_to_its_cut(source, fork):
    """With those of the parent it would be compacted at once, and know what came later."""

    def used(agent, turn, prompt):
        usage = {"prompt_tokens": prompt, "completion_tokens": 1, "cost_usd": 0.5}
        source.append_event(agent, "token_usage", usage, turn_index=turn)
        source.save_turn_rollup(agent, turn, {"tokens_in": prompt})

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
    child = fork(at_event_id=cut)
    usage = child.load_token_usage("alice")
    assert usage["last_prompt_tokens"] == 0
    assert (usage["total_input_tokens"], usage["cost_usd"]) == (9000, 0.5)
    # Nothing of bob stays behind.
    assert child.load_token_usage("bob")["of"] == "bob"
    assert [row["turn_index"] for row in child.list_turn_rollups("alice")] == [1]
    assert len(child.list_turn_rollups("bob")) == 1
    told = [row["content"] for row in child.get_channel_messages("team")]
    assert told == ["early"]


def test_what_waited_to_be_read_later_at_the_cut_waits_in_the_fork(source, fork):
    """Fault: a message that came before the cut and was read after it was in the channel
    of the fork, and its creature never got it."""
    waiting = []

    def said(number):
        row = {"content": f"m{number}", "message_id": f"msg_{number}", "sender": "bob"}
        row["ts"] = 1.0 if number < 3 else time.time() + 60
        source.save_channel_message("team", row)
        about = {"id": f"p{number}", "text": f"m{number}", "sender": "bob"}
        about |= {"later": True, "channel": "team", "message_id": f"msg_{number}"}
        waiting.append(about)
        unread_mail.keep(source, "alice", waiting)

    said(1)
    said(2)
    cut = source.append_event("alice", "text", {"content": "a"}, turn_index=1)[1]
    # After the cut the first is read, and a third comes.
    read = {"content": "m1", "from": "bob", "later": True, "pending_id": "p1"}
    read |= {"channel": "team", "message_id": "msg_1"}
    source.append_event("alice", "inbound_message", read, turn_index=2)
    del waiting[0]
    said(3)
    left = unread_mail.left_unread(fork(at_event_id=cut), "alice")
    assert sorted(one["id"] for one in left) == ["p1", "p2"]


def test_a_fork_is_not_of_the_team_on_other_machines(source, fork):
    here = {"creature_id": "helper_1", "name": "helper", "generation": 1}
    helper = {**here, "parent_elsewhere": "lead"}
    plan = {"name": "plan", "creator_elsewhere": "lead"}
    source.meta["live_graph_manifest"] = {"creatures": [helper], "channels": [plan]}
    assert fork().meta["live_graph_manifest"] == {
        "creatures": [here],
        "channels": [{"name": "plan"}],
    }
    assert source.meta["live_graph_manifest"]["creatures"] == [helper]


def test_a_fork_has_no_drives(source, fork):
    """Two sessions would otherwise go on with the same one."""
    with closing(sqlite3.connect(source.path)) as db, db:
        db.execute("CREATE TABLE drives(drive_id TEXT)")
        db.execute("INSERT INTO drives VALUES('d1')")
    with closing(sqlite3.connect(fork().path)) as db:
        tables = db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'drive%'")
        assert tables.fetchall() == []


def test_what_the_file_says_of_itself_stays_with_the_original(source, fork):
    """A fork with these would be taken for the original, or for a part of its team."""
    of_the_original = {
        "converted_from": {"old.kohakutr": {}},
        "resume_successor": {"path": "next.kohakutr"},
        "started_by": "gems",
        "cluster_members": [{"node": "w1", "session_id": "s2"}],
        "heard_by": {"plan": ["w1"]},
    }
    source.meta.update({**of_the_original, "format_version": 3, "title": "kept"})
    meta = fork().load_meta()
    assert meta["title"] == "kept" and not of_the_original.keys() & meta.keys()
    assert meta["format_version"] == FORMAT_VERSION
    assert source.load_meta().items() >= of_the_original.items()


def test_what_exists_once_stays_with_the_original(source, fork):
    agent = SimpleNamespace(session_store=source)
    plugin = PluginContext("alice", _host_agent=agent, _plugin_name="p")
    for key in ("note", f"{NOT_IN_FORKS}desk"):
        plugin.set_state(key, "mine")
    source.state[f"{TYPED_PREFIX}1"] = {"content": "waits for its turn"}
    run_state.set_lifecycle(source, live=True)
    run_state.write_run(source, "alice", run_state.STARTED)
    source.state["alice:open_text"] = {"pieces": 1, "tail": "an answer"}
    source.state["alice:open_text:0"] = "half of "
    assert cut_off_texts(source) == ["alice"]
    agent.session_store = child = fork()
    assert plugin.get_state("note") == "mine"
    assert plugin.get_state(f"{NOT_IN_FORKS}desk") is None
    assert child.state.get(f"{TYPED_PREFIX}1") is None
    assert run_state.read_lifecycle(child) == {}
    assert run_state.read_run(child, "alice") is None
    assert cut_off_texts(child) == []
    assert child.state.get("alice:open_text:0") is None
    assert run_state.read_lifecycle(source)["live"] is True


def test_files_are_copied_but_never_over_others(source, fork, tmp_path):
    source.write_artifact("a.png", b"data")
    source.write_artifact("sub/b.png", b"nested")
    source.write_artifact("shared.png", b"of the original")
    folder = artifacts_dir_for(tmp_path / "child.kohakutr")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "shared.png").write_bytes(b"of the child")
    assert fork().artifacts_dir == folder
    source.write_artifact("a.png", b"changed later")
    assert (folder / "a.png").read_bytes() == b"data"
    assert (folder / "sub" / "b.png").read_bytes() == b"nested"
    assert (folder / "shared.png").read_bytes() == b"of the child"


def test_a_fork_has_no_creature_that_joined_after_its_cut(source, fork):
    """It would sit there without a past, and the outputs of the others lead to it."""

    def creature(name, parent=None, wired=()):
        config = {"name": name, "output_wiring": [{"to": to} for to in wired]}
        about = {"creature_id": f"{name}_1", "name": name, "config_snapshot": config}
        return {**about, "parent_creature_id": parent}

    source.meta["agents"] = ["alice", "quiet", "late"]
    source.meta["live_graph_manifest"] = {
        "creatures": [
            creature("alice", wired=("late_1", "late", "quiet")),
            creature("quiet", parent="late_1"),
            creature("late", parent="alice_1"),
        ],
        "channels": [
            {"name": "all", "creator": "alice_1"},
            {"name": "plans", "creator": "late_1"},
            {"name": "late", "direct": True},
        ],
        "listen": [["alice_1", "all"], ["late_1", "all"], ["alice_1", "plans"]],
        "send": [["alice_1", "late"]],
    }
    source.append_event("late", "activity:session_info", {})
    source.state["late:llm_profile"] = "m"
    # It was there before it said anything.
    source.append_event("quiet", "user_input", {"content": "b"}, turn_index=1)
    child = fork()
    graph = child.meta["live_graph_manifest"]
    alice, quiet = graph["creatures"]
    assert [alice["name"], quiet["name"]] == ["alice", "quiet"]
    assert alice["config_snapshot"]["output_wiring"] == [{"to": "quiet"}]
    assert quiet["parent_creature_id"] == "alice_1"
    assert [one["name"] for one in graph["channels"]] == ["all"]
    assert (graph["listen"], graph["send"]) == ([["alice_1", "all"]], [])
    assert child.load_meta()["agents"] == ["alice", "quiet"]
    assert child.state.get("late:llm_profile") is None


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


@pytest.mark.parametrize("clock", ["runs", "stands"])
def test_a_fork_has_the_team_of_its_moment(open_store, tmp_path, monkeypatch, clock):
    """Who, and which channel, was taken out after the cut would be lost for good."""
    if clock == "stands":
        monkeypatch.setattr(time, "time", lambda: 1_700_000_000.0)
    source = open_store("team.kohakutr")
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


def test_a_fork_says_who_an_older_session_does_not_know(open_store, tmp_path):
    """A team that is silently smaller than it was looks whole."""
    source = open_store("team.kohakutr")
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


@pytest.mark.parametrize("clock", ["runs", "stands"])
def test_a_fork_of_a_merged_session_is_apart_again(
    open_store, tmp_path, monkeypatch, clock
):
    """The creatures of the other session would sit in a team they were not in then."""
    if clock == "stands":
        monkeypatch.setattr(time, "time", lambda: 1_700_000_000.0)
    source = open_store("team.kohakutr")
    one, two = _graph(_member("ann"), graph_id="a"), _graph(
        _member("bob"), graph_id="b"
    )
    try:
        cut = source.append_event("ann", "text", {"content": "a"}, turn_index=1)[1]
        source.append_event("bob", "text", {"content": "b"}, turn_index=1)
        source.meta["merged_at"] = time.time()
        source.state[BEFORE_KEY] = {"graphs": [two, one], "since": 0.0}
        _become(source, _graph(_member("ann"), _member("bob"), graph_id="a"))
        last = source.append_event("ann", "text", {"content": "c"}, turn_index=2)[1]
        for at, team in ((cut, ["ann"]), (last, ["ann", "bob"])):
            child = perform_fork(
                source, str(tmp_path / f"{at}.kohakutr"), at_event_id=at
            )
            try:
                graph = child.meta["live_graph_manifest"]
                assert [one["name"] for one in graph["creatures"]] == team
                assert bool(child.get_events("bob")) == ("bob" in team)
            finally:
                child.close()
    finally:
        source.close()
