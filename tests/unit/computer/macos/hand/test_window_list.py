"""The list of windows as macOS gives it, read through functions in C made of plain values."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
# Three windows, the middle one with the rectangle that is asked for.
LISTED = """
import ctypes, json, sys
from unittest.mock import MagicMock

for name in ("c_void_p", "c_char"):
    there = {"in_dll": classmethod(lambda cls, _library, _name: cls())}
    setattr(ctypes, name, type(name, (getattr(ctypes, name),), there))

def window(number, title, box):
    return {
        "kCGWindowNumber": number, "kCGWindowOwnerPID": 10, "kCGWindowName": title,
        "kCGWindowBounds": box, "kCGWindowLayer": 0, "kCGWindowOwnerName": "Editor",
        "kCGWindowIsOnscreen": True, "kCGWindowAlpha": 1,
    }

odd = [float(part) for part in sys.argv[1:]]
WINDOWS = [
    window(1, "Diary", [0, 25, 900, 700]),
    window(2, "Odd", odd),
    window(3, "Letter", [10.4, 40, 300.6, 200]),
]
held = [None]
KINDS = {str: 1, int: 2, float: 2, bool: 3, list: 4}

def refer(value):
    held.append(value)
    return len(held) - 1

def fill(into, value):
    into._obj.value = value
    return True

def text(reference, into, _room, _coding):
    into.value = held[reference].encode()
    return True

def rectangle(reference, into):
    rect = into._obj
    rect.at.x, rect.at.y, rect.size.width, rect.size.height = held[reference]
    return True

MADE = {
    "CFStringGetTypeID": lambda: 1,
    "CFNumberGetTypeID": lambda: 2,
    "CFBooleanGetTypeID": lambda: 3,
    "CFArrayGetTypeID": lambda: 4,
    "CFGetTypeID": lambda reference: KINDS[type(held[reference])],
    "CFStringCreateWithCString": lambda _, said, _coding: refer(said.decode()),
    "CFStringGetLength": lambda reference: len(held[reference]),
    "CFStringGetCString": text,
    "CFNumberIsFloatType": lambda reference: isinstance(held[reference], float),
    "CFNumberGetValue": lambda reference, _kind, into: fill(into, held[reference]),
    "CFBooleanGetValue": lambda reference: held[reference],
    "CFArrayGetCount": lambda reference: len(held[reference]),
    "CFArrayGetValueAtIndex": lambda reference, at: refer(held[reference][at]),
    "CFDictionaryGetValue": lambda reference, key: refer(held[reference][held[key]]),
    "CGWindowListCopyWindowInfo": lambda _which, _to: refer(WINDOWS),
    "CGRectMakeWithDictionaryRepresentation": rectangle,
}

class Library:
    def __getitem__(self, name):
        return MADE.get(name) or MagicMock()

    def __getattr__(self, name):
        return MagicMock()

ctypes.CDLL = lambda *_args, **_how: Library()
from kohakuterrarium.computer.macos.hand.system.api import MacApi

print(json.dumps([[w.id, w.title, w.box] for w in MacApi().windows()]))
"""


def _list_with(*box: str) -> list:
    said = subprocess.run(
        [sys.executable, "-c", LISTED, *box],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )
    assert said.returncode == 0, said.stderr
    return json.loads(said.stdout)


def test_a_window_without_a_usable_place_leaves_the_others_as_they_are():
    # CGRectNull, CGRectInfinite and a rectangle that is no number
    for box in (
        ("inf", "inf", "0", "0"),
        ("-8.9e307", "-8.9e307", "1.7e308", "1.7e308"),
        ("0", "0", "nan", "300"),
    ):
        first, odd, last = _list_with(*box)
        assert first == [1, "Diary", [0, 25, 900, 700]]
        assert last == [3, "Letter", [10, 40, 301, 200]]
        # It is still known, so that its program does not count as one without windows.
        assert odd == [2, "Odd", [0, 0, 0, 0]]
