"""Editing or regenerating on a stopped creature starts it, as a message does."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import ConflictError, HistoryMutationConflictError
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.waiting import wait_until


@pytest.fixture
async def saved(tmp_path):
    """Record two turns; return a function giving the session cold and stopped."""

    async def record(**config):
        folder = tmp_path / "sessions"
        async with Terrarium(session_dir=str(folder)) as engine:
            creature = await engine.add_creature(
                AgentConfig(name="scribe", tools=[], plugins=[], **config),
                llm=ScriptedLLM(["first", "second", "third"]),
                pwd=str(tmp_path),
                io="headless",
            )
            await creature.wait_restoration_ready()
            for text in ("one", "two"):
                assert (await creature.run(text)).ok
        (path,) = folder.glob("*.kohakutr")
        engine = Terrarium(pwd=str(tmp_path))
        engines.append(engine)
        llm = ScriptedLLM(["again"] * 4)
        graph_id = await engine.adopt_session(path, llm=llm, io="headless")
        (creature,) = (c for c in engine._creatures.values() if c.graph_id == graph_id)
        await creature.wait_restoration_ready()
        await engine.stop(creature)
        assert not creature.is_running
        return LocalTerrariumService(engine), creature, llm

    engines = []
    yield record
    for engine in engines:
        await engine.shutdown()


def _users(llm) -> list[str]:
    return [m["content"] for m in llm.call_log[-1] if m["role"] == "user"]


async def _edit(service, cid):
    await service.edit_message(cid, 0, "changed", turn_index=2)


async def _edit_clearing(service, cid):
    await service.edit_message(cid, 0, "changed", turn_index=2, on_busy="clear")


async def _regenerate(service, cid):
    await service.regenerate(cid)


async def _edit_command(service, cid):
    result = await service.execute_command(cid, "edit", "-2 changed")
    assert result["success"], result


async def _regen_command(service, cid):
    result = await service.execute_command(cid, "regen")
    assert result["success"], result


@pytest.mark.parametrize(
    "rerun, last",
    [
        (_edit, "changed"),
        (_edit_clearing, "changed"),
        (_regenerate, "two"),
        (_edit_command, "changed"),
        (_regen_command, "two"),
    ],
)
async def test_rerun_starts_a_stopped_creature(saved, rerun, last):
    service, creature, llm = await saved()
    calls = len(llm.call_log)
    await rerun(service, creature.creature_id)
    assert creature.is_running
    assert len(llm.call_log) == calls + 1
    assert _users(llm) == ["one", last]


@pytest.mark.parametrize("on_busy", ["reject", "clear"])
async def test_rerun_waits_for_the_startup_turn(saved, on_busy):
    service, creature, llm = await saved(startup_trigger={"prompt": "wake up"})
    calls = len(llm.call_log)
    await service.edit_message(
        creature.creature_id, 0, "changed", turn_index=2, on_busy=on_busy
    )
    assert len(llm.call_log) == calls + 2
    assert _users(llm)[-1] == "changed"
    assert "two" not in _users(llm)


async def _stopped(engine, creature):
    await engine.stop(creature)


async def _stopped_with_its_graph(engine, creature):
    await engine.stop_graph(creature.graph_id)


async def _killed(engine, creature):
    await engine.stop(creature)
    creature._killed = True


async def _paused(engine, creature):
    creature.pause()


async def _paused_then_stopped(engine, creature):
    creature.pause()
    await engine.stop(creature)


async def _shutting_down(engine, creature):
    await engine.stop(creature)
    engine._shutting_down = True


@pytest.mark.parametrize(
    "halt, woken",
    [
        (_stopped, True),
        (_stopped_with_its_graph, True),
        (_killed, True),
        (_paused_then_stopped, True),
        (_paused, False),
        (_shutting_down, False),
    ],
)
async def test_rerun_starts_what_a_message_starts(saved, halt, woken):
    service, creature, _ = await saved()
    engine, starts = service.engine, []
    start = creature.start

    async def counted(**kwargs):
        starts.append(1)
        await start(**kwargs)

    await engine.start(creature)
    await halt(engine, creature)
    creature.start = counted
    if woken:
        await service.regenerate(creature.creature_id)
    else:
        with pytest.raises(ConflictError):
            await service.regenerate(creature.creature_id)
    by_rerun = len(starts)
    await halt(engine, creature)
    message = asyncio.create_task(service.inject_input(creature.creature_id, "hi"))
    await wait_until(
        lambda: message.done() or len(creature.agent._event_inbox),
        what="the message to be queued or answered",
    )
    assert (by_rerun, len(starts) - by_rerun) == ((1, 1) if woken else (0, 0))
    message.cancel()
    await asyncio.gather(message, return_exceptions=True)


async def test_stop_during_the_startup_turn_refuses_the_rerun(saved):
    service, creature, llm = await saved(startup_trigger={"prompt": "wake up"})
    entered = asyncio.Event()

    async def held(messages, **kwargs):
        entered.set()
        await asyncio.Event().wait()
        yield ""

    llm.chat = held
    rerun = asyncio.create_task(service.regenerate(creature.creature_id))
    await asyncio.wait_for(entered.wait(), 10)
    await asyncio.wait_for(service.engine.stop(creature), 20)
    with pytest.raises(HistoryMutationConflictError) as refused:
        await asyncio.wait_for(rerun, 10)
    assert refused.value.code == "not_running"
    assert not creature.is_running


async def test_an_engine_that_is_shutting_down_still_refuses(saved):
    service, creature, llm = await saved()
    service.engine._shutting_down = True
    with pytest.raises(HistoryMutationConflictError) as refused:
        await service.regenerate(creature.creature_id)
    assert refused.value.code == "not_running"
    assert not creature.is_running


async def test_unknown_creature_is_not_found(saved):
    service, _, _ = await saved()
    with pytest.raises(KeyError):
        await service.regenerate("nobody")
    with pytest.raises(KeyError):
        await service.edit_message("nobody", 0, "changed")


async def test_external_history_is_refused_without_starting(saved, monkeypatch):
    service, creature, _ = await saved()
    monkeypatch.setattr(
        type(creature.agent), "is_external_creature", True, raising=False
    )
    with pytest.raises(HistoryMutationConflictError) as refused:
        await service.regenerate(creature.creature_id)
    assert refused.value.code == "not_running"
    assert not creature.is_running
