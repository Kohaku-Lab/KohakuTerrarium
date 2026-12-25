"""Read and close the tabs of a window through UI Automation. Importing this works on
every system."""

import ctypes
import re
from ctypes import wintypes

from kohakuterrarium.computer.windows.hand.automation import (
    ANSWER_S,
    KIND,
    NUMBER,
    STRING,
    Automation,
    Element,
    Variant,
)
from kohakuterrarium.computer.windows.hand.desk.documents import Document

# Windows waits two seconds for a button that went away together with its tab.
CLOSE_ANSWER_S = 4.0
_TAB, _BUTTON, _TEXT = 50019, 50000, 50020
_CLASS, _FRAMEWORK = 30012, 30024
# What tabs for documents are made of; others are also the pages of settings.
_WITH_DOCUMENTS = {("XAML", "ListViewItem"), ("XAML", "TabViewItem")}
_BROWSER = "Chrome"
_FILE = re.compile(r"\.\w{1,5}\b")
_INVOKE, _SELECTION = 10000, 10010
# Places in the tables of functions of the interfaces.
_IDENTITY, _PROPERTY, _NAME = 4, 10, 23
_DO, _IS_SELECTED = 3, 6


class WindowTabs(Automation):
    """The tabs for documents in the windows of programs."""

    def read(self, window: int) -> list[Document] | None:
        """The tabs of a window; ``None`` when it does not answer."""
        return self.answer(ANSWER_S, None, self._read, window)

    def close(self, window: int, document: Document) -> bool:
        """Press the button of this very tab; ``False`` when it is not there any more,
        or has no button, as one with unsaved text or behind another has in Notepad."""
        return self.answer(CLOSE_ANSWER_S, False, self._close, window, document)

    def _read(self, window: int) -> list[Document]:
        return [document for document, _ in self._found(window)]

    def _close(self, window: int, document: Document) -> bool:
        for there, buttons in self._found(window):
            if (there.key, there.name) == (document.key, document.name):
                if len(buttons) != 1:
                    return False
                buttons[0].pattern(_INVOKE).call(_DO)
                return True
        return False

    def _found(self, window: int) -> list[tuple[Document, list[Element]]]:
        """The tabs with the buttons in them; none when they are pages of settings."""
        tabs = self._kinds(self._root(window), _TAB)
        found = [
            (
                Document(self._key(tab), self._label(tab), _is_chosen(tab)),
                self._kinds(tab, _BUTTON),
            )
            for tab in tabs
        ]
        for_documents = any(
            buttons
            or _FILE.search(document.name)
            or self._made_of(tab) in _WITH_DOCUMENTS
            for tab, (document, buttons) in zip(tabs, found)
        )
        if not for_documents:
            return []
        # beside those of documents a browser underneath has some for its own parts
        parts = any(buttons for _, buttons in found) and [
            not buttons and self._text(tab, _FRAMEWORK) == _BROWSER
            for tab, (_, buttons) in zip(tabs, found)
        ]
        return [one for at, one in enumerate(found) if not (parts and parts[at])]

    def _label(self, tab: Element) -> str:
        """The text on a tab; its name can also say whether it is saved."""
        texts = self._kinds(tab, _TEXT)
        return self._name(texts[0]) if len(texts) == 1 else self._name(tab)

    def _made_of(self, element: Element) -> tuple[str, str]:
        return self._text(element, _FRAMEWORK), self._text(element, _CLASS)

    def _text(self, element: Element, what: int) -> str:
        said = Variant()
        element.call(_PROPERTY, ctypes.c_int(what), ctypes.pointer(said))
        text = ctypes.wstring_at(said.number) if said.kind == STRING else ""
        self._automatic.VariantClear(ctypes.byref(said))
        return text

    def _kinds(self, element: Element, kind: int) -> list[Element]:
        return self._below(element, KIND, Variant(NUMBER, number=kind))

    def _key(self, element: Element) -> tuple[int, ...]:
        array = ctypes.c_void_p()
        element.call(_IDENTITY, ctypes.pointer(array))
        if not array:
            return ()
        first, last = wintypes.LONG(), wintypes.LONG()
        data = ctypes.POINTER(ctypes.c_int)()
        calls = self._automatic
        calls.SafeArrayGetLBound(array, 1, ctypes.byref(first))
        calls.SafeArrayGetUBound(array, 1, ctypes.byref(last))
        calls.SafeArrayAccessData(array, ctypes.byref(data))
        key = tuple(data[index] for index in range(last.value - first.value + 1))
        calls.SafeArrayUnaccessData(array)
        calls.SafeArrayDestroy(array)
        return key

    def _name(self, element: Element) -> str:
        text = ctypes.c_void_p()
        element.call(_NAME, ctypes.pointer(text))
        if not text:
            return ""
        name = ctypes.wstring_at(text.value)
        self._automatic.SysFreeString(text)
        return name


def _is_chosen(tab: Element) -> bool:
    pattern = tab.pattern(_SELECTION)
    return bool(pattern and pattern.get(_IS_SELECTED, kind=wintypes.BOOL))
