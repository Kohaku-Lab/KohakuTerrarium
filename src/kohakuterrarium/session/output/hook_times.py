"""What the plugin hooks of a turn took, summed up."""

from typing import Any


class HookTimes:
    """Calls of plugin hooks since the last ``take``, by turn, branch and hook."""

    def __init__(self) -> None:
        self._stamps: dict[tuple, dict[tuple[str, str], dict[str, Any]]] = {}
        self._paths: dict[tuple, Any] = {}

    def add(
        self,
        turn_index: int | None,
        branch_id: int | None,
        parent_branch_path: list[tuple[int, int]] | None,
        *,
        plugin: str,
        hook: str,
        duration_ms: float,
    ) -> None:
        """Count one call that belongs to the given turn and branch."""
        stamp = (turn_index, branch_id)
        self._paths[stamp] = parent_branch_path
        row = self._stamps.setdefault(stamp, {}).setdefault(
            (plugin, hook),
            {
                "plugin": plugin,
                "hook": hook,
                "count": 0,
                "total_ms": 0.0,
                "longest_ms": 0.0,
            },
        )
        row["count"] += 1
        row["total_ms"] += duration_ms
        row["longest_ms"] = max(row["longest_ms"], duration_ms)

    def take(
        self, *, but: tuple[int | None, int | None] | None = None
    ) -> list[tuple[dict[str, Any], int | None, int | None, Any]]:
        """One record per turn as ``(data, turn, branch, parent path)``, forgotten here.

        Those of the turn and branch ``but`` stay.
        """
        return [
            (
                _record(list(self._stamps.pop(stamp).values())),
                *stamp,
                self._paths.pop(stamp),
            )
            for stamp in list(self._stamps)
            if stamp != but
        ]


def _record(rows: list[dict[str, Any]]) -> dict[str, Any]:
    for row in rows:
        row["total_ms"] = round(row["total_ms"], 3)
        row["longest_ms"] = round(row["longest_ms"], 3)
    return {
        "hooks": rows,
        "duration_ms": round(sum(row["total_ms"] for row in rows), 3),
        "blocked": False,
    }
