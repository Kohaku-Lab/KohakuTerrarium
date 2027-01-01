"""Start the holder, find the one of an earlier run, and tell it whether to be heard."""

import asyncio
import subprocess
from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.windows.seat import sessions
from kohakuterrarium.computer.windows.seat.holder.words import words_in
from kohakuterrarium.computer.windows.seat.powershell import POWERSHELL
from kohakuterrarium.utils.file.atomic import (
    read_all,
    read_json,
    write_atomic,
    write_json,
)

SCRIPT = Path(__file__).with_name("holder.ps1")
ASK_EVERY_S = 0.3
# The user has this long to type the password.
ANSWER_S = 600.0
_HIDDEN, _APART, _GROUP = 0x08000000, 0x01000000, 0x200
NOT_OPENED = "the question for the password was closed, or the password was wrong"
LOCKED = (
    "Windows does not let this account back into its seat, which is still signed in: the "
    "account may not sign in with Remote Desktop. An administrator can add it to the group "
    "Remote Desktop Users; or sign the seat out, which ends its programs, and open it anew"
)
NO_ANSWER = "nobody answered the question for the password"
HELD_ELSEWHERE = "another program shows the second seat now; close it there first"


class Holder:
    """The program that shows the seat to nobody.

    It outlives KohakuTerrarium, as each new connection may cost the user a password.
    What it is told and what it says lie in ``folder``.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    @property
    def runs(self) -> bool:
        """Whether a holder of ours runs, also one of an earlier KohakuTerrarium."""
        known = read_json(self._known) or {}
        started = known.get("began", 0)
        return bool(started) and sessions.began(known.get("process", 0)) == started

    @property
    def muted(self) -> bool:
        """Whether the user does not want to hear the seat."""
        try:
            return read_all(self._wish, encoding="utf-8").strip() == "muted"
        except OSError:
            return False

    def mute(self, on: bool) -> None:
        write_atomic(self._wish, b"muted" if on else b"heard")

    async def connect(self, needs_click: Callable[[], None]) -> int:
        """Have Windows sign the seat in, which may ask for the password; its session.

        ``needs_click`` is called when Windows keeps the keyboard from its question.
        """
        if seat := sessions.connected_seat():
            return seat
        self.end()
        self.mute(self.muted)
        self._said.write_text("", "utf-8")
        process = self._start()
        began = sessions.began(process.pid)
        write_json(self._known, {"process": process.pid, "began": began})
        try:
            return await asyncio.wait_for(
                self._connected(process, needs_click), ANSWER_S
            )
        except asyncio.TimeoutError:
            raise PlaceUnavailableError(NO_ANSWER) from None
        finally:
            if sessions.connected_seat() is None:
                process.kill()

    async def _connected(
        self, process: subprocess.Popen, needs_click: Callable[[], None]
    ) -> int:
        told = False
        while True:
            said = read_all(self._said, encoding="utf-8")
            if "without the keyboard" in said and not told:
                told = True
                needs_click()
            seat = sessions.connected_seat()
            if seat and "signed in" in said:
                return seat
            if process.poll() is not None:
                if "locked" in read_all(self._said, encoding="utf-8"):
                    raise PlaceUnavailableError(LOCKED)
                raise PlaceUnavailableError(HELD_ELSEWHERE if seat else NOT_OPENED)
            await asyncio.sleep(ASK_EVERY_S)

    def end(self) -> None:
        """End a holder that is left over; the seat stays signed in."""
        if self.runs:
            known = read_json(self._known)
            sessions.end(known["process"])

    def _start(self) -> subprocess.Popen:
        title, asks = words_in(sessions.language())
        command = [
            *(*POWERSHELL, "-STA", "-File", str(SCRIPT)),
            *("-Said", str(self._said), "-Wish", str(self._wish)),
            *("-Title", title, "-Asks", asks),
        ]
        quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
        flags = _HIDDEN | _GROUP
        try:
            return subprocess.Popen(command, creationflags=flags | _APART, **quiet)
        except PermissionError:
            # whoever started KohakuTerrarium keeps what it starts together with it
            return subprocess.Popen(command, creationflags=flags, **quiet)

    @property
    def _known(self) -> Path:
        return self._folder / "holder.json"

    @property
    def _said(self) -> Path:
        return self._folder / "holder.log"

    @property
    def _wish(self) -> Path:
        return self._folder / "sound.txt"
