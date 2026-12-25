"""What macOS lets this process do, and the questions it asks the user about it."""

from ctypes import c_bool, c_void_p

from kohakuterrarium.computer.macos.hand.system import core

_ax = core.library("ApplicationServices")
_cg = core.library("CoreGraphics")
_may_reach = core.function(_ax, "AXIsProcessTrusted", c_bool)
_ask_to_reach = core.function(_ax, "AXIsProcessTrustedWithOptions", c_bool, c_void_p)
_may_see = core.function(_cg, "CGPreflightScreenCaptureAccess", c_bool)
_ask_to_see = core.function(_cg, "CGRequestScreenCaptureAccess", c_bool)
_session = core.function(_cg, "CGSessionCopyCurrentDictionary", c_void_p)


def may_reach() -> bool:
    """Accessibility: clicks, keys and the names of fields in other programs."""
    return bool(_may_reach())


def ask_to_reach() -> bool:
    with core.truths({core.name("AXTrustedCheckOptionPrompt"): True}) as options:
        return bool(_ask_to_reach(options))


def may_see() -> bool:
    """Screen Recording: pictures of the windows of other programs."""
    return bool(_may_see())


def ask_to_see() -> bool:
    return bool(_ask_to_see())


def has_desktop() -> bool:
    """Whether this process runs for somebody who is signed in at the screen."""
    with core.owned(_session()) as session:
        return bool(session)
