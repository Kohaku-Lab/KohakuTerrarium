"""OpenAI's Secure MCP Tunnel through ``tunnel-client``, which the user installs."""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

TUNNEL_ID = re.compile(r"tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}")

# The key, its rights or the ID are wrong; waiting does not change that.
REFUSALS = frozenset({401, 403, 404})

# How long the program may take after its start until it is ready.
ANSWER_SECONDS = 60
SILENT = (
    "tunnel-client did not answer. Start it once in a terminal to see why; "
    "macOS may first ask whether it may run."
)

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
# What the user may have set for the way to OpenAI.
PROXIES = (_ALL_PROXY, _SERVICE_PROXY)


def check_key_file(path: Path) -> None:
    """Raise ``ValueError`` unless the file holds one key as plain text."""
    try:
        key = path.read_bytes().decode("ascii").strip()
    except UnicodeDecodeError:
        key = ""
    if not key or len(key.split()) != 1:
        raise ValueError("The OpenAI key file must hold the key alone, as plain text")


def run_command(
    program: str, tunnel_id: str, key_file: str, url_file: Path
) -> list[str]:
    """Run ``tunnel-client`` for one tunnel; it writes to ``url_file`` where it listens."""
    return [
        program,
        "run",
        f"--control-plane.tunnel-id={tunnel_id}",
        f"--control-plane.api-key=file:{key_file}",
        # An idle poll counts as answered only when it ends.
        "--control-plane.initial-poll-timeout=2s",
        "--health.listen-addr=127.0.0.1:0",
        f"--health.url-file={url_file}",
        # At "info" it writes some 200 lines at every start.
        "--log.level=warn",
        "--log.format=struct-text",
    ]


def run_environment(
    env: dict[str, str], url: str, secret_header: tuple[str, str]
) -> dict[str, str]:
    """The environment of ``tunnel-client``: the way to the server at ``url`` alone.

    ``secret_header`` is what the server asks for, by name and value.
    """
    name, secret = secret_header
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
        "MCP_SERVER_URL": url,
        "MCP_EXTRA_HEADERS": f"{name}: env:{_SECRET}",
        _SECRET: secret,
        "MCP_OAUTH_DISCOVERY": "disabled",
    }


@dataclass(frozen=True)
class ClientState:
    """What the running ``tunnel-client`` says about itself.

    ``said`` tells why it is not ready; ``status`` is the HTTP status of a refusal.
    ``silent`` means that the program itself has not answered.
    """

    ready: bool
    said: str | None = None
    status: int | None = None
    silent: bool = False


async def probe_client(url_file: Path) -> ClientState:
    """Whether the running ``tunnel-client`` reaches this server and OpenAI answers it."""
    try:
        base = url_file.read_text(encoding="utf-8").strip().rstrip("/")
        if urlsplit(base).hostname != "127.0.0.1":
            return ClientState(
                False, "tunnel-client named no local address of its own", silent=True
            )
    except (OSError, ValueError):
        return ClientState(False, "tunnel-client is starting", silent=True)
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            polling = await client.get(base + "/health/control-plane")
            ready = await client.get(base + "/readyz")
        if polling.status_code == 404:
            return ClientState(
                False, "This tunnel-client is too old to be asked for its state"
            )
        state = polling.json()
        details = state.get("details") or {}
    except (httpx.HTTPError, ValueError, AttributeError):
        return ClientState(
            False, "tunnel-client does not answer on its local address", silent=True
        )
    if refused := details.get("http_status"):
        said = f"OpenAI answered tunnel-client with HTTP {refused}"
        if refused in REFUSALS:
            said += "; check the key, its rights and the tunnel ID"
        return ClientState(False, said, refused)
    if failure := details.get("failure_category"):
        return ClientState(False, f"tunnel-client does not reach OpenAI ({failure})")
    if state.get("status") != "ok":
        return ClientState(False, "tunnel-client has no answer of OpenAI yet")
    if ready.status_code != 200:
        return ClientState(False, "tunnel-client is not ready; see its log")
    return ClientState(True)


__all__ = [
    "ANSWER_SECONDS",
    "ClientState",
    "PROXIES",
    "REFUSALS",
    "SILENT",
    "TUNNEL_ID",
    "check_key_file",
    "probe_client",
    "run_command",
    "run_environment",
]
