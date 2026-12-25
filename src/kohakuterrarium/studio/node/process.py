"""What concerns the process of a node: its numbers and the settings it has read."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.permgate import asking
from kohakuterrarium.hosting.process_metrics import get_aggregator
from kohakuterrarium.studio.identity.drive_settings import settings as drive_settings
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.terrarium.spawn.host_settings import HostSettings
from kohakuterrarium.terrarium.tools.group import sync_group_tools


@node_op("node.metrics")
async def metrics(service: Any) -> dict[str, Any]:
    """The numbers of this process, for ``added_up`` with those of others."""
    return await asyncio.to_thread(get_aggregator().told)


@node_op("node.apply_drive_settings")
async def apply_drive_settings(service: Any, *, node: str) -> dict[str, Any]:
    """Use the saved Drive settings now, as far as that goes without a restart."""
    return drive_settings.apply_runtime(service.engine, node=node)


@node_op("node.spawn_settings_changed")
async def spawn_settings_changed(service: Any) -> None:
    """Give every creature the spawn tool that the saved limits allow now."""
    service.engine.spawn_settings_changed()


@node_op("node.attention_settings_changed")
async def attention_settings_changed(service: Any) -> None:
    """Read what waits in channels by the settings that are saved now."""
    service.engine.attention_settings_changed()


@node_op("node.take_settings")
async def take_settings(service: Any, *, settings: dict[str, Any]) -> None:
    """Work with what the host has set for all creatures."""
    engine, now = service.engine, HostSettings.from_dict(settings)
    before, engine.settings_of_host = engine.settings_of_host, now
    if before is None or before.spawn != now.spawn:
        engine.spawn_settings_changed()
    if before is None or before.attention != now.attention:
        engine.attention_settings_changed()
    if now.never_asks:
        asking.let_through()


def settings_of_all(engine: Any) -> dict[Path, Callable[[], None]]:
    """The files in which another process may set something for the creatures of
    ``engine``, each with what takes it up: the spawn limits, when channels are read,
    and that nobody asks."""
    return {
        spawn.settings_path(): engine.spawn_settings_changed,
        attention.settings_path(): engine.attention_settings_changed,
        asking.host_file(): asking.let_through,
    }


def know_peers(engine: Any, has_peers: bool) -> None:
    """Whether creatures of other machines can belong to the teams of ``engine``."""
    engine._output_wire_adapter.set_has_peers(lambda: has_peers)
    for creature in engine.list_creatures():
        sync_group_tools(creature)


@node_op("node.set_peers")
async def set_peers(service: Any, *, has_peers: bool) -> None:
    know_peers(service.engine, has_peers)


__all__ = [
    "attention_settings_changed",
    "know_peers",
    "set_peers",
    "settings_of_all",
    "apply_drive_settings",
    "metrics",
    "spawn_settings_changed",
    "take_settings",
]
