"""Merge a terrarium recipe into a running session.

Applies the recipe's channels and creatures into the session's existing
graph (not a fresh one) in the session's working folder, binds each new
creature to the session's store before starting it, and returns the new
creature ids. Store binding and start run inside the engine's recipe
transaction, so a failure rolls the whole merge back without splitting the
graph. The session's creature cap is kept.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.node.sessions.handles import has_session
from kohakuterrarium.studio.sessions.module_defaults import session_defaults
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,
)
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.wording.config_values import PlacedConfigError


@node_op("sessions.apply_recipe")
async def apply_recipe(
    service: Any,
    *,
    session_id: str,
    config_path: str,
    apart: Sequence[str] = (),
    watched: bool = False,
) -> list[str]:
    """Apply ``config_path``'s recipe into ``session_id``; return the added creature ids.

    No creature gets an id of ``apart``. They start with
    the defaults of a new session, ``watched`` or not.

    A relative ``config_path`` resolves against the session's working
    folder. Raises ``NotFoundError`` for an unknown session;
    ``InvalidRequestError`` for an unreadable or empty recipe, or a recipe
    ``root`` joining a graph that already has a privileged node; and the engine's ``ValueError`` for name collisions.
    Every failure leaves the graph as it was.
    """
    engine = service.engine
    if not has_session(engine, session_id):
        raise NotFoundError(f"session {session_id!r} not found")
    graph = engine.get_graph(session_id)

    pwd = session_pwd(service, session_id)
    source: str | Path = config_path
    if pwd and not config_path.startswith("@"):
        local = Path(config_path).expanduser()
        source = local if local.is_absolute() else Path(pwd) / local
    try:
        recipe = load_terrarium_config(source)
    except PlacedConfigError as e:
        raise InvalidRequestError(f"not a valid terrarium recipe: {e}") from e
    if not recipe.creatures and recipe.root is None:
        raise InvalidRequestError(f"{config_path!r} defines no creatures")
    if recipe.root is not None and any(
        engine.get_creature(cid).is_privileged for cid in graph.resident_ids
    ):
        raise InvalidRequestError(
            "the recipe has a root, but this session already has a privileged node"
        )

    recipe.max_creatures = 0
    before = set(graph.creature_ids)

    async def bind_and_start(topo) -> None:
        added = [cid for cid in topo.creature_ids if cid not in before]
        for creature_id in added:
            await attach_session_store_for_creature(
                service, engine.get_creature(creature_id), config_type="agent"
            )
        for creature_id in added:
            await engine.settle(creature_id)
        await engine.start_all(engine.get_creature(one) for one in added)

    created: list[str] = []
    with engine._recipe_identities.apart_from(apart):
        await engine.apply_recipe(
            recipe,
            graph=session_id,
            pwd=pwd,
            strict=False,
            start=False,
            session=False,
            io="hosted",
            created_ids=created,
            on_applied=bind_and_start,
            settings={"defaults": session_defaults(watched)},
        )
    await engine.enroll_members(session_id)
    return created
