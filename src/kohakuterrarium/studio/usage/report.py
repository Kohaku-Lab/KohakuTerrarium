"""The use of the last days as text: in total, and by day, model, creature and more."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from kohakuterrarium.llm.cost import is_covered, made_media, provider_of
from kohakuterrarium.llm.presets.own_prices import known_price
from kohakuterrarium.studio.usage import DAYS, MOST_DAYS
from kohakuterrarium.studio.usage.plans import Plan, Window
from kohakuterrarium.studio.usage.recorded import Used
from kohakuterrarium.studio.usage.spent import Session, Spent, Sum, start_of_day

LISTED = 8
TITLE = 50
_HEAD = (
    "What the sessions of this KT recorded, with sub-agents, compaction, session "
    "summaries, web searches by a model, pictures, videos and embeddings by an API. "
    "Money is worked out from list prices; what the provider bills is what counts. Not "
    "in it: answers cut off before the provider told their tokens."
)
_WHAT = {
    "": "answers",
    "compaction": "compaction",
    "btw": "side conversations (/btw)",
    "session_summary": "session summaries",
    "web_search": "web search",
    "embedding": "embeddings for the history search",
    "image_gen": "pictures",
    "grok_image_gen": "pictures",
    "video_gen": "videos",
}
# A number of the cost, and its words for one and for several.
_MADE = (
    ("pictures", "1 picture", "{n} pictures"),
    ("videos", "1 video", "{n} videos"),
)
# What costs less is said without an amount.
_CENT = 0.01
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
    """What is to pay, what a subscription covers with its price from a cent on, and
    what has no known price."""
    parts = []
    paid = cost["cost_usd"] - cost["covered_usd"]
    if paid > 1e-8:
        parts.append(_dollars(paid, say))
    if (by_api := cost["covered_usd"]) >= _CENT:
        usd = _dollars(by_api, say)
        parts.append(say("covered by a subscription ({usd} if paid by API)", usd=usd))
    elif by_api or is_covered(cost):
        parts.append(say("covered by a subscription"))
    if cost["unpriced_tokens"]:
        tokens = count(cost["unpriced_tokens"])
        parts.append(say("no price known for {n} tokens", n=tokens))
    if unpriced := cost["unpriced_media"]:
        one = "no price known for 1 picture or video"
        several = "no price known for {n} pictures and videos"
        parts.append(say(one if unpriced == 1 else several, n=f"{unpriced:.0f}"))
    return " + ".join(parts) or _dollars(0, say)


def _dollars(value: float, say: Say) -> str:
    small = 0 < value < _CENT
    return say("less than $0.01") if small else f"${value:.2f}"


def count(tokens: float) -> str:
    """A number of tokens in a short form, as in ``1.2M``."""
    for size, unit in ((1_000_000, "M"), (1_000, "k")):
        if tokens >= size:
            return f"{tokens / size:.1f}{unit}"
    return f"{tokens:.0f}"


def said(used: Sum, say: Say = in_english) -> str:
    """Tokens in and out, the pictures and videos, and what it all cost."""
    values = {
        "sent": count(used.tokens_in),
        "cached": count(used.cached),
        "got": count(used.tokens_out),
    }
    parts = []
    if used.cached:
        parts.append(say("{sent} in ({cached} of it cached), {got} out", **values))
    elif used.tokens:
        parts.append(say("{sent} in, {got} out", **values))
    for kind, one, several in _MADE:
        if n := used.cost[kind]:
            parts.append(say(one if n == 1 else several, n=f"{n:.0f}"))
    if not parts:
        return say("nothing")
    what = parts[0]
    for more in parts[1:]:
        what = say("{used}, {more}", used=what, more=more)
    return say("{used}: {money}", used=what, money=money(used.cost, say))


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
        one = "1 session could not be read; it is not in it."
        several = "{n} sessions could not be read; they are not in it."
        lines.append(say(one if found.unread == 1 else several, n=found.unread))
    if found.rows:
        if 1 < days <= DAYS:
            lines += _days(found, say)
        for title, key in (
            ("By model:", lambda _, used: _model(used, say)),
            ("By what it was for:", lambda _, used: _what(used, say)),
            ("By creature:", lambda _, used: used.creature),
            ("By session:", _session),
        ):
            lines += _table(found, title, key, say)
        lines += _media(found, say)
    return "\n".join(lines + _plans(plans, found, say))


def _model(used: Used, say: Say) -> str:
    if not used.model:
        return say("model not recorded")
    price = known_price(used.model)
    if price is None or not price.is_own:
        return used.model
    return say("{model} (your price)", model=used.model)


def _what(used: Used, say: Say) -> str:
    if used.what in _WHAT:
        return say(_WHAT[used.what])
    return say("sub-agent {name}", name=used.what)


def _session(session: Session, used: Used) -> str:
    title = " ".join(session.title.split())
    title = title if len(title) <= TITLE else title[: TITLE - 1] + "…"
    if not session.name:
        return title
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


def _media(found: Spent, say: Say) -> list[str]:
    """Pictures and videos by model and size; nothing when none were made."""
    rows = [one for one in found.rows if made_media(one[1].costs)]
    if not rows:
        return []
    title = "Pictures and videos, by model and size:"
    return _table(Spent(found.since, rows), title, _model_and_size, say)


def _model_and_size(_: Session, used: Used) -> str:
    return ", ".join(filter(None, (used.model, used.size)))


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
        told = "; ".join(_left(window, say) for window in plan.windows)
        if plan.measured_at is not None:
            when = datetime.fromtimestamp(plan.measured_at)
            told = say("{told} (as of {when:%a %d %b %H:%M})", told=told, when=when)
        told = told or say("the provider gave no figures now")
        lines.append(f"- {plan.provider}: {told}")
    covered = {
        provider_of(used.model) for _, used in found.rows if is_covered(used.costs)
    }
    known = {plan.provider for plan in plans}
    unseen = "KT cannot see what is left; the provider's own app or page shows it"
    lines += [f"- {name}: {say(unseen)}" for name in sorted(covered - known - {""})]
    return ["", say("What is left of subscriptions:"), *lines] if lines else []


def _left(window: Window, say: Say) -> str:
    words = (window.name, _span(window.minutes, say))
    values = {
        "name": " ".join(word for word in words if word) or "limit",
        "left": f"{max(0, 100 - window.used_percent):.0f}",
    }
    if not window.resets_at:
        return say("{name}: {left}% left", **values)
    when = datetime.fromtimestamp(window.resets_at)
    text = "{name}: {left}% left, starts over {when:%a %d %b %H:%M}"
    return say(text, **values, when=when)


def _span(minutes: float | None, say: Say) -> str:
    if not minutes:
        return ""
    hours = minutes / 60
    if hours >= 48:
        return say("{n} days", n=f"{hours / 24:.0f}")
    return say("{n} hours", n=f"{hours:.0f}")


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
