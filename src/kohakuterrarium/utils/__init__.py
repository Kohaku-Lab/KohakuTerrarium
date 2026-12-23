"""
Utilities module - shared utilities and helpers.

Exports:
- get_logger: Get a configured logger with colors
- Async utilities: retry_async, run_with_timeout, etc.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "AsyncQueue": "kohakuterrarium.utils.async_utils",
    "collect_async_iterator": "kohakuterrarium.utils.async_utils",
    "first_result": "kohakuterrarium.utils.async_utils",
    "gather_with_concurrency": "kohakuterrarium.utils.async_utils",
    "retry_async": "kohakuterrarium.utils.async_utils",
    "run_with_timeout": "kohakuterrarium.utils.async_utils",
    "start_in_daemon_thread": "kohakuterrarium.utils.async_utils",
    "to_thread": "kohakuterrarium.utils.async_utils",
    "disable_colors": "kohakuterrarium.utils.logging",
    "get_logger": "kohakuterrarium.utils.logging",
    "set_level": "kohakuterrarium.utils.logging",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
