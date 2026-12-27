"""A temporary public address from Cloudflare. Experimental: Cloudflare promises nothing."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.api.remote_access.ways.cloudflare.program import CloudflareWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.hosting.tunnel.cloudflared.quick import QuickReader, quick_command
from kohakuterrarium.hosting.tunnel.names import wait_for_name


class CloudflareQuickWay(CloudflareWay):
    """Reach KT from anywhere through an address that lasts until it is closed."""

    id = "cloudflare_quick"
    experimental = True
    temporary = True
    reopens = False

    def __init__(
        self,
        folder: Path,
        download: ProgramDownload | None = None,
        name_known: Callable[[str], Awaitable[None]] = wait_for_name,
    ) -> None:
        super().__init__(folder, download)
        self._name_known = name_known

    async def settle(self, origin: str) -> None:
        await self._name_known(urlsplit(origin).hostname or "")

    def command(self, program: Path, port: int) -> list[str]:
        return quick_command(program, port, self.folder / "cloudflared-quick.json")

    def reader(self) -> QuickReader:
        return QuickReader()


__all__ = ["CloudflareQuickWay"]
