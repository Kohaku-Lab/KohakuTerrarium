"""What concerns the process of a node: its numbers and the settings it has read."""

from typing import Any

from kohakuterrarium.serving.process_metrics import get_aggregator
from kohakuterrarium.studio.identity.drive_settings import settings as drive_settings
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.tools.group import sync_group_tools


@node_op("node.metrics")
async def metrics(service: Any) -> dict[str, Any]:
    """The counters and times of this process since it started."""
    return get_aggregator().snapshot()


@node_op("node.apply_drive_settings")
async def apply_drive_settings(service: Any, *, node: str) -> dict[str, Any]:
    """Use the saved Drive settings now, as far as that goes without a restart."""
    return drive_settings.apply_runtime(service.engine, node=node)


@node_op("node.spawn_settings_changed")
async def spawn_settings_changed(service: Any) -> None:
    """Give every creature the spawn tool that the saved limits allow now."""
    service.engine.spawn_settings_changed()


def know_peers(engine: Any, has_peers: bool) -> None:
    """Whether creatures of other machines can belong to the teams of ``engine``."""
    engine._output_wire_adapter.set_has_peers(lambda: has_peers)
    for creature in engine.list_creatures():
        sync_group_tools(creature)


@node_op("node.set_peers")
async def set_peers(service: Any, *, has_peers: bool) -> None:
    know_peers(service.engine, has_peers)


__all__ = [
    "know_peers",
    "set_peers",
    "apply_drive_settings",
    "metrics",
    "spawn_settings_changed",
]
