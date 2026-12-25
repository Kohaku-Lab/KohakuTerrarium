"""Read-only view of what changed in a Git working tree.

``list_changes``, ``file_diff``, ``whole_diff`` and ``what_became`` are the entry points; all are blocking.
Git is never started inside the repository it reports on: see ``README.md``.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "file_diff": "kohakuterrarium.utils.gitview.changes",
    "list_changes": "kohakuterrarium.utils.gitview.changes",
    "what_became": "kohakuterrarium.utils.gitview.whole",
    "whole_diff": "kohakuterrarium.utils.gitview.whole",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
