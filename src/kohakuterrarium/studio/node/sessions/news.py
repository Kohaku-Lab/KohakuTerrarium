"""Hear when the node process of this computer runs other sessions than before."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory


def _what_runs(directory: OwnDirectory) -> dict[str, Any]:
    """Of each session what decides whether and how it is listed as running."""
    return {
        session_id: (
            {one.creature_id: one.is_running for one in graph.creatures.values()},
            graph.facts.get("path"),
        )
        for session_id, graph in directory.graphs.items()
    }


class SessionNews:
    """Calls ``tell`` when sessions of a node process begin, end or change members.

    It is also told when the process has started. A service whose creatures run in
    this process has no such news.
    """

    def __init__(self, tell: Callable[[], None]) -> None:
        self._tell = tell
        self._directory: OwnDirectory | None = None
        self._runs: dict[str, Any] = {}

    def follow(self, service: Any) -> None:
        """Listen to the node process of ``service``, and to no other."""
        directory = directory_of(service)
        if directory is self._directory:
            return
        self.stop()
        self._directory = directory
        if directory is not None:
            self._runs = _what_runs(directory)
            directory.on_change.append(self._changed)
            directory.on_start.append(self._tell)

    def stop(self) -> None:
        directory, self._directory = self._directory, None
        if directory is not None:
            directory.on_change.remove(self._changed)
            directory.on_start.remove(self._tell)

    def _changed(self, _session_ids: set[str]) -> None:
        runs = _what_runs(self._directory)
        if runs != self._runs:
            self._runs = runs
            self._tell()


__all__ = ["SessionNews"]
