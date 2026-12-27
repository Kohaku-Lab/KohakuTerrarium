"""Which way was good on the network this computer is in, for a day."""

import hashlib
import json
import os
import socket
import threading
import time

from kohakuterrarium.launcher.outside.proxies import SOMEWHERE, known_proxy
from kohakuterrarium.launcher.paths import runtime_dir

KEEP_S = 24 * 3600.0
_NETWORKS = 20
_lock = threading.Lock()


def _file():
    return runtime_dir() / "download-ways.json"


def network() -> str:
    """A name for the network this computer is in and the proxy in use; asks nobody."""
    said = [known_proxy(SOMEWHERE) or ""]
    # No packet leaves: the system only picks the address it would send from.
    for family, far in (
        (socket.AF_INET, "192.0.2.1"),
        (socket.AF_INET6, "2001:db8::1"),
    ):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as way:
                way.connect((far, 9))
                own = way.getsockname()[0]
        except OSError:
            continue
        said.append(own.rpartition(".")[0] or ":".join(own.split(":")[:4]))
        break
    return hashlib.sha256("|".join(said).encode()).hexdigest()[:16]


def _read() -> dict:
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def good_way(start: str) -> str:
    """The start that was good in place of ``start`` here, or ``""``."""
    kept = _read()
    here = kept.get(network()) if kept else None
    found = here.get(start) if isinstance(here, dict) else None
    return str(found["way"]) if _is_fresh(found) else ""


def _is_fresh(noted: object) -> bool:
    try:
        return bool(noted["way"]) and 0 <= time.time() - float(noted["at"]) < KEEP_S
    except (KeyError, TypeError, ValueError):
        return False


def forget() -> None:
    """Begin with the first ways again, on every network."""
    with _lock:
        _file().unlink(missing_ok=True)


def remember(start: str, way: str) -> None:
    """Take ``way`` first from now on here; the first one itself needs no note."""
    with _lock:
        kept, name = _read(), network()
        here = kept.pop(name, None)
        here = here if isinstance(here, dict) else {}
        if way == start and start not in here:
            return
        before = here.pop(start, None)
        if way != start and _is_fresh(before) and before["way"] == way:
            here[start] = before  # the first way has its turn again after a day
        elif way != start:
            here[start] = {"way": way, "at": time.time()}
        # The network used last stands last, and the oldest ones go.
        if here:
            kept[name] = here
        kept = dict(list(kept.items())[-_NETWORKS:])
        file = _file()
        new = file.with_name(f"{file.name}.{os.getpid()}.tmp")
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            new.write_text(json.dumps(kept, indent=1), encoding="utf-8")
            new.replace(file)
        except OSError:
            new.unlink(missing_ok=True)  # it is measured again next time


__all__ = ["forget", "good_way", "network", "remember"]
