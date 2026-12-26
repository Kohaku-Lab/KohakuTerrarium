"""What plugins and packages bring to a controller, and what a broken one may not break."""

import sys
from types import SimpleNamespace

import pytest
import yaml

from kohakuterrarium.commands.base import BaseCommand, CommandResult
from kohakuterrarium.core.controller.plugins import register_plugin_and_package_commands
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.packages.install import install_package
from kohakuterrarium.testing.agent import TestAgentBuilder
from kohakuterrarium.testing.output import OutputRecorder
from tests.helpers.creatures.asked import asked

COMMAND = """
from kohakuterrarium.commands.base import BaseCommand, CommandResult


class Weigh(BaseCommand):
    command_name = "weigh"
    description = "Weigh it."

    async def _execute(self, args, context):
        return CommandResult(content="two grams")
"""


class _Measure(BaseCommand):
    command_name = "measure"
    description = "Measure it."

    async def _execute(self, args, context):
        return CommandResult(content="three inches")


class _Rewriting(BasePlugin):
    def __init__(self, name, answer):
        super().__init__()
        self.name, self.answer = name, answer

    async def post_llm_call(self, messages, response, usage, model=""):
        if self.answer is None:
            raise RuntimeError("plugin bug")
        return self.answer


class _Commanding(BasePlugin):
    name = "commanding"

    def __init__(self, *names):
        super().__init__()
        self.names = names

    def contribute_commands(self):
        return {name: _Measure() for name in self.names}


def _controller(*plugins, answer="hello"):
    controller = TestAgentBuilder().with_llm_script([answer]).build().controller
    controller.plugins = PluginManager()
    for plugin in plugins:
        controller.plugins.register(plugin)
    return controller


def _register(controller):
    agent = SimpleNamespace(controller=controller, plugins=controller.plugins)
    register_plugin_and_package_commands(agent)


@pytest.fixture
def install(tmp_path, monkeypatch):
    """Install a package of the given name with these entries as its commands."""
    monkeypatch.setattr(sys, "path", list(sys.path))

    def install(name, commands):
        folder = tmp_path / name
        folder.mkdir()
        manifest = {"name": name, "version": "0.1.0", "commands": commands}
        (folder / "kohaku.yaml").write_text(yaml.safe_dump(manifest), "utf-8")
        (folder / f"{name}_commands.py").write_text(COMMAND, "utf-8")
        install_package(str(folder))

    return install


async def test_a_plugin_that_answers_nonsense_leaves_the_others_their_say():
    recorder = OutputRecorder()
    controller = _controller(
        _Rewriting("broken", None), _Rewriting("number", 42), _Rewriting("kind", "HI")
    )
    controller.output_router = OutputRouter(recorder)
    await asked(controller, create_user_input_event("say hello"))
    assert controller.answer.content == "HI"
    [edited] = recorder.activities_of_type("assistant_message_edited")
    assert "kind" in edited.detail
    assert "broken" not in edited.detail and "number" not in edited.detail


async def test_the_model_uses_the_commands_of_plugins_and_packages(install):
    module = "scales_commands"
    install(
        "scales",
        [
            {"name": "bare"},
            {"module": module, "class": "Weigh"},
            "not a dict",
            {"name": "broken", "module": "no_module_of_that_name", "class": "C"},
            {"name": "weigh", "module": module, "class": "Weigh"},
        ],
    )
    controller = _controller(
        _Commanding("measure"), answer="[/measure][measure/] [/weigh][weigh/]"
    )
    _register(controller)
    await asked(controller, create_user_input_event("go"))
    said = controller.answer.get_text_content()
    assert "three inches" in said and "two grams" in said


@pytest.mark.parametrize("name", ["info", "taken"])
def test_a_command_cannot_take_the_name_of_another(name):
    controller = _controller(_Commanding(name))
    controller.register_command("taken", _Measure())
    with pytest.raises(ValueError, match=name):
        _register(controller)


def test_two_packages_with_one_command_name_are_refused(install):
    for name in ("left", "right"):
        entry = {"name": "weigh", "module": f"{name}_commands", "class": "Weigh"}
        install(name, [entry])
    with pytest.raises(ValueError, match="left, right"):
        _register(_controller())
