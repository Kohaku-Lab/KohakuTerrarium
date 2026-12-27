"""A temporary public address from Cloudflare, without an account."""

import re
from pathlib import Path

from kohakuterrarium.hosting.tunnel.cloudflared.command import base_command
from kohakuterrarium.hosting.tunnel.cloudflared.connections import ConnectionReader

_ADDRESS = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com(?![\w./-])")


def quick_command(program: Path, port: int, config: Path) -> list[str]:
    """Lead a new temporary address to ``port`` and to nothing else."""
    command = base_command(program, config, {})
    return [*command, "--url", f"http://127.0.0.1:{port}"]


class QuickReader(ConnectionReader):
    """Learns the address from the program, which prints it once."""

    def _connected(self, line: str) -> bool | None:
        if self.address is None:
            found = _ADDRESS.search(line)
            self.address = found.group() if found else None
            return None
        return super()._connected(line)


__all__ = ["QuickReader", "quick_command"]
