"""``kt_look`` at 'usage': tokens and money of the last days, and what plans have left."""

import asyncio
from collections.abc import Callable
from datetime import datetime
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.cost import provider_of
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.usage.plans import Plan, plans_left
from kohakuterrarium.studio.usage.spent import Session, Spent, Sum, spent, start_of_day
from kohakuterrarium.studio.usage.recorded import Used

DAYS = 7
MOST_DAYS = 366
LISTED = 8
TITLE = 50
_HEAD = (
    "Tokens the sessions of this KT recorded, sub-agents included. Money is worked out "
    "from list prices; what the provider bills is what counts. Not in it: pictures, "
    "videos, and the requests that write summaries."
)


def money(cost: dict[str, float]) -> str:
    """What is to pay, what a subscription covers, and what has no known price."""
    parts = []
    paid = cost["cost_usd"] - cost["covered_usd"]
    if paid > 1e-8:
        parts.append(_dollars(paid))
    if cost["covered_tokens"]:
        by_api = cost["covered_usd"]
        shown = f" ({_dollars(by_api)} if paid by API)" if by_api else ""
        parts.append(f"covered by a subscription{shown}")
    if cost["unpriced_tokens"]:
        parts.append(f"no price known for {count(cost['unpriced_tokens'])} tokens")
    return " + ".join(parts) or _dollars(0)


def _dollars(value: float) -> str:
    return f"${value:.2f}" if value >= 0.01 or not value else "less than $0.01"


def count(tokens: float) -> str:
    """A number of tokens in a short form, as in ``1.2M``."""
    for size, unit in ((1_000_000, "M"), (1_000, "k")):
        if tokens >= size:
            return f"{tokens / size:.1f}{unit}"
    return f"{tokens:.0f}"


def _said(used: Sum) -> str:
    if not used.tokens:
        return "nothing"
    cached = f" ({count(used.cached)} of it cached)" if used.cached else ""
    tokens = f"{count(used.tokens_in)} in{cached}, {count(used.tokens_out)} out"
    return f"{tokens}: {money(used.cost)}"


async def in_short(reach: Reach) -> str:
    """Today and the last days in one line."""
    now = datetime.now().astimezone()
    found = await asyncio.to_thread(spent, reach.session_dirs, now, DAYS)
    return (
        f"today {_said(found.total(start_of_day(now)))}; "
        f"last {DAYS} days {_said(found.total())}"
    )


async def usage(reach: Reach, name: str) -> str:
    """The use of the last ``name`` days, 7 when it is empty, and what is left of plans."""
    if name and not (name.isdecimal() and 0 < int(name) <= MOST_DAYS):
        raise NotFoundError(
            f"No usage {name!r}. at='usage' has the last {DAYS} days, "
            "at='usage/30' the last 30"
        )
    days = int(name or DAYS)
    now = datetime.now().astimezone()
    found, plans = await asyncio.gather(
        asyncio.to_thread(spent, reach.session_dirs, now, days), plans_left()
    )
    lines = [_HEAD, "", f"Today: {_said(found.total(start_of_day(now)))}"]
    if days > 1:
        lines.append(f"Last {days} days: {_said(found.total())}")
    if found.unread:
        lines.append(f"{found.unread} sessions could not be read; they are not in it.")
    if found.rows:
        if 1 < days <= DAYS:
            lines += _days(found)
        lines += _table(found, "By model", _model)
        lines += _table(found, "By creature", lambda _, used: used.creature)
        lines += _table(found, "By session", _session)
    return "\n".join(lines + _plans(plans, found))


def _model(session: Session, used: Used) -> str:
    return used.model or "model not recorded"


def _session(session: Session, used: Used) -> str:
    title = " ".join(session.title.split())
    title = title if len(title) <= TITLE else title[: TITLE - 1] + "…"
    return f'{session.name} "{title}"' if title else session.name


def _table(found: Spent, title: str, key: Callable[[Session, Used], str]) -> list[str]:
    sums = found.by(key)
    lines = ["", f"{title}:", *(f"- {name}: {_said(s)}" for name, s in sums[:LISTED])]
    if len(sums) > LISTED:
        rest = Sum()
        for _, one in sums[LISTED:]:
            rest.join(one)
        lines.append(f"- {len(sums) - LISTED} more: {_said(rest)}")
    return lines


def _days(found: Spent) -> list[str]:
    sums = found.by(lambda _, used: datetime.fromtimestamp(used.at).date())
    return [
        "",
        "By day:",
        *(f"- {day:%a %d %b}: {_said(s)}" for day, s in sorted(sums, key=_first)),
    ]


def _first(one: tuple[Any, Any]) -> Any:
    return one[0]


def _plans(plans: list[Plan], found: Spent) -> list[str]:
    lines = []
    for plan in plans:
        left = "; ".join(
            f"{window.name}: {max(0, 100 - window.used_percent):.0f}% left{_until(window.resets_at)}"
            for window in plan.windows
        )
        lines.append(f"- {plan.provider}: {left or 'the provider gave no figures now'}")
    covered = {
        provider_of(used.model)
        for _, used in found.rows
        if used.costs["covered_tokens"]
    }
    known = {plan.provider for plan in plans}
    lines += [
        f"- {name}: KT cannot see what is left; the provider's own app or page shows it"
        for name in sorted(covered - known - {""})
    ]
    return ["", "What is left of subscriptions:", *lines] if lines else []


def _until(resets_at: float | None) -> str:
    if not resets_at:
        return ""
    return f", starts over {datetime.fromtimestamp(resets_at):%a %d %b %H:%M}"


__all__ = ["count", "in_short", "money", "usage"]
