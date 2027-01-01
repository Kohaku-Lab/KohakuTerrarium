"""The place ``macos.background``: programs of this Mac, behind the user's own."""

import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.behind.package import wheel_for_here
from kohakuterrarium.computer.behind.place import (
    CODE,
    HOMES,
    SILENT,
    STEPS,
    PlaceBehind,
    StartHand,
)
from kohakuterrarium.utils.process.interpreter import own_module
from kohakuterrarium.computer.macos.hand.scripts import HELD_BY
from kohakuterrarium.computer.macos.permissions import (
    PANES,
    TITLES,
    Permissions,
    Rights,
)
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    Features,
    PlaceState,
    Report,
)
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.reader_package import runtime_for_here
from kohakuterrarium.errors import InvalidRequestError

SIZE_MB, READER_MB = 250, 80
# The oldest macOS the driver works on.
OLDEST = 13
# The oldest that gives the sound of single programs.
OLDEST_WITH_SOUND = 14, 2
ABOUT = (
    "the user's own Mac. Your programs are the place to work: an `open` step opens "
    "them behind the user's windows, by name such as TextEdit, or a file or address; "
    "websites open in KohakuTerrarium's own browser where you may use one. A window the "
    "user has open is there when they ask for it: computer_look with `window` and its "
    "title lays it on your screen. `run` is bash in the project folder and reaches the "
    "user's files. Clicks, straight drags, typing, shortcuts such as cmd+s and the "
    "wheel work in most programs; where one does not, the step says what to use "
    "instead. Shortcuts of macOS itself do not. The menu bar is not on your screen: a "
    "`menu` step with text such as File > Save chooses from it. A program may show "
    "windows of the user beside yours; work only in your own"
)
LISTENS = (
    ". A `listen` step records what programs you opened play, never those of the user"
)
NO_WORDS = ". Words cannot be read out"
TOLD_CREATURE = (
    "macOS does not let KohakuTerrarium work in programs yet. Only the user can change "
    "that: in System Settings > Privacy & Security they switch on {app} under {missing}. "
    "The buttons in Settings > Computer and browser lead there"
)
HAND = "kohakuterrarium.computer.macos.hand"
# Kept from the environment of KohakuTerrarium; the rest may hold keys.
KEPT = ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "PATH", "__CF_USER_TEXT_ENCODING")
# Where programs lie that a user installed; an app started from the Dock misses them.
MORE_PROGRAMS = ("/opt/homebrew/bin", "/usr/local/bin")
# The driver works inside the hand, and never starts the app of the same maker.
EMBEDDED = {
    "CUA_DRIVER_EMBEDDED": "1",
    "CUA_DRIVER_ALLOW_CAPTURE_CONSENT_ALERT": "1",
}


async def _start_hand(folder: Path, environment: dict[str, str]) -> HandConnection:
    return await HandConnection.start(
        [sys.executable, *own_module(HAND)], cwd=folder, env=environment
    )


class MacPlace(PlaceBehind):
    """Desks that exist while their programs run; the files are the user's."""

    id = "macos.background"
    system = folder_name = "macos"

    def __init__(
        self,
        folder: Path | None = None,
        start_hand: StartHand = _start_hand,
        permissions: Permissions | None = None,
    ) -> None:
        super().__init__(folder, start_hand)
        self._permissions = permissions or Permissions(self._environment)

    @property
    def features(self) -> Features:
        reads, hears = self.reader.there, _release() >= OLDEST_WITH_SOUND
        about = ABOUT + (LISTENS if hears else "") + ("" if reads else NO_WORDS)
        return Features(
            steps=STEPS | {"listen"} if hears else STEPS,
            words=reads,
            deaf="" if hears else "macos_older",
            about=about,
            walled=False,
            keeps=False,
            with_user=True,
        )

    async def state(self) -> PlaceState:
        if sys.platform != "darwin":
            return PlaceState(NOT_HERE, "not_macos", "this computer does not run macOS")
        if (release := _release()) and release[0] < OLDEST:
            now = platform.mac_ver()[0]
            detail = f"this needs macOS {OLDEST} or newer, and this is {now}"
            return PlaceState(NOT_HERE, "macos_older", detail)
        if wheel_for_here(self.system) is None:
            detail = "there is no driver for the processor of this computer"
            return PlaceState(NOT_HERE, "no_driver", detail)
        if self._work.running:
            usable = self.package.there and not (await self._permissions.now()).missing
            return PlaceState(SETTING_UP, "installing", self._work.stage, usable=usable)
        rights = await self._permissions.now()
        if not rights.desktop:
            detail = "nobody is signed in at the screen of this Mac"
            return PlaceState(NOT_HERE, "no_desktop", detail)
        if not self.package.there:
            return PlaceState(CAN_SET_UP, "driver_missing", self._work.fault, SIZE_MB)
        if rights.missing:
            told = _told(rights)
            return PlaceState(CAN_SET_UP, "permissions_missing", told_creature=told)
        if self.reader.there or runtime_for_here() is None:
            return PlaceState(READY)
        return PlaceState(READY, "words_missing", self._work.fault, READER_MB)

    async def _set_up(self, report: Report) -> None:
        await super()._set_up(report)
        if missing := (await self._permissions.now()).missing:
            await self._permissions.ask_user(missing)

    async def controls(self) -> dict[str, Any]:
        """The two switches of macOS, and the app they are for; none on another system."""
        if sys.platform != "darwin":
            return {}
        rights = await self._permissions.now()
        if not rights.desktop:
            return {}
        return {
            "app": rights.app,
            "accessibility": rights.accessibility,
            "screen": rights.screen,
        }

    async def control(self, name: str, value: Any) -> None:
        """Lead the user to one of the switches; only they can turn it."""
        if name not in PANES or value is not True:
            raise InvalidRequestError(f"there is no control {name!r} with {value!r}")
        await self._permissions.ask_user([name])

    def _rules(self, desk: Desk) -> dict[str, str]:
        return {HELD_BY: json.dumps(desk.held([]))}

    def _environment(self) -> dict[str, str]:
        kept = {name: os.environ[name] for name in KEPT if name in os.environ}
        words = {k: v for k, v in os.environ.items() if k == "LANG" or k[:3] == "LC_"}
        paths = kept.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin").split(os.pathsep)
        paths += [path for path in MORE_PROGRAMS if path not in paths]
        home = str(self.folder / "home")
        return {
            "LANG": "en_US.UTF-8",
            **kept,
            **words,
            **SILENT,
            **EMBEDDED,
            **dict.fromkeys(HOMES, home),
            "PATH": os.pathsep.join(paths),
            "PYTHONPATH": os.pathsep.join(
                str(path) for path in (CODE, self.package.path, self.reader.path)
            ),
            "KT_READER": self.reader.for_hand,
        }


def _release() -> tuple[int, ...]:
    """The version of this macOS; empty on another system."""
    return tuple(int(part) for part in platform.mac_ver()[0].split(".") if part)


def _told(rights: Rights) -> str:
    missing = " and ".join(TITLES[name] for name in rights.missing)
    app = rights.app or "the app KohakuTerrarium runs in"
    return TOLD_CREATURE.format(app=app, missing=missing)


__all__ = ["MacPlace"]
