"""``kt-ui --daemon <creature>``: the session runs in the background KT server, ktui attaches.

The server is the one ``kt serve`` runs (one per machine, shared with the web UI). When none
runs, it is started for this, and then stops by itself a while after its last session ends.
Leaving ktui (``/exit``) detaches and the session keeps working; ``kt-ui attach`` (or the
launcher's running group) comes back to it, ``/stop`` there ends it.

A server older than this install (an upgrade since it started) is restarted when it has no
sessions; with sessions, or when it does not list them, it is used as it is and ktui says so.
"""

import argparse
import asyncio
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from kohakuterrarium.cli.serve.on_demand import ensure_server
from kohakuterrarium.cli.serve.serve import serve_stop_cli
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.hosting.installs.version import get_package_version
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.terminal.ktui.remote import servers as _servers
from kohakuterrarium.terrarium.config import is_recipe
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.network.host_api import is_loopback

# both need kohakutui, which is optional
sign_in = deferred("kohakuterrarium.terminal.ktui.remote.server_login:sign_in")
attach_cli = deferred("kohakuterrarium.terminal.launch.ktui_remote:attach_cli")

START_SECONDS = 120


def _sessions(url: str) -> list | None:
    """The server's running sessions, or None when it does not say (a refusal included)."""
    try:
        with _servers.ask(url, 10) as http:
            response = http.get("/api/sessions/active")
        return list(response.json()) if response.status_code < 400 else None
    except (httpx.HTTPError, ValueError):
        return None


def server_for_daemon() -> tuple[str, str | None]:
    """The server's URL, started (or restarted when it is older and idle) as needed, and a
    note for the user when it runs another version than this install."""
    info = ensure_server()
    url, version = info["url"], info["version"]
    ours = get_package_version()
    if info["started"] or not version or version == ours:
        return url, None
    if _sessions(url) == []:
        serve_stop_cli(argparse.Namespace(timeout=30))
        return ensure_server()["url"], None
    other = (
        "The KT server runs {running}, and this is {installed}. It changes over once its "
        "sessions have ended."
    )
    return url, say(other, running=version, installed=ours)


def _config_ref(ref: str) -> tuple[str, bool]:
    """The creature or recipe as the server can load it (an absolute path) and whether it is a
    recipe."""
    path = resolve_package_path(ref) if ref.startswith("@") else Path(ref)
    if path.exists():
        path = path.resolve()
        return str(path), is_recipe(path)
    # a name the server resolves itself (an installed creature)
    return ref, False


def start_session(url: str, ref: str, llm: str | None) -> str:
    """Starts ``ref`` in the server; its session id."""
    config_path, recipe = _config_ref(ref)
    body = {"config_path": config_path, "watched": True}
    if is_loopback(urlsplit(url).hostname or ""):
        body["pwd"] = str(Path.cwd())
    elif ref.startswith("@"):
        # its packages are elsewhere than here
        body["config_path"] = ref
    if llm:
        body["llm"] = llm
    kind = "terrarium" if recipe else "creature"
    with _servers.ask(url, START_SECONDS) as http:
        response = http.post(f"/api/sessions/active/{kind}", json=body)
    if response.status_code >= 400:
        failed = "The server did not start {name}: {reason}"
        raise RuntimeError(say(failed, name=ref, reason=_servers.refusal(response)))
    return str(response.json()["session_id"])


def _signed_in(url: str) -> bool:
    """Whether the server lets this terminal in, asking for the sign-in where one can be
    typed; why not is said."""
    asks = is_terminal(sys.stdin) and is_terminal(sys.stdout)
    why = asyncio.run(sign_in(url, ask=asks))
    if why:
        print(why, file=sys.stderr)
    return why == ""


def daemon_cli(ns: argparse.Namespace, ref: str) -> int:
    """``kt-ui --daemon <ref>``, in the server that ``--url`` names where it does."""
    if getattr(ns, "add_creatures", None) or getattr(ns, "add_channels", None):
        print(
            say(
                "--add and --channel do not go with --daemon. Add creatures and channels "
                "on the page Graph once it is open."
            )
        )
        return 2
    try:
        named = getattr(ns, "url", None)
        url, note = (_servers.server_url(named), None) if named else server_for_daemon()
        if not _signed_in(url):
            return 1
        session_id = start_session(url, ref, getattr(ns, "llm", None))
    except (RuntimeError, httpx.HTTPError) as exc:
        print(say("Error: {error}", error=reason(exc)))
        return 1
    if note:
        print(note)
    print(say("{name} runs in the background now.", name=ref))
    stays = "/exit leaves it running. Come back with: {command}"
    where = f" --url {url}" if named else ""
    print(say(stays, command=f"kt attach {session_id}{where}"))
    return attach_cli(session_id, url, None, getattr(ns, "renderer", None))


__all__ = ["daemon_cli", "server_for_daemon", "start_session"]
