"""What a creature says in a channel before the others can listen to it again."""

import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.studio.manage.afar.there as managed_there
import kohakuterrarium.terrarium.multi_node.group.node as group_node
from kohakuterrarium.api import deps
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import (
    get_present_service,
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.node import take_in
from kohakuterrarium.api.restore.boot import restore_on_boot
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.machines.answers import (
    TerrariumBroadcastAdapter,
    TerrariumOutputWireAdapter,
)
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.channels.channels import send_and_confirm
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from kohakuterrarium.terrarium.tools.context import waiting_messages
from tests.helpers.machines.host_and_worker import another_worker, host_and_worker
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


def _channel(engine, name):
    (creature,) = [one for one in engine.list_creatures() if one.name == name]
    return creature, engine._environments[creature.graph_id].shared_channels.get("talk")


async def _say(engine, name, *texts):
    creature, channel = _channel(engine, name)
    for text in texts:
        await channel.send(ChannelMessage(name, text, sender_id=creature.creature_id))


async def _team(one):
    """``lead`` on this computer and ``far`` on the other hear each other."""
    made = {}
    for name, where in (("lead", {}), ("far", {"on_node": "w1"})):
        config = AgentConfig(name=name)
        session = await lifecycle.start_creature(one.service, config=config, **where)
        made[name] = session.creatures[0]["creature_id"]
    for sender, hearer in (("lead", "far"), ("far", "lead")):
        await one.service.connect(made[sender], made[hearer], channel="talk")
    await one.service.list_creatures()
    lead, far = one.node.engine.get_creature(made["lead"]), one.engine.get_creature(
        made["far"]
    )
    copy = one.service.mirror.path_of(far.graph_id)
    await wait_until(lambda: copy.exists())
    await one.service.saved_teams.settled()
    return lead, far


async def _end_worker_process(one, session_id):
    """Its sessions end, and the next process has heard of nobody yet."""
    await unload_session_graph(one.engine, session_id)
    await one.leave()
    one.engine._broadcast_adapter.detach()
    TerrariumBroadcastAdapter(one.engine, one.client)
    one.client._instance = "the next process"


@pytest.mark.parametrize("speaker", ["far", "lead"])
async def test_they_arrive_once_and_in_order(tmp_path, monkeypatch, speaker):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    adopt = Terrarium.adopt_session

    async def adopt_and_speak(engine, *args, **how):
        done = await adopt(engine, *args, **how)
        if any(one.name == speaker for one in engine.list_creatures()):
            await _say(engine, speaker, "one", "two")
        return done

    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, far = await _team(one)
        saved = Path(lead.agent.session_store.path)
        await _end_worker_process(one, far.graph_id)
        if speaker == "lead":
            await one.restart_host()
        monkeypatch.setattr(Terrarium, "adopt_session", adopt_and_speak)
        if speaker == "lead":
            await resume_session(one.service, saved, restore_runs=False)
            await bring_back(one.service, saved)
        await one.come_back()
        await take_in(one.service, "w1")

        engines = {"lead": one.node.engine, "far": one.engine}
        await _say(engines.pop(speaker), speaker, "three")
        ((name, engine),) = engines.items()
        _hearer, channel = _channel(engine, name)

        def heard():
            return [one.content for one in channel.history if one.sender == speaker]

        await wait_until(lambda: "three" in heard())
        assert heard() == ["one", "two", "three"]


async def test_a_machine_that_joins_while_the_hearer_starts_is_heard(
    tmp_path, monkeypatch
):
    """Fault: a session of which only the first creature ran again, without its
    channels, counted as one that had left the channel, and heard it never again."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    add, halfway, go_on = Terrarium.add_creature, asyncio.Event(), asyncio.Event()

    async def add_slowly(engine, config, **how):
        if how.get("name") == "late":
            halfway.set()
            await go_on.wait()
        return await add(engine, config, **how)

    async with host_and_worker(tmp_path, monkeypatch) as one:
        async with another_worker(one, "w2", tmp_path / "w2") as engine:
            made = {}
            for name, node in (("tom", "w1"), ("lea", "w2")):
                session = await lifecycle.start_creature(
                    one.service, config=AgentConfig(name=name), on_node=node
                )
                made[name] = session.creatures[0]["creature_id"]
            session_id = engine.get_creature(made["lea"]).graph_id
            await engine.add_creature(AgentConfig(name="late"), graph=session_id)
            await one.service.list_creatures()
            await one.service.connect(made["tom"], made["lea"], channel="talk")
            await _say(one.engine, "tom", "one")
            lea = engine.get_creature(made["lea"])
            await wait_until(lambda: "one" in read_by(lea))
            await wait_until(one.service.mirror.path_of(session_id).exists)
            await one.service.saved_teams.settled()
        await one.leave()
        await one.restart_host()

        monkeypatch.setattr(Terrarium, "add_creature", add_slowly)
        async with another_worker(one, "w2", tmp_path / "w2") as engine:
            await asyncio.wait_for(halfway.wait(), 30)
            assert [c.name for c in engine.list_creatures()] == ["lea"]
            await one.come_back()
            await take_in(one.service, "w1")
            await _say(one.engine, "tom", "two")
            go_on.set()
            await wait_until(lambda: len(engine.list_creatures()) == 2)
            await _say(one.engine, "tom", "three")

            def heard():
                _lea, channel = _channel(engine, "lea")
                return [m.content for m in channel.history] if channel else []

            await wait_until(lambda: "three" in heard())
            assert heard()[-2:] == ["two", "three"]
            assert heard().count("two") == 1


@pytest.fixture
def no_service_left():
    yield
    deps.set_service(None)


@pytest.mark.usefixtures("no_service_left")
async def test_what_the_host_says_outlasts_restarts_before_a_worker_joins(
    tmp_path, monkeypatch
):
    """On a channel, directly and by a wire; each once, in the order it was said."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.05)
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    adopt = Terrarium.adopt_session

    async def adopt_slowly(engine, *args, **how):
        done = await adopt(engine, *args, **how)
        # What waited is tried again before the host knows whom the session misses.
        await asyncio.sleep(0.3)
        return done

    add = Terrarium.add_creature

    async def add_slowly(engine, *args, **how):
        # What waited is tried again while its sender is still being built.
        await asyncio.sleep(0.3)
        return await add(engine, *args, **how)

    monkeypatch.setattr(Terrarium, "adopt_session", adopt_slowly)
    monkeypatch.setattr(Terrarium, "add_creature", add_slowly)
    app = SimpleNamespace(state=SimpleNamespace(scopes=None, auth_config=AuthConfig()))
    async with host_and_worker(tmp_path, monkeypatch) as one:
        _lead, far = await _team(one)

        async def say(text):
            engine = one.node.engine
            lead, _talk = _channel(engine, "lead")
            await _say(engine, "lead", f"{text} to all")
            direct = await engine._group_link.send(lead, "far", f"{text} to you")
            event = {"type": "creature_output", "content": f"{text} by wire"}
            where = {
                "source_creature_id": lead.creature_id,
                "source_graph_id": lead.graph_id,
            }
            await engine._output_wire_adapter.forward_event(
                target_name="far", event=event, **where
            )
            return direct

        await one.leave()
        assert (await say("one")).held_for == "w1"
        for text in ("two", "three"):
            await one.restart_host()
            monkeypatch.setattr(run_state, "BOOT_ID", f"boot {text}")
            deps.set_service(one.service)
            (came,) = await restore_on_boot(app)
            assert came["status"] == "restored", came
            assert not (await say(text)).to_dict()["delivered"]
            # Nobody told this process of the machine; the host knows it from the file.
            engine = one.node.engine
            [lead] = engine.list_creatures()
            await wait_until(
                lambda: "far on w1" in waiting_messages(engine, lead.creature_id)
            )
        await one.come_back()
        await take_in(one.service, "w1")

        _far, channel = _channel(one.engine, "far")
        said = ["one", "two", "three"]
        await wait_until(
            lambda: all(f"three {how}" in read_by(far) for how in ("to you", "by wire"))
            and any("three" in str(m.content) for m in channel.history),
        )
        assert [m.content for m in channel.history] == [f"{x} to all" for x in said]
        for how in ("to you", "by wire"):
            places = [read_by(far).find(f"{x} {how}") for x in said]
            assert -1 not in places and places == sorted(places), how
            assert [read_by(far).count(f"{x} {how}") for x in said] == [1, 1, 1]


async def test_whoever_speaks_is_told_when_nobody_will_listen_again(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, far = await _team(one)
        await _end_worker_process(one, far.graph_id)
        await one.service.remove_creature(lead.creature_id)
        await one.restart_host()
        await one.come_back()
        await take_in(one.service, "w1")
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: one.service
        app.dependency_overrides[get_present_service] = lambda: one.service
        app.dependency_overrides[get_service_factory] = lambda: lambda: one.service
        app.dependency_overrides[resolve_request_session_dir] = lambda: one.sessions
        app.include_router(resume.router, prefix="/sessions")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            where = {"on_node": "w1"}
            done = await http.post(f"/sessions/{far.graph_id}/resume", json=where)
            assert done.status_code == 200, done.text

        await _say(one.engine, "far", "is anybody there")
        far, _talk = _channel(one.engine, "far")
        await wait_until(lambda: "did not reach" in read_by(far))
        assert "is anybody there" in read_by(far)
        assert one.engine._broadcast_adapter.waiting_of(far.creature_id) == []


def _send(engine, way, lead, far, text):
    """``lead``, which ``engine`` runs, says something to ``far`` on another machine."""
    if way == "directly":
        return engine._group_link.send(lead, "far", text)
    if way == "in a channel":
        message = ChannelMessage("lead", text, sender_id=lead.creature_id)
        return send_and_confirm(_channel(engine, "lead")[1], message)
    return engine._output_wire_adapter.forward_event(
        target_name="far",
        event={"type": "creature_output", "content": text},
        source_creature_id=lead.creature_id,
        source_graph_id=lead.graph_id,
    )


WAYS = ["directly", "by a wire", "in a channel"]


@pytest.mark.parametrize("way", WAYS)
async def test_words_have_arrived_when_the_file_of_the_receiver_has_them(
    tmp_path, monkeypatch, way
):
    """Fault: a worker killed just after its answer has lost what nobody sends again."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, far = await _team(one)
        writes = threading.Event()
        # The disk of the worker is slow.
        far.agent.session_store.submit(writes.wait, 20)
        sent = asyncio.create_task(_send(one.node.engine, way, lead, far, "hello"))
        await asyncio.wait([sent], timeout=0.5)
        arrived_early = sent.done()
        writes.set()
        assert await sent
        assert not arrived_early
        await wait_until(lambda: "hello" in read_by(far))


def _bring_words_during_a_resume(monkeypatch):
    """The first words a worker gets come to the next one too, while the creature they
    are for is back and the file of its session is not."""
    handlers, words = {}, []
    register, attach = ClientConnector.register_app_extension, Terrarium.attach_session

    def register_and_hear(client, namespace, handler):
        async def hear(message):
            called = message.body["name"] if message.type == "call" else message.type
            if called in _WORDS:
                words.append((namespace, message))
            return await handler(message)

        handlers[namespace] = handler
        register(client, namespace, hear)

    async def attach_late(engine, graph, store):
        if words:
            namespace, message = words[0]
            again = asyncio.ensure_future(handlers[namespace](message))
            await asyncio.wait([again], timeout=0.5)
        await attach(engine, graph, store)

    monkeypatch.setattr(ClientConnector, "register_app_extension", register_and_hear)
    monkeypatch.setattr(Terrarium, "attach_session", attach_late)


# What brings words to a worker.
_WORDS = ("inject", "send_channel_message", group_node.DELIVER, "manage.write")
_FROM_OUTSIDE = ["of the user in a channel", "of a manager"]


@pytest.mark.parametrize("during_resume", [False, True])
@pytest.mark.parametrize("way", [*WAYS, *_FROM_OUTSIDE])
async def test_words_count_once_when_the_receiver_ends_before_its_answer_arrives(
    tmp_path, monkeypatch, way, during_resume
):
    """Fault: the next process of the receiver took the words that were sent again for
    new ones, or could not know them while it was still resuming the session, and the
    creature read them twice."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    if during_resume:
        _bring_words_during_a_resume(monkeypatch)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, far = await _team(one)

        def send(text):
            if way == "of the user in a channel":
                return one.service.send_channel_message(far.graph_id, "talk", text)
            if way == "of a manager":
                return one.service.group.managers.write(
                    machine="w1",
                    session_id=far.graph_id,
                    creature_id=far.creature_id,
                    text=text,
                    sender="Ruby",
                    kind="gems",
                )
            return _send(one.node.engine, way, lead, far, text)

        if "in a channel" in way:
            channel = _channel(one.engine, "far")[1]
            channel.on_send(lambda *_: one.wire.mute_worker())
        else:
            one.wire.mute_worker()

        sent = asyncio.create_task(send("hello"))
        await wait_until(lambda: "hello" in read_by(far))
        await one.leave()
        await sent
        for module in (group_node, managed_there):
            monkeypatch.setattr(module, "_seen", SeenMessages())
        await one.restart_worker()
        where = {"on_node": "w1"}
        done = await one.http.post(f"/sessions/{far.graph_id}/resume", json=where)
        assert done.status_code == 200, done.text

        await send("goodbye")
        far, _talk = _channel(one.engine, "far")
        await wait_until(lambda: "goodbye" in read_by(far))
        assert [read_by(far).count(word) for word in ("hello", "goodbye")] == [1, 1]


async def test_an_output_is_on_disk_before_its_turn_ends(tmp_path):
    """Fault: a kill between the end of the turn and the first try loses the output."""
    node = SimpleNamespace(
        client_id="w1", register_app_extension=lambda *_: None, request=None
    )
    engine = SimpleNamespace(_creatures={})
    node.unregister_app_extension = node.register_app_extension
    adapter = TerrariumOutputWireAdapter(engine, node)
    shelf = MessageShelf(tmp_path / "waiting.db")
    adapter.keep_on(shelf)
    sending = adapter.forward_event(
        target_name="far",
        event={"content": "hello"},
        source_creature_id="lead",
        source_graph_id="graph",
    )
    [kept] = shelf.line("output").everything()
    assert kept.message["body"]["event"] == {"content": "hello"}
    sending.close()
    adapter.detach()
    shelf.close()
