"""Which connections to Cloudflare a running cloudflared has, from what it prints."""

import re

from kohakuterrarium.hosting.tunnel.running import Reader

_START = r"^(?:\S+ )?[A-Z]{3} "
_NUMBER = r"\b.*\bconnIndex=(\d+)"
_REGISTERED = re.compile(f"{_START}Registered tunnel connection{_NUMBER}")
_LOST = re.compile(
    f"{_START}(?:"
    "Serve tunnel error"
    "|Connection terminated"
    "|Retrying connection"
    "|Failed to dial"
    "|Unable to establish connection"
    "|Lost connection with the edge"
    "|Unregistered tunnel connection"
    f"){_NUMBER}"
)


class ConnectionReader(Reader):
    """Counts the connections; one is enough to be reached."""

    def __init__(self) -> None:
        super().__init__()
        self._connections: set[str] = set()

    def _connected(self, line: str) -> bool | None:
        if found := _REGISTERED.search(line):
            self._connections.add(found[1])
        elif found := _LOST.search(line):
            self._connections.discard(found[1])
        else:
            return None
        return bool(self._connections)


__all__ = ["ConnectionReader"]
