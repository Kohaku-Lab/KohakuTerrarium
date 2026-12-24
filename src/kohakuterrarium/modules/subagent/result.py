"""What a sub-agent run ends with."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SubAgentResult:
    """Result from sub-agent execution.

    ``cancelled`` is a run the user stopped, ``interrupted`` one that its creature
    stopped or that ended with it; ``error`` says which.
    """

    output: str = ""
    success: bool = True
    error: str | None = None
    interrupted: bool = False
    cancelled: bool = False
    turns: int = 0
    duration: float = 0.0
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    # What the tokens cost, in the shape of ``llm.cost``.
    cost: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def stopped(self) -> bool:
        return self.interrupted or self.cancelled

    def facts(self) -> dict[str, Any]:
        """Who ran, for how long and at what price, as every display and record has it."""
        return {
            "subagent": self.metadata.get("subagent", ""),
            "llm_name": self.metadata.get("llm_name", ""),
            "model": self.metadata.get("model", ""),
            "tools_used": list(self.metadata.get("tools_used") or ()),
            "turns": self.turns,
            "duration": self.duration,
            "total_tokens": self.total_tokens,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cached_tokens": self.cached_tokens,
            **self.cost,
        }


def run_facts(result: Any = None) -> dict[str, Any]:
    """The facts of ``result``; empty ones for a call that ended without a run."""
    known = result if isinstance(result, SubAgentResult) else SubAgentResult()
    return known.facts()


__all__ = ["SubAgentResult", "run_facts"]
