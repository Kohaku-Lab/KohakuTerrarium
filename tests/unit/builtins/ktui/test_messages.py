"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.messages`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.ktui.messages import MessageActions
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.testing.llm import ScriptedLLM


class _View:
    def __init__(self):
        self.reset()

    def reset(self, on_screen=True):
        self.rendered = []
        self.versions = {}
        self.usage = SimpleNamespace()

    def render(self, kind, *args):
        self.rendered.append((kind, *args))

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


@pytest.mark.parametrize("action", ["retry", "edit"])
async def test_rerun_starts_from_the_version_on_screen(tmp_path, action):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            AgentConfig(name="alice", system_prompt="plain"),
            llm=ScriptedLLM(["A1", "A2", "A1b", "A2b", "A3"]),
            io="headless",
            pwd=str(tmp_path),
            start=True,
        )
        agent = creature.agent
        await creature.run("first wording", timeout=8)
        await creature.run("follow-up", timeout=8)
        await agent.edit_and_rerun(1, "second wording", turn_index=1)
        await creature.run("other follow-up", timeout=8)
        await agent.select_branch(1, 1)

        entry = SimpleNamespace(creature=creature, agent=agent, view=_View())
        shell = SimpleNamespace(
            entries={creature.creature_id: entry},
            mode="fullscreen",
            refresh=lambda: None,
            composing=SimpleNamespace(end_edit=lambda: None),
            chrome=SimpleNamespace(chatting=True),
            _sending={},
        )
        actions = MessageActions(shell)
        if action == "retry":
            await actions.retry(entry, 2)
            last = "follow-up"
        else:
            actions.editing = (creature.creature_id, 2)
            assert await actions.submit_edit("new follow-up")
            last = "new follow-up"

        sent = [
            m.content
            for m in agent.controller.conversation.get_messages()
            if m.role != "system"
        ]
        assert sent == ["first wording", "A1", last, "A3"]
        assert not [args for args in entry.view.rendered if args[0] == "error"]
