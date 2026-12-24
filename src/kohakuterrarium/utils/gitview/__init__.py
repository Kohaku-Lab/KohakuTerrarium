"""Read-only view of what changed in a Git working tree.

``list_changes``, ``file_diff``, ``whole_diff`` and ``what_became`` are the entry points; all are blocking.
Git is never started inside the repository it reports on: see ``README.md``.
"""

from kohakuterrarium.utils.gitview.changes import file_diff, list_changes
from kohakuterrarium.utils.gitview.whole import what_became, whole_diff

__all__ = ["file_diff", "list_changes", "what_became", "whole_diff"]
