"""Work with a creature of one machine while another does not say what it runs."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.answers.errors import kt_error_handler
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.gems.looks import get_looks
from kohakuterrarium.api.routes.sessions_v2 import active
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
from tests.unit.laboratory.connection.test_pictures_elsewhere import machines

pytestmark = pytest.mark.timeout(60)


def pages(service):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_looks] = lambda: MadeLooks([])
    app.add_exception_handler(KTError, kt_error_handler)
    for part in (chat, ctl, model, modules, pearls, state, waiting):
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
