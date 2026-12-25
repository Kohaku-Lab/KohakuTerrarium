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
    "uuid": {"SafeUUID", "UUID"},
    "zoneinfo": {"ZoneInfo"},
}


class NotPlainError(pickle.UnpicklingError):
    """A pickled value holds more than data."""


def _scalar(dtype: Any, data: bytes) -> Any:
    """One number of numpy; its own function also takes a pickle in ``data``."""
    return import_module("numpy").frombuffer(data, dtype)[0]


class _PlainUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> Any:
        # Pickles of the oldest protocols call it so.
        module = "builtins" if module == "__builtin__" else module
        if name not in _PLAIN.get(module, ()):
            raise NotPlainError(f"it needs {module}.{name}, which is no plain data")
        if name == "scalar":
            return _scalar
        # ``pathlib._local`` is there in some versions of Python only.
        home = "pathlib" if name in _PATHS else module
        return getattr(import_module(home), name)


def plain_loads(data: bytes) -> Any:
    """The value in ``data``; :class:`NotPlainError` when it holds more than data."""
    return _PlainUnpickler(io.BytesIO(data)).load()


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
