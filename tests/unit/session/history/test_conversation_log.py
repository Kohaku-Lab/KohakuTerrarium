"""The event log read as a conversation."""

import pytest

from kohakuterrarium.core.memory.model import CHANGED_EVENT
from kohakuterrarium.session.history.conversation_log import (
    conversation_records,
    main_argument,
    read_conversation,
)
from kohakuterrarium.session.history.raw import append_user_event_pair
from kohakuterrarium.session.pearls.record import EVENT_TYPE, deletion_of, new_version


class Log:
    """Builds events of one creature the way its session records them."""

    def __init__(self):
        self.events = []

    def add(self, kind, turn=1, branch=1, path=(), **data):
        event_id = len(self.events) + 1
        self.events.append(
            {
                "type": kind,
                "event_id": event_id,
                "ts": 100.0 + event_id,
                "turn_index": turn,
                "branch_id": branch,
                "parent_branch_path": [list(pair) for pair in path],
                **data,
            }
        )
        return event_id

    def reply(self, text, calls=(), **where):
        """A streamed round with its complete message at the end."""
        start = self.add("assistant_round_start", **where)
        self.add("text_chunk", content=text, **where)
        message = {"role": "assistant", "content": text}
        if calls:
            message["tool_calls"] = [{"id": call} for call in calls]
        self.add(
            "assistant_message", round_start_event_id=start, message=message, **where
        )
        return start

    def ask(self, text, **data):
        self.add("user_input", content=text, **data)
        return self.add("user_message", content=text, **data)

    def read(self, view=None):
        return conversation_records(self.events, view)


def _said(records):
    return [(r.sender, r.text) for r in records if r.kind == "message"]


def test_a_turn_has_its_messages_and_calls_but_no_tool_output():
    log = Log()
    asked = log.ask("fix the build", source="web")
    log.reply("Looking.", calls=["c1"])
    log.add("tool_call", name="bash", call_id="c1", args={"command": "make"})
    log.add("tool_result", name="bash", call_id="c1", output="SECRET", exit_code=2)
    log.add("subagent_call", name="explore", job_id="j1", task="find it")
    log.add("subagent_result", name="explore", job_id="j1", output="SECRET")
    log.reply("Done.")

    records = log.read()

    assert [(r.kind, r.sender, r.name, r.text, r.ok) for r in records] == [
        ("message", "user", "", "fix the build", True),
        ("message", "creature", "", "Looking.", True),
        ("tool", "creature", "bash", "make", False),
        ("tool", "creature", "explore", "find it", True),
        ("message", "creature", "", "Done.", True),
    ]
    assert records[0].event_id == asked
    assert (records[0].time, records[0].turn) == (100.0 + asked, 1)
    assert [r.event_id for r in records] == sorted(r.event_id for r in records)
    assert "SECRET" not in repr(records)
    assert all(r.visible for r in records)


@pytest.mark.parametrize("prose", ["Looking.\n", ""])
def test_calls_written_into_a_reply_are_not_part_of_its_text(prose):
    log = Log()
    log.ask("read it")
    start = log.add("assistant_round_start")
    if prose:
        log.add("text_chunk", content=prose)
    log.add("tool_call", name="read", call_id="c1", args={"path": "a.txt"})
    message = {"role": "assistant", "content": f"{prose}[/read]@@path=a.txt\n[read/]"}
    log.add("assistant_message", round_start_event_id=start, message=message)
    log.add("tool_result", name="read", call_id="c1", output="x", exit_code=1)

    records = log.read()

    said = [("message", prose)] if prose else []
    assert [(r.kind, r.text) for r in records[1:]] == [*said, ("tool", "a.txt")]
    assert records[-1].ok is False


@pytest.mark.parametrize(
    ("recorded", "source"),
    [
        ({"source": "web"}, "chat"),
        ({"source": "chat"}, "chat"),
        ({"source": "tui"}, "cli"),
        ({"source": "mcp_feedback"}, "mcp"),
        ({"source": "programmatic"}, "programmatic"),
        ({"source": "discord"}, "discord"),
        ({}, "unknown"),
    ],
)
def test_a_user_message_says_where_it_came_in(recorded, source):
    log = Log()
    log.ask("hello", **recorded)
    log.add("user_input_injected", content="and this", **recorded)

    assert [(r.sender, r.source) for r in log.read()] == [("user", source)] * 2


def test_an_interrupted_reply_is_one_message_of_what_was_streamed():
    log = Log()
    log.ask("go")
    log.add("assistant_round_start")
    log.add("text_chunk", content="half a ", chunk_seq=0)
    first = log.events[-1]["event_id"]
    log.add("text_chunk", content="sentence", chunk_seq=1)
    log.add("processing_error", error="stopped")
    log.ask("again", turn=2, path=[(1, 1)])

    records = log.read()

    assert _said(records)[1] == ("creature", "half a sentence")
    assert records[1].event_id == first


def test_only_the_asked_branch_is_read():
    log = Log()
    log.ask("question")
    log.reply("first answer")
    log.ask("question", branch=2)
    log.reply("second answer", branch=2)

    assert _said(log.read())[-1] == ("creature", "second answer")
    assert _said(log.read({1: 1})) == [
        ("user", "question"),
        ("creature", "first answer"),
    ]


def test_what_a_compaction_or_a_clear_took_away_is_not_visible():
    log = Log()
    first = log.ask("old")
    last = log.reply("old answer") + 2
    log.ask("kept", turn=2, path=[(1, 1)])
    log.add(
        "compact_replace",
        turn=2,
        path=[(1, 1)],
        round=1,
        summary="PRIVATE SUMMARY",
        replaced_from_event_id=first - 1,
        replaced_to_event_id=last,
    )

    records = log.read()

    assert [(r.kind, r.text, r.visible) for r in records] == [
        ("message", "old", False),
        ("message", "old answer", False),
        ("message", "kept", True),
        ("compaction", "", True),
    ]

    log.add("context_cleared", turn=2, path=[(1, 1)], messages_cleared=3)
    log.ask("fresh", turn=3, path=[(1, 1), (2, 1)])
    assert [r.text for r in log.read() if r.visible] == ["fresh"]


def test_slips_and_memory_changes_keep_what_they_are_about():
    log = Log()
    log.ask("hi")
    log.add("slip", slip_id="s", slip_text="you said x", source="p", key="r-0001")
    log.add(CHANGED_EVENT, note="plan", text="do it", by="creature", action="write")
    kept = {"note": "plan", "by": "creature:ada", "where": "kept"}
    log.add(CHANGED_EVENT, text="for later", action="write", **kept)
    log.add(CHANGED_EVENT, note="plan", text=None, by="user", where="session")

    records = log.read()[1:]
    assert [r.source for r in records] == ["p", "session", "kept", "session"]
    assert [(r.kind, r.sender, r.name, r.text) for r in records] == [
        ("slip", "", "r-0001", "you said x"),
        ("memory", "creature", "plan", "do it"),
        ("memory", "creature:ada", "plan", "for later"),
        ("memory", "user", "plan", ""),
    ]


LONG = "Please review the parser. " * 40


def notice(sender, text, turn=1):
    """The shortened line that tells of a message of another creature."""
    return "activity:wire_inbound", {
        "from": sender,
        "content_preview": text,
        "turn": turn,
    }


def heard(sender, text, turn=1, **data):
    """The message as the creature read it."""
    return "inbound_message", {"from": sender, "content": text, "turn": turn, **data}


def news(text, shown=None):
    """A message on a channel: its line, and an input that does not say so."""
    fired = {"channel": "news", "sender": "ann", "content": shown or text}
    return ("trigger_fired", fired), (
        "user_input_injected",
        {"content": f"[news] ann: {text}"},
    )


BROKE, FIXED = news("it broke"), news("fixed")
LONG_NEWS = news(LONG, shown=LONG[:2000])
WIRED = {"event_type": "creature_output"}


@pytest.mark.parametrize(
    ("rows", "said"),
    [
        pytest.param(
            [notice("bob", LONG[:239] + "…\nqueued")],
            [("bob", LONG[:239] + "…\nqueued")],
            id="only-the-line",
        ),
        pytest.param(
            [
                notice("bob", LONG[:239] + "…\nqueued"),
                heard("bob", f"[direct from bob] {LONG}"),
            ],
            [("bob", f"[direct from bob] {LONG}")],
            id="the-line-then-the-message",
        ),
        pytest.param(
            [(LONG_NEWS[1][0], {**LONG_NEWS[1][1], "source": "trigger"}), LONG_NEWS[0]],
            [("ann", f"[news] ann: {LONG}")],
            id="the-message-then-the-line",
        ),
        pytest.param(
            [
                notice("ann", "done"),
                notice("bob", "done"),
                heard("ann", "ann: done"),
                heard("bob", "bob: done"),
            ],
            [("ann", "ann: done"), ("bob", "bob: done")],
            id="equal-words-of-two",
        ),
        pytest.param(
            [
                notice("bob", LONG),
                notice("ann", "other"),
                heard("bob", "Bob is done, look at the file.", **WIRED),
            ],
            [("bob", "Bob is done, look at the file."), ("ann", "other")],
            id="wired-with-other-words",
        ),
        pytest.param(
            [
                notice("bob", "old"),
                ("user_message", {"content": "again", "turn": 2}),
                ("user_message", {"content": "and again", "turn": 3}),
                heard("bob", "new", turn=3, **WIRED),
            ],
            [("bob", "old"), ("user", "again"), ("user", "and again"), ("bob", "new")],
            id="an-older-line-stays",
        ),
        pytest.param(
            [
                heard("", "Check the queue", event_type="timer"),
                ("trigger_fired", {"trigger_id": "t", "content": "", "sender": ""}),
            ],
            [("", "Check the queue")],
            id="a-timer",
        ),
        pytest.param(
            [
                *BROKE,
                ("user_input_injected", {"content": "it broke for me too"}),
                *reversed(FIXED),
            ],
            [
                ("ann", "[news] ann: it broke"),
                ("user", "it broke for me too"),
                ("ann", "[news] ann: fixed"),
            ],
            id="without-sources",
        ),
    ],
)
def test_a_message_of_another_is_shown_once_as_it_was_read(rows, said):
    log = Log()
    log.ask("hi")
    for kind, data in rows:
        path = [(turn, 1) for turn in range(1, data.get("turn", 1))]
        log.add(kind, **{"path": path, **data})

    records = log.read()[1:]
    assert _said(records) == said
    assert all(r.source == "" for r in records if r.sender != "user")


@pytest.mark.parametrize(
    ("args", "text"),
    [
        ({"path": "src", "pattern": "def "}, "def "),
        ({"content": "x", "path": "a.py"}, "a.py"),
        ({"to": "bob", "message": "hi"}, "hi"),
        ({"count": 3, "label": "z"}, "z"),
        ({"count": 3}, '{"count": 3}'),
        ({}, ""),
        (None, ""),
        ("raw", "raw"),
    ],
)
def test_the_main_argument_of_a_call(args, text):
    assert main_argument(args) == text


def test_a_session_file_from_before_sources_reads_as_unknown(store):
    where = {"turn_index": 1, "branch_id": 1}
    for kind in ("user_input", "user_message", "user_input_injected"):
        store.append_event("alice", kind, {"content": "hi"}, **where)
    store.append_event("bob", "user_message", {"content": "of bob"}, **where)
    records = read_conversation(store, "alice")
    assert [(r.sender, r.source) for r in records] == [("user", "unknown")] * 2
    assert read_conversation(store, "nobody") == []

    # An edit of an old message does not invent where it came from.
    payload = {"content": "edited"}
    append_user_event_pair(store, "alice", payload, 1, 2, [], replaces=(1, 1))
    edited = read_conversation(store, "alice")
    assert [(r.text, r.source) for r in edited] == [("edited", "unknown")]


def test_a_message_names_who_else_wrote_it():
    log = Log()
    log.ask("plan the pier", written_by="Mei")
    log.ask("go on", turn=2, path=[(1, 1)])

    assert [(r.sender, r.written_by) for r in log.read()] == [
        ("user", "Mei"),
        ("user", ""),
    ]


def test_a_call_has_the_versions_of_pearls_it_made(store):
    where = {"turn_index": 1, "branch_id": 1}

    def call(job, agent="alice"):
        store.append_event(
            agent, "tool_call", {"name": "canvas", "call_id": job, "args": {}}, **where
        )

    def version(pearl, file, job, agent="alice", **more):
        made = new_version(
            pearl, "doc", pearl.title(), file, media_type="", job_id=job, **more
        )
        store.append_event(agent, EVENT_TYPE, made, **where)

    store.append_event("alice", "user_message", {"content": "make them"}, **where)
    for job in ("one", "two", "three", "four"):
        call(job)
    version("plan", "a.md", "one")
    version("list", "b.md", "one")
    version("plan", "c.md", "two")
    version("gone", "d.md", "three")
    store.append_event(
        "alice", EVENT_TYPE, deletion_of("gone", "doc", "Gone", ["d.md"]), **where
    )
    # A pearl of bob that alice changed, and one the user changed by hand.
    version("chart", "e.md", "bobs", agent="bob")
    version("chart", "f.md", "four", agent="bob", by="alice")
    version("plan", "g.md", "", made_by="user")

    made = {
        r.name + str(at): [(p.pearl_id, p.number, p.title) for p in r.pearls]
        for at, r in enumerate(read_conversation(store, "alice"))
        if r.kind == "tool"
    }
    assert list(made.values()) == [
        [("plan", 1, "Plan"), ("list", 1, "List")],
        [("plan", 2, "Plan")],
        [],
        [("chart", 2, "Chart")],
    ]
