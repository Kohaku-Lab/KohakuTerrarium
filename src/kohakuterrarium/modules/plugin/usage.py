"""Count the tokens of a plugin's own model requests in the session."""

import uuid
from collections.abc import Mapping
from typing import Any

_COUNTS = (
    "prompt_tokens",
    "completion_tokens",
    "cached_tokens",
    "reasoning_tokens",
    "total_tokens",
)


def record_usage(agent: Any, role: str, usage: Mapping[str, Any]) -> None:
    """Add ``usage`` to the session totals of ``agent`` under ``role``.

    It is reported as the usage of a sub-agent called ``role``, so it never
    counts as what fills the agent's own context.
    """
    counts = {name: int(usage.get(name) or 0) for name in _COUNTS}
    router = getattr(agent, "output_router", None)
    if router is None or not any(counts.values()):
        return
    if not counts["total_tokens"]:
        counts["total_tokens"] = counts["prompt_tokens"] + counts["completion_tokens"]
    router.notify_activity(
        "subagent_token_update",
        f"[{role}]",
        metadata={"subagent": role, "job_id": f"usage_{uuid.uuid4().hex}", **counts},
    )


__all__ = ["record_usage"]
