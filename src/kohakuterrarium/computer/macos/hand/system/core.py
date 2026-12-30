"""Values of CoreFoundation as Python has them, and messages to objects of Cocoa."""

import ctypes
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import c_bool, c_char_p, c_double, c_int32, c_int64, c_long, c_void_p
from typing import Any

from kohakuterrarium.computer.macos.hand.sight import Box, box_of

FRAMEWORKS = "/System/Library/Frameworks/{0}.framework/{0}"
PRIVATE = "/System/Library/PrivateFrameworks/{0}.framework/{0}"
_UTF8 = 0x08000100
_SINT64, _DOUBLE = 4, 13
_LONGEST = 1 << 20


def library(name: str, where: str = FRAMEWORKS) -> ctypes.CDLL:
    return ctypes.CDLL(where.format(name))


def function(library: ctypes.CDLL, name: str, result: Any, *arguments: Any) -> Any:
    """A function of ``library`` with its types; ``None`` where this macOS lacks it."""
    try:
        found = library[name]
    except AttributeError:
        return None
    found.restype, found.argtypes = result, list(arguments)
    return found


class Point(ctypes.Structure):
    _fields_ = [("x", c_double), ("y", c_double)]


class Size(ctypes.Structure):
    _fields_ = [("width", c_double), ("height", c_double)]


class Rect(ctypes.Structure):
    _fields_ = [("at", Point), ("size", Size)]

    @property
    def box(self) -> Box | None:
        """In whole points; ``None`` when it is no place on a monitor."""
        return box_of(self.at.x, self.at.y, self.size.width, self.size.height)


_cf = library("CoreFoundation")
release = function(_cf, "CFRelease", None, c_void_p)
retain = function(_cf, "CFRetain", c_void_p, c_void_p)
_type_of = function(_cf, "CFGetTypeID", c_long, c_void_p)
_string = function(
    _cf, "CFStringCreateWithCString", c_void_p, c_void_p, c_char_p, ctypes.c_uint32
)
_length = function(_cf, "CFStringGetLength", c_long, c_void_p)
_text = function(
    *(_cf, "CFStringGetCString", c_bool),
    *(c_void_p, c_char_p, c_long, ctypes.c_uint32),
)
_number = function(_cf, "CFNumberGetValue", c_bool, c_void_p, c_long, c_void_p)
_is_float = function(_cf, "CFNumberIsFloatType", c_bool, c_void_p)
_truth = function(_cf, "CFBooleanGetValue", c_bool, c_void_p)
_count = function(_cf, "CFArrayGetCount", c_long, c_void_p)
_item = function(_cf, "CFArrayGetValueAtIndex", c_void_p, c_void_p, c_long)
_entry = function(_cf, "CFDictionaryGetValue", c_void_p, c_void_p, c_void_p)
_make_number = function(
    _cf, "CFNumberCreate", c_void_p, c_void_p, c_long, ctypes.c_void_p
)
_make_array = function(
    *(_cf, "CFArrayCreate", c_void_p),
    *(c_void_p, ctypes.POINTER(c_void_p), c_long, c_void_p),
)
_make_dictionary = function(
    *(_cf, "CFDictionaryCreate", c_void_p),
    *(c_void_p, ctypes.POINTER(c_void_p), ctypes.POINTER(c_void_p)),
    *(c_long, c_void_p, c_void_p),
)
_run = function(_cf, "CFRunLoopRunInMode", c_int32, c_void_p, c_double, c_bool)
_url = function(_cf, "CFURLCreateWithString", c_void_p, c_void_p, c_void_p, c_void_p)
_file_url = function(
    *(_cf, "CFURLCreateWithFileSystemPath", c_void_p),
    *(c_void_p, c_void_p, c_long, c_bool),
)
_url_path = function(_cf, "CFURLCopyFileSystemPath", c_void_p, c_void_p, c_long)
_TYPES = {
    function(_cf, f"CF{name}GetTypeID", c_long)(): name
    for name in ("String", "Number", "Boolean", "Array")
}
TRUE = c_void_p.in_dll(_cf, "kCFBooleanTrue")
FALSE = c_void_p.in_dll(_cf, "kCFBooleanFalse")
_FOR_ARRAYS = ctypes.addressof(ctypes.c_char.in_dll(_cf, "kCFTypeArrayCallBacks"))
_FOR_KEYS = ctypes.addressof(ctypes.c_char.in_dll(_cf, "kCFTypeDictionaryKeyCallBacks"))
_FOR_VALUES = ctypes.addressof(
    ctypes.c_char.in_dll(_cf, "kCFTypeDictionaryValueCallBacks")
)
_MODE = c_void_p.in_dll(_cf, "kCFRunLoopDefaultMode")
_kept: dict[str, int] = {}


def name(text: str) -> int:
    """A string of CoreFoundation that is kept, for the names of attributes."""
    if text not in _kept:
        _kept[text] = _string(None, text.encode("utf-8"), _UTF8)
    return _kept[text]


@contextmanager
def owned(reference: int | None) -> Iterator[int | None]:
    """Something this process has to give back when it is done with it."""
    try:
        yield reference
    finally:
        if reference:
            release(reference)


def text_of(reference: int | None) -> str:
    if not reference:
        return ""
    room = min(_LONGEST, _length(reference) * 4 + 1)
    said = ctypes.create_string_buffer(room)
    if not _text(reference, said, room, _UTF8):
        return ""
    return said.value.decode("utf-8", "replace")


def value_of(reference: int | None) -> Any:
    """A text, a number or a truth; ``None`` for anything else."""
    if not reference:
        return None
    match _TYPES.get(_type_of(reference)):
        case "String":
            return text_of(reference)
        case "Boolean":
            return bool(_truth(reference))
        case "Number" if _is_float(reference):
            part = c_double()
            return part.value if _number(reference, _DOUBLE, ctypes.byref(part)) else 0
        case "Number":
            whole = c_int64()
            return (
                whole.value if _number(reference, _SINT64, ctypes.byref(whole)) else 0
            )
    return None


def items_of(reference: int | None) -> list[int]:
    """What an array holds; it stays there only as long as the array does."""
    if not reference or _TYPES.get(_type_of(reference)) != "Array":
        return []
    return [_item(reference, number) for number in range(_count(reference))]


def entry_of(dictionary: int, key: str) -> int | None:
    return _entry(dictionary, name(key))


def made_string(text: str) -> int:
    return _string(None, text.encode("utf-8"), _UTF8)


def made(value: Any) -> int:
    """A text, a truth, a number, a list or a dictionary of them, to be given back."""
    match value:
        case bool():
            return retain(TRUE if value else FALSE)
        case int():
            return _make_number(None, _SINT64, ctypes.byref(c_int64(value)))
        case str():
            return made_string(value)
        case dict():
            keys, values = ([made(one) for one in side] for side in zip(*value.items()))
            pair, count = c_void_p * len(keys), len(keys)
            whole = _make_dictionary(
                *(None, pair(*keys), pair(*values), count, _FOR_KEYS, _FOR_VALUES)
            )
        case _:
            keys, values = [], [made(one) for one in value]
            parts = (c_void_p * len(values))(*values)
            whole = _make_array(None, parts, len(values), _FOR_ARRAYS)
    for part in (*keys, *values):
        release(part)
    return whole


@contextmanager
def numbers(values: list[int]) -> Iterator[int]:
    """An array of numbers."""
    with owned(made(values)) as array:
        yield array


@contextmanager
def listed(reference: int) -> Iterator[int]:
    """An array with this one thing in it."""
    with owned(_make_array(None, (c_void_p * 1)(reference), 1, _FOR_ARRAYS)) as array:
        yield array


@contextmanager
def truths(values: dict[int, bool]) -> Iterator[int]:
    """A dictionary of switches, by names of CoreFoundation."""
    keys = (c_void_p * len(values))(*values)
    said = (c_void_p * len(values))(*(TRUE if on else FALSE for on in values.values()))
    made = _make_dictionary(None, keys, said, len(values), _FOR_KEYS, _FOR_VALUES)
    with owned(made) as dictionary:
        yield dictionary


def url_of(address: str) -> int | None:
    """An address or a path as a URL, to be given back."""
    with owned(made_string(address)) as text:
        if address.startswith("/"):
            return _file_url(None, text, 0, address.endswith("/"))
        return _url(None, text, None)


def path_of(url: int | None) -> str:
    if not url:
        return ""
    with owned(_url_path(url, 0)) as text:
        return text_of(text)


def hear_news() -> None:
    """Take in what macOS wants to tell this process; for the main thread alone."""
    _run(_MODE, 0.0, True)


_objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
_class = function(_objc, "objc_getClass", c_void_p, c_char_p)
_selector = function(_objc, "sel_registerName", c_void_p, c_char_p)


def send(to: int | str | None, message: str, result: Any, *arguments: Any) -> Any:
    """Send a message to an object or a class; ``arguments`` are values with types."""
    receiver = _class(to.encode()) if isinstance(to, str) else to
    if not receiver:
        return None
    kind = ctypes.CFUNCTYPE(result, c_void_p, c_void_p, *map(type, arguments))
    address = ctypes.cast(_objc.objc_msgSend, c_void_p).value
    return kind(address)(receiver, _selector(message.encode()), *arguments)


@contextmanager
def pool() -> Iterator[None]:
    """What Cocoa makes for a moment is given back at the end, in a thread without a
    loop of its own."""
    made_here = send("NSAutoreleasePool", "new", c_void_p)
    try:
        yield
    finally:
        send(made_here, "drain", None)
