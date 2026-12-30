"""What keeps a node running, each reason in a real engine."""

import asyncio
from collections import Counter

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.studio.node.attach.running import terminals
from kohakuterrarium.studio.node.losses import losses
from kohakuterrarium.studio.node.staying import stays_for, what_works
from kohakuterrarium.studio.symbionts.record import (
    Symbiont,
    SymbiontFolder,
    SymbiontState,
)
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.guest.seat import take_seat
from kohakuterrarium.terrarium.service.node.jobs import NodeJob, jobs_of
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.file.atomic import write_json
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


class Radio(BaseInputModule):
    async def get_input(self):
        await asyncio.Event().wait()


class Phone(BasePlugin):
    name = "phone"

    def __init__(self, rings):
        super().__init__()
        self.rings = rings

    def keeps_awake(self):
        return self.rings


@pytest.fixture
async def world(tmp_path):
    """An engine with one creature whose session is saved, and what keeps it."""
    folder = tmp_path / "account" / "sessions"
    async with Terrarium(pwd=str(tmp_path), session_dir=str(folder)) as engine:
        service = LocalTerrariumService(engine)

        async def add(name="ada", **more):
            llm = more.pop("llm", None) or ScriptedLLM(["fine"])
            config = AgentConfig(name=name, input=InputConfig(type="none"))
            return await engine.add_creature(config, llm=llm, **more)

        await add()
        yield engine, add, lambda: stays_for(service)


async def test_a_creature_that_waits_for_its_user_keeps_nothing(world):
    engine, add, why = world
    ada = engine.list_creatures()[0]
    await ada.agent.run("hello")
    bob = await add("bob", graph=ada.graph_id)
    await engine.connect(ada, bob, channel="tea")
    await wait_until(lambda: not bob.agent.is_processing)
    assert await why() == []


async def test_what_a_creature_does_or_waits_for(world):
    engine, add, why = world
    slow = ScriptedLLM([ScriptEntry("a long answer", delay_per_chunk=0.1)])
    busy = await add("busy", llm=slow)
    turn = asyncio.create_task(busy.agent.run("go"))
    await wait_until(lambda: busy.agent.is_processing)
    assert "busy: work" in await why()
    await turn
    await wait_until(lambda: not busy.agent.is_processing)

    busy.agent.model_calls["bash_1"] = ModelCall("bash_1", "tool", "bash", None)
    assert await why() == ["busy: work"]
    busy.agent.model_calls.clear()

    await busy.agent.trigger_manager.add(TimerTrigger(interval=9999), "tick")
    assert await why() == ["busy: a trigger"]
    # A timer goes on where it was: a restart loses nothing of it.
    assert losses(engine) == []
    await busy.agent.trigger_manager.remove("tick")

    phone = Phone(rings=True)
    busy.agent.plugins.register(phone)
    assert await why() == ["busy: the plugin phone"]
    phone.rings = False
    assert await why() == []

    busy.agent.input = Radio()
    assert await why() == ["busy: an input of its own"]
    # What cannot be judged is not ended.
    busy.agent.input = None
    assert await why() == ["busy: nobody can tell"]


async def test_what_works_while_nobody_is_there(world):
    engine, add, why = world
    ada = engine.list_creatures()[0]
    phone = Phone(rings=True)
    ada.agent.plugins.register(phone)
    ada.agent.input = Radio()
    assert (await why() != [], await what_works(engine)) == (True, [])

    ada.agent.model_calls["bash_1"] = ModelCall("bash_1", "tool", "bash", None)
    assert await what_works(engine) == ["ada: work"]
    ada.agent.model_calls.clear()
    # Somebody watches a training run in it.
    terminals[engine] = Counter([ada.creature_id])
    assert await what_works(engine) == ["ada: an open terminal"]
    terminals[engine].clear()
    await ada.agent.trigger_manager.add(TimerTrigger(interval=9999), "tick")
    assert await what_works(engine) == ["ada: a trigger"]


async def test_what_would_be_lost_or_missed_in_the_engine(world, tmp_path):
    engine, add, why = world
    ada = engine.list_creatures()[0]
    alone = await add("alone", session=False)
    assert await why() == ["alone: a session that is not saved"]
    await engine.remove_creature(alone.creature_id)

    guest = await take_seat(engine, ada.graph_id, guest_id="g1", name="claude")
    assert await why() == ["claude: a guest"]
    # Its program waits outside, and takes the seat again.
    assert losses(engine) == []
    await engine.remove_creature(guest.creature_id)
    assert await why() == []

    job = jobs_of(engine)._jobs["j"] = NodeJob("j", "memory.build", {})
    assert await why() == ["a job"]
    job.finish("done")
    assert await why() == []

    source = tmp_path / "somebodys_package.py"
    source.write_text(
        "import asyncio\nasync def listen():\n    await asyncio.sleep(99)\n"
    )
    code = {}
    exec(compile(source.read_text(), str(source), "exec"), code)
    task = asyncio.create_task(code["listen"]())
    assert await why() == ["a task of somebodys_package.py"]
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert await why() == []


async def test_a_gem_and_an_agent_that_manages_kt(world, tmp_path):
    _engine, _add, why = world
    account = tmp_path / "account"
    left = SymbiontFolder(account / "symbionts" / "s1")
    left.save(Symbiont("s1", "claude", SymbiontState(left=True)))
    assert await why() == []
    left.save(Symbiont("s1", "claude", SymbiontState()))
    assert await why() == ["a Symbiont"]
    left.delete()
    # A Gem counts while it rests too: only its file is looked at.
    write_json(account / "gems" / "ruby" / "gem.json", {"id": "ruby"})
    assert await why() == ["a Gems"]


async def test_a_drive_that_runs_but_not_one_that_ended(world):
    engine, _add, why = world
    graph = engine.list_creatures()[0].graph_id
    user = ActorRef("service", "ops")
    drives = engine.drives.manager_for(graph)
    request = CreateDriveRequest(
        kind="generic",
        title="water the plants",
        scope_type="graph",
        scope_id=graph,
        owner=user,
        owner_scope="service",
        created_by=user,
        spec={},
    )
    drive = await drives.create_drive(
        request, actor=user, graph_id=graph, is_privileged=True
    )
    assert await why() == await what_works(engine) == ["a drive"]
    await drives.transition(
        drive.drive_id,
        DriveStatus.PAUSED,
        expected_revision=drive.revision,
        actor=user,
        is_privileged=True,
    )
    assert await why() == []
