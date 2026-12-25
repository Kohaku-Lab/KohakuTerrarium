"""Resolve release manifests into artifacts compatible with this runtime.

GitHub and custom feeds share one manifest schema. Resolution selects the
configured channel and optional pinned release, then matches platform and
Python ABI tags. Conditional requests use cached validators, and stale cached
manifests remain available during network failures.
"""

import json
import platform
import struct
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.outside.fetch import NotReachedError, opened
from kohakuterrarium.launcher.package_install import SITE
from kohakuterrarium.launcher.paths import manifest_cache_dir
from kohakuterrarium.launcher.settings import AppSettings
from kohakuterrarium.launcher.urls import allowed_url, landed_url

MANIFEST_SCHEMA = 1
USER_AGENT = "KohakuTerrarium-Launcher/1"


class FeedError(RuntimeError):
    """Report network, manifest, or compatibility resolution failure."""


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


def current_platform_tag() -> str:
    """``linux-x64`` / ``linux-arm64`` / ``macos-x64`` / ``macos-arm64`` / ``win-x64``."""
    sysname = sys.platform
    machine = platform.machine().lower()
    is_arm = machine in ("arm64", "aarch64")
    if sysname.startswith("linux"):
        return "linux-arm64" if is_arm else "linux-x64"
    if sysname == "darwin":
        return "macos-arm64" if is_arm else "macos-x64"
    if sysname == "win32":
        # The release matrix supports only 64-bit Windows artifacts.
        return "win-x64"
    return f"{sysname}-{machine}"


def current_py_abi_tag() -> str:
    """``cp311`` / ``cp312`` / ``cp313`` / ``cp314`` — matches wheel tags."""
    impl = "cp" if sys.implementation.name == "cpython" else sys.implementation.name
    major, minor = sys.version_info[:2]
    # Pointer width is intentionally absent from tags because releases are 64-bit only.
    _ = struct.calcsize("P")
    return f"{impl}{major}{minor}"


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


def _write_etag_meta(channel: str, etag: str | None, last_mod: str | None) -> None:
    out = manifest_cache_dir()
    out.mkdir(parents=True, exist_ok=True)
    meta = out / f"{channel}.meta.json"
    payload = {"etag": etag, "last_modified": last_mod}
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


def fetch_manifest(settings: AppSettings, *, force_refresh: bool = False) -> dict:
    """Fetch and validate the channel manifest with conditional caching.

    Network and HTTP failures fall back to a cached manifest when available.
    Invalid JSON or schema data raises :class:`FeedError` and is never cached.
    ``force_refresh`` bypasses cached content and validators.
    """
    log = get_logger()
    url = manifest_url(settings)
    channel = settings.channel
    cached = None if force_refresh else _read_cached_manifest(channel)
    meta = _read_etag_meta(channel) if not force_refresh else {}

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if meta.get("etag"):
        req.add_header("If-None-Match", meta["etag"])
    if meta.get("last_modified"):
        req.add_header("If-Modified-Since", meta["last_modified"])

    try:
        with opened(req, timeout=20) as resp:
            landed = landed_url(resp, url)
            if not allowed_url(landed):
                raise FeedError(f"manifest fetch redirected to {landed!r}; refused")
            status = resp.getcode()
            if status == 304 and cached is not None:
                return cached
            body = resp.read()
            etag = resp.headers.get("ETag")
            last_mod = resp.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code == 304 and cached is not None:
            return cached
        if cached is not None:
            log.warning(
                "feeds: manifest fetch HTTP %d for %s; using stale cache", e.code, url
            )
            return cached
        raise FeedError(f"manifest fetch failed: HTTP {e.code} for {url}") from e
    except OSError as e:
        if cached is not None:
            log.warning(
                "feeds: manifest fetch network error (%s); using stale cache", e
            )
            return cached
        if isinstance(e, NotReachedError):
            raise FeedError(str(e)) from e
        raise FeedError(f"manifest fetch network error: {e}") from e

    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise FeedError(f"manifest is not valid JSON: {e}") from e
    if not isinstance(data, dict) or data.get("schema") != MANIFEST_SCHEMA:
        raise FeedError(
            f"manifest schema mismatch (expected {MANIFEST_SCHEMA}, got {data.get('schema')!r})"
        )
    if data.get("channel") != channel:
        log.warning(
            "feeds: manifest channel %r does not match requested %r",
            data.get("channel"),
            channel,
        )
    _write_cached_manifest(channel, data)
    _write_etag_meta(channel, etag, last_mod)
    return data


def _pick_release(manifest: dict, pinned: str | None, plat: str) -> dict:
    """The pinned release, or the newest one that has files for ``plat``."""
    releases = manifest.get("releases") or []
    if not isinstance(releases, list) or not releases:
        raise FeedError("manifest has no releases")
    if pinned is None:
        # the macOS files of a release can follow hours after the others
        for rel in releases:
            if any(art.get("platform") == plat for art in rel.get("artifacts") or []):
                return rel
        return releases[0]
    for rel in releases:
        if rel.get("version") == pinned:
            return rel
    raise FeedError(f"pinned version {pinned!r} not present in channel manifest")


def _pick_artifact(release: dict, plat: str, abi: str) -> dict:
    artifacts = release.get("artifacts") or []
    for art in artifacts:
        if art.get("platform") == plat and art.get("py_abi") == abi:
            return art
    if any(art.get("platform") == plat for art in artifacts):
        raise OtherPythonError(str(release.get("version")))
    raise FeedError(
        f"no artifact for platform={plat!r} py_abi={abi!r} in version {release.get('version')!r}"
    )


def resolve_feed(
    settings: AppSettings,
    *,
    force_refresh: bool = False,
    platform_tag: str | None = None,
    py_abi_tag: str | None = None,
) -> ReleaseTarget:
    """Resolve the configured release and compatible artifact for this runtime."""
    plat = platform_tag or current_platform_tag()
    abi = py_abi_tag or current_py_abi_tag()
    manifest = fetch_manifest(settings, force_refresh=force_refresh)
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
    )


def newest_version(settings: AppSettings, *, force_refresh: bool = False) -> str:
    """The version the settings ask for on this system, whatever Python it was built for."""
    manifest = fetch_manifest(settings, force_refresh=force_refresh)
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
    "OtherPythonError",
    "ReleaseTarget",
    "current_platform_tag",
    "current_py_abi_tag",
    "fetch_manifest",
    "manifest_url",
    "newest_version",
    "pick_target",
    "resolve_feed",
    "list_available_releases",
]
