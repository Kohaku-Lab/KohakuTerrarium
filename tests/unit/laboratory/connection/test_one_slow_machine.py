"""Work with a creature of one machine while another does not say what it runs."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI, Request

from kohakuterrarium.api.answers.errors import kt_error_handler
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.routes.gems.looks import get_looks
from kohakuterrarium.api.link import door
from kohakuterrarium.api.routes.sessions_v2 import active, guests
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    chat,
    ctl,
    model,
    modules,
    pearls,
    state,
    waiting,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import KTError
from kohakuterrarium.looks.made import MadeLooks
from kohakuterrarium.studio.persistence.resume.running import running_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node import late
from tests.unit.laboratory.connection.test_pictures_elsewhere import machines

pytestmark = pytest.mark.timeout(60)


def pages(service):
    app = FastAPI()
    app.state.remote_access = RemoteAccess(app)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_looks] = lambda: MadeLooks([])
    app.add_exception_handler(KTError, kt_error_handler)
    for part in (chat, ctl, guests, model, modules, pearls, state, waiting):
        app.include_router(part.router, prefix="/api/sessions")
    app.include_router(active.router, prefix="/api/sessions/active")
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://kt")


async def test_only_the_machine_of_a_creature_is_asked_for_it(tmp_path, monkeypatch):
    async with machines(tmp_path, monkeypatch, "slow", "quick") as kt:
        service = kt.service

        async def start(name, node):
            config = AgentConfig(name=name)
            made = await lifecycle.start_creature(service, config=config, on_node=node)
            return made.session_id, made.creatures[0]["creature_id"]

        await start("mole", "slow")
        slow, answers = service.service_for("slow"), asyncio.Event()
        lists, asked = slow.list_creatures, []

        async def list_late():
            asked.append(1)
            await answers.wait()
            return await lists()

        monkeypatch.setattr(slow, "list_creatures", list_late)
        # A start is told the ids of the other machines from the record.
        session, creature = await start("harbour", "quick")
        other, second = await start("pier", "quick")

        async with pages(service) as http:
            one = f"/api/sessions/{session}/creatures"
            for called in (creature, "harbour"):
                said = {"content": "Hello", "event_id": f"to-{called}"}
                answer = await http.post(f"{one}/{called}/input", json=said)
                assert answer.status_code == 200, answer.text
            for path in ("history", "modules", "scratchpad", "system-prompt", "jobs"):
                answer = await http.get(f"{one}/{creature}/{path}")
                assert answer.status_code == 200, (path, answer.text)
            shelf = await http.get(f"/api/sessions/{session}/pearls")
            assert shelf.status_code == 200, shelf.text
            assert (await http.post(f"{one}/{creature}/interrupt")).status_code == 200
            live = f"/api/sessions/active/{session}/creatures/{creature}"
            named = await http.post(f"{live}/rename", json={"name": "quay"})
            assert named.json()["name"] == "quay"
            look = await http.post(f"{live}/look", json={"look": "kohaku"})
            assert look.status_code == 200, look.text
            again = {"content": "Hello", "event_id": "by-its-new-name"}
            assert (await http.post(f"{one}/quay/input", json=again)).status_code == 200

            await service.connect(creature, second, channel="pier")
            info = await service.get_creature_info(second)
            whole, saved = info.graph_id, kt.saved / "mirror"
            assert whole in (session, other)
            running = await running_session(service, saved / f"{whole}.kohakutr")
            assert running.session_id == whole
            await lifecycle.stop_session(service, whole)
            assert kt.engines["quick"].list_creatures() == []
            assert asked == []

            # Nobody of that name is on record, so it may be a new one of any machine.
            question = asyncio.create_task(
                http.get(f"/api/sessions/{session}/creatures/nobody/modules")
            )
            while not asked:
                await asyncio.sleep(0)
            answers.set()
            assert (await question).status_code == 404


async def test_a_session_is_open_also_when_its_machine_says_so_late(
    tmp_path, monkeypatch
):
    """Who invites into it would read that it is not open; a silent machine is no reason
    to wait for a session of another one."""
    async with machines(tmp_path, monkeypatch, "late", "silent") as kt:
        service = kt.service
        monkeypatch.setattr(door, "get_service", lambda *_: service)
        monkeypatch.setattr(late, "SOON_SECONDS", 1.0)
        # What the machine told last does not have the session yet.
        await service.runtime_graph_snapshot()

        async def start(name):
            config = AgentConfig(name=name)
            made = await lifecycle.start_creature(
                service, config=config, on_node="late"
            )
            return made.session_id

        async with pages(service) as http:

            async def invite(session):
                path = f"/api/sessions/{session}/guests/invitations"
                return await http.post(path, json={"at": "http://kt"})

            with monkeypatch.context() as slow:
                slow.setattr(late, "SOON_SECONDS", 0.0)
                slow.setattr(late, "AGAIN_SECONDS", 0.0)
                made = await invite(await start("mole"))
                assert made.status_code == 200, made.text
                conn = Request(
                    {"type": "http", "app": http._transport.app, "headers": []}
                )
                seat = await door.join(conn, made.json()["code"], "claude")
                assert seat["name"] == "claude"

            other = await start("pier")

            async def is_told() -> bool:
                told = await service.runtime_graph_snapshot()
                return other in [graph["graph_id"] for graph in told["graphs"]]

            # A machine that was late rests before it is asked again.
            while not await is_told():
                await asyncio.sleep(0.01)
            never = asyncio.Event()
            silent = service.service_for("silent")
            monkeypatch.setattr(silent, "runtime_graph_snapshot", never.wait)
            made = await asyncio.wait_for(invite(other), 30)
            assert made.status_code == 200, made.text
