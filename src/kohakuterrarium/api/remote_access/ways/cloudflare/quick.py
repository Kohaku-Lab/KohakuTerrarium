"""A temporary public address from Cloudflare. Experimental: Cloudflare promises nothing."""

from pathlib import Path

from kohakuterrarium.api.remote_access.ways.cloudflare.program import CloudflareWay
from kohakuterrarium.serving.tunnel.cloudflared.quick import QuickReader, quick_command


class CloudflareQuickWay(CloudflareWay):
    """Reach KT from anywhere through an address that lasts until it is closed."""

    id = "cloudflare_quick"
    experimental = True
    temporary = True
    reopens = False

    def command(self, program: Path, port: int) -> list[str]:
        return quick_command(program, port, self.folder / "cloudflared-quick.json")

    def reader(self) -> QuickReader:
        return QuickReader()


__all__ = ["CloudflareQuickWay"]
