"""What the user chose under "download sources": by itself, only the first ones, or mirrors.

``KT_DOWNLOAD_SOURCES`` stands above the settings file: one of :data:`KINDS`, addresses of
one's own as ``https://github.com/=https://mirror.example/github/``, or both, with spaces
between them.
"""

import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.launcher.urls import allowed_url

AUTOMATIC, OFFICIAL, CHINA = "automatic", "official", "china"
KINDS = (AUTOMATIC, OFFICIAL, CHINA)
VARIABLE = "KT_DOWNLOAD_SOURCES"


@dataclass
class DownloadSources:
    """``own`` maps the start of an address to the one that is asked first in its place."""

    kind: str = AUTOMATIC
    own: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "own": dict(self.own)}


def pairs_of(lines: Iterable[str]) -> dict[str, str]:
    """The addresses of ``start=address`` lines; ValueError names the first bad one."""
    found: dict[str, str] = {}
    for line in filter(None, (str(one).strip() for one in lines)):
        start, _, address = (part.strip() for part in line.partition("="))
        if not (allowed_url(start) and allowed_url(address)):
            raise ValueError(f"{line!r} is not https://…/=https://…/")
        found[start] = address
    return found


def _good_pairs(lines: Iterable[str], log) -> dict[str, str]:
    """As :func:`pairs_of`, but a bad line costs only itself."""
    found: dict[str, str] = {}
    for line in lines:
        try:
            found |= pairs_of([line])
        except ValueError as error:
            log.warning("download sources: %s", error)
    return found


def coerce(raw: Any, log) -> DownloadSources:
    """What a settings file says; a value that means nothing costs only itself."""
    if not isinstance(raw, dict):
        log.warning("settings: downloads is not a dict; using defaults")
        return DownloadSources()
    kind = raw.get("kind", AUTOMATIC)
    if kind not in KINDS:
        log.warning("settings: downloads.kind %r is none of %s", kind, KINDS)
        kind = AUTOMATIC
    own = raw.get("own")
    pairs = own.items() if isinstance(own, dict) else ()
    return DownloadSources(kind, _good_pairs((f"{a}={b}" for a, b in pairs), log))


def of_environment(saved: DownloadSources, log) -> DownloadSources:
    """``saved`` with what the variable says above it."""
    words = os.environ.get(VARIABLE, "").split()
    kind = next((word.lower() for word in words if word.lower() in KINDS), saved.kind)
    pairs = _good_pairs((word for word in words if "=" in word), log)
    return DownloadSources(kind, saved.own | pairs)


__all__ = [
    "AUTOMATIC",
    "CHINA",
    "KINDS",
    "OFFICIAL",
    "VARIABLE",
    "DownloadSources",
    "coerce",
    "of_environment",
    "pairs_of",
]
