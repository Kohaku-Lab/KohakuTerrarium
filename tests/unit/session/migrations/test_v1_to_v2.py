"""What a session of format 1 becomes in format 2."""

import sqlite3
from contextlib import closing

import pytest

from kohakuterrarium.session.history.raw import (
    UserMessageSelector,
    select_raw_history_prefix,
)
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.migrations.v1_to_v2 import migrate
from kohakuterrarium.session.store import SessionStore

ASKED = {"type": "user_input", "content": "q"}
CALL = {"type": "tool_call", "call_id": "c1", "name": "bash", "args": {"cmd": "ls"}}


class Conversion:
    """A session of format 1 that a test fills, and what is made of it."""

    def __init__(self, folder):
        self.path = folder / "s.kohakutr"
        self.target = folder / "s.kohakutr.v2"
        self.stores = []
        self.source = self.open(self.path)
        self.source.init_meta("sess", "terrarium", "/p", "/w", ["alice"])
        self.source.meta["format_version"] = 1

    def open(self, path):
        self.stores.append(SessionStore(path))
        return self.stores[-1]

    def close(self):
        while self.stores:
            self.stores.pop().close(update_status=False)

    def add(self, *events, agent="alice"):
        for event in events:
            data = {key: value for key, value in event.items() if key != "type"}
            self.source.append_event(agent, event["type"], data)

    def run(self):
        self.close()
        migrate(str(self.path), str(self.target))
        return self.open(self.target)


@pytest.fixture
def v1(tmp_path):
    conversion = Conversion(tmp_path)
    yield conversion
    conversion.close()


def seen(events, *expected):
    """The fields of ``events`` that ``expected`` names, with their turn."""
    assert [event["type"] for event in events] == [kind for kind, *_ in expected]
    for event, (kind, turn, fields) in zip(events, expected):
        assert event["turn_index"] == turn, kind
        assert {key: event.get(key) for key in fields} == fields


def calls(arguments, content=""):
    function = {"name": "bash", "arguments": arguments}
    call = {"id": "c1", "type": "function", "function": function}
    return {"tool_calls": [call], "content": content}


def test_a_turn_keeps_its_text_calls_and_results_in_order(v1):
    result = {"type": "tool_result", "name": "bash", "output": "x"}
    v1.add(ASKED, {"type": "text", "content": "let me "})
    v1.add({"type": "text", "content": "look"}, CALL, result | {"job_id": "c1"})
    v1.add({"type": "text", "content": "done"}, ASKED | {"content": "again"}, CALL)
    store = v1.run()
    events = store.get_events("alice")
    seen(
        events,
        ("user_input", 1, {"content": "q"}),
        ("user_message", 1, {"content": "q"}),
        ("text_chunk", 1, {"content": "let me ", "chunk_seq": 0}),
        ("text_chunk", 1, {"content": "look", "chunk_seq": 1}),
        ("assistant_tool_calls", 1, calls('{"cmd": "ls"}', "let me look")),
        ("tool_result", 1, {"name": "bash", "call_id": "c1", "output": "x"}),
        ("text_chunk", 1, {"content": "done", "chunk_seq": 2}),
        ("user_input", 2, {"content": "again"}),
        ("user_message", 2, {"content": "again"}),
        ("assistant_tool_calls", 2, calls('{"cmd": "ls"}')),
    )
    assert store.state["alice:snapshot_event_id"] == events[-1]["event_id"]
    assert store.meta["format_version"] == 2
    assert store.meta["lineage"]["migration"]["source_version"] == 1


@pytest.mark.parametrize(
    "later, kind",
    [
        (ASKED, "user_input"),
        ({"type": "text", "content": "after"}, "text_chunk"),
        ({"type": "compact_complete", "summary": "s"}, "compact_replace"),
    ],
    ids=["question", "text", "summary"],
)
def test_a_call_without_result_comes_before_what_followed_it(v1, later, kind):
    v1.add(CALL, later)
    kinds = [event["type"] for event in v1.run().get_events("alice")]
    assert kinds[:2] == ["assistant_tool_calls", kind]


@pytest.mark.parametrize(
    "args, arguments",
    [('{"x":1}', '{"x":1}'), (None, "{}"), ({"a": 1}, '{"a": 1}'), ({"a": b"x"}, "{}")],
    ids=["text", "none", "dict", "bytes"],
)
def test_the_arguments_of_a_call_are_json(v1, args, arguments):
    v1.add(CALL | {"args": args})
    [event] = v1.run().get_events("alice")
    assert event["tool_calls"][0]["function"]["arguments"] == arguments


def test_a_summary_replaces_the_range_it_had(v1):
    summary = {"type": "compact_complete", "summary": "so far", "round": 3}
    v1.add(summary | {"replaced_from_event_id": 1, "replaced_to_event_id": 5})
    seen(
        v1.run().get_events("alice"),
        (
            "compact_replace",
            1,
            {
                "summary_text": "so far",
                "replaced_from_event_id": 1,
                "replaced_to_event_id": 5,
                "round": 3,
            },
        ),
        ("compact_complete", 1, {"summary": "so far", "round": 3}),
    )


@pytest.mark.parametrize(
    "event",
    [
        {"type": "trigger_fired", "channel": "c"},
        {"type": "token_usage", "tokens_in": 10},
        {"type": "processing_start"},
        {"type": "subagent_call", "name": "explore", "job_id": "j1"},
        {"type": "subagent_result", "name": "explore", "output": "done"},
        {"type": "compact_start", "round": 2},
        {"type": "context_cleared"},
        {"type": "of_a_plugin", "data": [1]},
    ],
    ids=lambda event: event["type"],
)
def test_other_events_stay_as_they_are(v1, event):
    v1.add(event)
    [kept] = v1.run().get_events("alice")
    assert {key: kept[key] for key in event} == event


def test_a_session_with_a_snapshot_only_gets_its_events_from_it(v1):
    tool_calls = [{"id": "c1", "function": {"name": "bash", "arguments": "{}"}}]
    messages = [
        {"role": "system", "content": "be nice"},
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "calling", "tool_calls": tool_calls},
        {"role": "tool", "name": "bash", "tool_call_id": "c1", "content": "out"},
        {"role": "assistant", "content": ""},
        {"role": "unknown", "content": "?"},
        {"role": "user", "content": "q2"},
    ]
    v1.source.save_conversation("alice", messages)
    store = v1.run()
    called = {"tool_calls": tool_calls, "content": "calling"}
    events = store.get_events("alice")
    seen(
        # The system prompt stands before the events in any case, and here in them too.
        events[1:],
        ("system_prompt_set", 1, {"content": "be nice"}),
        ("user_message", 1, {"content": "q1"}),
        ("text_chunk", 1, {"content": "calling"}),
        ("assistant_tool_calls", 1, called),
        ("tool_result", 1, {"name": "bash", "call_id": "c1", "output": "out"}),
        ("text_chunk", 1, {"content": ""}),
        ("user_message", 2, {"content": "q2"}),
    )
    seen(events[:1], ("system_prompt_set", 1, {"content": "be nice"}))
    assert store.load_conversation("alice") == messages


def test_everything_beside_the_events_comes_along(v1):
    v1.add(ASKED)
    v1.add(ASKED | {"content": "of bob"}, agent="bob")
    v1.source.save_state("alice", scratchpad={"k": "v"}, turn_count=2)
    v1.source.write_artifact("a.png", b"DATA")
    tables = ("channels", "subagents", "jobs")
    for table in tables:
        getattr(v1.source, table)["row"] = {"of": table}
    store = v1.run()
    assert store.load_scratchpad("alice") == {"k": "v"}
    assert store.load_turn_count("alice") == 2
    assert [getattr(store, table)["row"]["of"] for table in tables] == list(tables)
    # One that the metadata does not name has its events too, and each only once.
    for name, content in (("alice", "q"), ("bob", "of bob")):
        assert [e["content"] for e in store.get_events(name)] == [content] * 2
    copied = v1.path.with_name("s.kohakutr.artifacts") / "a.png"
    assert copied.read_bytes() == b"DATA"


@pytest.mark.parametrize("table, key", [("state", "bad"), ("meta", "bad")])
def test_a_damaged_row_costs_only_itself(v1, table, key):
    v1.add(ASKED)
    for name in ("bad", "good"):
        getattr(v1.source, table)[name] = {"v": "text " * 20}
    v1.close()
    with closing(sqlite3.connect(v1.path)) as db, db:
        db.execute(
            f"UPDATE {table} SET value = substr(value, 1, 20)"
            " WHERE CAST(key AS TEXT) = 'bad'"
        )
        assert db.execute("SELECT changes()").fetchone() == (1,)
    store = v1.run()
    kept = getattr(store, table)
    assert kept["good"] == {"v": "text " * 20} and "bad" not in kept
    assert store.get_events("alice")


def test_neither_a_missing_source_nor_an_existing_target(tmp_path):
    source, target = tmp_path / "s.kohakutr", tmp_path / "s.kohakutr.v2"
    with pytest.raises(FileNotFoundError):
        migrate(str(source), str(target))
    source.touch()
    target.write_bytes(b"mine")
    with pytest.raises(FileExistsError):
        migrate(str(source), str(target))
    assert target.read_bytes() == b"mine"


NEW = {"turn_index": 2, "branch_id": 1}


def _mixed(source, legacy, structured):
    source.append_event(legacy, "user_input", {"content": "old user"})
    source.append_event(legacy, "text", {"content": "old answer"})
    source.append_event(structured, "user_message", {"content": "new user"}, **NEW)


def _beside_a_snapshot(source):
    source.append_event("alice", "user_message", {"content": "new user"}, **NEW)
    source.save_conversation("bob", [{"role": "user", "content": "snapshot"}])


def _bad_id(source, event_id):
    source.append_event("alice", "user_message", {"content": "first"}, **NEW)
    # Past the writer, which would give it an id of its own.
    row = {"type": "user_message", "content": "second", "event_id": event_id, **NEW}
    source.events["bob:e000002"] = row


@pytest.mark.parametrize(
    "fill, error",
    [
        (lambda s: _mixed(s, "alice", "alice"), "mixed.*history"),
        (lambda s: _mixed(s, "alice", "bob"), "mixed.*history"),
        (lambda s: _mixed(s, "bob", "alice"), "mixed.*history"),
        (_beside_a_snapshot, "mixed.*history"),
        (lambda s: _bad_id(s, 1), "event IDs"),
        (lambda s: _bad_id(s, 0), "event IDs"),
        (lambda s: _bad_id(s, True), "event IDs"),
    ],
    ids=["one", "old-new", "new-old", "snapshot", "id-twice", "id-0", "id-true"],
)
def test_what_cannot_be_converted_safely_is_left_alone(v1, fill, error):
    v1.source.meta["agents"] = ["alice", "bob"]
    fill(v1.source)
    before = {name: v1.source.get_events(name) for name in ("alice", "bob")}
    with pytest.raises(ValueError, match=error):
        v1.run()
    assert not v1.target.exists()
    source = v1.open(v1.path)
    assert {name: source.get_events(name) for name in before} == before


@pytest.mark.parametrize("version", [None, 1])
def test_history_that_has_branches_already_stays_as_it_is(v1, version):
    source = v1.source
    if version is None:
        del source.meta["format_version"]
    first, second, later = ((1, 1), []), ((1, 2), []), ((2, 1), [(1, 2)])
    names = ("alice", "bob")
    for name in names:
        for (turn, parents), kind, data in (
            (first, "user_input", {"content": "first"}),
            (first, "user_message", {"content": "first"}),
            (first, "text_chunk", {"content": "answer", "chunk_seq": 0}),
            (second, "user_input", {"content": "alternate"}),
            (second, "user_message", {"content": "alternate"}),
            (later, "user_message", {"content": "follow up"}),
        ):
            source.append_event(
                name,
                kind,
                data,
                turn_index=turn[0],
                branch_id=turn[1],
                parent_branch_path=parents,
            )
        alternate = source.get_events(name)[4]["event_id"]
        source.append_event(
            name,
            "compact_replace",
            {
                "summary_text": "alternate summary",
                "replaced_from_event_id": alternate,
                "replaced_to_event_id": alternate,
                "compact_path": [[1, 2]],
            },
            turn_index=2,
            branch_id=1,
            parent_branch_path=[(1, 2)],
        )
        source.save_conversation(name, [{"role": "system", "content": "rules"}])
        source.state[f"{name}:snapshot_event_id"] = source.max_event_id(name)
    original = {name: source.get_events(name) for name in names}

    migrated = v1.run()
    for name, expected in original.items():
        actual = migrated.get_events(name)
        assert actual == expected
        target = expected[-2]
        selector = UserMessageSelector(
            target["event_id"], target["turn_index"], target["branch_id"]
        )
        prefix = select_raw_history_prefix(actual, selector=selector)
        assert prefix.target["content"] == "follow up"
        assert prefix.branch_view == {1: 2, 2: 1}
        assert replay_conversation(actual, branch_view=prefix.branch_view) == [
            {"role": "assistant", "content": "alternate summary"},
            {"role": "user", "content": "follow up"},
        ]
        [message] = migrated.load_conversation(name)
        assert message["content"] == "rules"
        mark = migrated.state[f"{name}:snapshot_event_id"]
        assert mark == expected[-1]["event_id"]
    ids = [event["event_id"] for events in original.values() for event in events]
    assert len(ids) == len(set(ids))
    _, new_id = migrated.append_event("alice", "processing_end", {})
    assert new_id > max(ids)
