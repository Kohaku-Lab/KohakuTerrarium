"""Bring the config of a creature of this computer to another machine."""

import asyncio
from typing import Any, NamedTuple

from kohakuterrarium.laboratory.bundle import push_bundle
from kohakuterrarium.terrarium.tools.spawn_elsewhere import packed_config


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
    return Brought("/".join(filter(None, (root, packed["path"]))), root)


__all__ = ["Brought", "brought_to"]
