"""Bring creatures and packages of this computer to another machine of the caller."""

import asyncio
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.routes.catalog.elsewhere import (
    HOST_NODE,
    ask_catalog,
    install_there,
)
from kohakuterrarium.api.routes.catalog.install_flight import (
    InstallConflictError,
    install_flight,
    install_identity,
)
from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.laboratory.bundle import (
    DeployError,
    name_of_files,
    push_bundle,
    read_folder,
    wire_files,
)
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.studio.catalog.packages.packages import installs_again
from kohakuterrarium.studio.manage.afar.brought import Brought, brought_to
from kohakuterrarium.terrarium.recipe.carried import (
    Carried,
    carried_creature,
    carried_recipe,
)
from kohakuterrarium.utils.deferred import deferred

comes_from = deferred("kohakuterrarium.packages.installed.record:comes_from")


def package_of(ref: str) -> str:
    """The package that ``@package/...`` names; empty for a path and the own project."""
    return ref[1:].partition("/")[0].strip() if ref.startswith("@") else ""


async def packages_there(service: Any, node: str) -> set[str]:
    """The names of the packages that ``node`` has."""
    answer = await ask_catalog(service, node, "list", {}, 30.0)
    return {str(one.get("name")) for one in answer.get("packages") or ()}


async def creatures_there(service: Any, node: str) -> list[dict[str, Any]]:
    """The creatures that ``node`` lists itself."""
    found = (await ask_catalog(service, node, "creatures", {}, 10.0)).get("creatures")
    if not isinstance(found, list):
        raise HTTPException(502, f"No creature configs from {node}")
    return found


async def offered_there(
    service: Any, node: str, here: list[dict[str, Any]], *, may_install: bool
) -> list[dict[str, Any]]:
    """What can start on ``node``: its creatures, then those a start brings from here.

    The latter have ``from_here``, and ``installs`` with the package it installs there.
    """
    there, packages = await asyncio.gather(
        creatures_there(service, node), packages_there(service, node)
    )
    known, rows = {row["path"] for row in there}, list(there)
    for row in here:
        package = package_of(row["path"])
        if row["path"] in known:
            continue
        if package and (package in packages or not may_install):
            continue
        more = {"installs": package} if package else {}
        rows.append({**row, "from_here": True, **more})
    return rows


async def bring_package(service: Any, node: str, name: str) -> None:
    """Install a package of this computer on ``node``, in the version it has here.

    One that no other computer can get, a linked one for example, is sent.
    """
    root = await run_in_io_executor(get_package_root, name)
    if root is None:
        raise HTTPException(404, f"Package not found: {name}")
    source = await run_in_io_executor(_found_elsewhere, name)

    async def install() -> dict[str, Any]:
        where = source or await send_package(service, node, name, root)
        return await install_there(service, node, where, None if source else name)

    identity = f"{node}:{install_identity(source or name, name)}"
    try:
        done = await install_flight.run(identity, source or name, install)
    except InstallConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not done["complete"]:
        why = "\n".join(note["text"] for note in done["notes"])
        raise HTTPException(502, f"{node}: {why}")


def _found_elsewhere(name: str) -> str:
    """What installs a package on any computer as it is here; empty for one of this
    computer alone (requires blocking)."""
    return installs_again(name) if comes_from(name) else ""


async def send_package(service: Any, node: str, name: str, root: Path) -> str:
    """Send the folder of a package; its path on ``node``."""
    try:
        files = await run_in_io_executor(lambda: wire_files(read_folder(root)))
        return await push_bundle(service.host, node, name_of_files(name, files), files)
    except DeployError as exc:
        raise HTTPException(502, f"{name} was not sent to {node}: {exc}") from exc


async def bring_creature(
    service: Any,
    node: str,
    ref: str,
    here: Collection[str],
    *,
    may_install: bool,
) -> Brought:
    """Where ``node`` finds the creature ``ref``: its own first, else that of here.

    ``here`` are the creatures this computer lists.
    """
    if node == HOST_NODE or getattr(service, "host", None) is None:
        return Brought(ref)
    if package := package_of(ref):
        await _bring_missing(service, node, {package}, may_install)
        return Brought(ref)
    if ref not in here:
        return Brought(ref)
    if ref in {row["path"] for row in await creatures_there(service, node)}:
        return Brought(ref)
    names = await run_in_io_executor(_packages_in, carried_creature, ref)
    await _bring_missing(service, node, names, may_install)
    try:
        return await brought_to(service, node, ref)
    except DeployError as exc:
        raise HTTPException(502, f"{ref} was not sent to {node}: {exc}") from exc


async def bring_team_packages(
    service: Any, node: str, ref: str, *, may_install: bool
) -> None:
    """Install on ``node`` the packages a recipe of this computer is made of."""
    if node == HOST_NODE or getattr(service, "host", None) is None:
        return
    names = await run_in_io_executor(_packages_in, carried_recipe, ref)
    await _bring_missing(service, node, names, may_install)


def _packages_in(carried: Callable[[str], Carried], ref: str) -> set[str]:
    """The packages that a creature or recipe names, or is in (requires blocking)."""
    own = {package_of(ref)} - {""}
    try:
        return own | carried(ref).packages
    except (DeployError, KTError, ValueError, OSError):
        # The start says what is wrong with it.
        return own


async def _bring_missing(
    service: Any, node: str, names: set[str], may_install: bool
) -> list[str]:
    """Install those of ``names`` that ``node`` lacks and this computer has; those."""
    if not names or not may_install:
        return []
    brought = []
    for name in sorted(names - await packages_there(service, node)):
        if await run_in_io_executor(get_package_root, name) is not None:
            await bring_package(service, node, name)
            brought.append(name)
    return brought


async def bring_for_manager(
    service: Any, node: str, ref: str, is_team: bool
) -> list[str]:
    """Install on ``node`` what a creature or recipe needs there, as a start of the page.

    Returns the packages that were installed. What goes wrong is an error of the
    framework.
    """
    carried = carried_recipe if is_team else carried_creature
    names = await run_in_io_executor(_packages_in, carried, ref)
    try:
        return await _bring_missing(service, node, names, True)
    except HTTPException as exc:
        said = f"{', '.join(sorted(names))} was not installed there: {exc.detail}"
        raise InvalidRequestError(said) from exc


__all__ = [
    "bring_creature",
    "bring_for_manager",
    "bring_package",
    "bring_team_packages",
    "creatures_there",
    "offered_there",
    "package_of",
    "packages_there",
    "send_package",
]
