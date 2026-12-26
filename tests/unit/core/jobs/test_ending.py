"""How a call ended: every listener reads the same end, whoever gave the result.

Fault: a listener that decides by itself what is a failure drops the output of a failed
call, tells a stopped one as done, or loses the reason.
"""

import asyncio

import pytest

from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.jobs.ending import ending_of
from kohakuterrarium.core.jobs.job import USER_STOPPED, JobResult
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.subagent.result import SubAgentResult

PICTURE = ImagePart(url="/artifacts/a.png")
LONG = "x" * 9000


def _tool(**result):
    return JobResult("bash_x", **result)


@pytest.mark.parametrize(
    "result, state, told",
    [
        (_tool(output="hello", exit_code=0), "ok", "hello"),
        (_tool(output="hello"), "ok", "hello"),
        (None, "ok", ""),
        (_tool(output=[PICTURE]), "ok", [PICTURE]),
        (_tool(error="boom", output="part"), "error", "Error: boom\npart"),
        (_tool(error="boom", output="boom"), "error", "Error: boom"),
        (
            _tool(output="E   bad", exit_code=2),
            "error",
            "Error: Tool exited with code 2\nE   bad",
        ),
        (
            _tool(error="boom", output=[PICTURE]),
            "error",
            [TextPart(text="Error: boom\n"), PICTURE],
        ),
        (_tool(error="\x1b[31mred\x1b[0m"), "error", "Error: red"),
        (_tool(error=LONG), "error", f"Error: {LONG}"),
        (RuntimeError("crash"), "error", "Error: crash"),
        (asyncio.CancelledError(), "interrupted", f"Interrupted: {USER_STOPPED}"),
        (_tool(cancelled=True), "cancelled", f"Cancelled: {USER_STOPPED}"),
        (
            _tool(cancelled=True, error="The creature ended it.", output="part"),
            "cancelled",
            "Cancelled: The creature ended it.\npart",
        ),
        (SubAgentResult(output="found", success=True), "ok", "found"),
        (SubAgentResult(success=False), "error", "Error: The call failed."),
        (
            SubAgentResult(success=False, interrupted=True, error="stopped"),
            "interrupted",
            "Interrupted: stopped",
        ),
        ({"output": "old", "final_state": "CANCELLED"}, "cancelled", None),
        ({"output": "old", "exit_code": 0, "error": None}, "ok", "old"),
        (
            _tool(error="Refused.", metadata={"command_started": False}),
            "not_started",
            "Error: Refused.",
        ),
    ],
)
def test_the_end_is_the_same_for_the_model_the_pages_and_the_background(
    result, state, told
):
    ending = ending_of("bash_x", result)
    assert ending.state == state
    told = ending.told() if told is None else told
    assert ending.told() == told

    kind, line, data = ending.activity(subagent=False)
    assert kind == ("tool_done" if state == "ok" else "tool_error")
    assert data.get("final_state", "ok") == state
    assert ending_of("bash_x", data).state == state
    if state != "ok":
        assert data["error"] and data["error"] in line

    later = ending_of("bash_x", ending.event())
    assert (later.state, later.told()) == (state, told)


@pytest.mark.parametrize(
    "result, line",
    [
        (_tool(output="out"), "[Tool bash_x completed]\nout"),
        (
            _tool(error="boom", output="out", exit_code=2),
            "[Tool bash_x failed, exit 2]\nError: boom\nout",
        ),
        (
            _tool(cancelled=True, error="The creature ended it."),
            "[Tool bash_x cancelled]\nCancelled: The creature ended it.",
        ),
    ],
)
def test_an_end_in_the_background_reaches_the_model_with_its_reason(result, line):
    assert format_events_for_context([ending_of("bash_x", result).event()]) == line


@pytest.mark.parametrize(
    "result, block",
    [
        (_tool(output="hello"), "## bash_x - OK\nhello"),
        (_tool(error="boom"), "## bash_x - ERROR\nError: boom"),
        (
            _tool(output=[PICTURE]),
            [TextPart(text="## bash_x - OK\n"), PICTURE],
        ),
    ],
)
def test_a_text_format_names_the_job_and_keeps_pictures(result, block):
    assert ending_of("bash_x", result).block() == block


def test_a_failed_edit_still_shows_the_change_and_only_what_may_be_kept():
    ending = ending_of(
        "edit_x",
        _tool(
            error="half done",
            metadata={
                "change": {"added": 1},
                "canvas_preview": {"kind": "image"},
                "secret": "no",
                "session_metadata": {"backend": "one"},
            },
        ),
    )
    _, _, data = ending.activity(subagent=False)
    assert data["change"] == {"added": 1}
    assert data["tool_metadata"] == {"backend": "one"}
    assert "secret" not in repr(data)
    assert "canvas_preview" not in data, "a picture that was not made"


def test_the_answer_of_a_sub_agent_is_kept_whole():
    ending = ending_of("agent_x", SubAgentResult(output=LONG, success=True, turns=3))
    kind, _, data = ending.activity(subagent=True)
    assert (kind, data["result"], data["turns"]) == ("subagent_done", LONG, 3)
