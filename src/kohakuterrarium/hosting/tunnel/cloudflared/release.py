"""The cloudflared release KT downloads, and its fingerprints.

The numbers come from the release page of ``cloudflare/cloudflared`` on GitHub. For
macOS that page lists the fingerprint of the program inside the archive; the archive's
own is the one GitHub gives for the file. Both are checked.
"""

import platform
import sys
from dataclasses import dataclass

from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

RELEASE = "2026.12.2"
SOURCE = "github.com/cloudflare/cloudflared"


@dataclass(frozen=True)
class ReleaseFile:
    """One file of the release: its name, size and fingerprints."""

    name: str
    size: int
    sha256: str
    # For an archive, the fingerprint of the program in it.
    program_sha256: str = ""

    @property
    def url(self) -> str:
        return f"https://{SOURCE}/releases/download/{RELEASE}/{self.name}"


FILES: dict[tuple[str, str], ReleaseFile] = {
    ("windows", "amd64"): ReleaseFile(
        "cloudflared-windows-amd64.exe",
        56006800,
        "6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264",
    ),
    ("darwin", "amd64"): ReleaseFile(
        "cloudflared-darwin-amd64.tgz",
        22082726,
        "f64432dc7b116f78f70853900cc2bb2fd8bc2d9b38acd704b23dcdce2cacfa97",
        "9baf2bba0c2d8e7cf4e78e7a452cd69a045d4c02d4b46e2267d2bb8e5230bbe7",
    ),
    ("darwin", "arm64"): ReleaseFile(
        "cloudflared-darwin-arm64.tgz",
        20120113,
        "9a01239dc2fbdb1af4b7ea7230db612069ae2e6a2ca4466ee70e18b04b7156e3",
        "fc141a98e7ea45a691b9c5b72fde614b1e5f17bf4ae3e499084a8da6d6595082",
    ),
    ("linux", "amd64"): ReleaseFile(
        "cloudflared-linux-amd64",
        40733367,
        "758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2",
    ),
    ("linux", "arm64"): ReleaseFile(
        "cloudflared-linux-arm64",
        38129246,
        "4dcab96c353485a9b7f3919c2762f2875560553469460c821a696b6f16e2d947",
    ),
    ("linux", "armhf"): ReleaseFile(
        "cloudflared-linux-armhf",
        37465584,
        "b27d4805874a1731e11ef0830a586e3bc522fd17530c3feecc897897fcb6d7ab",
    ),
}
_MACHINES = {
    "aarch64": "arm64",
    "amd64": "amd64",
    "arm64": "arm64",
    "armv7l": "armhf",
    "x86_64": "amd64",
}


def file_for_this_computer() -> ReleaseFile | None:
    """The file that runs here, or None when the release has none."""
    if is_mobile_profile():
        return None
    system = {"win32": "windows"}.get(sys.platform, sys.platform)
    machine = _MACHINES.get(platform.machine().lower(), "")
    if system == "windows" and machine == "arm64":
        # Windows on ARM runs the amd64 program; the release has no other.
        machine = "amd64"
    return FILES.get((system, machine))


__all__ = ["FILES", "RELEASE", "ReleaseFile", "SOURCE", "file_for_this_computer"]
