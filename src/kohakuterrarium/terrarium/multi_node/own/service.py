"""The service of this computer when its engine runs in a process of its own."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from copy import deepcopy
from functools import partial
from typing import Any

from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.streams import StreamDemux
from kohakuterrarium.session.history.records import history_detail, history_page
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.topology import ChannelInfo, GraphTopology
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.multi_node.own.held_up import unless_held_up
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.node.registry import is_lasting
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService

# The link ends with the process, so a busy node may take its time.
PATIENCE_SECONDS = 600.0
# Of how many questions the last answer is kept.
_KEPT_ANSWERS = 256


class OwnNodeService(RemoteTerrariumService):
    """Asks the node process; what it reported is read from the directory.

    While the process is held up, a list is what it was last and a channel is read from
    the session file.
    """

    def __init__(
        self, host: HostEngine, directory: OwnDirectory, *, demux: StreamDemux
    ) -> None:
        super().__init__(
            host, HOST_NODE_ID, demux=demux, request_timeout=PATIENCE_SECONDS
        )
        self.directory = directory
        # The last answer to each question of which it lasts.
        self._last: dict[str, Any] = {}

    @property
    def files_node(self) -> str:
        """The node that writes to this machine's session folder: this one."""
        return HOST_NODE_ID

    async def list_creatures(self) -> tuple[CreatureInfo, ...]:
        return tuple(self.directory.creatures())

    async def get_creature_info(self, creature_id: str) -> CreatureInfo | None:
        return self.directory.creature(creature_id)

    async def list_graphs(self) -> tuple[GraphTopology, ...]:
        return tuple(graph.topology for graph in self.directory.graphs.values())

    async def get_graph(self, graph_id: str) -> GraphTopology | None:
        found = self.directory.graphs.get(graph_id)
        return None if found is None else found.topology

    async def list_channels(self, graph_id: str) -> tuple[ChannelInfo, ...]:
        found = await self.get_graph(graph_id)
        return () if found is None else tuple(found.channels.values())

    async def node_call(
        self, name: str, args: dict[str, Any] | None = None, **where: Any
    ) -> Any:
        ask = partial(super().node_call, name, args, **where)
        if not is_lasting(name):
            return await ask()
        whose = json.dumps([name, args or {}, where], sort_keys=True, default=str)
        return await self._or_last(whose, ask)

    async def runtime_graph_snapshot(self) -> dict[str, Any]:
        def is_complete(snapshot: dict[str, Any]) -> bool:
            shown = {graph["graph_id"] for graph in snapshot["graphs"]}
            return shown == self.directory.graphs.keys()

        ask = super().runtime_graph_snapshot
        return await self._or_last("runtime_graph_snapshot", ask, is_complete)

    async def channel_history_page(
        self, graph_id: str, name: str, **kwargs: Any
    ) -> dict[str, Any]:
        envelope = {"session_id": graph_id, "creature_id": f"ch:{name}"}
        return await unless_held_up(
            self.directory,
            partial(super().channel_history_page, graph_id, name, **kwargs),
            partial(
                self._from_file,
                graph_id,
                history_page,
                f"ch:{name}",
                envelope=envelope,
                **kwargs,
            ),
        )

    async def channel_history_detail(
        self, graph_id: str, name: str, **kwargs: Any
    ) -> dict[str, Any]:
        return await unless_held_up(
            self.directory,
            partial(super().channel_history_detail, graph_id, name, **kwargs),
            partial(self._from_file, graph_id, history_detail, f"ch:{name}", **kwargs),
        )

    async def _or_last(
        self,
        name: str,
        ask: Callable[[], Awaitable[Any]],
        still_holds: Callable[[Any], bool] = lambda _answer: True,
    ) -> Any:
        """What ``ask`` gives, or gave last when the process is held up."""

        async def asked() -> Any:
            answer = await ask()
            self._last.pop(name, None)
            self._last[name] = answer
            if len(self._last) > _KEPT_ANSWERS:
                del self._last[next(iter(self._last))]
            return answer

        async def last() -> Any:
            answer = self._last.get(name)
            return None if answer is None or not still_holds(answer) else answer

        # What a caller changes in it is not kept.
        return deepcopy(await unless_held_up(self.directory, asked, last))

    async def _from_file(
        self, graph_id: str, read: Callable[..., dict], target: str, **kwargs: Any
    ) -> dict[str, Any] | None:
        path = self.directory.path(graph_id)

        def run() -> dict[str, Any]:
            store = SessionStore.open_readonly(path)
            try:
                return read(store, target, session_id=graph_id, **kwargs)
            finally:
                store.close()

        return None if path is None else await asyncio.to_thread(run)


__all__ = ["PATIENCE_SECONDS", "OwnNodeService"]
