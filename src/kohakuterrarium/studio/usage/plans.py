"""What is left of the subscriptions this KT is signed in to."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Any

from kohakuterrarium.llm.plan_windows import Window, kept, windows_of
from kohakuterrarium.llm.profiles.backend_registry import (
    load_backend_class,
    package_backends,
)
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

get_usage_async = deferred(
    "kohakuterrarium.studio.identity.codex.oauth:get_usage_async"
)
get_usage = deferred("kohakuterrarium.studio.identity.grok.subscription:get_usage")

logger = get_logger(__name__)

SECONDS = 12.0
Ask = Callable[[], Awaitable[list[Window] | None]]


@dataclass(frozen=True)
class Plan:
    """A subscription; without ``windows`` its provider gave no figures."""

    provider: str
    windows: tuple[Window, ...] = ()

    @property
    def measured_at(self) -> float | None:
        """Since when a figure of it is known at the longest; None: asked now."""
        times = [one.measured_at for one in self.windows if one.measured_at]
        return min(times, default=None)


async def _codex() -> list[Window] | None:
    answer = await get_usage_async()
    if answer.get("status") == "not_logged_in":
        return None
    windows = []
    for limits in answer.get("snapshots") or []:
        name = limits.get("limit_name") or ""
        for window in (limits.get("primary"), limits.get("secondary")):
            if window:
                minutes = window.get("window_minutes")
                used, resets_at = window["used_percent"], window.get("resets_at")
                windows.append(Window(name, used, resets_at, minutes))
    return windows


async def _grok() -> list[Window] | None:
    answer = await get_usage()
    if answer.get("status") == "not_logged_in":
        return None
    window = answer.get("window")
    if not window:
        return []
    return [Window(window["period"], window["used_percent"], window.get("resets_at"))]


async def _of_package(backend: LLMBackend) -> list[Window] | None:
    """What the class of a package tells, or what its answers told last."""
    owner = await asyncio.to_thread(load_backend_class, backend.backend_type)
    ask = getattr(owner, "plan_windows", None)
    if ask is None:
        found = await asyncio.to_thread(kept, backend.name)
    else:
        found = windows_of(await ask(backend))
    now = time.time()
    # Nothing known is no fault of the provider.
    return [one for one in found if not one.has_begun_anew(now)] or None


def _asks() -> dict[str, Ask]:
    """How each provider is asked that can tell what is left (requires blocking)."""
    asks: dict[str, Ask] = {"codex": _codex, "grok-subscription": _grok}
    telling = {name for name, one in package_backends().items() if one.plan_windows}
    if telling:
        for name, backend in load_backends().items():
            if backend.backend_type in telling:
                asks[name] = lambda backend=backend: _of_package(backend)
    return asks


async def _plan(provider: str, ask: Ask) -> Plan | None:
    try:
        windows = await asyncio.wait_for(ask(), SECONDS)
    except Exception as exc:  # noqa: BLE001 - the recorded use can still be told
        logger.warning(
            "A subscription gave no figures", provider=provider, error=str(exc)
        )
        return Plan(provider)
    return None if windows is None else Plan(provider, tuple(windows))


async def plans_left() -> list[Plan]:
    """Every subscription of which something is known, in what its provider says now or
    said last."""
    asks = await asyncio.to_thread(_asks)
    found = await asyncio.gather(*(_plan(name, ask) for name, ask in asks.items()))
    return [plan for plan in found if plan is not None]


async def plan_view(provider: str) -> dict[str, Any]:
    """What is left at one provider, as a page gets it.

    ``status`` is ``ok``, ``no_data`` when nothing is known, or ``unavailable`` when the
    provider did not answer. ``captured_at`` is the age of the ``windows``.
    """
    ask = (await asyncio.to_thread(_asks)).get(provider)
    plan = await _plan(provider, ask) if ask is not None else None
    if plan is None:
        return {"status": "no_data", "windows": []}
    if not plan.windows:
        return {"status": "unavailable", "windows": []}
    return {
        "status": "ok",
        "captured_at": plan.measured_at or time.time(),
        "windows": [asdict(one) for one in plan.windows],
    }


__all__ = ["Plan", "Window", "plan_view", "plans_left"]
