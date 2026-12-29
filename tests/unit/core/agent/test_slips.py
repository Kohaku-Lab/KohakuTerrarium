"""Unit tests for :mod:`kohakuterrarium.core.agent.slips`."""

import time
from contextlib import closing

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.core.slips.saved import slip_row, slips_key, unread_rows
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder


@pytest.fixture
async def agent():
    agent = Agent(
        AgentConfig(name="a", system_prompt="s"),
        llm=ScriptedLLM(["ok"]),
        input_module=NoneInput(),
        output_module=OutputRecorder(),
    )
    async with agent:
        yield agent


def _last(agent):
    return agent.llm.last_messages[-1]["content"]


async def test_a_slip_waits_without_starting_a_turn_and_is_read_once(agent):
    agent.add_slip("remember this", source="memory")
    assert agent.llm.call_count == 0
    await agent.run("hello")
    assert _last(agent) == "remember this\n\nhello"
    await agent.run("more")
    assert _last(agent) == "more"


async def test_the_same_key_replaces_and_other_slips_stay(agent):
    first = agent.add_slip("old", source="memory", key="k")
    agent.add_slip("other source", source="canvas", key="k")
    agent.add_slip("no key", source="memory")
    agent.add_slip("no key too", source="memory")
    agent.add_slip("new", source="memory", key="k")
    assert not agent.withdraw_slip(first)
    await agent.run("x")
    assert _last(agent) == "other source\n\nno key\n\nno key too\n\nnew\n\nx"


async def test_a_waiting_slip_can_be_withdrawn_a_placed_one_not(agent):
    gone = agent.add_slip("gone", source="memory")
    assert agent.withdraw_slip(gone) and not agent.withdraw_slip(gone)
    kept = agent.add_slip("kept", source="memory")
    await agent.run("x")
    assert _last(agent) == "kept\n\nx"
    assert not agent.withdraw_slip(kept)


async def test_a_slip_of_a_branch_that_is_left_is_dropped(agent, tmp_path):
    agent.attach_session_store(SessionStore(tmp_path / "s.kohakutr"))
    await agent.run("one")
    agent.add_slip("about the first answer", source="memory")
    await agent.regenerate_last_response()
    assert _last(agent) == "one"
    await agent.run("two")
    assert "first answer" not in _last(agent)
    agent.session_store.close()


async def test_a_lasting_slip_waits_while_the_session_is_closed(tmp_path):
    def build(store):
        agent = Agent(
            AgentConfig(name="a", system_prompt="s"),
            llm=ScriptedLLM(["ok"]),
            input_module=NoneInput(),
            output_module=OutputRecorder(),
        )
        agent.attach_session_store(store)
        return agent

    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    before = build(store)
    before.add_slip("gone with the program", source="memory", key="g")
    before.add_slip("old", source="canvas", key="p", lasting=True)
    kept = before.add_slip("changed", source="canvas", key="p", lasting=True)
    store.close()

    store = SessionStore(path)
    after = build(store)
    assert after.waiting_slip("canvas", "p").id == kept
    after.attach_session_store(store)
    async with after:
        await after.run("hello")
        assert _last(after) == "changed\n\nhello"
    store.close()

    store = SessionStore(path)
    assert build(store).waiting_slip("canvas", "p") is None
    store.close()


@pytest.mark.parametrize("told", [True, False])
def test_what_a_slip_waits_for_is_read_from_the_end_of_the_log(tmp_path, told):
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        day_before = time.time() - 86_400
        for _ in range(500):
            store.append_event("a", "text_chunk", {"content": "x", "ts": day_before})
        slip = Slip(text="new", source="canvas")
        store.state[slips_key("a")] = [slip_row(slip)]
        if told:
            store.append_event("a", "slip", slip.payload())
        store.append_event("a", "text_chunk", {"content": "last"})
        read, newest_first = [], store.iter_events_reversed
        store.iter_events_reversed = lambda agent: (
            read.append(event) or event for event in newest_first(agent)
        )
        assert [row["slip_id"] for row in unread_rows(store, "a")] == (
            [] if told else [slip.id]
        )
        assert len(read) < 10


async def test_a_plugin_adds_under_its_own_name(agent):
    context = PluginContext(_host_agent=agent, _plugin_name="recall")
    gone = context.add_slip("gone")
    assert context.withdraw_slip(gone)
    slip_id = context.add_slip("seen", key="k", in_summary=True, meta={"ref": 7})
    await agent.run("x")
    message = agent.controller.conversation.get_messages()[-2]
    (slip,) = placed_slips(message.metadata)
    assert (slip.id, slip.source, slip.key) == (slip_id, "recall", "k")
    assert slip.in_summary and slip.meta == {"ref": 7}
    assert "ref" not in _last(agent)


def test_a_plugin_that_is_not_loaded_adds_nothing():
    assert PluginContext().add_slip("x") == ""
    assert PluginContext().withdraw_slip("") is False
