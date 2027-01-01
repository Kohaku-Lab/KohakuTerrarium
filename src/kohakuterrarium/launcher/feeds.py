"""Resolve release manifests into artifacts compatible with this runtime.

GitHub and custom feeds share one manifest schema. Resolution selects the
configured channel and optional pinned release, then matches platform and
Python ABI tags. Conditional requests use cached validators, and stale cached
manifests remain available during network failures. What KT asks by itself is
answered by the cached manifest for ``update.check_cache_hours``.
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace
from pathlib import Path

from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.outside.fetch import NotReachedError, opened
from kohakuterrarium.launcher.outside.waiting import CONNECT_S
from kohakuterrarium.launcher.outside.ways import came_from, ways_to
from kohakuterrarium.launcher.outside.ways.watch import ANSWER_S
from kohakuterrarium.launcher.package_install import SITE, package_install
from kohakuterrarium.launcher.paths import manifest_cache_dir
from kohakuterrarium.launcher.settings import AppSettings
from kohakuterrarium.launcher.tags import current_platform_tag, current_py_abi_tag
from kohakuterrarium.launcher.tree_ops import read_active_pointer
from kohakuterrarium.launcher.urls import allowed_url, landed_url
from kohakuterrarium.launcher.versions import is_candidate

MANIFEST_SCHEMA = 1
USER_AGENT = "KohakuTerrarium-Launcher/1"
HOUR = 3600.0


class FeedError(RuntimeError):
    """Report network, manifest, or compatibility resolution failure."""


class NotOfferedError(FeedError):
    """The list has no release for this computer, or not the one that was chosen."""


class OtherPythonError(FeedError):
    """The release exists for this system, but not for the Python that runs here."""

    def __init__(self, version: str) -> None:
        super().__init__(
            f"KohakuTerrarium {version} needs another Python than the one installed "
            f"here. Install it from {SITE} over this one: sessions, settings and "
            "packages stay."
        )
        self.version = version


@dataclass
class ReleaseTarget:
    """Describe a verified feed artifact selected for installation."""

    version: str
    build_id: str
    url: str
    sha256: str
    size_bytes: int
    platform: str
    py_abi: str
    release_notes_url: str | None = None
    # What the archive is made of, for where it does not come: ``url``, ``sha256`` and
    # ``size`` of each wheel, and what the tree says about itself.
    wheels: list[dict] = field(default_factory=list)
    about: dict = field(default_factory=dict)


def followed(settings: AppSettings) -> AppSettings:
    """``settings`` with the channel that is really read.

    A KT on ``stable`` that runs a candidate gets the next ones and then their release
    from ``beta``, and with the release it is on ``stable`` again.
    """
    if settings.channel != "stable" or settings.feed.kind != "github_releases":
        return settings
    active = read_active_pointer() if package_install() is None else None
    if active is None or not is_candidate(active.version):
        return settings
    return replace(settings, channel="beta")


def manifest_url(settings: AppSettings) -> str:
    """Return the configured channel manifest URL or reject an invalid feed."""
    feed = settings.feed
    channel = settings.channel
    if feed.kind == "github_releases":
        repo = feed.repo
        return (
            f"https://github.com/{repo}/releases/download/"
            f"manifests-{channel}/{channel}.json"
        )
    if feed.kind == "custom":
        base = (feed.url or "").rstrip("/")
        if not base:
            raise FeedError("feed.kind=custom but feed.url is empty")
        return f"{base}/{channel}.json"
    raise FeedError(f"unknown feed.kind {feed.kind!r}")


def _read_etag_meta(channel: str) -> dict:
    meta = manifest_cache_dir() / f"{channel}.meta.json"
    if not meta.is_file():
        return {}
    try:
        return json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_etag_meta(
    channel: str, url: str, etag: str | None, last_mod: str | None
) -> None:
    """Keep the validators of a list, with its address and the time of this answer."""
    out = manifest_cache_dir()
    out.mkdir(parents=True, exist_ok=True)
    meta = out / f"{channel}.meta.json"
    payload = {
        "etag": etag,
        "last_modified": last_mod,
        "url": url,
        "answered_at": time.time(),
    }
    tmp = meta.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    tmp.replace(meta)


def _cached_manifest_path(channel: str) -> Path:
    return manifest_cache_dir() / f"{channel}.json"


def _read_cached_manifest(channel: str) -> dict | None:
    p = _cached_manifest_path(channel)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_cached_manifest(channel: str, data: dict) -> None:
    out = manifest_cache_dir()
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{channel}.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def _is_recent(settings: AppSettings, url: str, meta: dict, cached: dict) -> bool:
    """Whether ``cached`` came from ``url`` within ``check_cache_hours`` and has the
    release that is pinned, if one is."""
    at = meta.get("answered_at")
    if meta.get("url") != url or not isinstance(at, (int, float)):
        return False
    # A clock that was set back makes no list recent.
    if not 0 <= time.time() - at < settings.update.check_cache_hours * HOUR:
        return False
    pinned = settings.pinned_version
    releases = cached.get("releases") or []
    return pinned is None or any(one.get("version") == pinned for one in releases)


def _written(manifest: dict) -> str:
    """When a list was made, in a form that sorts by time."""
    return str(manifest.get("generated_at") or "")


def _ask(
    url: str, meta: dict, *, hurried: bool
) -> tuple[bytes, str | None, str | None] | None:
    """The list at ``url`` with its validators; None when it is still the one of ``meta``."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if meta.get("etag"):
        req.add_header("If-None-Match", meta["etag"])
    if meta.get("last_modified"):
        req.add_header("If-Modified-Since", meta["last_modified"])
    try:
        with opened(
            req, timeout=20, connect=ANSWER_S if hurried else CONNECT_S
        ) as resp:
            landed = landed_url(resp, url)
            if not allowed_url(landed):
                raise FeedError(f"manifest fetch redirected to {landed!r}; refused")
            if resp.getcode() == 304:
                return None
            found = resp.headers.get("ETag"), resp.headers.get("Last-Modified")
            return resp.read(), *found
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None
        raise FeedError(f"manifest fetch failed: HTTP {e.code} for {url}") from e
    except NotReachedError as e:
        raise FeedError(str(e)) from e
    except OSError as e:
        raise FeedError(f"manifest fetch network error: {e}") from e


def fetch_manifest(
    settings: AppSettings, *, force_refresh: bool = False, unasked: bool = False
) -> dict:
    """Fetch and validate the channel manifest with conditional caching.

    Network and HTTP failures fall back to a cached manifest when available.
    Invalid JSON or schema data raises :class:`FeedError` and is never cached.
    ``force_refresh`` bypasses cached content and validators. ``unasked`` is for what KT
    looks up by itself: a list younger than ``check_cache_hours`` is enough for it.
    """
    log = get_logger()
    settings = followed(settings)
    url = manifest_url(settings)
    channel = settings.channel
    cached = None if force_refresh else _read_cached_manifest(channel)
    meta = _read_etag_meta(channel) if not force_refresh else {}
    if unasked and cached is not None and _is_recent(settings, url, meta, cached):
        return cached

    error: FeedError | None = None
    ways = ways_to(url, checked=False)
    for at, way in enumerate(ways):
        try:
            answer = _ask(way, meta, hurried=at + 1 < len(ways))
            break
        except FeedError as e:
            error = error or e
    else:
        if cached is None:
            raise error
        log.warning("feeds: %s; using stale cache", error)
        return cached
    came_from(url, way)
    if answer is None:
        if cached is None:
            raise FeedError(f"manifest fetch failed: HTTP 304 for {url}")
        _write_etag_meta(channel, url, meta.get("etag"), meta.get("last_modified"))
        return cached
    body, etag, last_mod = answer

    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise FeedError(f"manifest is not valid JSON: {e}") from e
    schema = data.get("schema") if isinstance(data, dict) else None
    if schema != MANIFEST_SCHEMA:
        raise FeedError(
            f"manifest schema mismatch (expected {MANIFEST_SCHEMA}, got {schema!r})"
        )
    if data.get("channel") != channel:
        log.warning(
            "feeds: manifest channel %r does not match requested %r",
            data.get("channel"),
            channel,
        )
    known = _read_cached_manifest(channel) if way != url else None
    if known is not None and _written(data) < _written(known):
        log.warning("feeds: the list from %s is older than the one here", way)
        kept = _read_etag_meta(channel)
        _write_etag_meta(channel, url, kept.get("etag"), kept.get("last_modified"))
        return known
    _write_cached_manifest(channel, data)
    _write_etag_meta(channel, url, etag, last_mod)
    return data


def _pick_release(manifest: dict, pinned: str | None, plat: str) -> dict:
    """The pinned release, or the newest one that has files for ``plat``."""
    releases = manifest.get("releases") or []
    if not isinstance(releases, list) or not releases:
        raise NotOfferedError("manifest has no releases")
    if pinned is None:
        # the macOS files of a release can follow hours after the others
        for rel in releases:
            if any(art.get("platform") == plat for art in rel.get("artifacts") or []):
                return rel
        return releases[0]
    for rel in releases:
        if rel.get("version") == pinned:
            return rel
    raise NotOfferedError(f"pinned version {pinned!r} not present in channel manifest")


def _pick_artifact(release: dict, plat: str, abi: str) -> dict:
    artifacts = release.get("artifacts") or []
    for art in artifacts:
        if art.get("platform") == plat and art.get("py_abi") == abi:
            return art
    if any(art.get("platform") == plat for art in artifacts):
        raise OtherPythonError(str(release.get("version")))
    raise NotOfferedError(
        f"no artifact for platform={plat!r} py_abi={abi!r} in version {release.get('version')!r}"
    )


def resolve_feed(
    settings: AppSettings,
    *,
    force_refresh: bool = False,
    unasked: bool = False,
    platform_tag: str | None = None,
    py_abi_tag: str | None = None,
) -> ReleaseTarget:
    """Resolve the configured release and compatible artifact for this runtime.

    ``force_refresh`` and ``unasked`` as :func:`fetch_manifest` takes them.
    """
    plat = platform_tag or current_platform_tag()
    abi = py_abi_tag or current_py_abi_tag()
    manifest = fetch_manifest(settings, force_refresh=force_refresh, unasked=unasked)
    return pick_target(manifest, settings, platform_tag=plat, py_abi_tag=abi)


def pick_target(
    manifest: dict, settings: AppSettings, *, platform_tag: str, py_abi_tag: str
) -> ReleaseTarget:
    """What the settings ask for in ``manifest``, for a platform and a Python."""
    release = _pick_release(manifest, settings.pinned_version, platform_tag)
    artifact = _pick_artifact(release, platform_tag, py_abi_tag)
    return ReleaseTarget(
        version=release["version"],
        build_id=release.get("build_id") or "",
        url=artifact["url"],
        sha256=artifact["sha256"],
        size_bytes=int(artifact.get("size_bytes") or 0),
        platform=platform_tag,
        py_abi=py_abi_tag,
        release_notes_url=release.get("release_notes_url"),
        wheels=_whole_list(artifact.get("wheels")),
        about=artifact.get("about") or {},
    )


def _whole_list(wheels: object) -> list[dict]:
    """The wheels of an artifact; none when one of them could not be checked."""
    if not isinstance(wheels, list):
        return []
    whole = all(
        isinstance(one, dict)
        and one.get("sha256")
        and allowed_url(one.get("url") or "")
        for one in wheels
    )
    return wheels if whole else []


def newest_version(settings: AppSettings, *, force_refresh: bool = False) -> str:
    """The version the settings ask for on this system, whatever Python it was built for.

    Without ``force_refresh`` the feed is asked once in ``check_cache_hours`` at most.
    """
    manifest = fetch_manifest(
        settings, force_refresh=force_refresh, unasked=not force_refresh
    )
    release = _pick_release(manifest, settings.pinned_version, current_platform_tag())
    return release["version"]


def list_available_releases(
    manifest: dict, *, platform_tag: str, py_abi_tag: str | None
) -> list[dict]:
    """Return JSON-ready releases for a platform and a Python, or for any Python.

    Manifest order is preserved, which is expected to be newest first.
    """
    out: list[dict] = []
    for rel in manifest.get("releases") or []:
        art = next(
            (
                a
                for a in (rel.get("artifacts") or [])
                if a.get("platform") == platform_tag
                and py_abi_tag in (None, a.get("py_abi"))
            ),
            None,
        )
        if art is None:
            continue
        out.append(
            {
                "version": rel.get("version"),
                "build_id": rel.get("build_id"),
                "release_notes_url": rel.get("release_notes_url"),
                "size_bytes": int(art.get("size_bytes") or 0),
            }
        )
    return out


__all__ = [
    "MANIFEST_SCHEMA",
    "FeedError",
    "NotOfferedError",
    "OtherPythonError",
    "ReleaseTarget",
    "fetch_manifest",
    "followed",
    "manifest_url",
    "newest_version",
    "pick_target",
    "resolve_feed",
    "list_available_releases",
]
