"""``core/tools/schemas.py``: what a provider is told about the tools of a creature."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.schemas import (
    build_provider_native_tools,
    build_tool_schemas,
)
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Tool(BaseTool):
    def __init__(self, name, native=False, background=False):
        super().__init__()
        self._name = name
        self.is_provider_native = native
        self.supports_background = background

    @property
    def tool_name(self):
        return self._name

    @property
    def description(self):
        return f"About {self._name}"

    async def _execute(self, args, **kwargs):
        return ToolResult(output="")


class SchemaTool(Tool):
    def __init__(self, name, schema, **options):
        super().__init__(name, **options)
        self._schema = schema

    def get_parameters_schema(self):
        if isinstance(self._schema, Exception):
            raise self._schema
        return self._schema


OWN = {
    "type": "object",
    "properties": {"query": {"type": "string", "description": "What to look for"}},
    "required": ["query"],
}
BACKGROUND = "run_in_background"


@pytest.fixture
def registry():
    made = Registry()
    made.register_tool(Tool("bash", background=True))
    made.register_tool(SchemaTool("own", OWN))
    made.register_tool(Tool("bare"))
    made.register_tool(SchemaTool("broken", RuntimeError("schema gen failed")))
    made.register_tool(SchemaTool("image_gen", OWN, native=True))
    made.register_subagent("explore", SimpleNamespace(description="Explores"))
    made.register_subagent("worker", SimpleNamespace())
    return made


def told(registry, **options):
    return {schema.name: schema for schema in build_tool_schemas(registry, **options)}


def test_each_tool_is_told_with_the_best_schema_there_is(registry):
    schemas = told(registry)
    assert list(schemas) == ["bash", "own", "bare", "broken", "explore", "worker"]
    bash = schemas["bash"].parameters
    assert bash["properties"]["command"]["type"] == "string"
    assert bash["required"] == ["command"]
    assert schemas["own"].parameters == OWN
    for name in ("bare", "broken"):
        assert list(schemas[name].parameters["properties"]) == ["content"]
    assert schemas["bash"].description == "About bash"
    assert schemas["explore"].description == "Explores"
    assert schemas["worker"].description == "Sub-agent: worker"
    assert schemas["worker"].parameters["required"] == ["task"]


def test_what_the_provider_does_itself_is_given_to_it_as_a_tool(registry):
    assert build_provider_native_tools(registry) == [registry.get_tool("image_gen")]
    assert build_provider_native_tools(Registry()) == []


@pytest.mark.parametrize(
    ("allowed", "with_it"), [(True, {"bash", "explore", "worker"}), (False, set())]
)
def test_only_what_can_run_in_the_background_offers_it(registry, allowed, with_it):
    for _ in range(2):  # The shared table of schemas stays as it is.
        schemas = told(registry, background_jobs=allowed)
        offers = {n for n, s in schemas.items() if BACKGROUND in str(s.parameters)}
        assert offers == with_it
        assert "command" in schemas["bash"].parameters["properties"]


def test_brief_says_the_shape_without_the_words(registry):
    schemas = told(registry, tool_doc_mode="brief")
    own = {"type": "object", "properties": {"query": {"type": "string"}}}
    assert schemas["own"].parameters == {**own, "required": ["query"]}
    command = schemas["bash"].parameters["properties"]["command"]
    assert "description" not in json.dumps(command)
