"""The place ``windows.seat``: a second desktop of this Windows, with its own mouse."""

import asyncio
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.errors import (
    ComputerError,
    PlaceBusyError,
    PlaceUnavailableError,
    ScreenError,
    ScreenLostError,
)
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    DeskInfo,
    Features,
    PlaceState,
    Report,
)
from kohakuterrarium.computer.shared.reader_package import (
    ReaderPackage,
    runtime_for_here,
)
from kohakuterrarium.computer.steps.kinds import OF_A_DESKTOP
from kohakuterrarium.computer.windows.runtime import runtime_link, runtime_there
from kohakuterrarium.computer.windows.seat import sessions
from kohakuterrarium.computer.windows.seat.allowing import allow_seats
from kohakuterrarium.computer.windows.seat.fingerprint import fingerprint
from kohakuterrarium.computer.windows.seat.holder.holder import Holder
from kohakuterrarium.computer.windows.seat.line import SeatLine
from kohakuterrarium.computer.windows.seat.powershell import start_in
from kohakuterrarium.computer.windows.seat.screen import SeatConnection, SeatScreen
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.fetching.once import SetUp
from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

READER_MB = 90
# The desktop of a seat that was signed in just now is not there at once.
COMES_WITHIN_S, ASK_EVERY_S = 45.0, 0.2
ABOUT = (
    "a second desktop of the user's own Windows, with a mouse and a keyboard of its own: "
    "all clicks, drags, shortcuts and menus work, also in programs that draw their whole "
    "window themselves, such as 3D, drawing and games. `run` is PowerShell in the "
    "project folder and reaches the user's files; open a program with Start-Process. "
    "The programs that start with Windows run there too. What you open stays open for "
    "the next creature, so save your work and close what is not needed. A `listen` step "
    "records all that plays there. A program may "
    "open with documents the user had open in it; work only in your own. Questions for "
    "an administrator cannot be answered there"
)
NO_WORDS = ". Words cannot be read out"
TOLD_CLOSED = (
    "the second Windows seat is not open; only the user can open it, with their Windows "
    "password, in Settings > Computer and browser"
)
ASKS_ADMINISTRATOR, ASKS_PASSWORD = "asking an administrator", "asking for the password"
CLICK_FIRST = "asking for the password, after a click into its field"
CODE = Path(__file__).parents[4]
PYTHON = getattr(sys, "_base_executable", sys.executable)
# Read by the Python in the seat, which gets no environment of KohakuTerrarium.
BEGIN = """import json, sys, traceback
about = json.load(open(sys.argv[1], encoding='utf-8'))
sys.path[:0] = about['paths']
try:
    from kohakuterrarium.computer.windows.seat.hand.__main__ import main
    main(about['session'], about['networks'], about['code'])
except BaseException:
    traceback.print_exc(file=open(about['fault'], 'w', encoding='utf-8'))
"""


class SeatPlace:
    """The one second seat of this computer.

    It belongs to the user and not to a desk: it goes on, with its programs, when
    creatures and KohakuTerrarium end, until the user signs it out.
    """

    id = "windows.seat"

    def __init__(self, folder: Path | None = None, words: Path | None = None) -> None:
        self._given = folder
        self._given_words = words
        self._work = SetUp()
        self._connecting = asyncio.Lock()

    @property
    def folder(self) -> Path:
        return self._given or config_path() / "computer" / "seat"

    @property
    def holder(self) -> Holder:
        return Holder(self.folder)

    @property
    def reader(self) -> ReaderPackage:
        """What reads words is the same as for programs in the background."""
        return ReaderPackage(
            self._given_words or config_path() / "computer" / "windows"
        )

    @property
    def _reads(self) -> bool:
        return self.reader.there and runtime_there(PYTHON)

    @property
    def features(self) -> Features:
        words = self._reads
        return Features(
            steps=OF_A_DESKTOP | {"listen"},
            words=words,
            shared=True,
            about=ABOUT if words else ABOUT + NO_WORDS,
            walled=False,
            resets=False,
        )

    async def state(self) -> PlaceState:
        if sys.platform != "win32":
            detail = "this computer does not run Windows"
            return PlaceState(NOT_HERE, "not_windows", detail)
        return await asyncio.to_thread(self._state)

    def _state(self) -> PlaceState:
        if sessions.is_home():
            detail = "Windows Home has no second seat"
            return PlaceState(NOT_HERE, "windows_home", detail)
        if not sessions.own_session():
            detail = "KohakuTerrarium runs as a service, without a desktop of the user"
            return PlaceState(NOT_HERE, "no_desktop", detail)
        seat = sessions.connected_seat()
        if self._work.running:
            stage = self._work.stage
            return PlaceState(SETTING_UP, "installing", stage, usable=seat is not None)
        if seat is None:
            reason = "seat_closed" if sessions.is_allowed() else "seat_off"
            return PlaceState(
                CAN_SET_UP, reason, self._work.fault, told_creature=TOLD_CLOSED
            )
        if self.reader.there and not runtime_there(PYTHON):
            return PlaceState(READY, "runtime_missing", runtime_link())
        if self.reader.there or runtime_for_here() is None:
            return PlaceState(READY)
        return PlaceState(READY, "words_missing", self._work.fault, READER_MB)

    async def set_up(self, report: Report) -> None:
        """Open the seat: Windows asks for an administrator once, then the password."""
        await self._work.run(self._set_up, report)

    async def _set_up(self, report: Report) -> None:
        if (state := await self.state()).status == NOT_HERE:
            raise PlaceUnavailableError(state.detail)
        report(ASKS_ADMINISTRATOR)
        await allow_seats(True)
        report(ASKS_PASSWORD)
        await self.holder.connect(lambda: report(CLICK_FIRST))
        if (runtime := runtime_for_here()) is not None and not self.reader.there:
            await self.reader.get(runtime, report)

    async def open(self, desk: Desk) -> SeatScreen:
        if not desk.online:
            raise PlaceUnavailableError(
                f"{self.id} cannot keep programs from the network; another place can"
            )
        if desk.limits.confined:
            raise PlaceUnavailableError(
                f"{self.id} cannot hold what programs write, which the sandbox requires; "
                "another place can"
            )
        hand = await self._connected()
        await hand.ask("folder", path=str(desk.folder or Path.home()))
        return await SeatScreen.connect(hand)

    async def _connected(self) -> SeatConnection:
        """A new line to the program in the seat, which is started when it is missing."""
        async with self._connecting:
            session = await asyncio.to_thread(sessions.connected_seat)
            if session is None:
                raise PlaceUnavailableError(TOLD_CLOSED)
            try:
                hand = await self._reach(session, tries=3)
            except (FileNotFoundError, ScreenLostError):
                return await self._start(session)
            try:
                if (await hand.ask("code"))["code"] == self._code():
                    return hand
                # of another version, or from before words could be read
                await hand.ask("quit")
            except ScreenLostError:
                logger.debug("The program in the second seat has ended")
            await hand.close()
            return await self._start(session)

    def _code(self) -> str:
        """What the program in the seat is known by; it is started anew for another."""
        return f"{fingerprint()} {'reads' if self._reads else 'cannot read'}"

    async def _reach(self, session: int, tries: int = 1) -> SeatConnection:
        """Its line is not there for a moment after somebody has left it."""
        for _ in range(tries - 1):
            try:
                return await self._reach(session)
            except FileNotFoundError:
                await asyncio.sleep(ASK_EVERY_S)
        hand = SeatConnection(await SeatLine.open(session))
        try:
            await hand.ask("ready")
        except ScreenLostError:
            raise
        except ScreenError as exc:
            await hand.close()
            raise PlaceBusyError(str(exc)) from None
        return hand

    async def _start(self, session: int) -> SeatConnection:
        fault = self.folder / "fault.txt"
        about = {
            "session": session,
            "paths": [str(self.reader.path), str(CODE), *_own_paths()],
            "networks": self.reader.for_hand,
            "code": self._code(),
            "fault": str(fault),
        }
        await asyncio.to_thread(fault.unlink, missing_ok=True)
        await asyncio.to_thread(write_json, self.folder / "start.json", about)
        arguments = ["-I", "-c", BEGIN, str(self.folder / "start.json")]
        until, asked = time.monotonic() + COMES_WITHIN_S, False
        while True:
            try:
                if not asked:
                    command = [PYTHON, subprocess.list2cmdline(arguments)]
                    await start_in(session, command, Path.home())
                    asked = True
                return await self._reach(session)
            except (FileNotFoundError, ComputerError) as exc:
                if fault.exists() or time.monotonic() > until:
                    why = _last_line(fault) or str(exc)
                    raise PlaceUnavailableError(
                        f"KohakuTerrarium did not start in the second seat: {why}"
                    ) from exc
            await asyncio.sleep(ASK_EVERY_S)

    async def stop(self, desk: Desk) -> None:
        """Nothing: what is open in the seat stays open."""

    def desk_id(self, desk: Desk) -> str:
        return "windows-seat"

    async def remove(self, desk_id: str) -> None:
        """Nothing: the seat is the user's, who signs it out."""

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        return []

    async def clear(self) -> None:
        """Sign the seat out and switch second seats off again."""
        self._work.forget()
        await self._sign_out()
        await allow_seats(False)

    async def _sign_out(self) -> None:
        async with self._connecting:
            try:
                await asyncio.to_thread(sessions.sign_out)
            except OSError as exc:
                raise PlaceUnavailableError(
                    f"Windows did not sign the second seat out: {exc}"
                ) from exc
            await asyncio.to_thread(self.holder.end)

    async def controls(self) -> dict[str, Any]:
        """``open`` while the seat runs, ``muted``, and programs on a slower ``cards``."""
        signed_in = await asyncio.to_thread(sessions.seat_session)
        cards = await self._cards(signed_in) if signed_in else []
        muted = await asyncio.to_thread(lambda: self.holder.muted)
        return {
            "open": signed_in is not None,
            "muted": muted,
            "cards": cards,
        }

    async def _cards(self, session: int) -> list[dict[str, Any]]:
        """Empty while no creature has used the seat yet."""
        try:
            hand = await self._reach(session)
        except (FileNotFoundError, ComputerError) as exc:
            logger.debug("The seat does not tell its cards", error=str(exc))
            return []
        try:
            return (await hand.ask("cards"))["cards"]
        except ComputerError as exc:
            logger.debug("The seat does not tell its cards", error=str(exc))
            return []
        finally:
            await hand.close()

    async def control(self, name: str, value: Any) -> None:
        match name, value:
            case "muted", bool():
                await asyncio.to_thread(self.holder.mute, value)
            case "open", False:
                await self._sign_out()
            case _:
                raise InvalidRequestError(f"the second seat has no {name} = {value!r}")


def _own_paths() -> list[str]:
    """Where this process finds its packages, for a Python that knows only its own."""
    return [path for path in sys.path if path and Path(path).is_absolute()]


def _last_line(fault: Path) -> str:
    try:
        return read_all(fault, encoding="utf-8").strip().splitlines()[-1]
    except (OSError, IndexError):
        return ""
