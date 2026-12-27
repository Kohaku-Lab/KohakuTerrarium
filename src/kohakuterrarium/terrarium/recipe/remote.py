"""Remote recipe operations for :class:`RemoteTerrariumService`."""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.laboratory.config import SPAWN_TIMEOUT
from kohakuterrarium.terrarium.service.service import CreatureInfo
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.terrarium.service.wire import (
    unpack_creature_info,
    unpack_graph_topology,
    with_defaults,
)


class RemoteRecipeServiceMixin:
    """Proxy whole-recipe application to one remote worker node."""

    async def _checked_req(
        self, type_: str, body: dict[str, Any]
    ) -> dict[str, Any]: ...

    async def _making_req(
        self, type_: str, body: dict[str, Any], timeout: float | None = None
    ) -> dict[str, Any]: ...

    async def apply_recipe(
        self,
        recipe_path: str,
        *,
        pwd: str | None = None,
        llm: Any = None,
        strict: bool = True,
        start: bool = True,
        persist: bool = False,
        taken_ids: Collection[str] = (),
        models: Collection[str] | None = None,
        defaults: dict[str, Any] | None = None,
        session_name: str = "",
        deployed: str = "",
        placed: dict[str, Any] | None = None,
    ) -> tuple[GraphTopology, list[CreatureInfo]]:
        """Apply one complete recipe on this worker without cross-node splitting.

        Persistence is worker-owned so display names and controller-provided
        paths can never select the session file. ``taken_ids`` are creature ids
        in use on other nodes, which the worker then does not give out. ``models``
        are the selectors of the members, None when they are not known here. With
        module ``defaults`` they start as :meth:`add_creature` says. The session is
        saved as ``session_name`` before its creatures start. ``deployed`` is the
        folder there that was sent for it, ``placed`` the place its members work at.
        """
        order = {
            "recipe_path": recipe_path,
            "pwd": pwd,
            "llm": llm,
            "strict": strict,
            "start": start,
            "persist": persist,
            "taken_ids": sorted(taken_ids),
            "models": None if models is None else list(models),
        }
        if deployed:
            order["deployed"] = deployed
        if placed:
            order["placed"] = placed
        if session_name:
            order["session_name"] = session_name
        if defaults:
            order |= with_defaults(defaults, start)
        body = await self._making_req("apply_recipe", order, SPAWN_TIMEOUT)
        graph = unpack_graph_topology(body["graph"])
        creatures = [unpack_creature_info(item) for item in body["creatures"]]
        return graph, creatures

    async def discard_recipe(self, graph_id: str) -> None:
        """Discard a just-applied recipe and its worker-owned persistence."""
        await self._checked_req("discard_recipe", {"graph_id": graph_id})
