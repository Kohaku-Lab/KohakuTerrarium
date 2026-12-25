"""Approvals in the terminal: they are on only where a screen shows the question."""

from typing import Any

from kohakuterrarium.studio.sessions.module_defaults import initialize_modules
from kohakuterrarium.studio.setup.approvals import gate_defaults
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

_SCREENS = ("cli", "tui", "ktui")


def guards_on_screen(io_mode: str | None) -> dict[str, Any]:
    """What a new creature starts with here, by plugin; nothing without a screen."""
    defaults = gate_defaults() if io_mode in _SCREENS else {}
    return defaults.get("plugin") or {}


class TerminalApprovals:
    """The approvals of one ``kt run``; without a screen they change nothing.

    Made before the run saves its session, because an install without a saved
    session counts as new.
    """

    def __init__(self, io_mode: str | None) -> None:
        self._gate: dict[str, Any] = gate_defaults() if io_mode in _SCREENS else {}

    async def apply(self, engine: Terrarium, creature_ids: list[str]) -> None:
        """Let these creatures ask before they change something."""
        if not self._gate:
            return
        service = LocalTerrariumService(engine)
        for creature_id in creature_ids:
            await initialize_modules(service, creature_id, self._gate)

    async def apply_to_graph(self, engine: Terrarium, graph_id: str) -> None:
        """Let every creature of the graph ask before it changes something."""
        if self._gate:
            members = engine.get_graph(graph_id).creature_ids
            await self.apply(engine, sorted(members))


__all__ = ["TerminalApprovals", "guards_on_screen"]
