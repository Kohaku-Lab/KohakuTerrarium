"""The KT server of this computer, started for whoever needs it and cannot start it alone."""

from collections.abc import Callable

_start: Callable[[], dict] | None = None


def start_servers_with(start: Callable[[], dict]) -> None:
    """The command line says here how a server is started."""
    global _start
    _start = start


def ensure_server() -> dict:
    """The running server, or a new one, as ``{"url", "started", "version"}``. Raises
    RuntimeError with the reason when there is none."""
    if _start is None:
        raise RuntimeError("No KT server runs here. Start one with: kt serve start")
    return _start()


__all__ = ["ensure_server", "start_servers_with"]
