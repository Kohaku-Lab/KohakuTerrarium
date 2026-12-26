"""Bring the config of a creature of this computer to another machine."""

import asyncio
from typing import Any, NamedTuple

from kohakuterrarium.laboratory.bundle import push_bundle
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here
from kohakuterrarium.terrarium.tools.spawn.elsewhere import packed_config
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Brought(NamedTuple):
    """Where the machine finds the config, and the folder that was sent for it."""

    config: str
    folder: str = ""


async def brought_to(service: Any, node: str, ref: str) -> Brought:
    """Have the machine ``node`` find the creature ``ref``.

    One of an installed package is looked up there, any other folder is sent.
    """
    packed = await asyncio.to_thread(packed_config, ref)
    if "ref" in packed:
        return Brought(packed["ref"])
    # A creature there may have written into its folder since.
    root = await push_bundle(
        service.host, node, packed["folder"], packed["files"], keep_changed=True
    )
    await noted_as_sent(service, ref, packed["folder"])
    return Brought("/".join(filter(None, (root, packed["path"]))), root)


async def noted_as_sent(service: Any, ref: str, folder: str) -> None:
    """Have Studio here know the creature or team ``ref`` by its folder on a machine."""
    if not runs_here(service):
        return
    try:
        await ask_here(service, "raising.went_out", ref=ref, folder=folder)
    except Exception as error:  # noqa: BLE001 - it starts there all the same
        logger.warning("A picture chosen there stays there", error=str(error))


__all__ = ["Brought", "brought_to", "noted_as_sent"]
