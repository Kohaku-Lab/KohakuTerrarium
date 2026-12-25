"""What a person sees come and go on the Mac while something else is done."""

import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.computer.macos.hand.system import processes, windows
from kohakuterrarium.computer.macos.hand.system.access import Element

DOCK = "/System/Library/CoreServices/Dock.app"
LOOK_S = 0.03
_APP = re.compile(
    r'^\s*\d+\)\s+"(?P<name>[^"]*)"\s+(?P<asn>ASN:\S+?):.*?'
    r'bundleID=(?P<bundle>\S+).*?pid = (?P<pid>\d+)[^"]*type="(?P<type>[^"]*)"',
    re.MULTILINE | re.DOTALL,
)


@dataclass(frozen=True)
class App:
    """A program as the system lists it; one of ``type`` Foreground is in the Dock."""

    asn: str
    pid: int
    name: str
    bundle: str
    type: str


def told_of_apps() -> str:
    return _asked("list")


def apps() -> list[App]:
    return [
        App(m["asn"], int(m["pid"]), m["name"], m["bundle"].strip('"'), m["type"])
        for m in _APP.finditer(told_of_apps())
    ]


def front() -> str:
    """The name of the program in front."""
    asn = _asked("front").strip()
    return next((one.name for one in apps() if asn and one.asn in asn), asn)


def _asked(*words: str) -> str:
    return subprocess.run(
        ["/usr/bin/lsappinfo", *words], capture_output=True, text=True, timeout=10
    ).stdout


def in_dock() -> list[str]:
    """What the Dock holds: programs, and windows that are put away."""
    items = []
    for dock in processes.running_from(DOCK):
        for part in Element.of(dock).children("AXChildren"):
            for item in part.children("AXChildren"):
                kind = str(item.get("AXSubrole") or "")
                runs = " (runs)" if item.get("AXIsApplicationRunning") else ""
                items.append(f"{item.get('AXTitle')} [{kind[2:-8]}]{runs}")
    return items


@dataclass
class _Seen:
    first: float
    last: float


@dataclass
class Watch:
    """Looks many times a second from ``with`` to its end; ``found`` says what was new."""

    found: dict[str, Any] = field(default_factory=dict)

    def __enter__(self) -> "Watch":
        self._over = threading.Event()
        self._began = time.monotonic()
        self._looks = {"windows": 0, "apps": 0, "dock": 0}
        self._news: dict[str, dict[Any, _Seen]] = {name: {} for name in self._looks}
        self._front: list[tuple[float, str]] = []
        self._faults: list[str] = []
        self._before = {
            "windows": self._windows(),
            "apps": self._apps(),
            "dock": self._dock(),
        }
        looks = {"windows": self._windows, "apps": self._apps, "dock": self._dock}
        self._threads = [
            threading.Thread(target=self._look, args=each, daemon=True)
            for each in looks.items()
        ]
        for thread in self._threads:
            thread.start()
        return self

    def __exit__(self, *_fault) -> None:
        self._over.set()
        for thread in self._threads:
            thread.join(15)
        self.found |= {
            name: [
                f"{what}, from {seen.first:.2f} s to {seen.last:.2f} s"
                for what, seen in news.items()
            ]
            for name, news in self._news.items()
        }
        self.found["front"] = [f"{at:.2f} s: {name}" for at, name in self._front]
        self.found["looks"] = self._looks
        if self._faults:
            self.found["faults"] = sorted(set(self._faults))

    @property
    def took_front(self) -> bool:
        return len({name for _, name in self._front}) > 1

    def _look(self, what: str, look) -> None:
        while not self._over.is_set():
            at = time.monotonic() - self._began
            try:
                there = look()
            except Exception as fault:
                self._faults.append(f"{what}: {fault!r}")
                self._over.wait(0.5)
                continue
            self._looks[what] += 1
            for one in there - self._before[what]:
                seen = self._news[what].setdefault(one, _Seen(at, at))
                seen.last = at
            self._over.wait(LOOK_S)

    def _windows(self) -> set:
        there = (w for w in windows.on_screen() if w.box[2] > 1 and w.box[3] > 1)
        return {(w.owner, w.process, w.id, w.layer, w.box) for w in there}

    def _apps(self) -> set:
        there = apps()
        asn = _asked("front").strip()
        name = next((one.name for one in there if asn and one.asn in asn), asn)
        if not self._front or self._front[-1][1] != name:
            self._front.append((time.monotonic() - self._began, name))
        return {(one.name, one.pid, one.bundle, one.type) for one in there}

    def _dock(self) -> set:
        counted: dict[str, int] = {}
        for item in in_dock():
            counted[item] = counted.get(item, 0) + 1
        return set(counted.items())
