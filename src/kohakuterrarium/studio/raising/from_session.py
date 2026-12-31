"""What a running session leaves as files: one of its creatures, or its whole team."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.studio.editors.utils_paths import free_name, sanitize_name
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.editors.yaml.creature import save_creature_file
from kohakuterrarium.studio.identity.module_defaults import load_defaults
from kohakuterrarium.studio.manage.afar.rows import live_exchanges
from kohakuterrarium.studio.persistence.files.known_as import title_in
from kohakuterrarium.studio.persistence.viewer.export import build_export
from kohakuterrarium.studio.raising.faces import records_of
from kohakuterrarium.studio.raising.record import studio_folder
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    capture_manifest,
)
from kohakuterrarium.terrarium.recipe.written.differences import (
    config_differences,
    spawn_differences,
)
from kohakuterrarium.terrarium.recipe.written.graph import written_recipe
from kohakuterrarium.terrarium.recipe.written.own import own_configs
from kohakuterrarium.terrarium.recipe.written.switched import AsSet, as_it_is_set
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.autosession import default_session_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.env_interp import literally

# Text of several lines, written the way a person would.
_as_block = deferred("ruamel.yaml.scalarstring:LiteralScalarString")

RECIPE = "terrarium.yaml"
ELSEWHERE = (
    "It runs on another machine, and only one that runs with KT itself can be kept"
)
PROMPT = "prompts/system.md"
# In the meta of a session: the folder its team was last saved in.
SAVED_AS = "team_saved_in"


def _session(service: Any, session_id: str) -> tuple[Any, GraphManifest]:
    """The store of a running session, and what it is made of now."""
    engine = service.engine
    store = engine._session_stores.get(session_id)
    if store is None:
        raise NotFoundError("The session does not run on this machine")
    return store, capture_manifest(engine, session_id)


@node_op("raising.team_of")
async def team_of(service: Any, *, session_id: str, workspace: str) -> dict[str, Any]:
    """What its team would be saved as: ``name`` and whether it is ``there`` already.

    A team that was saved in the workspace before, or started from a recipe there, has
    the name of that one; any other the name the user or its recipe gave it, or one of
    what was said.
    """
    store, manifest = _session(service, session_id)
    teams = Path(workspace) / "terrariums"
    started = str((meta_for(service.engine).get(session_id) or {}).get("config_path"))
    meta = await store.run(store.load_meta)
    saved = str(meta.get(SAVED_AS) or "")
    for source in map(Path, (saved, started)):
        folder = source.parent if source.suffix in (".yaml", ".yml") else source
        if folder.parent == teams and (folder / RECIPE).is_file():
            name = folder.name
            break
    else:
        given = str(meta.get("name") or meta.get("terrarium_name") or "")
        name = _as_folder(given or await store.run(title_in, store))
    return {
        "name": name,
        "there": (teams / name / RECIPE).is_file(),
        "creatures": [one.display_name or one.name for one in manifest.creatures],
    }


def _as_set(
    service: Any, items: Iterable[ManifestCreature], defaults: dict[str, Any]
) -> dict[str, AsSet]:
    """Each of the running creatures with what was switched and set for it, by id."""
    return {
        one.creature_id: as_it_is_set(
            one.unpack_config(), service.engine.get_creature(one.creature_id), defaults
        )
        for one in items
    }


def _as_folder(title: str) -> str:
    """A folder name of the words of ``title``."""
    kept = "".join(one if one.isalnum() else " " for one in title.lower())
    return "-".join(kept.split()[:4])[:40] or "team"


@node_op("raising.save_team")
async def save_team(
    service: Any, *, session_id: str, workspace: str, name: str, replace: bool = False
) -> dict[str, Any]:
    """Write the team as ``terrariums/<name>/terrarium.yaml`` of the workspace.

    ``left`` names what a recipe has no place for, as ``{creature, kind, name}``. Raises :class:`ConflictError` for a name that has a recipe, without ``replace``.
    """
    store, manifest = _session(service, session_id)
    folder = Path(workspace) / "terrariums" / _named(name)
    defaults = await asyncio.to_thread(load_defaults, watched=True)
    kept = _as_set(service, manifest.creatures, defaults)

    def write() -> None:
        file = folder / RECIPE
        if file.exists() and not replace:
            raise ConflictError(f"There is a team {name} already")
        folder.mkdir(parents=True, exist_ok=True)
        own = own_configs(manifest, folder, Path(workspace))
        configs = {cid: one.config for cid, one in kept.items()}
        recipe = written_recipe(manifest, own, name=name, configs=configs)
        for member in recipe["terrarium"]["creatures"]:
            if "\n" in (prompt := member.get("system_prompt") or ""):
                member["system_prompt"] = _as_block(prompt)
        save_creature_file(file, recipe)

    await asyncio.to_thread(write)
    await store.run(store.meta.__setitem__, SAVED_AS, str(folder))
    looks = {one.display_name or one.name: one.look for one in manifest.creatures}
    await _keep_looks(service, folder, {k: look for k, look in looks.items() if look})
    left = [
        {"creature": item.display_name or item.name, **one}
        for item in manifest.creatures
        for one in kept[item.creature_id].left
    ]
    return {"name": name, "path": str(folder), "left": left}


def _named(name: str) -> str:
    try:
        return sanitize_name(name)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc


@node_op("raising.creature_from")
async def creature_from(
    service: Any, *, session_id: str, creature_id: str, workspace: str
) -> dict[str, Any]:
    """Make a creature of the workspace from one that runs.

    It descends from the config that one was started with, and has what was changed
    in the session on top; ``left`` names what a config has no place for, as
    ``{kind, name}``. ``conversation`` is a file with what was said, "" when that
    is nothing. In a session of several machines only one that runs here can be made from.
    """
    here = {one.creature_id: one.graph_id for one in service.engine.list_creatures()}
    if creature_id not in here:
        raise NotFoundError(ELSEWHERE)
    # what runs here of a session of several machines has an id of its own
    session_id = here[creature_id]
    store, manifest = _session(service, session_id)
    item = next(c for c in manifest.creatures if c.creature_id == creature_id)
    ws = LocalWorkspace.open(workspace)
    defaults = await asyncio.to_thread(load_defaults, watched=True)
    kept = _as_set(service, [item], defaults)[creature_id]

    def write() -> str:
        wanted = _as_folder(item.display_name or item.name)
        name = free_name(wanted, lambda one: (ws.creatures_dir / one).exists())
        folder = ws.creatures_dir / name
        own = own_configs(manifest, folder, ws.root_path)[creature_id]
        live = kept.config
        config: dict[str, Any] = {"name": name}
        if own.ref:
            config["base_config"] = own.ref
        config |= config_differences(live, own, {})
        # Whom it wrote to is a matter of its team.
        config.pop("output_wiring", None)
        if spawn := spawn_differences(live.spawn, own.config.spawn, None):
            config["spawn"] = spawn
        prompt = config.pop("system_prompt", "")
        if not prompt and own.kept_prompt != own.config.system_prompt:
            # A prompt file of its own would take the place of that part.
            prompt = own.config.system_prompt
        prompts = {PROMPT: prompt} if prompt else {}
        if prompt:
            config["system_prompt_file"] = PROMPT
        ws.save_creature(name, {"config": literally(config), "prompts": prompts})
        ws.creature_made(name)
        return name

    name = await asyncio.to_thread(write)
    if item.look:
        await _keep_looks(service, ws.creatures_dir / name, {"": item.look})
    if not live_exchanges(service.engine.get_creature(creature_id), 1, 1):
        return {"name": name, "conversation": "", "left": kept.left}
    said = studio_folder(default_session_dir(service.engine)) / "conversations"
    file = said / f"{name}.md"
    _type, text = await store.run(build_export, store, session_id, "md", item.name)
    await asyncio.to_thread(_write_text, file, text)
    return {"name": name, "conversation": str(file), "left": kept.left}


async def _keep_looks(service: Any, folder: Path, looks: dict[str, str]) -> None:
    """What is made has the pictures of those it was made from."""
    records = await records_of(service.engine)
    for name, look in looks.items():
        records.keep_look(folder, look, name)
    await asyncio.to_thread(records.save)


def _write_text(file: Path, text: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


__all__ = ["creature_from", "save_team", "team_of"]
