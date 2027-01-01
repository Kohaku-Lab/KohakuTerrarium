"""What a server starts with: where configs are, and what it says of its address."""

import os
from pathlib import Path

from kohakuterrarium.packages.locations import get_package_root, packages_dir
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.network.lan_address import lan_address

logger = get_logger(__name__)


def config_dirs() -> tuple[list[str], list[str]]:
    """Merge explicit, installed-package, and working-directory config paths.

    Environment paths have highest discovery precedence, followed by installed
    packages and conventional local project directories.
    """
    creatures: list[str] = []
    terrariums: list[str] = []

    # Explicit paths lead the discovery order.
    env_creatures = os.environ.get("KT_CREATURES_DIRS")
    if env_creatures:
        creatures.extend(env_creatures.split(","))
    env_terrariums = os.environ.get("KT_TERRARIUMS_DIRS")
    if env_terrariums:
        terrariums.extend(env_terrariums.split(","))

    if packages_dir().exists():
        for pkg in list_packages():
            pkg_root = get_package_root(pkg["name"])
            if pkg_root:
                c = pkg_root / "creatures"
                t = pkg_root / "terrariums"
                if c.is_dir():
                    creatures.append(str(c))
                if t.is_dir():
                    terrariums.append(str(t))

    # Local directories make project configs visible without installation.
    cwd = Path.cwd()
    for d in (cwd / "creatures", cwd / "agents"):
        if d.is_dir() and str(d) not in creatures:
            creatures.append(str(d))
    cwd_t = cwd / "terrariums"
    if cwd_t.is_dir() and str(cwd_t) not in terrariums:
        terrariums.append(str(cwd_t))

    return creatures, terrariums


def probe_url(host: str, port: int) -> str:
    if host in ("0.0.0.0", "", "127.0.0.1"):
        return f"http://127.0.0.1:{port}"
    if host == "::":
        return f"http://[::1]:{port}"
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def _address_lines(host: str, port: int, protected: bool) -> list[str]:
    """Return the URL of a server bound to ``host``, then notes on who can reach it."""
    lines = [probe_url(host, port)]
    if is_loopback(host):
        lines.append(
            "Only this computer reaches this address. To let others in, start it with "
            "--host 0.0.0.0, or a service with KT_HTTP_HOST=0.0.0.0."
        )
        return lines
    if host in ("", "0.0.0.0", "::"):
        address = lan_address()
        if address:
            lines.append(f"from other devices: http://{address}:{port}")
    if not protected:
        lines.append(
            "WARNING: no login is set. Anyone who can reach this address can run "
            "commands on this computer. If it has a public IP address, that is "
            f"everyone on the internet: http://<IP address>:{port} asks for nothing. "
            "See the authentication guide, or use --host 127.0.0.1."
        )
    return lines


def server_address_lines(app, host: str, port: int) -> list[str]:
    """Return the URL of ``app`` bound to ``host``, then notes on who can reach it, on
    settings that nobody can read and on a missing administrator."""
    config = app.state.auth_config
    return [
        *_address_lines(host, port, config.guards_every_request or config.only_here),
        *_fault_lines(config),
        *_unread_lines(app),
        *_admin_lines(app),
    ]


def _fault_lines(config) -> list[str]:
    if not config.unread:
        return []
    found = f"WARNING: config.toml cannot be read: {config.unread}. "
    if config.only_here:
        return [
            f"{found}It says who may come in, so only this computer is answered until "
            "the file is correct."
        ]
    return [f"{found}The login settings that it had before go on."]


def _admin_lines(app) -> list[str]:
    command = app.state.missing_admin.command()
    if not command:
        return []
    logger.warning("Accounts are on, and there is no administrator", make_one=command)
    return [
        "WARNING: accounts are on, and there is no administrator yet. Open the page "
        f"on this computer to make one, or run: {command}"
    ]


def _unread_lines(app) -> list[str]:
    lines = []
    for one in app.state.unread_settings:
        logger.warning(
            "A setting is not understood", given=one.setting, takes=one.takes
        )
        lines.append(
            f"WARNING: {one.setting} is not understood and counts as not set. "
            f"It takes: {one.takes}"
        )
    return lines


__all__ = ["config_dirs", "probe_url", "server_address_lines"]
