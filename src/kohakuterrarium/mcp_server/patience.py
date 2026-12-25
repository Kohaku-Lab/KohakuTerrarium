"""How long ``start`` waits for a public address that does not answer."""

FAILED_LOOKS = 3
BROKEN_PROGRAMS = 3
# A tunnel program needs some seconds to connect.
CONNECTING_SECONDS = 15


class Patience:
    """Tells from the runtime records of a start when waiting on is of no use.

    That is after a few failed looks at the address. A tunnel program that KT
    started also gets time to connect, unless it has ended a few times.
    """

    def __init__(self, tunnel: str) -> None:
        self._connecting = 0 if tunnel == "external" else CONNECTING_SECONDS
        self._failed: set[float] = set()
        self._trouble_since: float | None = None
        self._broken = 0
        self._reconnecting = False

    def is_over(self, snapshot: dict, now: float) -> bool:
        """Take in the record of this moment; ``now`` is a clock in seconds."""
        reconnecting = snapshot.get("tunnel_state") == "reconnecting"
        self._broken += reconnecting and not self._reconnecting
        self._reconnecting = reconnecting
        looked = snapshot.get("public_checked_at")
        if looked and not snapshot.get("public_ready"):
            self._failed.add(looked)
        if not self._failed and not self._broken:
            return False
        if self._trouble_since is None:
            self._trouble_since = now
        if self._broken >= BROKEN_PROGRAMS:
            return True
        had_time = now - self._trouble_since >= self._connecting
        return had_time and (self._broken > 0 or len(self._failed) >= FAILED_LOOKS)
