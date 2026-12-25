"""The picture a creature has in Studio, which its sessions take too."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.core.config.load import find_config_file
from kohakuterrarium.errors import KTError
from kohakuterrarium.packages.installed.at_fault import package_at
from kohakuterrarium.packages.locations import is_local_project
from kohakuterrarium.studio.editors.yaml.creature import (
    load_creature_file,
    save_creature_merged,
)
from kohakuterrarium.studio.raising.record import Records, folder_key
from kohakuterrarium.studio.raising.team.recipe import (
    body_of,
    change,
    members_in,
    own_folder,
    read_recipe,
    recipe_file,
)
from kohakuterrarium.terrarium.creature.looks import wear_look
from kohakuterrarium.terrarium.session.autosession import default_session_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_records: WeakKeyDictionary[Any, Records] = WeakKeyDictionary()


async def records_of(engine: Any) -> Records:
    """The records of this engine, with what another process changed in them."""
    if (records := _records.get(engine)) is None:
        read = await asyncio.to_thread(Records.at, default_session_dir(engine))
        return _records.setdefault(engine, read)
    records.take_in(await asyncio.to_thread(records.changed))
    return records


def _home_of(creature: Any) -> Path | None:
    """The folder of its config, for a member of a team that of the recipe."""
    config = getattr(creature.agent, "config", None)
    home = getattr(config, "agent_path", None)
    return Path(home) if home is not None else None


async def _own_folder(records: Records, creature: Any) -> Path | None:
    """The folder of the creature itself; None for one Studio keeps no picture for."""
    if (home := _home_of(creature)) is None:
        return None
    # In a team ``config_ref`` is seen from the folder of the recipe.
    own = await asyncio.to_thread(own_folder, creature.config_ref or "", home)
    return next((one for one in (own, home) if one and records.look(one)), None)


async def face_of(engine: Any, creature: Any) -> str:
    """The picture Studio keeps for what ``creature`` is made of, "" when that was never
    shown there: that of its place in a team, else that of its own folder."""
    records = await records_of(engine)
    home = _home_of(creature)
    if home is not None and (look := records.look(home, creature.name)):
        return look
    own = await _own_folder(records, creature)
    return records.look(own) if own is not None else ""


async def pick_face(engine: Any, creature: Any, look: str) -> None:
    """The user chose ``look`` for a creature of a session: what it is made of has it from
    now on. Of a creature that is in its team more than once, only this member has it.
    """
    records = await records_of(engine)
    if not look or (own := await _own_folder(records, creature)) is None:
        return
    home, name = _home_of(creature), creature.name
    try:
        alone = await asyncio.to_thread(_write_look, home, name, own, look)
    except (KTError, OSError, ValueError) as error:
        logger.warning("The picture is that of one session", error=str(error))
        return
    if home != own:
        records.keep_look(home, look, name)
    await change_faces(engine, {own: look} if alone else {}, besides=creature)


def _is_the_users(folder: Path) -> bool:
    """Whether ``folder`` is in no installed package, which others may use too."""
    package = package_at(folder)
    return not package or is_local_project(package)


def _write_look(home: Path, name: str, own: Path, look: str) -> bool:
    """Write the picture where the page of Studio reads it, unless that is in a package;
    whether it is for the creature and not for one member of a team (requires blocking).
    """
    if home != own and (recipe := recipe_file(home)).is_file():
        members = members_in(read_recipe(recipe), home)
        if (
            sum(
                one.folder and folder_key(one.folder) == folder_key(own)
                for one in members
            )
            > 1
        ):
            if _is_the_users(home):
                change(home, lambda document: _set_look(body_of(document), name, look))
            return False
    if _is_the_users(own) and (file := find_config_file(own)):
        save_creature_merged(file, {"look": look})
    return True


def _set_look(body: dict[str, Any], name: str, look: str) -> None:
    for entry in body.get("creatures") or ():
        if isinstance(entry, dict) and entry.get("name") == name:
            entry["look"] = look


async def faces_given(engine: Any, source: Path, given: Path) -> None:
    """The creatures in the folder ``given`` were made of those in ``source`` for somebody
    else: the config of each names its picture from now on."""
    records = await records_of(engine)

    def write() -> None:
        for one in given.iterdir() if given.is_dir() else ():
            look, file = records.look(source / one.name), find_config_file(one)
            if look and file and not load_creature_file(file).get("look"):
                save_creature_merged(file, {"look": look})

    await asyncio.to_thread(write)


async def change_faces(
    engine: Any, looks: dict[Path, str], besides: Any = None
) -> None:
    """Keep new pictures for creatures by their folders. Whoever runs and wore the one
    before wears the new one."""
    records = await records_of(engine)
    new = {folder_key(folder): look for folder, look in looks.items()}
    for one in _others(engine.list_creatures(), besides) if new else ():
        own = await _own_folder(records, one)
        if own is not None and one.look == records.look(own):
            await wear_look(engine, one, new.get(folder_key(own), one.look))
    for folder, look in looks.items():
        records.keep_look(folder, look)
    await asyncio.to_thread(records.save)


def _others(creatures: Iterable[Any], besides: Any) -> list[Any]:
    return [one for one in creatures if one is not besides]


__all__ = ["change_faces", "face_of", "faces_given", "pick_face", "records_of"]
