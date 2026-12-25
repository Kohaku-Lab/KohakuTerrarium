"""Tokens and money of a conversation: what is counted, and how it is said."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.llm.cost import (
    add_cost,
    cost_fields,
    estimated_cost,
    is_covered,
    is_unpriced,
    made_media,
    no_cost,
)
from kohakuterrarium.terminal.ktui.format import duration, tokens
from kohakuterrarium.terminal.ktui.words import many, say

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
    # What the creature gets of files, see ``given_rules``.
    given: dict[str, Any] = field(default_factory=dict)
    # A sound or video was not played for want of what opens it.
    lacks_converter: bool = False
    cost: dict[str, float] = field(default_factory=no_cost)
    # The last report of each sub-agent, by its job.
    children: dict[str, dict[str, Any]] = field(default_factory=dict)

    def take_sizes(self, info: Mapping[str, Any]) -> None:
        """Take over the context sizes and file rules of a ``session_info``, if it has them."""
        self.given = info.get("given") or self.given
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
        if limit >= self.max_context:
            return say("{pct}% of {most}", pct=pct, most=tokens(limit))
        return say(
            "{pct}% of {most} (the model holds {holds})",
            pct=pct,
            most=tokens(limit),
            holds=tokens(self.max_context),
        )

    def add(self, call: Mapping[str, Any]) -> None:
        """Count one request. A record without a cost is estimated by the model."""
        self.add_beside(call)
        filled = call.get("context_tokens") or call.get("prompt_tokens")
        self.last_prompt = int(filled or 0) or self.last_prompt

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
        empty = not used and not made_media(child)
        if not job or empty or used < _total(self.children.get(job, {})):
            return
        model = str(child.get("llm_name") or child.get("model") or "")
        cost = cost_fields(child) or estimated_cost(model, child)
        self.children[job] = {**child, **cost}

    def child_cost(self) -> dict[str, float]:
        return cost_together(self.children.values())

    def whole_cost(self) -> dict[str, float]:
        """What the conversation and its sub-agents cost together."""
        total = self.child_cost()
        add_cost(total, self.cost)
        return total


def cost_together(records: Iterable[Mapping[str, Any]]) -> dict[str, float]:
    total = no_cost()
    for record in records:
        add_cost(total, record)
    return total


def made_words(cost: Mapping[str, float]) -> str:
    """The pictures and videos of a cost, as in ``40 pictures · 1 video``, or nothing."""
    pictures, videos = int(cost.get("pictures") or 0), int(cost.get("videos") or 0)
    parts = [many(pictures, "{n} picture", "{n} pictures")] if pictures else []
    parts += [many(videos, "{n} video", "{n} videos")] if videos else []
    return " · ".join(parts)


IN_AND_OUT = "in {prompt} · out {out}"


def used(report: Mapping[str, Any]) -> str:
    """The tokens of a report, as in ``in 12.0k (cache 9.0k) · out 1.2k``, or nothing."""
    prompt, out = report.get("prompt_tokens"), report.get("completion_tokens")
    if not (prompt or out):
        return ""
    cached = report.get("cached_tokens")
    said = say("in {prompt} (cache {cached}) · out {out}") if cached else IN_AND_OUT
    return say(said, prompt=tokens(prompt), cached=tokens(cached), out=tokens(out))


def child_stats(report: Mapping[str, Any]) -> str:
    """What a finished sub-agent took: turns, tools, tokens and time."""
    turns, tools = report.get("turns"), report.get("tools_used")
    took = report.get("duration")
    parts = (
        many(turns, "{n} turn", "{n} turns") if turns else "",
        many(len(tools), "{n} tool", "{n} tools") if tools else "",
        used(report),
        duration(took) if took else "",
    )
    return " · ".join(p for p in parts if p) or say("done")


def _total(report: Mapping[str, Any]) -> int:
    both = (report.get("prompt_tokens") or 0) + (report.get("completion_tokens") or 0)
    return int(report.get("total_tokens") or both or 0)


_UNPRICED_MEDIA = "price unknown for {n} pictures and videos"


def _to_pay(cost: Mapping[str, float], digits: int) -> list[str]:
    paid = cost["cost_usd"] - cost["covered_usd"]
    # Adding fractions leaves less than a hundred-millionth of a dollar.
    if paid > 1e-8 or not (is_covered(cost) or is_unpriced(cost)):
        return [f"${max(0, paid):.{digits}f}"]
    return []


def money_in_short(cost: Mapping[str, float]) -> str:
    """``money`` for a narrow place: no API price, no count of tokens."""
    parts = _to_pay(cost, 2)
    parts += [say("subscription")] if is_covered(cost) else []
    if is_unpriced(cost):
        parts.append(say("unknown") if parts else say("price unknown"))
    return " · ".join(parts)


def money(cost: Mapping[str, float], digits: int = 4) -> str:
    """What is to pay, what a subscription pays, and what has no known price."""
    parts = _to_pay(cost, digits)
    if is_covered(cost):
        by_api = cost["covered_usd"]
        known = f"{by_api:.{digits}f}"
        shown = say("${by_api} if paid by API", by_api=known) if by_api else ""
        if parts:
            shown = shown or say("used too, API price unknown")
            parts.append(say("subscription: {shown}", shown=shown))
        elif shown:
            parts.append(say("part of your subscription ({shown})", shown=shown))
        else:
            parts.append(say("part of your subscription"))
    if cost["unpriced_tokens"]:
        count = tokens(int(cost["unpriced_tokens"]))
        parts.append(say("price unknown for {count} tokens", count=count))
    if media := int(cost["unpriced_media"]):
        one, several = "price unknown for {n} picture or video", _UNPRICED_MEDIA
        parts.append(many(media, one, several))
    return " · ".join(parts)
