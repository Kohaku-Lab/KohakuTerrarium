"""Which installed packages are behind, from what was asked at most once a day."""

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.packages import git_backend
from kohakuterrarium.packages.installed.newer_words import (
    NEWER,
    NEWER_STATE,
    NEWER_THAN_LINK,
)
from kohakuterrarium.packages.installed.record import can_update, read_record
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import MarketplaceEntry
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

version_numbers = deferred_module("packaging.version")

logger = get_logger(__name__)

DAY = 24 * 3600.0
# How long to leave it after nobody answered, and how often a running KT looks at the clock.
HOUR = 3600.0
# A KT that starts has other things to do first.
AFTER_START = 10.0

_STATE = "package-updates.json"


@dataclass(frozen=True)
class Newer:
    """What is there beyond an installed package.

    ``version`` is empty for a git repository: it has a newer state, and no number for it.
    ``command`` brings it, and is empty for a linked folder, which is the user's own.
    """

    version: str
    command: str

    @property
    def sentence(self) -> str:
        """The sentence of :mod:`.newer_words` that says it, with both fields as values."""
        if not self.command:
            return NEWER_THAN_LINK
        return NEWER if self.version else NEWER_STATE


def newer_packages(packages: list[dict] | None = None) -> dict[str, Newer]:
    """Those of ``packages``, records of :func:`list_packages`, that are behind, by name.

    Asks nobody (blocking).
    """
    packages = list_packages() if packages is None else packages
    if not packages:
        return {}
    entries = marketplace.stored_entries()
    heads = _state().get("behind") or {}
    found = {package["name"]: _beyond(package, entries, heads) for package in packages}
    return {name: newer for name, newer in found.items() if newer is not None}


def _beyond(
    package: dict, entries: list[MarketplaceEntry], heads: dict[str, str]
) -> Newer | None:
    if package["local"]:
        return None
    name, root = package["name"], Path(package["path"])
    record = {} if package["editable"] else read_record(root) or {}
    if not package["editable"] and _follows_git(root, record, entries):
        at = heads.get(name)
        if at and at == git_backend.head_commit(root):
            return Newer("", f"kt update {name}")
        return None
    entry = _entry_of(package, record, entries)
    offered = marketplace.newest(entry) if entry is not None else None
    here = record.get("version") or package["version"]
    if offered is None or not _is_later(offered.tag, str(here)):
        return None
    if package["editable"]:
        return Newer(plain(offered.tag), "")
    if can_update(root) and not record.get("pinned"):
        return Newer(plain(offered.tag), f"kt update {name}")
    first = next(one for one in entries if one.name == entry.name)
    shadowed = "" if first is entry else f"{entry.source_alias}/"
    spec = f"@{shadowed}{entry.name}"
    renamed = f" --name {name}" if name != entry.name else ""
    return Newer(plain(offered.tag), f"kt install {spec}{renamed}")


def _entry_of(
    package: dict, record: dict, entries: list[MarketplaceEntry]
) -> MarketplaceEntry | None:
    """The marketplace's entry for a package; one without a record is known by its name."""
    alias, names = None, (package["name"], package["manifest_name"])
    if marketplace.is_spec(record.get("spec") or ""):
        alias, name, _ = marketplace.parse_spec(record["spec"])
        alias, names = record.get("source_alias") or alias, (name,)
    for name in names:
        for entry in entries:
            if entry.name == name and alias in (None, entry.source_alias):
                return entry
    return None


def _follows_git(root: Path, record: dict, entries: list[MarketplaceEntry]) -> bool:
    """Whether an update of the package at ``root`` pulls, and asks no marketplace."""
    if marketplace.is_spec(record.get("spec") or "") or not (root / ".git").exists():
        return False
    # An old record names a tag and not that it came from the marketplace.
    by_name = record.get("ref") and any(entry.name == root.name for entry in entries)
    return not by_name and can_update(root)


def plain(tag: str) -> str:
    """A version as a manifest writes it: a tag has a ``v`` before the number."""
    return tag[1:] if tag[:1] == "v" and tag[1:2].isdigit() else tag


def _is_later(tag: str, version: str) -> bool:
    """Whether ``tag`` comes after ``version``; false when either is no number."""
    try:
        here = version_numbers.Version(plain(version))
        return version_numbers.Version(plain(tag)) > here
    except version_numbers.InvalidVersion:
        return False


# -- asking -------------------------------------------------------------


def _state() -> dict[str, Any]:
    state = read_json(config_dir() / _STATE)
    return state if isinstance(state, dict) else {}


def _wait(state: dict[str, Any]) -> float:
    """The seconds until somebody may be asked again."""
    now = time.time()
    due = 0.0
    for key, pause in (("answered", DAY), ("asked", HOUR)):
        at = state.get(key)
        # A clock that was set back does not put it off.
        if isinstance(at, (int, float)) and at <= now:
            due = max(due, at + pause)
    return max(0.0, due - now)


async def look() -> float:
    """Ask what is newer, when the last answer is a day old; the seconds until the next time.

    Without an answer what is known stays. Nothing is asked while no package has
    somebody to ask.
    """
    state = await asyncio.to_thread(_state)
    if wait := _wait(state):
        return wait
    market, clones = await asyncio.to_thread(_whom_to_ask)
    if not market and not clones:
        return HOUR
    answered = market and await _ask_marketplaces()
    behind = {}
    before = state.get("behind") or {}
    for name, root in clones.items():
        newest = await asyncio.to_thread(git_backend.upstream_commit, root)
        answered = answered or bool(newest)
        if not newest:
            behind |= {name: before[name]} if name in before else {}
        elif not await asyncio.to_thread(git_backend.contains, root, newest):
            behind[name] = await asyncio.to_thread(git_backend.head_commit, root)
    now = time.time()
    state = {"asked": now, "behind": behind} | (
        {"answered": now} if answered else {"answered": state.get("answered")}
    )
    await asyncio.to_thread(write_json, config_dir() / _STATE, state)
    return _wait(state)


def _whom_to_ask() -> tuple[bool, dict[str, Path]]:
    """Whether there is a package a marketplace may know, and the clones that follow a branch."""
    entries = marketplace.stored_entries()
    market, clones = False, {}
    for package in list_packages():
        root = Path(package["path"])
        if package["local"]:
            continue
        record = {} if package["editable"] else read_record(root) or {}
        if package["editable"] or not _follows_git(root, record, entries):
            market = True
        elif not git_backend.is_detached(root):
            clones[package["name"]] = root
    return market, clones


async def _ask_marketplaces() -> bool:
    try:
        await marketplace.fetch_marketplace(quiet=True)
    except Exception as error:
        logger.debug("No marketplace answered", error=str(error))
        return False
    return len(marketplace.unanswered_sources()) < len(marketplace.list_sources())


async def keep_looking() -> None:
    """Look once a day for as long as this KT runs."""
    await asyncio.sleep(AFTER_START)
    while True:
        try:
            wait = await look()
        except Exception as error:
            logger.debug("It is not known which packages are behind", error=str(error))
            wait = HOUR
        # A computer that slept in between has another idea of an hour than the clock.
        await asyncio.sleep(min(max(wait, 60.0), HOUR))


__all__ = ["Newer", "keep_looking", "look", "newer_packages", "plain"]
