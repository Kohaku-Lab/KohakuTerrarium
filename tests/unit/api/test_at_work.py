"""``api/at_work.py`` with the engine in the server's own process."""

import asyncio
from types import SimpleNamespace

from kohakuterrarium.api import at_work
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.core.loop.calls import ModelCall
from tests.helpers.managers.gem_life import CREATURE


async def test_a_turn_and_a_job_count_as_work_and_waiting_does_not(
    tmp_path, monkeypatch
):
    config = tmp_path / "config.yaml"
    config.write_text(CREATURE.format(name="busy"), encoding="utf-8")
    async with Terrarium(pwd=str(tmp_path)) as engine:
        services = [LocalTerrariumService(engine)]
        monkeypatch.setattr(at_work, "awake_services", lambda _state: services)

        def works():
            return at_work.sessions_at_work(SimpleNamespace())

        assert not await works()
        slow = ScriptedLLM([ScriptEntry("a long answer", delay_per_chunk=0.3)])
        creature = await engine.add_creature(str(tmp_path), llm=slow)
        assert not await works()
        turn = asyncio.create_task(creature.agent.run("go"))
        async with asyncio.timeout(20):
            while not await works():
                await asyncio.sleep(0.01)
            await turn
            while await works():
                await asyncio.sleep(0.01)
        # A job goes on after the turn that began it.
        creature.agent.model_calls["bash_1"] = ModelCall("bash_1", "tool", "bash", None)
        assert await works()
        services.clear()
        assert not await works()
