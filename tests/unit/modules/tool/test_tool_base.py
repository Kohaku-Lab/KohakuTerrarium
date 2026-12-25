"""What a tool gives back whatever its code does, and where its paths lead."""

from pathlib import Path

import pytest

from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ToolContext,
    ToolResult,
    resolve_tool_path,
)


class _Tool(BaseTool):
    tool_name, description = "tool", "does what the test says"

    def __init__(self, answer):
        super().__init__()
        self._answer = answer

    async def _execute(self, args, **kwargs):
        return self._answer(kwargs)


@pytest.mark.parametrize(
    "answer, output, error",
    [
        (lambda kwargs: ToolResult(output="hello"), "hello", None),
        (lambda kwargs: "a bare text", "a bare text", None),
        (lambda kwargs: 1 / 0, "", "ZeroDivisionError: division by zero"),
        (lambda kwargs: str(kwargs), "{}", None),
    ],
)
async def test_whatever_a_tool_does_is_a_result(answer, output, error):
    result = await _Tool(answer).execute({}, context="not asked for")
    assert result.output == output
    assert str(result.error).startswith(str(error))
    assert result.success is (error is None)


async def test_a_tool_that_asks_for_the_context_gets_it_and_a_native_one_never_runs():
    tool = _Tool(lambda kwargs: kwargs["context"])
    tool.needs_context = True
    assert (await tool.execute({}, context="given")).output == "given"
    tool.is_provider_native = True
    assert (await tool.execute({}, context="given")).success is False


@pytest.mark.parametrize(
    "result, success, text, images",
    [
        (ToolResult(output="x", exit_code=0), True, "x", False),
        (ToolResult(output="x", exit_code=3), False, "x", False),
        (ToolResult(error="bad"), False, "", False),
        (
            ToolResult(output=[TextPart("one"), ImagePart(url="u"), TextPart("two")]),
            True,
            "one\ntwo",
            True,
        ),
        (ToolResult(output=[TextPart("one")]), True, "one", False),
    ],
)
def test_what_a_result_says_of_itself(result, success, text, images):
    assert (result.success, result.get_text_output()) == (success, text)
    assert result.has_images() is images


def test_where_a_path_of_the_model_leads(tmp_path):
    context = ToolContext("a", None, tmp_path)
    inside = (tmp_path / "sub" / "file.txt").resolve()
    for written in ("sub/file.txt", str(inside), inside.as_uri()):
        assert context.resolve_path(written) == inside
        assert resolve_tool_path(written, context) == inside
    assert resolve_tool_path("rel.txt", None) == (Path.cwd() / "rel.txt").resolve()
