"""Choose from the menu bar of a program by telling it the command behind an entry.

A menu that opens closes again at once when its program is not in front.
"""

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import Protocol

from kohakuterrarium.computer.windows.hand.keys import split_keys

BETWEEN = ">"
SHOWN = 40
_COMMAND, _ABOUT_TO_OPEN = 0x111, 0x117
_BY_PLACE, _GREY, _NOT_THERE = 0x400, 0x3, 0xFFFFFFFF
_IF_NOT_HUNG, _ANSWER_MS = 0x2, 300
_LONGEST, _DEEPEST = 200, 5


class MenuError(Exception):
    """An entry that cannot be chosen; the text says why."""


@dataclass(frozen=True)
class Entry:
    """One entry of a menu with those it opens; ``shortcut`` as the program writes it."""

    name: str
    shortcut: str = ""
    command: int = 0
    usable: bool = True
    opens: tuple["Entry", ...] = ()


class MenuCalls(Protocol):
    """What Windows tells of menu bars."""

    def entries(self, window: int) -> tuple[Entry, ...]:
        """The menu bar; empty when the program has none or draws it by itself."""

    def send(self, window: int, command: int) -> None: ...


class Menus:
    """The menu bars of the programs."""

    def __init__(self, calls: MenuCalls) -> None:
        self._calls = calls

    def choose(self, window: int, path: str) -> None:
        """Choose ``File > Save``; raises ``MenuError``."""
        there = self._calls.entries(window)
        if not there:
            raise MenuError(
                "this program draws its menu by itself, if it has one; click on it and then "
                "on the entry, or press the shortcut of the entry"
            )
        above, found = "the menu bar", None
        for name in (part.strip() for part in path.split(BETWEEN)):
            found = next((e for e in there if _same(e.name, name)), None)
            if found is None:
                raise MenuError(f"{above} has no {name!r}; it has {_listed(there)}")
            there, above = found.opens, repr(found.name)
        if found.opens:
            raise MenuError(f"{above} opens a menu with {_listed(there)}")
        if not found.usable:
            raise MenuError(f"{found.name!r} is grey now")
        self._calls.send(window, found.command)

    def press(self, window: int, held: list[str], key: str) -> bool:
        """Do what a shortcut stands for; ``False`` when no usable entry names it."""
        for entry in _all(self._calls.entries(window)):
            if entry.shortcut and entry.usable:
                has, pressed = split_keys(entry.shortcut)
                if pressed == key and set(has) == set(held):
                    self._calls.send(window, entry.command)
                    return True
        return False


class WindowsMenus:
    """The menu bars Windows itself keeps for the programs."""

    def __init__(self) -> None:
        user = self._user = ctypes.WinDLL("user32")
        user.GetMenu.restype = user.GetSubMenu.restype = wintypes.HMENU
        user.GetMenu.argtypes = [wintypes.HWND]
        user.GetSubMenu.argtypes = [wintypes.HMENU, ctypes.c_int]
        user.GetMenuItemCount.argtypes = [wintypes.HMENU]
        user.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
        user.GetMenuItemID.restype = wintypes.UINT
        user.GetMenuState.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
        user.GetMenuState.restype = wintypes.UINT
        user.GetMenuStringW.argtypes = [
            *(wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR),
            *(ctypes.c_int, wintypes.UINT),
        ]
        message = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user.PostMessageW.argtypes = message
        user.SendMessageTimeoutW.argtypes = [
            *(*message, wintypes.UINT, wintypes.UINT),
            ctypes.c_void_p,
        ]

    def entries(self, window: int) -> tuple[Entry, ...]:
        menu = self._user.GetMenu(window)
        return self._read(window, menu, _DEEPEST) if menu else ()

    def send(self, window: int, command: int) -> None:
        self._user.PostMessageW(window, _COMMAND, command, 0)

    def _read(self, window: int, menu: int, deeper: int) -> tuple[Entry, ...]:
        read = []
        for place in range(max(0, self._user.GetMenuItemCount(menu))):
            text = ctypes.create_unicode_buffer(_LONGEST)
            self._user.GetMenuStringW(menu, place, text, _LONGEST, _BY_PLACE)
            name, _, shortcut = text.value.partition("\t")
            if not name:
                continue
            opens, below = (), self._user.GetSubMenu(menu, place)
            if below and deeper:
                # a program makes entries grey or not when their menu is about to open
                self._user.SendMessageTimeoutW(
                    *(window, _ABOUT_TO_OPEN, below, place),
                    *(_IF_NOT_HUNG, _ANSWER_MS, None),
                )
                opens = self._read(window, below, deeper - 1)
            state = self._user.GetMenuState(menu, place, _BY_PLACE)
            usable = state != _NOT_THERE and not state & _GREY
            command = 0 if below else self._user.GetMenuItemID(menu, place)
            read.append(Entry(_plain(name), shortcut, command, usable, opens))
        return tuple(read)


def _all(entries: tuple[Entry, ...]) -> list[Entry]:
    """The entries that do something, those in menus of menus too."""
    return [
        entry for one in entries for entry in (_all(one.opens) if one.opens else [one])
    ]


def _plain(name: str) -> str:
    """Without the ``&`` before the letter that chooses an entry."""
    return name.replace("&&", "\0").replace("&", "").replace("\0", "&").strip()


def _same(one: str, other: str) -> bool:
    return _bare(one) == _bare(other)


def _bare(name: str) -> str:
    return name.lower().replace("…", "...").removesuffix("...").strip()


def _listed(entries: tuple[Entry, ...]) -> str:
    names = [entry.name for entry in entries]
    more = len(names) - SHOWN
    return ", ".join(names[:SHOWN]) + (f" and {more} more" if more > 0 else "")
