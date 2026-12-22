"""Every creature and recipe under ``examples/`` builds with the strict loader."""

import ast
import sys
import types
from importlib.util import find_spec
from pathlib import Path

import pytest
import yaml

from kohakuterrarium import validate
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.packages.locations import write_link
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
CREATURES = sorted(path.parent for path in EXAMPLES.rglob("config.yaml"))
RECIPES = sorted(path.parent for path in EXAMPLES.rglob("terrarium.yaml"))

# The creatures kt-biome ships; a base_config naming any other one is an error.
BIOME_CREATURES = ("general", "researcher", "swe")
BIOME_TOOLS = ("bash", "read", "write", "multi_edit", "glob", "grep", "info")


def _name(folder: Path) -> str:
    return folder.relative_to(EXAMPLES).as_posix()


class _AnyAttribute(type):
    """Class whose unknown attributes are further classes of the same kind."""

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _AnyAttribute(name, (), {})


def _library_stub(name: str) -> types.ModuleType:
    """A module that offers any class name, for a library the tests lack."""
    module = types.ModuleType(name)

    def lookup(attribute):
        if attribute.startswith("__"):
            raise AttributeError(attribute)
        return _AnyAttribute(attribute, (), {})

    module.__getattr__ = lookup
    return module


@pytest.fixture(autouse=True)
def example_requirements(tmp_path, monkeypatch):
    """Install a stand-in kt-biome, the Live2D package and a discord module."""
    config_dir = tmp_path / "config"
    (config_dir / "packages").mkdir(parents=True)
    monkeypatch.setenv("KT_CONFIG_DIR", str(config_dir))
    monkeypatch.setattr(sys, "path", list(sys.path))

    biome = tmp_path / "kt-biome"
    for creature in BIOME_CREATURES:
        folder = biome / "creatures" / creature
        folder.mkdir(parents=True)
        tools = [{"name": tool, "type": "builtin"} for tool in BIOME_TOOLS]
        config = {"name": creature, "system_prompt": creature, "tools": tools}
        (folder / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    (biome / "kohaku.yaml").write_text("name: kt-biome\nversion: 0.0.0\n", "utf-8")
    write_link("kt-biome", biome)
    write_link("live2d-pet-demo", EXAMPLES / "packages" / "live2d_pet")

    if find_spec("discord") is None:
        monkeypatch.setitem(sys.modules, "discord", _library_stub("discord"))


def _assert_parts_exist(config) -> None:
    """Every prompt file and custom input/output class a config names is there."""
    folder = Path(config.agent_path)
    for item in config.subagents:
        named = (item.options.get(key) for key in ("prompt_file", "extra_prompt_file"))
        for prompt in filter(None, named):
            assert (folder / prompt).is_file(), f"{item.name}: no {prompt}"

    modules = [config.input, config.output, *config.output.named_outputs.values()]
    for module in modules:
        if module.type != "custom":
            continue
        tree = ast.parse((folder / module.module).read_text("utf-8"))
        offered = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                offered |= {alias.asname or alias.name for alias in node.names}
        assert module.class_name in offered, f"no {module.class_name}"


def test_examples_are_found():
    names = {_name(folder) for folder in CREATURES + RECIPES}
    assert {
        "agent-apps/planner_agent",
        "packages/live2d_pet/creatures/companion",
        "terrariums/code_review_team",
        "terrariums/code_review_team/creatures/reviewer",
    } <= names


@pytest.mark.parametrize("folder", CREATURES, ids=_name)
def test_creature_builds_with_everything_it_names(folder):
    report = validate.creature(folder, llm_binding=ScriptedLLM(["ok"]))

    config = load_agent_config(folder)
    assert {item.name for item in config.tools} <= set(report.tools)
    # An unknown builtin sub-agent is skipped, not raised, by the loader.
    assert {item.name for item in config.subagents} <= set(report.subagents)
    # A sub-agent only gets the tools its parent has.
    for item in config.subagents:
        if item.type == "custom":
            assert set(item.tools) <= set(report.tools), item.name
    _assert_parts_exist(config)


@pytest.mark.parametrize("folder", RECIPES, ids=_name)
async def test_recipe_builds_with_every_member(folder):
    config = validate.terrarium_config(folder)
    async with Terrarium() as engine:
        graph = await engine.apply_recipe(
            folder, llm=ScriptedLLM(["ok"]), start=False, io="headless"
        )
        members = [engine.get_creature(cid) for cid in graph.creature_ids]

        expected = len(config.creatures) + (config.root is not None)
        assert len(members) == expected
        for member in members:
            named = {item.name for item in member.agent.config.subagents}
            assert named <= set(member.agent.subagent_manager.list_subagents())
        privileged = [member for member in members if member.is_privileged]
        assert len(privileged) == (config.root is not None)
