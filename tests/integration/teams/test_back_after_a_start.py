"""Teams of several machines after a start of KT, while one machine is away."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.api import deps
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.restore.boot import restore_on_boot
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live import restore
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until


@pytest.fixture
def no_service_left():
    yield
    deps.set_service(None)


@pytest.mark.usefixtures("no_service_left")
async def test_a_team_does_not_wait_for_one_that_loads_longer(tmp_path, monkeypatch):
    """A team of 16 was in no list for as long as one of 150 came back."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    state = SimpleNamespace(scopes=None, auth_config=AuthConfig())
    app = SimpleNamespace(state=state)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        for name in ("small", "large"):
            ends = []
            for who, where in ((name, "_host"), (f"{name}_far", "w1")):
                session = await lifecycle.start_creature(
                    one.service, config=AgentConfig(name=who), on_node=where
                )
                ends.append(session.creatures[0]["creature_id"])
            await one.service.connect(*ends, channel=f"{name}_talk")
        await one.service.list_creatures()
        await one.service.saved_teams.settled()
        await one.leave()
        await one.restart_host()
        monkeypatch.setattr(run_state, "BOOT_ID", "the next boot")
        deps.set_service(one.service)

        loaded, may_go_on, resume = [], asyncio.Event(), restore.resume_session

        async def one_takes_long(service, path, **more):
            if loaded:
                await may_go_on.wait()
            loaded.append(path)
            return await resume(service, path, **more)

        monkeypatch.setattr(restore, "resume_session", one_takes_long)

        seen = []

        def sizes():
            seen.append([o.creatures for o in lifecycle.list_sessions(one.service)])
            return seen[-1]

        coming = asyncio.create_task(restore_on_boot(app))
        await wait_until(lambda: sizes() == [2], what="the first team")
        assert len(loaded) == 1 and not coming.done()
        may_go_on.set()
        await wait_until(lambda: sizes() and coming.done(), what="the other team")
        assert [one["status"] for one in coming.result()] == ["restored", "restored"]
        assert sizes() == [2, 2]
        # None was listed before it was known who belongs to it.
        assert {size for sizes in seen for size in sizes} == {2}
