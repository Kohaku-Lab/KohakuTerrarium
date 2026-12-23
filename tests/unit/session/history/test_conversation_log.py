"""The event log read as a conversation."""

import pytest

from kohakuterrarium.core.memory.model import CHANGED_EVENT
from kohakuterrarium.session.history.conversation_log import (
    conversation_records,
    main_argument,
    read_conversation,
)
from kohakuterrarium.session.history.raw import append_user_event_pair
from kohakuterrarium.session.store import SessionStore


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


class TestMessagesOfOthers:
    def test_a_shortened_notice_stands_until_the_full_text_is_recorded(self):
        log = Log()
        log.ask("hi")
        notice = {"from": "bob", "content_preview": LONG[:239] + "…\nqueued"}
        log.add("activity:wire_inbound", **notice)
        assert _said(log.read())[1][0] == "bob"
        assert len(log.read()[1].text) < 300

        log.add(
            "inbound_message", content=f"[direct from bob] {LONG}", **{"from": "bob"}
        )
        assert _said(log.read())[1:] == [("bob", f"[direct from bob] {LONG}")]

    def test_the_full_text_may_come_before_the_notice(self):
        log = Log()
        log.ask("hi")
        log.add("user_input_injected", content=f"[news] ann: {LONG}", source="trigger")
        log.add("trigger_fired", channel="news", sender="ann", content=LONG[:2000])

        records = log.read()

        assert _said(records)[1:] == [("ann", f"[news] ann: {LONG}")]
        assert records[1].source == ""

    def test_equal_words_of_two_creatures_are_two_messages(self):
        log = Log()
        log.ask("hi")
        for name in ("ann", "bob"):
            log.add("activity:wire_inbound", content_preview="done", **{"from": name})
        for name in ("ann", "bob"):
            log.add("inbound_message", content=f"{name}: done", **{"from": name})

        assert _said(log.read())[1:] == [("ann", "ann: done"), ("bob", "bob: done")]

    def test_a_notice_of_what_the_creature_never_read_goes(self):
        log = Log()
        log.ask("hi")
        log.add("activity:wire_inbound", content_preview=LONG, **{"from": "bob"})
        log.add("activity:wire_inbound", content_preview="other", **{"from": "ann"})
        log.add(
            "inbound_message",
            content="Bob is done, look at the file.",
            event_type="creature_output",
            **{"from": "bob"},
        )

        assert _said(log.read())[1:] == [
            ("bob", "Bob is done, look at the file."),
            ("ann", "other"),
        ]

    def test_an_older_notice_without_full_text_stays(self):
        log = Log()
        log.ask("hi")
        log.add("activity:wire_inbound", content_preview="old", **{"from": "bob"})
        log.ask("again", turn=2, path=((1, 1),))
        log.ask("and again", turn=3, path=((1, 1), (2, 1)))
        log.add(
            "inbound_message",
            content="new",
            event_type="creature_output",
            turn=3,
            path=((1, 1), (2, 1)),
            **{"from": "bob"},
        )

        assert ("bob", "old") in _said(log.read())
        assert ("bob", "new") in _said(log.read())

    def test_a_timer_has_no_sender(self):
        log = Log()
        log.ask("hi")
        log.add("inbound_message", content="Check the queue", event_type="timer")
        log.add("trigger_fired", trigger_id="t", content="", sender="")

        assert _said(log.read())[1:] == [("", "Check the queue")]

    def test_sessions_without_sources_tell_channel_text_from_the_user(self):
        log = Log()
        log.ask("hi")
        log.add("trigger_fired", channel="news", sender="ann", content="it broke")
        log.add("user_input_injected", content="[news] ann: it broke")
        log.add("user_input_injected", content="it broke for me too")
        log.add("user_input_injected", content="[news] ann: fixed")
        log.add("trigger_fired", channel="news", sender="ann", content="fixed")

        assert _said(log.read())[1:] == [
            ("ann", "[news] ann: it broke"),
            ("user", "it broke for me too"),
            ("ann", "[news] ann: fixed"),
        ]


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


def test_a_session_file_from_before_sources_reads_as_unknown(tmp_path):
    path = tmp_path / "old.kohakutr"
    old = SessionStore(path)
    for kind in ("user_input", "user_message", "user_input_injected"):
        old.append_event("alice", kind, {"content": "hi"}, turn_index=1, branch_id=1)
    old.close()

    store = SessionStore(path)
    try:
        records = read_conversation(store, "alice")
        # An edit of an old message does not invent where it came from.
        payload = {"content": "edited"}
        append_user_event_pair(store, "alice", payload, 1, 2, [], replaces=(1, 1))
        edited = read_conversation(store, "alice")
    finally:
        store.close()

    assert [(r.sender, r.source) for r in records] == [("user", "unknown")] * 2
    assert [(r.text, r.source) for r in edited] == [("edited", "unknown")]


def test_reading_a_store_never_returns_another_creature(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        for name in ("alice", "bob"):
            store.append_event(
                name, "user_message", {"content": name}, turn_index=1, branch_id=1
            )
        assert _said(read_conversation(store, "alice")) == [("user", "alice")]
        assert read_conversation(store, "nobody") == []
    finally:
        store.close()
