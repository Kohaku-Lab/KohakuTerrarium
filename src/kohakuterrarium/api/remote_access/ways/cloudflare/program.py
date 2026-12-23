"""The program both Cloudflare ways start."""

from collections.abc import Awaitable, Callable
from pathlib import Path

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.api.remote_access.ways.tunneled import TunneledWay, wait_for_name
from kohakuterrarium.serving.tunnel.cloudflared.program import (
    CloudflaredProgram,
    ProgramError,
)


def ready_program(program: CloudflaredProgram) -> Path:
    """The checked program; its problems become reasons of a way."""
    try:
        return program.path()
    except ProgramError as exc:
        raise WayError(exc.reason, str(exc)) from exc


class CloudflareWay(TunneledWay):
    """A way through cloudflared; ``download`` may be shared with another way."""

    def __init__(
        self,
        folder: Path,
        download: ProgramDownload | None = None,
        name_known: Callable[[str], Awaitable[None]] = wait_for_name,
    ) -> None:
        super().__init__(name_known)
        self.folder = folder
        self.download = download or ProgramDownload(
            CloudflaredProgram(folder / "programs")
        )

    def missing(self) -> str | None:
        program = self.download.program
        if program.present:
            return None
        return "program_missing" if program.available else "not_supported"

    def program(self) -> Path:
        return ready_program(self.download.program)


__all__ = ["CloudflareWay", "ready_program"]
