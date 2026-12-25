"""The proxy in the settings of a Linux desktop, which only its terminals pass on."""

import ast
import os
import shutil
import subprocess
import sys

_SCHEMA = "org.gnome.system.proxy"
_WAIT_S = 3


def there() -> bool:
    """Whether a desktop that keeps such settings may be running."""
    if not sys.platform.startswith("linux") or not os.environ.get(
        "XDG_CURRENT_DESKTOP"
    ):
        return False
    return shutil.which("gsettings") is not None


def settings() -> dict[str, str]:
    """The proxies by scheme and, as ``no``, the hosts without one; blocks."""
    try:
        said = subprocess.run(
            ["gsettings", "list-recursively", _SCHEMA],
            capture_output=True,
            text=True,
            timeout=_WAIT_S,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return read(said)


def read(said: str) -> dict[str, str]:
    """What ``gsettings`` listed, in the form of ``urllib.request.getproxies``."""
    values = {}
    for line in said.splitlines():
        place, name, value = (*line.split(" ", 2), "", "")[:3]
        values[f"{place.removeprefix(_SCHEMA).lstrip('.')}.{name}"] = value
    if values.get(".mode") != "'manual'":
        return {}
    found = {}
    for scheme, own in (("https", "https"), ("http", "http"), ("all", "socks")):
        host = values.get(f"{own}.host", "").strip("'")
        port = values.get(f"{own}.port", "0")
        if host and port != "0":
            kind = "socks5h" if own == "socks" else "http"
            found[scheme] = f"{kind}://{host}:{port}"
    try:
        spared = ast.literal_eval(values.get(".ignore-hosts", "[]"))
    except (SyntaxError, ValueError):
        spared = []
    return {**found, "no": ",".join(map(str, spared))} if found else {}


__all__ = ["read", "settings", "there"]
