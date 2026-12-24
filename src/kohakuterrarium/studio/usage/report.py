"""The use of the last days as text: in total, and by day, model, creature and more."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from kohakuterrarium.llm.cost import provider_of
from kohakuterrarium.studio.usage.plans import Plan
from kohakuterrarium.studio.usage.recorded import Used
from kohakuterrarium.studio.usage.spent import Session, Spent, Sum, start_of_day

DAYS = 7
MOST_DAYS = 366
LISTED = 8
TITLE = 50
_HEAD = (
    "Tokens the sessions of this KT recorded, with sub-agents, compaction, session "
    "summaries and web searches by a model. Money is worked out from list prices; what "
    "the provider bills is what counts. Not in it: pictures, videos, embeddings by an "
    "API, and answers cut off before the provider told their tokens."
)
_WHAT = {
    "": "answers",
    "compaction": "compaction",
    "session_summary": "session summaries",
    "web_search": "web search",
}
Say = Callable[..., str]


def in_english(text: str, /, **values: Any) -> str:
    """A sentence as it is written here, filled in with ``values``."""
    return text.format(**values)


def days_of(name: str) -> int | None:
    """The number of days ``name`` asks for, :data:`DAYS` when empty, else None."""
    if not name:
        return DAYS
    right = name.isdecimal() and 0 < int(name) <= MOST_DAYS
    return int(name) if right else None


def money(cost: dict[str, float], say: Say = in_english) -> str:
    """What is to pay, what a subscription covers, and what has no known price."""
    parts = []
    paid = cost["cost_usd"] - cost["covered_usd"]
    if paid > 1e-8:
        parts.append(_dollars(paid, say))
    if by_api := cost["covered_usd"]:
        usd = _dollars(by_api, say)
        parts.append(say("covered by a subscription ({usd} if paid by API)", usd=usd))
    elif cost["covered_tokens"]:
        parts.append(say("covered by a subscription"))
    if cost["unpriced_tokens"]:
        tokens = count(cost["unpriced_tokens"])
        parts.append(say("no price known for {n} tokens", n=tokens))
    return " + ".join(parts) or _dollars(0, say)


def _dollars(value: float, say: Say) -> str:
    small = 0 < value < 0.01
    return say("less than $0.01") if small else f"${value:.2f}"


def count(tokens: float) -> str:
    """A number of tokens in a short form, as in ``1.2M``."""
    for size, unit in ((1_000_000, "M"), (1_000, "k")):
        if tokens >= size:
            return f"{tokens / size:.1f}{unit}"
    return f"{tokens:.0f}"


def said(used: Sum, say: Say = in_english) -> str:
    """Tokens in and out, and what they cost."""
    if not used.tokens:
        return say("nothing")
    values = {
        "sent": count(used.tokens_in),
        "cached": count(used.cached),
        "got": count(used.tokens_out),
        "money": money(used.cost, say),
    }
    if used.cached:
        return say("{sent} in ({cached} of it cached), {got} out: {money}", **values)
    return say("{sent} in, {got} out: {money}", **values)


def report(
    found: Spent, plans: list[Plan], now: datetime, days: int, say: Say = in_english
) -> str:
    """Everything about the use of ``days`` days, and what is left of ``plans``."""
    today = said(found.total(start_of_day(now)), say)
    lines = [say(_HEAD), "", say("Today: {used}", used=today)]
    if days > 1:
        used = said(found.total(), say)
        lines.append(say("Last {days} days: {used}", days=days, used=used))
    if found.unread:
        text = "{n} sessions could not be read; they are not in it."
        lines.append(say(text, n=found.unread))
    if found.rows:
        if 1 < days <= DAYS:
            lines += _days(found, say)
        for title, key in (
            ("By model:", lambda _, used: used.model or say("model not recorded")),
            ("By what it was for:", lambda _, used: _what(used, say)),
            ("By creature:", lambda _, used: used.creature),
            ("By session:", _session),
        ):
            lines += _table(found, title, key, say)
    return "\n".join(lines + _plans(plans, found, say))


def _what(used: Used, say: Say) -> str:
    if used.what in _WHAT:
        return say(_WHAT[used.what])
    return say("sub-agent {name}", name=used.what)


def _session(session: Session, used: Used) -> str:
    title = " ".join(session.title.split())
    title = title if len(title) <= TITLE else title[: TITLE - 1] + "…"
    return f'{session.name} "{title}"' if title else session.name


def _table(
    found: Spent, title: str, key: Callable[[Session, Used], str], say: Say
) -> list[str]:
    sums = found.by(key)
    lines = [
        "",
        say(title),
        *(f"- {name}: {said(s, say)}" for name, s in sums[:LISTED]),
    ]
    if len(sums) > LISTED:
        rest = Sum()
        for _, one in sums[LISTED:]:
            rest.join(one)
        used = said(rest, say)
        lines.append(say("- {n} more: {used}", n=len(sums) - LISTED, used=used))
    return lines


def _days(found: Spent, say: Say) -> list[str]:
    sums = found.by(lambda _, used: datetime.fromtimestamp(used.at).date())
    lines = [
        f"- {say('{day:%a %d %b}', day=day)}: {said(one, say)}"
        for day, one in sorted(sums, key=_first)
    ]
    return ["", say("By day:"), *lines]


def _first(one: tuple[Any, Any]) -> Any:
    return one[0]


def _plans(plans: list[Plan], found: Spent, say: Say) -> list[str]:
    lines = []
    for plan in plans:
        left = "; ".join(
            _left(window.name, window.used_percent, window.resets_at, say)
            for window in plan.windows
        )
        told = left or say("the provider gave no figures now")
        lines.append(f"- {plan.provider}: {told}")
    covered = {
        provider_of(used.model)
        for _, used in found.rows
        if used.costs["covered_tokens"]
    }
    known = {plan.provider for plan in plans}
    unseen = "KT cannot see what is left; the provider's own app or page shows it"
    lines += [f"- {name}: {say(unseen)}" for name in sorted(covered - known - {""})]
    return ["", say("What is left of subscriptions:"), *lines] if lines else []


def _left(name: str, used: float, resets_at: float | None, say: Say) -> str:
    values = {"name": name, "left": f"{max(0, 100 - used):.0f}"}
    if not resets_at:
        return say("{name}: {left}% left", **values)
    when = datetime.fromtimestamp(resets_at)
    text = "{name}: {left}% left, starts over {when:%a %d %b %H:%M}"
    return say(text, **values, when=when)


__all__ = [
    "DAYS",
    "MOST_DAYS",
    "count",
    "days_of",
    "in_english",
    "money",
    "report",
    "said",
]
