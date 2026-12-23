"""Read-only view of what changed in a Git working tree.

``list_changes`` and ``file_diff`` are the entry points; both are blocking.
Git is never started inside the repository it reports on: see ``README.md``.
"""

from kohakuterrarium.utils.gitview.changes import file_diff, list_changes

__all__ = ["file_diff", "list_changes"]
