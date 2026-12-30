"""The picture a creature has in Studio, which its sessions take too."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.core.config.load import find_config_file, load_agent_config
from kohakuterrarium.errors import KTError
from kohakuterrarium.looks import named
from kohakuterrarium.packages.installed.at_fault import package_at
from kohakuterrarium.packages.locations import is_local_project
from kohakuterrarium.packages.resolve import package_ref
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
from kohakuterrarium.utils.limits import Limits, current_limits, limits_of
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


async def _known_home(records: Records, creature: Any) -> Path | None:
    """:func:`_home_of` as Studio calls that folder."""
    home = _home_of(creature)
    return home and await asyncio.to_thread(records.known_as, home)


async def _own_folder(records: Records, creature: Any) -> Path | None:
    """The folder of the creature itself; None for one Studio keeps no picture for."""
    if (home := await _known_home(records, creature)) is None:
        return None

    def own() -> Path | None:
        # In a team ``config_ref`` is seen from the folder of the recipe.
        found = own_folder(creature.config_ref or "", home)
        return found and records.known_as(found)

    own_one = await asyncio.to_thread(own)
    return next((one for one in (own_one, home) if one and records.look(one)), None)


async def face_of(engine: Any, creature: Any) -> str:
    """The picture Studio keeps for what ``creature`` is made of, "" when that was never
    shown there: that of its place in a team, else that of its own folder."""
    records = await records_of(engine)
    home = await _known_home(records, creature)
    if home is not None and (look := records.look(home, creature.name)):
        return look
    own = await _own_folder(records, creature)
    return records.look(own) if own is not None else ""


async def pick_face(engine: Any, creature: Any, look: str) -> None:
    """The user chose ``look`` for a creature of a session: what it is made of has it from
    now on. Of a creature that is in its team more than once, only this member has it.

    A config that the user may not change stays as it is; one that names another picture
    leaves the choice to the session."""
    records = await records_of(engine)
    if not look or (own := await _own_folder(records, creature)) is None:
        return
    member = await _known_home(records, creature), own, creature.name
    await _keep(engine, *member, look, limits_of(creature), besides=creature)


def made_of(creature: Any) -> str:
    """What the creature is made of, as another machine can find it: the reference into
    a package, else the folder here (requires blocking)."""
    if (home := _home_of(creature)) is None:
        return ""
    ref = package_ref(home)
    return ref if ref and ref.partition("/")[0] != "@" else str(home)


async def picked_there(engine: Any, place: str, name: str, look: str) -> None:
    """As :func:`pick_face`, for the creature ``name`` of another machine that is made of
    ``place``, see :func:`made_of`."""
    records = await records_of(engine)
    if place.startswith("@"):
        found = await asyncio.to_thread(own_folder, place, Path())
    else:
        found = records.sent_from(place)
    home = found.parent if found and found.is_file() else found
    if not look or home is None:
        return
    own = home
    if (recipe := recipe_file(home)).is_file():
        team = await asyncio.to_thread(lambda: members_in(read_recipe(recipe), home))
        own = next((one.folder for one in team if one.name == name), None) or home
    if own := next((one for one in (own, home) if records.look(one)), None):
        await _keep(engine, home, own, name, look, None)


async def _keep(
    engine: Any,
    home: Path,
    own: Path,
    name: str,
    look: str,
    limits: Limits | None,
    besides: Any = None,
) -> None:
    """Keep the picture for the creature in ``own``, or for the member ``name`` of the team
    in ``home``; everybody else made of the same wears it, ``besides`` does already."""
    records = await records_of(engine)
    try:
        twice = await asyncio.to_thread(_is_twice, home, own)
        written = await asyncio.to_thread(
            _write_look, home if twice else own, name if twice else "", look, limits
        )
        if not written and not twice:
            config = await asyncio.to_thread(load_agent_config, own)
            if named(config.look) not in ("", look):
                return
    except (KTError, OSError, ValueError) as error:
        logger.warning("The picture is that of one session", error=str(error))
        return
    if home != own:
        records.keep_look(home, look, name)
    await change_faces(engine, {} if twice else {own: look}, besides=besides)


def _is_twice(home: Path, own: Path) -> bool:
    """Whether the team in ``home`` has the creature in ``own`` more than once (requires
    blocking)."""
    if home == own or not (recipe := recipe_file(home)).is_file():
        return False
    folders = [one.folder for one in members_in(read_recipe(recipe), home)]
    return [one and folder_key(one) for one in folders].count(folder_key(own)) > 1


def _may_change(file: Path, limits: Limits | None) -> bool:
    """Whether the user may write ``file``: it is open to them, and in no installed
    package, which others may use too."""
    for one in (limits, current_limits()):
        if one is not None and one.refusal(file, "write"):
            return False
    package = package_at(file)
    return not package or is_local_project(package)


def _write_look(folder: Path, member: str, look: str, limits: Limits | None) -> bool:
    """Write the picture into the config in ``folder``, or for a ``member`` into the recipe
    there; False where the user may not (requires blocking)."""
    file = recipe_file(folder) if member else find_config_file(folder)
    if file is None or not _may_change(file, limits):
        return False
    if member:
        change(folder, lambda document: _set_look(body_of(document), member, look))
    else:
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


__all__ = [
    "change_faces",
    "face_of",
    "faces_given",
    "made_of",
    "pick_face",
    "picked_there",
    "records_of",
]
