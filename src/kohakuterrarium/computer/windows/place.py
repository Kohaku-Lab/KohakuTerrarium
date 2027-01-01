"""The place ``windows.background``: programs of this Windows, behind the user's own."""

import os
import sys
from pathlib import Path

from kohakuterrarium.computer.behind.package import wheel_for_here
from kohakuterrarium.computer.behind.place import (
    CODE,
    HOMES,
    SILENT,
    STEPS,
    PlaceBehind,
    StartHand,
)
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Features,
    PlaceState,
)
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.reader_package import runtime_for_here
from kohakuterrarium.computer.windows.environment import KEPT, of_a_shell_undone
from kohakuterrarium.computer.windows.runtime import runtime_link, runtime_there
from kohakuterrarium.utils.process.interpreter import own_module

SIZE_MB, READER_MB = 170, 90
ABOUT = (
    "the user's own Windows. Your programs are the place to work: an `open` step "
    "opens them behind the user's windows, by name such as notepad, or a file or "
    "address; websites open in KohakuTerrarium's own browser where you may use one. A "
    "window the user has open is there when they ask for it: computer_look with "
    "`window` and its title lays it on your screen. `run` is PowerShell in the "
    "project folder and reaches the user's files. Clicks, straight drags, typing, "
    "shortcuts and the wheel work in most programs; where one does not, the step says "
    "what to use instead. Shortcuts of Windows itself do not. A `menu` step with text "
    "such as File > Save chooses from a menu bar that closes when you click it. A "
    "`listen` step records what your own programs play, never those of the user. A "
    "program may open with documents the user had open in it; work only in your own"
)
NO_WORDS = ". Words cannot be read out"
NO_RUNTIME = (
    " or clicked by their text before the user has installed Microsoft's Visual C++ "
    "runtime from {link} and started the session again; work from the picture until then"
)
# The python.exe of a virtual environment ends all that was started below it when it
# ends itself; the real one, told for whom it runs, does not.
PYTHON = getattr(sys, "_base_executable", sys.executable)
FOR_WHOM = "__PYVENV_LAUNCHER__"
HAND = "kohakuterrarium.computer.windows.hand"


async def _start_hand(folder: Path, environment: dict[str, str]) -> HandConnection:
    return await HandConnection.start(
        [PYTHON, *own_module(HAND)], cwd=folder, env=environment
    )


class WindowsPlace(PlaceBehind):
    """Desks that exist while their programs run; the files are the user's."""

    id = "windows.background"
    system = folder_name = "windows"

    def __init__(
        self, folder: Path | None = None, start_hand: StartHand = _start_hand
    ) -> None:
        super().__init__(folder, start_hand)

    @property
    def features(self) -> Features:
        about = ABOUT
        if not self._reads:
            about += NO_WORDS
        if self.reader.there and not self._reads:
            about += NO_RUNTIME.format(link=runtime_link())
        return Features(
            steps=STEPS | {"listen"},
            words=self._reads,
            about=about,
            walled=False,
            keeps=False,
            with_user=True,
        )

    @property
    def _reads(self) -> bool:
        return self.reader.there and runtime_there(PYTHON)

    async def state(self) -> PlaceState:
        if sys.platform != "win32":
            detail = "this computer does not run Windows"
            return PlaceState(NOT_HERE, "not_windows", detail)
        if wheel_for_here(self.system) is None:
            detail = "there is no driver for the processor of this computer"
            return PlaceState(NOT_HERE, "no_driver", detail)
        if self._work.running:
            stage, usable = self._work.stage, self.package.there
            return PlaceState(SETTING_UP, "installing", stage, usable=usable)
        if not self.package.there:
            return PlaceState(CAN_SET_UP, "driver_missing", self._work.fault, SIZE_MB)
        if self.reader.there and not runtime_there(PYTHON):
            return PlaceState(READY, "runtime_missing", runtime_link())
        if self.reader.there or runtime_for_here() is None:
            return PlaceState(READY)
        return PlaceState(READY, "words_missing", self._work.fault, READER_MB)

    def _environment(self) -> dict[str, str]:
        kept = {name: os.environ[name] for name in KEPT if name in os.environ}
        home = str(self.folder / "home")
        return {
            **of_a_shell_undone(kept),
            **SILENT,
            **dict.fromkeys(HOMES, home),
            FOR_WHOM: sys.executable,
            "PYTHONPATH": os.pathsep.join(
                str(path) for path in (CODE, self.package.path, self.reader.path)
            ),
            "KT_READER": self.reader.for_hand,
        }


__all__ = ["WindowsPlace"]
