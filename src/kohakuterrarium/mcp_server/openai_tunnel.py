"""OpenAI's Secure MCP Tunnel: how ``tunnel-client`` is run and asked for its state."""

import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from kohakuterrarium.mcp_server.records import SECRET_HEADER

TUNNEL_ID = re.compile(r"tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}")

# Settings of another tunnel-client: other targets, keys, listeners and logs.
_FOREIGN_PREFIXES = (
    "MCP_",
    "HARPOON_",
    "HEALTH_",
    "ADMIN_UI_",
    "CLOUDFLARED_",
    "TUNNEL_CLIENT_CONFIG",
    "TUNNEL_CLIENT_PROFILE",
)
_FOREIGN = {
    "OPENAI_API_KEY",
    "OPENAI_ADMIN_KEY",
    "CONTROL_PLANE_API_KEY",
    "CONTROL_PLANE_TUNNEL_ID",
    "CONTROL_PLANE_POLL_CHANNELS",
    "CONTROL_PLANE_INITIAL_POLL_TIMEOUT",
    "ALLOW_REMOTE_UI",
    "OPEN_WEB_UI",
    "LOG_FILE",
    "LOG_HTTP_RAW_UNSAFE",
    "PID_FILE",
}
_SECRET = "KT_MCP_SECRET"
_ALL_PROXY, _SERVICE_PROXY = "TUNNEL_CLIENT_HTTP_PROXY", "CONTROL_PLANE_HTTP_PROXY"


def check_key_file(path: Path) -> None:
    """Raise ``ValueError`` unless the file holds one key as plain text."""
    try:
        key = path.read_bytes().decode("ascii").strip()
    except UnicodeDecodeError:
        key = ""
    if not key or len(key.split()) != 1:
        raise ValueError("The OpenAI key file must hold the key alone, as plain text")


def openai_command(record, url_file: Path) -> list[str]:
    """Run ``tunnel-client`` for the tunnel of ``record``; it writes where it listens."""
    return [
        record.tunnel_client_bin,
        "run",
        f"--control-plane.tunnel-id={record.openai_tunnel_id}",
        f"--control-plane.api-key=file:{record.openai_key_file}",
        # An idle poll counts as answered only when it ends.
        "--control-plane.initial-poll-timeout=2s",
        "--health.listen-addr=127.0.0.1:0",
        f"--health.url-file={url_file}",
        # At "info" it writes some 200 lines at every start.
        "--log.level=warn",
        "--log.format=struct-text",
    ]


def openai_environment(env: dict[str, str], record) -> dict[str, str]:
    """The environment of ``tunnel-client``: the way to this server, no other target."""
    kept = {
        key: value
        for key, value in env.items()
        if key.upper() not in _FOREIGN and not key.upper().startswith(_FOREIGN_PREFIXES)
    }
    # The proxy is for the way to OpenAI, never for the one to this server.
    if proxy := kept.pop(_ALL_PROXY, None):
        kept.setdefault(_SERVICE_PROXY, proxy)
    return {
        **kept,
        # The client shows this URL in its log and on its pages, never the header.
        "MCP_SERVER_URL": f"http://127.0.0.1:{record.port}/mcp",
        "MCP_EXTRA_HEADERS": f"{SECRET_HEADER}: env:{_SECRET}",
        _SECRET: record.secret,
        "MCP_OAUTH_DISCOVERY": "disabled",
    }


async def probe_openai(url_file: Path) -> tuple[bool, str | None]:
    """Whether the running ``tunnel-client`` reaches this server and OpenAI answers it."""
    try:
        base = url_file.read_text(encoding="utf-8").strip().rstrip("/")
        if urlsplit(base).hostname != "127.0.0.1":
            return False, "tunnel-client named no local address of its own"
    except (OSError, ValueError):
        return False, "tunnel-client is starting"
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            polling = await client.get(base + "/health/control-plane")
            ready = await client.get(base + "/readyz")
        if polling.status_code == 404:
            return False, "This tunnel-client is too old to be asked for its state"
        state = polling.json()
        details = state.get("details") or {}
    except (httpx.HTTPError, ValueError, AttributeError):
        return False, "tunnel-client does not answer on its local address"
    if refused := details.get("http_status"):
        said = f"OpenAI answered tunnel-client with HTTP {refused}"
        if refused in {401, 403, 404}:
            said += "; check the key, its rights and the tunnel ID"
        return False, said
    if failure := details.get("failure_category"):
        return False, f"tunnel-client does not reach OpenAI ({failure})"
    if state.get("status") != "ok":
        return False, "tunnel-client has no answer of OpenAI yet"
    if ready.status_code != 200:
        return False, "tunnel-client is not ready; see tunnel.log"
    return True, None


__all__ = [
    "TUNNEL_ID",
    "check_key_file",
    "openai_command",
    "openai_environment",
    "probe_openai",
]
