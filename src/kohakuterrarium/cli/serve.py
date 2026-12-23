import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.cli._config_layers import (
    apply_cli_to_overrides,
    load_layered_config,
)
from kohakuterrarium.cli.serve_tunnel import add_tunnel_subparser, serve_tunnel_cli
from kohakuterrarium.cli.version import get_git_info, get_package_version
from kohakuterrarium.llm.scripted_server import require_scripted_server
from kohakuterrarium.serving.web import run_web_server
from kohakuterrarium.utils.config_dir import server_run_dir
from kohakuterrarium.utils.interpreter import python_command
from kohakuterrarium.utils.logging import enable_stderr_logging
from kohakuterrarium.utils.process_identity import (
    Match,
    created_at,
    identity,
    is_running,
    match,
)


def pid_path() -> Path:
    """The background server's process id file."""
    return server_run_dir() / "web.pid"


def state_path() -> Path:
    """The background server's address, version and start options."""
    return server_run_dir() / "web.json"


def log_path() -> Path:
    """The background server's output."""
    return server_run_dir() / "web.log"


def loopback_url(url: str) -> str:
    """A server bound to every interface is reached on this machine's loopback."""
    return url.replace("://0.0.0.0", "://127.0.0.1").replace("://:::", "://[::1]:")


def _utc_now_iso() -> str:
    """Return the current UTC time in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def _load_state() -> dict:
    """Load daemon state, returning an empty mapping on invalid data."""
    if not state_path().exists():
        return {}
    try:
        with open(state_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(data: dict) -> None:
    """Persist daemon state as JSON."""
    server_run_dir().mkdir(parents=True, exist_ok=True)
    with open(state_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)


def _remove_runtime_files() -> None:
    """Remove daemon PID and state files."""
    for path in (pid_path(), state_path()):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def _current_runtime() -> dict:
    """Return saved daemon state and what its process id names now."""
    state = _load_state()
    pid = int(state.get("pid", 0) or 0)
    found = _find_server(state, pid)
    return {
        "state": state,
        "pid": pid,
        "found": found,
        "alive": found is Match.SAME,
    }


def _find_server(state: dict, pid: int) -> Match:
    """Tell whether ``pid`` is still the server that ``state`` describes."""
    try:
        started_at = datetime.fromisoformat(str(state.get("started_at", "")))
    except ValueError:
        started_at = None
    return match(pid, state.get("process"), started_at)


def explain_mismatch(pid: int, found: Match) -> str:
    """Say what became of a recorded server whose process id names something else."""
    created = created_at(pid)
    since = f" (started {created.astimezone():%Y-%m-%d %H:%M:%S})" if created else ""
    if found is Match.OTHER:
        return (
            f"The server that was recorded has ended; its process id {pid} now belongs "
            f"to another process{since}, which is left alone."
        )
    by_hand = f"taskkill /PID {pid} /T /F" if sys.platform == "win32" else f"kill {pid}"
    return (
        f"Cannot tell whether process {pid}{since} is the KohakuTerrarium server, so it "
        f"is left alone. If it is, end it with: {by_hand}\n"
        f"If it is not, delete {state_path()}"
    )


def _write_started_state(
    *, pid: int, host: str, port: int, dev: bool, log_level: str
) -> None:
    """Persist the initial state for a spawned daemon."""
    git = get_git_info()
    _save_state(
        {
            "pid": pid,
            "process": identity(pid),
            "host": host,
            "port": port,
            "url": f"http://{host}:{port}",
            "dev": dev,
            "log_level": log_level,
            "started_at": _utc_now_iso(),
            "cwd": str(Path.cwd()),
            "python": sys.executable,
            "log_path": str(log_path()),
            "version": get_package_version(),
            "git_commit": git.get("short_commit", "") or git.get("summary", ""),
        }
    )
    server_run_dir().mkdir(parents=True, exist_ok=True)
    pid_path().write_text(str(pid), encoding="utf-8")


def _spawn_server_process(
    host: str,
    port: int,
    dev: bool,
    log_level: str,
    *,
    mode: str = "standalone",
    lab_bind: str = "",
    lab_token: str = "",
    idle_exit: float | None = None,
) -> int:
    """Spawn a detached web-server subprocess and return its PID."""
    server_run_dir().mkdir(parents=True, exist_ok=True)
    log_file = open(log_path(), "a", encoding="utf-8")  # noqa: SIM115
    cmd = [
        *python_command(),
        "-m",
        "kohakuterrarium",
        "__run-server",
        "--host",
        host,
        "--port",
        str(port),
        "--state-path",
        str(state_path()),
    ]
    if dev:
        cmd.append("--dev")
    cmd.extend(["--log-level", str(log_level)])
    if mode and mode != "standalone":
        cmd.extend(["--mode", mode])
    if lab_bind:
        cmd.extend(["--lab-bind", lab_bind])
    if lab_token:
        cmd.extend(["--lab-token", lab_token])
    if idle_exit:
        cmd.extend(["--idle-exit", str(idle_exit)])

    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "stdout": log_file,
        "stderr": log_file,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(cmd, **kwargs)
    finally:
        log_file.close()
    return proc.pid


def _wait_until_alive(pid: int, timeout: float = 3.0) -> bool:
    """Wait briefly for a subprocess to become observable."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_running(pid):
            return True
        time.sleep(0.1)
    return is_running(pid)


def _wait_until_bound(pid: int, timeout: float = 30.0) -> str:
    """Wait for the subprocess to publish its actual bound port.

    Returns one of:

    - ``"bound"``  — state file flipped ``bound: true``; daemon is up.
    - ``"dead"``   — subprocess exited before binding.
    - ``"slow"``   — timeout reached, subprocess is still alive but
                     hasn't published yet (cold-start engine load can
                     legitimately take >15s — embedding model, plugin
                     discovery, FastAPI mount).  Caller should treat
                     this as a soft warning, not a hard failure: the
                     daemon will almost certainly come up shortly.

    The extended timeout avoids treating a legitimate cold start as failure.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not is_running(pid):
            return "dead"
        if _load_state().get("bound"):
            return "bound"
        time.sleep(0.1)
    if not is_running(pid):
        return "dead"
    if _load_state().get("bound"):
        return "bound"
    return "slow"


def _apply_host_layered_config(args: argparse.Namespace) -> None:
    """Fill empty argparse defaults from YAML / env layers.

    CLI flags still win when the operator passes them explicitly;
    layered config only fills the ``--port``-was-default case so a
    systemd ``EnvironmentFile`` or ``/etc/kohakuterrarium/host.yaml``
    can change the effective bind without editing the unit file.
    """
    overrides = apply_cli_to_overrides(
        args,
        {
            "host": ("http", "host"),
            "port": ("http", "port"),
            "lab_bind": ("lab", "bind"),
            "lab_token": ("lab", "token"),
            "home_dir": ("home_dir",),
            "log_level": ("log_level",),
        },
    )
    # Parser defaults are not explicit operator choices, so lower config layers
    # may replace them.
    if args.host == "127.0.0.1":
        overrides.get("http", {}).pop("host", None)
    if args.port == 8001:
        overrides.get("http", {}).pop("port", None)
    cfg = load_layered_config("host", overrides)
    args.host = cfg["http"]["host"]
    args.port = int(cfg["http"]["port"])
    lab_bind = cfg["lab"].get("bind") or ""
    lab_token = cfg["lab"].get("token") or ""
    if lab_bind and not getattr(args, "lab_bind", ""):
        args.lab_bind = lab_bind
    if lab_token and not getattr(args, "lab_token", ""):
        args.lab_token = lab_token
    home = cfg.get("home_dir") or ""
    if home and not getattr(args, "home_dir", ""):
        args.home_dir = home
    if str(cfg.get("auto_resume", True)).strip().lower() in ("0", "false", "off", "no"):
        args.no_resume = True


def _print_notes(state: dict) -> None:
    """Print what the running server says about who can reach it."""
    for note in state.get("notes") or []:
        print(f"  {note}")


def _use_home_dir(args: argparse.Namespace) -> None:
    """Make ``--home-dir`` the config folder; the server's own files stay in place."""
    if not getattr(args, "home_dir", ""):
        return
    run_dir = server_run_dir()
    os.environ["KT_CONFIG_DIR"] = args.home_dir
    if server_run_dir() != run_dir:
        # Later commands look for this server where this command would.
        os.environ["KT_SERVER_RUN_DIR"] = str(run_dir)


def _serve_tunnel(args: argparse.Namespace) -> int:
    """Manage use from other devices on the running server."""
    _use_home_dir(args)
    runtime = _current_runtime()
    url = str(runtime["state"].get("url", "")) if runtime["alive"] else ""
    return serve_tunnel_cli(args, loopback_url(url) if url else None)


def serve_start_cli(args: argparse.Namespace) -> int:
    """Start the web server in foreground or daemon mode."""
    _apply_host_layered_config(args)
    # Set the config home before spawning so the child inherits it.
    _use_home_dir(args)
    if getattr(args, "no_resume", False):
        os.environ["KT_AUTO_RESUME"] = "0"
    if getattr(args, "foreground", False):
        # Logging may already be initialized, so install stderr output directly.
        os.environ.setdefault("KT_LOG_STDERR", "1")
        enable_stderr_logging(args.log_level)
        return run_server_internal(
            argparse.Namespace(
                host=args.host,
                port=args.port,
                dev=args.dev,
                log_level=args.log_level,
                state_path=None,
                mode=getattr(args, "mode", "standalone"),
                lab_bind=getattr(args, "lab_bind", None) or None,
                lab_token=getattr(args, "lab_token", None) or None,
            )
        )

    runtime = _current_runtime()
    if runtime["alive"]:
        state = runtime["state"]
        require_scripted_server(loopback_url(str(state.get("url", ""))))
        print("KohakuTerrarium web daemon is already running")
        if state.get("idle_exit"):
            print(
                "  (started on demand by kt-ui: it stops by itself once unused; "
                "`kt serve restart` makes it stay)"
            )
        print(f"  pid:  {runtime['pid']}")
        print(f"  url:  {state.get('url', '')}")
        print(f"  log:  {state.get('log_path', log_path())}")
        return 0

    if runtime["found"] is Match.UNKNOWN:
        print(explain_mismatch(runtime["pid"], runtime["found"]))
        return 1
    if runtime["found"] is Match.OTHER:
        print(explain_mismatch(runtime["pid"], runtime["found"]))
    if runtime["pid"]:
        _remove_runtime_files()

    pid = _spawn_server_process(
        args.host,
        args.port,
        args.dev,
        args.log_level,
        mode=getattr(args, "mode", "standalone"),
        lab_bind=getattr(args, "lab_bind", "") or "",
        lab_token=getattr(args, "lab_token", "") or "",
    )
    _write_started_state(
        pid=pid,
        host=args.host,
        port=args.port,
        dev=args.dev,
        log_level=args.log_level,
    )
    status = _wait_until_bound(pid)
    if status == "dead":
        print("Failed to start KohakuTerrarium web daemon — subprocess exited.")
        print(f"Check log: {log_path()}")
        _remove_runtime_files()
        return 1

    state = _load_state()
    if status == "slow":
        # A live subprocess that has not published a port is still a valid cold start.
        print("KohakuTerrarium web daemon starting (still booting)")
        print(f"  pid:  {pid}")
        print(f"  url:  {state.get('url', '') or f'http://{args.host}:{args.port}'}")
        print(f"  log:  {log_path()}")
        print("  note: run 'kt serve status' in a few seconds to confirm.")
        return 0

    print("KohakuTerrarium web daemon started")
    print(f"  pid:  {pid}")
    print(f"  url:  {state.get('url', '')}")
    print(f"  log:  {log_path()}")
    _print_notes(state)
    return 0


def serve_stop_cli(args: argparse.Namespace) -> int:
    """Stop the managed web daemon, escalating after a timeout."""
    runtime = _current_runtime()
    pid = runtime["pid"]
    if runtime["found"] is Match.UNKNOWN:
        print(explain_mismatch(pid, runtime["found"]))
        return 1
    if not runtime["alive"]:
        if runtime["found"] is Match.OTHER:
            print(explain_mismatch(pid, runtime["found"]))
        _remove_runtime_files()
        print("KohakuTerrarium web daemon is not running.")
        return 0

    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid), "/T"],
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
            )
        else:
            os.kill(pid, signal.SIGTERM)
    except OSError as e:
        print(f"Failed to stop daemon: {e}")
        return 1

    deadline = time.time() + float(args.timeout)
    while time.time() < deadline:
        if _find_server(runtime["state"], pid).ended:
            _remove_runtime_files()
            print(f"Stopped daemon pid {pid}.")
            return 0
        time.sleep(0.1)

    try:
        if sys.platform != "win32":
            os.kill(pid, signal.SIGKILL)
    except OSError:
        pass

    time.sleep(0.2)
    if _find_server(runtime["state"], pid).ended:
        _remove_runtime_files()
        print(f"Stopped daemon pid {pid}.")
        return 0

    print(f"Daemon pid {pid} did not stop within {args.timeout} seconds.")
    return 1


def serve_status_cli() -> int:
    """Print current daemon status and saved metadata."""
    runtime = _current_runtime()
    state = runtime["state"]
    pid = runtime["pid"]
    if not pid:
        print("KohakuTerrarium web daemon: stopped")
        print(f"  log: {log_path()}")
        return 0

    if not runtime["alive"]:
        ended = runtime["found"].ended
        print(f"KohakuTerrarium web daemon: {'stale state' if ended else 'unknown'}")
        print(f"  previous pid: {pid}")
        if runtime["found"] is not Match.GONE:
            print(f"  {explain_mismatch(pid, runtime['found'])}")
        if state.get("url"):
            print(f"  url:          {state['url']}")
        print(f"  log:          {state.get('log_path', log_path())}")
        return 1

    print("KohakuTerrarium web daemon: running")
    print(f"  pid:          {pid}")
    if state.get("url"):
        print(f"  url:          {state['url']}")
    if state.get("started_at"):
        print(f"  started at:   {state['started_at']}")
    if state.get("version"):
        print(f"  version:      {state['version']}")
    if state.get("git_commit"):
        print(f"  git commit:   {state['git_commit']}")
    print(f"  log:          {state.get('log_path', log_path())}")
    _print_notes(state)
    return 0


def serve_logs_cli(args: argparse.Namespace) -> int:
    """Print or follow the managed daemon log."""
    if not log_path().exists():
        print(f"Log file not found: {log_path()}")
        return 1
    print(f"Log file: {log_path()}")
    with open(log_path(), encoding="utf-8", errors="replace") as f:
        if args.follow:
            while True:
                line = f.readline()
                if line:
                    print(line, end="")
                    continue
                time.sleep(0.25)
        else:
            lines = f.readlines()
            tail = lines[-args.lines :] if args.lines > 0 else lines
            for line in tail:
                print(line, end="")
    return 0


def serve_restart_cli(args: argparse.Namespace) -> int:
    """Restart the daemon while preserving start options."""
    stop_args = argparse.Namespace(timeout=args.timeout)
    stop_code = serve_stop_cli(stop_args)
    if stop_code not in (0,):
        return stop_code
    # Preserve all start options so restart cannot silently change server mode.
    start_args = argparse.Namespace(
        host=args.host,
        port=args.port,
        dev=args.dev,
        log_level=args.log_level,
        mode=getattr(args, "mode", "standalone"),
        lab_bind=getattr(args, "lab_bind", ""),
        lab_token=getattr(args, "lab_token", ""),
        home_dir=getattr(args, "home_dir", ""),
        foreground=getattr(args, "foreground", False),
        no_resume=getattr(args, "no_resume", False),
    )
    return serve_start_cli(start_args)


def run_server_internal(args: argparse.Namespace) -> int:
    """Run the internal foreground web-server entry point."""
    run_web_server(
        host=args.host,
        port=args.port,
        dev=args.dev,
        log_level=args.log_level,
        state_path=getattr(args, "state_path", None),
        mode=getattr(args, "mode", "standalone"),
        lab_bind=getattr(args, "lab_bind", None),
        lab_token=getattr(args, "lab_token", None),
        idle_exit=getattr(args, "idle_exit", None),
    )
    return 0


def serve_cli(args: argparse.Namespace) -> int:
    """Dispatch web-server lifecycle commands."""
    sub = getattr(args, "serve_command", None)
    if sub == "start" or sub is None:
        return serve_start_cli(args)
    if sub == "stop":
        return serve_stop_cli(args)
    if sub == "restart":
        return serve_restart_cli(args)
    if sub == "status":
        return serve_status_cli()
    if sub == "logs":
        return serve_logs_cli(args)
    if sub == "tunnel":
        return _serve_tunnel(args)
    if sub == "__run-server":
        return run_server_internal(args)
    print("Usage: kt serve [start|stop|restart|status|logs|tunnel]")
    return 0


def add_serve_subparser(subparsers) -> None:
    """Register web-server lifecycle commands."""
    serve_parser = subparsers.add_parser("serve", help="Manage the web UI daemon")
    serve_parser.set_defaults(
        serve_command="start",
        host="127.0.0.1",
        port=8001,
        dev=False,
        log_level="INFO",
    )
    serve_sub = serve_parser.add_subparsers(dest="serve_command")

    start_parser = serve_sub.add_parser("start", help="Start the web daemon")
    start_parser.add_argument("--host", default="127.0.0.1")
    start_parser.add_argument("--port", type=int, default=8001)
    start_parser.add_argument("--dev", action="store_true")
    start_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    start_parser.add_argument(
        "--mode",
        choices=["standalone", "lab-host"],
        default="standalone",
        help="standalone (default) or lab-host (multi-node controller)",
    )
    start_parser.add_argument(
        "--lab-bind",
        default="",
        help="lab-host: host:port to bind the Lab WebSocket transport (default 127.0.0.1:8100)",
    )
    start_parser.add_argument(
        "--lab-token",
        default="",
        help="lab-host: token workers must present (default: one the host makes and shows)",
    )
    start_parser.add_argument(
        "--home-dir",
        default="",
        help=(
            "config home (api keys, OAuth tokens, profiles, MCP servers, "
            "sessions). Sets KT_CONFIG_DIR. Default: ~/.kohakuterrarium."
        ),
    )
    start_parser.add_argument(
        "-f",
        "--foreground",
        action="store_true",
        help="Run inline instead of spawning a daemon (Ctrl+C to stop)",
    )
    start_parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Do not restore the sessions that were running when the server last stopped",
    )

    stop_parser = serve_sub.add_parser("stop", help="Stop the web daemon")
    stop_parser.add_argument("--timeout", type=float, default=5.0)

    restart_parser = serve_sub.add_parser("restart", help="Restart the web daemon")
    restart_parser.add_argument("--host", default="127.0.0.1")
    restart_parser.add_argument("--port", type=int, default=8001)
    restart_parser.add_argument("--dev", action="store_true")
    restart_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    restart_parser.add_argument("--timeout", type=float, default=5.0)
    restart_parser.add_argument(
        "--mode", choices=["standalone", "lab-host"], default="standalone"
    )
    restart_parser.add_argument("--lab-bind", default="")
    restart_parser.add_argument("--lab-token", default="")
    restart_parser.add_argument("--home-dir", default="")
    restart_parser.add_argument("-f", "--foreground", action="store_true")
    restart_parser.add_argument("--no-resume", action="store_true")

    serve_sub.add_parser("status", help="Show daemon status")
    add_tunnel_subparser(serve_sub)

    logs_parser = serve_sub.add_parser("logs", help="Show daemon logs")
    logs_parser.add_argument("--follow", action="store_true")
    logs_parser.add_argument("--lines", type=int, default=80)
