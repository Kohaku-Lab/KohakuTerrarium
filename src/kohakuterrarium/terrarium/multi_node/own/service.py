"""The service of this computer when its engine runs in a process of its own."""

from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.streams import StreamDemux
from kohakuterrarium.terrarium.graph.topology import ChannelInfo, GraphTopology
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService

# The link ends with the process, so a busy node may take its time.
PATIENCE_SECONDS = 600.0


class OwnNodeService(RemoteTerrariumService):
    """Asks the node process; what it reported is read from the directory."""

    def __init__(
        self, host: HostEngine, directory: OwnDirectory, *, demux: StreamDemux
    ) -> None:
        super().__init__(
            host, HOST_NODE_ID, demux=demux, request_timeout=PATIENCE_SECONDS
        )
        self.directory = directory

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


__all__ = ["PATIENCE_SECONDS", "OwnNodeService"]
