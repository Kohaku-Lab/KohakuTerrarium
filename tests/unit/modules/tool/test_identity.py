"""Unit tests for :mod:`kohakuterrarium.modules.tool.identity` and its users.

A tool that shares the name of a built-in one keeps its own arguments and its
own document everywhere: schemas, prompt, ``info`` and the text formats.
"""

from types import SimpleNamespace

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.builtins.tools.info import InfoTool
from kohakuterrarium.commands.read import InfoCommand
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.schemas import build_tool_schemas, tool_parameters
from kohakuterrarium.core.tools.settle import body_arguments
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.modules.tool.base import BaseTool, ToolConfig, ToolResult
from kohakuterrarium.modules.tool.identity import brings_own_schema, takes_builtin_doc
from kohakuterrarium.parsing import DEFAULT_CONTENT_ARG_MAP
from kohakuterrarium.prompt.aggregator import aggregate_system_prompt

OWN = {
    "type": "object",
    "properties": {"title": {"type": "string", "description": "a few words"}},
    "required": ["title"],
}


class EventWriter(BaseTool):
    """A tool of a package that is called ``write`` and takes a title."""

    tool_name = "write"
    description = "Write down one event."

    def get_parameters_schema(self):
        return OWN

    async def _execute(self, args, **kwargs):
        return ToolResult(output=args["title"])


class PlainWriter(BaseTool):
    """A replacement of the built-in tool that names no arguments of its own."""

    tool_name = "write"
    description = "Write a file elsewhere."

    async def _execute(self, args, **kwargs):
        return ToolResult(output="")


class NamedWriter(PlainWriter):
    """The same tool with its arguments in the ``parameters`` attribute."""

    parameters = OWN


@pytest.mark.parametrize("writer", [EventWriter, NamedWriter])
def test_the_model_reads_the_arguments_of_the_tool_itself(writer):
    registry = Registry()
    registry.register_tool(writer())
    assert build_tool_schemas(registry)[0].parameters == OWN
    assert "`title` (string, required): a few words" in (
        writer().get_full_documentation()
    )


class WiderWriter(WriteTool):
    """The built-in tool with an argument more."""

    def get_parameters_schema(self):
        return OWN


def _registry(*tools):
    registry = Registry()
    for tool in tools:
        registry.register_tool(tool)
    return registry


@pytest.mark.parametrize("name", sorted(_BUILTIN_SCHEMAS))
def test_a_builtin_tool_keeps_the_packaged_schema(name):
    tool = get_builtin_tool(name)
    if tool is None:
        pytest.skip("not made by the catalog alone")
    assert not brings_own_schema(tool)
    assert takes_builtin_doc(tool)


@pytest.mark.parametrize("name", sorted(_BUILTIN_SCHEMAS))
def test_a_function_named_like_a_builtin_tool_keeps_its_own_schema(name):
    def fn(title: str, count: int = 1):
        """Do something else."""

    registry = _registry(kt.tool(fn, name=name))
    sent = {s.name: s.parameters for s in build_tool_schemas(registry)}
    assert sent[name] == {
        "type": "object",
        "properties": {"title": {"type": "string"}, "count": {"type": "integer"}},
        "required": ["title"],
    }


def test_a_replacement_without_a_schema_gets_the_packaged_one():
    tool = PlainWriter()
    assert tool_parameters(_registry(tool), "write") is _BUILTIN_SCHEMAS["write"]
    assert takes_builtin_doc(tool)


def test_a_changed_builtin_tool_has_its_schema_and_the_packaged_document():
    tool = WiderWriter()
    assert tool_parameters(_registry(tool), "write") == OWN
    assert takes_builtin_doc(tool)


def test_no_tool_is_not_a_tool_of_its_own():
    assert not brings_own_schema(None)
    assert takes_builtin_doc(None)


def test_brief_mode_strips_the_own_schema():
    tool = EventWriter(ToolConfig(doc_mode="brief"))
    [schema] = build_tool_schemas(_registry(tool))
    assert schema.parameters["properties"] == {"title": {"type": "string"}}


def test_the_prompt_inlines_no_document_of_another_tool():
    full = {"tool_doc_mode": "full", "tool_format": "native"}
    own = aggregate_system_prompt("Base.", _registry(EventWriter()), **full)
    builtin = aggregate_system_prompt("Base.", _registry(WriteTool()), **full)
    packaged = "`content`"
    assert packaged in builtin and packaged not in own
    assert "### write" not in own, "its schema says all there is"


async def test_info_answers_with_the_registered_tool():
    for registry, expected in (
        (_registry(EventWriter()), "- `title` (string, required): a few words"),
        (_registry(WriteTool()), "`content`"),
        (_registry(), "`content`"),
    ):
        agent = SimpleNamespace(registry=registry, plugins=None, skills=None)
        context = SimpleNamespace(
            agent=agent, working_dir="nowhere", tool_format="native"
        )
        answer = await InfoTool().execute({"name": "write"}, context=context)
        assert expected in answer.output

        command = SimpleNamespace(
            registry=registry, get_tool_info=registry.get_tool_info
        )
        shown = await InfoCommand().execute("write", command)
        assert expected in shown.content


def test_the_body_of_a_text_call_goes_to_an_argument_the_tool_has():
    def bash(script: str):
        """Run a script."""

    def python(code: str):
        """Run code."""

    registry = _registry(kt.tool(bash), kt.tool(python), WriteTool())
    expected = dict(DEFAULT_CONTENT_ARG_MAP)
    del expected["bash"]
    assert body_arguments(registry) == expected
