"""A fixed address of the user's own domain at Cloudflare: making it and running it."""

import re
from pathlib import Path

from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.serving.tunnel.cloudflared.command import CONNECTED, base_command
from kohakuterrarium.serving.tunnel.running import Reader

_LOGIN_LINK = re.compile(r"https://\S*argotunnel\S*")
_ROUTED = re.compile(
    r"Added CNAME (\S+) which will route"
    r"|(\S+) is already configured to route"
    r"|(\S+) updated to route"
)
_TAKEN = re.compile(r"record with that host already exists|\b1003\b")


def account_certificate(home: Path) -> Path:
    """The file cloudflared keeps the login to a Cloudflare account in."""
    return home / ".cloudflared" / "cert.pem"


def login_command(program: Path, config: Path) -> list[str]:
    """Let the user log in to Cloudflare in the browser and pick a domain."""
    write_json(config, {})
    return [str(program), "tunnel", "--config", str(config), "login"]


def create_command(
    program: Path, config: Path, certificate: Path, name: str, credentials: Path
) -> list[str]:
    """Create a tunnel in the account; its secret goes to ``credentials``."""
    account = _account_command(program, config, certificate)
    return [*account, "create", "--credentials-file", str(credentials), name]


def route_command(
    program: Path, config: Path, certificate: Path, tunnel_id: str, host: str
) -> list[str]:
    """Point a new name of the domain at the tunnel; an existing one is left alone."""
    account = _account_command(program, config, certificate)
    return [*account, "route", "dns", tunnel_id, host]


def _account_command(program: Path, config: Path, certificate: Path) -> list[str]:
    write_json(config, {})
    options = ["--config", str(config), "--origincert", str(certificate)]
    return [str(program), "tunnel", *options]


def run_command(
    program: Path, port: int, config: Path, tunnel_id: str, credentials: Path, host: str
) -> list[str]:
    """Lead ``host`` to ``port``; every other name of the tunnel finds nothing."""
    settings = {
        "tunnel": tunnel_id,
        "credentials-file": str(credentials),
        "ingress": [
            {"hostname": host, "service": f"http://127.0.0.1:{port}"},
            {"service": "http_status:404"},
        ],
    }
    return [*base_command(program, config, settings), "run", tunnel_id]


def login_link(line: str) -> str | None:
    """The page to log in at, when the line names it."""
    found = _LOGIN_LINK.search(line)
    return found.group() if found else None


def routed_name(line: str) -> str | None:
    """The name that leads to the tunnel now, when the line says so."""
    found = _ROUTED.search(line)
    return next(name for name in found.groups() if name) if found else None


def is_taken(line: str) -> bool:
    """Whether the line says that the domain has this name already."""
    return bool(_TAKEN.search(line))


class NamedReader(Reader):
    """Knows the address beforehand and waits for the connection."""

    def __init__(self, host: str) -> None:
        super().__init__()
        self.address = f"https://{host}"

    def _connected(self, line: str) -> bool:
        return CONNECTED in line


__all__ = [
    "NamedReader",
    "account_certificate",
    "create_command",
    "is_taken",
    "login_command",
    "login_link",
    "route_command",
    "routed_name",
    "run_command",
]
