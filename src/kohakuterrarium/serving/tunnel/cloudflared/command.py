"""What every start of cloudflared has in common."""

from pathlib import Path
from typing import Any

from kohakuterrarium.mcp_server.records import write_json

# cloudflared prints this for each of its connections to Cloudflare.
CONNECTED = "Registered tunnel connection"


def base_command(program: Path, config: Path, settings: dict[str, Any]) -> list[str]:
    """Run a tunnel with ``settings`` alone.

    Naming a config keeps a file in the user's own ``.cloudflared`` folder out of it.
    """
    write_json(config, settings)
    return [
        str(program),
        "tunnel",
        "--no-autoupdate",
        "--config",
        str(config),
        "--metrics",
        "127.0.0.1:0",
        "--grace-period",
        "1s",
    ]


__all__ = ["CONNECTED", "base_command"]
