"""Unit tests for :mod:`kohakuterrarium.session.memory.brief`."""

import pytest

from kohakuterrarium.session.memory.brief import describe, excerpt, one_line


def test_a_call_names_its_telling_argument():
    call = {
        "type": "tool_call",
        "name": "grep",
        "args": {"path": "src", "pattern": "lock", "_tool_call_id": "c1"},
    }
    assert describe(call) == "grep: lock"
    assert describe({**call, "args": {"depth": 3}}) == 'grep: {"depth": 3}'
    assert describe({**call, "args": {"where": "here"}}) == "grep: here"
    assert describe({**call, "args": {}}) == "grep"
    assert describe({**call, "args": "raw text"}) == "grep: raw text"


@pytest.mark.parametrize(
    "fields,status",
    [
        ({"output": "done"}, "ok"),
        ({"output": "done", "exit_code": 0}, "ok"),
        ({"output": "done", "exit_code": 2}, "error (exit 2)"),
        ({"error": "done"}, "error"),
        ({"output": "done", "success": False}, "error"),
        ({"output": "done", "interrupted": True, "error": "x"}, "stopped"),
    ],
)
def test_a_result_tells_how_it_ended(fields, status):
    line = describe({"type": "tool_result", "name": "bash", **fields})
    assert f"-> {status}, " in line and "done" in line


def test_a_result_shows_the_argument_of_its_call_and_its_size():
    call = {"type": "tool_call", "name": "bash", "args": {"command": "ls\n-la"}}
    line = describe({"type": "tool_result", "name": "bash", "output": "x" * 5000}, call)
    assert line.startswith("bash: ls -la -> ok, 5,000 chars: xxx")
    assert len(line) < 200


def test_a_sub_agent_shows_its_task():
    call = {"type": "subagent_call", "name": "explore", "task": "find it"}
    assert describe(call) == "explore: find it"
    result = {"type": "subagent_result", "name": "explore", "output": "found"}
    assert describe(result, call) == "explore: find it -> ok, 5 chars: found"


def test_other_events_have_no_line():
    assert describe({"type": "user_input", "content": "hello"}) == ""


def test_lines_and_excerpts_are_bounded():
    assert one_line(" a \n b ") == "a b"
    assert len(one_line("word " * 1000, 50)) <= 50
    text = "a " * 500 + "NEEDLE" + " b" * 500
    shown = excerpt(text, text.index("NEEDLE"), 100)
    assert "NEEDLE" in shown and len(shown) <= 102
    assert shown.startswith("…") and shown.endswith("…")
    assert excerpt("short\ntext", 8, 100) == "short text"
