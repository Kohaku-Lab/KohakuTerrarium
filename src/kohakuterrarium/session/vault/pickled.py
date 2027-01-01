"""Pickled values of a session file, read as plain data: none of them runs code.

KohakuVault pickles what msgpack has no form for, such as a set or a date, and a
session file may come from anybody.
"""

import io
import pickle
import sys
from importlib import import_module
from typing import Any

_LIBRARY = "kohakuvault"
_PATHS = {"PosixPath", "PurePosixPath", "PureWindowsPath", "WindowsPath"}
_ARRAYS = {"_frombuffer", "_reconstruct", "dtype", "ndarray", "scalar"}
# The names a value may ask for: types of data, and what numpy builds its own with.
_PLAIN = {
    "builtins": {"bytearray", "complex", "frozenset", "range", "set", "slice"},
    "collections": {"Counter", "OrderedDict", "deque"},
    "datetime": {"date", "datetime", "time", "timedelta", "timezone"},
    "decimal": {"Decimal"},
    "fractions": {"Fraction"},
    "numpy": _ARRAYS,
    "numpy._core.multiarray": _ARRAYS,
    "numpy._core.numeric": _ARRAYS,
    "numpy.core.multiarray": _ARRAYS,
    "numpy.core.numeric": _ARRAYS,
    "pathlib": _PATHS,
    "pathlib._local": _PATHS,
    "uuid": {"UUID"},
    "zoneinfo": {"ZoneInfo"},
}
# The flag of a class that nothing can be written to.
_FIXED = 1 << 8
# Parts of a message, which KT before 3.0 saved as objects; they are read as dicts.
_PARTS = "kohakuterrarium.api.schemas"
_PART_NAMES = {
    "ContentMetaPayload",
    "FilePartPayload",
    "FilePayload",
    "ImagePartPayload",
    "ImageUrlPayload",
    "TextPartPayload",
}


class NotPlainError(pickle.UnpicklingError):
    """A pickled value holds more than data."""


def _scalar(dtype: Any, data: bytes) -> Any:
    """One number of numpy; its own function also takes a pickle in ``data``."""
    return import_module("numpy").frombuffer(data, dtype)[0]


class _Part:
    """Stands for the class of a saved part of a message, whose objects are dicts."""

    def __new__(cls) -> dict[str, Any]:
        return {}


class _HasPartsError(Exception):
    """A pickled value holds parts of a message."""


def _plain_class(module: str, name: str) -> Any:
    """What a pickle gets for a name it asks for."""
    # Pickles of the oldest protocols call it so.
    module = "builtins" if module == "__builtin__" else module
    if name not in _PLAIN.get(module, ()):
        raise NotPlainError(f"it needs {module}.{name}, which is no plain data")
    if name == "scalar":
        return _only_called(_scalar)
    # ``pathlib._local`` is there in some versions of Python only.
    home = "pathlib" if name in _PATHS else module
    return _only_called(getattr(import_module(home), name))


def _only_called(thing: Any) -> Any:
    """``thing`` in a form that a value can call and not write to: the whole process has it."""
    if not isinstance(thing, type):
        return type(thing).__call__.__get__(thing)
    # A class with a ``__setstate__`` of its own takes a state for its objects alone.
    is_kept = thing.__flags__ & _FIXED or hasattr(thing, "__setstate__")
    return thing if is_kept else type.__call__.__get__(thing)


class _PlainUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> Any:
        if module == _PARTS and name in _PART_NAMES:
            raise _HasPartsError
        return _plain_class(module, name)


class _PartsUnpickler(pickle._Unpickler):
    """Reads the parts of a message as dicts; slower, for the values that have some."""

    dispatch = dict(pickle._Unpickler.dispatch)

    def find_class(self, module: str, name: str) -> Any:
        if module == _PARTS and name in _PART_NAMES:
            return _Part
        return _plain_class(module, name)

    def load_build(self) -> None:
        if self.stack[-2] is _Part:
            raise NotPlainError("it writes to the class of a part of a message")
        if type(self.stack[-2]) is not dict:
            super().load_build()
            return
        state = self.stack.pop()
        if type(state) is not dict:
            raise NotPlainError("a part of a message has no fields")
        for name in ("__dict__", "__pydantic_extra__"):
            self.stack[-1].update(state.get(name) or {})

    dispatch[pickle.BUILD[0]] = load_build


def plain_loads(data: bytes) -> Any:
    """The value in ``data``; :class:`NotPlainError` when it holds more than data."""
    try:
        return _PlainUnpickler(io.BytesIO(data)).load()
    except _HasPartsError:
        return _PartsUnpickler(io.BytesIO(data)).load()


_loads = pickle.loads


def _loads_for_all(data: Any, /, **options: Any) -> Any:
    """``pickle.loads``; what KohakuVault asks for is read as plain data."""
    caller = sys._getframe(1).f_globals.get("__name__") or ""
    if caller.partition(".")[0] == _LIBRARY:
        return plain_loads(data)
    return _loads(data, **options)


def guard_library() -> None:
    """From now on KohakuVault reads pickled values as plain data.

    Its native code takes ``loads`` from the module ``pickle`` at each value. Its own
    ``use_pickle=False`` refuses every pickle, that of a set or a date too, and packs
    none by itself.
    """
    pickle.loads = _loads_for_all


__all__ = ["NotPlainError", "guard_library", "plain_loads"]
