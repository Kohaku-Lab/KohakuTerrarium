"""The programs a phone can run, and where their makers offer the newest one."""

import json
import platform
import re
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import fetch_text

zstandard = deferred_module("zstandard")

_CLAUDE = "https://downloads.claude.ai/claude-code-releases"
_AGY = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests"
_VERSION = re.compile(r"\d+(\.\d+)+[\w.+-]*")
_MACHINES = {"arm64": "aarch64", "amd64": "x86_64"}


@dataclass(frozen=True)
class Release:
    """One version of a program as its maker offers it.

    ``packing`` is ``zst``, ``tar.gz`` or empty; ``member`` names the program in an archive.
    ``checksum`` is that of the download, ``program_checksum`` that of what is in it, where
    the maker tells it.
    """

    version: str
    url: str
    checksum: str
    size: int = 0
    packing: str = ""
    member: str = ""
    program_checksum: str = ""


@dataclass(frozen=True)
class Maker:
    """A program by its command and its name: its newest release, for which processors
    there is one, and what its environment says in the app."""

    command: str
    name: str
    newest: Callable[[str], Awaitable[Release]]
    machines: frozenset[str]
    # Roughly: megabytes to download, and on the disk.
    download: int
    size: int
    environment: dict[str, str] = field(default_factory=dict)


def machine() -> str:
    """The processor of this phone, as Linux calls it."""
    name = platform.machine().lower()
    return _MACHINES.get(name, name)


async def _newest_claude(processor: str) -> Release:
    version = _checked_version((await fetch_text(f"{_CLAUDE}/latest")).strip())
    name = f"linux-{'arm64' if processor == 'aarch64' else 'x64'}-musl"
    folder = f"{_CLAUDE}/{version}"
    plain = _table(await fetch_text(f"{folder}/manifest.json"), "platforms", name)
    checksum = _text(plain, "checksum")
    if not _has_zstandard():
        url = f"{folder}/{name}/claude"
        return Release(version, url, checksum, int(plain.get("size", 0)))
    small = _table(await fetch_text(f"{folder}/manifest.zst.json"), "platforms", name)
    return Release(
        version,
        f"{folder}/{name}/claude.zst",
        _text(small, "checksum"),
        int(small.get("size", 0)),
        packing="zst",
        program_checksum=checksum,
    )


async def _newest_agy(processor: str) -> Release:
    told = _table(await fetch_text(f"{_AGY}/android_arm64.json"))
    url = _text(told, "url")
    if not url.startswith("https://"):
        raise FetchError(f"{url} is no address over HTTPS")
    return Release(
        _checked_version(_text(told, "version")),
        url,
        _text(told, "sha512"),
        packing="tar.gz",
        member="antigravity",
    )


def _has_zstandard() -> bool:
    try:
        return bool(zstandard.ZstdDecompressor)
    except ImportError:
        return False


def _checked_version(version: str) -> str:
    if not _VERSION.fullmatch(version):
        raise FetchError(f"{version[:80]!r} is no version")
    return version


def _table(text: str, *path: str) -> dict[str, Any]:
    try:
        found = json.loads(text)
        for name in path:
            found = found[name]
    except (ValueError, KeyError, TypeError) as error:
        raise FetchError("the list of releases cannot be read") from error
    if not isinstance(found, dict):
        raise FetchError("the list of releases cannot be read")
    return found


def _text(table: dict[str, Any], name: str) -> str:
    if not isinstance(value := table.get(name), str) or not value:
        raise FetchError(f"the list of releases names no {name}")
    return value


MAKERS: dict[str, Maker] = {
    "claude": Maker(
        "claude",
        "Claude Code",
        _newest_claude,
        frozenset({"aarch64", "x86_64"}),
        126,
        342,
        # It keeps small files in /tmp otherwise, which a phone does not have.
        {"CLAUDE_CODE_TMPDIR": tempfile.gettempdir(), "DISABLE_AUTOUPDATER": "1"},
    ),
    "agy": Maker(
        "agy",
        "Antigravity",
        _newest_agy,
        frozenset({"aarch64"}),
        89,
        288,
        {"AGY_CLI_DISABLE_AUTO_UPDATE": "true"},
    ),
}


__all__ = ["MAKERS", "Maker", "Release", "machine"]
