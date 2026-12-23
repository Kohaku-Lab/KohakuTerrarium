"""What the creatures of a node may use, as the host of the node says."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits


def limits_from(folders: Mapping[str, Any] | None) -> Limits | None:
    """The limits for a :attr:`FolderScope.given`; None for none."""
    if folders is None:
        return None
    return Limits(lambda: FolderScope(**folders))


@node_op("node.set_rights")
async def set_rights(
    service: Any, *, host_resources: bool, folders: dict[str, Any] | None
) -> None:
    """Change what creatures may use, also for those that run."""
    engine = service.engine
    engine.set_host_resources(host_resources)
    if folders is not None or engine.limits is not None:
        engine.set_limits(limits_from(folders))


__all__ = ["limits_from", "set_rights"]
