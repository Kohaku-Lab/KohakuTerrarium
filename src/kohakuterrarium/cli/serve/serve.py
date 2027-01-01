import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.serve.config_layers import (
    apply_cli_to_overrides,
    load_layered_config,
)
from kohakuterrarium.cli.kept_aside import tell_unsaved
from kohakuterrarium.cli.words import reason, say, told
from kohakuterrarium.cli.words.serving import serve as sentences
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.hosting.installs.version import get_git_info, get_package_version
from kohakuterrarium.utils.config_dir import (
    START_LOCK,
    config_dir,
    config_path,
    server_run_dir,
    with_home,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import open_to_read, remove_file
from kohakuterrarium.utils.file.computer import cannot_lock, computer_refusal
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.platform.disk_room import tells_full
from kohakuterrarium.utils.platform.system_program import system_program
from kohakuterrarium.utils.process.interpreter import own_module, python_command
from kohakuterrarium.utils.logging import enable_stderr_logging, get_logger
from kohakuterrarium.utils.process.identity import (
    Match,
    created_at,
    identity,
    is_running,
    match,
)
from kohakuterrarium.utils.switches import AUTO_RESUME

install_lines = deferred("kohakuterrarium.utils.install.trouble:install_lines")
at_login_line = deferred("kohakuterrarium.cli.at_login.switch:at_login_line")
serve_at_login_cli = deferred("kohakuterrarium.cli.at_login.switch:serve_at_login_cli")
serve_tunnel_cli = deferred("kohakuterrarium.cli.serve.tunnel:serve_tunnel_cli")
address_without_record = deferred(
    "kohakuterrarium.cli.serve.unrecorded:address_without_record"
)
require_scripted_server = deferred(
    "kohakuterrarium.llm.scripted_server:require_scripted_server"
)
run_web_server = deferred("kohakuterrarium.serving.web:run_web_server")


if sys.platform == "win32":
    from kohakuterrarium.utils.process.stop_event import ask_to_stop

KILLED_WITHIN_SECONDS = 5.0
START_LOCK_SECONDS = 90.0

# The options of ``kt serve start`` that a restart keeps, as they are when not given.
KEPT_OPTIONS = {
    "host": None,
    "port": 8001,
    "dev": False,
    "log_level": "INFO",
    "mode": "standalone",
    "lab_bind": "",
    "lab_token": "",
    "home_dir": "",
    "no_resume": False,
}

logger = get_logger(__name__)


class StartBusy(RuntimeError):
    """Another start of the background server did not finish in time."""


def pid_path() -> Path:
    """The background server's process id file."""
    return server_run_dir() / "web.pid"


def state_path() -> Path:
    """The background server's address, version and start options."""
    return server_run_dir() / "web.json"


def log_path() -> Path:
    """The background server's output."""
    return server_run_dir() / "web.log"


@contextmanager
def start_lock() -> Iterator[None]:
    """Hold off other starts of the background server, so that two at once make one server.

    Raises :class:`StartBusy` when another start does not finish in time.
    """
    config_dir()
    server_run_dir().mkdir(parents=True, exist_ok=True)
    lock = FileLock(server_run_dir() / START_LOCK)
    deadline = time.monotonic() + START_LOCK_SECONDS
    while True:
        try:
            lock.acquire()
            break
        except FileLockBusy:
            if time.monotonic() > deadline:
                raise StartBusy("another start of the KT server did not finish")
            time.sleep(0.2)
    try:
        yield
    finally:
        lock.release()


def loopback_url(url: str) -> str:
    """A server bound to every interface is reached on this machine's loopback."""
    return url.replace("://0.0.0.0", "://127.0.0.1").replace("://:::", "://[::1]:")


def _utc_now_iso() -> str:
    """Return the current UTC time in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def _load_state(path: Path | None = None) -> dict:
    """Load daemon state, returning an empty mapping on invalid data."""
    path = path or state_path()
    if not path.exists():
        return {}
    try:
        with open_to_read(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(data: dict) -> None:
    """Persist daemon state as JSON."""
    server_run_dir().mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    write_private_text(state_path(), text)


def _remove_runtime_files() -> None:
    """Remove daemon PID and state files."""
    for path in (pid_path(), state_path()):
        remove_file(path)


def _current_runtime() -> dict:
    """Return saved daemon state and what its process id names now."""
    return _runtime_of(_load_state())


def _runtime_of(state: dict) -> dict:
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
    since = say(" (started {time})", time=_clock(created)) if created else ""
    if found is Match.OTHER:
        return say(
            "The server that was recorded has ended; its process id {pid} now belongs "
            "to another process{since}, which is left alone.",
            pid=pid,
            since=since,
        )
    unclear = say(
        "Cannot tell whether process {pid}{since} is the KohakuTerrarium server, so it "
        "is left alone. If it is, end it with: {command}",
        pid=pid,
        since=since,
        command=_by_hand(pid),
    )
    return f"{unclear}\n{say('If it is not, delete {path}', path=state_path())}"


def _by_hand(pid: int) -> str:
    """The command that ends the process."""
    return f"taskkill /PID {pid} /T /F" if sys.platform == "win32" else f"kill {pid}"


def _clock(at: datetime) -> str:
    """A time as the clock of this computer shows it."""
    return f"{at.astimezone():%Y-%m-%d %H:%M:%S}"


def _print_facts(*rows: tuple[str, object]) -> None:
    print("\n".join(facts((say(name), value) for name, value in rows)))


def _given_options(args: argparse.Namespace) -> dict:
    """What the command line of a start asked for, which its restart asks for again."""
    given = {name: getattr(args, name, None) for name in KEPT_OPTIONS}
    if given["home_dir"]:
        given["home_dir"] = str(Path(given["home_dir"]).absolute())
    return {
        name: value
        for name, value in given.items()
        if value not in (None, KEPT_OPTIONS[name])
    }


def _recorded_options(state: dict) -> dict:
    """The options that a restart of the server of ``state`` asks for again.

    KT 2 kept only where its server listened, not what was asked for.
    """
    if "given" in state:
        return state["given"] or {}
    names = ("host", "port", "dev", "log_level")
    return {name: state[name] for name in names if name in state}


def _print_other_version(state: dict) -> None:
    """Say so when the running server is of another version than this command."""
    running, installed = state.get("version"), get_package_version()
    if running and running != installed:
        print(
            "  "
            + say(
                "It still runs as KT {running}; installed is {installed}. "
                "To change over: {command}",
                running=running,
                installed=installed,
                command=with_home("kt serve restart"),
            )
        )


@contextmanager
def _recorded_here(args: argparse.Namespace) -> Iterator[str | None]:
    """Record this process as the server. Yields the file, or None when another server is
    recorded or the file cannot be written; the server runs all the same."""
    mine = False
    try:
        with start_lock():
            runtime = _current_runtime()
            if not runtime["alive"] and runtime["found"] is not Match.UNKNOWN:
                _write_started_state(
                    pid=os.getpid(),
                    host=args.host,
                    port=args.port,
                    dev=args.dev,
                    log_level=args.log_level,
                    log="",
                    given=_given_options(args),
                )
                mine = True
    except (StartBusy, OSError) as exc:
        logger.warning("this server is not recorded", error=str(exc))
    # The web server hands a SIGTERM on once it has shut down; that is an ordinary end.
    before = signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        yield str(state_path()) if mine else None
    finally:
        signal.signal(signal.SIGTERM, before)
        if mine and _load_state().get("pid") == os.getpid():
            _remove_runtime_files()


def _write_started_state(
    *,
    pid: int,
    host: str,
    port: int,
    dev: bool,
    log_level: str,
    log: str | None = None,
    given: dict | None = None,
    **more: Any,
) -> None:
    """Persist the initial state of a server; one in a terminal has an empty ``log``."""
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
            "given": given or {},
            "home": str(config_path()),
            "started_at": _utc_now_iso(),
            "cwd": str(Path.cwd()),
            "python": sys.executable,
            "log_path": str(log_path()) if log is None else log,
            "version": get_package_version(),
            "git_commit": git.get("short_commit", ""),
            **more,
        }
    )
    server_run_dir().mkdir(parents=True, exist_ok=True)
    pid_path().write_text(str(pid), encoding="utf-8")


def _is_recorded(pid: int, **facts: Any) -> bool:
    """Record a server that was started; False when the disk is too full for that."""
    try:
        _write_started_state(pid=pid, **facts)
    except OSError as exc:
        if not tells_full(exc):
            raise
        return _load_state().get("pid") == pid
    return True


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
    """Spawn a detached web-server subprocess and return its PID.

    It says where it listens once there is a record, which the caller writes then.
    """
    server_run_dir().mkdir(parents=True, exist_ok=True)
    _remove_runtime_files()
    log_file = open(log_path(), "a", encoding="utf-8")  # noqa: SIM115
    cmd = [
        *python_command(),
        *own_module("kohakuterrarium", "__run-server"),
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
    try:
        if sys.platform != "win32":
            return subprocess.Popen(cmd, start_new_session=True, **kwargs).pid
        # Out of the job of a remote login, which ends everything in it, where it lets go.
        alone = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_BREAKAWAY_FROM_JOB
        try:
            return subprocess.Popen(cmd, creationflags=alone, **kwargs).pid
        except PermissionError:
            flags = subprocess.CREATE_NO_WINDOW
            return subprocess.Popen(cmd, creationflags=flags, **kwargs).pid
    finally:
        log_file.close()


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
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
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
    # The default of the parser is no choice, so lower config layers may replace it.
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
    if AUTO_RESUME.understood(cfg.get("auto_resume")) is False:
        args.no_resume = True


def _print_notes(state: dict) -> None:
    """Print what the running server says about who can reach it."""
    for note in state.get("notes") or []:
        print(f"  {told(note, sentences.WORDS, say)}")


def _use_home_dir(args: argparse.Namespace) -> None:
    """Make ``--home-dir`` the config folder; the server's own files stay in place."""
    if not getattr(args, "home_dir", ""):
        return
    run_dir = server_run_dir()
    os.environ["KT_CONFIG_DIR"] = args.home_dir
    if server_run_dir() != run_dir:
        # Later commands look for this server where this command would.
        os.environ["KT_SERVER_RUN_DIR"] = str(run_dir)


def _is_home_of(state: dict, home: Path) -> bool:
    """Whether the server that ``state`` describes keeps its files in ``home``."""
    known = state.get("home") or (state.get("given") or {}).get("home_dir") or ""
    known = known and coerce_fs_path(known).absolute()
    return bool(known) and os.path.normcase(known) == os.path.normcase(home)


def look_in_home(args: argparse.Namespace) -> None:
    """Take the server of ``--home-dir``, else the recorded one, as the one that is meant.

    Its config folder holds from now on.
    """
    if asked := getattr(args, "home_dir", ""):
        here = server_run_dir()
        os.environ["KT_CONFIG_DIR"] = asked
        home = config_path()
        run_dir = here if _is_home_of(_load_state(here / "web.json"), home) else None
        run_dir = run_dir or home / "run"
    else:
        runtime = _current_runtime()
        if not (runtime["alive"] and runtime["state"].get("home")):
            return
        run_dir, home = server_run_dir(), Path(runtime["state"]["home"])
    os.environ["KT_CONFIG_DIR"] = str(home)
    if server_run_dir() != run_dir:
        os.environ["KT_SERVER_RUN_DIR"] = str(run_dir)


def _serve_tunnel(args: argparse.Namespace) -> int:
    """Manage use from other devices on the running server."""
    look_in_home(args)
    runtime = _current_runtime()
    url = str(runtime["state"].get("url", "")) if runtime["alive"] else ""
    return serve_tunnel_cli(args, loopback_url(url) if url else None)


def _check_home() -> None:
    """Raise why this computer refuses the config folder, without which no server starts."""
    home = config_path()
    try:
        config_dir()
        with tempfile.TemporaryFile(dir=home):
            pass
    except OSError as exc:
        if refusal := computer_refusal(exc, home):
            raise refusal from exc
        raise


@contextmanager
def _told_of_the_share() -> Iterator[None]:
    """A server that could not start says so when the share of its folder is why."""
    try:
        yield
    except SystemExit:
        if refusal := cannot_lock(config_path()):
            raise refusal from None
        raise


def serve_start_cli(args: argparse.Namespace) -> int:
    """Start the web server in foreground or daemon mode."""
    given = _given_options(args)
    _apply_host_layered_config(args)
    # Set the config home before spawning so the child inherits it.
    _use_home_dir(args)
    if getattr(args, "no_resume", False):
        os.environ["KT_AUTO_RESUME"] = "0"
    if getattr(args, "foreground", False):
        _check_home()
        # Logging may already be initialized, so install stderr output directly.
        os.environ.setdefault("KT_LOG_STDERR", "1")
        enable_stderr_logging(args.log_level)
        with _recorded_here(args) as recorded, _told_of_the_share():
            return run_server_internal(
                argparse.Namespace(
                    host=args.host,
                    port=args.port,
                    dev=args.dev,
                    log_level=args.log_level,
                    state_path=recorded,
                    in_terminal=True,
                    mode=getattr(args, "mode", "standalone"),
                    lab_bind=getattr(args, "lab_bind", None) or None,
                    lab_token=getattr(args, "lab_token", None) or None,
                )
            )

    try:
        with start_lock():
            return _start_in_background(args, given)
    except StartBusy as e:
        print(say(str(e)))
        return 1


def _start_in_background(args: argparse.Namespace, given: dict) -> int:
    """Start the server of ``args`` unless one runs, and say where it listens."""
    runtime = _current_runtime()
    if runtime["alive"]:
        state = runtime["state"]
        require_scripted_server(loopback_url(str(state.get("url", ""))))
        print(say("The KT server is running already."))
        if state.get("idle_exit"):
            print(
                say(
                    "It was started for a command and stops by itself when nobody uses "
                    "it. To make it stay: {command}",
                    command=with_home("kt serve restart"),
                )
            )
        _print_facts(
            ("address", state.get("url")),
            ("process", runtime["pid"]),
            ("log", state.get("log_path", log_path())),
        )
        _print_other_version(state)
        return 0

    if runtime["found"] is Match.UNKNOWN:
        print(explain_mismatch(runtime["pid"], runtime["found"]))
        return 1
    if runtime["found"] is Match.OTHER:
        print(explain_mismatch(runtime["pid"], runtime["found"]))
    if runtime["pid"]:
        _remove_runtime_files()

    _check_home()
    pid = _spawn_server_process(
        args.host,
        args.port,
        args.dev,
        args.log_level,
        mode=getattr(args, "mode", "standalone"),
        lab_bind=getattr(args, "lab_bind", "") or "",
        lab_token=getattr(args, "lab_token", "") or "",
    )
    recorded = _is_recorded(
        pid,
        host=args.host,
        port=args.port,
        dev=args.dev,
        log_level=args.log_level,
        given=given,
    )
    if not recorded and (url := address_without_record(pid, args.host, args.port)):
        print(say("The KT server runs in the background now."))
        _print_facts(("address", url), ("process", pid))
        print(say(sentences.NOT_RECORDED, command=_by_hand(pid)))
        return 0
    status = _wait_until_bound(pid)
    if status == "dead":
        print(say("The KT server did not start; its log says why."))
        if refusal := cannot_lock(config_path()):
            print(reason(refusal))
        _print_facts(("log", log_path()))
        for line in install_lines():
            print(line)
        _remove_runtime_files()
        return 1

    state = _load_state()
    if status == "slow":
        # A live subprocess that has not published a port is still a valid cold start.
        print(
            say(
                "The KT server is still starting. Look again in a few seconds: {command}",
                command=with_home("kt serve status"),
            )
        )
        _print_facts(
            ("address", state.get("url") or f"http://{args.host}:{args.port}"),
            ("process", pid),
            ("log", log_path()),
        )
        return 0

    print(say("The KT server runs in the background now."))
    _print_facts(("address", state.get("url")), ("process", pid), ("log", log_path()))
    _print_notes(state)
    return 0


def serve_stop_cli(args: argparse.Namespace) -> int:
    """Have the web daemon end in order, and end it when that takes too long."""
    runtime = _current_runtime()
    pid = runtime["pid"]
    if runtime["found"] is Match.UNKNOWN:
        print(explain_mismatch(pid, runtime["found"]))
        return 1
    if not runtime["alive"]:
        if runtime["found"] is Match.OTHER:
            print(explain_mismatch(pid, runtime["found"]))
        _remove_runtime_files()
        print(say("The KT server is not running."))
        return 0

    since = time.time()
    try:
        _ask_to_end(runtime["state"], pid)
    except OSError as e:
        print(say("The KT server could not be stopped: {error}", error=e))
        return 1

    if not _has_ended(runtime["state"], pid, float(args.timeout), tell=True):
        late = "It did not end within {seconds} seconds, so it is ended now."
        print(say(late, seconds=f"{args.timeout:g}"))
        try:
            _end_at_once(pid)
        except OSError:
            pass
        if not _has_ended(runtime["state"], pid, KILLED_WITHIN_SECONDS):
            print(say("The KT server (process {pid}) did not end.", pid=pid))
            return 1

    _remove_runtime_files()
    print(say("The KT server has stopped (process {pid}).", pid=pid))
    tell_unsaved(since)
    return 0


def _ask_to_end(state: dict, pid: int) -> None:
    """Have the server save its sessions and end."""
    if sys.platform != "win32":
        os.kill(pid, signal.SIGTERM)
    # One of an earlier version, or one that still starts, cannot be asked.
    elif not (state.get("stop_event") and ask_to_stop(state["stop_event"])):
        _end_at_once(pid)


def _end_at_once(pid: int) -> None:
    if sys.platform != "win32":
        os.kill(pid, signal.SIGKILL)
        return
    subprocess.run(
        [system_program("taskkill"), "/F", "/PID", str(pid), "/T"],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def _has_ended(state: dict, pid: int, seconds: float, tell: bool = False) -> bool:
    """Wait until the server has ended; ``tell`` prints whose work that ends."""
    deadline = time.monotonic() + seconds
    while True:
        ended = _find_server(state, pid).ended
        if tell and (names := ", ".join(_load_state().get("ending") or [])):
            stopped = "Stopped {names} at work and saved the work so far."
            waiting = "Waiting for {names} to stop and save the work so far."
            print(say(stopped if ended else waiting, names=names))
            tell = False
        if ended or time.monotonic() >= deadline:
            return ended
        time.sleep(0.1)


def serve_status_cli() -> int:
    """Print current daemon status and saved metadata."""
    runtime = _current_runtime()
    state = runtime["state"]
    pid = runtime["pid"]
    if not pid:
        print(say("The KT server is not running."))
        print("  " + say("Start it: {command}", command=with_home("kt serve start")))
        _print_at_login()
        return 0

    if not runtime["alive"]:
        ended = "The KT server is not running. The last one ended without notice."
        unclear = "It is not clear whether the KT server is running."
        print(say(ended if runtime["found"].ended else unclear))
        if runtime["found"] is not Match.GONE:
            print(explain_mismatch(pid, runtime["found"]))
        _print_facts(
            ("address", state.get("url")),
            ("process", pid),
            ("log", state.get("log_path", log_path())),
        )
        return 1

    print(say("The KT server is running."))
    _print_facts(
        ("address", state.get("url")),
        ("process", pid),
        ("since", _since(state)),
        ("version", state.get("version")),
        ("source code", state.get("git_commit")),
        ("log", state.get("log_path", log_path())),
    )
    _print_other_version(state)
    _print_notes(state)
    _print_at_login()
    return 0


def _since(state: dict) -> str:
    try:
        return _clock(datetime.fromisoformat(state["started_at"]))
    except (KeyError, TypeError, ValueError):
        return ""


def _print_at_login() -> None:
    if line := at_login_line():
        print(f"  {line}")


def serve_logs_cli(args: argparse.Namespace) -> int:
    """Print or follow the managed daemon log."""
    if not log_path().exists():
        print(say("There is no log yet: {path}", path=log_path()))
        return 1
    _print_facts(("log", log_path()))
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
    """Restart the daemon with the options it was started with; those given now win."""
    if home := getattr(args, "home_dir", ""):
        there = coerce_fs_path(home).absolute() / "run" / "web.json"
        if _runtime_of(_load_state(there))["alive"]:
            look_in_home(args)
    kept = {**KEPT_OPTIONS, **_recorded_options(_load_state())}
    stop_code = serve_stop_cli(argparse.Namespace(timeout=args.timeout))
    if stop_code not in (0,):
        return stop_code
    for name, value in kept.items():
        if getattr(args, name, None) is None:
            setattr(args, name, value)
    return serve_start_cli(args)


def run_server_internal(args: argparse.Namespace) -> int:
    """Run the internal foreground web-server entry point."""
    since = time.time()
    run_web_server(
        host=args.host,
        port=args.port,
        dev=args.dev,
        log_level=args.log_level,
        state_path=getattr(args, "state_path", None),
        in_terminal=getattr(args, "in_terminal", False),
        mode=getattr(args, "mode", "standalone"),
        lab_bind=getattr(args, "lab_bind", None),
        lab_token=getattr(args, "lab_token", None),
        idle_exit=getattr(args, "idle_exit", None),
    )
    if getattr(args, "in_terminal", False):
        tell_unsaved(since)
        return 0
    state = _load_state()
    # The recorded process may be the launcher of the environment, which waits for this one.
    # Whose work ended stays for the command that asked for the stop.
    # What a login started finds in the record that it is to start the server anew.
    kept = state.get("ending") or state.get("anew")
    if state.get("pid") in (os.getpid(), os.getppid()) and not kept:
        _remove_runtime_files()
    return 0


def serve_cli(args: argparse.Namespace) -> int:
    """Dispatch web-server lifecycle commands."""
    sub = getattr(args, "serve_command", None)
    if sub == "start" or sub is None:
        return serve_start_cli(args)
    if sub in ("stop", "status", "logs"):
        look_in_home(args)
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
    if sub == "at-login":
        _use_home_dir(args)
        return serve_at_login_cli(args)
    return 0
