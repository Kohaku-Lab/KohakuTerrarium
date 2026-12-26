"""Where the row of a conversation stands, told by what differs from the row before.

Its place is its branch, the turn it stands in with those before it, and how often the
conversation was compacted. Each block of rows can be read by itself.
"""

from collections.abc import Iterable, Mapping
from typing import Any

BLOCK = 256

Path = list[list[int]]


def _runs(path: Iterable[Iterable[int]]) -> list[list[int]]:
    """``path`` as runs ``[first turn, last turn, branch]``: one for a plain history."""
    runs: list[list[int]] = []
    for turn, branch in path:
        if runs and runs[-1][1] == turn - 1 and runs[-1][2] == branch:
            runs[-1][1] = turn
        else:
            runs.append([turn, turn, branch])
    return runs


def _pairs(runs: Iterable[Iterable[int]]) -> Path:
    return [
        [turn, branch]
        for first, last, branch in runs
        for turn in range(first, last + 1)
    ]


def _same_until(path: Path, other: Path) -> int:
    """How many turns ``path`` and ``other`` begin with alike."""
    if path == other:
        return len(path)
    # Mostly one turn follows the others.
    if len(path) > len(other) and path[: len(other)] == other:
        return len(other)
    pairs = zip(path, other)
    return next((at for at, (a, b) in enumerate(pairs) if a != b), len(path))


def is_told_whole(number: int, of: int) -> bool:
    """Whether the row ``number``, which goes on from ``of``, tells its whole place."""
    return not of or number // BLOCK != of // BLOCK


def told(row: Mapping[str, Any], before: Mapping[str, Any] | None) -> dict[str, Any]:
    """``row`` as it is stored: ``before`` is the row it goes on from, None when it has
    to tell its whole place."""
    path = [list(pair) for pair in row["path"]]
    if before is None:
        return {**row, "path": _runs(path)}
    stored = {key: value for key, value in row.items() if key != "path"}
    kept = _same_until(path, before["path"])
    if kept < len(path) or kept < len(before["path"]):
        stored["turns"] = [kept, *_runs(path[kept:])]
    if row["compact"] == before["compact"]:
        del stored["compact"]
    return stored


def placed(stored: Mapping[int, Any]) -> dict[int, Any]:
    """The ``stored`` rows of a block with their places, by number and in its order.

    None is one that is damaged, or whose place rests on such a one.
    """
    rows: dict[int, Any] = {}
    for number in sorted(stored):
        row = stored[number]
        if isinstance(row, dict) and "path" in row:
            rows[number] = {**row, "path": _pairs(row["path"])}
            continue
        before = rows.get(row.get("of")) if isinstance(row, dict) else None
        if not isinstance(before, dict):
            rows[number] = None
            continue
        path = before["path"]
        if turns := row.get("turns"):
            path = path[: turns[0]] + _pairs(turns[1:])
        rows[number] = {"compact": before["compact"], **row, "path": path}
        rows[number].pop("turns", None)
    return rows


__all__ = ["BLOCK", "Path", "is_told_whole", "placed", "told"]
