"""All the desk asks of macOS, in one object that a test can stand in for."""

import ctypes
from ctypes import c_int, c_void_p

from kohakuterrarium.computer.macos.hand.sight import (
    DIALOG,
    OTHER,
    SHEET,
    UNKNOWN,
    WINDOW,
    Box,
)
from kohakuterrarium.computer.macos.hand.system import (
    core,
    inputs,
    panels,
    pictures,
    processes,
    sound,
)
from kohakuterrarium.computer.macos.hand.system import windows as window_list
from kohakuterrarium.computer.macos.hand.system.access import Element
from kohakuterrarium.computer.macos.hand.system.windows import Shown

_DIALOGS = frozenset({"AXDialog", "AXSystemDialog", "AXFloatingWindow"})
# A dialog and its window in the list may lie this far apart.
_NEAR = 4

_sky = core.library("SkyLight", core.PRIVATE)
_front = core.function(_sky, "_SLPSGetFrontProcess", c_int, c_void_p)
_process_of = core.function(
    core.library("ApplicationServices"), "GetProcessPID", c_int, c_void_p, c_void_p
)


class MacApi:
    """Windows, programs and the hands of the user; ``Shown`` names a window."""

    keys_pressed = staticmethod(inputs.keys_pressed)
    buttons_pressed = staticmethod(inputs.buttons_pressed)
    is_held = staticmethod(inputs.is_held)
    is_switching = staticmethod(inputs.is_switching)
    untouched_s = staticmethod(inputs.untouched_s)
    windows = staticmethod(window_list.on_screen)
    work_area = staticmethod(window_list.work_area)
    path = staticmethod(processes.path)
    app_of = staticmethod(processes.app_of)
    answers_for = staticmethod(processes.answers_for)
    sounding = staticmethod(sound.programs)
    began = staticmethod(processes.began)
    lineage = staticmethod(processes.lineage)
    running = staticmethod(processes.running)
    running_from = staticmethod(processes.running_from)
    session = staticmethod(processes.session)
    worked_s = staticmethod(processes.worked_s)
    end = staticmethod(processes.end)
    ask_to_quit = staticmethod(processes.ask_to_quit)
    default_app = staticmethod(processes.default_app)
    picture = staticmethod(pictures.of_window)

    def ids(self) -> set[int]:
        """Every window there is, also those that a program keeps after closing them."""
        return {window.id for window in window_list.everywhere()}

    def elsewhere(self) -> list[Shown]:
        """Windows for work that are put away or lie on another Space."""
        there = [
            window
            for window in window_list.everywhere()
            if window.layer == 0 and window.title and not window.seen
        ]
        kept = window_list.on_some_space({window.id for window in there})
        return [w for w in there if w.id in kept or self.is_put_away(w)]

    def lookup(self, ids: set[int]) -> list[Shown]:
        """Those of ``ids`` that still are, though none of them has to be in sight."""
        if not ids:
            return []
        there = [window for window in window_list.everywhere() if window.id in ids]
        kept = window_list.on_some_space({w.id for w in there if not w.seen})
        return [w for w in there if w.seen or w.id in kept or self.is_put_away(w)]

    def front(self) -> int:
        """The process of the program in front, or 0."""
        serial, process = (ctypes.c_uint32 * 2)(), c_int()
        if _front is None or _front(ctypes.byref(serial)):
            return 0
        if _process_of(ctypes.byref(serial), ctypes.byref(process)):
            return 0
        return max(0, process.value)

    def main_window(self, process: int) -> int:
        """The window of a program that has its keyboard; 0 when it does not say."""
        app = Element.of(process)
        for attribute in ("AXMainWindow", "AXFocusedWindow"):
            window = app.child(attribute)
            if window is not None and window.window:
                return window.window
        return 0

    def kind(self, window: Shown) -> str:
        """Whether it is a window for itself, a dialog of one, or a menu and the like."""
        known = Element.of(window.process).children("AXWindows")
        if not known:
            return UNKNOWN
        for element in known:
            if element.window == window.id:
                is_dialog = element.get("AXSubrole") in _DIALOGS
                return DIALOG if is_dialog else WINDOW
        return OTHER if _sheet(known, window.box) is None else SHEET

    def is_put_away(self, window: Shown) -> bool:
        element = self._element(window)
        return bool(element is not None and element.get("AXMinimized"))

    def bring_back(self, window: Shown) -> bool:
        """Take a window out of the Dock."""
        element = self._element(window)
        return element is not None and element.switch("AXMinimized", False)

    def put(self, window: Shown, box: Box) -> bool:
        element = self._element(window)
        return element is not None and element.put(box)

    def ask_to_close(self, window: Shown) -> bool:
        """Press its red button; one with unsaved work asks the user about it."""
        element = self._element(window)
        button = element.child("AXCloseButton") if element is not None else None
        return button is not None and button.press()

    def press_in_panel(self, window: Shown, key: str) -> bool | None:
        """Press the button ``key`` stands for in an Open or Save panel.

        ``None`` for any other window or key, ``False`` when it cannot be pressed now.
        """
        if not panels.is_answered_by(key):
            return None
        element = self._element(window)
        if element is None or element.get("AXIdentifier") not in panels.NAMES:
            return None
        return panels.press(element, key)

    def click_in_panel(self, window: Shown, x: float, y: float, count: int) -> bool:
        """Click at a point of the monitor in an Open or Save panel; whether it did."""
        panel = self._panel(window)
        return panel is not None and panels.click(panel, window.process, x, y, count)

    def field_in_panel(self, window: Shown) -> panels.Field | None:
        """The field of an Open or Save panel that takes text."""
        panel = self._panel(window)
        return panels.Field.of(panel, window.process) if panel is not None else None

    def takes_text(self, process: int) -> bool:
        """Whether the field in use can be given text as a whole, without keys."""
        field = Element.of(process).child("AXFocusedUIElement")
        return field is not None and field.can_set("AXSelectedText")

    def _panel(self, window: Shown) -> Element | None:
        """An Open or Save panel, one for itself or one that hangs on a window."""
        known = Element.of(window.process).children("AXWindows")
        found = next((one for one in known if one.window == window.id), None)
        if found is None:
            found = _sheet(known, window.box)
        is_panel = found is not None and found.get("AXIdentifier") in panels.NAMES
        return found if is_panel else None

    def _element(self, window: Shown) -> Element | None:
        for element in Element.of(window.process).children("AXWindows"):
            if element.window == window.id:
                return element
        return None


def _sheet(known: list[Element], box: Box) -> Element | None:
    """The sheet of one of these windows that lies there."""
    for element in known:
        for part in element.children("AXChildren"):
            if part.get("AXRole") == "AXSheet" and _lies_as(part.box, box):
                return part
    return None


def _lies_as(one: Box | None, other: Box) -> bool:
    return one is not None and all(abs(a - b) <= _NEAR for a, b in zip(one, other))
