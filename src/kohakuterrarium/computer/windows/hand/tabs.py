"""Read and close the tabs of a window through UI Automation, which every program with
tabs of its own answers for a screen reader. Importing this works on every system."""

import ctypes
import re
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooSlow
from ctypes import wintypes
from typing import Any
from uuid import UUID

from kohakuterrarium.computer.windows.hand.documents import Document

ANSWER_S = 1.5
# Windows waits two seconds for a button that went away together with its tab.
CLOSE_ANSWER_S = 4.0
_SERVER, _MANY_THREADS = 0x1, 0x0
_AUTOMATION = "ff48dba4-60ef-4201-aa87-54103eef594e"
_IUIAUTOMATION = "30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"
_BELOW = 4
_KIND, _TAB, _BUTTON, _TEXT = 30003, 50019, 50000, 50020
_CLASS, _FRAMEWORK = 30012, 30024
# What tabs for documents are made of; others are also the pages of settings.
_WITH_DOCUMENTS = {("XAML", "ListViewItem"), ("XAML", "TabViewItem")}
_BROWSER = "Chrome"
_FILE = re.compile(r"\.\w{1,5}\b")
_INVOKE, _SELECTION = 10000, 10010
_NUMBER, _STRING = 3, 8
# Places in the tables of functions of the interfaces.
_RELEASE = 2
_FROM_WINDOW, _CONDITION = 6, 23
_IDENTITY, _FIND_ALL, _PROPERTY, _PATTERN, _NAME = 4, 6, 10, 16, 23
_COUNT, _ITEM = 3, 4
_DO, _IS_SELECTED = 3, 6


class _Variant(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_ushort),
        ("rest", ctypes.c_ushort * 3),
        ("number", ctypes.c_longlong),
        ("more", ctypes.c_void_p),
    ]


class _Object:
    """A COM object that is released together with this."""

    def __init__(self, pointer: ctypes.c_void_p) -> None:
        self._pointer = pointer

    def __bool__(self) -> bool:
        return bool(self._pointer)

    def __del__(self) -> None:
        if self._pointer:
            self._function(_RELEASE, ctypes.c_ulong)(self._pointer)

    def _function(self, place: int, result, *kinds):
        table = ctypes.cast(self._pointer, ctypes.POINTER(ctypes.c_void_p))[0]
        address = ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[place]
        return ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *kinds)(address)

    def call(self, place: int, *values) -> None:
        """Call a function with values that have a ctypes kind; raises ``OSError``."""
        kinds = [type(value) for value in values]
        self._function(place, ctypes.HRESULT, *kinds)(self._pointer, *values)

    def get(self, place: int, *values, kind=ctypes.c_void_p):
        """Call one that writes its answer into its last argument."""
        answer = kind()
        self.call(place, *values, ctypes.pointer(answer))
        return _Object(answer) if kind is ctypes.c_void_p else answer.value


class WindowTabs:
    """The tabs for documents in the windows of programs.

    All calls run in one thread, and a program that does not answer is given up.
    """

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(1, initializer=self._start)
        self._running: Future | None = None
        self._one_at_a_time = threading.Lock()
        self._automation = _Object(ctypes.c_void_p())

    def read(self, window: int) -> list[Document] | None:
        """The tabs of a window; ``None`` when it does not answer."""
        return self._answer(ANSWER_S, None, self._read, window)

    def close(self, window: int, document: Document) -> bool:
        """Press the button of this very tab; ``False`` when it is not there any more,
        or has no button, as one with unsaved text or behind another has in Notepad."""
        return self._answer(CLOSE_ANSWER_S, False, self._close, window, document)

    def _answer(
        self, limit: float, otherwise: Any, ask: Callable[..., Any], *values: Any
    ) -> Any:
        """What ``ask`` returns; ``otherwise`` when a program keeps the thread waiting."""
        with self._one_at_a_time:
            if self._running is not None and not self._running.done():
                return otherwise
            self._running = self._worker.submit(ask, *values)
            try:
                return self._running.result(limit)
            except (OSError, TooSlow):
                return otherwise

    def _start(self) -> None:
        self._ole = ctypes.OleDLL("ole32")
        self._automatic = ctypes.WinDLL("oleaut32")
        self._ole.CoInitializeEx(None, _MANY_THREADS)
        made = ctypes.c_void_p()
        self._ole.CoCreateInstance(
            *(UUID(_AUTOMATION).bytes_le, None, _SERVER),
            *(UUID(_IUIAUTOMATION).bytes_le, ctypes.byref(made)),
        )
        self._automation = _Object(made)

    def _read(self, window: int) -> list[Document]:
        return [document for document, _ in self._found(window)]

    def _close(self, window: int, document: Document) -> bool:
        for there, buttons in self._found(window):
            if (there.key, there.name) == (document.key, document.name):
                if len(buttons) != 1:
                    return False
                buttons[0].get(_PATTERN, ctypes.c_int(_INVOKE)).call(_DO)
                return True
        return False

    def _found(self, window: int) -> list[tuple[Document, list[_Object]]]:
        """The tabs with the buttons in them; none when they are pages of settings."""
        root = self._automation.get(_FROM_WINDOW, wintypes.HWND(window))
        tabs = self._below(root, _TAB)
        found = [
            (
                Document(self._key(tab), self._label(tab), _is_chosen(tab)),
                self._below(tab, _BUTTON),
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

    def _label(self, tab: _Object) -> str:
        """The text on a tab; its name can also say whether it is saved."""
        texts = self._below(tab, _TEXT)
        return self._name(texts[0]) if len(texts) == 1 else self._name(tab)

    def _made_of(self, element: _Object) -> tuple[str, str]:
        return self._text(element, _FRAMEWORK), self._text(element, _CLASS)

    def _text(self, element: _Object, what: int) -> str:
        said = _Variant()
        element.call(_PROPERTY, ctypes.c_int(what), ctypes.pointer(said))
        text = ctypes.wstring_at(said.number) if said.kind == _STRING else ""
        self._automatic.VariantClear(ctypes.byref(said))
        return text

    def _below(self, element: _Object, kind: int) -> list[_Object]:
        wanted = _Variant(_NUMBER, number=kind)
        condition = self._automation.get(_CONDITION, ctypes.c_int(_KIND), wanted)
        pointer = ctypes.c_void_p(condition._pointer.value)
        found = element.get(_FIND_ALL, ctypes.c_int(_BELOW), pointer)
        if not found:
            return []
        count = found.get(_COUNT, kind=ctypes.c_int)
        return [found.get(_ITEM, ctypes.c_int(index)) for index in range(count)]

    def _key(self, element: _Object) -> tuple[int, ...]:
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

    def _name(self, element: _Object) -> str:
        text = ctypes.c_void_p()
        element.call(_NAME, ctypes.pointer(text))
        if not text:
            return ""
        name = ctypes.wstring_at(text.value)
        self._automatic.SysFreeString(text)
        return name


def _is_chosen(tab: _Object) -> bool:
    pattern = tab.get(_PATTERN, ctypes.c_int(_SELECTION))
    return bool(pattern and pattern.get(_IS_SELECTED, kind=wintypes.BOOL))
