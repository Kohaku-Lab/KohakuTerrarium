"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.messages`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.ktui.messages import MessageActions
from kohakuterrarium.builtins.ktui.spent import Usage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import EventNotice
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.core.agent.turn.test_inbound import message_from


class _View:
    def __init__(self):
        self.reset()

    def reset(self, on_screen=True):
        self.rendered = []
        self.versions = {}
        self.usage = Usage()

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
        entry.view.usage.add({"prompt_tokens": 1000, "cost_usd": 0.5})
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
        # Drawing the transcript again is no new use of tokens.
        used = entry.view.usage
        assert (used.tokens_in, used.cost["cost_usd"]) == (1000, 0.5)


async def test_a_retry_shows_and_sends_what_joined_the_turn(tmp_path):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            AgentConfig(name="alice", system_prompt="plain"),
            llm=ScriptedLLM(["A1", "early", "first", "A3", "again"]),
            io="headless",
            pwd=str(tmp_path),
            start=True,
        )
        agent = creature.agent
        await creature.run("hi", timeout=8)
        await creature.run("question", timeout=8)
        event = message_from("ann", "a note")
        shown = {"from": "ann", "content_preview": "a note"}
        event.notice = EventNotice("wire_inbound", "Inbound from ann", shown)
        await agent.inject_event(event)
        await creature.run("go on", timeout=8)

        screens = []
        view = _View()
        view.reset = lambda *_: (screens.append(view.rendered), _View.reset(view))
        entry = SimpleNamespace(creature=creature, agent=agent, view=view)
        shell = SimpleNamespace(
            entries={creature.creature_id: entry},
            mode="fullscreen",
            refresh=lambda: None,
            chrome=SimpleNamespace(chatting=True),
            _sending={},
        )
        await MessageActions(shell).retry(entry, 2)
        [_, while_it_ran] = screens
        drawn = [row for row in while_it_ran if row[0] in ("user_message", "inbound")]
        assert [row[0] for row in drawn] == ["user_message", "user_message", "inbound"]
        assert "a note" in str(drawn[-1])
        assert "first" not in str(while_it_ran)
        sent = [m["content"] for m in agent.llm.call_log[-1]][1:]
        assert sent == ["hi", "A1", "question", "early", "[direct from ann] a note"]
