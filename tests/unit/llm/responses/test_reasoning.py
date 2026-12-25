"""``llm/responses/reasoning.py``: the thoughts of an answer, however they arrive."""

import pytest

from kohakuterrarium.llm.responses.reasoning import ResponsesReasoningCollector
from tests.helpers.models.response_socket import Ev


def delta(text, kind="text", **fields):
    return Ev(type=f"response.reasoning_{kind}.delta", delta=text, **fields)


def done(text, **fields):
    return Ev(type="response.reasoning_text.done", text=text, **fields)


def item(text, summary="", **fields):
    content = [{"type": "reasoning_text", "text": text}]
    summaries = [{"type": "summary_text", "text": summary}] if summary else []
    whole = Ev(type="reasoning", content=content, summary=summaries, **fields)
    return Ev(type="response.output_item.done", item=whole)


def segment(text, source="text", **fields):
    kind = {"type": "reasoning", "source": f"responses_{source}"}
    return {**kind, **fields, "text": text}


@pytest.mark.parametrize(
    ("events", "text", "summary", "segments"),
    [
        ([], None, None, None),
        (
            [delta("think "), delta("hard"), delta("brief", "summary_text")],
            "think hard",
            "brief",
            [segment("think hard"), segment("brief", "summary")],
        ),
        (
            [item("private", summary="brief")],
            "private",
            "brief",
            [segment("brief", "summary"), segment("private")],
        ),
        ([delta("part"), done("whole")], "whole", None, [segment("whole")]),
        (
            [delta("part", item_id="r1"), item("whole", id="r1")],
            "whole",
            None,
            [segment("whole", key="r1")],
        ),
        (
            [
                delta("part", item_id="r1"),
                done("First", item_id="r1"),
                item("First", id="r1"),
                delta("part", item_id="r2"),
                done("Second", item_id="r2"),
                item("Second", id="r2"),
            ],
            "First\nSecond",
            None,
            [segment("First", key="r1"), segment("Second", key="r2")],
        ),
    ],
)
def test_each_thought_is_kept_once_and_whole(events, text, summary, segments):
    collector = ResponsesReasoningCollector()
    for event in events:
        collector.consume(event)
    kept = {
        "reasoning_content": text,
        "reasoning_summary": summary,
        "_kt_assistant_segments": segments,
    }
    assert collector.fields() == {name: v for name, v in kept.items() if v is not None}
