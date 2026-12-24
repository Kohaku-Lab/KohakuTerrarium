"""Unit tests for extension instance injection (E7) —
:mod:`core.agent_extensions` + :mod:`modules.tool.function`.

Pins the headline contracts:

- ``@kt.tool`` turns a plain function into a working agent tool.
- ``Agent.build(tools=[...])`` puts injected tools in the INITIAL
  system prompt; ``agent.add_tool`` refreshes the live prompt.
- ``add_plugin`` after ``start()`` fires ``on_load`` (it never did).
- The plugin constructor contract is ONE spelling: ``cls(**options)``.
"""

import kohakuterrarium as kt
from kohakuterrarium.bootstrap.plugins import _load_one
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.llm.tools.build import build_tool_schemas
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.modules.tool.origin import ToolOrigin


def _cfg(tmp_path, name="ext_agent"):
    return AgentConfig(
        name=name,
        system_prompt="You are a test agent.",
        include_hints_in_prompt=False,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )


@kt.tool
def add_numbers(a: int, b: int) -> str:
    """Add two integers."""
    return str(a + b)


class TestFunctionTool:

    async def test_sync_function_executes_through_executor(self):
        executor = Executor()
        executor.register_tool(add_numbers)
        job_id = await executor.submit("add_numbers", {"a": 2, "b": 40})

        result = await executor.wait_for(job_id)

        assert result is not None
        assert result.output == "42"
        assert result.error is None

    async def test_missing_required_arg_is_error(self):
        result = await add_numbers.execute({"a": 1})
        assert result.error and "b" in result.error

    async def test_exception_becomes_tool_error(self):
        @kt.tool
        def boom() -> str:
            raise RuntimeError("nope")

        result = await boom.execute({})
        assert result.error and "nope" in result.error


class TestConstructorInjection:
    async def test_tools_land_in_initial_prompt_and_work(self, tmp_path):
        agent = await kt.Agent.build(
            _cfg(tmp_path),
            llm=ScriptedLLM(["[/add_numbers]a=1 b=2[add_numbers/]", "Done: 3"]),
            tools=[add_numbers],
        )
        # In the registry AND on the wire. Native providers carry the
        # inventory as schema, so the prompt no longer repeats it.
        assert "add_numbers" in agent.registry.list_tools()
        schemas = build_tool_schemas(agent.registry)
        assert "add_numbers" in {s.name for s in schemas}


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

    async def test_add_tool_refreshes_live_prompt(self, tmp_path):
        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        await agent.start()
        try:
            assert "add_numbers" not in agent.registry.list_tools()
            agent.add_tool(add_numbers)
            # Registry + executor + the schemas the next call will carry.
            assert "add_numbers" in agent.registry.list_tools()
            schemas = build_tool_schemas(agent.registry)
            assert "add_numbers" in {s.name for s in schemas}
        finally:
            await agent.stop()

    async def test_add_tool_origin_defaults_to_runtime_and_can_be_given(self, tmp_path):
        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        agent.add_tool(add_numbers)
        assert agent.registry.get_origin("add_numbers").label == "runtime"
        agent.add_tool(add_numbers, origin=ToolOrigin("mcp", "sandbox-lab"))
        assert agent.registry.get_origin("add_numbers").label == "mcp:sandbox-lab"
        agent.add_tool(add_numbers)
        assert agent.registry.get_origin("add_numbers").label == "runtime"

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

    async def test_add_plugin_contributes_user_command_and_disable_removes(
        self, tmp_path
    ):
        # A plugin's user-command contribution enters the live registry on add
        # and leaves it on disable (design §11.3).
        class _Cmd:
            name = "probecmd"

        class UserCmdPlugin(BasePlugin):
            name = "usercmd_probe"

            def contribute_user_commands(self):
                return {"probecmd": _Cmd()}

        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        await agent.start()
        try:
            assert "probecmd" not in agent.list_user_commands()
            await agent.add_plugin(UserCmdPlugin())
            assert "probecmd" in agent.list_user_commands()
            agent.plugins.disable("usercmd_probe")
            assert "probecmd" not in agent.list_user_commands()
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
            names = [getattr(p, "name", "") for p in agent.plugins._plugins]
            assert names.count("dup_probe") == 1
            assert "dupcmd" in agent.list_user_commands()
        finally:
            await agent.stop()


class TestPluginConstructorContract:
    def test_no_loader_path_uses_kwargs_contract(self, tmp_path, monkeypatch):
        # Both load paths must call ``cls(**options)`` — the no-loader
        # path used ``cls(options=options)``, silently dropping every
        # plugin written for the documented contract.
        import sys
        import textwrap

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


class TestAsyncContextManager:

    async def test_async_with_starts_and_stops(self, tmp_path):
        # The Agent.build docstring promises ``async with agent`` — pin it.
        agent = await kt.Agent.build(_cfg(tmp_path), llm=ScriptedLLM(["x"]))
        assert agent.is_running is False
        async with agent as a:
            assert a is agent
            assert agent.is_running is True
        assert agent.is_running is False
