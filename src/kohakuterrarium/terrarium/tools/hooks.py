"""Studio-supplied hooks for the group tool surface.

The ``terrarium`` layer must not import from ``studio``. Studio instead
registers optional hooks here for session attachment, display-name propagation,
workspace resolution, and the spawnable-creature catalog.

When no hook is registered, calls degrade gracefully:

- :func:`attach_session_store` becomes a no-op (the spawned creature
  still runs, just without persistence).
- :func:`apply_creature_name` falls back to ``creature.name = name``.
- :func:`list_spawnable` returns an empty list (the model's
  ``group_status`` simply omits the catalog).
- :func:`outside_names` is empty and :func:`write_outside` reaches nobody.
- :func:`resolve_workspace` returns ``None`` (workspace-scoped lookups
  fall back to package-only).
- :func:`known_sessions` knows of no session.

This keeps ``terrarium`` runnable in tests and headless usage without
the studio layer present.
"""

import inspect
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import Any, Awaitable, Callable

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# (engine, creature, *, config_path: str = "", config_type: str = "agent") -> None
StoreAttachHook = Callable[..., None | Awaitable[None]]
# (creature, name) -> None
NameApplyHook = Callable[[Any, str], None]
# (workspace) -> list[dict]
SpawnableHook = Callable[[Any], list[dict]]
# (engine, creature) -> Any (workspace handle or None)
WorkspaceResolverHook = Callable[..., Any]
# (engine) -> names of those who can be written to from every graph
OutsideNamesHook = Callable[[Any], list[str]]
# (engine, sender, name, message) -> whether somebody of that name got it
OutsideDeliverHook = Callable[[Any, Any, str, Any], bool]

# (session folders, session ids) -> what is known of each, by id
KnownSessionsHook = Callable[
    [Iterable[Path], Collection[str]], dict[str, dict[str, Any]]
]


_store_attach: StoreAttachHook | None = None
_name_apply: NameApplyHook | None = None
_spawnable: SpawnableHook | None = None
_workspace_resolver: WorkspaceResolverHook | None = None
_outside_names: OutsideNamesHook | None = None
_outside_deliver: OutsideDeliverHook | None = None
_known_sessions: KnownSessionsHook | None = None


def register_store_attach(hook: StoreAttachHook) -> None:
    global _store_attach
    _store_attach = hook


def register_name_apply(hook: NameApplyHook) -> None:
    global _name_apply
    _name_apply = hook


def register_spawnable(hook: SpawnableHook) -> None:
    global _spawnable
    _spawnable = hook


def register_workspace_resolver(hook: WorkspaceResolverHook) -> None:
    global _workspace_resolver
    _workspace_resolver = hook


def register_outside(names: OutsideNamesHook, deliver: OutsideDeliverHook) -> None:
    """Who can be written to from outside its graph, and how."""
    global _outside_names, _outside_deliver
    _outside_names, _outside_deliver = names, deliver


def register_known_sessions(hook: KnownSessionsHook) -> None:
    global _known_sessions
    _known_sessions = hook


async def attach_session_store(
    engine: Any,
    creature: Any,
    *,
    config_path: str = "",
    config_type: str = "agent",
) -> None:
    if _store_attach is None:
        return
    try:
        result = _store_attach(
            engine, creature, config_path=config_path, config_type=config_type
        )
        if inspect.isawaitable(result):
            await result
    except Exception:
        # Never break the spawn, but surface the failure: a creature that
        # fails store attach silently loses its entire session history.
        logger.warning(
            "session store attach failed",
            creature=getattr(creature, "name", "?"),
            config_path=config_path,
            exc_info=True,
        )


def apply_creature_name(creature: Any, name: str) -> None:
    if _name_apply is None:
        creature.name = name
        return
    try:
        _name_apply(creature, name)
    except Exception:
        creature.name = name


def list_spawnable(workspace: Any | None) -> list[dict]:
    if _spawnable is None:
        return []
    try:
        return _spawnable(workspace)
    except Exception:
        return []


def resolve_workspace(engine: Any, creature: Any) -> Any | None:
    if _workspace_resolver is None:
        return None
    try:
        return _workspace_resolver(engine, creature)
    except Exception:
        return None


def known_sessions(
    folders: Iterable[Path], session_ids: Collection[str]
) -> dict[str, dict[str, Any]]:
    """How sessions stand that are, or were, in ``folders``, by id (blocking)."""
    return _known_sessions(folders, session_ids) if _known_sessions else {}


def outside_names(engine: Any) -> list[str]:
    """Names :func:`write_outside` knows; the user's own managers of the whole KT."""
    if _outside_names is None:
        return []
    try:
        return _outside_names(engine)
    except Exception:
        logger.warning("Names outside the group are unknown", exc_info=True)
        return []


def write_outside(engine: Any, sender: Any, name: str, message: Any) -> bool:
    """Send ``message`` to somebody outside the graph; whether ``name`` is known."""
    if _outside_deliver is None:
        return False
    return _outside_deliver(engine, sender, name, message)
