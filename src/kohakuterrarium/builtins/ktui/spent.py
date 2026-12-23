"""Tokens and money of a conversation: what is counted, and how it is said."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.builtins.ktui.format import duration, tokens
from kohakuterrarium.llm.cost import (
    add_cost,
    cost_fields,
    estimated_cost,
    no_cost,
)
from kohakuterrarium.utils.counted import counted

# Reports of a sub-agent: each holds all it used so far.
CHILD_KINDS = frozenset(
    {
        "subagent_token_update",
        "subagent_token_usage",
        "subagent_done",
        "subagent_error",
        "subagent_result",
    }
)


@dataclass
class Usage:
    """Token and context figures of a conversation, and what it cost."""

    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cached: int = 0
    last_prompt: int = 0
    max_context: int = 0
    # What the conversation is kept to, where that is less than the model holds.
    context_limit: int = 0
    cost: dict[str, float] = field(default_factory=no_cost)
    # The last report of each sub-agent, by its job.
    children: dict[str, dict[str, Any]] = field(default_factory=dict)

    def take_sizes(self, info: Mapping[str, Any]) -> None:
        """Take over the context sizes of a ``session_info``, if it has them."""
        if most := int(info.get("max_context", 0) or 0):
            self.max_context = most
            self.context_limit = int(info.get("context_limit", 0) or 0) or most

    def context_pct(self) -> int | None:
        limit = self.context_limit or self.max_context
        if not limit or not self.last_prompt:
            return None
        return min(100, self.last_prompt * 100 // limit)

    def context_words(self) -> str:
        """How full the conversation is, and of what; empty when not known."""
        pct, limit = self.context_pct(), self.context_limit or self.max_context
        if pct is None:
            return ""
        holds = f" (the model holds {tokens(self.max_context)})"
        return f"{pct}% of {tokens(limit)}{holds if limit < self.max_context else ''}"

    def add(self, call: Mapping[str, Any]) -> None:
        """Count one request. A record without a cost is estimated by the model."""
        self.add_beside(call)
        self.last_prompt = int(call.get("prompt_tokens", 0) or 0) or self.last_prompt

    def add_beside(self, call: Mapping[str, Any]) -> None:
        """Count a request that says nothing about the context, as of a compaction."""
        self.tokens_in += int(call.get("prompt_tokens", 0) or 0)
        self.tokens_out += int(call.get("completion_tokens", 0) or 0)
        self.cached += int(call.get("cached_tokens", 0) or 0)
        add_cost(self.cost, cost_fields(call) or estimated_cost(self.model, call))

    def start_from(self, totals: Mapping[str, Any]) -> None:
        """Take over the running totals a server reports."""
        self.tokens_in = int(totals.get("prompt", 0) or 0)
        self.tokens_out = int(totals.get("completion", 0) or 0)
        self.cached = int(totals.get("cached", 0) or 0)
        spent = {
            "prompt_tokens": self.tokens_in,
            "completion_tokens": self.tokens_out,
            "cached_tokens": self.cached,
        }
        self.cost = cost_fields(totals) or estimated_cost(self.model, spent)

    def report(self, child: Mapping[str, Any]) -> None:
        """Keep the largest report of a sub-agent, whichever comes last."""
        job, used = str(child.get("job_id") or ""), _total(child)
        if not job or used < max(1, _total(self.children.get(job, {}))):
            return
        model = str(child.get("llm_name") or child.get("model") or "")
        cost = cost_fields(child) or estimated_cost(model, child)
        self.children[job] = {**child, **cost}

    def child_cost(self) -> dict[str, float]:
        total = no_cost()
        for child in self.children.values():
            add_cost(total, child)
        return total

    def whole_cost(self) -> dict[str, float]:
        """What the conversation and its sub-agents cost together."""
        total = self.child_cost()
        add_cost(total, self.cost)
        return total


def used(report: Mapping[str, Any]) -> str:
    """The tokens of a report, as in ``in 12.0k (cache 9.0k) · out 1.2k``, or nothing."""
    prompt, out = report.get("prompt_tokens"), report.get("completion_tokens")
    if not (prompt or out):
        return ""
    cached = report.get("cached_tokens")
    share = f" (cache {tokens(cached)})" if cached else ""
    return f"in {tokens(prompt)}{share} · out {tokens(out)}"


def child_stats(report: Mapping[str, Any]) -> str:
    """What a finished sub-agent took: turns, tools, tokens and time."""
    turns, tools = report.get("turns"), report.get("tools_used")
    took = report.get("duration")
    parts = (
        counted(turns, "turn") if turns else "",
        counted(len(tools), "tool") if tools else "",
        used(report),
        duration(took) if took else "",
    )
    return " · ".join(p for p in parts if p) or "done"


def _total(report: Mapping[str, Any]) -> int:
    both = (report.get("prompt_tokens") or 0) + (report.get("completion_tokens") or 0)
    return int(report.get("total_tokens") or both or 0)


def _to_pay(cost: Mapping[str, float], digits: int) -> list[str]:
    paid = cost["cost_usd"] - cost["covered_usd"]
    # Adding fractions leaves less than a hundred-millionth of a dollar.
    if paid > 1e-8 or not (cost["covered_tokens"] or cost["unpriced_tokens"]):
        return [f"${max(0, paid):.{digits}f}"]
    return []


def money_in_short(cost: Mapping[str, float]) -> str:
    """``money`` for a narrow place: no API price, no count of tokens."""
    parts = _to_pay(cost, 2)
    parts += ["subscription"] if cost["covered_tokens"] else []
    if cost["unpriced_tokens"]:
        parts.append("unknown" if parts else "price unknown")
    return " · ".join(parts)


def money(cost: Mapping[str, float], digits: int = 4) -> str:
    """What is to pay, what a subscription pays, and what has no known price."""
    parts = _to_pay(cost, digits)
    if cost["covered_tokens"]:
        by_api = cost["covered_usd"]
        shown = f"${by_api:.{digits}f} if paid by API" if by_api else ""
        if parts:
            parts.append(f"subscription: {shown or 'used too, API price unknown'}")
        else:
            known = f" ({shown})" if shown else ""
            parts.append(f"part of your subscription{known}")
    if cost["unpriced_tokens"]:
        count = tokens(int(cost["unpriced_tokens"]))
        parts.append(f"price unknown for {count} tokens")
    return " · ".join(parts)
