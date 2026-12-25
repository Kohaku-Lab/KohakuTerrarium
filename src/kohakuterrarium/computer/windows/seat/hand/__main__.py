"""Serve KohakuTerrarium from inside the seat until it says ``quit``."""

import base64
import json
import os
import queue
import sys
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.windows.environment import KEPT
from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.hand.programs.scripts import run_script
from kohakuterrarium.computer.behind.hand.words import WordReader
from kohakuterrarium.computer.sound.live import Listeners
from kohakuterrarium.computer.sound.takes import Source, Takes
from kohakuterrarium.computer.windows.seat.hand.cards import Placement
from kohakuterrarium.computer.windows.seat.hand.devices import Devices
from kohakuterrarium.computer.windows.seat.hand.eyes import Eyes
from kohakuterrarium.computer.windows.seat.hand.hand import SeatHand
from kohakuterrarium.computer.windows.seat.hand.pipe import caller_of, wait_for_kt
from kohakuterrarium.computer.windows.seat.line import IN_USE, name_for
from kohakuterrarium.computer.windows.seat.sessions import own_session
from kohakuterrarium.computer.windows.sound.loopback import of_the_desktop

NOT_THE_SEAT = "This is not the second seat; the seat is session {session}."


class Server:
    """Gives each connection a hand of its own, as long as one KohakuTerrarium calls."""

    def __init__(
        self,
        name: str,
        code: str,
        make_hand: Callable[[threading.Event], SeatHand],
        sound: Callable[[], Source],
    ) -> None:
        self._name = name
        self._code = code
        self._make_hand = make_hand
        self._sound = sound
        self._lock = threading.Lock()
        self._caller = self._calls = 0

    def run(self) -> None:
        """Take connections until one of them says ``quit``, which ends the process."""
        first = True
        while True:
            connection = wait_for_kt(self._name, first)
            first = False
            threading.Thread(target=self._serve, args=(connection,)).start()

    def _serve(self, connection) -> None:
        caller = caller_of(connection)
        welcome = self._enter(caller)
        stop = threading.Event()
        hand = self._make_hand(stop)
        writing, listeners = threading.Lock(), Listeners(self._sound)

        def write(answer: dict[str, Any]) -> None:
            with writing:
                connection.send_bytes(json.dumps(answer).encode("utf-8") + b"\n")

        def hear(request: dict[str, Any]) -> None:
            if welcome:
                listeners.serve(request, write)
            else:
                write({"id": request["id"], "error": IN_USE})

        line = Line(connection, stop, hand.hurried, hear)
        threading.Thread(target=line.read, daemon=True).start()
        try:
            while (request := line.next()) is not None:
                if request["op"] == "ready":
                    stop.clear()
                said = self._answered(hand, request) if welcome else {"error": IN_USE}
                write({"id": request["id"], **said})
                if request["op"] == "quit" and welcome:
                    # the main thread waits for the next connection and cannot be asked
                    os._exit(0)
        except OSError:
            # KohakuTerrarium closed the pipe before its answer was written
            return
        finally:
            connection.close()
            if welcome:
                self._leave()
            listeners.close()
            hand.takes.close()
            hand.let_go()

    def _answered(self, hand: SeatHand, request: dict[str, Any]) -> dict[str, Any]:
        if request["op"] in ("code", "quit"):
            return {"code": self._code}
        try:
            said = hand.answer(request)
        except Exception as exc:
            return {"error": str(exc) or type(exc).__name__}
        if isinstance(said.get("data"), bytes):
            said["data"] = base64.b64encode(said["data"]).decode("ascii")
        return said

    def _enter(self, caller: int) -> bool:
        with self._lock:
            if self._calls and caller != self._caller:
                return False
            self._caller = caller
            self._calls += 1
            return True

    def _leave(self) -> None:
        with self._lock:
            self._calls -= 1


class Line:
    """The requests in their order, and what is said about the one that runs.

    ``cancel`` and the end of the pipe stop it; ``hurry`` ends the wait of a view for
    the request that comes after it. A ``hear`` goes to ``hear`` at once, as sound goes on
    while a step is done.
    """

    def __init__(
        self,
        connection,
        stop: threading.Event,
        hurried: threading.Event,
        hear: Callable[[dict[str, Any]], None],
    ) -> None:
        self._connection = connection
        self._stop = stop
        self._hurried = hurried
        self._hear = hear
        self._hurried_up_to = 0
        self._requests: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def next(self) -> dict[str, Any] | None:
        request = self._requests.get()
        if request is not None and self._hurried_up_to < request["id"]:
            self._hurried.clear()
            # one that came between the question and the answer still counts
            if self._hurried_up_to >= request["id"]:
                self._hurried.set()
        return request

    def read(self) -> None:
        try:
            while True:
                for text in self._connection.recv_bytes().splitlines():
                    self._take(json.loads(text))
        except (EOFError, OSError):
            self._stop.set()
            self._hurried.set()
            self._requests.put(None)

    def _take(self, request: dict[str, Any]) -> None:
        match request["op"]:
            case "cancel":
                self._stop.set()
                self._hurried.set()
            case "hurry":
                self._hurried_up_to = request["of"]
                self._hurried.set()
            case "hear":
                self._hear(request)
            case _:
                self._requests.put(request)


def main(session: int, networks: str, code: str) -> None:
    if own_session() != session:
        sys.exit(NOT_THE_SEAT.format(session=session))
    kept = {name: os.environ[name] for name in KEPT if name in os.environ}
    os.environ.clear()
    os.environ.update(kept)
    os.chdir(Path.home())
    api, devices = WindowsApi(), Devices()
    devices.let_windows_come_forward()
    read, cards = WordReader(networks).lines, Placement(api)
    script = partial(run_script, api)

    def make_hand(stop: threading.Event) -> SeatHand:
        eyes, takes = Eyes(devices, read), Takes(of_the_desktop)
        return SeatHand(api, devices, eyes, cards, script, stop, takes)

    Server(name_for(session), code, make_hand, of_the_desktop).run()
