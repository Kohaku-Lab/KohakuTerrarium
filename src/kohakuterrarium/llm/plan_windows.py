"""The limits of a subscription, and what the last answers of a provider told of them.

Packages use this module: :func:`keep` takes what came along with an answer, :func:`kept`
gives it back, to any process of this computer.
"""

import math
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Window:
    """A limit of a subscription: how much of it is used, and when it starts over.

    ``name`` says for what it holds, empty for everything; ``minutes`` is its length.
    ``measured_at`` is the time of an answer that told it, None when it was asked now.
    """

    name: str
    used_percent: float
    resets_at: float | None = None
    minutes: float | None = None
    measured_at: float | None = None

    @classmethod
    def of(cls, given: Any) -> "Window | None":
        """``given``, a window or a dict with its fields; None without a usable figure."""
        if isinstance(given, cls):
            return given
        if not isinstance(given, dict):
            return None
        used = _number(given.get("used_percent"))
        if used is None or used < 0:
            return None
        times = ("resets_at", "minutes", "measured_at")
        return cls(
            str(given.get("name") or ""),
            used,
            **{one: _number(given.get(one)) or None for one in times},
        )

    def has_begun_anew(self, now: float) -> bool:
        """Whether its figure is of the time before it started over."""
        if self.measured_at is None:
            return False
        if self.resets_at is not None:
            return self.resets_at <= now
        return self.minutes is not None and self.measured_at + self.minutes * 60 <= now


def windows_of(given: Any) -> list[Window]:
    """Those of ``given`` that have a usable figure."""
    if not isinstance(given, (list, tuple)):
        return []
    return [window for one in given if (window := Window.of(one)) is not None]


def keep(
    provider: str, windows: Iterable[Any], login: str = "", *, whole: bool = True
) -> None:
    """Remember what an answer of ``provider`` told now (requires blocking).

    ``login`` names the sign-in, in a form that may lie in a file: the figures of
    another one go. Without ``whole`` the windows that ``windows`` leaves out stay.
    """
    now = time.time()
    told = [
        Window(**{**asdict(one), "measured_at": now})
        for one in windows_of(list(windows))
    ]
    if not told:
        return
    if not whole:
        names = {(one.name, one.minutes) for one in told}
        before = kept(provider, login)
        told += [one for one in before if (one.name, one.minutes) not in names]
    record = {"login": login, "windows": [asdict(one) for one in told]}
    try:
        write_json(_path(provider), record)
    except OSError as exc:
        logger.warning(
            "What is left of a subscription was not kept",
            provider=provider,
            error=str(exc),
        )


def kept(provider: str, login: str = "") -> list[Window]:
    """What the answers for ``login`` told last, without the windows that started over
    since (requires blocking)."""
    record = read_json(_path(provider))
    if not isinstance(record, dict) or record.get("login") != login:
        return []
    now = time.time()
    return [
        one
        for one in windows_of(record.get("windows"))
        if one.measured_at is not None and not one.has_begun_anew(now)
    ]


def _path(provider: str) -> Path:
    return config_path() / "plan-windows" / f"{quote(provider, safe='')}.json"


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


__all__ = ["Window", "keep", "kept", "windows_of"]
