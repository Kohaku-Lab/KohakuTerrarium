"""What one task used and called, as plain data."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.core.turn import TurnResult

token_snapshot = deferred("kohakuterrarium.core.token_ledger:token_snapshot")
usage_beside = deferred("kohakuterrarium.core.token_ledger:usage_beside")
selector_of = deferred("kohakuterrarium.llm.cost:selector_of")

_COUNTED = ("prompt", "completion", "cached", "total", "cost_usd", "unpriced_tokens")


class Account:
    """What ``agent`` used for one task; made before the task starts."""

    def __init__(self, agent: "Agent") -> None:
        self._agent = agent
        self._before = token_snapshot(agent)["token_usage"]
        manager = getattr(agent, "compact_manager", None)
        compaction = manager.current if manager is not None else None
        # What was under way before the task and is not counted yet is no part of it.
        self._earlier = None if compaction is None or compaction.used else compaction

    def of(self, result: "TurnResult") -> dict[str, Any]:
        """The answer, how the work ended, the model, the tools and the tokens."""
        told = [one.detail for one in result.activities if one.kind == "command_result"]
        return {
            "answer": result.text or "\n".join(told),
            "status": result.status,
            "error": result.error,
            "refusal": result.error_details.get("refusal"),
            "model": selector_of(self._agent.llm) or None,
            "tools": _tools(result),
            "tokens": self._used(),
            "seconds": result.duration_s,
        }

    def _used(self) -> dict[str, Any]:
        """Tokens and their price in dollars, None where some of it has no known price."""
        after = token_snapshot(self._agent)["token_usage"]
        earlier = usage_beside(self._earlier.used if self._earlier else {})
        used = {
            name: after.get(name, 0) - self._before.get(name, 0) - earlier.get(name, 0)
            for name in _COUNTED
        }
        unpriced = used.pop("unpriced_tokens")
        used["cost_usd"] = None if unpriced else round(used["cost_usd"], 6)
        return used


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
