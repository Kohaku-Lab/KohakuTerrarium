"""Where KT downloads from: what the user chose, and which way is good here now."""

import os
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.outside.chosen import (
    AUTOMATIC,
    KINDS,
    VARIABLE,
    DownloadSources,
    pairs_of,
)
from kohakuterrarium.launcher.outside.ways.remembered import forget, good_way
from kohakuterrarium.launcher.outside.ways.table import SOURCES, host_of


def load_downloads() -> dict[str, Any]:
    """The setting, ``from_environment`` when the variable stands above it, and in
    ``now`` the kinds of files that come from another place on this network."""
    saved = settings.saved_sources()
    ways = {one.name: good_way(one.start) for one in SOURCES}
    return {
        **saved.to_dict(),
        "from_environment": os.environ.get(VARIABLE, ""),
        "now": {name: host_of(way) for name, way in ways.items() if way},
    }


def save_downloads(values: dict[str, Any]) -> dict[str, Any]:
    """Store ``kind`` and ``own``, the ones that are given; None brings the default back."""
    chosen = settings.load()
    now = chosen.downloads
    kind = values.get("kind", now.kind) or AUTOMATIC
    if kind not in KINDS:
        raise ConfigError(f"kind has to be one of {', '.join(KINDS)}, not {kind!r}")
    own = values.get("own", now.own) or {}
    if isinstance(own, dict):
        own = [f"{start}={address}" for start, address in own.items()]
    try:
        pairs = pairs_of(own)
    except ValueError as error:
        raise ConfigError(str(error)) from error
    if kind != now.kind:
        forget()
    chosen.downloads = DownloadSources(kind, pairs)
    settings.save(chosen)
    return load_downloads()


__all__ = ["load_downloads", "save_downloads"]
