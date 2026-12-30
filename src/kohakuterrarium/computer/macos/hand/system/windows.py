"""The windows on the monitors, as the window server lists them."""

import ctypes
from collections.abc import Iterable
from ctypes import c_bool, c_int32, c_uint32, c_void_p
from dataclasses import dataclass

from kohakuterrarium.computer.macos.hand.sight import NOWHERE, Box
from kohakuterrarium.computer.macos.hand.system import core

_ALL, _ON_SCREEN, _NO_DESKTOP = 0, 1 << 0, 1 << 4
_EVERY_SPACE = 0x7
# The bar with the menus lies on this layer; windows for work lie on 0.
MENU_BAR_LAYER = 24
MENU_BAR_HEIGHT = 25

_cg = core.library("CoreGraphics")
_list = core.function(_cg, "CGWindowListCopyWindowInfo", c_void_p, c_uint32, c_uint32)
_rect = core.function(
    *(_cg, "CGRectMakeWithDictionaryRepresentation", c_bool),
    *(c_void_p, ctypes.POINTER(core.Rect)),
)
_main_display = core.function(_cg, "CGMainDisplayID", c_uint32)
_bounds = core.function(_cg, "CGDisplayBounds", core.Rect, c_uint32)
_sky = core.library("SkyLight", core.PRIVATE)
_connection = core.function(_sky, "SLSMainConnectionID", c_uint32)
_spaces = core.function(
    _sky, "SLSCopySpacesForWindows", c_void_p, c_uint32, c_int32, c_void_p
)


@dataclass(frozen=True)
class Shown:
    """A window as it lies there, in points; ``owner`` is the name of its program.

    One whose geometry macOS does not tell is listed all the same, with the box
    ``NOWHERE``: it still belongs to somebody, and its program is not without windows.
    """

    id: int
    process: int
    title: str
    box: Box
    layer: int = 0
    owner: str = ""
    seen: bool = True


def on_screen() -> list[Shown]:
    """Those that are to be seen, the front one first."""
    return _listed(_ON_SCREEN | _NO_DESKTOP)


def everywhere() -> list[Shown]:
    """All, also those put away, on another Space, or closed and kept by a program."""
    return _listed(_ALL | _NO_DESKTOP)


def _listed(which: int) -> list[Shown]:
    with core.owned(_list(which, 0)) as found:
        return [_shown(row) for row in core.items_of(found)]


def _shown(row: int) -> Shown:
    def said(key: str):
        return core.value_of(core.entry_of(row, f"kCGWindow{key}"))

    rect = core.Rect()
    if bounds := core.entry_of(row, "kCGWindowBounds"):
        _rect(bounds, ctypes.byref(rect))
    seen = bool(said("IsOnscreen")) and (said("Alpha") or 0) > 0
    return Shown(
        said("Number") or 0,
        said("OwnerPID") or 0,
        said("Name") or "",
        rect.box or NOWHERE,
        said("Layer") or 0,
        said("OwnerName") or "",
        seen,
    )


def on_some_space(windows: Iterable[int]) -> set[int]:
    """Those of ``windows`` that lie on a Space; a window that was closed does not."""
    if _spaces is None or _connection is None:
        return set(windows)
    found = set()
    for window in windows:
        with core.numbers([window]) as one:
            with core.owned(_spaces(_connection(), _EVERY_SPACE, one)) as spaces:
                if core.items_of(spaces):
                    found.add(window)
    return found


def work_area() -> Box:
    """The main monitor below the bar with the menus."""
    monitor = _bounds(_main_display()).box
    if monitor is None:
        raise OSError("macOS does not say how large the main monitor is")
    left, top, width, height = monitor
    bar = next(
        (
            window.box[3]
            for window in on_screen()
            if window.layer == MENU_BAR_LAYER and window.box[:2] == (left, top)
        ),
        MENU_BAR_HEIGHT,
    )
    return left, top + bar, width, height - bar
