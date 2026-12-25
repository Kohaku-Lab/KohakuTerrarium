"""What a task prints on standard output: the answer, or all about it as JSON."""

import errno
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.core.turn import TurnResult

token_snapshot = deferred("kohakuterrarium.core.token_ledger:token_snapshot")
selector_of = deferred("kohakuterrarium.llm.cost:selector_of")

_COUNTED = ("prompt", "completion", "cached", "total", "cost_usd", "unpriced_tokens")


class Account:
    """What one task used, made before it starts, and the JSON that reports it.

    ``session`` is the file ``kt resume`` goes on with, None for a run that is not saved.
    """

    def __init__(self, agent: "Agent", session: Path | None) -> None:
        self._agent, self._session = agent, session
        self._before = token_snapshot(agent)["token_usage"]

    def report(
        self,
        answer: str,
        result: "TurnResult",
        code: int,
        error: str,
        questions: list[str],
    ) -> str:
        """All that a program may want to know, as one JSON object."""
        told = {
            "answer": answer,
            "status": result.status,
            "exit_code": code,
            "error": error or None,
            "session": str(self._session.resolve()) if self._session else None,
            "model": selector_of(self._agent.llm) or None,
            "questions": questions,
            "tools": _tools(result),
            "tokens": self._used(),
            "seconds": round(result.duration_s, 1),
        }
        return json.dumps(told, ensure_ascii=False, indent=2)

    def _used(self) -> dict[str, Any]:
        """Tokens and their price in dollars, None where some of it has no known price."""
        after = token_snapshot(self._agent)["token_usage"]
        used = {
            name: after.get(name, 0) - self._before.get(name, 0) for name in _COUNTED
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


def print_out(text: str) -> None:
    """Print ``text``; a reader that has seen enough, such as ``head``, is no failure."""
    try:
        print(text, flush=True)
    except OSError as exc:
        # What is still held back would fail again when the process ends.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        gone = (errno.EPIPE, errno.EINVAL) if os.name == "nt" else (errno.EPIPE,)
        if exc.errno not in gone:
            raise


__all__ = ["Account", "print_out"]
