"""One tool process with independent ingress supervision and private file control."""

import argparse
import asyncio
import logging
import os
import signal
import socket
import subprocess
import time
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from mcp.types import LATEST_PROTOCOL_VERSION

from kohakuterrarium.api.mcp.tools import create_app
from kohakuterrarium.api.remote_access.shared_address import has_open
from kohakuterrarium.hosting.quiet_server import QuietServer
from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.hosting.tunnel.cloudflared.named import NamedReader
from kohakuterrarium.hosting.tunnel.cloudflared.program import kept_program
from kohakuterrarium.hosting.tunnel.cloudflared.temporary import TemporaryAddress
from kohakuterrarium.hosting.tunnel.ngrok.agent import NgrokReader
from kohakuterrarium.hosting.tunnel.openai.client import (
    ANSWER_SECONDS,
    SILENT,
    probe_client,
)
from kohakuterrarium.hosting.tunnel.running import Reader
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.management import (
    management_snapshot,
    reset_management,
    serve_management,
    stop_requested,
)
from kohakuterrarium.mcp_server.origins import answer_at
from kohakuterrarium.utils.config_dir import speaks_from
from kohakuterrarium.utils.file.lock import FileLockBusy
from kohakuterrarium.utils.network import host_api
from kohakuterrarium.utils.process.interpreter import python_command

logger = logging.getLogger(__name__)

# How often to look whether the page has the same address open, in seconds.
_LOOK_SECONDS = 3
_STOP_SECONDS = 10
_JUST_OPENED_SECONDS = 15
# The programs of these ways print when they connect and when they lose it.
_TELL_BY_THEMSELVES = frozenset({"cloudflare", "cloudflare_quick", "ngrok"})


async def _publish(store, snapshot):
    """Diagnostics cannot own the lifetime of the tool execution process."""
    try:
        await asyncio.to_thread(write_json, store.runtime_path, snapshot)
    except OSError:
        logger.warning(
            "MCP runtime status could not be published; retrying on the next update"
        )


async def probe_public(record, instance_id: str) -> bool:
    """Whether the public address leads to this exact tool instance from here.

    That it does not says nothing: a client may still get in.
    """
    try:
        async with httpx.AsyncClient(
            timeout=5, follow_redirects=False, trust_env=False, proxy=record.probe_proxy
        ) as client:
            response = await client.post(
                record.url,
                headers={"accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": LATEST_PROTOCOL_VERSION,
                        "capabilities": {},
                        "clientInfo": {"name": "kt-ingress-check", "version": "1"},
                    },
                },
            )
            if response.status_code != 200:
                return False
            instructions = response.json().get("result", {}).get("instructions", "")
            return f"KT instance_id: {instance_id}" in instructions.splitlines()
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def _until_next_look(tunnel: str, reached: bool, running_for: float) -> float:
    """Seconds; a way in that was opened just now is looked at more often."""
    if tunnel in _TELL_BY_THEMSELVES:
        return 0
    if reached or tunnel == "external":
        return 10
    return 0.5 if running_for < _JUST_OPENED_SECONDS else 2


async def _look(
    store, record, instance_id: str, tunnel, running_for: float
) -> tuple[bool | None, str | None]:
    """Whether clients reach this instance, by the word of the tunnel's program.

    An ``external`` way has no program of KT's: there it is True, or None for "not
    known". ``running_for`` is how many seconds ago the program was started.
    """
    if record.tunnel == "external":
        return await probe_public(record, instance_id) or None, None
    if record.tunnel == "openai":
        state = await probe_client(store.openai_url_path)
        overdue = state.silent and running_for >= ANSWER_SECONDS
        return state.ready, SILENT if overdue else state.said
    return await asyncio.to_thread(tunnel.is_connected), None


def _state(record, snapshot: dict) -> str:
    """How the server is, once it listens on this computer."""
    if snapshot["management"]["state"] in {"failed", "degraded"}:
        return "degraded"
    if record.tunnel == "external":
        return "ready" if snapshot.get("public_checked_at") else "starting"
    return "ready" if snapshot["public_ready"] else "offline"


class _Log:
    """What a tunnel program says of its connection in the log it writes to."""

    def __init__(self, path: Path, reader: Reader) -> None:
        self._path = path
        self._reader = reader
        self._at = path.stat().st_size if path.is_file() else 0
        self._connected = False

    def is_connected(self) -> bool:
        """What the program said last; reads what is new."""
        try:
            with self._path.open("rb") as log:
                log.seek(self._at)
                new = log.read()
        except OSError:
            logger.warning("The log of the tunnel program could not be read")
            return self._connected
        whole = new[: new.rfind(b"\n") + 1]
        self._at += len(whole)
        for line in whole.decode("utf-8", "replace").splitlines():
            said = self._reader.read(line)
            if said is not None:
                self._connected = said and self._reader.address is not None
        return self._connected


class _Guarded:
    """A tunnel program behind its guardian, which leads a known address here."""

    origin = None

    def __init__(self, process: subprocess.Popen, log: _Log | None = None) -> None:
        self._process = process
        self._log = log
        self.pid = process.pid

    def is_connected(self) -> bool:
        return self._log is not None and self._log.is_connected()

    @property
    def ended(self) -> str | None:
        code = self._process.poll()
        return None if code is None else f"Owned tunnel exited with code {code}"

    async def close(self) -> None:
        # The guardian ends the tunnel when this pipe closes; if this process
        # crashes, the system closes it.
        self._process.stdin.close()
        try:
            await asyncio.to_thread(self._process.wait, _STOP_SECONDS)
        except subprocess.TimeoutExpired:
            await asyncio.to_thread(self._kill)

    def _kill(self) -> None:
        """End a guardian that hangs, with everything it started."""
        if os.name == "posix":
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(self.pid, signal.SIGKILL)
        self._process.kill()
        self._process.wait()


def _open_way(store: EndpointStore, record, run_id: str):
    if record.tunnel == "cloudflare_quick":
        config = store.directory / "cloudflared-quick.json"
        return TemporaryAddress(kept_program(store.home_dir), record.port, config)
    if record.tunnel == "openai":
        return _Guarded(_start_tunnel(store, run_id))
    if record.tunnel == "ngrok":
        reader = NgrokReader("")
    else:
        reader = NamedReader(urlsplit(record.public_origin).hostname or "")
    log = _Log(store.directory / "tunnel.log", reader)
    return _Guarded(_start_tunnel(store, run_id), log)


def _start_tunnel(store: EndpointStore, run_id: str):
    store.openai_url_path.unlink(missing_ok=True)
    fd = os.open(
        store.directory / "tunnel.log", os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600
    )
    with os.fdopen(fd, "ab") as log:
        return subprocess.Popen(
            [
                *python_command(),
                "-m",
                "kohakuterrarium.mcp_server.tunnel",
                *store.server_arguments,
                "--run-id",
                run_id,
            ],
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=log,
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=os.name == "posix",
        )


async def _note_address(store, record, run_id: str, security, origin) -> bool:
    """Answer at the address a temporary tunnel has now, and tell it to ``status``."""
    try:
        await asyncio.to_thread(store.note_active_origin, run_id, origin)
    except (OSError, ValueError):
        logger.warning("The MCP address could not be written down; trying again")
        if origin:
            return False
    record.public_origin = origin
    answer_at(security, record.port, origin or "")
    return True


async def _look_at_page(store: EndpointStore, record, snapshot) -> None:
    """Note in ``snapshot`` whether KT's page has the address of this run open too."""
    if not record.place:
        return
    try:
        shared = await asyncio.to_thread(has_open, store.home_dir, record.place)
    except OSError:
        logger.warning("Could not look whether the page has the address open")
    else:
        snapshot["address_shared"] = shared


async def _keep_looking(store: EndpointStore, record, snapshot) -> None:
    while True:
        await asyncio.sleep(_LOOK_SECONDS)
        await _look_at_page(store, record, snapshot)


async def _monitor(
    store, record, server, serving, snapshot, management, health, security=None
):
    temporary = record.tunnel == "cloudflare_quick"
    given = 0
    tunnel = probing = None
    next_probe = next_start = opened = 0.0
    retry_delay = 1.0
    snapshot.update(
        tunnel_state="external" if record.tunnel == "external" else "starting"
    )
    await _look_at_page(store, record, snapshot)
    looking = asyncio.create_task(_keep_looking(store, record, snapshot))
    try:
        while not serving.done() and not stop_requested(store, snapshot["run_id"]):
            now = time.monotonic()
            snapshot["local_ready"] = bool(server.started)
            if record.tunnel != "external":
                if tunnel is not None and (ended := tunnel.ended) is not None:
                    if probing is not None:
                        probing.cancel()
                        await asyncio.gather(probing, return_exceptions=True)
                        probing = None
                    next_probe = 0.0
                    snapshot.update(
                        tunnel_state="reconnecting",
                        public_ready=False,
                        error=ended,
                        tunnel_pid=None,
                    )
                    await tunnel.close()
                    tunnel = None
                    if temporary and record.public_origin:
                        await _note_address(
                            store, record, snapshot["run_id"], security, None
                        )
                    next_start = now + retry_delay
                    retry_delay = min(retry_delay * 2, 30)
                if tunnel is None and now >= next_start and server.started:
                    try:
                        tunnel = _open_way(store, record, snapshot["run_id"])
                    except OSError:
                        snapshot.update(
                            tunnel_pid=None,
                            tunnel_state="reconnecting",
                            public_ready=False,
                            error="Owned tunnel launch failed; inspect local log access and process resources",
                        )
                        next_start = now + retry_delay
                        retry_delay = min(retry_delay * 2, 30)
                    else:
                        opened = now
                        snapshot.update(
                            tunnel_pid=tunnel.pid, tunnel_state="connecting"
                        )
                        if temporary and not snapshot.get("error"):
                            snapshot["error"] = "Waiting for the temporary address"
                if (
                    temporary
                    and tunnel is not None
                    and tunnel.origin
                    and not record.public_origin
                    and await _note_address(
                        store, record, snapshot["run_id"], security, tunnel.origin
                    )
                ):
                    given += 1
                    snapshot["address_changed"] = given > 1
                    next_probe = 0.0
            ingress_alive = record.tunnel == "external" or tunnel is not None
            has_address = not temporary or record.public_origin is not None
            if (
                probing is None
                and server.started
                and ingress_alive
                and has_address
                and now >= next_probe
            ):
                probing = asyncio.create_task(
                    _look(store, record, snapshot["instance_id"], tunnel, now - opened)
                )
            if probing is not None and probing.done():
                ok, error = probing.result()
                probing = None
                snapshot.update(
                    public_ready=ok if ingress_alive else False,
                    public_checked_at=time.time(),
                )
                if ok or error:
                    snapshot["error"] = error
                if record.tunnel != "external" and ingress_alive:
                    snapshot["tunnel_state"] = "online" if ok else "connecting"
                    retry_delay = 1 if ok else retry_delay
                next_probe = now + _until_next_look(record.tunnel, ok, now - opened)
            snapshot["management"] = management_snapshot(management, health)
            if server.started:
                snapshot["state"] = _state(record, snapshot)
            snapshot["updated_at"] = time.time()
            await _publish(store, snapshot)
            await asyncio.sleep(0.25)
    finally:
        looking.cancel()
        await asyncio.gather(looking, return_exceptions=True)
        if probing is not None:
            probing.cancel()
            await asyncio.gather(probing, return_exceptions=True)
        if tunnel is not None:
            await tunnel.close()


def _take_port(sock: socket.socket, store: EndpointStore, record, run_id: str) -> None:
    """Take the port of ``record``, or for a temporary run another one that is free."""
    if os.name == "nt":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", record.port))
        sock.listen()
        return
    except OSError as exc:
        if store.runs_saved(run_id):
            raise RuntimeError(
                f"Local port {record.port} is unavailable; no alternate port was selected"
            ) from exc
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    record.port = sock.getsockname()[1]
    store.note_active_port(run_id, record.port)


async def serve(store: EndpointStore, run_id: str) -> None:
    record = store.load_active(run_id)
    snapshot = {
        "run_id": run_id,
        "pid": os.getpid(),
        "ownership_acquired": True,
        "state": "starting",
        "local_ready": False,
        "public_ready": False,
        "updated_at": time.time(),
        "tunnel_pid": None,
    }
    serving = server = management = None
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        reset_management(store)
        _take_port(sock, store, record, run_id)
        host_api.announce(record.port, host_api.MCP)
        config = store.active_tools(run_id)
        app = create_app(
            config,
            secret=record.secret,
            port=record.port,
            public_origin=record.public_origin or "",
            registry=store.registry,
            base_dir=store.home_dir,
        )
        snapshot["instance_id"] = app.state.mcp_instance_id
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        server = QuietServer(
            uvicorn.Config(
                app,
                access_log=False,
                log_level="warning",
                log_config=None,
                timeout_graceful_shutdown=5,
            )
        )
        serving = asyncio.create_task(server.serve(sockets=[sock]))
        health = {"protocol_version": 1, "state": "starting", "error": None}
        management = asyncio.create_task(
            serve_management(store, run_id, app.state.workspace_pool, health=health)
        )
        await _monitor(
            store,
            record,
            server,
            serving,
            snapshot,
            management,
            health,
            app.state.mcp_security,
        )
        if serving.done():
            await serving
            if not stop_requested(store, run_id):
                snapshot["error"] = "Local server exited"
    except Exception as exc:
        snapshot.update(
            state="failed", error=str(exc).replace(record.secret, "<redacted>")
        )
    finally:
        if management is not None:
            management.cancel()
            await asyncio.gather(management, return_exceptions=True)
        if server is not None:
            server.should_exit = True
        if serving is not None:
            await asyncio.gather(serving, return_exceptions=True)
        sock.close()
        host_api.withdraw(record.port)
        snapshot.update(
            local_ready=False,
            public_ready=False,
            address_shared=False,
            tunnel_pid=None,
            updated_at=time.time(),
            management={"protocol_version": 1, "state": "stopped"},
        )
        if snapshot["state"] != "failed":
            snapshot["state"] = "stopped"
        await _publish(store, snapshot)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    os.environ["KT_CONFIG_DIR"] = str(args.home_dir.resolve())
    store = EndpointStore(args.home_dir)
    try:
        with store.instance_lock:
            write_json(
                store.runtime_path,
                {
                    "run_id": args.run_id,
                    "pid": os.getpid(),
                    "ownership_acquired": True,
                    "state": "starting",
                    "updated_at": time.time(),
                    "local_ready": False,
                    "public_ready": False,
                },
            )
            speaks_from("server")
            asyncio.run(serve(store, args.run_id))
    except FileLockBusy:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
