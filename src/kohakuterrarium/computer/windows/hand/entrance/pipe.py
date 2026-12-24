"""Start a program with its entrance for developers open to this process alone.

It is a pair of pipes and no port, which every program on the computer could use.
"""

import asyncio
import ctypes
import json
import os
import subprocess
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Any

try:
    import msvcrt
except ImportError:
    msvcrt = None

ANSWER_S = 10.0
# Room for what a program still tells when nobody reads any more; a full pipe keeps it
# from ending.
ROOM_BYTES = 16 << 20
_READ_BYTES = 1 << 20
_SAME_RIGHTS = 0x2


class EntranceError(Exception):
    """The program did not do it; the text says why."""


class EntranceClosedError(EntranceError):
    """Nobody answers at the other end any more."""


class EntranceSlowError(EntranceError):
    """No answer came in time; it may still have been done."""


class Entrance:
    """One running program that takes orders, each answered by its number."""

    def __init__(self, process: subprocess.Popen, orders: int, answers: int) -> None:
        self.process = process
        self._orders = orders
        self._answers = answers
        self._loop = asyncio.get_running_loop()
        self._asked: dict[int, asyncio.Future] = {}
        self._number = 0
        self.open = True
        threading.Thread(target=self._read, daemon=True).start()

    @classmethod
    def start(cls, program: Path, arguments: str, folder: Path) -> "Entrance":
        """Start ``program``; it goes on when this process ends, however that happens."""
        its_orders, orders = _pipe()
        answers, its_answers = _pipe()
        its = [msvcrt.get_osfhandle(end) for end in (its_orders, its_answers)]
        for handle in its:
            os.set_handle_inheritable(handle, True)
        about = subprocess.STARTUPINFO()
        about.lpAttributeList = {"handle_list": its}
        flags = f"--remote-debugging-pipe --remote-debugging-io-pipes={its[0]},{its[1]}"
        try:
            process = subprocess.Popen(
                f'"{program}" {flags} {arguments}'.rstrip(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                startupinfo=about,
                cwd=folder,
            )
        except OSError:
            os.close(orders)
            os.close(answers)
            raise
        finally:
            os.close(its_orders)
            os.close(its_answers)
        _give_copies(process, orders, answers)
        return cls(process, orders, answers)

    async def ask(
        self, method: str, page: str = "", wait: float = ANSWER_S, **values: Any
    ) -> dict[str, Any]:
        """Give an order, to one ``page`` when it says so, and return the answer."""
        if not self.open:
            raise EntranceClosedError(f"{method}: the program has ended")
        self._number += 1
        number, answer = self._number, self._loop.create_future()
        self._asked[number] = answer
        order = {"id": number, "method": method, "params": values}
        if page:
            order["sessionId"] = page
        try:
            os.write(self._orders, json.dumps(order).encode() + b"\0")
            said = await asyncio.wait_for(answer, wait)
        except asyncio.TimeoutError:
            raise EntranceSlowError(f"{method}: no answer within {wait:g} s") from None
        except OSError:
            self.open = False
            raise EntranceClosedError(f"{method}: the program has ended") from None
        finally:
            self._asked.pop(number, None)
        if "error" in said:
            raise EntranceError(f"{method}: {said['error'].get('message', '')}")
        return said.get("result", {})

    def _read(self) -> None:
        rest = b""
        while part := self._part():
            *whole, rest = (rest + part).split(b"\0")
            for message in whole:
                said = json.loads(message)
                # what it tells without being asked has no number
                if "id" in said:
                    self._loop.call_soon_threadsafe(self._answered, said)
        self._loop.call_soon_threadsafe(self._ended)

    def _part(self) -> bytes:
        try:
            return os.read(self._answers, _READ_BYTES)
        except OSError:
            return b""

    def _answered(self, said: dict[str, Any]) -> None:
        answer = self._asked.get(said["id"])
        if answer is not None and not answer.done():
            answer.set_result(said)

    def _ended(self) -> None:
        self.open = False
        for answer in self._asked.values():
            if not answer.done():
                answer.set_exception(EntranceClosedError("the program has ended"))


def _pipe() -> tuple[int, int]:
    """The end to read from and the one to write to."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    reads, writes = wintypes.HANDLE(), wintypes.HANDLE()
    if not kernel.CreatePipe(
        ctypes.byref(reads), ctypes.byref(writes), None, ROOM_BYTES
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return (
        msvcrt.open_osfhandle(reads.value, os.O_RDONLY | os.O_BINARY),
        msvcrt.open_osfhandle(writes.value, os.O_BINARY),
    )


def _give_copies(process: subprocess.Popen, *ends: int) -> None:
    """Let the program hold this side too, as it ends itself, with everything unsaved,
    when that side closes."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.DuplicateHandle.argtypes = [
        *(wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE),
        *(ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL),
        wintypes.DWORD,
    ]
    here, there = kernel.GetCurrentProcess(), int(process._handle)
    for end in ends:
        handle, copy = msvcrt.get_osfhandle(end), wintypes.HANDLE()
        if not kernel.DuplicateHandle(
            here, handle, there, ctypes.byref(copy), 0, False, _SAME_RIGHTS
        ):
            fault = ctypes.WinError(ctypes.get_last_error())
            if process.poll() is not None:
                # it gave the work to a running one and is gone
                return
            process.kill()
            raise fault
