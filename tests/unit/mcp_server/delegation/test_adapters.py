"""A turn of a delegated creature that somebody else ended."""

from kohakuterrarium.core.jobs.job import JobState
from kohakuterrarium.core.turn import TurnResult
from kohakuterrarium.mcp_server.config import MCPToolsConfig
from kohakuterrarium.mcp_server.delegation.adapters import DelegationAdapters
from kohakuterrarium.mcp_server.delegation.history import DelegationHistory
from kohakuterrarium.testing.llm import ScriptedLLM


async def test_a_turn_a_plugin_ended_is_an_error_with_its_text(
    tmp_path, worker, monkeypatch
):
    async def stopped_by_a_plugin(event):
        return TurnResult(status="stopped", text="partial", error="Stopped: x")

    config = MCPToolsConfig(workspace=tmp_path, tools=[], delegation=worker())
    owner = DelegationAdapters(
        config, "test-adapters", llm_factory=lambda _: ScriptedLLM(["hello"])
    )
    execution = owner.create("worker", DelegationHistory())
    try:
        assert (await execution.run("first", "task")).state == JobState.DONE
        (live,) = (await owner.engine()).list_creatures()
        monkeypatch.setattr(live, "inject_event", stopped_by_a_plugin)
        result = await execution.run("second", "go on")
        assert (result.state, result.output) == (JobState.ERROR, "partial")
        assert result.error == "Stopped: x" and result.metadata["status"] == "stopped"
    finally:
        await execution.close()
        await owner.close()
