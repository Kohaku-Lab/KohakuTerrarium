"""Unit tests for ``terrarium/creature/kept_inputs.py`` and what uses it."""

import asyncio

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.session.typed_inputs import left_waiting
from kohakuterrarium.studio.node.attach import chat
from kohakuterrarium.studio.node.attach.input_ops import put_back
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


def _said(creature):
    messages = creature.agent.controller.conversation.to_messages()
    return [m["content"] for m in messages if m["role"] == "user"]


def _type(service, creature, text, input_id, **frame):
    return chat.take_input(
        service,
        session_id=creature.graph_id,
        creature_id=creature.creature_id,
        called=creature.name,
        authority=CommandAuthority.identity(CommandAuthority()),
        frame={"type": "input", "content": text, "event_id": input_id, **frame},
    )


async def test_an_input_runs_once_and_waits_on_disk_meanwhile(tmp_path, monkeypatch):
    engine = Terrarium(session_dir=str(tmp_path))
    service = LocalTerrariumService(engine)
    llm = ScriptedLLM(["one", "two", "three"])
    try:
        creature = await engine.add_creature(AgentConfig(name="a"), llm=llm)
        store = creature.agent.session_store
        await store.run(run_state.set_lifecycle, store, live=True)

        def waiting():
            return [one["content"] for one in left_waiting(store, "a")]

        await _type(service, creature, "hello", "p1", confirm="s1")
        await wait_until(lambda: _said(creature) == ["hello"])
        await wait_until(lambda: not creature.agent.is_processing)
        # The next process has seen nothing yet, and the host sends it again.
        monkeypatch.setattr(chat, "_taken", SeenMessages())
        await _type(service, creature, "hello", "p1", confirm="s1")
        await asyncio.sleep(0.2)
        assert _said(creature) == ["hello"] and await store.run(waiting) == []

        # While no turn may begin, what is typed waits on disk too.
        creature.agent._consumer_resume.clear()
        for number, text in enumerate(("first", "second", "third"), 2):
            frame = {"viewing": {"path": "cart.py"}} if text == "first" else {}
            frame["by"] = "phone"
            await _type(
                service, creature, text, f"p{number}", confirm=f"s{number}", **frame
            )
        await wait_until(lambda: len(creature.agent._event_inbox) == 3)
        connection = chat.ChatConnection(
            service,
            chat.NoClient(),
            creature,
            session_id=creature.graph_id,
            called="a",
            authority=CommandAuthority(),
        )
        connection.handle(
            {"type": "input_edit", "event_id": "p3", "content": "changed"}
        )
        connection.handle({"type": "input_cancel", "event_id": "p4"})
        await asyncio.sleep(0.2)
        assert await store.run(waiting) == ["first", "changed"]
        left = await store.run(left_waiting, store, "a")

        # That is what the next process gives to the creature, in its order.
        creature.agent._event_inbox.drain_all()
        creature.agent._consumer_resume.set()
        put_back(creature, left, send=True)
        await wait_until(lambda: "changed" in str(_said(creature)))
        said = str(_said(creature)[1:])
        assert said.index("first") < said.index("changed") and "third" not in said
        await wait_until(lambda: "cart.py" in str(llm.last_messages))
        # Its record says from where it was sent, the first one says nothing of it.
        rows = await store.run(store.get_events, "a")
        ways = [r.get("way") for r in rows if r["type"].startswith("user_input")]
        assert ways == [None, "phone", "phone"]
    finally:
        await engine.shutdown()


async def test_an_unsent_input_waits_for_the_user_to_send_it_or_take_it_back(tmp_path):
    engine = Terrarium(session_dir=str(tmp_path))
    service = LocalTerrariumService(engine)
    try:
        creature = await engine.add_creature(
            AgentConfig(name="a"), llm=ScriptedLLM(["yes"])
        )
        store, frames = creature.agent.session_store, []
        client = chat.NoClient()
        client.put_nowait = frames.append
        connection = chat.ChatConnection(
            service,
            client,
            creature,
            session_id=creature.graph_id,
            called="a",
            authority=CommandAuthority(),
        )

        def shown():
            waiting = creature.agent.waiting_events
            return [one["preview"] for one in waiting if one.get("unsent")]

        def on_disk():
            return [one["id"] for one in left_waiting(store, "a")]

        connection.open()
        parts = [{"type": "text", "text": "two"}]
        put_back(
            creature,
            [
                {"id": "p1", "content": "one", "boot_id": "before", "ts": 1.0},
                {"id": "p2", "content": parts, "boot_id": "before", "ts": 1.0},
            ],
            send=False,
        )
        await wait_until(lambda: len(on_disk()) == 2)
        assert shown() == ["one", "two"] and _said(creature) == []

        connection.handle({"type": "input_cancel", "target": "a", "event_id": "p1"})
        connection.handle({"type": "input_send", "target": "a", "event_id": "p1"})
        # Two clicks, or two pages, send it once.
        for _ in range(2):
            connection.handle({"type": "input_send", "target": "a", "event_id": "p2"})
        await wait_until(lambda: _said(creature) == [parts])
        await wait_until(lambda: not creature.agent.is_processing)
        await wait_until(lambda: on_disk() == [])
        assert shown() == [] and _said(creature) == [parts]
        kinds = [(f["type"], f.get("status"), f.get("event_id")) for f in frames]
        assert ("input_cancel_ack", "cancelled", "p1") in kinds
        assert ("user_input", None, "p2") in kinds
        await connection.close()
    finally:
        await engine.shutdown()
