"""Whether another KT lies where the one that runs was started, or none any more.

A program that is updated or removed goes on with what it has loaded, and what it loads
later is of the other version or missing. The launcher and packages with their release
packed keep the files of an open KT; pip, pipx, uv, apt and dnf do not.
"""

import os
import time
from dataclasses import dataclass
from pathlib import Path

import kohakuterrarium
from kohakuterrarium.utils.deferred import deferred

running_release = deferred("kohakuterrarium.launcher.keeping:running_release")
package_install = deferred("kohakuterrarium.launcher.package_install:package_install")
read_active_pointer = deferred("kohakuterrarium.launcher.pointer:read_active_pointer")
package_version = deferred("kohakuterrarium.launcher.package_install:package_version")

LOOK_SECONDS = 5.0
# A package manager takes the old files away some time before the new ones are there.
SETTLED_SECONDS = 20.0
_KNOWN_BY = "kohakuterrarium-*.dist-info"


@dataclass(frozen=True)
class Replaced:
    """``version`` is what is installed now, empty when no KT is; ``harmed``: files of the
    one that runs, or of its Python, are gone or of the other."""

    version: str
    harmed: bool


class RunningInstall:
    """The files that this process was started from, as they were then."""

    def __init__(self) -> None:
        self._folder = Path(kohakuterrarium.__file__).resolve().parents[1]
        library = Path(os.__file__)
        self._python = library if library.is_file() else None
        # none, or none of its own, for a checkout, whose files change all the time
        found = self._versions()
        self._own = found[0] if len(found) == 1 else ""
        self._looked_at = -LOOK_SECONDS
        self._since: tuple[Replaced, float] | None = None
        self._told: Replaced | None = None

    def look(self, *, at_once: bool = False) -> Replaced | None:
        """What took its place, once that has settled; None while nothing did. ``at_once``:
        also when it was looked at just now."""
        now = time.monotonic()
        if self._own and (at_once or now - self._looked_at >= LOOK_SECONDS):
            self._looked_at = now
            self._told = self._settled(self._found(), now)
        return self._told

    def _settled(self, found: Replaced | None, now: float) -> Replaced | None:
        if found is None:
            self._since = None
            return None
        if self._since is None or self._since[0] != found:
            self._since = found, now
        if found.harmed and now - self._since[1] < SETTLED_SECONDS:
            return None
        return found

    def _found(self) -> Replaced | None:
        here = self._versions()
        if self._own not in here:
            return Replaced(here[-1] if here else "", harmed=True)
        if self._python is not None and not self._python.is_file():
            return Replaced(self._own, harmed=True)
        newer = _next_version()
        return Replaced(newer, harmed=False) if newer not in ("", self._own) else None

    def _versions(self) -> list[str]:
        names = (one.name for one in self._folder.glob(_KNOWN_BY))
        return sorted(one.removesuffix(".dist-info").partition("-")[2] for one in names)


def _next_version() -> str:
    """The version that the next start runs where each lies in a folder of its own; empty
    for other installs."""
    package = package_install()
    if package is not None:
        return package_version(package) if package.copy is not None else ""
    active = read_active_pointer() if running_release() is not None else None
    return active.version if active is not None else ""


running_install = RunningInstall()

__all__ = ["Replaced", "RunningInstall", "running_install"]
