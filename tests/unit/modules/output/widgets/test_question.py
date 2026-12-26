"""Unit tests for :mod:`kohakuterrarium.modules.output.widgets.question`."""

import asyncio

import pytest

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.deeds import ADD_CREATURE, deed_of
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.widgets.question import (
    MAX_TEXT,
    summarize_question,
)
from kohakuterrarium.testing.output import OutputRecorder


def _call(*args, **extra):
    shown = [{"name": name, "value": value} for name, value in args]
    return {"prompt": "Allow tool?", "tool": "bash", "args": shown, **extra}


class TestSummarizeQuestion:
    def test_an_approval_has_the_tool_and_the_start_of_the_call(self):
        one = summarize_question("w", _call(("command", "\n  ls -la\nrm x")))
        assert one == {"id": "w", "tool": "bash", "subagent": "", "text": "ls -la"}
        several = _call(("path", "a.py"), ("content", "x"), subagent="explore")
        two = summarize_question("w", several)
        assert (two["text"], two["subagent"]) == ("a.py", "explore")
        assert summarize_question("w", _call())["text"] == ""
        steps = "- kind: click\n  ref: e5 “Pay now”\n- kind: press\n  key: Enter"
        third = summarize_question("w", _call(("actions", steps)))
        assert third["text"] == "kind: click, ref: e5 “Pay now”"

    def test_a_list_can_name_the_deed_that_is_no_first_value(self):
        named = [("config_path", "@b/x"), ("name", "cook"), ("task", "x" * 5000)]
        one = summarize_question("w", _call(*named, tool="group_add_node"))
        assert one["args"] == [{"name": "name", "value": "cook"}]
        assert deed_of(one["tool"], one["args"]) == (ADD_CREATURE, "cook")

    @pytest.mark.parametrize(
        "spec, choices",
        [
            ({"options": [{"id": "1", "label": "Red"}]}, ["Red"]),
            ({}, []),
            # Work that is handed in is looked at first.
            ({"yes": "Merge it"}, None),
            ({"then": [{"tool": "bash"}]}, None),
        ],
    )
    def test_only_a_question_says_how_it_is_answered_without_its_card(
        self, spec, choices
    ):
        found = summarize_question("q_0a1b2c-1", spec).get("choices")
        assert (found and [one["label"] for one in found]) == (choices or found)
        assert (found is None) == (choices is None)
        assert "choices" not in summarize_question("w", spec)

    def test_another_question_has_its_first_line_and_no_tool(self):
        spec = {"prompt": "Which one?\nPick a branch."}
        assert summarize_question("w", spec)["text"] == "Which one?"
        assert summarize_question("w", {"title": "Plan"})["text"] == "Plan"
        assert summarize_question("w", None, "Form") == {
            "id": "w",
            "tool": "",
            "subagent": "",
            "text": "Form",
        }

    def test_the_text_is_bounded_and_odd_specs_are_tolerated(self):
        long = summarize_question("w", _call(("command", "x" * 5000)))
        assert len(long["text"]) == MAX_TEXT
        assert summarize_question("w", {"tool": "t", "args": [None]})["text"] == ""


@pytest.mark.asyncio
async def test_a_router_gives_its_oldest_open_question_and_how_many_there_are():
    router = OutputRouter(OutputRecorder())
    assert router.widgets.pending_question() is None
    waits = []
    for name in ("first", "second"):
        event = OutputEvent(
            type="ask_text", id=name, interactive=True, payload={"prompt": f"{name}?"}
        )
        waits.append(asyncio.create_task(router.emit_and_wait(event)))
        await asyncio.sleep(0)
    oldest = router.widgets.pending_question()
    assert (oldest["text"], oldest["count"]) == ("first?", 2)
    waits[0].cancel()
    await asyncio.gather(waits[0], return_exceptions=True)
    oldest = router.widgets.pending_question()
    assert (oldest["id"], oldest["count"]) == ("second", 1)
    waits[1].cancel()
    await asyncio.gather(waits[1], return_exceptions=True)
    assert router.widgets.pending_question() is None
