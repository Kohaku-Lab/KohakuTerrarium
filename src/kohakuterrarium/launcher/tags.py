"""The names a release has for the system and the Python it is for."""

import platform
import struct
import sys


def current_platform_tag() -> str:
    """``linux-x64`` / ``linux-arm64`` / ``macos-x64`` / ``macos-arm64`` / ``win-x64``."""
    sysname = sys.platform
    machine = platform.machine().lower()
    is_arm = machine in ("arm64", "aarch64")
    if sysname.startswith("linux"):
        return "linux-arm64" if is_arm else "linux-x64"
    if sysname == "darwin":
        return "macos-arm64" if is_arm else "macos-x64"
    if sysname == "win32":
        # The release matrix supports only 64-bit Windows artifacts.
        return "win-x64"
    return f"{sysname}-{machine}"


def current_py_abi_tag() -> str:
    """``cp311`` / ``cp312`` / ``cp313`` / ``cp314`` — matches wheel tags."""
    impl = "cp" if sys.implementation.name == "cpython" else sys.implementation.name
    major, minor = sys.version_info[:2]
    # Pointer width is intentionally absent from tags because releases are 64-bit only.
    _ = struct.calcsize("P")
    return f"{impl}{major}{minor}"


__all__ = ["current_platform_tag", "current_py_abi_tag"]
