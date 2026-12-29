"""Which input the creatures of a recipe run with."""

import asyncio
import time

import pytest
import yaml

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.lifecycle import apply_recipe_to_session
from kohakuterrarium.terrarium.config import RootConfig, load_terrarium_config
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

_HOOK = '''
import asyncio

from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.modules.input.base import BaseInputModule


class Hook(BaseInputModule):
    """One message from outside, then silence."""

    sent = False

    async def get_input(self):
        if self.sent:
            await asyncio.sleep(3600)
        self.sent = True
        return create_user_input_event("from the hook")
'''
_CUSTOM = {"type": "custom", "module": "./hook.py", "class": "Hook"}


@pytest.fixture
def recipe(tmp_path, monkeypatch):
    """Writes a recipe of one creature, whose base config declares its input."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))

    def write(declared, **entry):
        (tmp_path / "hook.py").write_text(_HOOK, encoding="utf-8")
        config = {
            "name": "base",
            "system_prompt": "You answer.",
            "llm_profile": "codex/gpt-6-astra",
            "output": {"type": "none"},
        }
        if declared is not None:
            config["input"] = declared
        (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        member = {"name": "listener", "base_config": ".", **entry}
        path = tmp_path / "terrarium.yaml"
        path.write_text(
            yaml.safe_dump({"terrarium": {"name": "team", "creatures": [member]}}),
            encoding="utf-8",
        )
        return str(path)

    return write


def _user_messages(creature):
    messages = creature.agent.controller.conversation.get_messages()
    return [m.content for m in messages if m.role == "user"]


async def _heard(creature):
    for _ in range(1500):
        if any("from the hook" in str(text) for text in _user_messages(creature)):
            return True
        await asyncio.sleep(0.02)
    return False


async def test_a_declared_input_reaches_its_creature(recipe):
    """An input that waits for the next message keeps nobody waiting at the end."""
    async with Terrarium() as engine:
        await engine.apply_recipe(recipe(_CUSTOM))
        assert await _heard(engine.get_creature("listener"))
        started = time.monotonic()
    assert time.monotonic() - started < 3


async def test_the_root_uses_its_declared_input_too(recipe):
    config = load_terrarium_config(recipe({"type": "none"}))
    member = config.creatures[0]
    config.root = RootConfig(
        config_data={**member.config_data, "input": _CUSTOM}, base_dir=member.base_dir
    )
    async with Terrarium() as engine:
        await engine.apply_recipe(config)
        assert await _heard(engine.get_creature("root"))
        assert type(engine.get_creature("listener").agent.input) is NoneInput


@pytest.mark.parametrize(
    "declared",
    [
        None,
        {"type": "cli"},
        {"type": "cli_nonblocking"},
        {"type": "tui"},
        {"type": "none"},
        {"type": "custom", "module": "./missing.py", "class": "Hook"},
    ],
    ids=["not declared", "cli", "cli_nonblocking", "tui", "none", "cannot load"],
)
async def test_no_creature_of_a_recipe_reads_the_terminal(recipe, declared):
    async with Terrarium() as engine:
        await engine.apply_recipe(recipe(declared), start=False)
        assert type(engine.get_creature("listener").agent.input) is NoneInput


@pytest.mark.parametrize("io", ["none", "headless"])
async def test_a_caller_can_turn_every_input_off(recipe, io):
    async with Terrarium() as engine:
        await engine.apply_recipe(recipe(_CUSTOM), start=False, io=io)
        assert type(engine.get_creature("listener").agent.input) is NoneInput


async def test_a_member_can_leave_the_input_of_its_base_out(recipe):
    path = recipe(_CUSTOM, no_inherit=["input"], input={"type": "none"})
    async with Terrarium() as engine:
        await engine.apply_recipe(path, start=False)
        assert type(engine.get_creature("listener").agent.input) is NoneInput


async def test_an_added_member_uses_its_input_only_when_asked(recipe):
    """A member config joins a running team quietly; a path runs as declared."""
    path = recipe(_CUSTOM)
    (member,) = load_terrarium_config(path).creatures
    async with Terrarium() as engine:
        quiet = await engine.add_creature(member, creature_id="quiet", start=False)
        asked = await engine.add_creature(
            member, creature_id="asked", start=False, io="config"
        )
        alone = await engine.add_creature(
            member.base_dir, creature_id="alone", start=False
        )
        assert type(quiet.agent.input) is NoneInput
        assert [type(c.agent.input).__name__ for c in (asked, alone)] == ["Hook"] * 2


async def test_a_server_runs_no_declared_input(recipe):
    """Studio starts, merges, extends and resumes teams; its clients are the input."""
    path = recipe(_CUSTOM)
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        session = await lifecycle.start_terrarium(service, config_path=path)
        assert type(engine.get_creature("listener").agent.input) is NoneInput
        saved = lifecycle.get_session_store(service, session.session_id).path
        await lifecycle.stop_session(service, session.session_id)

        await engine.adopt_session(saved)
        (resumed,) = engine.list_creatures()
        assert type(resumed.agent.input) is NoneInput

    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        solo = await lifecycle.start_creature(
            service, config=AgentConfig(name="solo", llm_profile="codex/gpt-6-astra")
        )
        (added,) = await apply_recipe_to_session(
            service, solo.session_id, config_path=path
        )
        assert type(engine.get_creature(added).agent.input) is NoneInput

        (member,) = load_terrarium_config(path).creatures
        member.name = member.config_data["name"] = "late"
        plugged = await lifecycle.add_creature(service, solo.session_id, member)
        assert type(engine.get_creature(plugged).agent.input) is NoneInput
