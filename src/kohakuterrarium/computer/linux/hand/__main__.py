"""Answer requests from stdin until it closes: ``python3 -m …computer.linux.hand``."""

import base64
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Any

from Xlib import display

from kohakuterrarium.computer.linux.hand import keys
from kohakuterrarium.computer.linux.hand.eyes import Eyes
from kohakuterrarium.computer.linux.hand.hands import HandError, Hands
from kohakuterrarium.computer.linux.hand.opening import (
    look_in_more_folders,
    open_thing,
)
from kohakuterrarium.computer.linux.hand.scripts import run_script
from kohakuterrarium.computer.shared.files import is_there
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY

CLICK_MS = 30.0
SETTLE_S = 0.05
# Meant for this process alone, not for what a script starts.
OURS = ("PYTHONPATH", "KT_READER", "KT_CODE", "KT_PYTHON")


class Hand:
    """One screen; ``answer`` does what one request asks for."""

    def __init__(self, line: "Line") -> None:
        self._display = display.Display()
        self._stop = stop = line.stop
        self.eyes = Eyes(self._display, line.woken, line.hurried)
        self.hands = Hands(self._display, stop)

    def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        match request["op"]:
            case "ready":
                return {}
            case "size":
                width, height = self.eyes.size
                return {"width": width, "height": height}
            case "picture":
                region = _region(request)
                return _bytes(self.eyes.png(region, request.get("pointer", True)))
            case "view":
                fit, wait = request.get("fit"), request.get("wait", 0.0)
                quality = request.get("quality", VIEW_QUALITY)
                view = self.eyes.view(request.get("fresh", False), fit, quality, wait)
                return {**_bytes(view), "waited": True}
            case "windows":
                return {"windows": self.eyes.windows()}
            case "words":
                return {"words": self.eyes.words(_region(request))}
            case "exists":
                path = Path(request["path"]).expanduser()
                return {"exists": is_there(path, request.get("text", ""))}
            case "let_go":
                self.hands.let_go()
                return {}
            case "step":
                return {"note": self.step(request["step"])}
        raise HandError(f"unknown request {request['op']!r}")

    def step(self, step: dict[str, Any]) -> dict[str, Any] | None:
        hands = self.hands
        held = keys.split(step.get("with", ""))
        button = step.get("button", "left")
        match step["do"]:
            case "move" if "path" in step:
                hands.glide([hands.position(), *step["path"]], step.get("ms", 300))
            case "move":
                hands.move(step["x"], step["y"])
            case "click":
                self._go_to(step)
                hands.keys_down(held)
                for _ in range(step.get("count", 1)):
                    hands.button_down(button)
                    time.sleep(max(CLICK_MS, step.get("ms", 0)) / 1000)
                    hands.button_up(button)
                    time.sleep(SETTLE_S)
                hands.keys_up(held)
            case "down":
                self._go_to(step)
                hands.button_down(button)
            case "up":
                self._go_to(step)
                hands.button_up(button)
            case "drag":
                hands.move(*step["path"][0])
                time.sleep(SETTLE_S)
                hands.keys_down(held)
                hands.button_down(button)
                time.sleep(SETTLE_S)
                hands.glide(step["path"], step.get("ms", 500))
                time.sleep(SETTLE_S)
                hands.button_up(button)
                hands.keys_up(held)
            case "scroll":
                self._go_to(step)
                hands.keys_down(held)
                hands.turn_wheel(step.get("dx", 0), step.get("dy", 0))
                hands.keys_up(held)
            case "key":
                combo = keys.split(step["keys"])
                for _ in range(step.get("count", 1)):
                    self._go_on()
                    hands.keys_down(combo)
                    time.sleep(max(CLICK_MS, step.get("ms", 0)) / 1000)
                    hands.keys_up(combo)
            case "keys_down":
                hands.keys_down(keys.split(step["keys"]))
            case "keys_up":
                hands.keys_up(keys.split(step["keys"]))
            case "type":
                hands.type_text(step["text"], step.get("ms", 8))
            case "run":
                language = step.get("language", "bash")
                seconds, windows = step["timeout"], self.eyes.programs
                said = run_script(language, step["code"], seconds, self._stop, windows)
                if said["exit"] is None and not said["waits"]:
                    hands.let_all_go()
                return said
            case "open":
                return open_thing(step, self._titled, self._stop)
            case other:
                raise HandError(f"this screen has no step {other!r}")
        return None

    def _titled(self) -> dict[str, str]:
        listed = self.eyes.windows()
        return {window["id"]: window["title"] for window in listed if window["title"]}

    def _go_on(self) -> None:
        if self._stop.is_set():
            raise HandError("stopped")

    def _go_to(self, step: dict[str, Any]) -> None:
        if "x" in step and self.hands.position() != (
            round(step["x"]),
            round(step["y"]),
        ):
            self.hands.move(step["x"], step["y"])
            time.sleep(SETTLE_S)


def _region(request: dict[str, Any]) -> tuple[int, int, int, int] | None:
    region = request.get("region")
    return tuple(region) if region else None


def _bytes(data: bytes | None) -> dict[str, Any]:
    return {"data": base64.b64encode(data).decode("ascii") if data else None}


class Line:
    """The requests in their order, and what is said about the one that runs.

    ``cancel`` and the end of the input stop it. ``hurry`` ends the wait of a view for
    the request that comes after it. ``woken`` can be read whenever something arrived.
    """

    def __init__(self) -> None:
        self.stop = threading.Event()
        self.woken, self._bell = os.pipe()
        self._requests: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self._running = self._hurried = 0

    def next(self) -> dict[str, Any] | None:
        request = self._requests.get()
        self._running = request["id"] if request is not None else 0
        return request

    def hurried(self) -> bool:
        return (
            self._hurried >= self._running
            or self.stop.is_set()
            or not self._requests.empty()
        )

    def read(self) -> None:
        for line in sys.stdin:
            request = json.loads(line)
            match request["op"]:
                case "cancel":
                    self.stop.set()
                case "hurry":
                    self._hurried = request["of"]
                case _:
                    self._requests.put(request)
            os.write(self._bell, b".")
        self.stop.set()
        self._requests.put(None)
        os.write(self._bell, b".")


def main() -> None:
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    # nothing else may write between the answers
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    for name in OURS:
        os.environ.pop(name, None)
    look_in_more_folders()
    line = Line()
    hand = Hand(line)
    threading.Thread(target=line.read, daemon=True).start()
    try:
        while (request := line.next()) is not None:
            if request["op"] == "ready":
                line.stop.clear()
            try:
                answer = {"id": request["id"], **hand.answer(request)}
            except HandError as exc:
                answer = {"id": request["id"], "error": str(exc)}
            except Exception as exc:
                answer = {
                    "id": request["id"],
                    "error": f"{type(exc).__name__}: {exc}",
                }
            answers.write(json.dumps(answer) + "\n")
            answers.flush()
    finally:
        hand.hands.let_go()


if __name__ == "__main__":
    main()
