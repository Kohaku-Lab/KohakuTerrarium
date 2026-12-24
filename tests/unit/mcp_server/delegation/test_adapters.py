"""The execution of a delegated creature between its turns."""

import pytest

from kohakuterrarium.core.jobs.job import JobState
from kohakuterrarium.core.turn import TurnResult
from kohakuterrarium.mcp_server.config import MCPToolsConfig
from kohakuterrarium.mcp_server.delegation.adapters import DelegationAdapters
from kohakuterrarium.mcp_server.delegation.history import DelegationHistory
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
async def creature(tmp_path, worker):
    """An execution after its first turn, the engine creature behind it, its models."""
    models = []

    def provider(_):
        models.append(ScriptedLLM(["execution reply"]))
        return models[-1]

    config = MCPToolsConfig(workspace=tmp_path, tools=[], delegation=worker())
    owner = DelegationAdapters(config, "test-adapters", llm_factory=provider)
    execution = owner.create("worker", DelegationHistory())
    engine = await owner.engine()
    try:
        result = await execution.run("first", "task")
        assert (result.state, result.output) == (JobState.DONE, "execution reply")
        yield execution, lambda: engine.list_creatures()[0], models
    finally:
        await execution.close()
        await owner.close()


async def test_a_stopped_creature_continues_as_itself(creature):
    execution, live, models = creature
    assert not await execution.send("too late")
    before = live().creature_id, live().graph_id
    live().pause()
    assert execution.state == "paused"
    live().resume()
    assert execution.state == "idle"
    await live().stop()
    assert execution.state == "stopped"
    await execution.stop()
    result = await execution.run("second", "continue")
    assert (result.state, result.output) == (JobState.DONE, "execution reply")
    assert (live().creature_id, live().graph_id) == before
    assert "task" in str(models[1].call_log)


async def test_a_turn_a_plugin_ended_is_an_error_with_its_text(creature, monkeypatch):
    execution, live, _ = creature

    async def stopped_by_a_plugin(event):
        return TurnResult(status="stopped", text="partial", error="Stopped: x")

    monkeypatch.setattr(live(), "inject_event", stopped_by_a_plugin)
    result = await execution.run("second", "go on")
    assert (result.state, result.output) == (JobState.ERROR, "partial")
    assert result.error == "Stopped: x" and result.metadata["status"] == "stopped"
