"""Which messages a resume restores, from the snapshot, its tail or the event log."""

import pytest
from kohakuvault import KVault

from tests.helpers.sessions.older_conversations import save_checkpoint, save_whole
from kohakuterrarium.session.conversation.chosen import persist_branch_view
from kohakuterrarium.session.resume.resume import inject_saved_state
from kohakuterrarium.session.store import SessionStore


def asked(text, turn=1, branch=1, above=()):
    return "user_message", {"content": text}, turn, branch, above


def answered(text, turn=1, branch=1, above=()):
    return "text_chunk", {"content": text, "chunk_seq": 0}, turn, branch, above


def record(store, *events):
    for kind, data, turn, branch, above in events:
        store.append_event(
            "alice",
            kind,
            dict(data),
            turn_index=turn,
            branch_id=branch,
            parent_branch_path=list(above),
        )


def user(text, turn=None, branch=1):
    message = {"role": "user", "content": text}
    if turn is not None:
        message["metadata"] = {"turn_index": turn, "branch_id": branch}
    return message


def save(store, snapshot, watermark=None, branch=None):
    if snapshot is not None:
        save_whole(store, "alice", snapshot)
    if watermark is not None:
        store.state["alice:snapshot_event_id"] = watermark
    if branch is not None:
        turn, number, above = branch
        store.state["alice:snapshot_branch"] = {
            "turn_index": turn,
            "branch_id": number,
            "parent_branch_path": above,
        }


@pytest.fixture
def resumed(store, bare_creature, monkeypatch):
    """Restore ``store`` into a creature, which reads its whole log once."""

    def resume(store=store, times=1):
        reads = []
        whole = SessionStore.get_events

        def counted(self, agent, since_event_id=None):
            reads.append(agent)
            return whole(self, agent, since_event_id)

        creature = bare_creature()
        with monkeypatch.context() as patched:
            patched.setattr(SessionStore, "get_events", counted)
            inject_saved_state(creature, store, "alice")
        assert reads == ["alice"] * times
        return creature

    return resume


TWO_BRANCHES = [
    asked("U1"),
    answered("R1"),
    asked("U2a", 2, 1, [(1, 1)]),
    asked("U2b", 2, 2, [(1, 1)]),
    answered("R2b", 2, 2, [(1, 1)]),
]


@pytest.mark.parametrize(
    "events, saved, shown",
    [
        pytest.param([], [[user("hi")]], ["hi"], id="no-log"),
        pytest.param([asked("q")], [None], ["q"], id="no-snapshot"),
        pytest.param([asked("q")], [[user("snap", 1)], 1], ["snap"], id="fresh"),
        pytest.param([asked("q")], [[user("snap", 1)]], ["snap"], id="no-watermark"),
        pytest.param(
            [asked("a"), asked("b", 2, 1, [(1, 1)])],
            [[user("summary", 1)], 1],
            ["summary", "b"],
            id="log-went-on",
        ),
        pytest.param(
            [asked("q")], [[user("snap", 1)], 0], ["snap", "q"], id="before-the-log"
        ),
        pytest.param(
            [asked("original"), asked("edited", 1, 2)],
            [[user("original")], 1],
            ["edited"],
            id="edited-since",
        ),
        pytest.param(
            [asked("on branch 2", 1, 2), asked("more", 2, 1, [(1, 2)])],
            [[user("summary", 1, 2)], 1],
            ["summary", "more"],
            id="went-on-in-a-later-branch",
        ),
        pytest.param(
            TWO_BRANCHES,
            [[user("U1"), user("U2a")], 5, (2, 1, [(1, 1)])],
            ["U1", "R1", "U2b", "R2b"],
            id="saved-on-a-sibling",
        ),
        pytest.param(
            [asked("U1"), asked("U2", 2, 1, [(1, 1)])],
            [[user("S1"), user("S2")], 2, (2, 1, [(1, 1)])],
            ["S1", "S2"],
            id="saved-on-this-branch",
        ),
    ],
)
def test_snapshot_and_log_make_one_conversation(store, resumed, events, saved, shown):
    record(store, *events)
    save(store, *saved)
    assert resumed().shown == shown


@pytest.mark.parametrize("damaged", [False, True])
def test_a_checkpoint_of_the_chosen_branch_is_used(store, resumed, damaged):
    record(store, asked("branch 1"), asked("branch 2", 1, 2))
    store.meta["format_version"] = 3
    messages = [user("branch 1", 1), {"role": "assistant", "content": "kept only here"}]
    save_checkpoint(
        store, "alice", messages, branch={"turn_index": 1, "branch_id": 1}, watermark=2
    )
    if damaged:
        key = "alice:branch_snapshots"
        store.state[key] = [{"path": "invalid"}, *store.state[key]]
    persist_branch_view(store, "alice", {1: 1})
    creature = resumed()
    assert creature.shown == ["branch 1", "kept only here"]
    assert creature.at == (1, 1, [])


@pytest.mark.parametrize(
    "records",
    [
        [],
        {"path": [[1, 1]]},
        [
            {
                "path": [[1, 1]],
                "watermark": 1,
                "messages": [{"role": "not-a-role", "content": "invalid"}],
                "compact_state": {"compact_count": 0, "last_compact_time": 0.0},
            }
        ],
    ],
    ids=["empty", "no-list", "bad-role"],
)
def test_without_a_usable_checkpoint_the_log_is_replayed(store, resumed, records):
    record(store, asked("question"))
    store.meta["format_version"] = 3
    store.state["alice:branch_snapshots"] = records
    assert resumed().shown == ["question"]


def test_a_conversation_that_was_emptied_stays_empty(store, resumed):
    record(store, ("plugin_hook_timing", {}, 1, 1, ()))
    save(store, [user("old", 1)], 1)
    # A checkpoint that lacks what one says cannot be used.
    store.messages["r:alice:000009"] = {
        "path": [[1, 1]],
        "at": 9,
        "held": True,
        "parts": [[user("old", 1)]],
        "count": 1,
    }
    # An empty conversation is looked up in the log once more.
    assert resumed(times=2).shown == []


@pytest.mark.parametrize("why", ["compacted-since", "newer-than-the-log"])
def test_a_refused_checkpoint_does_not_come_back_as_the_snapshot(store, resumed, why):
    record(store, asked("raw user"), answered("raw answer"))
    save_checkpoint(
        store,
        "alice",
        [user("saved user", 1), {"role": "assistant", "content": "saved answer"}],
        branch={"turn_index": 1, "branch_id": 1},
        watermark=2 if why == "compacted-since" else 999,
    )
    expected = ["raw user", "raw answer"]
    if why == "compacted-since":
        summary = {
            "summary": "new summary",
            "round": 1,
            "replaced_from_event_id": 1,
            "replaced_to_event_id": 2,
            "compact_path": [[1, 1]],
            "compact_source_path": [[1, 1]],
        }
        record(store, ("compact_complete", summary, 1, 1, ()))
        expected = ["[Previous context summary (compact round 1)]\n\nnew summary"]
    assert resumed().shown == expected


def test_tool_results_after_the_snapshot_keep_their_calls(store, resumed):
    call = {"name": "grep", "call_id": "grep_1", "args": {}}
    result = {"name": "grep", "call_id": "grep_1", "output": "hit"}
    record(
        store,
        asked("q"),
        ("tool_call", call, 1, 1, ()),
        ("tool_result", result, 1, 1, ()),
    )
    whole = resumed().messages
    save(store, [user("q", 1)], 1)
    after_snapshot = resumed().messages
    for messages in (whole, after_snapshot):
        assert [m["role"] for m in messages] == ["user", "assistant", "tool"]
        assert messages[1]["tool_calls"][0]["id"] == messages[2]["tool_call_id"]
        assert messages[2]["content"] == "hit"


@pytest.mark.parametrize("counter", ["lags", "absent"])
def test_what_follows_the_snapshot_is_kept_whatever_the_event_counter_says(
    tmp_path, resumed, counter
):
    path = tmp_path / "counter.kohakutr"
    store = SessionStore(path)
    record(store, asked("kept"))
    save(store, [user("snap", 1)], 1)
    record(store, asked("said last", 2, 1, [(1, 1)]))
    store.close()
    state = KVault(str(path), table="state")
    try:
        if counter == "lags":
            state.put_many(
                [("counters:max_event_id", 1), ("counters:exact_event_id", 1)]
            )
        else:
            state.delete("counters:max_event_id")
    finally:
        state.close()
    reopened = SessionStore(path)
    try:
        assert reopened.max_event_id("alice") == 2
        assert resumed(reopened).shown == ["snap", "said last"]
    finally:
        reopened.close(update_status=False)


@pytest.mark.parametrize(
    "events, at",
    [
        ([asked("a"), asked("b", 1, 2)], (1, 2, [])),
        (
            [
                ("user_input_injected", {}, 0, 0, ()),
                asked("a"),
                asked("b", 2, 1, [(1, 1)]),
                asked("c", 3, 1, [(1, 1), (2, 1)]),
                ("turn_token_usage", {}, 0, 0, ()),
            ],
            (3, 1, [(1, 1), (2, 1)]),
        ),
        ([asked("a"), asked("a2", 1, 2), asked("b", 2, 1, [(1, 1)])], (1, 2, [])),
    ],
    ids=["newest-branch", "turn-zero-is-no-turn", "a-later-turn-of-an-older-branch"],
)
def test_the_next_turn_follows_the_newest_branch(store, resumed, events, at):
    record(store, *events)
    assert resumed().at == at


THREE_TURNS = [
    asked("U1"),
    asked("U2", 2, 1, [(1, 1)]),
    asked("U3", 3, 1, [(1, 1), (2, 1)]),
]
SUMMARY = {"role": "assistant", "content": "[Previous context summary]"}


@pytest.mark.parametrize(
    "saved, watermark, turns",
    [
        ([user("summary"), SUMMARY, user("U3")], 3, {"summary": 2, "U3": 3}),
        ([user("summary"), SUMMARY, user("U3")], None, {"summary": 2, "U3": 3}),
        ([user("U1"), user("U2")], 2, {"U1": 1, "U2": 2, "U3": 3}),
        (
            [user(text) for text in "abcd"],
            None,
            {"a": 1, "b": 2, "c": 3, "d": None},
        ),
    ],
    ids=["newest-turns", "no-watermark", "with-a-tail", "more-than-the-log-has"],
)
def test_an_older_snapshot_learns_the_turns_of_its_messages(
    store, resumed, saved, watermark, turns
):
    record(store, *THREE_TURNS)
    save(store, saved, watermark)
    found = {
        m["content"]: m.get("metadata", {}).get("turn_index")
        for m in resumed().messages
        if m["role"] == "user"
    }
    assert found == turns
