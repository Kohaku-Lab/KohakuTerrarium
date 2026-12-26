"""Desktop server child entry point."""

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.hosting.ending import end_process_soon, wait_ended
from kohakuterrarium.hosting.interpreter import tune_server_interpreter
from kohakuterrarium.launcher.outside.trust import trust_as_the_system_does
from kohakuterrarium.serving.desktop.shell_process import ShellProcess
from kohakuterrarium.serving.desktop.stay.server import StayingServer
from kohakuterrarium.serving.web import (
    WEB_DIST_DIR,
    _resolve_config_dirs,
    create_app,
    start_uvicorn_with_port_fallback,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_file_logging,
    enable_stderr_logging,
    get_logger,
    set_level,
)
from kohakuterrarium.utils.network.host_api import PORTS_TRIED
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.name import APP, set_process_name
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup

logger = get_logger(__name__)

explained_text = deferred("kohakuterrarium.utils.install.trouble:explained_text")
refresh_installed_shims = deferred(
    "kohakuterrarium.hosting.installs.shims:refresh_installed_shims"
)
refresh_starts = deferred("kohakuterrarium.hosting.at_login.moved:refresh_starts")


def _publish_state(path: Path, **fields) -> None:
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(fields, stream, ensure_ascii=False)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


class _WrittenState:
    """What the state file says, read again only after somebody wrote it."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._stamp: tuple[int, int, int] | None = None
        self._state: dict = {}

    def now(self) -> dict:
        try:
            stat = self._path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            if stamp != self._stamp:
                self._state = json.loads(self._path.read_text(encoding="utf-8"))
                self._stamp = stamp
        except (json.JSONDecodeError, OSError):
            self._stamp, self._state = None, {}
        return self._state


class _BoundServer:
    """A server that ends with its shell, or when the shell writes so."""

    def __init__(self, path: Path, port: int, shell: ShellProcess) -> None:
        self._shell = shell
        _publish_state(path, status="ready", port=port)

    def has_to_end(self, state: dict) -> bool:
        if state.get("status") == "shutdown":
            return True
        if not self._shell.has_ended():
            return False
        run_state.leave_alone()
        return True

    def end(self) -> None:
        """The shell deletes the state file."""


def start_desktop_server(port: int, log_level: str, *, source: bool = False):
    """Start the desktop FastAPI server and return its server and bound port."""
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    trust_as_the_system_does()
    os.environ["KT_STARTUP_SURFACE"] = "desktop"
    set_process_name(APP)
    enable_file_logging()
    set_level(log_level)
    enable_stderr_logging(log_level)
    tune_server_interpreter()
    if not source and not WEB_DIST_DIR.is_dir():
        raise RuntimeError(
            "web_dist not found — run 'npm run build --prefix "
            "src/kohakuterrarium-frontend' first"
        )
    creatures_dirs, terrariums_dirs = _resolve_config_dirs()
    mark_startup(
        "desktop_config_dirs_resolved",
        surface="desktop",
        creatures=len(creatures_dirs),
        terrariums=len(terrariums_dirs),
    )
    app = create_app(
        creatures_dirs=creatures_dirs,
        terrariums_dirs=terrariums_dirs,
        static_dir=WEB_DIST_DIR,
    )
    app.state.desktop_source = source
    mark_startup("desktop_app_created", surface="desktop")
    return start_uvicorn_with_port_fallback(
        app,
        requested_port=port,
        host="127.0.0.1",
        log_level="warning",
        max_tries=1 if source else PORTS_TRIED,
    )


def _refresh_shims() -> None:
    """Point installed terminal commands at this install; failures only reach the log."""
    try:
        for line in refresh_installed_shims():
            logger.info("shims: %s", line)
    except Exception as exc:
        logger.warning("shims: refresh failed: %s", exc)


def _refresh_starts() -> None:
    """Point what starts at login at this install when the one it named is gone."""
    try:
        for title in refresh_starts():
            logger.info("The start at login follows the app", start=title)
    except Exception as exc:
        logger.warning("The starts at login were not looked at", error=str(exc))


def run_server_child(
    port: int,
    log_level: str,
    state_path: Path,
    parent_pid: int = 0,
    *,
    source: bool = False,
    stays: bool = False,
) -> int:
    """Be the server process of a desktop shell; gives the exit code.

    With ``stays`` it goes on without its shell while a Gem lives in it.
    """
    code = _serve_shell(port, log_level, state_path, parent_pid, source, stays)
    end_process_soon(code)
    return code


def _serve_shell(
    port: int,
    log_level: str,
    state_path: Path,
    parent_pid: int,
    source: bool,
    stays: bool,
) -> int:
    """Run the server until its shell ends, and publish its ready or error state."""
    shell = ShellProcess(parent_pid)
    try:
        server, actual_port = start_desktop_server(port, log_level, source=source)
        life = (
            StayingServer(server.config.app, state_path, actual_port, shell)
            if stays
            else _BoundServer(state_path, actual_port, shell)
        )
        mark_startup("desktop_server_ready", surface="desktop", port=actual_port)
        if not source:
            _refresh_shims()
            _refresh_starts()
        written = _WrittenState(state_path)
        while not server.should_exit:
            thread = getattr(server, "_kt_thread", None)
            if thread is not None and not thread.is_alive():
                _publish_state(
                    state_path,
                    status="error",
                    error="Desktop server stopped unexpectedly.",
                )
                return 1
            if life.has_to_end(written.now()):
                server.should_exit = True
                break
            time.sleep(0.2)
        wait_ended(server)
        life.end()
        return 0
    except (Exception, SystemExit) as exc:
        logger.exception("Desktop server startup failed")
        try:
            said = explained_text(exc) or str(exc)
            _publish_state(state_path, status="error", error=said)
        except OSError:
            pass
        mark_startup(
            "desktop_startup_failed",
            surface="desktop",
            stage="server",
            error=str(exc),
        )
        return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="store_true")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument("--state-path", type=Path, required=True)
    parser.add_argument("--parent-pid", type=int, default=0)
    parser.add_argument("--stays", action="store_true")
    args = parser.parse_args()
    return run_server_child(
        args.port,
        args.log_level,
        args.state_path,
        parent_pid=args.parent_pid,
        source=args.source,
        stays=args.stays,
    )


if __name__ == "__main__":
    sys.exit(main())
