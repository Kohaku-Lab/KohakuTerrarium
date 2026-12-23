"""A session of a worker that is away goes on here, over a restart of the host."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until


@pytest.mark.parametrize("runs", [True, False])
@pytest.mark.parametrize("alone", [False, True])
async def test_the_old_copy_ends_and_only_what_it_did_alone_is_kept(
    tmp_path, monkeypatch, scripted, runs, alone
):
    """``runs``: whether the session runs here when the worker is back."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        started = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="ann"), on_node="w1"
        )
        sid = started.session_id
        there = one.engine.get_creature(started.creatures[0]["creature_id"])
        assert (await there.run("hello", timeout=5)).ok
        held = there.agent.session_store.get_events("ann")
        mirror = one.service.mirror.store_for
        await wait_until(lambda: len(mirror(sid).get_events("ann")) == len(held))
        await one.leave()
        path = one.service.mirror.path_of(sid)
        here = await resume_session(one.service, path)
        assert here.session_id == sid
        taken = one.node.engine.get_creature(here.creatures[0]["creature_id"])
        assert (await taken.run("here", timeout=5)).ok
        if alone:
            assert (await there.run("alone", timeout=5)).ok
        await one.restart_host()
        if runs:
            await resume_session(one.service, path)
        await one.come_back()
        await wait_until(lambda: not one.engine.list_graphs(), timeout=10)
        await wait_until(lambda: not one.service._retiring, timeout=10)
        await asyncio.sleep(0.3)
        saved = {p.stem for p in one.sessions.rglob("*.kohakutr")}
        assert len(saved - {sid}) == (1 if alone else 0)
