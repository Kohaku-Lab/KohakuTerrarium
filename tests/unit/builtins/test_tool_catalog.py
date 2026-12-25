"""The catalog loads one tool at a time and yet knows all of them."""

import ast
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.builtin_skills import get_builtin_tool_doc
from kohakuterrarium.builtins import tool_catalog, tools
from kohakuterrarium.builtins.tool_manifest import TOOL_MODULES
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode

PACKAGE = Path(kohakuterrarium.__file__).parent
CATALOG = "from kohakuterrarium.builtins import tool_catalog as catalog\n"


def loaded_by(code):
    """The modules that a fresh process has after ``code``."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import json, sys\n{code}\nprint(json.dumps(list(sys.modules)))",
        ],
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        check=True,
    )
    return set(json.loads(result.stdout))


@pytest.mark.parametrize(
    "code",
    [
        CATALOG
        + "assert catalog.get_builtin_tool('web_search').tool_name == 'web_search'\n"
        "assert not catalog.is_builtin_tool('not_a_real_tool')",
        "from kohakuterrarium.builtins.tools import ReadTool\n"
        "assert ReadTool().tool_name == 'read'",
    ],
)
def test_a_lookup_loads_only_what_it_needs(code):
    loaded = loaded_by(code)
    for name in [
        "kohakuterrarium.builtins.tools.media.video_gen",
        "kohakuterrarium.llm.codex.provider",
        "kohakuterrarium.laboratory.remote_terrarium.deploy",
        "openai",
    ]:
        assert name not in loaded


@pytest.mark.parametrize("deferred", [False, True])
def test_a_tool_that_replaces_one_of_kt_stays_whatever_is_loaded_later(deferred):
    register = "catalog.register_builtin('bash')(CustomBash)"
    if deferred:
        register = (
            f"catalog.register_deferred_loader(lambda: {register})\n"
            "catalog.get_builtin_tool('unknown')"
        )
    loaded_by(f"""{CATALOG}
class CustomBash(type(catalog.get_builtin_tool('read'))):
    pass
{register}
def check():
    assert type(catalog.get_builtin_tool('bash')) is CustomBash
check()
import kohakuterrarium.builtins.tools.python
check()
from kohakuterrarium.builtins.tools import PythonTool
check()
found = catalog.list_configurable_tools()
assert {{'web_search', 'web_fetch', 'image_gen'}} <= {{one['name'] for one in found}}
catalog.list_builtin_tools()
check()
assert found == catalog.list_configurable_tools()
""")


def test_every_tool_of_the_source_is_in_the_manifest():
    registered, aliases = {}, {}
    others = [PACKAGE / "mcp/tools.py", PACKAGE / "terrarium/tools/send_message.py"]
    for files in (PACKAGE / "builtins/tools").rglob("*.py"), others:
        for path in files:
            module = ".".join(path.relative_to(PACKAGE).with_suffix("").parts)
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                match node:
                    case ast.Assign(targets=[ast.Name(id=name)], value=ast.Name(id=of)):
                        aliases[module, name] = of
                    case ast.ClassDef(decorator_list=decorators):
                        for one in decorators:
                            match one:
                                case ast.Call(
                                    func=ast.Name(id="register_builtin"),
                                    args=[ast.Constant(value=tool)],
                                ):
                                    registered[tool] = module, node.name
    assert registered == {
        name: (module, aliases.get((module, exported), exported))
        for name, (module, exported) in TOOL_MODULES.items()
    }


def test_every_tool_can_be_imported_by_its_class():
    assert set(TOOL_MODULES) <= set(tool_catalog.list_builtin_tools())
    for name, (_, exported) in TOOL_MODULES.items():
        assert getattr(tools, exported) is type(tool_catalog.get_builtin_tool(name))
        assert exported in dir(tools) and exported in tools.__all__
    with pytest.raises(AttributeError, match="NoSuchTool"):
        getattr(tools, "NoSuchTool")


def test_only_a_native_tool_has_native_options(native_image_gen):
    schema = tool_catalog.get_provider_native_option_schema
    assert schema("image_gen")["quality"]["default"] == "auto"
    assert schema("not_a_tool") == schema("read") == {}
    assert [one["name"] for one in tool_catalog.list_provider_native_tools()] == [
        "image_gen"
    ]


class ExtensionTool(BaseTool):
    tool_name = "extension"
    description = "Extension tool"

    async def execute(self, args, context=None):
        return "extension result"


@pytest.fixture
def empty_catalog(monkeypatch):
    monkeypatch.setattr(tool_catalog, "_BUILTIN_TOOLS", {})
    monkeypatch.setattr(tool_catalog, "_DEFERRED_LOADERS", [])
    monkeypatch.setattr(tool_catalog, "_DEFAULT_TOOLS_LOADED", False)


def test_tools_of_others_are_loaded_once_and_only_when_missed(empty_catalog):
    loads = []

    def load():
        loads.append(True)
        tool_catalog.register_builtin("extension")(ExtensionTool)

    tool_catalog.register_deferred_loader(load)
    assert tool_catalog.get_builtin_tool("extension").tool_name == "extension"
    assert tool_catalog.get_builtin_tool("unknown") is None
    assert loads == [True]


def test_a_failed_load_is_tried_again(empty_catalog, monkeypatch):
    load = tool_catalog.importlib.import_module
    failures = [ImportError("transient")]

    def import_module(name):
        if failures:
            raise failures.pop()
        return load(name)

    monkeypatch.setattr(tool_catalog.importlib, "import_module", import_module)
    with pytest.raises(ImportError, match="transient"):
        tool_catalog.list_builtin_tools()
    assert set(tool_catalog.list_builtin_tools()) == set(TOOL_MODULES)


def test_whoever_asks_during_the_load_gets_the_whole_list(empty_catalog, monkeypatch):
    load = tool_catalog.importlib.import_module
    entered, release = threading.Event(), threading.Event()

    def import_module(name):
        entered.set()
        release.wait(10)
        return load(name)

    monkeypatch.setattr(tool_catalog.importlib, "import_module", import_module)
    lists = []
    workers = [
        threading.Thread(target=lambda: lists.append(tool_catalog.list_builtin_tools()))
        for _ in range(2)
    ]
    workers[0].start()
    entered.wait(10)
    workers[1].start()
    release.set()
    for worker in workers:
        worker.join(20)
    assert [set(names) for names in lists] == [set(TOOL_MODULES)] * 2


def test_the_former_name_of_a_renamed_tool_finds_it():
    tool = tool_catalog.get_builtin_tool("search_memory")
    assert tool.tool_name == "search_history"
    assert "search_memory" not in tool_catalog.list_builtin_tools()
    assert get_builtin_tool_doc("search_memory") == get_builtin_tool_doc(
        "search_history"
    )


def test_the_turn_waits_for_every_tool_but_those_that_take_minutes():
    """A picture or a video does not hold up the conversation."""
    tools_there = {name: tool_catalog.get_builtin_tool(name) for name in TOOL_MODULES}
    slow = {
        name
        for name, tool in tools_there.items()
        if tool.execution_mode is not ExecutionMode.DIRECT
    }
    assert slow == {"image_gen", "grok_image_gen", "video_gen"}
