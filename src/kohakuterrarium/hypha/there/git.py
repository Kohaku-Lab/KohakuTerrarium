"""Git in a folder of this place, for KT."""

import base64
from typing import Any

from kohakuterrarium.hypha.there.calls import folder_here
from kohakuterrarium.utils.gitview.changes import file_diff, list_changes
from kohakuterrarium.utils.gitview.whole import whole_diff


def diff(folder: str, against: str, of: str) -> dict[str, Any]:
    """The whole diff of a branch, and the branch it is of."""
    branch, data = whole_diff(str(folder_here(folder)), against, of)
    return {"branch": branch, "data": base64.b64encode(data).decode("ascii")}


def changes(folder: str, root: str | None) -> dict[str, Any]:
    """The files that differ from the last commit of the working folder."""
    return list_changes(str(folder_here(folder)), root)


def file(folder: str, path: str, **how: Any) -> dict[str, Any]:
    """The hunks of one changed file."""
    return file_diff(str(folder_here(folder)), path, **how)


__all__ = ["changes", "diff", "file"]
