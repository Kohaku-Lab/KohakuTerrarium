"""The picture a creature has in Studio, which its sessions take too."""

import asyncio
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.studio.raising.record import Records
from kohakuterrarium.studio.raising.team.recipe import own_folder
from kohakuterrarium.terrarium.session.autosession import default_session_dir

_records: WeakKeyDictionary[Any, Records] = WeakKeyDictionary()


async def records_of(engine: Any) -> Records:
    """The records of this engine, with what another process changed in them."""
    if (records := _records.get(engine)) is None:
        read = await asyncio.to_thread(Records.at, default_session_dir(engine))
        return _records.setdefault(engine, read)
    records.take_in(await asyncio.to_thread(records.changed))
    return records


async def face_of(engine: Any, creature: Any) -> str:
    """The picture Studio keeps for what ``creature`` is made of, "" when that was never
    opened there: that of its place in a team, else that of its own folder."""
    # The folder of the recipe for a member of a team, whose ``config_ref`` is seen from it.
    config = getattr(creature.agent, "config", None)
    if (home := getattr(config, "agent_path", None)) is None:
        return ""
    records = await records_of(engine)
    if look := records.look(home, creature.name):
        return look
    own = await asyncio.to_thread(own_folder, creature.config_ref or "", Path(home))
    return (records.look(own) if own is not None else "") or records.look(home)


__all__ = ["face_of", "records_of"]
