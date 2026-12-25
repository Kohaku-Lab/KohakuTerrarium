"""Rebuilds the graph manifest of a team that was saved without one.

Of a hand-built team only the first config is known. That of a team whose recipe is on
another computer is read once the user allows it; until then its members have their
conversation, their last system prompt and the tools of a new creature.
"""

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.agent.history.selection import PROMPT_EDITS_STATE_KEY
from kohakuterrarium.core.config.foreign.parts import parts_of, recipe_part
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import KTError, SessionNotResumableError
from kohakuterrarium.session.creature_ids import (
    _clean_creature_name,
    _decode_creature_name,
    _safe_creature_id,
)
from kohakuterrarium.session.own.parts import Known, vouch
from kohakuterrarium.session.own.resuming import (
    CONFIG,
    building_known,
    readable,
    unread_sources,
)
from kohakuterrarium.session.resume.resume import _open_store_with_migration
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.terrarium.config import is_recipe, load_terrarium_config
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    MANIFEST_KIND,
    MANIFEST_VERSION,
    load_manifest,
    parse_manifest,
    save_manifest,
)
from kohakuterrarium.terrarium.graph.snapshot import META_KEY as TOPOLOGY_KEY
from kohakuterrarium.terrarium.graph.topology import new_graph_id
from kohakuterrarium.terrarium.recipe.again import (
    CHANNELS,
    MEMBERS,
    first_again,
    team_again,
)
from kohakuterrarium.terrarium.runtime_prompt import strip_group_section
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Beside the prompt edits of a member: the prompt that stands for the one of its config.
_STANDS_IN = "prompt_stands_in"


async def rebuild_lost_manifest(path: Path, meta: dict[str, Any], known: Known) -> bool:
    """Give a team a manifest made from its records, when no recipe can describe it.

    Such a file names the config of its first creature only, or a recipe on a computer
    that is not ``known``, which is not read. Returns whether the
    session has a manifest now, in a new file if this one is of an older format; one
    of any other recipe, or without any config, is left alone.
    ``meta`` is the file's metadata as read before.
    """
    if not _unread(meta, known):
        if meta.get("config_type") != "terrarium":
            return False
        if await asyncio.to_thread(_first_config, meta, known) is None:
            return False
    store = await open_owned_store(_open_store_with_migration, path, writer_lock=True)
    try:
        return await store.run(_rebuild, store, known)
    finally:
        store.close(update_status=False)


async def read_unread_recipe(
    path: Path, meta: dict[str, Any], known: Known, *, must: bool = False
) -> bool:
    """Give the members of a team what its recipe says, once that may be read.

    Returns whether it was read. A computer that does not answer leaves them as they are,
    or with ``must`` raises :class:`SessionNotResumableError`.
    """
    sources = [one for one in unread_sources(meta) if known.has(recipe_part(one))]
    if not sources:
        return False
    store = await open_owned_store(_open_store_with_migration, path, writer_lock=True)
    try:
        await store.run(_read_again, store, sources[0])
    except (OSError, ValueError, KTError) as exc:
        if must:
            said = f"The files of this session could not be read at {sources[0]}: {exc}"
            raise SessionNotResumableError(said) from exc
        logger.warning("Recipe of a session not read", path=sources[0], error=str(exc))
        return False
    finally:
        store.close(update_status=False)
    return True


def _read_again(store: SessionStore, source: str) -> None:
    before, meta = load_manifest(store), store.load_meta()
    if meta.get(MEMBERS) or is_recipe(source):
        now = team_again(before, meta, load_terrarium_config(source), source)
    else:
        now = first_again(before, Path(source))
    members = tuple(
        replace(
            one,
            injected_runtime=tuple(
                each for each in one.injected_runtime if each != CONFIG
            ),
        )
        for one in now.manifest.creatures
    )
    for one in members:
        # Who allowed the file allowed what it names.
        vouch(store, parts_of(one.config_snapshot))
    for name in now.reread:
        key = f"{name}:{PROMPT_EDITS_STATE_KEY}"
        stood_in = store.state.pop(f"{name}:{_STANDS_IN}", None)
        if stood_in and json.loads(store.state.get(key) or "{}") == json.loads(
            stood_in
        ):
            store.state.pop(key, None)
    save_manifest(
        store, replace(now.manifest, creatures=members, revision=before.revision + 1)
    )
    for key, value in now.meta.items():
        if value is None:
            store.meta.pop(key, None)
        else:
            store.meta[key] = value


def _unread(meta: dict[str, Any], known: Known) -> str:
    """The recipe or config of a session that is not read until the user allows it."""
    waits = (one for one in unread_sources(meta) if not known.has(recipe_part(one)))
    return next(waits, "")


def _rebuild(store: SessionStore, known: Known) -> bool:
    meta = store.load_meta()
    if meta.get(MANIFEST_KEY) is not None:
        return True
    said = [str(one["name"]) for one in meta.get(MEMBERS) or () if one.get("name")]
    names = list(dict.fromkeys(meta.get("agents") or said))
    unread = _unread(meta, known)
    first = None if unread else _first_config(meta, known)
    if not (first or unread) or not names or not meta.get("pwd"):
        return False

    topology = meta.get(TOPOLOGY_KEY) or _said_wiring(meta)
    channels = topology.get("channels") or []
    edges = {kind: topology.get(f"{kind}_edges") or {} for kind in ("listen", "send")}
    ids = _saved_ids(names, [meta.get("session_id"), *edges["listen"], *edges["send"]])
    known = {channel["name"] for channel in channels}
    creatures = []
    for name in names:
        is_first = first is not None and name == names[0]
        if not is_first:
            _keep_prompt(store, name)
        creatures.append(
            {
                "creature_id": ids[name],
                "name": name,
                "config_snapshot": (
                    first if is_first else pack_agent_config(AgentConfig(name=name))
                ),
                "source_ref": (
                    unread or ((meta.get("config_path") or None) if is_first else None)
                ),
                "pwd": meta["pwd"],
                "is_privileged": True,
                "injected_runtime": [] if is_first else [CONFIG],
            }
        )
    manifest = parse_manifest(
        {
            "kind": MANIFEST_KIND,
            "version": MANIFEST_VERSION,
            "revision": 1,
            "graph_id": new_graph_id(),
            "creatures": creatures,
            "channels": [
                {**one, "creator": _if_among(one.get("creator"), ids.values())}
                for one in channels
            ],
            **{
                kind: [
                    [cid, channel]
                    for cid, wired in of_kind.items()
                    if cid in ids.values()
                    for channel in wired
                    if channel in known
                ]
                for kind, of_kind in edges.items()
            },
        }
    )
    save_manifest(store, manifest)
    logger.info("graph manifest rebuilt", path=str(store.path), creatures=len(names))
    return True


def _said_wiring(meta: dict[str, Any]) -> dict[str, Any]:
    """The channels and the wiring of a recipe as the session tells them, by name."""
    members = meta.get(MEMBERS) or ()
    edges = {
        f"{kind}_edges": {str(one.get("name")): one.get(kind) or () for one in members}
        for kind in ("listen", "send")
    }
    channels = [
        {"name": one["name"], "description": one.get("description") or ""}
        for one in meta.get(CHANNELS) or ()
        if one.get("name")
    ]
    return {"channels": channels, **edges}


def _first_config(meta: dict[str, Any], known: Known) -> dict[str, Any] | None:
    """The config of the creature that began the session; None for a recipe."""
    with building_known(known):
        source = readable(meta.get("config_path"))
    if not source:
        return meta.get("config_snapshot") or None
    try:
        if load_terrarium_config(source).creatures:
            return None
    except (OSError, ValueError, KTError):
        logger.debug("not a recipe", path=source)
    try:
        return pack_agent_config(load_agent_config(source))
    except (OSError, ValueError, KTError):
        return None


def _saved_ids(names: list[str], found: list[Any]) -> dict[str, str]:
    """The id each creature had where a record tells it, else a new one."""
    told = {
        _decode_creature_name(cid): cid for cid in found if isinstance(cid, str) and cid
    }
    return {
        name: told.pop(_clean_creature_name(name), None) or _safe_creature_id(name)
        for name in names
    }


def _if_among(creature_id: Any, ids: Any) -> str | None:
    return creature_id if creature_id in ids else None


def _keep_prompt(store: SessionStore, name: str) -> None:
    """Have a creature without its config keep the system prompt it had last."""
    key = f"{name}:{PROMPT_EDITS_STATE_KEY}"
    if store.state.get(key):
        return
    prompt = next(
        (
            message.get("content")
            for message in store.load_conversation(name) or ()
            if message.get("role") == "system"
        ),
        None,
    )
    if isinstance(prompt, str) and prompt:
        edits = json.dumps({"replaced": strip_group_section(prompt), "added": []})
        store.state[key] = store.state[f"{name}:{_STANDS_IN}"] = edits


__all__ = ["read_unread_recipe", "rebuild_lost_manifest"]
