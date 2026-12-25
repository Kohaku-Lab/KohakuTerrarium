"""Count what model requests beside a conversation used, and the pictures they made."""

import uuid
from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.metrics_hook import observe_made, observe_usage
from kohakuterrarium.core.token_ledger import ledger_for
from kohakuterrarium.llm.cost import call_cost, identity, media_cost, selector_of
from kohakuterrarium.llm.media.made import MediaMade
from kohakuterrarium.llm.usage import take_lost_usage

_COUNTS = (
    "prompt_tokens",
    "completion_tokens",
    "cached_tokens",
    "reasoning_tokens",
    "total_tokens",
)


def usage_row(role: str, usage: Mapping[str, Any], llm: Any = None) -> dict[str, Any]:
    """The report on ``usage`` of the model ``llm`` by ``role``; empty without tokens."""
    counts = {name: int(usage.get(name) or 0) for name in _COUNTS}
    if not any(counts.values()):
        return {}
    if not counts["total_tokens"]:
        counts["total_tokens"] = counts["prompt_tokens"] + counts["completion_tokens"]
    row = {"subagent": role, "job_id": f"usage_{uuid.uuid4().hex}", **counts}
    if llm is not None:
        row |= {"llm_name": selector_of(llm), "model": identity(llm)[1]}
        observe_usage(llm, usage)
    return row | call_cost(llm, usage)


def last_rows(role: str, llm: Any) -> list[dict[str, Any]]:
    """The reports on the last answer of ``llm`` and on the requests that gave none."""
    last = getattr(llm, "last_usage", None)
    used = [*take_lost_usage(llm), *([last] if isinstance(last, Mapping) else [])]
    return [row for usage in used if (row := usage_row(role, usage, llm))]


def record_usage(
    agent: Any, role: str, usage: Mapping[str, Any], llm: Any = None
) -> None:
    """Add ``usage`` to the session totals of ``agent`` under ``role``.

    It is reported as the usage of a sub-agent called ``role``, so it never
    counts as what fills the agent's own context. ``llm`` is the model asked;
    without it the cost of the tokens stays unknown.
    """
    if row := usage_row(role, usage, llm):
        record_row(agent, row)


def record_made(agent: Any, role: str, made: MediaMade, provider: str) -> None:
    """Add pictures or videos to the session totals of ``agent`` under ``role``.

    ``provider`` is who made them; it says whether a subscription pays.
    """
    row = {
        "subagent": role,
        "job_id": f"usage_{uuid.uuid4().hex}",
        **dict.fromkeys(_COUNTS, 0),
        "llm_name": f"{provider}/{made.model}",
        "model": made.model,
        "size": made.size,
        **media_cost(made, provider),
    }
    observe_made(provider, made)
    record_row(agent, row)


def record_row(agent: Any, row: dict[str, Any]) -> None:
    """Add one report of :func:`usage_row` to the session totals of ``agent``."""
    router = getattr(agent, "output_router", None)
    if router is None:
        return
    checker = getattr(agent, "_termination_checker", None)
    if checker is not None:
        checker.count_tokens(row)
    ledger_for(agent).children.report(row["job_id"], row)
    router.notify_activity(
        "subagent_token_update", f"[{row['subagent']}]", metadata=row
    )


__all__ = ["last_rows", "record_made", "record_row", "record_usage", "usage_row"]
