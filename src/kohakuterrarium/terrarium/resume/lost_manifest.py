"""Rebuilds the graph manifest of a hand-built team that was saved without one."""

import asyncio
import json
from pathlib import Path
from typing import Any

from kohakuterrarium.core.agent.history.selection import PROMPT_EDITS_STATE_KEY
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.own.parts import Known
from kohakuterrarium.session.own.resuming import building_known, readable
from kohakuterrarium.session.resume.resume import _open_store_with_migration
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.creature.ids import (
    _clean_creature_name,
    _decode_creature_name,
    _safe_creature_id,
)
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    MANIFEST_KIND,
    MANIFEST_VERSION,
    parse_manifest,
    save_manifest,
)
from kohakuterrarium.terrarium.graph.snapshot import META_KEY as TOPOLOGY_KEY
from kohakuterrarium.terrarium.graph.topology import new_graph_id
from kohakuterrarium.terrarium.resume.not_restored import CONFIG
from kohakuterrarium.terrarium.runtime_prompt import strip_group_section
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def rebuild_lost_manifest(path: Path, meta: dict[str, Any], known: Known) -> bool:
    """Give a team that no recipe describes a manifest made from its records.

    Such a file names the config of its first creature only. Returns whether the
    session has a manifest now, in a new file if this one is of an older format; one
    of a recipe, or without any config, is left alone.
    ``meta`` is the file's metadata as read before; a config on a computer that is not
    ``known`` is not read.
    """
    if meta.get("config_type") != "terrarium":
        return False
    if await asyncio.to_thread(_first_config, meta, known) is None:
        return False
    store = await open_owned_store(_open_store_with_migration, path, writer_lock=True)
    try:
        return await store.run(_rebuild, store, known)
    finally:
        store.close(update_status=False)


def _rebuild(store: SessionStore, known: Known) -> bool:
    meta = store.load_meta()
    if meta.get(MANIFEST_KEY) is not None:
        return True
    names = list(dict.fromkeys(meta.get("agents") or ()))
    first = _first_config(meta, known)
    if first is None or not names or not meta.get("pwd"):
        return False

    topology = meta.get(TOPOLOGY_KEY) or {}
    channels = topology.get("channels") or []
    edges = {kind: topology.get(f"{kind}_edges") or {} for kind in ("listen", "send")}
    ids = _saved_ids(names, [meta.get("session_id"), *edges["listen"], *edges["send"]])
    known = {channel["name"] for channel in channels}
    creatures = []
    for name in names:
        is_first = name == names[0]
        if not is_first:
            _keep_prompt(store, name)
        creatures.append(
            {
                "creature_id": ids[name],
                "name": name,
                "config_snapshot": (
                    first if is_first else pack_agent_config(AgentConfig(name=name))
                ),
                "source_ref": (meta.get("config_path") or None) if is_first else None,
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
        edits = {"replaced": strip_group_section(prompt), "added": []}
        store.state[key] = json.dumps(edits)


__all__ = ["rebuild_lost_manifest"]
