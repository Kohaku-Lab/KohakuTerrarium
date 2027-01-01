"""Read, validate, and atomically write launcher application settings.

The lightweight dataclass schema keeps launcher startup independent of pydantic.
Invalid user-edited values produce warnings and fall back to safe defaults;
obsolete settings fields are ignored and disappear on the next save.
"""

import json
import os
import threading
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.outside.chosen import (
    DownloadSources,
    coerce as _coerce_downloads,
    of_environment,
)
from kohakuterrarium.launcher.paths import settings_path
from kohakuterrarium.launcher.urls import allowed_url

FEED_KINDS = ("github_releases", "custom")
CHANNELS = ("stable", "beta", "nightly")
UPDATE_MODES = ("manual", "notify-on-launch", "auto-on-launch")

DEFAULT_REPO = "Kohaku-Lab/KohakuTerrarium"
DEFAULT_CHECK_CACHE_HOURS = 24
DEFAULT_KEEP_VERSIONS = 1


@dataclass
class FeedConfig:
    """Configure release feed resolution."""

    kind: str = "github_releases"
    repo: str = DEFAULT_REPO
    url: str | None = None


@dataclass
class UpdateConfig:
    """Configure update policy, caching, and release retention.

    ``mode`` ``manual`` also stops the daily look for newer packages.
    """

    mode: str = "notify-on-launch"
    check_cache_hours: int = DEFAULT_CHECK_CACHE_HOURS
    keep_versions: int = DEFAULT_KEEP_VERSIONS


@dataclass
class RuntimeConfig:
    """Persist launcher-maintained release and update status."""

    active_version: str | None = None
    active_build_id: str | None = None
    last_check_at: str | None = None
    last_check_error: str | None = None


@dataclass
class AppSettings:
    """Aggregate persisted launcher configuration and runtime status."""

    feed: FeedConfig = field(default_factory=FeedConfig)
    channel: str = "stable"
    pinned_version: str | None = None
    update: UpdateConfig = field(default_factory=UpdateConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    downloads: DownloadSources = field(default_factory=DownloadSources)


def _coerce_feed(raw: Any, log) -> FeedConfig:
    if not isinstance(raw, dict):
        log.warning("settings: feed is not a dict; resetting to defaults")
        return FeedConfig()
    kind = raw.get("kind")
    if kind not in FEED_KINDS:
        log.warning(
            "settings: invalid feed.kind %r (expected one of %s) — resetting feed",
            kind,
            FEED_KINDS,
        )
        return FeedConfig()
    repo = raw.get("repo") or DEFAULT_REPO
    if not isinstance(repo, str):
        log.warning("settings: feed.repo is not a string; using default")
        repo = DEFAULT_REPO
    url = raw.get("url")
    if url is not None and not isinstance(url, str):
        log.warning("settings: feed.url is not a string; ignoring")
        url = None
    if url is not None and not allowed_url(url):
        log.warning(
            "settings: feed.url must be https:// (or http:// to this machine); "
            "ignoring %r",
            url,
        )
        url = None
    if kind == "custom" and not url:
        log.warning(
            "settings: feed.kind=custom requires feed.url; resetting to github_releases"
        )
        return FeedConfig()
    return FeedConfig(kind=kind, repo=repo, url=url)


def _coerce_channel(raw: Any, log) -> str:
    if raw in CHANNELS:
        return raw
    if raw is not None:
        log.warning(
            "settings: invalid channel %r (expected one of %s); using stable",
            raw,
            CHANNELS,
        )
    return "stable"


def _coerce_pinned(raw: Any, log) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip():
        log.warning("settings: pinned_version must be a non-empty string; ignoring")
        return None
    return raw.strip()


def _coerce_update(raw: Any, log) -> UpdateConfig:
    if not isinstance(raw, dict):
        log.warning("settings: update is not a dict; resetting to defaults")
        return UpdateConfig()
    mode = raw.get("mode")
    if mode not in UPDATE_MODES:
        log.warning(
            "settings: invalid update.mode %r (expected one of %s); resetting",
            mode,
            UPDATE_MODES,
        )
        return UpdateConfig()
    hours = raw.get("check-cache-hours", DEFAULT_CHECK_CACHE_HOURS)
    if not (isinstance(hours, int) and hours > 0):
        log.warning(
            "settings: update.check-cache-hours must be positive int; using default %d",
            DEFAULT_CHECK_CACHE_HOURS,
        )
        hours = DEFAULT_CHECK_CACHE_HOURS
    keep = raw.get("keep-versions", DEFAULT_KEEP_VERSIONS)
    if not (isinstance(keep, int) and keep > 0):
        log.warning(
            "settings: update.keep-versions must be positive int; using default %d",
            DEFAULT_KEEP_VERSIONS,
        )
        keep = DEFAULT_KEEP_VERSIONS
    return UpdateConfig(mode=mode, check_cache_hours=hours, keep_versions=keep)


def _coerce_runtime(raw: Any, log) -> RuntimeConfig:
    if not isinstance(raw, dict):
        log.warning("settings: runtime is not a dict; resetting to defaults")
        return RuntimeConfig()
    cfg = RuntimeConfig()
    for src_key, attr in (
        ("active-version", "active_version"),
        ("active-build-id", "active_build_id"),
        ("last-check-at", "last_check_at"),
        ("last-check-error", "last_check_error"),
    ):
        val = raw.get(src_key)
        if val is None:
            continue
        if isinstance(val, str):
            setattr(cfg, attr, val)
    return cfg


def _to_json(s: AppSettings) -> dict[str, Any]:
    feed = {"kind": s.feed.kind, "repo": s.feed.repo, "url": s.feed.url}
    upd = {
        "mode": s.update.mode,
        "check-cache-hours": s.update.check_cache_hours,
        "keep-versions": s.update.keep_versions,
    }
    rt = {
        "active-version": s.runtime.active_version,
        "active-build-id": s.runtime.active_build_id,
        "last-check-at": s.runtime.last_check_at,
        "last-check-error": s.runtime.last_check_error,
    }
    return {
        "feed": feed,
        "channel": s.channel,
        "pinned_version": s.pinned_version,
        "update": upd,
        "runtime": rt,
        "downloads": s.downloads.to_dict(),
    }


def load() -> AppSettings:
    """Load and coerce settings, creating defaults when the file is absent.

    Parse failures return in-memory defaults without overwriting the source.
    Obsolete source settings are ignored and removed by a later save.
    """
    log = get_logger()
    path = settings_path()
    if not path.is_file():
        log.info("settings: creating defaults at %s", path)
        s = AppSettings()
        save(s)
        return s
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("settings: failed to parse %s (%s) — using defaults", path, e)
        return AppSettings()
    if not isinstance(raw, dict):
        log.warning("settings: top-level is not a mapping; using defaults")
        return AppSettings()
    # Log obsolete schema detection without making it a startup failure.
    if "source" in raw and "feed" not in raw:
        log.info(
            "settings: legacy 06 source block detected at %s; ignoring (drop on next save)",
            path,
        )
    return AppSettings(
        feed=_coerce_feed(raw.get("feed") or {}, log),
        channel=_coerce_channel(raw.get("channel"), log),
        pinned_version=_coerce_pinned(raw.get("pinned_version"), log),
        update=_coerce_update(raw.get("update") or {}, log),
        runtime=_coerce_runtime(raw.get("runtime") or {}, log),
        downloads=_coerce_downloads(raw.get("downloads") or {}, log),
    )


def saved_sources() -> DownloadSources:
    """The download sources of the file; unlike :func:`load` it writes none."""
    return load().downloads if settings_path().is_file() else DownloadSources()


def looks_by_itself() -> bool:
    """Whether KT looks unasked for what is newer, of itself and of the packages; unlike
    :func:`load` it writes no file."""
    return not settings_path().is_file() or load().update.mode != "manual"


def sources() -> DownloadSources:
    """The download sources in force: those of the file below those of the environment."""
    return of_environment(saved_sources(), get_logger())


def save(s: AppSettings) -> None:
    """Atomically write settings to disk (write+rename)."""
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Two readers of a missing file both write the defaults.
    tmp = path.with_suffix(f".json.{os.getpid()}-{threading.get_ident()}.tmp")
    tmp.write_text(
        json.dumps(_to_json(s), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def reset() -> AppSettings:
    """Overwrite settings file with defaults; return the new value."""
    s = AppSettings()
    save(s)
    return s


def to_public_dict(s: AppSettings) -> dict[str, Any]:
    """Serialize settings into the public JSON-compatible schema."""
    return _to_json(s)


def from_public_dict(raw: dict[str, Any]) -> AppSettings:
    """Coerce an API-supplied mapping into validated application settings.

    Invalid fields follow the same warning and fallback behavior as file input. A mapping
    without ``downloads`` comes from a page that does not know them: they stay.
    """
    log = get_logger()
    if not isinstance(raw, dict):
        return AppSettings()
    return AppSettings(
        feed=_coerce_feed(raw.get("feed") or {}, log),
        channel=_coerce_channel(raw.get("channel"), log),
        pinned_version=_coerce_pinned(raw.get("pinned_version"), log),
        update=_coerce_update(raw.get("update") or {}, log),
        runtime=_coerce_runtime(raw.get("runtime") or {}, log),
        downloads=(
            _coerce_downloads(raw["downloads"], log)
            if "downloads" in raw
            else load().downloads
        ),
    )


__all__ = [
    "FEED_KINDS",
    "CHANNELS",
    "UPDATE_MODES",
    "DEFAULT_REPO",
    "FeedConfig",
    "UpdateConfig",
    "RuntimeConfig",
    "AppSettings",
    "DownloadSources",
    "load",
    "looks_by_itself",
    "save",
    "saved_sources",
    "reset",
    "sources",
    "to_public_dict",
    "from_public_dict",
]
