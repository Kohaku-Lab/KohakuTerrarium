"""Expose marketplace browsing with admin-gated source and install mutations.

Reads remain public, while source changes, refreshes, and installs require the
configured admin token because they mutate local state or perform outbound work.
"""

import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.bring import send_package
from kohakuterrarium.api.routes.catalog.elsewhere import HOST_NODE, install_there
from kohakuterrarium.api.routes.catalog.install_flight import (
    InstallConflictError,
    install_flight,
    install_identity,
)
from kohakuterrarium.api.routes.catalog.packages import installed_answer
from kohakuterrarium.api.routing import Router
from kohakuterrarium.packages.locations import is_package_name
from kohakuterrarium.packages.manifest import _load_manifest
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    InvalidSpecError,
    MarketplaceEntry,
    MarketplaceNotFoundError,
    MarketplaceUnavailableError,
)
from kohakuterrarium.packages.sources import unpacked
from kohakuterrarium.studio.catalog.packages.packages import (
    install_failed,
    install_and_tell,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import hide_logins

recommended = deferred("kohakuterrarium.studio.setup.offers:recommended")

logger = get_logger(__name__)

router = Router()


class AddSourceRequest(BaseModel):
    url: str
    alias: str | None = None


class InstallSpecRequest(BaseModel):
    spec: str
    name: str | None = None
    # Marketplace specs cannot be editable because they resolve to git clones.
    editable: bool = False
    on_node: str = HOST_NODE


def _entry_to_dict(entry: MarketplaceEntry) -> dict[str, Any]:
    return {
        "name": entry.name,
        "repo": hide_logins(entry.repo),
        "description": entry.description,
        "description_i18n": entry.description_i18n,
        "tags": list(entry.tags),
        "author": entry.author,
        "license": entry.license,
        "framework": entry.framework,
        "homepage": entry.homepage,
        "source_alias": entry.source_alias,
        "source_url": entry.source_url,
        "versions": [
            {
                "tag": v.tag,
                "released": v.released,
                "framework": v.framework,
                "notes": v.notes,
                "notes_url": v.notes_url,
                "yanked": v.yanked,
                "commit": v.commit,
                "fits": marketplace.fits(entry, v),
            }
            for v in entry.versions
        ],
    }


@router.get("/packages")
async def list_packages() -> dict[str, Any]:
    """List packages using first-source-wins deduplication; ``recommended`` names those
    KT recommends on this machine.

    Detail resolution still uses the raw source set so explicit ``@source/name``
    specifications can select shadowed entries.
    """
    try:
        entries = await marketplace.search()
    except MarketplaceUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {
        "packages": [_entry_to_dict(e) for e in entries],
        "recommended": [offer.package for offer in recommended()],
        "sources": [s.shown() for s in marketplace.list_sources()],
        "unanswered": [
            {**source.shown(), "error": why}
            for source, why in marketplace.unanswered_sources()
        ],
    }


@router.get("/packages/{name}")
async def get_package(name: str) -> dict[str, Any]:
    """Detail view for a single package (resolves to newest non-yanked version)."""
    try:
        entry, version = await marketplace.resolve(f"@{name}")
    except (MarketplaceNotFoundError, IncompatibleFrameworkError) as exc:
        raise HTTPException(404, str(exc)) from exc
    except MarketplaceUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {
        "entry": _entry_to_dict(entry),
        "resolved_version": version.tag,
    }


@router.get("/search")
async def search(
    q: str = "", tag: str | None = None, author: str | None = None
) -> dict[str, Any]:
    """Substring + tag + author filter."""
    try:
        results = await marketplace.search(q, tag=tag, author=author)
    except MarketplaceUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"packages": [_entry_to_dict(e) for e in results]}


@router.post("/refresh", dependencies=[Depends(verify_admin_token)])
async def refresh() -> dict[str, Any]:
    """Refetch every source and replace the on-disk cache.

    Admin gating prevents anonymous callers from repeatedly forcing outbound work.
    """
    try:
        entries = await marketplace.fetch_marketplace(force=True)
    except MarketplaceUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"ok": True, "packages": len(entries)}


@router.get("/sources")
async def get_sources() -> dict[str, Any]:
    """Configured source list (in lookup order)."""
    return {"sources": [s.shown() for s in marketplace.list_sources()]}


@router.post("/sources", dependencies=[Depends(verify_admin_token)])
async def add_source(req: AddSourceRequest) -> dict[str, Any]:
    try:
        added = marketplace.add_source(req.url, alias=req.alias)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "added": added.shown(),
        "sources": [s.shown() for s in marketplace.list_sources()],
    }


@router.delete("/sources", dependencies=[Depends(verify_admin_token)])
async def remove_source(target: str) -> dict[str, Any]:
    """Remove a source by URL or alias supplied as a query parameter.

    URLs contain slashes, so a query parameter handles both URLs and aliases without
    ambiguous path routing.
    """
    if not marketplace.remove_source(target):
        raise HTTPException(404, f"No source matches {hide_logins(target)!r}")
    return {"sources": [s.shown() for s in marketplace.list_sources()]}


@router.post("/install", dependencies=[Depends(verify_admin_token)])
async def install_by_spec(
    req: InstallSpecRequest, service: Any = Depends(get_service)
) -> dict[str, Any]:
    """Resolve and install a package spec, blocking until completion.

    With ``on_node`` that machine gets the package, from the libraries it knows.
    ``notes`` are what there is to tell about the package, each ``text`` and ``said``.
    """
    spec = req.spec.strip()
    if not spec:
        raise HTTPException(400, "spec is required")

    async def install() -> dict[str, Any]:
        if req.on_node != HOST_NODE:
            return await install_there(
                service, req.on_node, spec, req.name, req.editable
            )
        return await _install_here(spec, req.name, req.editable)

    done = await _once(install, req.on_node, spec, req.name)
    return {**done, "spec": hide_logins(spec)}


@router.post("/install-file", dependencies=[Depends(verify_admin_token)])
async def install_file(
    request: Request,
    filename: str,
    on_node: str = HOST_NODE,
    service: Any = Depends(get_service),
) -> dict[str, Any]:
    """Install the package in a zip file, which is the body of the request, on this
    machine or ``on_node``."""
    # The name of the file is that of a package without a manifest.
    name = Path(filename.replace("\\", "/")).name
    if not name.lower().endswith(".zip") or not is_package_name(name):
        raise HTTPException(400, f"{filename} is not a zip file")
    with tempfile.TemporaryDirectory(prefix="kt-upload-") as folder:
        file = Path(folder) / name
        with file.open("wb") as stream:
            async for part in request.stream():
                await run_in_io_executor(stream.write, part)

        async def install() -> dict[str, Any]:
            if on_node != HOST_NODE:
                return await _send_zip(service, on_node, str(file))
            return await _install_here(str(file), None, False)

        return await _once(install, on_node, str(file), None)


async def _install_here(spec: str, name: str | None, editable: bool) -> dict[str, Any]:
    return installed_answer(
        await run_in_io_executor(
            install_and_tell, source=spec, name=name, editable=editable
        )
    )


async def _send_zip(service: Any, node: str, file: str) -> dict[str, Any]:
    """Send the package in a zip file of this computer to ``node`` and install it."""
    opened = unpacked(file)
    root = await run_in_io_executor(opened.__enter__)
    try:
        manifest = await run_in_io_executor(_load_manifest, root)
        name = str(manifest.get("name") or root.name)
        there = await send_package(service, node, name, root)
        return await install_there(service, node, there, name)
    finally:
        await run_in_io_executor(opened.__exit__, None, None, None)


async def _once(
    install: Callable[[], Awaitable[dict[str, Any]]],
    node: str,
    spec: str,
    name: str | None,
) -> dict[str, Any]:
    """Run ``install`` or join the same one, with the status code of each failure."""
    identity = install_identity(spec, name)
    if node != HOST_NODE:
        identity = f"{node}:{identity}"
    try:
        return await install_flight.run(identity, spec, install)
    except HTTPException:
        raise
    except InstallConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (MarketplaceNotFoundError, InvalidSpecError) as exc:
        raise HTTPException(404, str(exc)) from exc
    except IncompatibleFrameworkError as exc:
        raise HTTPException(409, str(exc)) from exc
    except MarketplaceUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        # Editable mode is valid only for local paths, not resolved marketplace clones.
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.error("Marketplace install failed", spec=spec, error=str(exc))
        raise HTTPException(500, install_failed(exc)) from exc
