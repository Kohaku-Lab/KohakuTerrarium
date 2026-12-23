"""FastAPI application factory."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from kohakuterrarium import __version__
from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import load_auth_config
from kohakuterrarium.api.auth import router as auth_router
from kohakuterrarium.api.auth.account_changes import account_changes, watch_accounts
from kohakuterrarium.api.auth.asset_token import new_asset_secret
from kohakuterrarium.api.gems.keeper import GemKeeper
from kohakuterrarium.api.boot_restore import auto_resume_enabled, restore_on_boot
from kohakuterrarium.api.auth.db import ensure_migrated as ensure_auth_migrated
from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY
from kohakuterrarium.api.auth.engine_pool import (
    EnginePool,
    user_is_admin,
    user_is_limited,
)
from kohakuterrarium.api.auth.host_paths import HostPathMiddleware, creature_limits
from kohakuterrarium.api.auth.launch_token import LaunchGate, LaunchTokenMiddleware
from kohakuterrarium.api.auth.login_gate import UserLoginMiddleware
from kohakuterrarium.api.auth.middleware import HostTokenMiddleware
from kohakuterrarium.api.auth.public_requests import (
    PublicRequestMiddleware,
    PublicRequests,
)
from kohakuterrarium.api.auth.socket_ticket import (
    SocketTicketMiddleware,
    SocketTickets,
)
from kohakuterrarium.api.caller_limits import CallerLimitsMiddleware
from kohakuterrarium.api.compression import JsonCompressionMiddleware
from kohakuterrarium.api.deps import _session_dir, get_engine, set_service
from kohakuterrarium.api.ext import owner_routes as ext_owner_routes
from kohakuterrarium.api.ext import routes as ext_ui_routes
from kohakuterrarium.api.ext.dispatcher import ExtensionDispatcher
from kohakuterrarium.api.remote_access.control import ControlMiddleware
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.pages.gate import PageGateMiddleware
from kohakuterrarium.api.remote_access.routes import router as remote_access_router
from kohakuterrarium.api.static_assets import HashedAssets
from kohakuterrarium.errors import (
    ConflictError,
    KTError,
    NotFoundError,
    WorkspaceFileError,
    WorkspaceMoveError,
)
from kohakuterrarium.terrarium.drive.errors import (
    DriveBackpressureError,
    DriveError,
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveRegistrationIncompatibleError,
    DriveRegistrationNotFoundError,
    DriveStorageError,
    DriveTransitionError,
)
from kohakuterrarium.laboratory._internal.client import (
    RequestEndedError,
    RequestTimeoutError,
)
from kohakuterrarium.laboratory._internal.membership import MembershipEvent
from kohakuterrarium.laboratory.host_token import load_or_make_host_token
from kohakuterrarium.serving.loop_watchdog import LoopWatchdog
from kohakuterrarium.serving.process_metrics import get_aggregator
from kohakuterrarium.studio.identity.drive_settings import settings as _drive_settings
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils import host_api
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.startup_trace import mark as mark_startup

logger = get_logger(__name__)

# Route modules are grouped by Studio concern so this factory only owns
# application-wide mounting, middleware, and lifecycle coordination.
from kohakuterrarium.api.routes import app_open as app_open_route
from kohakuterrarium.api.routes import app_secrets as app_secrets_route
from kohakuterrarium.api.routes import app_shims as app_shims_route
from kohakuterrarium.api.routes import app_update as app_update_route
from kohakuterrarium.api.routes import gem_chat as gem_chat_route
from kohakuterrarium.api.routes import gems as gems_route
from kohakuterrarium.api.routes import health as health_route
from kohakuterrarium.api.routes import jobs as jobs_route
from kohakuterrarium.api.routes import lab_clients as lab_clients_route
from kohakuterrarium.api.routes import lab_status as lab_status_route
from kohakuterrarium.api.routes import metrics as metrics_route
from kohakuterrarium.api.routes import nodes as nodes_route
from kohakuterrarium.api.link.routes import router as link_router
from kohakuterrarium.api.routes import setup as setup_route
from kohakuterrarium.api.routes.attach import files as catalog_attach_files
from kohakuterrarium.api.routes.attach import policies as attach_policies
from kohakuterrarium.api.routes.catalog import builtins as catalog_builtins
from kohakuterrarium.api.routes.catalog import commands as catalog_commands
from kohakuterrarium.api.routes.catalog.creatures import creatures as catalog_creatures
from kohakuterrarium.api.routes.catalog.creatures import scan as catalog_creatures_scan
from kohakuterrarium.api.routes.catalog import extensions as catalog_extensions
from kohakuterrarium.api.routes.catalog import manifest as catalog_manifest
from kohakuterrarium.api.routes.catalog import marketplace as catalog_marketplace
from kohakuterrarium.api.routes.catalog import models as catalog_models
from kohakuterrarium.api.routes.catalog import modules as catalog_modules
from kohakuterrarium.api.routes.catalog import packages as catalog_packages
from kohakuterrarium.api.routes.catalog import registry as catalog_registry
from kohakuterrarium.api.routes.catalog import schema as catalog_schema
from kohakuterrarium.api.routes.catalog import server_info as catalog_server_info
from kohakuterrarium.api.routes.catalog import skills as catalog_skills
from kohakuterrarium.api.routes.catalog import templates as catalog_templates
from kohakuterrarium.api.routes.catalog import (
    terrariums_scan as catalog_terrariums_scan,
)
from kohakuterrarium.api.routes.catalog import validate as catalog_validate
from kohakuterrarium.api.routes.catalog import workspace as catalog_workspace
from kohakuterrarium.api.routes.identity import api_keys as identity_api_keys
from kohakuterrarium.api.routes.identity import audit as identity_audit
from kohakuterrarium.api.routes.identity import codex as identity_codex
from kohakuterrarium.api.routes.identity import grok as identity_grok
from kohakuterrarium.api.routes.identity import config_files as identity_config_files
from kohakuterrarium.api.routes.identity import llm as identity_llm
from kohakuterrarium.api.routes.identity import mcp as identity_mcp
from kohakuterrarium.api.routes.identity import (
    session_summary as identity_session_summary,
)
from kohakuterrarium.api.routes.identity import settings as identity_settings
from kohakuterrarium.api.routes.identity import spawn as identity_spawn
from kohakuterrarium.api.routes.identity import (
    module_defaults as identity_module_defaults,
)
from kohakuterrarium.api.routes.identity import ui_prefs as identity_ui_prefs
from kohakuterrarium.api.routes.persistence import artifacts as persistence_artifacts
from kohakuterrarium.api.routes.persistence import fork as persistence_fork
from kohakuterrarium.api.routes.persistence import history as persistence_history
from kohakuterrarium.api.routes.persistence import (
    search_index as persistence_search_index,
)
from kohakuterrarium.api.routes.persistence import open_sessions as persistence_open
from kohakuterrarium.api.routes.persistence import projects as persistence_projects
from kohakuterrarium.api.routes.persistence import (
    restore_state as persistence_restore_state,
)
from kohakuterrarium.api.routes.persistence.resume import resume as persistence_resume
from kohakuterrarium.api.routes.persistence import saved as persistence_saved
from kohakuterrarium.api.routes.persistence import subagents as persistence_subagents
from kohakuterrarium.api.routes.persistence import (
    summary_edit as persistence_summary_edit,
    workspace_move as persistence_workspace_move,
)
from kohakuterrarium.api.routes.persistence import viewer as persistence_viewer
from kohakuterrarium.api.routes.persistence import saved_drives as persistence_drives
from kohakuterrarium.api.routes import runtime_graph as runtime_graph_route
from kohakuterrarium.api.routes.sessions_v2 import (
    active as sessions_active,
    drives as sessions_drives,
    guests as sessions_guests,
    search as sessions_search,
    topology as sessions_topology,
    wiring as sessions_wiring,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    chat as sessions_creatures_chat,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    command as sessions_creatures_command,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    ctl as sessions_creatures_ctl,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    memory as sessions_creatures_memory,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    model as sessions_creatures_model,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    modules as sessions_creatures_modules,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    pearls as sessions_creatures_pearls,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    plugins as sessions_creatures_plugins,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    state as sessions_creatures_state,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    subagents as sessions_creatures_subagents,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    waiting as sessions_creatures_waiting,
)
from kohakuterrarium.api.studio import build_studio_router
from kohakuterrarium.studio.manage.catalog import OWN_KIND
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.rejoined import learn_sessions
from kohakuterrarium.api.ws import changes as ws_changes
from kohakuterrarium.api.ws import daemon_logs as ws_daemon_logs
from kohakuterrarium.api.ws import files as ws_files
from kohakuterrarium.api.ws import io as ws_io
from kohakuterrarium.api.ws import logs as ws_logs
from kohakuterrarium.api.ws import search_build as ws_search_build
from kohakuterrarium.api.ws import observer as ws_observer
from kohakuterrarium.api.ws import pty as ws_pty
from kohakuterrarium.api.ws import runtime_graph as ws_runtime_graph
from kohakuterrarium.api.ws import trace as ws_trace


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage API-wide resources for standalone and Laboratory host modes.

    Standalone mode owns the local engine and its runtime prompt. Laboratory host
    mode owns the transport, coordination engine, multi-node service, adapters,
    membership watcher, and session mirror.
    """
    # Subscribe before requests can start turns so the first emitted event is captured.
    get_aggregator()
    watchdog = LoopWatchdog()
    watchdog.start()

    # The schema must be ready before any auth handler runs. Migration is
    # idempotent and remains required when user auth is enabled after startup.
    try:
        ensure_auth_migrated()
    except Exception:  # pragma: no cover - startup failure path
        logger.exception("auth: schema migration failed at startup")
        raise

    engine_pool: EnginePool | None = getattr(app.state, "engine_pool", None)
    if engine_pool is not None:
        engine_pool.loop = asyncio.get_running_loop()

    lab_mode = getattr(app.state, "lab_mode", "standalone")
    host_engine = None
    multi_node_service = None
    coordination_engine = None
    membership_task = None
    identity_adapter = None
    catalog_adapter = None
    broadcast_adapter = None
    output_wire_adapter = None
    team_ear = None
    group_adapter = None
    mirror_writer = None

    if lab_mode == "lab-host":
        if app.state.auth_config.multi_user_enabled:
            logger.warning(
                "User accounts do not separate users in lab-host mode: every "
                "signed-in user can see and control all sessions on this host",
                multi_user=app.state.auth_config.multi_user,
            )
        from kohakuterrarium.laboratory import HostConfig
        from kohakuterrarium.laboratory._internal.host import HostEngine
        from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
        from kohakuterrarium.laboratory.adapters import (
            StudioCatalogAdapter,
            StudioIdentityAdapter,
            TeamNotesEar,
            TerrariumBroadcastAdapter,
            TerrariumGroupHostAdapter,
            TerrariumOutputWireAdapter,
        )
        from kohakuterrarium.session.sync import SessionMirrorWriter
        from kohakuterrarium.studio.sessions.registry import get_session_meta
        from kohakuterrarium.terrarium import MultiNodeTerrariumService, Terrarium
        from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig

        # Initialize shared mutable state before request tasks begin, avoiding
        # concurrent first-write handling in the lab-clients route.
        if not hasattr(app.state, "lab_blocklist"):
            app.state.lab_blocklist = set()
        bind_host, bind_port = _parse_bind(app.state.lab_bind)
        host_engine = HostEngine(
            HostConfig(
                bind_host=bind_host,
                bind_port=bind_port,
                token=app.state.lab_token,
                heartbeat_timeout_seconds=30.0,
            ),
            WebSocketTransport(),
            framework_version=__version__,
        )
        await host_engine.start()
        host_api.announce(bind_port, host_api.LAB)
        # The host's Terrarium stores only cross-node channel and output-wire
        # coordination state. Creatures and Drive runtimes remain worker-local.
        coordination_engine = Terrarium(
            session_dir=_session_dir(),
            drive_config=DriveRuntimeConfig(enabled=False),
        )
        multi_node_service = MultiNodeTerrariumService(
            host=host_engine, coordination_engine=coordination_engine
        )
        # Inject Studio metadata at the API composition boundary because the
        # Terrarium tier must not depend directly on Studio.
        multi_node_service.set_runtime_graph_meta_lookup(
            partial(get_session_meta, multi_node_service)
        )
        set_service(multi_node_service)
        # Workers query host-owned identity and catalog state through adapters.
        identity_adapter = StudioIdentityAdapter(host_engine)
        # Host catalog RPC is read-only: package mutations must pass through the
        # operator-facing Studio API rather than execute on behalf of a worker.
        catalog_adapter = StudioCatalogAdapter(host_engine, is_host=True)
        # Cross-node channel objects live in the coordination engine and are
        # exposed to workers through subscribe and inject RPCs.
        broadcast_adapter = TerrariumBroadcastAdapter(coordination_engine, host_engine)
        # Output-wire emissions use the service's cached creature locations to
        # select the worker that owns each remote target.
        output_wire_adapter = TerrariumOutputWireAdapter(
            coordination_engine, host_engine
        )
        output_wire_adapter.set_name_cache(multi_node_service._creature_name_cache)
        record = multi_node_service._record
        output_wire_adapter.set_cluster_members(
            lambda graph_id: record.team_of(multi_node_service, graph_id)
        )
        output_wire_adapter.set_is_away(record.is_away)
        team_ear = TeamNotesEar(host_engine, multi_node_service.team_sync.wake)
        # The group tools of a graph on several workers ask the host for the whole.
        group_adapter = TerrariumGroupHostAdapter(multi_node_service.group, host_engine)
        # Mirror worker events under the host session directory so Studio reads
        # do not require a remote round trip.
        mirror_dir = Path(_session_dir()) / "mirror"
        mirror_writer = SessionMirrorWriter(host_engine, mirror_dir)
        record.saved_owner = mirror_writer.owner_of
        record.saved_title = mirror_writer.title_of
        app.state.lab_record = record
        # Membership events are the source of truth for the service's remote registry.
        membership_task = asyncio.create_task(
            _watch_membership(host_engine, multi_node_service)
        )
        # App state exposes lifecycle-owned resources without module-level globals.
        app.state.lab_host_engine = host_engine
        app.state.identity_adapter = identity_adapter
        app.state.session_mirror = mirror_writer

    # Only standalone mode has a local agent engine that can consume this prompt.
    if multi_node_service is None:
        get_engine()._runtime_prompt.attach()
    mark_startup(
        "api_lifespan_ready",
        surface=os.environ.get("KT_STARTUP_SURFACE", "web"),
    )
    restore_task = None
    app.state.restore_outcomes = []
    if multi_node_service is None and auto_resume_enabled():
        restore_task = asyncio.create_task(restore_on_boot(app))
    app.state.restore_task = restore_task
    account_task = None
    if app.state.auth_config.multi_user_enabled:
        account_task = await watch_accounts(account_changes(app))
    await app.state.remote_access.reopen()
    app.state.gem_keeper = None
    if multi_node_service is None:
        app.state.gem_keeper = GemKeeper(app)
        app.state.gem_keeper.start(after=restore_task)
    try:
        yield
    finally:
        if account_task is not None:
            account_task.cancel()
            await asyncio.gather(account_task, return_exceptions=True)
        await app.state.remote_access.shut_down()
        if restore_task is not None and not restore_task.done():
            restore_task.cancel()
            await asyncio.gather(restore_task, return_exceptions=True)
        # Gems use the engines, so they stop first.
        if app.state.gem_keeper is not None:
            try:
                await app.state.gem_keeper.stop()
            except Exception:  # pragma: no cover - defensive
                logger.exception("gem_keeper.stop failed")
        # Loop-bound listeners must detach before a later lifespan uses another loop.
        if multi_node_service is None:
            try:
                engine = get_engine()
                engine._runtime_prompt.detach()
            except Exception:  # pragma: no cover - defensive
                pass
        # Await cached-engine shutdowns so no tasks outlive the event loop that
        # owns them.
        if engine_pool is not None:
            try:
                await engine_pool.evict_all_async()
            except Exception:  # pragma: no cover - defensive
                logger.exception("engine_pool.evict_all_async raised")
        # Stop membership updates before dismantling the service, and await
        # cancellation so the watcher cannot remain pending at loop shutdown.
        if membership_task is not None:
            membership_task.cancel()
            await asyncio.gather(membership_task, return_exceptions=True)
        # Stop session dispatch before the host and its stores become unavailable.
        if mirror_writer is not None:
            try:
                mirror_writer.close()
            except Exception:  # pragma: no cover - defensive
                logger.exception("session_mirror.close failed")
        if identity_adapter is not None:
            try:
                identity_adapter.detach()
            except Exception:  # pragma: no cover - defensive
                logger.exception("identity_adapter.detach failed")
        if catalog_adapter is not None:
            try:
                catalog_adapter.detach()
            except Exception:  # pragma: no cover - defensive
                logger.exception("catalog_adapter.detach failed")
        if broadcast_adapter is not None:
            try:
                broadcast_adapter.detach()
            except Exception:  # pragma: no cover - defensive
                logger.exception("broadcast_adapter.detach failed")
        if output_wire_adapter is not None:
            try:
                output_wire_adapter.detach()
            except Exception:  # pragma: no cover - defensive
                logger.exception("output_wire_adapter.detach failed")
        if team_ear is not None:
            team_ear.detach()
        if group_adapter is not None:
            try:
                group_adapter.detach()
            except Exception:  # pragma: no cover - defensive
                logger.exception("group_adapter.detach failed")
        # Laboratory mode owns a separate coordination engine; standalone mode
        # instead owns the process-local agent engine.
        if multi_node_service is not None:
            try:
                await multi_node_service.shutdown()
            except Exception:  # pragma: no cover - defensive
                logger.exception("multi_node_service.shutdown failed")
            if coordination_engine is not None:
                try:
                    await coordination_engine.shutdown()
                except Exception:  # pragma: no cover - defensive
                    logger.exception("coordination_engine.shutdown failed")
        else:
            try:
                await get_engine().shutdown()
            except Exception:  # pragma: no cover - defensive
                logger.exception("engine.shutdown failed")
        if host_engine is not None:
            try:
                host_api.withdraw(_parse_bind(app.state.lab_bind)[1])
                await host_engine.stop()
            except Exception:  # pragma: no cover - defensive
                logger.exception("host_engine.stop failed")

        watchdog.stop()
        # Close the session index last because earlier shutdown work may still read it.
        try:
            close_session_index()
        except Exception:  # pragma: no cover - defensive
            logger.exception("close_session_index failed")


_FILE_ERROR_STATUS = {
    "outside": 403,
    "denied": 403,
    "missing": 404,
    "not_running": 404,
    "away": 503,
    "exists": 409,
    "remote": 409,
    "too_large": 413,
    "binary": 415,
    "failed": 500,
    "no_space": 507,
}


def kt_error_status(exc: KTError) -> int:
    """Map framework errors to HTTP while keeping Studio transport-agnostic.

    Not-found checks must precede value checks because some configuration errors
    inherit from both families.
    """
    if isinstance(exc, (NotFoundError, FileNotFoundError)):
        return 404
    if isinstance(exc, NodeLostError):
        return 502
    if isinstance(exc, WorkspaceFileError):
        return _FILE_ERROR_STATUS.get(exc.code, 400)
    if isinstance(exc, ConflictError):
        return 409
    if isinstance(exc, ValueError):
        return 400
    return 500


async def kt_error_handler(request: Request, exc: KTError) -> JSONResponse:
    """Return a :class:`KTError` using the API's stable ``detail`` body shape."""
    _ = request
    content = (
        exc.payload()
        if isinstance(exc, (WorkspaceFileError, WorkspaceMoveError))
        else {"detail": str(exc)}
    )
    return JSONResponse(status_code=kt_error_status(exc), content=content)


def drive_error_status(exc: DriveError) -> int:
    """Map Drive-specific failure semantics onto HTTP statuses.

    Invalid registration state and transitions are unprocessable, permission
    failures are forbidden, backpressure requests a retry, and all remaining
    cases retain the generic framework mapping.
    """
    if isinstance(exc, DrivePermissionError):
        return 403
    if isinstance(
        exc,
        (
            DriveTransitionError,
            DriveRegistrationNotFoundError,
            DriveRegistrationDisabledError,
            DriveRegistrationIncompatibleError,
        ),
    ):
        return 422
    if isinstance(exc, DriveBackpressureError):
        return 429
    if isinstance(exc, DriveStorageError):
        return 503
    return kt_error_status(exc)


async def drive_error_handler(request: Request, exc: DriveError) -> JSONResponse:
    """Drive-specific ``KTError`` → HTTP status (403/422/429 beyond the generic
    table), same ``{"detail": ...}`` body shape as :func:`kt_error_handler`."""
    _ = request
    return JSONResponse(
        status_code=drive_error_status(exc), content={"detail": str(exc)}
    )


async def lab_transport_error_handler(
    request: Request, exc: TimeoutError
) -> JSONResponse:
    """Map Laboratory transport failures onto gateway statuses: a
    request known to get no result is 502, a deadline expiry 504 —
    neither is an internal server error."""
    _ = request
    status = 502 if isinstance(exc, RequestEndedError) else 504
    return JSONResponse(
        status_code=status,
        content={"detail": str(exc) or type(exc).__name__},
    )


def _parse_bind(bind: str) -> tuple[str, int]:
    """Parse ``host:port`` into a tuple; ``port == 0`` selects ephemeral."""
    if ":" not in bind:
        raise ValueError(f"invalid lab bind {bind!r}; expected host:port")
    host, _, port_str = bind.rpartition(":")
    return host, int(port_str)


async def _watch_membership(
    host_engine: "HostEngine",
    service: "MultiNodeTerrariumService",
) -> None:
    """Mirror host membership into remote routing state.

    Lifecycle cancellation propagates, while subscriber failures are contained so
    they do not terminate the FastAPI application.
    """
    learning: dict[str, asyncio.Task] = {}
    try:
        async for event, node_id in host_engine.membership.subscribe():
            if event == MembershipEvent.JOINED:
                service.add_remote(node_id)
                learning[node_id] = asyncio.create_task(
                    _learn_sessions(service, node_id)
                )
            elif event in (MembershipEvent.LEFT, MembershipEvent.LOST):
                service.drop_remote(node_id)
                if node_id in learning:
                    learning.pop(node_id).cancel()
    except asyncio.CancelledError:
        raise
    except Exception:  # pragma: no cover - defensive
        logger.exception("membership watcher crashed; multi-node routing stale")
    finally:
        for task in learning.values():
            task.cancel()
        await asyncio.gather(*learning.values(), return_exceptions=True)


async def _learn_sessions(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Take in the sessions of a worker that joined; a failure is only logged."""
    try:
        await learn_sessions(service, node_id)
    except Exception:
        logger.exception("sessions of worker %s not read", node_id)


class PollingAccessLogFilter(logging.Filter):
    """Drop uvicorn access-log lines for successful GET polls of
    high-frequency endpoints. Failures, other methods, and lookalike
    paths (path-boundary check) always stay visible."""

    _SUPPRESSED_PATHS = ("/api/sessions/active",)

    def filter(self, record: logging.LogRecord) -> bool:
        args = getattr(record, "args", None)
        if not isinstance(args, tuple) or len(args) < 5:
            return True
        method, path, status = args[1], args[2], args[4]
        if method != "GET" or not isinstance(path, str):
            return True
        if not isinstance(status, int) or status >= 400:
            return True
        for base in self._SUPPRESSED_PATHS:
            if path == base or path.startswith((base + "/", base + "?")):
                return False
        return True


def _install_access_log_filter() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, PollingAccessLogFilter) for f in access.filters):
        access.addFilter(PollingAccessLogFilter())


def create_app(
    creatures_dirs: list[str] | None = None,
    terrariums_dirs: list[str] | None = None,
    static_dir: Path | None = None,
    *,
    lab_mode: str = "standalone",
    lab_bind: str | None = None,
    lab_token: str | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        creatures_dirs: Directories to scan for creature configs.
        terrariums_dirs: Directories to scan for terrarium configs.
        static_dir: Path to built web frontend (web_dist/).
            When provided, serves the SPA at / with API at /api/*.
        lab_mode: ``"standalone"`` (default) or ``"lab-host"``.
        lab_bind: ``host:port`` for the Lab WebSocket transport
            (lab-host only).
        lab_token: Shared token clients must present (lab-host only). Without one
            the host uses the token it made at its first start.
    """
    _install_access_log_filter()
    app = FastAPI(
        title="KohakuTerrarium API",
        description="HTTP API for managing agents and terrariums",
        version="1.5.0",
        lifespan=lifespan,
    )
    # Typed-error adapter: studio raises ``kohakuterrarium.errors``
    # types; this single handler maps them onto HTTP status codes.
    app.add_exception_handler(KTError, kt_error_handler)
    # Drive errors need 403/422/429 beyond the generic table; Starlette picks
    # the most specific handler by MRO, so this wins for every ``DriveError``.
    app.add_exception_handler(DriveError, drive_error_handler)
    # RequestEndedError subclasses RequestTimeoutError, so this one
    # registration covers both (Starlette dispatches by MRO).
    app.add_exception_handler(RequestTimeoutError, lab_transport_error_handler)

    # Lifespan reads these off app.state to start the Lab transport.
    app.state.lab_mode = lab_mode
    app.state.lab_bind = lab_bind or "127.0.0.1:8100"
    app.state.lab_token = lab_token or ""
    # A host without a token from the operator makes and keeps its own.
    app.state.lab_token_made = lab_mode == "lab-host" and not lab_token
    if app.state.lab_token_made:
        app.state.lab_token = load_or_make_host_token()

    # Freeze one auth configuration per application instance so all requests
    # observe coherent policy even if process environment variables change.
    app.state.auth_config = load_auth_config()
    # Signs the path-embedded tokens on package UI asset URLs.
    app.state.ui_asset_secret = new_asset_secret()

    # Use from other devices: closed until somebody opens it.
    public_requests = PublicRequests(app.state)
    app.state.remote_access = RemoteAccess(app, public=public_requests)

    app.add_middleware(JsonCompressionMiddleware)

    app.add_middleware(CallerLimitsMiddleware)

    # Refuses paths of the host's own data (no-op without accounts). Inside, so
    # the login gate decides first whether the caller may ask at all.
    app.add_middleware(HostPathMiddleware)

    # User-authenticated requests receive isolated Terrarium instances; other
    # modes bypass this pool. Each engine resolves a fresh immutable snapshot of
    # the operator's shared Drive policy.
    app.state.engine_pool = EnginePool(
        max_active=10,
        drive_resolver=_drive_settings.resolve_drive_kwargs,
        admin_resolver=user_is_admin,
        limited_resolver=user_is_limited,
        limits_resolver=partial(creature_limits, app),
    )

    # L4 — login gate (no-op unless accounts are ``required``). Both gates sit inside
    # CORS, which answers preflights and lets pages of other origins read a refusal.
    app.add_middleware(UserLoginMiddleware)

    # L2 — host token gate (no-op when ``auth.host_token`` empty).
    app.add_middleware(HostTokenMiddleware)

    # Pages of other websites, while neither L2 nor L4 protects the server: only paired
    # ones get in. Inside CORS as well, so that a refused page can read why.
    app.add_middleware(PageGateMiddleware, pages=app.state.remote_access.pages)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[sessions_active.UNANSWERED_NODES_HEADER, "X-Auth-Required"],
    )

    # Logs in a socket that brings a ticket, so it runs before every login check.
    app.state.socket_tickets = SocketTickets()
    app.add_middleware(
        SocketTicketMiddleware,
        tickets=app.state.socket_tickets,
        user_scope_key=USER_SCOPE_KEY,
    )

    # Requests from the internet, while neither L2 nor L4 protects the server.
    app.add_middleware(PublicRequestMiddleware, requests=public_requests)

    # Desktop shells set a per-launch token, checked before everything above.
    launch_gate = LaunchGate.from_env()
    if launch_gate is not None:
        app.add_middleware(LaunchTokenMiddleware, gate=launch_gate)
        app.state.remote_access.pages.reachable = False

    # `kt serve tunnel` proves itself with a key file.
    app.add_middleware(ControlMiddleware, remote_access=app.state.remote_access)

    # Configure config discovery directories on the new catalog scan routers.
    app.state.config_roots = [
        *(creatures_dirs or []),
        *(terrariums_dirs or []),
        OWN_KIND,
    ]
    if creatures_dirs or terrariums_dirs:
        catalog_creatures_scan.set_creatures_dirs(creatures_dirs or [])
        catalog_terrariums_scan.set_terrariums_dirs(terrariums_dirs or [])

    # Authentication endpoints share one namespace for capabilities, identity,
    # sessions, invitations, and API tokens.
    app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
    app.include_router(
        remote_access_router, prefix="/api/remote-access", tags=["remote-access"]
    )

    app.include_router(setup_route.router, prefix="/api/setup", tags=["setup"])
    app.include_router(link_router, prefix="/api/link", tags=["link"])

    # Session-facing and concern-specific prefixes mount the same router objects,
    # preserving the frontend contract without a forwarding shim.
    app.include_router(
        persistence_restore_state.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_open.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_saved.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_resume.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_fork.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_history.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_artifacts.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_viewer.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_summary_edit.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_workspace_move.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_subagents.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_search.router, prefix="/api/sessions", tags=["sessions"]
    )
    # Search-index build + status (kt embedding equivalent). Mounted
    # under /api/sessions to match the search route's URL shape.
    app.include_router(
        persistence_search_index.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_projects.router, prefix="/api/projects", tags=["projects"]
    )

    # Registry and config prefixes mount the catalog routers directly so existing
    # frontend URLs and concern-specific URLs share one implementation.
    app.include_router(
        catalog_packages.router, prefix="/api/registry", tags=["registry"]
    )
    app.include_router(
        catalog_registry.router, prefix="/api/registry/remote", tags=["registry"]
    )
    # Extensions — aggregated view of plugin / tool / trigger / etc.
    # modules contributed by installed packages. Pure read-only over
    # ``packages.walk.list_packages``; no separate state.
    app.include_router(
        catalog_extensions.router,
        prefix="/api/registry/extensions",
        tags=["extensions"],
    )
    app.include_router(
        catalog_creatures_scan.router,
        prefix="/api/configs/creatures",
        tags=["configs"],
    )
    app.include_router(
        catalog_terrariums_scan.router,
        prefix="/api/configs/terrariums",
        tags=["configs"],
    )
    app.include_router(
        catalog_server_info.router,
        prefix="/api/configs/server-info",
        tags=["configs"],
    )
    app.include_router(
        catalog_models.router, prefix="/api/configs/models", tags=["configs"]
    )
    app.include_router(
        catalog_commands.router, prefix="/api/configs/commands", tags=["configs"]
    )

    app.include_router(gems_route.router, prefix="/api/gems", tags=["gems"])
    app.include_router(gem_chat_route.router, prefix="/api/gems", tags=["gems"])

    # The non-empty Studio prefix permits composite routers to expose empty-path
    # index routes under FastAPI's prefix/path validation rules.
    app.include_router(build_studio_router(), prefix="/api/studio")

    # Process-wide metrics snapshot — read by the Stats tab + the
    # Dashboard mini-strip. Subscribes the aggregator on first call so
    # mounting the route is enough to start collecting data.
    app.include_router(metrics_route.router, prefix="/api/metrics", tags=["metrics"])
    app.include_router(jobs_route.router, prefix="/api/jobs", tags=["jobs"])
    # /api/nodes — lab-only routes (404 in standalone mode).
    app.include_router(nodes_route.router, prefix="/api/nodes", tags=["nodes"])

    # Health probes — /healthz (liveness) + /readyz (readiness).
    # Mounted at root (no /api prefix) so reverse-proxy active-health
    # checks don't need to know the API namespace.  Both routes are
    # mode-aware via ``request.app.state.lab_mode``.
    app.include_router(health_route.router, tags=["health"])
    # /api/lab/status — operator dashboard snapshot of the cluster.
    app.include_router(lab_status_route.router, prefix="/api/lab", tags=["lab"])
    # /api/lab/clients/* + /api/lab/pairing-tokens/* — Sites tab verbs.
    app.include_router(lab_clients_route.router, prefix="/api/lab", tags=["lab"])
    # /api/app/* — wrapper-aware self-update HTTP surface.
    app.include_router(app_update_route.router, prefix="/api/app", tags=["app-update"])
    # /api/app/shims — opt-in terminal command (``kt``) for desktop installs.
    app.include_router(app_shims_route.router, prefix="/api/app", tags=["app-shims"])
    app.include_router(app_open_route.router, prefix="/api/app", tags=["app-open"])
    app.include_router(
        app_secrets_route.router, prefix="/api/app", tags=["app-secrets"]
    )
    # /ws/app/update — progress stream for the update flow (no prefix).
    app.include_router(app_update_route.ws_router, tags=["app-update"])

    # Runtime graph snapshot — read by the graph editor data layer.
    app.include_router(
        runtime_graph_route.router, prefix="/api/runtime", tags=["runtime"]
    )

    # Mount the concern-specific API surfaces under their canonical prefixes.
    _mount_phase0_stubs(app)

    # Package UI: contribution listing, then assets and package API routes.
    app.include_router(
        ext_ui_routes.router, prefix="/api/extensions/ui", tags=["extensions"]
    )
    app.include_router(
        ext_owner_routes.router, prefix="/api/extensions/owner", tags=["extensions"]
    )
    app.include_router(ext_owner_routes.ws_router, tags=["ws"])
    app.mount(
        "/api/ext",
        ExtensionDispatcher(app, configure_subapp=_configure_extension_app),
    )

    # WebSocket routes
    app.include_router(ws_changes.router, tags=["ws"])
    app.include_router(ws_daemon_logs.router, tags=["ws"])
    app.include_router(ws_files.router, tags=["ws"])
    app.include_router(ws_io.router, tags=["ws"])
    app.include_router(ws_logs.router, tags=["ws"])
    app.include_router(ws_search_build.router, tags=["ws"])
    app.include_router(ws_observer.router, tags=["ws"])
    app.include_router(ws_pty.router, tags=["ws"])
    app.include_router(ws_runtime_graph.router, tags=["ws"])
    app.include_router(ws_trace.router, tags=["ws"])

    # Static file serving for built web frontend (SPA)
    if static_dir and static_dir.is_dir():
        _mount_spa(app, static_dir)

    return app


def _configure_extension_app(sub: FastAPI) -> None:
    """Give a package API sub-app the host's typed-error handlers."""
    sub.add_exception_handler(KTError, kt_error_handler)
    sub.add_exception_handler(DriveError, drive_error_handler)
    sub.add_exception_handler(RequestTimeoutError, lab_transport_error_handler)


def _mount_phase0_stubs(app: FastAPI) -> None:
    """Mount catalog, identity, session, persistence, and attach routers."""
    # Catalog — read-only discovery
    app.include_router(
        catalog_packages.router, prefix="/api/catalog/packages", tags=["catalog"]
    )
    app.include_router(
        catalog_registry.router, prefix="/api/catalog/registry", tags=["catalog"]
    )
    # Marketplace — TerrariumMarket-backed browse + install + source mgmt.
    # Separate from /api/catalog/registry (which is the legacy bundled
    # static index) — this one hits live remote sources via
    # ``packages/marketplace/marketplace.py``.
    app.include_router(
        catalog_marketplace.router,
        prefix="/api/catalog/marketplace",
        tags=["catalog"],
    )
    app.include_router(
        catalog_creatures_scan.router,
        prefix="/api/catalog/creatures-scan",
        tags=["catalog"],
    )
    app.include_router(
        catalog_terrariums_scan.router,
        prefix="/api/catalog/terrariums-scan",
        tags=["catalog"],
    )
    app.include_router(
        catalog_models.router, prefix="/api/catalog/models", tags=["catalog"]
    )
    app.include_router(
        catalog_server_info.router,
        prefix="/api/catalog/server-info",
        tags=["catalog"],
    )
    app.include_router(
        catalog_commands.router, prefix="/api/catalog/commands", tags=["catalog"]
    )
    app.include_router(
        catalog_creatures.router, prefix="/api/catalog/creatures", tags=["catalog"]
    )
    app.include_router(
        catalog_modules.router, prefix="/api/catalog/modules", tags=["catalog"]
    )
    app.include_router(
        catalog_builtins.router, prefix="/api/catalog/builtins", tags=["catalog"]
    )
    app.include_router(
        catalog_schema.router, prefix="/api/catalog/schema", tags=["catalog"]
    )
    app.include_router(
        catalog_skills.router, prefix="/api/catalog/skills", tags=["catalog"]
    )
    app.include_router(
        catalog_templates.router, prefix="/api/catalog/templates", tags=["catalog"]
    )
    app.include_router(
        catalog_validate.router, prefix="/api/catalog/validate", tags=["catalog"]
    )
    app.include_router(
        catalog_workspace.router, prefix="/api/catalog/workspace", tags=["catalog"]
    )
    app.include_router(
        catalog_manifest.router, prefix="/api/catalog/manifest", tags=["catalog"]
    )

    # Identity configuration remains under ``/api/settings`` to match the
    # frontend settings contract.
    app.include_router(identity_llm.router, prefix="/api/settings", tags=["identity"])
    app.include_router(identity_audit.router, prefix="/api/audit", tags=["identity"])
    app.include_router(
        identity_module_defaults.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(
        identity_api_keys.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(identity_codex.router, prefix="/api/settings", tags=["identity"])
    app.include_router(identity_grok.router, prefix="/api/settings", tags=["identity"])
    app.include_router(identity_mcp.router, prefix="/api/settings", tags=["identity"])
    app.include_router(
        identity_ui_prefs.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(
        identity_session_summary.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(identity_spawn.router, prefix="/api/settings", tags=["identity"])
    app.include_router(
        identity_settings.router, prefix="/api/settings", tags=["identity"]
    )
    # Advanced — raw config-file listing + editor surface.
    app.include_router(
        identity_config_files.router, prefix="/api/settings", tags=["identity"]
    )

    # Engine-backed creature operations share the
    # ``/api/sessions/{sid}/creatures/{cid}/...`` URL hierarchy.
    app.include_router(
        sessions_active.router, prefix="/api/sessions/active", tags=["sessions"]
    )
    app.include_router(
        sessions_topology.router,
        prefix="/api/sessions/topology",
        tags=["sessions"],
    )
    app.include_router(
        sessions_wiring.router, prefix="/api/sessions/wiring", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_ctl.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_chat.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_waiting.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_memory.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_state.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_subagents.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_plugins.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_modules.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_model.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_pearls.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_command.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_guests.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_drives.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_search.router,
        prefix="/api/sessions/memory",
        tags=["sessions"],
        include_in_schema=False,
    )

    # Persistence — file-backed saved sessions
    app.include_router(
        persistence_saved.router, prefix="/api/persistence/saved", tags=["persistence"]
    )
    app.include_router(
        persistence_resume.router,
        prefix="/api/persistence/resume",
        tags=["persistence"],
    )
    app.include_router(
        persistence_fork.router, prefix="/api/persistence/fork", tags=["persistence"]
    )
    app.include_router(
        persistence_history.router,
        prefix="/api/persistence/history",
        tags=["persistence"],
    )
    app.include_router(
        persistence_artifacts.router,
        prefix="/api/persistence/artifacts",
        tags=["persistence"],
    )
    app.include_router(
        persistence_viewer.router,
        prefix="/api/persistence/viewer",
        tags=["persistence"],
    )
    app.include_router(
        persistence_drives.router,
        prefix="/api/persistence/viewer",
        tags=["persistence"],
    )

    # Workspace file operations retain the frontend's ``/api/files`` namespace.
    app.include_router(
        catalog_attach_files.router, prefix="/api/files", tags=["attach"]
    )

    # Attach — policy hints (informational; consumed by the macro shell's
    # Inspector Overview "IO bindings" line — never used to gate UI).
    app.include_router(attach_policies.router, prefix="/api/attach", tags=["attach"])


def _mount_spa(app: FastAPI, static_dir: Path) -> None:
    """Mount static assets and an SPA fallback after API and WebSocket routes.

    The root path avoids filesystem discovery, obvious traversal paths are rejected
    before resolution, and genuine asset checks run on the dedicated I/O pool so
    filesystem latency cannot stall the event loop.
    """
    # Serve hashed build assets (JS, CSS, images)
    assets_dir = static_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", HashedAssets(directory=assets_dir), name="assets")

    index_html = static_dir / "index.html"
    index_headers = {"Cache-Control": "no-cache"}
    static_dir_resolved = static_dir.resolve()

    def _resolve_static_path(full_path: str) -> Path | None:
        """Return an existing file only when it resolves beneath ``static_dir``."""
        if not full_path or full_path.startswith("/"):
            return None
        if ".." in full_path.split("/"):
            return None
        candidate = static_dir / full_path
        if not candidate.is_file():
            return None
        try:
            resolved = candidate.resolve()
        except (OSError, ValueError):
            return None
        if not resolved.is_relative_to(static_dir_resolved):
            return None
        return candidate

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        # Common case: ``GET /`` → index.html, no filesystem walk.
        if not full_path:
            return FileResponse(str(index_html), headers=index_headers)
        # Real-file path: off-load the existence check so a slow disk
        # doesn't stall the event loop.  ``FileResponse`` itself
        # streams via anyio's threadpool, so once we've decided what
        # to serve the body transfer is non-blocking.
        target = await run_in_io_executor(_resolve_static_path, full_path)
        if target is not None:
            return FileResponse(str(target))
        # Everything else → index.html (Vue Router handles client-side routing).
        return FileResponse(str(index_html), headers=index_headers)
