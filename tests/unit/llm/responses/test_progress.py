"""Unit tests for :mod:`kohakuterrarium.llm.responses.progress`."""

from types import SimpleNamespace

from kohakuterrarium.llm.responses.progress import ResponsesCallProgress
from kohakuterrarium.llm.stream.tool_progress import (
    ToolCallProgress,
    observe_tool_call_progress,
)


def _added(index, name, kind="function_call"):
    item = {"type": kind, "name": name, "arguments": ""}
    return {"type": "response.output_item.added", "output_index": index, "item": item}


def _delta(index, text):
    kind = "response.function_call_arguments.delta"
    return SimpleNamespace(type=kind, output_index=index, delta=text)


async def test_each_call_is_reported_with_its_own_arguments_and_starts_again():
    seen = []

    async def record(report):
        seen.append((report["index"], report["name"], report["arguments"]))

    progress = ResponsesCallProgress(ToolCallProgress(step=1))
    with observe_tool_call_progress(record, lambda name: True):
        for event in (
            _added(0, "", "reasoning"),
            _delta(0, "not a call"),
            _added(1, "canvas"),
            _delta(1, '{"a'),
            _added(2, "read"),
            _delta(2, "{}"),
            _delta(1, '":1}'),
            {"type": "response.output_text.delta", "delta": "hi"},
            # A retried request writes the call from its beginning.
            _added(1, "canvas"),
            _delta(1, "{"),
        ):
            await progress.consume(event)
    assert seen == [
        (1, "canvas", ""),
        (1, "canvas", '{"a'),
        (2, "read", ""),
        (2, "read", "{}"),
        (1, "canvas", '{"a":1}'),
        (1, "canvas", ""),
        (1, "canvas", "{"),
    ]
