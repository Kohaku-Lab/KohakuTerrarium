"""What a process that runs creatures offers the host it is linked to."""

from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.machines.answers import (
    StudioDeployAdapter,
    StudioForkLink,
    StudioSessionsLink,
    StudioSettingsAdapter,
    TeamNotesLink,
    TerrariumBroadcastAdapter,
    TerrariumEventsAdapter,
    TerrariumFilesAdapter,
    TerrariumGroupAdapter,
    TerrariumNodeAdapter,
    TerrariumOutputWireAdapter,
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium


class NodeParts:
    """The extensions every node has, a worker as well as the process of this computer.

    The operations of Studio are those of the modules the process has imported.
    """

    def __init__(
        self,
        engine: Terrarium,
        link: LabNode,
        *,
        session_attacher: Any = None,
        identity_cache: Any = None,
    ) -> None:
        self.runtime = TerrariumRuntimeAdapter(
            engine,
            link,
            session_attacher=session_attacher,
            identity_cache=identity_cache,
        )
        TerrariumEventsAdapter(engine, link)
        self._operations = TerrariumNodeAdapter(engine, link)
        TeamNotesLink(engine, link)
        StudioForkLink(engine, link)
        StudioSessionsLink(engine, link)
        # What creatures here send to those on other machines.
        self._senders = (
            TerrariumBroadcastAdapter(engine, link),
            TerrariumOutputWireAdapter(engine, link),
            TerrariumGroupAdapter(engine, link),
        )
        files = TerrariumFilesAdapter(engine, link)
        StudioDeployAdapter(engine, link, files_adapter=files)
        StudioSettingsAdapter(engine, link)

    def keep_on(self, shelf: MessageShelf) -> None:
        """Keep messages that wait on disk, and go on with those of before."""
        for sender in self._senders:
            sender.keep_on(shelf)

    async def end_streams(self) -> None:
        """End every stream and stop the running jobs."""
        await self._operations.adetach()

    def close(self) -> None:
        """Send nothing any more, once the link is closed."""
        for sender in self._senders:
            sender.detach()


__all__ = ["NodeParts"]
