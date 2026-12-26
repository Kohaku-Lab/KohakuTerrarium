"""Compensation helpers for distributed cluster resume failures."""

import asyncio
from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from kohakuterrarium.api.routes.persistence.resume.remote import (
    RemoteMirrorSnapshot,
    rollback_remote_workspace_meta,
)
from kohakuterrarium.errors import error_text
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.record import (
    GraphHeld,
    held_before,
    put_back,
)
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_MISSING = object()


@dataclass(frozen=True)
class ControllerStateSnapshot:
    """Controller registry and routing values replaced by one adoption."""

    session_id: str
    registry_value: Any
    home_values: dict[str, Any]


def snapshot_controller_state(
    service,
    session_id: str,
    creature_ids: Iterable[str],
) -> ControllerStateSnapshot:
    """Capture exact controller values before publishing resumed state."""
    registry = lifecycle.meta_for(service)
    previous = registry.get(session_id, _MISSING)
    if previous is not _MISSING:
        previous = deepcopy(previous)
    home = getattr(service, "_home", None)
    home_values: dict[str, Any] = {}
    if isinstance(home, dict):
        for creature_id in creature_ids:
            value = home.get(creature_id, _MISSING)
            home_values[creature_id] = (
                _MISSING if value is _MISSING else deepcopy(value)
            )
    return ControllerStateSnapshot(session_id, previous, home_values)


@dataclass(frozen=True)
class RecordBefore:
    """What the record held of a saved session before its resume."""

    path: Path
    held: GraphHeld


def record_before(service: Any, path: Path) -> RecordBefore:
    """Capture what the record holds of the session in ``path``."""
    return RecordBefore(path, held_before(service, normalize_session_stem(path)))


async def _undo_here(
    service: Any, session_ids: Iterable[str], before: Iterable[RemoteMirrorSnapshot]
) -> list[str]:
    """Stop what resumed on this computer, and have its files name their machines."""
    errors: list[str] = []
    for session_id in session_ids:
        try:
            await ask_here(service, "sessions.stop", session_id=session_id)
        except BaseException as exc:
            errors.append(f"rollback {session_id} on {HOST_NODE}: {error_text(exc)}")
    for saved in before:
        try:
            await asyncio.to_thread(rollback_remote_workspace_meta, saved)
        except BaseException as exc:
            errors.append(f"rollback {saved.path}: {error_text(exc)}")
    return errors


async def rollback_cluster_resume(service: Any, *args: Any, **kwargs: Any) -> list[str]:
    """Undo a resume that failed; what could not be undone is logged and given.

    Goes to its end also when the caller is cancelled, who is cancelled after it. Takes
    what :func:`_undo` takes.
    """
    return await finish_owned(_undo(service, *args, **kwargs))


async def _undo(
    service,
    resumed: dict[str, tuple[str, dict, str]],
    registered_session_ids: list[str],
    connected_pairs: list[tuple[str, str]],
    mirror_snapshots: Iterable[Any] = (),
    controller_snapshots: Iterable[ControllerStateSnapshot] = (),
    saved_before: Iterable[RemoteMirrorSnapshot] = (),
    records: Mapping[str, RecordBefore] = MappingProxyType({}),
) -> list[str]:
    """Best-effort cleanup in reverse side-effect order.

    ``records`` has, by the keys of ``resumed``, what the record held before. A session
    that was deleted meanwhile is not put back.
    """
    errors: list[str] = []
    for left, right in reversed(connected_pairs):
        try:
            await service.disconnect(left, right, channel="default")
        except BaseException as exc:
            errors.append(f"disconnect {left}/{right}: {error_text(exc)}")

    here = [sid for sid, _meta, node in resumed.values() if node == HOST_NODE]
    errors += await _undo_here(service, here, saved_before)

    snapshots = tuple(controller_snapshots)
    registry = lifecycle.meta_for(service)
    home = getattr(service, "_home", None)
    snapped_ids = {snapshot.session_id for snapshot in snapshots}
    for snapshot in reversed(snapshots):
        if snapshot.registry_value is _MISSING:
            registry.pop(snapshot.session_id, None)
        else:
            registry[snapshot.session_id] = deepcopy(snapshot.registry_value)
        if isinstance(home, dict):
            for creature_id, previous in snapshot.home_values.items():
                if previous is _MISSING:
                    home.pop(creature_id, None)
                else:
                    home[creature_id] = deepcopy(previous)
    for session_id in reversed(registered_session_ids):
        if session_id not in snapped_ids:
            registry.pop(session_id, None)

    for snapshot in reversed(tuple(mirror_snapshots)):
        try:
            await asyncio.to_thread(rollback_remote_workspace_meta, snapshot)
        except BaseException as exc:
            errors.append(
                f"rollback mirror {getattr(snapshot, 'path', '?')}: {error_text(exc)}"
            )

    host = getattr(service, "_host", None) or getattr(service, "host", None)
    for _original_sid, (new_sid, _new_meta, node) in reversed(list(resumed.items())):
        if node == HOST_NODE:
            continue
        try:
            if host is None:
                raise RuntimeError("multi-node service host is unavailable")
            response = await host.request(
                to_node=node,
                namespace="terrarium.session",
                type="rollback_resume",
                body={"graph_id": new_sid},
                timeout=60.0,
            )
            if not isinstance(response, dict) or response.get("ok") is not True:
                raise RuntimeError(f"invalid rollback response: {response!r}")
        except BaseException as exc:
            errors.append(f"rollback {new_sid} on {node}: {error_text(exc)}")

    before = [records[sid] for sid in resumed if sid in records]
    kept = await asyncio.to_thread(lambda: [one for one in before if one.path.exists()])
    links = getattr(service, "_cluster_links", None)
    resumed_ids = {new_sid for new_sid, _new_meta, _node in resumed.values()}
    if isinstance(links, set):
        forget_graphs(service, resumed_ids)
    elif isinstance(links, dict):
        for new_sid, _new_meta, _node in resumed.values():
            links.pop(new_sid, None)
    for one in kept:
        put_back(service, one.held)
    if errors:
        logger.warning("a resume was not undone whole", errors=errors)
    return errors


__all__ = [
    "ControllerStateSnapshot",
    "RecordBefore",
    "record_before",
    "rollback_cluster_resume",
    "snapshot_controller_state",
]
