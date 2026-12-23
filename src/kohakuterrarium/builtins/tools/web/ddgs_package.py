"""The search package of DuckDuckGo that is installed, under its new or its older name."""

from typing import Any

DDGS: Any = None
try:
    from ddgs import DDGS  # type: ignore[no-redef]
except ImportError:
    try:
        from duckduckgo_search import DDGS  # type: ignore[no-redef]
    except ImportError:
        pass

# The engines the ``ddgs`` package can ask; the older package has no such list.
ENGINES: dict[str, Any] = {}
try:
    from ddgs.engines import ENGINES as _DDGS_ENGINES

    ENGINES = _DDGS_ENGINES.get("text", {})
except ImportError:
    pass

__all__ = ["DDGS", "ENGINES"]
