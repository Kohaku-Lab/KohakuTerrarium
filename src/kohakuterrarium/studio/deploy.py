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
import hashlib
from pathlib import Path

from kohakuterrarium.laboratory.bundle import (
    BundleConflictError,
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


def _own_folder(name: str, files: WireFiles) -> str:
    """A folder name for these files only."""
    listed = "".join(f"{rel}\0{files[rel][0]}\n" for rel in sorted(files))
    return f"{name}-{hashlib.sha256(listed.encode()).hexdigest()[:12]}"


async def deploy_creature_to_node(
    sender: LabSender,
    target_node: str,
    local_path: str | Path,
    *,
    name: str | None = None,
    timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
) -> str:
    """Push a creature bundle and return its absolute worker-side path.

    ``name`` is the folder there and defaults to the local directory name. When it
    holds other files under the same names, which a creature there may use, the
    bundle gets a folder of its own beside it, with what creatures wrote there since.
    Invalid local input, transport errors and partial commits surface as
    :class:`DeployError`.
    """
    local = await asyncio.to_thread(_resolve_local, local_path)
    creature_name = name or local.name
    if not creature_name:
        raise DeployError(f"could not infer creature name from {local}")
    files = await asyncio.to_thread(_bundle_wire_files, local)
    try:
        return await push_bundle(
            sender, target_node, creature_name, files, timeout=timeout
        )
    except BundleConflictError:
        own = _own_folder(creature_name, files)
        return await push_bundle(
            sender, target_node, own, files, keep_changed=True, timeout=timeout
        )


__all__ = ["DeployError", "deploy_creature_to_node"]
