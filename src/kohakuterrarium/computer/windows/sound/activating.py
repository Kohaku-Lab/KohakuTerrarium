"""Asks Windows for the sound of one program. Importing this works on every system."""

import ctypes
import threading
from ctypes import wintypes
from uuid import UUID

from kohakuterrarium.computer.sound.takes import SoundError
from kohakuterrarium.computer.windows.hand.automation import Element

_DEVICE = "VAD\\Process_Loopback"
_IUNKNOWN = "00000000-0000-0000-c000-000000000046"
_IANYWHERE = "94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90"
_IDONE = "41d949ab-9862-444a-80f6-c261334da5eb"
_BLOB, _WITH_ITS_CHILDREN, _OF_PROGRAM = 65, 0, 1
_RESULT = 3
_OK, _NOT_THAT = 0, -2147467262
_WAIT_S = 5.0
OLDER = "this Windows cannot record single programs; Windows 10 of 2020 is the first"


class _Wanted(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_int),
        ("process", wintypes.DWORD),
        ("mode", ctypes.c_int),
    ]


class _Value(ctypes.Structure):
    """A PROPVARIANT that holds bytes."""

    _fields_ = [
        ("kind", ctypes.c_ushort),
        ("rest", ctypes.c_ushort * 3),
        ("size", wintypes.ULONG),
        ("data", ctypes.c_void_p),
    ]


class _Done:
    """The object that Windows calls once it has an answer, from any thread."""

    def __init__(self) -> None:
        self.called = threading.Event()
        pointer, factory = ctypes.c_void_p, getattr(ctypes, "WINFUNCTYPE")
        ask = factory(ctypes.c_long, pointer, pointer, ctypes.POINTER(pointer))
        count = factory(ctypes.c_ulong, pointer)
        told = factory(ctypes.c_long, pointer, pointer)
        self._functions = (
            *(ask(self._ask), count(lambda _: 2), count(lambda _: 1)),
            told(self._told),
        )
        self._table = (pointer * len(self._functions))(
            *(ctypes.cast(one, pointer).value for one in self._functions)
        )
        self._object = pointer(ctypes.addressof(self._table))
        self.pointer = pointer(ctypes.addressof(self._object))
        self._known = {UUID(one).bytes_le for one in (_IUNKNOWN, _IANYWHERE, _IDONE)}

    def _ask(self, this: int, interface: int, answer) -> int:
        knows = ctypes.string_at(interface, 16) in self._known
        answer[0] = this if knows else None
        return _OK if knows else _NOT_THAT

    def _told(self, _this: int, _operation: int) -> int:
        self.called.set()
        return _OK


# Windows may still hold one after its answer, so none is ever thrown away.
_KEPT: list[_Done] = []


def client_of_program(process: int, interface: str) -> Element:
    """The sound of ``process`` with all below it, as Windows gives that of a device."""
    wanted = _Wanted(_OF_PROGRAM, process, _WITH_ITS_CHILDREN)
    size, place = ctypes.sizeof(wanted), ctypes.addressof(wanted)
    value, done = _Value(kind=_BLOB, size=size, data=place), _Done()
    _KEPT.append(done)
    operation = ctypes.c_void_p()
    try:
        ctypes.OleDLL("mmdevapi").ActivateAudioInterfaceAsync(
            *(ctypes.c_wchar_p(_DEVICE), UUID(interface).bytes_le),
            *(ctypes.byref(value), done.pointer, ctypes.byref(operation)),
        )
    except (OSError, AttributeError):
        raise SoundError(OLDER) from None
    asked = Element(operation)
    if not done.called.wait(_WAIT_S):
        raise SoundError("Windows did not answer when asked for the sound")
    result, client = ctypes.c_long(), ctypes.c_void_p()
    asked.call(_RESULT, ctypes.pointer(result), ctypes.pointer(client))
    if result.value < 0:
        raise SoundError(OLDER)
    return Element(client)
