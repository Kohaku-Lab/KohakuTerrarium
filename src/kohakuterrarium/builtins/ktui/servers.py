"""Finding a KT server and its running sessions, for ``kt attach`` and the ``kt-ui``
launcher: ``--url``, else ``KT_SERVER_URL``, else the server ``kt serve`` recorded in
``web.json`` (see ``server_run_dir``), else ``http://127.0.0.1:8001``.
"""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.utils.config_dir import server_run_dir
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.host_api import is_loopback

httpx = deferred_module("httpx")

DEFAULT_URL = "http://127.0.0.1:8001"
# A server on this machine takes a connection at once; Windows tries a closed port for 2 s.
_LOOPBACK_CONNECT_S = 0.5


def server_token() -> str | None:
    """A host token for a server that asks for one (``KT_HOST_TOKEN``)."""
    return os.environ.get("KT_HOST_TOKEN") or None


def server_url(explicit: str | None = None) -> str:
    if explicit:
        return explicit if "://" in explicit else f"http://{explicit}"
    if os.environ.get("KT_SERVER_URL"):
        return os.environ["KT_SERVER_URL"]
    try:
        state = json.loads((server_run_dir() / "web.json").read_text(encoding="utf-8"))
        url = state.get("url") if isinstance(state, dict) else None
        if url:
            # a server bound to every interface is reached on this machine's loopback
            return str(url).replace("://0.0.0.0", "://127.0.0.1")
    except (OSError, ValueError):
        pass
    return DEFAULT_URL


def server_log(url: str) -> Path | None:
    """The log file of the server at ``url`` when it is the one ``kt serve`` runs on this
    machine (else None: its log is not here)."""
    try:
        state = json.loads((server_run_dir() / "web.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict) or not state.get("log_path"):
        return None
    ours = str(state.get("url", "")).replace("://0.0.0.0", "://127.0.0.1").rstrip("/")
    if ours != url.rstrip("/"):
        return None
    path = Path(str(state["log_path"]))
    return path if path.is_file() else None


def tail(path: Path, lines: int, max_bytes: int = 256 * 1024) -> list[str]:
    """The last ``lines`` lines of a (possibly large) text file."""
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read()
    except OSError:
        return []
    text = data.decode("utf-8", errors="replace").splitlines()
    return text[-lines:]


def _client(url: str) -> "httpx.AsyncClient":
    token = server_token()
    headers = {"X-KT-Host-Token": token} if token else {}
    here = is_loopback(urlsplit(url).hostname or "")
    timeout = httpx.Timeout(5, connect=_LOOPBACK_CONNECT_S if here else 5)
    return httpx.AsyncClient(base_url=url, headers=headers, timeout=timeout)


async def stop_session(url: str, session_id: str) -> tuple[str | None, str]:
    """Stops a running session in the server (as the web's "stop session").

    Returns the error, or None when it stopped, and which part of it stops only once
    its machine is back (empty when all of it stopped)."""
    try:
        async with _client(url) as http:
            response = await http.delete(f"/api/sessions/active/{session_id}")
            response.raise_for_status()
            waiting = response.json().get("waiting") or []
    except (httpx.HTTPError, ValueError) as exc:
        return str(exc) or type(exc).__name__, ""
    parts = [
        say("{name} on {machine}", name=one["name"], machine=one["machine"])
        for one in waiting
    ]
    if not parts:
        return None, ""
    return None, say("{names} stops once it is back", names=", ".join(parts))


async def running_sessions(url: str) -> list[dict]:
    """The server's running sessions (``[]`` when it is not reachable)."""
    try:
        async with _client(url) as http:
            response = await http.get("/api/sessions/active")
            response.raise_for_status()
            listed = response.json()
    except (httpx.HTTPError, ValueError):
        return []
    return [s for s in listed or [] if isinstance(s, dict) and s.get("session_id")]
