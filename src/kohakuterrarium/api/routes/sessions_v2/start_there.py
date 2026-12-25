"""What a start on another machine brings there from this computer."""

from typing import Any

from fastapi import Depends

from kohakuterrarium.api.auth.dependencies import may_change_host
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.bring import (
    bring_creature,
    bring_team_packages,
)
from kohakuterrarium.api.routes.catalog.creatures.scan import creatures_here
from kohakuterrarium.api.routes.catalog.elsewhere import HOST_NODE
from kohakuterrarium.studio.manage.afar.brought import Brought


class Bringer:
    """Brings what the caller starts, with the rights of the caller."""

    def __init__(
        self,
        service: Any = Depends(get_service),
        work: WorkFolders = Depends(get_work_folders),
        paths: HostPaths = Depends(get_host_paths),
        may_install: bool = Depends(may_change_host),
    ) -> None:
        self._service = service
        self._work = work
        self._paths = paths
        self._may_install = may_install

    async def creature(self, ref: str, node: str) -> Brought:
        """Where ``node`` finds a creature that the caller may use."""
        rows = [] if node == HOST_NODE else await creatures_here(self._paths)
        here = {row["path"] for row in rows}
        found = await bring_creature(
            self._service, node, ref, here, may_install=self._may_install
        )
        if not found.folder:
            await self._work.check_config(ref, service=self._service, node=node)
        return found

    async def team(self, ref: str, node: str) -> None:
        """Have ``node`` ready for a recipe of this computer."""
        # A recipe is read on this server and then copied to its machine.
        await self._work.check_config(ref)
        await bring_team_packages(
            self._service, node, ref, may_install=self._may_install
        )


__all__ = ["Bringer"]
