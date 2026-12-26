"""Unit tests for ``terrarium/creature/kept_inputs.py`` and what uses it."""

import asyncio

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.typed_inputs import left_waiting
from kohakuterrarium.studio.node.attach import chat
from kohakuterrarium.studio.node.attach.input_ops import put_back
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.system.power_cut import Disk
from tests.helpers.waiting import wait_until

# Why no turn opens.
HELD = "held by the test"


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
        creature.agent.loop.hold(HELD)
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
        # Changed and taken back while they are still being written down.
        for number, change in (
            (5, {"type": "input_edit"}),
            (6, {"type": "input_cancel"}),
        ):
            sent = {"content": "typed", "event_id": f"p{number}", "by": "page"}
            connection.handle({"type": "input", **sent})
            connection.handle({**sent, "content": "changed at once", **change})
        await asyncio.sleep(0.2)
        assert await store.run(waiting) == ["first", "changed", "changed at once"]
        left = await store.run(left_waiting, store, "a")

        # That is what the next process gives to the creature, in its order.
        creature.agent._event_inbox.close()
        creature.agent.loop.let_go(HELD)
        put_back(creature, left, send=True)
        await wait_until(lambda: "changed" in str(_said(creature)))
        said = str(_said(creature)[1:])
        assert said.index("first") < said.index("changed") and "third" not in said
        await wait_until(lambda: "cart.py" in str(llm.last_messages))
        # Its record says from where it was sent, the first one says nothing of it.
        rows = await store.run(store.get_events, "a")
        ways = [r.get("way") for r in rows if r["type"].startswith("user_input")]
        assert ways == [None, "phone", "phone", "page"]
    finally:
        await engine.shutdown()


async def test_what_is_told_as_sent_outlasts_a_power_cut(tmp_path, monkeypatch):
    """typed on the page → sent on by another machine → edited → taken back → said in
    a room: each answer comes after its change is safe."""
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        creature = await engine.add_creature(
            AgentConfig(name="a"), llm=ScriptedLLM(["yes"])
        )
        await service.add_channel(creature.graph_id, "room")
        store = creature.agent.session_store
        await store.run(run_state.set_lifecycle, store, live=True)
        disk, told = Disk(store.path, monkeypatch), {}

        def after_a_cut(left):
            path = left.put_at(tmp_path / f"after{len(told)}" / "s.kohakutr")
            found = SessionStore(path)
            try:
                waits = [one["content"] for one in left_waiting(found, "a")]
                return waits, [m["content"] for m in found.get_channel_messages("room")]
            finally:
                found.close(update_status=False)

        client = chat.NoClient()
        client.put_nowait = lambda frame: told.setdefault(frame["type"], disk.cut())
        connection = chat.ChatConnection(
            service,
            client,
            creature,
            session_id=creature.graph_id,
            called="a",
            authority=CommandAuthority(),
        )
        connection.open()
        creature.agent.loop.hold(HELD)

        connection.handle({"type": "input", "content": "one", "event_id": "p1"})
        await wait_until(lambda: "user_input" in told)
        assert after_a_cut(told["user_input"]) == (["one"], [])
        await _type(service, creature, "two", "p2", confirm="s2")
        assert after_a_cut(disk.cut()) == (["one", "two"], [])
        await wait_until(lambda: len(creature.agent._event_inbox) == 2)

        connection.handle({"type": "input_edit", "event_id": "p1", "content": "uno"})
        await wait_until(lambda: "input_edit_ack" in told)
        assert after_a_cut(told["input_edit_ack"]) == (["uno", "two"], [])
        connection.handle({"type": "input_cancel", "event_id": "p1"})
        await wait_until(lambda: "input_cancel_ack" in told)
        assert after_a_cut(told["input_cancel_ack"]) == (["two"], [])

        await service.send_channel_message(creature.graph_id, "room", "three")
        assert after_a_cut(disk.cut()) == (["two"], ["three"])
        await connection.close()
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
