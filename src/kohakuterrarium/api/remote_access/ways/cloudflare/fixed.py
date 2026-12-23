"""A name of the user's own domain at Cloudflare, the same every time."""

from collections.abc import Awaitable, Callable
from pathlib import Path

from kohakuterrarium.api.remote_access.ways.cloudflare.program import CloudflareWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.api.remote_access.ways.setup.cloudflare import CloudflareSetup
from kohakuterrarium.api.remote_access.ways.tunneled import wait_for_name
from kohakuterrarium.serving.tunnel.cloudflared.named import NamedReader, run_command


class CloudflareFixedWay(CloudflareWay):
    """Reach KT from anywhere at an address the user chose."""

    id = "cloudflare_fixed"

    def __init__(
        self,
        folder: Path,
        download: ProgramDownload | None = None,
        name_known: Callable[[str], Awaitable[None]] = wait_for_name,
        home: Path | None = None,
    ) -> None:
        super().__init__(folder, download, name_known)
        self.setup = CloudflareSetup(folder / "cloudflare", self.download.program, home)

    def missing(self) -> str | None:
        return super().missing() or ("setup_needed" if self.setup.step() else None)

    def command(self, program: Path, port: int) -> list[str]:
        record = self.setup.record
        return run_command(
            program,
            port,
            self.folder / "cloudflared-fixed.json",
            record["tunnel_id"],
            Path(record["credentials"]),
            record["host"],
        )

    def reader(self) -> NamedReader:
        return NamedReader(self.setup.record["host"])


__all__ = ["CloudflareFixedWay"]
