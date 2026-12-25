"""An agent attached to a session records under a name of its own there.

What a turn of an attached agent leaves is in ``tests/integration/sessions/test_session.py``.
"""

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.attach.service import get_attach_state
from kohakuterrarium.session.errors import NotAttachedError
from kohakuterrarium.session.session import Session
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close(update_status=False)


async def build(name):
    config = AgentConfig(name=name, include_tools_in_prompt=False)
    return await Agent.build(config, llm=ScriptedLLM([f"{name} says"]), io="headless")


async def said(store, name):
    events = await store.run(store.get_events, name)
    return [e["content"] for e in events if e["type"] == "text_chunk"]


@pytest.mark.parametrize(
    "agents, own, host",
    [(["saved"], None, "saved"), (["saved"], "live", "live"), (None, None, "host")],
    ids=["saved", "agent", "unknown"],
)
async def test_the_records_are_below_the_host_of_the_session(store, agents, own, host):
    if agents:
        store.init_meta("s", "agent", "/p", "/w", agents)
    session = Session(store, agent=await build(own) if own else None)
    helper = await build("helper")
    session.attach_agent(helper, "reviewer")
    name = f"{host}:attached:reviewer:0"
    assert get_attach_state(helper)["prefix"] == name
    assert store.meta["viewer_default_agent"] == name
    [event] = await store.run(store.get_events, host)
    assert (event["type"], event["agent_name"], event["role"]) == (
        "agent_attached",
        "helper",
        "reviewer",
    )


async def test_each_attachment_has_records_of_its_own(store):
    session = Session(store)
    roles = ["reviewer", "reviewer", "critic"]
    for number, role in enumerate(roles):
        helper = await build(f"helper{number}")
        await helper.start()
        session.attach_agent(helper, role)
        await helper.run("go")
        session.detach_agent(helper)
        await helper.run("after the detachment")
        await helper.stop()
    names = ["reviewer:0", "reviewer:1", "critic:0"]
    assert [await said(store, f"host:attached:{name}") for name in names] == [
        ["helper0 says"],
        ["helper1 says"],
        ["helper2 says"],
    ]


async def test_a_session_detaches_only_its_own_agents(store, tmp_path):
    other = SessionStore(tmp_path / "other.kohakutr")
    helper = await build("helper")
    try:
        Session(other).attach_agent(helper, "reviewer")
        with pytest.raises(NotAttachedError):
            Session(store).detach_agent(helper)
        assert get_attach_state(helper)["session"].store is other
    finally:
        other.close(update_status=False)
