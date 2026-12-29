"""What another creature sent is in the session file until the log has it."""

import asyncio

import kohakuterrarium.session.unread_mail as unread_mail
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.session.readonly.logged import logged_among
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


class _AtTheEnd(BasePlugin):
    """Do something once while a turn ends, too late to join it."""

    name = "at_the_end"

    def __init__(self, act):
        super().__init__()
        self._act = act

    async def on_turn_end(self, *args, **kwargs):
        act, self._act = self._act, None
        if act is not None:
            await act()


async def test_a_message_is_unread_or_in_the_log_at_every_moment(tmp_path, monkeypatch):
    """A program killed between two turns would otherwise lose what waits."""
    keep, seen, lost, sent = unread_mail.keep, set(), [], []

    def watched(store, name, waiting):
        keep(store, name, waiting)
        ids = {one["id"] for one in waiting}
        lost.extend(seen - ids - logged_among(store, name, seen))
        seen.update(ids)

    async def send():
        message = TriggerEvent(
            type=EventType.CHANNEL_MESSAGE,
            content="news",
            context={"sender": "bob", "channel": "news"},
        )
        sent.append(asyncio.create_task(agent.inject_event(message)))
        await wait_until(lambda: seen)

    monkeypatch.setattr(unread_mail, "keep", watched)
    agent = await Agent.build(
        AgentConfig(
            name="alice",
            agent_path=tmp_path,
            system_prompt="x",
            include_hints_in_prompt=False,
            input=InputConfig(type="none"),
            output=OutputConfig(type="none"),
        ),
        llm=ScriptedLLM(["one", "two"]),
        pwd=tmp_path,
        io="headless",
        plugins=[_AtTheEnd(send)],
    )
    store = SessionStore(tmp_path / "s.kohakutr")
    agent.attach_session_store(store)
    await agent.start()
    try:
        await asyncio.wait_for(agent.inject_input("hello"), 30)
        await asyncio.wait_for(asyncio.gather(*sent), 30)
        # It waits in the turn that was ending; the next one reads it.
        async with asyncio.timeout(30):
            while await store.run(unread_mail.left_unread, store, "alice"):
                await asyncio.sleep(0.01)
        assert seen and not lost
    finally:
        await agent.stop()
        store.close()
