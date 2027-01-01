"""Start Studio terrarium sessions on a selected laboratory worker."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.laboratory.bundle import (
    DeployError,
    name_of_files,
    push_bundle,
    wire_files,
)
from kohakuterrarium.llm.profiles.access import normalize_capabilities
from kohakuterrarium.studio.manage.afar.brought import noted_as_sent
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.module_defaults import (
    initialize_modules,
    session_defaults,
)
from kohakuterrarium.studio.sessions.registry import meta_for, registry_for
from kohakuterrarium.studio.sessions.started_elsewhere import started_as
from kohakuterrarium.studio.sessions.undone_start import cut_off_told, undone_on_failure
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.multi_node.claims import choose_for_recipe, claim_ids
from kohakuterrarium.terrarium.multi_node.routing import ids_elsewhere
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.recipe.carried import Carried, carried_recipe
from kohakuterrarium.terrarium.recipe.loader import recipe_names
from kohakuterrarium.terrarium.recipe.models import recipe_models
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def start_remote_terrarium(
    service: MultiNodeTerrariumService,
    *,
    config_path: str | None,
    name: str | None,
    pwd: str | None,
    llm: str | None,
    on_node: str,
    watched: bool = False,
    placed: dict[str, Any] | None = None,
) -> Session:
    """Deploy and apply one complete recipe on one explicitly selected worker."""
    if on_node == "_host":
        raise ValueError("Lab recipe deployment requires an explicit worker node")
    if on_node not in service.connected_nodes():
        raise KeyError(f"worker node {on_node!r} is not connected")
    if not config_path:
        raise ValueError("remote recipe deployment requires config_path")

    carried = await asyncio.to_thread(_carried, config_path)
    files = await asyncio.to_thread(wire_files, carried.files)
    folder = name_of_files(f"recipe-{PurePosixPath(carried.path).stem}", files)
    root = await push_bundle(service.host, on_node, folder, files, keep_changed=True)
    await noted_as_sent(service, config_path, folder)

    defaults = session_defaults(watched)
    remote_service = service.service_for(on_node)
    recipe = load_terrarium_config(config_path)
    models = await asyncio.to_thread(recipe_models, recipe)
    choose = choose_for_recipe(recipe_names(recipe))
    wished = (name or "").strip() or recipe.name
    with _free_name(service, wished) as session_name:
        with claim_ids(service) as claim:
            taken_ids = await claim.take(on_node, choose)
            with cut_off_told(service, on_node, asked=False):
                graph, creatures = await remote_service.apply_recipe(
                    f"{root}/{carried.path}",
                    deployed=root,
                    pwd=pwd,
                    llm=llm,
                    persist=True,
                    taken_ids=taken_ids,
                    models=models,
                    defaults=defaults,
                    session_name=session_name,
                    placed=placed,
                )
            # A worker too old to do so leaves the defaults and the start to the host.
            staged = bool(defaults) and not all(one.prepared for one in creatures)
            registered_ids: list[str] = []

            async def undo() -> None:
                try:
                    await remote_service.discard_recipe(graph.graph_id)
                except Exception:
                    # One that is away removes them when it is back.
                    for creature_id in registered_ids:
                        with suppress(KeyError):
                            await service.remove_creature(creature_id)
                    raise
                for creature_id in registered_ids:
                    service.forget_creature(creature_id)

            with cut_off_told(service, on_node):
                async with undone_on_failure(undo):
                    elsewhere = await ids_elsewhere(service, on_node)
                    collisions = [
                        c.creature_id for c in creatures if c.creature_id in elsewhere
                    ]
                    if collisions:
                        raise ValueError(
                            f"remote recipe creature_id collision: {collisions[0]!r}"
                        )
                    for creature in creatures:
                        service.take_in(creature, on_node)
                        registered_ids.append(creature.creature_id)
                    if staged:
                        for creature in creatures:
                            await initialize_modules(
                                service, creature.creature_id, defaults
                            )
                        with cut_off_told(service, on_node):
                            for creature in creatures:
                                await service.start_creature(creature.creature_id)
            created_at = datetime.now(timezone.utc).isoformat()
        session_name = started_as(service, graph.graph_id, session_name)
        await _tell_name(service, on_node, graph.graph_id, session_name)
        meta_for(service)[graph.graph_id] = {
            "session_id": graph.graph_id,
            "name": session_name,
            "kind": "terrarium",
            "status": "running",
            "pwd": (creatures[0].pwd if creatures else "") or pwd or "",
            "created_at": created_at,
            "on_node": on_node,
            "creature_id": creatures[0].creature_id if creatures else None,
            "creature_name": creatures[0].name if creatures else "",
            "creature_ids": [creature.creature_id for creature in creatures],
            "creatures": [creature.name for creature in creatures],
        }
    return Session(
        session_id=graph.graph_id,
        name=session_name,
        creatures=[
            {
                "creature_id": creature.creature_id,
                "name": creature.name,
                "home_node": on_node,
                # CreatureInfo capabilities pass straight through; older
                # workers omit the field and default to "fully capable".
                "capabilities": normalize_capabilities(
                    getattr(creature, "capabilities", None)
                ),
            }
            for creature in creatures
        ],
        channels=[{"name": channel} for channel in sorted(graph.channels)],
        created_at=created_at,
        config_path=config_path,
        pwd=pwd or "",
        has_root=any(creature.is_privileged for creature in creatures),
        home_node=on_node,
    )


def _carried(config_path: str) -> Carried:
    """The recipe with what it names; a file that cannot be sent is said (blocking)."""
    try:
        return carried_recipe(config_path)
    except DeployError as exc:
        raise InvalidRequestError(str(exc)) from exc


@contextmanager
def _free_name(service: MultiNodeTerrariumService, wished: str) -> Iterator[str]:
    """``wished``, with a number when a running session is called so.

    No other start gets the name before the block ends.
    """
    starting = registry_for(service).starting
    taken = starting | {entry.get("name") for entry in meta_for(service).values()}
    name, number = wished, 2
    while name in taken:
        name, number = f"{wished} #{number}", number + 1
    starting.add(name)
    try:
        yield name
    finally:
        starting.discard(name)


async def _tell_name(
    service: MultiNodeTerrariumService, on_node: str, session_id: str, name: str
) -> None:
    """Have the worker show the session's name; what splits off is called after it."""
    # As one of a team, a creature that is alone in it keeps its own name.
    args = {"session_id": session_id, "name": name, "in_team": True}
    try:
        await service.node_call("sessions.rename", args, node=on_node)
    except Exception as exc:  # noqa: BLE001 - an older worker goes on without it
        logger.info("the worker does not know the session's name", error=str(exc))
