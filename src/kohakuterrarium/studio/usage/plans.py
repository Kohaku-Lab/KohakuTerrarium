"""What is left of the subscriptions this KT is signed in to."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

get_usage_async = deferred(
    "kohakuterrarium.studio.identity.codex.oauth:get_usage_async"
)
get_usage = deferred("kohakuterrarium.studio.identity.grok.subscription:get_usage")

logger = get_logger(__name__)

SECONDS = 12.0


@dataclass(frozen=True)
class Window:
    """A limit of a subscription: how much of it is used, and when it starts over."""

    name: str
    used_percent: float
    resets_at: float | None = None


@dataclass(frozen=True)
class Plan:
    """A subscription; without ``windows`` its provider gave no figures."""

    provider: str
    windows: tuple[Window, ...] = ()


def _codex(answer: dict[str, Any]) -> list[Window]:
    windows = []
    for limits in answer.get("snapshots") or []:
        name = limits.get("limit_name") or ""
        for window in (limits.get("primary"), limits.get("secondary")):
            if window:
                span = _span(window.get("window_minutes"))
                said = " ".join(word for word in (name, span) if word) or "limit"
                windows.append(
                    Window(said, window["used_percent"], window.get("resets_at"))
                )
    return windows


def _span(minutes: Any) -> str:
    if not minutes:
        return ""
    hours = minutes / 60
    return f"{hours / 24:.0f} days" if hours >= 48 else f"{hours:.0f} hours"


def _grok(answer: dict[str, Any]) -> list[Window]:
    window = answer.get("window")
    if not window:
        return []
    return [Window(window["period"], window["used_percent"], window.get("resets_at"))]


async def _plan(
    provider: str,
    ask: Callable[[], Awaitable[dict[str, Any]]],
    read: Callable[[dict[str, Any]], list[Window]],
) -> Plan | None:
    try:
        answer = await asyncio.wait_for(ask(), SECONDS)
        if answer.get("status") == "not_logged_in":
            return None
        return Plan(provider, tuple(read(answer)))
    except Exception as exc:  # noqa: BLE001 - the recorded use can still be told
        logger.warning(
            "A subscription gave no figures", provider=provider, error=str(exc)
        )
        return Plan(provider)


async def plans_left() -> list[Plan]:
    """Every subscription that is signed in, asked from its provider now."""
    found = await asyncio.gather(
        _plan("codex", lambda: get_usage_async(), _codex),
        _plan("grok-subscription", lambda: get_usage(), _grok),
    )
    return [plan for plan in found if plan is not None]


__all__ = ["Plan", "Window", "plans_left"]
