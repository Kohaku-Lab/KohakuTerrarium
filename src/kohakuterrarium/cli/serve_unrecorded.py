"""Where a server listens that could not be recorded, since its disk is full."""

import time

import httpx
import psutil

from kohakuterrarium.utils.process_identity import is_running

# Where a server that listens on every interface is reached on this computer.
_HERE = {"0.0.0.0": "127.0.0.1", "::": "::1"}


def address_without_record(pid: int, timeout: float = 60.0) -> str:
    """Where the server that ``pid`` runs answers; empty when it ended or takes too long."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and is_running(pid):
        for host, port in _listens_at(pid):
            here = _HERE.get(host, host)
            url = f"http://[{here}]:{port}" if ":" in here else f"http://{here}:{port}"
            try:
                answer = httpx.get(f"{url}/healthz", timeout=5, trust_env=False)
                if "status" in answer.json():
                    return url
            except (httpx.HTTPError, ValueError, TypeError):
                continue
        time.sleep(0.2)
    return ""


def _listens_at(pid: int) -> list[tuple[str, int]]:
    try:
        first = psutil.Process(pid)
        # The python.exe of a virtual environment starts the real one.
        found = [
            tuple(one.laddr)
            for process in (first, *first.children(recursive=True))
            for one in process.net_connections("tcp")
            if one.status == psutil.CONN_LISTEN
        ]
    except psutil.Error:
        return []
    return found


__all__ = ["address_without_record"]
