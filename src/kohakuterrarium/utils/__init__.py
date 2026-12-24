"""
Utilities module - shared utilities and helpers.

Exports:
- get_logger: Get a configured logger with colors
- start_in_daemon_thread: Run a call that may never return
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "start_in_daemon_thread": "kohakuterrarium.utils.async_utils",
    "get_logger": "kohakuterrarium.utils.logging",
    "set_level": "kohakuterrarium.utils.logging",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
