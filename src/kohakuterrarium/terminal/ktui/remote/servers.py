"""Finding a KT server and its sessions, for ``kt attach``, ``kt resume`` and the ktui
launcher: ``--url``, else ``KT_SERVER_URL``, else the server ``kt serve`` recorded in
``web.json`` (see ``server_run_dir``), else ``http://127.0.0.1:8001``. Where nobody named one,
every other server of this user on this machine, the desktop app included, is asked too.
"""

import asyncio
import json
import os
import platform
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.utils.config_dir import server_run_dir
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.network.host_api import is_loopback, ports
from kohakuterrarium.utils.outside.clients import async_client, client
from kohakuterrarium.utils.wording.plain import plain_text

httpx = deferred_module("httpx")
AppPass = deferred("kohakuterrarium.terminal.ktui.remote.app_pass:AppPass")
# kohakutui, which the words of ktui need, is optional for ``kt resume``
say = deferred("kohakuterrarium.terminal.ktui.words:say")
list_api_keys = deferred("kohakuterrarium.llm.profiles.api_keys:list_api_keys")
save_api_key = deferred("kohakuterrarium.llm.profiles.api_keys:save_api_key")
stored_key = deferred("kohakuterrarium.llm.profiles.api_keys:stored_key")

logger = get_logger(__name__)

DEFAULT_URL = "http://127.0.0.1:8001"
# The list of open sessions, with what waits for the user in each.
OPEN = "/api/sessions/open"
RUNNING = "/api/sessions/active"
# Windows tries a closed port of this machine for 2 s; other systems refuse it at once.
_LOOPBACK_CONNECT_S = 0.5 if os.name == "nt" else 5
# Before the address of a server: the name its sign-in has among the stored keys.
_KEPT = "kt-server:"
# the value of X-Auth-Required on a refusal: what the server wants to know first
HOST, USER = "host", "user"


@dataclass
class Way:
    """What a server asks for before it answers: its host token, the cookie of an account."""

    token: str = ""
    account: dict[str, str] = field(default_factory=dict)

    @property
    def cookies(self) -> dict[str, str]:
        said = "; ".join(f"{name}={value}" for name, value in self.account.items())
        return {"Cookie": said} if said else {}

    @property
    def headers(self) -> dict[str, str]:
        token = {"X-KT-Host-Token": self.token} if self.token else {}
        return {**token, **self.cookies}

    @property
    def protocols(self) -> list[str] | None:
        """How a socket carries the token."""
        return [f"kt-token.{self.token}"] if self.token else None


# what is known of each server's sign-in, by its address: typed in this run, or kept
_ways: dict[str, Way] = {}


def _way(url: str) -> Way:
    url = url.rstrip("/")
    if url not in _ways:
        try:
            known = json.loads(stored_key(_KEPT + url) or "{}")
            _ways[url] = Way(str(known.get("token") or ""), dict(known["account"]))
        except (KeyError, TypeError, ValueError):
            _ways[url] = Way()
    return _ways[url]


def way_in(url: str, token: str | None = None) -> Way:
    """What was typed for the server at ``url``, now or in an earlier run, else
    ``KT_HOST_TOKEN`` for any server. ``token`` goes before both."""
    typed = _way(url)
    if token is None:
        token = typed.token or os.environ.get("KT_HOST_TOKEN") or ""
    return Way(token, typed.account)


def let_in(url: str, *, token: str = "", cookies: dict[str, str] | None = None) -> None:
    """Use what the user typed for the server at ``url``."""
    way = _way(url)
    way.token, way.account = token or way.token, cookies or way.account


def keep(url: str) -> bool:
    """Keep the sign-in of the server at ``url`` among the keys of this computer; whether
    that worked. Blocking."""
    try:
        save_api_key(_KEPT + url.rstrip("/"), json.dumps(asdict(_way(url))))
    except Exception as exc:
        logger.warning("a sign-in was not kept", server=url, error=str(exc))
        return False
    return True


def turned_away(url: str, wants: str) -> bool:
    """The server asks for ``wants``: what was known of that is forgotten. Whether there
    was any. Blocking."""
    way = _way(url)
    if not (way.token if wants == HOST else way.account):
        return False
    if wants == HOST:
        way.token = ""
    else:
        way.account = {}
    if way.token or way.account:
        keep(url)
    else:
        forget(url)
    return True


def forget(url: str) -> bool:
    """Forget the sign-in kept for the server at ``url``; False when there is none.
    Blocking."""
    name = _KEPT + url.rstrip("/")
    if not stored_key(name):
        return False
    save_api_key(name, "")
    return True


def kept_servers() -> list[str]:
    """The addresses of the servers whose sign-in is kept here. Blocking."""
    known = (name for name in list_api_keys() if name.startswith(_KEPT))
    return sorted(name.removeprefix(_KEPT) for name in known)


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


def is_here(url: str) -> bool:
    """Whether the server at ``url`` is on this computer, and names its folders."""
    return is_loopback(urlsplit(url).hostname or "")


def local_urls(explicit: str | None = None) -> list[str]:
    """Where to look for sessions: :func:`server_url`, then, when nobody named a server,
    the others of this user on this machine."""
    first = server_url(explicit)
    if explicit or os.environ.get("KT_SERVER_URL"):
        return [first]
    known = urlsplit(first)
    here = known.port if is_loopback(known.hostname or "") else None
    others = (port for port in ports() if port != here)
    return [first, *(f"http://127.0.0.1:{port}" for port in others)]


@dataclass(frozen=True)
class Reached:
    """A KT that answered, and what it says of its machines (``/api/lab/status``)."""

    url: str
    status: dict[str, Any]

    @property
    def has_machines(self) -> bool:
        return self.status.get("mode") == "lab-host"


def reach_servers() -> tuple[list[Reached], str]:
    """Every server of :func:`local_urls` that answers, and why one refused, "" for none.

    Blocking.
    """
    found, refused = [], ""
    for url in local_urls():
        try:
            with ask(url) as http:
                response = http.get("/api/lab/status")
                if response.status_code in (401, 403):
                    refused = refused or f"{url}: {refusal(response)}"
                    continue
                found.append(Reached(url, response.raise_for_status().json()))
        except (httpx.HTTPError, ValueError):
            continue
    return found, refused


def refusal(response: "httpx.Response") -> str:
    """Why the server did not do what it was asked, in its own words."""
    try:
        detail = response.json()["detail"]
    except (KeyError, TypeError, ValueError):
        return response.text or str(response.status_code)
    if isinstance(detail, dict):
        detail = detail.get("message") or detail
    return str(detail)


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


# what the list of logins of an account calls this terminal
_AGENT = f"ktui ({platform.system().replace('Darwin', 'Macintosh')})"


def _given(url: str, seconds: float | None = 5) -> dict[str, Any]:
    here = is_here(url)
    return {
        "base_url": url,
        "headers": {"User-Agent": _AGENT} | dict(way_in(url).headers),
        "timeout": httpx.Timeout(seconds, connect=_LOOPBACK_CONNECT_S if here else 5),
        "auth": AppPass(url),
    }


def client_of(url: str) -> "httpx.AsyncClient":
    """A client of the server at ``url`` for one or a few calls."""
    return async_client(**_given(url))


def ask(url: str, seconds: float | None = 5) -> "httpx.Client":
    """A client of the server at ``url`` that waits ``seconds`` for an answer; None: for
    as long as it takes."""
    return client(**_given(url, seconds))


async def rename_session(url: str, session_id: str, title: str) -> str | None:
    """Gives a session that runs in the server its title; the error, or None."""
    return await _change(url, "PUT", f"{_path(session_id)}/title", {"title": title})


async def mark_session(
    url: str, names: Iterable[str], changes: dict[str, bool]
) -> str | None:
    """Pins the session ``names``, one team, or puts it away, for the user whom the server
    knows; the error, or None."""
    body = {"names": [*names], **changes}
    return await _change(url, "PUT", "/api/sessions/marks", body)


async def delete_session(
    url: str, session_id: str, *, artifacts: bool, for_good: bool = False
) -> str | None:
    """Ends and deletes a session that runs in the server, on every machine that has a part
    of it, ``for_good`` whatever days are set; the error, or None."""
    query = f"?team=true&artifacts={str(artifacts).lower()}"
    query += "&for_good=true" if for_good else ""
    return await _change(url, "DELETE", _path(session_id) + query)


def _path(session_id: str) -> str:
    return f"/api/sessions/{named(session_id)}"


async def _change(url: str, method: str, path: str, body: Any = None) -> str | None:
    try:
        async with client_of(url) as http:
            response = await http.request(method, path, json=body, timeout=120)
    except httpx.HTTPError as exc:
        return str(exc) or type(exc).__name__
    return refusal(response) if response.is_error else None


async def stop_session(url: str, session_id: str) -> tuple[str | None, str]:
    """Stops a running session in the server (as the web's "stop session").

    Returns the error, or None when it stopped, and which part of it stops only once
    its machine is back (empty when all of it stopped)."""
    try:
        async with client_of(url) as http:
            path = f"/api/sessions/active/{named(session_id)}"
            response = await http.delete(path, timeout=120)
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


async def someone_works(url: str, session_id: str) -> bool:
    """Whether a creature of a running session works now: a turn, a sub-agent or a command.
    Also when the server does not say."""

    def creatures() -> list[dict]:
        with ask(url) as http:
            path = f"/api/sessions/active/{named(session_id)}"
            return http.get(path).raise_for_status().json()["creatures"]

    try:
        listed = await asyncio.to_thread(creatures)
    except (httpx.HTTPError, ValueError, KeyError):
        return True
    return any(
        one.get("is_processing") or any((one.get("helpers") or {}).values())
        for one in listed
    )


async def running_sessions(url: str) -> list[dict]:
    """The server's running sessions (``[]`` when it is not reachable)."""
    return [s for s in await _rows(url, RUNNING) if s.get("session_id")]


async def _rows(url: str, path: str) -> list[dict]:
    return await _answered(url, path) or []


async def _answered(url: str, path: str) -> list[dict] | None:
    """The rows of a list of the server, ``None`` when it did not answer."""
    try:
        async with client_of(url) as http:
            response = await http.get(path)
            response.raise_for_status()
            listed = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    return [row for row in listed or [] if isinstance(row, dict)]


def shown_name(row: dict[str, Any]) -> str:
    """What the lists call a session, as the page does: its title, else its summary or what
    was said first in it, both without the marks of Markdown; "" when new."""
    about = str(row.get("summary") or row.get("preview") or "")
    return str(row.get("title") or "").strip() or plain_text(about)


def said_below(row: dict[str, Any]) -> str:
    """The summary, where the lists call the session by the name the user gave it."""
    given, about = (str(row.get(key) or "").strip() for key in ("title", "summary"))
    return about if given and about != given else ""


async def _with_names(url: str) -> list[dict]:
    """The running sessions, each with the name of its file as ``saved_name``, what it is
    called as ``shown``, what stands below that as ``about``, how much waits for the user
    in it as ``to_decide``, whether KT keeps it for itself (``kept``) and where it works
    (``place``, ``pwd``, ``also_in``)."""
    said = await asyncio.gather(*(_answered(url, path) for path in (RUNNING, OPEN)))
    if said.count(None) == 1:
        # The server is there: on a busy computer one question may come too late.
        said = [
            await _answered(url, path) if one is None else one
            for path, one in zip((RUNNING, OPEN), said)
        ]
    running, opened = (one or [] for one in said)
    rows = {row.get("runtime_id"): row for row in opened}
    return [
        {
            **one,
            "url": url,
            "saved_name": row.get("saved_name") or "",
            "shown": shown_name(row),
            "about": said_below(row),
            "to_decide": row.get("to_decide") or 0,
            "kept": bool(row.get("kept_by")),
            **{key: row.get(key) for key in ("place", "pwd", "also_in")},
        }
        for one in running
        if one.get("session_id")
        for row in [rows.get(one["session_id"]) or {}]
    ]


async def to_decide_here() -> dict[str, int]:
    """How much waits for the user in each session that the servers of this computer list as
    open, by the name of its file; the one that runs it knows most."""
    urls = [f"http://127.0.0.1:{port}" for port in ports()]
    found: dict[str, int] = {}
    for rows in await asyncio.gather(*(_rows(url, OPEN) for url in urls)):
        for name, count in to_decide_by_name(rows).items():
            found[name] = max(count, found.get(name, 0))
    return found


def to_decide_by_name(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    """The same of ``rows``, the open list of one server."""
    return {str(row.get("saved_name")): row.get("to_decide") or 0 for row in rows}


async def running_everywhere(url: str | None = None) -> list[dict]:
    """The running sessions of every server of :func:`local_urls`, each once, with its
    ``url`` and the ``saved_name`` of its file."""
    found = await asyncio.gather(*map(_with_names, local_urls(url)))
    sessions: dict[str, dict] = {}
    for one in (one for some in found for one in some):
        sessions.setdefault(one["session_id"], one)
    return list(sessions.values())
