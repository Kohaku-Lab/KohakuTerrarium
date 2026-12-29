"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.messages`."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import EventNotice
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.messages import MessageActions
from kohakuterrarium.terminal.ktui.remote.absence import Absence
from kohakuterrarium.terminal.ktui.view.state import Message
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.core.agent.turn.test_inbound import message_from


class _View:
    def __init__(self):
        self.jobs = {}
        self.reset()

    def reset(self, on_screen=True):
        self.rendered = []
        self.versions = {}
        self.usage = Usage()

    def render(self, kind, *args):
        self.rendered.append((kind, *args))

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def _entry(creature, view):
    output = SimpleNamespace(follow_machine=lambda: None)
    return SimpleNamespace(
        creature=creature, agent=creature.agent, view=view, output=output
    )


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
        await creature.run("first wording", timeout=30)
        await creature.run("follow-up", timeout=30)
        await agent.edit_and_rerun(1, "second wording", turn_index=1)
        await creature.run("other follow-up", timeout=30)
        await agent.select_branch(1, 1)

        entry = _entry(creature, _View())
        entry.view.usage.add({"prompt_tokens": 1000, "cost_usd": 0.5})
        shell = SimpleNamespace(
            entries={creature.creature_id: entry},
            mode="fullscreen",
            app=SimpleNamespace(batch=nullcontext),
            refresh=lambda: None,
            composing=SimpleNamespace(end_edit=lambda: None),
            chrome=SimpleNamespace(chatting=True),
            _sending={},
        )
        turns = []
        shell.spawn = turns.append
        actions = MessageActions(shell)
        if action == "retry":
            await actions.retry(entry, 2)
            last = "follow-up"
        else:
            actions.editing = (creature.creature_id, 2)
            assert await actions.submit_edit("new follow-up")
            await turns[0]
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


@pytest.mark.parametrize("name", ["retry", "edit", "prev"])
async def test_what_needs_a_machine_that_is_away_leaves_the_transcript(name):
    asked, told, typed = [], [], []
    view = _View()
    view.messages = {1: Message("assistant", "A1", 1, None)}
    view.rendered = ["what was said"]
    creature = SimpleNamespace(creature_id="far", absence=Absence("desk", 0, ""))
    agent = SimpleNamespace(session_store=object())
    entry = SimpleNamespace(creature=creature, agent=agent, view=view)
    shell = SimpleNamespace(
        entries={"far": entry},
        app=SimpleNamespace(notify=lambda text, *_: told.append(text)),
        composer=SimpleNamespace(update=lambda value: typed.append(value)),
        spawn=asked.append,
    )
    actions = MessageActions(shell)
    assert actions.handle(f"msg:{name}", 1)
    assert told == ["desk is away"] and not asked and actions.editing is None
    # An edit that was begun before stays in the composer.
    actions.editing = ("far", 1)
    assert await actions.submit_edit("new words")
    assert actions.editing == ("far", 1) and typed == ["new words"]
    assert view.rendered == ["what was said"]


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
        await creature.run("hi", timeout=30)
        await creature.run("question", timeout=30)
        event = message_from("ann", "a note")
        shown = {"from": "ann", "content_preview": "a note"}
        event.notice = EventNotice("wire_inbound", "Inbound from ann", shown)
        await agent.inject_event(event)
        await creature.run("go on", timeout=30)

        view = _View()
        entry = _entry(creature, view)
        shell = SimpleNamespace(
            entries={creature.creature_id: entry},
            mode="fullscreen",
            app=SimpleNamespace(batch=nullcontext),
            refresh=lambda: None,
            chrome=SimpleNamespace(chatting=True),
            _sending={},
        )
        await MessageActions(shell).retry(entry, 2)
        while_it_ran = view.rendered
        drawn = [row for row in while_it_ran if row[0] in ("user_message", "inbound")]
        assert [row[0] for row in drawn] == ["user_message", "user_message", "inbound"]
        assert "a note" in str(drawn[-1])
        assert "first" not in str(while_it_ran)
        sent = [m["content"] for m in agent.llm.call_log[-1]][1:]
        assert sent == ["hi", "A1", "question", "early", "[direct from ann] a note"]
