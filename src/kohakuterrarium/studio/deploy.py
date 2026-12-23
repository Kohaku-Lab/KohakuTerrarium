"""Controller-side helper for deploying a workspace creature to a worker.

Packages a local creature directory into a hash-verified bundle, pushes it
through ``studio.deploy.push_creature_bundle``, and returns the worker-side path
used to start the deployed creature.

Usage::

    target_path = await deploy_creature_to_node(
        node_handle, Path("./my-creature/")
    )
    info = await service.add_creature(target_path, on_node="worker-1")
"""

import asyncio
from pathlib import Path

from kohakuterrarium.laboratory.bundle import (
    DeployError,
    WireFiles,
    push_bundle,
    read_folder,
    wire_files,
)
from kohakuterrarium.laboratory.config import DEFAULT_REQUEST_TIMEOUT_SECONDS
from kohakuterrarium.laboratory.protocols import LabSender


def _resolve_local(local_path: str | Path) -> Path:
    return Path(local_path).expanduser().resolve()


def _bundle_wire_files(local: Path) -> WireFiles:
    return wire_files(read_folder(local))


async def deploy_creature_to_node(
    sender: LabSender,
    target_node: str,
    local_path: str | Path,
    *,
    name: str | None = None,
    timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
) -> str:
    """Push a creature bundle and return its absolute worker-side path.

    ``name`` defaults to the local directory name. Invalid local input,
    transport errors, conflicts, and partial commits surface as
    :class:`DeployError`.
    """
    local = await asyncio.to_thread(_resolve_local, local_path)
    creature_name = name or local.name
    if not creature_name:
        raise DeployError(f"could not infer creature name from {local}")
    files = await asyncio.to_thread(_bundle_wire_files, local)
    return await push_bundle(sender, target_node, creature_name, files, timeout=timeout)


__all__ = ["DeployError", "deploy_creature_to_node"]
