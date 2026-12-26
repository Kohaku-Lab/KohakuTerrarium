"""A team is resumed while one of its machines is away: it is whole once that is back."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from kohakuterrarium.api import deps
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.restore.boot import restore_on_boot
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


BOTH = {"lead": True, "far": True}


@asynccontextmanager
async def _team(tmp_path, monkeypatch):
    """``lead`` on the host, whose channel ``far`` on w1 hears; both said something."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        service, ends = one.service, []
        for name, where in (("lead", "_host"), ("far", "w1")):
            session = await lifecycle.start_creature(
                service, config=AgentConfig(name=name), on_node=where
            )
            ends.append(session.creatures[0]["creature_id"])
        copy = service.mirror.path_of(session.session_id)
        await wait_until(copy.exists, timeout=10)
        await service.connect(*ends, channel="plan")
        await service.saved_teams.settled()
        assert await _until_whole(one) == []
        for engine in (one.node.engine, one.engine):
            [creature] = engine.list_creatures()
            assert (await creature.run("Hello", timeout=10)).ok
        yield one


async def _shown(one):
    """Who is in the team, and whether it is there, as a page shows it."""
    [row] = (await one.http.get("/sessions/active")).json()
    whole = await one.http.get(f"/sessions/active/{row['session_id']}")
    return {c["name"]: "away_since" not in c for c in whole.json()["creatures"]}


async def _until_whole(one):
    """What was shown until both are there, but for who is missing in it as away."""
    seen = []
    async with asyncio.timeout(15):
        while (now := await _shown(one)) != BOTH:
            seen.append(now)
            await asyncio.sleep(0.05)
    return [now for now in seen if now.keys() != BOTH.keys()]


@pytest.mark.parametrize("back", ["runs on", "restarted", "during the resume"])
async def test_who_was_missing_comes_back_with_its_machine(tmp_path, monkeypatch, back):
    """Fault: the first list of a machine whose program had run on, or that was back
    before the resume ended, took its member out of the team."""
    async with _team(tmp_path, monkeypatch) as one:
        [lead] = one.node.engine.list_creatures()
        await lifecycle.stop_session(one.service, lead.graph_id)
        await wait_until(lambda: not one.engine.list_creatures(), timeout=10)
        await one.leave()

        if back == "during the resume":
            expect = resume.expect_members

            async def come_back_first(*args, **kwargs):
                await one.come_back()
                joining = one.service._record.joining
                await wait_until(lambda: not joining, timeout=10)
                return await expect(*args, **kwargs)

            monkeypatch.setattr(resume, "expect_members", come_back_first)
        [saved] = one.sessions.glob("*.kohakutr")
        answer = await one.http.post(f"/sessions/{saved.stem}/resume", json={})
        assert answer.status_code == 200, answer.text
        assert [c["name"] for c in answer.json()["absent"]] == ["far"]
        if back == "runs on":
            await one.come_back()
        elif back == "restarted":
            await one.restart_worker()
        assert await _until_whole(one) == []

        [lead], [far] = one.node.engine.list_creatures(), one.engine.list_creatures()
        context = ToolContext(
            agent_name="lead",
            creature_id=lead.creature_id,
            session=None,
            working_dir=tmp_path,
            environment=lead.agent.environment,
        )
        said = {"channel": "plan", "message": "a word to you"}
        assert not (await SendChannelTool()._execute(said, context=context)).error
        await wait_until(lambda: "a word to you" in read_by(far), timeout=10)


async def test_who_was_removed_there_meanwhile_does_not_come_back(
    tmp_path, monkeypatch
):
    """Fault: the host, which was started again, brought back what a creature of the
    machine had removed while they did not reach each other."""
    app = SimpleNamespace(state=SimpleNamespace(scopes=None, auth_config=AuthConfig()))
    async with _team(tmp_path, monkeypatch) as one:
        await one.leave()
        [far] = one.engine.list_creatures()
        await one.engine.remove_creature(far.creature_id)
        await one.restart_host()
        monkeypatch.setattr(run_state, "BOOT_ID", "the next boot")
        monkeypatch.setenv("KT_SESSION_DIR", str(one.sessions))
        deps.set_service(one.service)
        try:
            [came] = await restore_on_boot(app)
            assert came["status"] == "restored", came
            assert await _shown(one) == {"lead": True, "far": False}
            await one.come_back()
            await wait_until(lambda: not one.service._record.joining, timeout=10)
            assert await _shown(one) == {"lead": True}
            assert not one.engine.list_creatures()
        finally:
            deps.set_service(None)
