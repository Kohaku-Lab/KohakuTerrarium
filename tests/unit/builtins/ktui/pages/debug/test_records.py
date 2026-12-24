"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.debug.records`."""

import json

from kohakuterrarium.builtins.ktui.pages.debug.records import (
    call_records,
    event_records,
    log_records,
    prompt_records,
)

CALL = {
    "type": "tool_call",
    "event_id": 5,
    "ts": 100.0,
    "call_id": "bash_1",
    "name": "bash",
    "args": {"command": "make test", "timeout": "30"},
}
RESULT = {
    "type": "tool_result",
    "event_id": 9,
    "ts": 102.5,
    "call_id": "bash_1",
    "name": "bash",
    "output": "2 passed",
    "exit_code": 0,
}


def timing(n):
    return {"type": "plugin_hook_timing", "event_id": n, "ts": 100.0, "hook": f"h{n}"}


def test_a_call_and_its_result_are_one_record_and_small_ones_around_it_fold():
    events = [timing(1), timing(2), CALL, timing(6), RESULT, timing(10)]
    folded, call, after = event_records(events)
    assert folded.text == "2 plugin timings"
    assert "hook=h1" in folded.body and "hook=h2" in folded.body
    assert call.text == "bash  make test" and call.icon == "✓"
    assert ("command", "make test") in call.fields and ("timeout", "30") in call.fields
    assert ("took", "2.5 s") in call.fields and ("exit code", "0") in call.fields
    assert call.body == "2 passed"
    # the result has no row, so it does not part the timings before and after it
    assert after.text == "2 plugin timings"
    assert [e["event_id"] for e in json.loads(call.as_json())] == [5, 9]


def test_a_running_call_keeps_its_id_when_the_result_comes():
    (running,), (done,) = event_records([CALL]), event_records([CALL, RESULT])
    assert running.id == done.id and running != done
    assert running.icon == " " and not running.body


def test_a_failed_call_says_so():
    failed = {**RESULT, "error": "blocked by user", "output": "", "exit_code": 1}
    (record,) = event_records([CALL, failed])
    assert (record.icon, record.tone) == ("✗", "error")
    assert ("error", "blocked by user") in record.fields


def test_without_colours_a_failed_event_has_a_mark(monkeypatch):
    failed = {"type": "compact_done", "event_id": 9, "ts": 1.0, "error": "too long"}
    assert event_records([failed])[0].tone == "error"
    monkeypatch.setenv("NO_COLOR", "1")
    assert event_records([failed])[0].icon == "✗"


def test_a_result_whose_call_is_not_read_is_listed_by_itself():
    (record,) = event_records([RESULT])
    assert record.kind == "tool" and record.body == "2 passed"


def test_one_of_a_kind_and_mixed_small_records():
    start = {"type": "processing_start", "event_id": 3, "ts": 100.0}
    chunk = {"type": "text_chunk", "event_id": 4, "ts": 100.0, "content": "a"}
    assert event_records([timing(1)])[0].text == "1 plugin timing"
    assert event_records([chunk, chunk])[0].text == "2 pieces of text"
    assert event_records([timing(1), start])[0].text == "2 small records"


def test_the_summed_timings_of_a_turn_are_told_hook_by_hook():
    hooks = [
        {"plugin": "p", "hook": "pre_llm_call", "count": 3, "total_ms": 1.5},
        {"plugin": "q", "hook": "on_event", "count": 1, "total_ms": 0.1},
    ]
    summed = {**timing(1), "hooks": hooks, "duration_ms": 1.6}
    del summed["hook"]
    (record,) = event_records([timing(0), summed])
    assert record.text == "3 plugin timings"
    _, first, second = record.body.splitlines()
    assert "plugin=p hook=pre_llm_call count=3 total_ms=1.5" in first
    assert "plugin=q hook=on_event count=1" in second


def test_a_call_of_a_sub_agent_is_one_record_too():
    def step(n, activity, detail, tool="read"):
        return {
            "type": "subagent_tool",
            "event_id": n,
            "ts": 1.0,
            "job_id": "a1",
            "subagent": "critic",
            "tool_name": tool,
            "activity": activity,
            "detail": detail,
        }

    done, failed, open_ = event_records(
        [
            step(1, "tool_start", "path=a.py"),
            step(2, "tool_done", "12 lines"),
            step(3, "tool_start", "path=b.py"),
            step(4, "tool_error", "no such file"),
            step(5, "tool_start", "path=c.py"),
        ]
    )
    assert (done.text, done.icon, done.body) == (
        "critic · read  path=a.py",
        "✓",
        "12 lines",
    )
    assert (failed.icon, failed.tone, failed.body) == ("✗", "error", "no such file")
    assert open_.icon == " " and open_.text.endswith("path=c.py")


def test_messages_are_told_with_the_text_of_their_parts():
    parts = [{"type": "text", "text": "look\nat this"}, {"type": "image_url"}]
    reply = {"role": "assistant", "content": "fine"}
    you, said = event_records(
        [
            {"type": "user_message", "event_id": 1, "ts": 1.0, "content": parts},
            {"type": "assistant_message", "event_id": 2, "ts": 1.0, "message": reply},
        ]
    )
    assert (you.kind, you.text) == ("you", "look")
    assert you.body == "look\nat this\n[image_url]"
    assert (said.kind, said.text) == ("reply", "fine")


def test_an_event_it_does_not_know_shows_its_name_and_every_field():
    event = {"type": "activity:retry_wait", "event_id": 1, "ts": 1.0, "seconds": 4}
    (record,) = event_records([event])
    assert "retry wait" in record.text and ("seconds", "4") in record.fields


def test_records_without_ids_stay_apart():
    events = [{"type": "user_message", "content": c} for c in "abc"]
    assert len({r.id for r in event_records(events)}) == 3


def test_the_trace_is_the_calls_only():
    events = [timing(1), CALL, {"type": "user_message", "content": "x"}, RESULT]
    assert [r.text for r in call_records(events)] == ["bash  make test"]


def test_log_lines_keep_their_ids_and_take_their_traceback():
    lines = ["10:00:00 I core: up", "10:00:01 E core: broke", "Traceback:", "  boom"]
    up, broke = log_records(lines, 7)
    assert [up.id, broke.id] == ["log:7", "log:8"]
    assert (up.tone, broke.tone, broke.kind) == (None, "error", "error")
    assert broke.body.endswith("Traceback:\n  boom")
    # the first line is gone: the others are the records they were
    assert log_records(lines[1:], 8)[0].id == broke.id


def test_lines_of_the_server_log_and_stray_output():
    server, stray = log_records(
        ["[10:00:00] [kohakuterrarium.api.app] [WARNING] slow", "[err] boom"], 0
    )
    assert (server.time, server.text, server.tone) == ("10:00:00", "app: slow", "warn")
    assert ("from", "kohakuterrarium.api.app") in server.fields
    assert (stray.text, stray.tone) == ("[err] boom", "warn")


def test_the_prompt_parts_by_heading_and_a_comment_in_code_is_none():
    prompt = "You are it.\n\n## Tools\n```sh\n# not a heading\n```\n## Rules\nBe kind."
    whole, opening, tools, rules = prompt_records(prompt)
    assert whole.body == prompt
    assert opening.body == "You are it."
    assert tools.text == "Tools" and "# not a heading" in tools.body
    assert rules.body == "## Rules\nBe kind."


def test_a_record_is_found_by_any_word_in_it():
    path = "C:\\logs\\late.txt"
    call = {"type": "tool_call", "name": "bash", "call_id": "c", "ts": 1.0}
    call["args"] = {"command": "echo " + "x" * 300 + f" {path}"}
    result = {"type": "tool_result", "call_id": "c", "output": "a\n" * 200 + "done"}
    [record] = event_records([call, result])
    assert path not in record.text
    for word in ("bash", path, "done", "call_id"):
        assert word in record.words
