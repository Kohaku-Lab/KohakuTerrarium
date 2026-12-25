"""A plain function as a tool."""

from typing import Annotated, Any, Literal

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


# What a function says of an argument -> what the model is told of it.
ARGUMENTS = [
    (int, {"type": "integer"}),
    ("float", {"type": "number"}),
    (list[str], {"type": "array", "items": {"type": "string"}}),
    (dict[str, Any], {"type": "object"}),
    (int | None, {"anyOf": [{"type": "integer"}, {"type": "null"}]}),
    (Literal["a", "b"], {"type": "string", "enum": ["a", "b"]}),
    (Annotated[str, "A pot"], {"type": "string", "description": "A pot"}),
    ("NotThere", {"type": "string"}),
    (object(), {"type": "string"}),
    (ToolContext, {"type": "string"}),
]


@pytest.mark.parametrize("annotation, schema", ARGUMENTS)
def test_the_model_learns_what_an_argument_may_be(annotation, schema):
    def function(given):
        """Do it."""

    function.__annotations__["given"] = annotation
    [argument] = tool(function).get_parameters_schema()["properties"].values()
    assert argument == schema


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


@pytest.mark.parametrize(
    ("declared", "always", "once", "twice"),
    [
        ({}, False, False, False),
        ({"changes_nothing": True}, True, False, False),
        ({"changes_nothing": lambda args: args["count"] == 1}, False, True, False),
        # a word that is not a plain yes does not let a call pass
        ({"changes_nothing": lambda args: "yes"}, False, False, False),
    ],
)
def test_what_a_function_says_of_changes(declared, always, once, twice):
    for wrapped in (FunctionTool(_repeat, **declared), tool(**declared)(_repeat)):
        assert wrapped.changes_nothing is always
        assert wrapped.only_reads({"count": 1}) is once
        assert wrapped.only_reads({"count": 2}) is twice
