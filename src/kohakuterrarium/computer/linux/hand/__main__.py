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
from kohakuterrarium.computer.linux.hand.scripts import run_script

CLICK_MS = 30.0
SETTLE_S = 0.05
SCRIPT_S = 60.0
# Meant for this process alone, not for what a script starts.
OURS = ("PYTHONPATH", "KT_READER", "KT_CODE", "KT_PYTHON")


class Hand:
    """One screen; ``answer`` does what one request asks for."""

    def __init__(self, stop: threading.Event) -> None:
        self._display = display.Display()
        self._stop = stop
        self.eyes = Eyes(self._display)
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
                return _bytes(self.eyes.view(request.get("fresh", False)))
            case "windows":
                return {"windows": self.eyes.windows()}
            case "words":
                return {"words": self.eyes.words(_region(request))}
            case "exists":
                return {"exists": Path(request["path"]).expanduser().exists()}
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
                seconds = step.get("timeout", SCRIPT_S)
                windows = self.eyes.programs
                said = run_script(language, step["code"], seconds, self._stop, windows)
                if said["exit"] is None:
                    hands.let_all_go()
                return said
            case other:
                raise HandError(f"this screen has no step {other!r}")
        return None

    def _go_on(self) -> None:
        if self._stop.is_set():
            raise HandError("stopped")

    def _go_to(self, step: dict[str, Any]) -> None:
        if "x" in step:
            self.hands.move(step["x"], step["y"])
            time.sleep(SETTLE_S)


def _region(request: dict[str, Any]) -> tuple[int, int, int, int] | None:
    region = request.get("region")
    return tuple(region) if region else None


def _bytes(data: bytes | None) -> dict[str, Any]:
    return {"data": base64.b64encode(data).decode("ascii") if data else None}


def _read(requests: queue.Queue, stop: threading.Event) -> None:
    """Queue the requests; ``cancel`` and the end of the input stop the running one."""
    for line in sys.stdin:
        request = json.loads(line)
        if request["op"] == "cancel":
            stop.set()
        else:
            requests.put(request)
    stop.set()
    requests.put(None)


def main() -> None:
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    # nothing else may write between the answers
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    for name in OURS:
        os.environ.pop(name, None)
    stop, requests = threading.Event(), queue.Queue()
    hand = Hand(stop)
    threading.Thread(target=_read, args=(requests, stop), daemon=True).start()
    try:
        while (request := requests.get()) is not None:
            if request["op"] == "ready":
                stop.clear()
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
