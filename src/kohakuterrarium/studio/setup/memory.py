"""The local model that fits this computer's memory."""

import ctypes
import os
import sys

# The least memory in GB with the model it can run, largest first.
_MODELS = (
    (48, "qwen3-coder:30b"),
    (24, "gpt-oss:20b"),
    (12, "qwen3:8b"),
    (0, "qwen3:4b"),
)


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_ulong),
        ("load", ctypes.c_ulong),
        *((f"value{index}", ctypes.c_ulonglong) for index in range(7)),
    ]


def total_memory() -> int:
    """This computer's memory in bytes, or 0 when the system does not say."""
    if sys.platform == "win32":
        status = _MemoryStatus(length=ctypes.sizeof(_MemoryStatus))
        known = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.value0 if known else 0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError):
        return 0


def suggested_model() -> tuple[str, int]:
    """An Ollama model that can call tools, and this computer's memory in GB."""
    memory = round(total_memory() / 2**30)
    return next(name for least, name in _MODELS if memory >= least), memory


__all__ = ["suggested_model", "total_memory"]
