"""A temporary address while it lasts, for a caller that looks at it from time to time."""

import asyncio
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.hosting.tunnel.cloudflared.program import (
    CloudflaredProgram,
    ProgramError,
)
from kohakuterrarium.hosting.tunnel.cloudflared.quick import QuickReader, quick_command
from kohakuterrarium.hosting.tunnel.names import wait_for_name
from kohakuterrarium.hosting.tunnel.running import Tunnel, TunnelError


class TemporaryAddress:
    """Leads a new address to ``port`` until ``close``; ``config`` is written for it.

    ``origin`` is set once the address can be looked up. ``ended`` says why there is
    none any more; an address that ended never comes back. ``is_connected`` says
    whether the address leads here now.
    """

    pid = None

    def __init__(self, program: CloudflaredProgram, port: int, config: Path) -> None:
        self.origin: str | None = None
        self.ended: str | None = None
        self._connected = False
        self._running = asyncio.create_task(self._run(program, port, config))

    def is_connected(self) -> bool:
        return self._connected

    def _note(self, connected: bool) -> None:
        self._connected = connected

    async def close(self) -> None:
        """End the program; returns when it is gone."""
        self._running.cancel()
        await asyncio.gather(self._running, return_exceptions=True)

    async def _run(self, program: CloudflaredProgram, port: int, config: Path) -> None:
        said = "cloudflared ended"
        try:
            path = await asyncio.to_thread(program.path)
            command = await asyncio.to_thread(quick_command, path, port, config)
            tunnel = Tunnel(command, QuickReader(), self._note)
            try:
                origin = await tunnel.address()
                self._note(True)
                await wait_for_name(urlsplit(origin).hostname or "")
                self.origin = origin
                await tunnel.wait_ended()
            finally:
                await tunnel.stop()
        except TunnelError as exc:
            said = f"No temporary address: {exc}"
        except ProgramError as exc:
            said = f"cloudflared cannot be started: {exc.reason}"
        except OSError as exc:
            said = f"cloudflared cannot be started: {type(exc).__name__}"
        finally:
            self._note(False)
            self.origin, self.ended = None, said


__all__ = ["TemporaryAddress"]
