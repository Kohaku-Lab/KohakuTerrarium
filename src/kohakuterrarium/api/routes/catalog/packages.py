"""List, manage, browse, and edit packages through the Studio catalog.

The same router serves both ``/api/catalog/packages`` and the compatible
``/api/registry`` prefix.
"""

import hashlib
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog._deps import about_package
from kohakuterrarium.api.routes.catalog.elsewhere import (
    HOST_NODE,
    INSTALL_SECONDS,
    ask_catalog,
    package_answer,
)
from kohakuterrarium.api.routes.catalog.bring import bring_package
from kohakuterrarium.api.routes.catalog.install_flight import (
    InstallConflictError,
    install_flight,
    install_identity,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import (
    is_package_name,
    packages_dir,
    project_dir,
)
from kohakuterrarium.studio.catalog.packages.packages import (
    NEWEST,
    SKIPPED,
    Installed,
    install_and_tell,
    install_failed,
    uninstall_package_op,
    update_all_and_tell,
    update_and_tell,
)
from kohakuterrarium.studio.catalog.packages.scan import scan_catalog
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all, write_user_file
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

_open_workspace = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)

updatable = deferred("kohakuterrarium.packages.installed.newer:updatable")
in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

logger = get_logger(__name__)

router = Router()


class InstallRequest(BaseModel):
    """Request body for installing a package."""

    url: str
    name: str | None = None


class UninstallRequest(BaseModel):
    """Request body for uninstalling a package."""

    name: str
    on_node: str = HOST_NODE


class BringRequest(BaseModel):
    """Request body for installing a package of this computer on another machine."""

    name: str
    on_node: str


class FileEntry(BaseModel):
    path: str  # Package-root-relative path exposed to clients.
    size: int
    mtime: float
    is_dir: bool


class FileContent(BaseModel):
    content: str
    sha256: str
    encoding: Literal["utf-8", "binary"]


class FileWrite(BaseModel):
    content: str
    sha256_expected: str | None = None  # Rejects writes against stale content.


class PartToCopy(BaseModel):
    kind: str  # "creatures", or the kind of a module.
    name: str


# The name of the local project where a package is named.
# In place of a package's name: the server's project, and the caller's where it is another.
LOCAL_PROJECT = "@"
OWN_PROJECT = "@mine"

_TEXT_SUFFIXES = {
    ".yaml",
    ".yml",
    ".json",
    ".md",
    ".markdown",
    ".txt",
    ".py",
    ".toml",
    ".ini",
    ".cfg",
    ".jinja",
    ".jinja2",
    ".j2",
    ".sh",
    ".html",
    ".css",
    ".js",
}


@router.get("")
async def list_local():
    """List installed catalog entries without blocking the event loop."""
    entries = await run_in_io_executor(scan_catalog)
    return [entry.as_registry_dict() for entry in entries]


@router.get("/newer")
async def list_newer():
    """The packages that an update of all brings forward, as far as KT knows; a git
    repository has no ``version``."""
    found = await run_in_io_executor(updatable)
    return {"packages": [{"name": n, "version": v} for n, v in found.items()]}


@router.post("/install", dependencies=[Depends(verify_admin_token)])
async def install(req: InstallRequest):
    """Install a package; ``notes`` are what there is to tell about it."""
    try:
        done = await install_flight.run(
            install_identity(req.url, req.name),
            req.url,
            lambda: run_in_io_executor(install_and_tell, source=req.url, name=req.name),
        )
        return installed_answer(done)
    except InstallConflictError as e:
        raise HTTPException(409, f"Install failed: {e}")
    except Exception as e:
        logger.error("Install failed", url=req.url, error=str(e))
        raise HTTPException(400, install_failed(e))


def installed_answer(done: Installed) -> dict:
    """What the page gets for a package installed on this machine."""
    told = {"complete": done.complete, "notes": done.told()}
    return package_answer(done.name, told)


@router.post("/uninstall", dependencies=[Depends(verify_admin_token)])
async def uninstall(req: UninstallRequest, service: Any = Depends(get_service)):
    """Uninstall a package by name, from this machine or ``on_node``; ``notes`` say
    where changed files of it are kept."""
    if req.on_node != HOST_NODE:
        body = {"name": req.name}
        done = await ask_catalog(service, req.on_node, "uninstall", body, 60.0)
        removed, answer = done.get("removed"), package_answer(req.name, done)
    else:
        report = Report()
        removed = await run_in_io_executor(
            uninstall_package_op, req.name, report=report
        )
        answer = installed_answer(Installed(req.name, report.notes))
    if not removed:
        raise HTTPException(404, f"Package not found: {req.name}")
    return {**answer, "status": "uninstalled"}


@router.post("/bring", dependencies=[Depends(verify_admin_token)])
async def bring(req: BringRequest, service: Any = Depends(get_service)):
    """Install a package of this computer on ``on_node``, as it is here."""
    await bring_package(service, req.on_node, req.name)
    return {"status": "installed", "name": req.name, "on_node": req.on_node}


@router.post("/{name}/update", dependencies=[Depends(verify_admin_token)])
async def update_one(
    name: str, on_node: str = HOST_NODE, service: Any = Depends(get_service)
):
    """Update a package of this machine or ``on_node`` and surface updater failures."""
    if on_node != HOST_NODE:
        done = await ask_catalog(
            service, on_node, "update", {"name": name}, INSTALL_SECONDS
        )
        rc, message, answer = done["code"], done["message"], package_answer(name, done)
    else:
        rc, message, updated = await run_in_io_executor(update_and_tell, name)
        answer = installed_answer(updated)
    if rc and answer["complete"]:
        raise HTTPException(500, message)
    status = "newest" if message.startswith(NEWEST) else "ok"
    if message.startswith(SKIPPED):
        status = "skipped"
    return {**answer, "status": status, "message": message}


@router.post("/update-all", dependencies=[Depends(verify_admin_token)])
async def update_all():
    """Update every git-backed installed package; returns a summary.

    ``lines`` are the ``messages`` line by line, in every language of the page.
    """
    done = await run_in_io_executor(update_all_and_tell)
    lines = [
        {"text": text, "said": in_all_languages(text)}
        for message in done.messages
        for text in (
            [message] if message.startswith("Failed ") else message.split("\n")
        )
    ]
    return {
        "lines": lines,
        "ok": done.code == 0,
        "updated": done.updated,
        "skipped": done.skipped,
        "messages": done.messages,
    }


def _resolve_pkg_root(name: str, paths: HostPaths) -> Path:
    """The folder of the package ``name``, or of a project; else 404."""
    if name in (LOCAL_PROJECT, OWN_PROJECT):
        root = paths.own_project() if name == OWN_PROJECT else project_dir()
    else:
        root = packages_dir() / name if is_package_name(name) else None
    if root is None or not root.is_dir():
        raise HTTPException(404, f"Package not found: {name}")
    return root


def _resolve_pkg_file(name: str, rel_path: str, paths: HostPaths) -> Path:
    """Resolve ``rel_path`` against the package root, blocking traversal."""
    root = _resolve_pkg_root(name, paths)
    if not rel_path:
        raise HTTPException(400, "path is required")
    root_resolved = real_path(root)
    candidate = real_path(root / rel_path)
    try:
        candidate.relative_to(root_resolved)
    except ValueError as e:
        raise HTTPException(403, "path escapes package root") from e
    return candidate


def _list_files_sync(name: str, paths: HostPaths) -> list[FileEntry]:
    root = _resolve_pkg_root(name, paths)
    out: list[FileEntry] = []
    for p in sorted(root.rglob("*")):
        if any(part.startswith(".") for part in p.relative_to(root).parts):
            # Hidden package internals are not part of the editable catalog surface.
            continue
        if any(part == "__pycache__" for part in p.relative_to(root).parts):
            continue
        try:
            stat = p.stat()
        except OSError:
            continue
        out.append(
            FileEntry(
                path=str(p.relative_to(root).as_posix()),
                size=stat.st_size,
                mtime=stat.st_mtime,
                is_dir=p.is_dir(),
            )
        )
    return out


def _read_file_sync(name: str, rel_path: str, paths: HostPaths) -> FileContent:
    target = _resolve_pkg_file(name, rel_path, paths)
    if not target.is_file():
        raise HTTPException(404, f"File not found: {rel_path}")
    blob = read_all(target)
    sha = hashlib.sha256(blob).hexdigest()
    if target.suffix.lower() in _TEXT_SUFFIXES:
        try:
            return FileContent(
                content=blob.decode("utf-8"), sha256=sha, encoding="utf-8"
            )
        except UnicodeDecodeError:
            pass
    # The editor accepts only recognized UTF-8 text and never exposes binary bytes.
    raise HTTPException(415, "binary files cannot be read via this endpoint")


def _write_file_sync(
    name: str, rel_path: str, body: FileWrite, paths: HostPaths
) -> dict:
    target = _resolve_pkg_file(name, rel_path, paths)
    if target.is_dir():
        raise HTTPException(400, "target is a directory")
    new_bytes = body.content.encode("utf-8")
    if body.sha256_expected is not None and target.exists():
        actual = hashlib.sha256(read_all(target)).hexdigest()
        if actual != body.sha256_expected:
            raise HTTPException(409, "file changed externally since you opened it")
    write_user_file(target, new_bytes)
    return {
        "status": "ok",
        "path": rel_path,
        "sha256": hashlib.sha256(new_bytes).hexdigest(),
        "size": len(new_bytes),
    }


@router.get("/{name}/parts")
async def list_parts(
    name: str,
    paths: HostPaths = Depends(get_host_paths),
    auth: AuthConfig = Depends(get_auth_config),
) -> dict:
    """The creatures and modules of a package, and what a change of them means."""

    def read() -> dict:
        ws = _open_workspace(_resolve_pkg_root(name, paths))
        return {"package": about_package(ws, paths, auth), "parts": ws.parts()}

    return await run_in_io_executor(read)


@router.post("/{name}/copy", status_code=201)
async def copy_part(
    name: str, body: PartToCopy, paths: HostPaths = Depends(get_host_paths)
) -> dict:
    """Copy a creature or module of a package into the caller's own project.

    Answers with its name and ``path`` there, and as ``package`` what these routes call
    the project; the name is another one when it is taken.
    """

    def copy() -> dict:
        ws = _open_workspace(_resolve_pkg_root(name, paths))
        project = _open_workspace(paths.own_project(create=True))
        if body.kind == "creatures":
            made = project.take_copy(ws, body.name)
        else:
            made = project.take_module_copy(ws, body.kind, body.name)
        path = (Path(project.root) / made["path"]).relative_to(project.root)
        return {
            "kind": body.kind,
            "name": made["name"],
            "path": path.as_posix(),
            "package": OWN_PROJECT if paths.has_own_project else LOCAL_PROJECT,
        }

    try:
        return await run_in_io_executor(copy)
    except FileNotFoundError as e:
        raise HTTPException(404, f"Not found: {e}")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/{name}/files", response_model=list[FileEntry])
async def list_package_files(
    name: str, paths: HostPaths = Depends(get_host_paths)
) -> list[FileEntry]:
    return await run_in_io_executor(_list_files_sync, name, paths)


@router.get("/{name}/files/{path:path}", response_model=FileContent)
async def read_package_file(
    name: str, path: str, paths: HostPaths = Depends(get_host_paths)
) -> FileContent:
    return await run_in_io_executor(_read_file_sync, name, path, paths)


def _may_write(
    name: str,
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> None:
    """Dependency: a file of one's own project needs no rights of an administrator."""
    if name != OWN_PROJECT:
        verify_admin_token(conn_info, user)


@router.put("/{name}/files/{path:path}", dependencies=[Depends(_may_write)])
async def write_package_file(
    name: str, path: str, body: FileWrite, paths: HostPaths = Depends(get_host_paths)
):
    return await run_in_io_executor(_write_file_sync, name, path, body, paths)
