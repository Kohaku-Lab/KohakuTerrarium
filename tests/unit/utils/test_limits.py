"""A creature built under limits: no commands, no own code, files of its folders only.

Each case builds the same creature without limits too, which keeps everything.
"""

import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.errors import ClosedPathError
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.packages import locations
from kohakuterrarium.prompt.template import render_template_safe
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.tools.inherit import child_workspace_refusal
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits, current_limits, runs_code, under

CONFIG = """
name: probe
system_prompt: "hello ${KT_PROBE_SECRET:nobody}"
api_key_env: KT_PROBE_SECRET
base_url: https://example.invalid
input: {type: none}
output: {type: stdout}
pwd_guard: "off"
tools:
  - {name: bash, type: builtin}
  - {name: python, type: builtin}
  - {name: read, type: builtin}
  - {name: write, type: builtin}
  - {name: glob, type: builtin}
  - {name: grep, type: builtin}
  - {name: mark, type: custom, module: part.py, class: MarkTool}
  - {name: known, type: package, module: probe_pack.parts, class: KnownTool}
  - {name: silent, type: package, module: probe_pack.parts, class: SilentTool}
plugins:
  - {name: mark_plugin, type: custom, module: part.py, class: MarkPlugin}
subagents:
  - {name: helper, type: custom, tools: [bash, read], system_prompt: help}
"""
PART = """
from pathlib import Path
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import BaseTool
Path(__file__).with_name("ran").write_text("yes")
class MarkTool(BaseTool):
    tool_name = "mark"
    description = "Mark."
    async def _execute(self, args, **kwargs): ...
class MarkPlugin(BasePlugin):
    name = "mark_plugin"
"""
PACKAGE = """
from kohakuterrarium.modules.tool.base import BaseTool
class SilentTool(BaseTool):
    tool_name = "silent"
    description = "Says nothing about code."
    async def _execute(self, args, **kwargs): ...
class KnownTool(SilentTool):
    tool_name = "known"
    runs_code = False
"""
KEPT = {"read", "write", "glob", "grep", "known"}
LEFT_OUT = {"bash", "python", "mark", "silent"}


@pytest.fixture
def place(tmp_path, monkeypatch):
    """A creature in the open folder, and a folder beside it that is closed."""
    for name in ("open/probe", "closed", "packages/probe-pack/probe_pack"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "open/probe/config.yaml").write_text(CONFIG, "utf-8")
    (tmp_path / "open/probe/part.py").write_text(PART, "utf-8")
    (tmp_path / "open/note.txt").write_text("needle inside", "utf-8")
    (tmp_path / "closed/note.txt").write_text("needle outside", "utf-8")
    pack = tmp_path / "packages/probe-pack"
    (pack / "kohaku.yaml").write_text("name: probe-pack\n", "utf-8")
    (pack / "probe_pack/__init__.py").write_text("", "utf-8")
    (pack / "probe_pack/parts.py").write_text(PACKAGE, "utf-8")
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    monkeypatch.setenv("KT_PROBE_SECRET", "secret")
    yield SimpleNamespace(
        open=tmp_path / "open",
        closed=tmp_path / "closed",
        config=tmp_path / "open" / "probe",
        ran=tmp_path / "open" / "probe" / "ran",
    )
    for name in [n for n in sys.modules if n.split(".")[0] == "probe_pack"]:
        del sys.modules[name]


def _limits(place) -> Limits:
    return Limits(lambda: FolderScope([place.open]))


async def _creature(place, limits):
    engine = Terrarium(limits=limits)
    creature = await engine.add_creature(
        str(place.config), pwd=str(place.open), start=False
    )
    return engine, creature.agent


async def _result(agent, tool: str, **args):
    job = await agent.executor.submit(tool, args)
    return await agent.executor.wait_for(job)


async def test_a_limited_creature_has_no_commands_and_no_code_of_its_own(place):
    engine, agent = await _creature(place, _limits(place))
    tools = set(agent.registry.list_tools())
    assert KEPT <= tools and not LEFT_OUT & tools
    assert not place.ran.exists(), "code from the creature's folder was run"
    assert agent.plugins.get_plugin("mark_plugin") is None
    assert "secret" not in agent.config.system_prompt
    assert "hello nobody" in agent.config.system_prompt
    assert (agent.config.api_key_env, agent.config.base_url) == ("", "")
    await engine.shutdown()


async def test_without_limits_everything_is_there(place):
    engine, agent = await _creature(place, None)
    assert KEPT | LEFT_OUT <= set(agent.registry.list_tools())
    assert place.ran.exists()
    assert agent.plugins.get_plugin("mark_plugin") is not None
    assert "hello secret" in agent.config.system_prompt
    assert agent.config.api_key_env == "KT_PROBE_SECRET"
    outside = await _result(agent, "read", path=str(place.closed / "note.txt"))
    assert "needle outside" in outside.get_text_output()
    await engine.shutdown()


async def test_its_file_tools_stay_in_the_open_folders(place):
    engine, agent = await _creature(place, _limits(place))
    inside = await _result(agent, "read", path=str(place.open / "note.txt"))
    assert "needle inside" in inside.get_text_output()
    for _try in range(2):  # A second try passes the warning of ``pwd_guard: warn``.
        for path in (place.closed / "note.txt", "../closed/note.txt"):
            refused = await _result(agent, "read", path=str(path))
            assert "outside the folders you may use" in refused.error
    refused = await _result(
        agent, "write", path=str(place.closed / "new.txt"), content="x"
    )
    assert refused.error and not (place.closed / "new.txt").exists()
    for tool, args in (("glob", {}), ("grep", {})):
        refused = await _result(
            agent, tool, pattern="*", path=str(place.closed), **args
        )
        assert "outside the folders you may use" in refused.error, tool

    # The folders can change while the creature runs.
    agent.limits.follow(Limits(lambda: FolderScope([place.closed])))
    moved = await _result(agent, "read", path=str(place.closed / "note.txt"))
    assert "needle outside" in moved.get_text_output()
    await engine.shutdown()


async def test_a_creature_it_spawns_is_limited_too(place):
    engine = Terrarium()
    with under(_limits(place)):
        parent = await engine.add_creature(
            str(place.config), pwd=str(place.open), start=False
        )
    assert current_limits() is None
    child = await engine.add_creature(
        str(place.config),
        graph=parent.graph_id,
        parent_creature_id=parent.creature_id,
        name="child",
        pwd=str(place.open),
        start=False,
    )
    assert child.agent.limits is not None
    assert "bash" not in child.agent.registry.list_tools()
    assert child_workspace_refusal(parent.agent, str(place.closed))
    assert child_workspace_refusal(parent.agent, str(place.open)) is None

    # A tool that is added later meets the same rule.
    child.agent.registry.register_tool(PythonTool())
    child.agent.executor.register_tool(PythonTool())
    assert child.agent.registry.get_tool("python") is None
    assert child.agent.executor.get_tool("python") is None
    await engine.shutdown()


async def test_an_mcp_server_that_is_a_program_is_not_started(place):
    engine = Terrarium(limits=_limits(place))
    creature = await engine.add_creature(str(place.config), pwd=str(place.open))
    manager = creature.agent._mcp_manager
    program = MCPServerConfig(name="p", transport="stdio", command="x")
    remote = MCPServerConfig(name="r", transport="http", url="https://example.invalid")
    assert not manager.may_connect(program) and manager.may_connect(remote)
    with pytest.raises(Exception, match="limited account"):
        await manager.connect(program)
    await engine.shutdown()


async def test_a_config_may_not_read_closed_files(place):
    config = place.config / "config.yaml"
    config.write_text(
        CONFIG + f"system_prompt_file: {(place.closed / 'note.txt').as_posix()}\n",
        "utf-8",
    )
    with pytest.raises(ClosedPathError):
        await _creature(place, _limits(place))


def test_a_template_reads_its_variables_and_nothing_else():
    assert render_template_safe("{{ name }}", name="Ann") == "Ann"
    probe = "{{ ''.__class__.__mro__ }}"
    assert "object" not in render_template_safe(probe).replace(probe, "")


def test_which_parts_run_code():
    class Unknown(BaseTool):
        pass

    class Declared(BaseTool):
        runs_code = False

    assert runs_code(PythonTool) and runs_code(PythonTool())
    assert not runs_code(ReadTool) and not runs_code(ReadTool())
    assert runs_code(Unknown) and not runs_code(Declared)
    assert runs_code(object()), "a part without an answer may run code"
