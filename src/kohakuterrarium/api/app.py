"""FastAPI application factory."""

import logging
from functools import partial
from pathlib import Path, PurePath

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from kohakuterrarium import __version__
from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.account_mode import AccountMode
from kohakuterrarium.api.asked import Asked, AskedMiddleware
from kohakuterrarium.api.auth import load_auth_config, unread_settings
from kohakuterrarium.api.auth import router as auth_router
from kohakuterrarium.api.auth.gates.asset_token import new_asset_secret
from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY
from kohakuterrarium.api.auth.accounts.first_admin import MissingAdmin
from kohakuterrarium.api.auth.nodes.scopes import (
    Scopes,
    is_shut,
    user_is_admin,
    user_is_limited,
)
from kohakuterrarium.api.auth.host_paths import HostPathMiddleware, creature_limits
from kohakuterrarium.api.auth.gates.launch_token import (
    LaunchGate,
    LaunchTokenMiddleware,
)
from kohakuterrarium.api.auth.gates.let_in_names import LetInNames
from kohakuterrarium.api.auth.gates.login_gate import UserLoginMiddleware
from kohakuterrarium.api.auth.gates.host_token import HostTokenMiddleware
from kohakuterrarium.api.auth.gates.page_folder import (
    PageFolderMiddleware,
    PageFolders,
)
from kohakuterrarium.api.auth.gates.program_pass import ProgramPasses
from kohakuterrarium.api.auth.contact_routes import router as contact_router
from kohakuterrarium.api.auth.login_routes import router as login_router
from kohakuterrarium.api.auth.gates.public_requests import (
    PublicRequestMiddleware,
    PublicRequests,
)
from kohakuterrarium.api.auth.gates.socket_ticket import (
    SocketTicketMiddleware,
    SocketTickets,
)
from kohakuterrarium.api.auth.switch_routes import router as switch_router
from kohakuterrarium.api.caller.limits import CallerLimitsMiddleware
from kohakuterrarium.api.answers.compression import JsonCompressionMiddleware
from kohakuterrarium.api.cut_requests import CutRequestMiddleware
from kohakuterrarium.api.answers.errors import add_error_handlers
from kohakuterrarium.api.ext import owner_routes as ext_owner_routes
from kohakuterrarium.api.ext import routes as ext_ui_routes
from kohakuterrarium.api.ext.dispatcher import ExtensionDispatcher
from kohakuterrarium.api.gems.keeper import GemKeeper
from kohakuterrarium.api.lifespan import lifespan
from kohakuterrarium.api.machines.by_ssh.desk import SshDesk
from kohakuterrarium.api.machines.by_ssh.routes import router as ssh_router
from kohakuterrarium.api.machines.joining import Joining
from kohakuterrarium.api.machines.routes import joined_router
from kohakuterrarium.api.machines.routes import router as joining_router
from kohakuterrarium.api.places.door import HandDoor
from kohakuterrarium.api.places.routes import router as places_router
from kohakuterrarium.hypha.calling.desk import CallDesk
from kohakuterrarium.api.push.push import Push
from kohakuterrarium.api.push.routes import router as push_router
from kohakuterrarium.api.remote_access.control import ControlMiddleware
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.pages.gate import PageGateMiddleware
from kohakuterrarium.api.remote_access.routes import router as remote_access_router
from kohakuterrarium.api.routing import Api
from kohakuterrarium.api.answers.static_assets import HashedAssets
from kohakuterrarium.api.symbionts.keeper import SymbiontKeeper
from kohakuterrarium.laboratory.host_token import load_or_make_host_token
from kohakuterrarium.machines.by_ssh.servers import SshServers
from kohakuterrarium.studio.identity.drive_settings import settings as _drive_settings
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.media_types import media_type

logger = get_logger(__name__)

# Route modules are grouped by Studio concern so this factory only owns
# application-wide mounting, middleware, and lifecycle coordination.
from kohakuterrarium.api.routes.app import open as app_open_route
from kohakuterrarium.api.routes.app import at_login as app_at_login_route
from kohakuterrarium.api.routes.app import secrets as app_secrets_route
from kohakuterrarium.api.routes.app import shims as app_shims_route
from kohakuterrarium.api.routes.app import update as app_update_route
from kohakuterrarium.api.routes.gems import book as gem_book_route
from kohakuterrarium.api.routes.gems import chat as gem_chat_route
from kohakuterrarium.api.routes.gems import looks as looks_route
from kohakuterrarium.api.routes import stickers as stickers_route
from kohakuterrarium.api.routes.gems import gems as gems_route
from kohakuterrarium.api.routes import symbionts as symbionts_route
from kohakuterrarium.api.routes import happenings as happenings_route
from kohakuterrarium.api.routes import health as health_route
from kohakuterrarium.api.routes import jobs as jobs_route
from kohakuterrarium.api.routes.machines import clients as lab_clients_route
from kohakuterrarium.api.routes.machines import status as lab_status_route
from kohakuterrarium.api.routes import metrics as metrics_route
from kohakuterrarium.api.routes.machines import nodes as nodes_route
from kohakuterrarium.api.new_code import NewCode
from kohakuterrarium.api.routes import own_node
from kohakuterrarium.api.link.routes import router as link_router
from kohakuterrarium.api.routes import given as given_routes
from kohakuterrarium.api.routes import lessons as lessons_route
from kohakuterrarium.api.routes import programs as programs_route
from kohakuterrarium.api.routes import setup as setup_route
from kohakuterrarium.api.routes.attach import files as catalog_attach_files
from kohakuterrarium.api.routes.attach import policies as attach_policies
from kohakuterrarium.api.routes.catalog import builtins as catalog_builtins
from kohakuterrarium.api.routes.catalog import commands as catalog_commands
from kohakuterrarium.api.routes.catalog.creatures import creatures as catalog_creatures
from kohakuterrarium.api.routes.catalog.creatures import deleted as catalog_deleted
from kohakuterrarium.api.routes.catalog.creatures import scan as catalog_creatures_scan
from kohakuterrarium.api.routes.catalog import extensions as catalog_extensions
from kohakuterrarium.api.routes.catalog import manifest as catalog_manifest
from kohakuterrarium.api.routes.catalog import marketplace as catalog_marketplace
from kohakuterrarium.api.routes.catalog import models as catalog_models
from kohakuterrarium.api.routes.catalog import modules as catalog_modules
from kohakuterrarium.api.routes.catalog import packages as catalog_packages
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
from kohakuterrarium.api.routes.identity import browser as identity_browser
from kohakuterrarium.api.routes.identity import compact_idle as identity_compact_idle
from kohakuterrarium.api.routes.identity import computer as identity_computer
from kohakuterrarium.api.routes.identity import config_files as identity_config_files
from kohakuterrarium.api.routes.identity import llm as identity_llm
from kohakuterrarium.api.routes.identity import mcp as identity_mcp
from kohakuterrarium.api.routes.identity import media as identity_media
from kohakuterrarium.api.routes.identity import (
    session_summary as identity_session_summary,
)
from kohakuterrarium.api.routes.identity import pictures as identity_pictures
from kohakuterrarium.api.routes.identity import settings as identity_settings
from kohakuterrarium.api.routes.identity import downloads as identity_downloads
from kohakuterrarium.api.routes.identity import logs as identity_logs
from kohakuterrarium.api.routes.identity import node as identity_node
from kohakuterrarium.api.routes.identity.teams import attention as identity_attention
from kohakuterrarium.api.routes.identity.teams import spawn as identity_spawn
from kohakuterrarium.api.routes.identity import (
    module_defaults as identity_module_defaults,
)
from kohakuterrarium.api.routes.identity import ui_prefs as identity_ui_prefs
from kohakuterrarium.api.routes.persistence import artifacts as persistence_artifacts
from kohakuterrarium.api.routes.persistence import fork as persistence_fork
from kohakuterrarium.api.routes.persistence import giving as persistence_giving
from kohakuterrarium.api.routes.persistence import history as persistence_history
from kohakuterrarium.api.routes.persistence import imported as persistence_imported
from kohakuterrarium.api.routes.persistence import (
    search_index as persistence_search_index,
)
from kohakuterrarium.api.routes.persistence.lists import (
    converting as persistence_converting,
    open_sessions as persistence_open,
)
from kohakuterrarium.api.routes.persistence import pearls as persistence_pearls
from kohakuterrarium.api.routes.persistence import (
    restore_state as persistence_restore_state,
)
from kohakuterrarium.api.routes.persistence.resume import resume as persistence_resume
from kohakuterrarium.api.routes.persistence import saved as persistence_saved
from kohakuterrarium.api.routes.persistence import (
    recently_deleted as persistence_recently_deleted,
)
from kohakuterrarium.api.routes.persistence import (
    session_marks as persistence_session_marks,
)
from kohakuterrarium.api.routes.persistence import several as persistence_several
from kohakuterrarium.api.routes.persistence.lists import sidebar as persistence_sidebar
from kohakuterrarium.api.routes.persistence.projects import listing as projects
from kohakuterrarium.api.routes.persistence.projects import servers as project_servers
from kohakuterrarium.api.routes.persistence.viewer import (
    subagents as persistence_subagents,
)
from kohakuterrarium.api.routes.persistence import (
    questions as persistence_questions,
    summary_edit as persistence_summary_edit,
    workspace_move as persistence_workspace_move,
)
from kohakuterrarium.api.routes.persistence import usage as persistence_usage
from kohakuterrarium.api.routes.persistence.viewer import viewer as persistence_viewer
from kohakuterrarium.api.routes.persistence import saved_drives as persistence_drives
from kohakuterrarium.api.routes import runtime_graph as runtime_graph_route
from kohakuterrarium.api.routes.sessions_v2 import (
    active as sessions_active,
    drives as sessions_drives,
    guests as sessions_guests,
    left_running as sessions_left_running,
    search as sessions_search,
    rooms as sessions_rooms,
    task as sessions_task,
    topology as sessions_topology,
    wiring as sessions_wiring,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    asking as sessions_creatures_asking,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    budding as sessions_creatures_budding,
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
    pictures as sessions_creatures_pictures,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    plugins as sessions_creatures_plugins,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    servers as sessions_creatures_servers,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    shell_lines as sessions_creatures_shell_lines,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    state as sessions_creatures_state,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    subagents as sessions_creatures_subagents,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    undo as sessions_creatures_undo,
)
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    waiting as sessions_creatures_waiting,
)
from kohakuterrarium.api.routes.unknown import answer_unknown_routes
from kohakuterrarium.api.routes.voice import hear as voice_hear
from kohakuterrarium.api.routes.voice import settings as voice_settings
from kohakuterrarium.api.studio import build_studio_router
from kohakuterrarium.api.caller.typed_rights import rights_now
from kohakuterrarium.api.caller.work_folders import account_folders
from kohakuterrarium.studio.manage.catalog import OWN_KIND, WORKER_KIND
from kohakuterrarium.api.whole_names import WholeNamesMiddleware
from kohakuterrarium.api.ws import changes as ws_changes
from kohakuterrarium.api.ws import daemon_logs as ws_daemon_logs
from kohakuterrarium.api.ws import files as ws_files
from kohakuterrarium.api.ws import io as ws_io
from kohakuterrarium.api.ws import logs as ws_logs
from kohakuterrarium.api.ws import search_build as ws_search_build
from kohakuterrarium.api.ws import observer as ws_observer
from kohakuterrarium.api.ws import page as ws_page
from kohakuterrarium.api.ws import program_sign_in as ws_program_sign_in
from kohakuterrarium.api.ws import pty as ws_pty
from kohakuterrarium.api.ws import runtime_graph as ws_runtime_graph
from kohakuterrarium.api.ws import screen as ws_screen
from kohakuterrarium.api.ws import trace as ws_trace
from kohakuterrarium.api.auth.gates.only_here import OnlyHere, OnlyHereMiddleware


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
            When provided, serves the SPA at / with API at /api/*; a folder that
            is not there is answered with how to build it.
        lab_mode: ``"standalone"`` (default) or ``"lab-host"``.
        lab_bind: ``host:port`` for the Lab WebSocket transport
            (lab-host only).
        lab_token: Shared token clients must present (lab-host only). Without one
            the host uses the token it made at its first start.
    """
    _install_access_log_filter()
    app = Api(
        title="KohakuTerrarium API",
        description="HTTP API for managing agents and terrariums",
        version=__version__,
        lifespan=lifespan,
    )
    add_error_handlers(app)

    # ``lab_mode`` says whether workers may connect now; ``joining`` opens the door.
    app.state.lab_door = None
    app.state.lab_mode = lab_mode
    app.state.lab_bind = lab_bind or "127.0.0.1:8100"
    app.state.lab_token = lab_token or ""
    # A host without a token from the operator makes and keeps its own.
    app.state.lab_token_made = lab_mode == "lab-host" and not lab_token
    if app.state.lab_token_made:
        app.state.lab_token = load_or_make_host_token()
    app.state.joining = Joining(app.state, config_path() / "machines.json")

    # Freeze one auth configuration per application instance so all requests
    # observe coherent policy even if process environment variables change.
    app.state.auth_config = load_auth_config()
    app.state.unread_settings = unread_settings()
    app.state.missing_admin = MissingAdmin(app.state)
    # Signs the path-embedded tokens on package UI asset URLs.
    app.state.ui_asset_secret = new_asset_secret()

    # Use from other devices: closed until somebody opens it.
    public_requests = PublicRequests(app.state)
    app.state.remote_access = RemoteAccess(
        app,
        public=public_requests,
        keeper=lambda: app.state.symbiont_keeper,
        state=app.state,
        machines_may_come=app.state.joining.let_in_from_afar,
    )
    # Servers that this KT reaches with the user's SSH.
    app.state.ssh_servers = SshServers(
        SshDesk(app.state),
        any_known=partial(app.state.joining.let_in_from_afar, by="ssh"),
    )

    app.add_middleware(WholeNamesMiddleware, routes=app.router.routes)
    app.add_middleware(JsonCompressionMiddleware)

    app.add_middleware(CallerLimitsMiddleware)

    # Refuses paths of the host's own data (no-op without accounts). Inside, so
    # the login gate decides first whether the caller may ask at all.
    app.add_middleware(HostPathMiddleware)

    # The node of each account; a server without accounts has one in ``api/deps``.
    app.state.scopes = Scopes(
        max_active=10,
        drive_resolver=_drive_settings.resolve_drive_kwargs,
        admin_resolver=user_is_admin,
        limited_resolver=user_is_limited,
        limits_resolver=partial(creature_limits, app),
        rights_resolver=partial(rights_now, app),
        folders_resolver=partial(account_folders, app),
        shut_resolver=is_shut,
    )

    app.state.gem_keeper = GemKeeper(app)
    app.state.symbiont_keeper = SymbiontKeeper(app)
    app.state.account_mode = AccountMode(app)
    app.state.new_code = NewCode(app.state)
    app.state.push = Push(app, config_path() / "push")
    app.state.happenings = {}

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
        expose_headers=[
            sessions_active.UNANSWERED_NODES_HEADER,
            "X-Auth-Required",
            "ETag",
        ],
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

    # Everybody elsewhere, while nobody can read who may come in.
    app.state.only_here = OnlyHere(app.state)
    app.add_middleware(OnlyHereMiddleware, only_here=app.state.only_here)

    # Desktop shells set a per-launch token, checked before everything above.
    app.state.launch_gate = launch_gate = LaunchGate.from_env()
    if launch_gate is not None:
        public_requests.is_app = True
        app.add_middleware(
            LaunchTokenMiddleware,
            gate=launch_gate,
            names=LetInNames(public_requests, app.state.remote_access.let_in.run),
            programs=ProgramPasses(app.state.remote_access.folder),
        )
        app.state.remote_access.pages.reachable = False

    # `kt serve tunnel` proves itself with a key file.
    app.add_middleware(
        ControlMiddleware,
        remote_access=app.state.remote_access,
        ssh_servers=app.state.ssh_servers,
    )

    app.state.asked = Asked()
    app.add_middleware(AskedMiddleware, asked=app.state.asked)
    app.add_middleware(CutRequestMiddleware)

    # The files beside a page that runs in a closed frame: read as whoever opened it.
    app.state.page_folders = PageFolders()
    app.add_middleware(PageFolderMiddleware)

    # Machines that call to lend their hands; a code in the address lets them in.
    app.state.call_desk = CallDesk()
    app.add_middleware(HandDoor, desk=app.state.call_desk)

    # Configure config discovery directories on the new catalog scan routers.
    app.state.config_roots = [
        *(creatures_dirs or []),
        *(terrariums_dirs or []),
        OWN_KIND,
        WORKER_KIND,
    ]
    if creatures_dirs or terrariums_dirs:
        catalog_creatures_scan.set_creatures_dirs(creatures_dirs or [])
        catalog_terrariums_scan.set_terrariums_dirs(terrariums_dirs or [])

    # Authentication endpoints share one namespace for capabilities, identity,
    # sessions, invitations, and API tokens.
    app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
    app.include_router(login_router, prefix="/api/auth", tags=["auth"])
    app.include_router(contact_router, prefix="/api/auth", tags=["auth"])
    app.include_router(switch_router, prefix="/api/auth/accounts", tags=["auth"])
    app.include_router(
        remote_access_router, prefix="/api/remote-access", tags=["remote-access"]
    )

    app.include_router(push_router, prefix="/api/push", tags=["notifications"])

    app.include_router(setup_route.router, prefix="/api/setup", tags=["setup"])
    app.include_router(programs_route.router, prefix="/api/programs", tags=["programs"])
    app.include_router(link_router, prefix="/api/link", tags=["link"])
    app.include_router(places_router, prefix="/api/places", tags=["places"])

    # Session-facing and concern-specific prefixes mount the same router objects,
    # preserving the frontend contract without a forwarding shim.
    app.include_router(
        persistence_restore_state.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_open.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_converting.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_session_marks.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_recently_deleted.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_saved.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_several.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_resume.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_fork.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_imported.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        persistence_giving.router, prefix="/api/sessions", tags=["sessions"]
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
        persistence_questions.router, prefix="/api/sessions", tags=["sessions"]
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
    app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
    app.include_router(
        project_servers.router, prefix="/api/projects", tags=["projects"]
    )
    app.include_router(
        persistence_sidebar.router, prefix="/api/sidebar", tags=["sessions"]
    )
    app.include_router(persistence_pearls.router, prefix="/api/pearls", tags=["pearls"])
    app.include_router(given_routes.router, prefix="/api/given", tags=["given"])
    app.include_router(persistence_usage.router, prefix="/api/usage", tags=["usage"])

    # Registry and config prefixes mount the catalog routers directly so existing
    # frontend URLs and concern-specific URLs share one implementation.
    app.include_router(
        catalog_packages.router, prefix="/api/registry", tags=["registry"]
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

    app.include_router(gem_book_route.router, prefix="/api/gems", tags=["gems"])
    app.include_router(gems_route.router, prefix="/api/gems", tags=["gems"])
    app.include_router(gem_chat_route.router, prefix="/api/gems", tags=["gems"])
    app.include_router(looks_route.router, prefix="/api/looks", tags=["gems"])
    app.include_router(
        happenings_route.router, prefix="/api/happenings", tags=["happenings"]
    )
    app.include_router(stickers_route.router, prefix="/api/stickers", tags=["stickers"])
    app.include_router(voice_hear.router, prefix="/api/voice", tags=["voice"])
    app.include_router(
        symbionts_route.router, prefix="/api/symbionts", tags=["symbionts"]
    )

    # The non-empty Studio prefix permits composite routers to expose empty-path
    # index routes under FastAPI's prefix/path validation rules.
    app.include_router(build_studio_router(), prefix="/api/studio")

    # Process-wide metrics snapshot — read by the Stats tab + the
    # Dashboard mini-strip. Subscribes the aggregator on first call so
    # mounting the route is enough to start collecting data.
    app.include_router(metrics_route.router, prefix="/api/metrics", tags=["metrics"])
    app.include_router(jobs_route.router, prefix="/api/jobs", tags=["jobs"])
    # /api/nodes: 404 while no workers may connect.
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
    app.include_router(joining_router, prefix="/api/lab/joining", tags=["lab"])
    app.include_router(joined_router, prefix="/api/lab/joined", tags=["lab"])
    app.include_router(ssh_router, prefix="/api/lab/ssh", tags=["lab"])
    # /api/app/* — wrapper-aware self-update HTTP surface.
    app.include_router(app_update_route.router, prefix="/api/app", tags=["app-update"])
    # /api/app/shims — opt-in terminal command (``kt``) for desktop installs.
    app.include_router(app_shims_route.router, prefix="/api/app", tags=["app-shims"])
    app.include_router(app_open_route.router, prefix="/api/app", tags=["app-open"])
    app.include_router(
        app_at_login_route.router, prefix="/api/app", tags=["app-at-login"]
    )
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
    app.mount("/api/ext", ExtensionDispatcher(app))

    # WebSocket routes
    app.include_router(ws_changes.router, tags=["ws"])
    app.include_router(ws_daemon_logs.router, tags=["ws"])
    app.include_router(ws_files.router, tags=["ws"])
    app.include_router(ws_io.router, tags=["ws"])
    app.include_router(ws_logs.router, tags=["ws"])
    app.include_router(ws_search_build.router, tags=["ws"])
    app.include_router(ws_observer.router, tags=["ws"])
    app.include_router(ws_pty.router, tags=["ws"])
    app.include_router(ws_program_sign_in.router, tags=["ws"])
    app.include_router(ws_page.router, tags=["ws"])
    app.include_router(ws_screen.router, tags=["ws"])
    app.include_router(ws_runtime_graph.router, tags=["ws"])
    app.include_router(ws_trace.router, tags=["ws"])

    # Static file serving for built web frontend (SPA)
    if static_dir and static_dir.is_dir():
        _mount_spa(app, static_dir)
    elif static_dir:
        _say_page_is_not_built(app)
    answer_unknown_routes(app)

    return app


def _mount_phase0_stubs(app: FastAPI) -> None:
    """Mount catalog, identity, session, persistence, and attach routers."""
    # Catalog — read-only discovery
    app.include_router(
        catalog_packages.router, prefix="/api/catalog/packages", tags=["catalog"]
    )
    # Marketplace — TerrariumMarket-backed browse + install + source mgmt.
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
    app.include_router(catalog_deleted.router, prefix="/api/catalog", tags=["catalog"])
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
    app.include_router(lessons_route.router, prefix="/api/lessons", tags=["identity"])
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
    app.include_router(
        identity_attention.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(identity_spawn.router, prefix="/api/settings", tags=["identity"])
    app.include_router(identity_node.router, prefix="/api/settings", tags=["identity"])
    app.include_router(identity_logs.router, prefix="/api/settings", tags=["identity"])
    app.include_router(
        identity_downloads.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(
        identity_compact_idle.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(
        identity_pictures.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(voice_settings.router, prefix="/api/settings", tags=["identity"])
    app.include_router(own_node.router, prefix="/api/node", tags=["system"])
    app.include_router(
        identity_browser.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(
        identity_computer.router, prefix="/api/settings", tags=["identity"]
    )
    app.include_router(identity_media.router, prefix="/api/settings", tags=["identity"])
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
        sessions_rooms.router, prefix="/api/sessions/rooms", tags=["sessions"]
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
        sessions_left_running.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_chat.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(sessions_task.router, prefix="/api/sessions", tags=["sessions"])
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
        sessions_creatures_budding.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_undo.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_shell_lines.router,
        prefix="/api/sessions",
        tags=["sessions"],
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
        sessions_creatures_servers.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_asking.router, prefix="/api/sessions", tags=["sessions"]
    )
    app.include_router(
        sessions_creatures_pictures.router, prefix="/api/sessions", tags=["sessions"]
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


def _say_page_is_not_built(app: FastAPI) -> None:
    """Tell a browser at ``/`` how this KT gets its page."""

    @app.get("/", include_in_schema=False)
    async def page_is_not_built() -> PlainTextResponse:
        return PlainTextResponse(
            "This KT runs from its source and its page is not built yet.\n"
            "Build it once, then restart KT:\n\n"
            "npm run build --prefix src/kohakuterrarium-frontend\n",
            status_code=503,
        )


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
    static_dir_resolved = static_dir.resolve()

    def _index() -> FileResponse:
        headers = {"Cache-Control": "no-cache"}
        return FileResponse(str(index_html), media_type="text/html", headers=headers)

    def _resolve_static_path(full_path: str) -> Path | None:
        """Return an existing file only when it resolves beneath ``static_dir``."""
        if not full_path or full_path.startswith("/"):
            return None
        # An absolute one may name a network folder, and looking there signs in to it.
        if ".." in full_path.split("/") or PurePath(full_path).anchor:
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

    @app.get("/{full_path:page}")
    async def spa_fallback(full_path: str):
        # Common case: ``GET /`` → index.html, no filesystem walk.
        if not full_path:
            return _index()
        # Real-file path: off-load the existence check so a slow disk
        # doesn't stall the event loop.  ``FileResponse`` itself
        # streams via anyio's threadpool, so once we've decided what
        # to serve the body transfer is non-blocking.
        target = await run_in_io_executor(_resolve_static_path, full_path)
        if target is not None:
            return FileResponse(str(target), media_type=media_type(target))
        # Everything else → index.html (Vue Router handles client-side routing).
        return _index()
