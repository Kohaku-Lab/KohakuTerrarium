"""What a program that KT starts has to know to reach the outside by itself."""

import os

from kohakuterrarium.launcher.outside.proxies import SOMEWHERE, proxy_for, usable
from kohakuterrarium.launcher.outside.trust import named_file, system_file

_PROXIES = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY")
_HERE = ("localhost", "127.0.0.1", "::1")
# Without these git waits two minutes for a silent address, and pip longer.
_HURRY = {
    "GIT_HTTP_LOW_SPEED_LIMIT": "1",
    "GIT_HTTP_LOW_SPEED_TIME": "30",
    "PIP_RETRIES": "1",
    "PIP_TIMEOUT": "15",
    "UV_HTTP_RETRIES": "1",
}
# Node and uv bring certificates of their own.
_OF_THE_SYSTEM = {"NODE_USE_SYSTEM_CA": "1", "UV_SYSTEM_CERTS": "1"}
_FILE_NAMES = ("GIT_SSL_CAINFO", "PIP_CERT", "REQUESTS_CA_BUNDLE")


def program_environment(
    url: str = SOMEWHERE, env: dict[str, str] | None = None, *, hurried: bool = False
) -> dict[str, str]:
    """``env``, else that of KT, with the proxy to ``url`` and the certificates.

    ``hurried`` is for git, pip and uv: they give a silent address up in time. What
    the user set stays as it is. May block for seconds.
    """
    env = dict(os.environ if env is None else env)
    for name in env.keys() & {*_PROXIES, *map(str.lower, _PROXIES)}:
        env[name] = usable(env[name])
    given = {name.upper() for name, value in env.items() if value}
    more = dict(_HURRY) if hurried else {}
    if not given.intersection(_PROXIES) and (proxy := proxy_for(url)):
        more |= dict.fromkeys(_PROXIES[:2], proxy)
    if given.intersection(_PROXIES) or "HTTPS_PROXY" in more:
        env |= _both_cases("NO_PROXY", _with_here(env))
    if named := named_file():
        more |= dict.fromkeys(("NODE_EXTRA_CA_CERTS", *_FILE_NAMES), named)
    else:
        more |= _OF_THE_SYSTEM
        if file := system_file():
            more["NODE_EXTRA_CA_CERTS"] = file
    for name, value in more.items():
        if name not in given:
            env |= _both_cases(name, value) if name in _PROXIES else {name: value}
    return env


def _with_here(env: dict[str, str]) -> str:
    before = env.get("NO_PROXY") or env.get("no_proxy") or ""
    names = [name for name in before.split(",") if name.strip()]
    return ",".join([*names, *(name for name in _HERE if name not in names)])


def _both_cases(name: str, value: str) -> dict[str, str]:
    """Programs differ in the case they read; Windows knows no difference."""
    return {name: value} if os.name == "nt" else {name: value, name.lower(): value}


__all__ = ["program_environment"]
