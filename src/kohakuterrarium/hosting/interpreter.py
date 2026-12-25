"""Interpreter settings of the long-running server processes."""

import gc
import os
import sys

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.math_threads import import_numpy

logger = get_logger(__name__)

SWITCH_INTERVAL_ENV = "KT_SWITCH_INTERVAL_MS"
GC_THRESHOLDS_ENV = "KT_GC_THRESHOLDS"
SWITCH_INTERVAL_MS = 0.1
GC_THRESHOLDS = (50_000, 20, 10)
# Either variable set to this leaves that setting as Python starts with it.
_PYTHON_DEFAULT = "python"


def _switch_interval_ms(text: str) -> float:
    value = float(text)
    if not 0 < value <= 1000:
        raise ValueError(text)
    return value


def _gc_thresholds(text: str) -> tuple[int, int, int]:
    first, second, third = (int(part) for part in text.split(","))
    if min(first, second, third) < 0:
        raise ValueError(text)
    return first, second, third


def _setting(name, parse, default):
    """The value ``name`` configures, or None to leave Python's own."""
    text = os.environ.get(name, "").strip()
    if not text:
        return default
    if text.lower() == _PYTHON_DEFAULT:
        return None
    try:
        return parse(text)
    except ValueError:
        logger.warning("Ignoring an invalid setting", setting=name, value=text)
        return default


def begin_loading() -> None:
    """Before a server imports its modules: nothing of them is garbage."""
    import_numpy()
    gc.disable()


def end_loading() -> None:
    """After them: collect garbage again, and leave out what is there now."""
    gc.freeze()
    gc.enable()


def tune_server_interpreter() -> None:
    """Keep the event loop responsive beside threads that read long sessions.

    Threads hand the interpreter lock over sooner, and garbage collection runs
    less often. For server entry points only; both settings are process-wide.
    """
    interval = _setting(SWITCH_INTERVAL_ENV, _switch_interval_ms, SWITCH_INTERVAL_MS)
    if interval is not None:
        sys.setswitchinterval(interval / 1000)
    thresholds = _setting(GC_THRESHOLDS_ENV, _gc_thresholds, GC_THRESHOLDS)
    if thresholds is not None:
        gc.set_threshold(*thresholds)
    logger.info(
        "Interpreter configured",
        switch_interval_ms=round(sys.getswitchinterval() * 1000, 3),
        gc_thresholds=gc.get_threshold(),
    )
