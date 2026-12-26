"""``inspect_session.py``: what it shows of a session file, and that it only reads."""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.occupancy.gate import GATE
from kohakuterrarium.session.store import SessionStore
from tests.helpers.scripts import load_script

script = load_script("scripts/inspect_session.py")

TABLES = ("meta", "state", "events", "channels", "subagents", "conversation")


def _rows(path) -> dict[str, list]:
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        return {
            table: db.execute(f'SELECT key, value FROM "{table}"').fetchall()
            for table in TABLES
        }


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "session.kohakutr")
    store.init_meta("one", "agent", "config", "", ["a", "ab", "a:worker", "empty"])
    yield store
    store.close(update_status=False)


@pytest.fixture
def show(store, monkeypatch, capsys):
    """Close the store and return what the script prints about its file."""

    def _show(*args) -> str:
        store.close(update_status=False)
        monkeypatch.setattr(sys, "argv", ["inspect_session", store.path, *args])
        script.main()
        return capsys.readouterr().out

    return _show


def _an_old_file(store) -> Path:
    """Give the session one record of each kind; old files have no counters."""
    store.append_event("a", "text", {"content": "a needle"})
    store.save_channel_message("team:tasks", {"sender": "a", "content": "a task"})
    store.save_conversation("a", [{"role": "assistant", "content": "answer"}])
    run = {"task": "look", "turns": 2, "tools_used": [], "success": True}
    store.save_subagent("a", "explore", 0, run, [{"role": "user", "content": "look"}])
    store.close(update_status=False)
    with closing(KVault(store.path, table="state")) as state:
        state.delete("counters:max_event_id")
        state.delete("counters:exact_event_id")
    return Path(store.path)


def test_a_file_is_shown_and_stays_as_it_is(store, show):
    path = _an_old_file(store)
    before = _rows(path)
    out = show("--all", "--search", "needle")
    for part in (
        "TEXT: a needle",
        "team:tasks (1 messages):",
        "[a] a task",
        "[assistant] answer",
        "task=look",
        "(conversation saved)",
        "Search: 'needle' (1 results)",
    ):
        assert part in out
    out = show()
    assert "  a: 1 events" in out and "a needle" not in out
    assert _rows(path) == before


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
def test_a_file_is_let_go_when_the_output_stops(store, show, monkeypatch, failure):
    path = _an_old_file(store)
    before = _rows(path)

    def stops(_store):
        assert GATE.snapshot(path).registered
        raise failure

    monkeypatch.setattr(script, "print_summary", stops)
    with pytest.raises(failure):
        show()
    assert not GATE.snapshot(path).registered
    assert _rows(path) == before


def test_a_missing_file_is_not_created(tmp_path, monkeypatch):
    missing = tmp_path / "missing.kohakutr"
    monkeypatch.setattr(sys, "argv", ["inspect_session", str(missing)])
    with pytest.raises(SystemExit) as stopped:
        script.main()
    assert stopped.value.code == 1 and not missing.exists()


def test_the_counts_are_of_whole_records_of_exactly_that_name(store, show):
    """Names may hold what separates a key; damaged keys and values count nothing."""
    odd = ["", "-1", "12x", "１２"]
    events = ["a:e000000", "a:e000009", "a:e1000000", "ab:e000000", "a:other"]
    events += ["a:worker:e000002", *(f"a:e{number}" for number in odd)]
    messages = ["a:m000000", "a:m1000000", "ab:m000003", "a:worker:m000000"]
    messages += ["a:other", "a:m000001:extra", *(f"a:m{number}" for number in odd)]
    runs = ["a:worker:explore:0:meta", "a:worker:explore:7:meta", "ab:plan:3:meta"]
    runs += ["a:meta", "a:worker:meta", "a:worker:-1:meta", "a:worker:１２:meta"]
    runs += ["a:worker:0:conversation", "a:worker:0:meta:extra"]
    for table, keys in (
        (store.events, events),
        (store.channels, messages),
        (store.subagents, runs),
    ):
        for key in (*keys, b"\xff"):
            table[key] = b"no record"
    lines = show().splitlines()
    assert [line for line in lines if line.endswith(" events")] == [
        *("  a: 3 events", "  ab: 1 events"),
        *("  a:worker: 1 events", "  empty: 0 events"),
    ]
    assert "Channels: 3 (4 messages)" in lines
    assert "Sub-agent runs: 3" in lines


def test_a_long_session_is_counted_to_its_end(store, show):
    """The vault lists 10,000 keys unless it is asked for all."""
    store.channels.enable_cache(flush_interval=60)
    store.subagents.enable_cache(flush_interval=60)
    for index in range(10005):
        store.events[f"a:e{index:06d}"] = {}
        store.channels[f"c{index}:m000000"] = {}
        store.subagents[f"a:explore:{index}:meta"] = {}
    out = show()
    assert "  a: 10005 events" in out
    assert "Channels: 10005 (10005 messages)" in out
    assert "Sub-agent runs: 10005" in out


@pytest.mark.parametrize(
    ("fields", "shown"),
    [
        (
            {"reasoning_content": "private", "reasoning": "plain"},
            ["reasoning_content:", "private", "reasoning:", "plain"],
        ),
        (
            {"reasoning_details": [{"type": "x", "text": "hm", "signature": "sig"}]},
            ["reasoning_details[0]:x:", "hm", "[signature: sig]"],
        ),
        (
            {
                "_kt_anthropic_content": [
                    {"type": "text", "text": "answer"},
                    {"type": "thinking", "thinking": "hm", "signature": "sig"},
                ]
            },
            ["anthropic:thinking[1]:", "hm", "[signature: sig]"],
        ),
        (
            {
                "reasoning_content": "flat",
                "_kt_assistant_segments": [
                    {"type": "reasoning", "source": "s", "text": "one"},
                    {"type": "text", "text": "two"},
                    {"type": "tool_call_ref", "call_id": "three"},
                ],
            },
            [
                *("segments[0] reasoning:s:", "one", "segments[1] text:", "two"),
                *("segments[2] tool_call_ref:", "three"),
            ],
        ),
        ({"reasoning": "x" * 1201}, ["reasoning:", "x" * 1200, "... [1 more chars]"]),
        ({}, ["(no reasoning fields found in snapshot)"]),
    ],
    ids=["flat", "details", "anthropic", "segments", "long", "none"],
)
def test_the_reasoning_of_every_provider_is_shown(store, show, fields, shown):
    said = [{"role": "user", "content": "", "reasoning": "never"}]
    store.save_conversation(
        "a", [*said, {"role": "assistant", "content": "", **fields}]
    )
    out = show("--reasoning").split("[assistant] \n", 1)[1]
    lines = [line.strip().removeprefix("[msg 1] ") for line in out.splitlines()]
    assert [line for line in lines if line] == shown
