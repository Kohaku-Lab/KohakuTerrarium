"""Configuration-environment commands for the owned MCP supervisor."""

import os
import secrets
import socket
import subprocess
import time
from contextlib import nullcontext, suppress
from pathlib import Path

from kohakuterrarium.hosting.records import (
    lifecycle_command,
    workspace_identity,
    write_json,
)
from kohakuterrarium.mcp_server.endpoint import Endpoint, EndpointStore
from kohakuterrarium.mcp_server.patience import Patience
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.process.interpreter import python_command

# A busy computer needs its time to start Python; only then ``wait`` begins to count.
_COMING_UP_SECONDS = 60


def is_running(store: EndpointStore) -> bool:
    return FileLock(store.instance_lock.path).is_taken()


def runs_at(home: Path, place: str) -> bool:
    """Whether the endpoint of a config folder runs at ``place``.

    That is an address, or the ID of a tunnel at OpenAI.
    """
    store = EndpointStore(home)
    try:
        record = store.load_active(store.runtime().get("run_id", ""))
        return record.place == place and is_running(store)
    except (OSError, ValueError):
        return False


def status(store: EndpointStore) -> dict:
    """What runs and what is set up; ``configured`` is None when nothing is."""
    record, _ = store.read_configuration()
    snapshot = store.runtime()
    running = is_running(store)
    if not snapshot and running:
        snapshot = {
            "state": "unresponsive",
            "local_ready": False,
            "public_ready": False,
            "error": "Runtime status unavailable; process ownership is determined by its lock",
        }
    if not running:
        snapshot.update(
            state="stopped",
            local_ready=False,
            public_ready=False,
            pid=None,
            address_shared=False,
            tunnel_pid=None,
            tunnel_state=(
                "external" if record and record.tunnel == "external" else "stopped"
            ),
            management={"protocol_version": 1, "state": "stopped"},
        )
    elif snapshot.get("updated_at") and time.time() - snapshot["updated_at"] > 30:
        snapshot.update(state="unresponsive", public_ready=False)
    configured = store.configuration_summary(record) if record else None
    active = None
    from_setup = True
    if running:
        try:
            active = store.active_summary(snapshot.get("run_id", ""))
            from_setup = store.runs_saved(snapshot.get("run_id", ""))
        except ValueError:
            snapshot.update(
                state="unresponsive",
                public_ready=False,
                error="Active configuration unavailable; stop and start this endpoint once",
            )
    changes = (
        {
            key: {"running": active[key], "configured": value}
            for key, value in configured.items()
            if active[key] != value and not (key == "public_origin" and value is None)
        }
        if active is not None and configured is not None and from_setup
        else {}
    )
    effective = active if running else configured
    return {
        **snapshot,
        "running": running,
        "home_dir": workspace_identity(store.home_dir),
        "from_setup": from_setup,
        "public_origin": effective["public_origin"] if effective else None,
        "port": effective["port"] if effective else None,
        "tunnel": effective["tunnel"] if effective else None,
        "active": active,
        "configured": configured,
        "pending_changes": changes,
        "restart_required": bool(changes) if not running or active else None,
        "record_path": str(store.record_path),
    }


def connection(store: EndpointStore, *, configured: bool = False) -> Endpoint:
    """The settings a client connects with: the running ones, else the saved ones."""
    if not configured and is_running(store):
        return store.load_active(store.runtime().get("run_id", ""))
    return store.load()


def rotate(store: EndpointStore) -> dict:
    """Replace a stopped endpoint's secret, preserving its other settings."""
    with lifecycle_command(store.command_lock):
        lock = FileLock(store.instance_lock.path)
        try:
            lock.acquire()
        except FileLockBusy:
            raise RuntimeError(
                "MCP instance lock is busy; stop this endpoint before rotating, "
                "or retry if it is already stopped"
            ) from None
        try:
            record = store.load()
            record.secret = secrets.token_urlsafe(32)
            write_json(store.record_path, record.serialized())
            return {
                "state": "stopped",
                "running": False,
                "rotated": True,
                "home_dir": record.home_dir,
            }
        finally:
            lock.release()


def start(
    store: EndpointStore, *, temporary: bool = False, wait: float | None = None
) -> dict:
    """Start the saved setup, or, without one or if wanted, a temporary address.

    Waits ``wait`` seconds for the public address once the server is up; without it,
    only until a fixed address has failed to answer a few times.
    """
    return _start(store, temporary=temporary, wait=wait)


def next_start(
    store: EndpointStore, *, temporary: bool = False, again: bool = False
) -> tuple[Endpoint, bool]:
    """What the next start runs, and whether that is the saved setup.

    ``again`` is a restart: a temporary run stays one.
    """
    if again and is_running(store):
        run_id = store.runtime().get("run_id", "")
        with suppress(ValueError):
            if not store.runs_saved(run_id):
                return store.temporary(store.load_active(run_id).port), False
    saved, _ = store.read_configuration()
    if saved is not None and not temporary:
        return saved, True
    port = saved.port if saved else 8765
    return store.temporary(port if _is_free(port) else _free_port()), False


def _is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if os.name == "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _seconds(wait: float | None, record: Endpoint) -> float:
    if wait is None:
        # A new address needs time until its name can be looked up.
        return 120 if record.tunnel == "cloudflare_quick" else 30
    if not 1 <= wait <= 120:
        raise ValueError("Startup wait must be between 1 and 120 seconds")
    return wait


def _start(
    store: EndpointStore,
    *,
    temporary: bool = False,
    wait: float | None = None,
    planned: tuple[Endpoint, bool] | None = None,
) -> dict:
    with nullcontext() if planned else lifecycle_command(store.command_lock):
        if is_running(store):
            current = status(store)
            if temporary and current["tunnel"] != "cloudflare_quick":
                raise RuntimeError(
                    "MCP runs with the saved setup; run kt mcp-serve stop first"
                )
            return current
        record, saved = planned or next_start(store, temporary=temporary)
        patience = None
        if wait is None and record.tunnel != "cloudflare_quick":
            patience = Patience(record.tunnel)
        wait = _seconds(wait, record)
        store.validate(record)
        run_id = secrets.token_hex(16)
        store.save_active(run_id, record, saved=saved)
        write_json(
            store.runtime_path,
            {
                "run_id": run_id,
                "state": "starting",
                "updated_at": time.time(),
                "local_ready": False,
                "public_ready": False,
            },
        )
        log_path = store.directory / "server.log"
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "ab") as log:
            process = subprocess.Popen(
                [
                    *python_command(),
                    "-m",
                    "kohakuterrarium.serving.mcp",
                    *store.server_arguments,
                    "--run-id",
                    run_id,
                ],
                cwd=store.process_directory,
                env={
                    **os.environ,
                    "KT_CONFIG_DIR": str(store.home_dir),
                },
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                start_new_session=os.name != "nt",
                close_fds=True,
            )
        is_up = False
        deadline = time.monotonic() + max(wait, _COMING_UP_SECONDS)
        while time.monotonic() < deadline:
            snapshot = store.runtime()
            is_own = snapshot.get("run_id") == run_id
            if is_own and not is_up and snapshot.get("ownership_acquired"):
                is_up, deadline = True, time.monotonic() + wait
            if is_own and (
                snapshot.get("state") in {"ready", "failed"}
                or (patience and patience.is_over(snapshot, time.monotonic()))
            ):
                return status(store)
            if process.poll() is not None:
                result = status(store)
                result["error"] = (
                    snapshot.get("error")
                    or "MCP supervisor exited during startup; inspect server.log"
                )
                return result
            time.sleep(0.1)
        while process.poll() is None:
            try:
                store.instance_lock.acquire()
            except FileLockBusy:
                snapshot = store.runtime()
                if (
                    snapshot.get("run_id") == run_id
                    and snapshot.get("ownership_acquired") is True
                ):
                    return status(store)
                time.sleep(0.01)
            else:
                try:
                    # Fence a late handoff while reaping this exact child process.
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                finally:
                    store.instance_lock.release()
                result = status(store)
                result["error"] = (
                    "MCP supervisor did not acquire its instance lock before startup timed out"
                )
                return result
        return status(store)


def stop(store: EndpointStore, *, wait: float = 20) -> dict:
    return _stop(store, wait=wait)


def restart(store: EndpointStore, *, wait: float | None = None) -> dict:
    """Stop and start again; a temporary run gets a new address."""
    with lifecycle_command(store.command_lock):
        planned = next_start(store, again=True)
        _seconds(wait, planned[0])
        store.validate(planned[0])
        _stop(store, wait=20, locked=True)
        return _start(store, wait=wait, planned=planned)


def _stop(store: EndpointStore, *, wait: float, locked: bool = False) -> dict:
    with nullcontext() if locked else lifecycle_command(store.command_lock):
        snapshot = store.runtime()
        if not is_running(store):
            if snapshot.get("state") == "starting" and snapshot.get("run_id"):
                # Its ``start`` was cut off; it ends as soon as it comes up.
                write_json(store.stop_path, {"run_id": snapshot["run_id"]})
            return status(store)
        if not snapshot.get("run_id"):
            raise RuntimeError(
                "Instance lock is held without a runtime identity; no process was signalled"
            )
        write_json(store.stop_path, {"run_id": snapshot["run_id"]})
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if not is_running(store):
                return status(store)
            time.sleep(0.1)
        raise RuntimeError(
            "Stop request is pending; instance still owns its lock. No PID was killed"
        )
