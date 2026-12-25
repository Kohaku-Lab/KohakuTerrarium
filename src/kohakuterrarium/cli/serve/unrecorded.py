"""Where a server listens that could not be recorded, since its disk is full."""

import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from kohakuterrarium.utils.network.host_api import PORTS_TRIED
from kohakuterrarium.utils.process.identity import is_running

# Where a server that listens on every interface is reached on this computer.
_HERE = {"": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "::1"}
_LAST_PORT = 65535


def address_without_record(
    pid: int, host: str, port: int, timeout: float = 60.0
) -> str:
    """Where the server that ``pid`` runs answers; empty when it ended or takes too long.

    It was asked to listen at ``port`` and takes one of the next when that is in use.
    """
    here = _HERE.get(host, host)
    here = f"[{here}]" if ":" in here else here
    ports = range(port, min(port + PORTS_TRIED, _LAST_PORT + 1))
    urls = [f"http://{here}:{one}" for one in ports]
    deadline = time.monotonic() + timeout
    with (
        httpx.Client(timeout=5, trust_env=False) as client,
        ThreadPoolExecutor(PORTS_TRIED) as at_once,
    ):

        def is_it(url: str) -> bool:
            try:
                answer = client.get(f"{url}/healthz", params={"process": pid}).json()
                return answer.get("process") == str(pid)
            except (httpx.HTTPError, ValueError, AttributeError):
                return False

        while time.monotonic() < deadline and is_running(pid):
            for url, found in zip(urls, at_once.map(is_it, urls)):
                if found:
                    return url
            time.sleep(0.2)
    return ""


__all__ = ["address_without_record"]
