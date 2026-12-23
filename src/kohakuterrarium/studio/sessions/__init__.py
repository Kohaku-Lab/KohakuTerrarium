"""Expose Studio operations and handles for Terrarium graph sessions.

Standalone creatures and recipe-built teams share the same session abstraction.
Per-creature operations identify both the graph and the creature within it.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "lifecycle": "kohakuterrarium.studio.sessions.lifecycle",
    "Session": "kohakuterrarium.studio.sessions.handles",
    "SessionListing": "kohakuterrarium.studio.sessions.handles",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
