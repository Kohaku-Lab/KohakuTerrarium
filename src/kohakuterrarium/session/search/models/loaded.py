"""The models for search by meaning that this process has loaded.

Every search that asks for the same model shares one; a model that nobody has used
for a while is let go, and loaded again by the next search.
"""

import gc
import threading
from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long a model stays after its last use.
KEEP_SECONDS = 120.0


class _Loaded:
    """One model; ``lock`` is held while it is loaded and while it works."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.model: Any = None
        # Lets the model go; a new use takes its place.
        self.timer: threading.Timer | None = None


class LoadedModels:
    """Loads models when they are used, and lets them go ``keep`` seconds after that."""

    def __init__(self, keep: float = KEEP_SECONDS) -> None:
        self._keep = keep
        self._lock = threading.Lock()
        self._loaded: dict[Hashable, _Loaded] = {}

    @contextmanager
    def use(self, key: Hashable, load: Callable[[], Any]) -> Iterator[Any]:
        """The model of ``key``, for one caller at a time (blocking)."""
        with self._lock:
            one = self._loaded.setdefault(key, _Loaded())
        with one.lock:
            if one.timer is not None:
                one.timer.cancel()
            if one.model is None:
                one.model = load()
                # What a load leaves in cycles can be larger than the model.
                gc.collect()
            try:
                yield one.model
            finally:
                one.timer = threading.Timer(self._keep, self._let_go, (key, one))
                one.timer.daemon = True
                one.timer.start()

    def _let_go(self, key: Hashable, one: _Loaded) -> None:
        with one.lock:
            if one.timer is not threading.current_thread():
                return
            one.model = None
        gc.collect()
        logger.info("Search model let go", model=str(key))


MODELS = LoadedModels()

__all__ = ["KEEP_SECONDS", "MODELS", "LoadedModels"]
