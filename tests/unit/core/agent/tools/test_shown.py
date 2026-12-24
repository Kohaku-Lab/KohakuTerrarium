"""What the outputs are told of a call that ended."""

import asyncio

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent.tools.shown import shown_end
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.tools.results import completion_event, ended
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.testing.llm import ScriptedLLM

PICTURE = [TextPart(text="a page"), ImagePart(url="/api/sessions/g/artifacts/a.png")]
CHANGE = {"added": 1, "removed": 0}
RAN = SubAgentResult(
    output="w" * 9000, turns=3, duration=2.5, metadata={"tools_used": ["read"]}
)


@pytest.mark.parametrize(
    "result, kind, line, told",
    [
        (
            JobResult("j_1", output="hello", exit_code=0),
            "done",
            "OK",
            {"output": "hello", "output_preview": "hello", "exit_code": 0},
        ),
        (
            JobResult("j_1", output=PICTURE),
            "done",
            "OK",
            {"output": PICTURE, "result": [part.to_dict() for part in PICTURE]},
        ),
        (
            JobResult(
                "j_1",
                output="ok",
                metadata={"secret": 1, "session_metadata": {"backend": "deepseek"}},
            ),
            "done",
            "OK",
            {"tool_metadata": {"backend": "deepseek"}},
        ),
        (
            JobResult(
                "j_1",
                output="half",
                exit_code=2,
                metadata={"change": CHANGE, "canvas_preview": {"kind": "image"}},
            ),
            "error",
            "ERROR: Tool exited with code 2",
            {"final_state": "error", "result": "half", "change": CHANGE},
        ),
        (
            JobResult("j_1", error="No lock.", metadata={"command_started": False}),
            "error",
            "No lock.",
            {"final_state": "not_started", "error": "No lock."},
        ),
        (
            JobResult("j_1", output=PICTURE, error="stopped", cancelled=True),
            "error",
            "CANCELLED: stopped",
            {"cancelled": True, "result": [part.to_dict() for part in PICTURE]},
        ),
        (
            asyncio.CancelledError(),
            "error",
            "INTERRUPTED: User manually interrupted this job.",
            {"final_state": "interrupted", "interrupted": True, "cancelled": False},
        ),
        (RuntimeError("crash"), "error", "ERROR: crash", {"error": "crash"}),
        (
            RAN,
            "done",
            "OK",
            {"result": "w" * 9000, "turns": 3, "tools_used": ["read"], "subagent": "x"},
        ),
        (
            SubAgentResult(output="so far", error="lost", success=False, turns=1),
            "error",
            "ERROR: lost",
            {"result": "so far", "turns": 1, "final_state": "error"},
        ),
    ],
)
def test_the_end_of_a_call_reads_the_same_whichever_way_it_ran(
    result, kind, line, told
):
    is_subagent = isinstance(result, SubAgentResult)
    direct = shown_end("j_1", "x", ended(result), is_subagent=is_subagent)
    event = completion_event("j_1", result)
    assert shown_end("j_1", "x", ended(event), is_subagent=is_subagent) == direct
    activity, shown, said = direct
    assert activity == f"{'subagent' if is_subagent else 'tool'}_{kind}"
    assert shown == f"[j[1]] {line}"
    assert told.items() <= said.items()
    assert "secret" not in said
    assert kind == "done" or "canvas_preview" not in said


class _Shown(BaseOutputModule):
    def __init__(self) -> None:
        super().__init__()
        self.ends: list[tuple[str, dict]] = []

    async def write(self, content: str) -> None:
        """Only the ends of calls matter here."""

    def on_activity_with_metadata(self, activity_type, detail, metadata=None) -> None:
        if activity_type in ("tool_done", "tool_error"):
            self.ends.append((activity_type, metadata))


class _Counted:
    """Hears how the tools of this process end."""

    def __init__(self) -> None:
        self.tools: list[tuple[str, str]] = []

    def observe_tool(self, name: str, status: str, _ms: float, **_who) -> None:
        self.tools.append((name, status))


class _Judge(BasePlugin):
    """Looks at the last results after each round, to say whether to go on."""

    name = "judge"

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def contribute_termination_check(self):
        return self._look

    def _look(self, context) -> None:
        self.seen = [ended(one).state for one in context.recent_tool_results]


@pytest.mark.parametrize("background", [False, True])
async def test_a_failure_counts_and_shows_alike_in_the_background(tmp_path, background):
    @kt_tool
    async def dig() -> str:
        """Dig."""
        raise RuntimeError("rock")

    call = f"[/dig]\n@@run_in_background={str(background).lower()}\n[dig/]"
    shown, counted, judge = _Shown(), _Counted(), _Judge()
    agent = await Agent.build(
        AgentConfig(
            name="digger",
            agent_path=tmp_path,
            system_prompt="You dig.",
            tool_format="bracket",
            input=InputConfig(type="none"),
            output=OutputConfig(type="none"),
            termination={"max_turns": 10},
        ),
        llm=ScriptedLLM([call, "It is rock."]),
        tools=[dig],
        plugins=[judge],
        pwd=tmp_path,
        io="headless",
    )
    agent.output_router.add_secondary(shown)
    metrics.subscribe(counted)
    try:
        await agent.start()
        await asyncio.wait_for(agent.run_until_settled("dig", raise_on_error=False), 20)
        [(kind, said)] = shown.ends
        assert (kind, said["final_state"]) == ("tool_error", "error")
        assert "rock" in said["error"]
        assert counted.tools == [("dig", "error")]
        assert judge.seen == ["error"]
    finally:
        metrics.unsubscribe(counted)
        await agent.stop()
