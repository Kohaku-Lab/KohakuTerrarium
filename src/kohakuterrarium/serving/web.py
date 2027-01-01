"""Serve the web application: FastAPI with the built Vue frontend.

The native desktop window lives in ``serving/desktop/``.
"""

import asyncio
import json
import logging
import os
import socket
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Protocol

import httpx
import uvicorn
from uvicorn.main import STARTUP_FAILURE

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.laboratory.host_token import host_token_path
from kohakuterrarium.machines.node.apart.process import start_early
from kohakuterrarium.api.started import config_dirs as _resolve_config_dirs
from kohakuterrarium.api.started import probe_url as _probe_url
from kohakuterrarium.api.started import server_address_lines
from kohakuterrarium.hosting.again import StartAnew
from kohakuterrarium.hosting.ending import REQUESTS_SECONDS, end_process_soon
from kohakuterrarium.hosting.interpreter import (
    begin_loading,
    end_loading,
    tune_server_interpreter,
)
from kohakuterrarium.hosting.page_socket import PageSocket
from kohakuterrarium.hosting.quiet_server import QuietServer
from kohakuterrarium.hosting.running_server import RunningServer, start_options
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.private import restrict_to_owner
from kohakuterrarium.utils.network.lan_address import lan_address as _lan_address
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_stderr_logging,
    get_logger,
    print_without_room,
    set_level,
)
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.network.host_api import PORTS_TRIED
from kohakuterrarium.utils.network.host_api import announce as announce_host_api
from kohakuterrarium.utils.network.host_api import ports as host_api_ports
from kohakuterrarium.utils.network.host_api import withdraw as withdraw_host_api
from kohakuterrarium.utils.process.limits import lift_process_limits

if sys.platform == "win32":
    from kohakuterrarium.utils.process.stop_event import StopEvent

logger = get_logger(__name__)

names_at_work = deferred("kohakuterrarium.api.at_work:names_at_work")
tell_of_nodes = deferred("kohakuterrarium.api.node_watch:tell_of_nodes")

# At its end a server waits this long to hear who is at work.
ASK_SECONDS = 2.0
RECORDED_WITHIN_SECONDS = 60.0
# Leaves uvicorn's loggers to KT, whose log file gets no line for every request.
_LOG_TO_FILE = {"log_config": None, "access_log": False}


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


def find_free_port(
    start: int = 8001, host: str = "127.0.0.1", max_tries: int = PORTS_TRIED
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


class _SavingServer(QuietServer):
    """A server that says when the app has closed and everything is saved."""

    def __init__(self, config: uvicorn.Config) -> None:
        super().__init__(config)
        self.saved = threading.Event()

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        await super().shutdown(sockets=sockets)
        self.saved.set()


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
    max_tries: int = PORTS_TRIED,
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
        server = _SavingServer(config)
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
        data = json.loads(read_all(path, encoding="utf-8"))
        if not isinstance(data, dict):
            return
        data.update(fields)
        restrict_to_owner(path)
        text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        # Over the old text, for which a full disk has room.
        with open(path, "r+b", buffering=0) as f:
            f.truncate(f.write(text.encode("utf-8")))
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


async def _publish_once_recorded(
    state_path: str | None, *about: Any, **more: Any
) -> None:
    """:func:`_publish_actual_port` once the command that started this server has recorded it.

    That may take it longer than the server needs to listen.
    """
    until = time.monotonic() + RECORDED_WITHIN_SECONDS
    while state_path and not Path(state_path).exists() and time.monotonic() < until:
        await asyncio.sleep(0.05)
    _publish_actual_port(state_path, *about, **more)


class Terminal(Protocol):
    """The terminal of a person who started the server and waits for its address."""

    def listening(self, url: str, notes: list[str]) -> None:
        """The server answers at ``url``; ``notes`` say who can reach it."""

    def creatures(self, news: str, status: Any, whose: str) -> None:
        """What became of the process that runs the creatures of the account ``whose``
        (``api/node_watch.py``)."""

    def ending(self) -> None:
        """The server closes its sessions, which may take some seconds."""


class _PagesGone(logging.Filter):
    """Makes no error of a browser that went away, nor of an end that does not wait for
    the pages still open in one."""

    def filter(self, record: logging.LogRecord) -> bool:
        said = str(record.msg)
        kind = record.exc_info[0] if record.exc_info else None
        gone = kind in (ConnectionResetError, ConnectionAbortedError)
        if said.startswith("Cancel %s running task") or (
            gone and "_call_connection_lost" in said
        ):
            record.levelno, record.levelname = logging.INFO, "INFO"
        return True


class _ListeningServer(_SavingServer):
    """The server of a process of its own, which ends with it.

    It calls ``listening`` once it accepts connections, and awaits ``ending`` before it
    closes them.
    """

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
        end_process_soon()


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
    event.tell(lambda: setattr(server, "should_exit", True))
    return event.name


def _forget_once_made(app, state_path: str | None, notes: list[str]) -> None:
    """Take the note on a missing administrator out of the state file once there is one."""
    command = app.state.missing_admin.command()
    if command:
        others = [note for note in notes if not note.endswith(command)]
        app.state.missing_admin.when_made.append(
            lambda: _update_state(state_path, notes=others)
        )


def _moved_line(asked: int, port: int) -> str:
    """Why the server is at ``port`` and not at ``asked``."""
    if asked in host_api_ports():
        there = _probe_url("127.0.0.1", asked)
        return (
            f"Port {asked} is used by another KT, at {there}, so this one took "
            f"port {port}."
        )
    return f"Port {asked} is used by another program, so KT took port {port}."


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
    terminal: Terminal | None = None,
) -> None:
    """Run the FastAPI service in standalone or authenticated lab-host mode.

    ``idle_exit``: stop once no session has run for that many seconds (a server started on
    demand by ktui).

    Development mode starts without a built page and serves one that is there. ``kt serve`` provides
    ``state_path`` to receive the selected port, and ``in_terminal`` when a person
    reads the output and not a log. With ``terminal`` only errors are printed, the rest
    of the log goes to its file. Lab-host mode also starts the
    WebSocket transport at ``lab_bind``, for workers that present ``lab_token`` or,
    without one, the token the host makes and shows.
    """
    configure_utf8_stdio(log=True)
    print_without_room()
    lift_process_limits(log=True)

    set_level(log_level)
    # Daemon stderr is the user-facing service log, so mirror framework logs
    # there alongside uvicorn output. Reconfiguration is idempotent.
    enable_stderr_logging(log_level if terminal is None else "ERROR")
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
        notes.append(_moved_line(asked, port))

    if dev:
        print(f"API-only mode on {url}")
        print(
            "Start vite dev server separately: "
            "npm run dev --prefix src/kohakuterrarium-frontend"
        )
    elif terminal is None:
        print(f"KohakuTerrarium web UI: {url}", flush=True)

    join_lines = worker_join_lines(app)
    # The output of a background server is a log, which holds no secrets.
    shown = notes + join_lines if in_terminal or not state_path else notes
    for note in shown if terminal is None else ():
        print(f"  {note}", flush=True)

    mark_startup("web_server_run", surface="web", host=host, port=port)
    _forget_once_made(app, state_path, notes + join_lines)
    announce_host_api(port)

    beside: list[asyncio.Task] = []

    def creatures(news: str, status: Any, whose: str) -> None:
        told = logger.warning if status.hangs else logger.info
        told("the creatures of the server", now=news, account=whose)
        if terminal is not None:
            terminal.creatures(news, status, whose)

    def listening() -> None:
        lines = notes + join_lines
        publishing = _publish_once_recorded(
            state_path, host, port, lines, stop_event=stop_event
        )
        watching = tell_of_nodes(app.state, creatures)
        beside.extend(map(asyncio.create_task, (publishing, watching)))
        if terminal is not None:
            terminal.listening(url, shown)

    async def ending() -> None:
        for task in beside:
            task.cancel()
        if terminal is not None:
            terminal.ending()
        await _tell_who_works(app, state_path)

    try:
        activity = _Activity(app) if idle_exit else None
        server = _ListeningServer(
            uvicorn.Config(
                activity or app,
                host=host,
                port=port,
                ws=PageSocket,
                timeout_graceful_shutdown=REQUESTS_SECONDS,
                **({} if terminal is None else _LOG_TO_FILE),
            ),
            listening,
            ending,
        )
        for name in ("uvicorn.error", "asyncio"):
            logging.getLogger(name).addFilter(_PagesGone())
            if terminal is not None:
                get_logger(name.partition(".")[0])
        stop_event = _ends_when_asked(server) if state_path else None
        if state_path and not in_terminal:

            def end_kept() -> None:
                _update_state(state_path, anew=True)
                server.should_exit = True

            log = Path(state_path).with_suffix(".log")
            app.state.start_anew = StartAnew(log, end_kept)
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
