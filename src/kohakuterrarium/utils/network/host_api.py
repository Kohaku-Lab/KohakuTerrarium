"""Ports of the KohakuTerrarium servers sharing this config directory.

A server announces the port it listens on. A sandbox reads the API ports, so a
confined creature cannot drive the API that hosts it or the API of a sibling
server on the same machine; the browser keeps web pages away from every kind.
"""

import atexit
import ipaddress
import os
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.lan_address import is_own_address
from kohakuterrarium.utils.process.identity import identity, is_running

logger = get_logger(__name__)

API = "api"
LAB = "lab"
MCP = "mcp"

# From the port a server is asked for, how many it tries until one is free.
PORTS_TRIED = 50

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

_announced: dict[int, str] = {}


def _announcements() -> Path:
    """The announcement folder; only :func:`announce` creates it."""
    return config_path() / "runtime" / "host-api"


def _entry(port: int, kind: str) -> Path:
    suffix = "" if kind == API else f"-{kind}"
    return _announcements() / f"{os.getpid()}-{port}{suffix}"


def announce(port: int, kind: str = API) -> None:
    """Record that this process serves the API, or another ``kind``, on ``port`` until it exits."""
    if port in _announced:
        return
    _announced[port] = kind
    try:
        _announcements().mkdir(parents=True, exist_ok=True)
        _entry(port, kind).write_text(identity(os.getpid()) or "", encoding="utf-8")
    except OSError as exc:
        logger.warning("Host API port not announced", port=port, error=str(exc))
        return
    atexit.register(withdraw, port)


def withdraw(port: int) -> None:
    """Drop this process's announcement of ``port``."""
    kind = _announced.pop(port, API)
    try:
        _entry(port, kind).unlink(missing_ok=True)
    except OSError:
        pass


def own_port() -> int | None:
    """The port this process serves the API on, if it does."""
    return next((port for port, kind in list(_announced.items()) if kind == API), None)


def _alive(pid: int) -> bool:
    """Whether ``pid`` names a running process."""
    if os.name == "nt":
        return is_running(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _is_of(entry: Path, pid: int) -> bool:
    """Whether the process ``pid`` wrote ``entry``, and not one that has its number now."""
    try:
        recorded = entry.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return True
    return not recorded or identity(pid) in (None, recorded)


def ports(*kinds: str) -> tuple[int, ...]:
    """Every port a live server of ``kinds`` (default: the API) has announced."""
    wanted = kinds or (API,)
    found = {port for port, kind in _announced.items() if kind in wanted}
    try:
        entries = list(_announcements().iterdir())
    except OSError:
        entries = []
    for entry in entries:
        pid, _, rest = entry.name.partition("-")
        port, _, kind = rest.partition("-")
        if not (pid.isdigit() and port.isdigit()):
            continue
        if _alive(int(pid)) and _is_of(entry, int(pid)):
            if (kind or API) in wanted:
                found.add(int(port))
        else:
            try:
                entry.unlink(missing_ok=True)
            except OSError:
                pass
    return tuple(sorted(found))


def is_loopback(host: str) -> bool:
    """Whether a server bound to ``host`` answers only this machine."""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def is_own_server(address: IPAddress, port: int) -> bool:
    """Whether ``address:port`` is a KohakuTerrarium server on this machine."""
    return port in ports(API, LAB, MCP) and (
        address.is_loopback or is_own_address(str(address))
    )
