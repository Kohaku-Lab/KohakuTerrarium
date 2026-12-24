"""Branch paths of one history page, sent once instead of with every record.

``history_page.branch_paths`` lists the distinct paths in record order. Each is
``[kept, added]``: the first ``kept`` pairs of the path before it, then
``added``. A record names its path by position in ``parent_branch_path_ref``.
"""

from typing import Any

from kohakuterrarium.session.history.branch_paths import _plain_pairs

PATH_FIELD = "parent_branch_path"
REF_FIELD = "parent_branch_path_ref"
TABLE_FIELD = "branch_paths"


def common_length(one: list, other: list) -> int:
    """How many leading pairs two paths have in common."""
    shorter = min(len(one), len(other))
    if one[:shorter] == other[:shorter]:
        return shorter
    return next(i for i in range(shorter) if one[i] != other[i])


class PathReader:
    """Hands the equal paths of consecutive records out as one list."""

    def __init__(self) -> None:
        self._latest: list | None = None

    def read(self, record: dict) -> list | None:
        """The branch path of ``record``, or None when it has no plain one."""
        path = record.get(PATH_FIELD)
        if type(path) is not list or not path:
            return None
        if path is not self._latest and path != self._latest:
            if _plain_pairs(path) is None:
                return None
            self._latest = path
        return self._latest


def share_paths(records: list[dict]) -> tuple[list[dict], list[list]]:
    """``records`` naming their branch paths by position, and those paths."""
    reader = PathReader()
    table: list[list] = []
    previous: list = []
    out = []
    for record in records:
        path = reader.read(record)
        if path is None:
            out.append(record)
            continue
        if not table or path is not previous:
            kept = common_length(previous, path)
            table.append([kept, path[kept:]])
            previous = path
        slim = {key: value for key, value in record.items() if key != PATH_FIELD}
        slim[REF_FIELD] = len(table) - 1
        out.append(slim)
    return out, table


def whole_paths(page: dict[str, Any]) -> list[dict]:
    """The events of a page from :func:`share_page_paths`, or of any other, with their
    branch paths."""
    paths: list[list] = []
    for kept, added in page["history_page"].get(TABLE_FIELD) or ():
        paths.append([*(paths[-1][:kept] if paths else ()), *added])
    events = []
    for event in page["events"]:
        ref = event.pop(REF_FIELD, None)
        events.append(event if ref is None else {**event, PATH_FIELD: paths[ref]})
    return events


def share_page_paths(page: dict[str, Any]) -> dict[str, Any]:
    """An event page as its response carries it when the client shares paths."""
    events, table = share_paths(page["events"])
    history = {**page["history_page"], TABLE_FIELD: table}
    return {**page, "events": events, "history_page": history}
