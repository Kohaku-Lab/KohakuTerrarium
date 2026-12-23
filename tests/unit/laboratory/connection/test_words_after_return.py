"""What a creature says in a channel before the others can listen to it again."""

from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import (
    get_present_service,
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.node import take_in
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters import TerrariumBroadcastAdapter
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.two_workers import read_by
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
    await wait_until(lambda: copy.exists(), timeout=10)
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

        await wait_until(lambda: "three" in heard(), timeout=10)
        assert heard() == ["one", "two", "three"]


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
        await wait_until(lambda: "did not reach" in read_by(far), timeout=10)
        assert "is anybody there" in read_by(far)
        assert one.engine._broadcast_adapter.waiting_of(far.creature_id) == []
