"""What the creatures used that are not in the session any more."""

import asyncio
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.spent import Usage
from kohakuterrarium.llm.cost import add_cost, cost_fields, no_cost
from kohakuterrarium.studio.persistence.viewer.summary import build_subagent_usage
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell
    from kohakuterrarium.builtins.ktui.view import CreatureView

logger = get_logger(__name__)


class Gone:
    """The figures of each creature that left, by its name; its sub-agents are in the cost."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self._used: dict[str, Usage] = {}

    def not_here(self) -> dict[str, Usage]:
        """Those that used something and whose names none of the creatures here has."""
        here = {entry.view.name for entry in self.shell.entries.values()}
        return {
            name: used
            for name, used in self._used.items()
            if name not in here and (used.tokens_in or used.tokens_out)
        }

    def left(self, view: "CreatureView") -> None:
        """Keep what a creature used whose view goes away now."""
        self._used[view.name] = _together(
            view.usage.model,
            (view.usage.tokens_in, view.usage.tokens_out, view.usage.cached),
            view.usage.whole_cost(),
        )

    async def recall(self) -> None:
        """Read from the record of the session who left it before ktui was there."""
        try:
            for one in await self._recorded():
                self._used.setdefault(one["name"], _of_record(one))
        except Exception as e:
            logger.debug("creatures that left could not be read", error=str(e))

    async def _recorded(self) -> list[dict[str, Any]]:
        engine = self.shell.engine
        if getattr(engine, "keeps_running", False):
            session = engine.session
            path = f"/api/sessions/{session.session_id}/summary"
            return (await session.get(path, only="subagents") or {}).get("left") or []
        store = getattr(self.shell.focused.agent, "session_store", None)
        if store is None:
            return []
        return (await asyncio.to_thread(build_subagent_usage, store, ""))["left"]


def _of_record(one: Mapping[str, Any]) -> Usage:
    cost = no_cost()
    for part in (one, one.get("subagents") or {}):
        add_cost(cost, cost_fields(part) or no_cost())
    tokens = one.get("tokens") or {}
    counted = (tokens.get(kind) or 0 for kind in ("prompt", "completion", "cached"))
    return _together("", tuple(counted), cost)


def _together(model: str, counted: tuple[int, ...], cost: dict[str, float]) -> Usage:
    into, out, cached = counted
    return Usage(model=model, tokens_in=into, tokens_out=out, cached=cached, cost=cost)
