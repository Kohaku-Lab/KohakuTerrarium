"""The rows of a conversation that goes on, and what a resume makes of them."""

import asyncio
from contextlib import closing

import pytest

from kohakuterrarium import Terrarium, tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import ExecutionMode
from kohakuterrarium.session.store import SessionStore
from tests.helpers.sessions.live_copy import copy_of_live
from tests.helpers.waiting import wait_until
from tests.unit.session.readonly.files import damage

QUESTIONS = [f"question {number}" for number in range(8)]


async def _creature(engine, tmp_path):
    creature = await engine.add_creature(
        AgentConfig(name="a", system_prompt="plain"),
        llm=ScriptedLLM(["an answer"]),
        session=tmp_path / "s.kohakutr",
    )
    creature.agent.compact_manager.config.enabled = False
    creature.agent.compact_manager.config.keep_recent_turns = 2
    return creature.agent


def _said(agent):
    messages = agent.controller.conversation.get_messages()
    return [(m.role, m.content) for m in messages if m.role != "system"]


def _saved(store):
    messages = store.lines.read("a").messages
    return [(m["role"], m["content"]) for m in messages if m["role"] != "system"]


async def _resumed(tmp_path):
    llm = ScriptedLLM(["later"])
    async with await Terrarium.resume(tmp_path / "s.kohakutr", llm=llm) as engine:
        [creature] = engine
        return _said(creature.agent)


async def test_a_step_that_the_file_did_not_take_leaves_no_hole(tmp_path, monkeypatch):
    async with Terrarium() as engine:
        agent = await _creature(engine, tmp_path)
        await agent.run(QUESTIONS[0])
        await agent._session_output.drain()
        lines, failed = agent.session_store.lines, []
        add = lines.add

        def refuses_once(name, row):
            if not failed:
                failed.append(row)
                raise OSError("no room")
            return add(name, row)

        monkeypatch.setattr(lines, "add", refuses_once)
        for text in QUESTIONS[1:3]:
            await agent.run(text)
        said = _said(agent)
        await agent._session_output.drain()
        assert failed
        assert _saved(agent.session_store) == said
    assert await _resumed(tmp_path) == said


async def test_a_slip_behind_the_last_readable_row_stays_on_its_message(tmp_path):
    """The log has a slip that no row tells of, as in a copy made during the turn."""
    async with Terrarium() as engine:
        agent = await _creature(engine, tmp_path)
        agent.add_slip("look at the till", source="note")
        await agent.run(QUESTIONS[0])
        said = _said(agent)
        first, *later = agent.session_store.lines.stored("a")
    assert later
    for number, _ in later:
        damage(tmp_path / "s.kohakutr", "messages", f"l:a:{number:08d}")
    llm = ScriptedLLM(["later"])
    async with await Terrarium.resume(tmp_path / "s.kohakutr", llm=llm) as engine:
        [creature] = engine
        assert _said(creature.agent) == said
        await creature.agent.run(QUESTIONS[1])
        assert str(llm.call_log[-1]).count("look at the till") == 1


@pytest.mark.parametrize("change", ["compacted", "cleared"])
async def test_what_lies_before_a_new_beginning_is_not_needed(tmp_path, change):
    """So a session that was compacted often opens as fast as a short one."""
    async with Terrarium() as engine:
        agent = await _creature(engine, tmp_path)
        for text in QUESTIONS:
            await agent.run(text)
        before = agent.session_store.lines.last("a")
        if change == "compacted":
            agent.compact_manager._llm = ScriptedLLM(["what was said"])
            assert agent.compact_manager.trigger_compact()
            await agent.compact_manager.wait_for_current()
        else:
            await agent.rewind_to(1)
        await agent.run("one more")
        said = _said(agent)
    for number in range(1, before + 1):
        damage(tmp_path / "s.kohakutr", "messages", f"l:a:{number:08d}")
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        assert _saved(store) == said
    assert await _resumed(tmp_path) == said


async def test_a_compaction_while_a_turn_opens_loses_no_question(tmp_path):
    """It ends when the log has the question already and the conversation does not."""
    killed = tmp_path / "killed"

    class Compacts(BasePlugin):
        name = "compacts"

        async def on_event(self, event=None):
            if event.content != "one more":
                return
            assert agent.compact_manager.trigger_compact()
            await agent.compact_manager.wait_for_current()
            await agent._session_output.drain()
            agent.session_store.flush()
            copy_of_live(tmp_path, killed)

    async with Terrarium() as engine:
        agent = await _creature(engine, tmp_path)
        agent.compact_manager._llm = ScriptedLLM(["what was said"])
        for text in QUESTIONS:
            await agent.run(text)
        await agent.add_plugin(Compacts())
        await agent.run("one more")
    said = await _resumed(killed)
    assert "what was said" in str(said)
    assert [text for _, text in said].count("one more") == 1, said


@pytest.mark.parametrize("tool_format", ["native", "bracket"])
async def test_a_stop_while_an_answer_is_written_loses_no_result(tmp_path, tool_format):
    """A job in the background ends meanwhile; it is told once, however often KT starts."""
    ends, writes, never = asyncio.Event(), asyncio.Event(), asyncio.Event()

    @tool(execution_mode=ExecutionMode.BACKGROUND)
    async def nap() -> str:
        """Sleep. Use it when told to."""
        await ends.wait()
        return "slept well"

    @tool
    async def look() -> str:
        """Look. Use it when told to."""
        return "seen"

    class Calls(ScriptedLLM):
        async def chat(self, messages, **kwargs):
            self.last_tool_calls = []
            if "seen" in str(messages):
                yield "half"
                writes.set()
                await never.wait()
            elif tool_format == "native":
                self.last_tool_calls = [
                    NativeToolCall("c1", "nap", "{}"),
                    NativeToolCall("c2", "look", "{}"),
                ]
                yield "Now."
            else:
                yield "[/nap]\n[nap/]\n[/look]\n[look/]\n"

    async with Terrarium() as engine:
        creature = await engine.add_creature(
            AgentConfig(name="a", system_prompt="plain", tool_format=tool_format),
            llm=Calls(["x"]),
            tools=[nap, look],
            session=tmp_path / "s.kohakutr",
        )
        running = asyncio.create_task(creature.agent.run(QUESTIONS[0]))
        await asyncio.wait_for(writes.wait(), 30)
        ends.set()
        store = creature.agent.session_store
        await wait_until(lambda: "slept well" in str(store.get_events("a")))
    await asyncio.gather(running, return_exceptions=True)
    for _ in range(2):
        assert str(await _resumed(tmp_path)).count("slept well") == 1


async def test_half_an_answer_is_told_once_after_a_restart(tmp_path):
    began = asyncio.Event()

    class BreaksOff(ScriptedLLM):
        async def chat(self, messages, **kwargs):
            yield "half"
            began.set()
            await asyncio.Event().wait()

    async with Terrarium() as engine:
        agent = await _creature(engine, tmp_path)
        await agent.run(QUESTIONS[0])
        agent.llm = agent.controller.llm = BreaksOff()
        running = asyncio.create_task(agent.run(QUESTIONS[1]))
        await asyncio.wait_for(began.wait(), 30)
    await asyncio.gather(running, return_exceptions=True)
    said = [text for _, text in await _resumed(tmp_path)]
    assert said[-2:] == [QUESTIONS[1], "half"]
