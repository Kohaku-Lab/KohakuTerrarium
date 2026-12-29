"""Expose launcher settings, release discovery, updates, and rollback.

HTTP routes manage launcher state and initiate operations, while the dedicated
WebSocket route streams update progress. Lab clients reject this namespace
because only standalone and lab-host processes own their installation.
"""

import asyncio
import json
from typing import TYPE_CHECKING, Any

from fastapi import (
    Depends,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import BaseModel

from kohakuterrarium.api.auth.accounts.first_admin import limited_accounts
from kohakuterrarium.api.auth.dependencies import (
    get_auth_config,
    may_change_host,
    require_operator,
)
from kohakuterrarium.api.routes.app.local import is_source_development
from kohakuterrarium.api.routing import Router
from kohakuterrarium.hosting.installs.replaced import running_install
from kohakuterrarium.utils.async_utils import end_tasks
from kohakuterrarium.utils.deferred import deferred, deferred_module

if TYPE_CHECKING:
    from kohakuterrarium.launcher.update_runner import UpdateResult

_launcher_settings = deferred_module("kohakuterrarium.launcher.settings")
feeds = deferred_module("kohakuterrarium.launcher.feeds")
package_installs = deferred_module("kohakuterrarium.launcher.package_install")
current_platform_tag = deferred("kohakuterrarium.launcher.tags:current_platform_tag")
current_py_abi_tag = deferred("kohakuterrarium.launcher.tags:current_py_abi_tag")
fetch_manifest = deferred("kohakuterrarium.launcher.feeds:fetch_manifest")
list_available_releases = deferred(
    "kohakuterrarium.launcher.feeds:list_available_releases"
)
is_launcher_install = deferred("kohakuterrarium.launcher.migration:is_launcher_install")
is_legacy_bundle = deferred("kohakuterrarium.launcher.migration:is_legacy_bundle")
package_install = deferred("kohakuterrarium.launcher.package_install:package_install")
describe_package = deferred("kohakuterrarium.launcher.runtime_info:describe_package")
describe_old_copies = deferred(
    "kohakuterrarium.launcher.old_copies:describe_old_copies"
)
find_old_copies = deferred("kohakuterrarium.launcher.old_copies:find_old_copies")
remove_old_copies = deferred("kohakuterrarium.launcher.old_copies:remove_old_copies")
newer_release = deferred("kohakuterrarium.launcher.newer:newer_release")
older_shell = deferred("kohakuterrarium.launcher.newer:older_shell")
version_that_returns = deferred("kohakuterrarium.launcher.newer:version_that_returns")
describe_runtime = deferred("kohakuterrarium.launcher.runtime_info:describe")
package_pointer = deferred("kohakuterrarium.launcher.runtime_info:package_pointer")
runnable_versions = deferred("kohakuterrarium.launcher.tree_ops:runnable_versions")
fit_bundled_to = deferred("kohakuterrarium.packages.bundled:fit_bundled_to")
knows_limited_accounts = deferred(
    "kohakuterrarium.launcher.tree_ops:knows_limited_accounts"
)
session_format = deferred("kohakuterrarium.launcher.tree_ops:session_format")
read_active_pointer = deferred("kohakuterrarium.launcher.tree_ops:read_active_pointer")
package_channel = deferred("kohakuterrarium.launcher.update_runner:package_channel")
package_release = deferred("kohakuterrarium.launcher.update_runner:package_release")
probe_only = deferred("kohakuterrarium.launcher.update_runner:probe_only")
rollback = deferred("kohakuterrarium.launcher.update_runner:rollback")
run_update = deferred("kohakuterrarium.launcher.update_runner:run_update")
is_newer = deferred("kohakuterrarium.launcher.versions:is_newer")
in_container = deferred("kohakuterrarium.utils.platform.container:in_container")

router = Router()
# The WebSocket uses a separate router to preserve its root-level canonical
# path instead of inheriting the HTTP router's ``/api/app`` prefix.
ws_router = Router()


def _wrapper_mode_only(request: Request) -> None:
    """Reject the call when the host isn't a wrapper / standalone install."""
    if is_source_development(request):
        raise HTTPException(409, "runtime maintenance is unavailable in source mode")
    lab_mode = getattr(request.app.state, "lab_mode", "standalone")
    if lab_mode == "lab-client":
        raise HTTPException(
            404, "app-update routes are not available in lab-client mode"
        )


def _launcher_managed_only() -> None:
    """Reject the call when something else than the launcher updates this install."""
    package = package_install()
    if package is not None:
        raise HTTPException(409, package.who_updates())
    if not is_launcher_install():
        raise HTTPException(
            409,
            "this install is not launcher-managed; "
            "run `kt self-update` from the terminal instead",
        )


def _result_to_dict(r: "UpdateResult") -> dict[str, Any]:
    """Convert an update result to the public response schema."""
    return {
        "ok": r.ok,
        "version": r.version,
        "build_id": r.build_id,
        "error": r.error,
        "restart-required": r.restart_required,
        "skipped-reason": r.skipped_reason,
    }


@router.get("/settings")
async def get_settings(request: Request) -> dict[str, Any]:
    """Return launcher settings in their public representation."""
    _wrapper_mode_only(request)
    return _launcher_settings.to_public_dict(_launcher_settings.load())


@router.put("/settings", dependencies=[Depends(require_operator)])
async def put_settings(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    """Validate, persist, and return public launcher settings."""
    _wrapper_mode_only(request)
    if not isinstance(body, dict):
        raise HTTPException(400, "request body must be a JSON object")
    new_settings = _launcher_settings.from_public_dict(body)
    _launcher_settings.save(new_settings)
    return _launcher_settings.to_public_dict(new_settings)


@router.get("/state")
async def get_state(
    request: Request, operator: bool = Depends(may_change_host)
) -> dict[str, Any]:
    """Return installed versions, active version, settings, and platform state.

    ``unlimited_accounts`` of a version counts the accounts limited to folders that it
    would not limit; only who may change the host is told. ``returns``: the version that
    the desktop app installs again at its start, though the user went back from it.
    """
    _wrapper_mode_only(request)
    cfg = _launcher_settings.load()
    package = package_install()
    ptr = _running()
    now = session_format(ptr.version) if ptr else 0
    config = get_auth_config(request)
    limited = await asyncio.to_thread(limited_accounts, config) if operator else 0
    installed = [
        {
            "version": p.version,
            "build_id": p.build_id,
            "installed_at": p.installed_at,
            "older_sessions": session_format(p.version) < now,
            "unlimited_accounts": 0 if knows_limited_accounts(p.version) else limited,
        }
        for p in ([] if package else runnable_versions())
    ]
    return {
        "active": (
            {
                "version": ptr.version,
                "build_id": ptr.build_id,
                "installed_at": ptr.installed_at,
            }
            if ptr is not None
            else None
        ),
        "installed": installed,
        "settings": _launcher_settings.to_public_dict(cfg),
        "followed_channel": feeds.followed(cfg).channel,
        "returns": version_that_returns(),
        "launcher_install": is_launcher_install(),
        "package": describe_package(package) if package else None,
        "container": in_container(),
        "legacy_bundle": is_legacy_bundle(),
        "platform": current_platform_tag(),
        "py_abi": current_py_abi_tag(),
        "last_check_at": cfg.runtime.last_check_at,
        "last_check_error": cfg.runtime.last_check_error,
    }


@router.get("/runtime")
async def get_runtime(request: Request) -> dict[str, Any]:
    """Return the active release, the installed ones and the shipped one."""
    _wrapper_mode_only(request)
    return await asyncio.to_thread(describe_runtime)


@router.get("/newer", dependencies=[Depends(require_operator)])
async def get_newer(request: Request) -> dict[str, Any]:
    """What the page tells unasked, by the ``mode`` of updates: a newer ``release``, unless
    the next start installs it, and the desktop app, ``shell``, when it has changed
    since the one that runs this release."""
    _wrapper_mode_only(request)
    mode = _launcher_settings.load().update.mode
    comes_alone = mode == "auto-on-launch" and package_install() is None
    release = None if comes_alone else await asyncio.to_thread(newer_release)
    shell = await asyncio.to_thread(older_shell)
    return {"mode": mode, "release": release, "shell": shell}


class ChosenCopies(BaseModel):
    """Which rows of ``GET /old-copies`` to delete."""

    ids: list[str]


@router.get("/old-copies", dependencies=[Depends(require_operator)])
async def get_old_copies(request: Request) -> dict[str, Any]:
    """Older releases of KT and libraries for another Python that this KT can do without."""
    _wrapper_mode_only(request)
    return describe_old_copies(await asyncio.to_thread(find_old_copies))


@router.post("/old-copies/delete", dependencies=[Depends(require_operator)])
async def delete_old_copies(request: Request, chosen: ChosenCopies) -> dict[str, Any]:
    """Delete them; the new list, with the ids of those a program uses in ``kept``."""
    _wrapper_mode_only(request)
    left, kept = await asyncio.to_thread(remove_old_copies, chosen.ids)
    return {**describe_old_copies(left), "kept": kept}


@router.post("/feeds/probe")
async def post_feeds_probe(request: Request) -> dict[str, Any]:
    """Fetch the channel manifest and list compatible releases newest first; for a
    package those for every Python, as it brings its own. ``reinstall`` is the newest
    version when only a new installation, from ``site``, brings the Python it needs."""
    _wrapper_mode_only(request)
    cfg = _launcher_settings.load()
    package = package_install()
    if package is not None:
        cfg = package_channel(cfg, package_release(package))
    plat = current_platform_tag()
    abi = current_py_abi_tag()
    try:
        manifest = await asyncio.to_thread(fetch_manifest, cfg, force_refresh=True)
    except feeds.FeedError as e:
        raise HTTPException(502, f"feed probe failed: {e}") from e
    reinstall = None
    if package is None:
        try:
            feeds.pick_target(manifest, cfg, platform_tag=plat, py_abi_tag=abi)
        except feeds.OtherPythonError as e:
            reinstall = e.version
        except feeds.FeedError:
            pass  # nothing for this system: the list is empty
    releases = list_available_releases(
        manifest, platform_tag=plat, py_abi_tag=None if package else abi
    )
    latest = reinstall or (releases[0]["version"] if releases else None)
    return {
        "channel": feeds.followed(cfg).channel,
        "feed": _launcher_settings.to_public_dict(cfg)["feed"],
        "platform": plat,
        "py_abi": abi,
        "latest_version": latest,
        "update_available": reinstall is None and _update_available(cfg, latest),
        "reinstall": reinstall,
        "site": package_installs.SITE,
        "releases": releases,
    }


def _running() -> Any:
    """The pointer to the release that runs, whoever installed it."""
    package = package_install()
    return package_pointer(package) if package else read_active_pointer()


def _update_available(cfg, latest: str | None) -> bool:
    """Whether an update would install: the target differs, and is newer unless pinned."""
    target = cfg.pinned_version or latest
    if not target:
        return False
    active = _running()
    if active is None:
        return True
    if target == active.version:
        return False
    return bool(cfg.pinned_version) or is_newer(target, active.version)


@router.post("/update", dependencies=[Depends(require_operator)])
async def post_update(request: Request) -> dict[str, Any]:
    """Validate update eligibility and return the progress WebSocket path."""
    _wrapper_mode_only(request)
    _launcher_managed_only()
    return {"websocket": "/ws/app/update"}


@router.post("/rollback", dependencies=[Depends(require_operator)])
async def post_rollback(request: Request) -> dict[str, Any]:
    """Roll a launcher-managed installation back to its previous pointer."""
    _wrapper_mode_only(request)
    _launcher_managed_only()
    result = await asyncio.to_thread(rollback)
    if result.ok:
        await asyncio.to_thread(fit_bundled_to, result.version)
        await asyncio.to_thread(running_install.look, at_once=True)
    return _result_to_dict(result)


@router.post("/restart", dependencies=[Depends(require_operator)])
async def post_restart(request: Request) -> dict[str, bool]:
    """End this background server and start the KT that is installed now, with the same
    options; sessions are saved, and come back as after any restart."""
    anew = getattr(request.app.state, "start_anew", None)
    if anew is None or not anew.is_possible():
        raise HTTPException(
            409,
            "Only a server that `kt serve start` or a login started can start the "
            "installed KT, and only while one is installed",
        )
    await asyncio.to_thread(anew)
    return {"ok": True}


@router.post("/check")
async def post_check(request: Request) -> dict[str, Any]:
    """Probe what would be installed without doing it."""
    _wrapper_mode_only(request)
    result = await asyncio.to_thread(probe_only)
    return _result_to_dict(result)


_WS_PATH = "/ws/app/update"


async def _stream_update(ws: WebSocket) -> None:
    """Run the update in an executor and stream progress through ``ws``."""
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    accepting_progress = True

    def enqueue(frame: dict[str, Any]) -> None:
        if accepting_progress:
            queue.put_nowait(frame)

    def _push(phase: str, percent: float, message: str) -> None:
        """Hand worker-thread progress back to the event loop."""
        try:
            loop.call_soon_threadsafe(
                enqueue, {"phase": phase, "percent": percent, "message": message}
            )
        except RuntimeError:  # The client loop may already have closed.
            pass

    def install() -> Any:
        result = run_update(_push, ahead=True)
        if result.ok and result.restart_required:
            fit_bundled_to(result.version)
            running_install.look(at_once=True)
        return result

    runner = loop.run_in_executor(None, install)
    getter = asyncio.create_task(queue.get())
    try:
        while True:
            done, _ = await asyncio.wait(
                [runner, getter], return_when=asyncio.FIRST_COMPLETED
            )
            if getter in done:
                frame = getter.result()
                getter = None
                await ws.send_text(json.dumps(frame))
            if runner in done:
                if getter is not None:
                    await end_tasks(getter)
                    getter = None
                # Thread-safe progress callbacks precede executor completion.
                while not queue.empty():
                    await ws.send_text(json.dumps(queue.get_nowait()))
                break
            getter = asyncio.create_task(queue.get())
    finally:
        accepting_progress = False
        if getter is not None:
            await end_tasks(getter)
        # A socket closing must not interrupt an installation in progress.
        result = await asyncio.shield(runner)
    terminal = {
        "phase": "done" if result.ok else "failed",
        "percent": 100,
        "message": (
            f"updated to {result.version}" if result.ok else (result.error or "failed")
        ),
        "status": "ok" if result.ok else "failed",
        "restart-required": result.restart_required,
        "version": result.version,
        "build_id": result.build_id,
        "skipped-reason": result.skipped_reason,
    }
    await ws.send_text(json.dumps(terminal))


@ws_router.websocket(_WS_PATH, dependencies=[Depends(require_operator)])
async def ws_update(ws: WebSocket) -> None:
    """Stream an eligible launcher update or close with a mode-specific refusal."""
    lab_mode = getattr(ws.app.state, "lab_mode", "standalone")
    if lab_mode == "lab-client" or is_source_development(ws):
        await ws.close(code=4404)
        return
    if package_install() is not None or not is_launcher_install():
        await ws.accept()
        await ws.send_text(
            json.dumps(
                {
                    "phase": "refused",
                    "percent": 0,
                    "message": "non-launcher install; use `kt self-update` from terminal",
                    "status": "failed",
                }
            )
        )
        await ws.close()
        return
    await ws.accept()
    try:
        await _stream_update(ws)
    except WebSocketDisconnect:
        return
    finally:
        try:
            await ws.close()
        except Exception:  # pragma: no cover - already closed
            pass


__all__ = ["router", "ws_router"]
