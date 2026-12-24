"""One fixed address that the page and ``kt mcp-serve`` have open at the same time."""

from pathlib import Path

from kohakuterrarium.api.remote_access.opening import way_lock
from kohakuterrarium.api.remote_access.ways.all import all_ways


def has_open(home: Path, place: str) -> bool:
    """Whether a server of a config folder has a fixed address open from its page.

    ``place`` is the address, or the ID of a tunnel at OpenAI.
    """
    folder = home / "remote-access"
    for way in all_ways(folder):
        lock = way_lock(folder, way)
        if lock and way.setup and way.setup.address() == place and lock.is_taken():
            return True
    return False


__all__ = ["has_open"]
