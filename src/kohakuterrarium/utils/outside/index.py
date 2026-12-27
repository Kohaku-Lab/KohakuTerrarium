"""The Python index that pip and uv ask: the user's own, else the one that is good here.

pip and uv do not read each other's settings. A user who set an index for one of them means
both, so the other one is told.
"""

import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.outside.chosen import CHINA
from kohakuterrarium.launcher.outside.programs import program_environment
from kohakuterrarium.launcher.outside.ways import came_from, ways_to
from kohakuterrarium.launcher.outside.ways.table import (
    FILES,
    INDEX,
    SOURCES,
    files_of,
)
from kohakuterrarium.launcher.outside.ways.watch import CRAWL, speeds_of
from kohakuterrarium.utils.file.text.toml import tomllib
from kohakuterrarium.utils.outside.running import pip_settings, run_outside, way_to

# What pip and uv say when they did not get to an index.
_NOT_REACHED = (
    *("proxyerror", "newconnectionerror", "connecttimeouterror", "sslerror"),
    *("nameresolutionerror", "failed to resolve", "error sending request"),
    *("connection to", "client error (connect)", "connection broken by"),
    *("tunnel connection failed", "certificate verify failed"),
    *("readtimeouterror", "operation timed out", "request timed out"),
)
# What pip says as well when an index does not have the library, or refuses the page.
_FOUND_NONE = "(from versions: none)"
# A mirror refuses some programs, or lacks a file; pip and uv name the status.
_REFUSED = re.compile(r"HTTP error [45]\d\d|HTTP status \w+ error \([45]\d\d")
# A mirror that gives another file, or that says it is busy in a way pip does not know.
_OTHER_FILE = re.compile(r"DO NOT MATCH THE HASHES|hash mismatch", re.IGNORECASE)
_SAMPLE = next(one.sample for one in SOURCES if one.start == FILES)
_CLEARLY = 2.0
_OF_UV = ("UV_INDEX", "UV_EXTRA_INDEX_URL", "UV_FIND_LINKS", "UV_NO_INDEX")


def names_no_answer(line: str) -> bool:
    return any(mark in line.lower() for mark in _NOT_REACHED)


def found_none(said: str) -> bool:
    """Whether pip found nothing at all, as when an index refuses its page."""
    return _FOUND_NONE in said


def of_uv() -> dict[str, str]:
    """The indexes that the user set for uv, by the variable of uv that names them."""
    env = os.environ
    if first := env.get("UV_DEFAULT_INDEX") or env.get("UV_INDEX_URL"):
        more = env.get("UV_INDEX") or env.get("UV_EXTRA_INDEX_URL") or ""
        return {"UV_DEFAULT_INDEX": first} | ({"UV_INDEX": more} if more else {})
    for file in _uv_files():
        try:
            said = tomllib.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows = [row for row in said.get("index") or () if isinstance(row, dict)]
        listed = [
            str(row["url"]) for row in rows if row.get("default") and "url" in row
        ]
        pip = said.get("pip") if isinstance(said.get("pip"), dict) else {}
        listed += filter(None, (said.get("index-url"), pip.get("index-url")))
        if listed:
            return {"UV_DEFAULT_INDEX": str(listed[0])}
    return {}


def _uv_files() -> list[Path]:
    if named := os.environ.get("UV_CONFIG_FILE"):
        return [Path(named)]
    if os.name == "nt":
        homes = (os.environ.get("APPDATA"), os.environ.get("PROGRAMDATA"))
    else:
        own = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
        homes = (own, "/etc")
    return [Path(home) / "uv" / "uv.toml" for home in homes if home]


def own_index() -> str:
    """The index that the user set for pip or uv, or ``""``; blocks."""
    return pip_settings().get("index-url") or of_uv().get("UV_DEFAULT_INDEX", "")


def asks_no_index() -> bool:
    """Whether pip or uv is told to ask no index at all; blocks."""
    told = os.environ.get("UV_NO_INDEX") or pip_settings().get("no-index", "")
    return told.lower() in ("1", "true", "yes", "on")


def _for_uv() -> dict[str, str]:
    """What uv has to know of the settings of pip, if it has none of its own."""
    pip = pip_settings()
    if of_uv() or "index-url" not in pip:
        return {}
    told = {"UV_DEFAULT_INDEX": pip["index-url"]}
    for name, variable in (
        ("extra-index-url", "UV_INDEX"),
        ("trusted-host", "UV_INSECURE_HOST"),
    ):
        if pip.get(name):
            told[variable] = " ".join(pip[name].replace("\\n", " ").split())
    return told


def _for_pip() -> dict[str, str]:
    """What pip has to know of the settings of uv, if it has none of its own."""
    uv = of_uv()
    if not uv or "index-url" in pip_settings():
        return {}
    told = {"PIP_INDEX_URL": uv["UV_DEFAULT_INDEX"]}
    if more := uv.get("UV_INDEX"):
        # uv may give an index a name: ``name=https://...``.
        addresses = (one[one.find("http") :] for one in more.split() if "http" in one)
        told["PIP_EXTRA_INDEX_URL"] = " ".join(addresses)
    return told


def _goes_elsewhere() -> bool:
    """Whether the user's own settings lead pip or uv to another index or proxy."""
    if of_uv() or any(name in os.environ for name in _OF_UV):
        return True
    set_for_pip = pip_settings()
    return any(
        name in set_for_pip for name in ("index-url", "find-links", "proxy", "no-index")
    )


def run_installer(command: list[str], *, uv: bool = False) -> None:
    """Run pip or uv as ``subprocess.run`` with ``check``; blocks.

    The index is that of the user. Without one it is the first one, and another one that KT
    knows when that does not answer or crawls.
    """
    env = program_environment(INDEX, hurried=True)
    # An index of a mirror vouches for its own files: for who chose the mirrors only.
    trusted = settings.sources().kind == CHINA
    ways, first = ways_to(INDEX, checked=trusted), None
    # Asking pip for its settings takes a moment: only where something hangs on them.
    if (uv or of_uv() or ways[0] != INDEX) and _goes_elsewhere():
        told = _for_uv() if uv else _for_pip()
        run_outside(command, INDEX, _always, env=env | told)
        return
    while ways:
        way, *ways = ways
        named = {} if way == INDEX else {_VARIABLE[uv]: way}
        better: list[str] = []
        try:
            run_outside(
                command,
                f"{way}pip/",  # the page of all names is large
                _goes_elsewhere,
                env=env | named,
                slow=_slower(way, ways, better),
            )
        except subprocess.CalledProcessError as error:
            if not (better or _not_reached(error, way)):
                raise
            first = first or error
            if not ways or (way == INDEX and _goes_elsewhere()):
                raise first from None
            ways = [*better, *(one for one in ways if one not in better)]
            continue
        came_from(INDEX, way)
        return


def _always() -> bool:
    return True


_VARIABLE = {False: "PIP_INDEX_URL", True: "UV_DEFAULT_INDEX"}


def _not_reached(error: subprocess.CalledProcessError, way: str) -> bool:
    said = (error.stderr or b"").decode(errors="replace")
    if any(names_no_answer(line) for line in said.splitlines()):
        return True
    if _REFUSED.search(said) or (way != INDEX and _OTHER_FILE.search(said)):
        return True
    return found_none(said) and way_to(f"{way}pip/") is not None


def _slower(way: str, others: list[str], better: list[str]) -> Callable[[], bool]:
    """Whether ``way`` crawls and another one does not, which goes into ``better``."""

    def asked() -> bool:
        if not others:
            return False
        samples = {
            _SAMPLE.replace(FILES, files_of(one)): one
            for one in (way, *others)
            if _known(one)
        }
        speeds = {samples[url]: speed for url, speed in speeds_of([*samples]).items()}
        here = speeds.pop(way, None)
        if here is None or here >= CRAWL or not speeds:
            return False
        best = max(speeds, key=speeds.get)
        if speeds[best] <= max(here, 1.0) * _CLEARLY:
            return False
        better.append(best)
        return True

    return asked


def _known(index: str) -> bool:
    try:
        return bool(files_of(index))
    except KeyError:
        return False


__all__ = [
    "INDEX",
    "asks_no_index",
    "found_none",
    "names_no_answer",
    "of_uv",
    "own_index",
    "run_installer",
]
