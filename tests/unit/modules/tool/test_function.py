"""A plain function as a tool."""

import pytest

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.tool.function import FunctionTool, tool


def _repeat(text: str, count: int = 1) -> str:
    """Repeat text."""
    return text * count


async def test_the_signature_becomes_the_arguments_the_model_may_give(tmp_path):
    wrapped = tool(_repeat)
    assert (wrapped.tool_name, wrapped.description) == ("_repeat", "Repeat text.")
    assert wrapped.get_parameters_schema() == {
        "type": "object",
        "properties": {"text": {"type": "string"}, "count": {"type": "integer"}},
        "required": ["text"],
    }
    assert (await wrapped.execute({"text": "ab", "count": 2})).output == "abab"
    assert "text" in (await wrapped.execute({})).error

    @tool
    async def where(context) -> str:
        return str(context.working_dir)

    context = ToolContext("a", None, tmp_path)
    assert (await where.execute({}, context=context)).output == str(tmp_path)


@pytest.mark.parametrize(
    "declared, seen",
    [
        ({}, ((), (), False)),
        (
            {
                "url_arguments": ["text"],
                "network_hosts": ["a.test"],
                "network_access": True,
            },
            (("text",), ("a.test",), True),
        ),
        # one name is not split into its characters
        (
            {"url_arguments": "text", "network_hosts": "a.test"},
            (("text",), ("a.test",), False),
        ),
    ],
)
def test_the_use_of_the_network_is_what_the_function_declares(declared, seen):
    for wrapped in (FunctionTool(_repeat, **declared), tool(**declared)(_repeat)):
        found = (wrapped.url_arguments, wrapped.network_hosts, wrapped.network_access)
        assert found == seen
