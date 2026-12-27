"""What code of the user adds to an agent: tools, prompt texts and plugins."""

import sys
import textwrap

import kohakuterrarium as kt
from kohakuterrarium.bootstrap.plugins import _load_one
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.testing.llm import ScriptedLLM


def _cfg(tmp_path, name="ext_agent"):
    return AgentConfig(
        name=name,
        system_prompt="You are a test agent.",
        include_hints_in_prompt=False,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )


async def test_exception_becomes_tool_error():
    @kt.tool
    def boom() -> str:
        raise RuntimeError("nope")

    result = await boom.execute({})
    assert result.error and "nope" in result.error


class TestRuntimeAdds:
    async def test_public_prompt_edits_survive_managed_refreshes(self, tmp_path):
        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM([]))
        agent.set_system_prompt_section("graph", "GRAPH-A")
        agent.update_system_prompt("PUBLIC-A")
        agent.update_system_prompt("PUBLIC-B")
        agent.set_system_prompt_section("graph", "GRAPH-B")
        prompt = agent.get_system_prompt()
        assert "GRAPH-A" not in prompt
        for part in ("GRAPH-B", "PUBLIC-A", "PUBLIC-B"):
            assert prompt.count(part) == 1
        assert agent._controller_config.system_prompt == prompt
        agent.update_system_prompt("REPLACEMENT", replace=True)
        assert agent.get_system_prompt() == "REPLACEMENT"
        agent.set_system_prompt_section("graph", "GRAPH-C")
        agent.update_system_prompt("PUBLIC-C")
        agent.refresh_system_prompt()
        assert agent.get_system_prompt() == "REPLACEMENT\n\nGRAPH-C\n\nPUBLIC-C"
        assert (
            agent._create_controller().conversation.get_system_message().content
            == agent.get_system_prompt()
        )

    async def test_add_plugin_after_start_gets_on_load(self, tmp_path):
        loads: list[str] = []

        class LateProbe(BasePlugin):
            name = "late_probe"

            async def on_load(self, context=None):
                loads.append("loaded")

        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        await agent.start()
        try:
            await agent.add_plugin(LateProbe())
            # E7 fix: post-start registration used to never fire on_load.
            assert loads == ["loaded"]
        finally:
            await agent.stop()

    async def test_add_plugin_replaces_same_named_disabled_instance(self, tmp_path):
        # Regression: a same-named plugin registered *disabled* (as packages do
        # for installed-but-not-enabled plugins) must not shadow a subsequent
        # enabled add_plugin — the add replaces it, and its command appears.
        class _Cmd:
            name = "dupcmd"

        class DupPlugin(BasePlugin):
            name = "dup_probe"

            def contribute_user_commands(self):
                return {"dupcmd": _Cmd()}

        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        await agent.start()
        try:
            # Simulate a package having registered it disabled.
            agent.plugins.register(DupPlugin())
            agent.plugins.disable("dup_probe")
            assert "dupcmd" not in agent.list_user_commands()
            await agent.add_plugin(DupPlugin())
            # Exactly one active instance now, contributing its command.
            names = [p["name"] for p in agent.plugins.list_plugins()]
            assert names.count("dup_probe") == 1
            assert "dupcmd" in agent.list_user_commands()
        finally:
            await agent.stop()


class TestPluginConstructorContract:
    def test_no_loader_path_uses_kwargs_contract(self, tmp_path, monkeypatch):
        # Both load paths must call ``cls(**options)`` — the no-loader
        # path used ``cls(options=options)``, silently dropping every
        # plugin written for the documented contract.
        mod_dir = tmp_path / "mods"
        mod_dir.mkdir()
        (mod_dir / "kwplug.py").write_text(
            textwrap.dedent("""
                from kohakuterrarium.modules.plugin.base import BasePlugin

                class KwPlugin(BasePlugin):
                    name = "kwplug"

                    def __init__(self, threshold=0):
                        self.threshold = threshold
                """),
            encoding="utf-8",
        )
        monkeypatch.syspath_prepend(str(mod_dir))
        plugin = _load_one(
            {
                "name": "kwplug",
                "module": "kwplug",
                "class": "KwPlugin",
                "options": {"threshold": 7},
            },
            loader=None,
            strict=True,
        )
        sys.modules.pop("kwplug", None)
        assert plugin is not None
        assert plugin.threshold == 7
