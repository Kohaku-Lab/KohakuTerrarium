"""Open and Save panels, which another program of macOS draws.

Clicks and keys for the program the panel belongs to miss it, so its parts are found and
used through Accessibility.
"""

import time

from kohakuterrarium.computer.macos.hand.system.access import Element, Range

NAMES = frozenset({"open-panel", "save-panel"})
# The button a key stands for: how the window calls it, and its own name, which lies so
# many levels below the window.
_BUTTONS = {
    "escape": ("AXCancelButton", "CancelButton"),
    "return": ("AXDefaultButton", "OKButton"),
}
_NAME_FIELD = "saveAsNameTextField"
_DEEP, _HIGHEST = 3, 20
_PRESSED = frozenset({"AXButton", "AXCheckBox", "AXRadioButton"})
_FIELDS = frozenset({"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"})
# These open a menu, which macOS shows in front of the user.
_WITH_A_MENU = frozenset({"AXPopUpButton", "AXMenuButton"})
_CHOSEN_S = 0.3


def button(panel: Element, key: str) -> Element | None:
    attribute, name = _BUTTONS[key]
    return panel.child(attribute) or panel.named(name, _DEEP)


def press(panel: Element, key: str) -> bool:
    """Press the button ``key`` stands for; ``False`` when it takes no press now."""
    there = button(panel, key)
    if there is None or there.get("AXEnabled") is False:
        return False
    there.press()
    return True


def is_answered_by(key: str) -> bool:
    return key in _BUTTONS


def click(panel: Element, process: int, x: float, y: float, count: int) -> bool:
    """Press, choose or go into what lies at a point of the monitor; whether it did.

    Two clicks on a file or a folder open it, as a person does.
    """
    parts = _above(Element.of(process).at(x, y))
    if any(part.get("AXRole") in _WITH_A_MENU for part in parts):
        return False
    for part in parts:
        if part.get("AXRole") in _PRESSED:
            return part.press()
    if any(_choose(part, above) for part, above in zip(parts, [*parts[1:], panel])):
        if count > 1:
            time.sleep(_CHOSEN_S)
            press(panel, "return")
        return True
    for part in parts:
        if part.get("AXRole") in _FIELDS:
            return part.switch("AXFocused", True)
    return False


def _above(part: Element | None) -> list[Element]:
    """A part and those around it up to the panel; nothing when it is in no panel."""
    found = []
    while part is not None and len(found) < _HIGHEST:
        if part.get("AXIdentifier") in NAMES:
            return found
        found.append(part)
        part = part.child("AXParent")
    return []


def _choose(part: Element, above: Element) -> bool:
    if part.can_set("AXSelected"):
        return part.switch("AXSelected", True)
    if above.can_set("AXSelectedChildren"):
        return above.hold("AXSelectedChildren", part)
    return False


class Field:
    """The field of a panel that is in use: the name of a new file, or the search."""

    def __init__(self, element: Element) -> None:
        self._element = element

    @classmethod
    def of(cls, panel: Element, process: int) -> "Field | None":
        used = Element.of(process).child("AXFocusedUIElement")
        if used is None or used.get("AXRole") not in _FIELDS or not _above(used):
            used = panel.named(_NAME_FIELD, _DEEP)
        return cls(used) if used is not None else None

    @property
    def text(self) -> str:
        return self._element.get("AXValue") or ""

    def with_text(self, text: str) -> str:
        """What it says once ``text`` stands where its mark is."""
        now, mark = self.text, self._element.mark or Range(0, len(self.text))
        # macOS counts in halves of a sign that is written with two of them
        whole = now.encode("utf-16-le")
        before, after = whole[: mark.at * 2], whole[(mark.at + mark.length) * 2 :]
        return (before + text.encode("utf-16-le") + after).decode("utf-16-le")

    def insert(self, text: str) -> bool:
        return self._element.write("AXSelectedText", text)

    def set(self, text: str) -> bool:
        return self._element.write("AXValue", text)
