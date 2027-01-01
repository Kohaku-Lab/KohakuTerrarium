"""Which installed packages are behind, from what KT asks at most once a day by itself."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.launcher.settings import looks_by_itself
from kohakuterrarium.packages import git_backend
from kohakuterrarium.packages.installed.at_fault import package_in
from kohakuterrarium.packages.installed.newer_words import (
    NEWER,
    NEWER_STATE,
    NEWER_THAN_LINK,
)
from kohakuterrarium.packages.installed.record import can_update, read_record
from kohakuterrarium.packages.locations import bundled_pins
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
# What updates every package that an update can bring forward.
UPDATE_ALL = "kt update --all"
# How many packages a line names.
_NAMED = 4


@dataclass(frozen=True)
class Newer:
    """What is there beyond an installed package.

    ``version`` is empty for a git repository: it has a newer state, and no number for it.
    ``command`` brings it, and is empty for a linked folder, which is the user's own.
    """

    version: str
    command: str

    @property
    def by_update(self) -> bool:
        """Whether an update of all packages brings it, and no new install is needed."""
        return self.command.startswith("kt update ")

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
    pins = bundled_pins()
    found = {}
    for package in packages:
        name = package["name"]
        found[name] = _beyond(package, entries, heads) or _in_build(package, pins)
    return {name: newer for name, newer in found.items() if newer is not None}


def updatable() -> dict[str, str]:
    """The packages that :data:`UPDATE_ALL` brings forward, each with the version it
    gets, ``""`` for a git repository. Asks nobody (blocking)."""
    found = newer_packages().items()
    return {name: new.version for name, new in found if new.by_update}


def updates_for(notes: Iterable[str]) -> dict[str, Newer]:
    """What is there beyond the packages that ``notes`` of a config name (blocking)."""
    named = {package_in(note) for note in notes} - {""}
    if not named:
        return {}
    found = newer_packages([one for one in list_packages() if one["name"] in named])
    return {name: new for name, new in found.items() if new.command}


def to_tell() -> str:
    """The names for a line in a terminal about :func:`updatable`, ``""`` when a terminal
    told the same within a day. Remembers that it is told now (blocking)."""
    found = updatable()
    state = _state()
    told, now = state.get("told") or {}, time.time()
    if not found or (
        told.get("packages") == found and 0 <= now - told.get("at", 0.0) < DAY
    ):
        return ""
    state["told"] = {"at": now, "packages": found}
    write_json(config_dir() / _STATE, state)
    names = [" ".join(filter(None, one)) for one in found.items()]
    more = len(names) - _NAMED
    return ", ".join(names[:_NAMED] + [f"+{more}"] * (more > 0))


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
    if offered is None or not is_later(offered.tag, str(here)):
        return None
    if package["editable"]:
        return Newer(marketplace.plain(offered.tag), "")
    if can_update(root) and not record.get("pinned"):
        return Newer(marketplace.plain(offered.tag), f"kt update {name}")
    first = next(one for one in entries if one.name == entry.name)
    shadowed = "" if first is entry else f"{entry.source_alias}/"
    spec = f"@{shadowed}{entry.name}"
    renamed = f" --name {name}" if name != entry.name else ""
    return Newer(marketplace.plain(offered.tag), f"kt install {spec}{renamed}")


def _in_build(package: dict, pins: dict[str, dict[str, str]]) -> Newer | None:
    """What this build brings beyond an installed package that KT leaves as it is; known
    also where no marketplace answers."""
    name, root = package["name"], Path(package["path"])
    if package["local"] or name not in pins:
        return None
    record = {} if package["editable"] else read_record(root) or {}
    here = record.get("version") or package["version"]
    tag = pins[name].get("version", "")
    if record.get("pinned") or not is_later(tag, str(here)):
        return None
    comes = not package["editable"] and can_update(root)
    return Newer(marketplace.plain(tag), f"kt update {name}" if comes else "")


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


def is_later(tag: str, version: str) -> bool:
    """Whether ``tag`` comes after ``version``; false when either is no number."""
    try:
        here = version_numbers.Version(marketplace.plain(version))
        return version_numbers.Version(marketplace.plain(tag)) > here
    except version_numbers.InvalidVersion:
        return False


# -- asking -------------------------------------------------------------


def _state() -> dict[str, Any]:
    state = read_json(config_dir() / _STATE)
    return state if isinstance(state, dict) else {}


def stamp() -> int:
    """Changes whenever something new is known (blocking)."""
    try:
        return (config_dir() / _STATE).stat().st_mtime_ns
    except OSError:
        return 0


def _is_other_kt(state: dict[str, Any]) -> bool:
    """Whether another version of KohakuTerrarium asked last, or none."""
    return state.get("kt") != marketplace.running_version()


def _wait(state: dict[str, Any], within: float) -> float:
    """The seconds until somebody may be asked again, ``within`` after the last answer; a
    new KohakuTerrarium asks at once."""
    if _is_other_kt(state):
        return 0.0
    now = time.time()
    due = 0.0
    for key, pause in (("answered", within), ("asked", HOUR)):
        at = state.get(key)
        # A clock that was set back does not put it off.
        if isinstance(at, (int, float)) and at <= now:
            due = max(due, at + pause)
    return max(0.0, due - now)


async def look(within: float | None = None) -> float:
    """Ask what is newer, when the last answer is older than ``within`` (a day) or an older
    KohakuTerrarium got it; the seconds until the next time.

    Without an answer what is known stays. Nothing is asked while no package has
    somebody to ask.
    """
    within = DAY if within is None else within
    state = await asyncio.to_thread(_state)
    if wait := _wait(state, within):
        return wait
    market, clones = await asyncio.to_thread(_whom_to_ask)
    if not market and not clones:
        return HOUR
    anew = _is_other_kt(state)
    answered = market and await _ask_marketplaces(anew)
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
    before = None if anew else state.get("answered")
    found = {
        "kt": marketplace.running_version(),
        "asked": now,
        "answered": now if answered else before,
        "behind": behind,
    }
    # A terminal may have told something meanwhile.
    state = await asyncio.to_thread(_state) | found
    await asyncio.to_thread(write_json, config_dir() / _STATE, state)
    return _wait(state, within)


async def look_for_user() -> bool:
    """Ask for somebody who opens the list of packages, whatever they chose for what KT
    does by itself; whether something new is known. An answer holds for an hour."""
    before = await asyncio.to_thread(stamp)
    await look(HOUR)
    return await asyncio.to_thread(stamp) != before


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


async def _ask_marketplaces(anew: bool) -> bool:
    """Whether one answered; ``anew`` does without the list that is stored."""
    try:
        await marketplace.fetch_marketplace(force=anew, quiet=True)
    except Exception as error:
        logger.debug("No marketplace answered", error=str(error))
        return False
    return len(marketplace.unanswered_sources()) < len(marketplace.list_sources())


async def keep_looking(then: Callable[[], Awaitable[None]] | None = None) -> None:
    """Look once a day for as long as this KT runs, unless the user wants it to look for
    nothing by itself, and call ``then`` after each time."""
    await asyncio.sleep(AFTER_START)
    while True:
        try:
            by_itself = await asyncio.to_thread(looks_by_itself)
            wait = await look() if by_itself else HOUR
            if then is not None:
                await then()
        except Exception as error:
            logger.debug("It is not known which packages are behind", error=str(error))
            wait = HOUR
        # A computer that slept in between has another idea of an hour than the clock.
        await asyncio.sleep(min(max(wait, 60.0), HOUR))


__all__ = [
    "UPDATE_ALL",
    "Newer",
    "is_later",
    "keep_looking",
    "look",
    "look_for_user",
    "newer_packages",
    "stamp",
    "to_tell",
    "updatable",
    "updates_for",
]
