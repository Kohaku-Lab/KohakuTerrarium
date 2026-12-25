"""Unit tests for :mod:`kohakuterrarium.studio.persistence.session_index.exchange`."""

import json

import pytest

from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.jobs.job import (
    JobState,
    JobStatus,
    JobStore,
    JobType,
    still_running,
)
from kohakuterrarium.studio.persistence.session_index.exchange import (
    EMPTY_EXCHANGE,
    flatten_text,
    latest_exchange,
    messages_of,
    primary_agent,
    prompt_text,
    recent_exchanges,
    saved_summary,
)


def _user(text, **extra):
    return {"role": "user", "content": text, **extra}


def _assistant(text):
    return {"role": "assistant", "content": text}


def _feedback(text):
    return _user(text, metadata={"kind": TOOL_FEEDBACK_KIND})


CONVERSATION = [
    {"role": "system", "content": "sys"},
    _user("first question"),
    _assistant("thinking"),
    {"role": "tool", "content": "tool output"},
    _feedback("tool says hi"),
    _assistant("first answer"),
    _user("   "),
    _user("second question"),
    _assistant(""),
    _user("third question"),
    _assistant([{"type": "text", "text": "third"}, {"type": "image_url"}]),
]


def test_flatten_text_names_what_was_given_without_words_and_bounds_length():
    assert flatten_text(None) == ""
    assert flatten_text("x" * 50, limit=5) == "xxxxx"
    parts = [
        "bare",
        {"type": "text", "text": "hi"},
        {"type": "image"},
        {"type": "file"},
        {"type": "audio"},
        {},
    ]
    assert flatten_text(parts) == "bare hi"
    assert flatten_text(parts[2:]) == "[image] [file] [audio] [attachment]"
    shot = {"source_type": "attachment", "source_name": "shot.png"}
    given = [
        {"type": "image_url", "image_url": {"url": "data:,"}, "meta": shot},
        {"type": "file", "file": {"name": "plan.pdf"}},
    ]
    assert flatten_text(given) == "shot.png plan.pdf"
    assert flatten_text([*given, {"type": "text", "text": "Look"}]) == "Look"
    assert flatten_text({"type": "text", "text": "one"}) == "one"
    assert flatten_text([{"type": "file"}, {"type": "text", "text": " "}]) == "[file]"
    assert flatten_text(42) == "42"


def test_primary_agent_prefers_viewer_default_then_root_then_first():
    assert primary_agent({"agents": ["a", "root"], "viewer_default_agent": "a"}) == "a"
    assert (
        primary_agent({"agents": ["a", "root"], "viewer_default_agent": "x"}) == "root"
    )
    assert primary_agent({"agents": ["b", "c"]}) == "b"
    assert primary_agent({}) == ""


def test_messages_of_accepts_lists_wrapped_and_json_snapshots():
    assert messages_of([_user("a")]) == [_user("a")]
    assert messages_of({"messages": [_user("a")]}) == [_user("a")]
    assert messages_of(json.dumps({"messages": [_user("a")]})) == [_user("a")]
    assert messages_of(json.dumps([_user("a")]).encode()) == [_user("a")]
    assert messages_of("not json") is None
    assert messages_of(None) is None


def test_recent_exchanges_pair_each_prompt_with_its_last_reply():
    assert recent_exchanges(CONVERSATION, 10) == [
        {"turn": 1, "user": "first question", "reply": "first answer"},
        {"turn": 2, "user": "second question", "reply": ""},
        {"turn": 3, "user": "third question", "reply": "third"},
    ]
    assert [e["turn"] for e in recent_exchanges(CONVERSATION, 2)] == [2, 3]
    assert recent_exchanges(CONVERSATION, 0) == []
    assert recent_exchanges(None) == []
    assert recent_exchanges([_assistant("orphan")]) == []


def test_latest_exchange_counts_prompts_and_takes_the_last_one():
    assert latest_exchange(CONVERSATION) == {
        "last_user": "third question",
        "last_reply": "third",
        "turn_count": 3,
    }
    assert latest_exchange([]) == EMPTY_EXCHANGE
    assert latest_exchange([_feedback("only feedback")]) == EMPTY_EXCHANGE
    empty = latest_exchange(None)
    empty["last_user"] = "mutated"
    assert EMPTY_EXCHANGE["last_user"] == ""


SAID = "[Channel 'design' from human, id ae2b5f]: Morning all."


def test_a_prompt_from_a_channel_is_shown_as_it_was_said():
    assert prompt_text(SAID + "x" * 300, 20) == "Morning all.xxxxxxxx"
    given = [{"type": "image"}, {"type": "text", "text": SAID}]
    assert prompt_text(given) == "Morning all."
    messages = [_user(SAID), _assistant(SAID)]
    assert latest_exchange(messages)["last_user"] == "Morning all."
    (exchange,) = recent_exchanges(messages, 3)
    assert (exchange["user"], exchange["reply"]) == ("Morning all.", SAID)


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ('[answer to q_1a2b3c "Which?"] picked "留著"', "留著"),
        ('[answer to q_1a2b3c "Which?"] picked "a, b"\nand soon', "a, b\nand soon"),
        ('picked "a" myself', 'picked "a" myself'),
    ],
)
def test_a_picked_answer_is_shown_as_its_option_alone(said, shown):
    assert latest_exchange([_user(said)])["last_user"] == shown


def test_a_prompt_is_shown_without_the_running_jobs_listed_before_it():
    jobs = JobStore()
    jobs.register(
        JobStatus("bash_1", JobType.TOOL, "bash", state=JobState.RUNNING, preview="x")
    )
    listed = still_running(jobs.under_way())
    messages = [_user(f"{listed}\n\nquestion two"), _assistant("Yes.")]
    assert latest_exchange(messages)["last_user"] == "question two"
    parts = [{"type": "text", "text": listed}, {"type": "text", "text": "and this"}]
    assert prompt_text(parts) == "and this"


def test_a_summary_saved_with_the_heading_is_read_without_it():
    saved = {"summary": {"text": SAID, "source": "heuristic"}}
    assert saved_summary(saved) == {"text": "Morning all.", "source": "heuristic"}
    assert saved["summary"]["text"] == SAID
    saved = {"summary": {"text": "[direct from Opal] Fix the tests", "source": "llm"}}
    assert saved_summary(saved)["text"] == "Fix the tests"
    assert saved_summary({"summary": "?"}) == {"text": "", "source": ""}


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ('[answer to q_0f92d7 "Merge?" from Ann] yes', "yes"),
        (
            '[answer to q_0f92d7 "A "b"?"] yes. The calls you listed run without '
            "asking again.\nthanks",
            "yes\nthanks",
        ),
        ("I saw [answer to q_0f92d7", "I saw [answer to q_0f92d7"),
    ],
)
def test_an_answer_is_listed_by_its_words(said, shown):
    assert prompt_text(said) == shown
