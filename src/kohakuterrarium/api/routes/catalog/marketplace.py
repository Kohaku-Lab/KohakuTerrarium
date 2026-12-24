"""Expose marketplace browsing with admin-gated source and install mutations.

Reads remain public, while source changes, refreshes, and installs require the
configured admin token because they mutate local state or perform outbound work.
"""

import tempfile
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routes.catalog.install_flight import (
    InstallConflictError,
    install_flight,
    install_identity,
)
from kohakuterrarium.api.routes.catalog.packages import installed_answer
from kohakuterrarium.api.routing import Router
from kohakuterrarium.packages.locations import is_package_name
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    InvalidSpecError,
    MarketplaceEntry,
    MarketplaceNotFoundError,
    MarketplaceUnavailableError,
)
from kohakuterrarium.studio.catalog.packages.packages import (
    Installed,
    install_failed,
    install_and_tell,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import hide_logins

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


def _entry_to_dict(entry: MarketplaceEntry) -> dict[str, Any]:
    return {
        "name": entry.name,
        "repo": hide_logins(entry.repo),
        "description": entry.description,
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
    """List packages using first-source-wins deduplication.

    Detail resolution still uses the raw source set so explicit ``@source/name``
    specifications can select shadowed entries.
    """
    try:
        entries = await marketplace.search()
    except MarketplaceUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {
        "packages": [_entry_to_dict(e) for e in entries],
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
async def install_by_spec(req: InstallSpecRequest) -> dict[str, Any]:
    """Resolve and install a package spec, blocking until completion.

    ``notes`` are what there is to tell about the package, each ``text`` and ``said``.
    """
    spec = req.spec.strip()
    if not spec:
        raise HTTPException(400, "spec is required")
    done = await _install(spec, req.name, req.editable)
    return {**installed_answer(done), "spec": hide_logins(spec)}


@router.post("/install-file", dependencies=[Depends(verify_admin_token)])
async def install_file(request: Request, filename: str) -> dict[str, Any]:
    """Install the package in a zip file, which is the body of the request."""
    # The name of the file is that of a package without a manifest.
    name = Path(filename.replace("\\", "/")).name
    if not name.lower().endswith(".zip") or not is_package_name(name):
        raise HTTPException(400, f"{filename} is not a zip file")
    with tempfile.TemporaryDirectory(prefix="kt-upload-") as folder:
        file = Path(folder) / name
        with file.open("wb") as stream:
            async for part in request.stream():
                await run_in_io_executor(stream.write, part)
        return installed_answer(await _install(str(file), None, False))


async def _install(spec: str, name: str | None, editable: bool) -> Installed:
    try:
        return await install_flight.run(
            install_identity(spec, name),
            spec,
            lambda: run_in_io_executor(
                install_and_tell, source=spec, name=name, editable=editable
            ),
        )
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
