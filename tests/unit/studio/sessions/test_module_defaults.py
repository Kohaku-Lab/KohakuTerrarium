"""The settings the user gives new creatures, and what a creature says itself."""

import pytest

from kohakuterrarium.builtins.plugins.permgate import asking
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.studio.identity.module_defaults import (
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.studio.sessions.module_defaults import (
    initialize_modules,
    session_defaults,
)
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

pytestmark = pytest.mark.usefixtures("native_image_gen")


async def test_defaults_fill_what_a_creature_has_and_give_it_no_tool():
    patch_defaults("tool", "web_fetch", {"fallback": "auto"})
    patch_defaults("tool", "web_search", {"need_content": True})
    patch_defaults("plugin", "budget", {}, enabled=True)
    patch_defaults("native_tool", "image_gen", {"size": "1024x1024", "quality": "auto"})
    patch_defaults("plugin", "permgate", {}, enabled=True)
    config = AgentConfig(
        name="own",
        tools=[
            ToolConfigItem(
                name="web_search",
                options={"need_content": False, "private_token": "secret"},
            ),
            ToolConfigItem(name="image_gen", options={"quality": "high"}),
        ],
        plugins=[{"name": "budget", "enabled": False}],
    )
    provider = ScriptedLLM([])
    provider.provider_name = "codex"
    async with Terrarium() as engine:
        creature = await engine.add_creature(config, llm=provider, start=False)
        service = LocalTerrariumService(engine)
        await initialize_modules(service, creature.creature_id, load_defaults())
        agent = creature.agent
        assert agent.registry.get_tool("web_fetch") is None
        drawing = agent.native_tool_options.get("image_gen")
        assert drawing == {"size": "1024x1024", "quality": "high"}
        assert agent.plugins.is_enabled("permgate")
        assert not agent.plugins.is_enabled("budget")
        listed = await service.list_modules(creature.creature_id)
        (search,) = [one for one in listed if one["name"] == "web_search"]
        assert search["options"]["need_content"] is False
        assert "private_token" not in str(listed)


@pytest.mark.parametrize("by_service", [True, False])
async def test_never_ask_again_also_holds_for_the_next_session(
    tmp_path, monkeypatch, by_service
):
    # A new install: one with saved sessions is not told to ask.
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "none"))
    defaults = session_defaults(True)
    assert defaults["plugin"]["permgate"]["enabled"]
    asking.turn_off(asking.host_file())
    async with Terrarium() as engine:
        config = AgentConfig(name="next", plugins=[{"name": "permgate"}])
        settings = {} if by_service else {"settings": {"defaults": defaults}}
        creature = await engine.add_creature(config, llm=ScriptedLLM([]), **settings)
        if by_service:
            service = LocalTerrariumService(engine)
            await initialize_modules(service, creature.creature_id, defaults)
        assert creature.agent.plugins.is_enabled("permgate")
        assert asking.is_off(asking.host_file())
