"""Fetch a file that a build is made from; any of its addresses will do.

A build names a file by its SHA-256, so it may come from its maker or from any mirror.
"""

import hashlib
import http.client
import time
import urllib.request
from collections.abc import Iterable

ROUNDS = 3
PAUSE_SECONDS = 20
# For one step of an answer, and for each number (IPv4 and IPv6) a name stands for.
TIMEOUT_SECONDS = 30


def fetch(
    name: str, urls: Iterable[str], sha256: str, pause: float = PAUSE_SECONDS
) -> bytes:
    """The file ``name`` with this ``sha256``, from the first address that gives it.

    Every address is asked in turn, and all of them again after a pause. One that gives
    another file is said and not asked again.
    """
    left, said = list(urls), {}
    for round_ in range(ROUNDS):
        if round_ and left:
            time.sleep(pause)
        for url in list(left):
            print(f"  fetching {url}", flush=True)
            request = urllib.request.Request(
                url, headers={"User-Agent": "kohakuterrarium-build"}
            )
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:
                    data = answer.read()
            except (OSError, http.client.HTTPException) as error:
                said[url] = str(error) or type(error).__name__
            else:
                found = hashlib.sha256(data).hexdigest()
                if found == sha256:
                    return data
                said[url] = f"gives another file, sha256 {found}"
                left.remove(url)
            print(f"  {said[url]}", flush=True)
    tried = "".join(f"\n  {url}: {why}" for url, why in said.items())
    raise SystemExit(f"{name} could not be fetched, wanted sha256 {sha256}:{tried}")
