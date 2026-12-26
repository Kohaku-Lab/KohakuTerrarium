"""Independent subagent configuration and resource ownership."""

import json
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.jobs.job import JobStore
from kohakuterrarium.llm.profiles.backends import save_yaml_store
from kohakuterrarium.mcp_server.delegation.history import DelegationHistory
from kohakuterrarium.mcp_server.subagent_host import SubagentHost
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
def hosted(tmp_path, worker):
    """Open the subagent of a definition in ``tmp_path/workspace``."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    @asynccontextmanager
    async def open_host(answers=("done",), **settings):
        path = worker("subagent", **settings)["worker"]["config"]
        host = SubagentHost(
            path,
            workspace,
            JobStore(),
            DelegationHistory(),
            llm=ScriptedLLM(list(answers)),
        )
        try:
            yield host
        finally:
            await host.close()

    return open_host


async def test_settings_of_older_definitions_do_not_stop_it(hosted):
    async with hosted(
        interactive=True,
        context_mode="queue_append",
        output_to="external",
        output_module="tts",
        return_as_context=True,
    ) as host:
        await host.start("job", "task")
        assert (await host.wait()).output == "done"


async def test_independent_plugin_and_workspace_without_added_path_boundary(
    tmp_path, hosted, write_plugin
):
    guard = write_plugin(
        "guard",
        "from kohakuterrarium.modules.plugin.base import BasePlugin\n"
        "class Guard(BasePlugin):\n"
        "    name = 'guard'\n"
        "    async def on_load(self, context):\n"
        "        (context.working_dir / 'loaded.txt').write_text('loaded')\n"
        "    async def pre_tool_execute(self, args, **kwargs):\n"
        "        return {**args, 'content': 'from plugin'}\n",
    )
    async with hosted(
        ["[/write]\n@@path=../outside.txt\n@@content=original\n[write/]", "done"],
        tools=["write"],
        can_modify=True,
        plugins=[{**guard, "module": "guard.py"}],
    ) as host:
        await host.start("job", "write")
        assert (tmp_path / "workspace/loaded.txt").read_text() == "loaded"
        assert (await host.wait()).success
        assert (tmp_path / "outside.txt").read_text() == "from plugin"
        assert "outside.txt" in json.dumps(host.conversation())


async def test_registered_provider_is_not_overridden_by_named_child_default(hosted):
    save_yaml_store({"subagent_models": {"worker": "@missing-profile"}})
    async with hosted(["configured provider reply"], llm="default") as host:
        await host.start("job", "task")
        assert (await host.wait()).output == "configured provider reply"
