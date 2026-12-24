"""Serve the web application: FastAPI with the built Vue frontend.

The native desktop window lives in ``serving/desktop/``.
"""

import asyncio
import json
import os
import socket
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from uvicorn.main import STARTUP_FAILURE

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.laboratory.host_token import host_token_path
from kohakuterrarium.laboratory.node.apart.process import start_early
from kohakuterrarium.packages.locations import get_package_root, packages_dir
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.serving.ending import REQUESTS_SECONDS
from kohakuterrarium.serving.interpreter import (
    begin_loading,
    end_loading,
    tune_server_interpreter,
)
from kohakuterrarium.serving.page_socket import PageSocket
from kohakuterrarium.serving.running_server import RunningServer, start_options
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.fd_limit import raise_fd_limit
from kohakuterrarium.utils.file.private import restrict_to_owner
from kohakuterrarium.utils.lan_address import lan_address as _lan_address
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_stderr_logging,
    get_logger,
    set_level,
)
from kohakuterrarium.utils.startup_trace import mark as mark_startup
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.host_api import announce as announce_host_api
from kohakuterrarium.utils.host_api import is_loopback
from kohakuterrarium.utils.host_api import withdraw as withdraw_host_api

if sys.platform == "win32":
    from kohakuterrarium.utils.stop_event import StopEvent

logger = get_logger(__name__)

names_at_work = deferred("kohakuterrarium.api.at_work:names_at_work")

# At its end a server waits this long to hear who is at work.
ASK_SECONDS = 2.0


def create_app(**kwargs):
    start_early()
    begin_loading()
    try:
        from kohakuterrarium.api.app import create_app

        return create_app(**kwargs)
    finally:
        end_loading()


# Vite places the packaged frontend beside the Python application modules.
WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "web_dist"


def _resolve_config_dirs() -> tuple[list[str], list[str]]:
    """Merge explicit, installed-package, and working-directory config paths.

    Environment paths have highest discovery precedence, followed by installed
    packages and conventional local project directories.
    """
    creatures: list[str] = []
    terrariums: list[str] = []

    # Explicit paths lead the discovery order.
    env_creatures = os.environ.get("KT_CREATURES_DIRS")
    if env_creatures:
        creatures.extend(env_creatures.split(","))
    env_terrariums = os.environ.get("KT_TERRARIUMS_DIRS")
    if env_terrariums:
        terrariums.extend(env_terrariums.split(","))

    if packages_dir().exists():
        for pkg in list_packages():
            pkg_root = get_package_root(pkg["name"])
            if pkg_root:
                c = pkg_root / "creatures"
                t = pkg_root / "terrariums"
                if c.is_dir():
                    creatures.append(str(c))
                if t.is_dir():
                    terrariums.append(str(t))

    # Local directories make project configs visible without installation.
    cwd = Path.cwd()
    for d in (cwd / "creatures", cwd / "agents"):
        if d.is_dir() and str(d) not in creatures:
            creatures.append(str(d))
    cwd_t = cwd / "terrariums"
    if cwd_t.is_dir() and str(cwd_t) not in terrariums:
        terrariums.append(str(cwd_t))

    return creatures, terrariums


def find_free_port(
    start: int = 8001, host: str = "127.0.0.1", max_tries: int = 50
) -> int:
    """Probe sequential TCP ports and return the first bindable candidate.

    The socket is closed before return, so another process may claim the port.
    Use :func:`start_uvicorn_with_port_fallback` when the caller needs a port
    verified by the actual server bind.
    """
    for offset in range(max_tries):
        port = start + offset
        try:
            wildcard = host in ("", "0.0.0.0")
            darwin = sys.platform == "darwin"
            _probe_bind(host, port, reuse=not (darwin and wildcard))
            if darwin and not wildcard:
                # Darwin permits overlapping wildcard and specific reuse binds.
                _probe_bind("0.0.0.0", port, reuse=True)
            return port
        except OSError:
            continue
    raise RuntimeError(f"No free port found in range {start}-{start + max_tries - 1}")


def _probe_bind(host: str, port: int, *, reuse: bool) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if reuse and os.name == "posix":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))


def _serve_announced(server: "uvicorn.Server") -> None:
    """Run ``server`` and withdraw its host-API announcement when it stops."""
    try:
        server.run()
    finally:
        server._kt_stopped = True
        port = getattr(server, "_kt_port", None)
        if port is not None:
            withdraw_host_api(port)


def start_uvicorn_with_port_fallback(
    app,
    *,
    requested_port: int = 8001,
    host: str = "127.0.0.1",
    max_tries: int = 50,
    log_level: str = "warning",
    startup_timeout: float = 10.0,
    requests_seconds: int = REQUESTS_SECONDS,
):
    """Start uvicorn on the first viable port and return its server and port.

    Each attempt runs in a daemon thread and waits for uvicorn to confirm its
    bind. Dead or timed-out attempts advance to the next port. The returned port
    is read from the live server socket, and callers may request shutdown by
    setting ``server.should_exit``, which leaves open requests ``requests_seconds``.
    """
    last_exc: Exception | None = None
    for offset in range(max_tries):
        port = requested_port + offset
        config = uvicorn.Config(
            app,
            host=host,
            port=port,
            log_level=log_level,
            ws=PageSocket,
            timeout_graceful_shutdown=requests_seconds,
        )
        server = uvicorn.Server(config)
        # Uvicorn runs off the main thread here, where Python forbids signal
        # handler installation.
        server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        thread = threading.Thread(
            target=_serve_announced, args=(server,), daemon=True, name=f"uvicorn-{port}"
        )
        thread.start()

        deadline = time.monotonic() + startup_timeout
        while time.monotonic() < deadline:
            if server.started:
                actual_port = port
                try:
                    sockets = (server.servers or [None])[0].sockets
                    if sockets:
                        actual_port = sockets[0].getsockname()[1]
                except Exception:
                    pass
                server._kt_thread = thread
                server._kt_port = actual_port
                announce_host_api(actual_port)
                # Its exit could not withdraw a port that was not yet recorded.
                if getattr(server, "_kt_stopped", False):
                    withdraw_host_api(actual_port)
                return server, actual_port
            if not thread.is_alive():
                # A dead startup thread indicates that this candidate never bound.
                last_exc = RuntimeError(
                    f"uvicorn thread for port {port} died before binding"
                )
                break
            time.sleep(0.01)
        else:
            # Request shutdown before retrying so timed-out threads do not accumulate.
            try:
                server.should_exit = True
            except Exception:
                pass
            last_exc = RuntimeError(
                f"uvicorn for port {port} did not start within {startup_timeout}s"
            )

    raise RuntimeError(
        f"failed to bind any port in [{requested_port}, {requested_port + max_tries})"
    ) from last_exc


def _update_state(state_path: str | None, **fields: Any) -> None:
    """Change an existing daemon state file; without a path or a file nothing happens."""
    if not state_path:
        return
    path = Path(state_path)
    if not path.exists():
        return
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return
        data.update(fields)
        restrict_to_owner(path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
    except Exception:
        pass


def _publish_actual_port(
    state_path: str | None,
    host: str,
    port: int,
    notes: list[str] | None = None,
    **more: Any,
) -> None:
    """Publish the verified server address to an existing daemon state file."""
    url = _probe_url(host, port)
    _update_state(state_path, port=port, url=url, notes=notes or [], bound=True, **more)


class _ListeningServer(uvicorn.Server):
    """A server that calls ``listening`` once it accepts connections, and awaits
    ``ending`` before it closes them."""

    def __init__(
        self,
        config: uvicorn.Config,
        listening: Callable[[], None],
        ending: Callable[[], Awaitable[None]],
    ) -> None:
        super().__init__(config)
        self._listening = listening
        self._ending = ending

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if self.started:
            self._listening()

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        await self._ending()
        await super().shutdown(sockets=sockets)


async def _tell_who_works(app: Any, state_path: str | None) -> None:
    """Let ``kt serve stop`` know which creatures have something to save."""
    if not state_path:
        return
    try:
        names = await asyncio.wait_for(names_at_work(app.state), ASK_SECONDS)
    except Exception as exc:
        logger.warning("cannot tell who is at work", error=repr(exc))
        names = []
    _update_state(state_path, ending=names)


def _ends_when_asked(server: uvicorn.Server) -> str | None:
    """The name of the event that ends a background server on Windows; elsewhere None."""
    if sys.platform != "win32":
        return None
    event = StopEvent()

    def wait() -> None:
        event.wait()
        server.should_exit = True

    threading.Thread(target=wait, daemon=True, name="kt-stop").start()
    return event.name


def _address_lines(host: str, port: int, protected: bool) -> list[str]:
    """Return the URL of a server bound to ``host``, then notes on who can reach it."""
    lines = [_probe_url(host, port)]
    if is_loopback(host):
        return lines
    if host in ("", "0.0.0.0", "::"):
        address = _lan_address()
        if address:
            lines.append(f"from other devices: http://{address}:{port}")
    if not protected:
        lines.append(
            "WARNING: no login is set. Anyone who can reach this address can run "
            "commands on this computer. See the authentication guide, or use "
            "--host 127.0.0.1."
        )
    return lines


def server_address_lines(app, host: str, port: int) -> list[str]:
    """Return the URL of ``app`` bound to ``host``, then notes on who can reach it, on
    settings that nobody can read and on a missing administrator."""
    protected = app.state.auth_config.guards_every_request
    return [
        *_address_lines(host, port, protected),
        *_unread_lines(app),
        *_admin_lines(app),
    ]


def _admin_lines(app) -> list[str]:
    command = app.state.missing_admin.command()
    if not command:
        return []
    logger.warning("Accounts are on, and there is no administrator", make_one=command)
    return [
        "WARNING: accounts are on, and there is no administrator yet. Open the page "
        f"on this computer to make one, or run: {command}"
    ]


def _unread_lines(app) -> list[str]:
    lines = []
    for one in app.state.unread_settings:
        logger.warning(
            "A setting is not understood", given=one.setting, takes=one.takes
        )
        lines.append(
            f"WARNING: {one.setting} is not understood and counts as not set. "
            f"It takes: {one.takes}"
        )
    return lines


def _forget_once_made(app, state_path: str | None, notes: list[str]) -> None:
    """Take the note on a missing administrator out of the state file once there is one."""
    command = app.state.missing_admin.command()
    if command:
        others = [note for note in notes if not note.endswith(command)]
        app.state.missing_admin.when_made.append(
            lambda: _update_state(state_path, notes=others)
        )


def worker_join_lines(app) -> list[str]:
    """How workers join a host that made its own token; empty when it was given one."""
    if not getattr(app.state, "lab_token_made", False):
        return []
    bind_host, _, port = app.state.lab_bind.rpartition(":")
    if bind_host in ("", "0.0.0.0", "::", "[::]"):
        bind_host = _lan_address() or "127.0.0.1"
    return [
        "workers join with: kt lab-client "
        f"--host ws://{bind_host}:{port} --name <name> --token={app.state.lab_token}",
        f"the token is kept in {host_token_path()}",
    ]


def run_web_server(
    host: str = "127.0.0.1",
    port: int = 8001,
    dev: bool = False,
    log_level: str = "INFO",
    state_path: str | None = None,
    in_terminal: bool = False,
    mode: str = "standalone",
    lab_bind: str | None = None,
    lab_token: str | None = None,
    idle_exit: float | None = None,
) -> None:
    """Run the FastAPI service in standalone or authenticated lab-host mode.

    ``idle_exit``: stop once no session has run for that many seconds (a server started on
    demand by ktui).

    Development mode starts without a built page and serves one that is there. ``kt serve`` provides
    ``state_path`` to receive the selected port, and ``in_terminal`` when a person
    reads the output and not a log. Lab-host mode also starts the
    WebSocket transport at ``lab_bind``, for workers that present ``lab_token`` or,
    without one, the token the host makes and shows.
    """
    configure_utf8_stdio(log=True)
    raise_fd_limit(log=True)

    set_level(log_level)
    # Daemon stderr is the user-facing service log, so mirror framework logs
    # there alongside uvicorn output. Reconfiguration is idempotent.
    enable_stderr_logging(log_level)
    tune_server_interpreter()

    if not dev and not WEB_DIST_DIR.is_dir():
        logger.error(
            "web_dist not found — run 'npm run build --prefix src/kohakuterrarium-frontend' first, "
            "or use --dev mode",
            path=str(WEB_DIST_DIR),
        )
        sys.exit(1)

    if mode == "lab-host":
        if not lab_bind:
            lab_bind = "127.0.0.1:8100"
        logger.info(
            "boot mode: lab-host",
            lab_bind=lab_bind,
            token_source="operator" if lab_token else "host",
        )
        print(f"Lab-host mode: Lab transport on ws://{lab_bind}")
    else:
        logger.info("boot mode: standalone", host=host, port=port)

    creatures_dirs, terrariums_dirs = _resolve_config_dirs()
    mark_startup(
        "web_config_dirs_resolved",
        surface="web",
        creatures=len(creatures_dirs),
        terrariums=len(terrariums_dirs),
    )

    app = create_app(
        creatures_dirs=creatures_dirs,
        terrariums_dirs=terrariums_dirs,
        static_dir=WEB_DIST_DIR,
        lab_mode=mode,
        lab_bind=lab_bind,
        lab_token=lab_token,
    )
    app.state.bound_host = host
    if not dev:
        options = start_options(host, port, log_level, mode, lab_bind or "")
        app.state.at_login = RunningServer(config_path(), options, lab_token or "")
    mark_startup("web_app_created", surface="web")

    # The requested port names this server even if the bound port drifts.
    run_state.SERVER_KEY = f"port:{port}"
    # Probe forward so direct web serving can tolerate a busy requested port.
    asked = port
    try:
        port = find_free_port(start=port, host=host)
    except RuntimeError as e:
        logger.error("Port allocation failed", error=str(e))
        sys.exit(1)

    url, *notes = server_address_lines(app, host, port)
    if port != asked:
        notes.append(
            f"Port {asked} is used by another program, so KT took port {port}."
        )

    if dev:
        print(f"API-only mode on {url}")
        print(
            "Start vite dev server separately: "
            "npm run dev --prefix src/kohakuterrarium-frontend"
        )
    else:
        print(f"KohakuTerrarium web UI: {url}", flush=True)

    join_lines = worker_join_lines(app)
    # The output of a background server is a log, which holds no secrets.
    for note in notes + join_lines if in_terminal or not state_path else notes:
        print(f"  {note}", flush=True)

    mark_startup("web_server_run", surface="web", host=host, port=port)
    _forget_once_made(app, state_path, notes + join_lines)
    announce_host_api(port)
    try:
        activity = _Activity(app) if idle_exit else None
        server = _ListeningServer(
            uvicorn.Config(
                activity or app,
                host=host,
                port=port,
                ws=PageSocket,
                timeout_graceful_shutdown=REQUESTS_SECONDS,
            ),
            lambda: _publish_actual_port(
                state_path, host, port, notes + join_lines, stop_event=stop_event
            ),
            partial(_tell_who_works, app, state_path),
        )
        stop_event = _ends_when_asked(server) if state_path else None
        if idle_exit:
            threading.Thread(
                target=_exit_when_idle,
                args=(server, activity, _probe_url(host, port), idle_exit),
                daemon=True,
                name="kt-idle-exit",
            ).start()
        try:
            server.run()
        except KeyboardInterrupt:
            pass
        if not server.started:
            sys.exit(STARTUP_FAILURE)
    finally:
        withdraw_host_api(port)


IDLE_POLL = 15.0
# the idle check's own requests carry this header and do not count as use
PROBE_HEADER = "X-KT-Idle-Probe"


class _Activity:
    """The app, noting when it was last used: every request and WebSocket (the web UI open
    in a browser, a ktui attached) except the idle check's own."""

    def __init__(self, app) -> None:
        self.app = app
        self.last = time.monotonic()
        self.open = 0

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") not in ("http", "websocket") or any(
            key == PROBE_HEADER.lower().encode() for key, _ in scope.get("headers", [])
        ):
            await self.app(scope, receive, send)
            return
        self.open += 1
        self.last = time.monotonic()
        try:
            await self.app(scope, receive, send)
        finally:
            self.open -= 1
            self.last = time.monotonic()


def _probe_url(host: str, port: int) -> str:
    if host in ("0.0.0.0", "", "127.0.0.1"):
        return f"http://127.0.0.1:{port}"
    if host == "::":
        return f"http://[::1]:{port}"
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def _exit_when_idle(
    server: "uvicorn.Server", activity: _Activity, url: str, idle: float
) -> None:
    """Asks ``server`` to stop once, for ``idle`` seconds, it has run no session, no Gem
    lives in it and nobody has used it (no request, no open socket). A listing it cannot
    read (refused, needs a token it lacks) counts as busy: then it does not stop."""
    token = os.environ.get("KT_HOST_TOKEN")
    headers = {PROBE_HEADER: "1", **({"X-KT-Host-Token": token} if token else {})}
    quiet_since = time.monotonic()
    warned = False
    while not server.should_exit:
        time.sleep(IDLE_POLL)
        try:
            response = httpx.get(
                f"{url}/api/sessions/active",
                headers=headers,
                timeout=10,
                trust_env=False,
            )
            if response.status_code >= 400:
                raise ValueError(f"HTTP {response.status_code}")
            sessions = bool(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            if not warned:
                logger.warning(
                    "idle check cannot list sessions; staying up", error=str(exc)
                )
                warned = True
            sessions = True
        now = time.monotonic()
        # Paired devices arrive at a port of their own, which ``activity`` does not see.
        state = activity.app.state
        outside = state.remote_access.is_open
        managed = state.gem_keeper.has_any() or state.symbiont_keeper.has_any()
        if sessions or activity.open or outside or managed:
            quiet_since = now
            continue
        quiet = now - max(quiet_since, activity.last)
        if quiet >= idle:
            logger.info("unused: stopping (started on demand)", idle_seconds=idle)
            server.should_exit = True
