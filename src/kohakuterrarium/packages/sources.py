"""What a package can be installed from: the marketplace, git, a folder or a zip file."""

import re
import tempfile
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

from kohakuterrarium.errors import PackageError
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.outside.clients import client
from kohakuterrarium.utils.outside.refused import unreached
from kohakuterrarium.utils.refusal import Refusal
from kohakuterrarium.utils.secrets import hide_logins

httpx = deferred_module("httpx")
unpack = deferred("kohakuterrarium.utils.fetching.files:unpack")

MARKET, GIT, ZIP, FOLDER = "market", "git", "zip", "folder"

_WEB = re.compile(r"https?://", re.IGNORECASE)
# ``ssh://…`` and the short form ``name@host:path``.
_REPOSITORY = re.compile(r"(?:ssh|git|file)://|[\w.-]+@[\w.-]+:", re.IGNORECASE)
# A version behind the name of a repository, as in ``…/plant-shop.git@v1.0.0``.
_WITH_VERSION = re.compile(r"(.*[/:\\][^/:@\\]+)@([^/:@\\\s]+)", re.DOTALL)
_MANIFESTS = ("kohaku.yaml", "kohaku.yml")
# What macOS puts into a zip file beside its content.
_EXTRA = "__MACOSX"


def kind_of(source: str) -> str:
    """Which of the kinds ``source`` is; empty when it is none."""
    if source.startswith("@"):
        return MARKET
    if _WEB.match(source):
        return ZIP if urlsplit(source).path.lower().endswith(".zip") else GIT
    if _REPOSITORY.match(source):
        return GIT
    path = Path(source).expanduser()
    if path.is_dir():
        return GIT if source.endswith(".git") else FOLDER
    if path.is_file() and path.suffix.lower() == ".zip":
        return ZIP
    return GIT if with_version(source)[0].endswith(".git") else ""


def with_version(address: str) -> tuple[str, str | None]:
    """A git address and the tag, branch or commit named behind it."""
    found = _WITH_VERSION.fullmatch(address)
    if found is None or Path(address).exists():
        return address, None
    return found[1], found[2]


def name_in(source: str) -> str:
    """The name a source gives a package whose manifest is not known yet."""
    if source.startswith("@"):
        return source[1:].rpartition("/")[2].partition("@")[0]
    address = with_version(source)[0]
    if _WEB.match(address):
        address = unquote(urlsplit(address).path)
    last = re.split(r"[/\\:]", address.rstrip("/\\"))[-1]
    return re.sub(r"\.(git|zip)$", "", last, flags=re.IGNORECASE)


@contextmanager
def unpacked(source: str) -> Iterator[Path]:
    """The folder of the package in a zip file, at a web address or on this computer.

    Requires blocking.
    """
    with tempfile.TemporaryDirectory(prefix="kt-package-") as made:
        room, name = Path(made), name_in(source)
        archive = Path(source).expanduser()
        if _WEB.match(source):
            archive = room / "package.zip"
            _download(source, archive)
        folder = room / (name.strip(". ") or "package")
        try:
            unpack(archive, folder)
        # The last one is what a zip file with a password raises.
        except (zipfile.BadZipFile, FetchError, RuntimeError) as error:
            raise PackageError(f"{name}.zip cannot be unpacked: {error}") from error
        yield _package_in(folder)


def _package_in(folder: Path) -> Path:
    """The folder with the manifest, else the first one that holds more than a folder."""
    manifests = sorted(
        (
            file.parent
            for name in _MANIFESTS
            for file in folder.rglob(name)
            if _EXTRA not in file.parts
        ),
        key=lambda place: (len(place.parts), str(place)),
    )
    if manifests:
        first = [one for one in manifests if len(one.parts) == len(manifests[0].parts)]
        if len(first) > 1:
            names = ", ".join(one.name for one in first)
            raise PackageError(
                f"{folder.name}.zip holds several packages ({names}). Unpack it, and "
                "install their folders"
            )
        return first[0]
    while True:
        inside = [one for one in folder.iterdir() if one.name != _EXTRA]
        if len(inside) != 1 or not inside[0].is_dir() or inside[0].name in _HOLDS:
            return folder
        folder = inside[0]


_HOLDS = ("creatures", "terrariums")


def _download(address: str, target: Path) -> None:
    host = urlsplit(address).hostname or hide_logins(address)
    try:
        with (
            client(follow_redirects=True, timeout=60) as asking,
            asking.stream("GET", address) as answer,
        ):
            answer.raise_for_status()
            with target.open("wb") as file:
                for chunk in answer.iter_bytes():
                    file.write(chunk)
    except httpx.HTTPStatusError as error:
        kind = "gone" if error.response.status_code == 404 else "refused"
        said = "" if kind == "gone" else f"HTTP {error.response.status_code}"
        raise PackageError(Refusal(kind, host, said=said).plain()) from error
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        raise PackageError(unreached(error, address).plain()) from error


__all__ = [
    "FOLDER",
    "GIT",
    "MARKET",
    "ZIP",
    "kind_of",
    "name_in",
    "unpacked",
    "with_version",
]
