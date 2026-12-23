"""Whether this computer can run a phone at full speed; without that it is no use."""

import ctypes
import os
import sys
from ctypes.util import find_library

ON_WINDOWS = (
    "Android needs the Windows feature 'Windows Hypervisor Platform'. Turn it on under "
    "'Turn Windows features on or off', restart Windows, and set this place up again"
)
ON_LINUX = (
    "Android needs /dev/kvm. Turn virtualization on in the BIOS and add your user to "
    "the group 'kvm', then set this place up again"
)


def missing_acceleration() -> str:
    """What the user has to do first, or nothing."""
    if sys.platform == "win32" and not _windows_hypervisor():
        return ON_WINDOWS
    if sys.platform == "linux" and not os.access("/dev/kvm", os.R_OK | os.W_OK):
        return ON_LINUX
    return ""


def _windows_hypervisor() -> bool:
    path = find_library("WinHvPlatform")
    if path is None:
        return False
    present, written = ctypes.c_uint32(0), ctypes.c_uint32(0)
    try:
        failed = ctypes.WinDLL(path).WHvGetCapability(
            0, ctypes.byref(present), ctypes.sizeof(present), ctypes.byref(written)
        )
    except (OSError, AttributeError):
        return False
    return not failed and bool(present.value)
