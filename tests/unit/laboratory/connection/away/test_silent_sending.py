"""What a user sends to a creature on a machine from which nothing comes any more."""

import asyncio
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.sessions_v2.creatures.waiting import (
    TypedInput,
    list_waiting_input,
    send_input,
    take_answer_of_input_back,
    take_input_back,
)
from kohakuterrarium.api.routes.sessions_v2.topology import send_session_channel
from kohakuterrarium.api.schemas import ChannelSend
from kohakuterrarium.builtins.tools import waiting as waiting_calls
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.machines.answers.terrarium import broadcast
from kohakuterrarium.machines.answers.terrarium.node import TerrariumNodeAdapter
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.machines.node.host import follow_workers
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.model import version_id
from kohakuterrarium.studio.node.attach.event_stream import (
    StreamOutput,
    session_info_frame,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.channels.channels import send_and_confirm
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.creatures.chat_page import ChatPage
from tests.helpers.machines.lab_sockets import Wire, join, laboratory
from tests.helpers.machines.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

BEAT = 0.5


@asynccontextmanager
async def _creature_far_away(monkeypatch):
    """A creature with a channel on ``w1``, reached over a line that can go dead."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with laboratory(beat=BEAT) as (host,), Wire(host) as wire:
        service = MultiNodeTerrariumService(host=host)
        events = host.membership.subscribe()
        watching = asyncio.create_task(follow_workers(service, events))
        worker = await join(host, "w1", over=wire)
        engine = Terrarium()
        TerrariumRuntimeAdapter(engine, worker)
        TerrariumNodeAdapter(engine, worker)
        await wait_until(lambda: service.connected_nodes() == ("w1",))
        info = await service.add_creature(AgentConfig(name="alice"), on_node="w1")
        await service.add_channel(info.graph_id, "news")

        def heard() -> list[str]:
            """What was typed, one by one; what waited together is one message."""
            history = engine.get_creature(info.creature_id).agent.conversation_history
            said = [_text(m["content"]) for m in history if m["role"] == "user"]
            return [text for one in said for text in one.split("\n\n")]

        async def come_back() -> None:
            wire.cut()
            await wait_until(lambda: service.connected_nodes() == ())
            wire.repair()
            await wait_until(lambda: service.connected_nodes() == ("w1",))

        try:
            yield SimpleNamespace(
                host=host,
                wire=wire,
                service=service,
                info=info,
                heard=heard,
                router=engine.get_creature(info.creature_id).agent.output_router,
                come_back=come_back,
                news=engine._environments[info.graph_id].shared_channels.get("news"),
            )
        finally:
            await service.shutdown()
            watching.cancel()
            await worker.stop()
            await engine.shutdown()


async def test_a_channel_message_waits_for_a_silent_machine(monkeypatch):
    async with _creature_far_away(monkeypatch) as far:

        async def send(text):
            began = time.monotonic()
            request = ChannelSend(content=text)
            answer = await send_session_channel(
                far.info.graph_id, "news", request, far.service
            )
            assert time.monotonic() - began < 3
            assert answer.pop("status") == "sent"
            return answer

        def there():
            return [(m.content, m.message_id) for m in far.news.history]

        one = await send("one")
        assert there() == [("one", one["message_id"])]

        # It arrives, but its confirmation does not.
        far.wire.mute_worker()
        two = await send("two")
        assert two.pop("held_for") == ["w1"]
        far.wire.go_dead()
        three = await send("three")
        assert three.pop("held_for") == ["w1"]

        await far.come_back()
        await wait_until(lambda: len(far.news.history) >= 3, timeout=15)
        four = await send("four")
        assert there() == [
            ("one", one["message_id"]),
            ("two", two["message_id"]),
            ("three", three["message_id"]),
            ("four", four["message_id"]),
        ]
        with pytest.raises(Exception, match="not found") as failure:
            await send_session_channel(
                far.info.graph_id, "olds", ChannelSend(content="x"), far.service
            )
        assert failure.value.status_code == 400


async def test_an_older_machine_gets_a_channel_message_only_once(monkeypatch):
    async with _creature_far_away(monkeypatch) as far:
        far.host._clients["w1"].lab_version = "1.0"
        far.service._remotes["w1"]._timeout = 2.0
        far.wire.mute_worker()
        with pytest.raises(RequestTimeoutError):
            await far.service.send_channel_message(far.info.graph_id, "news", "one")
        await far.come_back()
        await asyncio.sleep(1)
        assert len(far.news.history) <= 1


async def test_what_is_typed_waits_for_a_silent_machine(monkeypatch):
    async with _creature_far_away(monkeypatch) as far:
        page = ChatPage(far.service, far.info)
        page.type("one", "e1")
        await wait_until(lambda: page.of_type("idle"), timeout=10)
        assert far.heard() == ["one"]

        far.wire.mute_worker()
        page.type("two", "e2")
        await wait_until(lambda: "two" in far.heard(), timeout=5)
        far.wire.go_dead()
        page.type("three", "e3")
        page.type("never", "e4")
        page.cancel("e4")
        await wait_until(lambda: len(page.of_type("input_waits")) == 2, timeout=4)
        waits = page.of_type("input_waits")
        assert [(one["event_id"], one["machine"]) for one in waits] == [
            ("e2", "w1"),
            ("e3", "w1"),
        ]
        await far.come_back()
        await wait_until(lambda: page.closed_with is not None)
        assert page.closed_with == 1012

        page = ChatPage(far.service, far.info)
        page.type("four", "e5")
        await wait_until(lambda: "four" in far.heard(), timeout=15)
        assert far.heard() == ["one", "two", "three", "four"]
        assert not any(
            "confirm" in f or f["type"] == "input_taken" for f in page.frames
        )
        await page.leave()


async def test_what_is_typed_arrives_although_the_page_is_closed(monkeypatch):
    async with _creature_far_away(monkeypatch) as far:
        page = ChatPage(far.service, far.info)
        await wait_until(lambda: page.frames, timeout=5)
        # Closed at once: it arrives over the chat or after it, never twice.
        page.type("one", "e1")
        await page.leave()
        await wait_until(lambda: far.heard() == ["one"], timeout=5)

        page = ChatPage(far.service, far.info)
        await wait_until(lambda: page.frames, timeout=5)
        far.wire.go_dead()
        page.type("two", "e2")
        await page.leave()
        await far.come_back()
        await wait_until(lambda: "two" in far.heard(), timeout=15)
        await asyncio.sleep(0.5)
        assert far.heard() == ["one", "two"]


async def test_what_is_typed_is_on_disk_until_its_machine_has_it(monkeypatch, tmp_path):
    async with _creature_far_away(monkeypatch) as far:
        shelf = MessageShelf(tmp_path / "waiting.db").line("typed")
        far.service.messages.keep_on(shelf)

        def on_disk():
            return [
                (one.message["body"]["frame"]["content"], one.message["node"])
                for one in shelf.everything()
            ]

        page = ChatPage(far.service, far.info)
        await wait_until(lambda: page.frames, timeout=5)
        page.type("zero", "e0")
        await wait_until(lambda: far.heard() == ["zero"], timeout=5)
        await wait_until(
            lambda: shelf.shelf.path.exists() and on_disk() == [], timeout=5
        )

        # The machine is silent and the page still open: only the disk has it.
        far.wire.go_dead()
        for text, event_id in (("one", "e1"), ("two", "e2"), ("never", "e3")):
            page.type(text, event_id)
        page._typed.put_nowait(
            {"type": "input_edit", "event_id": "e2", "content": "second"}
        )
        page.cancel("e3")
        wanted = [("one", "w1"), ("second", "w1")]
        await wait_until(lambda: on_disk() == wanted, timeout=5)
        await page.leave()
        assert on_disk() == wanted
        await far.come_back()
        await wait_until(lambda: len(far.heard()) == 3, timeout=15)
        assert far.heard() == ["zero", "one", "second"]
        await wait_until(lambda: on_disk() == [], timeout=5)


async def test_what_is_typed_waits_for_a_machine_that_is_away(monkeypatch):
    async with _creature_far_away(monkeypatch) as far:
        here = (far.info.graph_id, "alice")
        you = CommandAuthority()

        async def type_(text, event_id):
            typed = TypedInput(content=text, event_id=event_id)
            return (await send_input(*here, typed, far.service, you))["waiting"]

        async def waiting():
            answer = await list_waiting_input(*here, far.service)
            return [(one["event_id"], one["content"]) for one in answer["inputs"]]

        # A creature that is there has it at once.
        assert await type_("zero", "e0") is None
        await wait_until(lambda: far.heard() == ["zero"], timeout=5)

        far.wire.cut()
        await wait_until(lambda: far.service.connected_nodes() == ())
        began = time.time()
        one = await type_("one", "e1")
        assert (one["machine"], one["event_id"]) == ("w1", "e1")
        assert began - 1 <= one["typed_at"] <= time.time()
        assert (await type_("one", "e1"))["typed_at"] == one["typed_at"]
        parts = [{"type": "text", "text": "two"}]
        assert await type_(parts, "e2")
        assert await type_("never", "e3")
        assert await waiting() == [("e1", "one"), ("e2", parts), ("e3", "never")]
        back = await take_input_back(*here, "e3", far.service)
        assert back == {"withdrawn": True}
        back = await take_input_back(*here, "e3", far.service)
        assert back == {"withdrawn": False}
        said = ChannelSend(content="to all")
        answer = await send_session_channel(here[0], "news", said, far.service)
        assert answer["held_for"] == ["w1"]
        for session, name in ((here[0], "bob"), ("graph_other", "alice")):
            with pytest.raises(HTTPException) as failure:
                await list_waiting_input(session, name, far.service)
            assert failure.value.status_code == 404

        far.wire.repair()
        await wait_until(lambda: len(far.heard()) >= 3, timeout=15)
        await asyncio.sleep(0.5)
        assert far.heard() == ["zero", "one", "two"]
        await wait_until(lambda: far.news.history, timeout=15)
        assert [m.content for m in far.news.history] == ["to all"]
        assert await waiting() == []


@pytest.mark.parametrize("then", ["comes back", "it is taken back"])
async def test_an_answer_arrives_although_its_page_was_closed(monkeypatch, then):
    async with _creature_far_away(monkeypatch) as far:
        here = (far.info.graph_id, "alice")
        version = version_id("q_c01056", 1)
        question = OutputEvent(
            type="ask_text",
            id=version,
            interactive=True,
            payload={"prompt": "Which colour?", "wait": True},
        )
        asking = asyncio.create_task(far.router.emit_and_wait(question))
        page = ChatPage(far.service, far.info)
        await wait_until(lambda: page.frames, timeout=5)
        far.wire.go_dead()
        page.answer(version, "green")
        await asyncio.sleep(0.1)
        await page.leave()
        # It is no message, so the chat shows none that waits.
        assert (await list_waiting_input(*here, far.service))["inputs"] == []
        if then == "it is taken back":
            await take_answer_of_input_back(*here, version, far.service)
        await far.come_back()
        if then == "comes back":
            reply = await asyncio.wait_for(asking, 15)
            assert reply.values == {"text": "green"}
            assert far.heard() == []
        else:
            await asyncio.sleep(1)
            assert not asking.done()
            asking.cancel()


@pytest.mark.parametrize("gap", ["silent", "away", "away, and it is taken back"])
async def test_an_answer_counts_before_what_was_typed_after_it(monkeypatch, gap):
    """The line typed later is no answer to the question that the user had answered."""
    async with _creature_far_away(monkeypatch) as far:
        here = (far.info.graph_id, "alice")
        version = version_id("q_c01055", 1)
        question = OutputEvent(
            type="ask_text",
            id=version,
            interactive=True,
            payload={"prompt": "Which colour?", "wait": True},
        )
        asking = asyncio.create_task(far.router.emit_and_wait(question))
        page = ChatPage(far.service, far.info)
        await wait_until(lambda: page.frames, timeout=5)
        if gap == "silent":
            far.wire.go_dead()
            page.answer(version, "green")
            typed = {"type": "input", "target": "alice", "event_id": "e1"}
            page._typed.put_nowait({**typed, "content": "and a boat"})
            await wait_until(lambda: page.of_type("input_waits"), timeout=5)
            await far.come_back()
        else:
            far.wire.cut()
            await wait_until(lambda: far.service.connected_nodes() == ())
            given = {"type": "ui_reply", "target": "alice", "event_id": version}
            given |= {"action_id": "submit", "values": {"text": "green"}}
            typed = TypedInput(content="and a boat", event_id="e1", answers=[given])
            await send_input(*here, typed, far.service, CommandAuthority())
            if "taken back" in gap:
                await take_answer_of_input_back(*here, version, far.service)
            far.wire.repair()
        reply = await asyncio.wait_for(asking, 15)
        if "taken back" in gap:
            assert (reply.values, far.heard()) == ({"text": "and a boat"}, [])
        else:
            assert reply.values == {"text": "green"}
            await wait_until(lambda: far.heard() == ["and a boat"], timeout=5)
        await page.leave()


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n\n".join(part["text"] for part in content)


def _frames_of(creature):
    """What a page that shows the creature is sent; each call gives what is new."""
    queue = asyncio.Queue()
    output = StreamOutput(creature.name, queue)
    creature.agent.output_router.add_secondary(output)
    return lambda: [queue.get_nowait() for _ in range(queue.qsize())]


async def test_a_creature_does_not_wait_for_a_silent_machine(monkeypatch):
    """Both creatures run on workers, and the machine of the one written to hangs."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with two_workers(beat=BEAT) as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.list_creatures()
        news = b.agent.environment.shared_channels.get("news")
        frames = _frames_of(b)

        async def on_channel(text):
            message = ChannelMessage(sender="b", sender_id=b.creature_id, content=text)
            return (await send_and_confirm(news, message)).held_for == ()

        async def as_output(text):
            return await engines["w2"]._output_wire_adapter.forward_event(
                target_name="a",
                event={
                    "content": text,
                    "context": {"source": b.creature_id, "turn_index": 4},
                },
                source_creature_id=b.creature_id,
                source_graph_id=b.graph_id,
            )

        assert await on_channel("channel one") and await as_output("output one")
        service.wire.go_dead()
        # At first nobody can know that it hangs; later messages wait for nothing.
        for number, seconds in (("two", 3), ("three", 0.5)):
            for send, kind in ((on_channel, "channel"), (as_output, "output")):
                began = time.monotonic()
                assert not await send(f"{kind} {number}")
                assert time.monotonic() - began < seconds
        # Who looks at b sees that, and who opens it later too.
        waits = {"turn": 4, "to": "a", "machine": "w1"}
        assert session_info_frame(b)["output_waits"] == [waits, waits]
        told = [f["outputs"] for f in frames() if f["type"] == "output_waits"]
        assert told == [[waits], [waits, waits]]

        await service.leave()
        await service.come_back()
        texts = [f"{k} {n}" for k in ("channel", "output") for n in ("two", "three")]
        await wait_until(lambda: all(t in read_by(a) for t in texts), timeout=15)
        await asyncio.sleep(0.5)
        told = read_by(a)
        assert [told.count(text) for text in texts] == [1, 1, 1, 1]
        assert told.index("channel two") < told.index("channel three")
        assert told.index("output two") < told.index("output three")
        assert session_info_frame(b)["output_waits"] == []
        assert [f for f in frames() if f["type"] == "output_waits"][-1]["outputs"] == []


async def test_a_slow_answer_of_a_living_machine_is_waited_for():
    async with two_workers(beat=BEAT) as (service, engines, w1, _w2):
        _a, b = await team_of_two(service, engines)
        adapter = engines["w1"]._broadcast_adapter

        async def slowly(message):
            await asyncio.sleep(4 * BEAT)
            return await adapter._dispatch(message)

        w1.unregister_app_extension(adapter.NAMESPACE)
        w1.register_app_extension(adapter.NAMESPACE, slowly)
        news = b.agent.environment.shared_channels.get("news")
        began = time.monotonic()
        message = ChannelMessage(sender="b", content="take your time")
        assert (await send_and_confirm(news, message)).held_for == ()
        # The clock of Windows goes in steps of 16 ms.
        assert time.monotonic() - began >= 4 * BEAT - 0.05


async def test_a_call_names_the_machine_that_takes_long_to_answer(monkeypatch):
    """Fault: a call stood there for up to 15 s and did not say for whom."""
    for module in (waiting_calls, broadcast):
        monkeypatch.setattr(module, "SAY_AFTER_SECONDS", 0.3)
    async with two_workers(beat=BEAT) as (service, engines, w1, _w2):
        _a, b = await team_of_two(service, engines)
        await service.list_creatures()
        frames, line = _frames_of(b), engines["w2"]._broadcast_adapter
        go_on = asyncio.Event()

        async def use(name, **args):
            context = b.agent.executor._build_tool_context()
            context.job_id = f"{name}_1"
            tool = b.agent.registry.get_tool(name)
            return await tool.execute(args, context=context)

        def waits():
            keys = ("job_id", "waiting_for_tool")
            found = [f for f in frames() if f["type"] == "tool_waiting"]
            return [tuple(one[key] for key in keys) for one in found]

        assert not (await use("send_channel", channel="news", message="quick")).error
        assert waits() == []
        w1.unregister_app_extension(TerrariumNodeAdapter.NAMESPACE)
        on_node = TerrariumNodeAdapter(engines["w1"], w1)
        for adapter in (engines["w1"]._broadcast_adapter, on_node):

            async def slowly(message, adapter=adapter):
                await go_on.wait()
                return await adapter._dispatch(message)

            w1.unregister_app_extension(adapter.NAMESPACE)
            w1.register_app_extension(adapter.NAMESPACE, slowly)

        for name, args in (
            ("send_channel", {"channel": "news", "message": "slow"}),
            ("group_send", {"to": "a", "message": "slow"}),
        ):
            go_on.clear()
            sending = asyncio.create_task(use(name, **args))
            await asyncio.sleep(1)
            assert waits() == [(f"{name}_1", "w1")], name
            if name == "send_channel":
                [(_message, machines)] = line.held_in(b.graph_id)["news"].items()
                assert machines == ["w1"], "the message says it in its room too"
            go_on.set()
            done = await sending
            assert not done.error and "held_for" not in done.output
            assert waits() == [(f"{name}_1", "")]
        assert line.held_in(b.graph_id) == {}
