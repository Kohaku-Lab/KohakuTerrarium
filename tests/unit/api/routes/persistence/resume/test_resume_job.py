"""Resuming on a worker takes as long as it takes, through real sockets."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.persistence.resume import (
    remote_transfer as transfer_mod,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters.terrarium.files import TerrariumFilesAdapter
from kohakuterrarium.laboratory.adapters.terrarium.node import TerrariumNodeAdapter
from kohakuterrarium.laboratory.adapters.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.service.node.jobs import jobs_of
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.progress import progress_sink
from tests.helpers.lab_sockets import laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@pytest.fixture
async def saved(tmp_path):
    """The file of a session with one creature."""
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        await engine.add_creature(AgentConfig(name="cat"), session=True)
    [path] = (tmp_path / "sessions").glob("*.kohakutr")
    return path


@asynccontextmanager
async def slow_worker():
    """A host and the engine of a worker that waits in ``slow.go`` to resume."""
    slow = SimpleNamespace(go=asyncio.Event(), began=asyncio.Event(), asked=[])

    async def prepare(selector):
        slow.asked.append(selector)
        slow.began.set()
        await slow.go.wait()

    async with laboratory("w1") as (host, worker), Terrarium() as engine:
        TerrariumFilesAdapter(engine, worker)
        node = TerrariumNodeAdapter(engine, worker)
        slow.sessions = TerrariumSessionAdapter(engine, worker, prepare_model=prepare)
        yield host, engine, slow
        await node.adetach()


def resume(host, path):
    state = SimpleNamespace()
    return asyncio.create_task(
        transfer_mod.push_and_resume_member(
            host=host,
            request=SimpleNamespace(app=SimpleNamespace(state=state)),
            path=path,
            on_node="w1",
            models=["openai/gpt-6"],
        )
    )


def transferred():
    return list((config_dir() / "resume").rglob("*.kohakutr"))


async def test_no_request_waits_for_the_resume_and_logins_stay_open(saved):
    async with slow_worker() as (host, engine, slow):
        phases = []
        with progress_sink(lambda *step: phases.append(step[0])):
            resuming = resume(host, saved)
        await slow.began.wait()
        [job] = jobs_of(engine).list()
        assert (job.name, job.state) == ("sessions.resume", "running")

        def waiting():
            return {one.type for one in host.open_requests("w1")}

        # Only a look at the job is under way, and the logins of the resume.
        await wait_until(lambda: waiting() == {"resume", "job_read"}, timeout=5)
        slow.go.set()
        sid, meta, pwd_exists, _path, creatures = await resuming
        assert slow.asked == ["openai/gpt-6"]
        assert phases[-1] == "loading"
        assert [graph.graph_id for graph in engine.list_graphs()] == [sid]
        assert [one["name"] for one in creatures] == ["cat"]
        assert meta["session_id"] and pwd_exists is True
        assert waiting() == set()


@pytest.mark.parametrize("creature_exists", [False, True])
async def test_a_resume_nobody_waits_for_any_more_is_undone(
    saved, monkeypatch, creature_exists
):
    async with slow_worker() as (host, engine, slow):
        reached = slow.began
        if creature_exists:
            slow.go.set()
            reached = asyncio.Event()

            async def start(_creature):
                reached.set()
                await asyncio.Event().wait()

            monkeypatch.setattr(Creature, "start", start)
        resuming = resume(host, saved)
        await reached.wait()
        assert len(transferred()) == 1
        assert len(engine.list_creatures()) == creature_exists
        resuming.cancel()
        with pytest.raises(asyncio.CancelledError):
            await resuming
        [job] = jobs_of(engine).list()
        assert job.state == "cancelled"
        assert (engine.list_graphs(), engine.list_creatures()) == ([], [])
        assert list((config_dir() / "resume").iterdir()) == []
        assert host.open_requests("w1") == []


async def test_what_the_worker_refuses_reads_the_same_as_before(saved, monkeypatch):
    async with slow_worker() as (host, engine, slow):
        slow.go.set()

        async def broken(*_args, **_kwargs):
            raise ValueError("the recipe is gone")

        monkeypatch.setattr(engine, "adopt_session", broken)
        with pytest.raises(HTTPException) as refused:
            await resume(host, saved)
        assert refused.value.status_code == 400
        assert "resume failed: the recipe is gone" in refused.value.detail
        assert list((config_dir() / "resume").iterdir()) == []


async def test_a_worker_without_the_job_answers_the_request_itself(saved, monkeypatch):
    async with slow_worker() as (host, engine, slow):
        slow.go.set()
        adopt = slow.sessions._op_resume

        async def older(body):
            return await adopt({k: v for k, v in body.items() if k != "as_job"})

        monkeypatch.setattr(slow.sessions, "_op_resume", older)
        sid, *_ = await resume(host, saved)
        assert [graph.graph_id for graph in engine.list_graphs()] == [sid]
        assert jobs_of(engine).list() == []
