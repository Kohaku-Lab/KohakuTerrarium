"""What one task used and called, as plain data."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.core.turn import TurnResult

TokenLedger = deferred("kohakuterrarium.core.token_ledger:TokenLedger")
token_snapshot = deferred("kohakuterrarium.core.token_ledger:token_snapshot")
usage_beside = deferred("kohakuterrarium.core.token_ledger:usage_beside")
is_unpriced = deferred("kohakuterrarium.llm.cost:is_unpriced")
selector_of = deferred("kohakuterrarium.llm.cost:selector_of")

_TOKENS = ("prompt", "completion", "cached", "total")
_COUNTED = (*_TOKENS, "cost_usd", "unpriced_tokens", "unpriced_media")


class _Helpers(BaseOutputModule):
    """Hears what the sub-agents of ``agent``, and the models its tools and plugins ask,
    use from now on; sub-agents that run already are left out."""

    def __init__(self, agent: "Agent") -> None:
        super().__init__()
        manager = getattr(agent, "subagent_manager", None)
        running = manager.get_running_jobs() if manager is not None else []
        self._earlier = {job.job_id for job in running}
        # By job: its newest report, which holds all that it used so far.
        self._reports: dict[str, dict[str, Any]] = {}

    async def write(self, content: str) -> None:
        """What is said is not counted."""

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any]
    ) -> None:
        job = str(metadata.get("job_id") or "")
        if activity_type == "subagent_token_update" and job not in self._earlier:
            self._reports[job] = metadata

    def used(self) -> dict[str, int | float]:
        """All of it together, in the ``token_usage`` shape."""
        ledger = TokenLedger()
        for report in self._reports.values():
            ledger.add_beside(report)
        return ledger.totals()


class Account:
    """What ``agent`` used for one task; made before the task starts."""

    def __init__(self, agent: "Agent") -> None:
        self._agent = agent
        self._helpers = _Helpers(agent)
        agent.output_router.add_secondary(self._helpers)
        self._before = token_snapshot(agent)["token_usage"]
        manager = getattr(agent, "compact_manager", None)
        compaction = manager.current if manager is not None else None
        # What was under way before the task and is not counted yet is no part of it.
        self._earlier = None if compaction is None or compaction.used else compaction

    def close(self) -> None:
        """Count nothing that is used from now on by a sub-agent or for a tool."""
        self._agent.output_router.remove_secondary(self._helpers)

    def of(self, result: "TurnResult") -> dict[str, Any]:
        """The answer, how the work ended, the model, the tools and the tokens: those of
        the agent itself, and ``all_tokens`` with those of its sub-agents and tools."""
        own, helpers = self._own(), self._helpers.used()
        both = {name: own[name] + helpers[name] for name in _COUNTED}
        told = [one.detail for one in result.activities if one.kind == "command_result"]
        return {
            "answer": result.text or "\n".join(told),
            "status": result.status,
            "error": result.error,
            "refusal": result.error_details.get("refusal"),
            "waiting_off": result.error_details.get("waiting_off"),
            "model": selector_of(self._agent.llm) or None,
            "tools": _tools(result),
            "tokens": _told(own),
            "all_tokens": _told(both),
            "seconds": result.duration_s,
        }

    def _own(self) -> dict[str, int | float]:
        """What the agent itself used."""
        after = token_snapshot(self._agent)["token_usage"]
        earlier = usage_beside(self._earlier.used if self._earlier else {})
        return {
            name: after.get(name, 0) - self._before.get(name, 0) - earlier.get(name, 0)
            for name in _COUNTED
        }


def _told(used: dict[str, int | float]) -> dict[str, Any]:
    """Tokens and their price in dollars, None where some of it has no known price."""
    cost = None if is_unpriced(used) else round(used["cost_usd"], 6)
    return {**{name: used[name] for name in _TOKENS}, "cost_usd": cost}


def _tools(result: "TurnResult") -> list[dict[str, Any]]:
    """The tool calls that ended, in the order in which they did."""
    names: dict[str, str] = {}
    calls = []
    for call in result.tool_calls:
        job = str(call.metadata.get("job_id") or "")
        if call.kind == "tool_start":
            names[job] = str(call.metadata.get("tool_name") or "")
            continue
        failed = call.kind == "tool_error"
        error = str(call.metadata.get("error") or call.detail) if failed else None
        calls.append({"name": names.get(job, ""), "error": error})
    return calls


__all__ = ["Account"]
